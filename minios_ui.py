# -*- coding: utf-8 -*-
"""MiniOS 公共 UI 层：配色表、按钮、圆角控件、界面动画（全都在这一个文件里）

原来拆成 minios_ui / minios_round / minios_anim 三个文件，为了让更新时少下几个文件，
合并成这一个；里面的东西一样，调用方式也没变。

    HoverButton 是"工厂"：按开关返回两种按钮之一
        round_ui 关（默认）→ 系统原生 tk.Button，稳
        round_ui 开        → Canvas 自绘圆角按钮（实验性）
    开关在设置中心里改，改完对新开的窗口生效。

    动画：fade_in / fade_out / pop_in / menu_in / toast_in
"""
import tkinter as tk
from tkinter import font as tkfont


# ======================================================================
# 一、圆角控件（Canvas 自绘，零依赖）
# ======================================================================
KEEP = 1          # 圆角曲线上相邻两点的间距（越小越圆）


def round_points(x1, y1, x2, y2, r):
    """圆角矩形的轮廓点（配 smooth=True 的 polygon 用）"""
    r = max(0, min(r, (x2 - x1) // 2, (y2 - y1) // 2))
    if r <= 0:
        return [x1, y1, x2, y1, x2, y2, x1, y2]
    # 顺时针：上边 → 右角 → 右边 → 下角 → 下边 → 左角 → 左边 → 上角
    out = [(x1 + r, y1), (x2 - r, y1),
           (x2, y1 + r), (x2, y2 - r),
           (x2 - r, y2), (x1 + r, y2),
           (x1, y2 - r), (x1, y1 + r),
           (x1 + r, y1)]
    return [v for p in out for v in p]


def draw_round_rect(canvas, x1, y1, x2, y2, r=10, tags=None, **kw):
    """在 Canvas 上画一个圆角矩形，返回 item id"""
    pts = round_points(x1, y1, x2, y2, r)
    return canvas.create_polygon(pts, smooth=True, splinesteps=12,
                                 tags=tags, **kw)


def shade(color, delta):
    """颜色调亮（delta>0）或调暗（delta<0）"""
    try:
        c = color.lstrip("#")
        if len(c) != 6:
            return color
        r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
        r, g, b = (max(0, min(255, v + delta)) for v in (r, g, b))
        return "#%02x%02x%02x" % (r, g, b)
    except Exception:
        return color


class RoundButton(tk.Canvas):
    """圆角按钮：Canvas 画底 + 居中文字，接口尽量对齐 tk.Button

    支持：config(text=/bg=/fg=/state=/command=/font=/width=)、cget、invoke、
          pack/grid/place、悬停变色、点击下沉 1px、阴影
    不支持的（relief/bd/activebackground 之类）会被安静忽略。
    """

    def __init__(self, master, text="", command=None,
                 color="#533483", hover_color=None, width=None, height=None,
                 font=("微软雅黑", 10), radius=10, shadow=True, **kwargs):
        self._parent_bg = self._pick_bg(master, kwargs)
        super().__init__(master, bg=self._parent_bg, highlightthickness=0, bd=0,
                         cursor=kwargs.get("cursor", "hand2"))
        self._text = str(text)
        self._bg = color
        self._fg = kwargs.get("fg", "#ffffff")
        self._hover = hover_color or shade(color, 34)
        self._radius = radius
        self._shadow = shadow
        self._font_spec = font
        self._font = tkfont.Font(font=font)
        self._command = command
        self._state = kwargs.get("state", tk.NORMAL)
        self._padx = int(kwargs.get("padx", 10) or 10)
        self._pady = int(kwargs.get("pady", 6) or 6)
        self._w_chars = width if isinstance(width, (int, float)) else None
        self._h_chars = height if isinstance(height, (int, float)) else None
        self._pressed = False
        self._hot = False

        self._size_to_text()
        self.bind("<Configure>", lambda e: self._render())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._render()

    # ---------------- 内部 ----------------
    @staticmethod
    def _pick_bg(master, kwargs):
        for key in ("parent_bg",):
            if kwargs.get(key):
                return kwargs[key]
        try:
            return master.cget("bg")
        except Exception:
            try:
                return master.cget("background")
            except Exception:
                return "#1a1a2e"

    def _char_w(self):
        return max(6, self._font.measure("0"))

    def _size_to_text(self):
        """按文字算出像素尺寸。

        注意：这里必须直接调 tk.Canvas.configure（super），
        走 self.configure 会被下面的 config() 当成"字符数"再算一遍，
        宽度会一遍遍膨胀、把控件撑成一条怪长条。
        """
        if getattr(self, "_sizing", False):
            return
        self._sizing = True
        try:
            text_w = self._font.measure(self._text)
            if self._w_chars:
                text_w = max(text_w, int(self._w_chars * self._char_w()))
            line_h = self._font.metrics("linespace")
            if self._h_chars:
                h = int(self._h_chars * line_h)
            else:
                h = line_h + self._pady
            h = max(h, line_h + 6)          # 别让按钮被压成一条线
            w = max(text_w + self._padx * 2, 24)
            tk.Canvas.configure(self, width=w, height=h)
        finally:
            self._sizing = False

    def _render(self):
        try:
            self.delete("all")
            w = self.winfo_width() or int(self.cget("width"))
            h = self.winfo_height() or int(self.cget("height"))
            if w <= 1 or h <= 1:
                return
            rr = min(self._radius, h // 2)
            bg = self._bg
            if self._state == tk.DISABLED:
                bg = shade(self._bg, -46)
            elif self._pressed:
                bg = shade(self._bg, -26)
            elif self._hot:
                bg = self._hover

            off = 1 if self._pressed else 0
            if self._shadow:
                draw_round_rect(self, 2, 3, w - 2, h - 1, rr,
                                fill=shade(bg, -55), outline="")
            draw_round_rect(self, 1, off + 1, w - 2, off + h - 3, rr,
                            fill=bg, outline="")
            fg = self._fg if self._state != tk.DISABLED else shade(self._fg, -60)
            self.create_text(w // 2, (h - 3) // 2 + off, text=self._text,
                             fill=fg, font=self._font_spec)
        except Exception:
            pass

    def _on_enter(self, _=None):
        if self._state == tk.DISABLED:
            return
        self._hot = True
        self._render()

    def _on_leave(self, _=None):
        self._hot = False
        self._pressed = False
        self._render()

    def _on_press(self, _=None):
        if self._state == tk.DISABLED:
            return
        self._pressed = True
        self._render()

    def _on_release(self, event=None):
        if self._state == tk.DISABLED:
            return
        was = self._pressed
        self._pressed = False
        self._hot = True
        self._render()
        if was and self._command is not None:
            try:
                if event is not None and not (0 <= event.x <= self.winfo_width()
                                              and 0 <= event.y <= self.winfo_height()):
                    return
            except Exception:
                pass
            self._command()

    # ---------------- 兼容 tk.Button 的接口 ----------------
    def config(self, **kw):
        if "text" in kw:
            self._text = str(kw.pop("text"))
            self._size_to_text()
        for key in ("bg", "background"):
            if key in kw:
                self._bg = kw.pop(key)
        if "fg" in kw or "foreground" in kw:
            self._fg = kw.pop("fg", kw.pop("foreground", self._fg))
        if "hover_color" in kw:
            self._hover = kw.pop("hover_color")
        if "state" in kw:
            self._state = kw.pop("state")
        if "command" in kw:
            self._command = kw.pop("command")
        if "font" in kw:
            self._font_spec = kw.pop("font")
            self._font = tkfont.Font(font=self._font_spec)
            self._size_to_text()
        if "width" in kw:
            v = kw.pop("width")
            self._w_chars = v if isinstance(v, (int, float)) else None
            self._size_to_text()
        if "height" in kw:
            v = kw.pop("height")
            self._h_chars = v if isinstance(v, (int, float)) else None
            self._size_to_text()
        # relief / bd / activebackground / padx / pady 这些 Canvas 用不上，直接丢掉
        for key in ("relief", "bd", "borderwidth", "activebackground",
                    "activeforeground", "highlightthickness", "takefocus",
                    "overrelief", "padx", "pady", "anchor", "justify",
                    "wraplength", "underline", "default", "troughcolor"):
            kw.pop(key, None)
        if kw:
            try:
                super().config(**kw)
            except Exception:
                pass
        self._render()
        return self

    configure = config

    def cget(self, key):
        if key in ("text",):
            return self._text
        if key in ("bg", "background"):
            return self._bg
        if key in ("fg", "foreground"):
            return self._fg
        if key == "state":
            return self._state
        if key == "command":
            return self._command
        if key == "font":
            return self._font_spec
        return super().cget(key)

    def invoke(self):
        if self._state != tk.DISABLED and self._command:
            return self._command()
        return None


class RoundCard(tk.Frame):
    """圆角卡片：外面一层 Canvas 画圆角底，里面放真正的 Frame

    用法基本等同于 Frame：card.body 才是放控件的父容器。
    """

    def __init__(self, master, bg="#16213e", radius=12, padx=0, pady=0,
                 border="#2b3a55", parent_bg=None, **kwargs):
        outer_bg = parent_bg or self._pick(master)
        super().__init__(master, bg=outer_bg, highlightthickness=0, bd=0, **kwargs)
        self._bg = bg
        self._radius = radius
        self._border = border
        self._canvas = tk.Canvas(self, bg=outer_bg, highlightthickness=0, bd=0)
        self._canvas.pack(fill=tk.BOTH, expand=True)
        self.body = tk.Frame(self._canvas, bg=bg)
        self._win = self._canvas.create_window(0, 0, anchor="nw", window=self.body)
        self._canvas.bind("<Configure>", self._redraw)
        self.body.bind("<Configure>", lambda e: self._fit())

    @staticmethod
    def _pick(master):
        try:
            return master.cget("bg")
        except Exception:
            return "#1a1a2e"

    def _fit(self):
        try:
            self._canvas.itemconfigure(self._win,
                                       width=max(1, self._canvas.winfo_width() - 2),
                                       height=max(1, self.body.winfo_reqheight()))
            self._canvas.configure(height=self.body.winfo_reqheight() + 2)
        except Exception:
            pass

    def _redraw(self, _=None):
        try:
            self._canvas.delete("card")
            w = self._canvas.winfo_width()
            h = self._canvas.winfo_height()
            if w < 2 or h < 2:
                return
            draw_round_rect(self._canvas, 1, 1, w - 1, h - 1,
                            self._radius, fill=self._bg, outline="", tags="card")
            self._canvas.tag_lower("card")
        except Exception:
            pass
        self._fit()

# ======================================================================
# 二、配色与按钮
# ======================================================================
_ROUND_ON = False


def set_round(on):
    """运行时切换圆角按钮：只影响之后新建的控件"""
    global _ROUND_ON
    _ROUND_ON = bool(on)


def round_on():
    return _ROUND_ON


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

    # ---- 统一间距：外面 16、卡片内 12、卡片之间 10 ----
    PAD_OUT = 16
    PAD_IN = 12
    GAP = 10
    BORDER = "#2b3a55"

    # ---- 统一按钮：一样的胖瘦 ----
    BTN_PADX = 14
    BTN_PADY = 4

    # ---- 主题表：一套配色一个 dict，键名跟上面这些属性完全对应 ----
    THEMES = {
        "dark": {
            "label": "🌙 暗夜蓝",
            "BG_MAIN": "#1a1a2e", "BG_PANEL": "#16213e",
            "BG_CARD": "#0f3460", "BG_HOVER": "#1e4d8c",
            "ACCENT": "#00d4ff", "ACCENT2": "#e94560", "GOLD": "#ffd700",
            "BTN_PRIMARY": "#00d4ff", "BTN_DANGER": "#e94560",
            "BTN_SUCCESS": "#2ecc71", "BTN_WARNING": "#f39c12",
            "BTN_PURPLE": "#9b59b6", "BTN_DEFAULT": "#533483",
            "TEXT": "#ffffff", "TEXT_DIM": "#a0a8b8",
            "TASKBAR": "#0d0d1a", "TASKBAR_HOVER": "#2a2a4a",
            "START_BG": "#0d0d1a", "START_HOVER": "#1e4d8c",
            "BORDER": "#2b3a55",
        },
        "light": {
            "label": "☀️ 浅色",
            "BG_MAIN": "#eef1f7", "BG_PANEL": "#ffffff",
            "BG_CARD": "#ffffff", "BG_HOVER": "#dbe6fa",
            "ACCENT": "#2563eb", "ACCENT2": "#dc2626", "GOLD": "#b45309",
            "BTN_PRIMARY": "#2563eb", "BTN_DANGER": "#dc2626",
            "BTN_SUCCESS": "#15803d", "BTN_WARNING": "#c2410c",
            "BTN_PURPLE": "#7c3aed", "BTN_DEFAULT": "#64748b",
            "TEXT": "#1f2937", "TEXT_DIM": "#5b6472",
            "TASKBAR": "#dde3ee", "TASKBAR_HOVER": "#c7d2e4",
            "START_BG": "#dde3ee", "START_HOVER": "#c7d2e4",
            "BORDER": "#cfd8e6",
        },
        "contrast": {
            "label": "🔳 高对比",
            "BG_MAIN": "#000000", "BG_PANEL": "#0d0d0d",
            "BG_CARD": "#1a1a1a", "BG_HOVER": "#2b2b2b",
            "ACCENT": "#00ffff", "ACCENT2": "#ff2d2d", "GOLD": "#ffd400",
            "BTN_PRIMARY": "#00a8a8", "BTN_DANGER": "#d40000",
            "BTN_SUCCESS": "#00b300", "BTN_WARNING": "#cc7a00",
            "BTN_PURPLE": "#a000d4", "BTN_DEFAULT": "#4a4a4a",
            "TEXT": "#ffffff", "TEXT_DIM": "#d0d0d0",
            "TASKBAR": "#000000", "TASKBAR_HOVER": "#3a3a3a",
            "START_BG": "#000000", "START_HOVER": "#3a3a3a",
            "BORDER": "#ffffff",
        },
        "neon": {
            "label": "🌈 赛博霓虹",
            "BG_MAIN": "#0a0714", "BG_PANEL": "#140f26",
            "BG_CARD": "#1d1235", "BG_HOVER": "#2a1a4d",
            "ACCENT": "#ff2ee6", "ACCENT2": "#00fff0", "GOLD": "#faff00",
            "BTN_PRIMARY": "#ff2ee6", "BTN_DANGER": "#ff3060",
            "BTN_SUCCESS": "#00ff9d", "BTN_WARNING": "#ffb300",
            "BTN_PURPLE": "#8b5cf6", "BTN_DEFAULT": "#3b2f63",
            "TEXT": "#f4f0ff", "TEXT_DIM": "#a99fd0",
            "TASKBAR": "#07040f", "TASKBAR_HOVER": "#2a1a4d",
            "START_BG": "#07040f", "START_HOVER": "#2a1a4d",
            "BORDER": "#4b2f86",
        },
    }
    CURRENT = "dark"

    @classmethod
    def apply(cls, name):
        """切主题：把主题表里的值搬到类属性上，之后的控件就用新配色"""
        palette = cls.THEMES.get(name) or cls.THEMES["dark"]
        cls.CURRENT = name if name in cls.THEMES else "dark"
        for key, value in palette.items():
            if key == "label":
                continue
            setattr(cls, key, value)
        return cls.CURRENT

    @classmethod
    def label(cls, name=None):
        return cls.THEMES.get(name or cls.CURRENT, {}).get("label", name or "")

    @classmethod
    def names(cls):
        return list(cls.THEMES.keys())


class _FlatButton(tk.Button):
    """原生按钮：扁平、悬停变色，接口跟以前一样"""

    def __init__(self, master, text, command=None, color=Theme.BTN_DEFAULT,
                 hover_color=None, width=None, height=None, **kwargs):
        kwargs.setdefault("font", ("微软雅黑", 10))
        kwargs.setdefault("fg", Theme.TEXT)
        kwargs.setdefault("relief", tk.FLAT)
        kwargs.setdefault("bd", 0)
        kwargs.setdefault("cursor", "hand2")
        kwargs.setdefault("activeforeground", Theme.TEXT)
        kwargs.setdefault("activebackground", hover_color or shade(color, 34))
        # 所有按钮同一副胖瘦，边缘一圈细线让形状更利落
        kwargs.setdefault("padx", Theme.BTN_PADX)
        kwargs.setdefault("pady", Theme.BTN_PADY)
        kwargs.setdefault("highlightthickness", 1)
        kwargs.setdefault("highlightbackground", shade(color, -40))
        kwargs.setdefault("highlightcolor", shade(color, -40))
        if width is not None:
            kwargs["width"] = width
        if height is not None:
            kwargs["height"] = height
        super().__init__(master, text=text, command=command,
                         bg=color, **kwargs)
        self._color = color
        self._hover = hover_color or shade(color, 34)
        self.bind("<Enter>", lambda e: self._safe_bg(self._hover))
        self.bind("<Leave>", lambda e: self._safe_bg(self._color))

    def _safe_bg(self, c):
        try:
            if str(self.cget("state")) != "disabled":
                self.configure(bg=c)
        except Exception:
            pass

    @staticmethod
    def _lighten(color):
        return shade(color, 34)


class _RoundButton(RoundButton):
    """Canvas 自绘的圆角按钮（实验性）"""

    def __init__(self, master, text, command=None, color=Theme.BTN_DEFAULT,
                 hover_color=None, width=None, height=None, **kwargs):
        kwargs.setdefault("font", ("微软雅黑", 10))
        radius = kwargs.pop("radius", 10)
        shadow = kwargs.pop("shadow", True)
        super().__init__(master, text=text, command=command, color=color,
                         hover_color=hover_color or shade(color, 34),
                         width=width, height=height, radius=radius,
                         shadow=shadow, **kwargs)

    @staticmethod
    def _lighten(color):
        return shade(color, 34)


def HoverButton(master, text, command=None, color=Theme.BTN_DEFAULT,
                hover_color=None, width=None, height=None, **kwargs):
    """按开关返回 原生按钮 或 圆角按钮，调用方式不变"""
    cls = _RoundButton if _ROUND_ON else _FlatButton
    return cls(master, text, command=command, color=color,
               hover_color=hover_color, width=width, height=height, **kwargs)


# ====================== 主系统 ======================

# ======================================================================
# 三、界面动画
# ======================================================================
STEP_MS = 16        # 每帧间隔，16ms ≈ 60fps
STEPS = 8


def _alive(w):
    try:
        return w is not None and w.winfo_exists()
    except Exception:
        return False


def fade_in(win, from_alpha=0.0, to_alpha=1.0, steps=STEPS):
    if not _alive(win):
        return
    try:
        win.attributes("-alpha", from_alpha)
    except Exception:
        return

    def step(i=1):
        if not _alive(win):
            return
        a = from_alpha + (to_alpha - from_alpha) * i / steps
        try:
            win.attributes("-alpha", a)
        except Exception:
            return
        if i < steps:
            win.after(STEP_MS, lambda: step(i + 1))

    win.after(STEP_MS, step)


def fade_out(win, on_done=None, steps=STEPS):
    if not _alive(win):
        if on_done:
            on_done()
        return
    try:
        start = float(win.attributes("-alpha"))
    except Exception:
        start = 1.0

    def step(i=1):
        if not _alive(win):
            if on_done:
                on_done()
            return
        a = start * (1 - i / steps)
        try:
            win.attributes("-alpha", max(0.0, a))
        except Exception:
            pass
        if i < steps:
            win.after(STEP_MS, lambda: step(i + 1))
        else:
            if on_done:
                try:
                    on_done()
                except Exception:
                    pass

    win.after(STEP_MS, step)


def pop_in(win, dy=10, steps=STEPS):
    """窗口从下方一点点浮上来，同时淡入"""
    if not _alive(win):
        return
    try:
        win.update_idletasks()
        x, y = win.winfo_x(), win.winfo_y()
        w, h = win.winfo_width(), win.winfo_height()
    except Exception:
        return
    fade_in(win, 0.0, 1.0, steps)

    def step(i=1):
        if not _alive(win):
            return
        offset = int(dy * (1 - i / steps))
        try:
            win.geometry(f"{w}x{h}+{x}+{y + offset}")
        except Exception:
            return
        if i < steps:
            win.after(STEP_MS, lambda: step(i + 1))

    win.after(STEP_MS, step)


def menu_in(win, dy=12, steps=STEPS):
    """开始菜单这种不能改 alpha 过久的窗口：只做上浮"""
    if not _alive(win):
        return
    try:
        win.update_idletasks()
        x, y = win.winfo_x(), win.winfo_y()
        w, h = win.winfo_width(), win.winfo_height()
    except Exception:
        return

    def step(i=1):
        if not _alive(win):
            return
        off = int(dy * (1 - i / steps))
        try:
            win.geometry(f"{w}x{h}+{x}+{y + off}")
        except Exception:
            return
        if i < steps:
            win.after(STEP_MS, lambda: step(i + 1))

    win.after(1, step)


def toast_in(win, dy=14, steps=6):
    """通知卡片：淡入 + 由下往上滑一小段"""
    if not _alive(win):
        return
    try:
        x, y = win.winfo_x(), win.winfo_y()
        w, h = win.winfo_width(), win.winfo_height()
    except Exception:
        return
    try:
        win.attributes("-alpha", 0.0)
    except Exception:
        pass

    def step(i=1):
        if not _alive(win):
            return
        f = i / steps
        off = int(dy * (1 - f))
        try:
            win.attributes("-alpha", 0.94 * f)
            win.geometry(f"{w}x{h}+{x}+{y + off}")
        except Exception:
            return
        if i < steps:
            win.after(STEP_MS, lambda: step(i + 1))

    win.after(STEP_MS, step)
