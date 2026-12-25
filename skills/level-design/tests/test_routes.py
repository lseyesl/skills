import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from routes import check


class Routes(unittest.TestCase):
    def setUp(self):
        self.graph = json.loads((ROOT / "examples/village.json").read_text(encoding="utf-8"))

    def test_return_with_key(self):
        result = check(self.graph)
        self.assertEqual(result["trapped_states"], 0)
        self.assertEqual(result["winning_route"].count("井边"), 2)

    def test_trap_with_win(self):
        self.graph["nodes"]["坑"] = []
        self.graph["edges"].extend([["井边", "坑", []], ["坑", "井边", ["印"]]])
        result = check(self.graph)
        self.assertTrue(result["winning_route"])
        self.assertEqual(result["trap_route"], ["村口", "井边", "坑"])
        self.assertEqual(result["trapped_states"], 1)

    def test_key_behind_door(self):
        self.graph["nodes"].update({"地窖": [], "祠堂": ["印"]})
        self.assertFalse(check(self.graph)["winning_route"])

    def test_invalid_and_limit(self):
        with self.assertRaises(ValueError):
            check(self.graph, limit=1)
        self.graph["edges"].append(["井边", "未知", []])
        with self.assertRaises(ValueError):
            check(self.graph)


if __name__ == "__main__":
    unittest.main()
