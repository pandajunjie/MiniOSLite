# -*- coding: utf-8 -*-
"""MiniOS 内置小工具合集：Python 编辑器 / Defender / 更新日志 / 浏览器

原来这四个各自一个文件，合并成一个，更新时少下几个文件。
每部分仍是独立的 mixin，主程序照旧把它们加进继承列表。
"""
import html as html_mod
import io
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import tokenize
import urllib.error
import urllib.parse
import urllib.request
from minios_ui import HoverButton, Theme
from tkinter import filedialog, messagebox

# ======================================================================
# 1. Python 编辑器 PyEditorMixin
# ======================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 关键字高亮。只高亮，不参与运行，所以不用追求完整
KEYWORDS = {
    "False", "None", "True", "and", "as", "assert", "async", "await", "break",
    "class", "continue", "def", "del", "elif", "else", "except", "finally",
    "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
    "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
    "match", "case",
}
BUILTINS = {
    "print", "len", "range", "str", "int", "float", "list", "dict", "set",
    "tuple", "open", "input", "type", "sum", "min", "max", "sorted", "enumerate",
    "zip", "map", "filter", "abs", "round", "isinstance", "super", "self", "cls",
}

TOKEN_RE = re.compile(
    r"""
      (?P<comment>\#[^\n]*)
    | (?P<string>\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
    | (?P<number>\b\d+(?:\.\d+)?\b)
    | (?P<word>\b[A-Za-z_][A-Za-z0-9_]*\b)
    """,
    re.VERBOSE,
)

SUFFIXES = (".py", ".txt", ".json", ".md")
SKIP_DIRS = {"__pycache__", "updates", "archive", "_icons_preview", "mini_system_disk"}


def _rel(path):
    """相对路径优先；跨盘（比如临时目录在 C:）就直接显示绝对路径。"""
    try:
        return _rel(path)
    except Exception:
        return str(path)


class PyEditorMixin:

    def pyeditor(self, path=None):
        win = self.register_window(tk.Toplevel(self.root))
        win.title("💻 Python 编辑器")
        win.geometry("980x680")
        win.configure(bg=Theme.BG_MAIN)
        win.minsize(760, 520)

        state = {"path": None, "dirty": False, "proc": None, "queue": queue.Queue(), "running": False}
        ui = {}

        # ---------------- 顶部工具栏 ----------------
        bar = tk.Frame(win, bg=Theme.BG_CARD, height=52)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)

        tk.Label(bar, text="💻 Python 编辑器", font=("微软雅黑", 14, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=(16, 14))

        def btn(text, color, cmd, width=7):
            b = HoverButton(bar, text=text, color=color, width=width, command=cmd)
            b.pack(side=tk.LEFT, padx=3, pady=11)
            return b

        ui["run_btn"] = btn("▶ 运行", Theme.BTN_SUCCESS, lambda: run(), 8)
        ui["stop_btn"] = btn("■ 停止", Theme.BTN_DANGER, lambda: stop(), 7)
        ui["stop_btn"].config(state=tk.DISABLED)
        btn("新建", Theme.BTN_DEFAULT, lambda: new_file(), 5)
        btn("保存", Theme.BTN_PRIMARY, lambda: save(), 5)
        btn("另存为", Theme.BTN_DEFAULT, lambda: save_as(), 6)
        btn("打开", Theme.BTN_DEFAULT, lambda: open_dialog(), 5)

        ui["title_lbl"] = tk.Label(bar, text="未命名.py（未保存）", font=("微软雅黑", 9),
                                   bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, anchor="e")
        ui["title_lbl"].pack(side=tk.RIGHT, padx=(6, 16))

        # ---------------- 主体：左文件列表 + 右编辑器 ----------------
        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(body, bg=Theme.BG_PANEL, width=190)
        left.pack(side=tk.LEFT, fill=tk.Y)
        left.pack_propagate(False)

        lh = tk.Frame(left, bg=Theme.BG_PANEL)
        lh.pack(fill=tk.X, padx=10, pady=(8, 4))
        tk.Label(lh, text="项目文件", font=("微软雅黑", 9, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        HoverButton(lh, text="⟳", color=Theme.BTN_DEFAULT, width=2,
                    command=lambda: refresh_list()).pack(side=tk.RIGHT)

        ui["files"] = tk.Listbox(left, bg=Theme.BG_CARD, fg=Theme.TEXT,
                                 selectbackground=Theme.BG_HOVER, selectforeground=Theme.TEXT,
                                 font=("Consolas", 9), bd=0, highlightthickness=0,
                                 activestyle="none")
        ui["files"].pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        right = tk.Frame(body, bg=Theme.BG_MAIN)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 8), pady=4)

        # 行号 + 文本区
        edit_wrap = tk.Frame(right, bg=Theme.BG_CARD)
        edit_wrap.pack(fill=tk.BOTH, expand=True)

        ui["lines"] = tk.Text(edit_wrap, width=4, padx=6, font=("Consolas", 11),
                              bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM, bd=0,
                              highlightthickness=0, takefocus=0, cursor="arrow")
        ui["lines"].pack(side=tk.LEFT, fill=tk.Y)
        ui["lines"].config(state=tk.DISABLED)

        ui["scroll"] = tk.Scrollbar(edit_wrap, orient=tk.VERTICAL, bg=Theme.BG_PANEL, bd=0)
        ui["scroll"].pack(side=tk.RIGHT, fill=tk.Y)

        ui["text"] = tk.Text(edit_wrap, font=("Consolas", 11), bg=Theme.BG_CARD,
                             fg=Theme.TEXT, insertbackground=Theme.ACCENT,
                             selectbackground=Theme.BG_HOVER, bd=0, relief=tk.FLAT,
                             highlightthickness=0, undo=True, wrap="none",
                             tabs="4c", spacing1=1, spacing3=2, padx=8, pady=6,
                             yscrollcommand=ui["scroll"].set)
        ui["text"].pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ui["scroll"].config(command=lambda *a: (ui["text"].yview(*a), ui["lines"].yview(*a)))

        # 语法高亮配色
        t = ui["text"]
        t.tag_config("kw", foreground="#ff7b92")
        t.tag_config("bi", foreground="#4fd2ff")
        t.tag_config("str", foreground="#9ae66e")
        t.tag_config("com", foreground="#6b7a90")
        t.tag_config("num", foreground="#ffb86c")

        # 输出区
        out_head = tk.Frame(right, bg=Theme.BG_MAIN)
        out_head.pack(fill=tk.X, pady=(6, 2))
        tk.Label(out_head, text="▤ 运行输出", font=("微软雅黑", 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        HoverButton(out_head, text="清空", color=Theme.BTN_DEFAULT, width=4,
                    command=lambda: clear_output()).pack(side=tk.RIGHT)

        ui["out"] = tk.Text(right, height=7, font=("Consolas", 10), bg=Theme.BG_PANEL,
                            fg=Theme.TEXT, bd=0, highlightthickness=0, wrap="word",
                            padx=8, pady=6, state=tk.DISABLED)

        # 重新排一次 pack 顺序：pack 是按调用先后分配空间的，先 pack 的优先拿到位置。
        # 所以要让输出区和状态栏先占位，最后才让编辑区吃掉剩余空间，否则它们会被挤出窗口。
        edit_wrap.pack_forget()
        out_head.pack_forget()
        ui["out"].pack(side=tk.BOTTOM, fill=tk.X, padx=(0, 8))
        out_head.pack(side=tk.BOTTOM, fill=tk.X, padx=(0, 8))
        edit_wrap.pack(fill=tk.BOTH, expand=True)

        # 状态栏
        status = tk.Frame(win, bg=Theme.BG_CARD, height=26)
        status.pack(fill=tk.X, side=tk.BOTTOM)
        status.pack_propagate(False)
        ui["status"] = tk.Label(status, text="就绪", font=("微软雅黑", 9),
                               bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, anchor="w")
        ui["status"].pack(side=tk.LEFT, padx=12)
        ui["pos"] = tk.Label(status, text="行 1，列 1", font=("Consolas", 9),
                             bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, anchor="e")
        ui["pos"].pack(side=tk.RIGHT, padx=12)

        # 状态栏也要排在 body 前面 pack，否则会被撑满的 body 挤出可视区
        body.pack_forget()
        body.pack(fill=tk.BOTH, expand=True)

        # ---------------- 小工具 ----------------
        def say(msg):
            ui["status"].config(text=msg)

        def set_dirty(flag):
            state["dirty"] = flag
            name = os.path.basename(state["path"]) if state["path"] else "未命名.py"
            ui["title_lbl"].config(
                text=(f"● {name}" if flag else name) + ("" if state["path"] else "（未保存）"),
                fg=Theme.GOLD if flag else Theme.TEXT_DIM)

        def write_output(text, tag=None):
            ui["out"].config(state=tk.NORMAL)
            ui["out"].insert(tk.END, text, tag or ())
            ui["out"].see(tk.END)
            ui["out"].config(state=tk.DISABLED)

        def clear_output():
            ui["out"].config(state=tk.NORMAL)
            ui["out"].delete("1.0", tk.END)
            ui["out"].config(state=tk.DISABLED)

        # ---------------- 行号同步 ----------------
        def sync_lines(*_):
            content = t.get("1.0", "end-1c")
            count = content.count("\n") + 1
            cur = ui["lines"]
            cur.config(state=tk.NORMAL)
            cur.delete("1.0", tk.END)
            cur.insert("1.0", "\n".join(str(i) for i in range(1, count + 1)))
            cur.config(state=tk.DISABLED)
            cur.yview_moveto(t.yview()[0])
            ui["lines"].config(width=max(3, len(str(count)) + 1))

        # ---------------- 语法高亮 ----------------
        def highlight():
            content = t.get("1.0", "end-1c")
            for tag in ("kw", "bi", "str", "com", "num"):
                t.tag_remove(tag, "1.0", tk.END)
            for m in TOKEN_RE.finditer(content):
                kind = m.lastgroup
                start = f"1.0+{m.start()}c"
                end = f"1.0+{m.end()}c"
                if kind == "comment":
                    t.tag_add("com", start, end)
                elif kind == "string":
                    t.tag_add("str", start, end)
                elif kind == "number":
                    t.tag_add("num", start, end)
                else:
                    word = m.group()
                    if word in KEYWORDS:
                        t.tag_add("kw", start, end)
                    elif word in BUILTINS:
                        t.tag_add("bi", start, end)

        pending = {"id": None}

        def on_modified(event=None):
            sync_lines()
            set_dirty(True)
            if pending["id"]:
                try:
                    win.after_cancel(pending["id"])
                except Exception:
                    pass
            pending["id"] = win.after(320, highlight)

        def on_cursor(event=None):
            try:
                idx = t.index(tk.INSERT).split(".")
                ui["pos"].config(text=f"行 {idx[0]}，列 {int(idx[1]) + 1}")
            except Exception:
                pass

        # ---------------- 文件列表 ----------------
        def scan_files():
            found = []
            for root_dir, dirs, files in os.walk(BASE_DIR):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
                depth = os.path.relpath(root_dir, BASE_DIR).count(os.sep)
                if depth > 1:
                    dirs[:] = []
                    continue
                for f in files:
                    if f.endswith(SUFFIXES):
                        full = os.path.join(root_dir, f)
                        found.append((os.path.relpath(full, BASE_DIR), full))
            found.sort(key=lambda x: (x[0].count(os.sep), x[0].lower()))
            return found

        def refresh_list():
            lb = ui["files"]
            lb.delete(0, tk.END)
            ui["file_paths"] = []
            for rel, full in scan_files():
                lb.insert(tk.END, ("  " if os.sep in rel else "") + rel)
                ui["file_paths"].append(full)
            if state["path"] and state["path"] in ui["file_paths"]:
                idx = ui["file_paths"].index(state["path"])
                lb.selection_clear(0, tk.END)
                lb.selection_set(idx)
                lb.see(idx)

        def confirm_discard():
            if not state["dirty"]:
                return True
            ans = messagebox.askyesnocancel("未保存", "当前文件有改动，先保存吗？", parent=win)
            if ans is None:
                return False
            if ans:
                return save()
            return True

        # ---------------- 打开 / 新建 / 保存 ----------------
        def load(path):
            try:
                with open(path, "rb") as f:
                    raw = f.read()
            except Exception as e:
                messagebox.showerror("打不开", str(e), parent=win)
                return
            for enc in ("utf-8-sig", "utf-8", "gbk"):
                try:
                    content = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                content = raw.decode("utf-8", "replace")
            # Windows 上有些文件是 CRLF，Tk Text 里会多出一个 \r 字符，统一成 \n
            content = content.replace("\r\n", "\n").replace("\r", "\n")
            t.delete("1.0", tk.END)
            t.insert("1.0", content)
            t.edit_reset()
            state["path"] = path
            set_dirty(False)
            sync_lines()
            highlight()
            refresh_list()
            win.title(f"💻 Python 编辑器 — {os.path.basename(path)}")
            say(f"已打开 {_rel(path)}")

        def open_selected():
            sel = ui["files"].curselection()
            if not sel or not getattr(ui, "file_paths", None):
                return
            path = ui["file_paths"][sel[0]]
            if os.path.abspath(path) == os.path.abspath(state["path"] or ""):
                return
            if confirm_discard():
                load(path)

        def new_file():
            if not confirm_discard():
                return
            t.delete("1.0", tk.END)
            t.edit_reset()
            state["path"] = None
            set_dirty(False)
            sync_lines()
            highlight()
            win.title("💻 Python 编辑器")
            say("新建文件，保存时会让你选位置")

        def open_dialog():
            if not confirm_discard():
                return
            p = filedialog.askopenfilename(
                parent=win, initialdir=BASE_DIR, title="打开文件",
                filetypes=[("Python", "*.py"), ("文本", "*.txt *.json *.md"), ("全部", "*.*")])
            if p:
                load(p)

        def do_save(path):
            try:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(t.get("1.0", "end-1c"))
            except Exception as e:
                messagebox.showerror("保存失败", str(e), parent=win)
                return False
            state["path"] = path
            set_dirty(False)
            refresh_list()
            win.title(f"💻 Python 编辑器 — {os.path.basename(path)}")
            say(f"已保存 {_rel(path)}")
            return True

        def save():
            if not state["path"]:
                return save_as()
            return do_save(state["path"])

        def save_as():
            p = filedialog.asksaveasfilename(
                parent=win, initialdir=BASE_DIR, defaultextension=".py",
                initialfile=os.path.basename(state["path"]) if state["path"] else "new_script.py",
                title="保存为",
                filetypes=[("Python", "*.py"), ("文本", "*.txt"), ("全部", "*.*")])
            if not p:
                return False
            return do_save(p)

        # ---------------- 运行 ----------------
        def run():
            if state["running"]:
                return
            if not state["path"]:
                if not save_as():
                    return
            elif state["dirty"]:
                if not save():
                    return
            path = state["path"]

            # 交给 MiniOS Defender 过一遍（没启用就直接放行）
            gate = getattr(self, "defender_gate", None)
            if callable(gate):
                try:
                    if not gate(path):
                        say("已取消运行")
                        return
                except Exception:
                    pass

            clear_output()
            write_output(f"$ python {os.path.basename(path)}\n\n", ("head",))
            say("运行中…")
            ui["run_btn"].config(state=tk.DISABLED)
            ui["stop_btn"].config(state=tk.NORMAL)
            state["running"] = True

            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            flags = 0
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-u", path],
                    cwd=os.path.dirname(path) or BASE_DIR,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    env=env, creationflags=flags,
                )
            except Exception as e:
                say("启动失败")
                write_output(f"[启动失败] {e}\n", ("err",))
                ui["run_btn"].config(state=tk.NORMAL)
                ui["stop_btn"].config(state=tk.DISABLED)
                state["running"] = False
                return
            state["proc"] = proc
            q = state["queue"]

            def reader():
                try:
                    for line in iter(proc.stdout.readline, b""):
                        q.put(line.decode("utf-8", "replace"))
                except Exception as e:
                    q.put(f"[读取输出失败] {e}\n")
                finally:
                    proc.wait()
                    q.put(None)

            threading.Thread(target=reader, daemon=True).start()

        def finish(code):
            state["running"] = False
            state["proc"] = None
            ui["run_btn"].config(state=tk.NORMAL)
            ui["stop_btn"].config(state=tk.DISABLED)
            if code == 0:
                write_output("\n[结束] 程序正常退出（返回码 0）\n", ("ok",))
                say("运行结束，返回码 0")
            elif code is None:
                write_output("\n[已停止]\n", ("err",))
                say("已停止")
            else:
                write_output(f"\n[结束] 返回码 {code}，说明出错了\n", ("err",))
                say(f"运行结束，返回码 {code}")

        def poll():
            q = state["queue"]
            proc_now = state["proc"]
            while True:
                try:
                    item = q.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    if proc_now is not None:
                        finish(proc_now.returncode)
                    break
                write_output(item)
            if win.winfo_exists():
                win.after(80, poll)

        def stop():
            proc = state["proc"]
            if not proc:
                return
            try:
                proc.terminate()
            except Exception:
                pass
            say("正在停止…")

        t.tag_config("head", foreground=Theme.ACCENT)
        t.tag_config("ok", foreground="#7fd87f")
        t.tag_config("err", foreground=Theme.ACCENT2)
        ui["out"].tag_config("head", foreground=Theme.ACCENT)
        ui["out"].tag_config("ok", foreground="#7fd87f")
        ui["out"].tag_config("err", foreground=Theme.ACCENT2)

        # ---------------- 快捷键 / 事件 ----------------
        def on_tab(event):
            t.insert(tk.INSERT, "    ")
            return "break"

        t.bind("<Tab>", on_tab)
        t.bind("<<Modified>>", on_modified)
        t.bind("<KeyRelease>", on_cursor)
        t.bind("<ButtonRelease-1>", on_cursor)
        win.bind("<Control-s>", lambda e: (save(), "break")[1])
        win.bind("<Control-S>", lambda e: (save(), "break")[1])
        win.bind("<Control-n>", lambda e: (new_file(), "break")[1])
        win.bind("<Control-o>", lambda e: (open_dialog(), "break")[1])
        win.bind("<F5>", lambda e: (run(), "break")[1])
        win.bind("<Control-r>", lambda e: (run(), "break")[1])
        ui["files"].bind("<Double-Button-1>", lambda e: open_selected())
        ui["files"].bind("<Return>", lambda e: open_selected())

        def on_close():
            if state["running"] and state["proc"]:
                try:
                    state["proc"].kill()
                except Exception:
                    pass
            if not confirm_discard():
                return
            try:
                win.destroy()
            except Exception:
                pass

        win.protocol("WM_DELETE_WINDOW", on_close)

        # ---------------- 初值 ----------------
        refresh_list()
        if path and os.path.isfile(path):
            load(path)
        else:
            sample = ('# 在这里写点什么，Ctrl+S 保存，F5 运行\n'
                      'print("Hello, MiniOS!")\n')
            t.insert("1.0", sample)
            state["path"] = None
            set_dirty(False)
            sync_lines()
            highlight()
        t.focus_set()
        win.after(80, poll)
        return win


# ======================================================================
# 2. MiniOS Defender（危险写法静态检查）
# ======================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 被保护的系统文件：用户脚本不该去覆盖它们
PROTECTED = ("main_os.py", "updater.py", "app_store.py", "recover.py",
             "apps_basic.py", "apps_tools.py", "apps_web.py",
             "minios_ui.py", "icons_data.py", "pvz.py", "CHANGELOG.md")

# (规则名, 正则, 级别, 提示)
RULES = [
    ("递归删除", r"\b(shutil\.rmtree|os\.removedirs)\s*\(", "高",
     "会一次性删掉整棵目录树，误删很难恢复"),
    ("执行系统命令", r"\bos\.(system|popen|spawn[a-z]*|startfile)\s*\(", "高",
     "可以把任意命令交给操作系统执行"),
    ("启动外部程序", r"\bsubprocess\.(Popen|run|call|check_call|check_output)\s*\(", "高",
     "能拉起系统里的其它程序"),
    ("动态执行代码", r"\b(eval|exec)\s*\(", "高",
     "把字符串当代码跑，传给它的内容你未必看得懂"),
    ("注册表操作", r"\bwinreg\.", "高",
     "会改 Windows 注册表，影响系统设置"),
    ("底层 API 调用", r"\bctypes\.", "高",
     "直接调 DLL，破坏力没有上限"),
    ("删除或改名文件", r"\bos\.(remove|unlink|rmdir|rename|replace)\s*\(", "中",
     "会删掉或移动磁盘上的文件"),
    ("网络访问", r"\b(socket|requests)\b|urllib\.request", "中",
     "会把数据发到本机以外的地方"),
    ("动态导入", r"\b(__import__|importlib)\s*\(", "中",
     "按字符串加载模块，绕过了 import 的可见性"),
    ("编译源码", r"(?<![\w.])compile\s*\(", "中",
     "通常和 exec 一起用来跑动态代码"),
    ("改写全局名字", r"\b(globals|locals)\s*\(\s*\)", "中",
     "直接操作运行时命名空间，行为难追踪"),
    ("改写环境变量", r"\bos\.environ\s*[\.\[]", "中",
     "会影响本进程以及它拉起的子进程"),
    ("递归上限", r"\bsys\.setrecursionlimit\s*\(", "低",
     "调高容易直接把解释器顶崩"),
    ("多线程 / 多进程", r"\b(threading|multiprocessing|concurrent\.futures)\.", "低",
     "起太多线程会把界面拖住"),
    ("疑似死循环", r"\bwhile\s+True\s*:", "低",
     "没有退出条件的循环会让脚本一直跑"),
]

SEVERITY_ORDER = {"高": 3, "中": 2, "低": 1}
SEVERITY_COLOR = {"高": "#ff6b81", "中": "#ffb86c", "低": "#7fd87f"}

OPEN_CALL = re.compile(
    r"open\s*\(\s*[frbu]*\s*(?:['\"]([^'\"]+)['\"])"
    r"\s*(?:,\s*(?:mode\s*=\s*)?['\"]([^'\"]*)['\"])?"
)


def mask_source(src):
    """把注释和字符串内容替换成空格（保留换行），剩下的就是"真代码"。

    这样文档字符串里写一句 os.system 不会误报，同时行号位置完全不变。
    """
    chars = list(src)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type not in (tokenize.STRING, tokenize.COMMENT):
                continue
            (sr, sc), (er, ec) = tok.start, tok.end
            lines = src.splitlines(True)
            # 逐行抹掉 [sc, ec) 区间
            for ln in range(sr, er + 1):
                if ln - 1 >= len(lines):
                    break
                base = sum(len(x) for x in lines[:ln - 1])
                start = base + (sc if ln == sr else 0)
                end = base + (ec if ln == er else len(lines[ln - 1]))
                for i in range(start, min(end, len(chars))):
                    if chars[i] != "\n":
                        chars[i] = " "
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return "".join(chars)


def scan_source(src):
    """返回 [{'rule','severity','line','snippet','hint','category'}]"""
    findings = []
    masked = mask_source(src)
    lines = src.splitlines()

    def add(rule, severity, line_no, snippet, hint, category="代码"):
        item = {
            "rule": rule, "severity": severity, "line": line_no,
            "snippet": (snippet or "").strip()[:110], "hint": hint,
            "category": category,
        }
        for old in findings:
            if old["line"] == line_no and old["rule"] == rule:
                return
        findings.append(item)

    for rule, pattern, severity, hint in RULES:
        for m in re.finditer(pattern, masked):
            line_no = masked.count("\n", 0, m.start()) + 1
            add(rule, severity, line_no, lines[line_no - 1] if line_no <= len(lines) else "", hint)

    # 单独处理：覆盖系统自身文件（文件名在字符串里，上一步被抹掉了）
    # v2.6.1：先把路径解析成真实落点再判断——不然写 `../../../../Windows/...`
    # 只按字面看永远"只是带了个 .."，等于门口贴纸条。
    for m in OPEN_CALL.finditer(src):
        path, mode = m.group(1) or "", m.group(2) or "r"
        if not any(ch in mode for ch in "wax+"):
            continue
        line_no = src.count("\n", 0, m.start()) + 1
        raw = path.replace("\\", "/")
        base = os.path.basename(raw)
        tip = lines[line_no - 1] if line_no <= len(lines) else ""
        resolved = _resolve_target(raw)

        # 1) 落点在 MiniOS 目录里且是系统模块
        in_home = resolved.upper().startswith(BASE_DIR.upper().replace("\\", "/"))
        if in_home and base in PROTECTED:
            add("覆盖系统文件", "高", line_no, tip,
                f"会覆盖系统模块 {base}，写坏了整个系统可能起不来", "文件")
        # 2) 落点在 Windows / Program Files / 盘符根目录
        elif _is_system_target(resolved):
            add("写入系统目录", "高", line_no, tip,
                f"解析后的真实落点是 {resolved}，属于系统目录区域", "文件")
        # 3) 带 .. 但落点没到危险区，只是跳出了当前目录
        elif ".." in raw.split("/"):
            add("跳目录写入", "中", line_no, tip,
                f"路径里带 ..，解析后写到 {resolved}，已经跳出当前目录", "文件")
        # 4) 原始路径就是盘符根
        elif re.match(r"^(?:[A-Za-z]:[^/]?$|/)[^/]*$", raw):
            add("写盘符根目录", "中", line_no, tip,
                "直接往盘符根目录写文件，容易顶掉系统文件", "文件")

    findings.sort(key=lambda x: (-SEVERITY_ORDER.get(x["severity"], 0), x["line"]))
    return findings


SYS_ROOTS = ("WINDOWS", "PROGRAM FILES", "PROGRAM FILES (X86)", "PROGRAMDATA")


def _resolve_target(raw):
    """把脚本里写的路径（可能带 ..、可能是相对 MiniOS 目录的）解析成真实落点。"""
    p = raw.replace("\\", "/")
    try:
        if re.match(r"^[A-Za-z]:", p) or p.startswith("/"):
            full = os.path.normpath(p)
        else:
            full = os.path.normpath(os.path.join(BASE_DIR, p))
    except Exception:
        full = p
    if os.path.isdir(full):
        # 写的是文件夹：看它落在哪个区域就够了
        return full.replace("\\", "/")
    return full.replace("\\", "/")


def _is_system_target(resolved):
    """落点是不是在系统目录 / 盘符根这种一写就出事的地方"""
    up = resolved.upper().replace("/", "\\")
    if re.match(r"^[A-Za-z]:\\$", up):
        return True
    for root in SYS_ROOTS:
        if re.match(r"^[A-Za-z]:\\" + re.escape(root) + r"(\\|$)", up):
            return True
    return False


def scan_file(path):
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            with open(path, encoding=enc) as f:
                return scan_source(f.read())
        except UnicodeDecodeError:
            continue
        except OSError as e:
            return [{"rule": "读取失败", "severity": "低", "line": 0,
                     "snippet": "", "hint": str(e), "category": "文件"}]
    return []


def summarize(findings):
    if not findings:
        return "没有发现可疑写法"
    counts = {}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    parts = [f"{k}危 {v} 处" for k, v in
             sorted(counts.items(), key=lambda x: -SEVERITY_ORDER.get(x[0], 0))]
    return "，".join(parts)


class DefenderMixin:
    """主程序继承后拿到 defender() 窗口和 defender_gate() 运行前检查"""

    def defender_enabled(self):
        return bool(self.prefs.get("defender_enabled", False))

    def defender_mode(self):
        return "block" if self.prefs.get("defender_mode") == "block" else "warn"

    def defender_gate(self, path):
        """运行前检查。返回 True 表示可以继续运行。"""
        if not self.defender_enabled():
            return True
        findings = scan_file(path)
        if not findings:
            return True
        high = [f for f in findings if f["severity"] == "高"]
        lines = "\n".join(
            f"  第{f['line']}行  [{f['severity']}] {f['rule']} —— {f['hint']}"
            for f in findings[:8])
        more = "" if len(findings) <= 8 else f"\n  …还有 {len(findings) - 8} 处"
        body = (f"文件：{os.path.basename(path)}\n"
                f"扫描结果：{summarize(findings)}\n\n{lines}{more}")

        if high and self.defender_mode() == "block":
            from tkinter import messagebox
            messagebox.showerror(
                "MiniOS Defender 已拦截",
                body + "\n\n当前是「拦截」模式，危险写法（高危）不允许直接运行。\n"
                       "确实要跑就先去设置中心把 Defender 关掉或改成「提示」。",
                parent=self.root)
            return False

        from tkinter import messagebox
        return messagebox.askyesno(
            "MiniOS Defender 提醒",
            body + "\n\nDefender 只做了静态检查，没有运行代码。确定继续吗？",
            parent=self.root)

    def defender(self):
        """🛡️ Defender 主界面：看状态、扫项目、扫单个文件"""
        win = self.register_window(tk.Toplevel(self.root))
        win.title("🛡️ MiniOS Defender")
        win.geometry("760x600")
        win.configure(bg=Theme.BG_MAIN)

        header = tk.Frame(win, bg=Theme.BG_CARD, height=56)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🛡️ MiniOS Defender", font=("微软雅黑", 15, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=12)
        state_lbl = tk.Label(header, text="", font=("微软雅黑", 9),
                             bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        state_lbl.pack(side=tk.RIGHT, padx=18)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=(12, 10))

        stat = tk.Frame(body, bg=Theme.BG_PANEL)
        stat.pack(fill=tk.X)
        tk.Label(stat, text="运行 Python 代码前的静态检查：只读代码，不执行、不改文件。",
                 font=("微软雅黑", 9), bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM,
                 anchor="w", justify="left").pack(fill=tk.X, padx=12, pady=(8, 2))

        btn_row = tk.Frame(stat, bg=Theme.BG_PANEL)
        btn_row.pack(fill=tk.X, padx=10, pady=(4, 10))

        def refresh_state():
            on = self.defender_enabled()
            mode = "拦截" if self.defender_mode() == "block" else "提示"
            state_lbl.config(
                text=(f"● 已启用（{mode}）" if on else "○ 未启用（去设置中心打开）"),
                fg=Theme.BTN_SUCCESS if on else Theme.TEXT_DIM)
            toggle_btn.config(text="停用检查" if on else "启用检查")

        def toggle():
            self.prefs["defender_enabled"] = not self.defender_enabled()
            self.save_settings()
            refresh_state()
            self.toast("Defender " + ("已启用" if self.defender_enabled() else "已停用"),
                       icon="🛡️")

        toggle_btn = HoverButton(btn_row, text="启用检查", color=Theme.BTN_PRIMARY,
                                 width=9, command=toggle)
        toggle_btn.pack(side=tk.LEFT, padx=(2, 6))

        def set_mode(v):
            self.prefs["defender_mode"] = v
            self.save_settings()
            refresh_state()
            write(f"模式已切换为：{'拦截（高危直接不许运行）' if v == 'block' else '提示（弹窗提醒后可继续）'}\n")

        HoverButton(btn_row, text="提示模式", color=Theme.BTN_WARNING, width=8,
                    command=lambda: set_mode("warn")).pack(side=tk.LEFT, padx=3)
        HoverButton(btn_row, text="拦截模式", color=Theme.BTN_DANGER, width=8,
                    command=lambda: set_mode("block")).pack(side=tk.LEFT, padx=3)

        def scan_project():
            clear()
            total, hit, high = 0, 0, 0
            write("▤ 扫描整个 MiniOS 目录…\n\n", "head")
            for root_dir, dirs, files in os.walk(BASE_DIR):
                dirs[:] = [d for d in dirs if d not in
                           ("__pycache__", "updates", "archive", "_icons_preview", "mini_system_disk")]
                for name in sorted(files):
                    if not name.endswith(".py"):
                        continue
                    total += 1
                    path = os.path.join(root_dir, name)
                    findings = scan_file(path)
                    if not findings:
                        continue
                    hit += 1
                    rel = os.path.relpath(path, BASE_DIR)
                    write(f"◆ {rel}　{summarize(findings)}\n", "file")
                    for f in findings[:6]:
                        high += 1 if f["severity"] == "高" else 0
                        write(f"    第{f['line']}行 [{f['severity']}] {f['rule']}：{f['snippet']}\n",
                              "高" if f["severity"] == "高" else ("中" if f["severity"] == "中" else "低"))
                    if len(findings) > 6:
                        write(f"    …还有 {len(findings) - 6} 处\n")
            write(f"\n扫描完成：{total} 个 .py，{hit} 个有命中，高危 {high} 处。\n", "head")

        def scan_one():
            from tkinter import filedialog
            path = filedialog.askopenfilename(parent=win, initialdir=BASE_DIR,
                                              title="选择要扫描的 .py 文件",
                                              filetypes=[("Python", "*.py"), ("全部", "*.*")])
            if not path:
                return
            clear()
            findings = scan_file(path)
            write(f"▤ {os.path.basename(path)}：{summarize(findings)}\n\n", "head")
            if not findings:
                write("看起来挺干净的。\n")
                return
            for f in findings:
                write(f"第{f['line']}行 [{f['severity']}] {f['rule']}\n", 
                      "高" if f["severity"] == "高" else ("中" if f["severity"] == "中" else "低"))
                write(f"    {f['snippet']}\n    ↳ {f['hint']}\n")

        HoverButton(btn_row, text="扫描项目", color=Theme.BTN_SUCCESS, width=8,
                    command=scan_project).pack(side=tk.LEFT, padx=3)
        HoverButton(btn_row, text="扫描文件", color=Theme.BTN_DEFAULT, width=8,
                    command=scan_one).pack(side=tk.LEFT, padx=3)

        out_head = tk.Frame(body, bg=Theme.BG_MAIN)
        out_head.pack(fill=tk.X, pady=(10, 4))
        tk.Label(out_head, text="▤ 扫描结果", font=("微软雅黑", 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)

        out_wrap = tk.Frame(body, bg=Theme.BG_MAIN)
        out_wrap.pack(fill=tk.BOTH, expand=True)
        sb = tk.Scrollbar(out_wrap, orient=tk.VERTICAL)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        out = tk.Text(out_wrap, font=("Consolas", 10), bg=Theme.BG_PANEL, fg=Theme.TEXT,
                      bd=0, highlightthickness=0, wrap="word", padx=10, pady=8,
                      yscrollcommand=sb.set)
        out.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.config(command=out.yview)
        out.tag_config("head", foreground=Theme.ACCENT)
        out.tag_config("file", foreground=Theme.TEXT)
        out.tag_config("高", foreground=SEVERITY_COLOR["高"])
        out.tag_config("中", foreground=SEVERITY_COLOR["中"])
        out.tag_config("低", foreground=SEVERITY_COLOR["低"])

        def write(text, tag=None):
            out.insert(tk.END, text, tag or ())
            out.see(tk.END)

        def clear():
            out.delete("1.0", tk.END)

        HoverButton(out_head, text="清空", color=Theme.BTN_DEFAULT, width=4,
                    command=clear).pack(side=tk.RIGHT)

        refresh_state()
        write("点「扫描项目」看看当前目录里的 .py，或者「扫描文件」挑一个单独查。\n")
        write(f"当前规则 {len(RULES)} 条，另外单独保护 {len(PROTECTED)} 个系统模块不被脚本覆盖。\n")
        return win


# ======================================================================
# 3. 更新日志窗口 ChangelogMixin
# ======================================================================

CHANGELOG_NAME = "CHANGELOG.md"

# "## v2.3 · 2026-11-28" 里的版本号 / 日期
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
HEAD_RE = re.compile(r"^##\s+(.+?)\s*$")
BULLET_RE = re.compile(r"^\s*[-*]\s+(.+?)\s*$")


def root_dir():
    """项目目录：以 main_os.py 所在目录为准，跟着文件走"""
    import main_os
    return os.path.dirname(os.path.abspath(main_os.__file__))


def _clean(text):
    """去掉 markdown 的行内标记，日志窗口里不必显示星号"""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return text.strip()


def parse_changelog(text):
    """CHANGELOG.md → [{'version': 'v2.3', 'date': '2026-11-28', 'items': [...]}]

    以 "## " 开头的是一个版本，下面的 "- " 是条目；
    条目下缩进但不是新条目的行，接到上一条后面。
    """
    versions = []
    cur = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        head = HEAD_RE.match(line)
        if head:
            title = head.group(1).strip()
            date = ""
            m = DATE_RE.search(title)
            if m:
                date = m.group(1)
                title = title.replace(date, "").strip(" ·-|")
            if not title:
                title = "未命名版本"
            cur = {"version": title, "date": date, "items": []}
            versions.append(cur)
            continue
        if cur is None:
            continue        # 首个版本标题之前的说明文字，忽略
        bullet = BULLET_RE.match(line)
        if bullet:
            cur["items"].append(_clean(bullet.group(1)))
        elif cur["items"] and line.startswith((" ", "\t")):
            # 续行：并到上一条，别丢信息
            cur["items"][-1] = cur["items"][-1] + " " + _clean(line)
        elif line.startswith("#"):
            # 其它级别的标题（如分组）当普通一行说明
            cur["items"].append(_clean(line.lstrip("#")))
    return versions


def fallback_versions(rd):
    """没有 CHANGELOG.md 时的兜底：当前 update.json + 本地历史缓存"""
    out = []
    try:
        with open(os.path.join(rd, "update.json"), "r", encoding="utf-8") as f:
            m = json.load(f)
        notes = m.get("notes") or []
        out.append({"version": "v" + str(m.get("version", "?")),
                    "date": "", "items": [_clean(n) for n in notes]})
    except Exception:
        pass
    try:
        with open(os.path.join(rd, "updates", "history.json"), "r", encoding="utf-8") as f:
            h = json.load(f)
        for e in h.get("entries", [])[:8]:
            ver = e.get("version")
            date = (e.get("date") or "")[:10]
            items = [_clean(n) for n in (e.get("notes") or [])]
            msg = (e.get("message") or "").strip()
            if msg and msg not in items:
                items.append(msg)
            out.append({"version": f"v{ver}" if ver else e.get("short", "?"),
                        "date": date, "items": items})
    except Exception:
        pass
    return out


def load_versions(rd=None):
    """返回 (版本列表, 数据来源文字)"""
    rd = rd or root_dir()
    path = os.path.join(rd, CHANGELOG_NAME)
    try:
        with open(path, "r", encoding="utf-8") as f:
            versions = parse_changelog(f.read())
        if versions:
            return versions, CHANGELOG_NAME
    except Exception:
        pass
    return fallback_versions(rd), "update.json + 历史缓存（没有找到 CHANGELOG.md）"


def current_version_text():
    try:
        import main_os
        name = getattr(main_os, "SYS_NAME", "")
        return name.replace("MiniOS Lite", "").strip() or name
    except Exception:
        return ""


class ChangelogMixin:
    """混进主窗口：self.changelog() 打开更新日志"""

    def changelog(self):
        # 已经开着就提到前面，不叠第二个窗
        old = getattr(self, "_changelog_win", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.deiconify()
                    old.lift()
                    old.focus_force()
                    return old
            except Exception:
                pass

        win = self.register_window(tk.Toplevel(self.root))
        self._changelog_win = win
        win.title("📜 更新日志")
        win.geometry("660x640")
        win.minsize(560, 420)
        win.configure(bg=Theme.BG_MAIN)

        header = tk.Frame(win, bg=Theme.BG_CARD, height=58)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="📜 更新日志", font=("微软雅黑", 16, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=13)
        self._cl_cur = tk.StringVar(value="当前 " + (current_version_text() or "?"))
        tk.Label(header, textvariable=self._cl_cur, font=("Consolas", 11, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.ACCENT).pack(side=tk.RIGHT, padx=18)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        self._cl_src = tk.StringVar(value="")
        tk.Label(body, textvariable=self._cl_src, font=("微软雅黑", 8),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(0, 6))

        box = tk.Frame(body, bg=Theme.BG_PANEL)
        box.pack(fill=tk.BOTH, expand=True)
        self._cl_text = tk.Text(
            box, bg=Theme.BG_PANEL, fg=Theme.TEXT, bd=0, relief=tk.FLAT,
            wrap="word", padx=12, pady=10,
            font=("微软雅黑", 10), insertbackground=Theme.TEXT,
            spacing1=1, spacing3=3, cursor="arrow",
        )
        sb = tk.Scrollbar(box, command=self._cl_text.yview)
        self._cl_text.configure(yscrollcommand=sb.set)
        self._cl_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self._cl_text.tag_configure(
            "ver", font=("Consolas", 13, "bold"), foreground=Theme.ACCENT,
            spacing1=14, spacing3=4)
        self._cl_text.tag_configure(
            "date", font=("Consolas", 9), foreground=Theme.TEXT_DIM)
        self._cl_text.tag_configure(
            "latest", font=("微软雅黑", 8, "bold"), foreground=Theme.BTN_SUCCESS)
        self._cl_text.tag_configure(
            "item", font=("微软雅黑", 10), foreground=Theme.TEXT,
            lmargin1=20, lmargin2=38, spacing3=3)
        self._cl_text.tag_configure(
            "none", font=("微软雅黑", 10), foreground=Theme.TEXT_DIM)

        row = tk.Frame(body, bg=Theme.BG_MAIN)
        row.pack(fill=tk.X, pady=(10, 0))
        tk.Button(row, text="🔄 重新读取", command=self.changelog_render,
                  font=("微软雅黑", 10, "bold"), bg=Theme.BTN_DEFAULT, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=11, pady=6
                  ).pack(side=tk.LEFT)
        tk.Button(row, text="🛒 系统更新", command=self._changelog_updater,
                  font=("微软雅黑", 10, "bold"), bg=Theme.BTN_PRIMARY, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=11, pady=6
                  ).pack(side=tk.LEFT, padx=8)
        tk.Button(row, text="关闭", command=lambda: win._on_close(),
                  font=("微软雅黑", 10, "bold"), bg=Theme.BTN_DANGER, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=6, pady=6
                  ).pack(side=tk.RIGHT)

        # 滚轮：只有鼠标在日志区才滚，不抢别的窗口
        self._cl_text.bind("<MouseWheel>", self._changelog_wheel)

        self.changelog_render()
        win.after(120, lambda: self._cl_text.see("1.0"))
        return win

    def _changelog_updater(self):
        try:
            import updater
            updater.open_updater(self)
        except Exception as e:
            try:
                from tkinter import messagebox
                messagebox.showerror("打不开", f"系统更新模块不可用：{e}")
            except Exception:
                pass

    def _changelog_wheel(self, event):
        try:
            self._cl_text.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass
        return "break"

    def changelog_render(self):
        """重新读文件并填进文本框（刷新按钮和打开窗口共用）"""
        t = self._cl_text
        if t is None:
            return
        versions, src = load_versions()
        try:
            self._cl_src.set("来源：" + src)
        except Exception:
            pass
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not versions:
            t.insert("end", "还没有更新日志。\n", "none")
            t.insert("end", "在项目根目录建一个 CHANGELOG.md，按「## v2.4 · 2026-11-28」的"
                            "格式写版本，这里就会自动显示。\n", "none")
            t.configure(state="disabled")
            return
        for i, v in enumerate(versions):
            t.insert("end", v["version"], "ver")
            if i == 0:
                t.insert("end", "  最新", "latest")
            if v["date"]:
                t.insert("end", "  " + v["date"] + "\n", "date")
            else:
                t.insert("end", "\n")
            items = v["items"] or ["（这个版本没写说明）"]
            for item in items:
                t.insert("end", "• " + item + "\n", "item")
        t.configure(state="disabled")


# ======================================================================
# 4. 简易浏览器 BrowserMixin
# ======================================================================

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MiniOS-Browser/1.0"
HOME_TITLE = "MiniOS 浏览器"
SEARCH_URL = "https://cn.bing.com/search?q={q}"
MAX_BYTES = 4 * 1024 * 1024

QUICK_LINKS = [
    ("必应", "https://cn.bing.com/"),
    ("GitHub", "https://github.com/"),
    ("Open-Meteo", "https://open-meteo.com/"),
    ("维基百科", "https://zh.wikipedia.org/"),
]

# 这些标签前后的文字要断开，否则整页挤成一大坨
BLOCK_TAGS = r"br|p|div|li|tr|td|h1|h2|h3|h4|h5|h6|ul|ol|table|section|article|header|footer|pre|blockquote"
DROP_RE = re.compile(r"<(script|style|svg|iframe)[^>]*>.*?</\1>", re.I | re.S)
BLOCK_RE = re.compile(r"</?(%s)[^>]*>" % BLOCK_TAGS, re.I)
TAG_RE = re.compile(r"<[^>]+>")
# 标题里的 emoji 在 h1 字号下会被撑成一大坨，单独剔掉
EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF]")


def clean_title(text):
    text = EMOJI_RE.sub("", text or "")
    text = SPACE_RE.sub(" ", text).strip()
    return text
A_RE = re.compile(r"<a\s[^>]*href=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
CHARSET_RE = re.compile(r"charset=[\"']?([\w-]+)", re.I)
SPACE_RE = re.compile(r"[ \t\u00a0]{2,}")
BLANK_RE = re.compile(r"\n{3,}")


def normalize_url(text):
    """用户输入 → 真正要抓的地址。像关键词就当搜索词。"""
    text = (text or "").strip()
    if not text:
        return HOME_TITLE
    if re.match(r"^https?://", text, re.I):
        return text
    if text == "about:home":
        return HOME_TITLE
    # 带点且没有空格，按域名补协议
    if "." in text and " " not in text:
        return "http://" + text
    return SEARCH_URL.format(q=urllib.parse.quote(text))


def fetch(url, timeout=14):
    """返回 (最终地址, 文本, 编码)——只接受文本页面"""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
        "Accept-Encoding": "identity",      # 不要 gzip，省得解压
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(MAX_BYTES + 1)
        final = resp.geturl()
        ctype = resp.headers.get("Content-Type", "")
        charset = ""
        m = CHARSET_RE.search(ctype)
        if m:
            charset = m.group(1)
    if len(data) > MAX_BYTES:
        raise RuntimeError("页面超过 4MB，太大了，不读了")
    if not (ctype.startswith("text/") or "html" in ctype or "xml" in ctype or not ctype):
        raise RuntimeError(f"这个地址不是网页（{ctype or '未知类型'}），用系统浏览器打开它吧")

    if "html" in ctype or "xml" in ctype or ctype.startswith("text/html"):
        m2 = CHARSET_RE.search(data[:4000].decode("latin-1", "ignore"))
        if m2 and not charset:
            charset = m2.group(1)
    for enc in (charset, "utf-8", "gb18030", "latin-1"):
        if not enc:
            continue
        try:
            return final, data.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    return final, data.decode("utf-8", "replace"), "utf-8"


def html_to_blocks(text):
    """HTML → (标题, [(kind, 文本)], [(文字, 绝对链接)])"""
    title = ""
    m = TITLE_RE.search(text)
    if m:
        title = html_mod.unescape(TAG_RE.sub("", m.group(1))).strip()

    links = []
    for href, label in A_RE.findall(text):
        label = html_mod.unescape(TAG_RE.sub("", label)).strip()
        label = SPACE_RE.sub(" ", label)
        if not label or len(label) > 60:
            continue
        links.append([label, href])

    body = DROP_RE.sub("\n", text)
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    body = BLOCK_RE.sub("\n", body)
    body = TAG_RE.sub("", body)
    body = html_mod.unescape(body)
    body = SPACE_RE.sub(" ", body)
    body = "\n".join(line.strip() for line in body.splitlines())
    body = BLANK_RE.sub("\n\n", body).strip()

    blocks = []
    for para in body.split("\n\n"):
        para = para.strip()
        if len(para) < 2:
            continue
        blocks.append(("p", para))
    return title, blocks, links


class BrowserMixin:
    """混进主窗口：self.browser() 打开浏览器"""

    def browser(self):
        old = getattr(self, "_browser_win", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.deiconify()
                    old.lift()
                    old.focus_force()
                    return old
            except Exception:
                pass

        win = self.register_window(tk.Toplevel(self.root))
        self._browser_win = win
        win.title("🌐 浏览器")
        win.geometry("880x640")
        win.minsize(620, 420)
        win.configure(bg=Theme.BG_MAIN)

        # ---------- 工具条 ----------
        bar = tk.Frame(win, bg=Theme.BG_CARD)
        bar.pack(fill=tk.X)
        self._br_back = self._br_tool(bar, "←", self.browser_back)
        self._br_fwd = self._br_tool(bar, "→", self.browser_forward)
        self._br_reload = self._br_tool(bar, "⟳", self.browser_reload)
        self._br_home = self._br_tool(bar, "🏠", self.browser_home)

        self._br_url = tk.StringVar(value="输入网址或关键词，回车搜索")
        entry_box = tk.Frame(bar, bg=Theme.BG_PANEL,
                             highlightbackground=Theme.BG_HOVER, highlightthickness=1)
        entry_box.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 6), pady=8)
        self._br_entry = tk.Entry(entry_box, textvariable=self._br_url,
                                  font=("微软雅黑", 10), bg=Theme.BG_PANEL,
                                  fg=Theme.TEXT, insertbackground=Theme.ACCENT,
                                  relief=tk.FLAT, bd=0)
        self._br_entry.pack(fill=tk.X, padx=8, pady=5)
        self._br_entry.bind("<Return>", lambda e: self.browser_go())
        self._br_entry.bind("<Control-a>", lambda e: (self._br_entry.select_range(0, "end"), "break")[1])

        tk.Button(bar, text="打开", command=self.browser_go,
                  font=("微软雅黑", 9, "bold"), bg=Theme.BTN_PRIMARY, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=6, pady=4
                  ).pack(side=tk.LEFT, pady=8)
        tk.Button(bar, text="系统浏览器", command=self.browser_external,
                  font=("微软雅黑", 9), bg=Theme.BTN_DEFAULT, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=10, pady=4
                  ).pack(side=tk.LEFT, padx=(6, 10), pady=8)

        # ---------- 正文 ----------
        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 4))
        self._br_text = tk.Text(
            body, bg=Theme.BG_PANEL, fg=Theme.TEXT, bd=0, relief=tk.FLAT,
            wrap="word", padx=14, pady=10, font=("微软雅黑", 10),
            insertbackground=Theme.TEXT, cursor="arrow",
            spacing1=2, spacing3=6, undo=False,
        )
        sb = tk.Scrollbar(body, command=self._br_text.yview, width=10,
                          bg=Theme.BG_CARD, troughcolor=Theme.BG_MAIN,
                          activebackground=Theme.BG_HOVER, bd=0,
                          relief=tk.FLAT, highlightthickness=0)
        self._br_text.configure(yscrollcommand=sb.set)
        self._br_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self._br_text.tag_configure("h1", font=("微软雅黑", 15, "bold"), foreground=Theme.ACCENT,
                                    spacing1=10, spacing3=8)
        self._br_text.tag_configure("p", font=("微软雅黑", 10), foreground=Theme.TEXT,
                                    lmargin1=2, lmargin2=2)
        self._br_text.tag_configure("dim", font=("微软雅黑", 8), foreground=Theme.TEXT_DIM)
        self._br_text.tag_configure("link", font=("微软雅黑", 10), foreground="#7ec8ff",
                                    underline=True)
        self._br_text.tag_configure("sep", font=("微软雅黑", 10), foreground=Theme.TEXT_DIM)

        # ---------- 状态栏 ----------
        self._br_status = tk.StringVar(value="就绪")
        tk.Label(win, textvariable=self._br_status, font=("微软雅黑", 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w"
                 ).pack(fill=tk.X, padx=12, pady=(0, 6))

        # ---------- 状态 ----------
        self._br_q = queue.Queue()
        self._br_busy = False
        self._br_push = False
        self._br_history = []
        self._br_pos = -1
        self._br_links = {}
        self._br_link_no = 0
        self._br_page_url = ""
        self._br_text.bind("<Button-1>", self._br_click)
        self._br_text.bind("<MouseWheel>", self._br_wheel)

        self.browser_home()
        win.after(80, self._br_pump)
        return win

    # ------------------------------------------------------------ 小部件
    def _br_tool(self, parent, text, cmd):
        b = tk.Button(parent, text=text, command=cmd,
                      font=("微软雅黑", 11), bg=Theme.BG_CARD, fg=Theme.TEXT,
                      activebackground=Theme.BG_HOVER, activeforeground=Theme.TEXT,
                      relief=tk.FLAT, bd=0, cursor="hand2", width=3, pady=4)
        b.pack(side=tk.LEFT, padx=(2, 0), pady=8)
        b.bind("<Enter>", lambda e, w=b: w.config(bg=Theme.BG_HOVER))
        b.bind("<Leave>", lambda e, w=b: w.config(bg=Theme.BG_CARD))
        return b

    def _br_wheel(self, event):
        try:
            self._br_text.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass
        return "break"

    def _br_click(self, event):
        """点到 link tag 就跳转"""
        try:
            idx = self._br_text.index(f"@{event.x},{event.y}")
            tags = self._br_text.tag_names(idx)
            for name in tags:
                if name.startswith("lk") and name[2:].isdigit():
                    url = self._br_links.get(name)
                    if url:
                        self.browser_open(url, push=True)
                        return "break"
        except Exception:
            pass
        return None

    # ------------------------------------------------------------ 渲染
    def _br_write(self, title, blocks, links, final_url="", note=""):
        t = self._br_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self._br_links = {}
        self._br_link_no = 0

        shown = clean_title(title) or (title or "").strip()

        if shown:
            t.insert("end", shown + "\n", "h1")
        if note:
            t.insert("end", note + "\n", "dim")
        if final_url:
            t.insert("end", final_url + "\n", "dim")

        for kind, para in blocks:
            # 页面自己的大标题已经在最上面显示过了，正文里再来一次很难看
            if clean_title(para) and clean_title(para) == shown:
                continue
            t.insert("end", para + "\n", "p")

        if links:
            t.insert("end", "本页链接（点一下就打开）\n", "sep")
            for label, href in links[:40]:
                name = f"lk{self._br_link_no}"
                self._br_link_no += 1
                self._br_links[name] = href
                t.insert("end", "• " + label + "\n", ("link", name))
        t.configure(state="disabled")
        t.see("1.0")

    def browser_home(self):
        blocks = [
            ("p", "地址栏输入网址（可以不带 http://），或者直接打一句话当搜索词，回车就行。"),
            ("p", "这个浏览器只能读文字和链接，页面样式、图片、需要 JS 的内容都拿不到；"
                  "碰上那种站点，点右上角「系统浏览器」用真实的浏览器打开。"),
            ("p", "下面几个是常用入口："),
        ]
        t = self._br_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self._br_links = {}
        self._br_link_no = 0
        t.insert("end", HOME_TITLE + "\n", "h1")
        for kind, para in blocks:
            t.insert("end", para + "\n\n", "p")
        for label, url in QUICK_LINKS:
            name = f"lk{self._br_link_no}"
            self._br_link_no += 1
            self._br_links[name] = url
            t.insert("end", "• " + label + "  ", ("link", name))
            t.insert("end", url + "\n", "dim")
        t.configure(state="disabled")
        self._br_url.set("")
        self._br_status.set("开始页")
        self._br_page_url = ""

    # ------------------------------------------------------------ 动作
    def browser_go(self):
        url = normalize_url(self._br_url.get())
        if url == HOME_TITLE:
            self.browser_home()
            return
        self.browser_open(url, push=True)

    def browser_open(self, url, push=True):
        if self._br_busy:
            self._br_status.set("上一个页面还没读完，稍等")
            return
        self._br_busy = True
        self._br_push = bool(push)
        self._br_status.set("正在读取 " + url)
        try:
            self._br_url.set(url)
        except Exception:
            pass

        def work():
            t0 = time.time()
            try:
                final, text, enc = fetch(url)
                title, blocks, links = html_to_blocks(text)
                links = [(l, urllib.parse.urljoin(final, h)) for l, h in links]
                self._br_q.put(("ok", final, title, blocks, links, time.time() - t0, enc, url))
            except urllib.error.HTTPError as e:
                self._br_q.put(("err", url, f"HTTP {e.code}（{e.reason}）"))
            except urllib.error.URLError as e:
                self._br_q.put(("err", url, f"连不上：{e.reason}"))
            except Exception as e:
                self._br_q.put(("err", url, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _br_pump(self):
        try:
            while True:
                item = self._br_q.get_nowait()
                self._br_busy = False
                if item[0] == "ok":
                    _, final, title, blocks, links, cost, enc, asked = item
                    if not blocks and not links:
                        blocks = [("p", "这个页面没读出正文（可能整页都是脚本或图片），"
                                       "换「系统浏览器」打开更靠谱。")]
                    self._br_write(title or final, blocks, links, final,
                                   note=f"读取 {cost * 1000:.0f} ms · {enc}")
                    self._br_status.set(f"完成  {final}")
                    self._br_page_url = final
                    if asked != final:
                        self._br_url.set(final)
                    if self._br_push:
                        self._br_history = self._br_history[:self._br_pos + 1]
                        self._br_history.append(final)
                        self._br_pos = len(self._br_history) - 1
                    elif not self._br_history:
                        self._br_history = [final]
                        self._br_pos = 0
                else:
                    _, url, msg = item
                    self._br_status.set("读取失败：" + msg)
                    self._br_write("打不开这个页面", [
                        ("p", msg),
                        ("p", "可以试试：检查代理/网络，或者点「系统浏览器」用真浏览器打开。"),
                    ], [], note=url)
        except queue.Empty:
            pass
        win = getattr(self, "_browser_win", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.after(80, self._br_pump)
            except Exception:
                pass

    def browser_back(self):
        if self._br_pos > 0:
            self._br_pos -= 1
            self.browser_open(self._br_history[self._br_pos], push=False)

    def browser_forward(self):
        if self._br_pos + 1 < len(self._br_history):
            self._br_pos += 1
            self.browser_open(self._br_history[self._br_pos], push=False)

    def browser_reload(self):
        url = self._br_page_url or self._br_url.get().strip()
        if url:
            self.browser_open(url, push=False)

    def browser_external(self):
        url = self._br_page_url or self._br_url.get().strip()
        if not url:
            self._br_status.set("先输入个网址")
            return
        try:
            import webbrowser
            webbrowser.open(normalize_url(url))
            self._br_status.set("已交给系统浏览器：" + url)
        except Exception as e:
            self._br_status.set("调用系统浏览器失败：" + str(e))
