"""
config.py — Central configuration for the Hologram Spell Casting System.
All tunable thresholds, colors, constants, and spell definitions live here.
"""

# ─────────────────────────── Camera ───────────────────────────
CAMERA_INDEX = 0
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
TARGET_FPS = 30
USE_DSHOW = True                 # Use DirectShow backend on Windows (GPU decode)

# ─────────────────────────── MediaPipe ────────────────────────
MP_MODEL_COMPLEXITY = 0          # 0 = lite (fastest), 1 = full
MP_MAX_HANDS = 1                 # Single hand = fastest
MP_MIN_DETECTION_CONFIDENCE = 0.6
MP_MIN_TRACKING_CONFIDENCE = 0.5
MP_CONFIDENCE_GATE = 0.45

# ─────────────────────────── Smoothing ────────────────────────
EMA_ALPHA = 0.5

# ─────────────────────────── Trajectory ───────────────────────
TRAJECTORY_BUFFER_SIZE = 60

# ─────────────────────────── Motion Detection ─────────────────
CIRCLE_MIN_POINTS = 18
CIRCLE_MAX_RESIDUAL = 38.0
CIRCLE_MIN_SWEEP_DEG = 210
SWIPE_MIN_POINTS = 7
SWIPE_MIN_DISTANCE = 90
SWIPE_MAX_PERP_VARIANCE = 55
ZIGZAG_MIN_REVERSALS = 2
ZIGZAG_MIN_AMPLITUDE = 28

# ─────────────────────────── Gesture ──────────────────────────
DEBOUNCE_FRAMES = 3
FINGER_TIPS = [8, 12, 16, 20]
FINGER_PIPS = [6, 10, 14, 18]
PALM_INDICES = [0, 5, 9, 13, 17]

# Static gesture labels are now finger-count based:
# FIST(0), ONE(1), TWO(2), THREE(3), FOUR(4), PALM(5)
GESTURE_MAP = {
    (0, 0, 0, 0, 0): "FIST",
    (1, 1, 1, 1, 1): "PALM",
}

# ─────────────────────────── Gesture Sequences ────────────────
# Finger-count command system: hold prep count, then open PALM to cast.
# (prep_gesture, trigger_gesture) → spell name
SEQUENCE_MAP = {
    ("FIST",  "PALM"): "FIREBALL",   # 0 -> 5
    ("ONE",   "PALM"): "LANCE",      # 1 -> 5
    ("TWO",   "PALM"): "RASENGAN",   # 2 -> 5
    ("THREE", "PALM"): "STORM",      # 3 -> 5
    ("FOUR",  "PALM"): "FROST_NOVA", # 4 -> 5
    ("PALM",  "FIST"): "METEOR",      # 5 -> 0
    ("THREE", "FIST"): "VOID_PULSE",  # 3 -> 0
    ("ONE",   "FOUR"): "PHASE_SLASH", # 1 -> 4
    ("TWO",   "FIST"): "ARCANE_BURST",# 2 -> 0
}

# How long the prep gesture must be held before switching (seconds)
SEQUENCE_PREP_TIME = 0.4
# How quickly the transition must happen (seconds)
SEQUENCE_TRANSITION_WINDOW = 0.8
# Cooldown between casts
COOLDOWN_DURATION = 1.0

# ─────────────────────────── Colors (BGR) ─────────────────────
COLOR_BEAR = {
    "body":   (80, 140, 200),    # warm brown
    "dark":   (40, 80, 130),     # dark brown
    "eye":    (20, 20, 20),      # black
    "glow":   (100, 180, 255),   # golden glow
}

COLOR_RASENGAN = {
    "core":   (255, 255, 255),   # white center
    "inner":  (255, 220, 150),   # light blue
    "mid":    (255, 180, 80),    # blue
    "outer":  (255, 130, 30),    # deep blue
    "glow":   (200, 100, 20),    # blue glow
}

COLOR_FIREBALL = {
    "core":   (100, 255, 255),   # bright yellow
    "inner":  (50, 200, 255),    # orange
    "mid":    (30, 130, 255),    # deep orange
    "outer":  (15, 60, 200),     # red
    "glow":   (0, 40, 150),      # dark red glow
}

COLOR_SHIELD = {
    "edge":   (255, 240, 120),
    "inner":  (255, 170, 70),
    "glow":   (220, 120, 40),
}

COLOR_STORM = {
    "bolt":   (255, 255, 220),
    "glow":   (255, 180, 80),
    "ring":   (255, 220, 140),
}

COLOR_LANCE = {
    "core":   (255, 255, 255),
    "beam":   (130, 255, 180),
    "glow":   (80, 220, 120),
}

COLOR_FROST = {
    "ring":   (255, 220, 180),
    "core":   (255, 250, 230),
    "glow":   (220, 190, 140),
}

COLOR_METEOR = {
    "core":   (120, 255, 255),
    "rock":   (70, 120, 200),
    "trail":  (60, 180, 255),
    "glow":   (40, 100, 220),
}

COLOR_VOID = {
    "edge":   (210, 120, 200),
    "core":   (35, 20, 35),
    "ring":   (180, 100, 170),
    "spark":  (240, 160, 220),
}

COLOR_ARCANE = {
    "ring":   (255, 210, 140),
    "glyph":  (255, 245, 210),
    "beam":   (210, 230, 255),
    "glow":   (160, 170, 255),
}

COLOR_PHASE = {
    "slash":  (255, 240, 210),
    "trail":  (230, 190, 255),
    "glow":   (180, 120, 230),
}

# HUD / UI
COLOR_TRAIL = (255, 180, 50)
COLOR_HUD_ACCENT = (0, 255, 200)
COLOR_CHARGE_RING = (0, 200, 255)

# ─────────────────────────── Rendering ────────────────────────
TRAIL_MAX_POINTS = 15
TRAIL_MAX_THICKNESS = 3
PARTICLE_MAX_COUNT = 120
PULSE_FREQUENCY = 6.0
PULSE_AMPLITUDE = 0.15
SPELL_EFFECT_DURATION = 2.5      # How long the summoned thing stays visible
SPELL_SIZE_SCALE = 3          # Global size multiplier for all spell geometry
FPS_DISPLAY_SMOOTHING = 0.9
HUD_MARGIN = 20
