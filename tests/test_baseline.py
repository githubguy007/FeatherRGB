"""Offline characterization of the 2023 application. No hardware imports or credentials."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "firmware/code.py"
TREE = ast.parse(SOURCE.read_bytes())


class Baseline(unittest.TestCase):
    def setUp(self):
        self.env = {"print": lambda *args: None, "correct_range": 3}
        for color in ("red", "green", "blue"):
            self.env[color] = SimpleNamespace(duty_cycle=0)
            self.env[color + "_progress_bar"] = SimpleNamespace()
            self.env[color + "_progress_label"] = SimpleNamespace()
        callbacks = [n for n in TREE.body if isinstance(n, ast.FunctionDef)
                     and n.name in ("connected", "message")]
        # Run only the two callbacks with fake outputs, never the startup or main loop.
        exec(compile(ast.Module(callbacks, type_ignores=[]), "callbacks", "exec"), self.env)

    def test_feeds(self):
        subscriptions = []
        self.env["connected"](SimpleNamespace(subscribe=subscriptions.append))
        self.assertEqual(subscriptions, ["neopixel"])
        publishes = [ast.unparse(n) for n in ast.walk(TREE) if isinstance(n, ast.Call)
                     and getattr(n.func, "attr", "") == "publish"]
        self.assertEqual(publishes, ["io.publish('random', timestamp)"])

    def test_color(self):
        for color in ("#000000", "#FF8000", "#1122EE", "#FFFFFF"):
            self.env["message"](None, "neopixel", color)
            for i, name in enumerate(("red", "green", "blue")):
                value = int(color[1+i*2:3+i*2], 16)
                self.assertEqual(self.env[name].duty_cycle, value * 256)
                self.assertEqual(self.env[name+"_progress_bar"].value, (value+3)*100//256)
                self.assertEqual(self.env[name+"_progress_label"].text, f"{(value+2)*100//256}%")

    def test_other_feed_ignored(self):
        self.env["message"](None, "random", "#FFFFFF")
        self.assertTrue(all(self.env[c].duty_cycle == 0 for c in ("red", "green", "blue")))

    def test_original_invalid_color_behavior(self):
        with self.assertRaises(ValueError):
            self.env["message"](None, "neopixel", "#GG0000")

    def test_channels(self):
        assignments = {ast.unparse(n.targets[0]): ast.unparse(n.value)
                       for n in TREE.body if isinstance(n, ast.Assign)}
        self.assertEqual(assignments["enable"], "digitalio.DigitalInOut(board.D10)")
        self.assertEqual(assignments["enable.value"], "True")
        for pin, channel in enumerate(("red", "green", "blue"), 11):
            self.assertEqual(assignments[channel],
                             f"pwmio.PWMOut(board.D{pin}, duty_cycle=0, frequency=20000)")


if __name__ == "__main__":
    unittest.main()
