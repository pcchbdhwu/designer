# Designer

[中文](README.zh-CN.md) · [Skills.sh](https://www.skills.sh/pcchbdhwu/designer/designer) · [SKILL.md](SKILL.md) · [Gallery](docs/gallery.md) · [MIT](LICENSE)

[![Designer, an Antigravity design skill. The astrolabe comes from its exhibition page renderer.](assets/designer.png)](docs/gallery.md)

**Designer is an AI design skill for Antigravity and Codex.** Compare UI layouts, plan a poster, review a slide deck or catch a missing frame in an edit. Each medium has its own workflow and checks.

**[Download the offline demo](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/designer-review-v0.1.0.zip)** (ZIP, 71 KiB). Extract the folder and open `index.html`. No account or installation required.

I built `/designer` around questions I kept asking in reviews. Can you still read both waveforms at 1024 px? Did a cut move by one frame? Which text on this slide is too small?

## Try a design review

A short presentation uses a wave to illustrate a cut. Its caption is set at **12 pt** and the second shot starts **one frame late**. Run two checks, switch between the original and corrected versions, then open the editable PowerPoint files.

[![Interactive review of a slide and an edit. The small caption and gap at frame 48 are marked.](assets/review.png)](docs/review.md)

```sh
git clone https://github.com/pcchbdhwu/designer.git
cd designer
python -B examples/review.py --out-dir review
```

Open **`review/index.html`** in a browser. The example runs offline with Python 3.10+ and its standard library. Choose a fresh output folder each time.

| Check | Before | After |
| --- | --- | --- |
| [PPTX font size checker](scripts/gate_pptx_font_floor.py) | A 12 pt caption falls below the 14 pt minimum. | The caption is 18 pt. The smallest remaining text is 16 pt. |
| [Video timeline validator](scripts/video_gate.py) | The second shot starts at 49 and skips frame 48. | Both shots cover all 96 frames at 24 fps. |

[Reproduce both failures](docs/review.md) · [Review the tests](tests/test_review.py) · [v0.1.0 preview](https://github.com/pcchbdhwu/designer/releases/tag/v0.1.0) · [Checksums](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/SHA256SUMS.txt)

## Install the agent skill

Read [SKILL.md](SKILL.md) and the [tool boundaries](SECURITY.md) before installing. To list the skill before installation, run `npx skills add pcchbdhwu/designer --list`.

In a fresh **Antigravity** project, run the following command.

```sh
npx skills add pcchbdhwu/designer --agent antigravity --skill designer --copy
```

For **Codex**, use this command instead.

```sh
npx skills add pcchbdhwu/designer --agent codex --skill designer --copy
```

For manual setup, [download the v0.1.0 skill](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/designer-v0.1.0.zip) and follow the [quickstart](README.en.md). Keep any existing `designer` installation in a separate project. The entry point is bilingual. The original Antigravity field notes and most detailed references are in Chinese.

## UI and web design

<a href="assets/app-ui.png"><img src="assets/app-ui.png" width="49%" alt="Two simulated traces and a fixed control rail in a desktop oscilloscope"></a>
<a href="assets/web-stage.png"><img src="assets/web-stage.png" width="49%" alt="A rotating crystal exhibit and its viewpoint controls"></a>

In the workbench, the readings take priority. In the exhibit, the object leads and the controls follow. The same [preview script](examples/preview.py) produced both studies.

Try this prompt in Antigravity. For Codex, invoke `$designer` with the same brief.

```text
/designer Compare a fixed sidebar with collapsible top controls for a two-channel
oscilloscope. Keep both traces and the trigger value visible at 1024 px.
Show what each layout hides and measure the space left for the work area.
```

[See the layout measurements](docs/gallery.md) · [Run all seven example briefs](README.en.md) · [Read the sample data](examples/briefs.json)

## Choose a design task

| Workflow | Use it for | Example output |
| --- | --- | --- |
| [UI/UX and frontend design](references/app-ui.md) | Responsive workbenches, controls and interface states | Brief and interactive HTML |
| [Poster design](references/poster.md) | Print composition, title placement and layers | Composition brief |
| [Exhibition websites](references/web-stage.md) | Visual hierarchy and interaction | Brief and interactive HTML |
| [Presentation design](references/deck-ppt.md) | Slide hierarchy and PowerPoint typography | Brief and HTML cover |
| [WeChat articles](references/wechat.md) | Mobile editorial layout | Brief and article study |
| [Video editing](references/video-edit.md) | Cut timing, duration and evidence | Edit brief |
| [Visual references](references/ego-curation-loop.md) | Separate layout and type choices from rejected ideas | Brief with decisions |

The [selector](scripts/select_recipe.py) produces design briefs. The [renderer](craft/art_pipeline.py) makes four HTML studies with example data. The [review example](examples/review.py) uses a supplied slide and a timing specification. Creating a finished deck or video requires separate authoring and review.

## Maintaining Designer

The [test suite](tests) covers routing, the slide and timeline checks, and the [26 visual rules](scripts/craft_rules.py). When you [report a layout issue](https://github.com/pcchbdhwu/designer/issues/new?template=bug.yml), include the smallest example and the viewport where it fails. Please remove private material and machine paths first.

```sh
python -B -m unittest discover -s tests -p "test_*.py" -v
```

[CI runs](https://github.com/pcchbdhwu/designer/actions/workflows/checks.yml) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [Agent index](llms.txt)
