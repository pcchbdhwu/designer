"""Keep the public installation instructions and executable examples in sync."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class PublicPackage(unittest.TestCase):
    def test_entry_and_directory_config_agree(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        header = skill.split("---\n", 2)[1]
        self.assertIn("name: designer\n", header)
        self.assertIn("license: MIT\n", header)
        config = json.loads((ROOT / "skills.sh.json").read_text(encoding="utf-8"))
        self.assertEqual([item for group in config["groupings"] for item in group["skills"]], ["designer"])
        for asset in re.findall(r'"(\./assets/[^"]+)"', (ROOT / "agents/openai.yaml").read_text(encoding="utf-8")):
            self.assertTrue((ROOT / asset).is_file(), asset)

    def test_public_navigation(self):
        documents = [
            "README.md", "README.zh-CN.md", "README.en.md", "SKILL.md", "SECURITY.md",
            "CONTRIBUTING.md", "CHANGELOG.md", "docs/gallery.md", "docs/review.md", "docs/tools.md",
        ]
        for name in documents:
            path = ROOT / name
            text = path.read_text(encoding="utf-8")
            for link in re.findall(r'\]\(([^)\s]+)\)|(?:href|src)="([^"]+)"', text):
                target = urlsplit(link[0] or link[1])
                if target.scheme or not target.path:
                    continue
                with self.subTest(page=name, link=target.path):
                    local = (path.parent / unquote(target.path)).resolve()
                    self.assertTrue(local.is_relative_to(ROOT) and local.exists(), str(local))

    def test_sample_manifest_matches_the_cli(self):
        manifest = json.loads((ROOT / "examples/briefs.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "sample"
            run = subprocess.run(
                [sys.executable, "-B", str(ROOT / "examples/preview.py"), "--out-dir", str(out)],
                cwd=temp, capture_output=True, timeout=25,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(len(list(out.glob("*.json"))), 7)
            self.assertEqual(len(list(out.glob("*.html"))), 4)
            self.assertEqual(len({s["mode"] for s in manifest["samples"]}), 7)
            for sample in manifest["samples"]:
                mode = sample["mode"]
                brief = json.loads((out / (mode + ".json")).read_text(encoding="utf-8"))
                self.assertEqual(brief["schema"], manifest["brief_schema"])
                for key in ("mode", "task", "chosen_recipe"):
                    self.assertEqual(brief[key], sample[key])
                self.assertEqual(Path(brief["reference_doc"]).resolve(), (ROOT / sample["reference"]).resolve())
                self.assertEqual((out / (mode + ".html")).exists(), bool(sample["html_preview"]))
                if sample["html_preview"]:
                    self.assertTrue((out / sample["html_preview"]).is_file())
            self.assertIn("text-wrap: balance", (out / "deck.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
