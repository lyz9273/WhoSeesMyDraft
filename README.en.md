<div align="center">

# WhoSeesMyDraft

**Who can see your unpublished research?**

One command to check whether the AI tools on your computer may carry your drafts, code and experiment data off the machine

[![tests](https://github.com/lyz9273/WhoSeesMyDraft/actions/workflows/tests.yml/badge.svg)](https://github.com/lyz9273/WhoSeesMyDraft/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)
![Windows](https://img.shields.io/badge/platform-Windows-0078D4)
![No dependencies](https://img.shields.io/badge/dependencies-none-2f7d4f)
[![MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

[中文](README.md) · English

</div>

---

Researchers use more and more AI tools, and many of them quietly send data out by default. The relevant settings are scattered across apps and hard to audit one by one. For example:

- **Weights & Biases** syncs experiment data to its cloud by default;
- **Ultralytics (YOLO)** usage analytics include dataset and model file names, so unpublished project names go along;
- **conda**'s newly bundled plugin reports every package in your active environment and your search terms;
- **LM Studio** with "serve on local network" lets anyone on the same network call your local models;
- many chat assistants train on your data by default, and the switch lives only in your account settings.

WhoSeesMyDraft reads these settings locally and tells you which ones are still on and how to turn them off.

<p align="center"><img src="docs/images/report-en.png" width="720" alt="Report screenshot: settings to change, sorted by severity, with a copyable opt-out command block"></p>
<p align="center"><sub>Demo report (generated from fake data)</sub></p>

## Features

- 🔒 **Read-only and offline**: reads local config files, the registry and environment variables only. It changes no settings and makes no network requests.
- 🙈 **Conclusions only**: the report shows "off / on / not set", never raw config contents, environment-variable values, API keys or tokens.
- 📎 **Every rule is sourced**: only settings verified in official docs or official source code are included, with links and verification dates in the report.
- ⚡ **Easy to fix**: anything that can be turned off with an environment variable comes as a copyable PowerShell block, with undo commands.
- 📦 **One file, no dependencies**: a single Python script using only the standard library.

## Quick start

Requires Windows and Python 3.11 or later.

```powershell
git clone https://github.com/lyz9273/WhoSeesMyDraft.git
cd WhoSeesMyDraft
python whoseesmydraft.py
```

The report is written to `reports/`; open it in a browser. To check a project as well:

```powershell
python whoseesmydraft.py --project D:\research\my-paper
```

| Option | Effect |
|---|---|
| `--project PATH` | Also scan a project folder: AI APIs called, project-level config, possible plaintext secrets (file names only). Repeatable |
| `--project-only` | Scan project folders only, skipping installed tools; works on macOS / Linux too |
| `--lang zh\|en` | Report language; defaults to the system language |
| `--all` | List every tool in the rules, including ones not installed |
| `--out DIR` | Output folder |

## What the report contains

| Section | Contents |
|---|---|
| **Settings to change** | Sorted by severity: 🔴 uploads content · 🔴 exposed to the network · 🟡 usage stats · 🔵 only when you act |
| **One-block fix** | Environment-variable opt-outs combined into one PowerShell block, also saved as `fix-*.ps1`. Never run automatically; changes that alter normal behaviour (e.g. stopping W&B sync) are commented out |
| **Account training switches** | Server-side switches the script cannot read, with where to find them and their defaults; tick them off as you go (stored in your browser only) |
| **Project code** | With `--project`: AI services called, project-level config, possible plaintext secrets |
| **Terms risk** | A risk rating of each tool's terms (default → after the safest configuration), with links to the original terms |

## Tools covered (48)

| Category | Tools |
|---|---|
| Chat and writing | ChatGPT · Claude · Google Gemini · Microsoft Copilot · DeepSeek · Kimi · Doubao · Tencent Yuanbao · Quark · Grammarly · QuillBot · DeepL |
| Coding | Claude Code · OpenAI Codex · GitHub Copilot · VS Code · Cursor · Windsurf · Gemini CLI · Qwen Code · Qoder · TRAE · Google Antigravity · GitHub CLI |
| Local models | Ollama · LM Studio · Open WebUI · Cherry Studio · Chatbox |
| Research and ML | Hugging Face · Weights & Biases · DVC · Gradio · Streamlit · Ultralytics · conda / Anaconda · Zotero · Mendeley · Elicit · Google Scholar PDF Reader · Intern Duanyan |
| Extensions and collaboration | Monica · Sider · Immersive Translate · Notion · Feishu (Lark) · Tencent Meeting · Zoom |

Some tools have local checks; others keep their privacy switches in your account, so they are detected and linked to their terms. See [`rules/tools/`](rules/tools/) for the full rules. Missing a tool you use? [Add it](CONTRIBUTING.md).

## FAQ

**Will it change my settings?**
No. The script is read-only. Opt-out commands are saved to a separate file for you to review and run.

**Why not just turn things off for me?**
Some switches affect normal use (W&B stops syncing, Ollama loses cloud models). Whether to turn them off is your call.

**Can I share the report?**
It contains no secrets or raw config, but it does show which software you have installed. Review it before sharing.

**The result disagrees with the app?**
Trust the app. Apps rename settings between versions; each tool shows when its rules were last verified, and the report warns after 180 days. Please open an issue too.

## Limitations

- Windows only for now; on other systems use `--project-only` to scan project code.
- Account-level switches cannot be read, only linked to.
- Terms risk is a manual rating of a terms snapshot (default state), not legal advice; the original terms prevail. Terms-tier names and notes were translated from a Chinese-language study.
- It checks whether settings are off; it does not monitor actual network traffic.

## Companion study

The "terms risk" ratings come from the [terms study](research/) in this repository: a clause-by-clause reading of the terms and privacy policies of about 122 AI products (166 rows by plan), plus the reviewer AI policies of 21 conferences, journals and funders, each row linked to the official text. The full report is in Chinese with an English summary; the data is available as CSV and JSON.

## Contributing

New tools and corrections to outdated settings are welcome. Rules are one JSON file per tool; see [CONTRIBUTING.md](CONTRIBUTING.md) for the format and verification standard. Run the tests after changes:

```powershell
python -m unittest discover -s tests -v
```

## License

Code under the [MIT License](LICENSE); the report and data in [`research/`](research/) under [CC BY 4.0](research/LICENSE). Product names and trademarks belong to their owners; this project is not affiliated with them.
