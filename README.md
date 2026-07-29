# anchorlight

Every video call gets its own light colour, as a memory anchor.

When your webcam turns on, a WiZ smart bulb takes the next colour in a 12-colour
rotation (24 with the optional dim tier). When the camera turns off, the bulb
goes dark. Every call is logged with its start time, end time, and colour.

Windows 10/11. One dependency.

Wiz light shown:
https://amzn.to/4g4unl9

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
- Python 3.8+, installed from [python.org](https://www.python.org/) rather than
  the Microsoft Store — Store Python cannot be launched by Task Scheduler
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

Use Task Scheduler. It runs the script directly with no script host involved —
which matters on managed machines where VBScript is blocked by policy — and it
can restart the script automatically if it crashes.

Point the task at **`meeting_hue.bat`** rather than at Python itself. The batch
file sets its own working directory and writes a log, which sidesteps the two
errors that catch nearly everyone (see [Gotchas](#task-scheduler-gotchas) below).

Task Scheduler → **Create Task** (not Create *Basic* Task):

| Tab | Setting |
| --- | --- |
| General | Leave "Run only when user is logged on" selected |
| Triggers | New → At log on → tick **Delay task for: 30 seconds** |
| Actions | New → Start a program |
| &nbsp; | Program: `C:\path\to\meeting_hue.bat` |
| &nbsp; | Arguments: *(empty)* |
| &nbsp; | Start in: *(empty)* |
| Conditions | On a laptop, untick "Start the task only if the computer is on AC power" |
| Settings | Tick "If the task fails, restart every: 1 minute" |

Log out and back in to test, then check `meeting_hue.log`.

**The 30-second delay matters.** At login Windows shows your desktop before the
network is actually up, and the script's first action is to talk to the bulb.
Increase it if your machine is slow to connect.

A console window will flash briefly at login. To suppress it, set the task to
"Run whether user is logged on or not" — but note that this runs in a session
where the script cannot see your interactive desktop, which is fine here since
it only reads the registry and talks to the network.

To stop it: `schtasks /end /tn "meeting-hue"`, or Task Manager → Details → end
`python.exe`. Either skips cleanup, so the bulb stays whatever colour it was;
switch it off in the WiZ app.

### Task Scheduler gotchas

**"The file cannot be accessed by the system"** — you pointed Program at
`C:\Users\you\AppData\Local\Microsoft\WindowsApps\python.exe`. That is not a real
executable; it is a Microsoft Store *app execution alias*, a stub that only
resolves inside an interactive shell. Task Scheduler runs outside that context
and cannot follow it. The real binary lives under `C:\Program Files\WindowsApps\`
with ACLs that usually block the scheduler too.

The durable fix is to install Python from [python.org](https://www.python.org/)
rather than the Store, tick "Add python.exe to PATH", and reinstall the
dependency against it:

```
"C:\Users\you\AppData\Local\Programs\Python\Python312\python.exe" -m pip install pywizlight
```

Store Python causes this for anything running as a scheduled task or service, so
it is worth fixing properly rather than working around.

**"The directory name is invalid"** — the **Start in** field must not be quoted.
Arguments requires quotes, Start in rejects them, even when the path contains
spaces. Using `meeting_hue.bat` avoids this entirely: leave Start in empty.

**Task runs, nothing happens** — check `meeting_hue.log`. The batch file writes a
`=== launcher started ===` line before calling Python, so an empty log means the
task never fired, while a launcher line followed by nothing means Python failed
to start. `ModuleNotFoundError: pywizlight` means it installed into a different
interpreter than the one being called; `python -m pip install pywizlight` forces
it into a specific one.

### Alternative: Startup folder

Drop a shortcut to `meeting_hue.bat` into `shell:startup`
(<kbd>Win</kbd>+<kbd>R</kbd>). Simpler, but it cannot restart on crash and gives
you no control over the login delay.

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
| `FULL_BRIGHTNESS` | `100` | Brightness of the bright tier, 0–100 |
| `DIM_BRIGHTNESS` | `70` | Brightness of the dim tier. Lower is more clearly distinct from its bright twin, but harder to see |
| `USE_DIM_TIER` | `False` | `True` adds the dim half, 24 states instead of 12 |
| `LOG_PATH` | `~\meeting_colors.csv` | Where calls get logged |

`OFF_GRACE_SECONDS`, not `POLL_SECONDS`, is what determines how fast the light
goes dark — total delay is roughly the two added together. Turning **on** has no
grace period and happens within one poll.

### The palette

Twelve colours, all at full brightness by default — three days at four calls a
day before anything repeats. Each colour is normalised so its strongest channel
hits 255, which is free brightness at the same hue.

The colours are hand-picked rather than evenly spaced around a hue wheel. An
even spread sounds more elegant and is much worse in practice: it produces
neighbouring colours nobody can tell apart, plus several that RGB bulbs render
as muddy grey-green. Discriminability is the entire point, so the list is
tuned for it.

Set `USE_DIM_TIER = True` to add a dim copy of every colour, doubling the
rotation to 24 states. Twelve hues is roughly where people stop reliably
distinguishing colours, so brightness as a second dimension multiplies the space
rather than adding to it. It is off by default because a dim saturated colour is
genuinely hard to see in a lit room.

**On brightness generally:** WiZ bulbs have separate RGB and white LEDs, and a
saturated colour only lights the RGB set — so `FULL_BRIGHTNESS = 100` is dimmer
than the same bulb showing white. That is the hardware, not a setting. If colour
mode is too dim for your room, a second bulb pointed at the same wall does more
than any value here.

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

**"Open File - Security Warning" popup, or nothing happens at login.**
Files downloaded from the internet carry a Mark-of-the-Web tag, and Windows
prompts before running them. At login that prompt appears behind everything and
silently waits, which looks exactly like the script hanging. Clear it on every
file in the folder:

```powershell
Get-ChildItem . -Recurse | Unblock-File
```

Or right-click each file → Properties → tick **Unblock** → Apply.

**Task runs but nothing happens, or the task errors.**
See [Task Scheduler gotchas](#task-scheduler-gotchas) — the two common ones are
the Microsoft Store `python.exe` alias, and quotes in the **Start in** field.

**Two copies running.**
If you started the script by hand and also have the scheduled task, both will
fight over the bulb and colours will look wrong. Check Task Manager for more than
one `python.exe`.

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
