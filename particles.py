"""
particles.py — Advanced particle system for spell visual effects.
Handles multiple particle types, physics simulation with turbulence,
color interpolation, and various spawn patterns.
"""

import numpy as np
import random
import math
import time
from config import PARTICLE_MAX_COUNT


def lerp_color(c1: tuple, c2: tuple, t: float) -> tuple:
    """Linearly interpolate between two BGR colors."""
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def ease_out_cubic(t: float) -> float:
    """Cubic ease-out for smooth deceleration."""
    return 1.0 - (1.0 - t) ** 3


def ease_out_expo(t: float) -> float:
    """Exponential ease-out for dramatic deceleration."""
    return 1.0 if t >= 1.0 else 1.0 - 2.0 ** (-10.0 * t)


def ease_in_out_sine(t: float) -> float:
    """Sinusoidal ease in-out for smooth oscillation."""
    return -(math.cos(math.pi * t) - 1.0) / 2.0


class Particle:
    """A single particle with full physics and visual properties."""

    __slots__ = ("x", "y", "vx", "vy", "lifetime", "max_lifetime",
                 "color_start", "color_end", "size_start", "size_end",
                 "size", "alpha", "gravity", "drag", "turbulence",
                 "rotation", "rotation_speed", "particle_type", "glow")

    def __init__(self, x: float, y: float, vx: float, vy: float,
                 lifetime: float, color_start: tuple, color_end: tuple = None,
                 size_start: float = 3.0, size_end: float = 0.0,
                 gravity: float = 0.0, drag: float = 0.98,
                 turbulence: float = 0.0, particle_type: str = "circle",
                 glow: bool = False):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.lifetime = lifetime
        self.max_lifetime = lifetime
        self.color_start = color_start
        self.color_end = color_end or tuple(max(0, c - 80) for c in color_start)
        self.size_start = size_start
        self.size_end = size_end
        self.size = size_start
        self.alpha = 1.0
        self.gravity = gravity
        self.drag = drag
        self.turbulence = turbulence
        self.rotation = random.uniform(0, 360)
        self.rotation_speed = random.uniform(-5, 5)
        self.particle_type = particle_type  # "circle", "spark", "smoke", "ember"
        self.glow = glow

    def update(self, dt: float = 1.0):
        """Advance particle by one timestep with physics."""
        # Turbulence (random wind)
        if self.turbulence > 0:
            self.vx += random.uniform(-self.turbulence, self.turbulence)
            self.vy += random.uniform(-self.turbulence, self.turbulence)

        # Apply velocity with drag
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= self.drag
        self.vy *= self.drag
        self.vy += self.gravity * dt

        # Rotation
        self.rotation += self.rotation_speed

        # Life ratio (1.0 → 0.0)
        self.lifetime -= dt
        life_ratio = max(0.0, self.lifetime / self.max_lifetime)

        # Smooth fade using ease curve
        self.alpha = ease_out_cubic(life_ratio)

        # Size interpolation
        self.size = self.size_start + (self.size_end - self.size_start) * (1.0 - life_ratio)

    @property
    def alive(self) -> bool:
        return self.lifetime > 0

    @property
    def color(self) -> tuple:
        """Current color interpolated over lifetime."""
        life_ratio = max(0.0, self.lifetime / self.max_lifetime)
        return lerp_color(self.color_end, self.color_start, life_ratio)


class ParticleSystem:
    """
    Advanced particle pool with multiple spawn patterns and particle types.
    """

    def __init__(self, max_particles: int = PARTICLE_MAX_COUNT):
        self.particles: list[Particle] = []
        self.max_particles = max_particles

    # ───────────────── SPAWN METHODS ─────────────────

    def spawn_burst(self, x: float, y: float, count: int,
                    color_start: tuple = (50, 200, 255),
                    color_end: tuple = None,
                    speed_range: tuple = (1.0, 5.0),
                    lifetime_range: tuple = (10.0, 30.0),
                    size_start_range: tuple = (2.0, 5.0),
                    size_end: float = 0.0,
                    spread: float = 360.0,
                    angle_offset: float = 0.0,
                    gravity: float = 0.0,
                    drag: float = 0.98,
                    turbulence: float = 0.0,
                    particle_type: str = "circle",
                    glow: bool = False):
        """Spawn a radial burst of particles."""
        available = self.max_particles - len(self.particles)
        count = min(count, available)

        for _ in range(count):
            angle_deg = angle_offset + random.uniform(-spread / 2, spread / 2)
            angle_rad = math.radians(angle_deg)
            speed = random.uniform(*speed_range)
            vx = speed * math.cos(angle_rad)
            vy = speed * math.sin(angle_rad)
            lifetime = random.uniform(*lifetime_range)
            size_s = random.uniform(*size_start_range)

            # Color variation
            c_start = tuple(max(0, min(255, ch + random.randint(-15, 15))) for ch in color_start)
            c_end = color_end

            p = Particle(x, y, vx, vy, lifetime, c_start, c_end,
                         size_s, size_end, gravity, drag, turbulence,
                         particle_type, glow)
            self.particles.append(p)

    def spawn_ring(self, x: float, y: float, count: int, radius: float,
                   color_start: tuple, color_end: tuple = None,
                   speed_range: tuple = (2.0, 5.0),
                   lifetime_range: tuple = (10.0, 20.0),
                   size_start_range: tuple = (1.5, 3.0),
                   outward: bool = True, glow: bool = False):
        """Spawn particles in a ring pattern expanding outward."""
        available = self.max_particles - len(self.particles)
        count = min(count, available)

        for i in range(count):
            angle = 2 * math.pi * i / count + random.uniform(-0.1, 0.1)
            px = x + radius * math.cos(angle)
            py = y + radius * math.sin(angle)
            speed = random.uniform(*speed_range)
            if outward:
                vx = speed * math.cos(angle)
                vy = speed * math.sin(angle)
            else:
                vx = -speed * math.cos(angle) * 0.3
                vy = -speed * math.sin(angle) * 0.3
            lifetime = random.uniform(*lifetime_range)
            size_s = random.uniform(*size_start_range)

            p = Particle(px, py, vx, vy, lifetime, color_start, color_end,
                         size_s, 0.0, 0.0, 0.97, 0.3, "circle", glow)
            self.particles.append(p)

    def spawn_stream(self, x: float, y: float, direction: tuple,
                     count: int, color_start: tuple, color_end: tuple = None,
                     speed_range: tuple = (3.0, 8.0),
                     spread: float = 25.0,
                     lifetime_range: tuple = (8.0, 20.0),
                     size_start_range: tuple = (2.0, 4.0),
                     gravity: float = 0.0, drag: float = 0.97,
                     particle_type: str = "circle", glow: bool = False):
        """Spawn particles streaming in a direction."""
        base_angle = math.degrees(math.atan2(direction[1], direction[0]))
        self.spawn_burst(x, y, count, color_start, color_end,
                         speed_range, lifetime_range, size_start_range,
                         0.0, spread, base_angle, gravity, drag, 0.2,
                         particle_type, glow)

    def spawn_orbit(self, cx: float, cy: float, radius: float,
                    count: int, color_start: tuple, color_end: tuple = None,
                    orbit_speed: float = 3.0,
                    lifetime_range: tuple = (20.0, 40.0),
                    size_start_range: tuple = (1.0, 2.5),
                    glow: bool = True):
        """Spawn particles orbiting around a center point."""
        available = self.max_particles - len(self.particles)
        count = min(count, available)

        for i in range(count):
            angle = 2 * math.pi * i / count + random.uniform(-0.3, 0.3)
            r = radius + random.uniform(-10, 10)
            px = cx + r * math.cos(angle)
            py = cy + r * math.sin(angle)
            # Tangential velocity (perpendicular to radius)
            vx = -orbit_speed * math.sin(angle) + random.uniform(-0.5, 0.5)
            vy = orbit_speed * math.cos(angle) + random.uniform(-0.5, 0.5)
            lifetime = random.uniform(*lifetime_range)
            size_s = random.uniform(*size_start_range)

            p = Particle(px, py, vx, vy, lifetime, color_start, color_end,
                         size_s, 0.0, 0.0, 0.995, 0.1, "circle", glow)
            self.particles.append(p)

    # ───────────────── UPDATE & CLEANUP ─────────────────

    def update(self, dt: float = 1.0):
        """Update all particles and remove dead ones."""
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.alive]

    def clear(self):
        """Remove all particles."""
        self.particles.clear()

    @property
    def count(self) -> int:
        return len(self.particles)
