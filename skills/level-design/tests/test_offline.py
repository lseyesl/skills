"""Documentation contracts only. The skill itself runs by reading Markdown."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "references"


def read(path):
    return path.read_text(encoding="utf-8")


class Offline(unittest.TestCase):
    def test_direct_entry_and_local_links(self):
        home = read(ROOT / "SKILL.md")
        documents = set(REF.rglob("*.md"))
        linked = {ROOT / p for p in re.findall(r"\]\((references/[^)]+\.md)\)", home)}
        self.assertEqual(documents, linked)
        for path in [ROOT / "SKILL.md", *documents]:
            body = read(path)
            self.assertNotRegex(body, r"https?://|lookup\.py|knowledge\.json")
            for target in re.findall(r"\]\(([^)]+)\)", body):
                dest = (path.parent / target).resolve()
                self.assertIn(ROOT, dest.parents)
                self.assertTrue(dest.is_file(), target)

    def test_markdown_only(self):
        documents = {ROOT / "SKILL.md", ROOT / "SOURCES.md", *REF.rglob("*.md")}
        for path in documents:
            for link in re.findall(r"\]\(([^)]+)\)", read(path)):
                if "://" in link:
                    self.assertEqual(path.name, "SOURCES.md")
                else:
                    self.assertIn((path.parent / link).resolve(), documents)
        self.assertIn("可选工具", read(REF / "events.md"))

    def test_page_provenance(self):
        sources = read(ROOT / "SOURCES.md")
        rows = re.findall(r"^- (\d+) \[(.+?)\]\((https://[^)]+)\).*?\]\((references/[^)]+)\)$",
                          sources, re.M)
        self.assertEqual(len(set(row[2] for row in rows)), len(rows))
        self.assertTrue(set(range(1, 95)) <= {int(row[0]) for row in rows})
        found = {}
        for path in REF.rglob("*.md"):
            for part in re.split(r"(?m)^### (?=\d+ )", read(path))[1:]:
                number = int(part.split()[0])
                self.assertNotIn(number, found)
                self.assertIn("**实践**", part)
                found[number] = path, part.splitlines()[0]
        self.assertEqual(len(rows), len(found))
        for key, title, _, target in rows:
            path, heading = found[int(key)]
            self.assertEqual(ROOT / target, path)
            self.assertIn(title, heading)

    def test_acceptance_has_evidence(self):
        ids = set()
        for path in REF.rglob("*.md"):
            body = read(path).split("## 验收与复测\n")[-1]
            rows = re.findall(r"^\|([a-z]+-\d+) (.*)$", body, re.M)
            self.assertTrue(rows, path)
            for key, row in rows:
                self.assertNotIn(key, ids)
                ids.add(key)
                cells = row.rstrip("|").split("|")
                self.assertEqual(len(cells), 4, key)
                self.assertTrue(all(x.strip() for x in cells), key)

    def test_symptoms_have_direct_answers(self):
        home = read(ROOT / "SKILL.md")
        cases = [
            ("2D 平台跳跃", "blockout", ["最后可起跳", "jump-1"]),
            ("竞速", "pacing", ["制动距离", "race-1"]),
            ("回合制", "events", ["撤销", "turn-1"]),
            ("多人竞技", "combat", ["换边", "回援"]),
            ("开门后读档追兵卡住", "doors", ["铰链", "终点误差", "door-2"]),
            ("追逐节奏", "pacing", ["不可逆", "转向"]),
            ("阴影闪烁", "lighting", ["固定", "烘焙"]),
            ("终点误差", "navigation", ["请求目标", "隔墙"]),
            ("钥匙门软锁", "events", ["宝箱", "消耗品"]),
            ("遮挡剔除", "optimization", ["填充率", "实例化"]),
            ("关卡白盒", "blockout", ["台阶", "斜穿"]),
        ]
        for symptom, name, evidence in cases:
            target = "references/" + name + ".md"
            self.assertTrue(any(symptom in line and target in line for line in home.splitlines()), symptom)
            for term in evidence:
                self.assertIn(term, read(ROOT / target), symptom)

    def test_metrics(self):
        for key, terms in {
            "space": ["32 × 72", "1.25 × 2.5", "91.49°"],
            "classic": ["32 × 32 × 56", "244、43", "64 × 88"],
            "systems": ["非科学估计", "100–400", "16.67", "P95"],
        }.items():
            body = read(REF / "metrics" / (key + ".md"))
            for term in terms:
                self.assertIn(term, body)
            for block in body.split("\n\n"):
                if block.startswith("|"):
                    self.assertEqual(len({line.count("|") for line in block.splitlines()}), 1)


if __name__ == "__main__":
    unittest.main()
