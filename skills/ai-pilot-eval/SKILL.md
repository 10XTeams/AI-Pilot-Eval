---
name: ai-pilot-eval
description: AI Pilot Eval. Evaluate the user's "think intensity" (critical thinking invested in AI collaboration) and "AI proficiency" (models, context, tools, parallel work, long runs, workbench) from local session transcripts of Claude Code, Codex, Antigravity, T3 Code, GitHub Copilot, Hermes, or Pi, then render a local HTML/PDF report. Use when the user asks for an AI Pilot Eval / AI 驾驭力评估 (formerly AI Pilot Rating / AI 驾驭力评级), or to evaluate, assess, or re-test their critical thinking / 思考强度 / AI proficiency / AI 熟练度 / AI collaboration habits, or to merge results from several machines.
---

# AI Pilot Eval: Think Intensity × AI Proficiency

Everything stays on this machine: transcripts are read locally, secrets are masked before anything is written, rating runs via subagents under the user's own account, and the report is a local HTML/PDF file. Never publish or upload extracted data or reports unless the user explicitly asks.

Paths:
- `SK` = the folder containing this `SKILL.md` (in Claude Code: `${CLAUDE_PLUGIN_ROOT}/skills/ai-pilot-eval`; in Codex, Antigravity, T3 Code, or Copilot: the directory you loaded this `SKILL.md` from).
- Rater prompt: `$SK/../../agents/pilot-rater.md`.
- Run directory: `RUN=~/.ai-pilot-eval/runs/<YYYY-MM-DD-HHMM>` (create it; on Windows `~` is `%USERPROFILE%`).
- All scripts are plain Python 3 with zero third-party dependencies; always run with `python3 -X utf8 -I` (on Windows without `python3`, use `py -3 -X utf8 -I` or `python -X utf8 -I`). Keep `-X utf8`: the scripts open files without an explicit encoding, and `-I` ignores `PYTHONUTF8`, so on Windows they would otherwise read and write in the ANSI code page (e.g. GBK) and silently drop or garble non-ASCII transcript lines.

## Supported Agents & Host Dispatch

This skill runs inside **any supported host agent** and defaults to rating **only the currently running host agent's transcripts** (`--agents current`). When other supported agents exist on the machine, Step 0 lets the user choose whether to keep only the current agent (default) or include all / specific agents.

| Label | Agent | Local transcript store | Extractor |
|---|---|---|---|
| `claude` | Claude Code | `~/.claude/projects` | `extract.py` |
| `codex` | Codex (CLI / IDE / Desktop) | `~/.codex/sessions`, `archived_sessions` | `extract_codex.py` |
| `antigravity` | Antigravity | `~/.gemini/antigravity/conversations/*.db` (read-only copy) | `extract_antigravity.py` |
| `t3` | T3 Code | `~/.t3/userdata/statev2.sqlite` (read-only copy) | `extract_t3.py` |
| `copilot` | GitHub Copilot (VS Code) | VS Code `chatSessions` | `extract_copilot.py` |
| `copilot-cli` | GitHub Copilot CLI | `~/.copilot/session-state/*/events.jsonl` | `extract_copilot_cli.py` |
| `hermes` | Hermes Agent | `~/.hermes/state.db` (read-only copy) | `extract_hermes.py` |
| `pi` | Pi | `~/.pi/agent/sessions` | `extract_pi.py` |

Host-specific tooling (only two steps depend on the host):

| Host | Parallel Rater Subagent (Steps 3–5) | Asking the User |
|---|---|---|
| Claude Code | `ai-pilot-eval:pilot-rater` via `Agent` tool (send fixes via `SendMessage`) | `AskUserQuestion` or plain text |
| Codex | `spawn_agent` using the body of `agents/pilot-rater.md` as instructions | Plain text or host question tool |
| Antigravity | `define_subagent` / `invoke_subagent` with the body of `agents/pilot-rater.md` | `ask_question` or plain text |
| T3 Code | Native subagent tool (`invoke_subagent` / `spawn_agent` / `Agent`) or `delegate_task` | Plain text or host question tool |
| GitHub Copilot | `pilot-rater` custom agent via `runSubagent` / `task` | `askQuestions` or plain text |

Use the **same model** for every rater batch in a run (default: inherit the host's current model); `aggregate.py` marks runs with mixed rater models as not comparable. If a host cannot continue a finished subagent to fix `verify.py` errors, launch a new rater with the same fields plus the error list and ask it to fix the existing `out` file. Only rate in your own context as a last resort (and then skip Step 4).

## Arguments
Parse from the user's request (defaults in brackets). Projects and conversations are always confirmed by the user in Step 1b:
- period: `--days N` [30], or `--since/--until`
- agents: default **only the currently running host agent** (`--agents current`); `--all-agents` (or `--agents all`) or `--agents a,b` when the user chooses multiple agents
- scope: `--include REGEX` / `--exclude REGEX` on project names [all projects]
- mode: `full` [default] | `sample` (quick run: `--max-turns-per-project 40`) | `merge` (combine existing runs)
- report language: `--lang CODE` if named ("用英文出报告", "in Japanese") [primary user language, confirmed in Step 1b]
- `--pdf` to also export a PDF
- `--no-rerate` to skip the reliability check
- `--no-y` to rate Think Intensity (X) only, without AI Proficiency (Y) [Y is on by default]

Two axes, one pipeline: AI Proficiency (Y) rides on every step of Think Intensity (X) — the same selected conversations, same language, same raters in the same pass, same segmented problems — and the report shows both axes side by side without adding them.

## Step 0 — Choose Agent Scope (default: current running agent only)
```bash
python3 -X utf8 -I "$SK/scripts/detect.py" --days 30
```
Show the detected table with the currently running host agent marked `(current)`:
- **Default scope is ONLY the single currently running host agent** — never silently sweep all local agents.
- If the user already named agents ("只评 Codex", "用 Antigravity 和 T3", "评本机全部 Agent"), follow that choice and state it.
- Otherwise, when other ratable agents exist on this machine, ask the user before extracting:
  1. **Only the currently running agent (Recommended / Default)** — `--agents current --current-agent <host-label>`
  2. **All detected agents on this machine** — `--all-agents`
  3. **Specific agents** — comma-separated labels from `ratable:`

## Step 1 — Extract (with automatic secret redaction & Y enrichment)
```bash
# Default (only the currently running host agent):
python3 -X utf8 -I "$SK/scripts/extract_all.py" --out "$RUN/data" --agents current --current-agent <host-label> --days 30 [--include …] [--exclude …] [--max-turns-per-project N] [--no-y]

# Only when the user explicitly opts into all local agents:
python3 -X utf8 -I "$SK/scripts/extract_all.py" --out "$RUN/data" --all-agents --days 30
```
- Secrets (tokens, API keys, passwords, JWTs, connection strings, high-entropy credentials) are masked as `[REDACTED:<kind>]` before writing to disk (`redacted` count is printed).
- Unless `--no-y`, `extract_all.py` ensures every agent's turns carry unified `y` evidence (model, active duration `at`, tools/skills/MCP/subagents, image attachments, revision flag) and builds a merged `$RUN/data/activity.json` for `ymeasure.py`.
- Choices the user submitted on a skill's own page (Opera Stage: `docs/decision/*.decisions.json` in each project) are counted by who decided them — user, delegated to the AI, unattended, default — and put on the turn where the user came back (`skill_choices`). Only the counts are kept, never what was chosen; mention how many submissions were attached when presenting Step 1b.
- Custom transcript folders can be passed with repeatable `--source <label>=PATH`. Mention per-agent counts, `turns_by_entrypoint`, `excluded_sessions`, and `redacted` when presenting Step 1b.

## Step 1b — The user picks the conversations (always, before any rating)
Never batch or rate before the user has chosen. Show the numbered list:
```bash
python3 -X utf8 -I "$SK/scripts/select.py" --data "$RUN/data"
```
Paste the table (`#`, `turns`, `chars`, `convs`, `last`, `project`) with period and total `est_tokens`, and ask in plain text which projects to include (`1,3,5-8`, `all`, or `all except 4,9`). To inspect conversations inside a project:
```bash
python3 -X utf8 -I "$SK/scripts/select.py" --data "$RUN/data" --show 3,7
```
Apply the user's choice:
```bash
python3 -X utf8 -I "$SK/scripts/select.py" --data "$RUN/data" --keep <nums|all> [--drop <nums>] [--keep-sessions id,…] [--drop-sessions id,…]
```
**Ask the user to confirm before rating** when `est_tokens > 300,000`; offer `sample` mode (`--max-turns-per-project 40`) or a smaller selection.

**AI Proficiency measurements, after selection** (skip with `--no-y`):
```bash
python3 -X utf8 -I "$SK/scripts/ymeasure.py" --data "$RUN/data" --out "$RUN/ymeasure.json"
python3 -X utf8 -I "$SK/scripts/workbench.py" --data "$RUN/data" --out "$RUN/workbench.json"
```
`workbench.py` scans the user's multi-agent workbench (`~/.claude`, `~/.codex`, `~/.gemini`, `~/.agents`, `~/.t3`, `~/.hermes`, `~/.pi`, `~/.copilot` plus the selected project folders for `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, skills, hooks, MCP names, and scheduled/workflow assets — names and counts only, never secrets). Rerun both if selection changes.

## Step 1c — The user declares the tools they wrote (after the measurements, before batching)
List the skills, subagents and MCP servers the selected conversations used (one row per plugin, with its source for reference — nothing is pre-selected; only what the user declares counts):
```bash
python3 -X utf8 -I "$SK/scripts/tools.py" --data "$RUN/data" --workbench "$RUN/workbench.json"
```
Paste the table and ask which rows the user wrote themselves (`1,3,5-8`, or none). Then record it — this marks each turn's own tools (`own`) for the raters and writes `$RUN/own_tools.json`:
```bash
python3 -X utf8 -I "$SK/scripts/tools.py" --data "$RUN/data" --workbench "$RUN/workbench.json" --own <nums>
```
Use `--own none` when the user says they wrote none of them. If the user does not answer, do not run `--own` and leave `--own-tools` out of Step 5: Y6 is then behaviour only and the report says nothing was declared. Never mark tools as the user's on their behalf. With `--no-y`, still ask: think intensity also reads `own` (checks, gates and rules in the user's own skills count as the user's judgment). Rerun after any change of selection.

**Report language**: `select.py` prints `lang` (`primary` and `shares`). Use the user's named language if given, or confirm the detected primary language (`zh` 简体中文, `zh-Hant` 繁體中文, `en`, `ja`, …).

## Step 2 — Batch
```bash
python3 -X utf8 -I "$SK/scripts/batch.py" --data "$RUN/data" --out "$RUN/batches" --target-chars 45000
```
*(Keeping batches around ~45k–90k chars keeps parallel raters fast and prevents output truncation across models; use up to `180000` if the host model supports very long structured outputs reliably.)*

## Step 3 — Rate in parallel
Create `$RUN/results` first. For every `bNN.json` in `$RUN/batches`, dispatch one rater subagent in parallel with:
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
Omit `y_rubric` and `workbench` when `--no-y` is set. Verify each finished batch yourself with `verify.py`; report progress in one line as batches complete.

## Step 4 — Re-rate a sample (reliability)
Unless `--no-rerate`:
```bash
python3 -X utf8 -I "$SK/scripts/sample.py" --batches "$RUN/batches" --results "$RUN/results" --out "$RUN/sample.json" --per-batch 3
```
Dispatch one fresh independent rater with `mode: rerate`, `lang: $LANG`, `data: $RUN/sample.json`, `out: $RUN/rerate.result.json`, `prefix: rr` (plus `y_rubric` and `workbench` unless `--no-y`). It must never read `$RUN/results`.

## Step 5 — Aggregate, retell the examples, render
```bash
python3 -X utf8 -I "$SK/scripts/aggregate.py" --results "$RUN/results" --manifest "$RUN/data/manifest.json" [--rerate "$RUN/rerate.result.json"] [--ymeasure "$RUN/ymeasure.json" --workbench "$RUN/workbench.json" --own-tools "$RUN/own_tools.json"] --out "$RUN/summary.json"
python3 -X utf8 -I "$SK/scripts/cases.py" --summary "$RUN/summary.json" --batches "$RUN/batches" --results "$RUN/results" --out "$RUN/cases.todo.json"
```
Dispatch one rater with `mode: cases`, `lang: $LANG`, `data: $RUN/cases.todo.json`, `out: $RUN/cases.json`, `verify: $SK/scripts/cases.py` until `cases.py --check` exits 0. Then render:
```bash
python3 -X utf8 -I "$SK/scripts/render.py" --summary "$RUN/summary.json" --cases "$RUN/cases.json" --out "$RUN/report.html" --lang "$LANG" [--pdf "$RUN/report.pdf"]
```
Language packs live in `$SK/assets/i18n/` (`zh.json`, `zh-Hant.json`, `en.json`). Open or link the local HTML report for the user (never upload unless explicitly requested).

## Merge mode (several machines)
Copy each machine's `results/`, `data/manifest.json`, and optional `rerate.result.json` / `ymeasure.json` into one folder and pass repeated `--results` / `--manifest` / `--ymeasure` flags to `aggregate.py`, then `render.py`.

## Step 6 — Report back
Summarize concisely in the user's language:
- **Think Intensity (X)**: total `/100`, split across 低/中/高探索性 (`points` / `budget`: 16.7 / 33.3 / 50.0; the 低 group is scored on ① clear intent only; name any group in `groups_missing`, which adds 0), task-group reliance states, weakest dimension, lowest attitude, and reliability agreement (flag exact agreement `< 80%` as medium confidence).
- **Token use** (shown only, never scored; summarised by `aggregate.py` from the `usage` the extractors keep beside each project's turns, so `--manifest` is required): total, most-used model and its share, split across tools (name any tool whose logs keep no token counts), and which task group used the most relative to its share of problems.
- **AI Proficiency (Y)** (separate axis — never add to X): total `/100`, level (`L1–L4`), strongest and weakest dimensions, two-axis quadrant, and verified share of amplified work (`high Y4/Y5`).
- **Tools and long runs**: how many of the tools used the user declared as their own and the share of medium/high problems that used one (Y6 measured); how many `/goal` / `/loop` runs stated their basis (充分 / 部分) and how many only asked for a result (简单, left out of the long-run measure).
- Report file path(s), which local agent(s) were included, and any telemetry caveats for non-Claude agents.
