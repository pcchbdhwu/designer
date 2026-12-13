"""Offline checks against the actual public skill modules. No installed profile required."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.preview import TASKS, HTML_MODES, sample
from scripts import select_recipe as selector
from scripts import gate_pptx_font_floor as pptx
from scripts import video_gate
from craft.art_pipeline import compile_specimen_html


class DesignerPreview(unittest.TestCase):
    def test_seven_workflows(self):
        self.assertEqual(set(TASKS), set(selector.MODE_TO_PERSONA))
        self.assertEqual(len(TASKS), 7)
        for mode in TASKS:
            with self.subTest(mode=mode):
                brief = sample(mode)
                self.assertEqual(brief["schema"], "DESIGN_BRIEF.v2")
                self.assertEqual(brief["mode"], mode)
                self.assertTrue(Path(brief["reference_doc"]).is_file())
                self.assertTrue(brief["acceptance_checks"])
                self.assertEqual(len(brief["pre_flight_minefield_top5"]), 5)
                self.assertIsNone(brief["mounted_persona_pack"])

    def test_five_workbench_layouts(self):
        for n, task in enumerate(["画廊素材分拣", "示波器", "键盘指令启动器", "台账", "极简浮窗"], 1):
            with self.subTest(task=task):
                brief = selector.build_design_brief("app-ui", task)
                self.assertTrue(brief["chosen_recipe"].startswith(f"UI_REC_{n:02}_"))
                self.assertFalse(brief["isolation_guards"]["wallpaper_backdrop_allowed"])

    def test_bilingual_routing(self):
        brief = selector.build_design_brief("app-ui", "oscilloscope waveform")
        self.assertEqual(brief["chosen_recipe"], sample("app-ui")["chosen_recipe"])

    def test_poster_keeps_its_medium(self):
        for picks in ([], [{"verdict": "prefer", "kept_aspects": ["layout"]}]):
            brief = selector.build_design_brief("poster", "展览海报", curated_refs=picks)
            self.assertEqual(brief["craft_genome"]["mode"], "poster")
            self.assertTrue(brief["chosen_recipe"].startswith("POSTER_"))
            self.assertFalse(brief["render_slots"]["primary_anchor"])

    def test_rejected_reference_stays_in_review(self):
        brief = sample("curate")
        self.assertEqual(brief["review_material"]["rejected_references"][0]["id"], "reference-c")
        self.assertNotIn("reference-c", json.dumps(brief["render_slots"]))
        self.assertEqual(set(brief["render_slots"]["kept_directives"]), {"layout", "typography"})

    def test_formal_defense_guard(self):
        brief = sample("deck")
        self.assertTrue(brief["isolation_guards"]["formal_defense_guard_active"])
        self.assertIn("formal_defense", brief["chosen_recipe"])

    def test_video_without_samples_is_a_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            brief = selector.build_design_brief("video-edit", "剪辑", library_root=Path(tmp))
            self.assertEqual(brief["pack_verification"]["status"], "gap")
            self.assertFalse(brief["video_samples"])

    def test_four_html_studies(self):
        for mode in HTML_MODES:
            with self.subTest(mode=mode):
                page = compile_specimen_html(mode, TASKS[mode], sample(mode))
                self.assertIn("<!doctype html>", page.lower())
                self.assertIn("</html>", page)
                self.assertNotIn(str(ROOT), page)
                self.assertNotIn("file:///", page)
        with self.assertRaises(ValueError):
            compile_specimen_html("poster", "海报", sample("poster"))

    def test_study_copy_does_not_echo_internal_terms(self):
        web = compile_specimen_html("web-stage", TASKS["web-stage"], sample("web-stage"))
        self.assertIn("切换下方两个视图", web)
        self.assertNotIn("的Handcrafte", web)
        article = compile_specimen_html("wechat", TASKS["wechat"], sample("wechat"))
        self.assertIn("轻触右侧色块", article)
        self.assertNotIn("公众号图文切片核心脉络", article)
        self.assertIn('pointer-events="none">轻触展开', article)

    def test_timeline_and_gap(self):
        spec = json.loads((ROOT / "examples/timeline.json").read_text(encoding="utf8"))
        self.assertEqual(video_gate.timeline(spec)["cuts"], 2)
        spec["cuts"][1]["start"] += 1
        with self.assertRaisesRegex(ValueError, "gap"):
            video_gate.timeline(spec)

    def test_pptx_explicit_small_and_missing_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for size, expected in [(1800, True), (1500, False), (None, False)]:
                path = Path(tmp) / f"sample-{size}.pptx"
                props = f'<a:rPr sz="{size}"/>' if size else ''
                xml = (f'<p:sld xmlns:p="{pptx.NS["p"]}" xmlns:a="{pptx.NS["a"]}">'
                       f'<p:sp><a:p><a:r>{props}<a:t>Read this sentence</a:t>'
                       '</a:r></a:p></p:sp></p:sld>')
                with ZipFile(path, "x") as z:
                    z.writestr("ppt/slides/slide1.xml", xml)
                self.assertEqual(pptx.audit_pptx(path)["pass"], expected)

    def test_cli_protects_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "brief.json"
            args = [sys.executable, "-B", str(ROOT / "scripts/select_recipe.py"),
                    "--mode", "poster", "--task", "poster", "--out", str(f)]
            first = subprocess.run(args, capture_output=True, cwd=tmp)
            self.assertEqual(first.returncode, 0, first.stderr)
            before = f.read_bytes()
            self.assertEqual(json.loads(before)["mode"], "poster")
            self.assertNotEqual(subprocess.run(args, capture_output=True, cwd=tmp).returncode, 0)
            self.assertEqual(f.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
