<div align="center">

# WhoSeesMyDraft

**谁能看到你的未发表研究？**

一键检查电脑上的 AI 工具会不会把论文草稿、代码和实验数据带出本机

[![tests](https://github.com/lyz9273/WhoSeesMyDraft/actions/workflows/tests.yml/badge.svg)](https://github.com/lyz9273/WhoSeesMyDraft/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)
![Windows](https://img.shields.io/badge/platform-Windows-0078D4)
![零依赖](https://img.shields.io/badge/依赖-无-2f7d4f)
[![MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

中文 · [English](README.en.md) · [📄 条款调研报告](research/report.md)

</div>

---

科研里用的 AI 工具越来越多，但很多默认设置会把东西悄悄发出去，而且散落在各个软件的设置里，很难一一排查。比如：

- **Weights & Biases** 默认把实验数据同步到云端；
- **Ultralytics（YOLO）** 的使用统计里带着数据集名和模型文件名，未发表项目的命名会跟着发出去；
- **conda** 新版自带的插件会上报当前环境的全部已装包和搜索词；
- **LM Studio** 打开"局域网服务"后，同一网络里的任何人都能调用你的本地模型；
- 很多对话助手的"用你的数据训练模型"开关默认是开的，而且只在账号设置里。

WhoSeesMyDraft 在本地读一遍这些设置，告诉你哪些还开着、怎么关。

> 📄 **另附一份条款调研报告**：逐条读了约 129 个 AI 产品的服务条款和 21 个会议、期刊、基金的审稿 AI 政策，回答"哪些工具、哪一档可以放未发表内容"。[直接阅读 →](research/report.md)

<p align="center"><img src="docs/images/report-zh.png" width="720" alt="报告截图：按严重程度列出要改的设置，并给出可复制的关闭命令"></p>
<p align="center"><sub>演示报告（用假数据生成）</sub></p>

## 特点

- 🔒 **只读、不联网**：只读本地配置文件、注册表和环境变量，不改任何设置，不发任何网络请求。
- 🙈 **报告只含结论**：只显示"已关闭 / 未关闭 / 未设置"，不输出配置原文、环境变量值、API key 或 token。
- 📎 **每条规则都有出处**：只收录在官方文档或官方源码里核实过的设置项，报告附原文链接和核实日期。
- ⚡ **改起来省事**：能用环境变量关的，直接给一段可复制的 PowerShell 命令，附撤销方法。
- 📦 **单文件、零依赖**：一个 Python 脚本，只用标准库，下载就能跑。

## 📄 条款调研报告

工具能查本机设置，但"这个服务会不会拿我的数据训练"写在服务条款里。为此我们做了一份调研，和工具放在同一个仓库：

- **范围**：约 129 个 AI 产品（对话助手、API、编程、文献、写作、语音会议、科研平台等，按版本和层级拆成 179 行），以及 21 个会议、出版方和基金的审稿 AI 政策
- **方法**：只认官方条款、隐私政策、DPA 和帮助文档；**按默认状态评级**，另列"按最安全配置后"的风险；每行附官方原文链接和核实状态
- **核实日期**：2026-12-09

几条主要结论：

1. **风险取决于用哪一档，不取决于用哪一家**：同一厂商的消费版和企业版 / API 常常结论相反；ChatGPT Plus/Pro、Claude Pro/Max 付费了也仍适用消费条款。
2. **国内个人端对话助手几乎全部默认用内容训练**，退出大多要发邮件或找客服。
3. **2026 年多家条款改得更宽**，去年核实的"安全"结论今年可能失效。
4. **关掉训练开关不等于不泄露**：反馈和点赞点踩、分享链接、下游模型转交、过宽的内容许可等至少 8 条路径仍然存在。
5. **审稿看场所政策**：核实的 20 个场所里，没有一家允许把他人送审稿上传到消费版云端 AI。

| | |
|---|---|
| 📖 [完整报告](research/report.md) | 方法、评级标准、八类泄露路径、分类结论、审稿政策、使用建议、逐条附录（中文） |
| 🌐 [调研说明与英文摘要](research/README.md) | 数据字段说明、引用格式、English summary |
| 📊 [工具条款数据](research/data/terms.csv) · [审稿政策数据](research/data/venue_policies.csv) | CSV（可直接用 Excel 打开），另有 JSON |

报告和数据以 [CC BY 4.0](research/LICENSE) 发布，欢迎引用；发现条款更新或判断有误，请[提 issue](https://github.com/lyz9273/WhoSeesMyDraft/issues)。

## 快速开始

需要 Windows 和 Python 3.11 或更高版本。

```powershell
git clone https://github.com/lyz9273/WhoSeesMyDraft.git
cd WhoSeesMyDraft
python whoseesmydraft.py
```

报告生成在 `reports/` 下，用浏览器打开。顺便检查一个项目：

```powershell
python whoseesmydraft.py --project D:\research\my-paper
```

| 选项 | 作用 |
|---|---|
| `--project 路径` | 另外扫描项目目录：调用了哪些 AI 接口、项目级配置、疑似明文密钥（只报文件名）。可多次指定 |
| `--project-only` | 只扫描项目目录，不检查本机工具；macOS / Linux 上也能用 |
| `--lang zh\|en` | 报告语言，默认跟随系统 |
| `--all` | 列出规则库里的全部工具，包括本机没装的 |
| `--out 目录` | 报告输出目录 |

## 报告里有什么

| 部分 | 内容 |
|---|---|
| **本机要改的设置** | 按严重程度排序：🔴 会上传内容 · 🔴 对局域网开放 · 🟡 使用统计 · 🔵 主动操作才上传 |
| **一键关闭命令** | 能用环境变量关的项合成一段 PowerShell，也存成 `fix-*.ps1`。脚本不会自己运行；会改变正常功能的（如停止 W&B 云同步）默认注释掉 |
| **账号里的训练开关** | 只存在服务端的开关读不到，列出入口和默认值，可以逐项打勾（只存在你的浏览器里） |
| **项目代码** | 用 `--project` 时：调用了哪些 AI 服务、项目级配置、疑似明文密钥 |
| **条款风险** | 每个工具对应服务条款的风险评级（默认 → 按安全配置后），附条款原文链接；评级依据见[调研报告](research/report.md) |

## 覆盖的工具（48 个）

| 类别 | 工具 |
|---|---|
| 对话与写作 | ChatGPT · Claude · Google Gemini · Microsoft Copilot · DeepSeek · Kimi · 豆包 · 腾讯元宝 · 夸克 · Grammarly · QuillBot · DeepL |
| 编程 | Claude Code · OpenAI Codex · GitHub Copilot · VS Code · Cursor · Windsurf · Gemini CLI · Qwen Code · Qoder · TRAE · Google Antigravity · GitHub CLI |
| 本地模型 | Ollama · LM Studio · Open WebUI · Cherry Studio · Chatbox |
| 科研与机器学习 | Hugging Face · Weights & Biases · DVC · Gradio · Streamlit · Ultralytics · conda / Anaconda · Zotero · Mendeley · Elicit · Google Scholar PDF Reader · 书生·端砚 |
| 浏览器扩展与协作 | Monica · Sider · 沉浸式翻译 · Notion · 飞书 · 腾讯会议 · Zoom |

有的工具有本机检查项，有的隐私开关只在账号里，就只做识别和条款提示。完整规则见 [`rules/tools/`](rules/tools/)，缺了你常用的工具，欢迎[补充](CONTRIBUTING.md)。

## 常见问题

**会改我的设置吗？**
不会。脚本全程只读。关闭命令单独存成文件，由你看过后自己运行。

**为什么不直接帮我关掉？**
有些开关一关就会影响正常使用（比如 W&B 停止同步、Ollama 用不了云模型），是否关闭应该由你决定。

**报告可以分享吗？**
报告里没有密钥和配置原文，但记录了你装了哪些软件，分享前请自己看一遍。

**结果和软件里显示的不一样？**
以软件为准。软件改版会改设置名，每个工具都标了规则核实日期，超过 180 天报告会提醒可能过时。也欢迎开 issue 告诉我们。

## 局限

- 目前只支持 Windows；其他系统可以用 `--project-only` 扫描项目代码。
- 账号级开关读不到，只能列出入口。
- 条款风险是对条款快照的人工评级，按默认状态评，不构成法律意见；以条款原文为准。
- 检查的是设置有没有关，不监测实际网络流量。

## 参与贡献

欢迎补充工具、更正过时的设置项。规则是每个工具一个 JSON 文件，格式和核实要求见 [CONTRIBUTING.md](CONTRIBUTING.md)。改动后运行测试：

```powershell
python -m unittest discover -s tests -v
```

## 许可

代码以 [MIT](LICENSE) 发布；[`research/`](research/) 里的报告和数据以 [CC BY 4.0](research/LICENSE) 发布。文中提到的产品名称和商标归各自所有者，本项目与它们没有关联。
