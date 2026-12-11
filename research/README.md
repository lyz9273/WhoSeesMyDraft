# AI 工具服务条款调研：未发表研究会不会泄露

[中文](#中文) · [English summary](#english-summary)

这是 WhoSeesMyDraft 的配套调研：逐条阅读了约 129 个 AI 产品（按版本和层级拆成 179 行）的服务条款、隐私政策和官方文档，以及 21 个会议、期刊和基金的审稿 AI 政策，判断把未发表的手稿、数据和代码交给它们会有多大风险。WhoSeesMyDraft 报告里的"条款风险"就来自这里。

**核实日期：2026-12-09。** 条款变动很快，使用前请以官方原文为准。本调研不构成法律意见。

---

## 中文

### 内容

| 文件 | 说明 |
|---|---|
| [`report.md`](report.md) | 完整报告：摘要、方法与评级标准、八类泄露路径、分类结论、审稿政策、使用建议、逐条附录 |
| [`data/terms.csv`](data/terms.csv) / [`.json`](data/terms.json) | 179 行工具条款数据 |
| [`data/venue_policies.csv`](data/venue_policies.csv) / [`.json`](data/venue_policies.json) | 21 行会议、出版方、基金的审稿 AI 政策 |
| [`data/corrections.json`](data/corrections.json) | 人工修正记录：哪些行被改过评级或措辞、为什么 |

CSV 用 UTF-8（带 BOM）保存，可以直接用 Excel 打开。

### 五条核心结论

1. **风险取决于用哪一档，不取决于用哪一家。** 同一厂商的消费版和企业版 / API 往往结论相反；付费不等于企业版保护，ChatGPT Plus/Pro、Claude Pro/Max 仍适用消费条款。
2. **国内个人端助手几乎全部默认训练**，默认风险全部为高；国内 API 侧分化明显，部分平台没有不训练承诺。
3. **2026 年多家条款改得更宽**（GitHub、GitHub Copilot 个人版、Windsurf、元宝等），去年的"安全"结论今年可能失效。
4. **关掉训练开关不等于不泄露**：反馈和点赞点踩、分享链接、下游模型转交、过宽的内容许可、人工审核等至少 8 条路径仍然存在。
5. **审稿看场所政策，不看工具条款**：核实的 20 个场所里，没有一家允许把他人送审稿上传到消费版云端 AI。

### 评级方法

- 只认官方来源：服务条款、隐私政策、DPA、官方帮助中心和文档。
- 按"工具 × 版本 / 层级"拆行，**按默认状态评级**：默认用内容训练（即使能关）、授予过宽的内容许可、内容默认公开，都评**高**；另列一栏"按最安全配置后的风险"。
- 核实状态分四级：已核实（读到官方原文）、部分核实、次级来源、未核实。
- 完整标准见报告第二节。

### 数据字段（terms）

| 字段 | 含义 |
|---|---|
| `service` / `tier` | 服务名 / 版本或层级 |
| `category` / `region` | 类别 / 厂商国别（中国 / 国际） |
| `jurisdiction` | 适用法域：中国大陆 / 境外 / 未确认（按签约站点和数据所在地判断；中国厂商的国际站算境外） |
| `training_default` | 默认是否用内容训练 |
| `opt_out` | 怎么退出 |
| `retention` / `human_review` / `sharing` / `data_location` | 保留期 / 人工审核 / 与第三方共享 / 数据存放地 |
| `content_license` | 用户内容授予平台的许可范围 |
| `other_exposure_paths` | 训练之外的其他泄露路径 |
| `risk_default` / `risk_safe_config` | 默认状态的风险 / 按最安全配置后的风险（高 / 中 / 低 / 未定） |
| `safe_config` | 最安全配置的做法 |
| `rationale` | 评级理由 |
| `verification` / `verification_note` | 核实状态（四个标准值）/ 核实细节 |
| `effective_date` / `sources` | 条款日期 / 官方来源链接 |

`venue_policies` 的字段：`institution`（机构）、`applies_to`（适用对象）、`upload_to_ai_allowed`（能否把稿件上传 AI）、`exceptions`（允许的例外）、`author_disclosure`（作者披露要求）、`risk`（违规风险），其余同上。

### 反馈与引用

发现条款已更新或判断有误，请[提 issue](https://github.com/lyz9273/WhoSeesMyDraft/issues)，附上官方原文链接。

本目录（报告和数据）以 [CC BY 4.0](LICENSE) 发布，转载或使用请注明出处，例如：

> WhoSeesMyDraft contributors. *AI 工具与科研服务的服务条款：研究内容泄露风险调研*，2026-12-09. https://github.com/lyz9273/WhoSeesMyDraft/tree/main/research

---

## English summary

The full report is in Chinese; this section summarises it, and the data files use English column names.

### What it is

A clause-by-clause reading of the terms of service, privacy policies and official documentation of about 129 AI products (179 rows, split by plan or tier), plus the reviewer AI policies of 21 conferences, publishers and funders. The question: how risky is it to give these services unpublished manuscripts, data or code? WhoSeesMyDraft's "terms risk" ratings come from this study. **Verified as of 2026-12-09; not legal advice. The official terms prevail.**

### Five key findings

1. **The plan matters more than the vendor.** Consumer and enterprise/API tiers of the same vendor often reach opposite conclusions. Paying is not enterprise protection: ChatGPT Plus/Pro and Claude Pro/Max still fall under consumer terms.
2. **Nearly all consumer chat assistants from Chinese vendors train on user content by default**, and all are rated high by default. Their APIs differ widely; some offer no commitment not to train.
3. **Several terms became broader in 2026** (GitHub, GitHub Copilot for individuals, Windsurf, Tencent Yuanbao and others). Last year's "safe" conclusion may no longer hold.
4. **Turning off training is not enough.** At least eight other paths remain: feedback and thumbs up/down, share links, default-public content, hand-off to downstream model providers, overly broad content licences, human review, searches that reveal research directions, and one-way public platforms such as arXiv and OpenReview.
5. **For peer review, the venue's policy decides, not the tool's terms.** None of the 20 venues checked allows uploading someone else's submission to a consumer cloud AI.

### Method

- Official sources only: terms of service, privacy policies, DPAs, official help centres and docs.
- One row per tool × plan, **rated by default state**: training on content by default (even if you can opt out), an overly broad content licence, or default-public content means **high**. A second rating covers the safest available configuration.
- Verification levels: verified (official text read), partly verified, secondary source, unverified.

### Data

`data/terms.csv` (179 rows) and `data/venue_policies.csv` (21 rows), also as JSON. Column meanings are in the table in the Chinese section above; cell values are in Chinese. Risk values are 高 / 中 / 低 / 未定 (high / medium / low / undetermined); verification values are 已核实 / 部分核实 / 次级来源 / 未核实 (verified / partly verified / secondary source / unverified). `data/corrections.json` records manual corrections and the reasons for them.

### Feedback, licence, citation

Spotted outdated terms or a wrong call? [Open an issue](https://github.com/lyz9273/WhoSeesMyDraft/issues) with a link to the official text. The report and data in this folder are licensed under [CC BY 4.0](LICENSE); please credit "WhoSeesMyDraft contributors" with a link to this folder.
