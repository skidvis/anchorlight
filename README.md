# meeting-hue

Every video call gets its own light colour, as a memory anchor.

When your webcam turns on, a WiZ smart bulb takes the next colour in a 24-state
rotation. When the camera turns off, the bulb goes dark. Every call is logged
with its start time, end time, and colour.

Windows 10/11. One dependency.

---

## Why

If you work from home and spend your day in back-to-back video calls, the
meetings blur together. Part of the reason is that they are perceptually
identical: same room, same chair, same rectangle of faces, same light. There is
nothing to tell one Tuesday afternoon apart from another.

Memory research on context-dependent recall — the classic study is Godden &
Baddeley (1975), where divers who learned word lists underwater recalled them
better underwater — suggests that environmental cues present during encoding
help retrieval. Giving each call a distinct visual context is a cheap way to
manufacture that cue where none exists naturally.

This is a small intervention, not a magic trick. The effect is real but modest,
and it works best when the cue is **reinstated at recall**, which a light you
saw three weeks ago will not do by itself. That is what the CSV log is for: when
you are trying to remember a meeting, looking up "that one was magenta" brings
the room back with it. The light alone is half the system.

---

## Requirements

- Windows 10 or 11
- Python 3.8+
- One or more [WiZ](https://www.wizconnected.com/) colour bulbs on the same
  network as your PC
- `pip install pywizlight`

No hub, no cloud account, no API key. WiZ bulbs accept JSON over UDP on the
local network (port 38899), so this talks to them directly and keeps working
regardless of what happens to anyone's cloud service.

---

## Setup

```bash
pip install pywizlight
python meeting_hue.py --discover     # find your bulbs' IP addresses
```

Paste the IP into `BULB_IPS` at the top of `meeting_hue.py`, then:

```bash
python meeting_hue.py --test         # cycle all 12 colours, ~36 seconds
python meeting_hue.py                # run
```

Run `--test` before you rely on it. It confirms the bulb is reachable, and more
importantly it shows you all twelve hues on *your* lamp against *your* wall. If
two of them look the same in your room, delete one from `PALETTE`.

**Give your bulb a static IP** (a DHCP reservation in your router) or it will
eventually move and the script will silently stop working.

### Where to put the lamp

Out of camera frame, but in your peripheral vision. A bulb pointed at your face
will make you look like you are broadcasting from a nightclub. Behind the
monitor, bouncing off a wall, works well.

---

## Running at startup

`meeting_hue_startup.vbs` launches the script hidden at login and appends its
output to `meeting_hue.log`.

1. Keep the `.vbs` in the same folder as `meeting_hue.py`.
2. Press <kbd>Win</kbd>+<kbd>R</kbd>, type `shell:startup`, press Enter.
3. Put a **shortcut** to the `.vbs` in that folder.

It waits 20 seconds before starting, because at login Windows shows your desktop
before WiFi is actually up, and the script's first action is to talk to the bulb.

To stop it: Task Manager → Details → end `python.exe`. This skips cleanup, so
the bulb stays whatever colour it was; switch it off in the WiZ app.

If you want it to restart automatically after a crash, use Task Scheduler
instead of the Startup folder.

---

## Configuration

All at the top of `meeting_hue.py`.

| Setting | Default | What it does |
| --- | --- | --- |
| `BULB_IPS` | — | One or more bulb IPs, all driven together |
| `POLL_SECONDS` | `1` | How often to check the camera. A registry read is microseconds, so this is effectively free |
| `OFF_GRACE_SECONDS` | `5` | How long the camera must stay off before the call ends. Debounce only — set to `0` for literal behaviour |
| `IDLE_DIMMING` | `0` | `0` switches the bulb off between calls; `1`–`100` gives dim warm white instead |
| `IDLE_KELVIN` | `2700` | Colour temperature of the idle white, if `IDLE_DIMMING > 0` |
| `LOG_PATH` | `~\meeting_colors.csv` | Where calls get logged |

`OFF_GRACE_SECONDS`, not `POLL_SECONDS`, is what determines how fast the light
goes dark — total delay is roughly the two added together. Turning **on** has no
grace period and happens within one poll.

### The palette

Twelve colours, each available bright or dim, for 24 states before anything
repeats. At four calls a day that is six days.

The colours are hand-picked rather than evenly spaced around a hue wheel. An
even spread sounds more elegant and is much worse in practice: it produces
neighbouring colours nobody can tell apart, plus several that RGB bulbs render
as muddy grey-green. Discriminability is the entire point, so the list is
tuned for it.

Brightness is a deliberate second dimension. Twelve hues is roughly where people
stop reliably distinguishing colours; adding a bright/dim tier doubles the space
rather than adding to it.

---

## Commands

| Command | Purpose |
| --- | --- |
| `python meeting_hue.py` | Run |
| `python meeting_hue.py --discover` | Find WiZ bulbs on the network |
| `python meeting_hue.py --test` | Cycle the palette so you can see the colours |
| `python meeting_hue.py --devices` | Dump every camera record Windows holds |

---

## How camera detection works

Windows records camera use per application under:

```
HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam
```

Each app has `LastUsedTimeStart` and `LastUsedTimeStop` as FILETIME values.
While an app holds the camera, `LastUsedTimeStop` stays `0`. Polling for that is
the whole detection mechanism — no drivers, no hooks, no admin rights.

Any app counts. There is no allowlist, so OBS or the Camera app will trigger it
the same as Zoom.

**The microphone is deliberately not used.** It looks like a better signal
because it catches camera-off meetings, but many apps — Teams especially — hold
the mic open for hours simply because they are running, which makes it useless
for detecting when a call *ends*. The camera gets released cleanly.

---

## Troubleshooting

**The light never turns off.**
Run `--devices` while you are not on a call. Anything marked `IN USE` is holding
your camera. Usually it is a background app, or a stale record left behind by an
app that crashed mid-call — you can tell them apart by the start timestamp. A
reboot clears stale records.

**The light never turns on.**
Some apps bypass the Windows privacy framework and will not appear in the
registry at all. Run `--devices` during a call to check whether yours registers.

**Nothing found by `--discover`.**
The bulb and the PC must be on the same subnet, with client isolation off. Guest
networks will not work. If your bulb is on `192.168.86.x` you are probably on
Google/Nest WiFi, which is worth checking for device isolation settings.

**One call produced two colours.**
Camera flicker split it. Raise `OFF_GRACE_SECONDS`.

**Two colours look identical in my room.**
Wall colour and lampshade material shift things a lot. Delete one of them from
`PALETTE`; the rotation shrinks automatically.

---

## Limitations

- Windows only. macOS detection is possible via `log stream` predicates on
  `com.apple.UVCExtension`, but is not implemented here.
- Camera-off meetings produce no light at all.
- Rotation means a recurring meeting gets a *different* colour each week. An
  earlier version read the meeting name from the conferencing app's window title
  and hashed it, giving recurring meetings a stable colour — that was dropped as
  not worth the complexity, since window titles are unreliable and often
  generic. If you want it back, the approach is: hash the cleaned window title
  into the palette, fall back to rotation when the title is uninformative.
- Killing the process leaves the bulb in whatever state it was in.

---

## Licence

MIT.
