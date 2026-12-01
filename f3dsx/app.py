"""Ponte DualSense -> Xbox 360 virtual (ViGEmBus)."""

from __future__ import annotations

import argparse
import logging
import threading
import time

from . import protocol as p
from .mapping import ALL_BUTTONS, XInputState, to_xinput

log = logging.getLogger("f3dsx")


def find_dualsense():
    import hid

    for info in hid.enumerate(p.SONY_VID, 0):
        if info.get("product_id") not in p.DUALSENSE_PIDS:
            continue
        # Ignora coleções HID que não são o gamepad (se o SO as expuser)
        if info.get("usage_page") not in (None, 0, 1):
            continue
        return info
    return None


class Feedback:
    """Guarda a vibração/LED pedidos pelo jogo (chamado da thread do ViGEm)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.large = 0
        self.small = 0
        self.led_number: int | None = None
        self.dirty = True

    def update(self, large: int, small: int, led_number: int) -> None:
        with self._lock:
            if (large, small, led_number) != (self.large, self.small, self.led_number):
                self.large, self.small, self.led_number = large, small, led_number
                self.dirty = True

    def take(self):
        with self._lock:
            if not self.dirty:
                return None
            self.dirty = False
            return self.large, self.small, self.led_number

    def force(self) -> None:
        with self._lock:
            self.dirty = True


class VirtualPad:
    def __init__(self, feedback: Feedback) -> None:
        import vgamepad as vg

        self._vg = vg
        self.pad = vg.VX360Gamepad()
        self._last: XInputState | None = None

        def on_notify(client, target, large_motor, small_motor, led_number, user_data):
            feedback.update(large_motor, small_motor, led_number)

        self.pad.register_notification(callback_function=on_notify)

    def apply(self, s: XInputState) -> None:
        if s == self._last:
            return
        for bit in ALL_BUTTONS:
            btn = self._vg.XUSB_BUTTON(bit)
            if s.buttons & bit:
                self.pad.press_button(button=btn)
            else:
                self.pad.release_button(button=btn)
        self.pad.left_trigger(value=s.left_trigger)
        self.pad.right_trigger(value=s.right_trigger)
        self.pad.left_joystick(x_value=s.lx, y_value=s.ly)
        self.pad.right_joystick(x_value=s.rx, y_value=s.ry)
        self.pad.update()
        self._last = s

    def neutral(self) -> None:
        self.pad.reset()
        self.pad.update()
        self._last = None


def run_session(info: dict, vpad: VirtualPad, feedback: Feedback, args) -> None:
    import hid

    bus = p.guess_bus(info)
    name = p.DUALSENSE_PIDS[info["product_id"]]
    dev = hid.device()
    dev.open_path(info["path"])
    log.info("%s conectado via %s", name, bus.value)

    seq = 0

    def send(**kw) -> None:
        nonlocal seq
        dev.write(p.build_output_report(bus, seq, **kw))
        seq = (seq + 1) & 0x0F

    try:
        # Lê a calibração: no Bluetooth isso ativa os relatórios completos (0x31)
        try:
            dev.get_feature_report(p.FEATURE_CALIBRATION, p.FEATURE_CALIBRATION_LEN)
        except OSError:
            log.debug("Não foi possível ler o feature report de calibração")

        send(lightbar=args.color, release_lightbar=True)
        feedback.force()

        while True:
            data = dev.read(p.READ_LEN, 100)  # lança OSError se desconectar
            if data:
                state = p.parse_input_report(data, bus)
                if state is not None:
                    vpad.apply(to_xinput(state, args.deadzone))

            fb = feedback.take()
            if fb is not None:
                large, small, led = fb
                if args.no_rumble:
                    large = small = 0
                else:
                    large = round(large * args.rumble_scale)
                    small = round(small * args.rumble_scale)
                leds = (p.PLAYER_LED_PATTERNS[led] if led is not None
                        and 0 <= led < len(p.PLAYER_LED_PATTERNS) else None)
                send(motor_left=large, motor_right=small,
                     lightbar=args.color, player_leds=leds)
    finally:
        try:
            send(lightbar=args.color)  # desliga a vibração ao sair
        except OSError:
            pass
        dev.close()


def parse_color(text: str) -> tuple[int, int, int]:
    text = text.strip().lstrip("#")
    if "," in text:
        parts = [int(x) for x in text.split(",")]
    elif len(text) == 6:
        parts = [int(text[i:i + 2], 16) for i in (0, 2, 4)]
    else:
        raise argparse.ArgumentTypeError("use R,G,B ou RRGGBB")
    if len(parts) != 3 or not all(0 <= c <= 255 for c in parts):
        raise argparse.ArgumentTypeError("cada componente deve estar entre 0 e 255")
    return tuple(parts)  # type: ignore[return-value]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="f3dsx", description="Emula um controle Xbox 360 a partir de um DualSense.")
    ap.add_argument("--deadzone", type=float, default=0.05,
                    help="deadzone radial dos analógicos, 0..0.9 (padrão 0.05)")
    ap.add_argument("--rumble-scale", type=float, default=1.0,
                    help="multiplicador da vibração, 0..1 (padrão 1.0)")
    ap.add_argument("--no-rumble", action="store_true", help="desativa a vibração")
    ap.add_argument("--color", type=parse_color, default=(16, 124, 16),
                    help="cor da lightbar, R,G,B ou RRGGBB (padrão verde Xbox)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    args.deadzone = max(0.0, min(0.9, args.deadzone))
    args.rumble_scale = max(0.0, min(1.0, args.rumble_scale))

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")

    feedback = Feedback()
    try:
        vpad = VirtualPad(feedback)
    except Exception as e:  # vgamepad lança erro genérico se o ViGEmBus faltar
        log.error("Falha ao criar o controle virtual: %s", e)
        log.error("Verifique se o driver ViGEmBus está instalado (veja o README).")
        return 1

    log.info("Controle Xbox 360 virtual criado. Aguardando DualSense... (Ctrl+C para sair)")
    waiting_logged = False
    try:
        while True:
            info = find_dualsense()
            if info is None:
                if not waiting_logged:
                    log.info("Nenhum DualSense encontrado; conecte via USB ou Bluetooth.")
                    waiting_logged = True
                time.sleep(1.0)
                continue
            waiting_logged = False
            try:
                run_session(info, vpad, feedback, args)
            except OSError as e:
                log.warning("DualSense desconectado (%s)", e)
            vpad.neutral()
            time.sleep(1.0)
    except KeyboardInterrupt:
        log.info("Encerrando.")
    finally:
        vpad.neutral()
    return 0
