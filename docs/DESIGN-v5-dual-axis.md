# ThinkIntensity 5.1 设计方案：双轴四象限 × 判定纠偏 × 多端归并

本文档将团队讨论（Eddy & Resley, 2026-12-10）落地为可执行的数据契约、清洗规则与双轴评估架构，在兼容 v4.6 多端抽取器的基础上，面向**个人自查**与**客户 CEO/CIO 团队转型服务**两个场景演进。

## 1. 双轴评估体系（思考强度 Y × AI 熟练程度 X）
- 思考强度占 55%，覆盖问题发现、拆解、溯因、判断、反证、迁移、核验。
- AI 熟练度占 45%，覆盖分工、上下文、工具、模型、并行、节奏、纠偏、自动化、技能积累、团队复用。
- 实际成果独立记录节时、质量、首次完成和业务价值。缺证据时不计零分。
- `skill_library.py` 只读本地技能记录。`assessment.py` 从清洗后的对话提取行为和成果，岗位权重及最低样本要求见[评分细则](../skills/think-intensity/references/rubric-v5.md)。

## 2. 四级数据卫生清洗与三段式授权（`scripts/hygiene.py`）
1. `infra_retry`：剔除断网、报错、`interrupted`、空回复后 5 分钟内的恢复重发。
2. `probe_noise` / `synthetic`：剔除连通性探针（`ping`、`say yes`、`test`）与系统注入/压缩摘要。
3. `cross_device_gap`：结合本地 `--git-roots` 个人提交记录标定跨机开发盲区日，避免拉低活跃均值。
4. `contractual_delegation`：识别「事前触发 Skill/显式流程约束 + 事后验证」的授权模式并正向计分，纠正旧版将高阶流程授权误判为“过度放权”的问题。

## 3. 隐私边界与云端汇聚契约
- 原始对话与源码严格留在本机，永不上传；云端仅接收符合 `schemas/report-payload.v1.json` 的脱敏聚合包（支持 `--strict-privacy` 剥离一切原话与项目名）。
- 云端按 `(user_alias, device_id, date)` 自动合并多设备结果；前端报告内置交互式校准按钮，支持一键导出 `calibration-feedback.json` 用于小范围验证迭代。
