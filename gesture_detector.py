"""
gesture_detector.py — Static hand gesture classification with debounce.
Detects finger extension states and maps them to finger-count gestures.
"""

from config import FINGER_TIPS, FINGER_PIPS, DEBOUNCE_FRAMES


class GestureDetector:
    """
    Classifies static hand gestures from landmark positions.
    Uses finger-up/down state and emits count-based labels:
    FIST(0), ONE(1), TWO(2), THREE(3), FOUR(4), PALM(5).
    Includes N-frame debounce to prevent flicker.
    """

    def __init__(self):
        self._debounce_counter = 0
        self._pending_gesture = "UNKNOWN"
        self._confirmed_gesture = "UNKNOWN"

    def classify(self, landmarks, handedness: str = "Right") -> str:
        """
        Classify the current hand pose into a gesture name.

        Args:
            landmarks: list of 21 LandmarkPoint objects (smoothed)
            handedness: 'Left' or 'Right' — affects thumb detection

        Returns:
            Debounced gesture name string.
        """
        state = self._finger_states(landmarks, handedness)
        raw_gesture = self._state_to_count_gesture(state)

        # Debounce: require same gesture for N consecutive frames
        if raw_gesture == self._pending_gesture:
            self._debounce_counter += 1
        else:
            self._pending_gesture = raw_gesture
            self._debounce_counter = 1

        if self._debounce_counter >= DEBOUNCE_FRAMES:
            self._confirmed_gesture = self._pending_gesture

        return self._confirmed_gesture

    @staticmethod
    def _state_to_count_gesture(state: list[int]) -> str:
        """Map 5-bit finger state to count-based gesture labels."""
        count = int(sum(state))
        if count == 0:
            return "FIST"
        if count == 5:
            return "PALM"
        count_names = {1: "ONE", 2: "TWO", 3: "THREE", 4: "FOUR"}
        return count_names.get(count, "UNKNOWN")

    def get_finger_states(self, landmarks, handedness: str = "Right") -> list[int]:
        """Public accessor for finger state vector."""
        return self._finger_states(landmarks, handedness)

    @staticmethod
    def _finger_states(landmarks, handedness: str = "Right") -> list[int]:
        """
        Determine which fingers are extended.

        Returns:
            [thumb, index, middle, ring, pinky] as 0/1 list.

        Thumb uses X-axis comparison (direction depends on hand side).
        Other fingers: tip Y < PIP Y means extended (lower Y = higher on screen).
        """
        states = []

        # ── Thumb ──
        # For right hand: thumb tip (4) is LEFT of thumb IP joint (3) when extended
        # For left hand: thumb tip (4) is RIGHT of thumb IP joint (3) when extended
        # Note: MediaPipe labels are mirrored (camera mirror), so we flip
        if handedness == "Right":
            thumb_up = landmarks[4].x < landmarks[3].x
        else:
            thumb_up = landmarks[4].x > landmarks[3].x
        states.append(int(thumb_up))

        # ── Index, Middle, Ring, Pinky ──
        for tip_idx, pip_idx in zip(FINGER_TIPS, FINGER_PIPS):
            extended = landmarks[tip_idx].y < landmarks[pip_idx].y
            states.append(int(extended))

        return states

    def reset(self):
        """Reset debounce state (e.g., when hand is lost)."""
        self._debounce_counter = 0
        self._pending_gesture = "UNKNOWN"
        self._confirmed_gesture = "UNKNOWN"
