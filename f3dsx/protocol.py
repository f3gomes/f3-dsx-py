"""Protocolo HID do DualSense: decodificação de input e montagem de output.

Módulo puro (sem dependências externas) para poder ser testado em qualquer SO.
Layout baseado no driver hid-playstation do kernel Linux.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from enum import Enum

SONY_VID = 0x054C
DUALSENSE_PIDS = {
    0x0CE6: "DualSense",
    0x0DF2: "DualSense Edge",
}

# IDs de relatório
USB_INPUT_ID = 0x01
BT_INPUT_ID = 0x31          # relatório completo via Bluetooth
BT_SIMPLE_INPUT_ID = 0x01   # relatório reduzido enviado antes do "modo completo"
USB_OUTPUT_ID = 0x02
BT_OUTPUT_ID = 0x31
FEATURE_CALIBRATION = 0x05  # ler este feature report ativa o modo completo no BT
FEATURE_CALIBRATION_LEN = 41

USB_OUTPUT_LEN = 48
BT_OUTPUT_LEN = 78
READ_LEN = 78               # cobre USB (64) e BT (78)

# Estados do D-pad (nibble baixo do primeiro byte de botões)
DPAD_NEUTRAL = 8

# LEDs de jogador (mesmo padrão do kernel Linux) para os slots XInput 1..4
PLAYER_LED_PATTERNS = (0b00100, 0b01010, 0b10101, 0b11011)


class Bus(Enum):
    USB = "usb"
    BLUETOOTH = "bluetooth"


@dataclass
class DSState:
    """Estado decodificado do controle. Eixos/gatilhos em 0..255."""

    lx: int = 128
    ly: int = 128
    rx: int = 128
    ry: int = 128
    l2: int = 0
    r2: int = 0
    dpad: int = DPAD_NEUTRAL
    square: bool = False
    cross: bool = False
    circle: bool = False
    triangle: bool = False
    l1: bool = False
    r1: bool = False
    create: bool = False
    options: bool = False
    l3: bool = False
    r3: bool = False
    ps: bool = False
    touchpad: bool = False
    mute: bool = False


def _decode(lx, ly, rx, ry, l2, r2, b0, b1, b2) -> DSState:
    return DSState(
        lx=lx, ly=ly, rx=rx, ry=ry, l2=l2, r2=r2,
        dpad=b0 & 0x0F,
        square=bool(b0 & 0x10),
        cross=bool(b0 & 0x20),
        circle=bool(b0 & 0x40),
        triangle=bool(b0 & 0x80),
        l1=bool(b1 & 0x01),
        r1=bool(b1 & 0x02),
        create=bool(b1 & 0x10),
        options=bool(b1 & 0x20),
        l3=bool(b1 & 0x40),
        r3=bool(b1 & 0x80),
        ps=bool(b2 & 0x01),
        touchpad=bool(b2 & 0x02),
        mute=bool(b2 & 0x04),
    )


def parse_input_report(data, bus: Bus) -> DSState | None:
    """Decodifica um relatório de input (com o byte de report ID em data[0]).

    Retorna None para relatórios desconhecidos/curtos.
    """
    if not data:
        return None
    rid = data[0]

    if bus is Bus.USB:
        if rid != USB_INPUT_ID or len(data) < 11:
            return None
        off = 1
    else:
        if rid == BT_INPUT_ID and len(data) >= 12:
            off = 2  # data[1] é seq/tag
        elif rid == BT_SIMPLE_INPUT_ID and len(data) >= 10:
            d = data
            return _decode(d[1], d[2], d[3], d[4], d[8], d[9], d[5], d[6], d[7])
        else:
            return None

    d = data
    return _decode(
        d[off], d[off + 1], d[off + 2], d[off + 3],
        d[off + 4], d[off + 5],
        d[off + 7], d[off + 8], d[off + 9],
    )


def build_output_report(
    bus: Bus,
    seq: int = 0,
    *,
    motor_left: int = 0,
    motor_right: int = 0,
    lightbar: tuple[int, int, int] | None = None,
    player_leds: int | None = None,
    release_lightbar: bool = False,
) -> bytes:
    """Monta o output report (vibração, lightbar, LEDs de jogador).

    motor_left = motor grande (baixa frequência), motor_right = motor pequeno.
    """
    common = bytearray(47)
    # valid_flag0: bit0 vibração compatível, bit1 seleciona haptics->rumble
    common[0] = 0x01 | 0x02
    flag1 = 0
    if lightbar is not None:
        flag1 |= 0x04
        common[44], common[45], common[46] = (max(0, min(255, c)) for c in lightbar)
    if player_leds is not None:
        flag1 |= 0x10
        common[43] = player_leds & 0x1F
    common[1] = flag1
    common[2] = max(0, min(255, motor_right))
    common[3] = max(0, min(255, motor_left))
    if release_lightbar:
        # Libera a lightbar da animação de inicialização do firmware
        common[38] |= 0x02      # valid_flag2: lightbar setup
        common[41] = 0x02       # lightbar_setup: LIGHT_OUT

    if bus is Bus.USB:
        return bytes([USB_OUTPUT_ID]) + bytes(common)

    report = bytearray(BT_OUTPUT_LEN)
    report[0] = BT_OUTPUT_ID
    report[1] = (seq & 0x0F) << 4
    report[2] = 0x10  # tag
    report[3:3 + len(common)] = common
    crc = zlib.crc32(bytes([0xA2]) + bytes(report[:-4])) & 0xFFFFFFFF
    report[-4:] = crc.to_bytes(4, "little")
    return bytes(report)


def guess_bus(device_info: dict) -> Bus:
    """Descobre se o dispositivo está em USB ou Bluetooth a partir do hid.enumerate()."""
    bus_type = device_info.get("bus_type")
    # hidapi >= 0.14: 1 = USB, 2 = Bluetooth
    if bus_type == 2:
        return Bus.BLUETOOTH
    if bus_type == 1:
        return Bus.USB
    path = device_info.get("path", b"")
    if isinstance(path, bytes):
        path = path.decode(errors="ignore")
    path = path.upper()
    # GUID do serviço HID sobre Bluetooth / enumerador BT do Windows
    if "00001124-0000-1000-8000-00805F9B34FB" in path or "BTHENUM" in path or "BTHLEDEVICE" in path:
        return Bus.BLUETOOTH
    return Bus.USB
