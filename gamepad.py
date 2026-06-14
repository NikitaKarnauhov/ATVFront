import logging

import pygame
from pygame import joystick as pg_joystick
from PySide6.QtCore import QTimer, QObject

log = logging.getLogger(__name__)

_BUTTON_MAP = {
    0: 96,   # A
    1: 97,   # B
    2: 99,   # X
    3: 100,  # Y
    4: 102,  # L1
    5: 103,  # R1
    6: 108,  # Start/Back
    7: 109,  # Select
    8: 106,  # Left stick
    9: 107,  # Right stick
    10: 110, # Guide/Home
}

_AXIS_THRESHOLD = 0.5


class GamepadPoller(QObject):
    def __init__(self, on_key, parent=None):
        super().__init__(parent)
        self._on_key = on_key
        self._joystick = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._buttons_held = set()
        self._axis_held = set()
        self._paused = False

    def start(self):
        if self._joystick:
            self._paused = False
            return
        pygame.init()
        pg_joystick.init()
        count = pg_joystick.get_count()
        if count == 0:
            log.info("No gamepad connected")
            pygame.quit()
            return
        self._joystick = pg_joystick.Joystick(0)
        self._joystick.init()
        log.info("Gamepad: %s (%d axes, %d buttons)",
                  self._joystick.get_name(),
                  self._joystick.get_numaxes(),
                  self._joystick.get_numbuttons())
        self._timer.start(16)

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False
        self._buttons_held.clear()
        self._axis_held.clear()

    def stop(self):
        self._timer.stop()
        if self._joystick:
            self._joystick.quit()
            self._joystick = None
        pg_joystick.quit()
        pygame.quit()

    def _poll(self):
        if self._paused:
            return
        pygame.event.pump()
        if not self._joystick:
            return

        for btn in range(self._joystick.get_numbuttons()):
            code = _BUTTON_MAP.get(btn)
            if code is None:
                continue
            if self._joystick.get_button(btn):
                if btn not in self._buttons_held:
                    self._buttons_held.add(btn)
                    self._on_key(code)
            else:
                self._buttons_held.discard(btn)

        self._poll_axis(0, 21, 22)   # left stick X → LEFT, RIGHT
        self._poll_axis(1, 19, 20)   # left stick Y → UP, DOWN

        hat_count = self._joystick.get_numhats()
        for h in range(hat_count):
            hx, hy = self._joystick.get_hat(h)
            if hx == -1:
                self._emit_axis(f"hat{h}_left", 21)
            elif hx == 1:
                self._emit_axis(f"hat{h}_right", 22)
            if hy == 1:
                self._emit_axis(f"hat{h}_up", 19)
            elif hy == -1:
                self._emit_axis(f"hat{h}_down", 20)

    def _poll_axis(self, axis, neg_code, pos_code):
        val = self._joystick.get_axis(axis)
        neg_key = f"axis{axis}_neg"
        pos_key = f"axis{axis}_pos"

        if val < -_AXIS_THRESHOLD:
            if neg_key not in self._axis_held:
                self._axis_held.add(neg_key)
                self._on_key(neg_code)
            self._axis_held.discard(pos_key)
        elif val > _AXIS_THRESHOLD:
            if pos_key not in self._axis_held:
                self._axis_held.add(pos_key)
                self._on_key(pos_code)
            self._axis_held.discard(neg_key)
        else:
            self._axis_held.discard(neg_key)
            self._axis_held.discard(pos_key)

    def _emit_axis(self, key, code):
        if key not in self._axis_held:
            self._axis_held.add(key)
            self._on_key(code)
