"""
MiniOS 系统更新模块
------------------------------------------------------------------
从 GitHub 仓库拉取 update.json，比对版本 -> 下载变更文件 -> 备份 -> 替换。
只允许覆盖白名单里的 .py 文件，且必须全部下载成功才动现有代码。

仓库侧需要放两个东西：
    update.json     版本清单（用 tools/make_update.py 生成）
    main_os.py 等    被更新的源文件

设计要点：
- 网络请求全部走标准库 urllib，带超时和重试（国内访问 GitHub 经常半路断）
- 下载先落 .part 临时文件，校验通过才 rename，避免半截文件覆盖源码
- 替换前把旧文件整份复制到 updates/backup/<时间戳>/
- 主程序重启后新代码才生效，所以更新完提示「重启生效」
"""

import ast
import datetime
import hashlib
import importlib.util
import re
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from minios_ui import UI_FONT, HoverButton
from tkinter import messagebox
import urllib.error
import urllib.request

# ---------------- 可配置 ----------------
DEFAULT_REPO = "pandajunjie/MiniOSLite"
LEGACY_REPOS = {"pandajunjie/minios", "pandajunjie/minioslite"}
DEFAULT_BRANCH = "main"
DEFAULT_BASE = "https://raw.githubusercontent.com/{repo}/{branch}/{name}"

MANIFEST_NAME = "update.json"
# 备份/临时/状态目录都锚在程序目录，不随启动目录变
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP_ROOT = os.path.join(BASE_DIR, "updates", "backup")
STATE_PATH = os.path.join(BASE_DIR, "updates", "state.json")

# 只允许下发程序目录下的 .py 文件（见 Installer._target）。
# 数据文件（installed_apps.json / settings.json / userdata.txt）永远不会被覆盖。
MAX_FILE_BYTES = 8 * 1024 * 1024      # 单文件 8MB 上限，够用且防止被塞大文件


def base_url(repo=DEFAULT_REPO, branch=DEFAULT_BRANCH):
    """测试时可以指向本地 http 服务，例如 http://127.0.0.1:8000/{name}"""
    override = os.environ.get("MINIOS_UPDATE_BASE")
    if override:
        return override
    # 这里要留着 {name} 给后面拼文件名，所以不能用 str.format
    return DEFAULT_BASE.replace("{repo}", repo).replace("{branch}", branch)


# 国内访问 raw.githubusercontent.com 经常 SSL 握手超时，所以准备多条通道。
# 顺序按实测可达性排：jsDelivr（按 commit 锁定，不会读到 CDN 旧缓存）→ 代理 → 官方 raw。
# {rev} 可以是分支名，也可以是某个 commit sha —— 后者用于回滚到任意历史版本。
JSDELIVR_BASE = "https://cdn.jsdelivr.net/gh/{repo}@{rev}/{name}"
PROXY_REV = "https://ghfast.top/https://raw.githubusercontent.com/{repo}/{rev}/{name}"
RAW_REV = "https://raw.githubusercontent.com/{repo}/{rev}/{name}"
# 只列“动过 update.json”的提交：每个发布版本都会改清单，
# 这样能跨过 v2.7 的大量中间提交，直接拿到 v2.6 / v2.5 等更早版本。
COMMITS_API = "https://api.github.com/repos/{repo}/commits?path=update.json&per_page={limit}&sha={branch}"
# 分支最新提交 sha 的免配额来源：Atom 提交流是普通网页资源，
# 不受 api.github.com「未登录 60 次/小时」的限制。
ATOM_REV = "https://github.com/{repo}/commits/{branch}.atom"

_NO_REV = object()   # 未解析过的哨兵


def ver_tuple(text):
    """把 'v2.0' / '2.1.3' 变成可比较的元组"""
    parts = []
    for p in str(text or "").strip().lstrip("vV").replace("_", ".").replace("-", ".").split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _mix_hex(c1, c2, t):
    """两个 #rrggbb 颜色按 t(0~1) 线性混合，给横幅画渐变用"""
    try:
        a = str(c1).lstrip("#")
        b = str(c2).lstrip("#")
        ra, ga, ba = int(a[0:2], 16), int(a[2:4], 16), int(a[4:6], 16)
        rb, gb, bb = int(b[0:2], 16), int(b[2:4], 16), int(b[4:6], 16)
        t = max(0.0, min(1.0, float(t)))
        return "#%02x%02x%02x" % (int(ra + (rb - ra) * t),
                                  int(ga + (gb - ga) * t),
                                  int(ba + (bb - ba) * t))
    except Exception:
        return c1


# 整活版文件名格式：minios_v67_67.py / minios_v68.py …（独立小程序，不是正式版）
_JOKE_FILE_RE = re.compile(r"^minios_v([0-9][0-9A-Za-z._-]*)\.py$", re.I)


def detect_joke_versions(root_dir):
    """主程序检测整活版：扫程序目录里所有 minios_v*.py（排除正式版 main_os.py）。

    返回 [{"filename", "path", "version", "tagline", "size", "mtime"}]，按版本号从新到旧；
    一个都没有就返回 []，更新界面据此决定要不要新开一个「整活版」列表。
    """
    out = []
    try:
        names = sorted(os.listdir(root_dir))
    except OSError:
        return out
    for name in names:
        m = _JOKE_FILE_RE.match(name)
        if not m:
            continue
        path = os.path.join(root_dir, name)
        if not os.path.isfile(path):
            continue
        ver = m.group(1).replace("_", ".")
        tagline = ""
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                head = f.read(6000)
            vm = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', head, re.M)
            if vm:
                ver = vm.group(1).strip()
            tm = re.search(r'^TAGLINE\s*=\s*["\']([^"\']+)["\']', head, re.M)
            if tm:
                tagline = tm.group(1).strip()
        except OSError:
            pass
        try:
            st = os.stat(path)
            size, mtime = st.st_size, st.st_mtime
        except OSError:
            size, mtime = 0, 0.0
        out.append({"filename": name, "path": path, "version": ver,
                    "tagline": tagline, "size": size, "mtime": mtime})
    out.sort(key=lambda e: ver_tuple(e["version"]), reverse=True)
    return out


def normalize_remote_jokes(manifest):
    """从 update.json 的 jokes 字段取远程整活版清单（过滤非法文件名）。

    没有这个字段 / 格式不对都返回 []，老清单照常能用。
    """
    out = []
    try:
        raw = manifest.get("jokes") if isinstance(manifest, dict) else None
        if not isinstance(raw, list):
            return out
        for e in raw:
            if not isinstance(e, dict):
                continue
            fn = str(e.get("filename") or "").strip()
            m = _JOKE_FILE_RE.match(fn)
            if not m or os.path.basename(fn) != fn:
                continue
            ver = str(e.get("version") or m.group(1).replace("_", ".")).strip()
            try:
                size = int(e.get("size") or 0)
            except Exception:
                size = 0
            out.append({
                "filename": fn,
                "version": ver,
                "tagline": str(e.get("tagline") or "").strip(),
                "size": size,
                "sha256": str(e.get("sha256") or "").strip(),
            })
    except Exception:
        return []
    out.sort(key=lambda e: ver_tuple(e["version"]), reverse=True)
    return out


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def current_version(root_dir):
    """当前版本优先从 main_os.py 里的 SYS_NAME 读，保证跟界面显示一致"""
    try:
        path = os.path.join(root_dir, "main_os.py")
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("SYS_NAME"):
                    text = line.split("=")[-1].strip().strip('"').strip("'")
                    token = text.split()[-1] if text.split() else text
                    return token.lstrip("vV")
    except Exception:
        pass
    return "2.0"


# ==================== 网络层 ====================

class Net:
    def __init__(self, repo=DEFAULT_REPO, branch=DEFAULT_BRANCH, timeout=12, retries=2):
        self.repo = repo
        self.branch = branch
        self.timeout = timeout
        self.retries = retries
        self.base = base_url(repo, branch)
        self.override = bool(os.environ.get("MINIOS_UPDATE_BASE"))
        self._rev = _NO_REV
        self.last_source = None      # 记录最后成功的通道，窗口里能显示

    # ---------- 通道选择 ----------
    def head_rev(self):
        """取分支最新 commit sha，只请求一次，不碰 api.github.com。

        以前这里打 /repos/../commits，未登录每小时只有 60 次配额，
        点几次「检查更新」就把额度烧光了，然后整个更新器报 403。
        现在改读 GitHub 的 Atom 提交流（就是个普通网页），没有配额限制；
        真取不到就返回 None，退回按分支名拉，行为跟以前一样。
        """
        if self._rev is not _NO_REV:
            return self._rev
        self._rev = None
        if self.override:
            return None
        try:
            req = urllib.request.Request(
                ATOM_REV.format(repo=self.repo, branch=self.branch),
                headers={"User-Agent": "MiniOS-Updater/1.0"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                text = resp.read(1 << 20).decode("utf-8", "ignore")
            m = re.search(r"/commit/([0-9a-f]{40})", text)
            if not m:
                m = re.search(r"Repository/\d+/([0-9a-f]{40})</id>", text)
            if m:
                self._rev = m.group(1)
        except Exception:
            pass
        return self._rev

    def urls_for(self, name, rev=None):
        """该文件的候选地址，按可达性排序。rev 给定时锁定到那个 commit。"""
        if self.override:
            base = self.base
            return [base.format(name=name) if "{name}" in base else base + name]
        tag = rev or self.head_rev() or self.branch
        return [
            JSDELIVR_BASE.format(repo=self.repo, rev=tag, name=name),
            PROXY_REV.format(repo=self.repo, rev=tag, name=name),
            RAW_REV.format(repo=self.repo, rev=tag, name=name),
        ]

    # ---------- 下载 ----------
    def get_bytes(self, name, rev=None):
        last = None
        for url in self.urls_for(name, rev):
            for attempt in range(self.retries + 1):
                try:
                    req = urllib.request.Request(
                        url,
                        headers={
                            "User-Agent": "MiniOS-Updater/1.0",
                            "Cache-Control": "no-cache",
                        },
                    )
                    with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                        data = resp.read(MAX_FILE_BYTES + 1)
                    if len(data) > MAX_FILE_BYTES:
                        raise ValueError(f"{name} 超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限")
                    self.last_source = url
                    return data
                except urllib.error.HTTPError as e:
                    last = e
                    if e.code in (401, 403, 404):
                        # 这个通道没有该文件，换下一条通道试试
                        last = RuntimeError(
                            f"{name} 返回 {e.code}：仓库不存在、未公开，或文件名写错（{url}）"
                        )
                        break
                    time.sleep(0.6 * (attempt + 1))
                except Exception as e:
                    last = e
                    time.sleep(0.6 * (attempt + 1))
        raise RuntimeError(f"下载 {name} 失败（已尝试所有通道）：{last}")

    def get_manifest(self):
        raw = self.get_bytes(MANIFEST_NAME)
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except Exception as e:
            raise RuntimeError(f"update.json 不是合法 JSON：{e}")
        if not isinstance(data.get("files"), (dict, list)):
            raise RuntimeError("update.json 里缺少 files 字段")
        return data


# ==================== 安装层 ====================

class Installer:
    """下载 -> 校验 -> 备份 -> 替换，全流程围绕 root_dir（默认程序目录）"""

    def __init__(self, root_dir):
        self.root = os.path.abspath(root_dir)
        # 注意：这里必须用相对片段再 join self.root，
        # 不能 join 上面那几个「锚在程序目录」的绝对常量 ——
        # os.path.join("D:\\x", "D:\\y\\z") 会直接丢掉第一个参数，
        # 结果就是不管传什么 root_dir，备份都写到真实程序目录去（踩过）。
        self.tmp = os.path.join(self.root, "updates", "tmp")
        self.backup_root = os.path.join(self.root, "updates", "backup")
        self.state_path = os.path.join(self.root, "updates", "state.json")

    def _target(self, name):
        """只放行程序目录下的 .py 文件和 CHANGELOG.md。

        以前这里比对写死的小名单，一改结构（比如把 main_os 拆成几个模块）
        旧客户端就会因为「清单里有不认识的文件」整次中止。改成规则校验后，
        以后怎么拆分模块都不用再改更新器。
        """
        if not isinstance(name, str) or not name.strip():
            raise RuntimeError("清单里的文件名不合法")
        if os.path.basename(name) != name:
            raise RuntimeError(f"文件名不能带路径：{name}")
        if name == "CHANGELOG.md":
            return os.path.join(self.root, name)
        if not name.endswith(".py") or name.startswith("_"):
            raise RuntimeError(f"只允许下发 .py 文件和 CHANGELOG.md：{name}")
        return os.path.join(self.root, name)

    def download_all(self, manifest, net, progress=None, rev=None):
        """先把所有文件下到 tmp，任何一个失败就整体中止（不动现有代码）。
        rev 给定时锁定到某个 commit（回滚历史版本用）。"""
        os.makedirs(self.tmp, exist_ok=True)
        files = manifest["files"]
        items = list(files.items()) if isinstance(files, dict) else [(f["name"], f) for f in files]
        results = []
        total = len(items)
        for idx, (name, meta) in enumerate(items, start=1):
            target = self._target(name)
            part = os.path.join(self.tmp, name + ".part")
            data = net.get_bytes(name, rev)
            with open(part, "wb") as f:
                f.write(data)

            expect = (meta or {}).get("sha256") if isinstance(meta, dict) else None
            if expect:
                got = sha256_of(part)
                if got.lower() != str(expect).lower():
                    os.remove(part)
                    raise RuntimeError(f"{name} 校验失败：哈希不匹配（文件可能被截断）")
            results.append((name, part, len(data), target))
            if progress:
                progress(idx, total, name, len(data))
        return results

    def backup(self, names):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        bdir = os.path.join(self.backup_root, stamp)
        os.makedirs(bdir, exist_ok=True)
        saved = []
        for name in names:
            src = self._target(name)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(bdir, name))
                saved.append(name)
        return bdir, saved

    def apply(self, downloaded):
        names = [n for n, _, _, _ in downloaded]
        bdir, saved = self.backup(names)
        for name, part, _, target in downloaded:
            shutil.move(part, target)
        return bdir, saved

    def write_state(self, manifest, backup_dir):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        # 备份目录通常在程序目录下，存相对路径便于整体搬迁；
        # 但万一不在同一个盘（relpath 会抛 ValueError），就老实存绝对路径。
        try:
            backup_ref = os.path.relpath(backup_dir, self.root)
        except ValueError:
            backup_ref = os.path.abspath(backup_dir)
        state = {
            "pending_restart": True,
            "installed_version": manifest.get("version", ""),
            "installed_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "backup_dir": backup_ref,
            "files": sorted(manifest["files"].keys()
                            if isinstance(manifest["files"], dict)
                            else [f["name"] for f in manifest["files"]]),
        }
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        return state

    def read_state(self):
        try:
            with open(self.state_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def latest_backup(self):
        if not os.path.isdir(self.backup_root):
            return None
        dirs = sorted(d for d in os.listdir(self.backup_root)
                      if os.path.isdir(os.path.join(self.backup_root, d)))
        return os.path.join(self.backup_root, dirs[-1]) if dirs else None

    def rollback(self):
        bdir = self.latest_backup()
        if not bdir:
            raise RuntimeError("没有找到任何备份，无法回滚")
        restored = []
        for name in sorted(os.listdir(bdir)):
            # 与 _target 同一套规则：恢复 .py 和 CHANGELOG.md
            if not ((name.endswith(".py") and not name.startswith("_")) or name == "CHANGELOG.md"):
                continue
            src = os.path.join(bdir, name)
            if not os.path.isfile(src):
                continue
            shutil.copy2(src, self._target(name))
            restored.append(name)
        if not restored:
            raise RuntimeError("最近那份备份里没有可恢复的文件")
        try:
            if os.path.exists(self.state_path):
                os.remove(self.state_path)
        except Exception:
            pass
        return restored, bdir


# ==================== 安装后体检 ====================

def health_check(root_dir, expect_version=None, only=None):
    """换完文件先做静态体检，确认「能启动」再宣布更新成功。

    真启动程序会弹窗、开窗口，不适合在更新流程里跑；但今天踩的坑
    （main_os.py 还在 import 已经被合并掉的 apps_weather）完全可以静态查出来：
    1. 清单里的 .py 能编译过（不扫用户自己放的同目录脚本）
    2. 每个 import 的模块要么在程序目录里有文件，要么标准库/三方能找得到
    3. 主程序里的版本号和清单里的 version 对得上

    only 给定时只检查这些文件；不传时优先按程序目录的 update.json 清单检查，
    避免 main_os_v23_broken.py 这类遗留文件把体检带偏。

    返回 (ok, problems)。
    """
    root = os.path.abspath(root_dir)
    problems = []
    if not os.path.isdir(root):
        return False, [f"程序目录不存在：{root}"]
    if only is None:
        try:
            with open(os.path.join(root, MANIFEST_NAME), encoding="utf-8") as f:
                _m = json.load(f)
            _files = _m.get("files")
            only = list(_files) if isinstance(_files, dict) else [x["name"] for x in (_files or [])]
        except Exception:
            only = None
    if only:
        names = sorted(n for n in only if str(n).endswith(".py")
                       and os.path.isfile(os.path.join(root, n)))
    else:
        names = sorted(f for f in os.listdir(root) if f.endswith(".py"))
    if "main_os.py" not in names:
        return False, ["程序目录里没有 main_os.py"]

    for name in names:
        path = os.path.join(root, name)
        try:
            with open(path, encoding="utf-8") as f:
                src = f.read()
        except Exception as e:
            problems.append(f"{name} 读不出来：{e}")
            continue
        try:
            compile(src, path, "exec")
        except SyntaxError as e:
            problems.append(f"{name} 语法错误：第 {e.lineno} 行 {e.msg}")
            continue
        try:
            tree = ast.parse(src)
        except Exception:
            problems.append(f"{name} 解析失败")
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
                    problems.append(f"{name} 引用了不存在的模块：{mod}")

    if expect_version:
        try:
            got = current_version(root)
        except Exception:
            got = None
        if got and ver_tuple(got) != ver_tuple(str(expect_version)):
            problems.append(f"版本号不一致：程序里是 {got}，清单写的是 {expect_version}")

    return (not problems), problems


def safe_install(installer, downloaded, manifest, log=None):
    """替换文件 -> 体检 -> 体检不过自动回滚。

    这是为了堵住「一改更新就炸」：以前替换完就宣告成功，程序其实是坏的，
    得等用户自己双击才发现启动不了。
    返回 (ok, backup_dir, saved, problems)。
    """
    bdir, saved = installer.apply(downloaded)
    files = manifest.get("files")
    only = list(files) if isinstance(files, dict) else [x["name"] for x in (files or [])]
    ok, problems = health_check(installer.root, manifest.get("version"), only=only)
    if not ok:
        if log:
            log("✗ 体检没通过，正在自动回滚…")
            for p in problems[:6]:
                log("   · " + p)
        try:
            installer.rollback()
        except Exception as e:
            if log:
                log(f"   回滚也失败了：{e}")
        return False, bdir, saved, problems
    installer.write_state(manifest, bdir)
    return True, bdir, saved, []


# ==================== 历史版本 ====================

class History:
    """把 GitHub 的发布提交当版本库：一个版本对应一个可回滚的 commit。

    只读取动过 update.json 的提交，跳过同一版本里的中间提交；
    不需要在仓库里额外建 versions/ 目录，按 sha 取文件就是那个版本的原始内容。
    """

    def __init__(self, repo=DEFAULT_REPO, branch=DEFAULT_BRANCH, limit=100, net=None,
                 cache_path=None):
        self.repo = repo
        self.branch = branch
        self.limit = max(1, min(int(limit or 100), 100))
        self.net = net or Net()
        self.cache_path = cache_path
        self._cache = None
        self._stamp = None
        self._stale = ""      # 拿到的是缓存时，记一句原因（限流/断网），界面上提示

    # ---------- 本地缓存 ----------
    # 一次列表只打 1 次 API（提交列表），再按 commit 并发读 update.json；
    # 未登录每小时只有 60 次 API，所以默认读缓存，只有点「刷新」才真去拉。
    def cached_at(self):
        if self._stamp is None:
            self._read_cache()
        return self._stamp

    def _read_cache(self):
        self._stamp = None
        if not self.cache_path or not os.path.isfile(self.cache_path):
            return None
        try:
            with open(self.cache_path, encoding="utf-8") as f:
                data = json.load(f)
            repo = str(data.get("repo") or "").lower()
            if repo not in LEGACY_REPOS or data.get("branch") != self.branch:
                return None
            entries = data.get("entries") or []
            if not isinstance(entries, list) or not entries:
                return None
            self._stamp = data.get("fetched_at")
            return entries
        except Exception:
            return None

    def _write_cache(self, entries):
        if not self.cache_path:
            return
        try:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump({"repo": self.repo, "branch": self.branch,
                           "fetched_at": stamp, "entries": entries},
                          f, ensure_ascii=False, indent=2)
            self._stamp = stamp
        except Exception:
            pass

    def _api(self, url, timeout=12):
        req = urllib.request.Request(url, headers={
            "User-Agent": "MiniOS-Updater/1.0",
            "Accept": "application/vnd.github+json",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read(1 << 20).decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise RuntimeError(
                    "GitHub 接口限流了（未登录状态下每小时 60 次）。"
                    "等十几分钟再点刷新，或先用「检查更新」就够了。")
            raise

    def _manifest_at(self, sha):
        """按 commit 直接读 update.json。

        依次尝试 jsDelivr、代理、官方 raw；每个通道只等 8 秒，
        避免某个通道卡住时整个“历史版本”窗口几分钟读不出来。
        """
        for url in self.net.urls_for(MANIFEST_NAME, rev=sha):
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "MiniOS-Updater/1.0",
                        "Cache-Control": "no-cache",
                    },
                )
                with urllib.request.urlopen(req, timeout=8) as r:
                    return json.loads(r.read(1 << 20).decode("utf-8-sig"))
            except Exception:
                continue
        return None

    @staticmethod
    def _dedupe(entries):
        """同一版本号只保留最新的一条提交。

        以前按“版本号 + 文件哈希”去重，结果是 v2.7 的每个中间提交
        都占一行，历史版本窗口看起来像十来个 v2.7。现在改成按版本号
        去重：同一个版本号只取最前面（最新）的 commit，中间提交不单列。
        """
        unique, seen = [], set()
        for e in entries:
            version = str(e.get("version") or "").strip()
            if not version:
                continue
            key = version.lower().lstrip("v")
            if key in seen:
                continue
            seen.add(key)
            unique.append(e)
        return unique

    def entries(self, force=False):
        """返回 [{'sha','short','date','message','version','files','notes'}]，新的在前

        默认先看本地缓存；force=True 才真的去打 GitHub 接口并把结果写回缓存。
        """
        if not force:
            if self._cache is not None:
                return self._cache
            cached = self._read_cache()
            if cached:
                self._cache = self._dedupe(cached)
                return self._cache
        try:
            commits = self._api(COMMITS_API.format(
                repo=self.repo, limit=self.limit, branch=self.branch))
        except Exception as e:
            # 限流/断网时不要整屏报错：有缓存就先用缓存，只提示一句
            cached = self._dedupe(self._read_cache() or [])
            if cached:
                self._stale = str(e)
                self._cache = cached
                return self._cache
            raise
        self._stale = ""
        if isinstance(commits, dict):
            commits = [commits]
        commits = [c for c in commits if c.get("sha")]
        # 12 个 commit 串行拉 update.json，遇到 raw 超时就要等好几分钟；
        # 这里并发 6 路，顺序不变，最慢也就一两个通道的超时时间。
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=6) as pool:
            manifests = list(pool.map(lambda c: self._manifest_at(c["sha"]), commits))
        out = []
        for c, m in zip(commits, manifests):
            sha = c["sha"]
            if not (m and isinstance(m.get("files"), dict) and "main_os.py" in m["files"]):
                # 没有 update.json 的 commit 连每个文件的哈希都没有，
                # 回滚过去无法校验，不当版本点（以前还会去列目录，白烧配额）。
                continue
            out.append({
                "sha": sha,
                "short": sha[:8],
                "date": (c.get("commit", {}).get("committer", {}) or {}).get("date", ""),
                "message": ((c.get("commit", {}) or {}).get("message") or "").splitlines()[0][:60],
                "version": m.get("version"),
                "files": m["files"],
                "notes": m.get("notes") or [],
            })
        out = self._dedupe(out)
        self._cache = out
        if out:
            self._write_cache(out)
        return out

    def restore(self, entry, installer, net=None, progress=None):
        """把程序换成 entry 这个版本的内容"""
        net = net or self.net
        manifest = {"version": entry.get("version") or entry["short"], "files": entry["files"]}
        got = installer.download_all(manifest, net, progress, rev=entry["sha"])
        ok, bdir, saved, problems = safe_install(installer, got, manifest)
        if not ok:
            raise RuntimeError("这个版本没通过体检，已自动回滚：" + "；".join(problems[:3]))
        return bdir, saved


# ==================== 界面层 ====================

class _MiniScroll(tk.Canvas):
    """细窄的暗色滚动条（tk.Scrollbar 在 Windows 上白底灰块，跟暗色主题不搭）"""

    def __init__(self, master, target, track="#16213e", thumb="#2b3a55"):
        super().__init__(master, width=10, highlightthickness=0, bd=0,
                         bg=track, cursor="hand2")
        self.target = target
        self._track = track
        self._thumb = thumb
        self._lo, self._hi = 0.0, 1.0
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._jump)
        self.bind("<B1-Motion>", self._jump)
        self._draw()

    def set(self, lo, hi):
        try:
            self._lo, self._hi = float(lo), float(hi)
        except (TypeError, ValueError):
            self._lo, self._hi = 0.0, 1.0
        self._draw()

    def _draw(self):
        try:
            self.delete("all")
            w = self.winfo_width() or 10
            h = self.winfo_height() or 1
            self.create_rectangle(3, 2, w - 3, h - 2, fill=self._track, outline="")
            lo = max(0.0, min(1.0, self._lo))
            hi = max(lo, min(1.0, self._hi))
            if hi - lo >= 0.999:
                return
            y0 = 2 + int((h - 4) * lo)
            y1 = max(y0 + 16, 2 + int((h - 4) * hi))
            self.create_rectangle(3, y0, w - 3, min(h - 2, y1),
                                  fill=self._thumb, outline="")
        except tk.TclError:
            pass

    def _jump(self, event):
        try:
            h = max(1, self.winfo_height())
            span = max(0.02, self._hi - self._lo)
            frac = max(0.0, min(1.0, event.y / h - span / 2.0))
            self.target.yview_moveto(frac)
        except tk.TclError:
            pass


class UpdateWindow:
    def __init__(self, main_app):
        from main_os import Theme
        self.T = Theme
        self.main_app = main_app
        self.root_dir = os.path.dirname(os.path.abspath(
            __import__("main_os").__file__))
        self.installer = Installer(self.root_dir)
        self.net = Net()
        self.q = queue.Queue()
        self.manifest = None
        self.busy = False
        self._bar_frac = 0.0
        self.joke_lb = None
        self.joke_dl_btn = None
        self.joke_skip_btn = None
        self.joke_remote_lb = None
        self._joke_skip = False
        self._remote_shown = []
        self._ui_ready = False
        # 本地有就直接列出来启动；没有也照样显示整活版面板，等检查更新拿到远程清单后可选择下载
        self.jokes = detect_joke_versions(self.root_dir)
        self.remote_jokes = []

        win = main_app.register_window(tk.Toplevel(main_app.root))
        self.win = win
        win.title("🔄 系统更新")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        # ---------- 顶部渐变横幅 ----------
        self.header = tk.Canvas(win, height=94, bg=Theme.BG_CARD,
                                highlightthickness=0)
        self.header.pack(fill=tk.X)
        self.header.bind("<Configure>", self._draw_header)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=18, pady=(12, 10))

        # ---------- 版本对比卡片 ----------
        ver_row = tk.Frame(body, bg=Theme.BG_MAIN)
        ver_row.pack(fill=tk.X)
        ver_row.grid_columnconfigure(0, weight=1, uniform="ver")
        ver_row.grid_columnconfigure(2, weight=1, uniform="ver")
        self.cur_var = tk.StringVar(value=current_version(self.root_dir))
        self.new_var = tk.StringVar(value="--")
        self._ver_card(ver_row, 0, "📍 当前版本", self.cur_var,
                       Theme.TEXT, "本地已安装")
        tk.Label(ver_row, text="➜", font=(UI_FONT, 18, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).grid(row=0, column=1, padx=8)
        self._ver_card(ver_row, 2, "☁ 远程版本", self.new_var,
                       Theme.ACCENT, "GitHub main 分支")

        # ---------- 更新日志 ----------
        log_head = tk.Frame(body, bg=Theme.BG_MAIN)
        log_head.pack(fill=tk.X, pady=(10, 5))
        tk.Label(log_head, text="📝 更新日志", font=(UI_FONT, 10, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(side=tk.LEFT)
        self.badge_var = tk.StringVar(value="等待检查")
        self.badge = tk.Label(log_head, textvariable=self.badge_var,
                              font=(UI_FONT, 8, "bold"), bg=Theme.BG_CARD,
                              fg=Theme.TEXT_DIM, padx=10, pady=3)
        self.badge.pack(side=tk.RIGHT)

        text_box = tk.Frame(body, bg=Theme.BG_PANEL, highlightthickness=1,
                            highlightbackground=Theme.BORDER)
        text_box.pack(fill=tk.BOTH, expand=True)
        self.log = tk.Text(text_box, height=6, bg=Theme.BG_PANEL,
                           fg=Theme.TEXT, bd=0, relief=tk.FLAT,
                           font=(UI_FONT, 9), wrap="word",
                           insertbackground=Theme.TEXT, padx=10, pady=8,
                           spacing1=2, spacing3=2,
                           selectbackground=Theme.BG_HOVER)
        sb = _MiniScroll(text_box, self.log, track=Theme.BG_MAIN,
                         thumb=Theme.BORDER)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 2), pady=4)
        self.log.tag_configure("ok", foreground=Theme.BTN_SUCCESS)
        self.log.tag_configure("err", foreground=Theme.BTN_DANGER)
        self.log.tag_configure("info", foreground=Theme.ACCENT)
        self.log.tag_configure("dim", foreground=Theme.TEXT_DIM)
        self.log.insert("1.0", "点「检查更新」开始，也可以等它自己查。\n", "dim")
        self.log.configure(state="disabled")

        # ---------- 进度条 ----------
        self.bar = tk.Canvas(body, height=14, bg=Theme.BG_MAIN,
                             highlightthickness=0)
        self.bar.pack(fill=tk.X, pady=(10, 5))
        self.bar_track = self.bar.create_rectangle(0, 2, 10, 12,
                                                   fill=Theme.BG_PANEL,
                                                   outline=Theme.BORDER)
        self.bar_fill = self.bar.create_rectangle(1, 4, 1, 10,
                                                  fill=Theme.ACCENT, outline="")
        self.bar.bind("<Configure>", lambda e: self._redraw_bar())

        st_row = tk.Frame(body, bg=Theme.BG_MAIN)
        st_row.pack(fill=tk.X)
        self.status = tk.StringVar(value="就绪")
        tk.Label(st_row, textvariable=self.status, font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=self.T.TEXT_DIM,
                 anchor="w").pack(side=tk.LEFT)
        self.pct_var = tk.StringVar(value="0%")
        tk.Label(st_row, textvariable=self.pct_var, font=("Consolas", 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.ACCENT,
                 anchor="e").pack(side=tk.RIGHT)

        # ---------- 整活版面板（始终显示：本地没有也能自己选下载 / 不下载） ----------
        self._build_joke_panel(body)

        # ---------- 按钮 ----------
        bar_row = tk.Frame(body, bg=Theme.BG_MAIN)
        bar_row.pack(fill=tk.X, pady=(10, 0))
        for c in range(5):
            bar_row.grid_columnconfigure(c, weight=1, uniform="btns")
        self.check_btn = self._btn(bar_row, "🔍 检查更新", self.check, Theme.BTN_PRIMARY)
        self.check_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.apply_btn = self._btn(bar_row, "⬇ 下载并安装", self.apply, Theme.BTN_SUCCESS)
        self.apply_btn.grid(row=0, column=1, sticky="ew", padx=4)
        self.apply_btn.config(state=tk.DISABLED)
        self._btn(bar_row, "↩ 回滚上一版", self.rollback, Theme.BTN_WARNING).grid(
            row=0, column=2, sticky="ew", padx=4)
        self._btn(bar_row, "📚 历史版本",
                  lambda: open_versions(self.main_app), Theme.BTN_PURPLE).grid(
            row=0, column=3, sticky="ew", padx=4)
        self._btn(bar_row, "关闭", lambda: win._on_close(), Theme.BTN_DANGER).grid(
            row=0, column=4, sticky="ew", padx=(4, 0))

        tk.Label(body, text=f"源：{self.net.base.split('{')[0]}...（仓库 {self.net.repo}）",
                 font=(UI_FONT, 8), bg=Theme.BG_MAIN,
                 fg=self.T.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(8, 0))

        # 启动时把上一次更新结果读出来
        state = self.installer.read_state()
        if state.get("pending_restart"):
            self._write(f"⏳ 上次更新到 v{state.get('installed_version', '?')}，"
                        f"备份在 {state.get('backup_dir', 'updates/backup')}，重启后生效。")

        # 按内容自适应窗口高度：不同主题/字体下都不会把按钮挤出窗口底边
        try:
            win.update_idletasks()
            need_h = max(480, min(850, win.winfo_reqheight()))
            win.geometry(f"700x{need_h}")
        except Exception:
            win.geometry("700x776")
        self._ui_ready = True

        self.win.after(80, self._pump)
        # 打开就自动查一次：新版的检查只读 Atom + update.json 直链，不烧 API 配额，
        # 「远程版本」不必等用户先点一下才显示。
        self.win.after(200, self.check)

    # ---- 外观 ----
    def _draw_header(self, _=None):
        """渐变横幅：标题 + 副标题 + 右侧环形装饰 + 仓库名"""
        cv = self.header
        try:
            w = cv.winfo_width() or 700
        except tk.TclError:
            return
        h = 94
        T = self.T
        cv.delete("all")
        steps = 56
        for i in range(steps):
            col = _mix_hex(T.BG_CARD, T.BG_MAIN, i / (steps - 1))
            x0 = int(w * i / steps)
            x1 = int(w * (i + 1) / steps) + 1
            cv.create_rectangle(x0, 0, x1, h, fill=col, outline="")
        cx, cy = w - 96, h // 2
        cv.create_oval(cx - 40, cy - 40, cx + 40, cy + 40,
                       outline=T.ACCENT, width=2)
        cv.create_oval(cx - 28, cy - 28, cx + 28, cy + 28,
                       outline=T.BTN_PURPLE, width=2)
        cv.create_text(cx, cy, text="🔄", font=(UI_FONT, 24))
        cv.create_text(22, 30, anchor="w", text="🔄 系统更新",
                       font=(UI_FONT, 18, "bold"), fill=T.TEXT)
        cv.create_text(22, 63, anchor="w",
                       text="从 GitHub 拉取最新代码 · MiniOS Lite 自动更新",
                       font=(UI_FONT, 9), fill=T.TEXT_DIM)

    def _ver_card(self, parent, col, title, var, color, sub):
        """版本对比卡片：小标题 + 大号版本号 + 说明"""
        T = self.T
        card = tk.Frame(parent, bg=T.BG_PANEL, highlightthickness=1,
                        highlightbackground=T.BORDER, padx=16, pady=10)
        card.grid(row=0, column=col, sticky="ew")
        tk.Label(card, text=title, font=(UI_FONT, 9), bg=T.BG_PANEL,
                 fg=T.TEXT_DIM, anchor="w").pack(fill=tk.X)
        tk.Label(card, textvariable=var, font=("Consolas", 24, "bold"),
                 bg=T.BG_PANEL, fg=color, anchor="w").pack(fill=tk.X, pady=(2, 0))
        tk.Label(card, text=sub, font=(UI_FONT, 8), bg=T.BG_PANEL,
                 fg=T.TEXT_DIM, anchor="w").pack(fill=tk.X)
        return card

    def _build_joke_panel(self, parent):
        """整活版面板：本地有就列出启动；本地没有也显示，等检查更新后可自己选择下载 / 不下载"""
        T = self.T
        self.joke_card = tk.Frame(parent, bg=T.BG_PANEL, highlightthickness=1,
                                  highlightbackground=T.BTN_PURPLE, padx=12, pady=8)
        self.joke_card.pack(fill=tk.X, pady=(10, 0))
        top = tk.Frame(self.joke_card, bg=T.BG_PANEL)
        top.pack(fill=tk.X)
        self.joke_title = tk.Label(top, text="🎪 整活版（可选）",
                                   font=(UI_FONT, 10, "bold"),
                                   bg=T.BG_PANEL, fg=T.GOLD)
        self.joke_title.pack(side=tk.LEFT)
        self.joke_note = tk.Label(top, text="非正式版 · 和正式版互不影响",
                                  font=(UI_FONT, 8), bg=T.BG_PANEL,
                                  fg=T.TEXT_DIM)
        self.joke_note.pack(side=tk.RIGHT)
        self.joke_body = tk.Frame(self.joke_card, bg=T.BG_PANEL)
        self.joke_body.pack(fill=tk.X, pady=(6, 0))
        self._render_joke_card()

    def _fit_height(self):
        if not getattr(self, "_ui_ready", False):
            return
        try:
            self.win.update_idletasks()
            need_h = max(480, min(850, self.win.winfo_reqheight()))
            self.win.geometry(f"700x{need_h}")
        except Exception:
            pass

    def _render_joke_card(self):
        """按当前状态刷新整活版卡片：本地已有 / 远程可选 / 已选暂不下载 / 离线待检查"""
        T = self.T
        try:
            for w in self.joke_body.winfo_children():
                w.destroy()
        except Exception:
            pass
        self.joke_lb = None
        self.joke_dl_btn = None
        self.joke_skip_btn = None
        self.joke_remote_lb = None
        self._remote_shown = []
        body = self.joke_body

        local = list(self.jokes or [])
        local_names = {e["filename"] for e in local}
        remote = [r for r in (self.remote_jokes or [])
                  if r["filename"] not in local_names]

        # ---- 情况 1：本地已有整活版 → 直接列表 + 启动 ----
        if local:
            self.joke_title.config(text="🎪 检测到整活版")
            self.joke_note.config(text=f"单独列表 · 共 {len(local)} 个 · 非正式版")
            lb_box = tk.Frame(body, bg=T.BG_CARD, highlightthickness=1,
                              highlightbackground=T.BORDER)
            lb_box.pack(fill=tk.X, pady=(0, 6))
            self.joke_lb = tk.Listbox(lb_box, height=min(3, len(local)),
                                      bg=T.BG_CARD, fg=T.TEXT,
                                      selectbackground=T.BG_HOVER,
                                      selectforeground=T.TEXT, bd=0,
                                      relief=tk.FLAT, font=(UI_FONT, 9),
                                      activestyle="none", highlightthickness=0,
                                      exportselection=False)
            self.joke_lb.pack(side=tk.LEFT, fill=tk.X, expand=True,
                              padx=(8, 0), pady=4)
            if len(local) > 3:
                jsb = _MiniScroll(lb_box, self.joke_lb, track=T.BG_CARD,
                                  thumb=T.BORDER)
                self.joke_lb.configure(yscrollcommand=jsb.set)
                jsb.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 2), pady=4)
            for e in local:
                self.joke_lb.insert(tk.END, self._joke_line(e))
            self.joke_lb.selection_set(0)
            self.joke_lb.bind("<Double-Button-1>", lambda ev: self.launch_joke())
            foot = tk.Frame(body, bg=T.BG_PANEL)
            foot.pack(fill=tk.X)
            tk.Label(foot, text="启动前自动备份原版 · 互不影响 · 双击启动",
                     font=(UI_FONT, 8), bg=T.BG_PANEL,
                     fg=T.TEXT_DIM).pack(side=tk.LEFT)
            HoverButton(foot, text="🚀 启动整活版", command=self.launch_joke,
                        color=T.BTN_PURPLE, fg="#ffffff",
                        font=(UI_FONT, 9, "bold"), padx=10,
                        pady=3).pack(side=tk.RIGHT)
            if remote:
                r = remote[0]
                HoverButton(foot, text=f"⬇ 下载 v{r['version']}",
                            command=lambda rr=r: self.download_joke(rr),
                            color=T.BTN_SUCCESS, fg="#ffffff",
                            font=(UI_FONT, 9, "bold"), padx=8,
                            pady=3).pack(side=tk.RIGHT, padx=(0, 6))

        # ---- 情况 2：本地没有、远程有 → 让用户自己选下载或不下载 ----
        elif remote:
            if self._joke_skip:
                self.joke_title.config(text="🎪 整活版（可选）")
                self.joke_note.config(text="已跳过 · 不影响正式版")
                row = tk.Frame(body, bg=T.BG_PANEL)
                row.pack(fill=tk.X)
                tk.Label(row, text="已选择暂不下载整活版；以后想玩了随时可以再下载。",
                         font=(UI_FONT, 9), bg=T.BG_PANEL,
                         fg=T.TEXT_DIM).pack(side=tk.LEFT)
                HoverButton(row, text="重新选择", command=self._joke_reselect,
                            color=T.BTN_DEFAULT, fg="#ffffff",
                            font=(UI_FONT, 9, "bold"), padx=10,
                            pady=3).pack(side=tk.RIGHT)
            else:
                self.joke_title.config(text="🎪 整活版（可选下载）")
                self.joke_note.config(text=f"远程提供 {len(remote)} 个 · 非正式版")
                self._remote_shown = remote
                lb_box = tk.Frame(body, bg=T.BG_CARD, highlightthickness=1,
                                  highlightbackground=T.BORDER)
                lb_box.pack(fill=tk.X, pady=(0, 6))
                self.joke_remote_lb = tk.Listbox(
                    lb_box, height=min(3, len(remote)),
                    bg=T.BG_CARD, fg=T.TEXT,
                    selectbackground=T.BG_HOVER,
                    selectforeground=T.TEXT, bd=0,
                    relief=tk.FLAT, font=(UI_FONT, 9),
                    activestyle="none", highlightthickness=0,
                    exportselection=False)
                self.joke_remote_lb.pack(side=tk.LEFT, fill=tk.X, expand=True,
                                         padx=(8, 0), pady=4)
                for e in remote:
                    self.joke_remote_lb.insert(tk.END, self._joke_remote_line(e))
                self.joke_remote_lb.selection_set(0)
                self.joke_remote_lb.bind("<Double-Button-1>",
                                         lambda ev: self.download_joke())
                foot = tk.Frame(body, bg=T.BG_PANEL)
                foot.pack(fill=tk.X)
                tk.Label(foot, text="可选下载：不下载不影响正式版更新 · 启动前自动备份原版",
                         font=(UI_FONT, 8), bg=T.BG_PANEL,
                         fg=T.TEXT_DIM).pack(side=tk.LEFT)
                self.joke_dl_btn = HoverButton(
                    foot, text="⬇ 下载整活版", command=self.download_joke,
                    color=T.BTN_PURPLE, fg="#ffffff",
                    font=(UI_FONT, 9, "bold"), padx=10, pady=3)
                self.joke_dl_btn.pack(side=tk.RIGHT)
                self.joke_skip_btn = HoverButton(
                    foot, text="暂不下载", command=self._joke_skip_download,
                    color=T.BTN_DEFAULT, fg="#ffffff",
                    font=(UI_FONT, 9), padx=8, pady=3)
                self.joke_skip_btn.pack(side=tk.RIGHT, padx=(0, 6))

        # ---- 情况 3：本地没有、还没拿到远程清单（还没检查 / 离线 / 旧清单） ----
        else:
            self.joke_title.config(text="🎪 整活版（可选）")
            self.joke_note.config(text="本地没有 · 联网检查后可选择下载")
            tk.Label(body, text="本地没有检测到整活版。点「检查更新」拉取远程清单后，"
                                "可以在这里自己选择下载或不下载（不影响正式版更新）。",
                     font=(UI_FONT, 9), bg=T.BG_PANEL, fg=T.TEXT_DIM,
                     justify="left", wraplength=620).pack(anchor="w")

        self._fit_height()

    def _joke_reselect(self):
        self._joke_skip = False
        self._render_joke_card()

    def _joke_skip_download(self):
        self._joke_skip = True
        self._render_joke_card()
        self._write("   · 已跳过整活版下载（不影响正式版更新；随时可以回来重新选择）")
        self._st("已跳过整活版")

    @staticmethod
    def _joke_remote_line(e):
        tag = f" · {e['tagline']}" if e.get("tagline") else ""
        size = f"{e['size'] / 1024.0:.0f} KB" if e.get("size") else "大小未知"
        return (f"  🎪 MiniOS Lite v{e['version']}{tag}{'  —  '}{e['filename']}"
                f"  ({size} · 未下载)")

    @staticmethod
    def _joke_line(e):
        tag = f" · {e['tagline']}" if e.get("tagline") else ""
        return (f"  🎪 MiniOS Lite v{e['version']}{tag}{'  —  '}{e['filename']}"
                f"  ({e['size'] / 1024.0:.0f} KB)")

    def download_joke(self, entry=None):
        """下载远程选中的整活版（只下载这一个文件，可选、不覆盖正式版、不覆盖已有同名文件）"""
        if self.busy:
            return
        if entry is None:
            idx = 0
            try:
                sel = self.joke_remote_lb.curselection() if self.joke_remote_lb else ()
                if sel:
                    idx = sel[0]
            except tk.TclError:
                idx = 0
            pool = self._remote_shown or []
            if not pool:
                return
            entry = pool[max(0, min(len(pool) - 1, idx))]
        try:
            fn = str(entry.get("filename") or "")
            if not _JOKE_FILE_RE.match(fn) or os.path.basename(fn) != fn:
                raise RuntimeError("整活版文件名不合法")
            ver = entry.get("version") or fn
            target = os.path.join(self.root_dir, fn)
            if os.path.exists(target):
                self.jokes = detect_joke_versions(self.root_dir)
                self._render_joke_card()
                return
        except Exception as ex:
            self._write("✗ " + str(ex))
            return
        self._write(f"● 正在下载整活版 v{ver}（{fn}）...")
        self._st("下载整活版…")
        self._set_badge("下载整活版…", "info")

        def work():
            try:
                net = Net(timeout=15, retries=2)
                data = net.get_bytes(fn)
                expect = entry.get("sha256") or ""
                if expect:
                    got = hashlib.sha256(data).hexdigest().lower()
                    if got != str(expect).lower():
                        raise RuntimeError("校验失败：哈希不匹配（文件可能被截断）")
                try:
                    compile(data.decode("utf-8-sig"), fn, "exec")
                except Exception as ex:
                    raise RuntimeError(f"下载到的文件不是有效的 Python 脚本：{ex}")
                if os.path.exists(target):
                    raise RuntimeError("本地已有同名整活版，未覆盖")
                part = target + ".part"
                with open(part, "wb") as f:
                    f.write(data)
                os.replace(part, target)
                self.q.put(("jokes_changed", fn))
                self._log(f"✓ 整活版 v{ver} 已下载到 {fn}（{len(data) / 1024.0:.1f} KB）")
                self._log("   点「🚀 启动整活版」即可运行；启动前会自动备份原版，"
                          "不下载也完全不影响正式版。")
                self._st("整活版已就绪")
                self.q.put(("badge", (f"整活版 v{ver} 已就绪", "ok")))
            except Exception as ex:
                self._log("✗ 整活版下载失败：" + str(ex))
                self._st("整活版下载失败")
                self.q.put(("badge", ("整活版下载失败", "err")))

        self._run(work)

    def launch_joke(self):
        """启动选中的整活版（独立进程，不动正式版）"""
        if not self.jokes:
            return
        e = self.jokes[0]
        try:
            sel = self.joke_lb.curselection() if self.joke_lb else ()
        except tk.TclError:
            sel = ()
        if sel:
            e = self.jokes[sel[0]]
        path = e["path"]
        if not os.path.isfile(path):
            messagebox.showerror("启动整活版", f"找不到文件：\n{path}",
                                 parent=self.win)
            self._set_badge("整活版文件不存在", "err")
            return
        try:
            subprocess.Popen([sys.executable, path], cwd=self.root_dir)
        except Exception as ex:
            messagebox.showerror("启动整活版", f"启动失败：\n{ex}",
                                 parent=self.win)
            self._set_badge("整活版启动失败", "err")
            return
        self._write(f"🎪 已启动整活版 v{e['version']}（{e['filename']}），它会先自动备份原版。")
        self._st(f"已启动整活版 v{e['version']}")
        self._set_badge(f"已启动整活版 v{e['version']}", "info")

    def _set_badge(self, text, tone="dim"):
        col = {"new": self.T.GOLD, "ok": self.T.BTN_SUCCESS,
               "dim": self.T.TEXT_DIM, "err": self.T.BTN_DANGER,
               "info": self.T.ACCENT}.get(tone, self.T.ACCENT)
        try:
            self.badge.configure(fg=col)
            self.badge_var.set(text)
        except Exception:
            pass

    def _redraw_bar(self):
        try:
            w = max(1, self.bar.winfo_width())
            self.bar.coords(self.bar_track, 0, 2, w, 12)
            frac = max(0.0, min(1.0, self._bar_frac))
            self.bar.coords(self.bar_fill, 1, 4, max(1, int(w * frac)), 10)
        except tk.TclError:
            pass

    # ---- 小部件 ----
    def _ver_row(self, parent, label, var, color):
        # 兼容旧接口：一行「标签 + 版本号」
        row = tk.Frame(parent, bg=self.T.BG_PANEL)
        row.pack(fill=tk.X, padx=14, pady=6)
        tk.Label(row, text=label, font=(UI_FONT, 9),
                 bg=self.T.BG_PANEL, fg=self.T.TEXT_DIM, width=8,
                 anchor="w").pack(side=tk.LEFT)
        tk.Label(row, textvariable=var, font=("Consolas", 13, "bold"),
                 bg=self.T.BG_PANEL, fg=color, anchor="w").pack(side=tk.LEFT)

    def _btn(self, parent, text, cmd, color, width=None):
        # width 不写死：以前按「字符数」填 9/10，中文一个字实际占两个字符宽，
        # 「下载并安装」就被按钮边缘切掉半截。交给 Tk 按文字自适应，再配合
        # 外层 grid 的等权列，整排按钮一眼齐平，也不会再切字。
        b = HoverButton(parent, text=text, command=cmd, color=color,
                        fg="#ffffff", font=(UI_FONT, 10, "bold"),
                        padx=10, pady=6)
        if width:
            b.configure(width=width)
        return b

    def _write(self, text, newline=True):
        tag = None
        s = text.lstrip()
        if s.startswith("✓") or s.startswith("⏳"):
            tag = "ok"
        elif s.startswith("✗"):
            tag = "err"
        elif s.startswith("●") or s.startswith("🎪"):
            tag = "info"
        elif s.startswith("   ") or s.startswith("=") or s.startswith("点「"):
            tag = "dim"
        self.log.configure(state="normal")
        self.log.insert("end", text + ("\n" if newline else ""), tag or ())
        self.log.see("end")
        self.log.configure(state="disabled")

    def _progress(self, frac):
        self._bar_frac = max(0.0, min(1.0, frac))
        self._redraw_bar()
        try:
            self.pct_var.set(f"{int(round(self._bar_frac * 100))}%")
        except Exception:
            pass

    def _alive(self):
        try:
            return bool(self.win.winfo_exists())
        except Exception:
            return False

    # ---- 后台任务 ----
    def _run(self, fn):
        if self.busy:
            return
        self.busy = True
        self._set_buttons(False)

        def wrapper():
            try:
                fn()
            except Exception as e:
                self.q.put(("error", str(e)))
            finally:
                self.q.put(("idle", None))

        threading.Thread(target=wrapper, daemon=True).start()

    def _set_buttons(self, enable):
        state = tk.NORMAL if enable else tk.DISABLED
        self.check_btn.config(state=state)
        for b in (getattr(self, "joke_dl_btn", None),
                  getattr(self, "joke_skip_btn", None)):
            if b is not None:
                try:
                    b.config(state=state)
                except Exception:
                    pass
        if not enable:
            self.apply_btn.config(state=tk.DISABLED)
        elif self.manifest and self._has_new():
            self.apply_btn.config(state=tk.NORMAL)

    def _has_new(self):
        try:
            return ver_tuple(self.manifest.get("version")) > ver_tuple(current_version(self.root_dir))
        except Exception:
            return False

    def _pump(self):
        if not self._alive():
            return
        while True:
            try:
                kind, payload = self.q.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self._write(payload)
            elif kind == "status":
                self.status.set(payload)
            elif kind == "progress":
                self._progress(payload)
            elif kind == "manifest":
                self.manifest = payload
                self.new_var.set(payload.get("version", "?"))
                self.remote_jokes = normalize_remote_jokes(payload)
                self._render_joke_card()
            elif kind == "jokes_changed":
                self.jokes = detect_joke_versions(self.root_dir)
                self._joke_skip = False
                self._render_joke_card()
            elif kind == "badge":
                text, tone = payload
                self._set_badge(text, tone)
            elif kind == "error":
                self._write("✗ " + payload)
                self.status.set("失败")
                self._set_badge("检查失败", "err")
                self._progress(0)
            elif kind == "idle":
                self.busy = False
                self._set_buttons(True)
        self.win.after(80, self._pump)

    def _log(self, text):
        self.q.put(("log", text))

    def _st(self, text):
        self.q.put(("status", text))

    def _pg(self, frac):
        self.q.put(("progress", frac))

    # ---- 动作 ----
    def check(self):
        self.manifest = None
        self._set_badge("检查中…", "dim")
        self._write("● 正在读取 update.json ...")

        def work():
            self._st("连接中…")
            m = self.net.get_manifest()
            self.q.put(("manifest", m))
            local = current_version(self.root_dir)
            remote = m.get("version", "?")
            if ver_tuple(remote) > ver_tuple(local):
                files = m["files"]
                n = len(files) if hasattr(files, "__len__") else 0
                self._log(f"✓ 发现新版本 {remote}（本地 {local}），共 {n} 个文件")
                for note in (m.get("notes") or [])[:6]:
                    self._log(f"   · {note}")
                self._st(f"有新版本 {remote}")
                self.q.put(("badge", (f"发现新版本 v{remote}", "new")))
            elif ver_tuple(remote) == ver_tuple(local):
                self._log(f"= 已是最新（{local}）")
                self._st("已是最新")
                self._pg(1)
                self.q.put(("badge", ("已是最新", "ok")))
            else:
                self._log(f"本地 {local} 比远程 {remote} 还新，不处理")
                self._st("本地版本更新")
                self._pg(1)
                self.q.put(("badge", ("本地版本更新", "dim")))

        # 检查完成后，idle 分支会按结果自动放开「下载并安装」
        self._run(work)

    def apply(self):
        if not self.manifest:
            return
        if not self._has_new():
            return
        self._write("● 开始下载…")

        def work():
            net = Net(timeout=15, retries=2)

            def progress(i, total, name, size):
                size_txt = f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B"
                self._log(f"   ↓ {name}  {size_txt}  ({i}/{total})")
                self._pg(i / (total + 2.0))
                self._st(f"下载中 {i}/{total}")

            got = self.installer.download_all(self.manifest, net, progress)
            self._st("备份并替换…")
            ok, bdir, saved, problems = safe_install(
                self.installer, got, self.manifest, log=self._log)
            self._pg(1.0)
            if not ok:
                self._st("体检失败，已回滚")
                self._write("✗ 新版本没通过体检（启动会报错），已自动回滚到旧版本。")
                return
            self._log(f"✓ 已更新到 {self.manifest.get('version')}，静态体检通过")
            self._log(f"   备份：{os.path.relpath(bdir, self.root_dir)}（{len(saved)} 个文件）")
            self._log("   重启 MiniOS 后新代码生效。")
            self._st("完成，重启生效")
            self.q.put(("badge", (f"已更新到 v{self.manifest.get('version')}", "ok")))
            self.manifest = None

        self._run(work)

    def rollback(self):
        self._write("● 回滚上一版…")
        try:
            restored, bdir = self.installer.rollback()
        except Exception as e:
            self._write("✗ " + str(e))
            self._st("回滚失败")
            self._set_badge("回滚失败", "err")
            return
        self._log(f"✓ 已从 {os.path.basename(bdir)} 恢复 {len(restored)} 个文件")
        self._log("   重启 MiniOS 后生效。")
        self._st("已回滚，重启生效")
        self._set_badge("已回滚上一版", "ok")
        self.cur_var.set(current_version(self.root_dir))


class VersionWindow:
    """历史版本列表：选中任意一个 commit，就能把程序换成那个版本。"""

    def __init__(self, main_app):
        from main_os import Theme
        self.T = Theme
        self.main_app = main_app
        self.root_dir = os.path.dirname(os.path.abspath(__import__("main_os").__file__))
        self.installer = Installer(self.root_dir)
        self.net = Net()
        self.history = History(net=self.net,
                               cache_path=os.path.join(self.root_dir, "updates", "history.json"))
        self.entries = []
        self.busy = False
        self._job = None

        win = main_app.register_window(tk.Toplevel(main_app.root))
        self.win = win
        win.title("📚 历史版本")
        win.geometry("660x520")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        header = tk.Frame(win, bg=Theme.BG_CARD, height=56)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="📚 历史版本", font=(UI_FONT, 16, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=12)
        tk.Label(header, text=f"来源 {self.net.repo} 的提交历史", font=(UI_FONT, 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=18)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=18, pady=12)

        tk.Label(body, text="每行是一个可回滚的版本（同一版本号只留最新提交，双击恢复）", font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(0, 6))

        lb_box = tk.Frame(body, bg=Theme.BG_PANEL)
        lb_box.pack(fill=tk.BOTH, expand=True)
        self.lb = tk.Listbox(lb_box, bg=Theme.BG_PANEL, fg=Theme.TEXT,
                            selectbackground=Theme.BG_HOVER, selectforeground=Theme.TEXT,
                            bd=0, relief=tk.FLAT, font=("Consolas", 10),
                            activestyle="none", highlightthickness=0)
        lb_scroll = tk.Scrollbar(lb_box, command=self.lb.yview)
        self.lb.configure(yscrollcommand=lb_scroll.set)
        self.lb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0), pady=8)
        lb_scroll.pack(side=tk.RIGHT, fill=tk.Y, pady=8)
        self.lb.bind("<Double-Button-1>", lambda e: self.restore())

        self.status = tk.StringVar(value="正在读取提交历史…")
        tk.Label(body, textvariable=self.status, font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(8, 0))

        row = tk.Frame(body, bg=Theme.BG_MAIN)
        row.pack(fill=tk.X, pady=(10, 0))
        self.refresh_btn = tk.Button(row, text="🔄 刷新", command=lambda: self.reload(force=True),
                                     font=(UI_FONT, 10, "bold"), bg=Theme.BTN_DEFAULT,
                                     fg="#fff", relief=tk.FLAT, bd=0, cursor="hand2",
                                     width=8, pady=6)
        self.refresh_btn.pack(side=tk.LEFT)
        self.restore_btn = tk.Button(row, text="↩ 恢复到选中版本", command=self.restore,
                                     font=(UI_FONT, 10, "bold"), bg=Theme.BTN_WARNING,
                                     fg="#fff", relief=tk.FLAT, bd=0, cursor="hand2",
                                     width=16, pady=6, state=tk.DISABLED)
        self.restore_btn.pack(side=tk.LEFT, padx=8)
        tk.Button(row, text="关闭", command=lambda: win._on_close(),
                  font=(UI_FONT, 10, "bold"), bg=Theme.BTN_DANGER, fg="#fff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=6, pady=6).pack(side=tk.RIGHT)

        self.win.after(120, self.reload)
        self.win.after(120, self._poll)

    # ---------- 基础设施 ----------
    def _st(self, text):
        try:
            self.status.set(text)
        except Exception:
            pass

    def _alive(self):
        try:
            return bool(self.win.winfo_exists())
        except Exception:
            return False

    def _async(self, fn, done):
        if self.busy:
            return
        self.busy = True
        self.refresh_btn.config(state=tk.DISABLED)
        self.restore_btn.config(state=tk.DISABLED)

        def wrapper():
            try:
                self._job = ("ok", fn(), done)
            except Exception as e:
                self._job = ("err", e, done)

        threading.Thread(target=wrapper, daemon=True).start()

    def _poll(self):
        if not self._alive():
            return
        if self._job:
            kind, payload, done = self._job
            self._job = None
            self.busy = False
            try:
                self.refresh_btn.config(state=tk.NORMAL)
                if kind == "ok":
                    done(payload)
                else:
                    self._st("失败：" + str(payload))
            except Exception:
                pass
        self.win.after(150, self._poll)

    # ---------- 读列表 ----------
    def reload(self, force=False):
        self._st("正在读取提交历史…" if force else "正在读取缓存…")
        self.lb.delete(0, tk.END)
        self._async(lambda: self.history.entries(force=force), self._render)

    def _render(self, entries):
        self.entries = entries
        self.lb.delete(0, tk.END)
        if not entries:
            self.lb.insert(tk.END, "（没有读到任何版本，检查网络后点刷新）")
            self._st("没有可用版本")
            return
        for e in entries:
            ver = e["version"] or "未标注"
            date = (e["date"] or "")[:16].replace("T", " ")
            head = f"{('v' + str(ver)) if e['version'] else ver:<10s}  {date}  " \
                   f"{len(e['files']):>2} 个文件  {e['short']}"
            self.lb.insert(tk.END, head)
        stamp = self.history.cached_at()
        if stamp:
            self._st(f"共 {len(entries)} 个版本（缓存于 {stamp}，点「🔄 刷新」拉最新）")
        else:
            self._st(f"共 {len(entries)} 个版本（双击列表项，或按下面的按钮恢复）")
        self.restore_btn.config(state=tk.NORMAL)

    # ---------- 恢复 ----------
    def restore(self):
        if self.busy or not self.entries:
            return
        sel = self.lb.curselection()
        if not sel:
            self._st("先在列表里选一个版本")
            return
        e = self.entries[sel[0]]
        label = ("v" + str(e["version"])) if e["version"] else e["short"]
        cur = current_version(self.root_dir)
        if not messagebox.askyesno(
                "恢复版本",
                f"把程序换回 {label}？\n\n"
                f"当前版本：v{cur}\n目标版本：{label}（{e['short']}）\n"
                f"文件数：{len(e['files'])}\n\n"
                "当前文件会先备份到 updates\\backup，随时能再切回来。\n"
                "恢复后需要重启 MiniOS 才能生效。",
                parent=self.win):
            return

        self._st(f"正在下载 {label} …")

        def work():
            def prog(i, total, name, size):
                self._st(f"下载中 {name}  ({i}/{total})")
            return self.history.restore(e, self.installer, self.net, prog)

        def done(result):
            bdir, saved = result
            self._st(f"✓ 已恢复到 {label}，重启后生效")
            messagebox.showinfo(
                "已恢复",
                f"已换回 {label}（{len(saved)} 个文件已备份）。\n\n"
                f"备份位置：{os.path.relpath(bdir, self.root_dir)}\n"
                "请关闭本窗口并重启 MiniOS，新版本才会生效。",
                parent=self.win)

        self._async(work, done)


def open_versions(main_app):
    return VersionWindow(main_app)


def open_updater(main_app):
    return UpdateWindow(main_app)




def boot_notice(main_app):
    """启动时如果检测到刚更新过：先体检，通过才宣布成功，不通过就提前警告。"""
    try:
        root_dir = os.path.dirname(os.path.abspath(__import__("main_os").__file__))
        inst = Installer(root_dir)
        state = inst.read_state()
        if not state.get("pending_restart"):
            return
        fn = getattr(main_app, "toast", None) or getattr(main_app, "notify", None)
        ver = state.get("installed_version", "?")
        ok, problems = health_check(root_dir, ver)
        if not ok:
            if callable(fn):
                try:
                    fn(f"v{ver} 体检没过（{problems[0]}），可在系统更新里回滚上一版",
                       icon="⚠️", duration=7000)
                except TypeError:
                    fn(f"v{ver} 体检没过（{problems[0]}）", icon="⚠️")
            return          # 保留 state，用户还能一键回滚
        if callable(fn):
            fn(f"已更新到 v{ver}，启动自检通过", icon="🔄")
        state["pending_restart"] = False
        with open(inst.state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

