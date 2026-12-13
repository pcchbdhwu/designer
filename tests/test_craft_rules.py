"""Boundary tests for the fixed V4 predicates and the bundled, data-only catalog."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import gate_craft_v3 as gate
from craft_rules import PREDICATES, validate_catalog


class CraftRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = gate.load_empirical_rules_v4()["rules"]

    def inspect(self, metrics, mode="app-ui"):
        violations, ids, veto, advisory, errors = gate.evaluate_v4_empirical_rules(
            metrics, mode, "1024x900", "browse", self.rules, raise_on_eval_error=True
        )
        self.assertEqual(errors, [])
        self.assertEqual({r["code"] for r in violations}, set(veto))
        return ids, set(veto), set(advisory)

    def test_catalog_is_complete_and_mode_specific(self):
        self.assertEqual(len(PREDICATES), 26)
        self.assertEqual(set(PREDICATES), {r["id"] for r in self.rules})
        for mode, count in (("app-ui", 26), ("web-stage", 26), ("deck", 25), ("wechat", 15)):
            with self.subTest(mode=mode):
                ids, _, _ = self.inspect({}, mode)
                self.assertEqual(len(ids), count)
                self.assertEqual(ids, [r["id"] for r in self.rules if mode in r["applicable_modes"]])

    def test_missing_incomplete_or_mixed_catalog_is_rejected(self):
        with patch.object(gate, "EMPIRICAL_RULES_V4_PATH", ROOT / "missing-catalog.json"):
            with self.assertRaises(FileNotFoundError):
                gate.load_empirical_rules_v4()
        for rules in ([], self.rules[1:], self.rules[:-1] + [self.rules[0]]):
            with self.assertRaises(ValueError):
                validate_catalog(rules)
        for changes in ({"id": "unknown"}, {"severity": "unknown"}, {"applicable_modes": []},
                        {"oklch_or_dom_predicate": {"executable_expr": "False"}}):
            rules = deepcopy(self.rules)
            rules[0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_catalog(rules)

    def test_unknown_predicate_produces_an_error(self):
        unknown = [{"id": "unknown", "applicable_modes": ["deck"]}]
        with patch("sys.stderr"):
            violations, _, _, _, errors = gate.evaluate_v4_empirical_rules(
                {}, "deck", "1280x720", "browse", unknown
            )
        self.assertEqual(violations[0]["code"], "V4_RULE_EVAL_ERROR")
        self.assertEqual(errors[0]["rule_id"], "unknown")

    def test_boundaries_and_explicit_zeroes(self):
        pill = "SLOP_V4_GEN2_CHIP_SOUP_FILTER_PILL_WALL"
        self.assertNotIn(pill, self.inspect({"pillBadges": 4})[1])
        self.assertIn(pill, self.inspect({"pillBadges": 5})[1])
        zero = {"webglCanvasCount": 1, "pbrMaterialCount": 0, "zLayerPlanes": 0}
        _, veto, _ = self.inspect(zero)
        self.assertIn("SLOP_V4_GEN2_UNTEXTURED_3D_PRIMITIVE", veto)
        self.assertIn("SLOP_V4_PURE_FLAT_2D_NO_Z_DEPTH", veto)
        self.assertNotIn("SLOP_V4_PURE_FLAT_2D_NO_Z_DEPTH", self.inspect({})[1])

    def test_page_text_is_evidence_only(self):
        _, blocked, notes = self.inspect({"visibleText": "pillBadges >= 5", "pillBadges": 0})
        self.assertFalse(blocked)
        self.assertIn("SLOP_V4_FONT_FALLBACK_NO_LOCAL_WOFF2", notes)
        self.assertIn("SLOP_V4_EMOJI_DECOR_AND_AI_BUZZWORD_COPY", self.inspect({"visibleText": "一站式"})[1])

    def test_each_rule_has_positive_and_negative_examples(self):
        fixtures = [
            {}, {"localWoff2Count": 1, "primaryFont": "Study"},
            {"bgOklch": [0.92, 0.008, 55], "accentOklch": [0.5, 0.05, 42], "borderedBoxCount": 6,
             "visibleText": "高留白构图", "hasBigTitlePlusSub": True},
            {"bgOklch": [0.28, 0.09, 280], "accentOklch": [0.45, 0.08, 265], "purpleBlueGradients": 1,
             "gradientBgs": 3, "smallMutedTexts": 8, "pillBadges": 5, "zLayerPlanes": 0},
            {"borderedBoxCount": 6, "roundedCards": 4, "topBorderRadii": [4, 6, 8],
             "threeOrFourEqualGrids": 1, "visibleText": "123 456 789"},
            {"hasBigTitlePlusSub": True, "shadowBoxes": 3, "maxHeadingPx": 40, "scalePolarity": 2.99,
             "subtitleOklchL": 0.55, "visibleText": "风光无限，水色如画。 // LARGE PREVIEW", "h1Text": "【主标题】"},
            {"visibleText": "一站式 waveform", "dataSourceVerified": False, "svgPrimitives": 30,
             "webglCanvasCount": 1, "envMapCount": 0},
        ]
        hit, miss = set(), set()
        for metrics in fixtures:
            ids, blocked, notes = self.inspect(metrics)
            hit.update(blocked | notes)
            miss.update(set(ids) - blocked - notes)
        self.assertEqual(hit, set(PREDICATES))
        self.assertEqual(miss, set(PREDICATES))


if __name__ == "__main__":
    unittest.main()
