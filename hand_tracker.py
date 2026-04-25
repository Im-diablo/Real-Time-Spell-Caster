"""
hand_tracker.py — MediaPipe hand landmark extraction with EMA smoothing.
Wraps MediaPipe Hands, provides palm center, normalized landmarks,
and per-landmark exponential moving average for jitter reduction.
"""

import numpy as np
import mediapipe as mp
import cv2
from config import (
    MP_MODEL_COMPLEXITY, MP_MAX_HANDS,
    MP_MIN_DETECTION_CONFIDENCE, MP_MIN_TRACKING_CONFIDENCE,
    MP_CONFIDENCE_GATE, EMA_ALPHA, PALM_INDICES,
)


class LandmarkPoint:
    """Lightweight wrapper matching mediapipe landmark interface."""
    __slots__ = ("x", "y", "z")

    def __init__(self, x: float, y: float, z: float = 0.0):
        self.x = x
        self.y = y
        self.z = z


class HandTracker:
    """
    Extracts hand landmarks from webcam frames using MediaPipe.
    Applies EMA smoothing to reduce jitter.
    """

    def __init__(self):
        if not hasattr(mp, "solutions"):
            version = getattr(mp, "__version__", "unknown")
            raise RuntimeError(
                "Incompatible mediapipe installation detected "
                f"(version: {version}). This project requires the legacy "
                "mp.solutions API. Install dependencies from requirements.txt "
                "or run: pip install mediapipe==0.10.21"
            )

        self._mp_hands = mp.solutions.hands
        self._hands = self._mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=MP_MAX_HANDS,
            min_detection_confidence=MP_MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=MP_MIN_TRACKING_CONFIDENCE,
            model_complexity=MP_MODEL_COMPLEXITY,
        )
        self._mp_draw = mp.solutions.drawing_utils
        self._mp_draw_styles = mp.solutions.drawing_styles

        # Per-hand smoothed landmark storage
        # Key: hand index, Value: list of 21 (x, y, z) arrays
        self._smoothed: dict[int, list[np.ndarray]] = {}
        self._last_valid: dict[int, list] = {}  # fallback if confidence drops

    # ───────────────────── public API ─────────────────────

    def process(self, frame: np.ndarray):
        """
        Run MediaPipe hand detection on a BGR frame.

        Returns:
            list of hand results, each containing:
              - 'landmarks': list of 21 LandmarkPoint (smoothed)
              - 'handedness': 'Left' or 'Right'
              - 'palm_center': (x, y) tuple in pixel coords
              - 'raw_landmarks': original mediapipe landmarks
        """
        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        results = self._hands.process(rgb)

        hands_data = []
        if results.multi_hand_landmarks:
            for hand_idx, (hand_lms, hand_cls) in enumerate(
                zip(results.multi_hand_landmarks, results.multi_handedness)
            ):
                # Confidence gate
                score = hand_cls.classification[0].score
                if score < MP_CONFIDENCE_GATE:
                    # Use last valid if available
                    if hand_idx in self._last_valid:
                        hands_data.append(self._last_valid[hand_idx])
                    continue

                # Extract raw landmarks
                raw_lms = hand_lms.landmark

                # Apply EMA smoothing
                smoothed_lms = self._smooth_landmarks(hand_idx, raw_lms)

                # Handedness
                handedness = hand_cls.classification[0].label  # 'Left' or 'Right'

                # Palm center in pixel coordinates
                palm_center = self._compute_palm_center(smoothed_lms, w, h)

                hand_data = {
                    "landmarks": smoothed_lms,
                    "handedness": handedness,
                    "palm_center": palm_center,
                    "raw_mp_landmarks": hand_lms,
                }
                hands_data.append(hand_data)
                self._last_valid[hand_idx] = hand_data

        return hands_data

    def draw_skeleton(self, frame: np.ndarray, raw_mp_landmarks, color=(0, 255, 200), thickness=2):
        """Draw hand skeleton on the frame using MediaPipe drawing utils."""
        self._mp_draw.draw_landmarks(
            frame,
            raw_mp_landmarks,
            self._mp_hands.HAND_CONNECTIONS,
            self._mp_draw_styles.get_default_hand_landmarks_style(),
            self._mp_draw_styles.get_default_hand_connections_style(),
        )

    def cleanup(self):
        """Release MediaPipe resources."""
        self._hands.close()

    # ───────────────────── internals ─────────────────────

    def _smooth_landmarks(self, hand_idx: int, raw_lms) -> list[LandmarkPoint]:
        """Apply EMA smoothing per landmark."""
        if hand_idx not in self._smoothed:
            # Initialize with raw values
            self._smoothed[hand_idx] = [
                np.array([lm.x, lm.y, lm.z]) for lm in raw_lms
            ]
        else:
            for i, lm in enumerate(raw_lms):
                raw = np.array([lm.x, lm.y, lm.z])
                self._smoothed[hand_idx][i] = (
                    EMA_ALPHA * raw + (1 - EMA_ALPHA) * self._smoothed[hand_idx][i]
                )

        # Convert back to LandmarkPoint objects
        return [
            LandmarkPoint(s[0], s[1], s[2])
            for s in self._smoothed[hand_idx]
        ]

    @staticmethod
    def _compute_palm_center(landmarks: list[LandmarkPoint], w: int, h: int) -> tuple[int, int]:
        """Average of wrist + 4 MCP joints → stable palm center in pixels."""
        pts = np.array([
            [landmarks[i].x * w, landmarks[i].y * h]
            for i in PALM_INDICES
        ])
        center = pts.mean(axis=0).astype(int)
        return (int(center[0]), int(center[1]))

    @staticmethod
    def normalize_landmarks(landmarks: list[LandmarkPoint]) -> np.ndarray:
        """
        Normalize landmarks relative to wrist, scaled by hand size.
        Makes gestures position and scale invariant.
        """
        wrist = np.array([landmarks[0].x, landmarks[0].y])
        mid_mcp = np.array([landmarks[9].x, landmarks[9].y])
        scale = np.linalg.norm(mid_mcp - wrist) + 1e-6
        return np.array([
            [(lm.x - wrist[0]) / scale, (lm.y - wrist[1]) / scale]
            for lm in landmarks
        ])
