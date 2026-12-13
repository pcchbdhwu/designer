# Designer changes

## Unreleased

- The [PowerPoint checker](scripts/gate_pptx_font_floor.py) now follows presentation order. Adding a cover moves the original slide’s warnings to page 2. [Reproduce the issue](docs/review.md#check-a-deck-after-reordering-slides).

## v0.1.0 · Public preview

This first tagged preview packages the seven Antigravity design workflows with local examples and checks.

### Try it

- [Review an editable PowerPoint slide and a cut list](docs/review.md). The example reproduces two failures and verifies their corrections.
- Compare four local HTML studies and seven design briefs with [the Python preview](examples/preview.py).
- Use the English quickstart or the [Chinese guide](README.zh-CN.md). The original detailed workflow references remain in Chinese.

### Fixes and compatibility

- The V4 craft checker now selects from 26 fixed Python predicates. The catalog carries data only. Update the entire folder together. A custom formula in an older JSON file will no longer run.
- The sample slide cover gives its subtitle more room, fixing a single-character final line in the original example.
- Reference curation now starts from local choices. An open browser tab by itself does not establish the user's preference.

### Limits

The HTML studies use sample data. The supplied PPTX and cut list demonstrate checks. General deck generation and video rendering are outside this release. Browser and media checks have [optional dependencies](docs/tools.md).
