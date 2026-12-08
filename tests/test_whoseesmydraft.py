"""WhoSeesMyDraft 的自动化测试（只用标准库）。

运行:  python -m unittest discover -s tests -v

所有用例都在临时目录里造假的用户目录和配置文件，并临时屏蔽真实的环境变量和注册表，
不会读到、也不会改动本机的真实设置。
"""
from __future__ import annotations

import contextlib
import datetime as dt
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import whoseesmydraft as w  # noqa: E402

FAKE_SECRET = "sk-ant-api03-FAKEFAKEFAKEFAKEFAKEFAKEFAKE1234567890"


def rule_env_names() -> set[str]:
    """规则里出现过的所有环境变量名（测试时统统从环境里拿掉，避免读到本机真实值）。"""
    names = {"YOLO_CONFIG_DIR", "CONDARC", "CONDA_ROOT", "CLAUDE_CONFIG_DIR"}
    for p in (ROOT / "rules" / "tools").glob("*.json"):
        t = json.loads(p.read_text(encoding="utf-8"))
        for c in t.get("checks", []) + t.get("project_checks", []):
            for m in [c] + c.get("any_of", []):
                fmt = m.get("format", c["format"])
                if fmt == "env" and m.get("key"):
                    names.add(m["key"])
                names.update(m.get("alt_keys", []) if fmt == "env" else [])
                names.update(m.get("env", []))
    return names


class Sandbox:
    """临时用户目录 + 干净的环境变量 + 关掉注册表读取。"""

    def __init__(self, extra_env: dict | None = None):
        self.extra_env = extra_env or {}

    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="wsmd-test-"))
        self.home = self.dir / "home"
        self.lad = self.dir / "localappdata"
        self.appdata = self.home / "AppData" / "Roaming"
        for d in (self.home, self.lad, self.appdata):
            d.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k not in rule_env_names()}
        env.update(USERPROFILE=str(self.home), HOME=str(self.home), LOCALAPPDATA=str(self.lad), APPDATA=str(self.appdata))
        env.update(self.extra_env)
        self._stack = contextlib.ExitStack()
        self._stack.enter_context(mock.patch.dict(os.environ, env, clear=True))
        self._stack.enter_context(mock.patch.object(w, "winreg", None))
        w._cache.clear()
        return self

    def write(self, rel: str, text: str) -> Path:
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def __exit__(self, *exc):
        self._stack.close()
        w._cache.clear()
        shutil.rmtree(self.dir, ignore_errors=True)


@contextlib.contextmanager
def quiet():
    with open(os.devnull, "w", encoding="utf-8") as null, contextlib.redirect_stdout(null), contextlib.redirect_stderr(null):
        yield


def rules_by_id() -> dict:
    w.LANG = "zh"
    return {t["id"]: t for t in w.load_rules()["tools"]}


def check(tool: str, cid: str, group: str = "checks") -> dict:
    return next(c for c in rules_by_id()[tool][group] if c["id"] == cid)


# --------------------------------------------------------------------- rules

class RuleFiles(unittest.TestCase):
    def test_all_rule_files_load_and_validate(self):
        tools = rules_by_id()
        self.assertGreaterEqual(len(tools), 48)
        files = {p.stem for p in (ROOT / "rules" / "tools").glob("*.json")}
        self.assertEqual(files, set(tools))

    def test_every_check_has_english_text(self):
        for t in rules_by_id().values():
            en = t.get("en", {})
            self.assertTrue(en.get("name"), t["id"])
            for c in t.get("checks", []) + t.get("project_checks", []):
                self.assertTrue(en.get("checks", {}).get(c["id"], {}).get("what"), f'{t["id"]}.{c["id"]}')

    def test_terms_references_resolve_and_are_translated(self):
        tos = w.load_tos()
        refs = {r for t in rules_by_id().values() for r in t["tos"]}
        refs |= {r for ep in w.load_rules()["endpoints"] for r in ep["tos"]}
        for ref in refs:
            rows = w.tos_lookup(tos, [ref])
            self.assertTrue(rows, f"条款引用找不到对应行: {ref}")
            for r in rows:
                self.assertIn(f'{r["service"]}|{r["tier"]}', tos["en"], f"缺英文译文: {ref}")

    def test_terms_snapshot_matches_published_study(self):
        """data/tos_rows.json（工具用）和 research/data/terms.json（公开的调研数据）必须一致。"""
        study = json.loads((ROOT / "research" / "data" / "terms.json").read_text(encoding="utf-8"))
        by_key = {f'{r["service"]}|{r["tier"]}': r for r in study["rows"]}
        std = {"已核实", "部分核实", "次级来源", "未核实"}
        self.assertTrue(all(r["verification"] in std for r in study["rows"]))
        tos = w.load_tos()
        self.assertEqual(tos["as_of"], study["as_of"])
        for r in tos["rows"]:
            key = f'{r["service"]}|{r["tier"]}'
            self.assertIn(key, by_key, key)
            self.assertEqual((r["risk_default"], r["risk_safe"]), (by_key[key]["risk_default"], by_key[key]["risk_safe_config"]), key)

    def test_validator_reports_planted_errors(self):
        tmp = Path(tempfile.mkdtemp(prefix="wsmd-rules-"))
        try:
            shutil.copytree(ROOT / "rules", tmp / "rules")
            d = tmp / "rules" / "tools"

            def edit(name, fn):
                p = d / name
                o = json.loads(p.read_text(encoding="utf-8"))
                fn(o)
                p.write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")

            edit("chatbox.json", lambda o: o["checks"][0].update(severity="high"))
            edit("qoder.json", lambda o: o["checks"][0].pop("safe"))
            edit("wandb.json", lambda o: o["checks"][0].update(sourc="x"))
            edit("lmstudio.json", lambda o: o["checks"][0]["safe"].update(regex="(unclosed"))
            edit("zotero.json", lambda o: o.update(id="zotero2"))
            edit("deepl.json", lambda o: o["en"].setdefault("checks", {}).update(nope={"what": "x"}))
            edit("gradio.json", lambda o: o.update(last_verified="12/09/2026"))
            edit("cursor.json", lambda o: o["checks"][0].update(safe={}) if o.get("checks") else o.update(detect=[]))
            (d / "kimi.json").write_text('{"id": "kimi",,}', encoding="utf-8")
            with mock.patch.object(w, "HERE", tmp):
                with self.assertRaises(w.RuleError) as cm:
                    w.load_rules()
            msg = str(cm.exception)
            for needle in ("chatbox.json", "qoder.json", "未知字段 sourc", "正则无法编译", "与文件名不一致",
                           "en.checks.nope", "kimi.json: JSON 语法错误", "gradio.json", "cursor.json"):
                self.assertIn(needle, msg)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------- primitives

class Primitives(unittest.TestCase):
    def test_simple_yaml(self):
        y = w.parse_simple_yaml("channels:\n  - defaults\nplugins:\n  anaconda_telemetry: false #!final\n"
                                "anaconda_anon_usage: 'off'\nnested:\n  a:\n    b: 1\n")
        self.assertEqual(y["plugins"]["anaconda_telemetry"], "false")
        self.assertEqual(y["anaconda_anon_usage"], "off")
        self.assertEqual(y["nested"]["a"]["b"], "1")
        self.assertNotIn("-", json.dumps(y))

    def test_ini_sections(self):
        with Sandbox() as sb:
            p = sb.write("c.ini", "[core]\n    analytics = false\n[remote \"s3\"]\n    url = s3://x\n")
            data = w.load_config(p, "ini")
            self.assertEqual(data["core.analytics"], "false")
            self.assertEqual(data["analytics"], "false")

    def test_match_safe(self):
        m = w._match_safe
        self.assertTrue(m(False, {"exact": False}))
        self.assertFalse(m("false", {"exact": False}))
        self.assertTrue(m("off", {"equals": False}))
        self.assertTrue(m("FALSE", {"equals": False}))
        self.assertFalse(m("1", {"equals": False}))
        gradio = {"regex": "(?-i:^(?!True$))"}
        self.assertFalse(m("True", gradio))
        self.assertTrue(m("true", gradio))
        self.assertTrue(m("False", gradio))
        self.assertTrue(m("", gradio))

    def test_redact_never_echoes_secrets(self):
        self.assertEqual(w.redact(True), "true")
        self.assertNotIn("FAKE", str(w.redact(FAKE_SECRET)))
        self.assertNotIn("Users", str(w.redact("C:/Users/someone/secret/path")))

    def test_rule_age(self):
        today = dt.date(2027, 1, 1)
        self.assertEqual(w.rule_age_days("2026-12-09", 180, today), 0)
        self.assertGreater(w.rule_age_days("2026-01-01", 180, today), 180)
        self.assertGreater(w.rule_age_days("not-a-date", 180, today), 180)


# ------------------------------------------------------------- tool checks

class ToolChecks(unittest.TestCase):
    def status(self, tool, cid, group="checks"):
        return w.run_check(check(tool, cid, group))

    def test_ultralytics_string_false_is_not_off(self):
        with Sandbox() as sb:
            sb.write("home/AppData/Roaming/Ultralytics/settings.json", json.dumps({"sync": "false", "api_key": FAKE_SECRET}))
            r = self.status("ultralytics", "ultralytics_sync")
            self.assertEqual(r["status"], "FAIL")
            self.assertIn("false", r["observed"])
            self.assertNotIn("FAKE", json.dumps(r))
        with Sandbox() as sb:
            sb.write("home/AppData/Roaming/Ultralytics/settings.json", json.dumps({"sync": False}))
            self.assertEqual(self.status("ultralytics", "ultralytics_sync")["status"], "PASS")
        with Sandbox():
            self.assertEqual(self.status("ultralytics", "ultralytics_sync")["status"], "NA")

    def test_conda_plugins_only_checked_when_installed(self):
        with Sandbox() as sb:
            sb.write("home/.condarc", "plugins:\n  anaconda_telemetry: false #!final\nanaconda_anon_usage: on\n")
            sb.write("home/miniconda3/conda-meta/conda-anaconda-telemetry-0.4.0-py_0.json", "{}")
            self.assertEqual(self.status("conda", "conda_anaconda_telemetry")["status"], "PASS")
            self.assertEqual(self.status("conda", "conda_anon_usage")["status"], "NA")
            sb.write("home/miniconda3/conda-meta/anaconda-anon-usage-0.8.1-py_0.json", "{}")
            self.assertEqual(self.status("conda", "conda_anon_usage")["status"], "FAIL")
        with Sandbox({"CONDA_PLUGINS_ANACONDA_TELEMETRY": "false"}) as sb:
            sb.write("home/miniconda3/conda-meta/conda-anaconda-telemetry-0.4.0-py_0.json", "{}")
            self.assertEqual(self.status("conda", "conda_anaconda_telemetry")["status"], "PASS")

    def test_dvc(self):
        with Sandbox() as sb:
            self.assertEqual(self.status("dvc", "dvc_analytics")["status"], "DEFAULT_FAIL")
            sb.write("localappdata/iterative/dvc/config", "[core]\n    analytics = false\n")
            self.assertEqual(self.status("dvc", "dvc_analytics")["status"], "PASS")
        with Sandbox({"DVC_NO_ANALYTICS": "0"}):  # 任何非空值都会关闭
            self.assertEqual(self.status("dvc", "dvc_analytics")["status"], "PASS")

    def test_gradio_exact_true(self):
        for value, expect in (("True", "FAIL"), ("true", "PASS"), ("False", "PASS")):
            with Sandbox({"GRADIO_ANALYTICS_ENABLED": value}):
                self.assertEqual(self.status("gradio", "gradio_analytics")["status"], expect, value)
        with Sandbox():
            self.assertEqual(self.status("gradio", "gradio_analytics")["status"], "DEFAULT_FAIL")

    def test_streamlit(self):
        with Sandbox() as sb:
            sb.write("home/.streamlit/config.toml", "[browser]\ngatherUsageStats = false\n")
            self.assertEqual(self.status("streamlit", "streamlit_usage_stats")["status"], "PASS")
        with Sandbox({"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"}):
            self.assertEqual(self.status("streamlit", "streamlit_usage_stats")["status"], "PASS")

    def test_lmstudio_network_exposure(self):
        with Sandbox({"LMS_SERVER_HOST": "0.0.0.0"}):
            r = self.status("lmstudio", "lmstudio_bind_env")
            self.assertEqual(r["status"], "FAIL")
            self.assertEqual(r["severity"], "network")

    def test_claude_code_settings_file(self):
        with Sandbox() as sb:
            self.assertEqual(self.status("claude-code", "claude_telemetry")["status"], "DEFAULT_FAIL")
            sb.write("home/.claude/settings.json", json.dumps({"env": {"DISABLE_TELEMETRY": "1"}}))
            self.assertEqual(self.status("claude-code", "claude_telemetry")["status"], "PASS")


# -------------------------------------------------------------- fix output

class Fixes(unittest.TestCase):
    def test_fix_actions(self):
        fa = w.fix_action
        self.assertEqual(fa(check("gradio", "gradio_analytics"))["value"], "False")
        self.assertEqual(fa(check("lmstudio", "lmstudio_bind_env"))["value"], "127.0.0.1")
        wb = fa(check("wandb", "wandb_sync"))
        self.assertTrue(wb["optin"])
        self.assertEqual((wb["name"], wb["value"]), ("WANDB_MODE", "offline"))
        self.assertEqual(fa(check("claude-code", "claude_telemetry"))["name"], "DISABLE_TELEMETRY")
        vs = fa(check("vscode", "vscode_telemetry"))
        self.assertEqual((vs["kind"], vs["value"]), ("config", '"off"'))
        self.assertIsNone(fa(check("claude-code", "claude_otel")))  # info_only

    def test_ps1_render_and_parse(self):
        fixes = [{"kind": "env", "name": "DISABLE_TELEMETRY", "value": "1", "optin": False, "tool": "Claude Code", "what": "telemetry"},
                 {"kind": "env", "name": "WANDB_MODE", "value": "it's", "optin": True, "tool": "W&B", "what": "sync"}]
        ps = w.render_ps1(fixes, "2026-12-09 00:00")
        self.assertIn("[Environment]::SetEnvironmentVariable('DISABLE_TELEMETRY', '1', 'User')", ps)
        self.assertIn("# [Environment]::SetEnvironmentVariable('WANDB_MODE', 'it''s', 'User')", ps)
        self.assertNotIn("\r", ps)
        exe = shutil.which("powershell") or shutil.which("pwsh")
        if not exe:
            self.skipTest("PowerShell not available")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "fix.ps1"
            f.write_text(ps, encoding="utf-8-sig")
            cmd = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
                   f"'{f}',[ref]$t,[ref]$e);$e.Count")
            out = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True, timeout=60)
            self.assertEqual(out.stdout.strip(), "0", out.stderr)


# ---------------------------------------------------------------- end to end

class EndToEnd(unittest.TestCase):
    def make_project(self, sb: Sandbox) -> Path:
        sb.write("proj/.dvc/config", "[core]\n    analytics = true\n")
        sb.write("proj/.streamlit/config.toml", '[browser]\ngatherUsageStats = "false"\n')
        sb.write("proj/app.py", f'import anthropic\nclient = anthropic.Anthropic(api_key="{FAKE_SECRET}")\n')
        return sb.dir / "proj"

    def test_project_scan_reports_file_not_secret(self):
        with Sandbox() as sb:
            w.LANG = "zh"
            res = w.scan_project(self.make_project(sb), w.load_rules())
            self.assertTrue(res["secrets"], "应该发现疑似密钥")
            self.assertNotIn("FAKE", json.dumps(res, ensure_ascii=False))
            bad = {c["id"] for c in res["config"] if c["status"] in w.FAILED}
            self.assertEqual(bad, {"dvc_analytics_project", "streamlit_usage_stats_project"})
            self.assertTrue(any(h["id"] == "anthropic" for h in res["endpoints"]))

    def test_project_only_mode(self):
        with Sandbox() as sb:
            proj = self.make_project(sb)
            out = sb.dir / "out"
            with quiet():
                code = w.main(["--project-only", "--project", str(proj), "--out", str(out), "--lang", "en"])
            self.assertEqual(code, 0)
            j = json.loads(next(out.glob("report-*.json")).read_text(encoding="utf-8"))
            self.assertEqual(j["tools"], [])
            self.assertTrue(j["project_only"])

    @unittest.skipUnless(platform.system() == "Windows", "full check is Windows-only")
    def test_full_run_both_languages_no_secret_leak(self):
        with Sandbox({"ANTHROPIC_API_KEY": FAKE_SECRET, "GRADIO_ANALYTICS_ENABLED": "True"}) as sb:
            sb.write("home/.claude/settings.json", json.dumps({"env": {"DISABLE_TELEMETRY": "1"}, "apiKeyHelper": FAKE_SECRET}))
            proj = self.make_project(sb)
            for lang in ("zh", "en"):
                out = sb.dir / f"out-{lang}"
                with quiet():
                    code = w.main(["--all", "--project", str(proj), "--out", str(out), "--lang", lang])
                self.assertEqual(code, 0)
                files = list(out.iterdir())
                self.assertTrue(any(f.suffix == ".html" for f in files))
                for f in files:
                    self.assertNotIn("FAKEFAKE", f.read_text(encoding="utf-8-sig"), f.name)
                j = json.loads(next(out.glob("report-*.json")).read_text(encoding="utf-8"))
                self.assertGreaterEqual(len(j["tools"]), 48)
                gradio = next(t for t in j["tools"] if t["id"] == "gradio")
                self.assertEqual(gradio["checks"][0]["status"], "FAIL")
                self.assertTrue(any(f["name"] == "GRADIO_ANALYTICS_ENABLED" for f in j["env_fixes"]))
                self.assertTrue(list(out.glob("fix-*.ps1")))


if __name__ == "__main__":
    unittest.main()
