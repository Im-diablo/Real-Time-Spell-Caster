"""
spell_caster.py — Gesture SEQUENCE spell system.
Detects gesture transitions: prep gesture → trigger gesture = spell cast.
Example: TWO (2 fingers) → PALM (open hand).
"""

import time
from enum import Enum, auto
from config import (
    SEQUENCE_MAP, SEQUENCE_PREP_TIME, SEQUENCE_TRANSITION_WINDOW,
    COOLDOWN_DURATION, SPELL_EFFECT_DURATION,
)


class CastState(Enum):
    IDLE = auto()        # Waiting for a prep gesture
    PREPPING = auto()    # Holding a prep gesture
    READY = auto()       # Prep done, waiting for trigger gesture
    CASTING = auto()     # Spell active
    COOLDOWN = auto()    # Waiting after cast


class SpellEvent:
    """A single active spell effect."""

    def __init__(self, spell_name: str, origin: tuple):
        self.spell_name = spell_name
        self.time = time.time()
        self.origin = origin
        self.progress = 0.0

    @property
    def age(self) -> float:
        return time.time() - self.time

    @property
    def alive(self) -> bool:
        return self.age < SPELL_EFFECT_DURATION

    def update(self):
        self.progress = min(1.0, self.age / SPELL_EFFECT_DURATION)


class SpellCaster:
    """
    Gesture sequence state machine.

    Flow:
        IDLE → detect prep gesture (FIST/ONE/TWO/THREE/FOUR) → PREPPING
        PREPPING → hold for SEQUENCE_PREP_TIME → READY
        READY → detect PALM within TRANSITION_WINDOW → CASTING (spell fires!)
        READY → timeout → IDLE
        CASTING → effect plays → COOLDOWN
        COOLDOWN → wait → IDLE
    """

    def __init__(self):
        self.state = CastState.IDLE
        self._prep_gesture = None
        self._prep_start = 0.0
        self._ready_start = 0.0
        self._last_cast = 0.0
        self.spell_events: list[SpellEvent] = []
        self.charge_progress = 0.0
        self._pending_spell = None  # Name of spell about to fire

    def update(self, gesture: str, palm_center: tuple):
        """Advance state machine each frame."""
        now = time.time()

        # Clean up expired spell events
        self.spell_events = [e for e in self.spell_events if e.alive]
        for e in self.spell_events:
            e.update()

        # ── COOLDOWN ──
        if self.state == CastState.COOLDOWN:
            self.charge_progress = 0.0
            if now - self._last_cast > COOLDOWN_DURATION:
                self.state = CastState.IDLE
            return

        # ── CASTING ──
        if self.state == CastState.CASTING:
            self.state = CastState.COOLDOWN
            self._last_cast = now
            self.charge_progress = 0.0
            return

        # ── IDLE ──
        if self.state == CastState.IDLE:
            self.charge_progress = 0.0
            self._pending_spell = None
            # Check if current gesture is a valid "prep" gesture
            prep_gestures = {seq[0] for seq in SEQUENCE_MAP.keys()}
            if gesture in prep_gestures:
                self.state = CastState.PREPPING
                self._prep_gesture = gesture
                self._prep_start = now
            return

        # ── PREPPING ──
        if self.state == CastState.PREPPING:
            if gesture != self._prep_gesture:
                # Gesture broke — check if they transitioned into a valid trigger.
                elapsed = now - self._prep_start
                valid_triggers = self._triggers_for_prep(self._prep_gesture)
                if gesture in valid_triggers and elapsed >= SEQUENCE_PREP_TIME * 0.5:
                    spell = SEQUENCE_MAP.get((self._prep_gesture, gesture))
                    if spell:
                        self._fire_spell(spell, palm_center)
                        return
                # Otherwise reset
                self.state = CastState.IDLE
                self.charge_progress = 0.0
                return

            elapsed = now - self._prep_start
            self.charge_progress = min(1.0, elapsed / SEQUENCE_PREP_TIME)

            if elapsed >= SEQUENCE_PREP_TIME:
                # Prep complete — move to READY
                self.state = CastState.READY
                self._ready_start = now
                self._pending_spell = self._default_pending_spell(self._prep_gesture)
            return

        # ── READY ──
        if self.state == CastState.READY:
            elapsed = now - self._ready_start

            # Timeout — go back to idle
            if elapsed > SEQUENCE_TRANSITION_WINDOW:
                self.state = CastState.IDLE
                self.charge_progress = 0.0
                self._pending_spell = None
                return

            self.charge_progress = 1.0  # Fully charged, pulsing

            # Trigger can be any configured follow-up gesture for this prep.
            spell = SEQUENCE_MAP.get((self._prep_gesture, gesture))
            if spell:
                self._fire_spell(spell, palm_center)
                return

            self._pending_spell = self._default_pending_spell(self._prep_gesture)

            # Still holding prep or in between — that's fine
            return

    def _fire_spell(self, spell_name: str, origin: tuple):
        """Create spell event and transition to CASTING."""
        event = SpellEvent(spell_name, origin)
        self.spell_events.append(event)
        self.state = CastState.CASTING
        self._pending_spell = None
        print(f"[CAST] {spell_name} at {origin}")

    @staticmethod
    def _triggers_for_prep(prep_gesture: str | None) -> set[str]:
        if prep_gesture is None:
            return set()
        return {trigger for (prep, trigger) in SEQUENCE_MAP.keys() if prep == prep_gesture}

    @staticmethod
    def _default_pending_spell(prep_gesture: str | None) -> str | None:
        if prep_gesture is None:
            return None
        candidates = [
            spell for (prep, _trigger), spell in SEQUENCE_MAP.items() if prep == prep_gesture
        ]
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]
        return "/".join(candidates[:2]) + ("..." if len(candidates) > 2 else "")

    @property
    def state_name(self) -> str:
        return self.state.name

    @property
    def is_ready(self) -> bool:
        return self.state == CastState.READY

    @property
    def pending_spell(self) -> str | None:
        return self._pending_spell

    def reset(self):
        self.state = CastState.IDLE
        self.charge_progress = 0.0
        self._prep_gesture = None
        self._pending_spell = None
