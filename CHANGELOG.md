# Changelog

## 未发布

- 收录配套条款调研（`research/`）：完整报告、179 行工具条款和 21 行审稿政策数据（CSV / JSON，核实状态统一为四个标准值）、人工修正记录；以 CC BY 4.0 发布，附英文摘要。
- 新增测试：工具使用的条款快照必须与公开的调研数据一致。
- 调研补充（2026-12-11，第二批）：新增 TRAE / Coze / 豆包（Dola）/ Kimi 的国际版，WorkBuddy 国内版，CodeBuddy 两站，Lingma 国际版，DeepSeek 国际 API；TRAE 国内版按 trae.cn 条款重写；DeepSeek 消费端与 API 拆行。
- 调研补充（2026-12-11）：新增阿里云百炼中国站（两行）、智谱开放平台、MiniMax 国内开放平台；百炼国际改为引用官方条款原文；数据新增 `jurisdiction`（适用法域）字段，`region` 只表示厂商国别。
- 调研修正（2026-12-11）：Claude 消费版、Claude Code 个人版的“默认训练”字段改为引用消费者条款“unless you opt out”的原文，与评级理由一致；评级不变。

## 0.4.0 (2026-12-09)

- 改名为 WhoSeesMyDraft（原 ai-privacy-check）。
- 规则拆成每个工具一个文件（`rules/tools/<id>.json`），加载时按 JSON Schema 校验。
- 新增 DVC、Gradio、Streamlit、Ultralytics、conda / Anaconda，共 48 个工具。
- 报告生成环境变量一键关闭命令（`fix-*.ps1`），会改变正常功能的项默认注释掉。
- 每个工具标注规则核实日期，超过 180 天提醒可能过时。
- 条款风险附原文链接；英文报告的条款层级和安全配置有了译文。
- 新增 `--project-only`（任何系统可用）和 `--version`；非 Windows 系统给出明确提示。
- 新增自动化测试（`tests/`）。

## 0.2.0

- 严重程度分级、项目级配置检查、中英双语报告、精简版报告。
