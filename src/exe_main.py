# -*- coding: utf-8 -*-
"""MiniOS Lite EXE —— 精简、单文件版。

保留：桌面、任务栏、开始菜单、文件管理器、记事本、计算器、设置、关于。
移除：游戏、浏览器 / WebView、更新器、Defender、插件、小组件、多工作区、
      登录 / 开机动画、天气、Python 编辑器、进程管理器等。
"""
import ast
import datetime
import json
import os
import sys
import traceback
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import minios_ui
from minios_ui import Theme, UI_FONT, UI_MONO, fit_window
from icons_data import ICONS

APP_NAME = "MiniOS Lite EXE"
VERSION = "1.0.0"
BRANCH_URL = "https://github.com/pandajunjie/MiniOSLite/tree/exe-lite"

if getattr(sys, "frozen", False):
    _base = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "MiniOSLiteEXE"
    _asset_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
else:
    _base = Path(__file__).resolve().parent.parent / "data"
    _asset_root = Path(__file__).resolve().parent.parent
ICON_PATH = _asset_root / "assets" / "minios.ico"
DATA_DIR = _base
DISK_DIR = DATA_DIR / "disk"
SETTINGS_PATH = DATA_DIR / "settings.json"

DEFAULT_SETTINGS = {"wallpaper": "#1a1a2e"}
WALLPAPERS = [
    ("#1a1a2e", "深空蓝"),
    ("#101820", "石墨黑"),
    ("#0b1f33", "午夜蓝"),
    ("#1b2a1f", "森林绿"),
    ("#2b1a2e", "暗紫"),
    ("#eef1f7", "浅灰"),
]
TEXT_SUFFIX = {".txt", ".md", ".py", ".json", ".csv", ".log", ".ini", ".yaml", ".yml"}


def _load_settings():
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {**DEFAULT_SETTINGS, **data}
    except Exception:
        pass
    return dict(DEFAULT_SETTINGS)


def _save_settings(data):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SETTINGS_PATH)
    except Exception:
        pass


def _ensure_disk():
    DISK_DIR.mkdir(parents=True, exist_ok=True)
    welcome = DISK_DIR / "欢迎.txt"
    if not welcome.exists():
        welcome.write_text(
            "这里是 MiniOS Lite EXE 的虚拟磁盘。\n"
            "可以新建文本、保存文件；数据保存在本机用户目录下。\n",
            encoding="utf-8",
        )


def _text_color_for(bg):
    try:
        r, g, b = (int(bg[i:i + 2], 16) for i in (1, 3, 5))
        return "#111827" if (r * 299 + g * 587 + b * 114) / 1000 > 145 else "#ffffff"
    except Exception:
        return "#ffffff"


def _safe_eval(expr):
    tree = ast.parse(expr, mode="eval")
    allowed = (
        ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
        ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
        ast.Mod, ast.Pow, ast.USub, ast.UAdd,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError("只支持数字和四则运算")
    return eval(compile(tree, "<calc>", "eval"), {"__builtins__": {}}, {})


class MiniOSApp:
    def __init__(self):
        self.prefs = _load_settings()
        self.wallpaper = self.prefs.get("wallpaper", "#1a1a2e")
        self.windows = []
        self.icon_cache = {}
        self.icon_tiles = []
        self.icon_labels = []
        self.cascade = 0
        self.start_visible = False

        _ensure_disk()

        self.root = tk.Tk()
        self.root.title(f"{APP_NAME} v{VERSION}")
        self.root.configure(bg=Theme.BG_MAIN)
        fit_window(self.root, 1100, 720, min_w=860, min_h=560)
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        self._set_window_icon(self.root)

        self._build_taskbar()
        self._build_desktop()
        self._build_start_menu()
        self._tick_clock()

    # ---------------- 基础 ----------------
    def _set_window_icon(self, win):
        try:
            if ICON_PATH.exists():
                win.iconbitmap(default=str(ICON_PATH))
                return
        except Exception:
            pass
        try:
            img = self.icon("关于 MiniOS")
            if img:
                win.iconphoto(True, img)
        except Exception:
            pass

    def icon(self, name, size=48):
        key = (name, size)
        if key in self.icon_cache:
            return self.icon_cache[key]
        b64 = ICONS.get(name)
        if not b64:
            return None
        try:
            img = tk.PhotoImage(data=b64)
            if size == 24:
                img = img.subsample(2, 2)
            elif size != 48:
                factor = max(1, round(48 / size))
                img = img.subsample(factor, factor)
            self.icon_cache[key] = img
            return img
        except Exception:
            return None

    def make_button(self, parent, text, command, bg=None, width=None, font_size=10):
        bg = bg or Theme.BTN_DEFAULT
        btn = tk.Button(
            parent, text=text, command=command,
            bg=bg, fg="#ffffff", activebackground=Theme.BG_HOVER,
            activeforeground="#ffffff", relief="flat", bd=0,
            cursor="hand2", font=(UI_FONT, font_size, "bold"),
            padx=10, pady=5,
        )
        if width:
            btn.configure(width=width)
        btn.bind("<Enter>", lambda e: btn.configure(bg=Theme.BG_HOVER))
        btn.bind("<Leave>", lambda e: btn.configure(bg=bg))
        return btn

    def _tick_clock(self):
        try:
            self.clock_var.set(datetime.datetime.now().strftime("%m-%d  %H:%M"))
            self.root.after(1000, self._tick_clock)
        except Exception:
            pass

    # ---------------- 桌面 ----------------
    def _build_desktop(self):
        self.desktop = tk.Frame(self.root, bg=self.wallpaper)
        self.desktop.grid(row=0, column=0, sticky="nsew")
        self.icon_area = tk.Frame(self.desktop, bg=self.wallpaper)
        self.icon_area.place(x=18, y=18)

        apps = [
            ("文件管理器", "文件管理器", self.open_files),
            ("记事本", "记事本", self.open_notepad),
            ("计算器", "计算器", self.open_calculator),
            ("设置中心", "设置中心", self.open_settings),
            ("关于 MiniOS", "关于 MiniOS", self.open_about),
        ]
        fg = _text_color_for(self.wallpaper)
        for idx, (name, icon_name, command) in enumerate(apps):
            tile = tk.Frame(
                self.icon_area, bg=self.wallpaper, width=92, height=98,
                highlightthickness=1, highlightbackground=self.wallpaper,
                cursor="hand2",
            )
            tile.grid(row=idx // 6, column=idx % 6, padx=4, pady=4)
            tile.grid_propagate(False)
            img = self.icon(icon_name)
            pic = tk.Label(tile, image=img, bg=self.wallpaper, cursor="hand2")
            pic.pack(pady=(10, 3))
            lab = tk.Label(
                tile, text=name, bg=self.wallpaper, fg=fg,
                font=(UI_FONT, 9), wraplength=82, cursor="hand2",
            )
            lab.pack()
            for w in (tile, pic, lab):
                w.bind("<Button-1>", lambda e, c=command: c())
                w.bind("<Enter>", lambda e, t=tile: self._tile_hover(t, True))
                w.bind("<Leave>", lambda e, t=tile: self._tile_hover(t, False))
            self.icon_tiles.append(tile)
            self.icon_labels.append(lab)

        tk.Label(
            self.desktop, text="MiniOS Lite EXE · 精简版",
            bg=self.wallpaper, fg=_text_color_for(self.wallpaper),
            font=(UI_FONT, 10), anchor="se",
        ).place(relx=1.0, rely=1.0, anchor="se", x=-18, y=-18)

    def _tile_hover(self, tile, on):
        try:
            tile.configure(highlightbackground=Theme.ACCENT if on else self.wallpaper,
                           bg=Theme.BG_HOVER if on else self.wallpaper)
            for child in tile.winfo_children():
                child.configure(bg=Theme.BG_HOVER if on else self.wallpaper)
        except Exception:
            pass

    def _refresh_icon_colors(self):
        fg = _text_color_for(self.wallpaper)
        self.desktop.configure(bg=self.wallpaper)
        self.icon_area.configure(bg=self.wallpaper)
        for tile in self.icon_tiles:
            tile.configure(bg=self.wallpaper, highlightbackground=self.wallpaper)
            for child in tile.winfo_children():
                child.configure(bg=self.wallpaper)
        for lab in self.icon_labels:
            lab.configure(fg=fg)

    # ---------------- 任务栏 / 开始菜单 ----------------
    def _build_taskbar(self):
        self.taskbar = tk.Frame(self.root, bg=Theme.TASKBAR, height=48)
        self.taskbar.grid(row=1, column=0, sticky="ew")
        self.taskbar.grid_propagate(False)

        self.start_btn = tk.Button(
            self.taskbar, text="⬢  开始", command=self.toggle_start,
            bg=Theme.START_BG, fg=Theme.TEXT, activebackground=Theme.START_HOVER,
            activeforeground=Theme.TEXT, relief="flat", bd=0,
            font=(UI_FONT, 10, "bold"), padx=14, cursor="hand2",
        )
        self.start_btn.pack(side=tk.LEFT, fill=tk.Y)
        self.start_btn.bind("<Enter>", lambda e: self.start_btn.configure(bg=Theme.START_HOVER))
        self.start_btn.bind("<Leave>", lambda e: self.start_btn.configure(bg=Theme.START_BG))

        self.task_frame = tk.Frame(self.taskbar, bg=Theme.TASKBAR)
        self.task_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)

        self.clock_var = tk.StringVar(value="")
        tk.Label(
            self.taskbar, textvariable=self.clock_var, bg=Theme.TASKBAR,
            fg=Theme.TEXT_DIM, font=(UI_MONO, 9), padx=12,
        ).pack(side=tk.RIGHT, fill=tk.Y)

    def _build_start_menu(self):
        self.start_menu = tk.Frame(
            self.root, bg=Theme.START_BG, bd=1, relief=tk.SOLID,
            highlightthickness=0,
        )
        tk.Label(
            self.start_menu, text="MiniOS Lite EXE", bg=Theme.START_BG,
            fg=Theme.TEXT, font=(UI_FONT, 13, "bold"), anchor="w",
        ).pack(fill=tk.X, padx=14, pady=(12, 2))
        tk.Label(
            self.start_menu, text="精简版 · 只保留常用工具", bg=Theme.START_BG,
            fg=Theme.TEXT_DIM, font=(UI_FONT, 9), anchor="w",
        ).pack(fill=tk.X, padx=16, pady=(0, 8))

        self.search_var = tk.StringVar()
        entry = tk.Entry(
            self.start_menu, textvariable=self.search_var, bg=Theme.BG_PANEL,
            fg=Theme.TEXT, insertbackground=Theme.TEXT, relief="flat",
            font=(UI_FONT, 10),
        )
        entry.pack(fill=tk.X, padx=12, pady=(0, 8), ipady=5)
        entry.bind("<KeyRelease>", lambda e: self._fill_start_list())
        entry.bind("<Escape>", lambda e: self.toggle_start(False))
        self.start_search = entry

        self.start_list = tk.Frame(self.start_menu, bg=Theme.START_BG)
        self.start_list.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self._fill_start_list()
        self.start_menu.place_forget()

    def _fill_start_list(self):
        for child in self.start_list.winfo_children():
            child.destroy()
        q = self.search_var.get().strip().lower()
        apps = [
            ("文件管理器", "文件管理器", self.open_files),
            ("记事本", "记事本", self.open_notepad),
            ("计算器", "计算器", self.open_calculator),
            ("设置中心", "设置中心", self.open_settings),
            ("关于 MiniOS", "关于 MiniOS", self.open_about),
        ]
        shown = 0
        for name, icon_name, cmd in apps:
            if q and q not in name.lower():
                continue
            btn = tk.Button(
                self.start_list, text="  " + name, image=self.icon(icon_name, 24),
                compound=tk.LEFT, anchor="w", command=lambda c=cmd: self._launch(c),
                bg=Theme.START_BG, fg=Theme.TEXT, activebackground=Theme.START_HOVER,
                activeforeground=Theme.TEXT, relief="flat", bd=0,
                font=(UI_FONT, 10), padx=10, pady=7, cursor="hand2",
            )
            btn.pack(fill=tk.X, pady=1)
            shown += 1
        if not shown:
            tk.Label(
                self.start_list, text="没有匹配的应用", bg=Theme.START_BG,
                fg=Theme.TEXT_DIM, font=(UI_FONT, 9),
            ).pack(pady=12)

    def _launch(self, command):
        self.toggle_start(False)
        command()

    def toggle_start(self, force=None):
        want = (not self.start_visible) if force is None else bool(force)
        if want:
            self.start_menu.place(x=8, rely=1.0, y=-56, anchor="sw", width=380, height=370)
            self.start_menu.lift()
            self.start_visible = True
            try:
                self.start_search.focus_set()
            except Exception:
                pass
        else:
            self.start_menu.place_forget()
            self.start_visible = False

    # ---------------- 窗口 ----------------
    def _new_window(self, title, width, height, icon_name="关于 MiniOS"):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=Theme.BG_MAIN)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        off = (self.cascade % 6) * 24
        self.cascade += 1
        width = min(width, max(520, sw - 80))
        height = min(height, max(360, sh - 140))
        x = max(0, (sw - width) // 2 + off - 60)
        y = max(0, (sh - height) // 2 + off - 60)
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.minsize(420, 300)
        self._set_window_icon(win)
        win.protocol("WM_DELETE_WINDOW", lambda w=win: self._close_window(w))
        win.bind("<FocusIn>", lambda e, w=win: self._mark_active(w))

        btn = tk.Button(
            self.task_frame, text=(title[:14] + "…") if len(title) > 14 else title,
            command=lambda w=win: self._focus_window(w),
            bg=Theme.BG_CARD, fg=Theme.TEXT, activebackground=Theme.BG_HOVER,
            activeforeground=Theme.TEXT, relief="flat", bd=0,
            font=(UI_FONT, 9), padx=9, pady=4, cursor="hand2",
        )
        btn.pack(side=tk.LEFT, padx=2, pady=7)
        win._task_btn = btn
        self.windows.append(win)
        self._mark_active(win)
        return win

    def _mark_active(self, win):
        for w in list(self.windows):
            try:
                if not w.winfo_exists():
                    continue
                active = (w is win)
                w._task_btn.configure(bg=Theme.BG_HOVER if active else Theme.BG_CARD)
            except Exception:
                pass

    def _focus_window(self, win):
        try:
            if win.state() == "iconic":
                win.deiconify()
            win.lift()
            win.focus_force()
            self._mark_active(win)
        except Exception:
            pass

    def _close_window(self, win):
        try:
            btn = getattr(win, "_task_btn", None)
            if btn is not None:
                btn.destroy()
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass
        try:
            self.windows.remove(win)
        except ValueError:
            pass
        if self.windows:
            self._mark_active(self.windows[-1])

    # ---------------- 文件管理器 ----------------
    def open_files(self):
        win = self._new_window("文件管理器", 760, 520, "文件管理器")
        current = [DISK_DIR]
        files_ref = [[]]
        path_var = tk.StringVar(value=str(current[0]))

        bar = tk.Frame(win, bg=Theme.BG_MAIN)
        bar.pack(fill=tk.X, padx=12, pady=10)
        self.make_button(bar, "↑ 上一级", lambda: go_up(), Theme.BTN_DEFAULT,
                         width=9).pack(side=tk.LEFT)
        self.make_button(bar, "＋ 新建文件夹", lambda: new_folder(), Theme.BTN_PRIMARY,
                         width=12).pack(side=tk.LEFT, padx=6)
        self.make_button(bar, "⟳ 刷新", lambda: refresh(), Theme.BTN_DEFAULT,
                         width=7).pack(side=tk.LEFT)

        tk.Label(
            win, textvariable=path_var, bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
            font=(UI_FONT, 9), anchor="w",
        ).pack(fill=tk.X, padx=14, pady=(0, 6))

        box = tk.Frame(win, bg=Theme.BG_PANEL)
        box.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))
        lb = tk.Listbox(
            box, bg=Theme.BG_PANEL, fg=Theme.TEXT, selectbackground=Theme.BG_HOVER,
            selectforeground=Theme.TEXT, bd=0, relief=tk.FLAT,
            font=(UI_FONT, 10), activestyle="none", highlightthickness=0,
        )
        sb = tk.Scrollbar(box, command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0), pady=8)
        sb.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 4), pady=8)
        lb.bind("<Double-Button-1>", lambda e: open_selected())

        def refresh():
            p = current[0]
            path_var.set(str(p))
            lb.delete(0, tk.END)
            try:
                files = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            except Exception as e:
                messagebox.showerror("读取失败", str(e), parent=win)
                return
            files_ref[0] = files
            for f in files:
                try:
                    is_dir = f.is_dir()
                except Exception:
                    is_dir = False
                lb.insert(tk.END, ("📁  " if is_dir else "📄  ") + f.name)

        def go_up():
            p = current[0]
            if p != DISK_DIR and p.parent != p:
                current[0] = p.parent
                refresh()

        def new_folder():
            name = simpledialog.askstring("新建文件夹", "文件夹名称：", parent=win)
            if not name:
                return
            try:
                (current[0] / name).mkdir()
                refresh()
            except Exception as e:
                messagebox.showerror("创建失败", str(e), parent=win)

        def open_selected():
            sel = lb.curselection()
            if not sel:
                return
            try:
                path = files_ref[0][sel[0]]
            except Exception:
                return
            if path.is_dir():
                current[0] = path
                refresh()
            elif path.suffix.lower() in TEXT_SUFFIX:
                self.open_notepad(path)
            else:
                try:
                    os.startfile(str(path))
                except Exception as e:
                    messagebox.showerror("打开失败", str(e), parent=win)

        refresh()

    # ---------------- 记事本 ----------------
    def open_notepad(self, path=None):
        win = self._new_window("记事本", 720, 540, "记事本")
        current = [Path(path) if path else None]

        bar = tk.Frame(win, bg=Theme.BG_MAIN)
        bar.pack(fill=tk.X, padx=12, pady=8)
        text = tk.Text(
            win, bg="#0b1220", fg="#e5e7eb", insertbackground="#ffffff",
            relief="flat", bd=0, undo=True, wrap="word",
            font=("Consolas", 11), padx=10, pady=8,
        )
        sb = tk.Scrollbar(win, command=text.yview)
        text.configure(yscrollcommand=sb.set)
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0), pady=(0, 12))
        sb.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 12), pady=(0, 12))
        status = tk.StringVar(value="新文件")

        def refresh_title():
            name = current[0].name if current[0] else "未命名"
            win.title(f"{name} - 记事本")
            status.set(str(current[0]) if current[0] else "新文件")

        def new_file():
            current[0] = None
            text.delete("1.0", tk.END)
            refresh_title()

        def open_file():
            p = filedialog.askopenfilename(
                parent=win, initialdir=str(DISK_DIR),
                filetypes=[("文本文件", "*.txt *.md *.py *.json *.csv *.log"), ("所有文件", "*.*")],
            )
            if not p:
                return
            try:
                content = Path(p).read_text(encoding="utf-8", errors="replace")
            except Exception as e:
                messagebox.showerror("打开失败", str(e), parent=win)
                return
            current[0] = Path(p)
            text.delete("1.0", tk.END)
            text.insert("1.0", content)
            refresh_title()

        def save_file():
            p = current[0]
            if p is None:
                p = filedialog.asksaveasfilename(
                    parent=win, initialdir=str(DISK_DIR), defaultextension=".txt",
                    filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
                )
                if not p:
                    return
                current[0] = Path(p)
            try:
                Path(p).write_text(text.get("1.0", "end-1c"), encoding="utf-8")
                refresh_title()
                status.set(f"已保存：{p}")
            except Exception as e:
                messagebox.showerror("保存失败", str(e), parent=win)

        self.make_button(bar, "新建", new_file, Theme.BTN_DEFAULT, width=6).pack(side=tk.LEFT)
        self.make_button(bar, "打开", open_file, Theme.BTN_PRIMARY, width=6).pack(side=tk.LEFT, padx=6)
        self.make_button(bar, "保存", save_file, Theme.BTN_SUCCESS, width=6).pack(side=tk.LEFT)
        tk.Label(bar, textvariable=status, bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
                 font=(UI_FONT, 9), anchor="e").pack(side=tk.RIGHT)

        win.bind("<Control-s>", lambda e: (save_file(), "break")[1])
        win.bind("<Control-o>", lambda e: (open_file(), "break")[1])
        win.bind("<Control-n>", lambda e: (new_file(), "break")[1])
        if path and Path(path).exists():
            try:
                text.insert("1.0", Path(path).read_text(encoding="utf-8", errors="replace"))
            except Exception:
                pass
        refresh_title()

    # ---------------- 计算器 ----------------
    def open_calculator(self):
        win = self._new_window("计算器", 380, 520, "计算器")
        expr = [""]
        display = tk.StringVar(value="0")

        screen = tk.Label(
            win, textvariable=display, bg="#0b1220", fg="#ffffff",
            font=(UI_MONO, 24, "bold"), anchor="e", padx=14, pady=12,
        )
        screen.pack(fill=tk.X, padx=12, pady=(12, 8))

        pad = tk.Frame(win, bg=Theme.BG_MAIN)
        pad.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 12))
        for c in range(4):
            pad.grid_columnconfigure(c, weight=1)
        for r in range(5):
            pad.grid_rowconfigure(r, weight=1)

        def refresh():
            show = expr[0].replace("*", "×").replace("/", "÷")
            display.set(show or "0")

        def press(ch):
            if ch == "C":
                expr[0] = ""
            elif ch == "⌫":
                expr[0] = expr[0][:-1]
            elif ch == "=":
                if not expr[0]:
                    return
                try:
                    value = _safe_eval(expr[0])
                    if isinstance(value, float) and value.is_integer():
                        value = int(value)
                    expr[0] = str(value)
                except Exception:
                    expr[0] = "错误"
            else:
                if expr[0] == "错误":
                    expr[0] = ""
                expr[0] += {"×": "*", "÷": "/", "−": "-"}.get(ch, ch)
            refresh()

        rows = [
            ["C", "⌫", "%", "÷"],
            ["7", "8", "9", "×"],
            ["4", "5", "6", "−"],
            ["1", "2", "3", "+"],
        ]
        for r, row in enumerate(rows):
            for c, label in enumerate(row):
                color = Theme.BTN_DANGER if label == "C" else (
                    Theme.BTN_DEFAULT if label in "÷×−+%" else Theme.BG_CARD
                )
                self.make_button(
                    pad, label, lambda v=label: press(v), color, font_size=14,
                ).grid(row=r, column=c, sticky="nsew", padx=3, pady=3)

        self.make_button(pad, "0", lambda: press("0"), Theme.BG_CARD,
                         font_size=14).grid(row=4, column=0, columnspan=2, sticky="nsew", padx=3, pady=3)
        self.make_button(pad, ".", lambda: press("."), Theme.BG_CARD,
                         font_size=14).grid(row=4, column=2, sticky="nsew", padx=3, pady=3)
        self.make_button(pad, "=", lambda: press("="), Theme.BTN_PRIMARY,
                         font_size=14).grid(row=4, column=3, sticky="nsew", padx=3, pady=3)

        def on_key(event):
            ch = event.char
            if ch in "0123456789+-*/().%":
                press({"*": "×", "/": "÷", "-": "−"}.get(ch, ch))
            elif event.keysym in ("Return", "KP_Enter"):
                press("=")
            elif event.keysym == "BackSpace":
                press("⌫")
            elif event.keysym == "Escape":
                press("C")
        win.bind("<Key>", on_key)
        win.focus_set()
        refresh()

    # ---------------- 设置 ----------------
    def open_settings(self):
        win = self._new_window("设置中心", 640, 600, "设置中心")
        canvas = tk.Canvas(win, bg=Theme.BG_MAIN, bd=0, highlightthickness=0)
        bar = tk.Scrollbar(win, orient=tk.VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        body = tk.Frame(canvas, bg=Theme.BG_MAIN)
        cid = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(cid, width=e.width))

        def group(title):
            g = tk.LabelFrame(
                body, text=" " + title, font=(UI_FONT, 10, "bold"),
                bg=Theme.BG_MAIN, fg=Theme.ACCENT, bd=0, relief=tk.FLAT,
                labelanchor="nw", highlightthickness=1,
                highlightbackground=Theme.BORDER,
            )
            g.pack(fill=tk.X, padx=16, pady=(12, 0))
            return g

        gw = group("🎨 桌面壁纸")
        row = tk.Frame(gw, bg=Theme.BG_MAIN)
        row.pack(anchor="w", padx=12, pady=10)
        tk.Label(row, text="颜色", bg=Theme.BG_MAIN, fg=Theme.TEXT,
                 font=(UI_FONT, 10)).pack(side=tk.LEFT, padx=(0, 10))

        def set_wallpaper(color):
            self.wallpaper = color
            self.prefs["wallpaper"] = color
            _save_settings(self.prefs)
            self._refresh_icon_colors()
            tip.config(text="壁纸已更新", fg=Theme.BTN_SUCCESS)

        for color, label in WALLPAPERS:
            b = tk.Button(
                row, text="", bg=color, activebackground=color, width=2, height=1,
                relief=tk.SOLID, bd=1, cursor="hand2",
                command=lambda c=color: set_wallpaper(c),
            )
            b.pack(side=tk.LEFT, padx=3)
        tip = tk.Label(gw, text="只改桌面底色，图标和任务栏不动", bg=Theme.BG_MAIN,
                       fg=Theme.TEXT_DIM, font=(UI_FONT, 9))
        tip.pack(anchor="w", padx=12, pady=(0, 8))

        gl = group("🌐 语言")
        tk.Label(
            gl, text="显示语言：简体中文（中国）", bg=Theme.BG_MAIN, fg=Theme.TEXT,
            font=(UI_FONT, 10, "bold"),
        ).pack(anchor="w", padx=12, pady=(10, 2))
        tk.Label(
            gl, text="当前版本：MiniOS Lite 家庭单语言版（Single Language），仅支持简体中文。",
            bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, font=(UI_FONT, 9),
            justify="left", wraplength=540,
        ).pack(anchor="w", padx=12, pady=(0, 4))

        def lang_notice():
            messagebox.showinfo(
                "语言设置",
                "当前系统是 MiniOS Lite 家庭单语言版。\n\n"
                "这个版本只支持一种显示语言，不能安装 English 语言包，\n"
                "所以设置里不提供语言切换。",
                parent=win,
            )

        self.make_button(gl, "🌐 语言设置", lang_notice, Theme.BTN_DEFAULT,
                         width=12).pack(anchor="w", padx=12, pady=(0, 10))

        ga = group("ℹ️ 关于")
        tk.Label(
            ga, text=f"{APP_NAME} v{VERSION} · 精简单文件版",
            bg=Theme.BG_MAIN, fg=Theme.TEXT, font=(UI_FONT, 10, "bold"),
        ).pack(anchor="w", padx=12, pady=(10, 2))
        tk.Label(
            ga, text="保留：桌面、任务栏、开始菜单、文件管理器、记事本、计算器、设置、关于。",
            bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, font=(UI_FONT, 9),
            justify="left", wraplength=540,
        ).pack(anchor="w", padx=12, pady=(0, 2))
        tk.Label(
            ga, text="已移除：游戏、浏览器/WebView、更新器、Defender、插件、小组件、多工作区、登录/开机动画。",
            bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, font=(UI_FONT, 9),
            justify="left", wraplength=540,
        ).pack(anchor="w", padx=12, pady=(0, 6))
        self.make_button(ga, "ℹ️ 打开关于", self.open_about, Theme.BTN_PURPLE,
                         width=10).pack(anchor="w", padx=12, pady=(0, 10))

        gd = group("📂 数据")
        self.make_button(gd, "打开数据文件夹", lambda: self._open_data(win),
                         Theme.BTN_DEFAULT, width=14).pack(anchor="w", padx=12, pady=10)
        tk.Label(
            gd, text=str(DATA_DIR), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
            font=(UI_FONT, 9), wraplength=540, justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 10))

    def _open_data(self, parent):
        try:
            os.startfile(str(DATA_DIR))
        except Exception as e:
            messagebox.showerror("打开失败", str(e), parent=parent)

    # ---------------- 关于 ----------------
    def open_about(self):
        win = self._new_window("关于 MiniOS", 600, 500, "关于 MiniOS")
        tk.Label(
            win, text="MiniOS Lite EXE", bg=Theme.BG_MAIN, fg=Theme.TEXT,
            font=(UI_FONT, 20, "bold"),
        ).pack(anchor="w", padx=24, pady=(20, 0))
        tk.Label(
            win, text=f"v{VERSION} · 精简单文件版", bg=Theme.BG_MAIN,
            fg=Theme.ACCENT, font=(UI_FONT, 10, "bold"),
        ).pack(anchor="w", padx=24, pady=(2, 12))
        tk.Label(
            win,
            text=("保留：桌面、任务栏、开始菜单、文件管理器、记事本、计算器、设置、关于。\n\n"
                  "移除：游戏（猛鬼宿舍、植物大战僵尸）、浏览器/WebView、更新器、"
                  "Defender、插件、桌面小组件、多工作区、登录/开机动画、天气、"
                  "Python 编辑器、进程管理器等。"),
            bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, font=(UI_FONT, 10),
            justify="left", wraplength=540,
        ).pack(anchor="w", padx=24)
        tk.Label(
            win, text=f"分支：{BRANCH_URL}", bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
            font=(UI_FONT, 9), wraplength=540, justify="left",
        ).pack(anchor="w", padx=24, pady=(14, 4))

        row = tk.Frame(win, bg=Theme.BG_MAIN)
        row.pack(anchor="w", padx=24, pady=14)
        self.make_button(row, "打开 GitHub 分支",
                         lambda: webbrowser.open(BRANCH_URL), Theme.BTN_PRIMARY,
                         width=16).pack(side=tk.LEFT)
        self.make_button(row, "关闭", lambda: self._close_window(win),
                         Theme.BTN_DANGER, width=8).pack(side=tk.LEFT, padx=8)

    def run(self):
        self.root.mainloop()


def main():
    try:
        MiniOSApp().run()
    except Exception:
        detail = traceback.format_exc()
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            (DATA_DIR / "error.log").write_text(detail, encoding="utf-8")
        except Exception:
            pass
        try:
            messagebox.showerror("MiniOS Lite EXE 启动失败", detail[-3000:])
        except Exception:
            pass


if __name__ == "__main__":
    main()
