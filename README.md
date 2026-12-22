# Smaller Magic

A small, toy recreation of the "Small Magic" idea, kept intentionally minimal: a rune-drawing,
room-based dungeon exploration demo where a little mage fights monsters with **hand gestures**
captured by your webcam (MediaPipe + OpenCV) and unlocks doors and chests by **drawing runes in
the air** with the index finger.

No image or audio assets are used: all visuals are drawn procedurally with pygame primitives and
all sound effects are synthesized with numpy at startup.

## Features

- 8-room dungeon laid out on a 2 x 4 grid: exploration, ladders, one-way platforms, elemental
  obstacles, rune-locked doors and rune-locked chests, optional healing spring room
- Room locks: every exit (doors, portals, floor hatches) is sealed while monsters in the current
  room are alive; all exits reopen once the room is cleared
- Cleared rooms stay cleared: defeated monsters never respawn when you come back
- 6 spells, each cast with a unique **prep -> release** gesture combo; every spell auto-targets
  the nearest enemy (or the nearest obstacle it can affect)
- 3 new spells hidden in rune chests: Water Jet, Fire Rocket and Frost
- Runes drawn in the air with the index finger: **Triangle**, **Circle**, **Zigzag**; press `F`
  near a rune seal to enter rune mode, then draw and lower your hand to submit
- Elemental counters: Fire burns vines, Water Jet extinguishes flame walls and softens clay
  golems, Lightning shatters hardened clay golems, Fire Rocket breaks cracked walls, Frost freezes
  a magma pool into a walkable ice bridge
- Minimap in the bottom-right HUD dock showing room layout, connections, visited rooms, current
  position, unopened chests and the boss room
- Codex (`C` / `Tab`) that records discovered spells, monsters and obstacles with their counters
- Boss fight against the Slime King (enrages at 50% HP, acid shots, stomps, minions)
- Death sends you back to the entrance with full HP while keeping all progress (spells, opened
  chests, unlocked doors, destroyed obstacles, frozen pools, codex)
- Keyboard fallback for everything: `1`-`6` cast spells, `7`/`8`/`9` simulate drawing runes
- Windows IME keys are explicitly detached on startup so Chinese input methods cannot swallow keys

## Spells

| Prep -> Release        | Spell       | Cooldown | Effect                                              |
|------------------------|-------------|----------|-----------------------------------------------------|
| Fist -> Scissors       | Fireball    | 1.0 s    | Homing blast, 34 direct + splash; burns vines       |
| Fist -> Open palm      | Lightning   | 2.8 s    | Instant chain lightning, up to 4 targets, 26 each   |
| Fist -> Index finger   | Missile     | 1.6 s    | 3 homing missiles, 16 each                          |
| Scissors -> Open palm  | Water Jet   | 1.6 s    | Piercing wave, 40; extinguishes Flame Wall, softens Clay Golem |
| Index finger -> Scissors | Fire Rocket | 2.2 s  | Big splash explosion, 70 + 38; breaks Cracked Wall  |
| Open palm -> Index finger | Frost    | 1.8 s    | Cone burst, 20 + chills enemies; freezes Magma Pool |

Casting rules: hold a prep gesture to arm it, then switch to the matching release gesture.
After a cast, change gesture again to arm the next prep, or keep holding the release pose for
0.6 s to ready it as the next prep. Losing the hand for ~0.35 s cancels READY.

## Runes

Stand near a rune-locked door or chest and press `F` (rune mode suppresses spell casting). Nothing
is recorded until you start a drawing session:

- **Air drawing**: hold `Space` to start collecting your index fingertip, trace the shape shown on
  the seal, then release `Space` to submit (cancelling mid-stroke emits nothing).
- **Mouse drawing** (works with or without a camera): hold the left mouse button on the drawing
  pad, drag to trace the rune, release to submit.

The fingertip stream is lightly smoothed and sampled densely, and the pad preview auto-centres and
auto-scales your stroke, so it does not matter where in the camera frame you draw. The pad shows a
ghost of the required rune, your live stroke and the judgement result. Fallback keys `7`/`8`/`9`
submit Triangle / Circle / Zigzag instantly.

| Rune     | Shape          | Fallback key |
|----------|----------------|--------------|
| Triangle | closed triangle| `7`          |
| Circle   | closed circle  | `8`          |
| Zigzag   | Z-shaped stroke| `9`          |

## Dungeon layout and progression

```
row 0:  Sealed Study (0,0)  --  Rune Vault (1,0)  --  Broken Gallery (2,0)  --  Slime King's Lair (3,0)
                                      |                       |
row 1:  Entrance Hall (0,1) --  Overgrown Hall (1,1) --  Furnace Room (2,1) --  Sunken Cellar (3,1)
```

Progression (no deadlock: every gate can be opened with what you already have):

1. **Entrance Hall** -> east to **Overgrown Hall**.
2. **Overgrown Hall**: burn Thorn Vines with Fireball to open the east door; climb the ladder and
   take the upper portal to the **Rune Vault**.
3. **Rune Vault**: draw Circle at the chest for **Water Jet**. Optional: the west door (Triangle)
   leads to the **Sealed Study** with a reusable healing spring.
4. **Broken Gallery**: dodge/shatter the Clay Golem (Lightning or Water Jet), extinguish the
   Flame Wall with Water Jet, climb to the chest and draw Zigzag for **Fire Rocket**.
5. **Furnace Room** (via ladder from Overgrown, or the hatch from the gallery): break the Cracked
   Wall with Fire Rocket, enter the **Sunken Cellar**.
6. **Sunken Cellar**: draw Triangle at the chest for **Frost**.
7. Back in **Broken Gallery**: freeze the Magma Pool with Frost, cross the ice bridge, draw
   Triangle to break the boss seal and enter the **Slime King's Lair**.

| Obstacle      | Blocking? | Countered by                     |
|---------------|-----------|----------------------------------|
| Thorn Vines   | yes       | Fireball, Fire Rocket            |
| Flame Wall    | yes       | Water Jet                        |
| Cracked Wall  | yes       | Fire Rocket (explosions only)    |
| Magma Pool    | hazard    | Frost (freezes a walkable bridge)|
| Clay Golem    | enemy     | Lightning (shatters), Water Jet (softens; immune to Fire / Arcane while hardened) |
| Rune Seal     | yes       | Draw the matching rune in F mode |

## Controls

| Input                              | Action                                          |
|------------------------------------|-------------------------------------------------|
| A / D or Left / Right              | Move                                            |
| W / Up                             | Jump (also climb ladders when touching one)     |
| S / Down                           | Crouch on ground, fast-fall in air, drop through one-way platforms, descend ladders from a ledge, enter floor hatches |
| Space                              | Jump / hop off a ladder (in rune mode: hold to draw the rune, release to submit) |
| Left mouse button on rune pad      | Hold and drag to draw the rune with the mouse, release to submit |
| F                                  | Toggle rune mode near a rune seal (ESC cancels) |
| C / Tab                            | Open / close the codex (pauses the game)        |
| 1 - 6                              | Keyboard fallback cast (Fireball, Lightning, Missile, Water Jet, Fire Rocket, Frost) |
| 7 / 8 / 9                          | Keyboard fallback runes (Triangle, Circle, Zigzag) |
| R or Enter (victory screen)        | Play again                                      |
| ESC                                | Close codex / cancel rune mode / quit           |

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

Optional arguments: `--no-camera` (disable gestures; cast with 1-6 and simulate runes with 7-9),
`--camera N` (camera index), `--mute` (no sound).

On first launch `assets/models/hand_landmarker.task` (~7.8 MB) is downloaded automatically from
Google Storage if it is missing; the model file is git-ignored.

## Project layout

- `main.py` - entry point: window, menu / playing / victory states, keyboard and gesture input, codex pause
- `gesture.py` - camera capture + MediaPipe hand landmarker + prep/release combo FSM + `RuneTracer` (hold-to-draw sessions with fingertip smoothing)
- `rune.py` - rune templates and stroke recognizer (resample, per-axis normalise, rotation search, trimmed cyclic distance)
- `rooms.py` - static data: spells, runes, codex entries, enemy/obstacle stats and the 8 room layouts
- `game.py` - gameplay simulation: player physics (platforms, ladders), rooms/doors/chests, six spells, elemental damage, codex progress, respawn
- `render.py` - all drawing: procedural scene, room decor, effects, HUD dock with camera PiP and minimap, rune pad, codex, menu and victory screens
- `audio.py` - procedural sound effects built from numpy waveforms
- `run.bat` - one-click Windows launcher

## Troubleshooting

- **Keys not responding**: the game detaches the IME automatically (`main._disable_ime()`). If keys
  still misbehave, switch your input method to English mode.
- **Camera unavailable / no hand detected**: make sure no other application holds the webcam, keep
  your hand well lit and inside the frame. Keys 1-6 and 7-9 keep the whole demo completable.
- **Gesture feels slow or misfires**: tune the finger-extension ratio (`1.12`) in `finger_flags()`
  or the timings in `STABLE_TIME` / `HOLD_REARM` inside `gesture.py`.
- **Rune not recognized**: draw larger and slower while holding `Space`, and keep the middle finger
  curled (air tracing uses the index fingertip only), or simply hold the left mouse button and draw
  on the pad. Recognition thresholds live at the top of `rune.py` (`ACCEPT_SCORE`, `ACCEPT_MARGIN`).
- **"sound disabled" message**: no usable audio device; the game runs muted.
