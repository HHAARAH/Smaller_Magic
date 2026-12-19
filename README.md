# Smaller Magic

A small, toy recreation of the "Small Magic" idea: a single-screen 2D side-scrolling arena demo
where a little mage fights waves of monsters. Movement is on the keyboard, spells are cast with
**hand gestures** captured by your webcam (MediaPipe + OpenCV), and every spell auto-targets the
nearest enemy.

No image or audio assets are used: all visuals are drawn procedurally with pygame primitives and
all sound effects are synthesized with numpy at startup.

## Features

- Camera hand tracking on a worker thread (MediaPipe Hand Landmarker, VIDEO mode)
- Debounced gesture state machine: Fist = READY, then switch to Scissors / Open palm / Index finger
  to cast Fireball / Lightning / Missile
- Auto-targeting spells with cooldowns: splash-damage fireball, chain lightning (up to 4 targets),
  triple homing missiles
- 3 waves of slimes and bats plus the final boss "Slime King" (enrages at 50% HP, acid shots, minions)
- Keyboard controls (WASD or arrow keys) and keyboard fallback casting (1 / 2 / 3)
- Synthesized sound effects, particles, screen shake, camera picture-in-picture with skeleton overlay
- Windows IME keys are explicitly detached on startup so Chinese input methods cannot swallow game keys

## Gestures

| Gesture sequence     | Spell     | Behavior                                          |
|----------------------|-----------|---------------------------------------------------|
| Fist (hold)          | READY     | Staff glows gold, nearest enemy gets a reticle    |
| Fist -> Scissors     | Fireball  | Fast homing blast, 34 direct damage + splash      |
| Fist -> Open palm    | Lightning | Instant chain lightning, up to 4 targets, 26 each |
| Fist -> Index finger | Missile   | 3 homing missiles, 16 damage each                 |

Return to a fist after each cast to re-arm. Losing the hand for ~0.35 s cancels READY.

## Controls

| Input                       | Action                                              |
|-----------------------------|-----------------------------------------------------|
| A / D or Left / Right       | Move                                                |
| W / Up / Space              | Jump                                                |
| S / Down                    | Crouch (fast-fall while airborne)                   |
| 1 / 2 / 3                   | Keyboard fallback cast (Fireball / Lightning / Missile) |
| R or Enter (result screen)  | Play again                                          |
| ESC                         | Quit                                                |

## Requirements

- Windows 10/11, Python 3.10+ (tested with 3.13), a webcam, a speaker (optional)
- Dependencies (see `requirements.txt`): mediapipe, opencv-contrib-python, numpy, pygame-ce

## Quick start

Double-click `run.bat`. On first run it creates `.venv`, installs the requirements and launches the game.

Or manually:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Optional arguments: `--no-camera` (disable gestures, cast with 1/2/3 only), `--camera N` (camera index),
`--mute` (no sound).

On first launch `assets/models/hand_landmarker.task` (~7.8 MB) is downloaded automatically from
Google Storage if it is missing; the model file is git-ignored.

## Project layout

- `main.py` - entry point: window, menu / playing / win / lose state machine, keyboard and gesture input
- `gesture.py` - camera capture + MediaPipe hand landmarker + gesture classifier + debounced FSM
- `game.py` - pure gameplay simulation: player, skills, enemies, waves, projectiles, effect state
- `render.py` - all drawing: procedural scene, characters, HUD, camera PiP, menu and result screens
- `audio.py` - procedural sound effects built from numpy waveforms
- `run.bat` - one-click Windows launcher

## Troubleshooting

- **Keys not responding**: the game detaches the IME automatically (`main._disable_ime()`). If keys
  still misbehave, switch your input method to English mode.
- **Camera unavailable / no hand detected**: make sure no other application holds the webcam, keep
  your hand well lit and inside the frame. Keys 1/2/3 keep working as a fallback.
- **Gesture misfires or feels slow**: tune the finger-extension ratio (`1.12`) in
  `classify_landmarks()` or the timings in `STABLE_TIME` inside `gesture.py`.
- **"sound disabled" message**: no usable audio device; the game runs muted.
