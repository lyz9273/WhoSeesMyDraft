# Changelog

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
