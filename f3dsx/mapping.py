"""Converte o estado do DualSense para o formato XInput (Xbox 360).

Módulo puro: não depende de vgamepad, para poder ser testado em qualquer SO.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .protocol import DSState

# Bits de botão XUSB/XInput (mesmos valores de vgamepad.XUSB_BUTTON)
DPAD_UP = 0x0001
DPAD_DOWN = 0x0002
DPAD_LEFT = 0x0004
DPAD_RIGHT = 0x0008
START = 0x0010
BACK = 0x0020
LEFT_THUMB = 0x0040
RIGHT_THUMB = 0x0080
LEFT_SHOULDER = 0x0100
RIGHT_SHOULDER = 0x0200
GUIDE = 0x0400
A = 0x1000
B = 0x2000
X = 0x4000
Y = 0x8000

ALL_BUTTONS = (
    DPAD_UP, DPAD_DOWN, DPAD_LEFT, DPAD_RIGHT, START, BACK, LEFT_THUMB,
    RIGHT_THUMB, LEFT_SHOULDER, RIGHT_SHOULDER, GUIDE, A, B, X, Y,
)

# Botão do DualSense -> botão Xbox
BUTTON_MAP = {
    "cross": A,
    "circle": B,
    "square": X,
    "triangle": Y,
    "l1": LEFT_SHOULDER,
    "r1": RIGHT_SHOULDER,
    "l3": LEFT_THUMB,
    "r3": RIGHT_THUMB,
    "options": START,
    "create": BACK,
    "touchpad": BACK,  # clique no touchpad também funciona como View/Back
    "ps": GUIDE,
}

# Valor do "hat" (0 = cima, sentido horário) -> direções
DPAD_MAP = {
    0: DPAD_UP,
    1: DPAD_UP | DPAD_RIGHT,
    2: DPAD_RIGHT,
    3: DPAD_DOWN | DPAD_RIGHT,
    4: DPAD_DOWN,
    5: DPAD_DOWN | DPAD_LEFT,
    6: DPAD_LEFT,
    7: DPAD_UP | DPAD_LEFT,
}


@dataclass(frozen=True)
class XInputState:
    buttons: int = 0
    left_trigger: int = 0
    right_trigger: int = 0
    lx: int = 0
    ly: int = 0
    rx: int = 0
    ry: int = 0


def _axis(v: int) -> float:
    """0..255 -> -1.0..1.0"""
    return max(-1.0, min(1.0, (v - 127.5) / 127.5))


def _stick(x: int, y: int, deadzone: float) -> tuple[int, int]:
    """Converte um analógico (0..255, Y para baixo) para XInput (±32767, Y para cima),
    aplicando deadzone radial com reescalonamento."""
    fx, fy = _axis(x), -_axis(y)
    mag = math.hypot(fx, fy)
    if mag <= deadzone or mag == 0.0:
        return 0, 0
    scale = min(1.0, (mag - deadzone) / (1.0 - deadzone)) / mag
    fx, fy = fx * scale, fy * scale
    to_int = lambda f: max(-32768, min(32767, round(f * 32767)))
    return to_int(fx), to_int(fy)


def to_xinput(state: DSState, deadzone: float = 0.05) -> XInputState:
    buttons = 0
    for attr, bit in BUTTON_MAP.items():
        if getattr(state, attr):
            buttons |= bit
    buttons |= DPAD_MAP.get(state.dpad, 0)

    lx, ly = _stick(state.lx, state.ly, deadzone)
    rx, ry = _stick(state.rx, state.ry, deadzone)
    return XInputState(
        buttons=buttons,
        left_trigger=state.l2,
        right_trigger=state.r2,
        lx=lx, ly=ly, rx=rx, ry=ry,
    )
