# app_store.py
import os
import json
import random
import tkinter as tk
from minios_ui import (UI_FONT, Theme, HoverButton, draw_round_rect,
                       shade, mix)
from tkinter import messagebox

# 积木编程并进了 apps_core，缺失时商店里仍然能看到卡片，只是点了会提示
try:
    from apps_core import open_blockly as _open_blockly_app
except Exception:
    _open_blockly_app = None


def _launch_blockly(main_app):
    if _open_blockly_app is None:
        messagebox.showinfo("无法启动", "缺少 apps_core.py，请在商店里重新更新或手动放回该文件。")
        return
    _open_blockly_app(main_app)


# 猛鬼宿舍在 apps_games 里，游戏类应用都从那里取
try:
    from apps_games import open_dorm as _open_dorm_app
except Exception:
    _open_dorm_app = None


def _launch_dorm(main_app):
    if _open_dorm_app is None:
        messagebox.showinfo("无法启动", "缺少 apps_games.py，请在商店里重新更新或手动放回该文件。")
        return
    _open_dorm_app(main_app)


# 网页浏览器也是独立模块；本地没有时会从 GitHub 下载
try:
    from apps_webview import open_webview as _open_webview_app
except Exception:
    _open_webview_app = None

RAW_BASE = "https://raw.githubusercontent.com/pandajunjie/MiniOSLite/main"


def _download_module(filename, timeout=60):
    """从仓库下载一个 .py 到本目录，成功返回 True。"""
    import urllib.request
    url = f"{RAW_BASE}/{filename}"
    dst = os.path.join(BASE_DIR, filename)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MiniOS"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        if len(data) < 200 or b"def " not in data:
            return False
        with open(dst, "wb") as f:
            f.write(data)
        return True
    except Exception:
        return False


def _launch_webview(main_app):
    global _open_webview_app
    if _open_webview_app is None:
        # 本地没有 -> 现场从 GitHub 拉一份
        if _download_module("apps_webview.py"):
            try:
                import importlib
                import apps_webview as _mod
                importlib.reload(_mod)
                _open_webview_app = _mod.open_webview
            except Exception as e:
                messagebox.showerror("启动失败", f"下载成功但导入失败：\n{e}")
                return
        else:
            messagebox.showerror(
                "下载失败",
                "本地没有 apps_webview.py，从 GitHub 下载也没成功。\n"
                "请检查网络后重试，或手动把该文件放进 MiniOS 目录。")
            return
    _open_webview_app(main_app)


# 导入主系统主题（备用）
try:
    from main_os import Theme
except ImportError:
    # 兜底主题：必须与主系统 Theme 完全一致（主文件不叫 main_os.py 时走这里）
    class Theme:
        BG_MAIN = "#1a1a2e"
        BG_PANEL = "#16213e"
        BG_CARD = "#0f3460"
        BG_HOVER = "#1e4d8c"

        ACCENT = "#00d4ff"
        ACCENT2 = "#e94560"
        GOLD = "#ffd700"

        BTN_PRIMARY = "#00d4ff"
        BTN_DANGER = "#e94560"
        BTN_SUCCESS = "#2ecc71"
        BTN_WARNING = "#f39c12"
        BTN_PURPLE = "#9b59b6"
        BTN_DEFAULT = "#533483"

        TEXT = "#ffffff"
        TEXT_DIM = "#a0a8b8"

        TASKBAR = "#0d0d1a"
        TASKBAR_HOVER = "#2a2a4a"

        START_BG = "#0d0d1a"
        START_HOVER = "#1e4d8c"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    pass
INSTALLED_FILE = os.path.join(DATA_DIR, "installed_apps.json")

# ==========================================
# 应用注册表：完全自包含的插件系统
# 格式： "图标", "名称", "描述", "作者", "版本", "启动函数"
# ==========================================
APP_REGISTRY = {
    "game_box": {
        "icon": "🎮",
        "name": "小游戏合集",
        "desc": "石头剪刀布、猜数字",
        "author": "游戏开发部",
        "version": "v1.0",
        "launcher": "GAMEBOX"
    },
    "game_flappy": {
        "icon": "🐦", "name": "像素鸟",
        "desc": "按下空格/点击屏幕让小鸟飞起来，不要撞到水管！",
        "author": "娱乐部门", "version": "v1.0",
        "launcher": "FLAPPY"
    }, 
    "tool_pomodoro": {
        "icon": "🍅", "name": "番茄钟",
        "desc": "25 分钟专注 + 5 分钟休息，可自定义时长，结束会提醒。",
        "author": "实用工具组", "version": "v1.0",
        "launcher": "POMO"
    },
    "tool_todo": {
        "icon": "✅", "name": "待办清单",
        "desc": "记录要做的事，勾选完成、随时删除，自动保存不丢失。",
        "author": "实用工具组", "version": "v1.0",
        "launcher": "TODO"
    },
    "tool_sysinfo": {
        "icon": "🖥️", "name": "系统信息",
        "desc": "查看系统版本、CPU 核心、内存、磁盘占用等硬件信息。",
        "author": "实用工具组", "version": "v1.0",
        "launcher": "SYSINFO"
    },
    "tool_worldclock": {
        "icon": "🕐", "name": "世界时钟",
        "desc": "一屏看北京、东京、纽约等九个城市的当前时间。",
        "author": "实用工具组", "version": "v1.0",
        "launcher": "WORLD"
    },
    "game_snake": {
        "icon": "🐍", "name": "贪吃蛇",
        "desc": "经典贪吃蛇重制：方向键 / WASD 控制，撞墙或穿墙两种模式，三档速度、等级加速、限时金色奖励食物，最高分会自动保存。",
        "author": "游戏开发部", "version": "v2.0",
        "launcher": lambda main_app: main_app.game_snake()
    },
    "paint_tool": {
        "icon": "🖌", "name": "画图工具",
        "desc": "随意涂鸦，支持保存和打开 PNG 图片。",
        "author": "系统内置", "version": "v1.0",
        "launcher": lambda main_app: main_app.paint_tool()
    },
    "game_tetris": {
        "icon": "🧱", "name": "俄罗斯方块",
        "desc": "风靡全球的经典益智游戏，消行得高分！",
        "author": "娱乐部门", "version": "v1.0",
        "launcher": "TETRIS"  # 特殊标记，由商店内部启动
    },
    "game_pvz": {
        "icon": "🌻", "name": "植物大战僵尸",
        "desc": "经典塔防神作，种植植物抵御僵尸大军的进攻！",
        "author": "宝开公司", "version": "v1.0",
        "launcher": "PVZ"     # 特殊标记，由商店内部启动
    },
    "game_memory": {
        "icon": "🧠", "name": "记忆翻牌",
        "desc": "翻开卡片找出相同的配对，考验你的记忆力。",
        "author": "娱乐部门", "version": "v1.0",
        "launcher": "MEMORY"
    },
    "virus": {
        "icon": "☠️", "name": "极恶病毒 (高危)",
        "desc": "警告：极度危险！点击下载并运行后，可能导致系统瘫痪！",
        "author": "黑客联盟", "version": "v6.6.6",
        "launcher": "VIRUS"
    },
    "game_tictactoe": {
        "icon": "⭕", "name": "井字棋",
        "desc": "双人对战三连棋，先连成一线者获胜。",
        "author": "游戏开发部", "version": "v1.0",
        "launcher": "TICTACTOE"
    },
    "tool_blockly": {
        "icon": "🧩", "name": "积木编程",
        "desc": "用积木拼程序：让海龟前进、转弯、循环、记变量，一键生成 Python 代码。内置解释器，不执行任何外部代码。",
        "author": "系统内置", "version": "v1.0",
        "launcher": _launch_blockly
    },
    "tool_webview": {
        "icon": "🌐", "name": "网页浏览器",
        "desc": "基于 Edge WebView2 内核的真浏览器，能渲染现代网页、跑 JavaScript。独立进程运行，占用约 320 MB，用完关掉即释放。",
        "author": "系统内置", "version": "v1.0",
        "launcher": _launch_webview,
        "remote": "apps_webview.py",   # 本地缺失时从 GitHub 下载
        "weight": 5                     # 商店卡片上标注「较重」
    },
    "game_dorm": {
        "icon": "🏚", "name": "猛鬼宿舍",
        "desc": "一夜只来一只鬼，但这只鬼每夜都升级。躺着睡觉金币翻三倍，抓紧升门升床；摆游戏机产闪电，门和床三级以上要花闪电。打死了算彻底通关；没打死它会逃回巢穴回血，下一夜满血回来。",
        "author": "游戏开发部", "version": "v1.0",
        "launcher": _launch_dorm,
        "remote": "apps_games.py"        # 本地缺失时从 GitHub 下载
    },
}

def _app_category(app_id, info=None):
    """商店分类：游戏 / 工具 / 高危 / 其他。"""
    info = info or {}
    cat = info.get("category")
    if cat:
        return cat
    if app_id == "virus":
        return "高危"
    if app_id.startswith("game_") or app_id.startswith("play_"):
        return "游戏"
    if app_id.startswith(("tool_", "paint_")):
        return "工具"
    return "其他"


class AppStore:
    def __init__(self, parent, main_app_instance):
        self.parent = parent
        self.main_app = main_app_instance
        self.window = None
        
        self.installed_apps = []
        self.desktop_apps = []          # 其中要显示在桌面上的
        self.load_installed()
        if "game_snake" not in self.installed_apps:
            self.installed_apps.append("game_snake")
            self.desktop_apps.append("game_snake")
            self.save_installed()

    def load_installed(self):
        """兼容两种存档格式：旧版纯列表 / 新版 {installed, desktop}"""
        if not os.path.exists(INSTALLED_FILE):
            return self.installed_apps
        try:
            with open(INSTALLED_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return self.installed_apps

        if isinstance(data, dict):
            self.installed_apps = list(data.get("installed", []))
            desk = data.get("desktop", None)
            self.desktop_apps = list(desk) if desk is not None else list(self.installed_apps)
        elif isinstance(data, list):
            # 老格式：装了就在桌面
            self.installed_apps = list(data)
            self.desktop_apps = list(data)

        # 桌面上只能有已安装的应用
        self.desktop_apps = [a for a in self.desktop_apps if a in self.installed_apps]
        return self.installed_apps

    def save_installed(self):
        try:
            with open(INSTALLED_FILE, "w", encoding="utf-8") as f:
                json.dump({"installed": self.installed_apps,
                           "desktop": self.desktop_apps}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ==========================================
    # 供主系统调用的桌面渲染接口
    # ==========================================
    def get_installed_for_desktop(self):
        """只把“选择显示在桌面”的应用打包给桌面"""
        desktop_apps = []
        for app_id in self.desktop_apps:
            if app_id not in APP_REGISTRY:
                continue

            info = APP_REGISTRY[app_id]
            # ✅ 使用 .get 容错，缺字段也不会崩
            icon = info.get("icon", "📦")
            name = info.get("name", app_id)
            launcher = info.get("launcher", None)

            if callable(launcher):
                cmd = lambda m=self.main_app, l=launcher: l(m)
            elif launcher == "TETRIS":
                cmd = self.play_tetris
            elif launcher == "PVZ":
                cmd = self.play_pvz
            elif launcher == "GAMEBOX":
                cmd = self.game_box
            elif launcher == "MEMORY":
                cmd = self.play_memory
            elif launcher == "FLAPPY":
                cmd = self.play_flappy
            elif launcher == "POMO":
                cmd = self.tool_pomodoro
            elif launcher == "TODO":
                cmd = self.tool_todo
            elif launcher == "SYSINFO":
                cmd = self.tool_sysinfo
            elif launcher == "WORLD":
                cmd = self.tool_worldclock
            elif launcher == "VIRUS":
                cmd = self.execute_virus
            else:
                cmd = lambda a=app_id: messagebox.showinfo(
                    "无法启动", f"应用 {a} 的启动器未知，请检查 APP_REGISTRY 配置。")

            desktop_apps.append((icon, name, cmd))

        return desktop_apps

    # ==========================================
    # 商店 UI 渲染
    # ==========================================
    def open(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = self.main_app.register_window(tk.Toplevel(self.parent))
        self.window.title("🛍️ MiniOS 应用商店")
        self.window.geometry("860x640")
        self.window.minsize(720, 540)
        self.window.configure(bg=Theme.BG_MAIN)
        self.window.resizable(True, True)

        self._search_var = tk.StringVar(value="")
        self._category = "全部"
        self._filter_pills = {}
        self._desc_labels = []
        self._reset_scroll = True
        self._scroll_frac = (0.0, 1.0)
        self._vbar_dragging = False
        self._hero_w, self._hero_h = 860, 108

        # ---------- 顶部渐变 Hero ----------
        self._hero = tk.Canvas(self.window, height=108, bg=Theme.BG_PANEL,
                               highlightthickness=0)
        self._hero.pack(fill=tk.X)
        self._hero.bind("<Configure>", self._on_hero_configure)

        # ---------- 搜索 + 分类筛选 ----------
        bar = tk.Frame(self.window, bg=Theme.BG_MAIN)
        bar.pack(fill=tk.X, padx=16, pady=(10, 4))

        self._search_box = tk.Frame(bar, bg=Theme.BG_PANEL, highlightthickness=1,
                                    highlightbackground=Theme.BORDER, highlightcolor=Theme.ACCENT)
        self._search_box.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        tk.Label(self._search_box, text="🔍", font=(UI_FONT, 11), bg=Theme.BG_PANEL,
                 fg=Theme.TEXT_DIM).pack(side=tk.LEFT, padx=(10, 4))
        self._search_entry = tk.Entry(self._search_box, textvariable=self._search_var,
                                      font=(UI_FONT, 10), bg=Theme.BG_PANEL, fg=Theme.TEXT,
                                      insertbackground=Theme.ACCENT, relief=tk.FLAT, bd=0)
        self._search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7, padx=(0, 8))
        self._search_hint = tk.Label(self._search_box, text="搜索应用名称、描述或作者…",
                                     font=(UI_FONT, 10), bg=Theme.BG_PANEL,
                                     fg=Theme.TEXT_DIM, cursor="xterm")
        self._search_hint.bind("<Button-1>", lambda e: self._search_entry.focus_set())

        def on_search_key(event=None):
            self._sync_search_hint()
            self._reset_scroll = True
            self.render_list()

        def on_search_focus_in(event=None):
            try:
                self._search_box.config(highlightbackground=Theme.ACCENT)
            except Exception:
                pass
            self._sync_search_hint()

        def on_search_focus_out(event=None):
            try:
                self._search_box.config(highlightbackground=Theme.BORDER)
            except Exception:
                pass
            self._sync_search_hint()

        def on_search_escape(event=None):
            self._clear_filters()
            return "break"

        self._search_entry.bind("<KeyRelease>", on_search_key)
        self._search_entry.bind("<FocusIn>", on_search_focus_in)
        self._search_entry.bind("<FocusOut>", on_search_focus_out)
        self._search_entry.bind("<Escape>", on_search_escape)

        for cat_name in ("✅ 已安装", "🧰 工具", "🎮 游戏", "全部"):
            short = {"🎮 游戏": "游戏", "🧰 工具": "工具", "✅ 已安装": "已安装"}.get(cat_name, cat_name)
            b = HoverButton(bar, cat_name, lambda c=short: self._set_category(c),
                            Theme.BTN_DEFAULT, font=(UI_FONT, 9, "bold"),
                            padx=11, pady=7, shadow=False)
            b.pack(side=tk.RIGHT, padx=(4, 0))
            self._filter_pills[short] = b

        # ---------- 卡片列表 + 自绘细滚动条 ----------
        main_container = tk.Frame(self.window, bg=Theme.BG_MAIN)
        main_container.pack(fill=tk.BOTH, expand=True, padx=(16, 8), pady=(2, 10))

        self.canvas = tk.Canvas(main_container, bg=Theme.BG_MAIN, highlightthickness=0)
        self._vbar = tk.Canvas(main_container, width=10, bg=Theme.BG_MAIN,
                               highlightthickness=0, cursor="hand2")
        self._vbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(4, 0))
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.list_frame = tk.Frame(self.canvas, bg=Theme.BG_MAIN)
        self.list_frame.bind("<Configure>", lambda e: self._refresh_scroll())

        self.canvas_window = self.canvas.create_window((0, 0), window=self.list_frame,
                                                       anchor="nw", width=700)
        self.canvas.configure(yscrollcommand=self._on_yscroll)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self._vbar.bind("<Configure>", lambda e: self._draw_vbar())
        self._vbar.bind("<Button-1>", self._vbar_press)
        self._vbar.bind("<B1-Motion>", self._vbar_drag)
        self._vbar.bind("<ButtonRelease-1>", lambda e: setattr(self, "_vbar_dragging", False))
        self.window.bind_all("<MouseWheel>", self._on_mousewheel)

        self._sync_search_hint()
        self._refresh_hero_stats()
        self.render_list()

    # ---------------- Hero 与筛选 ----------------
    def _on_hero_configure(self, event=None):
        if event is not None:
            self._hero_w, self._hero_h = int(event.width), int(event.height)
        self._refresh_hero_stats()

    def _refresh_hero_stats(self):
        cv = getattr(self, "_hero", None)
        if not cv or not cv.winfo_exists():
            return
        w = cv.winfo_width()
        h = cv.winfo_height()
        if w <= 1:
            w = getattr(self, "_hero_w", 860)
        if h <= 1:
            h = getattr(self, "_hero_h", 108)
        self._draw_hero(w, h)

    def _draw_hero(self, w, h):
        cv = self._hero
        try:
            cv.delete("all")
        except Exception:
            return
        c1 = mix(Theme.BG_PANEL, Theme.BTN_PRIMARY, 0.14)
        c2 = mix(Theme.BG_PANEL, Theme.BG_MAIN, 0.55)
        c3 = mix(Theme.BG_MAIN, Theme.ACCENT2, 0.16)
        step = 5
        for x in range(0, w, step):
            t = x / max(1, w - 1)
            if t < 0.66:
                col = mix(c1, c2, t / 0.66)
            else:
                col = mix(c2, c3, (t - 0.66) / 0.34)
            cv.create_rectangle(x, 0, x + step, h, fill=col, outline="")
        ring_col = mix(c3, "#ffffff", 0.16)
        for r in (70, 112, 154):
            cv.create_oval(w - 120 - r, 18 - r, w - 120 + r, 18 + r,
                           outline=ring_col, width=1)
            r2 = r // 2
            cv.create_oval(w - 120 - r2, 18 - r2, w - 120 + r2, 18 + r2,
                           outline=ring_col, width=1)
        cv.create_text(26, h // 2 - 15, anchor="w", text="🛍️ MiniOS 应用商店",
                       font=(UI_FONT, 20, "bold"), fill=Theme.TEXT)
        cv.create_text(28, h // 2 + 17, anchor="w",
                       text="发现并安装好用的应用 · 下载后可选放到桌面或仅存磁盘",
                       font=(UI_FONT, 9), fill=Theme.TEXT_DIM)
        if w > 560:
            installed = sum(1 for a in APP_REGISTRY if a in self.installed_apps)
            total = len(APP_REGISTRY)
            shown = getattr(self, "_shown_count", total)
            x1, x2 = w - 244, w - 22
            draw_round_rect(cv, x1, 22, x2, h - 22, r=16,
                            fill=mix(c2, Theme.BG_MAIN, 0.35),
                            outline=mix(Theme.BORDER, Theme.ACCENT, 0.35))
            cv.create_text((x1 + x2) // 2, h // 2 - 9,
                           text=f"已安装 {installed} / {total}",
                           font=(UI_FONT, 12, "bold"), fill=Theme.ACCENT)
            cv.create_text((x1 + x2) // 2, h // 2 + 13,
                           text=f"当前显示 {shown} 款应用",
                           font=(UI_FONT, 8), fill=Theme.TEXT_DIM)

    def _sync_search_hint(self):
        hint = getattr(self, "_search_hint", None)
        entry = getattr(self, "_search_entry", None)
        if not hint or not entry:
            return
        try:
            if not hint.winfo_exists() or not entry.winfo_exists():
                return
            has_text = bool(self._search_var.get())
            focused = False
            try:
                focused = self.window.focus_get() is entry
            except Exception:
                focused = False
            if has_text or focused:
                hint.place_forget()
            else:
                hint.place(in_=entry, x=2, rely=0.5, anchor="w")
        except Exception:
            pass

    def _set_category(self, cat):
        self._category = cat
        self._reset_scroll = True
        self.render_list()

    def _update_filter_pills(self):
        for name, btn in getattr(self, "_filter_pills", {}).items():
            try:
                if btn.winfo_exists():
                    col = (Theme.BTN_PRIMARY if name == self._category
                           else Theme.BTN_DEFAULT)
                    btn.config(bg=col)
                    try:
                        btn._color = col
                        btn._hover = shade(col, 34)
                    except Exception:
                        pass
            except Exception:
                pass

    def _clear_filters(self):
        try:
            self._search_var.set("")
        except Exception:
            pass
        self._category = "全部"
        self._reset_scroll = True
        self._sync_search_hint()
        self.render_list()

    # ---------------- 滚动 ----------------
    def _on_mousewheel(self, event):
        """处理鼠标滚轮滚动"""
        if self.window and self.window.winfo_exists():
            try:
                self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            except Exception:
                pass

    def _on_yscroll(self, first, last):
        try:
            self._scroll_frac = (float(first), float(last))
        except Exception:
            self._scroll_frac = (0.0, 1.0)
        self._draw_vbar()

    def _refresh_scroll(self):
        try:
            bbox = self.canvas.bbox("all")
            self.canvas.configure(scrollregion=bbox or (0, 0, 0, 0))
            first, last = self.canvas.yview()
            self._on_yscroll(first, last)
        except Exception:
            pass

    def _draw_vbar(self):
        cv = getattr(self, "_vbar", None)
        if not cv:
            return
        try:
            if not cv.winfo_exists():
                return
            cv.delete("all")
            h = cv.winfo_height()
            w = cv.winfo_width()
            if h <= 1:
                return
            draw_round_rect(cv, 2, 2, w - 2, h - 2, r=4,
                            fill=shade(Theme.BG_MAIN, -16), outline="")
            first, last = getattr(self, "_scroll_frac", (0.0, 1.0))
            if last - first >= 0.999 or last <= first:
                return
            top, bottom = 2, h - 2
            y1 = top + int((bottom - top) * first)
            y2 = top + int((bottom - top) * last)
            if y2 - y1 < 28:
                y2 = min(bottom, y1 + 28)
            draw_round_rect(cv, 2, y1, w - 2, y2, r=4, fill=Theme.ACCENT, outline="")
        except Exception:
            pass

    def _vbar_jump(self, event):
        try:
            h = max(1, self._vbar.winfo_height())
            first, last = getattr(self, "_scroll_frac", (0.0, 1.0))
            span = max(0.001, last - first)
            top = max(0.0, min(1.0, event.y / h - span / 2))
            self.canvas.yview_moveto(top)
        except Exception:
            pass

    def _vbar_press(self, event):
        self._vbar_dragging = True
        self._vbar_jump(event)

    def _vbar_drag(self, event):
        if getattr(self, "_vbar_dragging", False):
            self._vbar_jump(event)

    # ---------------- 列表 ----------------
    def render_list(self):
        # 商店窗口没打开时没有必要（也没法）重绘
        frame = getattr(self, "list_frame", None)
        if not frame or not frame.winfo_exists():
            return

        first_before = None
        try:
            first_before = self.canvas.yview()[0]
        except Exception:
            pass

        # 清空旧列表
        self._desc_labels = []
        for widget in self.list_frame.winfo_children():
            widget.destroy()

        try:
            query = self._search_var.get().strip().lower()
        except Exception:
            query = ""
        category = getattr(self, "_category", "全部")

        def match(app_id, info):
            cat = _app_category(app_id, info)
            if category == "已安装":
                if app_id not in self.installed_apps:
                    return False
            elif category in ("游戏", "工具", "高危"):
                if cat != category:
                    return False
            if not query:
                return True
            hay = " ".join([
                str(info.get("name", "")), str(info.get("desc", "")),
                str(info.get("author", "")), str(info.get("version", "")),
                app_id, cat,
            ]).lower()
            return all(part in hay for part in query.split())

        shown = [(aid, info) for aid, info in APP_REGISTRY.items() if match(aid, info)]
        for app_id, info in shown:
            self._create_app_card(app_id, info)
        if not shown:
            self._create_empty_state(query, category)
        self._shown_count = len(shown)

        self._refresh_hero_stats()
        self._update_filter_pills()

        # 强制刷新一下，确保滚动区域计算正确
        self.list_frame.update_idletasks()
        self._on_canvas_configure()
        self._refresh_scroll()
        try:
            if getattr(self, "_reset_scroll", False):
                self.canvas.yview_moveto(0)
                self._reset_scroll = False
            elif first_before is not None:
                self.canvas.yview_moveto(first_before)
            first, last = self.canvas.yview()
            self._on_yscroll(first, last)
        except Exception:
            pass

    def _on_canvas_configure(self, event=None):
        """让 Canvas 内的列表宽度始终等于可见宽度，避免右侧按钮被裁掉。"""
        if not getattr(self, "canvas_window", None):
            return
        try:
            width = int(event.width) if event is not None else self.canvas.winfo_width()
        except Exception:
            width = self.canvas.winfo_width()
        width = max(1, width)
        try:
            self.canvas.itemconfigure(self.canvas_window, width=width)
        except Exception:
            return
        self._sync_desc_wrap(width)

    def _sync_desc_wrap(self, width=None):
        """根据剩余宽度调整描述换行，左侧图标和右侧按钮永远留出空间。"""
        if width is None:
            try:
                width = self.canvas.winfo_width()
            except Exception:
                width = 760
        wrap = max(230, int(width) - 340)
        for label in list(getattr(self, "_desc_labels", [])):
            try:
                if label.winfo_exists():
                    label.configure(wraplength=wrap)
            except Exception:
                pass

    # ---------------- 卡片 ----------------
    @staticmethod
    def _category_color(cat):
        return {"游戏": Theme.BTN_PURPLE, "工具": Theme.BTN_PRIMARY,
                "高危": Theme.BTN_DANGER}.get(cat, Theme.BTN_WARNING)

    def _paint_app_icon(self, cv, emoji, color):
        try:
            cv.delete("all")
            fill = mix(Theme.BG_PANEL, color, 0.26)
            outline = mix(Theme.BG_PANEL, color, 0.65)
            draw_round_rect(cv, 1, 1, 55, 55, r=15, fill=fill, outline=outline)
            cv.create_text(28, 28, text=str(emoji), font=("Segoe UI Emoji", 22),
                           fill=Theme.TEXT)
        except Exception:
            pass

    def _create_empty_state(self, query, category):
        box = tk.Frame(self.list_frame, bg=Theme.BG_PANEL, highlightthickness=1,
                       highlightbackground=Theme.BORDER)
        box.pack(fill=tk.X, pady=10, padx=3)
        tk.Label(box, text="🔍", font=("Segoe UI Emoji", 28), bg=Theme.BG_PANEL,
                 fg=Theme.TEXT_DIM).pack(pady=(24, 4))
        msg = "没有找到匹配的应用"
        if query:
            msg = f"没有找到与「{query}」相关的应用"
        tk.Label(box, text=msg, font=(UI_FONT, 12, "bold"), bg=Theme.BG_PANEL,
                 fg=Theme.TEXT).pack()
        tk.Label(box, text="换个关键词，或者把筛选切回「全部」试试", font=(UI_FONT, 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(pady=(4, 12))
        HoverButton(box, "清除搜索和筛选", self._clear_filters, Theme.BTN_PRIMARY,
                    font=(UI_FONT, 9, "bold"), padx=14, pady=7).pack(pady=(0, 24))

    def _create_app_card(self, app_id, info):
        card = tk.Frame(self.list_frame, bg=Theme.BG_PANEL, highlightthickness=1,
                        highlightbackground=Theme.BORDER)
        card.pack(fill=tk.X, pady=5, padx=3)

        body = tk.Frame(card, bg=Theme.BG_PANEL)
        body.pack(fill=tk.X, padx=14, pady=12)
        body.grid_columnconfigure(1, weight=1)

        cat = _app_category(app_id, info)
        cat_color = self._category_color(cat)
        icon_cv = tk.Canvas(body, width=56, height=56, bg=Theme.BG_PANEL,
                            highlightthickness=0)
        icon_cv.grid(row=0, column=0, rowspan=3, sticky="nw", padx=(0, 12))
        self._paint_app_icon(icon_cv, info.get("icon", "📦"), cat_color)

        mid = tk.Frame(body, bg=Theme.BG_PANEL)
        mid.grid(row=0, column=1, sticky="ew")
        title_row = tk.Frame(mid, bg=Theme.BG_PANEL)
        title_row.pack(fill=tk.X)
        tk.Label(title_row, text=info.get("name", app_id), font=(UI_FONT, 13, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT).pack(side=tk.LEFT)

        installed = app_id in self.installed_apps
        on_desk = app_id in self.desktop_apps
        if installed:
            badge_text = "● 已安装 · 桌面" if on_desk else "● 已安装 · 仅磁盘"
            badge_fg = Theme.BTN_SUCCESS if on_desk else Theme.BTN_WARNING
        else:
            badge_text = "○ 未安装"
            badge_fg = Theme.TEXT_DIM
        tk.Label(title_row, text=badge_text, font=(UI_FONT, 8, "bold"),
                 bg=Theme.BG_PANEL, fg=badge_fg).pack(side=tk.LEFT, padx=(10, 0))

        meta = f"{info.get('author', '未知')} · {info.get('version', 'v1.0')} · {cat}"
        if info.get("weight", 0) >= 5:
            meta += " · 较重"
        meta_row = tk.Frame(mid, bg=Theme.BG_PANEL)
        meta_row.pack(fill=tk.X, pady=(3, 0))
        tk.Label(meta_row, text="●", font=(UI_FONT, 8), bg=Theme.BG_PANEL,
                 fg=cat_color).pack(side=tk.LEFT)
        tk.Label(meta_row, text=" " + meta, font=(UI_FONT, 9), bg=Theme.BG_PANEL,
                 fg=Theme.TEXT_DIM).pack(side=tk.LEFT)

        desc = tk.Label(mid, text=info.get("desc", ""), font=(UI_FONT, 10),
                        bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM,
                        wraplength=260, justify="left", anchor="w")
        desc.pack(fill=tk.X, pady=(5, 0))
        self._desc_labels.append(desc)

        if installed:
            loc_text = "📍 位置：桌面 + 磁盘" if on_desk else "💾 位置：仅磁盘（桌面不显示）"
            tk.Label(mid, text=loc_text, font=(UI_FONT, 8), bg=Theme.BG_PANEL,
                     fg=Theme.BTN_SUCCESS if on_desk else Theme.TEXT_DIM).pack(
                anchor="w", pady=(5, 0))

        right = tk.Frame(body, bg=Theme.BG_PANEL)
        right.grid(row=0, column=2, rowspan=3, sticky="ne", padx=(12, 0))
        if installed:
            HoverButton(right, "▶ 打开", lambda a=app_id: self._launch_app(a),
                        Theme.BTN_SUCCESS, font=(UI_FONT, 10, "bold"), width=9,
                        padx=10, pady=6).pack(fill=tk.X, pady=(0, 4))
            HoverButton(right, "📌 移出桌面" if on_desk else "📌 放到桌面",
                        lambda a=app_id: self._toggle_desktop(a), Theme.BTN_DEFAULT,
                        font=(UI_FONT, 9), width=9, padx=8, pady=5).pack(
                fill=tk.X, pady=(0, 4))
            HoverButton(right, "🗑 卸载", lambda a=app_id: self._uninstall_app(a),
                        Theme.BTN_DANGER, font=(UI_FONT, 9), width=9,
                        padx=8, pady=5).pack(fill=tk.X)
        else:
            HoverButton(right, "⬇ 下载", lambda a=app_id: self._install_app(a),
                        Theme.BTN_PRIMARY, font=(UI_FONT, 10, "bold"), width=9,
                        padx=10, pady=7).pack(fill=tk.X)
            tk.Label(right, text="点击后选择安装位置", font=(UI_FONT, 8),
                     bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(pady=(4, 0))

    def _install_app(self, app_id):
        if app_id in self.installed_apps:
            return

        name = APP_REGISTRY[app_id].get("name", app_id)
        to_desktop = messagebox.askyesno(
            "选择安装位置",
            f"{name} 要显示在桌面上吗？\n\n"
            "「是」= 安装，并在桌面创建图标\n"
            "「否」= 只装到磁盘，桌面保持清爽（之后仍可从这里打开）",
            parent=self.window)

        self.installed_apps.append(app_id)
        if to_desktop:
            self.desktop_apps.append(app_id)
        self.save_installed()
        self.render_list()
        self.main_app.refresh_desktop_icons()

        where = "，已放到桌面" if to_desktop else "，只存进了磁盘"
        for hook in ("toast", "notify"):
            fn = getattr(self.main_app, hook, None)
            if callable(fn):
                try:
                    fn(f"成功安装 {name}{where}")
                except Exception:
                    pass
                break

    def _toggle_desktop(self, app_id):
        """在「桌面显示」和「仅磁盘」之间切换，不用重装。"""
        if app_id not in self.installed_apps:
            return
        if app_id in self.desktop_apps:
            self.desktop_apps.remove(app_id)
            tip = "已从桌面移除，应用仍在磁盘上"
        else:
            self.desktop_apps.append(app_id)
            tip = "已放到桌面"
        self.save_installed()
        self.render_list()
        self.main_app.refresh_desktop_icons()
        for hook in ("notify", "set_status", "status"):
            fn = getattr(self.main_app, hook, None)
            if callable(fn):
                try:
                    fn(tip)
                except Exception:
                    pass
                break

    def _uninstall_app(self, app_id):
        if messagebox.askyesno("卸载", f"确定要卸载 {APP_REGISTRY[app_id]['name']} 吗？", parent=self.window):
            if app_id in self.installed_apps:
                self.installed_apps.remove(app_id)
            if app_id in self.desktop_apps:
                self.desktop_apps.remove(app_id)
            self.save_installed()
            self.render_list()
            self.main_app.refresh_desktop_icons()
            for hook in ("toast", "notify"):
                fn = getattr(self.main_app, hook, None)
                if callable(fn):
                    try:
                        fn(f"已卸载 {APP_REGISTRY[app_id]['name']}", icon="🗑")
                    except Exception:
                        pass
                    break

    def _launch_app(self, app_id):
        # 直接调用 get_installed_for_desktop 中绑定的逻辑
        launcher = APP_REGISTRY[app_id]["launcher"]
        if callable(launcher):
            launcher(self.main_app)
        elif launcher == "TETRIS":
            self.play_tetris()
        elif launcher == "PVZ":
            self.play_pvz()
        elif launcher == "GAMEBOX":
            self.game_box()
        elif launcher == "MEMORY":
            self.play_memory()
        elif launcher == "TICTACTOE":
            self.play_tictactoe()
        elif launcher == "FLAPPY":
            self.play_flappy()
        elif launcher == "POMO":
            self.tool_pomodoro()
        elif launcher == "TODO":
            self.tool_todo()
        elif launcher == "SYSINFO":
            self.tool_sysinfo()
        elif launcher == "WORLD":
            self.tool_worldclock()
        elif launcher == "VIRUS":
            self.execute_virus()
        else:
            messagebox.showinfo("无法启动", f"应用 {APP_REGISTRY[app_id].get('name', app_id)} 的启动器未知。",
                                parent=self.window)




    # ==========================================
    # 🧱 俄罗斯方块代码
    # ==========================================
    def play_tetris(self):
        win = self.main_app.register_window(tk.Toplevel(self.parent))
        win.title("🧱 俄罗斯方块")
        win.geometry("380x520")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        cols, rows = 10, 20
        cell_size = 22
        grid = [[0] * cols for _ in range(rows)]
        
        shapes = [
            [[1, 1, 1, 1]], [[1, 1], [1, 1]], [[0, 1, 0], [1, 1, 1]],
            [[1, 0, 0], [1, 1, 1]], [[0, 0, 1], [1, 1, 1]],
            [[1, 1, 0], [0, 1, 1]], [[0, 1, 1], [1, 1, 0]]
        ]
        colors = ["#00ffff", "#ffff00", "#800080", "#0000ff", "#ffa500", "#00ff00", "#ff0000"]

        state = {"shape": None, "color": None, "x": 0, "y": 0, "running": True, "score": 0, "speed": 500, "task_id": None}

        canvas = tk.Canvas(win, width=cols*cell_size, height=rows*cell_size, bg="#111111", highlightthickness=0)
        canvas.pack(pady=10, side=tk.LEFT, padx=20)

        score_var = tk.StringVar(value="分数: 0")
        tk.Label(win, textvariable=score_var, font=(UI_FONT, 14), bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(anchor="w", pady=10)
        
        def draw():
            canvas.delete("all")
            for r in range(rows):
                for c in range(cols):
                    if grid[r][c] != 0:
                        canvas.create_rectangle(c*cell_size, r*cell_size, (c+1)*cell_size, (r+1)*cell_size, fill=grid[r][c], outline="#333")
            if state["shape"]:
                for r, row in enumerate(state["shape"]):
                    for c, val in enumerate(row):
                        if val:
                            x, y = (state["x"]+c)*cell_size, (state["y"]+r)*cell_size
                            canvas.create_rectangle(x, y, x+cell_size, y+cell_size, fill=state["color"], outline="#333")

        def new_piece():
            idx = random.randint(0, len(shapes)-1)
            state["shape"] = shapes[idx]
            state["color"] = colors[idx]
            state["x"] = cols // 2 - len(state["shape"][0]) // 2
            state["y"] = 0
            if not valid(0, 0):
                state["running"] = False
                messagebox.showinfo("游戏结束", f"最终分数: {state['score']}", parent=win)

        def valid(dx, dy, shape=None):
            s = shape or state["shape"]
            for r, row in enumerate(s):
                for c, val in enumerate(row):
                    if val:
                        nx, ny = state["x"]+c+dx, state["y"]+r+dy
                        if nx < 0 or nx >= cols or ny >= rows or (ny >= 0 and grid[ny][nx] != 0): return False
            return True

        def lock_piece():
            for r, row in enumerate(state["shape"]):
                for c, val in enumerate(row):
                    if val:
                        ny, nx = state["y"]+r, state["x"]+c
                        if 0 <= ny < rows and 0 <= nx < cols: grid[ny][nx] = state["color"]
            
            cleared = 0
            for r in range(rows-1, -1, -1):
                if all(grid[r]):
                    del grid[r]
                    grid.insert(0, [0]*cols)
                    cleared += 1
            if cleared > 0:
                state["score"] += cleared * 100
                score_var.set(f"分数: {state['score']}")
                state["speed"] = max(100, state["speed"] - 20)
            new_piece()

        def move(dx, dy):
            if not state["running"]: return
            if valid(dx, dy):
                state["x"] += dx
                state["y"] += dy
                draw()
            elif dy > 0:
                lock_piece()

        def rotate():
            if not state["running"]: return
            rotated = [list(row) for row in zip(*state["shape"][::-1])]
            if valid(0, 0, rotated):
                state["shape"] = rotated
                draw()

        def game_loop():
            if not state["running"] or not win.winfo_exists(): return
            move(0, 1)
            state["task_id"] = win.after(state["speed"], game_loop)

        def on_key(e):
            if e.keysym == "Left": move(-1, 0)
            elif e.keysym == "Right": move(1, 0)
            elif e.keysym == "Down": move(0, 1)
            elif e.keysym == "Up": rotate()
            elif e.keysym == "space":
                while valid(0, 1): state["y"] += 1
                lock_piece()
                draw()

        win.bind("<KeyPress>", on_key)
        win.focus_force()
        
        new_piece()
        draw()
        game_loop()

    # ==========================================
    # 🌻 植物大战僵尸代码
    # ==========================================
    def play_pvz(self):
        """🌻 植物大战僵尸：在 apps_games.py 里，这里只负责启动"""
        try:
            from apps_games import open_game
        except ImportError as e:
            messagebox.showwarning(
                "缺少模块",
                f"没有找到 apps_games.py，请确保它和 app_store.py 放在同一个目录。\n\n{e}",
                parent=self.window)
            return
        try:
            open_game(self.main_app, self.parent)
        except Exception as e:
            messagebox.showerror("启动失败", f"植物大战僵尸启动出错：{e}",
                                 parent=self.window)



    def game_box(self):
        """🎮 小游戏合集：所有小游戏都从这里进"""
        win = self.main_app.register_window(tk.Toplevel(self.parent))
        win.title("🎮 小游戏合集")
        win.geometry("500x520")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        header = tk.Frame(win, bg=Theme.BG_CARD, height=52)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🎮 小游戏合集", font=(UI_FONT, 15, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=10)
        tk.Label(header, text="7 款小游戏", font=(UI_FONT, 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=18)

        frame_main = tk.Frame(win, bg=Theme.BG_MAIN)
        frame_main.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        def btn(parent_, text, cmd, color=Theme.BTN_PRIMARY, width=16):
            """本地小按钮（app_store 里没有 HoverButton，这里自带悬停效果）"""
            b = tk.Button(parent_, text=text, command=cmd, bg=color, fg=Theme.TEXT,
                          font=(UI_FONT, 10), relief=tk.FLAT, bd=0,
                          cursor="hand2", activebackground=Theme.BG_HOVER,
                          activeforeground=Theme.TEXT, padx=6, pady=5, width=width)
            def on_enter(event=None):
                try:
                    b.config(bg=Theme.BG_HOVER)
                except Exception:
                    pass

            def on_leave(event=None):
                try:
                    b.config(bg=color)
                except Exception:
                    pass
            b.bind("<Enter>", on_enter)
            b.bind("<Leave>", on_leave)
            return b

        def clear_frame():
            for w in frame_main.winfo_children():
                w.destroy()

        def back_menu():
            clear_frame()
            draw_menu()

        def external(fn):
            """独立游戏：另开一个窗口，合集窗口留着当入口"""
            def go():
                try:
                    fn()
                except Exception as e:
                    messagebox.showerror("启动失败", str(e), parent=win)
            return go

        # ================= 主菜单 =================
        def draw_menu():
            clear_frame()
            tk.Label(frame_main, text="完整游戏", font=(UI_FONT, 10, "bold"),
                     bg=Theme.BG_MAIN, fg=Theme.ACCENT).pack(anchor="w")

            grid = tk.Frame(frame_main, bg=Theme.BG_MAIN)
            grid.pack(fill=tk.X, pady=(4, 8))
            games = [
                ("🐍 贪吃蛇", self.main_app.game_snake),
                ("🧱 俄罗斯方块", self.play_tetris),
                ("🌻 植物大战僵尸", self.play_pvz),
                ("🧠 记忆翻牌", self.play_memory),
                ("⭕ 井字棋", self.play_tictactoe),
            ]
            for i, (name, fn) in enumerate(games):
                btn(grid, name, external(fn), Theme.BTN_PRIMARY, width=15).grid(
                    row=i // 2, column=i % 2, padx=3, pady=3, sticky="ew")
            grid.columnconfigure(0, weight=1)
            grid.columnconfigure(1, weight=1)

            tk.Label(frame_main, text="内置小游戏", font=(UI_FONT, 10, "bold"),
                     bg=Theme.BG_MAIN, fg=Theme.ACCENT).pack(anchor="w")
            inline = tk.Frame(frame_main, bg=Theme.BG_MAIN)
            inline.pack(fill=tk.X, pady=(4, 8))
            btn(inline, "✊ 石头剪刀布", draw_rps, Theme.BTN_DEFAULT, width=15).grid(
                row=0, column=0, padx=3, pady=3, sticky="ew")
            btn(inline, "🔢 猜数字", draw_guess, Theme.BTN_DEFAULT, width=15).grid(
                row=0, column=1, padx=3, pady=3, sticky="ew")
            inline.columnconfigure(0, weight=1)
            inline.columnconfigure(1, weight=1)

            tk.Label(frame_main,
                     text="点上面的按钮会另开一个游戏窗口，合集窗口可以留着当游戏入口。",
                     font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
                     wraplength=440, justify="left").pack(anchor="w", pady=(4, 0))

            btn(frame_main, "关闭窗口", lambda: win._on_close(), Theme.BTN_DANGER,
                width=12).pack(pady=10)

        # ================= 石头剪刀布 =================
        def draw_rps():
            clear_frame()
            tk.Label(frame_main, text="✊ 石头剪刀布", font=(UI_FONT, 14, "bold"),
                     bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(pady=(6, 4))
            result_var = tk.StringVar(value="选一个出拳吧")
            tk.Label(frame_main, textvariable=result_var, font=(UI_FONT, 11),
                     bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, wraplength=420,
                     justify="center").pack(pady=(0, 10))

            def play(select):
                opts = ["石头", "剪刀", "布"]
                cpu = random.choice(opts)
                if select == cpu:
                    res = "平局"
                elif ((select == "石头" and cpu == "剪刀") or
                      (select == "剪刀" and cpu == "布") or
                      (select == "布" and cpu == "石头")):
                    res = "你赢了！"
                else:
                    res = "你输了"
                result_var.set(f"你出 {select}，电脑出 {cpu}\n{res}")

            row = tk.Frame(frame_main, bg=Theme.BG_MAIN)
            row.pack(pady=4)
            for txt, emo in (("石头", "✊"), ("剪刀", "✌️"), ("布", "✋")):
                btn(row, f"{emo} {txt}", lambda t=txt: play(t), Theme.BTN_PRIMARY,
                    width=7).pack(side=tk.LEFT, padx=4)

            btn(frame_main, "← 返回菜单", back_menu, Theme.BTN_DEFAULT,
                width=12).pack(pady=14)

        # ================= 猜数字 =================
        def draw_guess():
            clear_frame()
            target = random.randint(1, 100)
            tk.Label(frame_main, text="🔢 猜数字（1~100）", font=(UI_FONT, 14, "bold"),
                     bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(pady=(6, 4))
            msg_var = tk.StringVar(value="输入一个数字，我告诉你大了还是小了")
            tk.Label(frame_main, textvariable=msg_var, font=(UI_FONT, 11),
                     bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, wraplength=420,
                     justify="center").pack(pady=(0, 10))

            entry = tk.Entry(frame_main, font=(UI_FONT, 13), bg=Theme.BG_PANEL,
                             fg=Theme.TEXT, insertbackground=Theme.ACCENT,
                             relief=tk.FLAT, width=10, justify="center", bd=0)
            entry.pack(pady=6, ipady=4)
            entry.focus_set()
            tries = {"n": 0}

            def check(event=None):
                txt = entry.get().strip()
                if not txt:
                    return
                if not txt.isdigit():
                    msg_var.set("请输入数字！")
                    return
                n = int(txt)
                tries["n"] += 1
                if n < target:
                    msg_var.set(f"小了！已猜 {tries['n']} 次")
                elif n > target:
                    msg_var.set(f"大了！已猜 {tries['n']} 次")
                else:
                    msg_var.set(f"🎉 猜对了！答案就是 {target}，共用了 {tries['n']} 次")
                    entry.config(state=tk.DISABLED)
                entry.delete(0, tk.END)

            entry.bind("<Return>", check)
            btn(frame_main, "提交", check, Theme.BTN_SUCCESS, width=10).pack(pady=6)
            btn(frame_main, "← 返回菜单", back_menu, Theme.BTN_DEFAULT,
                width=12).pack(pady=10)

        draw_menu()

    # ==========================================
    # 🧠 记忆翻牌
    # ==========================================
    def play_memory(self):
        win = self.main_app.register_window(tk.Toplevel(self.parent))
        win.title("🧠 记忆翻牌")
        win.geometry("440x520")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        emojis = ["🐱", "🐶", "🦊", "🐼", "🐰", "🐸"]
        deck = emojis * 2
        random.shuffle(deck)

        state = {
            "first": None,
            "lock": False,
            "matched": set(),
            "moves": 0
        }
        buttons = []

        top = tk.Frame(win, bg=Theme.BG_PANEL)
        top.pack(fill=tk.X, padx=12, pady=10)
        moves_var = tk.StringVar(value="步数：0")
        tk.Label(top, textvariable=moves_var, font=(UI_FONT, 12, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT).pack(side=tk.LEFT, padx=10)

        def reset_game():
            """重新开局"""
            nonlocal deck
            deck = emojis * 2
            random.shuffle(deck)
            state["first"] = None
            state["lock"] = False
            state["matched"].clear()
            state["moves"] = 0
            moves_var.set("步数：0")
            for idx, btn in enumerate(buttons):
                btn.config(text="❓", state=tk.NORMAL)

        tk.Button(top, text="🔄重新开始", command=reset_game, font=(UI_FONT, 10),
                  bg=Theme.BTN_PRIMARY, fg=Theme.TEXT, relief=tk.FLAT).pack(side=tk.RIGHT, padx=10)

        grid = tk.Frame(win, bg=Theme.BG_MAIN)
        grid.pack(pady=8)

        def on_click(i):
            if state["lock"]:
                return
            # 已经配对的卡片禁止点击
            if i in state["matched"]:
                return
            btn = buttons[i]
            # =========修复核心：禁止点击同一张卡片两次=========
            if state["first"] == i:
                return

            btn.config(text=deck[i])

            if state["first"] is None:
                # 第一张牌
                state["first"] = i
                return

            # 第二张牌
            state["moves"] += 1
            moves_var.set(f"步数：{state['moves']}")
            j = state["first"]
            state["first"] = None
            state["lock"] = True

            btn1 = buttons[j]
            if deck[i] == deck[j]:
                # 配对成功
                state["matched"].add(i)
                state["matched"].add(j)
                btn.config(state=tk.DISABLED)
                btn1.config(state=tk.DISABLED)
                if len(state["matched"]) == len(deck):
                    from tkinter import messagebox
                    messagebox.showinfo("🎉胜利", f"全部配对完成！总步数：{state['moves']}", parent=win)
                state["lock"] = False
            else:
                # 不匹配，延时翻回去
                def flip_back():
                    try:
                        buttons[i].config(text="❓", state=tk.NORMAL)
                        buttons[j].config(text="❓", state=tk.NORMAL)
                    except Exception:
                        pass
                    state["lock"] = False

                win.after(700, flip_back)

        buttons.clear()
        for i in range(len(deck)):
            r, c = divmod(i, 3)
            b = tk.Button(grid, text="❓", font=("Segoe UI Emoji", 22),
                          width=4, height=2, bg=Theme.BG_CARD, fg=Theme.TEXT,
                          activebackground=Theme.BG_PANEL, relief=tk.FLAT,
                          cursor="hand2", bd=0,
                          command=lambda idx=i: on_click(idx))
            b.grid(row=r, column=c, padx=6, pady=6)
            buttons.append(b)
#===============================
#⭕ 井字棋代码                   =
#===============================
    def play_tictactoe(self):
        win = self.main_app.register_window(tk.Toplevel(self.parent))
        win.title("⭕ 井字棋")
        win.geometry("360x430")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        board = [""] * 9
        buttons = []
        state = {"turn": "X", "over": False}
        wins = [(0, 1, 2), (3, 4, 5), (6, 7, 8),
                (0, 3, 6), (1, 4, 7), (2, 5, 8),
                (0, 4, 8), (2, 4, 6)]

        status_var = tk.StringVar(value="⚫ X 回合")
        tk.Label(win, textvariable=status_var, font=(UI_FONT, 14, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(pady=12)

        grid = tk.Frame(win, bg=Theme.BG_MAIN)
        grid.pack()

        def check_winner():
            for a, b, c in wins:
                if board[a] and board[a] == board[b] == board[c]:
                    return board[a]
            if all(board):
                return "draw"
            return None

        def on_click(i):
            if state["over"] or board[i]:
                return
            board[i] = state["turn"]
            buttons[i].config(text=state["turn"],
                              fg=Theme.BTN_PRIMARY if state["turn"] == "X" else Theme.BTN_DANGER)
            result = check_winner()
            if result == "draw":
                state["over"] = True
                status_var.set("🤝 平局！")
                messagebox.showinfo("井字棋", "双方打平！")
            elif result:
                state["over"] = True
                status_var.set(f"🎉 {result} 获胜！")
                messagebox.showinfo("井字棋", f"{result} 连成一线，获胜！")
            else:
                state["turn"] = "O" if state["turn"] == "X" else "X"
                status_var.set("⚫ X 回合" if state["turn"] == "X" else "🔴 O 回合")

        for i in range(9):
            btn = tk.Button(grid, text="", font=(UI_FONT, 22, "bold"),
                            width=3, height=1, bg=Theme.BG_CARD, fg=Theme.TEXT,
                            relief=tk.FLAT, cursor="hand2", bd=2,
                            command=lambda idx=i: on_click(idx))
            btn.grid(row=i // 3, column=i % 3, padx=4, pady=4)
            buttons.append(btn)

        def restart():
            for i in range(9):
                board[i] = ""
                buttons[i].config(text="")
            state["turn"] = "X"
            state["over"] = False
            status_var.set("⚫ X 回合")

        tk.Button(win, text="🔄 重新开始", command=restart, font=(UI_FONT, 10, "bold"),
                  bg=Theme.BG_CARD, fg=Theme.TEXT, relief=tk.FLAT, cursor="hand2",
                  padx=16, pady=6).pack(pady=16)
    ###################################
    #🐦 Flappy Bird 像素鸟
    ###################################
    def play_flappy(self):
        """🐦 像素鸟：空格/点击起飞，穿过水管间隙才加分"""
        win = self.main_app.register_window(tk.Toplevel(self.parent))
        win.title("🐦 Flappy Bird")
        win.geometry("400x560")
        win.configure(bg="#70c5ce")
        win.resizable(False, False)

        W, H, GROUND = 400, 560, 60
        PLAY_H = H - GROUND
        BX, BR = 70, 14
        GRAVITY, JUMP, SPEED = 0.42, -7.2, 4.2
        FRAME, PIPE_EVERY, PIPE_GAP = 16, 1450, 150

        canvas = tk.Canvas(win, width=W, height=H, bg="#70c5ce", highlightthickness=0)
        canvas.pack()

        # 地面和云（纯装饰）
        canvas.create_rectangle(0, PLAY_H, W, H, fill="#ded895", outline="")
        canvas.create_rectangle(0, PLAY_H, W, PLAY_H + 8, fill="#c9c069", outline="")
        for cx, cy, r in ((80, 80, 34), (300, 132, 26), (196, 58, 20)):
            canvas.create_oval(cx - r, cy - r * 0.6, cx + r, cy + r * 0.6,
                               fill="#9fd8e0", outline="")

        state = {"y": PLAY_H // 2, "vy": 0, "score": 0, "best": 0,
                 "alive": True, "started": False, "over": False,
                 "pipes": [], "job": None, "spawn": None}

        bird = canvas.create_oval(BX - BR, state["y"] - BR, BX + BR, state["y"] + BR,
                                  fill="#FFD700", outline="#FF8C00", width=2,
                                  tags=("bird",))
        score_id = canvas.create_text(W // 2, 76, text="0", fill="#ffffff",
                                      font=(UI_FONT, 28, "bold"), tags=("hud",))
        canvas.create_text(W // 2, PLAY_H // 2 + 52,
                           text="按空格 / 点击开始", fill="#0b4f6c",
                           font=(UI_FONT, 13, "bold"), tags=("hint", "hud"))
        canvas.flappy_state = state

        def setup_bird():
            canvas.coords(bird, BX - BR, state["y"] - BR, BX + BR, state["y"] + BR)
            canvas.tag_raise("hud")

        def bird_box():
            # 内缩 2px，手感比视觉宽容一点点
            return (BX - BR + 2, state["y"] - BR + 2, BX + BR - 2, state["y"] + BR - 2)

        def hit(rect):
            if not rect:
                return False
            bx1, by1, bx2, by2 = bird_box()
            return bx1 < rect[2] and bx2 > rect[0] and by1 < rect[3] and by2 > rect[1]

        def stop_jobs():
            for key in ("job", "spawn"):
                jid = state.get(key)
                if jid:
                    try:
                        win.after_cancel(jid)
                    except Exception:
                        pass
                state[key] = None

        def die(reason):
            state["alive"] = False
            state["over"] = True
            stop_jobs()
            state["best"] = max(state["best"], state["score"])
            canvas.delete("overlay")
            canvas.create_rectangle(52, 168, W - 52, 352, fill="#0b2b33",
                                    outline="#ffffff", width=2, tags=("overlay",))
            canvas.create_text(W // 2, 212, text="游戏结束", fill="#ffd700",
                               font=(UI_FONT, 22, "bold"), tags=("overlay",))
            canvas.create_text(W // 2, 254, text=reason, fill="#ffffff",
                               font=(UI_FONT, 11), tags=("overlay",))
            canvas.create_text(W // 2, 288,
                               text=f"得分 {state['score']}    最高 {state['best']}",
                               fill="#7fe7ff", font=(UI_FONT, 12, "bold"),
                               tags=("overlay",))
            canvas.create_text(W // 2, 322, text="点击 / 空格 再来一局",
                               fill="#ffffff", font=(UI_FONT, 11),
                               tags=("overlay",))

        def tick():
            state["job"] = None
            try:
                if not win.winfo_exists() or not state["alive"]:
                    return
            except Exception:
                return

            state["vy"] = min(state["vy"] + GRAVITY, 13)
            state["y"] += state["vy"]
            setup_bird()

            if state["y"] - BR <= 0:
                state["y"] = BR
                setup_bird()
                die("飞太高，撞到屏幕顶了")
                return
            if state["y"] + BR >= PLAY_H:
                state["y"] = PLAY_H - BR
                setup_bird()
                die("掉到地上了")
                return

            for p in list(state["pipes"]):
                canvas.move(p["top"], -SPEED, 0)
                canvas.move(p["bottom"], -SPEED, 0)
                if hit(canvas.coords(p["top"])) or hit(canvas.coords(p["bottom"])):
                    die("撞到水管了")
                    return
                if canvas.coords(p["top"])[2] < 0:
                    canvas.delete(p["top"])
                    canvas.delete(p["bottom"])
                    state["pipes"].remove(p)
                    state["score"] += 1
                    canvas.itemconfig(score_id, text=str(state["score"]))

            state["job"] = win.after(FRAME, tick)

        def spawn():
            state["spawn"] = None
            try:
                if not win.winfo_exists() or not state["alive"]:
                    return
            except Exception:
                return
            gy = random.randint(70, PLAY_H - 70 - PIPE_GAP)
            top = canvas.create_rectangle(W, -20, W + 54, gy,
                                          fill="#2ecc71", outline="#27ae60", width=2)
            bot = canvas.create_rectangle(W, gy + PIPE_GAP, W + 54, PLAY_H,
                                          fill="#2ecc71", outline="#27ae60", width=2)
            canvas.tag_lower(top, "bird")
            canvas.tag_lower(bot, "bird")
            canvas.tag_raise("hud")
            state["pipes"].append({"top": top, "bottom": bot})
            state["spawn"] = win.after(PIPE_EVERY, spawn)

        def reset():
            stop_jobs()
            for p in state["pipes"]:
                canvas.delete(p["top"])
                canvas.delete(p["bottom"])
            state["pipes"].clear()
            canvas.delete("overlay")
            state.update({"y": PLAY_H // 2, "vy": 0, "score": 0,
                          "alive": True, "started": False, "over": False})
            canvas.itemconfig(score_id, text="0")
            canvas.create_text(W // 2, PLAY_H // 2 + 52,
                               text="按空格 / 点击开始", fill="#0b4f6c",
                               font=(UI_FONT, 13, "bold"), tags=("hint", "hud"))
            setup_bird()

        def press(event=None):
            try:
                if not win.winfo_exists():
                    return
            except Exception:
                return
            if state["over"]:
                # 死后一点就直接重开并起飞，不用点两次
                reset()
                state["started"] = True
                canvas.delete("hint")
                state["vy"] = JUMP
                tick()
                spawn()
                return
            if not state["started"]:
                state["started"] = True
                canvas.delete("hint")
                state["vy"] = JUMP
                tick()
                spawn()
                return
            state["vy"] = JUMP

        # canvas 盖住了窗口，只绑 win 的话点屏幕根本不会跳
        for w in (win, canvas):
            w.bind("<space>", press)
            w.bind("<Button-1>", press)

        def on_destroy(event=None):
            if event is not None and getattr(event, "widget", None) is not win:
                return
            state["alive"] = False
            stop_jobs()

        win.bind("<Destroy>", on_destroy)
        try:
            win.focus_force()
        except Exception:
            pass


    # ==========================================
    # ☠️ 趣味模拟病毒
    # ==========================================
    # ==========================================
    # 🧰 实用工具（番茄钟 / 待办 / 系统信息 / 世界时钟）
    # ==========================================
    UNIT_TABLE = {
        "长度": {"米": 1.0, "千米": 1000.0, "厘米": 0.01, "毫米": 0.001,
                 "英寸": 0.0254, "英尺": 0.3048, "码": 0.9144, "英里": 1609.344},
        "重量": {"千克": 1.0, "克": 0.001, "吨": 1000.0, "斤": 0.5,
                 "磅": 0.45359237, "盎司": 0.028349523},
        "面积": {"平方米": 1.0, "平方千米": 1e6, "公顷": 10000.0,
                 "亩": 666.666667, "平方英尺": 0.09290304, "英亩": 4046.856422},
        "体积": {"升": 1.0, "毫升": 0.001, "立方米": 1000.0, "美制加仑": 3.785411784},
        "速度": {"米/秒": 1.0, "千米/时": 0.277777778, "英里/时": 0.44704,
                 "节": 0.514444444},
        "数据": {"字节": 1.0, "KB": 1024.0, "MB": 1048576.0,
                 "GB": 1073741824.0, "TB": 1099511627776.0},
        "温度": {"摄氏度": 1.0, "华氏度": 1.0, "开尔文": 1.0},
    }

    WORLD_CITIES = [
        ("北京", "Asia/Shanghai", 8),
        ("东京", "Asia/Tokyo", 9),
        ("悉尼", "Australia/Sydney", 10),
        ("迪拜", "Asia/Dubai", 4),
        ("莫斯科", "Europe/Moscow", 3),
        ("巴黎", "Europe/Paris", 1),
        ("伦敦", "Europe/London", 0),
        ("纽约", "America/New_York", -5),
        ("洛杉矶", "America/Los_Angeles", -8),
    ]

    def _tool_window(self, title, w, h):
        win = self.main_app.register_window(tk.Toplevel(self.parent))
        win.title(title)
        win.geometry(f"{w}x{h}")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)
        return win

    def _tool_button(self, parent, text, cmd, color=None, width=9):
        return tk.Button(parent, text=text, command=cmd,
                         font=(UI_FONT, 10, "bold"),
                         bg=color or Theme.BG_CARD, fg=Theme.TEXT,
                         activebackground=Theme.BG_HOVER,
                         activeforeground=Theme.TEXT,
                         relief=tk.FLAT, cursor="hand2", padx=10, pady=5,
                         width=width)



    # ---------- 🍅 番茄钟 ----------
    def tool_pomodoro(self):
        win = self._tool_window("🍅 番茄钟", 420, 400)

        state = {"work": 25, "rest": 5, "mode": "work",
                 "left": 25 * 60, "running": False, "job": None}
        mode_var = tk.StringVar(value="🍅 专注中")
        time_var = tk.StringVar(value="25:00")

        tk.Label(win, textvariable=mode_var, font=(UI_FONT, 12, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(pady=(26, 4))
        tk.Label(win, textvariable=time_var, font=("Consolas", 40, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.GOLD).pack()

        canvas = tk.Canvas(win, width=320, height=26, bg=Theme.BG_PANEL,
                           highlightthickness=0)
        canvas.pack(pady=14)
        canvas.create_rectangle(6, 6, 314, 22, fill=Theme.BG_MAIN, outline="")
        bar = canvas.create_rectangle(6, 6, 6, 22, fill=Theme.BTN_SUCCESS, outline="")

        cfg_row = tk.Frame(win, bg=Theme.BG_MAIN)
        cfg_row.pack(pady=4)
        tk.Label(cfg_row, text="专注", font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        w_spin = tk.Spinbox(cfg_row, from_=1, to=90, width=4,
                            font=("Consolas", 10), bg=Theme.BG_CARD,
                            fg=Theme.TEXT, relief=tk.FLAT, justify="center")
        w_spin.delete(0, "end")
        w_spin.insert(0, "25")
        w_spin.pack(side=tk.LEFT, padx=4)
        tk.Label(cfg_row, text="分钟   休息", font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        r_spin = tk.Spinbox(cfg_row, from_=1, to=60, width=4,
                            font=("Consolas", 10), bg=Theme.BG_CARD,
                            fg=Theme.TEXT, relief=tk.FLAT, justify="center")
        r_spin.delete(0, "end")
        r_spin.insert(0, "5")
        r_spin.pack(side=tk.LEFT, padx=4)
        tk.Label(cfg_row, text="分钟", font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)

        btn_row = tk.Frame(win, bg=Theme.BG_MAIN)
        btn_row.pack(pady=16)

        def total():
            return max(1, (state["work"] if state["mode"] == "work"
                           else state["rest"])) * 60

        def redraw():
            mm, ss = divmod(max(0, state["left"]), 60)
            time_var.set(f"{mm:02d}:{ss:02d}")
            mode_var.set("🍅 专注中" if state["mode"] == "work" else "☕ 休息中")
            frac = 1 - state["left"] / total()
            frac = max(0.0, min(1.0, frac))
            canvas.coords(bar, 6, 6, 6 + 308 * frac, 22)
            canvas.itemconfig(bar, fill=Theme.BTN_SUCCESS if state["mode"] == "work"
                              else Theme.ACCENT)

        def ring():
            def play():
                try:
                    import winsound
                    for _ in range(3):
                        winsound.Beep(880, 180)
                except Exception:
                    pass
            try:
                import threading
                threading.Thread(target=play, daemon=True).start()
            except Exception:
                pass

        def alive():
            try:
                return win.winfo_exists()
            except Exception:
                return False

        def finish():
            was_work = state["mode"] == "work"
            state["running"] = False
            state["job"] = None
            try:
                ring()
            except Exception:
                pass
            self.main_app.toast(
                "专注结束，休息一下吧 ☕" if was_work else "休息结束，继续干活 🍅",
                icon="🍅")
            state["mode"] = "rest" if was_work else "work"
            state["left"] = total()
            redraw()

        def tick():
            state["job"] = None
            if not alive() or not state["running"]:
                return
            state["left"] -= 1
            if state["left"] <= 0:
                finish()
                return
            redraw()
            state["job"] = win.after(1000, tick)

        def toggle():
            if not state["running"]:
                state["running"] = True
                tick()
                start_btn.config(text="⏸ 暂停")
            else:
                state["running"] = False
                if state["job"]:
                    try:
                        win.after_cancel(state["job"])
                    except Exception:
                        pass
                state["job"] = None
                start_btn.config(text="▶ 开始")

        def reset():
            state["running"] = False
            if state["job"]:
                try:
                    win.after_cancel(state["job"])
                except Exception:
                    pass
            state["job"] = None
            try:
                state["work"] = max(1, int(w_spin.get()))
                state["rest"] = max(1, int(r_spin.get()))
            except Exception:
                state["work"], state["rest"] = 25, 5
            state["mode"] = "work"
            state["left"] = total()
            start_btn.config(text="▶ 开始")
            redraw()

        start_btn = self._tool_button(btn_row, "▶ 开始", toggle, Theme.BTN_PRIMARY, 8)
        start_btn.pack(side=tk.LEFT, padx=6)
        self._tool_button(btn_row, "重置", reset, Theme.BTN_DEFAULT, 8).pack(side=tk.LEFT, padx=6)

        tipv = tk.StringVar(value="专注时段结束会自动切到休息")
        tk.Label(win, textvariable=tipv, font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(pady=(2, 0))
        redraw()

    # ---------- ✅ 待办清单 ----------
    def tool_todo(self):
        path = os.path.join(DATA_DIR, "todo_data.json")

        items = []
        try:
            if os.path.exists(path):
                raw = json.load(open(path, encoding="utf-8"))
                if isinstance(raw, list):
                    for it in raw:
                        if isinstance(it, dict) and "text" in it:
                            items.append({"text": str(it["text"]),
                                          "done": bool(it.get("done"))})
        except Exception:
            items = []

        win = self._tool_window("✅ 待办清单", 470, 540)
        cnt_var = tk.StringVar(value="")

        row_add = tk.Frame(win, bg=Theme.BG_MAIN)
        row_add.pack(fill=tk.X, padx=16, pady=(14, 8))
        entry = tk.Entry(row_add, font=(UI_FONT, 11), bg=Theme.BG_CARD,
                         fg=Theme.TEXT, insertbackground=Theme.TEXT,
                         relief=tk.FLAT)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5)

        wrap = tk.Frame(win, bg=Theme.BG_PANEL)
        wrap.pack(fill=tk.BOTH, expand=True, padx=16)
        canvas = tk.Canvas(wrap, bg=Theme.BG_PANEL, highlightthickness=0)
        sb = tk.Scrollbar(wrap, orient=tk.VERTICAL, command=canvas.yview)
        inner = tk.Frame(canvas, bg=Theme.BG_PANEL)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        def refresh_scroll(_=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        inner.bind("<Configure>", refresh_scroll)

        def save():
            try:
                json.dump(items, open(path, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=2)
            except Exception:
                pass

        def count():
            done = sum(1 for i in items if i["done"])
            cnt_var.set(f"共 {len(items)} 项 · 已完成 {done} 项")

        def render():
            for w in inner.winfo_children():
                w.destroy()
            if not items:
                tk.Label(inner, text="还没有待办，上面输入框加一条吧",
                         font=(UI_FONT, 10), bg=Theme.BG_PANEL,
                         fg=Theme.TEXT_DIM).pack(pady=40)
            for idx, it in enumerate(items):
                row = tk.Frame(inner, bg=Theme.BG_PANEL)
                row.pack(fill=tk.X, pady=1, padx=4)
                var = tk.BooleanVar(value=it["done"])

                def on_toggle(i=idx, v=var):
                    items[i]["done"] = bool(v.get())
                    save()
                    count()

                cb = tk.Checkbutton(row, text=it["text"], variable=var,
                                    command=on_toggle,
                                    font=(UI_FONT, 10),
                                    bg=Theme.BG_PANEL,
                                    fg=Theme.TEXT_DIM if it["done"] else Theme.TEXT,
                                    selectcolor=Theme.BG_CARD,
                                    activebackground=Theme.BG_PANEL,
                                    activeforeground=Theme.TEXT,
                                    anchor="w", justify="left")
                cb.pack(side=tk.LEFT, fill=tk.X, expand=True)

                def on_del(i=idx):
                    if 0 <= i < len(items):
                        items.pop(i)
                        save()
                        render()

                tk.Button(row, text="×", command=on_del,
                          font=(UI_FONT, 10, "bold"),
                          bg=Theme.BG_PANEL, fg=Theme.ACCENT2,
                          activebackground=Theme.BG_HOVER,
                          activeforeground=Theme.TEXT,
                          relief=tk.FLAT, cursor="hand2", width=2,
                          bd=0).pack(side=tk.RIGHT)
            count()
            refresh_scroll()

        def add():
            t = entry.get().strip()
            if not t:
                return
            items.append({"text": t, "done": False})
            save()
            entry.delete(0, tk.END)
            render()
            canvas.yview_moveto(1.0)

        def clear_done():
            n = sum(1 for i in items if i["done"])
            if not n:
                self.main_app.toast("没有已完成的条目", icon="ℹ️")
                return
            items[:] = [i for i in items if not i["done"]]
            save()
            render()
            self.main_app.toast(f"清掉了 {n} 条已完成", icon="🧹")

        add_btn = self._tool_button(row_add, "添加", add, Theme.BTN_PRIMARY, 6)
        add_btn.pack(side=tk.LEFT, padx=(8, 0))
        entry.bind("<Return>", lambda e: add())

        foot = tk.Frame(win, bg=Theme.BG_MAIN)
        foot.pack(fill=tk.X, padx=16, pady=10)
        tk.Label(foot, textvariable=cnt_var, font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        self._tool_button(foot, "清空已完成", clear_done, Theme.BTN_DEFAULT, 10
                          ).pack(side=tk.RIGHT)

        render()

    # ---------- 📊 系统信息 ----------
    def tool_sysinfo(self):
        win = self._tool_window("📊 系统信息", 520, 470)
        fields = ["系统版本", "机器架构", "处理器", "CPU 核心",
                  "物理内存", "磁盘空间", "Python 版本",
                  "屏幕分辨率", "主机名", "当前用户"]
        vars_map = {f: tk.StringVar(value="…") for f in fields}

        body = tk.Frame(win, bg=Theme.BG_PANEL)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)
        for i, f in enumerate(fields):
            tk.Label(body, text=f, font=(UI_FONT, 9),
                     bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM,
                     width=12, anchor="w").grid(row=i, column=0, sticky="w",
                                                padx=(12, 6), pady=5)
            tk.Label(body, textvariable=vars_map[f], font=("Consolas", 10),
                     bg=Theme.BG_PANEL, fg=Theme.TEXT, anchor="w",
                     justify="left", wraplength=330).grid(
                row=i, column=1, sticky="w", pady=5)

        def mem_gb():
            try:
                import ctypes

                class MS(ctypes.Structure):
                    _fields_ = [("dwLength", ctypes.c_ulong),
                                ("dwMemoryLoad", ctypes.c_ulong),
                                ("ullTotalPhys", ctypes.c_ulonglong),
                                ("ullAvailPhys", ctypes.c_ulonglong),
                                ("ullTotalPageFile", ctypes.c_ulonglong),
                                ("ullAvailPageFile", ctypes.c_ulonglong),
                                ("ullTotalVirtual", ctypes.c_ulonglong),
                                ("ullAvailVirtual", ctypes.c_ulonglong),
                                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
                m = MS()
                m.dwLength = ctypes.sizeof(MS)
                ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
                return m.ullTotalPhys / 1024 ** 3, m.ullAvailPhys / 1024 ** 3
            except Exception:
                return None

        def collect():
            import platform
            import shutil
            import sys
            import getpass
            vars_map["系统版本"].set(f"{platform.system()} {platform.release()}")
            vars_map["机器架构"].set(platform.machine() or "未知")
            vars_map["处理器"].set((platform.processor() or "未知")[:48])
            vars_map["CPU 核心"].set(f"{os.cpu_count()} 个逻辑核心")
            g = mem_gb()
            if g:
                vars_map["物理内存"].set(f"{g[0]:.1f} GB（可用 {g[1]:.1f} GB）")
            else:
                vars_map["物理内存"].set("读取失败")
            try:
                du = shutil.disk_usage(os.path.dirname(os.path.abspath(__file__)))
                vars_map["磁盘空间"].set(
                    f"总共 {du.total / 1024 ** 3:.1f} GB · "
                    f"可用 {du.free / 1024 ** 3:.1f} GB")
            except Exception:
                vars_map["磁盘空间"].set("读取失败")
            vars_map["Python 版本"].set(platform.python_version()
                                        + f"（{sys.executable.split(os.sep)[-1]}）")
            try:
                vars_map["屏幕分辨率"].set(
                    f"{win.winfo_screenwidth()} x {win.winfo_screenheight()}")
            except Exception:
                vars_map["屏幕分辨率"].set("未知")
            vars_map["主机名"].set(platform.node() or "未知")
            try:
                vars_map["当前用户"].set(getpass.getuser())
            except Exception:
                vars_map["当前用户"].set("未知")

        foot = tk.Frame(win, bg=Theme.BG_MAIN)
        foot.pack(fill=tk.X, padx=16, pady=(0, 12))
        self._tool_button(foot, "刷新", lambda: (collect(),
                                                self.main_app.toast("信息已刷新", icon="📊")),
                          Theme.BTN_PRIMARY, 8).pack(side=tk.RIGHT)
        collect()

    # ---------- 🕐 世界时钟 ----------
    def tool_worldclock(self):
        win = self._tool_window("🕐 世界时钟", 480, 500)
        import datetime as dt

        def now_in(tz_name, off):
            try:
                from zoneinfo import ZoneInfo
                return dt.datetime.now(ZoneInfo(tz_name))
            except Exception:
                return dt.datetime.now(
                    dt.timezone(dt.timedelta(hours=off)))

        rows = []
        for i, (city, tz_name, off) in enumerate(self.WORLD_CITIES):
            card = tk.Frame(win, bg=Theme.BG_PANEL)
            card.pack(fill=tk.X, padx=16, pady=3)
            tk.Label(card, text=city, font=(UI_FONT, 10),
                     bg=Theme.BG_PANEL, fg=Theme.TEXT, width=6,
                     anchor="w").pack(side=tk.LEFT, padx=(12, 0), pady=6)
            t_lbl = tk.Label(card, text="--:--:--", font=("Consolas", 15, "bold"),
                             bg=Theme.BG_PANEL, fg=Theme.ACCENT)
            t_lbl.pack(side=tk.LEFT, padx=8)
            d_lbl = tk.Label(card, text="", font=(UI_FONT, 8),
                             bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM)
            d_lbl.pack(side=tk.RIGHT, padx=12)
            rows.append((tz_name, off, t_lbl, d_lbl))

        local = tk.Label(win, text="", font=(UI_FONT, 9),
                         bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM)
        local.pack(pady=(6, 10))

        def alive():
            try:
                return win.winfo_exists()
            except Exception:
                return False

        def tick():
            if not alive():
                return
            for tz_name, off, t_lbl, d_lbl in rows:
                n = now_in(tz_name, off)
                t_lbl.config(text=n.strftime("%H:%M:%S"))
                d_lbl.config(text=n.strftime("%m-%d"))
            local.config(text="本机时间 " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                         + " · 每秒刷新")
            win.after(1000, tick)

        tick()

    def execute_virus(self):
        ans = messagebox.askyesno("⚠️ 严重警告",
                                  "您确定要运行【极恶病毒】吗？\n\n这可能会让您的系统崩溃！",
                                  icon="warning", parent=self.window)
        if not ans:
            return

        # tkinter 不是线程安全的：所有窗口一律在主线程用 after 错开生成。
        # 以前用 threading.Thread 建窗口，会让 Tcl 解释器直接崩掉（即"炸了"）。
        def spawn_failure_window(i):
            try:
                if not self.parent.winfo_exists():
                    return
                w = self.main_app.register_window(tk.Toplevel(self.parent))
                w.title("☠️ SYSTEM FAILURE")
                w.geometry("300x150")
                w.geometry(f"+{random.randint(100, 800)}+{random.randint(100, 600)}")
                w.configure(bg="red")
                w.attributes("-topmost", True)
                tk.Label(w, text="⚠️ 您的系统已被入侵！", font=(UI_FONT, 12, "bold"),
                         bg="red", fg="white").pack(pady=20)
                tk.Label(w, text=f"错误代码: 0x{i}F8A2", font=("Consolas", 10),
                         bg="red", fg="yellow").pack()
                w.after(2500, lambda: w._on_close() if w.winfo_exists() else None)
            except Exception:
                pass

        for i in range(8):
            self.parent.after(i * 90, lambda i=i: spawn_failure_window(i))

        bsod = self.main_app.register_window(tk.Toplevel(self.parent))
        bsod.attributes("-fullscreen", True)
        bsod.configure(bg="#0000aa")
        bsod.attributes("-topmost", True)

        tk.Label(bsod, text=":(", font=("Segoe UI", 80),
                 bg="#0000aa", fg="white").pack(anchor="w", padx=100, pady=(100, 20))
        bsod_text = ("您的电脑遇到问题，需要重新启动。\n"
                     "我们只收集某些错误信息...\n\n"
                     "CRITICAL_PROCESS_DIED\n极恶病毒: v6.6.6")
        tk.Label(bsod, text=bsod_text, font=(UI_FONT, 18),
                 bg="#0000aa", fg="white", justify="left").pack(anchor="w", padx=100, pady=20)

        progress_var = tk.StringVar(value="0% 完成")
        tk.Label(bsod, textvariable=progress_var, font=(UI_FONT, 18),
                 bg="#0000aa", fg="white").pack(anchor="w", padx=100)

        def close_bsod():
            try:
                if bsod.winfo_exists():
                    handler = getattr(bsod, "_on_close", None)
                    if callable(handler):
                        handler()
                    else:
                        bsod.destroy()
            except Exception:
                pass

        def fake_progress(val=0):
            if not bsod.winfo_exists():
                return
            try:
                if val <= 100:
                    progress_var.set(f"{val}% 完成")
                    bsod.after(100, fake_progress, val + 10)
                else:
                    close_bsod()
                    self._virus_aftermath()
            except Exception:
                close_bsod()

        # 兜底：不管中间出什么事，蓝屏最多停留 6 秒，防止全屏窗口把系统挡住
        bsod.after(6000, close_bsod)
        fake_progress()

    def _virus_aftermath(self):
        """蓝屏结束后：清场、弹黑客留言、把病毒从已安装列表里摘掉"""
        try:
            self.main_app.close_all_windows()
        except Exception:
            pass

        try:
            fake_error = self.main_app.register_window(tk.Toplevel(self.parent))
            fake_error.title("☠️ 黑客留言")
            fake_error.geometry("500x200")
            fake_error.configure(bg="black")
            fake_error.geometry(
                f"+{self.parent.winfo_screenwidth() // 2 - 250}"
                f"+{self.parent.winfo_screenheight() // 2 - 100}")
            fake_error.attributes("-topmost", True)

            label = tk.Label(fake_error, text="", font=("Consolas", 14, "bold"),
                             bg="black", fg="#00ff00", justify="left")
            label.pack(pady=30, padx=30)
            msg = ("> 哈哈，被你骗到了！\n"
                   "> 这只是一个模拟病毒。\n"
                   "> 你的文件很安全。\n"
                   "> 欢迎来到 MiniOS！")

            def type_text(i=0):
                if not fake_error.winfo_exists():
                    return
                if i < len(msg):
                    label.config(text=msg[:i + 1] + "█")
                    fake_error.after(80, type_text, i + 1)
                else:
                    label.config(text=msg)
                    fake_error.after(3000, lambda: fake_error._on_close()
                                     if fake_error.winfo_exists() else None)

            type_text()
        except Exception:
            pass

        try:
            if "virus" in self.installed_apps:
                self.installed_apps.remove("virus")
            if "virus" in self.desktop_apps:
                self.desktop_apps.remove("virus")
            self.save_installed()
            self.render_list()
            self.main_app.refresh_desktop_icons()
        except Exception:
            pass

