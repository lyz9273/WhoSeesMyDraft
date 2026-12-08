#!/usr/bin/env python3
"""WhoSeesMyDraft：检查 AI 工具会不会把你的未发表研究带出本机（本地只读、不联网）。

用法:
    python whoseesmydraft.py                 # 检查本机已安装的 AI 工具
    python whoseesmydraft.py --project PATH  # 另外扫描某个项目目录里的 API 调用
    python whoseesmydraft.py --out DIR       # 报告输出目录（默认 ./reports）

隐私承诺:
    * 只读本地文件、注册表和环境变量；不联网、不读浏览器 Cookie 或密码库。
    * 报告里只出现脱敏后的结论：布尔值、短枚举值、"已设置/未设置"。
      不输出原始配置内容、环境变量值、API key 或 token。
    * 不修改任何设置。能用环境变量关闭的项会另存一份 fix-*.ps1，由用户看过后自行运行。

规则:
    rules/tools/<id>.json 每个工具一个文件（识别、检查项、账号开关、英文文案），
    rules/common.json 放项目端点等公共部分；加载时按 rules/schema/*.schema.json 校验，有错就停下并指出位置。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob as _glob
import html
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

try:  # Windows only
    import winreg  # type: ignore
except ImportError:  # pragma: no cover
    winreg = None

try:
    import tomllib  # py3.11+
except ImportError:  # pragma: no cover
    tomllib = None

HERE = Path(__file__).resolve().parent
VERSION = "0.4.0"
SAFE_ENUM_MAX = 24
LANG = "zh"  # main() 里按 --lang 设定
VERIF_EN = {"已核实": "verified", "部分核实": "partly verified", "次级来源": "secondary source", "未核实": "unverified"}


def T(zh: str, en: str) -> str:
    """按当前语言取文案。"""
    return en if LANG == "en" else zh  # 只回显不超过这个长度、且不像密钥的短字符串

# ----------------------------------------------------------------- helpers

def expand(p: str) -> Path:
    """展开 %VAR% / ~ 。%VAR% 自己展开，这样在非 Windows 上（--project-only、测试）行为也一致；未设置的变量原样保留。"""
    p = re.sub(r"%([^%/\\]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), p)
    return Path(os.path.expanduser(p))


def looks_secret(s: str) -> bool:
    return bool(re.search(r"(sk-|sk_|ghp_|gho_|hf_|AIza|xox|eyJ|[A-Za-z0-9_\-]{32,})", s))


def redact(v):
    """把取值转成可公开的形式。"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None or isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        if len(v) <= SAFE_ENUM_MAX and not looks_secret(v) and not re.search(r"[\\/:@]", v):
            return v
        return T("<已设置>", "<set>")
    return T("<已设置>", "<set>")


def get_nested(d, dotted: str):
    """先按完整键查（VS Code 的 'telemetry.telemetryLevel' 是扁平键），再按嵌套路径查。"""
    if isinstance(d, dict) and dotted in d:
        return True, d[dotted]
    cur = d
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def strip_jsonc(text: str) -> str:
    """去掉 VS Code settings.json 里的注释和尾逗号。"""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1]); i += 2; continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True; out.append(c)
        elif text.startswith("//", i):
            j = text.find("\n", i); i = n if j < 0 else j; continue
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2); i = n if j < 0 else j + 2; continue
        else:
            out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


_cache: dict = {}

def parse_simple_yaml(text: str) -> dict:
    """只认嵌套映射和标量（够读 .condarc 里的开关）；列表、多行字符串、锚点一律跳过。值保留为字符串。"""
    root: dict = {}
    stack = [(-1, root)]
    for raw in text.splitlines():
        line = re.sub(r"\s+#.*$", "", raw.rstrip())  # 行尾注释（含 conda 的 #!final 标记）
        if not line.strip() or line.lstrip().startswith(("#", "-", "---")):
            continue
        m = re.match(r"^(\s*)([^:\s][^:]*?)\s*:(?:\s+(.*))?$", line)
        if not m:
            continue
        indent, k, v = len(m.group(1)), m.group(2).strip("'\""), (m.group(3) or "").strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if v == "":
            parent[k] = {}
            stack.append((indent, parent[k]))
        else:
            parent[k] = v.strip("'\"")
    return root


def load_config(path: Path, fmt: str):
    key = (str(path), fmt)
    if key in _cache:
        return _cache[key]
    data = None
    try:
        if fmt in ("json", "jsonc"):
            data = json.loads(strip_jsonc(path.read_text(encoding="utf-8-sig", errors="replace")))
        elif fmt == "toml" and tomllib:
            data = tomllib.loads(path.read_text(encoding="utf-8", errors="replace"))
        elif fmt == "prefs.js":
            data = {}
            for m in re.finditer(r'user_pref\("([^"]+)",\s*(.+?)\);', path.read_text(encoding="utf-8", errors="replace")):
                raw = m.group(2).strip()
                try:
                    data[m.group(1)] = json.loads(raw)
                except Exception:
                    data[m.group(1)] = raw.strip('"')
        elif fmt == "ini":  # wandb settings、DVC config 之类的简单 ini；键同时按 "key" 和 "section.key" 存
            data, section = {}, ""
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                s = line.strip()
                if s.startswith("[") and s.endswith("]"):
                    section = s[1:-1].strip().strip("'\"")
                elif "=" in s and not s.startswith(("#", ";")):
                    k, v = s.split("=", 1)
                    data[k.strip()] = v.strip()
                    if section:
                        data[f"{section}.{k.strip()}"] = v.strip()
        elif fmt == "yaml":
            data = parse_simple_yaml(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:  # 解析失败只记类型，不回显内容
        data = {"__error__": type(e).__name__}
    _cache[key] = data
    return data


# --------------------------------------------------------------- inventory

def registry_programs() -> list[str]:
    names: set[str] = set()
    if not winreg:
        return []
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, sub in roots:
        try:
            with winreg.OpenKey(hive, sub) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sk:
                            names.add(str(winreg.QueryValueEx(sk, "DisplayName")[0]))
                    except OSError:
                        pass
        except OSError:
            pass
    return sorted(names)


def appx_packages() -> list[str]:
    if platform.system() != "Windows":
        return []
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "Get-AppxPackage | Select-Object -ExpandProperty Name"],
                           capture_output=True, text=True, timeout=60)
        return [x.strip() for x in r.stdout.splitlines() if x.strip()]
    except Exception:
        return []


EDITOR_EXT_DIRS = {
    "VS Code": "~/.vscode/extensions",
    "Cursor": "~/.cursor/extensions",
    "Windsurf": "~/.windsurf/extensions",
    "Antigravity": "~/.antigravity/extensions",
    "Trae": "~/.trae/extensions",
}

def editor_extensions() -> dict[str, list[str]]:
    out = {}
    for editor, d in EDITOR_EXT_DIRS.items():
        p = expand(d)
        if p.is_dir():
            ids = set()
            for c in p.iterdir():
                m = re.match(r"^([a-z0-9\-]+\.[a-z0-9\-]+)-\d", c.name, re.I)
                if c.is_dir() and m:
                    ids.add(m.group(1).lower())
            out[editor] = sorted(ids)
    return out


BROWSER_DIRS = {
    "Chrome": "%LOCALAPPDATA%/Google/Chrome/User Data",
    "Edge": "%LOCALAPPDATA%/Microsoft/Edge/User Data",
    "Brave": "%LOCALAPPDATA%/BraveSoftware/Brave-Browser/User Data",
}

def _ext_name(manifest_dir: Path) -> str:
    try:
        m = json.loads((manifest_dir / "manifest.json").read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return ""
    name = str(m.get("name", ""))
    mm = re.match(r"__MSG_(.+)__", name)
    if mm:
        loc = m.get("default_locale", "en")
        for cand in (loc, "en", "en_US", "zh_CN"):
            f = manifest_dir / "_locales" / cand / "messages.json"
            if f.exists():
                try:
                    msgs = json.loads(f.read_text(encoding="utf-8-sig", errors="replace"))
                    for k, v in msgs.items():
                        if k.lower() == mm.group(1).lower():
                            return str(v.get("message", name))
                except Exception:
                    pass
    return name


def browser_extensions() -> list[dict]:
    found = []
    for browser, d in BROWSER_DIRS.items():
        root = expand(d)
        if not root.is_dir():
            continue
        for prof in root.iterdir():
            ext_root = prof / "Extensions"
            if not ext_root.is_dir():
                continue
            for ext in ext_root.iterdir():
                vers = sorted([v for v in ext.iterdir() if v.is_dir()], reverse=True) if ext.is_dir() else []
                if vers:
                    found.append({"browser": browser, "profile": prof.name, "id": ext.name,
                                  "name": _ext_name(vers[0])})
    return found


def inventory() -> dict:
    return {
        "programs": registry_programs(),
        "appx": appx_packages(),
        "editor_extensions": editor_extensions(),
        "browser_extensions": browser_extensions(),
    }


# ----------------------------------------------------------------- engine

def detect_tool(rule: dict, inv: dict) -> list[str]:
    """返回命中的证据（描述性短语，不含个人路径细节）。"""
    hits = []
    for d in rule.get("detect", []):
        t = d["type"]
        if t == "registry":
            rx = re.compile(d["pattern"], re.I)
            hits += [T("已安装程序：", "Installed program: ") + n for n in inv["programs"] if rx.search(n)]
        elif t == "appx":
            rx = re.compile(d["pattern"], re.I)
            hits += [T("应用商店包：", "Store package: ") + n for n in inv["appx"] if rx.search(n)]
        elif t == "path":
            if expand(d["path"]).exists():
                hits.append(T("存在目录/文件：", "Path exists: ") + d["path"])
        elif t == "command":
            if shutil.which(d["name"]):
                hits.append(T("命令行可用：", "Command available: ") + d["name"])
        elif t == "editor_ext":
            rx = re.compile(d["pattern"], re.I)
            for ed, ids in inv["editor_extensions"].items():
                hits += [f"{ed} " + T("扩展：", "extension: ") + i for i in ids if rx.search(i)]
        elif t == "browser_ext":
            ids = {x.lower() for x in d.get("ids", [])}
            rx = re.compile(d["name_pattern"], re.I) if d.get("name_pattern") else None
            for e in inv["browser_extensions"]:
                if e["id"].lower() in ids or (rx and rx.search(e["name"] or "")):
                    hits.append(f"{e['browser']} " + T("扩展：", "extension: ") + (e["name"] or e["id"]))
        elif t == "env":
            if os.environ.get(d["name"]):
                hits.append(T("环境变量已设置：", "Env var set: ") + d["name"])
    return sorted(set(hits))


def _match_safe(value, safe: dict) -> bool:
    if "exact" in safe:  # 值和类型都要一致：例如 Ultralytics 会把字符串 "false" 当成无效值重置为 true
        want = safe["exact"]
        return type(value) is type(want) and value == want
    if "equals" in safe:
        want = safe["equals"]
        if isinstance(want, bool) and isinstance(value, str):
            return value.strip().lower() in (("true", "1", "yes", "on") if want else ("false", "0", "no", "off"))
        return str(value).strip().lower() == str(want).strip().lower()
    if "in" in safe:
        return str(value).strip().lower() in [str(x).lower() for x in safe["in"]]
    if "not_in" in safe:
        return str(value).strip().lower() not in [str(x).lower() for x in safe["not_in"]]
    if "truthy" in safe:
        truthy = str(value).strip().lower() not in ("", "0", "false", "no", "off", "none")
        return truthy == bool(safe["truthy"])
    if "regex" in safe:
        return bool(re.search(safe["regex"], str(value), re.I))
    return False


def get_env(name: str):
    """进程环境变量；没有就查注册表里持久化的用户 / 系统环境变量（新设的变量当前进程可能还看不到）。"""
    if name in os.environ:
        return os.environ[name]
    if winreg:
        for root, sub in ((winreg.HKEY_CURRENT_USER, r"Environment"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
            try:
                with winreg.OpenKey(root, sub) as k:
                    return str(winreg.QueryValueEx(k, name)[0])
            except OSError:
                continue
    return None


def _paths(loc: str) -> list[Path]:
    p = str(expand(loc))
    return [Path(x) for x in sorted(_glob.glob(p))] if any(c in p for c in "*?") else [Path(p)]


def _lookup(chk: dict):
    """返回 (present, value, where, error)。"""
    fmt = chk["format"]
    # 1) 环境变量（env 格式本身，或配置项的环境变量覆盖）
    env_names = [chk["key"]] + chk.get("alt_keys", []) if fmt == "env" else chk.get("env", [])
    for name in env_names:
        v = get_env(name)
        if v is not None:
            return True, v, T("环境变量 ", "env var ") + name, None
    if fmt == "env":
        for alt in chk.get("also_in", []):
            for p in _paths(alt["location"]):
                if p.exists():
                    data = load_config(p, alt["format"])
                    for key in [alt["key"]] + alt.get("alt_keys", []):
                        ok, v = get_nested(data or {}, key)
                        if ok:
                            return True, v, f"{alt['location']} → {key}", None
        return False, None, T("环境变量 ", "env var ") + chk["key"], None
    if fmt == "file-exists":
        hit = next((p for loc in _as_list(chk["location"]) for p in _paths(loc) if p.exists()), None)
        return hit is not None, hit is not None, _as_list(chk["location"])[0], None
    if fmt == "sqlite":  # 只读打开，只执行规则里写好的单值查询
        for loc in _as_list(chk["location"]):
            for p in _paths(loc):
                if not p.exists():
                    continue
                try:
                    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro&immutable=1", uri=True)
                    try:
                        row = con.execute(chk["query"], chk.get("params", [])).fetchone()
                    finally:
                        con.close()
                except Exception as ex:  # 只记类型
                    return False, None, loc, T("无法读取（", "could not read (") + type(ex).__name__ + T("）", ")")
                if row is None:
                    return False, None, loc, None
                v = row[0]
                if isinstance(v, (str, bytes)):
                    try:
                        v = json.loads(v)
                    except Exception:
                        pass
                return True, v, loc, None
        return False, None, None, "missing"
    # 2) 配置文件
    locs, seen = _as_list(chk["location"]), None
    for loc in locs:
        for p in _paths(loc):
            if not p.exists():
                continue
            seen = seen or loc
            data = load_config(p, fmt)
            if isinstance(data, dict) and "__error__" in data:
                return False, None, loc, T("无法解析（", "could not parse (") + data["__error__"] + T("）", ")")
            for key in [chk["key"]] + chk.get("alt_keys", []):
                ok, v = get_nested(data or {}, key)
                if ok:
                    return True, v, f"{loc} → {key}", None
    return False, None, seen, (None if seen else "missing")


def _as_list(x):
    return x if isinstance(x, list) else [x]


def run_check(chk: dict) -> dict:
    """结果: PASS / FAIL / DEFAULT_FAIL / DEFAULT_PASS / INFO / NA。

    any_of: 备选写法列表（每项覆盖部分字段），任一判为安全即 PASS，例如 VS Code 新旧两个遥测开关。
    """
    if chk.get("requires") and not any(p.exists() for loc in chk["requires"] for p in _paths(loc)):
        # 只在相关组件装了时才检查（例如 conda 的遥测插件）
        res = {k: chk.get(k) for k in ("id", "what", "fix", "source", "verification", "key", "note", "severity", "tool")}
        res.update(status="NA", observed=T("未安装相关组件", "component not installed"), where=chk["requires"][0])
        return res
    if chk.get("any_of"):
        subs = [run_check({**{k: v for k, v in chk.items() if k != "any_of"}, **alt}) for alt in chk["any_of"]]
        for s in subs:
            if s["status"] == "PASS":
                return s
        for s in subs:
            if s["status"] == "FAIL":
                return s
        return subs[0]
    res = {k: chk.get(k) for k in ("id", "what", "fix", "unsafe_meaning", "source", "verification", "key", "note", "severity", "tool")}
    present, value, where, err = _lookup(chk)
    if err == "missing":
        if chk.get("skip_if_missing", True):
            res.update(status="NA", observed=T("配置文件不存在", "config file not found"), where=_as_list(chk["location"])[0])
            return res
        where = _as_list(chk["location"])[-1]
    elif err:
        res.update(status="NA", observed=err, where=where)
        return res
    if not present and chk.get("inherit_if_absent"):
        res.update(status="NA", observed=T("未设置（沿用用户级设置）", "not set (user-level setting applies)"), where=where)
        return res
    if chk.get("info_only"):
        filled = present and str(value).strip() not in ("", "None")
        dflt = (T("（默认：", " (default: ") + str(chk["default"]) + T("）", ")")) if chk.get("default") else ""
        if chk["format"] == "file-exists":
            obs = T("存在", "exists") if present else T("不存在", "not found")
        elif chk.get("presence_only"):
            obs = T("已设置", "set") if filled else T("未设置", "not set") + dflt
        else:
            obs = redact(value) if present else T("未设置", "not set") + dflt
        res.update(status="INFO", observed=obs, where=where)
        return res
    if present:
        safe = _match_safe(value, chk["safe"])
        obs = T("已设置", "set") if chk.get("presence_only") else redact(value)
        if not safe and "exact" in chk["safe"] and isinstance(value, str) and not isinstance(chk["safe"]["exact"], str):
            obs = f'"{obs}"' + T("（是字符串，应写成不带引号的布尔值）", " (a string; write it as an unquoted boolean)")
        res.update(status="PASS" if safe else "FAIL", observed=obs, where=where)
    else:
        res.update(status="DEFAULT_PASS" if chk.get("default_safe") else "DEFAULT_FAIL",
                   observed=T("未设置", "not set"), default=chk.get("default", T("未知", "unknown")), where=where)
    return res


class RuleError(Exception):
    pass


def _schema_errors(v, s: dict, root: dict, path: str = "") -> list[str]:
    """精简版 JSON Schema 校验（只实现规则文件用到的关键字），返回错误列表。"""
    if "$ref" in s:
        node = root
        for part in s["$ref"].lstrip("#/").split("/"):
            node = node[part]
        return _schema_errors(v, node, root, path)
    if "anyOf" in s:
        if any(not _schema_errors(v, sub, root, path) for sub in s["anyOf"]):
            return []
        return [f"{path or '/'}: 不符合任何一种允许的写法"]
    errs = []
    tmap = {"string": str, "number": (int, float), "integer": int, "boolean": bool, "object": dict, "array": list, "null": type(None)}
    if "type" in s:
        types = _as_list(s["type"])
        ok = any(isinstance(v, tmap[t]) and not (t in ("number", "integer") and isinstance(v, bool)) for t in types)
        if not ok:
            return [f"{path or '/'}: 应为 {'/'.join(types)}，实际是 {type(v).__name__}"]
    if "enum" in s and v not in s["enum"]:
        errs.append(f"{path}: {v!r} 不在允许值 {s['enum']} 中")
    if "const" in s and v != s["const"]:
        errs.append(f"{path}: 应为 {s['const']!r}")
    if isinstance(v, str):
        if len(v) < s.get("minLength", 0):
            errs.append(f"{path}: 不能为空")
        if "pattern" in s and not re.search(s["pattern"], v):
            errs.append(f"{path}: {v!r} 不符合格式 {s['pattern']}")
    if isinstance(v, list):
        if len(v) < s.get("minItems", 0):
            errs.append(f"{path}: 至少要 {s['minItems']} 项")
        if "items" in s:
            for i, x in enumerate(v):
                errs += _schema_errors(x, s["items"], root, f"{path}[{i}]")
    if isinstance(v, dict):
        if len(v) < s.get("minProperties", 0):
            errs.append(f"{path}: 不能为空对象")
        for k in s.get("required", []):
            if k not in v:
                errs.append(f"{path}: 缺少字段 {k}")
        props = s.get("properties", {})
        for k, x in v.items():
            if k in props:
                errs += _schema_errors(x, props[k], root, f"{path}.{k}")
            elif s.get("additionalProperties") is False:
                errs.append(f"{path}: 未知字段 {k}")
            elif isinstance(s.get("additionalProperties"), dict):
                errs += _schema_errors(x, s["additionalProperties"], root, f"{path}.{k}")
    return errs


def _semantic_errors(tool: dict) -> list[str]:
    """schema 表达不了的约束：正则能编译、判定条件齐全、英文文案对得上。"""
    errs = []

    def rx(p, where):
        try:
            re.compile(p)
        except re.error as ex:
            errs.append(f"{where}: 正则无法编译（{ex}）")

    for i, d in enumerate(tool["detect"]):
        for k in ("pattern", "name_pattern"):
            if k in d:
                rx(d[k], f"detect[{i}].{k}")
    ids = set()
    for group in ("checks", "project_checks"):
        for c in tool.get(group, []):
            where = f"{group}.{c['id']}"
            if c["id"] in ids:
                errs.append(f"{where}: id 重复")
            ids.add(c["id"])
            alts = c.get("any_of") or [{}]
            for j, alt in enumerate(alts):
                m = {**c, **alt}
                w = where + (f".any_of[{j}]" if c.get("any_of") else "")
                if not m.get("info_only") and m["format"] != "file-exists" and "safe" not in m:
                    errs.append(f"{w}: 缺少 safe（非 info_only 的检查必须写判定条件）")
                if m["format"] not in ("env",) and "location" not in m:
                    errs.append(f"{w}: 缺少 location")
                if m["format"] not in ("file-exists", "sqlite") and "key" not in m:
                    errs.append(f"{w}: 缺少 key")
                if m["format"] == "sqlite" and "query" not in m:
                    errs.append(f"{w}: sqlite 检查必须写 query")
                if "regex" in m.get("safe", {}):
                    rx(m["safe"]["regex"], f"{w}.safe.regex")
    en = tool.get("en", {})
    for cid in en.get("checks", {}):
        if cid not in ids:
            errs.append(f"en.checks.{cid}: 没有对应的检查项")
    if len(en.get("account", [])) > len(tool.get("account", [])):
        errs.append("en.account: 比 account 多")
    return errs


def load_rules() -> dict:
    """rules/common.json + rules/tools/*.json（每个工具一个文件），加载时按 schema 校验，有错直接报出。"""
    rd = HERE / "rules"
    errors = []

    def read(p: Path):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as ex:
            errors.append(f"{p.relative_to(rd).as_posix()}: JSON 语法错误，第 {ex.lineno} 行第 {ex.colno} 列：{ex.msg}")
            return None

    t_schema = json.loads((rd / "schema" / "tool.schema.json").read_text(encoding="utf-8"))
    c_schema = json.loads((rd / "schema" / "common.schema.json").read_text(encoding="utf-8"))
    common = read(rd / "common.json") or {}
    errors += [f"common.json{m}" for m in _schema_errors(common, c_schema, c_schema)]
    tools, seen = [], {}
    for p in sorted((rd / "tools").glob("*.json")):
        t = read(p)
        if t is None:
            continue
        errs = _schema_errors(t, t_schema, t_schema)
        if not errs:
            errs = _semantic_errors(t)
            if t["id"] != p.stem:
                errs.append(f": id {t['id']!r} 与文件名不一致")
            if t["id"] in seen:
                errs.append(f": id 与 {seen[t['id']]} 重复")
            seen[t["id"]] = p.name
        errors += [f"tools/{p.name} {m}" for m in errs]
        tools.append(t)
    if errors:
        raise RuleError("\n".join(errors))
    rules = {"version": common["version"], "stale_after_days": common["stale_after_days"], "ai_like_pattern": common["ai_like_pattern"],
             "endpoints": common["endpoints"], "tools": tools}
    if LANG == "en":
        apply_en(rules)
    return rules


def apply_en(rules: dict) -> None:
    """用各规则文件里的 en 块覆盖面向用户的文案；没有译文的字段保留中文。"""
    for t in rules["tools"]:
        tr = t.get("en", {})
        if tr.get("name"):
            t["name"] = tr["name"]
        for group in ("checks", "project_checks"):
            for c in t.get(group, []):
                c.update(tr.get("checks", {}).get(c["id"], {}))
        for a, a_en in zip(t.get("account", []), tr.get("account", [])):
            a.update(a_en)
    for ep in rules.get("endpoints", []):
        tr = ep.get("en", {})
        for k in ("name", "note"):
            if tr.get(k):
                ep[k] = tr[k]
        for cond, msg in zip(ep.get("require_nearby", []), tr.get("missing", [])):
            cond["missing_msg"] = msg


def rule_age_days(date_str: str, limit: int, today: _dt.date | None = None) -> int:
    """规则或条款数据距今多少天；没超过 limit 返回 0，日期缺失或写错按过时处理。"""
    try:
        d = _dt.date.fromisoformat(date_str)
    except (TypeError, ValueError):
        return limit + 1
    age = ((today or _dt.date.today()) - d).days
    return age if age > limit else 0


def load_tos() -> dict:
    p = HERE / "data" / "tos_rows.json"
    if not p.exists():
        return {"as_of": "", "rows": [], "en": {}}
    tos = json.loads(p.read_text(encoding="utf-8"))
    pe = HERE / "data" / "tos_rows_en.json"  # 英文显示用的译文，按 "服务|层级" 对应
    tos["en"] = json.loads(pe.read_text(encoding="utf-8")) if pe.exists() else {}
    return tos


def tos_lookup(tos: dict, refs: list[str]) -> list[dict]:
    out = []
    for ref in refs:
        svc, _, tier = ref.partition("|")
        for r in tos["rows"]:
            if r["service"] == svc and (not tier or r["tier"] == tier):
                tr = tos.get("en", {}).get(f'{r["service"]}|{r["tier"]}') if LANG == "en" else None
                out.append({**r, **tr, "translated": True} if tr else r)
    return out


# ------------------------------------------------------------ project scan

TEXT_EXT = {".py", ".ipynb", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml",
            ".toml", ".env", ".cfg", ".ini", ".sh", ".ps1", ".bat", ".md", ".txt", ".r", ".jl", ".go", ".rs", ".java"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "env", "__pycache__", ".mypy_cache", "dist", "build",
             ".next", ".cache", "site-packages", ".ipynb_checkpoints", "wandb"}
SECRET_PATTERNS = {
    "OpenAI-style key": r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}",
    "Anthropic key": r"\bsk-ant-[A-Za-z0-9_\-]{20,}",
    "Google API key": r"\bAIza[0-9A-Za-z_\-]{35}\b",
    "Hugging Face token": r"\bhf_[A-Za-z0-9]{30,}\b",
    "GitHub token": r"\bgh[pousr]_[A-Za-z0-9]{30,}\b",
}


def scan_project(root: Path, rules: dict, max_bytes: int = 2_000_000) -> dict:
    endpoints = rules.get("endpoints", [])
    compiled = [(e, re.compile(e["pattern"], re.I)) for e in endpoints]
    hits: dict[str, dict] = {}
    secrets: dict[str, set] = {}
    files_scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            p = Path(dirpath) / fn
            if p.suffix.lower() not in TEXT_EXT and not fn.startswith(".env"):
                continue
            try:
                if p.stat().st_size > max_bytes:
                    continue
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            files_scanned += 1
            rel = str(p.relative_to(root))
            for e, rx in compiled:
                if rx.search(text):
                    h = hits.setdefault(e["id"], {**{k: e.get(k) for k in ("id", "name", "note", "tos")}, "files": [], "flags": []})
                    if len(h["files"]) < 20:
                        h["files"].append(rel)
                    for cond in e.get("require_nearby", []):
                        if not re.search(cond["pattern"], text, re.I):
                            msg = f"{rel}: {cond['missing_msg']}"
                            if msg not in h["flags"] and len(h["flags"]) < 20:
                                h["flags"].append(msg)
            for label, pat in SECRET_PATTERNS.items():
                if re.search(pat, text):
                    secrets.setdefault(label, set()).add(rel)
    # 项目级配置：这些文件会覆盖用户级设置（Gemini CLI、Qwen Code、W&B 等）
    config = []
    for t in rules["tools"]:
        for chk in t.get("project_checks", []):
            c = json.loads(json.dumps(chk).replace("{project}", str(root).replace("\\", "/")))
            r = run_check(c)
            r["fix_action"] = fix_action(c)
            if r["status"] == "NA":  # 文件不存在或没写这一项：沿用用户级设置，不单独报告
                continue
            r["tool"] = t["name"]
            r["where"] = (r.get("where") or "").replace(str(root).replace("\\", "/"), ".")
            config.append(r)
    return {"root": str(root), "files_scanned": files_scanned, "endpoints": list(hits.values()),
            "config": config, "secrets": {k: sorted(v)[:20] for k, v in secrets.items()}}


# ------------------------------------------------------------ fix snippets

def _fix_value(m: dict):
    """修复时要写入的值：优先 fix_value，否则从 safe 推断；推断不出就返回 None（只给文字说明）。"""
    if "fix_value" in m:
        return m["fix_value"]
    safe = m.get("safe", {})
    if "equals" in safe or "exact" in safe:
        v = safe.get("exact", safe.get("equals"))
        if m["format"] == "env":
            return ("1" if v else "0") if isinstance(v, bool) else str(v)
        return v
    if "in" in safe:
        return safe["in"][0]
    if safe.get("truthy") is True:
        return "1"
    if safe.get("regex") in (".+", "^(1|on|yes|true)$"):
        return "1"
    return None


def fix_action(chk: dict):
    """把一条检查变成可执行的修复动作。环境变量类给命令；配置文件类给"文件 / 键 / 值"；其他返回 None。"""
    if chk.get("info_only"):
        return None
    cands = [{**{k: v for k, v in chk.items() if k != "any_of"}, **alt} for alt in chk.get("any_of", [])] or [chk]
    m = next((c for c in cands if c["format"] == "env"), cands[0])
    v = _fix_value(m)
    if v is None:
        return None
    optin = bool(chk.get("fix_optin") or m.get("fix_optin"))
    if m["format"] == "env":
        return {"kind": "env", "name": m["key"], "value": str(v), "optin": optin}
    if m["format"] in ("json", "jsonc", "toml", "ini", "yaml", "prefs.js"):
        if m["format"] in ("json", "jsonc", "prefs.js"):
            shown = json.dumps(v, ensure_ascii=False)
        elif m["format"] in ("toml", "yaml"):
            shown = str(v).lower() if isinstance(v, bool) else json.dumps(v, ensure_ascii=False)
        else:
            shown = str(v)
        return {"kind": "config", "file": _as_list(m["location"])[-1], "key": m["key"], "value": shown, "optin": optin}
    return None


def collect_fixes(result: dict) -> list[dict]:
    """汇总失败项的环境变量修复，同名变量只保留一次。"""
    out, seen = [], set()
    for t in result["tools"]:
        for c in t["checks"]:
            a = c.get("fix_action")
            if c["status"] in FAILED and a and a["kind"] == "env" and a["name"] not in seen:
                seen.add(a["name"])
                out.append({**a, "tool": t["name"], "what": c["what"], "severity": c.get("severity") or "usage"})
    return out


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def render_ps1(fixes: list[dict], generated: str, header: bool = True) -> str:
    L = [T("# WhoSeesMyDraft：环境变量关闭方案", "# WhoSeesMyDraft: environment-variable opt-outs"),
         T(f"# 由 WhoSeesMyDraft v{VERSION} 于 {generated} 生成。检查工具本身不会运行这个文件，请看过后自行运行。",
           f"# Generated by WhoSeesMyDraft v{VERSION} at {generated}. The checker never runs this file; review it, then run it yourself."),
         T("# 作用：为当前用户设置环境变量，不需要管理员权限。设置后要重启相应软件和终端才生效。",
           "# Effect: sets environment variables for the current user (no admin rights needed). Restart the apps and terminals afterwards."),
         T("# 以 # 开头的命令会改变正常功能（例如停止云同步），确认需要再去掉行首的 #。",
           "# Commands starting with # change normal behaviour (e.g. stop cloud sync); remove the # only if you want that."),
         T("# 如果同一个变量在系统级环境变量或软件配置文件里另有设置，以那里为准。",
           "# If the same variable is also set system-wide or in an app's config file, that setting may take precedence."), ""]
    L = L if header else []
    for f in fixes:
        L.append(f"# {f['tool']}: {f['what']}")
        L.append(("# " if f["optin"] else "") + f"[Environment]::SetEnvironmentVariable({_ps_quote(f['name'])}, {_ps_quote(f['value'])}, 'User')")
    L += ["", T("# 撤销（删除这些用户级环境变量）：", "# Undo (remove these user-level variables):")]
    for f in fixes:
        L.append(f"# [Environment]::SetEnvironmentVariable({_ps_quote(f['name'])}, $null, 'User')")
    return "\n".join(L) + "\n"  # 写文件时文本模式会在 Windows 上转成 CRLF


def render_dotenv(fixes: list[dict]) -> str:
    return "\n".join(f"# {f['tool']}: {f['what']}\n" + ("# " if f["optin"] else "") + f"{f['name']}={f['value']}" for f in fixes)


# ----------------------------------------------------------------- report

STATUS = {"PASS": (("已关闭/安全", "Off / safe"), "ok"), "DEFAULT_PASS": (("默认安全", "Safe by default"), "ok"),
          "FAIL": (("未关闭", "On"), "bad"), "DEFAULT_FAIL": (("默认开启（未设置）", "On by default (not set)"), "bad"),
          "INFO": (("信息", "Info"), "info"), "NA": (("不适用", "N/A"), "na")}
SEVERITY = {"content": (("会上传内容", "Uploads content"), "bad"),
            "usage": (("使用统计", "Usage stats"), "warn"),
            "network": (("对局域网开放", "Exposed to the network"), "bad"),
            "on_demand": (("主动操作才上传", "Only when you act"), "info")}
RISK_EN = {"高": "High", "中": "Medium", "低": "Low", "未定": "Undetermined"}
RISK_CLASS = {"高": "bad", "中": "warn", "低": "ok", "未定": "na"}
FAILED = ("FAIL", "DEFAULT_FAIL")


def e(s) -> str:
    return html.escape("" if s is None else str(s))


def risk_label(r: str) -> str:
    return RISK_EN.get(r, r) if LANG == "en" else r


def fail_counts(checks: list) -> dict:
    out = {"content": 0, "network": 0, "usage": 0, "on_demand": 0}
    for c in checks:
        if c["status"] in FAILED:
            out[c.get("severity") or "usage"] += 1
    return out


def tos_links(r: dict) -> str:
    links = [u for u in r.get("sources", []) if str(u).startswith("http")][:3]
    if not links:
        return ""
    return '<div class="ev">' + T("原文", "Terms") + ": " + " ".join(
        f'<a href="{e(u)}" target="_blank" rel="noopener">{i}</a>' for i, u in enumerate(links, 1)) + "</div>"


def render_html(result: dict) -> str:
    tools = result["tools"]
    projects = result.get("projects") or []
    tos_date = result.get("tos_as_of", "")
    rk = {"高": 0, "中": 1, "低": 2}
    sev_order = {"content": 0, "network": 0, "usage": 1, "on_demand": 2}

    def srcline(x):
        if not x.get("source"):
            return ""
        u = x["source"]
        a = f'<a href="{e(u)}" target="_blank" rel="noopener">{T("官方依据", "Official source")}</a>' if u.startswith("http") else e(u)
        ver = x.get("verification") or ""
        return f'<span class="ev">{a} · {e(VERIF_EN.get(ver, ver) if LANG == "en" else ver)}</span>'

    def sevtag(sev):
        (zh, en), cls = SEVERITY.get(sev or "usage")
        return f'<span class="sev {cls}">{e(T(zh, en))}</span>'

    def link(where):
        return f'<a href="{e(where)}" target="_blank" rel="noopener">{e(where)}</a>' if where.startswith("http") else e(where)

    # ---- 待办数据
    todo = []  # (sev_rank, tool, check)
    for t in tools:
        for c in t["checks"]:
            if c["status"] in FAILED:
                todo.append((sev_order.get(c.get("severity") or "usage", 1), t, c))
    for pr in projects:
        for c in pr.get("config", []):
            if c["status"] in FAILED:
                todo.append((sev_order.get(c.get("severity") or "usage", 1), {"id": "", "name": c.get("tool", "")}, {**c, "where": f'{pr["root"]} → {c.get("where")}'}))
    todo.sort(key=lambda x: x[0])
    switches = [(t, i, a) for t in tools for i, a in enumerate(t["account"]) if not a.get("tip")]
    # 默认已经是安全状态的开关（如“默认关闭”）排到后面
    switches.sort(key=lambda x: 1 if str(x[2].get("default", "")).lower().startswith(("关闭", "off", "unchecked", "默认不")) else 0)
    proj_flags = [(pr, h) for pr in projects for h in pr["endpoints"] if h["flags"]]
    proj_secrets = [(pr, k, fs) for pr in projects for k, fs in pr["secrets"].items()]

    lang_attr = "en" if LANG == "en" else "zh-CN"
    parts = [f"""<!DOCTYPE html><html lang="{lang_attr}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WhoSeesMyDraft · {T("AI 工具隐私设置检查", "AI tool privacy check")}</title><style>
:root{{--bg:#fbfaf7;--fg:#1d1d1b;--mut:#6b6a66;--line:#e4e1d9;--ok:#2f7d4f;--bad:#b3261e;--warn:#a86b00;--info:#2b5c9e;--na:#8a8780;--code:#efece5}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1b1b1a;--fg:#ecebe6;--mut:#a3a19a;--line:#3a3935;--ok:#6fc28f;--bad:#f2867e;--warn:#e0b153;--info:#8fb4ea;--na:#8a8780;--code:#2a2927}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.6 system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;max-width:880px;margin:0 auto;padding:32px 24px 80px}}
h1{{font-size:24px;margin:0 0 2px}} .sub{{font-size:15px;margin:0 0 4px}} h2{{font-size:18px;margin:32px 0 8px}} h3{{font-size:15px;margin:18px 0 4px}}
.mut,.ev{{color:var(--mut)}} .ev{{font-size:13px}} .sum{{font-size:16px;margin:14px 0 4px}}
ol,ul{{padding-left:22px}} li{{margin:7px 0}} code{{background:var(--code);padding:1px 5px;border-radius:4px;font-size:13px;white-space:pre-wrap}}
.sev{{font-size:12px;border:1px solid currentColor;border-radius:8px;padding:0 6px;margin-right:6px;white-space:nowrap}}
.ok{{color:var(--ok)}} .bad{{color:var(--bad)}} .warn{{color:var(--warn)}} .info{{color:var(--info)}} .na{{color:var(--na)}}
.chips span{{display:inline-block;border:1px solid var(--line);border-radius:8px;padding:1px 8px;margin:3px 4px 3px 0;font-size:13.5px}}
a{{color:var(--info)}} label{{cursor:pointer}}
details{{margin-top:36px;border-top:1px solid var(--line);padding-top:10px}} summary{{cursor:pointer;font-weight:600;font-size:16px}}
table{{border-collapse:collapse;width:100%;margin:6px 0;font-size:13.5px}} th,td{{text-align:left;vertical-align:top;padding:5px 7px;border-bottom:1px solid var(--line)}} th{{color:var(--mut);font-weight:600}}
.stale{{border-left:3px solid var(--warn);padding:6px 10px;background:var(--code);border-radius:4px}}
.tool{{border:1px solid var(--line);border-radius:10px;padding:2px 14px 10px;margin:12px 0}}
.snip{{position:relative;margin:6px 0 12px}} .snip pre{{background:var(--code);border-radius:8px;padding:10px 12px;margin:0;font-size:12.5px;line-height:1.5;overflow-x:auto;white-space:pre}}
.copy{{position:absolute;top:6px;right:6px;font:12px system-ui,sans-serif;padding:2px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);cursor:pointer}}
@media (max-width:760px){{table{{display:block;overflow-x:auto}} body{{padding:20px 14px 60px}}}}
</style></head><body>
<h1>WhoSeesMyDraft</h1>
<div class="sub">{T("谁能看到你的未发表研究？AI 工具隐私设置检查", "Who can see your unpublished research? An AI tool privacy check")}</div>
<div class="mut">{e(result['generated'])} · v{VERSION} · {T("本地只读，未联网", "local, read-only, offline")}</div>
"""]
    n_content = sum(1 for _, _, c in todo if c.get("severity") == "content")
    stale = [t for t in tools if t.get("stale_days")]
    if stale or result.get("tos_stale_days"):
        months = result.get("stale_after_days", 180) // 30
        names = "、".join(t["name"] for t in stale[:6]) if LANG != "en" else ", ".join(t["name"] for t in stale[:6])
        msg = T(f"注意：规则已超过 {months} 个月没有重新核实", f"Note: some rules have not been re-verified for over {months} months")
        if stale:
            msg += T(f"（{names}{' 等' if len(stale) > 6 else ''}）", f" ({names}{', …' if len(stale) > 6 else ''})")
        if result.get("tos_stale_days"):
            msg += T("，条款数据也已过时", "; the terms data is also out of date")
        msg += T("。软件和条款可能已经改版，结论仅供参考，建议更新到最新版本的规则。", ". Apps and terms may have changed; treat the results as indicative and update to the latest rules.")
        parts.append(f'<p class="stale">{e(msg)}</p>')
    po = result.get("project_only")
    if po:
        parts.append('<p class="sum">' + T(f"只扫描了 {len(projects)} 个项目目录，没有检查本机安装的工具。",
                                           f"Scanned {len(projects)} project folder(s) only; installed tools were not checked.") + "</p>")
    else:
      parts.append('<p class="sum">' + T(
        f"发现 <b>{len(tools)}</b> 个 AI 工具。本机有 <b>{len(todo)}</b> 项设置建议修改"
        + (f'（其中 <b class="bad">{n_content}</b> 项会上传内容）' if n_content else "（都不涉及上传内容）")
        + f"，另有 <b>{len(switches)}</b> 个训练开关要到账号里确认。",
        f"Found <b>{len(tools)}</b> AI tools. <b>{len(todo)}</b> local settings should be changed"
        + (f' (<b class="bad">{n_content}</b> upload content)' if n_content else " (none upload content)")
        + f", and <b>{len(switches)}</b> training switches need checking in your accounts.") + "</p>")

    # ---- 1. 本机要改的
    parts.append(f'<h2>{T("1. 本机要改的设置", "1. Settings to change on this computer")}</h2>')
    if todo:
        parts.append("<ol>")
        for _, t, c in todo:
            fix = e(c.get("fix") or "")
            parts.append(f'<li>{sevtag(c.get("severity"))}<b>{e(t["name"])}</b>: {e(c["what"])}'
                         f'<div class="ev">{T("怎么改", "Fix")}: <code>{fix}</code></div></li>')
        parts.append("</ol>")
        fixes = result.get("env_fixes") or []
        if fixes:
            n_on = sum(1 for f in fixes if not f["optin"])
            ps = render_ps1(fixes, result["generated"], header=False).strip()
            parts.append(f'<h3>{T(f"其中 {len(fixes)} 项可以用一段命令设置", f"{len(fixes)} of these can be set with one command block")}</h3>'
                         f'<div class="ev">{T(f"在 PowerShell 里运行（只设置当前用户的环境变量，之后重启相关软件）。默认生效 {n_on} 项；以 # 开头的会改变正常功能，需要时去掉 #。同一段命令也保存成了报告旁边的 fix-*.ps1。", f"Run in PowerShell (sets user-level environment variables; restart the apps afterwards). {n_on} take effect as written; lines starting with # change normal behaviour, remove the # if you want them. The same commands are saved as fix-*.ps1 next to this report.")}</div>'
                         f'<div class="snip"><button type="button" class="copy">{T("复制", "Copy")}</button><pre>{e(ps)}</pre></div>'
                         f'<div class="ev">{T("也可以写进项目的 .env（只对会读取 .env 的工具有效）：", "Or put them in a project .env (only for tools that read .env):")}</div>'
                         f'<div class="snip"><button type="button" class="copy">{T("复制", "Copy")}</button><pre>{e(render_dotenv(fixes))}</pre></div>')
    else:
        parts.append(f'<p class="ok">{T("没有需要修改的本地设置。", "Nothing to change locally.")}</p>')

    # ---- 2. 账号开关
    if not po:
      parts.append(f'<h2>{T("2. 到账号里确认的训练开关", "2. Training switches to check in your accounts")}</h2>'
                 f'<div class="ev">{T("脚本读不到账号设置，请登录后确认；勾选状态只保存在本机浏览器里。", "The script cannot read account settings; sign in to confirm. Ticks are saved in this browser only.")}</div><ul style="list-style:none;padding-left:4px">')
      for t, i, a in switches:
        dflt = f' <span class="ev">({T("默认", "default")}: {e(a["default"])})</span>' if a.get("default") else ""
        parts.append(f'<li><label><input type="checkbox" data-id="{e(t["id"])}-{i}"> <b>{e(t["name"])}</b>: {e(a["what"])}</label>'
                     f'<div class="ev">→ {link(a.get("where", ""))}{dflt}</div></li>')
      parts.append("</ul>")

    # ---- 3. 项目问题（只列需要注意的）
    if projects:
        parts.append(f'<h2>{T("3. 项目代码里要注意的", "3. Issues in project code")}</h2>')
        if not proj_flags and not proj_secrets:
            parts.append(f'<p class="ok">{T("没有发现问题。", "No issues found.")}</p>')
        parts.append("<ul>")
        for pr, h in proj_flags:
            for f in h["flags"][:6]:
                parts.append(f'<li><b>{e(h["name"])}</b>: {e(f)}</li>')
        for pr, k, fs in proj_secrets:
            parts.append(f'<li class="bad"><b>{T("疑似明文密钥", "Possible plaintext secret")}</b> ({e(k)}): {e(", ".join(fs))}</li>')
        parts.append("</ul>")

    # ---- 发现的工具
    if not po:
      parts.append(f'<h2>{T("发现的工具与条款风险", "Tools found and terms risk")}</h2>'
                 f'<div class="ev">{T(f"风险为“默认 → 按安全配置”，是对 {tos_date} 条款快照的评级；完整明细里每个层级都附条款原文链接。", f"Risk is “default → safest configuration”, rated from a terms snapshot of {tos_date}; each tier in the full details links to the original terms.")}</div><div class="chips">')
      for t in tools:
        pairs = sorted({(r["risk_default"], r["risk_safe"]) for r in t["tos"]}, key=lambda x: (rk.get(x[0], 3), rk.get(x[1], 3)))
        risk = f' <span class="{RISK_CLASS.get(pairs[0][0], "na")}">{e(risk_label(pairs[0][0]))}→{e(risk_label(pairs[0][1]))}</span>' if pairs else ""
        parts.append(f'<span><a href="#{e(t["id"])}">{e(t["name"])}</a>{risk}</span>')
      parts.append("</div>")

    # ---- 完整明细（折叠）
    parts.append(f'<details><summary>{T("完整明细（每项检查的读取位置、依据、条款层级、项目端点）", "Full details (where each check was read, sources, terms tiers, project endpoints)")}</summary>')
    if LANG == "en" and any(not r.get("translated") for t in tools for r in t["tos"]):
        parts.append('<p class="ev">Some terms-tier names and safe-configuration notes have no English translation yet and are shown in Chinese.</p>')
    for t in tools:
        parts.append(f'<div class="tool" id="{e(t["id"])}"><h3>{e(t["name"])}</h3><div class="ev">{T("发现依据", "Detected via")}: {e("; ".join(t["evidence"][:3]))} · '
                     f'<span class="{"warn" if t.get("stale_days") else ""}">{T("规则核实于", "rules verified")} {e(t.get("last_verified", ""))}</span></div>')
        if t["checks"]:
            parts.append(f'<table><tr><th>{T("检查", "Check")}</th><th>{T("结果", "Result")}</th><th>{T("观察到", "Observed")}</th></tr>')
            for c in t["checks"]:
                (zh, en), cls = STATUS[c["status"]]
                note = f'<div class="ev">{e(c["note"])}</div>' if c.get("note") else ""
                parts.append(f'<tr><td>{e(c["what"])}<div class="ev">{e(c.get("where"))}</div>{note}<div>{srcline(c)}</div></td>'
                             f'<td class="{cls}">{e(T(zh, en))}</td><td>{e(c.get("observed"))}</td></tr>')
            parts.append("</table>")
        tips = [a for a in t["account"] if a.get("tip")]
        notes = [a for a in t["account"] if not a.get("tip") and a.get("note")]
        if tips or notes:
            parts.append("<ul>")
            for a in tips:
                parts.append(f'<li>{e(a["what"])} <span class="ev">→ {link(a.get("where", ""))}</span>' + (f'<div class="ev">{e(a["note"])}</div>' if a.get("note") else "") + "</li>")
            for a in notes:
                parts.append(f'<li class="ev">{e(a["what"])}: {e(a["note"])} {srcline(a)}</li>')
            parts.append("</ul>")
        if t["tos"]:
            parts.append(f'<table><tr><th>{T("条款层级", "Terms tier")}</th><th>{T("风险", "Risk")}</th><th>{T("安全配置", "Safest configuration")}</th></tr>')
            for r in t["tos"]:
                parts.append(f'<tr><td>{e(r["tier"])}{tos_links(r)}</td><td><span class="{RISK_CLASS.get(r["risk_default"], "na")}">{e(risk_label(r["risk_default"]))}</span>→'
                             f'<span class="{RISK_CLASS.get(r["risk_safe"], "na")}">{e(risk_label(r["risk_safe"]))}</span></td><td>{e(r["safe_config"])}</td></tr>')
            parts.append("</table>")
        parts.append("</div>")
    for pr in projects:
        parts.append(f'<h3>{T("项目", "Project")} {e(pr["root"])} <span class="ev">({T("扫描文件", "files scanned")} {pr["files_scanned"]})</span></h3>')
        if pr["endpoints"]:
            parts.append(f'<table><tr><th>{T("调用的服务", "Service")}</th><th>{T("说明", "Note")}</th><th>{T("出现位置", "Found in")}</th></tr>')
            for h in pr["endpoints"]:
                parts.append(f'<tr><td>{e(h["name"])}</td><td>{e(h.get("note"))}</td><td class="ev">{e(", ".join(h["files"][:6]))}</td></tr>')
            parts.append("</table>")
    parts.append(f'<h3>{T("说明", "Notes")}</h3><ul class="ev">')
    for zh, en in [
        ("只读本地文件、注册表和环境变量，不联网；报告只含脱敏后的结论。", "Reads only local files, the registry and environment variables, offline; the report holds redacted conclusions only."),
        ("“会上传内容”：对话、代码或实验数据默认离开本机；“使用统计”：使用情况、崩溃报告等；“主动操作才上传”：只有你点反馈、选云端模型时才上传。",
         "“Uploads content”: conversations, code or experiment data leave this machine by default; “Usage stats”: usage and crash data; “Only when you act”: sent only when you submit feedback or pick a cloud model."),
        ("未写在配置文件里的项按官方文档默认值判定；配置名会随版本变化，与软件内显示不一致时以软件为准。", "Settings absent from config files are judged by documented defaults; names change between versions, so trust the app if it disagrees."),
        ("条款风险是对条款快照的人工评级（按默认状态评，另列安全配置后的风险），不构成法律意见；条款可能已更新，以原文为准。", "Terms risk is a manual rating of a terms snapshot (rated by default state, with the risk after the safest configuration alongside); it is not legal advice. Terms may have changed; the original text prevails."),
    ]:
        parts.append(f"<li>{T(zh, en)}</li>")
    parts.append("""</ul></details>
<script>document.querySelectorAll('input[type=checkbox][data-id]').forEach(function(c){var k='aipc:'+c.dataset.id;c.checked=localStorage.getItem(k)==='1';c.addEventListener('change',function(){localStorage.setItem(k,c.checked?'1':'0')})});
document.querySelectorAll('button.copy').forEach(function(b){b.addEventListener('click',function(){var t=b.nextElementSibling.textContent,l=b.textContent;function done(){b.textContent='✓';setTimeout(function(){b.textContent=l},1200)}function old(){var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();try{document.execCommand('copy')}catch(x){}a.remove();done()}if(navigator.clipboard){navigator.clipboard.writeText(t).then(done,old)}else{old()}})});
document.querySelectorAll('a[href^="#"]').forEach(function(a){a.addEventListener('click',function(){var d=document.querySelector('details');if(d)d.open=true;})});</script>
</body></html>""")
    return "".join(parts)


# ------------------------------------------------------------------- main

def detect_lang(choice: str) -> str:
    if choice in ("zh", "en"):
        return choice
    import locale
    names = [os.environ.get(k, "") for k in ("LC_ALL", "LC_MESSAGES", "LANG")]
    try:
        names.append(locale.getlocale()[0] or "")
    except Exception:
        pass
    if winreg:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\International") as k:
                names.append(str(winreg.QueryValueEx(k, "LocaleName")[0]))
        except OSError:
            pass
    return "zh" if any(n.lower().startswith("zh") or "chinese" in n.lower() for n in names if n) else "en"


def main(argv=None) -> int:
    global LANG
    ap = argparse.ArgumentParser(description="WhoSeesMyDraft: AI tool privacy settings check (local, read-only, offline) / AI 工具隐私设置本地检查")
    ap.add_argument("--project", action="append", default=[], help="scan a project folder for AI API calls and project-level config; repeatable / 扫描项目目录，可多次指定")
    ap.add_argument("--out", default=str(HERE / "reports"), help="output folder / 报告输出目录")
    ap.add_argument("--all", action="store_true", help="list every tool in the rules, found or not / 列出规则库里的全部工具")
    ap.add_argument("--lang", choices=["auto", "zh", "en"], default="auto", help="report language / 报告语言（默认按系统语言）")
    ap.add_argument("--project-only", action="store_true", help="skip the installed-tools check and only scan --project folders (works on any OS) / 只扫描项目目录，不检查本机工具（任何系统可用）")
    ap.add_argument("--version", action="version", version=f"WhoSeesMyDraft {VERSION}")
    args = ap.parse_args(argv)
    if args.project_only and not args.project:
        ap.error("--project-only needs at least one --project PATH / --project-only 需要配合 --project 使用")
    for stream in (sys.stdout, sys.stderr):
        try:  # 重定向到文件时统一 UTF-8；控制台下只防止特殊字符报错
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    LANG = detect_lang(args.lang)
    if platform.system() != "Windows" and not args.project_only:
        print(T("目前只支持 Windows：规则里的配置路径、注册表和环境变量位置都是按 Windows 写的，在其他系统上会漏检，结果不可信。\n"
                "只想扫描项目代码（与系统无关）可以加 --project-only --project 路径。",
                "Only Windows is supported for now: config paths, registry and environment-variable locations in the rules are Windows-specific, "
                "so results elsewhere would miss settings.\nTo scan project code only (platform-independent), use --project-only --project PATH."), file=sys.stderr)
        return 3

    try:
        rules = load_rules()
    except RuleError as ex:
        print(T("规则文件有错误，请先修正：", "Rule files have errors; fix them first:") + "\n" + str(ex), file=sys.stderr)
        return 2
    tos = load_tos()
    if args.project_only:
        inv = {"programs": [], "appx": []}
    else:
        print(T("正在盘点已安装的工具……", "Taking inventory of installed tools..."), file=sys.stderr)
        inv = inventory()
    tools = []
    for rule in ([] if args.project_only else rules["tools"]):
        ev = detect_tool(rule, inv)
        if not ev and not args.all:
            continue
        tools.append({
            "id": rule["id"], "name": rule["name"], "evidence": ev or [T("（未发现，--all 模式列出）", "(not found; listed by --all)")],
            "checks": [{**run_check(c), "fix_action": fix_action(c)} for c in rule.get("checks", [])],
            "account": rule.get("account", []),
            "tos": tos_lookup(tos, rule.get("tos", [])),
            "last_verified": rule["last_verified"],
            "stale_days": rule_age_days(rule["last_verified"], rules["stale_after_days"]),
        })
    order = {"高": 0, "中": 1, "低": 2}
    tools.sort(key=lambda t: (-fail_counts(t["checks"])["content"], -fail_counts(t["checks"])["usage"],
                              min([order.get(r["risk_default"], 3) for r in t["tos"]] or [3]), t["name"]))
    result = {"generated": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "version": VERSION, "lang": LANG,
              "tos_as_of": tos.get("as_of", ""), "tos_stale_days": rule_age_days(tos.get("as_of", ""), rules["stale_after_days"]),
              "stale_after_days": rules["stale_after_days"], "tools": tools,
              "unmatched_ai_like": sorted(n for n in inv["programs"] + inv["appx"]
                                          if re.search(rules.get("ai_like_pattern", "$^"), n, re.I)
                                          and not any(n in ev for t in tools for ev in t["evidence"]))}
    result["project_only"] = args.project_only
    result["projects"] = [scan_project(Path(p).resolve(), rules) for p in args.project]
    result["env_fixes"] = collect_fixes(result)

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M") + ("-en" if LANG == "en" else "")
    (out / f"report-{stamp}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    hp = out / f"report-{stamp}.html"
    hp.write_text(render_html(result), encoding="utf-8")
    fp = None
    if result["env_fixes"]:
        fp = out / f"fix-{stamp}.ps1"
        fp.write_text(render_ps1(result["env_fixes"], result["generated"]), encoding="utf-8-sig")

    n_todo = sum(1 for t in tools for c in t["checks"] if c["status"] in FAILED)
    n_sw = sum(1 for t in tools for a in t["account"] if not a.get("tip"))
    n_stale = sum(1 for t in tools if t.get("stale_days"))
    if n_stale or result["tos_stale_days"]:
        print(T(f"注意：有 {n_stale} 个工具的规则超过 {rules['stale_after_days']} 天没有重新核实，结论可能过时。",
                f"Note: rules for {n_stale} tools have not been re-verified for over {rules['stale_after_days']} days; results may be out of date."), file=sys.stderr)
    if not args.project_only:
        print(T(f"发现 {len(tools)} 个 AI 工具；本机建议修改 {n_todo} 项，账号里要确认 {n_sw} 个训练开关。",
                f"Found {len(tools)} AI tools; {n_todo} local settings to change, {n_sw} account switches to check."))
    for t in tools:
        for c in t["checks"]:
            if c["status"] in FAILED:
                print(f"  - {t['name']}: {c['what']}")
    for pr in result["projects"]:
        bad = [c for c in pr.get("config", []) if c["status"] in FAILED]
        print(T(f"项目 {pr['root']}: 端点 {len(pr['endpoints'])} 个，项目级配置问题 {len(bad)} 项，疑似密钥 {sum(len(v) for v in pr['secrets'].values())} 处",
                f"Project {pr['root']}: {len(pr['endpoints'])} endpoints, {len(bad)} project-config issues, {sum(len(v) for v in pr['secrets'].values())} possible secrets"))
    if result["unmatched_ai_like"]:
        print(T("规则库里没有、但名字像 AI 工具的程序：", "Programs that look like AI tools but are not in the rules: ") + ", ".join(result["unmatched_ai_like"]))
    print(f"\n{T('报告', 'Report')}: {hp}")
    if fp:
        print(T(f"环境变量关闭方案（看过后自行运行）: {fp}", f"Opt-out script for environment variables (review, then run yourself): {fp}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
