# Contributing to Designer

Start with one reproducible design problem. A short report with a file or a few lines of input often helps more than a screenshot alone. English and Chinese are both welcome.

## Report a problem

1. Name the workflow, host and version or commit. Tell us whether you ran the Python script or invoked a skill in your editor.
2. Share the smallest input you can publish. For a layout, add the viewport size. For a slide, include the font size and where it was set. For a timeline, include the frame rate and the two cuts near the issue.
3. Describe the result you expected, what happened and how to repeat it. Mark any checks you couldn't run.

Please remove personal paths, contact details, private screenshots and client assets. For a security concern, read [SECURITY.md](SECURITY.md) before posting.

## Change the code

Run from a checkout with Python 3.10 or later. The offline tests require only the standard library.

```sh
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B examples/review.py --out-dir review
python -B examples/preview.py --out-dir preview
```

Use fresh output directories. Open the review and verify that the slide and the edit both fail before correction and pass afterwards. For a UI change include the affected width and a before/after image from the same input. Document the browser checks you ran, if any.

For a change to a visual rule, update [the Python predicate](scripts/craft_rules.py), its [catalog entry](minefield/AI_SLOP_EMPIRICAL_RULES_V4.json) and a positive and negative [test](tests/test_craft_rules.py). Keep rules specific to the medium. A poster decision should never silently change a workbench layout.

Submit a small pull request with the behavior change and the test that would catch a regression. Use examples you can distribute under the repository's MIT license.

## 中文

欢迎用中文提交最小复现。请注明工作流、宿主版本、操作步骤、预期结果与实际结果。界面问题加视口宽度，剪辑问题加帧率和相邻片段。请先去掉真实客户资料、账号、路径和无权公开的素材。
