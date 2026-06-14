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
_POLL_INTERVAL = 16
_RESCAN_TICKS = 60  # ~1s


class GamepadPoller(QObject):
    def __init__(self, on_key, parent=None):
        super().__init__(parent)
        self._on_key = on_key
        self._joystick = None
        self._buttons_held = set()
        self._axis_held = set()
        self._paused = False
        self._initialized = False
        self._ticks = 0

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)

    def start(self):
        if not self._initialized:
            pygame.init()
            pg_joystick.init()
            self._initialized = True
        self._poll_timer.start(_POLL_INTERVAL)

    def stop(self):
        self._poll_timer.stop()
        self._close_joystick()
        if self._initialized:
            pg_joystick.quit()
            pygame.quit()
            self._initialized = False

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False
        self._buttons_held.clear()
        self._axis_held.clear()

    def _open(self, index):
        if self._joystick:
            self._close_joystick()
        try:
            self._joystick = pg_joystick.Joystick(index)
            self._joystick.init()
            log.info("Gamepad: %s (%d axes, %d buttons, %d hats)",
                      self._joystick.get_name(),
                      self._joystick.get_numaxes(),
                      self._joystick.get_numbuttons(),
                      self._joystick.get_numhats())
        except pygame.error as e:
            log.warning("Cannot open gamepad: %s", e)
            self._joystick = None

    def _close_joystick(self):
        if self._joystick:
            try:
                self._joystick.quit()
            except pygame.error:
                pass
            self._joystick = None
        self._buttons_held.clear()
        self._axis_held.clear()

    def _poll(self):
        self._ticks += 1
        if self._paused:
            return

        for event in pygame.event.get():
            if event.type == pygame.JOYDEVICEADDED:
                log.info("Gamepad connected (event)")
                self._open(event.device_index)
            elif event.type == pygame.JOYDEVICEREMOVED:
                if self._joystick and self._joystick.get_instance_id() == event.instance_id:
                    log.info("Gamepad disconnected (event)")
                    self._close_joystick()

        if self._joystick and not self._joystick.get_init():
            self._close_joystick()

        if not self._joystick:
            if self._ticks % _RESCAN_TICKS == 0:
                count = pg_joystick.get_count()
                if count > 0:
                    self._open(0)
            return

        try:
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

            self._poll_axis(0, 21, 22)
            self._poll_axis(1, 19, 20)

            for h in range(self._joystick.get_numhats()):
                hx, hy = self._joystick.get_hat(h)
                if hx == -1:
                    self._emit_axis(f"hat{h}_left", 21)
                elif hx == 1:
                    self._emit_axis(f"hat{h}_right", 22)
                else:
                    self._axis_held.discard(f"hat{h}_left")
                    self._axis_held.discard(f"hat{h}_right")
                if hy == 1:
                    self._emit_axis(f"hat{h}_up", 19)
                elif hy == -1:
                    self._emit_axis(f"hat{h}_down", 20)
                else:
                    self._axis_held.discard(f"hat{h}_up")
                    self._axis_held.discard(f"hat{h}_down")
        except pygame.error:
            log.info("Gamepad read error — disconnected")
            self._close_joystick()

    def _poll_axis(self, axis, neg_code, pos_code):
        val = self._joystick.get_axis(axis)
        neg_key = f"axis{axis}_neg"
        pos_key = f"axis{axis}_pos"

        if val < -_AXIS_THRESHOLD:
            self._emit_axis(neg_key, neg_code)
        elif val > _AXIS_THRESHOLD:
            self._emit_axis(pos_key, pos_code)
        else:
            self._axis_held.discard(neg_key)
            self._axis_held.discard(pos_key)

    def _emit_axis(self, key, code):
        if key not in self._axis_held:
            self._axis_held.add(key)
            self._on_key(code)
