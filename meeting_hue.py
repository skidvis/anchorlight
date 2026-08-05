#!/usr/bin/env python3
"""
meeting_hue.py -- camera on, light goes a new colour. Camera off, warm white.

That is the whole program. Every time your webcam comes on, the WiZ bulbs jump
to a colour roughly opposite the last one on the wheel -- red, then mint, then
magenta -- so back-to-back calls never look similar, and every colour in the
rotation gets used before any repeats.
Each one is logged with its start and end time so you can look up afterwards
which colour went with which meeting. A BUSY Bar, if you have one, goes the
same colour with a running call timer across it while the camera is live.

    pip install pywizlight
    python meeting_hue.py --discover    # find your bulbs' IPs
    python meeting_hue.py --test        # cycle the palette so you can see it
    python meeting_hue.py --devices     # what Windows thinks is using the camera
    python meeting_hue.py               # run

Windows 10/11. Tested against pywizlight 0.6.5.
"""

import argparse
import asyncio
import csv
import datetime as dt
import json
import math
import os
import sys
import urllib.request

from pywizlight import PilotBuilder, discovery, wizlight

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------

# Run --discover to find these. Use a bulb in your peripheral vision,
# not the one lighting your face.
BULB_IPS = [
    "192.168.86.80"
]

POLL_SECONDS = 1         # a registry read is a few microseconds, so this is
                         # effectively free. Controls how fast the light comes
                         # ON, since turning on has no debounce.
OFF_GRACE_SECONDS = 5    # camera must stay off this long before the call ends.
                         # This, not POLL_SECONDS, is what makes the light slow
                         # to go dark -- total off delay is roughly the two
                         # added together. Purely a debounce against registry
                         # flicker; set to 0 to make it perfectly literal.

IDLE_KELVIN = 2700       # warm white, only used if IDLE_DIMMING > 0
IDLE_DIMMING = 0         # 0 = switch the bulbs off between calls.
                         # Set to e.g. 60 for dim warm white instead.

# Brightness, 0-100.
# NOTE: WiZ bulbs have separate RGB and white LEDs, and a saturated colour only
# lights the RGB set -- so 100 here is dimmer than the same bulb showing white.
# That is the hardware, not a setting. If colour mode is too dim for your room,
# a second bulb pointed at the same wall does more than any value here.
FULL_BRIGHTNESS = 100
DIM_BRIGHTNESS = 70      # the dim half of the rotation. Lower = more clearly
                         # distinct from its bright twin, but harder to see.

USE_DIM_TIER = False      # False = 12 states instead of 24, all at full
                         # brightness. Fewer colours before repeats, but nothing
                         # ever looks underlit.

# BUSY Bar. Over USB it answers on 10.0.4.20 with no auth. Over WiFi use the
# bar's LAN address and put its access key (Settings -> Network -> HTTP API) in
# BUSY_TOKEN. Set BUSY_URL to "" to skip the bar entirely.
BUSY_URL = "http://10.0.4.20/api"
BUSY_TOKEN = ""
BUSY_PRIORITY = 90       # a running BUSY/CUSTOM work session draws at 90, and
                         # the bar only accepts >= the active app's priority.
                         # Lower this if you would rather the bar win.

LOG_PATH = os.path.expanduser(r"~\meeting_colors.csv")
STATE_PATH = os.path.expanduser(r"~\.meeting_hue_state.json")

# ---------------------------------------------------------------------------
# PALETTE
# ---------------------------------------------------------------------------
# Twelve colours picked to be mutually discriminable and reproducible on an RGB
# LED bulb -- deliberately not an even hue wheel, since adjacent hues are
# indistinguishable in a real room. Bright/dim is a second dimension, giving 24
# states before anything repeats. Two dimensions multiply; one only adds.

PALETTE = [
    ("red",         (255,  20,  20)),
    ("orange",      (255,  90,   0)),
    ("amber",       (255, 170,   0)),
    ("chartreuse",  (170, 255,   0)),
    ("green",       (  0, 220,  40)),
    ("mint",        (  0, 235, 160)),
    ("cyan",        (  0, 220, 255)),
    ("azure",       (  0, 120, 255)),
    ("deep blue",   ( 30,  40, 255)),
    ("violet",      (140,  40, 255)),
    ("magenta",     (255,  20, 200)),
    ("rose",        (255,  60, 110)),
]

def _normalise(rgb):
    """Scale so the strongest channel hits 255 -- free brightness, same hue."""
    peak = max(rgb)
    if peak == 0:
        return rgb
    return tuple(min(255, round(c * 255 / peak)) for c in rgb)


PALETTE = [(name, _normalise(rgb)) for name, rgb in PALETTE]

STATES = [(n, rgb, FULL_BRIGHTNESS) for n, rgb in PALETTE]
if USE_DIM_TIER:
    STATES += [(f"{n} (dim)", rgb, DIM_BRIGHTNESS) for n, rgb in PALETTE]

# Walk the palette 5 steps at a time instead of 1, so each colour lands roughly
# 150 degrees round the wheel from the last -- red, mint, magenta, chartreuse,
# never red then orange. 5 is coprime with 12 (and with 24), so the stride still
# visits every state before repeating.
STRIDE = 5
assert math.gcd(STRIDE, len(STATES)) == 1, (
    f"STRIDE {STRIDE} shares a factor with {len(STATES)} states -- the rotation "
    "would only ever show a fraction of the palette. Pick a coprime stride.")


def next_colour():
    """Next colour in the rotation. Index survives restarts."""
    state = {}
    try:
        with open(STATE_PATH, encoding="utf-8") as fh:
            state = json.load(fh)
    except Exception:
        pass
    idx = int(state.get("rotation", -1)) + 1
    state["rotation"] = idx
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
    except Exception as exc:
        print(f"  ! could not save rotation state: {exc}", file=sys.stderr)
    return STATES[idx * STRIDE % len(STATES)]


# ---------------------------------------------------------------------------
# CAMERA DETECTION
# ---------------------------------------------------------------------------
# Windows records camera use per app under CapabilityAccessManager. While an app
# holds the camera, LastUsedTimeStop stays 0. Any app counts -- no filtering.

CONSENT = (r"Software\Microsoft\Windows\CurrentVersion"
           r"\CapabilityAccessManager\ConsentStore\webcam")


def _filetime(value):
    """Windows FILETIME (100ns since 1601) -> datetime, or None."""
    if not value:
        return None
    try:
        return dt.datetime(1601, 1, 1) + dt.timedelta(microseconds=value // 10)
    except (OverflowError, ValueError):
        return None


def _records():
    """Yield (app, in_use, start, stop) for every camera record."""
    import winreg

    for suffix in ("", r"\NonPackaged"):
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, CONSENT + suffix)
        except OSError:
            continue
        try:
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    name = winreg.EnumKey(key, i)
                except OSError:
                    continue
                if name == "NonPackaged":
                    continue
                try:
                    with winreg.OpenKey(key, name) as sub:
                        stop, _ = winreg.QueryValueEx(sub, "LastUsedTimeStop")
                        start, _ = winreg.QueryValueEx(sub, "LastUsedTimeStart")
                except OSError:
                    continue
                # NonPackaged keys encode the exe path with # for backslash.
                yield (name.replace("#", "\\"), stop == 0 and start != 0,
                       _filetime(start), _filetime(stop))
        finally:
            key.Close()


def camera_on():
    """Is anything using the webcam right now?"""
    try:
        return any(in_use for _app, in_use, _s, _e in _records())
    except Exception as exc:
        print(f"  ! registry scan failed: {exc}", file=sys.stderr)
        return False


# ---------------------------------------------------------------------------
# BULBS
# ---------------------------------------------------------------------------

async def set_colour(rgb, dimming):
    for ip in BULB_IPS:
        try:
            await wizlight(ip).turn_on(
                PilotBuilder(rgb=rgb, brightness=int(dimming * 255 / 100))
            )
        except Exception as exc:
            print(f"  ! bulb {ip}: {exc}", file=sys.stderr)


async def set_idle():
    for ip in BULB_IPS:
        try:
            bulb = wizlight(ip)
            if IDLE_DIMMING <= 0:
                await bulb.turn_off()
            else:
                await bulb.turn_on(PilotBuilder(
                    colortemp=IDLE_KELVIN,
                    brightness=int(IDLE_DIMMING * 255 / 100)))
        except Exception as exc:
            print(f"  ! bulb {ip}: {exc}", file=sys.stderr)
    busy_bar()


# ---------------------------------------------------------------------------
# BUSY BAR
# ---------------------------------------------------------------------------
# POST /api/display/draw puts elements on the 72x16 front matrix and leaves them
# there (timeout 0) until the matching DELETE. A filled rectangle covering the
# whole matrix is the background; later elements draw over earlier ones.

def _elapsed(started_at, now):
    """m:ss since started_at, h:mm:ss once past an hour."""
    h, rem = divmod(int((now - started_at).total_seconds()), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


assert _elapsed(dt.datetime(2020, 1, 1), dt.datetime(2020, 1, 1, 0, 9, 5)) == "9:05"
assert _elapsed(dt.datetime(2020, 1, 1), dt.datetime(2020, 1, 1, 1, 2, 3)) == "1:02:03"


def _draw_payload(rgb, text, notify):
    colour = "#%02X%02X%02XFF" % tuple(rgb)
    # Perceived luminance, not a plain average -- green reads far brighter than
    # blue at the same value, so black-on-amber and white-on-deep-blue both win.
    bright = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) > 140
    return {
        "application_name": "meeting_hue",
        "priority": BUSY_PRIORITY,
        # Only on the first draw of a call. Sending it on every timer tick
        # replays the notification animation once a second, which reads as the
        # bar flashing a colour that is not the one you asked for.
        **({"led_notification_color": colour} if notify else {}),
        "elements": [
            {"id": "bg", "type": "rectangle", "timeout": 0,
             "display": "front", "x": 0, "y": 0,
             "width": 72, "height": 16,
             "fill": "solid", "fill_colors": [colour], "border_width": 0},
            {"id": "status", "type": "text", "timeout": 0,
             "text": text, "font": "normal",
             "color": "#000000FF" if bright else "#FFFFFFFF",
             "display": "front", "align": "center", "x": 36, "y": 8},
        ],
    }


def busy_bar(rgb=None, text=None, notify=True):
    """Fill the bar's front display with rgb and text. rgb None clears."""
    if not BUSY_URL:
        return
    url = BUSY_URL.rstrip("/") + "/display/draw"
    headers = {"Content-Type": "application/json"}
    if BUSY_TOKEN:
        headers["x-api-token"] = BUSY_TOKEN
    if rgb:
        req = urllib.request.Request(
            url,
            json.dumps(_draw_payload(
                rgb, text or dt.datetime.now().strftime("%b %d"),
                notify)).encode(),
            headers)
    else:
        req = urllib.request.Request(
            url + "?application_name=meeting_hue", headers=headers,
            method="DELETE")
    try:
        urllib.request.urlopen(req, timeout=2).close()
    except Exception as exc:
        print(f"  ! busy bar: {exc}", file=sys.stderr)


def log_call(started, ended, label):
    new = not os.path.exists(LOG_PATH)
    try:
        with open(LOG_PATH, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["date", "start", "end", "colour", "note"])
            w.writerow([started.strftime("%Y-%m-%d"),
                        started.strftime("%H:%M"),
                        ended.strftime("%H:%M"), label, ""])
    except Exception as exc:
        print(f"  ! could not write log: {exc}", file=sys.stderr)


# ---------------------------------------------------------------------------
# MODES
# ---------------------------------------------------------------------------

async def do_discover():
    print("Broadcasting for WiZ bulbs (be on the same WiFi as they are)...")
    found = await discovery.discover_lights(broadcast_space="255.255.255.255")
    if not found:
        print("None found. Check the bulbs are powered and on this network.")
        return
    for b in found:
        print(f"  {b.ip}    mac {getattr(b, 'mac', '?')}")
    print("\nPaste the ones you want into BULB_IPS at the top of this file.")


async def do_test():
    print("Cycling the palette, 3s each. Watch the bulb and delete any pair")
    print("you cannot tell apart in your actual room.\n")
    for name, rgb in PALETTE:
        print(f"  {name}")
        await set_colour(rgb, FULL_BRIGHTNESS)
        await asyncio.sleep(3)
    await set_idle()
    print("\nBack to idle white.")


def do_devices():
    """Every camera record Windows holds. Run this when the light is stuck on:
    whatever shows IN USE is what is holding your camera open."""
    rows = sorted(_records(), key=lambda r: (not r[1], r[0].lower()))
    if not rows:
        print("No camera records found.")
        return
    for app, in_use, start, stop in rows:
        name = app if len(app) <= 70 else "..." + app[-67:]
        print(f" {'IN USE' if in_use else '      '}  {name}")
        print(f"          start {start or '-'}   stop {stop or '-'}")
    print("\nAnything marked IN USE while you are not on a call is either a")
    print("background app or a stale record left by a crash. A reboot clears")
    print("stale ones.")


async def run():
    on = False
    started_at = None
    label = None
    off_since = None
    rgb = None
    bar_text = None

    await set_idle()
    print(f"Running. Log: {LOG_PATH}\nCtrl-C to stop.\n")

    while True:
        now = dt.datetime.now()
        live = camera_on()

        if live and not on:
            label, rgb, dimming = next_colour()
            await set_colour(rgb, dimming)
            bar_text = _elapsed(now, now)
            busy_bar(rgb, bar_text)
            on, started_at, off_since = True, now, None
            print(f"{now:%H:%M}  ON   {label}")

        elif live and on:
            off_since = None
            if _elapsed(started_at, now) != bar_text:
                bar_text = _elapsed(started_at, now)
                busy_bar(rgb, bar_text, notify=False)

        elif not live and on:
            if off_since is None:
                off_since = now
            elif (now - off_since).total_seconds() >= OFF_GRACE_SECONDS:
                await set_idle()
                log_call(started_at, off_since, label)
                mins = int((off_since - started_at).total_seconds() // 60)
                print(f"{now:%H:%M}  OFF  {label}  ({mins} min)")
                on, started_at, label, off_since = False, None, None, None

        await asyncio.sleep(POLL_SECONDS)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--discover", action="store_true", help="find bulb IPs and exit")
    ap.add_argument("--test", action="store_true", help="cycle the palette and exit")
    ap.add_argument("--devices", action="store_true", help="dump camera records and exit")
    args = ap.parse_args()

    if args.discover:
        asyncio.run(do_discover())
    elif args.test:
        asyncio.run(do_test())
    elif args.devices:
        do_devices()
    else:
        try:
            asyncio.run(run())
        except KeyboardInterrupt:
            print("\nStopping, restoring idle white.")
            asyncio.run(set_idle())


if __name__ == "__main__":
    main()
