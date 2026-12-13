# Designer · Antigravity skill preview

[中文版](README.md) · [Skill entry](SKILL.md) · [Tools and dependencies](docs/tools.md)

This is a public draft of the `/designer` skill I use in Antigravity. It separates a design goal from a suggested composition and hard constraints. The agent compares two directions, freezes the source layers, and checks the deliverable in the medium people will actually use.

Keep the root folder named `designer` under a skill location configured for your host. Use a separate copy if you already have this skill. The instructions are in Chinese. The selector accepts English or Chinese tasks.

```sh
python -B scripts/select_recipe.py --mode app-ui --task "oscilloscope waveform"
python -B examples/preview.py --out-dir preview
python -B scripts/video_gate.py timeline --spec examples/timeline.json
```

Python 3.10+ is sufficient for these examples. The first command emits `DESIGN_BRIEF.v2`. The second runs the same selector on seven tasks and renders four offline HTML studies with sample data. Inspect `preview/app-ui.html`, `web-stage.html`, `deck.html` and `wechat.html`. Use a fresh output folder each time.

| Mode | Reference | Output in the demo |
| --- | --- | --- |
| app-ui | [Application interfaces](references/app-ui.md) | A waveform workbench |
| poster | [Poster composition](references/poster.md) | Layer and print plan |
| web-stage | [Exhibition sites](references/web-stage.md) | Interactive exhibit |
| deck | [Presentations](references/deck-ppt.md) | A slide cover in HTML |
| wechat | [WeChat articles](references/wechat.md) | Narrow editorial layout |
| video-edit | [Timeline editing](references/video-edit.md) | Cut and evidence plan |
| curate | [Reference selection](references/ego-curation-loop.md) | Decisions and rejected references |

The release contains the skill, routing graph, procedural HTML pipeline and checks. Personal samples, private taste profiles, credentials and machine-specific collection tools are excluded. Generated briefs can contain local paths. Keep them private until reviewed. Missing evidence and manual reviews are distinct from passing checks.
