import unittest
import zlib

from f3dsx import mapping as m
from f3dsx import protocol as p


def usb_report(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0, b0=0x08, b1=0, b2=0):
    d = bytearray(64)
    d[0] = 0x01
    d[1:7] = bytes([lx, ly, rx, ry, l2, r2])
    d[8], d[9], d[10] = b0, b1, b2
    return list(d)


def bt_report(**kw):
    usb = usb_report(**kw)
    d = bytearray(78)
    d[0] = 0x31
    d[1] = 0x00
    d[2:2 + 63] = bytes(usb[1:64])
    return list(d)


class ParseTests(unittest.TestCase):
    def test_usb_buttons_and_axes(self):
        s = p.parse_input_report(
            usb_report(lx=0, ly=255, l2=200, b0=0x20 | 0x02, b1=0x01 | 0x20, b2=0x01), p.Bus.USB)
        self.assertEqual((s.lx, s.ly, s.l2), (0, 255, 200))
        self.assertTrue(s.cross and s.l1 and s.options and s.ps)
        self.assertFalse(s.circle or s.r1 or s.touchpad)
        self.assertEqual(s.dpad, 2)

    def test_bt_full_matches_usb(self):
        kw = dict(lx=10, ry=99, r2=255, b0=0x80 | 0x04, b1=0xC0, b2=0x02)
        self.assertEqual(p.parse_input_report(bt_report(**kw), p.Bus.BLUETOOTH),
                         p.parse_input_report(usb_report(**kw), p.Bus.USB))

    def test_bt_simple_report(self):
        d = [0x01, 1, 2, 3, 4, 0x10 | 0x08, 0x02, 0x00, 50, 60]
        s = p.parse_input_report(d, p.Bus.BLUETOOTH)
        self.assertEqual((s.lx, s.ly, s.rx, s.ry, s.l2, s.r2), (1, 2, 3, 4, 50, 60))
        self.assertTrue(s.square and s.r1)

    def test_unknown_report(self):
        self.assertIsNone(p.parse_input_report([0x05, 0, 0], p.Bus.USB))
        self.assertIsNone(p.parse_input_report([], p.Bus.USB))


class OutputTests(unittest.TestCase):
    def test_usb_output(self):
        r = p.build_output_report(p.Bus.USB, motor_left=200, motor_right=100,
                                  lightbar=(1, 2, 3), player_leds=0b00100)
        self.assertEqual(len(r), p.USB_OUTPUT_LEN)
        self.assertEqual(r[0], 0x02)
        self.assertEqual((r[3], r[4]), (100, 200))
        self.assertEqual(r[2], 0x14)
        self.assertEqual(r[44], 0b00100)
        self.assertEqual(tuple(r[45:48]), (1, 2, 3))

    def test_bt_output_crc(self):
        r = p.build_output_report(p.Bus.BLUETOOTH, seq=5, motor_left=255)
        self.assertEqual(len(r), p.BT_OUTPUT_LEN)
        self.assertEqual((r[0], r[1], r[2]), (0x31, 0x50, 0x10))
        self.assertEqual(r[6], 255)  # motor_left no offset common+3
        crc = zlib.crc32(b"\xa2" + r[:-4]) & 0xFFFFFFFF
        self.assertEqual(int.from_bytes(r[-4:], "little"), crc)

    def test_guess_bus(self):
        self.assertIs(p.guess_bus({"bus_type": 2}), p.Bus.BLUETOOTH)
        self.assertIs(p.guess_bus({"bus_type": 1}), p.Bus.USB)
        bt_path = rb"\\?\HID#{00001124-0000-1000-8000-00805f9b34fb}_VID&0002054c_PID&0ce6#..."
        self.assertIs(p.guess_bus({"path": bt_path}), p.Bus.BLUETOOTH)
        self.assertIs(p.guess_bus({"path": rb"\\?\HID#VID_054C&PID_0CE6&MI_03#..."}), p.Bus.USB)


class MappingTests(unittest.TestCase):
    def test_buttons(self):
        s = p.DSState(cross=True, triangle=True, create=True, ps=True, dpad=7)
        x = m.to_xinput(s)
        self.assertEqual(x.buttons, m.A | m.Y | m.BACK | m.GUIDE | m.DPAD_UP | m.DPAD_LEFT)

    def test_neutral(self):
        self.assertEqual(m.to_xinput(p.DSState()), m.XInputState())

    def test_sticks_direction_and_range(self):
        full = m.to_xinput(p.DSState(lx=255, ly=0), deadzone=0.0)
        self.assertAlmostEqual(full.lx, full.ly, delta=200)       # diagonal ~45°
        x_only = m.to_xinput(p.DSState(lx=255), deadzone=0.0)
        self.assertEqual(x_only.lx, 32767)
        self.assertLess(abs(x_only.ly), 200)
        x = m.to_xinput(p.DSState(lx=255, ly=0, rx=0, ry=255), deadzone=0.0)
        self.assertGreater(x.ly, 20000)   # para cima no DualSense = Y positivo no XInput
        self.assertLess(x.rx, -20000)
        self.assertLess(x.ry, -20000)
        for v in (x.lx, x.ly, x.rx, x.ry):
            self.assertTrue(-32768 <= v <= 32767)

    def test_deadzone(self):
        x = m.to_xinput(p.DSState(lx=133, ly=124), deadzone=0.1)
        self.assertEqual((x.lx, x.ly), (0, 0))

    def test_triggers(self):
        x = m.to_xinput(p.DSState(l2=12, r2=255))
        self.assertEqual((x.left_trigger, x.right_trigger), (12, 255))


if __name__ == "__main__":
    unittest.main()
