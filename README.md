# Gesture Spell Casting System
### Real-time finger-count spell casting with webcam tracking and cinematic VFX

Turn hand poses into spells using a two-step command pattern: hold a prep finger count, then switch to a trigger count. The system tracks one hand in real time, debounces gestures, drives a cast state machine, and renders layered particle-based effects on top of the live camera feed.

## Table of Contents
| # | Section |
|---|---------|
| 1 | Title and Subtitle |
| 2 | Intro Paragraph |
| 3 | Table of Contents |
| 4 | Features |
| 5 | Tech Stack and Prerequisites |
| 6 | Diagram |
| 7 | Project Structure |
| 8 | User Instructions |
| 9 | Developer Instructions |
| 10 | Contributor Expectations |
| 11 | Known Issues |
| 12 | Made With 💗 by BlaZe |

## Features
| Area | What It Does |
|------|--------------|
| Finger-count commands | Supports FIST, ONE, TWO, THREE, FOUR, PALM labels |
| Sequence casting | Prep -> trigger flow with timing gates and cooldown |
| Spell library | 9 spells with distinct visuals and behavior |
| Real-time rendering | Glow, rings, beams, slashes, particles, screen flash/shake |
| Performance mode | Optimized OpenCV path and single-hand tracking |
| HUD feedback | Shows gesture, state, FPS, charge, and command hints |

## Tech Stack and Prerequisites
| Category | Details |
|----------|---------|
| Language | Python 3.10+ |
| Vision | MediaPipe (hand landmarks) |
| Rendering | OpenCV |
| Math/Data | NumPy |
| Optional backend | DirectShow on Windows (`USE_DSHOW=True`) |
| Hardware | Webcam (720p or above recommended) |

Install and run:

```bash
pip install -r requirements.txt
python main.py
```

## Diagram
```mermaid
flowchart LR
          A[Webcam Frame] --> B[HandTracker<br/>MediaPipe landmarks + smoothing]
          B --> C[GestureDetector<br/>finger states -> count labels]
          C --> D[SpellCaster State Machine]
          D -->|IDLE -> PREPPING -> READY -> CASTING -> COOLDOWN| E[Spell Events]
          A --> F[Renderer]
          E --> F
          B --> G[Palm Center / Trajectory]
          G --> F
          H[ParticleSystem<br/>burst/ring/stream/orbit] --> F
          F --> I[Composited Frame + HUD]
          I --> J[Display Window]

          subgraph Commands
               K[FIST->PALM]
               L[ONE->PALM]
               M[TWO->PALM]
               N[THREE->PALM]
               O[FOUR->PALM]
               P[PALM->FIST]
               Q[THREE->FIST]
               R[ONE->FOUR]
               S[TWO->FIST]
          end
          K --> D
          L --> D
          M --> D
          N --> D
          O --> D
          P --> D
          Q --> D
          R --> D
          S --> D
```

## Project Structure
| Path | Purpose |
|------|---------|
| `main.py` | App loop, camera setup, module orchestration |
| `config.py` | Thresholds, command map, colors, rendering constants |
| `hand_tracker.py` | Hand landmark extraction and smoothing |
| `gesture_detector.py` | Finger-state to count-label classification |
| `spell_caster.py` | Sequence state machine and spell event generation |
| `renderer.py` | Spell visuals, HUD, frame compositing |
| `particles.py` | Particle physics and spawn patterns |
| `motion_analyzer.py` | Trajectory utilities (legacy/support module) |
| `requirements.txt` | Python dependencies |

## User Instructions
### Controls
| Key | Action |
|-----|--------|
| `q` or `ESC` | Quit |
| `r` | Reset detector/caster state |
| `d` | Toggle skeleton overlay |

### Spell Commands
| Prep | Trigger | Spell |
|------|---------|-------|
| FIST | PALM | FIREBALL |
| ONE | PALM | LANCE |
| TWO | PALM | RASENGAN |
| THREE | PALM | STORM |
| FOUR | PALM | FROST_NOVA |
| PALM | FIST | METEOR |
| THREE | FIST | VOID_PULSE |
| ONE | FOUR | PHASE_SLASH |
| TWO | FIST | ARCANE_BURST |

### Casting Flow
1. Hold prep gesture until charge fills.
2. Switch to trigger gesture before timeout.
3. Spell casts and enters cooldown.

## Developer Instructions
| Task | Command / Action |
|------|------------------|
| Setup venv | `python -m venv ../venv` |
| Activate (PowerShell) | `..\venv\Scripts\Activate.ps1` |
| Install deps | `pip install -r requirements.txt` |
| Run app | `python main.py` |
| Tune spell size | Edit `SPELL_SIZE_SCALE` in `config.py` |
| Tune command timing | Edit `SEQUENCE_PREP_TIME`, `SEQUENCE_TRANSITION_WINDOW`, `COOLDOWN_DURATION` |

Development notes:
| Topic | Guidance |
|-------|----------|
| Rendering safety | Clamp thickness/radius values to avoid OpenCV assertion failures |
| Gesture reliability | Keep debounce low enough for responsiveness, high enough for stability |
| Performance | Keep `MP_MODEL_COMPLEXITY=0` and single-hand tracking for stable FPS |

## Contributor Expectations
| Expectation | Standard |
|------------|----------|
| Keep behavior coherent | Any new command must map to a unique visible effect |
| Maintain performance | Avoid expensive full-frame operations each frame |
| Validate changes | Run quick startup + spell render smoke tests before PR |
| Update docs | Reflect new commands/effects in this README |
| Keep style consistent | Use readable function names and concise comments |

## Known Issues
| Issue | Status / Workaround |
|------|----------------------|
| MediaPipe warning logs at startup | Benign in current setup; can be ignored if tracking is stable |
| Webcam may not honor requested resolution | Hardware/driver dependent; app prints actual dimensions at startup |
| Fast gesture transitions can be missed in poor lighting | Improve lighting or increase transition window in `config.py` |
| Very high spell size can clip near frame edges | Reduce `SPELL_SIZE_SCALE` if needed |

## Made With 💗 by BlaZe
