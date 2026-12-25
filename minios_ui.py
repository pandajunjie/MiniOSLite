# -*- coding: utf-8 -*-
"""MiniOS 公共 UI 层：配色表、按钮、圆角控件、界面动画（全都在这一个文件里）

原来拆成 minios_ui / minios_round / minios_anim 三个文件，为了让更新时少下几个文件，
合并成这一个；里面的东西一样，调用方式也没变。

    HoverButton 是"工厂"：按开关返回两种按钮之一
        round_ui 开（默认，正式功能）→ Canvas 自绘圆角按钮
        round_ui 关                 → 系统原生 tk.Button（兼容回退）
    开关在设置中心里改，改完对新开的窗口生效。

    动画：fade_in / fade_out / pop_in / menu_in / toast_in
"""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# ---------- 界面字体（全系统共用一套） ----------
# 所有控件都按 UI_FONT 建字体：设置中心换了字体，新窗口立刻是新字体，
# Canvas 类的界面每帧重画，所以也是即时生效。
UI_FONT = "微软雅黑"
UI_MONO = "Consolas"          # 数字/代码用的等宽字体
# 下拉里排在最前面的推荐字体：Windows 自带，或装了就能用
UI_FONT_CHOICES = ["微软雅黑", "等线", "黑体", "宋体", "楷体", "幼圆",
                   "Noto Sans SC", "Segoe UI Variable Text", "Segoe UI",
                   "Arial", "Tahoma"]


# ======================================================================
# 一、圆角控件（Canvas 自绘，零依赖）
# ======================================================================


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


def button_text_color(color):
    """按钮文字颜色：亮底（青/绿/橙等）用深色字，暗底用白字，保证看得清。"""
    try:
        c = str(color).lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        return "#0b1020" if lum > 132 else "#ffffff"
    except Exception:
        return "#ffffff"


class RoundButton(tk.Canvas):
    """圆角按钮：Canvas 画底 + 居中文字，接口尽量对齐 tk.Button

    支持：config(text=/bg=/fg=/state=/command=/font=/width=)、cget、invoke、
          pack/grid/place、悬停变色、点击下沉 1px、阴影
    不支持的（relief/bd/activebackground 之类）会被安静忽略。
    """

    def __init__(self, master, text="", command=None,
                 color="#533483", hover_color=None, width=None, height=None,
                 font=None, radius=10, shadow=True, **kwargs):
        font = font or (UI_FONT, 10)
        self._parent_bg = self._pick_bg(master, kwargs)
        super().__init__(master, bg=self._parent_bg, highlightthickness=0, bd=0,
                         cursor=kwargs.get("cursor", "hand2"))
        self._text = str(text)
        self._bg = color
        self._auto_fg = ("fg" not in kwargs and "foreground" not in kwargs)
        self._fg = (button_text_color(color) if self._auto_fg
                    else kwargs.get("fg", "#ffffff"))
        self._hover = hover_color or shade(color, 34)
        self._radius = radius
        self._shadow = shadow
        self._font_spec = font
        self._font = tkfont.Font(font=font)
        self._command = command
        self._state = kwargs.get("state", tk.NORMAL)
        self._padx = int(kwargs.get("padx", 12) or 12)
        self._pady = int(kwargs.get("pady", 10) or 10)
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
            tid = self.create_text(w // 2, (h - 3) // 2 + off, text=self._text,
                                   fill=fg, font=self._font_spec)
            # 字体回退的坑：文字里有 emoji 时 font.measure() 量不准（量不到回退字形），
            # 算出来的按钮宽度会比真正画出来的窄，字就被左右切掉一截。
            # 这里拿画布上文字的真实 bbox 兜一次，真放不下就把按钮自己撑宽。
            bb = self.bbox(tid)
            if bb and (bb[2] - bb[0]) > (w - 2 * self._padx - 4):
                need = (bb[2] - bb[0]) + self._padx * 2 + 4
                if w < need < 900 and not getattr(self, "_growing", False):
                    self._growing = True
                    try:
                        tk.Canvas.configure(self, width=need)
                    finally:
                        self._growing = False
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
                if self._auto_fg:
                    self._fg = button_text_color(self._bg)
        if "fg" in kw or "foreground" in kw:
            self._fg = kw.pop("fg", kw.pop("foreground", self._fg))
            self._auto_fg = False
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


# ======================================================================
# 二、配色与按钮
# ======================================================================
_ROUND_ON = True
# 悬停是否放大按钮。字体 +1pt、内边距 +2px 放在一整排按钮里会把邻居挤动，
# 观感不如只变色，默认关；以后想试回弹效果把它改 True 即可。
HOVER_ZOOM = False


def set_round(on):
    """运行时切换圆角按钮：只影响之后新建的控件（默认开启，关掉回退系统原生按钮）"""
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
        # 兼容圆角按钮的扩展参数，走原生按钮时直接忽略
        kwargs.pop("shadow", None)
        kwargs.pop("radius", None)
        kwargs.pop("parent_bg", None)
        kwargs.setdefault("font", (UI_FONT, 10))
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
        self._text = text
        # width 是按「平均字符宽」算的：中文、emoji 都比它宽，写死 width=20 时
        # 字一放大就被左右切掉。这里按真实文字宽度反推要几个字符宽，只放大不缩小。
        try:
            f = tkfont.Font(font=self.cget("font"))
            unit = max(1, f.measure("0"))
            cjk = f.measure("国")
            need = 0
            for _ch in str(text):
                _w = f.measure(_ch)
                if ord(_ch) > 0x2000 and _w < cjk:
                    _w = cjk          # emoji / 符号走字体回退，量不到就按一个汉字宽算
                need += _w
            need += 2 * int(self.cget("padx"))
            if self.winfo_reqwidth() < need:
                self.configure(width=int(need / unit) + 1)
        except Exception:
            pass
        # 悬停"呼吸"：字体大 1pt + 内边距多 2px，用 ease_out_back 弹一下
        self._hover_serial = 0
        self._hover_job = None
        self._base_padx = int(self.cget("padx"))
        self._base_pady = int(self.cget("pady"))
        self._font_obj = None
        self._font_size = None
        try:
            self._font_obj = tkfont.Font(font=self.cget("font"))
            self.configure(font=self._font_obj)
            self._font_size = int(self._font_obj.cget("size"))
        except Exception:
            self._font_obj = None
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def config(self, **kw):
        # 让原生按钮的 _text / _color 跟圆角按钮一样随 config 更新
        if "text" in kw:
            self._text = str(kw["text"])
        for key in ("bg", "background"):
            if key in kw:
                self._color = kw[key]
                self._hover = shade(self._color, 34)
        kw.pop("hover_color", None)
        kw.pop("shadow", None)
        kw.pop("radius", None)
        kw.pop("parent_bg", None)
        return super().config(**kw)

    configure = config

    def _stop_hover(self):
        try:
            if self._hover_job:
                self.after_cancel(self._hover_job)
        except Exception:
            pass
        self._hover_job = None

    def _on_enter(self, _=None):
        self._safe_bg(self._hover)
        self._hover_to(True)

    def _on_leave(self, _=None):
        self._safe_bg(self._color)
        self._hover_to(False)

    def _hover_to(self, on):
        """鼠标进/出：悬停只换底色；放大回弹默认关闭（HOVER_ZOOM）"""
        if not HOVER_ZOOM:
            try:
                if self._font_obj is not None and self._font_size is not None:
                    self._font_obj.configure(size=self._font_size)
                self.configure(padx=self._base_padx)
            except Exception:
                pass
            return
        if self._font_obj is None or self._font_size is None:
            return
        try:
            if str(self.cget("state")) == "disabled":
                return
        except Exception:
            return
        self._hover_serial += 1
        serial = self._hover_serial
        self._stop_hover()
        base, base_px = self._font_size, self._base_padx
        try:
            f0 = int(self._font_obj.cget("size"))
            p0 = int(self.cget("padx"))
        except Exception:
            return
        target = base + 1 if on else base
        target_px = base_px + 2 if on else base_px
        import time as _t
        t0 = _t.perf_counter()
        ms, interval = 150, 16

        def frame():
            if serial != self._hover_serial or not _alive(self):
                return
            f = (_t.perf_counter() - t0) * 1000.0 / ms
            done = f >= 1.0
            e = (Easing.ease_out_back(min(1.0, f)) if on
                 else Easing.ease_out_cubic(min(1.0, f)))
            try:
                self._font_obj.configure(size=int(round(f0 + (target - f0) * e)))
                self.configure(padx=int(round(p0 + (target_px - p0) * e)))
            except Exception:
                return
            if not done:
                try:
                    self._hover_job = self.after(interval, frame)
                except Exception:
                    pass
            else:
                self._hover_job = None
                try:
                    self._font_obj.configure(size=target)
                    self.configure(padx=target_px)
                except Exception:
                    pass

        frame()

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
    """Canvas 自绘的圆角按钮（正式默认样式）"""

    def __init__(self, master, text, command=None, color=Theme.BTN_DEFAULT,
                 hover_color=None, width=None, height=None, **kwargs):
        kwargs.setdefault("font", (UI_FONT, 10))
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


class Easing:
    """纯数学缓动曲线：只算 0~1 的进度，不睡线程，节奏一律交给 after。"""

    @staticmethod
    def clamp(t):
        return 0.0 if t < 0.0 else (1.0 if t > 1.0 else float(t))

    @staticmethod
    def ease_out_cubic(t):
        """先快后慢：绝大多数 UI 动效都用这条，收尾不生硬"""
        t = Easing.clamp(t)
        return 1.0 - (1.0 - t) ** 3

    @staticmethod
    def ease_out_back(t, s=1.70158):
        """带回弹的弹簧：先冲过目标一点点再落回来（适合放大/弹出）"""
        t = Easing.clamp(t)
        c3 = s + 1.0
        return 1.0 + c3 * (t - 1.0) ** 3 + s * (t - 1.0) ** 2

    @staticmethod
    def ease_in_out_cubic(t):
        t = Easing.clamp(t)
        return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_cubic(t):
    """兼容老代码：模块级同名函数"""
    return Easing.ease_out_cubic(t)


def _rgb(color):
    c = str(color).lstrip("#")
    if len(c) != 6:
        return None
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return None


def mix(c1, c2, t):
    """两个颜色按 t（0~1）插值，用来做"渐亮""渐暗"这种过渡"""
    a, b = _rgb(c1), _rgb(c2)
    if a is None or b is None:
        return c2 if t >= 0.5 else c1
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(
        int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def tween(widget, ms, on_frame, on_done=None, fps=60, easing=None):
    """通用补间：在 ms 毫秒内反复调 on_frame(进度0~1)。

    同一个控件上后来居上：再调一次 tween 会把上一个打断，不会两个动画打架。
    on_frame 里画东西就好，进度已经过 easing（默认 ease_out_cubic）处理过了。
    easing 传 Easing.ease_out_back 时可以超过 1.0（回弹过冲），调用方自己处理。
    """
    if not _alive(widget):
        if on_done:
            try:
                on_done()
            except Exception:
                pass
        return None
    serial = getattr(widget, "_tween_serial", 0) + 1
    widget._tween_serial = serial
    interval = max(8, int(1000 / max(1, fps)))
    start = [None]

    def step():
        if not _alive(widget) or getattr(widget, "_tween_serial", 0) != serial:
            return
        import time as _t
        if start[0] is None:
            start[0] = _t.perf_counter()
        f = (_t.perf_counter() - start[0]) * 1000.0 / max(1, ms)
        done = f >= 1.0
        try:
            on_frame((easing or Easing.ease_out_cubic)(min(1.0, f)))
        except Exception:
            pass
        if not done:
            try:
                widget.after(interval, step)
            except Exception:
                pass
        elif on_done:
            try:
                on_done()
            except Exception:
                pass

    try:
        widget.after(0, step)
    except Exception:
        return None
    return serial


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
    """窗口从下方一点点浮上来。

    别再顺便做 alpha 淡入了：整窗改透明度会让系统每帧重画一遍窗口，
    实测设置中心这种重窗口光淡入就要 1.2 秒（位移只要 50 毫秒），
    开窗像卡死一样。要淡入只在小控件上用。
    """
    if not _alive(win):
        return
    try:
        win.update_idletasks()
        x, y = win.winfo_x(), win.winfo_y()
        w, h = win.winfo_width(), win.winfo_height()
        win.attributes("-alpha", 1.0)
    except Exception:
        return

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


def cancel_open(win, restore=True):
    """取消窗口弹出动画：关窗/切工作区时先调，避免 after 回调打到已销毁的窗口"""
    if win is None:
        return
    try:
        job = getattr(win, "_open_job", None)
        if job:
            win.after_cancel(job)
    except Exception:
        pass
    try:
        win._open_job = None
        win._open_serial = getattr(win, "_open_serial", 0) + 1
    except Exception:
        pass
    if restore:
        try:
            if win.winfo_exists():
                win.attributes("-alpha", 1.0)
        except Exception:
            pass


def open_anim(win, dy=30, ms=200, fps=60, on_done=None):
    """窗口弹出：透明度 0→1 + 从下方 dy 像素浮到原位。

    节奏全由 after 驱动，按真实耗时算进度（机器慢就自动少画几帧，不会拖成慢动作）。
    每一步都可被 cancel_open 打断：窗口提前关掉不会留下野回调。
    """
    if not _alive(win):
        return
    cancel_open(win, restore=False)
    try:
        win.attributes("-alpha", 0.0)      # 先藏起来，避免"闪一下再跳下去"
    except Exception:
        return
    serial = getattr(win, "_open_serial", 0)
    interval = max(8, int(1000 / max(1, fps)))
    import time as _t
    state = {"t0": None, "geom": None, "tries": 0}

    def start():
        if not _alive(win) or getattr(win, "_open_serial", 0) != serial:
            return
        try:
            mapped = bool(win.winfo_ismapped())
            if ((not mapped or win.winfo_width() <= 1 or win.winfo_height() <= 1)
                    and state["tries"] < 80):
                state["tries"] += 1      # 调用方还没把 geometry 设好 / 还没真正上屏
                win._open_job = win.after(8, start)
                return
            if not mapped:
                # 一直藏着不显示的窗口（比如只是注册备用）：别演了，直接还原
                win.attributes("-alpha", 1.0)
                win._open_job = None
                return
            win.update_idletasks()
            x, y = win.winfo_x(), win.winfo_y()
            w, h = win.winfo_width(), win.winfo_height()
        except Exception:
            return
        state["geom"] = (x, y, w, h)
        # 刚上屏那一下，Tk 要把整窗画出来（重窗口要几百毫秒）。等它画完再起表，
        # 否则计时器会把这段卡顿算进动画里，一帧就从 0 跳到 1。
        win._open_job = win.after(70, begin)

    def begin():
        if not _alive(win) or getattr(win, "_open_serial", 0) != serial:
            return
        state["t0"] = _t.perf_counter()
        frame()

    def frame():
        if not _alive(win) or getattr(win, "_open_serial", 0) != serial:
            return
        f = (_t.perf_counter() - state["t0"]) * 1000.0 / max(1, ms)
        done = f >= 1.0
        p = Easing.ease_out_cubic(min(1.0, f))
        x, y, w, h = state["geom"]
        try:
            win.attributes("-alpha", round(p, 3))
            win.geometry("%dx%d+%d+%d" % (w, h, x, int(y + dy * (1.0 - p))))
        except Exception:
            return
        if not done:
            try:
                win._open_job = win.after(interval, frame)
            except Exception:
                return
        else:
            try:
                win.attributes("-alpha", 1.0)
                win.geometry("%dx%d+%d+%d" % (w, h, x, y))
            except Exception:
                pass
            win._open_job = None
            if on_done:
                try:
                    on_done()
                except Exception:
                    pass

    try:
        win._open_job = win.after(0, start)
        win.bind("<Destroy>",
                 lambda e, w=win: cancel_open(w, restore=False) if e.widget is w else None,
                 add="+")
    except Exception:
        pass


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
        # 必须先让 Tk 算一遍布局，否则 winfo_width() 还是 1，
        # 动画会把这个窗口缩成 1x1（真踩过）
        win.update_idletasks()
        x, y = win.winfo_x(), win.winfo_y()
        w, h = win.winfo_width(), win.winfo_height()
        if w <= 1 or h <= 1:
            return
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


# ======================================================================
# 六、窗口尺寸适配
# ======================================================================
def fit_window(win, w, h, min_w=480, min_h=360):
    """按屏幕实际大小摆放窗口：居中偏上 + 高度收窄。

    1080p 开 125% 缩放时，逻辑分辨率只有 1536x864，减去任务栏后
    可用高度约 816 —— 窗口写死 820 的话底部按钮整排被切到屏幕外
    （设置中心就踩过这个坑）。统一走这里算，以后不再手写 geometry。
    """
    try:
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w = int(min(w, max(min_w, sw - 40)))
        # 高度留出标题栏 + 任务栏的余量，别让底部按钮跑到屏幕外
        h = int(min(h, max(min_h, sh - 144)))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 3)
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.minsize(min(min_w, w), min(min_h, h))
    except Exception:
        pass
    return win


# ======================================================================
# 七、全局视觉层（v2.6 美化）：强调条 / 统一 ttk 样式 / 圆角卡片
# ======================================================================

def accent_bar(win, color=None, height=3):
    """每个窗口顶上一条细强调线，用 stipple 叠两层做出渐变感。

    统一加在所有 register_window 出来的窗口上，视图一致，也不用逐个改布局。
    返回 holder，调用方可以 holder.sweep() 让这条线扫一遍光。
    """
    color = color or Theme.ACCENT
    holder = tk.Frame(win, bg=win.cget("bg"), height=height,
                      highlightthickness=0, bd=0)
    # 用 place 而不是 pack：有些窗口内容是用 grid 铺的，混用两种布局管理器会直接报错
    holder.place(x=0, y=0, relwidth=1, height=height)
    cv = tk.Canvas(holder, bg=win.cget("bg"), height=height,
                   highlightthickness=0, bd=0)
    cv.pack(fill=tk.BOTH, expand=True)

    def draw(_=None):
        cv.delete("all")
        w = cv.winfo_width()
        if w <= 1:
            return
        cv.create_line(0, height / 2, w, height / 2, fill=color, width=height)
        # 右半截淡一点，假装是渐变
        cv.create_line(w // 2, height / 2, w, height / 2, fill=color,
                       width=height, stipple="gray50")
        holder._bar_w = w
    cv.bind("<Configure>", draw)

    def sweep(ms=520):
        """一道亮光从左扫到右，窗口刚出来时用，很轻，不影响布局"""
        try:
            w = holder._bar_w or cv.winfo_width()
        except Exception:
            return

        def frame(f):
            try:
                cv.delete("spark")
                if f <= 0 or f >= 1:
                    return
                span = max(40, w * 0.22)
                x = -span + (w + span * 2) * f
                cv.create_line(x, height / 2, x + span, height / 2,
                               fill="#ffffff", width=height, tags="spark")
            except Exception:
                pass

        tween(holder, ms, frame)

    holder.sweep = sweep
    return holder


def apply_global_styles(root):
    """把 ttk 的默认样式一次性调成暗色：滚动条、输入框、下拉框、勾选框都别再白底。"""
    try:
        style = ttk.Style(root)
        style.theme_use("default")            # vista 主题下改不动颜色
    except Exception:
        return

    def safe(fn):
        try:
            fn()
        except Exception:
            pass

    # Treeview（进程管理器等处）
    safe(lambda: style.configure("Treeview",
                                 background=Theme.BG_PANEL, fieldbackground=Theme.BG_PANEL,
                                 foreground=Theme.TEXT, font=(UI_FONT, 10),
                                 rowheight=28, borderwidth=0))
    safe(lambda: style.configure("Treeview.Heading",
                                 background=Theme.BG_CARD, foreground=Theme.ACCENT,
                                 font=(UI_FONT, 10, "bold"), borderwidth=0, relief="flat"))
    safe(lambda: style.map("Treeview",
                           background=[("selected", Theme.BG_HOVER)],
                           foreground=[("selected", Theme.TEXT)]))
    # 自定义名（老代码一直在用）
    safe(lambda: style.configure("Custom.Treeview",
                                 background=Theme.BG_PANEL, fieldbackground=Theme.BG_PANEL,
                                 foreground=Theme.TEXT, font=(UI_FONT, 10), rowheight=28))
    safe(lambda: style.configure("Custom.Treeview.Heading",
                                 background=Theme.BG_CARD, foreground=Theme.TEXT,
                                 font=(UI_FONT, 10, "bold")))
    safe(lambda: style.map("Custom.Treeview",
                           background=[("selected", Theme.BG_HOVER)],
                           foreground=[("selected", Theme.TEXT)]))

    # 细滚动条：去掉两端箭头，只留一条会滑的深色条
    safe(lambda: style.layout("TScrollbar", [
        ("Vertical.Scrollbar.trough", {"children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})], "sticky": "ns"})]))
    safe(lambda: style.configure("TScrollbar", background=Theme.BG_CARD,
                                 troughcolor=Theme.BG_MAIN, bordercolor=Theme.BG_MAIN,
                                 arrowcolor=Theme.TEXT_DIM, gripcount=0, width=8))
    safe(lambda: style.map("TScrollbar", background=[("active", Theme.BG_HOVER)]))

    # 输入类控件
    safe(lambda: style.configure("TEntry", fieldbackground=Theme.BG_PANEL,
                                 foreground=Theme.TEXT, insertcolor=Theme.ACCENT,
                                 bordercolor=Theme.BORDER, lightcolor=Theme.BORDER,
                                 darkcolor=Theme.BORDER, padding=4))
    safe(lambda: style.configure("TCombobox", fieldbackground=Theme.BG_PANEL,
                                 background=Theme.BG_CARD, foreground=Theme.TEXT,
                                 arrowcolor=Theme.ACCENT, bordercolor=Theme.BORDER))
    safe(lambda: style.map("TCombobox",
                           fieldbackground=[("readonly", Theme.BG_PANEL)],
                           foreground=[("readonly", Theme.TEXT)]))
    safe(lambda: style.configure("TCheckbutton", background=Theme.BG_MAIN,
                                 foreground=Theme.TEXT, focuscolor=Theme.ACCENT))
    safe(lambda: style.configure("TRadiobutton", background=Theme.BG_MAIN,
                                 foreground=Theme.TEXT, focuscolor=Theme.ACCENT))
    safe(lambda: style.configure("TScale", background=Theme.BG_MAIN,
                                 troughcolor=Theme.BG_CARD, bordercolor=Theme.BG_MAIN))
    safe(lambda: style.configure("TNotebook", background=Theme.BG_MAIN,
                                 bordercolor=Theme.BORDER))
    safe(lambda: style.configure("TNotebook.Tab", background=Theme.BG_PANEL,
                                 foreground=Theme.TEXT_DIM, padding=(12, 5)))
    safe(lambda: style.map("TNotebook.Tab",
                           background=[("selected", Theme.BG_CARD)],
                           foreground=[("selected", Theme.ACCENT)]))


def card(parent, bg=None, radius=14, pad=12, border=None):
    """圆角卡片容器：Canvas 画底，内容放在里面，返回 (holder, inner)。

    tkinter 没有真正的圆角 Frame，只好 Canvas 打底 + create_window 塞内容。
    """
    bg = bg or Theme.BG_CARD
    holder = tk.Frame(parent, bg=parent.cget("bg"))
    cv = tk.Canvas(holder, bg=parent.cget("bg"), highlightthickness=0)
    cv.pack(fill=tk.BOTH, expand=True)
    inner = tk.Frame(cv, bg=bg)
    win_id = cv.create_window(pad, pad, window=inner, anchor="nw")

    def redraw(_=None):
        cv.delete("bgshape")
        w, h = cv.winfo_width(), cv.winfo_height()
        if w <= 1:
            return
        draw_round_rect(cv, 0, 0, w, h, radius, fill=bg,
                        outline=border or shade(bg, 14), tags="bgshape")
        cv.tag_lower("bgshape")
        cv.itemconfigure(win_id, width=max(1, w - pad * 2), height=max(1, h - pad * 2))
    cv.bind("<Configure>", redraw)
    return holder, inner


