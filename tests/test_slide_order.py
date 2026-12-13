"""Sorting slide part names does not reproduce the order shown in PowerPoint."""
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from scripts.gate_pptx_font_floor import NS, audit_pptx

R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"


def slide(points, text):
    return (f'<p:sld xmlns:p="{NS["p"]}" xmlns:a="{NS["a"]}"><p:cSld><p:spTree>'
            f'<p:sp><p:txBody><a:p><a:r><a:rPr sz="{points * 100}"/><a:t>{text}</a:t>'
            '</a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>')


def check(order, cover="When should we cut?", *, second_target="/ppt/slides/slide2.xml",
          second_mode="Internal", with_rels=True):
    # Creating a cover after the original slide gives it the higher part number.
    ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i}"/>' for i in order)
    with tempfile.TemporaryDirectory() as tmp:
        doc = Path(tmp) / "cut.pptx"
        with ZipFile(doc, "x") as z:
            z.writestr("ppt/slides/slide1.xml", slide(12, "Cut on the crest"))
            z.writestr("ppt/slides/slide2.xml", slide(17, cover))
            z.writestr("ppt/presentation.xml",
                       f'<p:presentation xmlns:p="{NS["p"]}" xmlns:r="{R}">'
                       f'<p:sldIdLst>{ids}</p:sldIdLst></p:presentation>')
            if with_rels:
                z.writestr("ppt/_rels/presentation.xml.rels",
                           f'<Relationships xmlns="{PACKAGE}">'
                           f'<Relationship Id="rId1" Type="{R}/slide" Target="slides/slide1.xml"/>'
                           f'<Relationship Id="rId2" Type="{R}/slide" Target="{second_target}" '
                           f'TargetMode="{second_mode}"/></Relationships>')
        return audit_pptx(doc)


class SlideOrder(unittest.TestCase):
    def test_inserted_cover_moves_the_small_text_to_page_two(self):
        audit = check([2, 1])
        self.assertEqual([s["min_font_pt"] for s in audit["slides"]], [17, 12])
        self.assertEqual([(v["slide"], v["code"]) for v in audit["violations"]],
                         [(2, "PPTX_FONT_BELOW_ABSOLUTE_FLOOR")])

    def test_cover_budget_follows_the_first_listed_slide(self):
        audit = check([2, 1], "字" * 36)
        self.assertEqual([v["slide"] for v in audit["violations"]
                          if v["code"] == "PPTX_SLIDE_CJK_OVER_BUDGET"], [1])
        self.assertFalse(any(v["code"] == "PPTX_SLIDE_CJK_OVER_BUDGET"
                             for v in check([1, 2], "字" * 36)["violations"]))

    def test_unlisted_slide_parts_are_not_audited(self):
        audit = check([2], second_target="./slides/slide2.xml")
        self.assertTrue(audit["pass"])
        self.assertEqual(len(audit["slides"]), 1)

    def test_empty_presentation_does_not_resurrect_slide_parts(self):
        self.assertEqual(check([])["violations"], [{"code": "PPTX_NO_SLIDES"}])

    def test_unresolved_order_never_falls_back_to_numeric_sorting(self):
        for option in ({"with_rels": False}, {"second_mode": "External"},
                       {"second_target": "slides/missing.xml"}):
            with self.subTest(option=option):
                result = check([2, 1], **option)
                self.assertFalse(result["pass"])
                self.assertEqual(result["slides"], [])
                self.assertEqual(result["violations"][0]["code"], "PPTX_SLIDE_ORDER_UNRESOLVED")
