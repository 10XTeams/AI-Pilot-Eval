# 方法论 PPT 的生成脚本

`docs/评估方法论.pptx` 由这里的脚本生成，不要直接在 PowerPoint 里改：改完重新生成会被覆盖。

| 文件 | 作用 |
|---|---|
| `build.js` | 生成 20 页的方法论 PPT（pptxgenjs）。页面内容都写在脚本里 |
| `build-hant.js` | 繁体中文（台湾用语）版：把 `build.js` 的文字经 OpenCC 转换、引号改为「」、字体改为微软正黑体后生成，写到 `docs/評估方法論（繁體）.pptx` |
| `simulate.py` | 让模拟人物跑一遍真实的 `aggregate.py`，得出第 18、19 页的点和范围 |

## 重新生成 PPT

```bash
node docs/deck-src/build.js            # 默认写到 docs/评估方法论.pptx
node docs/deck-src/build.js out.pptx   # 或写到别处
node docs/deck-src/build-hant.js       # 繁体版，默认写到 docs/評估方法論（繁體）.pptx
```

繁体版只改 `build.js`，不要单独维护：两个版本每次一起重新生成。

依赖：
- Node.js 和 `pptxgenjs`（`npm i pptxgenjs`）；繁体版另需 `opencc-js`（`npm i opencc-js`）。
- 版式引擎 `.claude/skills/BACH-PPT/lib/bach-template.js`。它是本机的项目 skill，没有提交进仓库；换一台机器要先把 BACH-PPT skill 放到这个位置。

检查版面：`soffice --headless --convert-to pdf out.pptx`，再逐页看。

## 细则或计分改了以后

1. 改 `build.js` 里对应的页面：封面的细则版本、第 14 页指标表、第 16 页计分公式、第 17 页 Y5 实测等。
2. 计分脚本改了，就重跑模拟：

   ```bash
   python3 -I docs/deck-src/simulate.py            # 默认用 skills/ai-pilot-eval/scripts/aggregate.py，每人 20 次，含评分噪声
   ```

   把输出的均值和范围填进 `build.js`：第 18 页的点（`["A", X, Y]`）和第 19 页的 `data`（每行依次是 X 最低、均值、最高，Y 最低、均值、最高）。
   - 模拟要按当前格式写输入（`ymeasure.json` 的参考点日期、工作台快照、各问题的工具调用）。`aggregate.py` 的输入格式变了，`simulate.py` 也要跟着改。
   - 每个人物的设定（思考水平、熟练度、任务结构、问题数、并行线数、运行时长、工具配置、自写工具）在 `PERSONAS`、`TOOLS`（Y3 的配置与触发）和 `OWN`（Y6 的自写工具个数与使用比例）里；Y 的结果取决于这些设定。
