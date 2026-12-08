# 参与贡献 / Contributing

中文在前，English below.

## 核实标准

规则会让用户据此修改设置，所以每一条都必须有依据：

- **只收官方来源**：官方文档、官方仓库的源码或 schema。博客、论坛、AI 生成的回答都不算。
- **写清楚精确的键名、文件位置和取值**，包括值的类型（布尔值 `false` 和字符串 `"false"` 可能被区别对待）。
- **注意版本**：设置名会改，新旧写法都要考虑，必要时用 `any_of` 同时检查。
- **核实状态如实填写**：`已核实` / `部分核实` / `次级来源` / `未核实`。找不到就不要写进检查项，可以只写进 `note`。
- 核实笔记（来源链接、版本、关键代码行）放在 `rules/verified_*.json`。

## 加一个工具

在 `rules/tools/` 下新建 `<id>.json`，文件名必须和 `id` 一致。字段定义见 [`rules/schema/tool.schema.json`](rules/schema/tool.schema.json)，编辑器一般能按 `$schema` 自动提示。最小示例：

```json
{
  "$schema": "../schema/tool.schema.json",
  "id": "example",
  "name": "Example 工具",
  "last_verified": "2026-12-09",
  "detect": [{"type": "command", "name": "example"}],
  "tos": [],
  "checks": [{
    "id": "example_telemetry",
    "what": "使用统计",
    "severity": "usage",
    "format": "env",
    "key": "EXAMPLE_NO_TELEMETRY",
    "safe": {"regex": ".+"},
    "default": "开启",
    "fix": "设置环境变量 EXAMPLE_NO_TELEMETRY=1",
    "source": "https://example.com/docs/telemetry",
    "verification": "已核实"
  }],
  "en": {
    "name": "Example tool",
    "checks": {"example_telemetry": {"what": "Usage statistics", "default": "on", "fix": "Set EXAMPLE_NO_TELEMETRY=1"}}
  }
}
```

要点：

- `severity`：`content`（会上传内容）、`network`（对局域网开放）、`usage`（使用统计）、`on_demand`（主动操作才上传）。
- `format`：`json`、`jsonc`、`toml`、`yaml`（简单映射）、`ini`、`prefs.js`、`env`、`sqlite`（只读，单条查询）、`file-exists`。
- `safe`：判定"已关闭"的条件，可用 `equals`、`exact`（类型也要一致）、`in`、`not_in`、`truthy`、`regex`。
- 一键关闭命令会自动从 `safe` 推断要写入的值；推断不出时写 `fix_value`。会改变正常功能的项加 `fix_optin: true`，生成的命令会默认注释掉。
- 只在某个组件装了才有意义的检查，用 `requires` 列出它的特征文件。
- 隐私开关只在账号里的，写进 `account`，附设置页链接。
- 每次重新核实后更新 `last_verified`。超过 180 天没更新，报告会提示用户结论可能过时。
- 英文文案写在 `en` 里，测试会检查每个检查项都有英文。

## 提交前

```powershell
python -m unittest discover -s tests -v
```

规则文件写错时，脚本启动就会停下并指出是哪个文件的哪一项。

---

## Verification standard

Users change settings based on these rules, so every rule needs evidence:

- **Official sources only**: official docs, or source code / schemas in the official repository. Blogs, forums and AI-generated answers do not count.
- **Exact key names, file locations and values**, including value types (a boolean `false` and the string `"false"` may be treated differently).
- **Mind versions**: settings get renamed; cover old and new spellings, using `any_of` where needed.
- **Report verification honestly**: `已核实` (verified) / `部分核实` (partly verified) / `次级来源` (secondary source) / `未核实` (unverified). If you cannot verify a setting, do not add a check; mention it in `note` instead.
- Keep verification notes (source links, versions, key code lines) in `rules/verified_*.json`.

## Adding a tool

Create `rules/tools/<id>.json`; the file name must match `id`. Field definitions are in [`rules/schema/tool.schema.json`](rules/schema/tool.schema.json). See the example above. In brief:

- `severity`: `content`, `network`, `usage` or `on_demand`.
- `format`: `json`, `jsonc`, `toml`, `yaml` (simple mappings), `ini`, `prefs.js`, `env`, `sqlite` (read-only, single query), `file-exists`.
- `safe`: the condition meaning "off/safe": `equals`, `exact` (type must match too), `in`, `not_in`, `truthy`, `regex`.
- The fix snippet infers the value to write from `safe`; set `fix_value` when it cannot. Add `fix_optin: true` when the change alters normal behaviour, so the generated command is commented out.
- Use `requires` for checks that only matter when a component is installed.
- Switches that exist only in the user's account go in `account`, with a link to the settings page.
- Update `last_verified` whenever you re-verify. After 180 days the report warns that results may be outdated.
- Put English text in `en`; the tests check that every check has it.

Run the tests before submitting (command above). Broken rule files stop the script at startup with the file and field named.
