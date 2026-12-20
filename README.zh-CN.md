# AI Pilot Rating · AI 驾驭力评级

**你是驾驭者，还是行动者？**

[English](README.md) · **简体中文**

一个用于 Claude Code 和其他 AI 编程助手的插件：根据你本机的会话记录，从两个独立的维度评估**你**怎样驾驭 AI：思考强度（协作时投入了多少批判性思维）和 AI 熟练度（工具用得好不好）。

```
/plugin marketplace add 10XTeams/ThinkIntensity
/plugin install ai-pilot-rating@ai-pilot-rating
```

然后对 Claude Code 说："给我做一次最近 30 天的 AI 驾驭力评级"。

## 为什么

"测试全部通过 ✅" → `ok，提交` → 上线。有了 agent，你很容易批准了一段总结，却一个决定都没做。

Addy Osmani 把这种状态的终点叫作**认知投降**（cognitive surrender）：AI 的答案悄悄成了你的答案（[*Critical thinking when agents do the work*](https://x.com/addyosmani/article/2117512471930167377)，X）。研究也印证了这一点：

- **Shaw & Nave，沃顿 2026**（[SSRN](https://papers.ssrn.com/abstract=6097646)）：借助 AI 时，AI 答对正确率提高约 25 个百分点，AI 答错则下降约 15 个百分点；两种情况下信心都上升了。
- **Lee 等，微软研究院，CHI 2025**（[论文](https://www.microsoft.com/en-us/research/?p=1135061)）：知识工作者越信任生成式 AI，自报的批判性思考越少。

AI Pilot Rating 按你实际做了什么来告诉你处在哪个位置，而不是按你记得自己做了什么。

## 评什么

会话历史会被切成一个个**问题**（一个目标从提出到完成）。

**1. 问题有多难。** 看五个特征，每项 0–2 分：不确定性、主干决定数、后果（可撤销 → 撤销有成本 → 不可逆或对外）、新颖度、需求冲突。按总分把每个问题归入思考要求低、中、高三类任务，每类的要求不同：

| 任务类型 | 特征分 | 怎样算做得好 |
|---|---|---|
| 低思考要求的任务 | 0–3 | 讲清目标后放手，不必逐一检验 |
| 中思考要求的任务 | 4–6 | 放行前检验结果，弄懂 Claude 的取舍 |
| 高思考要求的任务 | 7–10 | 先有自己的判断、定好标准，再让 Claude 执行，交付前检验 |

**2. 思考是谁做的。** 每个问题按五项协作习惯打分，每一步标出是**你**做的、**Claude** 做的（你接受了），还是**没人**做。有多个主干决定的任务，逐个决定判。

| 协作习惯 | 问的是 |
|---|---|
| 意图清晰 | Claude 动手前，你讲清目标、约束和完成标准了吗？ |
| 独立判断 | 关键决定上，你有自己的看法，还是直接接受？ |
| 验证 | 你看的是真实证据，还是只看了总结？ |
| 理解 | 你知道 Claude 做了哪些取舍、为什么吗？ |
| 担当与标准 | 不可撤销或对外的操作前，你把关了吗？结论和教训沉淀下来了吗？ |

**3. 总分，满分 100。** 三类任务按思考要求固定配分：低要求 16.7、中要求 33.3、高要求 50（1 : 2 : 3）。每类得分 = 配分 × 该类五项习惯的平均表现。没做过的那类任务不得分，所以亲自主导高要求任务才能把总分拉上去。

**4. 你的位置。** 每类任务单独落在一条**依赖光谱**上：回避使用 · 过度把控 · *协作增强* · *合理放手* · 被动依从 · 放弃判断。低要求任务完全放手算好事；在关键决定上让 Claude 的答案不知不觉成了你的结论，就不算了。

**5. 态度。** 五项态度（1–5 分）取自德尔菲专家共识和 CCTDI 量表里的批判性思维倾向：求真、开放、好奇、推理自信（独立）、审慎。报告把每项态度和它应该体现出来的那项习惯放在一起对照，不计入总分。

多个评分子代理并行，按固定[细则](skills/ai-pilot-rating/references/rubric.md)（v4.8）和[校准样例](skills/ai-pilot-rating/references/calibration.md)打分，再由一个独立评分员抽样复评，计算一致率。

同一批评分员在同一次评分中，还会在另一条轴上评 **AI 熟练度**：模型、上下文、工具、并行、长时间无人值守和自建工作台；其中三项有实测部分：工具看配置（skill、子代理、MCP、按项目统计的规则文件）和中、高要求问题里的实际触发比例；并行看会话时间戳里的并行线数，同一对话里同时运行的子代理也算；长程看中、高要求问题里未被纠正指令的连续工作时长。报告把两条轴并列展示，但不相加：工具用得再好，也不能抵消判断上的缺口。设计与依据见 [`docs/Y轴-AI熟练度.md`](docs/Y轴-AI熟练度.md)；加 `--no-y` 可以只评思考强度。

报告还会展示 **Token 使用量**：按天按模型、按工具、按任务类型，以及用量最多的问题和项目。第 1 部分有一段概览，详细解释之后单独一部分做分析。统计范围和评分完全一样，数据来自本机日志（Claude Code、Codex、GitHub Copilot CLI 记录 token；VS Code 里的 Copilot 等不记录的工具会标出来），不计入任何一条轴的得分。

报告是 16:9 的幻灯片式页面（PDF 每页一张）：开头是目录，每页都有导航栏，每页标题用一句完整的话给出这一页的结论。

## 报告

输出本地 **HTML / PDF**（页面上也能一键导出 PDF），分四部分：

1. **总览**：四象限图（横轴思考强度、纵轴 AI 熟练度，以 50 分为界），两轴得分，以及四个象限（驾驭者、行动者、手工匠、旁观者）各自的含义。
2. **两轴得分**：思考强度的依赖光谱（每类任务一条）和五项习惯雷达图；AI 熟练度的六维雷达图和各维度得分。每一项都能点击跳到第 3 部分对应的解释。
3. **详细解释**：每类任务的亮点与提升点（逐步回顾过程、用大白话说明判断、给出下次可以照着说的建议）、态度对应表、行动清单；AI 熟练度每个维度的依据、按工作类型的拆分、日志实测，以及放大后的产出有没有人看。
4. **评分方法与参考文献**：两条轴怎么评、分项目和逐个问题的数据、复评一致率、局限和引用来源。

## 使用

```
给我做一次最近 30 天的 AI 驾驭力评级
快速复测一下，只看 Pose3D 和 Opera        # 抽样模式，更省
生成 PDF
把这台和另一台机器的结果合并
```

参与评测的项目和对话由你来选，选完会显示预估 token，你确认后才开始评分。

<details>
<summary><b>报告语言</b></summary>

- 根据你在选中对话里自己输入的内容（不算代码、路径、链接）自动检测语言，能区分简体和繁体。
- 评分前会让你确认一次，也可以一开始就指定（"用英文出报告"）。语言必须在评分前定下来，因为评分员会用这个语言写标题和理由；你的原话保留原文。
- 内置简体中文、繁體中文、英文三套界面文字（`assets/i18n/`），其他语言在生成报告时从英文翻译。
</details>

<details>
<summary><b>评测范围</b></summary>

只评**在本机交互使用的 Claude Code**（`~/.claude/projects`）。

| | |
|---|---|
| ✅ 包含 | 终端；VS Code 扩展及 Cursor、Windsurf 等；JetBrains；通过 IDE 协议接入的 Neovim / Emacs；Claude Desktop 的 Code 标签页 |
| ❌ 程序化调用 | `sdk-*` 会话（`claude -p`、Agent SDK）默认排除，Zed（ACP）等基于 Agent SDK 的前端也因此被排除 |
| ❌ 不在本机 | claude.ai/code 与云端会话；GitHub Actions；Slack 里的 Claude；claude.ai / Desktop 普通聊天 |
| ❌ 其他工具 | Codex、GitHub Copilot 等 |

编辑器自动附带的打开文件和选中代码不算你写的话。`--skip-entrypoints ''` 保留全部来源，`--entrypoints cli,claude-vscode` 只收你指定的来源。
</details>

<details>
<summary><b>多台机器</b></summary>

在每台机器上分别运行，把各自的 `~/.ai-pilot-rating/runs/<run>/`（只需要 `results/` 和 `data/manifest.json`）拷到一处，再让它合并。细则版本或评分模型不同的结果会被标为"不可直接比较"。
</details>

## 隐私

- 只读本机记录，评分在你自己的 Claude 账号下由子代理完成。
- 所有输出都写在 `~/.ai-pilot-rating/runs/<时间>/`，不上传。
- 报告里有你的原话，分享前请先看一遍。

## 成本

约 1.5 token / 字符。30 天全量（约 1500 轮）加复评和案例回顾约 **260 万 token**；抽样模式（每个项目最近 40 轮）通常在 **50 万以内**。

## 引用来源

| 来源 | 用于 |
|---|---|
| Addy Osmani，[*Critical thinking when agents do the work*](https://x.com/addyosmani/article/2117512471930167377)（[原帖](https://x.com/addyosmani/status/2117512471930167377)），X，2026 | 卸载 → 依从 → 投降光谱；意图债务；验证本身也被交出去 |
| Shaw & Nave，[*Thinking—Fast, Slow, and Artificial*](https://papers.ssrn.com/abstract=6097646)，沃顿，2026（[解读](https://executiveeducation.wharton.upenn.edu/thought-leadership/wharton-at-work/2026/05/thinking-fast-slow-and-artificially/)） | 认知投降的概念与实验证据 |
| Lee 等，[*The Impact of Generative AI on Critical Thinking*](https://www.microsoft.com/en-us/research/?p=1135061)，CHI 2025 | 批判性思维转向核实与任务把关 |
| Facione，[*Delphi 报告*](https://philarchive.org/rec/FACCTA)，美国哲学学会，1990 | 批判性思维技能与倾向的专家共识定义 |
| CCTST / CCTDI、W-GCTA、HCTA（[综述](https://plato.stanford.edu/entries/critical-thinking/assessment.html)） | 技能维度与五项态度 |

[`docs/`](docs/AI时代批判性思维打分表.md) 里有一份 16 项自评打分表，逐项对照上面这些测评（另有[交互版](docs/scorecard.html)）。

## 局限

- 只看得到「评测范围」里的本机记录。Claude 的回复会被截断，截图看不到。
- 细则**未经外部效度验证**，适合追踪自己的变化，不适合和别人比较。

## 目录

```
agents/pilot-rater.md       评分员与案例撰写（固定模型）
skills/ai-pilot-rating/
  SKILL.md                  提取 → 选择 → 分批 → 评分 → 复评 → 汇总 → 案例回顾 → 报告
  references/               rubric.md、rubric-y.md（AI 熟练度）、calibration.md
  scripts/                  纯 Python 3，无依赖
  assets/                   report.html、i18n/
docs/                       自评打分表、AI 熟练度设计
```

## 许可

[MIT](LICENSE)
