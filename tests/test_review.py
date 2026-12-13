"""Run the same commands a reader uses and check the results, including failures."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class ReviewExample(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.out = self.workspace / "review with spaces"
        self.create()

    def command(self, *args, expected=0):
        run = subprocess.run([sys.executable, "-B", *map(str, args)], cwd=self.workspace,
                             capture_output=True, encoding="utf-8", timeout=25)
        self.assertEqual(run.returncode, expected, run.stderr or run.stdout)
        return run.stdout

    def create(self, expected=0):
        return self.command(ROOT / "examples/review.py", "--out-dir", self.out, expected=expected)

    def test_actual_gate_exit_codes(self):
        for version, code in (("before", 1), ("after", 0)):
            with self.subTest(version=version):
                slides = json.loads(self.command(ROOT / "scripts/gate_pptx_font_floor.py", "--pptx",
                                                 self.out / (version + ".pptx"), expected=code))
                edit = json.loads(self.command(ROOT / "scripts/video_gate.py", "timeline", "--spec",
                                               self.out / (version + ".json"), expected=code))
                self.assertIs(slides["pass"], code == 0)
                self.assertIs(edit["pass"], code == 0)
                if code:
                    self.assertEqual(slides["violations"][0]["code"], "PPTX_FONT_BELOW_ABSOLUTE_FLOOR")
                    self.assertEqual(edit["errors"], ["cuts[1]: gap at frame 48"])
                else:
                    self.assertEqual(slides["slides"][0]["min_font_pt"], 16)
                    self.assertEqual(edit["measurements"]["total_frames"], 96)

    def test_only_the_intended_values_change(self):
        with ZipFile(self.out / "before.pptx") as old, ZipFile(self.out / "after.pptx") as new:
            self.assertEqual(set(old.namelist()), set(new.namelist()))
            self.assertIsNone(new.testzip())
            changed = [p for p in old.namelist() if old.read(p) != new.read(p)]
            self.assertEqual(changed, ["ppt/slides/slide1.xml"])
            self.assertEqual(old.read(changed[0]).replace(b'sz="1200"', b'sz="1800"'), new.read(changed[0]))
            for part in old.namelist():
                self.assertFalse(part.endswith((".bin", ".exe", ".js")))
                if part.endswith(".rels"):
                    self.assertNotIn(b'TargetMode="External"', old.read(part))
        spec = json.loads((self.out / "before.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["cuts"][1]["start"], 49)
        spec["cuts"][1]["start"] = 48
        self.assertEqual(spec, json.loads((self.out / "after.json").read_text(encoding="utf-8")))

    def test_review_is_portable_and_will_not_overwrite_files(self):
        page = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("<polyline"), 10)
        self.assertNotIn("<script", page.lower())
        for path in ("before.pptx", "after.pptx", "before.json", "after.json", "results.json"):
            self.assertIn(f'href="{path}"', page)
            self.assertTrue((self.out / path).is_file())
        for text in (page, (self.out / "results.json").read_text(encoding="utf-8")):
            self.assertNotIn(str(ROOT), text)
            self.assertNotIn(str(self.workspace), text)
        def hashes():
            return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.out.iterdir()}
        before = hashes()
        self.create(expected=2)
        self.assertEqual(before, hashes())


if __name__ == "__main__":
    unittest.main()
