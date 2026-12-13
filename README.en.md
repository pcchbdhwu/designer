# Designer quickstart

[Overview](README.md) · [中文](README.zh-CN.md) · [Skill](SKILL.md) · [Tools](docs/tools.md) · [Security](SECURITY.md)

## Choose a setup

**Try the review without installing anything.** [Download the sample](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/designer-review-v0.1.0.zip), extract the folder and open `index.html`. [Verify the ZIP](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/SHA256SUMS.txt) if needed.

**Run the checks yourself.** Clone the repository, then run the offline examples below. No agent account is required.

```sh
git clone https://github.com/pcchbdhwu/designer.git
cd designer
```

**Review a specific snapshot.** The [v0.1.0 preview](https://github.com/pcchbdhwu/designer/releases/tag/v0.1.0) points to [commit 2addf3c](https://github.com/pcchbdhwu/designer/commit/2addf3cb853aae34ac1f6e6fcffa5d69a2197d6f). The [skill archive](https://github.com/pcchbdhwu/designer/releases/download/v0.1.0/designer-v0.1.0.zip) extracts into a `designer` folder. You can review its source in a separate checkout before making it available to an agent. Keep the entire directory named `designer` under your host's project skill directory. Do not replace a local skill of the same name.

**Use Skills CLI.** In a fresh project, inspect the public entry first. The next command copies the skill for Antigravity. To target Codex, substitute `--agent codex`. The CLI reads a remote source and has its own [installation statistics](https://www.skills.sh/docs/faq).

```sh
npx skills add pcchbdhwu/designer --list
npx skills add pcchbdhwu/designer --skill designer --agent antigravity --copy
```

In project mode the tested CLI placed the skill under `.agents/skills/designer`. Run the Python commands from the directory containing `SKILL.md`. Check host support for skill discovery separately.

## Run two examples

Use Python 3.10+ and choose fresh output directories.

```sh
python -B examples/review.py --out-dir review
python -B examples/preview.py --out-dir preview
```

1. Open `review/index.html`. Select **Before** and **After** to compare the same editable slide and cut list. See [the two failing commands](docs/review.md) and the results after correction.
2. Open `preview/app-ui.html` and toggle **CH2**. One simulated trace should disappear. Toggle it again to bring it back. In `preview/app-ui.json`, read `chosen_recipe` and `min_stage_ratio`. The primary work area must use at least 70% of the width and visible area in the two desktop checks. [Measured layouts](docs/gallery.md) show the exact dimensions.

The seven default briefs and the four HTML studies in `preview` use Chinese example copy. For a single brief in English, pass your task explicitly. The selector accepts English and Chinese keywords, and the rule descriptions retain the original language.

```sh
python -B scripts/select_recipe.py --mode app-ui --task "oscilloscope waveform"
python -B scripts/select_recipe.py --mode poster --task "photo exhibition poster, title at right"
python -B scripts/select_recipe.py --mode curate --task "choose type and layout" --curated-picks examples/picks.json
```

See the [sample brief fields](examples/briefs.json) before sharing anything. Full briefs contain local verification paths. Keep those private.

## Give an agent a concrete task

Use `/designer` in an Antigravity setup that exposes slash commands, or `$designer` in Codex. Ask for a decision that a reviewer can check.

**Poster design**

> Compare two poster layouts for a photography exhibition. In one, keep the subject inside the frame. In the other, let a shoulder cross the edge. Show both at thumbnail size and check whether the dates remain legible.

**PowerPoint review**

> Check my supplied slide deck for small body text. Tell me the slide number, the measured size and the smallest change that would help. Leave my original file intact. Separate unresolved inherited sizes from measured violations.

**Video editing**

> Inspect this frame-based edit list. Find the first gap or overlap and give its time in seconds. Use only the local timing file. Leave actual playback for a separate review.

## Know the limits

A design brief is a plan. The HTML samples illustrate four workflows. The slide example uses a single supplied fixture. A real project still needs content, authoring and review at the intended size. Optional image and media checks require separate tools. [See dependencies](docs/tools.md) and [report an issue](CONTRIBUTING.md).
