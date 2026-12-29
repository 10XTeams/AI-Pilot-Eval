# AI Pilot Eval

**Conductor or Doer: how do you pilot AI?**

**English** · [简体中文](README.zh-CN.md)

A plugin for Claude Code and other AI coding agents that rates how **you** pilot AI on two separate axes: think intensity (how much critical thinking you put in) and AI proficiency (how well you use the tools), based on your own local session history.

```
/plugin marketplace add 10XTeams/AI-Pilot-Eval
/plugin install ai-pilot-eval@ai-pilot-eval
```

Then ask Claude Code: *"Run my AI Pilot Eval for the last 30 days."*

Installed it under its earlier name, AI Pilot Rating? Remove that first with `/plugin uninstall ai-pilot-rating@ai-pilot-rating` and `/plugin marketplace remove ai-pilot-rating`. Earlier runs stay in `~/.ai-pilot-rating/runs/` and can still be merged.

## Why

*"All tests pass ✅"* → `ok, commit` → ship. With agents it's easy to approve a summary without making a single decision.

Addy Osmani calls where this ends up **cognitive surrender**: the AI's answer quietly becomes yours ([*Critical thinking when agents do the work*](https://x.com/addyosmani/article/2117512471930167377), X). Research backs this up:

- **Shaw & Nave, Wharton 2026** ([SSRN](https://papers.ssrn.com/abstract=6097646)): with AI help, accuracy rose ~25 pts when the AI was right and fell ~15 pts when it was wrong. Confidence rose in both cases.
- **Lee et al., Microsoft Research, CHI 2025** ([paper](https://www.microsoft.com/en-us/research/?p=1135061)): the more knowledge workers trusted GenAI, the less critical thinking they reported.

AI Pilot Eval shows where you stand, based on what you actually did rather than what you remember doing.

## What it measures

Your history is split into **problems** (one goal, from ask to done).

**1. How demanding each problem is.** Five features, 0–2 each: uncertainty, number of key decisions, consequence (reversible → costly to undo → irreversible or outward-facing), novelty and conflicting requirements. The sum sorts every problem into one of three task types by thinking demand, each with its own expectation:

| Task type | Feature score | What good looks like |
|---|---|---|
| Low thinking demand tasks | 0–3 | State the goal, then let go; no need to check each one |
| Medium thinking demand tasks | 4–6 | Check the result before it ships; understand Claude's trade-offs |
| High thinking demand tasks | 7–10 | Form your own view and set the standard first; check before delivery |

**2. Who did the thinking.** Each problem is scored on five habits, and each step is marked as done by **you**, by **Claude** (and you accepted it), or by **nobody**. Tasks with several key decisions are judged decision by decision.

| Habit | Question |
|---|---|
| Clear intent | Did you state goal, constraints and "done" before Claude started? |
| Own judgement | On key decisions, did you form your own view or just accept? |
| Verification | Did you check real evidence, or only the summary? |
| Understanding | Do you know which trade-offs Claude made, and why? |
| Ownership & standards | Did you review before irreversible or outward-facing actions, or capture what you learned? |

A few cases, and how they count:
- **Choices made on a skill's own page** (such as the Opera Stage decision page) are your judgment, without anyone needing to know what you chose; items you handed to the AI, or that it decided during an unattended run, count as delegation.
- **Skills you wrote yourself**: a check of yours that ran and whose result you looked at counts as your verification; its gates and records count as standards you set in advance; decisions made by its written rules count as a principle you settled beforehand.
- **Long-running commands** (`/goal`, `/loop`) are judged on the command itself: does it state the basis, the standard for done and the scope? If so, the decisions it settles are yours; if it only asks AI to "get it done", decisions AI makes during the run are not.

**3. The total, out of 100.** Each task type owns a fixed share in proportion to its demand: low-demand 16.7, medium-demand 33.3, high-demand 50 (1 : 2 : 3). A type earns its share times its average habit score. A type you never ran adds nothing, so leading high-demand work yourself is what lifts the score.

**4. Where you stand.** Each task type lands on a **reliance spectrum**: avoidance · over-control · *augmented* · *sensible delegation* · passive acceptance · surrendered judgement. Handing low-demand work over completely counts as good; letting Claude's answer quietly become your conclusion on a key decision doesn't.

**5. Attitudes.** Five attitudes, scored 1–5, are taken from the critical-thinking dispositions in the Delphi consensus and the CCTDI: truth-seeking, open-mindedness, inquisitiveness, confidence in your own reasoning (independence) and maturity of judgement (prudence). They are shown next to the habit each should show up in, as a cross-check, and do not count toward the total.

Parallel rater agents score against a fixed [rubric](skills/ai-pilot-eval/references/rubric.md) (v5.0) with [calibration examples](skills/ai-pilot-eval/references/calibration.md), and an independent rater re-scores a sample to measure agreement.

**AI proficiency.** On a separate axis, the same raters in the same pass score how well you work AI tools. Each of six dimensions gets 1–5 on behaviour, and four of them also take in a measurement from the logs or your workbench:

| Dimension | Weight | Looks at | Measured part |
|---|---|---|---|
| Models and limits | 10 | Matching model and reasoning effort to difficulty; switching to search or scripts beyond the model's reach | — |
| Context | 20 | Giving the material up front; managing context when the topic changes | — |
| Tools and extensions | 10 | Using the right skills, MCP servers, search, browser, screenshots | 50%: set-up (skills, subagents, MCP servers, and instruction-file coverage of non-simple projects) + actual use on medium/high problems |
| Parallel work | 15 | Splitting independent parts into parallel lines | 70%: parallel lines working at once, subagents running together in one conversation included, also while you are away |
| Long runs | 25 | Giving a checkable standard for done and letting AI get it right on its own for a long stretch | 70%: run length of uncorrected instructions on medium/high problems, P90 and P50 weighted by time (3 h earns all); `/goal` and `/loop` runs that only ask for a result are left out |
| Workbench | 20 | Turning repeated workflows into skills, commands, subagents, hooks | 50%: how many of the tools you declared as yours were used, and on how many medium/high problems |

The total maps to levels L1–L4, split at 40, 60 and 80. Before rating you declare which tools you wrote; without a declaration, workbench is scored on behaviour only. Instruction files (`CLAUDE.md` / `AGENTS.md`) count once, as coverage under tools, and only for non-simple projects: a project with fewer than 20 instructions or 3 conversations in the period, or no medium/high problem, needs none. The report shows both axes side by side and never adds them: better tools don't make up for gaps in judgment. Design and sources: [`docs/Y轴-AI熟练度.md`](docs/Y轴-AI熟练度.md) (Chinese); `--no-y` turns it off.

The report also shows **token use** — per day and model, per tool, by task type, and the problems and projects that used the most — in a short overview in part 1 and its own part after the details. It covers exactly the rated conversations, is read from local logs (Claude Code, Codex and GitHub Copilot CLI record tokens; tools that don't, such as Copilot in VS Code, are listed as not recorded) and is never part of either score.

The report is a 16:9 slide deck (one PDF page per slide): a contents page up front, a navigation bar on every page, and a title on each page that states its conclusion in a full sentence. The cover carries one line, picked per report, with the assessment time, data source, disclaimer, rubric versions and a QR code to this repository; re-rendering the same summary keeps the same cover, and `render.py --cover-line N` chooses the line. Its **Start** button plays the next page, *AI Journey*: a flight from night to sunrise past four stops of plain counts behind both axes, each an instrument panel (a round gauge for the main number; for the smaller ones a small dial for a count, bars on one scale for amounts to compare, a split bar for shares of a whole, a day strip for dates), an aircraft flies the route from stop to stop, the main number comes first, then a passage is typed out at reading speed saying what each smaller number is: time (dates, hours of AI work, hours with you present), tokens (by model), instructions (conversations, agent and skill runs, longest and P90 AI work on one instruction) and tasks (by thinking demand, with projects and tools), ending on the number of key decisions. These are shown only, never scored; a count the logs do not hold is left out, and the PDF shows the final frame. The first page after it lists on the left, as plain questions, what each axis asks (one question per scoring dimension); on the right dots land at random in the four quadrants, bringing out each one's name and description, and the page ends on “Which quadrant are you in?”.

## Scoring changes

### 2026-12-28 · AI proficiency rubric Y2.2 (plugin 0.8.1)

**Y5 Long runs is now measured by time, not by number of instructions.** With a P90 by count, long runs that were less than about a tenth of the instructions were almost invisible, so talking a task through before one long run cost points.

| Change | Before | Now |
|---|---|---|
| Statistic | P90 over instructions | **P90 and P50 weighted by AI working time, half each** |
| Full marks at | 1 h | **3 h** (45 s is still zero, log scale) |
| One very long run | Counted | The longest run is left out first |

Which instructions count, the minimum of 10 and the 30% behaviour + 70% measured mix are unchanged. Re-run `ymeasure.py`, then `aggregate.py`; Y5 and the AI proficiency total are not comparable with Y2.1 and earlier.

### 2026-12-20 · AI proficiency rubric Y2.1 (plugin 0.7.1)

**Y2 Context now includes measured context load.** The extractor records each instruction's peak main-thread context (percent of the model's window; subagents excluded) and automatic compactions.

| Change | Before | Now |
|---|---|---|
| Y2 score | Behaviour only; `/clear` and `/compact` were rater hints, automatic compactions were dropped | **50% behaviour + 50% measured**. Measured = 70% load + 30% handling. Load is the share of instructions served at ≥ 60% context (≤ 10% full marks, ≥ 40% zero). Handling looks at how high-load runs end: `/compact` or `/clear` (including a new conversation opened with `/clear` within an hour) counts as handled, an automatic compaction as not |
| Often above 60% | No penalty | When ≥ 40% of instructions run above 60%, Y2 is capped at 0.5 (a raw 3) |
| Raters | Could not see how full the context was | Each turn carries `ctx` and `ac`; a problem mostly above 60% with no compaction or clearing → Y2 at most 2; with an automatic compaction or ≥ 80% → 1 |

**Codex and GitHub Copilot evidence**: Codex web searches, image generation and MCP calls now count as tool use (Y3), and its questions to the user and subagents in newer logs are recognised. Copilot CLI's `/compact`, `/clear` and `/model` go to the next instruction's `pre`, "auto" is recorded as the model it picked, and MCP and web fetches count as tools. Copilot in VS Code records the model "auto" picked and MCP tools. When Copilot runs on auto, each turn is marked `auto`: model changes auto made are not the user adjusting settings, so Y1 does not earn a 4 from them. Copilot logs no context window, so Y2's measured part is not observable there and Y2 uses behaviour only; the report says those conversations' Y2 is not directly comparable with other tools.

**Effect on scores**: Y2 is 20 of the 100 AI proficiency points. People who keep the context lean gain slightly; people who often work above 60% get at most 10 points for Y2, 3–8 fewer than before. One user's 30 days: 3.1% of 1,817 instructions above 60%, 7 of 10 high-load runs handled by the user, measured 0.91.

### 2026-12-20 · Think intensity rubric v4.9–v5.0, AI proficiency rubric Y2.0 (plugin 0.7.0)

**A new step: declare the tools you wrote.** After choosing projects, the skills, subagents and MCP servers those conversations used are listed (one row per plugin, with its source for reference) and you declare which are yours (`tools.py`). Nothing is pre-ticked or assumed: committing a project's configuration does not mean you wrote the tools it wires in.

**Think intensity (v4.8 → v5.0)**

| Change | Before | Now |
|---|---|---|
| Choices on a skill's page | Rulings made on a skill's own page, such as the Opera Stage decision page, left only "answered" in the transcript; raters could not see them, mostly scored F and disagreed | Extraction reads the decision records the page leaves (`docs/decision/*.decisions.json`) and counts who decided how many items, never what was chosen. Picked by you: independent judgment U, understanding F; handed to the AI or decided by it unattended: delegation, N; left at the default: F |
| Your own tools | Treated like anyone's; done by the workflow = F | A check of yours that ran **and whose result you looked at** → verification U; your gates and records → ownership U; decisions made by your own rules → independent judgment F, U inside a long-running command with a clear input |
| Long-running commands `/goal`, `/loop` | Key decisions covered by `/goal … no questions` = N | Judged on **the command's own input**: states basis and standard (充分), only one of them (部分), only asks for a result (简单). Clear input: decisions it settles → independent judgment U; decisions AI makes on its own during the run that the command did not cover stay N. Only a result: intent clarity at most F |

**AI proficiency (Y1.2 → Y2.0)**

| Change | Before | Now |
|---|---|---|
| Weights | models 15, context 20, tools 15, parallel 15, long runs 15, workbench 20 | models **10**, context 20, tools **10**, parallel 15, long runs **25**, workbench 20 |
| Y6 workbench | Behaviour only | **Behaviour 50% + measured 50%**. Measured = built 50% (own tools used, log scale, 3 earns all) + used 50% (share of medium/high problems that used one, 20% or more earns all). Only tools you declared count; without a declaration, behaviour only |
| Y5 long runs | Every long run counted the same | A run that only asks for a result (简单) scores at most 2 on behaviour and is left out of the run-length measure |
| Y4 parallel work | Parallel lines counted only in minutes you were at the computer | Counted over **all AI work**, including while you were away: keeping several lines running unattended is part of the skill |
| Y3 instruction-file coverage | Over all projects | Non-simple projects only: a project with fewer than 20 instructions or 3 conversations in the period, or no medium/high problem, needs no `CLAUDE.md` / `AGENTS.md` |
| Instruction files counted once | Having one earned points in Y2, Y3 and Y6 | Counted once, in Y3's set-up coverage; Y2 and Y6 no longer score for having or updating one, and Y6 only for newly writing a practice into one |

**Report**: the analysis part gets a "tool use" page — how many problems used each plugin, skill, subagent and MCP server, whether you named it or AI called it, the verification and safeguard verdicts on those problems, how the workbench measure is computed, and the long-running commands by input level with their run time. The set-up page also lists the simple projects that need no instruction file.

**How scores move** (estimated on one user's real data)
- AI proficiency: strong long runs with average models and tools gain, the reverse loses; the weights alone usually move it within ±4. Frequent use of your own tools and running several lines unattended raise it clearly. One period of that user's data: parallel work 13 → 38, total 50.3 → 53.0.
- Think intensity: problems where you rule on a skill's page yourself or use your own checks and gates gain; page rulings handed to the AI and long-running commands that only say "finish this iteration, no questions" lose. For that user the two roughly cancel out, an estimated change within ±1.

**After upgrading**
- Re-run `extract_all.py` to get page choices (`skill_choices`) and subagent types. An older run folder can get page choices with `python3 -X utf8 -I skill_choices.py --data <run>/data` (add `--cwd PROJECT=PATH` when its manifest has no project paths).
- Re-run `ymeasure.py`: older files count parallel lines only while present; `aggregate.py` warns and marks the report not comparable.
- Run `tools.py` before rating to declare your own tools, then batch and rate; aggregate with `aggregate.py --own-tools`.
- Results from v4.8 / Y1.2 or earlier are not comparable with new reports.

### 2026-12-20 · AI proficiency rubric Y1.0–Y1.2 (plugin 0.4.0)

Only three AI proficiency (Y axis) dimensions change; think intensity (X axis) and the other AI proficiency dimensions are unchanged.

| Dimension | Before (Y0.9) | Now (Y1.2) |
|---|---|---|
| Y3 Tools and extensions | Behaviour only | **Behaviour 50% + measured 50%**. Measured = set-up 50% + use 50%. **Set-up**: whether skills, subagents and MCP servers are configured (user-level, project-level and installed-plugin ones all count), 1 or 0 each; instruction files (`CLAUDE.md` / `AGENTS.md` and the like) as the share of **projects** that have one; the mean of the four. **Use**: medium- and high-demand problems only (low-demand ones excluded); a problem counts when any of its instructions used a skill, MCP server or subagent; 20% or more earns all of it, less is pro rata; with fewer than 10 such problems, set-up only |
| Y4 Parallel work | Measured as sessions working at once; subagents not counted | Measured as **parallel lines**: per session and minute, the larger of "main thread working" and "subagents running at that moment". Several subagents running together in one conversation count as several lines; a main thread waiting on one foreground subagent is still one line |
| Y5 Long runs | Behaviour included low-demand problems | Behaviour and measurement **count medium- and high-demand problems only**; raters mark low-demand problems NA |

The report follows: Analysis gains a "tool set-up and actual use" page listing the projects without an instruction file, and the AI proficiency calculation table and dimension bars show points against each dimension's maximum.

**Effect on scores**
- Y3: with everything set up and use at 20% or more of medium/high problems, Y3 can rise by about 3–4 points; with almost nothing set up and little use, it can fall by about 4–5. The lower the behaviour score, the larger the change.
- Y4: people who often run several subagents together in one conversation rise; one session at a time with subagents in sequence stays about the same.
- Y5: raters seldom score long runs on low-demand problems, so most people see little change.

**After upgrading**
- Re-run `ymeasure.py`: an older `ymeasure.json` (reference set before 2026-12-20) has no parallel-line data; `aggregate.py` warns and marks the report not comparable.
- Re-run `workbench.py` so that skills, subagents and MCP servers from installed plugins are counted.
- Results rated under Y0.9 or earlier still aggregate, with Y3–Y5 computed the new way; AI proficiency is not directly comparable with older reports.

## The report

A local **HTML / PDF** file (also exportable from the page) of 16:9 pages, opening with a contents page, in five parts:

1. **Overview**: the quadrant chart (think intensity in blue, AI proficiency in green, split at 50); key findings written as behaviour, "what you do well" and "what to change", each with a real problem as evidence, plus advice in priority order; token use at a glance.
2. **Two axes**: think intensity as a reliance spectrum per task type plus the five-habit radars; AI proficiency as a six-dimension radar with points against each dimension's maximum.
3. **Analysis**: strengths, gaps and example conversations per task type, the attitude table and the action list; for AI proficiency, the calculation, the evidence per dimension, the log measurements, tool set-up and actual use, and how each skill, subagent and MCP server was triggered, with the input of long-running commands.
4. **Token use**: by day and model, by tool and by task type, and the problems and projects that used the most.
5. **Method and appendix**: how both axes are scored, per-project and per-problem data, inter-rater agreement, limits and sources.

## Usage

```
Run my AI Pilot Eval for the last 30 days
Quick re-test, only the Pose3D and Opera projects     # sampling mode, cheaper
Make a PDF
Merge the results from this machine and my laptop
```

You choose which projects and conversations are included, see an estimated token cost, and confirm before anything is scored. Before rating, the skills, subagents and MCP servers those conversations used are listed and you declare which ones you wrote (you can skip it; workbench is then scored on behaviour only).

<details>
<summary><b>Report language</b></summary>

- The language is detected from what you typed in the selected conversations (code, paths and links are ignored). Simplified and Traditional Chinese are told apart.
- You confirm the language once before scoring, or set it upfront (*"report in English"*). It must be fixed before scoring because raters write titles and reasons in it. Your quotes stay in the original language.
- English, 简体中文 and 繁體中文 are built in (`assets/i18n/`). Other languages are translated from English at render time.
</details>

<details>
<summary><b>Scope</b></summary>

Only **interactive Claude Code on this machine** (`~/.claude/projects`) is included.

| | |
|---|---|
| ✅ Included | Terminal; VS Code extension and forks (Cursor, Windsurf…); JetBrains; Neovim / Emacs via IDE protocol; Claude Desktop Code tab |
| ❌ Programmatic | `sdk-*` sessions (`claude -p`, Agent SDK) are excluded by default. This also excludes Agent-SDK front-ends such as Zed (ACP) |
| ❌ Not local | claude.ai/code and cloud sessions; GitHub Actions; Claude in Slack; regular claude.ai / Desktop chats |
| ❌ Other tools | Codex, GitHub Copilot, etc. |

Context your editor attaches (open file, selection) doesn't count as your words. Use `--skip-entrypoints ''` to keep every source, or `--entrypoints cli,claude-vscode` to choose which ones to keep.
</details>

<details>
<summary><b>Multiple machines</b></summary>

Run the plugin on each machine, then copy each `~/.ai-pilot-eval/runs/<run>/` (only `results/` and `data/manifest.json` are needed) into one place and ask it to merge. Results from a different rubric version or rater model are flagged as not directly comparable.
</details>

## Privacy

- It reads local transcripts only. Scoring runs as subagents under your own Claude account.
- All output goes to `~/.ai-pilot-eval/runs/<timestamp>/`. Nothing is uploaded.
- The report quotes you, so read it before you share it.

## Cost

About 1.5 tokens per character. A full 30-day run (~1,500 turns) with re-rating and the retold cases uses **~2.6M tokens**. Sampling mode (latest 40 turns per project) usually stays **under 500K**.

## Sources

| Source | Used for |
|---|---|
| Addy Osmani, [*Critical thinking when agents do the work*](https://x.com/addyosmani/article/2117512471930167377) ([post](https://x.com/addyosmani/status/2117512471930167377)), X, 2026 | Offloading → deferral → surrender spectrum; intent debt; surrendering verification |
| Shaw & Nave, [*Thinking—Fast, Slow, and Artificial*](https://papers.ssrn.com/abstract=6097646), Wharton, 2026 ([summary](https://executiveeducation.wharton.upenn.edu/thought-leadership/wharton-at-work/2026/05/thinking-fast-slow-and-artificially/)) | Cognitive surrender: concept and evidence |
| Lee et al., [*The Impact of Generative AI on Critical Thinking*](https://www.microsoft.com/en-us/research/?p=1135061), CHI 2025 | Shift toward verification and task stewardship |
| Facione, [*The Delphi Report*](https://philarchive.org/rec/FACCTA), APA, 1990 | Consensus definition of critical-thinking skills and dispositions |
| CCTST / CCTDI, W-GCTA, HCTA ([overview](https://plato.stanford.edu/entries/critical-thinking/assessment.html)) | Skill dimensions and the five attitudes |

A 16-item self-assessment scorecard (Chinese) that maps to these instruments is in [`docs/`](docs/AI时代批判性思维打分表.md) ([interactive](docs/scorecard.html)).

## Limitations

- It only sees the local transcripts listed under Scope. Claude's replies are partly truncated, and screenshots aren't visible.
- The rubric is **not externally validated**. Use it to track your own change over time, not to compare yourself with others.
- Which tools are yours is your declaration and cannot be checked. The simple-project thresholds (20 instructions, 3 conversations) assume the default 30 days; for very different periods treat them as a guide.
- Choices on a skill's page are read only from Opera Stage decision records for now; for other skills' pages, only what the transcript shows (you say you answered, AI confirms it read your choices) counts.

## Layout

```
agents/pilot-rater.md       rater and case writer (fixed model)
skills/ai-pilot-eval/
  SKILL.md                  extract → select → declare own tools → batch → rate → re-rate → aggregate → retell cases → report
  references/               rubric.md, rubric-y.md (AI proficiency), calibration.md
  scripts/                  Python 3, no dependencies
  assets/                   report.html, i18n/
docs/                       self-assessment scorecard, AI proficiency design, methodology deck
  deck-src/                 generator and simulation for the methodology deck
```

## License

[MIT](LICENSE)
