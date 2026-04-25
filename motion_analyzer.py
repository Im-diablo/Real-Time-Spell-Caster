"""
motion_analyzer.py — Dynamic motion pattern detection from palm trajectory.
Detects circles (swirls), swipes, and zigzag patterns using trajectory buffer.
"""

import numpy as np
from collections import deque
from config import (
    TRAJECTORY_BUFFER_SIZE,
    CIRCLE_MIN_POINTS, CIRCLE_MAX_RESIDUAL, CIRCLE_MIN_SWEEP_DEG,
    SWIPE_MIN_POINTS, SWIPE_MIN_DISTANCE, SWIPE_MAX_PERP_VARIANCE,
    ZIGZAG_MIN_REVERSALS, ZIGZAG_MIN_AMPLITUDE,
)


class MotionAnalyzer:
    """
    Tracks palm center over time and classifies trajectory into motion patterns.
    Maintains a rolling deque of palm positions (~2s at 30fps).
    Detection priority: circle → swipe → zigzag.
    """

    def __init__(self):
        self.trajectory: deque = deque(maxlen=TRAJECTORY_BUFFER_SIZE)
        self._last_motion = (None, None)

    def update(self, palm_center: tuple[int, int]):
        """Append current palm position to trajectory buffer."""
        self.trajectory.append(np.array(palm_center, dtype=np.float64))

    def analyze(self) -> tuple:
        """
        Analyze the current trajectory for motion patterns.

        Returns:
            (motion_type, direction) — e.g. ("CIRCLE", "CW"), ("SWIPE", "RIGHT"),
            ("ZIGZAG", None), or (None, None) if no pattern detected.
        """
        pts = list(self.trajectory)

        # Priority 1: Circle (hardest to trigger accidentally)
        is_circle, direction = self._detect_circle(pts)
        if is_circle:
            self._last_motion = ("CIRCLE", direction)
            return self._last_motion

        # Priority 2: Swipe
        is_swipe, direction = self._detect_swipe(pts)
        if is_swipe:
            self._last_motion = ("SWIPE", direction)
            return self._last_motion

        # Priority 3: Zigzag
        if self._detect_zigzag(pts):
            self._last_motion = ("ZIGZAG", None)
            return self._last_motion

        self._last_motion = (None, None)
        return self._last_motion

    def get_velocity(self) -> tuple[float, float]:
        """
        Compute instantaneous velocity and acceleration from trajectory.

        Returns:
            (velocity, acceleration) in pixels/frame.
        """
        pts = list(self.trajectory)
        if len(pts) < 3:
            return 0.0, 0.0
        arr = np.array(pts)
        velocities = np.linalg.norm(np.diff(arr, axis=0), axis=1)
        vel = float(velocities[-1])
        acc = float(velocities[-1] - velocities[-2]) if len(velocities) > 1 else 0.0
        return vel, acc

    def clear(self):
        """Clear the trajectory buffer."""
        self.trajectory.clear()
        self._last_motion = (None, None)

    # ───────────────────── Circle Detection ─────────────────────

    @staticmethod
    def _detect_circle(points: list, min_pts: int = CIRCLE_MIN_POINTS,
                       max_residual: float = CIRCLE_MAX_RESIDUAL,
                       min_sweep: float = CIRCLE_MIN_SWEEP_DEG) -> tuple[bool, str | None]:
        """
        Fit a circle to the last N points using algebraic Kasa method.
        Check if residual error is low and angular sweep spans > min_sweep degrees.

        Returns:
            (is_circle, direction) — direction is "CW" or "CCW", or None.
        """
        if len(points) < min_pts:
            return False, None

        pts = np.array(points[-min_pts:])

        # Algebraic circle fit (Kasa method)
        # Solve: 2*cx*x + 2*cy*y + c = x² + y²
        try:
            A = np.c_[pts[:, 0] * 2, pts[:, 1] * 2, np.ones(len(pts))]
            b = pts[:, 0] ** 2 + pts[:, 1] ** 2
            result, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
            cx, cy = result[0], result[1]
        except (np.linalg.LinAlgError, ValueError):
            return False, None

        center = np.array([cx, cy])

        # Residual: standard deviation of radii (low = good circle)
        radii = np.linalg.norm(pts - center, axis=1)
        mean_r = radii.mean()
        residual = radii.std()

        # Reject tiny circles (noise) or huge circles (drift)
        if mean_r < 20 or mean_r > 400:
            return False, None

        # Angular sweep using unwrapped angles
        angles = np.arctan2(pts[:, 1] - cy, pts[:, 0] - cx)
        angles_unwrapped = np.unwrap(angles)
        total_sweep = angles_unwrapped[-1] - angles_unwrapped[0]
        sweep_deg = abs(np.degrees(total_sweep))

        is_circle = residual < max_residual and sweep_deg > min_sweep
        if is_circle:
            direction = "CW" if total_sweep < 0 else "CCW"
            return True, direction
        return False, None

    # ───────────────────── Swipe Detection ──────────────────────

    @staticmethod
    def _detect_swipe(points: list, min_pts: int = SWIPE_MIN_POINTS,
                      min_dist: float = SWIPE_MIN_DISTANCE,
                      max_variance: float = SWIPE_MAX_PERP_VARIANCE) -> tuple[bool, str | None]:
        """
        Detect a linear swipe in the last N points.
        Checks displacement distance and perpendicular variance (straightness).

        Returns:
            (is_swipe, direction) — direction is "LEFT", "RIGHT", "UP", "DOWN", or None.
        """
        if len(points) < min_pts:
            return False, None

        pts = np.array(points[-min_pts:])
        delta = pts[-1] - pts[0]
        dist = np.linalg.norm(delta)

        if dist < min_dist:
            return False, None

        # Perpendicular variance — measures how "straight" the path is
        direction_vec = delta / (dist + 1e-6)
        perp = np.array([-direction_vec[1], direction_vec[0]])
        perp_variance = np.abs(np.dot(pts - pts[0], perp)).std()

        if perp_variance > max_variance:
            return False, None

        # Classify direction from angle
        angle = np.degrees(np.arctan2(delta[1], delta[0]))
        if -45 <= angle <= 45:
            return True, "RIGHT"
        elif 135 <= abs(angle):
            return True, "LEFT"
        elif 45 < angle < 135:
            return True, "DOWN"     # +Y is down in screen coords
        else:
            return True, "UP"

    # ───────────────────── Zigzag Detection ─────────────────────

    @staticmethod
    def _detect_zigzag(points: list, min_reversals: int = ZIGZAG_MIN_REVERSALS,
                       min_amplitude: float = ZIGZAG_MIN_AMPLITUDE) -> bool:
        """
        Detect zigzag motion by counting X-direction reversals.

        Returns:
            True if zigzag pattern detected.
        """
        if len(points) < 10:
            return False

        pts = np.array(points)
        x = pts[:, 0]

        # Direction changes in X
        dx = np.diff(x)
        # Remove near-zero movements
        dx_filtered = dx[np.abs(dx) > 2]
        if len(dx_filtered) < 3:
            return False

        signs = np.sign(dx_filtered)
        reversals = int(np.sum(np.diff(signs) != 0))
        amplitude = float(x.max() - x.min())

        return reversals >= min_reversals and amplitude > min_amplitude
