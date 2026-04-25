"""
main.py — Entry point for the Gesture Spell Casting System.
Finger-count sequences: hold prep count → open palm → spell fires!

Controls:
    q / ESC  — Quit
    r        — Reset spell state
    d        — Toggle skeleton overlay
"""

import sys
import time
import cv2
import numpy as np

from config import (
    CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT, TARGET_FPS, USE_DSHOW,
    SEQUENCE_MAP,
)
from hand_tracker import HandTracker
from gesture_detector import GestureDetector
from motion_analyzer import MotionAnalyzer
from spell_caster import SpellCaster
from renderer import Renderer


class HologramSpellApp:
    def __init__(self):
        # Enable OpenCV SIMD optimizations
        cv2.setUseOptimized(True)

        # Camera with DirectShow for GPU-accelerated decode
        backend = cv2.CAP_DSHOW if USE_DSHOW else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(CAMERA_INDEX, backend)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
        self.cap.set(cv2.CAP_PROP_FPS, TARGET_FPS)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not self.cap.isOpened():
            print("[ERROR] Cannot open camera.")
            sys.exit(1)

        w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"[INFO] Camera: {w}x{h} | DSHOW={USE_DSHOW} | Optimized={cv2.useOptimized()}")

        # Modules
        self.tracker = HandTracker()
        self.detector = GestureDetector()
        self.analyzer = MotionAnalyzer()
        self.caster = SpellCaster()
        self.renderer = Renderer()

        self.show_skeleton = False
        self.running = True

    def run(self):
        print("[INFO] Gesture Spell System started!")
        print("[INFO] Controls: q=quit, r=reset, d=toggle skeleton")
        print()
        print("  SPELL COMMANDS:")
        for (prep, trigger), spell in SEQUENCE_MAP.items():
            nice_spell = spell.replace("_", " ").title()
            print(f"    {prep:8s} -> {trigger:8s} : {nice_spell}")
        print()

        try:
            while self.running:
                ret, frame = self.cap.read()
                if not ret:
                    continue

                frame = cv2.flip(frame, 1)

                # Track hands
                hands_data = self.tracker.process(frame)

                gesture = "UNKNOWN"

                if hands_data:
                    hand = hands_data[0]
                    landmarks = hand["landmarks"]
                    handedness = hand["handedness"]
                    palm_center = hand["palm_center"]

                    if self.show_skeleton:
                        self.tracker.draw_skeleton(frame, hand["raw_mp_landmarks"])

                    # Classify gesture
                    gesture = self.detector.classify(landmarks, handedness)

                    # Update trajectory (for trail)
                    self.analyzer.update(palm_center)

                    # Update spell caster with gesture sequence
                    self.caster.update(gesture, palm_center)
                else:
                    self.detector.reset()
                    self.caster.reset()

                # Render
                self.renderer.draw(
                    frame,
                    hands_data=hands_data,
                    spell_events=self.caster.spell_events,
                    trajectory=self.analyzer.trajectory,
                    gesture=gesture,
                    state_name=self.caster.state_name,
                    charge_progress=self.caster.charge_progress,
                    pending_spell=self.caster.pending_spell,
                )

                cv2.imshow("Gesture Spell System", frame)

                key = cv2.waitKey(1) & 0xFF
                if key in (ord('q'), ord('Q'), 27):
                    self.running = False
                elif key in (ord('r'), ord('R')):
                    self.caster.reset()
                    self.analyzer.clear()
                    self.detector.reset()
                elif key in (ord('d'), ord('D')):
                    self.show_skeleton = not self.show_skeleton

        except KeyboardInterrupt:
            pass
        finally:
            self.cap.release()
            self.tracker.cleanup()
            cv2.destroyAllWindows()
            print("[INFO] Stopped.")


if __name__ == "__main__":
    print("=" * 45)
    print("  GESTURE SPELL CASTING SYSTEM")
    print("  Hold finger count → PALM → Spell fires!")
    print("=" * 45)
    HologramSpellApp().run()
