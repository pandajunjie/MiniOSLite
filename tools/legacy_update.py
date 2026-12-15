# -*- coding: utf-8 -*-
"""MiniOS Lite 通用升级补丁（给旧版本用）

为什么需要它
------------
v2.8.6 及更早版本自带的更新器只允许下发 .py 文件，一旦远程清单里出现
CHANGELOG.md（或以后新增的模块），旧更新器会整次中止，旧版本就卡在原地
升不上来。这个脚本不依赖旧更新器的任何逻辑：自带下载、校验、备份、替换和
体检，任何旧版本都能用它直接升到最新版。

用法
----
    python legacy_update.py              # 升级脚本所在目录（MiniOS 目录）
    python legacy_update.py D:\\MiniOS    # 指定目录
    python legacy_update.py --check      # 只看有没有新版本，不动文件

只依赖 Python 标准库；下载失败、校验不过或体检不通过都不会动现有代码
（体检不过会自动回滚）。升级完重启 MiniOS 生效。
"""

import ast
import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

DEFAULT_REPO = "pandajunjie/MiniOSLite"
DEFAULT_BRANCH = "main"
MANIFEST_NAME = "update.json"
MAX_FILE_BYTES = 8 * 1024 * 1024      # 单文件 8MB 上限

# 国内访问 raw.githubusercontent.com 经常握手超时，按实测可达性排三条通道
CHANNELS = (
    "https://cdn.jsdelivr.net/gh/{repo}@{rev}/{name}",
    "https://ghfast.top/https://raw.githubusercontent.com/{repo}/{rev}/{name}",
    "https://raw.githubusercontent.com/{repo}/{rev}/{name}",
)


def log(text):
    print(text, flush=True)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def ver_tuple(text):
    parts = []
    for p in str(text or "").strip().lstrip("vV").replace("_", ".").replace("-", ".").split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def current_version(root):
    """从 main_os.py 的 SYS_NAME 读本地版本号"""
    try:
        with open(os.path.join(root, "main_os.py"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("SYS_NAME"):
                    text = line.split("=")[-1].strip().strip('"').strip("'")
                    token = text.split()[-1] if text.split() else text
                    return token.lstrip("vV")
    except Exception:
        pass
    return "0.0"


def pick_root(argv):
    """目标目录：命令行给了就用；否则脚本所在目录有 main_os.py 就用它，
    脚本放在 tools/ 里就退到上一级；再不行用当前工作目录。"""
    for a in argv:
        if not a.startswith("-"):
            return os.path.abspath(a)
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (here, os.path.dirname(here), os.getcwd()):
        if os.path.isfile(os.path.join(cand, "main_os.py")):
            return os.path.abspath(cand)
    return os.path.abspath(here)


# ---------------- 下载 ----------------

def fetch(name, override_base=None, retries=2, timeout=15):
    """按通道顺序下载一个文件，返回 bytes；全部失败抛异常。"""
    if override_base:
        urls = [override_base.format(name=name) if "{name}" in override_base
                else override_base + name]
    else:
        urls = [c.format(repo=DEFAULT_REPO, rev=DEFAULT_BRANCH, name=name)
                for c in CHANNELS]
    last = None
    for url in urls:
        for attempt in range(retries + 1):
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": "MiniOS-LegacyUpdate/1.0",
                    "Cache-Control": "no-cache",
                })
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = resp.read(MAX_FILE_BYTES + 1)
                if len(data) > MAX_FILE_BYTES:
                    raise ValueError("%s 超过 8MB 上限" % name)
                return data
            except urllib.error.HTTPError as e:
                last = e
                if e.code in (401, 403, 404):
                    break            # 这条通道没有该文件，换下一条
                time.sleep(0.6 * (attempt + 1))
            except Exception as e:
                last = e
                time.sleep(0.6 * (attempt + 1))
    raise RuntimeError("下载 %s 失败（已试完所有通道）：%s" % (name, last))


def target_path(root, name):
    """只放行程序目录下的 .py 和 CHANGELOG.md，跟新版更新器同一套规则。"""
    if not isinstance(name, str) or not name.strip():
        raise RuntimeError("清单里的文件名不合法")
    if os.path.basename(name) != name:
        raise RuntimeError("文件名不能带路径：%s" % name)
    if name == "CHANGELOG.md":
        return os.path.join(root, name)
    if not name.endswith(".py") or name.startswith("_"):
        raise RuntimeError("只允许下发 .py 文件和 CHANGELOG.md：%s" % name)
    return os.path.join(root, name)


# ---------------- 体检 ----------------

def health_check(root, names, expect_version=None):
    """换完文件先静态体检：能编译、import 的模块都在、版本号对得上。"""
    problems = []
    py_names = sorted(n for n in names
                      if str(n).endswith(".py")
                      and os.path.isfile(os.path.join(root, n)))
    if "main_os.py" not in py_names:
        return False, ["程序目录里没有 main_os.py"]
    for name in py_names:
        path = os.path.join(root, name)
        try:
            with open(path, encoding="utf-8") as f:
                src = f.read()
        except Exception as e:
            problems.append("%s 读不出来：%s" % (name, e))
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            problems.append("%s 语法错误：第 %s 行 %s" % (name, e.lineno, e.msg))
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods = [node.module]
            elif isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            else:
                continue
            for mod in mods:
                top = mod.split(".")[0]
                if os.path.isfile(os.path.join(root, top + ".py")):
                    continue
                if os.path.isdir(os.path.join(root, top)):
                    continue
                try:
                    spec = importlib.util.find_spec(top)
                except Exception:
                    spec = None
                if spec is None:
                    problems.append("%s 引用了不存在的模块：%s" % (name, mod))
    if expect_version:
        got = current_version(root)
        if ver_tuple(got) != ver_tuple(str(expect_version)):
            problems.append("版本号不一致：程序里是 %s，清单写的是 %s" % (got, expect_version))
    return (not problems), problems


# ---------------- 主流程 ----------------

def main(argv):
    only_check = "--check" in argv
    root = pick_root(argv)
    override = os.environ.get("MINIOS_UPDATE_BASE")
    if not os.path.isfile(os.path.join(root, "main_os.py")):
        log("✗ 这个目录里没有 main_os.py：%s" % root)
        log("  用法：python legacy_update.py <MiniOS 目录>")
        return 2

    local = current_version(root)
    log("● 目标目录：%s" % root)
    log("● 本地版本：v%s" % local)
    log("● 正在读取远程清单…")
    try:
        manifest = json.loads(fetch(MANIFEST_NAME, override).decode("utf-8-sig"))
    except Exception as e:
        log("✗ 读取 update.json 失败：%s" % e)
        return 1

    files = manifest.get("files")
    if not isinstance(files, (dict, list)):
        log("✗ update.json 里缺少 files 字段")
        return 1
    items = list(files.items()) if isinstance(files, dict) else [(f["name"], f) for f in files]
    remote = str(manifest.get("version") or "?")
    log("● 远程版本：v%s（%d 个文件）" % (remote, len(items)))
    for note in (manifest.get("notes") or [])[:8]:
        log("   · %s" % note)

    if ver_tuple(remote) <= ver_tuple(local):
        log("= 已是最新（本地 v%s）" % local)
        return 0
    if only_check:
        log("✓ 有新版本 v%s，去掉 --check 即可升级" % remote)
        return 0

    # 1) 全部下到 tmp，任何一个失败就整体中止，不动现有代码
    tmp = os.path.join(root, "updates", "tmp")
    os.makedirs(tmp, exist_ok=True)
    downloaded = []
    for idx, (name, meta) in enumerate(items, start=1):
        target = target_path(root, name)      # 先校验文件名，再下载
        part = os.path.join(tmp, name + ".part")
        try:
            data = fetch(name, override)
        except Exception as e:
            log("✗ %s" % e)
            log("✗ 已中止，现有代码没有被改动。")
            return 1
        with open(part, "wb") as f:
            f.write(data)
        expect = (meta or {}).get("sha256") if isinstance(meta, dict) else None
        if expect and sha256_of(part).lower() != str(expect).lower():
            os.remove(part)
            log("✗ %s 校验失败：哈希不匹配（文件可能被截断）" % name)
            log("✗ 已中止，现有代码没有被改动。")
            return 1
        downloaded.append((name, part, target))
        log("   ↓ %-22s %8.1f KB  (%d/%d)" % (name, len(data) / 1024.0, idx, len(items)))

    # 2) 备份旧文件
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = os.path.join(root, "updates", "backup", stamp)
    os.makedirs(bdir, exist_ok=True)
    saved = []
    for name, _part, target in downloaded:
        if os.path.exists(target):
            shutil.copy2(target, os.path.join(bdir, name))
            saved.append(name)
    log("● 已备份 %d 个旧文件到 updates\\backup\\%s" % (len(saved), stamp))

    # 3) 替换
    for name, part, target in downloaded:
        shutil.move(part, target)
    log("● 已替换 %d 个文件" % len(downloaded))

    # 4) 体检，不过就回滚
    names = [n for n, _p, _t in downloaded]
    ok, problems = health_check(root, names, manifest.get("version"))
    if not ok:
        log("✗ 体检没通过，正在自动回滚…")
        for p in problems[:8]:
            log("   · %s" % p)
        for name in saved:
            try:
                shutil.copy2(os.path.join(bdir, name), target_path(root, name))
            except Exception as e:
                log("   回滚 %s 失败：%s" % (name, e))
        log("✗ 已回滚到升级前的状态。")
        return 1

    # 5) 记一笔，新版启动时会提示「已更新」
    try:
        state_path = os.path.join(root, "updates", "state.json")
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({
                "pending_restart": True,
                "installed_version": remote,
                "installed_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "backup_dir": os.path.relpath(bdir, root),
                "files": sorted(names),
            }, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    log("✓ 已升级到 v%s，静态体检通过" % remote)
    log("  备份：updates\\backup\\%s（出问题可用系统更新里的「回滚上一版」）" % stamp)
    log("  重启 MiniOS 后生效。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
