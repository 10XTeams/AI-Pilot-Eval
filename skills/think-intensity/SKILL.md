---
name: think-intensity
description: Evaluate the user's "think intensity" — the critical thinking they invest when collaborating with Claude Code — from their local session transcripts. Scores five dimensions (意图清晰、独立判断、验证、理解、担当与标准) and five attitudes, places each task group on a reliance spectrum (回避使用/过度把控/协作增强/合理放手/被动依从/放弃判断), and — on a separate axis — AI proficiency (AI 熟练度: models, context, tools, parallel work, long runs, workbench), then renders a local HTML/PDF report. Use when the user asks to evaluate, assess or re-test their critical thinking / 思考强度 / AI proficiency / AI 熟练度 / AI collaboration habits, or to merge results from several machines.
---

# Think Intensity evaluation

Everything stays on this machine: transcripts are read locally, rated by subagents under the user's own account, and the report is a local file. Never publish or upload the report or the extracted data unless the user explicitly asks.

Paths: `SK=${CLAUDE_PLUGIN_ROOT}/skills/think-intensity`. Run directory: `RUN=~/.think-intensity/runs/<YYYY-MM-DD-HHMM>` (create it). All scripts are plain Python 3 with no dependencies; run them with `python3 -I`.

## Arguments
Parse from the user's request (defaults in brackets). Which projects and conversations are rated is always confirmed by the user in Step 1b:
- period: `--days N` [30], or `--since/--until`
- scope: `--include REGEX` / `--exclude REGEX` on project names [all projects]
- mode: `full` [default] | `sample` (quick re-test: `--max-turns-per-project 40`) | `merge` (combine existing runs)
- report language: `--lang CODE` if the user names one ("用英文出报告", "in Japanese") [the user's main language, confirmed in Step 1b]
- `--pdf` to also export a PDF
- `--no-rerate` to skip the reliability check
- `--no-y` to rate think intensity only, without AI proficiency (the Y axis) [Y is on by default]

Two axes, one pipeline: AI proficiency (Y) rides on every step of think intensity (X) — the same selected conversations, the same language, the same raters in the same pass, the same problems — and the report shows both axes side by side but never adds them. Design: `docs/Y轴-AI熟练度.md` in the plugin repository, section 11.

## Step 1 — Extract
```
python3 -I $SK/scripts/extract.py --out $RUN/data --days 30 [--include …] [--exclude …] [--max-turns-per-project N] [--no-y]
```
Besides what the X raters read, each turn carries a short `y` field (model, effort, settings commands, tools, background agents, how long the AI then worked on its own) and each session's AI-active time goes to `$RUN/data/activity.json`. `--no-y` leaves both out; the X data is then exactly as before.
`--include/--exclude` only narrow what is extracted; the user still picks in Step 1b.
Sessions from every interactive front end are included (terminal `cli`, VS Code `claude-vscode`, Desktop, JetBrains …); programmatic `sdk-*` sessions (`claude -p`, Agent SDK — prompts written by scripts) are skipped. Use `--skip-entrypoints ''` to keep them, or `--entrypoints cli,claude-vscode` for an explicit allowlist. Mention `turns_by_entrypoint` and `excluded_sessions` from the output when showing the table in Step 1b.

## Step 1b — The user picks the conversations (always, before any rating)
Never batch or rate before the user has chosen. Show the numbered list:
```
python3 -I $SK/scripts/select.py --data $RUN/data
```
Paste the table to the user (number, turns, chars, conversations, last date, project) with the period and total est_tokens, and ask in plain text which to include. They may answer with project numbers (`1,3,5-8`, `all`, or "all except 4,9"). If they want to look inside a project, list its conversations (session id, date, turns, first message):
```
python3 -I $SK/scripts/select.py --data $RUN/data --show 3,7
```
and let them keep or drop individual conversations. Do not choose for them and do not use AskUserQuestion for this (too many options). Then apply their choice:
```
python3 -I $SK/scripts/select.py --data $RUN/data --keep <nums|all> [--drop <nums>] [--keep-sessions id,…] [--drop-sessions id,…]
```
The numbers always refer to the full list; the original data stays in `$RUN/data/full/`, so a new choice can be applied again. Show the resulting table and est_tokens. Each full run of ~1.3M characters cost about 1.6M tokens in practice, plus ~0.2M for the re-rating. **Ask the user to confirm before rating** when est_tokens is above 300,000; offer `sample` mode or a smaller selection as cheaper alternatives. In `sample` mode, rerun Step 1 with `--max-turns-per-project` and repeat the selection.

**AI proficiency, after the selection** (skip with `--no-y`). Both use only what the user kept:
```
python3 -I $SK/scripts/ymeasure.py --data $RUN/data --out $RUN/ymeasure.json
python3 -I $SK/scripts/workbench.py --data $RUN/data --out $RUN/workbench.json
```
`ymeasure.py` measures, on the selected sessions only, how many sessions the AI was working in at the same time while the user was present and how long it worked on its own after each instruction (fan-out model). `workbench.py` lists — names and counts only — the skills, agents, commands, hooks, permissions and plugins in `~/.claude` and the selected projects' folders. Rerun both whenever the selection changes. Selecting only some projects lowers the measured concurrency; say so if the user drops many.

**Report language (before rating, because the raters write titles and reasons in it).** `select.py` prints `lang` for the chosen conversations: `primary` (the language most of the user's turns are written in) and `shares`. If the user already named a language, use it and just state it. Otherwise ask with AskUserQuestion: first option the detected primary language, marked "(Recommended)" with its share (e.g. "中文 (92% of your messages)"); then the next language in `shares`, or English/中文 if there is none; the user can type any other language under "Other". Ask this in the user's own language, and in the same AskUserQuestion call as the token confirmation when that is needed. Record the result as a short code `LANG` (`zh` = 简体中文, `zh-Hant` = 繁體中文, `en`, `ja`, `ko`, `fr`, `de`, `es`, `pt`, …). Name Chinese options by script (简体中文 / 繁體中文), never just "中文"; when `shares` has both `zh` and `zh-Hant`, offer both.

## Step 2 — Batch
```
python3 -I $SK/scripts/batch.py --data $RUN/data --out $RUN/batches --target-chars 180000
```

## Step 3 — Rate in parallel
For every `bNN.json` in `$RUN/batches`, dispatch one `think-intensity:ti-rater` agent, all in a single message so they run in parallel (in the background when possible). Prompt for each:
```
mode: rate
rubric: $SK/references/rubric.md
calibration: $SK/references/calibration.md
data: $RUN/batches/bNN.json
out: $RUN/results/bNN.result.json
prefix: bNN
verify: $SK/scripts/verify.py
lang: $LANG
y_rubric: $SK/references/rubric-y.md
workbench: $RUN/workbench.json
```
Leave out `y_rubric` and `workbench` with `--no-y`. Create `$RUN/results` first. When an agent finishes, run `verify.py` on its result yourself; if it fails, send the errors back to that agent (SendMessage) instead of starting a new one. Report progress to the user in one line as batches finish.

## Step 4 — Re-rate a sample (reliability)
Unless `--no-rerate`:
```
python3 -I $SK/scripts/sample.py --batches $RUN/batches --results $RUN/results --out $RUN/sample.json --per-batch 5
```
Dispatch one more `think-intensity:ti-rater` with `mode: rerate`, `lang: $LANG`, `data: $RUN/sample.json`, `out: $RUN/rerate.result.json`, `prefix: rr` (plus `y_rubric` and `workbench` unless `--no-y`). It must not read `$RUN/results`.

## Step 5 — Aggregate, retell the examples, render
```
python3 -I $SK/scripts/aggregate.py --results $RUN/results --manifest $RUN/data/manifest.json [--rerate $RUN/rerate.result.json] [--ymeasure $RUN/ymeasure.json --workbench $RUN/workbench.json] --out $RUN/summary.json
python3 -I $SK/scripts/cases.py --summary $RUN/summary.json --batches $RUN/batches --results $RUN/results --out $RUN/cases.todo.json
```
`cases.py` picks the report's examples (for 中/高探索性: 2 highlights and 2 gaps each) and bundles their transcript turns. Dispatch one `think-intensity:ti-rater` with `mode: cases`, `lang: $LANG`, `data: $RUN/cases.todo.json`, `out: $RUN/cases.json`, `verify: $SK/scripts/cases.py`; it retells each case (过程回顾, 判断, 建议) and checks itself with `cases.py --check`. Then:
```
python3 -I $SK/scripts/render.py --summary $RUN/summary.json --cases $RUN/cases.json --out $RUN/report.html --lang $LANG [--pdf $RUN/report.pdf]
```
The report has four parts: 01 overview (quadrant chart of the two totals, both scores, the four quadrants explained); 02 scores on each axis (2.1 think intensity: reliance spectrum and five-habit radar per task type; 2.2 AI proficiency: six-dimension radar and points), each item linking to Part 3; 03 details (highlights and improvements with the retold cases, attitude table, action list, AI proficiency evidence per dimension and by work type, measured parallel work and autonomy with the cross-axis check); 04 method and references (both scoring methods, data tables incl. per-project, agreement, limits, sources). Without `--cases` the examples fall back to the raters' one-line reasons.
Language packs live in `$SK/assets/i18n/` (`zh.json` 简体, `zh-Hant.json` 繁體, `en.json`). For any other language, translate `$SK/assets/i18n/en.json` yourself into `$RUN/i18n.$LANG.json`: same keys, same `{placeholders}`, same list lengths, only the values translated; set `meta.code`, `meta.name`, `meta.html_lang` and the separators (`list_sep`, `semi`, `colon`, `comma`) for that language. Keep labels as short as the English ones (radar labels use `dim_short`). Then add `--i18n $RUN/i18n.$LANG.json`; render.py prints any key it had to fall back to English, so fix those and render again.
To re-render an existing run in another language later, only `--lang` changes the labels; titles and reasons stay in the language the raters wrote (render.py says so). A full switch needs re-rating.
Open the HTML for the user (`open` on macOS, `xdg-open` on Linux, `start` on Windows). The report has an 「导出 PDF」 button (top right) that prints with the same layout; `--pdf` produces the identical file headlessly.

## Merge mode (several machines)
Copy each machine's `~/.think-intensity/runs/<run>/` folder (only `results/`, `data/manifest.json`, and optionally `rerate.result.json` and `ymeasure.json`, are needed) into one place, then:
```
python3 -I $SK/scripts/aggregate.py --results <runA>/results --results <runB>/results --manifest <runA>/data/manifest.json --manifest <runB>/data/manifest.json [--ymeasure <runA>/ymeasure.json --ymeasure <runB>/ymeasure.json] --out merged/summary.json
python3 -I $SK/scripts/render.py --summary merged/summary.json --out merged/report.html
```
If `summary.comparable` is false (different rubric versions or rater models), say so: the scores cannot be compared directly.

## Step 6 — Report back
Tell the user, briefly and in their language: total /100 and how it splits across the groups (`groups[].points` of `budget`: 低 16.7, 中 33.3, 高 50, so a group with no problems adds 0); the state of each task group (低探索性 / 中探索性 / 高探索性); the weakest dimension and the lowest attitude; agreement figures (flag any dimension with exact agreement below 80% as medium confidence); then, as a separate axis, the AI proficiency total out of 100 and its level (L0–L4), its strongest and weakest dimension, the two-axis quadrant, and how much of the amplified work (high Y4/Y5) was verified — never add the two totals; and where the report files are. Point out that results describe behaviour visible in this machine's Claude Code transcripts only (terminal, IDE extensions and the Desktop Code tab; not claude.ai chats).

When the user compares with an earlier run, read both `summary.json` files and compare group states and dimensions, noting any change in rubric version or rater model.
