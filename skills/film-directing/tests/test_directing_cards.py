"""Keep optional directing examples discoverable independently."""
import json
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "tools"))
from knowledge import load_catalog, search


class DirectingCards(unittest.TestCase):
    def test_independent_cards(self):
        entries = json.loads((SKILL / "knowledge.json").read_text(encoding="utf-8"))["entries"]
        for entry in entries:
            self.assertFalse(entry["requires"], entry["id"])

    def test_case_routes(self):
        entries = load_catalog(SKILL.parent)
        for query, target in [
            ("开放式短片创意", "script-to-shot"),
            ("如何对不同创意取舍", "creative-choice"),
            ("分镜审查", "directing-review"),
            ("创意复看", "creative-review"),
            ("分镜迭代优化", "revision-loop"),
            ("分镜失败对照", "failure-pairs"),
            ("预演射线命中仍然看不清", "targeted-diagnosis"),
        ]:
            with self.subTest(query=query):
                self.assertEqual(search(entries, query)[0]["id"], "film-directing." + target)


if __name__ == "__main__":
    unittest.main()
