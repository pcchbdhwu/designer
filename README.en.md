# Designer for AI agents

[中文](README.md) · [SKILL.md](SKILL.md) · [Gallery](docs/gallery.md) · [ZIP](https://github.com/pcchbdhwu/designer/archive/refs/heads/main.zip) · [MIT](LICENSE)

[![Designer masthead using the procedural astrolabe from its exhibition layout](assets/designer.png)](docs/gallery.md)

**Designer** is an AI design skill for Antigravity. This is a public preview of my `/designer` workflow. It helps an AI agent compare compositions, borrow specific ideas from references and check the result in the medium where people will see it.

> Design a photo exhibition poster. Put the subject in a circle, make them look like they’re breaking out of the frame, and keep the dates easy to read.

The sense of movement is the goal. The circle is a suggestion. The dates have to stay legible. Ask the agent to sketch two versions, one with the subject leaning forward inside the circle and one with a shoulder crossing the edge. Compare the motion and read the dates at thumbnail size.

## Two layouts from the same script

<a href="assets/app-ui.png"><img src="assets/app-ui.png" width="49%" alt="An oscilloscope workbench with channel controls and two simulated traces"></a>
<a href="assets/web-stage.png"><img src="assets/web-stage.png" width="49%" alt="A digital exhibit pairing a rotating astrolabe with two viewpoint controls"></a>

The workbench gives most of the window to live readings and traces. The exhibition page lets the object draw the eye before introducing the controls. Both screenshots come from [the Python demo](examples/preview.py).

## Try it offline

After cloning, the demo needs only Python 3.10+ and its standard library. Choose a fresh output directory on each run.

```sh
git clone https://github.com/pcchbdhwu/designer.git
cd designer
python -B examples/preview.py --out-dir preview
```

Open `preview/app-ui.html` and toggle **CH2** to hide and restore the second trace. Then open `preview/app-ui.json`. The selected layout sets `min_stage_ratio` to 0.70 for the main workspace, including readings, traces and actions. In [one measured run](docs/gallery.md) the workspace used 856 of 1,024 pixels, **83.6%** of the window width.

To get a single design brief, pass a mode and a task in English or Chinese.

```sh
python -B scripts/select_recipe.py --mode app-ui --task "oscilloscope waveform"
```

## Use it with an agent

Read [SKILL.md](SKILL.md) first. The workflow instructions are in Chinese. Use [Skills CLI](https://github.com/vercel-labs/skills) in a fresh project to inspect the skill, then install it for your host.

```sh
npx skills add pcchbdhwu/designer --list
npx skills add pcchbdhwu/designer --skill designer --agent antigravity --copy
```

For Codex, replace `--agent antigravity` with `--agent codex`. If you install manually, keep the whole `designer/` directory together. Use a separate workspace if you already have a skill with that name. Once your host discovers the skill, try this prompt.

```text
/designer Compare a fixed sidebar with collapsible top controls for a two-channel
oscilloscope. At 1024 px, keep both traces and the trigger reading visible.
Show what each layout hides and why.
```

## What each workflow produces

The demo writes seven `DESIGN_BRIEF.v2` files and four standalone HTML studies. Each [sample](examples/briefs.json) includes its selected recipe and the path to its workflow.

| Design task | Mode | Decision | Demo output |
| --- | --- | --- | --- |
| UI and UX design | [app-ui](references/app-ui.md) | Which readings survive a narrower window? | Brief and interactive workbench |
| Poster design | [poster](references/poster.md) | Can the subject cross the frame without obscuring the dates? | Brief |
| Exhibition web design | [web-stage](references/web-stage.md) | How does the viewer find the next interaction? | Brief and exhibit page |
| Presentation design | [deck](references/deck-ppt.md) | Can the audience read the title from the back row? | Brief and HTML slide cover |
| WeChat articles | [wechat](references/wechat.md) | Do type and illustrations hold up on a phone? | Brief and article study |
| Video editing | [video-edit](references/video-edit.md) | Is there a gap between two cuts? | Brief |
| Reference curation | [curate](references/ego-curation-loop.md) | Which details are worth keeping from each reference? | Brief with recorded decisions |

## Scope

- The [selector](scripts/select_recipe.py) uses a [design graph](genome/GENOME_GRAPH_V3.json) and the [renderer](craft/art_pipeline.py) makes HTML studies with sample data. [Optional checks](docs/tools.md) cover browser geometry, poster layers, PPTX text sizes and video timelines. The demo exports neither a PowerPoint file nor a finished video.
- [Composition comparisons and independent reviews](references/native-orchestration.md) depend on the host. A generated brief still needs an actual design to review.
- [Taste analysis](scripts/distill_taste.py) is optional. Private reference libraries, personal profiles, accounts and local collection tools are excluded. Full briefs can contain local paths. The [public samples](examples/briefs.json) show which fields to share.

[Checks and dependencies](docs/tools.md) · [Tests](tests/test_designer_skill.py) · [Agent guide](llms.txt)
