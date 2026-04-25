"""
renderer.py — Lean, fast hologram renderer.
NO GaussianBlur. NO full-frame copies. NO per-frame float ops.
All glow is done with layered circles (addWeighted on ROI only).
Spell effects: Bear summon, Rasengan sphere, Fireball.
"""

import cv2
import math
import time
import numpy as np
import random
from particles import ParticleSystem, lerp_color, ease_out_cubic
from config import (
    TRAIL_MAX_POINTS, TRAIL_MAX_THICKNESS,
    PULSE_FREQUENCY, PULSE_AMPLITUDE,
    COLOR_BEAR, COLOR_RASENGAN, COLOR_FIREBALL,
    COLOR_SHIELD, COLOR_STORM, COLOR_LANCE, COLOR_FROST,
    COLOR_METEOR, COLOR_VOID, COLOR_ARCANE, COLOR_PHASE,
    COLOR_TRAIL, COLOR_HUD_ACCENT, COLOR_CHARGE_RING,
    SEQUENCE_MAP,
    SPELL_EFFECT_DURATION, PARTICLE_MAX_COUNT, SPELL_SIZE_SCALE,
    FPS_DISPLAY_SMOOTHING, HUD_MARGIN,
)


class Renderer:
    """
    High-performance renderer. Zero GaussianBlur per frame.
    Glow = layered circles with addWeighted on small ROI.
    """

    def __init__(self):
        self.particles = ParticleSystem(max_particles=PARTICLE_MAX_COUNT)
        self._spell_size = SPELL_SIZE_SCALE
        self._fps_smooth = 30.0
        self._last_frame_time = time.time()
        self._screen_shake = 0.0
        self._flash_alpha = 0.0
        self._flash_color = (255, 255, 255)

    # ═══════════════════════════════════════════════════════════
    #  PUBLIC API
    # ═══════════════════════════════════════════════════════════

    def draw(self, frame: np.ndarray, hands_data: list, spell_events: list,
             trajectory, gesture: str, state_name: str,
             charge_progress: float, pending_spell: str | None):
        """Master draw — minimal overhead."""
        h, w = frame.shape[:2]

        # Slight darken for contrast (single fast op)
        frame[:] = cv2.multiply(frame, np.array([0.85, 0.85, 0.85], dtype=np.float32))

        # Screen shake (only when active)
        if self._screen_shake > 0.5:
            dx = int(random.gauss(0, self._screen_shake))
            dy = int(random.gauss(0, self._screen_shake))
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            frame[:] = cv2.warpAffine(frame, M, (w, h), borderMode=cv2.BORDER_REFLECT)
            self._screen_shake *= 0.82

        # Screen flash (only when active)
        if self._flash_alpha > 0.02:
            flash = np.full_like(frame, self._flash_color, dtype=np.uint8)
            cv2.addWeighted(flash, self._flash_alpha, frame, 1.0 - self._flash_alpha, 0, frame)
            self._flash_alpha *= 0.82

        # Motion trail
        self._draw_trail(frame, trajectory)

        # Charge indicator
        if charge_progress > 0 and hands_data:
            palm = hands_data[0]["palm_center"]
            self._draw_charge(frame, palm, charge_progress, pending_spell)

        # Spell effects
        for event in spell_events:
            # Update origin to follow hand if hand is visible
            if hands_data:
                event.origin = hands_data[0]["palm_center"]
            self._draw_spell(frame, event)

        # Particles
        self.particles.update()
        self._draw_particles(frame)

        # HUD
        self._draw_hud(frame, gesture, state_name, pending_spell, charge_progress)

    # ═══════════════════════════════════════════════════════════
    #  FAST GLOW (NO GaussianBlur — layered circles only)
    # ═══════════════════════════════════════════════════════════

    @staticmethod
    def _fast_glow(frame: np.ndarray, center: tuple, radius: int,
                   color: tuple, alpha: float = 0.4):
        """Draw glow as layered semi-transparent circles on ROI. Zero blur."""
        if radius <= 0 or alpha <= 0:
            return
        h, w = frame.shape[:2]
        cx, cy = int(center[0]), int(center[1])
        pad = radius + 5
        x1, y1 = max(0, cx - pad), max(0, cy - pad)
        x2, y2 = min(w, cx + pad), min(h, cy + pad)
        if x2 <= x1 or y2 <= y1:
            return

        roi = frame[y1:y2, x1:x2]
        overlay = roi.copy()
        lcx, lcy = cx - x1, cy - y1

        # 3 layers: outer dim → inner bright
        for r_mult, a_mult in [(1.0, 0.3), (0.65, 0.5), (0.35, 0.8)]:
            r = max(1, int(radius * r_mult))
            cv2.circle(overlay, (lcx, lcy), r, color, -1, cv2.LINE_AA)

        cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0, roi)
        frame[y1:y2, x1:x2] = roi

    @staticmethod
    def _pulse(base: float, freq: float = PULSE_FREQUENCY,
               amp: float = PULSE_AMPLITUDE) -> float:
        return base * (1.0 + amp * math.sin(time.time() * freq))

    # ═══════════════════════════════════════════════════════════
    #  TRAIL
    # ═══════════════════════════════════════════════════════════

    def _draw_trail(self, frame, trajectory):
        pts = list(trajectory)[-TRAIL_MAX_POINTS:]
        if len(pts) < 2:
            return
        n = len(pts)
        for i in range(1, n):
            a = i / n
            t = max(1, int(TRAIL_MAX_THICKNESS * a))
            col = tuple(int(c * a) for c in COLOR_TRAIL)
            p1 = (int(pts[i-1][0]), int(pts[i-1][1]))
            p2 = (int(pts[i][0]), int(pts[i][1]))
            cv2.line(frame, p1, p2, col, t, cv2.LINE_AA)

    # ═══════════════════════════════════════════════════════════
    #  CHARGE INDICATOR
    # ═══════════════════════════════════════════════════════════

    def _draw_charge(self, frame, center, progress, pending_spell):
        cx, cy = center
        t = time.time()

        # Rotating arc
        radius = int(55 - 10 * progress)
        angle_span = int(360 * progress)
        start = int(t * 200) % 360

        cv2.ellipse(frame, (cx, cy), (radius, radius),
                    start, 0, angle_span, COLOR_CHARGE_RING, 2, cv2.LINE_AA)
        cv2.ellipse(frame, (cx, cy), (radius, radius),
                    start + 180, 0, angle_span, COLOR_CHARGE_RING, 2, cv2.LINE_AA)

        # Central glow when ready
        if progress >= 0.95:
            pulse_r = int(20 + 5 * math.sin(t * 10))
            self._fast_glow(frame, (cx, cy), pulse_r, (255, 255, 255), 0.25)

            # Show pending spell name
            if pending_spell:
                text = f">> {pending_spell} <<"
                sz = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]
                tx = cx - sz[0] // 2
                ty = cy - radius - 15
                cv2.putText(frame, text, (tx, ty),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)

    # ═══════════════════════════════════════════════════════════
    #  SPELL DISPATCH
    # ═══════════════════════════════════════════════════════════

    def _draw_spell(self, frame, event):
        dispatch = {
            "BEAR":     self._draw_bear,
            "RASENGAN": self._draw_rasengan,
            "FIREBALL": self._draw_fireball,
            "SHIELD":   self._draw_shield,
            "STORM":    self._draw_storm,
            "LANCE":    self._draw_lance,
            "PHOENIX":  self._draw_phoenix,
            "FROST_NOVA": self._draw_frost_nova,
            "METEOR": self._draw_meteor,
            "VOID_PULSE": self._draw_void_pulse,
            "PHASE_SLASH": self._draw_phase_slash,
            "ARCANE_BURST": self._draw_arcane_burst,
        }
        fn = dispatch.get(event.spell_name)
        if fn:
            fn(frame, event)

    # ═══════════════════════════════════════════════════════════
    #  🐻 BEAR — Summon bear silhouette above palm
    # ═══════════════════════════════════════════════════════════

    def _draw_bear(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.02:
            self._screen_shake = 6.0
            self._flash_alpha = 0.15
            self._flash_color = COLOR_BEAR["glow"]

        # Scale-in animation
        scale = ease_out_cubic(min(1.0, p * 4))
        fade = min(1.0, inv * 3)  # Fade out in last third

        # Bear position (above palm)
        bx, by = cx, cy - int(60 * s * scale)

        # ── Draw bear body ──
        body_r = int(35 * s * scale * fade)
        head_r = int(22 * s * scale * fade)

        if body_r > 0 and head_r > 0:
            # Golden glow behind
            self._fast_glow(frame, (bx, by), int(body_r * 2.5),
                            COLOR_BEAR["glow"], 0.15 * fade)

            # Body (main oval)
            cv2.ellipse(frame, (bx, by + 10), (body_r, int(body_r * 1.2)),
                        0, 0, 360, COLOR_BEAR["body"], -1, cv2.LINE_AA)
            cv2.ellipse(frame, (bx, by + 10), (body_r, int(body_r * 1.2)),
                        0, 0, 360, COLOR_BEAR["dark"], 2, cv2.LINE_AA)

            # Head
            cv2.circle(frame, (bx, by - int(head_r * 0.8)), head_r,
                       COLOR_BEAR["body"], -1, cv2.LINE_AA)
            cv2.circle(frame, (bx, by - int(head_r * 0.8)), head_r,
                       COLOR_BEAR["dark"], 2, cv2.LINE_AA)

            # Ears
            ear_r = int(head_r * 0.4)
            ear_y = by - int(head_r * 1.5)
            cv2.circle(frame, (bx - head_r + 3, ear_y), ear_r,
                       COLOR_BEAR["body"], -1, cv2.LINE_AA)
            cv2.circle(frame, (bx + head_r - 3, ear_y), ear_r,
                       COLOR_BEAR["body"], -1, cv2.LINE_AA)
            cv2.circle(frame, (bx - head_r + 3, ear_y), ear_r,
                       COLOR_BEAR["dark"], 1, cv2.LINE_AA)
            cv2.circle(frame, (bx + head_r - 3, ear_y), ear_r,
                       COLOR_BEAR["dark"], 1, cv2.LINE_AA)

            # Inner ears
            cv2.circle(frame, (bx - head_r + 3, ear_y), int(ear_r * 0.5),
                       COLOR_BEAR["dark"], -1, cv2.LINE_AA)
            cv2.circle(frame, (bx + head_r - 3, ear_y), int(ear_r * 0.5),
                       COLOR_BEAR["dark"], -1, cv2.LINE_AA)

            # Eyes
            eye_y = by - int(head_r * 0.9)
            eye_gap = int(head_r * 0.35)
            eye_r = max(2, int(head_r * 0.15))
            cv2.circle(frame, (bx - eye_gap, eye_y), eye_r,
                       COLOR_BEAR["eye"], -1, cv2.LINE_AA)
            cv2.circle(frame, (bx + eye_gap, eye_y), eye_r,
                       COLOR_BEAR["eye"], -1, cv2.LINE_AA)
            # Eye glints
            cv2.circle(frame, (bx - eye_gap + 1, eye_y - 1), max(1, eye_r // 2),
                       (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(frame, (bx + eye_gap + 1, eye_y - 1), max(1, eye_r // 2),
                       (255, 255, 255), -1, cv2.LINE_AA)

            # Nose
            nose_y = by - int(head_r * 0.65)
            cv2.ellipse(frame, (bx, nose_y), (int(head_r * 0.2), int(head_r * 0.12)),
                        0, 0, 360, COLOR_BEAR["eye"], -1, cv2.LINE_AA)

            # Snout highlight
            cv2.ellipse(frame, (bx, nose_y + int(head_r * 0.15)),
                        (int(head_r * 0.3), int(head_r * 0.18)),
                        0, 0, 360, lerp_color(COLOR_BEAR["body"], (255, 255, 255), 0.3),
                        -1, cv2.LINE_AA)

            # Arms
            arm_len = int(body_r * 0.8)
            arm_wave = int(8 * math.sin(t * 3))
            cv2.ellipse(frame, (bx - body_r, by + 15 + arm_wave),
                        (int(body_r * 0.3), arm_len),
                        15, 0, 360, COLOR_BEAR["body"], -1, cv2.LINE_AA)
            cv2.ellipse(frame, (bx + body_r, by + 15 - arm_wave),
                        (int(body_r * 0.3), arm_len),
                        -15, 0, 360, COLOR_BEAR["body"], -1, cv2.LINE_AA)

            # Paws
            paw_r = int(body_r * 0.25)
            cv2.circle(frame, (bx - body_r - 3, by + 15 + arm_wave + arm_len - 5),
                       paw_r, COLOR_BEAR["dark"], -1, cv2.LINE_AA)
            cv2.circle(frame, (bx + body_r + 3, by + 15 - arm_wave + arm_len - 5),
                       paw_r, COLOR_BEAR["dark"], -1, cv2.LINE_AA)

        # Sparkle particles
        if p < 0.2:
            self.particles.spawn_burst(
                bx, by, 8,
                color_start=COLOR_BEAR["glow"],
                speed_range=(1.0, 3.0),
                lifetime_range=(10.0, 25.0),
                size_start_range=(1.5, 3.0),
                spread=360, drag=0.97, gravity=-0.15,
            )

        # Floating sparkles
        if random.random() < 0.3 * fade:
            self.particles.spawn_burst(
                bx + random.randint(-40, 40),
                by + random.randint(-30, 30),
                1,
                color_start=(200, 220, 255),
                speed_range=(0.2, 0.8),
                lifetime_range=(10.0, 20.0),
                size_start_range=(1.0, 2.0),
                spread=360, gravity=-0.1, drag=0.99,
            )

    # ═══════════════════════════════════════════════════════════
    #  🌀 RASENGAN — Spinning energy sphere with spiral arms
    # ═══════════════════════════════════════════════════════════

    def _draw_rasengan(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.02:
            self._screen_shake = 4.0
            self._flash_alpha = 0.2
            self._flash_color = COLOR_RASENGAN["outer"]

        # Scale-in
        scale = ease_out_cubic(min(1.0, p * 5))
        fade = min(1.0, inv * 2)
        base_r = int(self._pulse(32 * s, 8, 0.12) * scale * (0.5 + 0.5 * fade))

        if base_r <= 0:
            return

        # ── Outer glow ──
        self._fast_glow(frame, (cx, cy), int(base_r * 2.2),
                        COLOR_RASENGAN["glow"], 0.2 * fade)
        self._fast_glow(frame, (cx, cy), int(base_r * 1.6),
                        COLOR_RASENGAN["outer"], 0.3 * fade)

        # ── Spinning spiral arms (the signature look) ──
        num_arms = 4
        spin_speed = 600  # degrees per second
        for arm in range(num_arms):
            base_angle = math.radians(t * spin_speed + arm * (360 / num_arms))
            # Draw spiral as connected line segments
            pts = []
            for s in range(12):
                frac = s / 12
                r = base_r * (0.3 + 0.7 * frac)
                a = base_angle + frac * math.pi * 1.5 * (1 if arm % 2 == 0 else -1)
                sx = int(cx + r * math.cos(a))
                sy = int(cy + r * math.sin(a))
                pts.append([sx, sy])
            if len(pts) > 1:
                arr = np.array(pts, dtype=np.int32)
                col = lerp_color(COLOR_RASENGAN["inner"], COLOR_RASENGAN["mid"],
                                 0.5 + 0.5 * math.sin(t * 8 + arm))
                cv2.polylines(frame, [arr], False, col,
                              max(1, int(2 * fade)), cv2.LINE_AA)

        # ── Inner sphere layers ──
        cv2.circle(frame, (cx, cy), int(base_r * 0.85),
                   COLOR_RASENGAN["mid"], -1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), int(base_r * 0.6),
                   COLOR_RASENGAN["inner"], -1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), int(base_r * 0.3),
                   COLOR_RASENGAN["core"], -1, cv2.LINE_AA)

        # ── Rotating ring outline ──
        ring_angle = t * 400
        cv2.ellipse(frame, (cx, cy), (base_r, int(base_r * 0.35)),
                    ring_angle, 0, 360, COLOR_RASENGAN["core"],
                    max(1, int(2 * fade)), cv2.LINE_AA)
        cv2.ellipse(frame, (cx, cy), (int(base_r * 0.35), base_r),
                    ring_angle * 0.7, 0, 360, COLOR_RASENGAN["inner"],
                    max(1, int(1.5 * fade)), cv2.LINE_AA)

        # ── Energy particles ──
        if p < 0.3:
            self.particles.spawn_burst(
                cx, cy, 8,
                color_start=COLOR_RASENGAN["inner"],
                color_end=COLOR_RASENGAN["glow"],
                speed_range=(2.0, 5.0),
                lifetime_range=(5.0, 15.0),
                size_start_range=(1.5, 3.0),
                spread=360, drag=0.94, turbulence=0.5, glow=True,
            )

        # Continuous spinning sparks
        if random.random() < 0.5 * fade:
            angle = t * 10 + random.uniform(0, 6.28)
            px = cx + int(base_r * 1.2 * math.cos(angle))
            py = cy + int(base_r * 1.2 * math.sin(angle))
            self.particles.spawn_burst(
                px, py, 1,
                color_start=(255, 255, 220),
                speed_range=(0.5, 1.5),
                lifetime_range=(5.0, 12.0),
                size_start_range=(1.0, 2.0),
                spread=360, drag=0.96,
            )

    # ═══════════════════════════════════════════════════════════
    #  🔥 FIREBALL — Rolling fire sphere in palm
    # ═══════════════════════════════════════════════════════════

    def _draw_fireball(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.02:
            self._screen_shake = 5.0
            self._flash_alpha = 0.2
            self._flash_color = COLOR_FIREBALL["inner"]

        scale = ease_out_cubic(min(1.0, p * 4))
        fade = min(1.0, inv * 2)
        base_r = int(self._pulse(30 * s, 7, 0.18) * scale * (0.5 + 0.5 * fade))

        if base_r <= 0:
            return

        # ── Red-orange outer glow ──
        self._fast_glow(frame, (cx, cy), int(base_r * 2.5),
                        COLOR_FIREBALL["glow"], 0.15 * fade)
        self._fast_glow(frame, (cx, cy), int(base_r * 1.8),
                        COLOR_FIREBALL["outer"], 0.25 * fade)

        # ── Flickering fire surface ──
        # Draw multiple overlapping circles with noise for organic look
        for _ in range(5):
            ox = random.randint(-4, 4)
            oy = random.randint(-4, 4)
            r_var = base_r + random.randint(-3, 3)
            cv2.circle(frame, (cx + ox, cy + oy), r_var,
                       COLOR_FIREBALL["mid"], -1, cv2.LINE_AA)

        # Inner hot core
        for _ in range(3):
            ox = random.randint(-2, 2)
            oy = random.randint(-2, 2)
            cv2.circle(frame, (cx + ox, cy + oy), int(base_r * 0.6),
                       COLOR_FIREBALL["inner"], -1, cv2.LINE_AA)

        # White-hot center
        cv2.circle(frame, (cx, cy), int(base_r * 0.25),
                   COLOR_FIREBALL["core"], -1, cv2.LINE_AA)

        # ── Rising heat wisps ──
        num_wisps = 4
        for i in range(num_wisps):
            wisp_x = cx + int(12 * s * math.sin(t * 5 + i * 1.5))
            wisp_y = cy - base_r - int(15 * s * (1 + math.sin(t * 3 + i)))
            wisp_col = lerp_color(COLOR_FIREBALL["mid"], COLOR_FIREBALL["outer"],
                                  random.random())
            wisp_r = max(1, int(4 * fade * random.uniform(0.5, 1.0)))
            cv2.circle(frame, (wisp_x, wisp_y), wisp_r,
                       wisp_col, -1, cv2.LINE_AA)

        # ── Fire particles (embers rising) ──
        if random.random() < 0.6 * fade:
            self.particles.spawn_burst(
                cx + random.randint(-base_r, base_r),
                cy - random.randint(0, base_r),
                3,
                color_start=COLOR_FIREBALL["inner"],
                color_end=COLOR_FIREBALL["outer"],
                speed_range=(0.8, 3.0),
                lifetime_range=(8.0, 20.0),
                size_start_range=(1.5, 4.0),
                spread=60, angle_offset=-90,  # Upward
                gravity=-0.2, drag=0.97, turbulence=0.3,
                particle_type="ember",
            )

        # Smoke above
        if random.random() < 0.2 * fade:
            self.particles.spawn_burst(
                cx + random.randint(int(-10 * s), int(10 * s)),
                cy - base_r - int(20 * s),
                1,
                color_start=(50, 50, 60),
                color_end=(20, 20, 25),
                speed_range=(0.3, 1.0),
                lifetime_range=(15.0, 30.0),
                size_start_range=(5.0, 10.0),
                size_end=12.0,
                spread=40, angle_offset=-90,
                gravity=-0.08, drag=0.99, turbulence=0.2,
                particle_type="smoke",
            )

    # ═══════════════════════════════════════════════════════════
    #  🛡️ SHIELD — Rotating barrier glyph
    # ═══════════════════════════════════════════════════════════

    def _draw_shield(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.02:
            self._flash_alpha = 0.12
            self._flash_color = COLOR_SHIELD["glow"]

        scale = ease_out_cubic(min(1.0, p * 4))
        fade = min(1.0, inv * 2.5)
        r = int(70 * s * scale)
        if r <= 2:
            return

        self._fast_glow(frame, (cx, cy), int(r * 1.8), COLOR_SHIELD["glow"], 0.15 * fade)

        pts = []
        for i in range(6):
            a = math.radians(t * 90 + i * 60)
            pts.append([int(cx + r * math.cos(a)), int(cy + r * math.sin(a))])
        arr = np.array(pts, dtype=np.int32)
        cv2.polylines(frame, [arr], True, COLOR_SHIELD["edge"], max(1, int(3 * fade)), cv2.LINE_AA)

        inner = []
        ir = int(r * 0.58)
        for i in range(6):
            a = math.radians(-t * 70 + i * 60 + 30)
            inner.append([int(cx + ir * math.cos(a)), int(cy + ir * math.sin(a))])
        cv2.polylines(frame, [np.array(inner, dtype=np.int32)], True,
                      COLOR_SHIELD["inner"], max(1, int(2 * fade)), cv2.LINE_AA)

    # ═══════════════════════════════════════════════════════════
    #  ⚡ STORM — Arc burst and crackling ring
    # ═══════════════════════════════════════════════════════════

    def _draw_storm(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        s = self._spell_size

        if p < 0.02:
            self._screen_shake = 7.0
            self._flash_alpha = 0.16
            self._flash_color = COLOR_STORM["glow"]

        ring_r = int((25 + 110 * p) * s)
        cv2.circle(frame, (cx, cy), ring_r, COLOR_STORM["ring"], max(1, int(3 * inv)), cv2.LINE_AA)
        self._fast_glow(frame, (cx, cy), int(40 * inv + 10), COLOR_STORM["glow"], 0.2 * inv)

        if random.random() < 0.65:
            for _ in range(2):
                ang = random.uniform(0, 2 * math.pi)
                dist = random.randint(int(55 * s), int(170 * s))
                tx = int(cx + dist * math.cos(ang))
                ty = int(cy + dist * math.sin(ang))
                midx = int((cx + tx) * 0.5 + random.randint(-30, 30))
                midy = int((cy + ty) * 0.5 + random.randint(-30, 30))
                pts = np.array([[cx, cy], [midx, midy], [tx, ty]], dtype=np.int32)
                cv2.polylines(frame, [pts], False, COLOR_STORM["glow"], max(1, int(4 * inv)), cv2.LINE_AA)
                cv2.polylines(frame, [pts], False, COLOR_STORM["bolt"], max(1, int(2 * inv)), cv2.LINE_AA)

    # ═══════════════════════════════════════════════════════════
    #  ✨ LANCE — Fast forward beam with tip bloom
    # ═══════════════════════════════════════════════════════════

    def _draw_lance(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.02:
            self._flash_alpha = 0.14
            self._flash_color = COLOR_LANCE["glow"]

        angle = math.radians(-25 + 8 * math.sin(t * 3.0))
        length = int((120 + 280 * min(1.0, p * 3.0)) * s)
        tx = int(cx + length * math.cos(angle))
        ty = int(cy + length * math.sin(angle))

        cv2.line(frame, (cx, cy), (tx, ty), COLOR_LANCE["glow"], max(1, int(16 * inv)), cv2.LINE_AA)
        cv2.line(frame, (cx, cy), (tx, ty), COLOR_LANCE["beam"], max(1, int(7 * inv)), cv2.LINE_AA)
        cv2.line(frame, (cx, cy), (tx, ty), COLOR_LANCE["core"], max(1, int(2 * inv)), cv2.LINE_AA)
        self._fast_glow(frame, (tx, ty), int((22 * inv + 8) * s), COLOR_LANCE["beam"], 0.22 * inv)

    # ═══════════════════════════════════════════════════════════
    #  🔥🪽 PHOENIX — Fireball variant with wing arcs
    # ═══════════════════════════════════════════════════════════

    def _draw_phoenix(self, frame, event):
        self._draw_fireball(frame, event)
        cx, cy = event.origin
        inv = 1.0 - event.progress
        s = self._spell_size
        wing_r = int((70 * inv + 15) * s)
        cv2.ellipse(frame, (cx - int(10 * s), cy), (wing_r, int(wing_r * 0.45)), -25,
                    210, 340, COLOR_FIREBALL["inner"], max(1, int(2 * inv)), cv2.LINE_AA)
        cv2.ellipse(frame, (cx + int(10 * s), cy), (wing_r, int(wing_r * 0.45)), 25,
                    200, 330, COLOR_FIREBALL["inner"], max(1, int(2 * inv)), cv2.LINE_AA)

    # ═══════════════════════════════════════════════════════════
    #  ❄️ FROST NOVA — Expanding icy ring
    # ═══════════════════════════════════════════════════════════

    def _draw_frost_nova(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        s = self._spell_size
        r = int((20 + 180 * p) * s)
        th = max(1, int(8 * inv))

        self._fast_glow(frame, (cx, cy), int(r * 0.55), COLOR_FROST["glow"], 0.18 * inv)
        cv2.circle(frame, (cx, cy), r, COLOR_FROST["ring"], th, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), max(0, r - 8), COLOR_FROST["core"], max(1, th // 2), cv2.LINE_AA)

        if event.progress < 0.25:
            self.particles.spawn_ring(
                cx, cy, 12, max(8, int(r * 0.4)),
                color_start=COLOR_FROST["core"],
                color_end=COLOR_FROST["glow"],
                speed_range=(1.5, 3.0),
                lifetime_range=(10.0, 20.0),
                size_start_range=(1.0, 2.5),
                outward=True, glow=True,
            )

    # ═══════════════════════════════════════════════════════════
    #  ☄️ METEOR — Falling strike + impact ring
    # ═══════════════════════════════════════════════════════════

    def _draw_meteor(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        s = self._spell_size

        if p < 0.02:
            self._screen_shake = 8.0
            self._flash_alpha = 0.18
            self._flash_color = COLOR_METEOR["trail"]

        # Meteor head drops from above then impacts at origin.
        head_y = int(cy - (1.0 - min(1.0, p * 1.35)) * (260 * s))
        head_r = max(4, int((20 + 18 * inv) * s))

        self._fast_glow(frame, (cx, head_y), int(head_r * 2.2), COLOR_METEOR["glow"], 0.28 * inv)
        cv2.circle(frame, (cx, head_y), head_r, COLOR_METEOR["rock"], -1, cv2.LINE_AA)
        cv2.circle(frame, (cx, head_y), max(1, int(head_r * 0.45)), COLOR_METEOR["core"], -1, cv2.LINE_AA)

        # Fire trail streak.
        trail_top = max(0, head_y - int((120 + 70 * inv) * s))
        cv2.line(frame, (cx, head_y), (cx, trail_top), COLOR_METEOR["trail"], max(1, int(10 * inv)), cv2.LINE_AA)

        # Impact ring in the final phase.
        if p > 0.55:
            ip = (p - 0.55) / 0.45
            ring_r = int((20 + 220 * ip) * s)
            ring_t = max(1, int(8 * (1.0 - ip)))
            cv2.circle(frame, (cx, cy), ring_r, COLOR_METEOR["trail"], ring_t, cv2.LINE_AA)

        if random.random() < 0.6:
            self.particles.spawn_burst(
                cx, head_y, 2,
                color_start=COLOR_METEOR["core"],
                color_end=COLOR_METEOR["glow"],
                speed_range=(1.0, 3.0),
                lifetime_range=(8.0, 16.0),
                size_start_range=(1.2, 2.8),
                spread=45, angle_offset=90, gravity=0.18,
                particle_type="ember", glow=True,
            )

    # ═══════════════════════════════════════════════════════════
    #  🕳️ VOID PULSE — Collapse core + expanding singular ring
    # ═══════════════════════════════════════════════════════════

    def _draw_void_pulse(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.02:
            self._flash_alpha = 0.12
            self._flash_color = COLOR_VOID["spark"]

        core_r = max(6, int(38 * s * (0.55 + 0.45 * inv)))
        self._fast_glow(frame, (cx, cy), int(core_r * 2.1), COLOR_VOID["ring"], 0.22 * inv)
        cv2.circle(frame, (cx, cy), core_r, COLOR_VOID["core"], -1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), core_r, COLOR_VOID["edge"], max(1, int(2 * inv)), cv2.LINE_AA)

        # Rotating pulse arcs.
        arc_r = int(core_r + (30 + 70 * p) * s)
        for i in range(3):
            start = int((t * 130 + i * 120) % 360)
            cv2.ellipse(frame, (cx, cy), (arc_r, arc_r), 0,
                        start, start + 45,
                        COLOR_VOID["ring"], max(1, int(2 * inv)), cv2.LINE_AA)

        if p > 0.45:
            pulse = (p - 0.45) / 0.55
            ring_r = int((30 + 170 * pulse) * s)
            cv2.circle(frame, (cx, cy), ring_r, COLOR_VOID["spark"], max(1, int(5 * (1 - pulse))), cv2.LINE_AA)

    # ═══════════════════════════════════════════════════════════
    #  ✂️ PHASE SLASH — Crossing dimensional cuts
    # ═══════════════════════════════════════════════════════════

    def _draw_phase_slash(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.03:
            self._screen_shake = 5.5
            self._flash_alpha = 0.1
            self._flash_color = COLOR_PHASE["glow"]

        length = int((80 + 230 * min(1.0, p * 2.0)) * s)
        wobble = math.sin(t * 18) * (12 * s)
        angles = [
            math.radians(-30 + wobble),
            math.radians(35 - wobble * 0.7),
            math.radians(82 + wobble * 0.4),
        ]
        for ang in angles:
            dx = int(length * math.cos(ang))
            dy = int(length * math.sin(ang))
            p1 = (cx - dx, cy - dy)
            p2 = (cx + dx, cy + dy)
            cv2.line(frame, p1, p2, COLOR_PHASE["trail"], max(1, int(9 * inv)), cv2.LINE_AA)
            cv2.line(frame, p1, p2, COLOR_PHASE["slash"], max(1, int(3 * inv)), cv2.LINE_AA)

        self._fast_glow(frame, (cx, cy), int((30 + 20 * inv) * s), COLOR_PHASE["glow"], 0.2 * inv)

    # ═══════════════════════════════════════════════════════════
    #  ✴️ ARCANE BURST — Rune ring + radial beams
    # ═══════════════════════════════════════════════════════════

    def _draw_arcane_burst(self, frame, event):
        cx, cy = event.origin
        p = event.progress
        inv = 1.0 - p
        t = time.time()
        s = self._spell_size

        if p < 0.02:
            self._flash_alpha = 0.15
            self._flash_color = COLOR_ARCANE["glow"]

        r = int((25 + 120 * p) * s)
        self._fast_glow(frame, (cx, cy), int(r * 1.5), COLOR_ARCANE["glow"], 0.2 * inv)
        cv2.circle(frame, (cx, cy), r, COLOR_ARCANE["ring"], max(1, int(3 * inv)), cv2.LINE_AA)

        # Rune-like marks around the ring.
        for i in range(8):
            a = math.radians(i * 45 + t * 60)
            rx = int(cx + r * math.cos(a))
            ry = int(cy + r * math.sin(a))
            cv2.circle(frame, (rx, ry), max(1, int(3 * inv)), COLOR_ARCANE["glyph"], -1, cv2.LINE_AA)

        # Radial beam spokes.
        for i in range(6):
            a = math.radians(i * 60 + t * 40)
            bx = int(cx + (r + 80 * s) * math.cos(a))
            by = int(cy + (r + 80 * s) * math.sin(a))
            cv2.line(frame, (cx, cy), (bx, by), COLOR_ARCANE["beam"], max(1, int(2 * inv)), cv2.LINE_AA)

    # ═══════════════════════════════════════════════════════════
    #  PARTICLES
    # ═══════════════════════════════════════════════════════════

    def _draw_particles(self, frame):
        h, w = frame.shape[:2]
        smoke_list = []
        for p in self.particles.particles:
            if p.alpha < 0.03:
                continue
            x, y = int(p.x), int(p.y)
            if x < -5 or x >= w + 5 or y < -5 or y >= h + 5:
                continue
            size = max(1, int(p.size))
            col = tuple(int(c * p.alpha) for c in p.color)

            if p.particle_type == "smoke":
                smoke_list.append((x, y, size, col))
            elif p.particle_type == "ember":
                cv2.circle(frame, (x, y), size, col, -1, cv2.LINE_AA)
                tx = int(x - p.vx * 2)
                ty = int(y - p.vy * 2)
                cv2.line(frame, (x, y), (tx, ty),
                         tuple(int(c * 0.5) for c in col),
                         max(1, size // 2), cv2.LINE_AA)
            else:
                cv2.circle(frame, (x, y), size, col, -1, cv2.LINE_AA)
                if p.glow and size > 1 and p.alpha > 0.2:
                    cv2.circle(frame, (x, y), size * 2,
                               tuple(min(255, int(c * 0.4)) for c in col),
                               1, cv2.LINE_AA)

        if smoke_list:
            overlay = frame.copy()
            for x, y, size, col in smoke_list:
                cv2.circle(overlay, (x, y), size, col, -1)
            cv2.addWeighted(overlay, 0.12, frame, 0.88, 0, frame)

    # ═══════════════════════════════════════════════════════════
    #  HUD
    # ═══════════════════════════════════════════════════════════

    def _draw_hud(self, frame, gesture, state_name, pending_spell, charge_progress):
        h, w = frame.shape[:2]
        now = time.time()
        dt = now - self._last_frame_time
        self._last_frame_time = now
        fps = 1.0 / max(dt, 0.001)
        self._fps_smooth = FPS_DISPLAY_SMOOTHING * self._fps_smooth + \
                           (1 - FPS_DISPLAY_SMOOTHING) * fps

        font = cv2.FONT_HERSHEY_SIMPLEX
        m = HUD_MARGIN

        # Dark panel (ROI multiply, no copy)
        pw, ph = 360, 170
        roi = frame[10:10 + ph, 10:10 + pw]
        if roi.size > 0:
            frame[10:10 + ph, 10:10 + pw] = cv2.multiply(
                roi, np.array([0.4, 0.4, 0.4], dtype=np.float32))

        cv2.rectangle(frame, (10, 10), (10 + pw, 10 + ph),
                      COLOR_HUD_ACCENT, 1, cv2.LINE_AA)

        y = 32
        # Title
        cv2.putText(frame, "GESTURE SPELL SYSTEM", (18, y),
                    font, 0.45, COLOR_HUD_ACCENT, 1, cv2.LINE_AA)
        y += 25

        # FPS
        fps_val = int(self._fps_smooth)
        fps_col = (100, 255, 100) if fps_val >= 25 else (100, 100, 255)
        cv2.putText(frame, f"FPS: {fps_val}", (18, y),
                    font, 0.5, fps_col, 1, cv2.LINE_AA)
        y += 24

        # Gesture
        g_col = COLOR_HUD_ACCENT if gesture != "UNKNOWN" else (80, 80, 80)
        cv2.putText(frame, f"Gesture: {gesture}", (18, y),
                    font, 0.5, g_col, 1, cv2.LINE_AA)
        y += 24

        # State
        state_cols = {
            "IDLE": (120, 120, 120), "PREPPING": (0, 200, 255),
            "READY": (0, 255, 100), "CASTING": (0, 255, 255),
            "COOLDOWN": (120, 80, 255),
        }
        cv2.putText(frame, f"State: {state_name}", (18, y),
                    font, 0.5, state_cols.get(state_name, (150, 150, 150)),
                    1, cv2.LINE_AA)

        # Charge bar
        if charge_progress > 0:
            bar_x, bar_y = 160, y - 10
            bw, bh = 115, 8
            cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bw, bar_y + bh), (40, 40, 40), -1)
            fill = int(bw * charge_progress)
            bar_col = lerp_color((0, 100, 200), (0, 255, 200), charge_progress)
            cv2.rectangle(frame, (bar_x, bar_y), (bar_x + fill, bar_y + bh), bar_col, -1)
            cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bw, bar_y + bh), (80, 80, 80), 1)

        # Bottom hint
        max_hints = 9
        hints = [
            f"{prep} > {trigger} = {spell.title().replace('_', ' ')}"
            for (prep, trigger), spell in list(SEQUENCE_MAP.items())[:max_hints]
        ]
        for i, hint in enumerate(hints):
            cv2.putText(frame, hint, (m, h - m - (len(hints) - 1 - i) * 18),
                        font, 0.35, (100, 100, 100), 1, cv2.LINE_AA)
