"""
MiniOS Lite v4.4.1 - 完整核心主系统
功能：动态 App Store 支持、模块化管理、精美 UI、所有基础工具
"""

import os
import re
import sys
import json
import math
import base64
import io
import random
import datetime
import importlib.util
import ctypes
import shutil
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, colorchooser, filedialog
from tkinter import font as tkfont

# ====================== 配色 ======================
# 配色表和悬停按钮已抽到 minios_ui.py，两处共用一套
from minios_ui import (Theme, HoverButton, accent_bar,
                       apply_global_styles, UI_FONT, UI_MONO)
import minios_ui
from apps_core import (AppMixin, WeatherMixin, NetMixin, PyEditorMixin,
                       DefenderMixin, ChangelogMixin, BrowserMixin)
try:
    # 界面动画现在并进了 minios_ui：直接把它当动画模块用
    import minios_ui as anim
except Exception:       # 缺文件不影响启动，动画直接关掉
    anim = None

# 桌面图标的彩色 PNG（base64）。Tk 8.6 在 Windows 上没法把 emoji 画成彩色，
# 只显示单色轮廓，所以图标走图片。缺文件就退回文本 emoji，不影响启动。
try:
    from icons_data import ICONS as _ICON_DATA, PETS as _PET_DATA
except Exception:
    _ICON_DATA = {}
    _PET_DATA = {}
# 《小国寡民》图标：icons_data 里没有它，原本退回 emoji，在 Linux/Tk 下会变成黑白线稿；
# 这里补一张 48×48 彩色村庄 PNG，桌面、开始菜单、任务栏和搜索都会用彩色图标。
try:
    _ICON_DATA.setdefault("小国寡民", "iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAKPUlEQVR42u1Za2wc1RX+zr0zsw/vrt+OjYMDxnnbhMQ0JFDYBKmUElIQZI2a8pBCSwE1UlpESShlvIVW/ECkiAKFqCAoIORVARUaHpWAFZDSEh4NsqkgVUgIxHnYxK/d2Zl77+kP23naziZEVSPlSPNjXnfOd8/5vnPuHeCknbSTdtJOZCPXhTjhUbg48UCQCwg3CevWJY1TAeCEioSbTFoAcOslU9f++oqZ/q2XTrv8wOv/05k8FufT2az6xZKmZY60MoEyRkraS+Czf/Pip1tcFyKdhjna9Euj+HeOGUAqBZnJQN9x2fQW3zfZylKndF5zqcn+s8dS2mwM/MiibWWbvI4MDAFc5Pd5FMixgJDFPsgAdaaARfHWSGC8l0OOnLJofpU549SYxWDVvSuYLOyg7pHne15AElZ268TOMEBpgJe3TG2cU1tW/8DOr3ceS0YUDQBJWOknoM+dFl9HEBfNn1Ommk4tsQZyCqfWRsTXA4Hq6Q1aL5hR1X3333recycGQQCovqWhzJbiHUlizVm1pes/6t77ZSoF2dVVVPQAFCl/bhJWOgu1eum0VQJ0XdOUqJp9RsLKFwyEIPi+wcKzymVlhaO15odvX9q0IJ2FSqXGniA3mZRpwEhhr3OEOF0KgmF69qaWhvJZGfDRREIUk/fpLNTqy2cs1AHfW15mq/PmVUo/MCAa/pJhwLEELT6nksIhCWXE07+9fEZlJgPDhzgzPBlZdd2cxlUCuLKhPK7m1ldpQdQ4JOx1acC4yaQ8LinkAuKhLvCapc2TWKtsOCRjF51XTWFHCmMAGnGNCFAGSEQtikaF2f6VV+kZnvf2pz1PHsiHVAryofXQ181rWmAMP1sWDfPc+ipZEQ3LXKBUX95vPqu2vO/+f3y0wS2CR0cCQIuSkNmtMN+eVva8JDpz8TlVprYqLH3FEIcEmQgIFKOuOiR8ZdSuPX7T+TMq6O7Xel93k0kru3Urd3aBd7U0lPugV0OWrFjQMAmOJUWgDSbFo7RrIG/ygbpobn3la/e/27vNBUT2CGomJtB7mc5Crbl0+loY+k7ztLg6rT4qPd8c5vy+wQSQ9wxaZ5dZk6odZTS5a5ZMX5bOZtXKi5scAnhI2OsEicbm2koTDztCGwMQIABqnVxFIUsK1ubp6xfMqugaIftRAxgtVmu+P32ZMbyq4ZSwOru5zPIK4zt/kEQaYNH8KhkvsViDH71jycypD7yyubBi7hkrBeHKhvKYmlIek74yICIQAGUM4mFHtNRVakmiMch5f8gA+kh8OMyd0Up6x2XTWwq+ySZK7NKlF06ikC1Im+LkgRlwbMJXezzz2lu7hWazYagPbu9e9UJlSThyfmMdMR8+lGEgbAl88OUe9Xlvv2VJseLxDzc/7iaTVvrNrD40l4jANEZ7TOGNLaVfs/dmLGKf+d3zq1RNedjyg2HJLNaMYYRDAh9/NsBvbeyhXTt1YBTs8xvrUBYJQRkedzKYmd/e0m368wUPFp/75IdbNhUVgY4UZFsGevWl09yoLdsVGLWVIRQCMyyXhsFF1BgighACrA0sW+CTT/Pc06to/pRqbqxIUEGZfQo2RoWGJQT68gWz4fNu4Wv9cU1q9mWx2nBfIWozAPBgYMLl0QiGsPeg7jEz6oAWG3xheguBwadbh4iIIiCEnVAIUsqJdYEIKvDhFzxYJTZye33s6QmoqaaUTy9PkKcm5hEBCLRGeTQkZtZW8Adbulvyn+zpjM2c4dn5gBiknIpQSAd6A5S9fMyhXBcCH81JQOetcCKkd/bTbTD6tqtv/JGaOmualc97ECTGSBuDWLwEr7ywHq++uB6V88/Al69vQYIJyaZ6EGgkglQEjxiOJbFx+27zn696xKltLYi11kEoBrMZ0JDz0m1/3Dxm/z7cDv9r7+j5yqVzPGLADkcQicUBkhBiDADaIBKLQzoOlAJ2v/UFZEGjpbEOBkCgNISgooTAsIEKGDMmlYmvcx7v+Mu/zWl1MROqT/Tnege/d8+Kjs0dHSk50QKEHmlttW54/331U08XLBswWkMrBa01mHlMAFopAIAuaKgBD4IY7322A5oZ0pFQSkEFAYho3EwkAE4oBDYM0gwWRLq/gKF3ttti2cyb7lnR8Z77hmu1LU6rCVdQ77cC9AHxzxvKWgvbekACRESgEQaOBYKIAGZIRyDUWAojhslvAyh096OipgYV1TUwWo2ZSkSA1gbbt2wBRS3IRIhhWFfYFdbuzu771j6zIeO6SSu9OK0AYFwA7huuTC9OB+kXb1jFm7qv3P7JDs2jrQcDlm3BdhzsZzShkPf2nxqD6oubYE2Og30D0oztj2/ABUsuxCVXXYXBgX7IQ9LQMMOSEkNDOdy3eg0wuxzxhVN0JCStXM7/3YNXPHZLB3fINmpTo+9Y4zhvpRen1S8fX/5jC1jbP1jQNMJaZkBYAn17+7B96xcQUo6kj8Ypk+sRTZRgNDAcGJiCAgfDAJiBIAjg5XIo5LzDeMTMUFKikPfAzDC+UiFbWgO7Btfdde1TP7vhhlb7QOfHBNDRkZJti9Nq9RM/WOiEnEdUoAwzBEa4x8YgGo3i5efX48lHn0SiNAEA6O/rxw+vvxrLb14Bw+aAZQthX989kmIkBEgQ6FA9Zey7bowxJaVhq+AH79517VM/cV1XtLen1aOPHkwd6zDn2zL69ieuOTsclS+xYtaagTGEg5kRjoQRjoQBAL7vj8mJYzTjhG3K7R7cWN+UWOK6w98fi/div/a7oq0to1c/vbzcCckOIUSFCgwTkRi/aeODjuO2VULDAAY+3vHcLc1re3e81CrT6bQZtxt1XVegHVj99PLysLBftWxxeiEXaKKjWDMfZ2NmiJATYQbVxWLjzo5gBnXN7qI0pU2IrHWRWOhbXi5QJEiON/BEqXIc0whgYyYoF8MA2ttdyrRl9K+euuYhO2RfOdjn5YkIzKxGDzDr4QWLgLQkpGXtqwWH1gA64B4D6qBxDpmEiY5izQIg7nzmWre6vuym/p4hROOhyIENuojaMGEbYNae5yE3mIPtBPD9YH/zP2JBECA/MDh6T0SijmUnwmDfAMPdPBMRScuClHJMGZVSDjeMw08fcU1s+Q3bykNCmJ7uvjtNwIKJiZiYiYk0E7Qxud2DZybKYlc8/6dnIYUEEaG/bxCJeMm+zjIRL8H77/wdmzs7EfgFxBMxDOwe/H241O7hgBm+jsLwrUoFyssNcT6fo/EAeJ4XACxBHD1uW4srL51zL7GZ6weaBUEUfAXPCw56Jhy2EbJt7ThSasZTD/x102MH3r/54ua3K0tj57EYacnHX9HA8zzkC2rZgy9v+nMqlZKZTEaPC8B9I2kBi8Z1vn1Ruyaio2ZnR0dKdlbPIrzZJbpmQ9c883mZ8L0bAz+wIASYmcZw3ji2FMpg08Ovdj7Hw2WQv3EEUqmUnDUrUzSIri5QJgP9jUToCM4f0/b6N/4xUuSuW1dNDY+XNiftpJ20k/b/Y/8FsUoB/6XnHXwAAAAASUVORK5CYII=")
except Exception:
    pass
try:
    from icons_data import UI_ICONS as _UI_ICON_DATA
except Exception:
    _UI_ICON_DATA = {}
# 旧版图标库（v3.1 图标重构之前的彩色 emoji 渲染图），给「用回旧版图标」开关用
try:
    from icons_data_legacy import ICONS as _LEGACY_ICON_DATA, PETS as _LEGACY_PET_DATA
except Exception:
    _LEGACY_ICON_DATA = {}
    _LEGACY_PET_DATA = {}
# 设置中心分组小标：白色线稿，运行时按分组色染色（tools/make_settings_icons.py 生成）
try:
    from settings_icons import SETTINGS_ICONS as _SETTINGS_ICONS
except Exception:
    _SETTINGS_ICONS = {}

SYS_NAME = "MiniOS Lite v4.4.1"

# 设置中心每个分组配哪一个线稿（键和 settings() 里的分组名一致）
SETTINGS_GLYPHS = {
    "主题": "theme", "界面字体": "font", "语言": "globe",
    "桌面壁纸": "wallpaper", "时间与任务栏": "clock", "桌面": "desktop",
    "桌面小组件": "widget", "第三方应用": "apps",
    "MiniOS Defender": "shield", "账户": "lock", "关于": "info",
}

# 所有数据都存放于程序所在目录，跟启动位置（当前工作目录）无关。
# 这样双击、快捷方式、命令行启动都指向同一份数据，也方便整体搬迁。
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DISK_PATH = os.path.join(BASE_DIR, "mini_system_disk")
# 用户数据（设置、账号、商店安装表、天气缓存、待办）统一收进 data\，
# 程序目录里就只剩代码；老版本把它们散在根目录，第一次跑新版会自动搬过去。
DATA_DIR = os.path.join(BASE_DIR, "data")
USER_DB_PATH = os.path.join(DATA_DIR, "userdata.txt")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")


def _migrate_data_dir():
    """把老版本散在根目录的 5 个数据文件搬进 data\（只搬一次，已有新文件就不动）"""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
    except Exception:
        return
    for name in ("settings.json", "userdata.txt", "installed_apps.json",
                 "weather_cache.json", "todo_data.json"):
        old = os.path.join(BASE_DIR, name)
        new = os.path.join(DATA_DIR, name)
        try:
            if os.path.isfile(old) and not os.path.exists(new):
                shutil.move(old, new)
        except Exception:
            pass


_migrate_data_dir()

# 壁纸预设：名称 + 色值。深色系，但彼此差异明显，不再是"五个几乎一样的深蓝黑"
WALLPAPER_THEMES = [
    ("深空蓝", "#1a1a2e"),
    ("午夜紫", "#241b3d"),
    ("靛蓝",   "#141c3a"),
    ("深海青", "#0e2a33"),
    ("墨绿",   "#10241c"),
    ("酒红",   "#2b1620"),
    ("炭灰",   "#202124"),
    ("石墨",   "#2b2b2b"),
    ("暖棕",   "#241a14"),
    ("黑金",   "#1c1a14"),
]
WALLPAPERS = [c for _, c in WALLPAPER_THEMES]

# 每套主题自带的默认墙纸（换主题时自动跟上，不然浅色主题配深色桌面看不清字）
THEME_WALLPAPER = {"dark": "#1a1a2e", "light": "#e9eff8",
                   "contrast": "#000000", "neon": "#0a0714"}

# ====================== 图片壁纸 ======================
# 导入的图片会拷一份到 MiniOS\wallpapers\，settings.json 里只存路径。
# 有 Pillow 就能吃 jpg/bmp/webp 并做等比裁切（cover，不拉伸变形）；
# 没装 Pillow 时退回 Tk 自带的 PNG/GIF 解码，效果差一点但能用。
WALLPAPER_DIR = os.path.join(BASE_DIR, "wallpapers")
WALLPAPER_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")

# 系统自带的内置图片壁纸（base64 PNG 打包在 wallpapers_data.py 里，随更新下发）
try:
    from wallpapers_data import BUILTIN_WALLPAPERS
except Exception:
    BUILTIN_WALLPAPERS = []

BUILTIN_WALLPAPER_PREFIX = "内置_"


def builtin_wallpaper_asset(name):
    """按名字取内置壁纸的 base64 PNG；没有返回空串"""
    for n, b64 in BUILTIN_WALLPAPERS:
        if n == name:
            return b64
    return ""


def builtin_wallpaper_file_name(name):
    return f"{BUILTIN_WALLPAPER_PREFIX}{name}.png"


def builtin_wallpaper_name_of(path):
    """路径是内置壁纸（wallpapers/内置_xxx.png）就返回 xxx，否则空串"""
    base = os.path.basename(path or "")
    if base.startswith(BUILTIN_WALLPAPER_PREFIX) and base.lower().endswith(".png"):
        return base[len(BUILTIN_WALLPAPER_PREFIX):-4]
    return ""


def _pil_module():
    """返回 (Image, ImageTk)，没装 Pillow 就返回 (None, None)"""
    try:
        from PIL import Image, ImageTk
        return Image, ImageTk
    except Exception:
        return None, None


def build_wallpaper_photo(path, width, height, holder=None):
    """把图片等比裁切铺满 width×height。

    返回 (PhotoImage, 平均亮度 0~255)；失败返回 (None, None)。
    holder 传个 dict 进来，会把缩好的 PIL.Image 存进去（方便再导出/调试）。
    """
    width, height = max(1, int(width)), max(1, int(height))
    Image, ImageTk = _pil_module()

    if Image is not None:
        try:
            im = Image.open(path)
            im.load()
            im = im.convert("RGB")
            # 平均亮度：缩到 1×1 取那个像素，比全图遍历快
            px = im.resize((1, 1), Image.LANCZOS).getpixel((0, 0))
            lum = (px[0] * 299 + px[1] * 587 + px[2] * 114) / 1000.0
            # cover：先按"填满"算缩放比，再把多出来的部分居中裁掉
            sw, sh = im.size
            scale = max(width / sw, height / sh)
            nw, nh = max(width, int(sw * scale + 0.5)), max(height, int(sh * scale + 0.5))
            im = im.resize((nw, nh), Image.LANCZOS)
            left, top = (nw - width) // 2, (nh - height) // 2
            im = im.crop((left, top, left + width, top + height))
            if holder is not None:
                holder["scaled"] = im
            return ImageTk.PhotoImage(im), lum
        except Exception:
            return None, None

    # 没有 Pillow：Tk 8.6 只认 PNG / GIF，整数倍 zoom 后居中，超出部分由控件裁掉
    try:
        img = tk.PhotoImage(file=path)
        z = 1
        while img.width() * z < width and z < 8:
            z += 1
        if z > 1:
            img = img.zoom(z)
        return img, 128.0
    except Exception:
        return None, None


# 所有可持久化的设置项（新增项只要往这里加，读写逻辑会自动跟上）
DEFAULT_SETTINGS = {
    "wallpaper": WALLPAPERS[0],
    "wallpaper_image": "",   # 图片壁纸路径，空字符串表示用纯色
    "clock_24h": True,
    "show_seconds": False,
    "show_desktop_icons": True,
    "defender_enabled": False,
    "defender_mode": "warn",
    "animations": True,
    "pet_kind": "cat",
    "pet_still": True,       # 待在原地（默认安静待着，需要时右键放开）
    "round_ui": True,        # 圆角按钮（正式功能，默认开启；关掉回退系统原生按钮）
    "round_ui_promoted": True,  # 内部标记：旧版默认关的配置已一次性迁到新默认开
    "boot_anim": True,       # 开机动画（启动画面 + 进度条，嫌慢可以关）
    "widgets": {},           # 桌面小组件的开关与位置
    "desktop_order": [],     # 桌面图标顺序（拖动后记住应用名）
    "theme": "dark",         # 主题：dark / light / contrast / neon
    "ui_font": "微软雅黑",     # 界面字体（设置中心可换）
    "ui_scale": 1.0,         # 字号缩放：0.85~1.35
    "ui_zoom": 1.0,          # 界面缩放：整个桌面外壳按比例放大/缩小
    "dpi_aware": False,      # 高 DPI 清晰渲染（声明 DPI 感知，重启生效）
    "legacy_icons": False,   # 全局图标风格：True 回到旧版 emoji，False 用新版彩色/线性图标
}

# 桌面图标：每列从上往下放几个，满了自动换到右边一列（同 Windows 桌面）
ICON_ROWS = 5
ICON_CELL_W = 100
ICON_CELL_H = 94


# ------------------------- 设置 / 关于 美化用的小组件 -------------------------
def _ui_lum(color):
    """粗略算颜色亮度（0~255），用来决定 hover 往白还是往黑调。"""
    try:
        c = str(color).lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
        return 0.299 * r + 0.587 * g + 0.114 * b
    except Exception:
        return 0.0


def _pill_fg(color):
    """胶囊按钮上的文字颜色：亮底用深字，暗底用白字，保证四套主题都看得清。"""
    return "#0b1020" if _ui_lum(color) > 132 else "#ffffff"


class _ModernPill(tk.Canvas):
    """Canvas 自绘胶囊按钮：圆角、hover 高亮、点击回调，外观不依赖系统按钮。"""

    def __init__(self, master, text, command=None, *, fill=None, fg=None,
                 hover=None, outline=None, font=None, pad_x=14, height=30,
                 parent_bg=None):
        if parent_bg is None:
            try:
                parent_bg = master.cget("bg")
            except Exception:
                parent_bg = Theme.BG_MAIN
        self._parent_bg = parent_bg
        self._text = str(text)
        self._command = command
        self._fill = fill or Theme.BG_PANEL
        self._fg = fg or Theme.TEXT
        if hover is None:
            hover = (minios_ui.mix(self._fill, "#ffffff", 0.14)
                     if _ui_lum(self._fill) < 150
                     else minios_ui.mix(self._fill, "#000000", 0.08))
        self._hover = hover
        self._outline = outline
        self._font = font or (UI_FONT, 9)
        try:
            tw = tkfont.Font(font=self._font).measure(self._text)
        except Exception:
            tw = len(self._text) * 10
        self._pw = int(max(height, tw + pad_x * 2 + 2))
        self._ph = int(height)
        super().__init__(master, width=self._pw, height=self._ph, bg=parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._render(self._fill)
        self.bind("<Enter>", lambda e: self._render(self._hover))
        self.bind("<Leave>", lambda e: self._render(self._fill))
        self.bind("<Button-1>", lambda e: self._render(minios_ui.shade(self._fill, -14)))
        self.bind("<ButtonRelease-1>", self._on_release)

    def _render(self, color):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self.delete("all")
        r = min(11, max(4, self._ph // 2 - 2)) if self._ph < 44 else 12
        minios_ui.draw_round_rect(self, 1, 1, self._pw - 1, self._ph - 1, r=r,
                                  fill=color, outline=self._outline or color,
                                  width=1 if self._outline else 0)
        self.create_text(self._pw / 2, self._ph / 2, text=self._text,
                         fill=self._fg, font=self._font)

    def _on_release(self, e):
        inside = 0 <= e.x <= self._pw and 0 <= e.y <= self._ph
        self._render(self._hover if inside else self._fill)
        if inside and self._command:
            try:
                self._command()
            except Exception:
                pass

    def invoke(self):
        if self._command:
            self._command()


def _paint_hero_bg(cv, w, h, panel, accent, accent2, light=False, seed=0):
    """给头部 Canvas 画横向渐变 + 装饰圆环 + 底部主题色亮线（tag=hbg，永远在底层）。"""
    try:
        cv.delete("hbg")
    except Exception:
        return
    w = max(2, int(w))
    left = minios_ui.mix(panel, "#ffffff", 0.70) if light else minios_ui.mix(panel, "#000000", 0.32)
    right = minios_ui.mix(panel, accent, 0.14 if light else 0.26)
    step = 4
    for x in range(0, w, step):
        t = x / max(1.0, w - 1)
        col = minios_ui.mix(left, right, t * t)
        cv.create_rectangle(x, 0, min(w, x + step), h, fill=col, width=0, tags="hbg")
    # 装饰圆环（右侧）
    cx, cy = w - 78 + seed * 12, h / 2
    for i, r in enumerate((66, 100, 136, 172)):
        col = minios_ui.mix(right, accent, 0.10 + i * 0.05)
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=col, width=1, tags="hbg")
    # 小点阵
    dot = minios_ui.mix(right, accent, 0.48)
    for i in range(8):
        for j in range(3):
            gx = w - 258 + i * 22 + (j % 2) * 9
            gy = 20 + j * 24
            if 8 < gx < w - 180:
                cv.create_oval(gx, gy, gx + 2, gy + 2, fill=dot, outline="", tags="hbg")
    # 底部渐变亮线
    for x in range(0, w, 6):
        t = x / max(1.0, w - 1)
        col = minios_ui.mix(accent, accent2, t)
        cv.create_rectangle(x, h - 3, min(w, x + 6), h, fill=col, width=0, tags="hbg")
    cv.tag_lower("hbg")


# 初始化目录和用户文件
if not os.path.exists(DISK_PATH):
    os.mkdir(DISK_PATH)
if not os.path.exists(USER_DB_PATH):
    with open(USER_DB_PATH, "w", encoding="utf-8") as f:
        f.write("admin|123456\n")
class MiniOSGUI(AppMixin, WeatherMixin, PyEditorMixin, DefenderMixin, NetMixin,
                ChangelogMixin, BrowserMixin):
    def __init__(self, root):
        self.root = root
        # 应用方法里通过 self 取这些常量，方便以后改路径
        self.DISK_PATH = DISK_PATH
        self.SYS_NAME = SYS_NAME
        self.root.title(SYS_NAME)
        self.root.geometry("1100x720")
        self.root.resizable(False, False)
        self.root.configure(bg=Theme.BG_MAIN)

        self.prefs = dict(DEFAULT_SETTINGS)
        self._wallpaper_known = set(WALLPAPERS)   # 用于识别"哪些控件的背景属于壁纸层"
        self._wallpaper_photo = None              # 图片壁纸的 PhotoImage，必须留引用
        self._wallpaper_lum = None                # 图片平均亮度，决定桌面图标文字黑白
        self.load_settings()
        self._zoom_now = self.zoom()
        self.apply_ui_look(save=False, refont=False)
        self._wallpaper_known.add(self.current_wallpaper)
        self.login_user = ""
        self._after_ids = set()
        self._open_windows = set()
        self._icon_cache = {}         # 桌面图标 PhotoImage，必须留引用否则会被回收
        self._desktop_sig = None      # 桌面图标内容签名，用于跳过无意义重建
        self._last_time_text = ""     # 上次显示的时间文本，避免每秒重复重绘
        self.start_menu_open = False
        self.start_menu = None
        self.start_btn = None
        self._win_btns = {}      # 任务栏窗口条目：{窗口: 按钮}
        self._power_menu = None  # 开始菜单的电源二级菜单
        self._locked = False     # 是否处于锁屏
        self._lock_frame = None  # 锁屏覆盖层（嵌在桌面里的 Frame）
        self._lock_hidden = []   # 锁屏时被隐藏的窗口，解锁后恢复
        # 多工作区：每个窗口记一个 _ws（归属哪块），切换时只显示同号的窗口
        self.WORKSPACES = 3
        self.workspace = 1
        self._ws_pills = []      # 任务栏上的 1 2 3 方块

        self.root.withdraw()
        
        # ✅ 将自身挂载，供 App Store 调用
        self.root.app_instance = self
        
        # ✅ 实例化 App Store (确保 app_store.py 在同级目录)
        AppStore = None
        try:
            from app_store import AppStore
        except ImportError:
            print("警告：未找到 app_store.py，App Store 功能不可用！")
        if AppStore is None:
            self.app_store = None
        else:
            try:
                self.app_store = AppStore(self.root, self)
            except Exception as e:
                self.app_store = None
                print(f"警告：App Store 初始化失败：{e}")

        self.boot_splash(on_done=self.show_login)

    # ====================== 开机动画 ======================
    # 开机卡、登录卡共用同一尺寸与同一位置：交接时画面"原地震动一下"就换了内容，
    # 而不是一张卡消失、另一张卡从别处冒出来。
    CARD_W, CARD_H = 520, 372

    def _center_card(self, win, w=None, h=None):
        """把无边框卡片摆到屏幕正中（sw/sh 取当前虚拟分辨率，已随 DPI 缩放）"""
        w = w or self.CARD_W
        h = h or self.CARD_H
        try:
            sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
            win.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
        except Exception:
            pass

    def _card_shell(self, topmost=True):
        """一张统一外观的卡片：无边框 + 1px 描边 + 顶部强调线"""
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.configure(bg=Theme.BG_PANEL, highlightthickness=1,
                      highlightbackground=Theme.BORDER)
        self._center_card(win)
        if topmost:
            try:
                win.attributes("-topmost", True)
                win.lift()
            except Exception:
                pass
        try:
            win._accent_bar = accent_bar(win, color=Theme.ACCENT, height=3)
        except Exception:
            pass
        return win

    def _brand_head(self, parent, subtitle, logo_size=28, name_size=20, pady=(44, 0)):
        """卡片顶部统一品牌块：⬢ + MiniOS Lite + 一行副标题"""
        head = tk.Frame(parent, bg=Theme.BG_PANEL)
        head.pack(pady=pady)
        tk.Label(head, text="⬢", font=("Segoe UI Emoji", logo_size),
                 bg=Theme.BG_PANEL, fg=Theme.ACCENT).pack(side=tk.LEFT, padx=(0, 10))
        col = tk.Frame(head, bg=Theme.BG_PANEL)
        col.pack(side=tk.LEFT)
        tk.Label(col, text="MiniOS Lite", font=(UI_FONT, name_size, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT).pack(anchor="w")
        tk.Label(col, text=subtitle, font=(UI_FONT, 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(anchor="w", pady=(2, 0))
        return head

    def _thin_divider(self, parent, width=360, pady=(18, 0)):
        """卡片内的一条细分割线，让上下两块内容"分得开但还是一张卡"""
        holder = tk.Frame(parent, bg=Theme.BG_PANEL, height=1, width=width)
        holder.pack(pady=pady)
        holder.pack_propagate(False)
        cv = tk.Canvas(holder, bg=Theme.BG_PANEL, height=1,
                       highlightthickness=0, bd=0)
        cv.pack(fill=tk.X)
        cv.bind("<Configure>", lambda e, c=cv: (
            c.delete("all"),
            c.create_line(0, 0, c.winfo_width(), 0, fill=Theme.BORDER)))
        return holder

    def boot_splash(self, on_done=None):
        """启动画面：一张卡片 + 进度条，走完把内容换成登录表单（同一张卡）。

        进度是"演出进度"，不是真实加载量——真实加载在 root.withdraw 阶段已经完了。
        设置里关掉 boot_anim 就整段跳过，直接进登录。
        """
        self._prewarm_emoji_font()
        if not self.prefs.get("boot_anim", True):
            if on_done:
                try:
                    on_done(None)
                except Exception:
                    pass
            return None

        steps = ["正在加载内核模块", "挂载虚拟磁盘", "初始化窗口管理器",
                 "扫描已安装应用", "准备桌面"]
        ver = SYS_NAME.split("v")[-1] if "v" in SYS_NAME else ""

        try:
            sp = self._card_shell()
        except Exception:
            if on_done:
                try:
                    on_done(None)
                except Exception:
                    pass
            return None

        self._brand_head(sp, f"v{ver}  ·  正在启动")

        bar_w, bar_h = 380, 6
        prog = tk.Canvas(sp, width=bar_w, height=bar_h, bg=Theme.BG_PANEL,
                         highlightthickness=0, bd=0)
        prog.pack(pady=(62, 0))
        prog.create_rectangle(0, 0, bar_w, bar_h, fill=Theme.BORDER, outline="")
        fill = prog.create_rectangle(0, 0, 0, bar_h, fill=Theme.ACCENT, outline="")
        # 进度条里跑一道白光，静态条一下子"活"了
        spark = prog.create_rectangle(0, 0, 0, bar_h, fill="#ffffff",
                                      outline="", stipple="gray50")
        prog.tag_raise(spark)
        self._boot_spark = [prog, spark, 0.0]

        status = tk.Label(sp, text=steps[0], font=(UI_FONT, 9),
                          bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM)
        status.pack(pady=(16, 0))
        pct_label = tk.Label(sp, text="0%", font=(UI_FONT, 9, "bold"),
                             bg=Theme.BG_PANEL, fg=Theme.ACCENT)
        pct_label.pack(pady=(4, 0))

        state = {"p": 0.0, "done": False}

        def _kill(win):
            try:
                win.destroy()
            except Exception:
                pass

        def finish():
            if state["done"]:
                return
            state["done"] = True
            nxt = None
            if on_done:
                try:
                    nxt = on_done(sp)
                except Exception:
                    nxt = None
            # 不再对整窗做 alpha 淡入淡出：Windows 每帧重画整张卡，
            # 实测一次交接要 1 秒多，开机像卡住
            if nxt is not None:
                try:
                    nxt.attributes("-alpha", 1.0)
                except Exception:
                    pass
            _kill(sp)

        def tick():
            if state["done"]:
                return
            state["p"] += 5.0
            p = min(100.0, state["p"])
            filled = bar_w * p / 100.0
            prog.coords(fill, 0, 0, filled, bar_h)
            # 白光在已填充的区间里来回扫，扫到右端就折回来
            if filled > 36:
                pos = (p * 2.4) % (filled - 36)
                prog.coords(spark, pos + 8, 0, pos + 36, bar_h)
            else:
                prog.coords(spark, 0, 0, 0, bar_h)
            pct_label.config(text=f"{int(p)}%")
            idx = min(len(steps) - 1, int(p // 20))
            status.config(text=steps[idx])
            if p >= 100:
                sp.after(180, finish)
            else:
                sp.after(45, tick)

        sp.after(120, tick)
        return sp

    def _prewarm_emoji_font(self):
        """Tk 第一次画 emoji 文本要扫一遍系统字体，实测固定 0.5 秒左右。

        这笔钱原来记在"任务栏出现"那一刻，看着像卡死；现在放到开机动画
        之前先付掉，桌面出来就是顺的。
        """
        if getattr(self, "_emoji_warmed", False):
            return
        self._emoji_warmed = True
        try:
            w = tk.Toplevel(self.root)
            w.withdraw()
            tk.Label(w, text="🔒", font=("Segoe UI Emoji", 12)).pack()
            self.root.update_idletasks()
            w.destroy()
        except Exception:
            pass

    # ====================== 定时任务管理 ======================
    def safe_after(self, ms, func, *args):
        aid = [None]
        def wrapper():
            self._after_ids.discard(aid[0])
            func(*args)
        aid[0] = self.root.after(ms, wrapper)
        self._after_ids.add(aid[0])
        return aid[0]

    def cancel_all_after(self):
        for aid in list(self._after_ids):
            try:
                self.root.after_cancel(aid)
            except Exception:
                pass
        self._after_ids.clear()

    # ====================== 窗口管理 ======================
    def register_window(self, win):
        self._open_windows.add(win)
        # 新窗口落在"当前工作区"；_ws_hidden 表示是被换工作区藏起来的（不是自己收起的）
        win._ws = getattr(self, "workspace", 1)
        win._ws_hidden = False

        def on_close():
            self._open_windows.discard(win)
            # 关窗不再淡出：整窗 alpha 动画每帧都要重画全窗，实测要 1 秒多，
            # 点叉之后窗口"赖着不走"比直接消失难受多了
            self.close_window_now(win)

        win.protocol("WM_DELETE_WINDOW", on_close)
        win._after_ids = set()
        win._on_close = on_close      # 暴露出来，供进程管理器优雅关闭用
        try:
            win._accent_bar = accent_bar(win)   # 统一外观：每个窗口顶上一条强调线
        except Exception:
            pass
        try:
            self._taskbar_register(win)
        except Exception:
            pass
        # 顶部强调线扫一道光：窗口"亮起来"的那一下，比直接出现有精神
        if self.anim_on():
            try:
                win._accent_bar.sweep(520)
            except Exception:
                pass
        if self.anim_on() and anim is not None:
            # 先把窗口藏成透明，再等调用方把 geometry 设好，从下方 30px 浮上来 + 淡入
            try:
                anim.open_anim(win, 30)
            except Exception:
                pass
        return win

    def close_window_now(self, win):
        """立刻销毁（供 close_all_windows 和动画的收尾共用）"""
        try:
            if anim is not None:
                anim.cancel_open(win, restore=False)   # 先掐掉弹出动画的 after
        except Exception:
            pass
        try:
            if hasattr(win, "_after_ids"):
                for aid in list(win._after_ids):
                    try:
                        win.after_cancel(aid)
                    except Exception:
                        pass
            win.destroy()
        except Exception:
            pass

    def anim_on(self):
        """界面动画开关（设置里能关）"""
        try:
            return bool(self.prefs.get("animations", True))
        except Exception:
            return True

    def close_all_windows(self):
        for win in list(self._open_windows):
            try:
                # 优先走登记的关闭钩子，能顺带取消定时器；窗口已销毁则直接跳过
                if not win.winfo_exists():
                    continue
                # 关机/重启时别播淡出，直接销毁
                self.close_window_now(win)
            except Exception:
                pass
        self._open_windows.clear()

    # ====================== 用户系统 ======================
    def load_users(self):
        users = {}
        try:
            with open(USER_DB_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if "|" in line:
                        u, p = line.split("|", 1)
                        users[u] = p
        except Exception:
            pass
        return users

    def save_user(self, username, pwd):
        try:
            with open(USER_DB_PATH, "a", encoding="utf-8") as f:
                f.write(f"{username}|{pwd}\n")
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    # ====================== 登录 ======================
    def show_login(self, splash=None):
        """登录卡：跟开机动画是同一张卡——同尺寸、同位置、同强调线。

        开机卡淡出的同时这张卡淡入，两帧叠在一起，看起来就是"卡片换了内容"。
        """
        ver = SYS_NAME.split("v")[-1] if "v" in SYS_NAME else ""
        login_win = self._card_shell()

        self._brand_head(login_win, f"v{ver}  ·  欢迎回来", pady=(40, 0))
        self._thin_divider(login_win, pady=(16, 0))

        # 右上角关闭（无边框卡片没有系统标题栏，自带一个）
        close_x = tk.Label(login_win, text="✕", font=("Segoe UI", 11),
                           bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM,
                           cursor="hand2", padx=6, pady=2)
        close_x.place(relx=1.0, x=-16, y=10, anchor="ne")

        form = tk.Frame(login_win, bg=Theme.BG_PANEL)
        form.pack(pady=(14, 0))
        form.grid_columnconfigure(0, minsize=360)

        def add_field(r, title, text, is_pwd=False):
            tk.Label(form, text=title, font=(UI_FONT, 9),
                     bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).grid(
                row=r, column=0, sticky="w", pady=(6, 3))
            box = tk.Frame(form, bg=Theme.BORDER, padx=1, pady=1)
            box.grid(row=r + 1, column=0, sticky="we")
            holder = tk.Frame(box, bg=Theme.BG_CARD)
            holder.pack(fill=tk.BOTH, expand=True)
            e = tk.Entry(holder, font=(UI_FONT, 11), bg=Theme.BG_CARD,
                         fg=Theme.TEXT, insertbackground=Theme.ACCENT,
                         relief=tk.FLAT, bd=0,
                         show="*" if is_pwd else "")
            e.pack(fill=tk.X, padx=10, ipady=5)
            # 聚焦时描边变成强调色——和系统里其它输入框一个手感
            e.bind("<FocusIn>", lambda ev, b=box: b.config(bg=Theme.ACCENT))
            e.bind("<FocusOut>", lambda ev, b=box: b.config(bg=Theme.BORDER))
            e.insert(0, text)
            return e

        user_in = add_field(0, "用户名", "admin")
        pwd_in = add_field(2, "密码", "123456", is_pwd=True)

        def on_login_close(event=None):
            try:
                login_win.grab_release()
            except Exception:
                pass
            try:
                login_win.destroy()
            except Exception:
                pass
            try:
                self.root.destroy()
            except Exception:
                pass

        close_x.bind("<Button-1>", on_login_close)
        close_x.bind("<Enter>", lambda e: close_x.config(fg=Theme.ACCENT2))
        close_x.bind("<Leave>", lambda e: close_x.config(fg=Theme.TEXT_DIM))
        login_win.protocol("WM_DELETE_WINDOW", on_login_close)

        def enter_desktop():
            # 见好就收：登录卡直接撤、桌面直接出现。
            # 整窗 alpha 过渡在这台机器上要两秒，为了"不闪黑"不值当
            try:
                login_win.destroy()
            except Exception:
                pass
            try:
                self.root.deiconify()
                self.root.attributes("-alpha", 1.0)
            except Exception:
                pass
            self.build_desktop()

        def login(event=None):
            usr = user_in.get().strip()
            pw = pwd_in.get().strip()
            userlist = self.load_users()
            if usr in userlist and userlist[usr] == pw:
                self.login_user = usr
                try:
                    login_win.grab_release()
                except Exception:
                    pass
                enter_desktop()
            else:
                messagebox.showerror("登录失败", "用户名或密码错误", parent=login_win)

        def register():
            new_u = simpledialog.askstring("注册账号", "输入新用户名", parent=login_win)
            if not new_u:
                return
            if new_u in self.load_users():
                messagebox.showwarning("提示", "用户名已存在", parent=login_win)
                return
            new_p = simpledialog.askstring("设置密码", "输入登录密码",
                                           show="*", parent=login_win)
            if new_p:
                self.save_user(new_u, new_p)
                messagebox.showinfo("注册成功", f"账号 {new_u} 已创建", parent=login_win)

        user_in.bind("<Return>", login)
        pwd_in.bind("<Return>", login)

        btn_row = tk.Frame(login_win, bg=Theme.BG_PANEL)
        btn_row.pack(pady=(18, 0))
        HoverButton(btn_row, "🚀 登录", login, Theme.BTN_PRIMARY,
                    width=10).grid(row=0, column=0, padx=5)
        HoverButton(btn_row, "📝 注册", register, Theme.BTN_DEFAULT,
                    width=10).grid(row=0, column=1, padx=5)

        tk.Label(login_win, text=f"v{ver}  ·  本地账户  ·  按 Enter 直接进入",
                 font=(UI_FONT, 8), bg=Theme.BG_PANEL,
                 fg=Theme.TEXT_DIM).pack(side=tk.BOTTOM, pady=(0, 14))

        # 卡片整体可拖动（无边框窗口的常规操作）
        def _drag_start(ev):
            login_win._dx, login_win._dy = ev.x_root - login_win.winfo_x(), \
                                           ev.y_root - login_win.winfo_y()

        def _drag_move(ev):
            try:
                login_win.geometry(f"+{ev.x_root - login_win._dx}"
                                   f"+{ev.y_root - login_win._dy}")
            except Exception:
                pass

        def _bind_drag(w):
            for ch in w.winfo_children():
                if ch is close_x:
                    continue
                # 按钮不参与拖动：RoundButton 是 Canvas，而 "<Button-1>" 和它自己绑的
                # "<ButtonPress-1>" 是同一个事件，覆盖后按钮就点不动了（登录按钮失效）
                if isinstance(ch, (tk.Button, minios_ui.RoundButton)):
                    continue
                if isinstance(ch, (tk.Label, tk.Frame, tk.Canvas)):
                    ch.bind("<Button-1>", _drag_start)
                    ch.bind("<B1-Motion>", _drag_move)
                _bind_drag(ch)

        login_win.bind("<Button-1>", _drag_start)
        login_win.bind("<B1-Motion>", _drag_move)
        _bind_drag(login_win)

        def _grab():
            try:
                if login_win.winfo_exists():
                    login_win.grab_set()
                    login_win.focus_force()
                    user_in.focus_set()
                    user_in.select_range(0, tk.END)
            except Exception:
                pass

        login_win.after(160, _grab)
        return login_win

    # ====================== 桌面与动态刷新 ======================
    def zoom(self):
        try:
            return max(0.8, min(1.35, float(self.prefs.get("ui_zoom", 1.0) or 1.0)))
        except Exception:
            return 1.0

    def desktop_size(self):
        """1100x720 是 100% 尺寸；缩放后按屏幕再收一下，别超出显示器"""
        z = self.zoom()
        w, h = int(1100 * z), int(720 * z)
        try:
            w = min(w, self.root.winfo_screenwidth() - 20)
            h = min(h, self.root.winfo_screenheight() - 60)
        except Exception:
            pass
        return w, h

    def set_ui_zoom(self, z, save=True):
        """整个界面放大 / 缩小：改窗口尺寸 -> 拆掉旧桌面 -> 按新尺寸重建"""
        z = max(0.8, min(1.35, float(z)))
        old_z = getattr(self, "_zoom_now", self.zoom()) or 1.0
        ratio = z / old_z
        ws = self.prefs.get("widgets")
        if isinstance(ws, dict) and abs(ratio - 1.0) > 0.001:
            for spec in ws.values():
                if not isinstance(spec, dict):
                    continue
                for key in ("x", "y"):
                    v = spec.get(key)
                    # 负数是「从右边/底边量」，本身会随窗口自适应，不用动
                    if isinstance(v, int) and v > 0:
                        spec[key] = int(round(v * ratio))
        self._zoom_now = z
        self.prefs["ui_zoom"] = round(z, 2)
        w, h = self.desktop_size()
        try:
            self.root.geometry(f"{w}x{h}")
        except Exception:
            pass
        # 旧桌面整块拆掉（任务栏、图标、小组件、壁纸层都是它的孩子）
        old = getattr(self, "bg", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        sm = getattr(self, "start_menu", None)
        if sm is not None:
            try:
                sm.destroy()
            except Exception:
                pass
            self.start_menu = None
        self._start_menu_ready = False
        self._icon_cache = {}
        self.build_desktop()
        self.apply_ui_look(refont=True, save=False)
        if save:
            self.save_settings()
        return z

    def _size_fix(self):
        """桌面窗口按「界面缩放」给尺寸；缩放要重排，所以放在每次建桌面时算"""
        try:
            w, h = self.desktop_size()
            self.root.geometry(f"{w}x{h}")
        except Exception:
            pass

    def build_desktop(self):
        self._size_fix()
        self.bg = tk.Frame(self.root, bg=self.current_wallpaper)
        self.bg.pack(fill=tk.BOTH, expand=True)

        # 图片壁纸层：贴在桌面最底层铺满，图标容器和小组件都盖在它上面
        self.bg_img = tk.Label(self.bg, bd=0, highlightthickness=0,
                               bg=self.current_wallpaper)
        self.bg_img.place(x=0, y=0, relwidth=1, relheight=1)

        self._setup_styles()
        self._build_taskbar()
        self.net_start()
        self.root.after(1500, self._update_boot_notice)
        
        # 桌面图标不再放进实心容器，直接铺在 self.bg 上（壁纸层 bg_img 在最底下），
        # 这样图片壁纸能从图标间隙透出来；icons_container 保留为 bg 的别名兼容旧代码。
        self.icons_container = self.bg
        
        # 首次生成桌面图标
        self.refresh_desktop_icons()
        
        # 开始菜单不急着建：它一建就要排 20 多行（emoji+中文首次排版很贵），
        # 放到桌面画出来之后再慢慢建，登录这一段就不会卡。
        self._start_menu_ready = False
        self.root.after(400, self._ensure_start_menu)
        self._build_widgets()
        self._build_pet()
        self._build_desktop_right_click()
        self._egg_bind()
        self._ws_bind()

        # 上次用的是图片壁纸：登录后自动铺回去
        saved = self.prefs.get("wallpaper_image") or ""
        if saved and os.path.isfile(saved):
            self.apply_wallpaper_image(saved, save=False)
        elif saved:
            # wallpapers/ 被清理过：如果是内置壁纸，就从自带数据里重新释放出来
            bname = builtin_wallpaper_name_of(saved)
            if bname:
                self.apply_builtin_wallpaper(bname, save=False)

    # ====================== 第三方应用（插件） ======================
    # 约定：把 .py 丢进 MiniOS\apps\，里面写 NAME / ICON / run(app) 三样东西，
    # 就会自动出现在开始菜单。不用改主程序。
    PLUGIN_DIR_NAME = "apps"
    PLUGIN_TEMPLATE = '''# -*- coding: utf-8 -*-
"""MiniOS 第三方应用模板：照着写，放进 MiniOS\\apps 目录就会出现在开始菜单"""

NAME = "示例应用"
ICON = "🧪"


def run(app):
    """打开这个应用。app 是 MiniOS 主程序，能用 app.register_window / app.toast 等"""
    import tkinter as tk
    from minios_ui import Theme

    win = app.register_window(tk.Toplevel())
    win.title(NAME)
    win.geometry("440x260")
    win.configure(bg=Theme.BG_MAIN)
    tk.Label(win, text="这是一个第三方应用 🎉", font=(UI_FONT, 16, "bold"),
             bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(pady=(36, 8))
    tk.Label(win, text="文件放在 MiniOS\\\\apps\\\\ 下，写 NAME / ICON / run(app) 就行",
             font=(UI_FONT, 10), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack()
'''

    def plugin_dir(self):
        d = os.path.join(BASE_DIR, self.PLUGIN_DIR_NAME)
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        return d

    def _scan_plugins(self):
        """扫描 apps 目录，返回可以挂到开始菜单的 (图标, 名字, 命令)"""
        found = []
        d = self.plugin_dir()
        try:
            names = sorted(os.listdir(d))
        except Exception:
            return found
        for fn in names:
            if not fn.lower().endswith(".py") or fn.startswith("_"):
                continue
            path = os.path.join(d, fn)
            try:
                spec = importlib.util.spec_from_file_location(
                    "minios_app_" + os.path.splitext(fn)[0].replace(" ", "_"), path)
                if spec is None or spec.loader is None:
                    continue
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                runner = getattr(mod, "run", None)
                if not callable(runner):
                    continue
                name = str(getattr(mod, "NAME", os.path.splitext(fn)[0]))
                icon = str(getattr(mod, "ICON", "🧩"))
                found.append((icon, name, lambda r=runner: r(self)))
            except Exception:
                continue        # 写坏了的插件就当没装，别拖垮启动
        return found

    def install_plugin(self, parent=None):
        """选一个 .py 装进 apps 目录"""
        src = filedialog.askopenfilename(
            title="选择要安装的应用文件",
            filetypes=[("Python 文件", "*.py"), ("所有文件", "*.*")],
            parent=parent or self.root)
        if not src:
            return False
        try:
            with open(src, "r", encoding="utf-8") as f:
                code = f.read()
            compile(code, src, "exec")      # 先确认不是语法错误的文件
        except Exception as e:
            messagebox.showerror("装不了", f"这个文件有问题：\n{e}", parent=parent)
            return False
        dst = os.path.join(self.plugin_dir(), os.path.basename(src))
        try:
            shutil.copyfile(src, dst)
        except Exception as e:
            messagebox.showerror("复制失败", str(e), parent=parent)
            return False
        try:
            self._build_start_menu()        # 重建菜单，新应用马上在位
        except Exception:
            pass
        self.toast(f"已安装应用：{os.path.basename(src)}", icon="🧩")
        return True

    def install_plugin_sample(self, parent=None):
        """生成一份示例应用，让人知道插件怎么写"""
        dst = os.path.join(self.plugin_dir(), "示例应用.py")
        if os.path.exists(dst):
            self.toast("示例应用已经在 apps 目录里了", icon="🧩")
        else:
            try:
                with open(dst, "w", encoding="utf-8") as f:
                    f.write(self.PLUGIN_TEMPLATE)
            except Exception as e:
                messagebox.showerror("写入失败", str(e), parent=parent)
                return
        try:
            self._build_start_menu()
        except Exception:
            pass
        self.toast("已生成示例应用，开始菜单里能看到「示例应用」", icon="🧩")

    def open_plugin_dir(self):
        try:
            path = self.plugin_dir()
            if hasattr(os, "startfile"):
                os.startfile(path)          # noqa: 只在 Windows 上有
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:
            messagebox.showerror("打不开", str(e), parent=self.root)

    # ====================== 桌面小组件 ======================
    # 桌面上能拖来拖去的小卡片：时钟 / 便签 / 磁盘 / 天气
    # 位置和开关都存在 settings.json 的 "widgets" 里，重启还原
    WIDGET_KINDS = (
        ("clock", "🕒", "时钟"),
        ("memo", "📝", "便签"),
        ("disk", "💾", "磁盘"),
        ("weather", "⛅", "天气"),
    )
    WIDGET_DEFAULT_ON = {"clock": True, "memo": False,
                         "disk": True, "weather": False}
    # x 用负数表示“从右边往左数”，这样换屏幕尺寸也不会跑出桌面
    WIDGET_DEFAULT_POS = {"clock": (-236, 70), "memo": (-236, 186),
                          "disk": (-236, 330), "weather": (-236, 432)}

    def _widget_spec(self, kind):
        """取某个小组件的配置（不存在就造一份默认的）"""
        ws = self.prefs.get("widgets")
        if not isinstance(ws, dict):
            ws = {}
            self.prefs["widgets"] = ws
        spec = ws.get(kind)
        if not isinstance(spec, dict):
            spec = {}
            ws[kind] = spec
        spec.setdefault("on", self.WIDGET_DEFAULT_ON.get(kind, False))
        x, y = self.WIDGET_DEFAULT_POS.get(kind, (-236, 80))
        spec.setdefault("x", x)
        spec.setdefault("y", y)
        if kind == "memo":
            spec.setdefault("text", "")
        return spec

    def _build_widgets(self):
        self._widget_frames = {}
        self._widget_drag = None
        self._widget_memo_save_job = None
        for kind, _icon, _name in self.WIDGET_KINDS:
            if self._widget_spec(kind).get("on"):
                self._widget_create(kind)
        self._widget_tick()
        # 窗口刚建时尺寸还不准，等布局稳定后再摆一遍位置
        self.safe_after(400, self._widget_reposition)

    def _widget_reposition(self):
        w, h = self._widget_area()
        for kind, _icon, _name in self.WIDGET_KINDS:
            card = getattr(self, "_widget_frames", {}).get(kind)
            if not self._alive(card):
                continue
            spec = self._widget_spec(kind)
            x = int(spec.get("x") or 0)
            if x < 0:
                x = w + x
            y = int(spec.get("y") or 80)
            try:
                cw, ch = card.winfo_width(), card.winfo_height()
            except Exception:
                cw, ch = 220, 120
            x = max(10, min(x, max(10, w - max(cw, 120) - 8)))
            y = max(60, min(y, max(60, h - max(ch, 60) - 8)))
            card.place(x=x, y=y)

    def _widget_area(self):
        try:
            w, h = self.bg.winfo_width(), self.bg.winfo_height()
        except Exception:
            w = h = 0
        if w < 200 or h < 120:      # 刚开始还没完成布局，先拿整个窗口的尺寸
            try:
                w, h = self.root.winfo_width(), self.root.winfo_height()
            except Exception:
                w, h = 1120, 700
        return max(w, 320), max(h, 320)

    def _widget_create(self, kind):
        if kind in self._widget_frames:
            f = self._widget_frames[kind]
            if self._alive(f):
                f.lift()
                return
        spec = self._widget_spec(kind)
        w, h = self._widget_area()
        card = tk.Frame(self.bg, bg=Theme.BG_PANEL,
                        highlightthickness=1, highlightbackground=Theme.BORDER)
        title = None
        if kind == "clock":
            card.configure(padx=16, pady=12)
            t = tk.Label(card, text="--:--", font=("Consolas", 26, "bold"),
                         bg=Theme.BG_PANEL, fg=Theme.TEXT)
            t.pack(anchor="w")
            d = tk.Label(card, text="", font=(UI_FONT, 9),
                         bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM)
            d.pack(anchor="w", pady=(2, 0))
            card._w_time, card._w_date = t, d
        elif kind == "memo":
            card.configure(padx=10, pady=8)
            title = tk.Label(card, text="📝 便签", font=(UI_FONT, 9, "bold"),
                             bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM)
            title.pack(anchor="w")
            box = tk.Text(card, width=20, height=5, bg=Theme.BG_PANEL,
                          fg=Theme.TEXT, insertbackground=Theme.TEXT,
                          relief=tk.FLAT, bd=0, wrap="word",
                          font=(UI_FONT, 10))
            box.insert("1.0", spec.get("text", ""))
            box.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
            box.bind("<KeyRelease>", lambda e: self._widget_memo_changed())
            card._w_text = box
        elif kind == "disk":
            card.configure(padx=14, pady=10)
            title = tk.Label(card, text="💾 磁盘", font=(UI_FONT, 9, "bold"),
                             bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM)
            title.pack(anchor="w")
            info = tk.Label(card, text="", font=(UI_FONT, 10),
                            bg=Theme.BG_PANEL, fg=Theme.TEXT, justify="left")
            info.pack(anchor="w", pady=(4, 0))
            card._w_info = info
        else:   # weather
            card.configure(padx=14, pady=10)
            title = tk.Label(card, text="⛅ 天气", font=(UI_FONT, 9, "bold"),
                             bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM)
            title.pack(anchor="w")
            info = tk.Label(card, text="还没取到数据\n打开天气应用会顺手更新",
                            font=(UI_FONT, 10), bg=Theme.BG_PANEL,
                            fg=Theme.TEXT_DIM, justify="left")
            info.pack(anchor="w", pady=(4, 0))
            card._w_info = info

        x = int(spec["x"])
        y = int(spec["y"])
        if x < 0:                  # 负数 = 从右边量
            x = w + x
        x = max(10, min(x, max(10, w - 240)))
        y = max(60, min(y, max(60, h - 160)))
        card.place(x=x, y=y)
        card.lift()
        self._widget_frames[kind] = card

        # 拖动：卡片自己和里面所有控件都要绑，否则拖不动
        self._widget_bind_drag(card, kind)
        card.bind("<Button-3>", lambda e, k=kind: self._widget_menu(k))
        self._widget_refresh(kind)
        return card

    def _widget_bind_drag(self, widget, kind):
        widget.bind("<ButtonPress-1>", lambda e, k=kind: self._widget_drag_start(e, k))
        widget.bind("<B1-Motion>", self._widget_drag_move)
        widget.bind("<ButtonRelease-1>", lambda e, k=kind: self._widget_drag_end(e, k))
        try:
            widget.configure(cursor="fleur")
        except Exception:
            pass
        for child in widget.winfo_children():
            # 便签的输入框要能正常选中文字，不参与拖动
            if isinstance(child, tk.Text):
                continue
            self._widget_bind_drag(child, kind)

    def _widget_drag_start(self, event, kind):
        card = self._widget_frames.get(kind)
        if not self._alive(card):
            return
        card.lift()
        self._widget_drag = (card, event.x_root - card.winfo_x(),
                             event.y_root - card.winfo_y())

    def _widget_drag_move(self, event):
        if not self._widget_drag:
            return
        card, dx, dy = self._widget_drag
        if not self._alive(card):
            return
        w, h = self._widget_area()
        x = max(0, min(event.x_root - dx, max(0, w - int(card.winfo_width()) - 4)))
        y = max(0, min(event.y_root - dy, max(0, h - int(card.winfo_height()) - 4)))
        card.place(x=x, y=y)

    def _widget_drag_end(self, event, kind):
        if not self._widget_drag:
            return
        card = self._widget_drag[0]
        self._widget_drag = None
        if not self._alive(card):
            return
        spec = self._widget_spec(kind)
        spec["x"], spec["y"] = card.winfo_x(), card.winfo_y()
        self.save_settings()

    def _widget_menu(self, kind):
        card = self._widget_frames.get(kind)
        if not self._alive(card):
            return
        m = tk.Menu(card, tearoff=0)
        name = dict((k, n) for k, _i, n in self.WIDGET_KINDS).get(kind, kind)
        m.add_command(label=f"刷新 {name}", command=lambda: self._widget_refresh(kind, force=True))
        for k2, icon2, name2 in self.WIDGET_KINDS:
            on = bool(self._widget_spec(k2).get("on"))
            m.add_command(label=f"{'✅' if on else '　'} {icon2} {name2}",
                          command=lambda kk=k2: self._widget_toggle(kk, not on))
        m.add_separator()
        m.add_command(label="🔄 全部重置位置", command=self._widget_reset_positions)
        m.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def _widget_toggle(self, kind, on):
        spec = self._widget_spec(kind)
        spec["on"] = bool(on)
        self.save_settings()
        card = self._widget_frames.get(kind)
        if on:
            self._widget_create(kind)
        else:
            if self._alive(card):
                card.destroy()
            self._widget_frames.pop(kind, None)
        self.toast(("已添加" if on else "已移除") + "小组件：" +
                   dict((k, n) for k, _i, n in self.WIDGET_KINDS).get(kind, kind),
                   icon="🧩")

    def _widget_reset_positions(self):
        for kind, _icon, _name in self.WIDGET_KINDS:
            spec = self._widget_spec(kind)
            spec["x"], spec["y"] = self.WIDGET_DEFAULT_POS.get(kind, (1000, 80))
            card = self._widget_frames.get(kind)
            if self._alive(card):
                card.place(x=spec["x"], y=spec["y"])
        self.save_settings()
        self.toast("小组件位置已重置", icon="🧩")

    def _widget_memo_changed(self):
        """便签边打边存，但别每敲一个字就写盘"""
        if self._widget_memo_save_job is not None:
            try:
                self.root.after_cancel(self._widget_memo_save_job)
            except Exception:
                pass
        self._widget_memo_save_job = self.root.after(900, self._widget_memo_save)

    def _widget_memo_save(self):
        self._widget_memo_save_job = None
        card = self._widget_frames.get("memo")
        if not self._alive(card):
            return
        text = getattr(card, "_w_text", None)
        if text is None:
            return
        try:
            self._widget_spec("memo")["text"] = text.get("1.0", "end-1c")
            self.save_settings()
        except Exception:
            pass

    def _widget_refresh(self, kind, force=False):
        card = self._widget_frames.get(kind)
        if not self._alive(card):
            return
        try:
            if kind == "clock":
                now = datetime.datetime.now()
                fmt = "%H:%M" if self.prefs.get("clock_24h", True) else "%I:%M"
                if self.prefs.get("show_seconds", False):
                    fmt += ":%S"
                t = now.strftime(fmt)
                d = f"{now.month} 月 {now.day} 日 · 周{'一二三四五六日'[now.weekday()]}"
                # 没变化就别 configure：每秒都重设一遍文字，白掉帧
                if getattr(card, "_last_clock", None) == t:
                    return
                card._last_clock = t
                card._w_time.configure(text=t)
                card._w_date.configure(text=d)
            elif kind == "disk":
                files = 0
                size = 0
                try:
                    if os.path.isdir(DISK_PATH):
                        for n in os.listdir(DISK_PATH):
                            p = os.path.join(DISK_PATH, n)
                            if os.path.isfile(p):
                                files += 1
                                size += os.path.getsize(p)
                except Exception:
                    pass
                users = 0
                try:
                    users = len(self.load_users())
                except Exception:
                    pass
                card._w_info.configure(
                    text=f"{files} 个文件 · {size / 1024:.1f} KB\n"
                         f"用户 {users} 个 · 应用 {len(self.all_apps)} 个",
                    fg=Theme.TEXT)
            elif kind == "weather":
                data = self._widget_weather_text()
                card._w_info.configure(text=data,
                                       fg=Theme.TEXT if data.startswith("📍") else Theme.TEXT_DIM)
        except Exception:
            pass

    def _widget_weather_text(self):
        """天气小组件：有缓存就读缓存，没有就提示去开天气应用"""
        try:
            path = os.path.join(DATA_DIR, "weather_cache.json")
            if not os.path.exists(path):
                return "还没取到数据\n打开天气应用会顺手更新"
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            city = d.get("city")
            if isinstance(city, dict):
                city = city.get("name") or city.get("region") or "本地"
            city = city or "本地"
            cur = d.get("data", {}).get("current", {}) or {}
            temp = cur.get("temperature_2m")
            hum = cur.get("relative_humidity_2m")
            if temp is None:
                return "还没取到数据\n打开天气应用会顺手更新"
            line = f"📍 {city}  {temp}°C"
            if hum is not None:
                line += f" · 湿度 {hum}%"
            return line
        except Exception:
            return "还没取到数据\n打开天气应用会顺手更新"

    def _widget_tick(self):
        """时钟每秒走一格；磁盘那种要读目录的，十秒才刷一次（原来每秒都读盘）"""
        try:
            self._widget_refresh("clock")
        except Exception:
            pass
        self._widget_tick_n = getattr(self, "_widget_tick_n", 0) + 1
        if self._widget_tick_n % 10 == 1:
            try:
                self._widget_refresh("disk")
            except Exception:
                pass
        try:
            self.safe_after(1000, self._widget_tick)
        except Exception:
            pass

    # ====================== 桌面宠物 ======================
    PET_FRAMES = {
        "cat": ("🐱", "😺", "😸", "😻", "🐈"),
        "dog": ("🐶", "🐕", "🦮"),
    }
    PET_KIND_NAME = {"cat": "小猫", "dog": "小柴犬"}

    def _build_pet(self):
        """桌面宠物：自己走来走去，点它会叫，右键能换品种、能喂东西"""
        self.pet_kind = self.prefs.get("pet_kind", "cat")
        if self.pet_kind not in self.PET_FRAMES:
            self.pet_kind = "cat"
        self.pet_hidden = False
        self._pet_walking = False
        self._pet_hunger = 70.0        # 0~100，饿了会自己抱怨
        self._pet_food = None          # 地上那块吃的
        start_img = self._pet_image(self.PET_FRAMES[self.pet_kind][0])
        if start_img is not None:
            self.pet_label = tk.Label(self.bg, image=start_img,
                                      bg=self.current_wallpaper,
                                      cursor="hand2", bd=0)
        else:
            self.pet_label = tk.Label(self.bg,
                                     text=self.PET_FRAMES[self.pet_kind][0],
                                     font=("Segoe UI Emoji", 26),
                                     bg=self.current_wallpaper,
                                     cursor="hand2", bd=0)
        self._pet_x, self._pet_y = self._pet_home()
        self._pet_place_now()
        self.pet_label.bind("<Button-1>", lambda e: self._pet_poke())
        self.pet_label.bind("<Button-3>", self._pet_menu)
        self._pet_dock_sync()
        self._pet_tick()

    # ---------- 宠物的位置与走动 ----------
    PET_BASE_Y = 58          # 离桌面底边的高度，正好踩在任务栏上沿
    PET_MARGIN = 24
    PET_FOOD_GAP = 56        # 吃东西时停在食物旁边这么远，别站上去穿模

    def _pet_area(self):
        """可活动区域：宽高（像素），拿不到就按默认窗口算"""
        try:
            w = self.bg.winfo_width()
            h = self.bg.winfo_height()
            if w < 200 or h < 200:
                w, h = 1100, 720
            return w, h
        except Exception:
            return 1100, 720

    def _pet_home(self):
        w, _ = self._pet_area()
        return w - 70, self.PET_BASE_Y

    def _pet_place_now(self):
        if not self._alive(getattr(self, "pet_label", None)):
            return
        try:
            # 内部坐标是从底边算的，place 的 y 是从顶边算，这里换算一下
            h = self._pet_area()[1]
            self.pet_label.place(x=self._pet_x, y=h - self._pet_y, anchor="sw")
        except Exception:
            pass

    def _pet_tick(self):
        """每隔几秒：要么原地蹦一下，要么走去别的地方"""
        if not self._alive(getattr(self, "pet_label", None)):
            return
        if getattr(self, "pet_hidden", False):
            self.safe_after(1500, self._pet_tick)
            return

        # 饿了会掉饱腹度，喂一次补一大截
        self._pet_hunger = max(0.0, self._pet_hunger - 0.6)

        try:
            still = bool(self.prefs.get("pet_still", False))
            if still and getattr(self, "_pet_walking", False):
                # 刚打开「待在原地」时，把正在走的那段路也掐掉
                self._pet_stop_walk = True
            if not self._pet_walking:
                if still:
                    # 待在原地：不挑新地方，最多轻轻蹦一下
                    if random.random() < 0.2:
                        self._pet_bounce()
                    else:
                        self._pet_place_now()
                elif random.random() < 0.75:
                    self._pet_wander()
                else:
                    self._pet_bounce()
            self._pet_talk_face()
        except Exception:
            pass

        if self._pet_hunger < 22 and random.random() < 0.35:
            self._pet_say(random.choice(["有点饿…", "喂我一口？", "肚子空空的"]))

        self.safe_after(random.randint(2600, 5200), self._pet_tick)

    def _pet_bounce(self):
        """原地蹦一下；表情只偶尔换一次，别一闪一闪的"""
        self._pet_place_now()
        self.safe_after(240, self._pet_settle)

    def _pet_talk_face(self):
        """平时那张脸：大多数时候保持不动，偶尔换一张"""
        frames = self.PET_FRAMES.get(self.pet_kind, ("🐱",))
        if random.random() < 0.3:
            self._pet_set_face(random.choice(frames))

    def _pet_settle(self):
        self._pet_place_now()

    def _pet_wander(self):
        """挑个新地方走过去，不会跑出桌面"""
        if bool(self.prefs.get("pet_still", False)):
            return          # 开了「待在原地」，任何自动化走动都不执行
        w, _ = self._pet_area()
        target = random.randint(self.PET_MARGIN, max(self.PET_MARGIN, w - 80))
        if abs(target - self._pet_x) < 60:
            target = min(w - 80, self._pet_x + random.choice([-160, 160]))
        self._pet_walk_to(target)

    def _pet_walk_to(self, target_x, on_arrive=None, force=False):
        """一步一步挪过去，带上下颠的走路感
        force=True 用于喂食：待在原地时也允许走过去吃"""
        if not force and bool(self.prefs.get("pet_still", False)):
            return
        start = self._pet_x
        w, _ = self._pet_area()
        target_x = max(self.PET_MARGIN, min(w - 60, int(target_x)))
        dist = target_x - start
        # 每步走 6px 左右，短距离也不会一步窜过去；长距离最多 60 步，慢慢挪不飘
        steps = max(1, min(60, max(1, abs(dist) // 6)))
        faces = list(self.PET_FRAMES.get(self.pet_kind, ("🐱",)))[:2]
        self._pet_walking = True
        self._pet_stop_walk = False

        def step(i=1):
            if not self._alive(getattr(self, "pet_label", None)) or getattr(self, "pet_hidden", False):
                self._pet_walking = False
                return
            if getattr(self, "_pet_stop_walk", False):
                # 走到一半被叫停（开了「待在原地」），就地站好
                self._pet_walking = False
                self._pet_y = self.PET_BASE_Y
                self._pet_place_now()
                return
            self._pet_x = int(start + dist * (i / steps))
            # 上下颠改成慢节奏每 3 帧一换、只抬 2px，之前每帧都抖一下像触电
            self._pet_y = self.PET_BASE_Y + (2 if (i % 6) < 3 else 0)
            # 走路帧大约 470ms 换一次，只在两张之间来回，看着像迈步而不是抽帧
            if len(faces) > 1 and i % 18 == 0:
                self._pet_set_face(faces[(i // 18) % len(faces)])
            self._pet_place_now()
            if i < steps:
                self.safe_after(26, lambda: step(i + 1))
                return
            self._pet_walking = False
            self._pet_y = self.PET_BASE_Y
            self._pet_place_now()
            if on_arrive:
                on_arrive()

        step()

    # ---------- 喂食 ----------
    PET_FOOD = {"cat": ("🐟", "小鱼干"), "dog": ("🦴", "骨头")}

    def _pet_feed(self, where=None):
        """往地上丢一份吃的，宠物会自己走过去吃完"""
        if getattr(self, "pet_hidden", False):
            self._pet_show()
        food, name = self.PET_FOOD.get(self.pet_kind, ("🐟", "吃的"))
        w, _ = self._pet_area()
        x = where if where is not None else max(self.PET_MARGIN,
                                                 min(w - 80, self._pet_x + random.choice([-150, 150])))
        self._pet_clear_food()
        try:
            f = tk.Label(self.bg, text=food, font=("Segoe UI Emoji", 20),
                         bg=self.current_wallpaper, bd=0)
            f.place(x=int(x), y=self._pet_area()[1] - (self.PET_BASE_Y + 2), anchor="sw")
            # 食物是后画的，默认压在宠物身上，看着像骨头插进身体里
            if self._alive(getattr(self, "pet_label", None)):
                self.pet_label.lift()
        except Exception:
            return
        self._pet_food = {"label": f, "name": name, "x": int(x)}
        self._pet_say("吃的来了！")
        # 从没挡着食物的那一侧靠近，停在旁边而不是站到食物上
        gap = self.PET_FOOD_GAP
        approach = x - gap if self._pet_x <= x else x + gap
        approach = max(self.PET_MARGIN, min(w - 60, approach))
        self._pet_walk_to(approach, on_arrive=self._pet_eat, force=True)

    def _pet_eat(self):
        rec = getattr(self, "_pet_food", None)
        if not rec:
            return
        label = rec["label"]
        if self._alive(label):
            try:
                label.destroy()
            except Exception:
                pass
        self._pet_food = None
        self._pet_hunger = min(100.0, self._pet_hunger + 28)
        self._pet_set_face("😻" if self.pet_kind == "cat" else "🐕")
        self._pet_say(f"{rec['name']}真好吃")
        self._pet_beep()
        self.safe_after(1000, self._pet_settle)

    def _pet_clear_food(self):
        rec = getattr(self, "_pet_food", None)
        if rec and self._alive(rec.get("label")):
            try:
                rec["label"].destroy()
            except Exception:
                pass
        self._pet_food = None


    def _pet_image(self, emoji):
        """宠物帧的彩色图片（48px）。没图返回 None。"""
        data = _LEGACY_PET_DATA if self._legacy_icons_on() else _PET_DATA
        b64 = data.get(emoji)
        if not b64:
            return None
        cache = getattr(self, "_pet_cache", None)
        if cache is None:
            cache = self._pet_cache = {}
        img = cache.get(emoji)
        if img is not None:
            return img
        try:
            img = tk.PhotoImage(data=b64)
        except Exception:
            return None
        cache[emoji] = img
        return img

    def _pet_set_face(self, emoji):
        """切换宠物表情：优先彩色图片，没图就退回 emoji 文本。同一张脸不重复刷。"""
        if not self._alive(getattr(self, "pet_label", None)):
            return
        if getattr(self, "_pet_face_now", None) == emoji:
            return
        self._pet_face_now = emoji
        img = self._pet_image(emoji)
        try:
            if img is not None:
                self.pet_label.config(image=img, text="")
            else:
                self.pet_label.config(image="", text=emoji,
                                      font=("Segoe UI Emoji", 26))
        except Exception:
            pass

    def _pet_poke(self):
        """点一下：换个开心表情 + 冒气泡 + 叫一声"""
        if not self._alive(getattr(self, "pet_label", None)):
            return
        cat = self.pet_kind == "cat"
        self._pet_set_face("😻" if cat else "🐕")
        self._pet_say("喵～" if cat else "汪！")
        self._pet_beep()

    def _pet_say(self, text):
        """在宠物头上冒个小气泡"""
        try:
            old = getattr(self, "_pet_bubble", None)
            if self._alive(old):
                old.destroy()
            b = tk.Label(self.bg, text=text, font=(UI_FONT, 10, "bold"),
                         bg=Theme.BG_PANEL, fg=Theme.TEXT,
                         padx=10, pady=3, bd=1, relief=tk.SOLID)
            bx = max(40, min(self._pet_x + 20, self._pet_area()[0] - 20))
            b.place(x=bx, y=self._pet_area()[1] - (self._pet_y + 52), anchor="sw")
            self._pet_bubble = b
            self.safe_after(1500, lambda w=b: self._alive(w) and w.destroy())
        except Exception:
            pass

    # ====================== 工作区快捷键 ======================
    def _ws_bind(self):
        """Ctrl+1/2/3 直接跳，Ctrl+←/→ 轮换（重排桌面时只绑一次，别叠处理器）"""
        if getattr(self, "_ws_bound", False):
            return
        self._ws_bound = True
        for i in range(1, self.WORKSPACES + 1):
            self.root.bind_all(
                f"<Control-Key-{i}>",
                lambda e, k=i: self.switch_workspace(k),
                add="+")
        self.root.bind_all("<Control-Left>",
                           lambda e: self._cycle_workspace(-1), add="+")
        self.root.bind_all("<Control-Right>",
                           lambda e: self._cycle_workspace(1), add="+")

    # ====================== 彩蛋：在桌面上敲 panda ======================
    EGG_WORD = "panda"
    EGG_EMOJI = ("🎉", "✨", "🎊", "🐼", "⭐", "💖", "🍬", "🎈")

    def _egg_bind(self):
        """键盘敲到 EGG_WORD 就整活。输入框里的输入不算（只绑一次）"""
        if getattr(self, "_egg_bound", False):
            return
        self._egg_bound = True
        self._egg_buf = ""
        self.root.bind_all("<Key>", self._egg_key, add="+")

    def _egg_key(self, event):
        try:
            cls = event.widget.winfo_class()
        except Exception:
            cls = ""
        if cls in ("Entry", "Text", "TEntry", "TCombobox", "Listbox", "Canvas"):
            self._egg_buf = ""
            return
        ch = getattr(event, "char", "") or ""
        if not ch.isprintable():
            return
        self._egg_buf = (self._egg_buf + ch.lower())[-len(self.EGG_WORD):]
        if self._egg_buf == self.EGG_WORD:
            self._egg_buf = ""
            self.egg_show()

    def egg_show(self):
        """整活：屏幕掉 emoji、宠物喊话、弹个通知"""
        self._confetti()
        try:
            self._pet_say("整活啦！🐼")
            self._pet_set_face("😻" if self.pet_kind == "cat" else "🐕")
            self._pet_beep()
        except Exception:
            pass
        try:
            self.toast("你按对了暗号：panda 🐼", icon="🎉", duration=3000)
        except Exception:
            pass

    def _confetti(self, count=60):
        """透明浮层上撒一把 emoji，掉完自动销毁"""
        if getattr(self, "_confetti_win", None) is not None:
            try:
                if self._confetti_win.winfo_exists():
                    self._confetti_win.destroy()
            except Exception:
                pass
            self._confetti_win = None
        try:
            w = self.root.winfo_width()
            h = self.root.winfo_height()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
        except Exception:
            return
        if w < 50 or h < 50:
            return
        try:
            ov = tk.Toplevel(self.root)
            ov.overrideredirect(True)
            ov.geometry(f"{w}x{h}+{rx}+{ry}")
            ov.configure(bg="#010203")
            ov.attributes("-topmost", True)
            ov.attributes("-transparentcolor", "#010203")
        except Exception:
            try:
                ov.destroy()
            except Exception:
                pass
            return
        self._confetti_win = ov
        cv = tk.Canvas(ov, bg="#010203", highlightthickness=0, bd=0)
        cv.pack(fill=tk.BOTH, expand=True)
        palette = (Theme.ACCENT, Theme.ACCENT2, Theme.GOLD, Theme.BTN_SUCCESS,
                   Theme.BTN_PURPLE, "#ff7ac6", "#ffffff")
        items = []
        for _ in range(count):
            cx = random.randint(10, max(30, w - 10))
            cy = random.randint(-h // 2, -10)
            size = random.choice((6, 8, 10, 12))
            color = random.choice(palette)
            if random.random() < 0.5:
                item = cv.create_rectangle(cx, cy, cx + size, cy + size * 0.6,
                                           fill=color, outline="")
            else:
                item = cv.create_oval(cx, cy, cx + size, cy + size,
                                      fill=color, outline="")
            items.append([item, random.randint(3, 8),
                          random.uniform(-1.2, 1.2),
                          random.randint(0, 12)])

        def step(frame=0):
            try:
                if not ov.winfo_exists():
                    return
            except Exception:
                return
            alive_items = []
            for rec in items:
                item, vy, vx, spin = rec
                if rec[3] > 0:          # 起跑前先等一下，落下来才有层次
                    rec[3] -= 1
                    alive_items.append(rec)
                    continue
                cv.move(item, vx, vy)
                coords = cv.coords(item)
                if coords and coords[1] > h + 30:
                    cv.delete(item)
                else:
                    alive_items.append(rec)
            items[:] = alive_items
            if frame < 110 and items:
                ov.after(24, lambda: step(frame + 1))
            else:
                try:
                    ov.destroy()
                except Exception:
                    pass
                self._confetti_win = None

        step()

    def _pet_beep(self):
        """叫一声：用线程播放系统音，不卡界面"""
        kind = self.pet_kind
        def play():
            try:
                import winsound
                if kind == "cat":
                    winsound.Beep(1500, 60)
                    winsound.Beep(1000, 120)
                else:
                    winsound.Beep(760, 90)
                    winsound.Beep(520, 110)
            except Exception:
                pass
        try:
            import threading
            threading.Thread(target=play, daemon=True).start()
        except Exception:
            pass

    def _pet_menu(self, event):
        """右键：喂食 / 换品种 / 让开一会儿"""
        food, fname = self.PET_FOOD.get(self.pet_kind, ("🐟", "吃的"))
        try:
            m = tk.Menu(self.root, tearoff=0, bg=Theme.BG_PANEL, fg=Theme.TEXT,
                        activebackground=Theme.BG_HOVER,
                        activeforeground=Theme.TEXT)
            m.add_command(label=f"喂一份{fname} {food}", command=self._pet_feed)
            m.add_command(label=f"饱腹度 {int(self._pet_hunger)}%", state=tk.DISABLED)
            m.add_separator()
            m.add_command(label="换成小猫 🐱", command=lambda: self._set_pet("cat"))
            m.add_command(label="换成小柴犬 🐕", command=lambda: self._set_pet("dog"))
            m.add_separator()
            var_still = getattr(self, "_pet_still_var", None)
            if var_still is None:
                var_still = tk.BooleanVar(value=bool(self.prefs.get("pet_still", False)))
                self._pet_still_var = var_still
            else:
                var_still.set(bool(self.prefs.get("pet_still", False)))
            m.add_checkbutton(label="待在原地（不乱跑）", variable=var_still,
                              command=self._pet_set_still)
            m.add_command(label="随便走走", command=self._pet_wander)
            m.add_command(label="隐藏宠物", command=self._pet_hide)
            m.add_command(label="叫它回来", command=self._pet_show)
            m.tk_popup(event.x_root, event.y_root)
        except Exception:
            pass
        finally:
            try:
                m.grab_release()
            except Exception:
                pass

    def _set_pet(self, kind):
        self.pet_kind = kind
        self.prefs["pet_kind"] = kind
        self.save_settings()
        self._pet_clear_food()
        frames = self.PET_FRAMES.get(kind, ("🐱",))
        self._pet_set_face(frames[0])
        self.toast(f"宠物换成{self.PET_KIND_NAME.get(kind, kind)}了", icon="🐾")

    def _pet_set_still(self):
        """右键菜单里的「待在原地」：只改开关，喂食照样会走过去"""
        var = getattr(self, "_pet_still_var", None)
        still = bool(var.get()) if var is not None else bool(self.prefs.get("pet_still", False))
        self.prefs["pet_still"] = still
        self.save_settings()
        self.toast("宠物会待在原地不动" if still else "宠物又开始自由活动了", icon="🐾")

    def _pet_hide(self):
        self.pet_hidden = True
        self._pet_walking = False
        self._pet_clear_food()
        if self._alive(getattr(self, "pet_label", None)):
            try:
                self.pet_label.place_forget()
            except Exception:
                pass
        self._pet_dock_sync()

    def _pet_show(self):
        if self._alive(getattr(self, "pet_label", None)):
            self._pet_x, self._pet_y = self._pet_home()
            self._pet_place_now()
        if getattr(self, "pet_hidden", False):
            self.pet_hidden = False
            self._pet_tick()
        self._pet_dock_sync()

    def _pet_toggle(self):
        """任务栏宠物窝：点一下收起/叫回"""
        if getattr(self, "pet_hidden", False):
            self._pet_show()
        else:
            self._pet_hide()

    def _pet_dock_sync(self):
        """宠物在家（🏠）还是出来玩（🐾），图标跟着变"""
        dock = getattr(self, "pet_dock", None)
        if not self._alive(dock):
            return
        try:
            if getattr(self, "pet_hidden", False):
                dock.config(text="🏠", fg=Theme.TEXT_DIM)
            else:
                dock.config(text="🐾", fg=Theme.TEXT)
        except Exception:
            pass

    @staticmethod
    def _alive(w):
        try:
            return bool(w is not None and w.winfo_exists())
        except Exception:
            return False

    # ====================== Toast 通知 ======================
    def toast(self, text, icon="✅", duration=3200):
        """右下角半透明通知：3 秒后淡出消失，新的往上叠"""
        try:
            rw, rh = self.root.winfo_width(), self.root.winfo_height()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            if rw < 300:
                rw, rh = 1280, 800
        except Exception:
            return
        try:
            f = getattr(self, "_toast_font", None)
            if f is None:
                f = self._toast_font = tkfont.Font(family="微软雅黑", size=10)
            tw = int(min(460, max(210, f.measure(str(text)) + 96)))
        except Exception:
            tw = 320
        th = 56

        live = [r for r in getattr(self, "_toasts", []) if self._alive(r.get("win"))]
        self._toasts = live
        n = len(live)
        x = rx + rw - tw - 18
        y = ry + rh - 50 - th - 14 - n * (th + 8)

        try:
            win = tk.Toplevel(self.root)
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            win.attributes("-alpha", 0.94)
            win.geometry(f"{tw}x{th}+{max(0, x)}+{max(0, y)}")
            win.configure(bg=Theme.BG_CARD)

            box = tk.Frame(win, bg=Theme.BG_CARD, highlightthickness=1,
                           highlightbackground=Theme.BORDER)
            box.pack(fill=tk.BOTH, expand=True)
            # 左边一根强调色竖条：比整圈描边更轻，也更像"系统通知"
            tk.Frame(box, bg=Theme.ACCENT, width=4).pack(side=tk.LEFT, fill=tk.Y)
            tk.Label(box, text=icon, font=("Segoe UI Emoji", 16),
                     bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=(11, 9))
            tk.Label(box, text=str(text), font=(UI_FONT, 10),
                     bg=Theme.BG_CARD, fg=Theme.TEXT,
                     anchor="w", justify="left").pack(
                side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 12))
            # 底部倒计时条：还剩多久一眼可见，比突然消失友好
            countdown = tk.Canvas(win, height=2, bg=Theme.BG_CARD,
                                  highlightthickness=0, bd=0)
            countdown.place(x=1, rely=1.0, y=-3, width=tw - 2, height=2)
            fill = countdown.create_rectangle(0, 0, 0, 2, fill=Theme.ACCENT,
                                             outline="")
        except Exception:
            return

        rec = {"win": win}
        self._toasts.append(rec)

        if self.anim_on() and anim is not None:
            anim.toast_in(win, 14)
        else:
            try:
                win.attributes("-alpha", 0.94)
            except Exception:
                pass

        # 倒计时条匀速缩短
        def tick_bar(left_ms):
            if not self._alive(win):
                return
            try:
                k = max(0.0, left_ms / float(max(1, duration)))
                countdown.coords(fill, 0, 0, (tw - 4) * k, 2)
            except Exception:
                return
            if left_ms > 0:
                win.after(90, lambda: tick_bar(left_ms - 90))

        win.after(60, lambda: tick_bar(duration))

        def fade(alpha=0.94):
            if not self._alive(win):
                return
            alpha -= 0.08
            if alpha <= 0:
                try:
                    win.destroy()
                except Exception:
                    pass
                if rec in self._toasts:
                    self._toasts.remove(rec)
                return
            try:
                win.attributes("-alpha", alpha)
            except Exception:
                pass
            win.after(60, lambda: fade(alpha))

        win.after(max(800, duration), fade)

    def notify(self, text, icon="✅"):
        """给 app_store 等模块用的通用通知入口"""
        self.toast(text, icon=icon)

    # ====================== 桌面右键菜单 ======================
    def _build_desktop_right_click(self):
        """桌面右键菜单：刷新 / 换壁纸 / 终端 / 宠物 / 设置（菜单挂在 root 上，只建一次）"""
        if getattr(self, "desktop_menu", None) is None:
            menu = tk.Menu(self.root, tearoff=0, bg=Theme.BG_PANEL, fg=Theme.TEXT,
                           activebackground=Theme.BG_HOVER,
                           activeforeground=Theme.TEXT)
            menu.add_command(label="🔄 刷新桌面", command=self._desktop_menu_refresh)
            menu.add_command(label="🎨 更换壁纸", command=self.change_wallpaper)
            menu.add_command(label="🖼 导入图片当壁纸", command=lambda: self.import_wallpaper_image(self.root))
            menu.add_separator()
            menu.add_command(label="💻 打开终端", command=self._open_terminal_stub)
            menu.add_separator()
            menu.add_command(label="🐾 宠物：收起 / 叫回", command=self._pet_toggle)
            menu.add_command(label="⚙️ 设置中心", command=self.settings)
            menu.add_command(label="🔄 检查更新", command=self.system_update)
            menu.add_command(label="📜 更新日志", command=self.changelog)
            menu.add_command(label="ℹ️ 关于 MiniOS", command=self.about)
            menu.add_command(label="📊 进程管理器", command=self.task_manager)

            def show_menu(event):
                try:
                    menu.tk_popup(event.x_root, event.y_root)
                finally:
                    menu.grab_release()

            self.desktop_menu = menu
            self._desktop_menu_show = show_menu
        # 图标容器盖住了 bg 的大部分区域，两处都绑上才点得到；
        # 缩放重排后 bg / 容器都是新的，这里重新绑一次
        for w in (self.bg, getattr(self, "bg_img", None)):
            if w is not None:
                w.bind("<Button-3>", self._desktop_menu_show)

    def _desktop_menu_refresh(self):
        """右键刷新：绕过内容指纹缓存，强制重建一遍图标"""
        self.refresh_desktop_icons(force=True)
        self.toast("桌面已刷新", icon="🔄")

    def _open_terminal_stub(self):
        """终端还没实现：给个看得见的提示，而不是 print 到控制台"""
        self.toast("终端还没做，先用记事本凑合一下", icon="💻")

    # ====================== ttk 样式 ======================
    def _setup_styles(self):
        """统一 ttk 样式：Treeview / 滚动条 / 输入框一次性调成暗色，别出现白底控件。"""
        try:
            apply_global_styles(self.root)   # v2.6 全局视觉层：一次改全系统
        except Exception:
            pass
        try:
            style = ttk.Style()
            style.theme_use("default")   # vista 主题下无法自定义背景色
            style.configure("Custom.Treeview",
                            background=Theme.BG_PANEL,
                            foreground=Theme.TEXT,
                            fieldbackground=Theme.BG_PANEL,
                            font=(UI_FONT, 10),
                            rowheight=28)
            style.configure("Custom.Treeview.Heading",
                            background=Theme.BG_CARD,
                            foreground=Theme.TEXT,
                            font=(UI_FONT, 10, "bold"))
            style.map("Custom.Treeview",
                      background=[("selected", Theme.BG_HOVER)],
                      foreground=[("selected", Theme.TEXT)])
        except Exception:
            pass

    def _desktop_signature(self):
        """桌面图标的“内容指纹”：只有它变了才需要重建。"""
        try:
            if not getattr(self, 'app_store', None):
                return ()
            desk = getattr(self.app_store, "desktop_apps", None)
            if desk is None:                 # 兼容没有桌面列表的旧商店
                desk = self.app_store.installed_apps
            order = self.prefs.get("desktop_order") or []
            return tuple(sorted(desk)) + tuple(order)
        except Exception:
            return ()

    def _wallpaper_text_color(self, bg=None):
        """桌面图标文字颜色跟着壁纸明暗走：浅壁纸配深字，深壁纸配白字"""
        # 图片壁纸没有色值，用渲染时算出的平均亮度
        if bg is None and self._wallpaper_lum is not None:
            return "#1f2937" if self._wallpaper_lum > 145 else "#ffffff"
        color = bg or self.current_wallpaper or "#1a1a2e"
        try:
            c = color.lstrip("#")
            if len(c) != 6:
                return Theme.TEXT
            r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            return "#1f2937" if lum > 145 else "#ffffff"
        except Exception:
            return Theme.TEXT

    def _clear_icon_cells(self):
        """清空桌面上的图标画布（图标直接挂在 self.bg 上，不能按子控件全清）"""
        for cell in getattr(self, "_icon_cells", []) or []:
            try:
                cell["cv"].destroy()
            except Exception:
                pass
        self._icon_cells = []
        self._icon_apps = []

    def refresh_desktop_icons(self, force=False):
        """动态刷新桌面图标（内容没变就直接返回，避免每次重建 60+ 控件卡顿）"""
        # 设置里关掉了"显示桌面图标"：直接清空，用特殊签名区分
        if not self.prefs.get("show_desktop_icons", True):
            if not force and self._desktop_sig == "__hidden__":
                return
            self._desktop_sig = "__hidden__"
            self._clear_icon_cells()
            return

        sig = self._desktop_signature()
        if not force and self._desktop_sig is not None and sig == self._desktop_sig:
            return
        self._desktop_sig = sig

        self._clear_icon_cells()

        # 合并成一个列表，按 Windows 桌面的方式平铺（不再分卡片）
        all_apps = [
            ("📁", "文件管理器", self.file_manager),
            ("📝", "记事本", self.notepad),
            ("🔢", "计算器", self.calculator),
            ("⏱", "倒计时", self.timer_tool),
            ("🌤️", "天气预报", self.weather),
            ("🕯", "守夜人协议", self.game_nightwatch),
            ("🚪", "门外人", self.game_outsider),
            ("👁", "凝视者", self.game_stalker),
            ("🏘️", "小国寡民", self.game_xiaoguo),
        ]

        # 读取 App Store 已安装的应用
        if getattr(self, 'app_store', None):
            all_apps += self.app_store.get_installed_for_desktop()

        # 系统功能
        if self.app_store:
            all_apps.append(("🛍️", "App Store", self.app_store.open))
        all_apps.append(("📊", "进程管理器", self.task_manager))
        all_apps.append(("⚙️", "设置中心", self.settings))

        # 商店里有些应用其实就是系统自带的（比如贪吃蛇），合并后按名字去重，
        # 避免同一个应用在桌面上出现两个图标
        all_apps = self._dedup_apps(all_apps)
        all_apps = self._apply_desktop_order(all_apps)

        # 行数按窗口高度算：130% 缩放时 5 行会顶到任务栏底下（最后一行被切掉），
        # 能塞几行塞几行，剩下的自动排到右边新列
        rows = ICON_ROWS
        try:
            z = self.zoom()
            pad = max(4, int(8 * z))
            cell_h = int(ICON_CELL_H * z) + 2 * pad
            h = self.root.winfo_height()
            if h <= 1:
                h = self.desktop_size()[1]
            avail = h - int(52 * z) - 2 * pad - int(32 * z)
            rows = max(1, min(ICON_ROWS, int(avail // cell_h)))
        except Exception:
            rows = ICON_ROWS
        self._create_icon_grid(self.bg, all_apps, rows=rows)

        # 强制刷新，防止界面卡住不渲染
        self.bg.update_idletasks()
        self._apply_icon_backdrops()


    # ====================== Windows 风格图标网格 ======================
    @staticmethod
    def _dedup_apps(items):
        """按应用名去重，保留先出现的那个。

        App Store 里有些条目其实就是系统自带应用（例如 game_snake 贪吃蛇），
        装过之后会往桌面/开始菜单再塞一遍，导致同一个应用出现两个图标。
        """
        seen = set()
        result = []
        for item in items:
            try:
                name = item[1]
            except Exception:
                continue
            if name in seen:
                continue
            seen.add(name)
            result.append(item)
        return result

    def _apply_desktop_order(self, apps):
        """按用户拖动后的顺序排桌面图标；没记录过的应用接在后面。"""
        order = self.prefs.get("desktop_order") or []
        if not isinstance(order, list):
            return list(apps)
        rank = {name: i for i, name in enumerate(order)}
        known = [a for a in apps if a[1] in rank]
        known.sort(key=lambda a: rank[a[1]])
        rest = [a for a in apps if a[1] not in rank]
        return known + rest

    # 窗口标题和图标库名字对不上的几个：任务栏条目靠这张表找回彩色图标
    ICON_ALIAS = {
        "任务管理器": "进程管理器",
        "Flappy Bird": "像素鸟",
        "MiniOS App Store": "App Store",
        "App Store": "App Store",
    }

    # ---------- 图标风格：新版彩色图标 / 旧版 emoji，一键切换 ----------
    def _legacy_icons_on(self):
        """True = 回到旧版 emoji 图标；False = 用新版彩色/线性图标"""
        try:
            return bool(self.prefs.get("legacy_icons", False))
        except Exception:
            return False

    def _icon_dict(self):
        """当前图标风格对应的图标库：新版 icons_data，旧版 icons_data_legacy"""
        return _LEGACY_ICON_DATA if self._legacy_icons_on() else _ICON_DATA

    def refresh_icon_style(self):
        """切换图标风格后，把能立刻刷新的地方都刷一遍（桌面/任务栏条目/开始菜单/宠物）"""
        # 缓存里存的是图片，风格变了就别再用旧图
        for attr in ("_icon_cache", "_icon_small_cache", "_icon_photo_cache",
                     "_ui_icon_cache", "_settings_glyph_cache",
                     "_settings_badge_cache", "_pet_cache"):
            try:
                getattr(self, attr, {}).clear()
            except Exception:
                pass
        try:
            self.refresh_desktop_icons(force=True)
        except Exception:
            pass
        # 任务栏窗口条目：先摘掉图片，再让同步逻辑按新风格重画
        for win, btn in list(getattr(self, "_win_btns", {}).items()):
            try:
                if not btn.winfo_exists():
                    continue
                btn.config(image="", compound="left")
                self._taskbar_sync_label(win)
            except Exception:
                pass
        try:
            if getattr(self, "menu_tree", None) is not None:
                self._populate_menu(self.all_apps)
        except Exception:
            pass
        try:
            self._pet_face_now = None
            self._pet_set_face(self.PET_FRAMES[self.pet_kind][0])
        except Exception:
            pass

    def _icon_key(self, name):
        """窗口标题 → 图标库键名；查不到就原样返回（调用方会退回 emoji）"""
        n = (name or "").strip()
        data = self._icon_dict()
        for cand in (n, n.split(" — ")[0].strip(),
                     n[7:].strip() if n.startswith("MiniOS ") else ""):
            if not cand:
                continue
            if cand in data:
                return cand
            if cand in self.ICON_ALIAS:
                return self.ICON_ALIAS[cand]
        return n

    def _icon_image(self, name):
        """取应用名对应的彩色图标（PhotoImage）。没有就返回 None，由调用方退回文本。"""
        b64 = self._icon_dict().get(name)
        if not b64:
            return None
        z = self.zoom()
        key = (name, z)
        cache = getattr(self, "_icon_cache", None)
        if cache is None:
            cache = self._icon_cache = {}
        img = cache.get(key)
        if img is not None:
            return img
        img = None
        if abs(z - 1.0) > 0.01:
            try:                              # 有 Pillow：按缩放重采样，边缘不至于糊
                import base64 as _b64
                import io as _io
                from PIL import Image as _Im, ImageTk as _ImTk
                raw = _Im.open(_io.BytesIO(_b64.b64decode(b64)))
                size = max(16, int(raw.width * z))
                img = _ImTk.PhotoImage(raw.resize((size, size), _Im.LANCZOS))
            except Exception:
                img = None
        if img is None:
            try:
                img = tk.PhotoImage(data=b64)
            except Exception:
                return None
        cache[key] = img
        return img

    # ---------- 桌面图标：一格一块 Canvas，底色/悬停/点击都画在画布上 ----------
    def _icon_small(self, name, factor=2):
        """同一张图标缩一半的小号版本（任务栏用），按 (名字, 倍数) 缓存"""
        cache = getattr(self, "_icon_small_cache", None)
        if cache is None:
            cache = self._icon_small_cache = {}
        key = (name, factor)
        if key in cache:
            return cache[key]
        big = self._icon_image(name)
        if big is None:
            return None
        small = None
        try:
            small = big.subsample(factor, factor)
        except Exception:
            small = None
        if small is None:
            # zoom≠1 时 _icon_image 返回的是 PIL.ImageTk.PhotoImage，
            # 它没有 Tk PhotoImage 的 subsample()。这里直接从原图缩，
            # 否则会掉到调用方的 emoji 兜底（Tk 8.6 只能画成黑白线条）。
            b64 = self._icon_dict().get(name)
            try:
                import base64 as _b64
                import io as _io
                from PIL import Image as _Im, ImageTk as _ImTk
                raw = _Im.open(_io.BytesIO(_b64.b64decode(b64)))
                size = max(16, int(raw.width * self.zoom() / factor))
                small = _ImTk.PhotoImage(raw.resize((size, size), _Im.LANCZOS))
            except Exception:
                small = None
        if small is None:
            try:
                small = tk.PhotoImage(data=self._icon_dict()[name]).subsample(factor, factor)
            except Exception:
                return None
        cache[key] = small
        return small

    def _ui_icon(self, name, size=24):
        """开始菜单等系统控件用的小图标（和桌面图标同一套绘制语言）。"""
        if self._legacy_icons_on():
            return None
        b64 = _UI_ICON_DATA.get(name)
        if not b64:
            return None
        cache = getattr(self, "_ui_icon_cache", None)
        if cache is None:
            cache = self._ui_icon_cache = {}
        key = (name, int(size))
        if key in cache:
            return cache[key]
        img = None
        try:
            import base64 as _b64
            import io as _io
            from PIL import Image as _Im, ImageTk as _ImTk
            raw = _Im.open(_io.BytesIO(_b64.b64decode(b64))).convert("RGBA")
            img = _ImTk.PhotoImage(raw.resize((int(size), int(size)), _Im.LANCZOS))
        except Exception:
            try:
                img = tk.PhotoImage(data=b64)
            except Exception:
                img = None
        if img is not None:
            cache[key] = img
        return img

    def _icon_photo(self, name, size=48):
        """按指定像素取应用图标（标题、卡片头部用）；没有就返回 None。"""
        b64 = self._icon_dict().get(name)
        if not b64:
            return None
        cache = getattr(self, "_icon_photo_cache", None)
        if cache is None:
            cache = self._icon_photo_cache = {}
        key = (name, int(size))
        if key in cache:
            return cache[key]
        img = None
        try:
            import base64 as _b64
            import io as _io
            from PIL import Image as _Im, ImageTk as _ImTk
            raw = _Im.open(_io.BytesIO(_b64.b64decode(b64))).convert("RGBA")
            img = _ImTk.PhotoImage(raw.resize((int(size), int(size)), _Im.LANCZOS))
        except Exception:
            try:
                base = tk.PhotoImage(data=b64)
                factor = max(1, int(round(base.width() / max(1, size))))
                img = base.subsample(factor, factor) if factor > 1 else base
            except Exception:
                img = None
        if img is not None:
            cache[key] = img
        return img

    def _settings_glyph(self, kind, color=None, size=18):
        """设置中心的分组小标：白色线稿染成分组色，透明底。"""
        if self._legacy_icons_on():
            return None
        b64 = _SETTINGS_ICONS.get(kind)
        if not b64:
            return None
        color = color or Theme.ACCENT
        cache = getattr(self, "_settings_glyph_cache", None)
        if cache is None:
            cache = self._settings_glyph_cache = {}
        key = (kind, str(color), int(size))
        if key in cache:
            return cache[key]
        img = None
        try:
            import base64 as _b64
            import io as _io
            from PIL import Image as _Im, ImageTk as _ImTk
            raw = _Im.open(_io.BytesIO(_b64.b64decode(b64))).convert("RGBA")
            # 只保留线稿的透明度，颜色整块换成分组色，白线就不会在浅色主题下发灰
            ink = _Im.new("RGBA", raw.size, color)
            ink.putalpha(raw.getchannel("A"))
            img = _ImTk.PhotoImage(ink.resize((int(size), int(size)), _Im.LANCZOS))
        except Exception:
            try:
                base = tk.PhotoImage(data=b64)
                factor = max(1, int(round(base.width() / max(1, size))))
                img = base.subsample(factor, factor) if factor > 1 else base
            except Exception:
                img = None
        if img is not None:
            cache[key] = img
        return img

    def _settings_badge(self, kind, color, size=50, alpha=46):
        """设置中心顶部的徽标：圆角色块 + 同色线稿，做大号“图标”用。"""
        if self._legacy_icons_on():
            return None
        b64 = _SETTINGS_ICONS.get(kind)
        if not b64:
            return None
        cache = getattr(self, "_settings_badge_cache", None)
        if cache is None:
            cache = self._settings_badge_cache = {}
        key = (kind, str(color), int(size), int(alpha))
        if key in cache:
            return cache[key]
        img = None
        try:
            import base64 as _b64
            import io as _io
            from PIL import Image as _Im, ImageDraw as _ID, ImageTk as _ImTk
            size = int(size)
            rgb = _Im.new("RGB", (1, 1), color).getpixel((0, 0))
            tile = _Im.new("RGBA", (size, size), (0, 0, 0, 0))
            _ID.Draw(tile).rounded_rectangle(
                (0, 0, size - 1, size - 1), radius=int(size * 0.3),
                fill=(rgb[0], rgb[1], rgb[2], int(alpha)))
            raw = _Im.open(_io.BytesIO(_b64.b64decode(b64))).convert("RGBA")
            ink = _Im.new("RGBA", raw.size, color)
            ink.putalpha(raw.getchannel("A"))
            ink = ink.resize((int(size * 0.56),) * 2, _Im.LANCZOS)
            off = (size - ink.width) // 2
            tile.alpha_composite(ink, (off, off))
            img = _ImTk.PhotoImage(tile)
        except Exception:
            img = None
        if img is not None:
            cache[key] = img
        return img

    def _icon_palette(self):
        """(底色, 悬停色, 文字色)：悬停色按壁纸明暗往白/黑调，深桌面亮一点、浅桌面暗一点"""
        if self._wallpaper_lum is not None:
            # 图片壁纸：图标格子只能是实心底（Tk 画布没真透明），
            # 那就取一个跟照片明暗接近的底色，别糊一块突兀的深蓝
            base = "#0e1016" if self._wallpaper_lum <= 145 else "#eef1f6"
        else:
            base = self.current_wallpaper or Theme.BG_MAIN
        text = self._wallpaper_text_color()
        veil = "#ffffff" if text == "#ffffff" else "#000000"
        return base, minios_ui.mix(base, veil, 0.13), text

    def _paint_icon_cell(self, cell, hot, prog=1.0):
        """把一格的悬停状态画出来。prog 是动画进度：0=完全普通，1=完全悬停"""
        try:
            cv = cell["cv"]
            base, hotc, text = self._icon_palette()
            if cell.get("bg_photo") is not None:
                # 图片壁纸：平时完全透明（底图就是壁纸本身），悬停时才浮出一块毛玻璃卡片
                glass = "#0b1220" if text == "#ffffff" else "#f8fafc"
                if hot:
                    fill = glass if prog > 0.12 else ""
                    outline = Theme.ACCENT if prog > 0.35 else ""
                else:
                    fill = ""
                    outline = Theme.ACCENT if 0.3 < prog < 0.97 else ""
            elif hot:
                fill = minios_ui.mix(base, hotc, prog)
                outline = minios_ui.mix(fill, Theme.ACCENT, prog) if prog > 0.02 else ""
            else:
                fill = minios_ui.mix(hotc, base, prog)
                outline = minios_ui.mix(base, Theme.ACCENT, 1 - prog) if prog < 0.98 else ""
            cv.itemconfigure(cell["tile"], fill=fill, outline=outline)
            lift = int(round(2 * prog)) if hot else int(round(2 * (1 - prog)))
            cx = cell.get("cx") or (cell["cv"].winfo_width() // 2) or (ICON_CELL_W // 2)
            cv.coords(cell["glyph"], cx, cell["gy"] - lift)
            cv.coords(cell["cap"], cx, cell["cy"] - lift)
            if cell.get("cap_shadow"):
                cv.coords(cell["cap_shadow"], cx + 1, cell["cy"] - lift + 1)
        except Exception:
            pass

    def _icon_hover(self, cell, on):
        def frame(p):
            self._paint_icon_cell(cell, on, p)

        try:
            minios_ui.tween(cell["cv"], 130, frame, fps=60)
        except Exception:
            self._paint_icon_cell(cell, on, 1.0)

    def _icon_press(self, cell):
        """点下去整格下沉 1px 再弹回来，手感上"按到了\""""
        cv = cell["cv"]
        try:
            cv.move("glyph", 0, 1)
            cv.move("cap", 0, 1)
            cv.move("capsh", 0, 1)

            def back():
                try:
                    cv.move("glyph", 0, -1)
                    cv.move("cap", 0, -1)
                    cv.move("capsh", 0, -1)
                except Exception:
                    pass
            cv.after(90, back)
        except Exception:
            pass

    # ---------- 桌面图标拖动排序 ----------
    def _icon_drag_begin(self, event, cell):
        cv = cell["cv"]
        cell["_drag"] = {
            "sx": event.x_root, "sy": event.y_root,
            "offx": event.x_root - cv.winfo_rootx(),
            "offy": event.y_root - cv.winfo_rooty(),
            "home": (cv.winfo_rootx(), cv.winfo_rooty(),
                     cv.winfo_width(), cv.winfo_height()),
            "moved": False,
        }
        self._paint_icon_cell(cell, False, 1.0)

    def _icon_drag_move(self, event, cell):
        d = cell.get("_drag")
        if not d:
            return
        if not d["moved"]:
            if math.hypot(event.x_root - d["sx"], event.y_root - d["sy"]) < 7:
                return
            d["moved"] = True
            cv = cell["cv"]
            try:
                cv.place_forget()          # 从网格里摘出来，跟着鼠标走
            except Exception:
                pass
            try:
                cv.delete("bgimg")        # 拖动时别把壁纸碎片一起拖走
                cell["bg_photo"] = None
                _b, _hc, _t = self._icon_palette()
                cv.configure(bg=_hc)      # 格子底色跟卡片一致，拖起来不会露出黑边框
                try:
                    # 把圆角高亮卡片撑到格子边缘，拖动时就是一张完整卡片而不是方框套圆角
                    co = cv.coords(cell["tile"])
                    if co and len(co) >= 4:
                        xs, ys = co[0::2], co[1::2]
                        x0, x1 = min(xs), max(xs)
                        y0, y1 = min(ys), max(ys)
                        if x1 > x0 and y1 > y0:
                            cv.scale(cell["tile"], (x0 + x1) / 2, (y0 + y1) / 2,
                                     (x1 - x0 + 8) / (x1 - x0), (y1 - y0 + 8) / (y1 - y0))
                except Exception:
                    pass
                self._paint_icon_cell(cell, True, 1.0)
            except Exception:
                pass
            try:
                cv.tk.call("raise", cv._w)   # Canvas.lift 是 tag_raise，不能用来抬控件
            except Exception:
                pass
        cv = cell["cv"]
        parent = cv.master
        try:
            px = event.x_root - parent.winfo_rootx() - d["offx"]
            py = event.y_root - parent.winfo_rooty() - d["offy"]
            px = max(0, min(max(0, parent.winfo_width() - cv.winfo_width()), px))
            try:
                bottom = parent.winfo_height()
                if getattr(self, "taskbar", None) is not None:
                    bottom = self.taskbar.winfo_rooty() - parent.winfo_rooty()
                bottom = max(cv.winfo_height(), bottom)
            except Exception:
                bottom = parent.winfo_height()
            py = max(0, min(max(0, bottom - cv.winfo_height()), py))
            cv.place(x=px, y=py)
        except Exception:
            pass

    def _icon_drop_index(self, cell, x_root, y_root):
        """找离松手位置最近的一格；太远就不动，避免误拖。"""
        best, best_d = None, 1e18
        for other in getattr(self, "_icon_cells", []):
            if other is cell:
                continue
            cv = other["cv"]
            try:
                cx = cv.winfo_rootx() + cv.winfo_width() / 2
                cy = cv.winfo_rooty() + cv.winfo_height() / 2
            except Exception:
                continue
            d = math.hypot(x_root - cx, y_root - cy)
            if d < best_d:
                best, best_d = other, d
        if best is None:
            return None
        limit = max(best["cv"].winfo_width(), best["cv"].winfo_height()) * 1.7
        if best_d > limit:
            return None
        return best["idx"]

    def _icon_reorder(self, cell, target_idx):
        apps = list(getattr(self, "_icon_apps", []))
        if not apps:
            return
        src = cell["idx"]
        if target_idx is None or target_idx == src:
            self.root.after(10, lambda: self.refresh_desktop_icons(force=True))
            return
        item = apps.pop(src)
        apps.insert(max(0, min(len(apps), target_idx)), item)
        self.prefs["desktop_order"] = [a[1] for a in apps]
        self.save_settings()
        # 等这次鼠标事件走完再重建，避免在控件自己的回调里把它销毁
        self.root.after(10, lambda: self.refresh_desktop_icons(force=True))

    def _icon_drag_end(self, event, cell):
        d = cell.pop("_drag", None)
        if not d:
            return
        if d["moved"]:
            home = d.get("home")
            in_home = bool(home) and (
                home[0] <= event.x_root <= home[0] + home[2]
                and home[1] <= event.y_root <= home[1] + home[3])
            target = cell["idx"] if in_home else self._icon_drop_index(
                cell, event.x_root, event.y_root)
            self._icon_reorder(cell, target)
            return
        self._icon_press(cell)
        action = cell.get("cmd")
        if action:
            try:
                action()
            except Exception as e:
                messagebox.showerror("启动失败", str(e), parent=self.root)

    def _repaint_icon_cells(self):
        """只重涂，不销毁重建控件（换壁纸、换图片壁纸时用）"""
        base, _hot, text = self._icon_palette()
        for cell in getattr(self, "_icon_cells", []):
            try:
                cell["cv"].configure(bg=base)
                if cell["glyph_kind"] == "text":
                    cell["cv"].itemconfigure(cell["glyph"], fill=text)
                cell["cv"].itemconfigure(cell["cap"], fill=text)
                if cell.get("cap_shadow"):
                    cell["cv"].itemconfigure(
                        cell["cap_shadow"],
                        fill="#000000" if text == "#ffffff" else "#ffffff")
                self._paint_icon_cell(cell, False, 1.0)
            except Exception:
                pass
        self._apply_icon_backdrops()

    def _apply_icon_backdrops(self):
        """图片壁纸下，给每个图标格子从壁纸里裁一块同位置的底图，
        看起来就像图标直接浮在壁纸上（Tk 控件没法真透明，只能这样模拟）。"""
        scaled = getattr(self, "_wallpaper_scaled", None)
        Image, ImageTk = _pil_module()
        cells = getattr(self, "_icon_cells", [])
        if scaled is None or ImageTk is None or not cells:
            for cell in cells:
                try:
                    cell["cv"].delete("bgimg")
                    cell["bg_photo"] = None
                    self._paint_icon_cell(cell, False, 1.0)
                except Exception:
                    pass
            return
        try:
            bw, bh = self.bg.winfo_width(), self.bg.winfo_height()
            bx, by = self.bg.winfo_rootx(), self.bg.winfo_rooty()
        except Exception:
            return
        for cell in cells:
            cv = cell["cv"]
            try:
                cv.delete("bgimg")
                x = cv.winfo_rootx() - bx
                y = cv.winfo_rooty() - by
                cw2, ch2 = cv.winfo_width(), cv.winfo_height()
                if cw2 <= 1 or ch2 <= 1:
                    cw2, ch2 = int(cv.cget("width")), int(cv.cget("height"))
                x0 = max(0, min(max(0, scaled.width - 1), x))
                y0 = max(0, min(max(0, scaled.height - 1), y))
                x1 = min(scaled.width, x0 + cw2)
                y1 = min(scaled.height, y0 + ch2)
                crop = scaled.crop((x0, y0, x1, y1))
                if crop.size != (cw2, ch2):
                    canvas = Image.new("RGB", (cw2, ch2), "#0e1016")
                    canvas.paste(crop, (0, 0))
                    crop = canvas
                ph = ImageTk.PhotoImage(crop)
                cv.create_image(0, 0, anchor="nw", image=ph, tags="bgimg")
                cv.tag_lower("bgimg")
                cell["bg_photo"] = ph
                self._paint_icon_cell(cell, False, 1.0)
            except Exception:
                cell["bg_photo"] = None

    def ui_scale(self):
        """设置里的「字号」倍率（小 0.9 / 标准 1.0 / 大 1.15 / 特大 1.3）"""
        try:
            v = float(self.prefs.get("ui_scale") or 1.0)
        except Exception:
            v = 1.0
        return max(0.75, min(1.6, v))

    def _create_icon_grid(self, parent, apps, rows=ICON_ROWS):
        """像 Windows 桌面那样：先从上往下填满一列，再往右边起新的一列。
        列数超过窗口宽度时，自动往每列里多塞几个，避免图标跑出屏幕。"""
        if not apps:
            return

        z = self.zoom()
        cw, ch = int(ICON_CELL_W * z), int(ICON_CELL_H * z)
        # 这一块区域横向最多能放几列
        # 图标等左、上留出原先 40px 的外边距（直接 place 在 bg 上，用坐标留白）
        _pad = max(4, int(8 * z))
        _margin = max(8, int(32 * z))
        try:
            avail_w = parent.winfo_width() - 2 * _margin
            if avail_w <= 1:                     # 布局还没算完（窗口还没 map），按默认窗口宽度估
                avail_w = int(1020 * z) - 2 * _margin
        except Exception:
            avail_w = int(1020 * z)
        max_cols = max(1, avail_w // (cw + 2 * _pad + 4))

        rows = max(1, rows or ICON_ROWS)
        if -(-len(apps) // rows) > max_cols:     # 列太多会超出右侧 → 每列多放几个
            rows = -(-len(apps) // max_cols)

        self._icon_cells = []
        self._icon_apps = list(apps)
        base, _hot, text = self._icon_palette()

        for idx, (icon, name, cmd) in enumerate(apps):
            row = idx % rows          # 先填满当前列
            col = idx // rows         # 满了才换列

            # 一格一块 Canvas：底、图标、名字都画上去，悬停只改 item 颜色，
            # 不重建控件，动画也顺（原来一格是 3 个控件）
            cell_cv = tk.Canvas(parent, width=cw, height=ch,
                                bg=base, highlightthickness=0, bd=0,
                                cursor="hand2")
            ix = _margin + _pad + col * (cw + 2 * _pad)
            iy = _margin + _pad + row * (ch + 2 * _pad)
            cell_cv.place(x=ix, y=iy)
            cell_cv._home_xy = (ix, iy)

            tile = minios_ui.draw_round_rect(
                cell_cv, 4, 4, cw - 4, ch - 4, int(12 * z),
                fill=base, outline="", tags="tile")

            img = self._icon_image(name)
            # 桌面文字用「像素」字号（负数），并且真的乘上设置里的字号倍率：
            # 原来写死 9pt，改字号时桌面上一点反应都没有
            us = self.ui_scale()
            cap_px = max(10, int(round(12 * z * us)))
            gy = int(34 * z)
            if img is not None:
                glyph = cell_cv.create_image(cw // 2, gy, image=img,
                                             tags="glyph")
                kind = "img"
                cell_cv.image = img          # 保住引用，否则图标会被回收成空白
            else:
                glyph = cell_cv.create_text(cw // 2, gy, text=icon,
                                            font=("Segoe UI Emoji", -int(round(26 * z * us))),
                                            fill=text, tags="glyph")
                kind = "text"

            cap_sh = cell_cv.create_text(
                cw // 2 + 1, int(62 * z) + 1, text=name,
                font=(UI_FONT, -cap_px),
                fill="#000000" if text == "#ffffff" else "#ffffff",
                width=cw - 8, justify="center", anchor="n", tags="capsh")
            cap = cell_cv.create_text(cw // 2, int(62 * z), text=name,
                                      font=(UI_FONT, -cap_px), fill=text,
                                      width=cw - 8, justify="center",
                                      anchor="n", tags="cap")

            cell = {"cv": cell_cv, "tile": tile, "glyph": glyph, "cap": cap,
                    "cap_shadow": cap_sh, "bg_photo": None,
                    "gy": gy, "cy": int(62 * z), "cx": cw // 2,
                    "glyph_kind": kind, "name": name, "idx": idx, "cmd": cmd}
            self._icon_cells.append(cell)

            cell_cv.bind("<Enter>", lambda e, c=cell: self._icon_hover(c, True))
            cell_cv.bind("<Leave>", lambda e, c=cell: self._icon_hover(c, False))
            cell_cv.bind("<ButtonPress-1>",
                         lambda e, c=cell: self._icon_drag_begin(e, c))
            cell_cv.bind("<B1-Motion>",
                         lambda e, c=cell: self._icon_drag_move(e, c))
            cell_cv.bind("<ButtonRelease-1>",
                         lambda e, c=cell: self._icon_drag_end(e, c))

    def _build_taskbar(self):
        self.taskbar = tk.Frame(self.bg, bg=Theme.TASKBAR,
                                height=int(50 * self.zoom()))
        self.taskbar.pack(fill=tk.X, side=tk.BOTTOM)
        self.taskbar.pack_propagate(False)
        # 任务栏顶部一条淡强调线：把栏和桌面分开，视觉上更"成品"
        top_line = tk.Canvas(self.taskbar, bg=Theme.TASKBAR, height=2,
                             highlightthickness=0)
        top_line.pack(fill=tk.X, side=tk.TOP)
        top_line.bind("<Configure>", lambda e, c=top_line: (
            c.delete("all"),
            c.create_line(0, 1, c.winfo_width(), 1, fill=Theme.ACCENT,
                          width=2, stipple="gray50")))
        if getattr(self, "_net_q", None) is None:
            self.net_init()

        # ---------- 右侧托盘：先占位，窗口条目再多也挤不走 ----------
        tray = tk.Frame(self.taskbar, bg=Theme.TASKBAR)
        tray.pack(side=tk.RIGHT, padx=10)

        self.time_label = tk.Label(tray, bg=Theme.TASKBAR, fg=Theme.TEXT,
                                   font=(UI_FONT, 10))
        self.time_label.pack(side=tk.RIGHT, padx=(2, 6))
        # 时钟图标单独一个 Label。注意别用 🕐/🕒 这一组"钟面"符号：
        # Tk 第一次给它们找字体要 450ms（实测），登录后会明显顿一下；
        # ⏰ 只要 20ms，看着也清楚。
        self.clock_icon = tk.Label(tray, text="⏰", font=("Segoe UI Emoji", 10),
                                   bg=Theme.TASKBAR, fg=Theme.ACCENT)
        self.clock_icon.pack(side=tk.RIGHT, padx=(8, 0))
        self.date_label = tk.Label(tray, bg=Theme.TASKBAR, fg=Theme.TEXT_DIM,
                                   font=(UI_FONT, 8))
        self.date_label.pack(side=tk.RIGHT, padx=(8, 0))
        self._refresh_time()

        # 锁屏按钮
        self.lock_btn = tk.Label(tray, text="🔒", font=("Segoe UI Emoji", 12),
                                 bg=Theme.TASKBAR, fg=Theme.TEXT,
                                 cursor="hand2", padx=6)
        self.lock_btn.pack(side=tk.RIGHT, padx=(6, 2))
        self.lock_btn.bind("<Button-1>", lambda e: self.lock_screen())
        self.lock_btn.bind("<Enter>",
                           lambda e: self.lock_btn.config(bg=Theme.TASKBAR_HOVER))
        self.lock_btn.bind("<Leave>",
                           lambda e: self.lock_btn.config(bg=Theme.TASKBAR))

        # 账号：先 pack 名字、再 pack 图标，右边才是"👤 名字"的顺序
        tk.Label(tray, text=self.login_user, bg=Theme.TASKBAR,
                 fg=Theme.TEXT_DIM, font=(UI_FONT, 9)).pack(side=tk.RIGHT, padx=(0, 4))
        self.user_icon = tk.Label(tray, text="👤", font=("Segoe UI Emoji", 11),
                                  bg=Theme.TASKBAR, fg=Theme.TEXT_DIM)
        self.user_icon.pack(side=tk.RIGHT, padx=(6, 0))

        # 宠物窝：宠物藏起来之后，从这里把它叫回来
        self.pet_dock = tk.Label(tray, text="🐾", font=("Segoe UI Emoji", 13),
                                 bg=Theme.TASKBAR, fg=Theme.TEXT,
                                 cursor="hand2", padx=6)
        self.pet_dock.pack(side=tk.RIGHT, padx=(2, 6))
        self.pet_dock.bind("<Button-1>", lambda e: self._pet_toggle())
        self.pet_dock.bind("<Button-3>", self._pet_menu)
        self.pet_dock.bind("<Enter>",
                           lambda e: self.pet_dock.config(bg=Theme.TASKBAR_HOVER))
        self.pet_dock.bind("<Leave>",
                           lambda e: self.pet_dock.config(bg=Theme.TASKBAR))

        # 网络状态：图标颜色就是当前网络状态，点开看延迟明细
        self.net_build_dock(tray)

        # 重启已移入开始菜单的电源菜单，托盘不再占位

        # ---------- 左侧：⬢ MiniOS 徽标本身就是开始按钮（像 Windows 只有一个入口） ----------
        # 开机卡、登录卡、任务栏三处都是同一个 ⬢，这里不再另设"开始"文字按钮
        self.start_btn = tk.Frame(self.taskbar, bg=Theme.TASKBAR, cursor="hand2")
        self.start_btn.pack(side=tk.LEFT, padx=(6, 4), pady=8)
        # 徽标直接画一个六边形：⬢ 这个字符在 Segoe UI Emoji 里会被画成一坨，
        # 自绘的边角清楚，颜色也能跟着主题走
        logo = tk.Canvas(self.start_btn, width=20, height=20, bg=Theme.TASKBAR,
                         highlightthickness=0, bd=0, cursor="hand2")
        logo.pack(side=tk.LEFT, padx=(10, 6), pady=2)
        _pts = []
        for _k in range(6):
            _a = math.radians(60 * _k - 30)
            _pts += [10 + 8.2 * math.cos(_a), 10 + 8.2 * math.sin(_a)]
        logo.create_polygon(_pts, fill=Theme.ACCENT, outline="")
        word = tk.Label(self.start_btn, text="MiniOS", font=(UI_FONT, 10, "bold"),
                        bg=Theme.TASKBAR, fg=Theme.TEXT, cursor="hand2")
        word.pack(side=tk.LEFT, padx=(0, 12))

        def _start_hover(on):
            bg = Theme.TASKBAR_HOVER if on else Theme.TASKBAR
            for w in (self.start_btn, logo, word):
                w.config(bg=bg)
            word.config(fg=Theme.ACCENT if on else Theme.TEXT)

        for w in (self.start_btn, logo, word):
            w.bind("<Button-1>", lambda e: self.toggle_start_menu())
            w.bind("<Enter>", lambda e: _start_hover(True))
            w.bind("<Leave>", lambda e: _start_hover(False))

        tk.Frame(self.taskbar, bg=Theme.BG_CARD, width=1).pack(
            side=tk.LEFT, fill=tk.Y, padx=5, pady=10)

        quick_apps = [
            ("📝", "记事本", self.notepad),
            ("🔢", "计算器", self.calculator),
            ("📁", "文件管理器", self.file_manager),
            ("🐍", "贪吃蛇", self.game_snake),
        ]
        for icon, name, cmd in quick_apps:
            # 有彩色小图标就用图片（Tk 8.6 的 emoji 只能画成单色线条，糊成一团）
            small = self._icon_small(name, 2)
            if small is not None:
                btn = tk.Button(self.taskbar, image=small, command=cmd,
                                bg=Theme.TASKBAR, activebackground=Theme.TASKBAR_HOVER,
                                relief=tk.FLAT, cursor="hand2", bd=0,
                                padx=4, pady=2)
                btn.image = small          # 保住引用
            else:
                btn = tk.Button(self.taskbar, text=icon, command=cmd,
                                font=("Segoe UI Emoji", 13),
                                bg=Theme.TASKBAR, fg=Theme.TEXT,
                                activebackground=Theme.TASKBAR_HOVER,
                                relief=tk.FLAT, cursor="hand2",
                                width=3, bd=0)
            btn.pack(side=tk.LEFT, padx=2, pady=8)
            btn.bind("<Enter>", lambda e, b=btn: b.config(bg=Theme.TASKBAR_HOVER))
            btn.bind("<Leave>", lambda e, b=btn: b.config(bg=Theme.TASKBAR))

        tk.Frame(self.taskbar, bg=Theme.BG_CARD, width=1).pack(
            side=tk.LEFT, fill=tk.Y, padx=5, pady=10)

        # 运行中的窗口条目区：弹性填满中间剩余空间，右侧托盘已经先占位
        self.win_bar = tk.Frame(self.taskbar, bg=Theme.TASKBAR)
        self.win_bar.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 4))
        self.win_bar.bind("<Configure>",
                          lambda e: self._taskbar_relayout())

        # 活动窗口指示条：压在条目下面，切换窗口时滑过去（不是硬跳）
        self._task_ind = tk.Frame(self.win_bar, bg=Theme.ACCENT, height=3)
        self._ind_x = 0.0
        self._active_win = None

        # 工作区切换：1 2 3 三个小方块，靠托盘一侧（先 pack RIGHT，会贴在托盘左边）
        self.ws_bar = tk.Frame(self.taskbar, bg=Theme.TASKBAR)
        self.ws_bar.pack(side=tk.RIGHT, padx=(2, 4))
        self._build_ws_pills()

    def _build_ws_pills(self):
        """任务栏上的工作区方块"""
        for i in range(1, self.WORKSPACES + 1):
            pill = tk.Label(self.ws_bar, text=str(i), width=2,
                            font=(UI_FONT, 9, "bold"),
                            bg=Theme.TASKBAR_HOVER, fg=Theme.TEXT_DIM,
                            cursor="hand2", bd=0, pady=1)
            pill.pack(side=tk.LEFT, padx=1)
            pill.bind("<Button-1>", lambda e, k=i: self.switch_workspace(k))
            pill.bind("<Enter>", lambda e, k=i: self._ws_pill_hover(k, True))
            pill.bind("<Leave>", lambda e, k=i: self._ws_pill_hover(k, False))
            self._ws_pills.append(pill)
        self._refresh_ws_pills()

    def _ws_pill_hover(self, n, on):
        if n == self.workspace:
            return
        try:
            pill = self._ws_pills[n - 1]
            pill.config(bg=Theme.BG_HOVER if on else Theme.TASKBAR_HOVER,
                        fg=Theme.TEXT if on else Theme.TEXT_DIM)
        except Exception:
            pass

    def _refresh_ws_pills(self):
        for i, pill in enumerate(self._ws_pills, 1):
            try:
                if i == self.workspace:
                    pill.config(bg=Theme.ACCENT, fg=Theme.BG_MAIN if hasattr(Theme, "BG_MAIN") else "#101018")
                else:
                    pill.config(bg=Theme.TASKBAR_HOVER, fg=Theme.TEXT_DIM)
            except Exception:
                pass

    # ====================== 多工作区 ======================
    def switch_workspace(self, n, silent=False):
        """切工作区：只显示同号窗口，其它先 withdraw，切回来再 deiconify"""
        try:
            n = int(n)
        except Exception:
            return
        n = max(1, min(self.WORKSPACES, n))
        if getattr(self, "_locked", False) or n == getattr(self, "workspace", 1):
            return
        self.workspace = n
        last = None
        for win in list(self._open_windows):
            try:
                if not win.winfo_exists():
                    continue
                ws = getattr(win, "_ws", 1)
                if ws == n:
                    if getattr(win, "_ws_hidden", False):
                        win._ws_hidden = False
                        win.deiconify()
                        win.lift()
                    last = win
                else:
                    if win.state() != "withdrawn":
                        win._ws_hidden = True
                        try:
                            anim.cancel_open(win)   # 动画没播完就收起来时，恢复不透明
                        except Exception:
                            pass
                        win.withdraw()
            except Exception:
                pass
        self._refresh_ws_pills()
        # 指示条：上一块的活动窗口已经不在本区，先清掉
        if getattr(self._active_win, "_ws", self.workspace) != self.workspace:
            self._active_win = None
            try:
                self._task_ind.place_forget()
            except Exception:
                pass
        self._taskbar_relayout()
        if last is not None:
            try:
                self._taskbar_active(last)
                last.focus_set()
            except Exception:
                pass
        if not silent:
            self.toast(f"工作区 {n}" + ("（空）" if last is None else ""), "⬢", 1400)

    def _cycle_workspace(self, step):
        n = getattr(self, "workspace", 1) + step
        if n > self.WORKSPACES:
            n = 1
        elif n < 1:
            n = self.WORKSPACES
        self.switch_workspace(n)
        return "break"

    # ====================== 任务栏窗口条目 ======================
    WINBAR_MAX_WIDTH = 520    # 条目区定宽，防止把右侧托盘挤出去

    @staticmethod
    def _is_icon_char(ch):
        """判断是不是 emoji 图标字符（汉字码位也很大，不能只看大小）"""
        o = ord(ch)
        return ((0x1F000 <= o <= 0x1FAFF)
                or (0x2600 <= o <= 0x27BF)
                or (0x2B00 <= o <= 0x2BFF))

    def _split_title(self, title):
        """把「📝 记事本」这类标题拆成图标和名字"""
        t = (title or "").strip()
        if t and self._is_icon_char(t[0]):
            rest = t[1:].lstrip("\ufe0f\u200d").strip()
            return t[0], rest
        return "▣", t

    def _taskbar_register(self, win):
        """窗口注册时顺手在任务栏长一个条目"""
        bar = getattr(self, "win_bar", None)
        if bar is None or win in self._win_btns:
            return
        try:
            if not bar.winfo_exists():
                return
        except Exception:
            return

        icon, name = self._split_title(win.title())
        full = name or "窗口"
        key = self._icon_key(full)          # 先用完整标题查图标，再截短文字
        label = (full[:8] + "…") if len(full) > 8 else full
        # 有彩色图标就用小图 + 名字（按钮里的 emoji 会被画成方框，很丑）
        small = self._icon_small(key, 3)
        if small is not None:
            btn = tk.Button(bar, text=label, image=small, compound="left",
                            font=(UI_FONT, 9),
                            bg=Theme.TASKBAR_HOVER, fg=Theme.TEXT,
                            activebackground=Theme.BG_HOVER,
                            activeforeground=Theme.TEXT,
                            relief=tk.FLAT, bd=0, cursor="hand2",
                            padx=6, pady=2)
            btn.image = small
        else:
            btn = tk.Button(bar, text=f"{icon} {label}",
                            font=(UI_FONT, 9),
                            bg=Theme.TASKBAR_HOVER, fg=Theme.TEXT,
                            activebackground=Theme.BG_HOVER,
                            activeforeground=Theme.TEXT,
                            relief=tk.FLAT, bd=0, cursor="hand2",
                            padx=8, pady=2)
        btn.pack_forget()
        _z = self.zoom()
        btn.place(x=0, y=int(9 * _z), width=int(100 * _z), height=int(30 * _z))
        btn.bind("<Button-1>", lambda e, w=win: self._taskbar_toggle(w))
        self._win_btns[win] = btn
        # 窗口拿到焦点 → 底下那条指示滑过去
        try:
            win.bind("<FocusIn>", lambda e, w=win: self._taskbar_active(w), add="+")
            btn.bind("<Button-1>", lambda e, w=win: self._taskbar_active(w), add="+")
        except Exception:
            pass
        self._taskbar_relayout()
        # register_window 通常比 win.title() 早执行，标题这时还是窗口默认值，
        # 所以稍后补一次，把真正的标题读回来
        for delay in (60, 500):
            try:
                win.after(delay, lambda w=win: self._taskbar_sync_label(w))
            except Exception:
                pass
        # Destroy 会向所有子控件冒泡，必须确认是窗口本身
        win.bind("<Destroy>",
                 lambda e, w=win: self._taskbar_unregister(w)
                 if e.widget is w else None, add="+")

    def _taskbar_sync_label(self, win):
        """把窗口当前标题同步到任务栏条目上"""
        btn = self._win_btns.get(win)
        if btn is None:
            return
        try:
            if not win.winfo_exists() or not btn.winfo_exists():
                return
            icon, name = self._split_title(win.title())
            if not name or name == SYS_NAME:
                name = "窗口"
            full = name
            key = self._icon_key(full)
            label = (full[:8] + "…") if len(full) > 8 else full
            # 窗口刚注册时标题还是 "MiniOS Lite v3.1"，那时查不到图标；
            # 标题补回来之后，顺手把小图标也补上。
            # 注意：Tk 按钮的 image 选项默认是空字符串（不是 None），
            # 判断必须用「空不空」，否则永远不会走到补图这一步，
            # 任务栏里就只剩下单色的 emoji 线框图标。
            has_img = bool(str(btn.cget("image") or ""))
            btn.config(text=label if has_img else f"{icon} {label}")
            if not has_img:
                small = self._icon_small(key, 3)
                if small is not None:
                    btn.config(image=small, compound="left", text=label)
                    btn.image = small
        except Exception:
            pass

    def _taskbar_active(self, win):
        """把"当前是哪个窗口"落到指示条上：宽度从 0 长出来、位置滑过去"""
        btn = self._win_btns.get(win)
        if btn is None or not getattr(self, "_task_ind", None):
            return
        if getattr(win, "_ws", 1) != self.workspace:
            return
        try:
            if not btn.winfo_exists() or not btn.winfo_ismapped():
                return
            self._active_win = win
            for w, b in self._win_btns.items():
                try:
                    if b.winfo_exists():
                        b.config(fg=Theme.TEXT if w is win else Theme.TEXT_DIM)
                except Exception:
                    pass
            tx = btn.winfo_x() + 8
            tw = max(8, btn.winfo_width() - 16)
            x0 = self._ind_x
            self._ind_x = tx

            def frame(p):
                try:
                    self._task_ind.place(x=x0 + (tx - x0) * p,
                                         y=int(37 * self.zoom()),
                                         width=max(4, tw * p),
                                         height=max(2, int(3 * self.zoom())))
                except Exception:
                    pass

            minios_ui.tween(self.win_bar, 170, frame, fps=60)
        except Exception:
            pass

    def _taskbar_relayout(self):
        """按条目数量均分宽度：少了宽一点，多了自动缩窄"""
        bar = getattr(self, "win_bar", None)
        if bar is None:
            return
        try:
            if not bar.winfo_exists():
                return
        except Exception:
            return
        btns = []
        for w, b in self._win_btns.items():
            if getattr(w, "_ws", 1) == self.workspace:
                btns.append(b)
            else:
                try:
                    b.place_forget()      # 别的工作区的条目先藏起来
                except Exception:
                    pass
        if not btns:
            try:
                self._task_ind.place_forget()
            except Exception:
                pass
            return
        n = len(btns)
        # 用条目区实际可用宽度来排；布局还没算出来时用上限兜底
        try:
            maxw = bar.winfo_width()
        except Exception:
            maxw = 0
        if maxw <= 1:
            maxw = self.WINBAR_MAX_WIDTH
        w = max(48, min(112, maxw // n))
        capacity = max(1, maxw // w)
        # 条目放不下时优先保留最近打开的窗口
        shown = btns[-capacity:]
        hidden = btns[:-capacity] if n > capacity else []
        for b in hidden:
            try:
                b.place_forget()
            except Exception:
                pass
        for i, b in enumerate(shown):
            try:
                if not b.winfo_exists():
                    continue
                _z = self.zoom()
                b.place(x=i * w + 2, y=int(9 * _z), width=w - 4,
                        height=int(30 * _z))
            except Exception:
                pass
        # 排完版把指示条重新贴到活动窗口下面（不播动画，直接对齐）
        act = getattr(self, "_active_win", None)
        ind = getattr(self, "_task_ind", None)
        if ind is not None and act in self._win_btns and getattr(act, "_ws", 1) == self.workspace:
            b = self._win_btns[act]
            try:
                if b.winfo_ismapped():
                    self._ind_x = b.winfo_x() + 8
                    ind.place(x=self._ind_x, y=int(37 * self.zoom()),
                              width=max(8, b.winfo_width() - 16),
                              height=max(2, int(3 * self.zoom())))
                    ind.lift()
                else:
                    ind.place_forget()
            except Exception:
                pass

    def _taskbar_unregister(self, win):
        btn = self._win_btns.pop(win, None)
        if btn is not None:
            try:
                btn.destroy()
            except Exception:
                pass
        if getattr(self, "_active_win", None) is win:
            self._active_win = None
            try:
                self._task_ind.place_forget()
            except Exception:
                pass
        self._taskbar_relayout()

    def _taskbar_toggle(self, win):
        """点条目：隐藏着的叫回来，显示着的收起来"""
        btn = self._win_btns.get(win)
        try:
            if not win.winfo_exists():
                self._taskbar_unregister(win)
                return
            # 属于别的工作区：先整块切过去（那边该恢复的都会恢复），再把它顶到前面
            if getattr(win, "_ws", 1) != self.workspace:
                self.switch_workspace(getattr(win, "_ws", 1), silent=True)
                win._ws_hidden = False
                if win.state() == "withdrawn":
                    win.deiconify()
                win.lift()
                self._taskbar_active(win)
                return
            if win.state() == "withdrawn":
                win._ws_hidden = False
                win.deiconify()
                try:
                    win.lift()
                except Exception:
                    pass
                if btn is not None:
                    btn.config(bg=Theme.TASKBAR_HOVER)
                self._taskbar_active(win)
            else:
                win.withdraw()
                win._ws_hidden = False      # 用户自己收起的，换工作区回来时别自动弹
                if btn is not None:
                    btn.config(bg=Theme.BG_PANEL)
                if getattr(self, "_active_win", None) is win:
                    self._active_win = None
                    self._task_ind.place_forget()
        except Exception:
            self._taskbar_unregister(win)

    # ====================== 锁屏 ======================
    def lock_screen(self):
        """锁屏：收起所有窗口，盖一层全屏解锁界面"""
        if getattr(self, "_locked", False):
            return
        self._locked = True
        self._lock_hidden = []
        for w in list(self._open_windows):
            try:
                if w.winfo_exists() and w.state() != "withdrawn":
                    w.withdraw()
                    self._lock_hidden.append(w)
            except Exception:
                pass

        # 锁屏层直接嵌在 MiniOS 桌面里，不是独立窗口：
        # 独立窗口能拖到旁边、能跟着主窗口最小化跑掉，等于没锁
        lock = tk.Frame(self.bg, bg=Theme.BG_MAIN)
        lock.place(x=0, y=0, relwidth=1, relheight=1)
        try:
            lock.lift()
        except Exception:
            pass
        self._lock_frame = lock

        center = tk.Frame(lock, bg=Theme.BG_MAIN)
        center.place(relx=0.5, rely=0.45, anchor="center")

        clock = tk.Label(center, text="", font=("Segoe UI", 54, "bold"),
                         bg=Theme.BG_MAIN, fg=Theme.TEXT)
        clock.pack()
        date_lbl = tk.Label(center, text="", font=(UI_FONT, 13),
                            bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM)
        date_lbl.pack(pady=(0, 26))

        tk.Label(center, text=f"🔒 已锁定　　用户：{self.login_user or '未知'}",
                 font=(UI_FONT, 12), bg=Theme.BG_MAIN,
                 fg=Theme.ACCENT).pack(pady=(0, 12))

        pwd_frame = tk.Frame(center, bg=Theme.BG_MAIN)
        pwd_frame.pack()
        pwd_in = tk.Entry(pwd_frame, show="*", font=(UI_FONT, 13),
                          width=18, bg=Theme.BG_CARD, fg=Theme.TEXT,
                          insertbackground=Theme.ACCENT,
                          relief=tk.FLAT, bd=0)
        pwd_in.pack(side=tk.LEFT, ipady=6, padx=(0, 8))
        unlock_btn = tk.Button(pwd_frame, text="解锁",
                               font=(UI_FONT, 11, "bold"),
                               bg=Theme.BTN_PRIMARY, fg="#ffffff",
                               activebackground=Theme.BG_HOVER,
                               activeforeground=Theme.TEXT,
                               relief=tk.FLAT, bd=0, cursor="hand2",
                               padx=16, pady=4)
        unlock_btn.pack(side=tk.LEFT)

        tip = tk.Label(center, text="输入登录密码后按回车", font=(UI_FONT, 9),
                       bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM)
        tip.pack(pady=(10, 0))

        week_cn = "一二三四五六日"

        def tick():
            try:
                if not lock.winfo_exists():
                    return
                now = datetime.datetime.now()
                clock.config(text=now.strftime("%H:%M"))
                date_lbl.config(
                    text=f"{now.year}年{now.month:02d}月{now.day:02d}日  "
                         f"星期{week_cn[now.weekday()]}")
                lock.after(1000, tick)
            except Exception:
                pass

        def do_unlock():
            self._locked = False
            try:
                lock.place_forget()
                lock.destroy()
            except Exception:
                pass
            self._lock_frame = None
            for w in self._lock_hidden:
                try:
                    if w.winfo_exists():
                        w.deiconify()
                except Exception:
                    pass
            self._lock_hidden = []
            try:
                self.toast("🔓 已解锁")
            except Exception:
                pass

        def unlock(event=None):
            pwd = pwd_in.get().strip()
            users = self.load_users()
            ok = False
            if self.login_user and users.get(self.login_user) == pwd:
                ok = True
            elif not self.login_user:
                for u, p in users.items():
                    if p == pwd:
                        self.login_user = u
                        ok = True
                        break
            if ok:
                do_unlock()
            else:
                tip.config(text="✗ 密码错误，请重试", fg=Theme.ACCENT2)
                pwd_in.delete(0, "end")
                pwd_in.focus_set()

        pwd_in.bind("<Return>", unlock)
        unlock_btn.config(command=unlock)
        tick()
        try:
            lock.update_idletasks()
            pwd_in.focus_force()
        except Exception:
            pass

    # ====================== 系统重启 ======================
    def system_restart(self):
        """重启 MiniOS：关闭所有窗口，用当前解释器重新拉起本脚本。"""
        if not messagebox.askyesno("重启 MiniOS",
                                   "确定要重启系统吗？\n当前打开的所有窗口会被关闭。"):
            return

        try:
            self.cancel_all_after()
            self.close_all_windows()
        except Exception:
            pass

        try:
            script = os.path.abspath(__file__)
            subprocess.Popen([sys.executable, script], cwd=os.path.dirname(script))
        except Exception as e:
            messagebox.showerror("重启失败", f"无法重新启动进程：{e}")
            return

        try:
            self.root.destroy()
        except Exception:
            pass

    # ====================== 开始菜单 ======================
    def _ensure_start_menu(self):
        """确保开始菜单存在（建得慢，所以只建一次，之后复用）"""
        try:
            sm = getattr(self, "start_menu", None)
            if getattr(self, "_start_menu_ready", False) and sm is not None \
                    and sm.winfo_exists():
                return sm
        except Exception:
            pass
        self._build_start_menu()
        self._start_menu_ready = True
        return self.start_menu

    def _build_start_menu(self):
        if self.start_menu and self.start_menu.winfo_exists():
            try: self.start_menu.destroy()
            except: pass

        self.start_menu = tk.Toplevel(self.root)
        self.start_menu.title("开始菜单")
        _z = self.zoom()
        self.start_menu.geometry(f"{int(320 * _z)}x{int(500 * _z)}")
        self.start_menu.configure(bg=Theme.START_BG)
        self.start_menu.overrideredirect(True)
        self.start_menu.withdraw()
        self.start_menu.resizable(False, False)
        self.start_menu.protocol("WM_DELETE_WINDOW", self.hide_start_menu)
        try:
            accent_bar(self.start_menu, height=3)      # 跟其他窗口一样的顶部强调线
        except Exception:
            pass

        user_frame = tk.Frame(self.start_menu, bg=Theme.BG_CARD, height=60)
        user_frame.pack(fill=tk.X)
        user_frame.pack_propagate(False)
        user_img = self._ui_icon("user", 30)
        if user_img is not None:
            user_lbl = tk.Label(user_frame, image=user_img, bg=Theme.BG_CARD)
            user_lbl.image = user_img
        else:
            user_lbl = tk.Label(user_frame, text="👤", font=("Segoe UI Emoji", 20),
                                bg=Theme.BG_CARD, fg=Theme.ACCENT)
        user_lbl.pack(side=tk.LEFT, padx=15)
        tk.Label(user_frame, text=self.login_user, font=(UI_FONT, 13, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, pady=18)

        search_frame = tk.Frame(self.start_menu, bg=Theme.START_BG)
        search_frame.pack(fill=tk.X, padx=10, pady=8)

        search_box = tk.Frame(search_frame, bg=Theme.BG_CARD,
                              highlightbackground=Theme.BG_HOVER,
                              highlightthickness=1)
        search_box.pack(fill=tk.X)
        search_img = self._ui_icon("search", 20)
        if search_img is not None:
            search_lbl = tk.Label(search_box, image=search_img, bg=Theme.BG_CARD)
            search_lbl.image = search_img
            search_lbl.pack(side=tk.LEFT, padx=8, pady=6)
        else:
            tk.Label(search_box, text="🔍", bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                     font=("Segoe UI Emoji", 11)).pack(side=tk.LEFT, padx=8, pady=6)
        self.search_entry = tk.Entry(search_box, font=(UI_FONT, 10),
                                      bg=Theme.BG_CARD, fg=Theme.TEXT,
                                      insertbackground=Theme.ACCENT,
                                      relief=tk.FLAT, bd=0)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True,
                                padx=(0, 8), pady=6)
        self.search_entry.bind("<KeyRelease>", self._filter_menu)

        # 搜索框聚焦时描边从灰蓝渐变到强调色，视线一眼落到输入框上
        def _glow(on):
            cold, hot = Theme.BG_HOVER, Theme.ACCENT

            def frame(p):
                c = minios_ui.mix(cold, hot, p) if on else minios_ui.mix(hot, cold, p)
                try:
                    search_box.config(highlightbackground=c, highlightcolor=c)
                except Exception:
                    pass

            minios_ui.tween(search_box, 180, frame)

        self.search_entry.bind("<FocusIn>", lambda e: _glow(True))
        self.search_entry.bind("<FocusOut>", lambda e: _glow(False))

        list_frame = tk.Frame(self.start_menu, bg=Theme.START_BG)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 开始菜单底部常驻一行版本号 + 当前用户，省得每次都要翻设置才知道跑的是哪一版
        foot = tk.Frame(self.start_menu, bg=Theme.START_BG)
        foot.pack(side=tk.BOTTOM, fill=tk.X, padx=12, pady=(0, 8))
        tk.Label(foot, text=SYS_NAME.replace("MiniOS Lite ", ""), font=(UI_FONT, 9),
                 bg=Theme.START_BG, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        self.menu_ver_label = tk.Label(foot, text="右键桌面图标可卸载", font=(UI_FONT, 9),
                                       bg=Theme.START_BG, fg=Theme.TEXT_DIM)
        self.menu_ver_label.pack(side=tk.RIGHT)

        # 开始菜单改成带图标的列表。旧版是 Listbox + emoji 文本前缀，
        # emoji 在 Tk 8.6 里只有单色轮廓；现在用和桌面同源的彩色 PNG。
        style = ttk.Style(self.start_menu)
        style.configure(
            "MiniOSStart.Treeview",
            background=Theme.START_BG, fieldbackground=Theme.START_BG,
            foreground=Theme.TEXT, borderwidth=0, relief="flat",
            rowheight=max(28, int(32 * _z)), font=(UI_FONT, 10),
        )
        style.map(
            "MiniOSStart.Treeview",
            background=[("selected", Theme.START_HOVER)],
            foreground=[("selected", Theme.TEXT)],
        )
        self.menu_tree = ttk.Treeview(
            list_frame, show="tree", selectmode="browse",
            style="MiniOSStart.Treeview",
        )
        self.menu_tree.column("#0", width=max(250, int(285 * _z)), stretch=True)
        menu_scroll = ttk.Scrollbar(list_frame, orient="vertical",
                                    command=self.menu_tree.yview)
        self.menu_tree.configure(yscrollcommand=menu_scroll.set)
        self.menu_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        menu_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.menu_tree.bind("<ButtonRelease-1>", self._on_menu_select)
        self.menu_tree.bind("<Return>", self._on_menu_select)
        self._menu_item_map = {}
        self._menu_images = []

        # ==========================================
        # 1. 重置列表（防止重复添加）
        self.all_apps = [
            ("📁", "文件管理器", self.file_manager),
            ("📝", "记事本", self.notepad),
            ("🔢", "计算器", self.calculator),
            ("⏱", "倒计时", self.timer_tool),
            ("🖌", "画图", self.paint_tool),
            ("🟥", "RGB调色盘", self.rgb_color_picker),
            ("🕒", "数字时钟", self.clock_widget),
            ("🎲", "随机抽签", self.random_draw),
            ("🔢", "猜数字", self.game_guess),
            ("🐍", "贪吃蛇", self.game_snake),
            ("⚫", "五子棋", self.game_gobang),
            ("💣", "扫雷", self.game_mine),
            ("🕯", "守夜人协议", self.game_nightwatch),
            ("🚪", "门外人", self.game_outsider),
            ("👁", "凝视者", self.game_stalker),
            ("🏘️", "小国寡民", self.game_xiaoguo),
            ("🎨", "更换壁纸", self.change_wallpaper),
            ("🌤️", "天气预报", self.weather),
            ("🌐", "网络状态", self.net_panel_window),
            ("💻", "Python 编辑器", self.pyeditor),
            ("🛡️", "MiniOS Defender", self.defender),
            ("📜", "更新日志", self.changelog),
            ("🌐", "浏览器", self.browser),
            ("ℹ️", "关于 MiniOS", self.about),
        ]

        # 2. 动态加入已安装的第三方应用（如果你刚才截图里的代码在这，那就把它留下，但一定要加上 try-except）
        if getattr(self, 'app_store', None):
            try:
                for icon, name, cmd in self.app_store.get_installed_for_desktop():
                    self.all_apps.append((icon, name, cmd))
            except Exception:
                pass # 忽略报错，保证菜单能打开

        # 3. 永远保底 App Store 入口
        if getattr(self, 'app_store', None):
            self.all_apps.append(("🛍️", "App Store", self.app_store.open))

        # 4. 商店里装的内置应用（如贪吃蛇）会和上面本来就有的条目重名，去重一下
        self.all_apps += self._scan_plugins()
        self.all_apps = self._dedup_apps(self.all_apps)

        self.menu_filtered = list(self.all_apps)
        self._populate_menu(self.all_apps)

        bottom_frame = tk.Frame(self.start_menu, bg=Theme.START_BG, height=45)
        bottom_frame.pack(fill=tk.X, side=tk.BOTTOM)
        bottom_frame.pack_propagate(False)
        tk.Frame(bottom_frame, bg=Theme.BG_CARD, height=1).pack(fill=tk.X)

        power_img = self._ui_icon("power", 16)
        if power_img is not None:
            self.power_btn = tk.Button(
                bottom_frame, text=" 电源", image=power_img, compound="left",
                command=self._popup_power_menu,
                font=(UI_FONT, 10, "bold"), bg=Theme.START_BG, fg=Theme.BTN_DANGER,
                activebackground=Theme.BG_HOVER, relief=tk.FLAT, cursor="hand2",
                bd=0, padx=12,
            )
            self.power_btn.image = power_img
        else:
            self.power_btn = tk.Button(
                bottom_frame, text="⏻ 电源", command=self._popup_power_menu,
                font=(UI_FONT, 10, "bold"), bg=Theme.START_BG, fg=Theme.BTN_DANGER,
                activebackground=Theme.BG_HOVER, relief=tk.FLAT, cursor="hand2",
                bd=0, padx=15,
            )
        self.power_btn.pack(side=tk.RIGHT, pady=6)
        self.power_btn.bind("<Enter>", lambda e: self.power_btn.config(bg=Theme.BG_HOVER))
        self.power_btn.bind("<Leave>", lambda e: self.power_btn.config(bg=Theme.START_BG))

        # 底栏别写死 45：「界面字体」调大后按钮会变高，写死就会被裁成一条缝，
        # 看起来像「电源」按钮被挤没了。按按钮真实请求高度撑开。
        try:
            bottom_frame.update_idletasks()
            need_bh = self.power_btn.winfo_reqheight() + 12
            if need_bh > 45:
                bottom_frame.configure(height=need_bh)
        except Exception:
            pass

        self.start_menu_open = False

        # 开始菜单的固定高度是 500 * 缩放；字体放大后内容（用户条 / 搜索框 / 列表 / 底栏）
        # 一超，最后 pack 的底栏和「电源」就会被挤扁。这里把窗口高度撑到装得下全部内容。
        try:
            self.start_menu.geometry("")       # 先撤掉写死的尺寸，问真实的请求高度
            self.start_menu.update_idletasks()
            need_h = self.start_menu.winfo_reqheight()
            if need_h > int(500 * _z):
                self.start_menu.geometry(f"{int(320 * _z)}x{need_h}")
        except Exception:
            pass

    def _populate_menu(self, apps):
        self.menu_tree.delete(*self.menu_tree.get_children())
        self.menu_filtered = list(apps)
        self._menu_item_map = {}
        self._menu_images = []
        for idx, (icon, name, _cmd) in enumerate(apps):
            img = self._icon_small(name, 2)
            # Treeview 的 image 参数不能直接吃 None，用空字符串回退到 emoji 文本
            iid = self.menu_tree.insert(
                "", "end",
                text=f"  {name}" if img is not None else f"  {icon}  {name}",
                image=img if img is not None else "",
                values=(name,),
            )
            self._menu_item_map[iid] = idx
            if img is not None:
                self._menu_images.append(img)
        children = self.menu_tree.get_children()
        if children:
            self.menu_tree.selection_set(children[0])
            self.menu_tree.focus(children[0])

    def _filter_menu(self, event=None):
        keyword = self.search_entry.get().strip().lower()
        if not keyword:
            self._populate_menu(self.all_apps)
            return
        scored = []
        for idx, (icon, name, cmd) in enumerate(self.all_apps):
            score = self._search_score(keyword, name)
            if score:
                scored.append((-score, idx, (icon, name, cmd)))
        scored.sort()
        self._populate_menu([item for _, _, item in scored])

    # 搜索不是"名字匹配器"：名字 / 拼音首字母 / 功能词都算命中
    APP_ALIAS = {
        "文件管理器": ["文件", "文件夹", "资源管理器", "我的电脑", "wjglq", "file", "explorer", "explorer.exe"],
        "记事本": ["记事", "写字", "文本", "笔记", "txt", "note", "bj", "写东西"],
        "计算器": ["计算", "算数", "算术", "加减", "jsq", "calc", "算"],
        "倒计时": ["倒计", "计时", "秒表", "番茄", "djs", "timer"],
        "画图": ["画图", "画画", "绘图", "涂鸦", "ht", "paint", "画笔"],
        "RGB调色盘": ["调色", "颜色", "取色", "rgb", "tsd", "color"],
        "数字时钟": ["时钟", "表", "时间", "szz", "clock"],
        "随机抽签": ["抽签", "抽奖", "随机", "cq", "rand"],
        "猜数字": ["猜数", "猜", "游戏", "好玩", "娱乐", "cs", "guess"],
        "贪吃蛇": ["蛇", "贪吃", "游戏", "好玩", "娱乐", "tcs", "snake"],
        "五子棋": ["五子", "棋", "下棋", "游戏", "好玩", "娱乐", "wzq", "gomoku"],
        "扫雷": ["扫雷", "雷", "游戏", "好玩", "娱乐", "sl", "mine"],
        "守夜人协议": ["守夜", "守夜人", "规则", "怪谈", "恐怖", "解谜", "剧情", "syr", "nightwatch"],
        "门外人": ["门外", "门外人", "敲门", "山魈", "怪谈", "恐怖", "解谜", "mwr", "outsider"],
        "凝视者": ["凝视", "凝视者", "盯着", "理智", "san", "药水", "恐怖", "潜行", "nz", "stalker", "stare"],
        "小国寡民": ["小国", "寡民", "建国", "国家", "村庄", "种田", "经营", "建造", "模拟", "xiaoguo", "xgm", "village", "city"],
        "更换壁纸": ["壁纸", "背景", "换背景", "桌面", "bz", "wallpaper"],
        "天气预报": ["天气", "气温", "下雨", "温度", "tq", "weather"],
        "网络状态": ["网络", "网速", "延迟", "wifi", "wl", "net"],
        "Python 编辑器": ["代码", "写代码", "编程", "py", "python", "编辑器", "ide"],
        "MiniOS Defender": ["安全", "防护", "杀毒", "病毒", "defender", "aq"],
        "更新日志": ["更新", "日志", "版本", "changelog", "gx"],
        "浏览器": ["浏览", "上网", "网页", "browser", "llq", "web"],
        "关于 MiniOS": ["关于", "系统信息", "版本", "about", "gy"],
        "App Store": ["商店", "应用", "安装", "store", "sd"],
        "设置中心": ["设置", "配置", "选项", "settings", "sz"],
        "进程管理器": ["进程", "任务管理", "cpu", "内存", "jc", "task"],
    }

    @classmethod
    def _search_score(cls, keyword, name):
        """3 = 名字直接命中；2 = 别名命中；1 = 名字里字按顺序散落命中（模糊）"""
        n = name.lower()
        if keyword in n:
            return 3
        for kw in cls.APP_ALIAS.get(name, ()):
            if keyword in kw.lower():
                return 2
        it = iter(n)
        if all(ch in it for ch in keyword):
            return 1
        return 0

    def _on_menu_select(self, event=None):
        sel = self.menu_tree.selection()
        if not sel:
            iid = self.menu_tree.focus()
            if not iid:
                return
        else:
            iid = sel[0]
        idx = self._menu_item_map.get(iid)
        if idx is None or idx >= len(self.menu_filtered):
            return
        _, _, cmd = self.menu_filtered[idx]
        self.hide_start_menu()
        self.root.after(80, cmd)

    # ====================== 电源二级菜单 ======================
    def _popup_power_menu(self):
        """点「电源」后向上弹出一小条：关机 / 锁屏 / 重启；再点一次收起"""
        if getattr(self, "_power_menu", None) is not None:
            self._close_power_menu()
            return

        w, row_h, pad = 176, 44, 6
        h = row_h * 3 + pad * 2
        try:
            ax = self.power_btn.winfo_rootx() + self.power_btn.winfo_width() - w
            ay = self.power_btn.winfo_rooty() - h - 4
        except Exception:
            ax = self.root.winfo_x() + 100
            ay = self.root.winfo_y() + self.root.winfo_height() - 220

        m = tk.Toplevel(self.root)
        m.overrideredirect(True)
        m.configure(bg=Theme.BG_CARD)
        m.geometry(f"{w}x{h}+{max(0, ax)}+{max(0, ay)}")
        try:
            m.attributes("-topmost", True)
        except Exception:
            pass
        self._power_menu = m

        items = [
            ("⏻", "关机", Theme.BTN_DANGER, self.shutdown),
            ("🔒", "锁屏", Theme.ACCENT, self.lock_screen),
            ("🔄", "重启", Theme.BTN_WARNING, self.system_restart),
        ]
        for icon, name, color, cmd in items:
            row = tk.Button(m, text=f"{icon}   {name}", anchor="w",
                            font=(UI_FONT, 10, "bold"),
                            bg=Theme.BG_CARD, fg=color,
                            activebackground=Theme.BG_HOVER,
                            activeforeground=Theme.TEXT,
                            relief=tk.FLAT, bd=0, cursor="hand2",
                            padx=14, pady=6,
                            command=lambda c=cmd: self._run_power(c))
            row.pack(fill=tk.X, padx=pad, pady=3)
            row.bind("<Enter>", lambda e, b=row: b.config(bg=Theme.BG_HOVER))
            row.bind("<Leave>", lambda e, b=row: b.config(bg=Theme.BG_CARD))

        def arm():
            # 等窗口真正拿到焦点再挂 FocusOut，否则会立刻自我关闭
            try:
                if m.winfo_exists():
                    m.focus_force()
                    m.bind("<FocusOut>", lambda e: self._close_power_menu())
                    m.bind("<Escape>", lambda e: self._close_power_menu())
            except Exception:
                pass

        m.after(80, arm)

    def _run_power(self, cmd):
        self._close_power_menu()
        self.hide_start_menu()
        self.root.after(120, cmd)

    def _close_power_menu(self):
        m = getattr(self, "_power_menu", None)
        self._power_menu = None
        if m is not None:
            try:
                if m.winfo_exists():
                    m.destroy()
            except Exception:
                pass

    def toggle_start_menu(self):
        if self.start_menu_open: self.hide_start_menu()
        else: self.show_start_menu()

    def show_start_menu(self):
        if not self.start_menu or not self.start_menu.winfo_exists():
            self._ensure_start_menu()

        self.root.update_idletasks()
        try:
            btn_x = self.start_btn.winfo_rootx()
            btn_y = self.start_btn.winfo_rooty()
        except Exception:
            btn_x = self.root.winfo_x() + 10
            btn_y = self.root.winfo_y() + self.root.winfo_height() - 60

        menu_w = int(320 * self.zoom())
        # 高度按内容来：字体调大后固定 500 装不下，底下「电源」那一行会被挤没
        try:
            self.start_menu.update_idletasks()
            need_h = self.start_menu.winfo_reqheight()
        except Exception:
            need_h = 0
        menu_h = max(int(500 * self.zoom()), need_h)
        screen_h = self.root.winfo_screenheight()
        menu_h = min(menu_h, max(320, screen_h - 80))
        x, y = btn_x, btn_y - menu_h - 5
        if y < 0: y = 5
        if y + menu_h > screen_h: y = screen_h - menu_h - 10

        self.start_menu.deiconify()
        self.start_menu.geometry(f"{menu_w}x{menu_h}+{x}+{y}")
        self.start_menu.lift()
        if self.anim_on() and anim is not None:
            anim.menu_in(self.start_menu, 12)
        self.start_menu.attributes("-topmost", True)
        self.start_menu.after(100, lambda: self.start_menu.attributes("-topmost", False))
        self.start_menu_open = True

        self.search_entry.delete(0, tk.END)
        self._populate_menu(self.all_apps)
        self.menu_tree.focus_set()
        self.start_menu.bind("<FocusOut>", self._on_menu_focus_out)

    def _on_menu_focus_out(self, event):
        def check():
            if not self.start_menu_open: return
            # 电源二级菜单也是从开始菜单里开出来的，别把它一起收掉
            if getattr(self, "_power_menu", None) is not None:
                return
            try: focused = self.root.focus_get()
            except Exception: focused = None
            if focused is None: return
            try:
                if not str(focused).startswith(str(self.start_menu)):
                    self.hide_start_menu()
            except Exception:
                pass
        self.root.after(200, check)

    def hide_start_menu(self):
        self._close_power_menu()
        sm = getattr(self, "start_menu", None)
        if sm is not None and sm.winfo_exists() and self.anim_on() and anim is not None:
            # 收起来也淡一下，别"啪"地没影；收的过程中别再响应第二次点击
            self.start_menu_open = False
            if getattr(self, "_menu_closing", False):
                return
            self._menu_closing = True

            def done():
                self._menu_closing = False
                try:
                    if sm.winfo_exists():
                        sm.withdraw()
                        sm.attributes("-alpha", 1.0)
                except Exception:
                    pass

            try:
                anim.fade_out(sm, on_done=done, steps=5)
                return
            except Exception:
                self._menu_closing = False
        if sm is not None and sm.winfo_exists():
            try:
                sm.withdraw()
            except Exception:
                pass
        self.start_menu_open = False

    # ====================== 系统设置 ======================
    def _refresh_time(self):
        try:
            if not self.time_label.winfo_exists():
                return
            dt = datetime.datetime.now()
            sec = self.prefs.get("show_seconds", False)
            if self.prefs.get("clock_24h", True):
                clock = dt.strftime("%H:%M:%S" if sec else "%H:%M")
            else:
                h = dt.hour % 12 or 12
                clock = f"{h:02d}:{dt.minute:02d}"
                if sec:
                    clock += f":{dt.second:02d}"
                clock += " AM" if dt.hour < 12 else " PM"
            now = dt.strftime("%Y-%m-%d ") + clock
            if self._last_time_text != now:
                self._last_time_text = now
                self.time_label.config(text=now)
            self.safe_after(1000, self._refresh_time)
        except Exception:
            pass

    # ---------- 设置持久化 ----------
    def load_settings(self):
        """读取 settings.json。任何坏数据都忽略，绝不让配置损坏拖垮启动"""
        # 先把主题装好，后面建的所有控件就用这套配色
        try:
            theme_name = DEFAULT_SETTINGS["theme"]
            if os.path.exists(SETTINGS_PATH):
                with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                    probe = json.load(f)
                if isinstance(probe, dict) and isinstance(probe.get("theme"), str):
                    theme_name = probe["theme"]
            Theme.apply(theme_name)
        except Exception:
            Theme.apply(DEFAULT_SETTINGS["theme"])
        migrated_round = False
        if os.path.exists(SETTINGS_PATH):
            try:
                with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for key, default in DEFAULT_SETTINGS.items():
                        val = data.get(key, default)
                        if isinstance(default, bool) and not isinstance(val, bool):
                            val = default        # 类型不对就用默认值
                        self.prefs[key] = val
                    # 圆角按钮从「实验性默认关」升为「正式默认开」：
                    # 老配置里没有这个标记且 round_ui=False 的，一次性改成开；
                    # 之后用户在设置里手动关掉会连同标记一起保存，不会再被强行打开。
                    if ("round_ui_promoted" not in data
                            and data.get("round_ui", True) is False):
                        self.prefs["round_ui"] = True
                        self.prefs["round_ui_promoted"] = True
                        migrated_round = True
            except Exception:
                pass
        w = self._normalize_color(self.prefs.get("wallpaper"))
        self.current_wallpaper = w or DEFAULT_SETTINGS["wallpaper"]
        self.prefs["wallpaper"] = self.current_wallpaper
        # 圆角按钮开关跟着设置走（只影响之后新建的窗口）
        minios_ui.set_round(self.prefs.get("round_ui", True))
        if migrated_round:
            try:
                self.save_settings()
            except Exception:
                pass
        return self.prefs

    def save_settings(self):
        try:
            self.prefs["wallpaper"] = self.current_wallpaper
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(self.prefs, f, ensure_ascii=False, indent=2)
            return True
        except Exception:
            return False

    def reset_settings(self):
        self.prefs = dict(DEFAULT_SETTINGS)
        minios_ui.set_round(self.prefs.get("round_ui", True))
        self.save_settings()

    @staticmethod
    def _normalize_color(color):
        """校验并规范化 #RRGGBB，非法返回 None"""
        if not isinstance(color, str):
            return None
        c = color.strip().lower()
        if not c.startswith("#"):
            c = "#" + c
        return c if re.fullmatch(r"#[0-9a-f]{6}", c) else None

    def wallpaper_name(self):
        img = self.wallpaper_image_path()
        if img:
            bname = builtin_wallpaper_name_of(img)
            if bname:
                return f"内置壁纸：{bname}"
            return f"图片：{os.path.basename(img)}"
        for name, color in WALLPAPER_THEMES:
            if color == self.current_wallpaper:
                return name
        return f"自定义 {self.current_wallpaper}"

    # ---------- 图片壁纸 ----------
    def wallpaper_image_path(self):
        """当前生效的图片壁纸路径；没设或文件没了就返回空串"""
        p = self.prefs.get("wallpaper_image") or ""
        return p if p and os.path.isfile(p) else ""

    def apply_wallpaper_image(self, path, save=True):
        """把一张图片铺成桌面壁纸。成功 True，失败 False"""
        if not path or not os.path.isfile(path):
            return False
        w = h = 0
        try:
            w, h = self.bg.winfo_width(), self.bg.winfo_height()
        except Exception:
            pass
        if w <= 1 or h <= 1:      # 窗口还没完成布局，用默认尺寸
            w, h = 1100, 720
        holder = {}
        photo, lum = build_wallpaper_photo(path, w, h, holder=holder)
        self._wallpaper_scaled = holder.get("scaled")   # 给图标格子做「透明」背景用
        if photo is None:
            return False
        self._wallpaper_photo = photo     # 保住引用，否则图片会被回收成空白
        self._wallpaper_lum = lum
        try:
            self.bg_img.config(image=photo)
            self.bg_img.image = photo
        except Exception:
            return False
        self.prefs["wallpaper_image"] = path
        if save:
            self.save_settings()
        try:
            self._repaint_icon_cells()   # 图标文字颜色跟着图片明暗换（只重涂，不重建）
        except Exception:
            pass
        return True

    def clear_wallpaper_image(self, save=True):
        """去掉图片壁纸，回到纯色"""
        self.prefs["wallpaper_image"] = ""
        self._wallpaper_photo = None
        self._wallpaper_lum = None
        self._wallpaper_scaled = None
        try:
            self.bg_img.config(image="")
            self.bg_img.image = None
        except Exception:
            pass
        if save:
            self.save_settings()
        try:
            self._repaint_icon_cells()
        except Exception:
            pass
        return True

    # ---------- 内置图片壁纸 ----------
    def builtin_wallpaper_path(self, name, create=True):
        """把内置壁纸释放到 wallpapers/内置_<名字>.png，返回路径；失败返回空串"""
        b64 = builtin_wallpaper_asset(name)
        if not b64:
            return ""
        try:
            data = base64.b64decode(b64)
        except Exception:
            return ""
        dst = os.path.join(WALLPAPER_DIR, builtin_wallpaper_file_name(name))
        need = True
        if os.path.isfile(dst):
            try:
                need = os.path.getsize(dst) != len(data)
            except OSError:
                need = True
        if need and create:
            try:
                os.makedirs(WALLPAPER_DIR, exist_ok=True)
                tmp = dst + ".part"
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, dst)
            except Exception:
                return ""
        return dst if os.path.isfile(dst) else ""

    def apply_builtin_wallpaper(self, name, save=True):
        """把一张系统自带的内置图片设为桌面壁纸"""
        path = self.builtin_wallpaper_path(name)
        if not path:
            return False
        return self.apply_wallpaper_image(path, save=save)

    def import_wallpaper_image(self, parent=None):
        """选一张图片当壁纸；会先拷进 MiniOS\\wallpapers\\ 再使用"""
        path = filedialog.askopenfilename(
            title="选择壁纸图片",
            parent=parent,
            filetypes=[("图片", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"),
                       ("所有文件", "*.*")])
        if not path:
            return False
        ext = os.path.splitext(path)[1].lower()
        if ext not in WALLPAPER_EXTS:
            messagebox.showerror("格式不支持",
                                 "支持 png / jpg / jpeg / bmp / gif / webp。",
                                 parent=parent)
            return False
        Image, _ = _pil_module()
        if Image is None and ext not in (".png", ".gif"):
            messagebox.showerror(
                "需要 Pillow",
                "没装 Pillow 时只能用 png / gif 当壁纸。\n\n"
                "装上一个库就能用 jpg 等所有格式：\n\n"
                "    pip install pillow",
                parent=parent)
            return False
        # 拷一份进程序目录：原图以后删了、移走了也不影响壁纸
        dst = path
        try:
            os.makedirs(WALLPAPER_DIR, exist_ok=True)
            dst = os.path.join(WALLPAPER_DIR, os.path.basename(path))
            if os.path.abspath(path) != os.path.abspath(dst):
                shutil.copy2(path, dst)
        except Exception:
            dst = path
        if not self.apply_wallpaper_image(dst):
            messagebox.showerror(
                "设置失败",
                "这张图打不开（可能不是真正的图片，或扩展名与实际格式不符）。\n"
                "换一张试试；没装 Pillow 的话只能用 png / gif。",
                parent=parent)
            return False
        try:
            self.toast(f"壁纸已换成图片：{os.path.basename(dst)}", icon="🖼")
        except Exception:
            pass
        return True

    def apply_wallpaper(self, color, save=True):
        """换壁纸：所有"壁纸层"控件一起变色，并写入 settings.json"""
        color = self._normalize_color(color)
        if not color:
            return False
        old = self.current_wallpaper
        self.current_wallpaper = color
        self.prefs["wallpaper"] = color
        self._wallpaper_known.add(color)
        self._wallpaper_known.add(old)

        # 选了纯色就说明不想要图片壁纸了，把图片层收起来
        if self.prefs.get("wallpaper_image"):
            self.clear_wallpaper_image(save=False)

        def update_bg(widget):
            try:
                if widget.cget("bg") in self._wallpaper_known:
                    widget.config(bg=color)
            except Exception:
                pass
            for child in widget.winfo_children():
                update_bg(child)

        try:
            self.bg.config(bg=color)
            update_bg(self.bg)
        except Exception:
            pass

        # 图标格子是 Canvas：控件的 bg 换了之后画布里的底和字要跟着重涂
        try:
            self._repaint_icon_cells()
        except Exception:
            pass

        if save:
            self.save_settings()
        return True

    def change_wallpaper(self):
        """任务栏/开始菜单里的"更换壁纸"：循环切换并记住"""
        try:
            idx = WALLPAPERS.index(self.current_wallpaper)
        except ValueError:
            idx = -1
        self.apply_wallpaper(WALLPAPERS[(idx + 1) % len(WALLPAPERS)])

    def shutdown(self):
        if messagebox.askyesno("关机", "确认要关机吗？"):
            self.cancel_all_after()
            self.close_all_windows()
            try:
                if self.start_menu and self.start_menu.winfo_exists():
                    self.start_menu.destroy()
            except Exception:
                pass
            self.root.quit()
            self.root.destroy()

    # ---------- 界面字体：换字体、缩放字号、重刷已有控件 ----------
    def apply_ui_look(self, save=True, refont=True):
        """把 settings 里的 ui_font / ui_scale 落到全局：
        变量 UI_FONT 管新控件，tk scaling 管所有字号，_refont_tree 管已经建好的控件"""
        fam = self.prefs.get("ui_font") or "微软雅黑"
        try:
            if fam not in tkfont.families():
                fam = "微软雅黑"
        except Exception:
            fam = "微软雅黑"
        minios_ui.UI_FONT = fam
        # 各模块写的是 from minios_ui import UI_FONT，拿到的是导入那一刻的字符串副本，
        # 只改 minios_ui 不会影响它们 —— 结果就是桌面文字、新开的窗口都还是旧字体。
        # 这里把已经加载的模块里的同名常量一起换掉。
        for _mname in ("minios_ui", "main_os", "apps_core", "apps_games",
                       "app_store", "apps_webview", "updater", "icons_data"):
            _mod = sys.modules.get(_mname)
            if _mod is None:
                try:
                    _mod = __import__(_mname)      # 还没加载过的模块（游戏、浏览器）先导进来
                except Exception:
                    _mod = None
            if _mod is not None and hasattr(_mod, "UI_FONT"):
                try:
                    _mod.UI_FONT = fam
                except Exception:
                    pass
        try:
            scale = float(self.prefs.get("ui_scale") or 1.0)
        except Exception:
            scale = 1.0
        scale = max(0.75, min(1.6, scale))
        try:
            # 基准 96dpi：这样「不缩放」时字和以前一样大，缩放只由 ui_scale 决定
            self.root.tk.call("tk", "scaling", (96.0 / 72.0) * scale)
        except Exception:
            pass
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                     "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont",
                     "TkTooltipFont"):
            try:
                tkfont.nametofont(name).configure(family=fam)
            except Exception:
                pass
        if refont:
            self._refont_tree(self.root)
            try:
                self.refresh_desktop_icons(force=True)
            except Exception:
                pass
        if save:
            self.save_settings()
        return fam

    def _refont_tree(self, widget):
        """递归把已建好的控件换成新字体族，字号和粗细原样保留"""
        fam = self.prefs.get("ui_font") or "微软雅黑"

        def walk(w):
            try:
                cur = w.cget("font")
            except Exception:
                cur = None
            if cur:
                try:
                    if isinstance(cur, str):
                        if not cur.startswith("Tk"):
                            spec = tkfont.Font(root=self.root, font=cur).actual()
                            size = spec["size"]
                            style = "bold" if spec["weight"] == "bold" else "normal"
                            w.configure(font=(fam, size, style))
                    else:
                        parts = list(cur)
                        if parts:
                            parts[0] = fam
                            w.configure(font=tuple(parts))
                except Exception:
                    pass
            for c in w.winfo_children():
                walk(c)

        walk(widget)

    def settings(self):
        """⚙️ 设置中心：所有选项即时生效并写入 settings.json"""
        win = self.register_window(tk.Toplevel())
        win.title("⚙️ 设置中心")
        # 尺寸统一交给 minios_ui.fit_window：按屏幕实际高度收窄并居中偏上，
        # 不会再出现「底部按钮被切到屏幕外」的情况（1080p@125% 只剩 816 高）
        # 窗口宽度跟着「字号」倍率走：字大了窗口还 680 宽，右边会被切掉
        _w0 = max(760, int(760 * self.ui_scale()))
        minios_ui.fit_window(win, _w0, 840, min_w=560, min_h=500)
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(True, True)

        # 先把当前主题的配色抓一份，切换主题后旧窗口不会花掉
        s_bg, s_panel, s_border = Theme.BG_MAIN, Theme.BG_PANEL, Theme.BORDER
        s_text, s_dim = Theme.TEXT, Theme.TEXT_DIM
        s_accent, s_accent2, s_gold = Theme.ACCENT, Theme.ACCENT2, Theme.GOLD
        s_ok, s_warn, s_danger = Theme.BTN_SUCCESS, Theme.BTN_WARNING, Theme.BTN_DANGER
        s_purple, s_default = Theme.BTN_PURPLE, Theme.BTN_DEFAULT
        s_primary = Theme.BTN_PRIMARY
        s_light = _ui_lum(s_bg) > 140

        # 用 grid 排五块（渐变头 / 吸顶快速定位 / 可滚正文 / 分隔线 / 底部按钮条）：
        # pack 的先后顺序一乱，底部按钮条会被正文压住半截，grid 没这毛病
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(2, weight=1)

        # 顶部渐变 hero：Canvas 自绘渐变 + 圆环 + 底部主题亮线
        header = tk.Canvas(win, height=108, bg=s_panel, highlightthickness=0, bd=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)
        sub_col = minios_ui.mix(s_text, s_panel, 0.36)

        def redraw_header(event=None):
            try:
                if not header.winfo_exists():
                    return
            except Exception:
                return
            w = max(240, header.winfo_width() or _w0)
            h = 108
            header.delete("all")
            _paint_hero_bg(header, w, h, s_panel, s_accent, s_accent2,
                           light=s_light, seed=0)
            # 顶部徽标：新版是「色调圆角牌 + 齿轮」；勾了「用回旧版图标」时取图方法都返回 None，
            # 自然落到最后的 ⚙ 文本，也就是 v3.1 之前的样子
            logo_img = None
            if not self._legacy_icons_on():
                logo_img = self._settings_badge("gear", s_accent, 54)
                if logo_img is None:
                    logo_img = self._icon_photo("设置中心", 52)
            if logo_img is None:
                logo_img = self._settings_glyph("gear", s_accent, 34)
            if logo_img is not None:
                self._settings_logo = logo_img        # 留住引用，否则会被回收
                header.create_image(52, 54, image=logo_img)
            else:
                header.create_text(52, 54, text="⚙", font=(UI_FONT, 24),
                                   fill=s_accent)
            header.create_text(96, 41, anchor="w", text="设置中心",
                               font=(UI_FONT, 20, "bold"), fill=s_text)
            header.create_text(97, 69, anchor="w",
                               text="外观、桌面与系统偏好 · 改完立即生效",
                               font=(UI_FONT, 9), fill=sub_col)
            # 右侧状态胶囊 + 版本
            pill_w, pill_h = 108, 28
            px1 = w - 22
            px0 = px1 - pill_w
            py0, py1 = 21, 49
            pill_fill = minios_ui.mix(s_panel, "#000000", 0.30) if not s_light else "#ffffff"
            minios_ui.draw_round_rect(header, px0, py0, px1, py1, r=10,
                                      fill=pill_fill,
                                      outline=minios_ui.mix(pill_fill, s_ok, 0.55),
                                      width=1)
            header.create_text((px0 + px1) / 2, (py0 + py1) / 2,
                               text="● 自动保存", font=(UI_FONT, 9, "bold"),
                               fill=s_ok)
            header.create_text(px1, 66, anchor="e",
                               text=f"MiniOS Lite · {SYS_NAME.split()[-1]}",
                               font=("Consolas", 9), fill=sub_col)

        header.bind("<Configure>", redraw_header)
        redraw_header()

        # 底部按钮条
        bar = tk.Frame(win, bg=s_panel)
        bar.grid(row=4, column=0, sticky="ew", padx=Theme.PAD_OUT, pady=(0, Theme.PAD_IN))

        # 正文和底部按钮条之间一条 1px 细线，视觉上把两块分开
        sep = tk.Frame(win, bg=minios_ui.mix(s_border, s_bg, 0.45), height=1)
        sep.grid(row=3, column=0, sticky="ew", padx=Theme.PAD_OUT, pady=(0, 10))

        # 吸顶快速定位条（不随正文滚动）
        quick = tk.Frame(win, bg=minios_ui.mix(s_panel, s_bg, 0.28),
                         highlightthickness=1,
                         highlightbackground=minios_ui.mix(s_panel, s_border, 0.55))
        quick.grid(row=1, column=0, sticky="ew", padx=18, pady=(10, 0))
        tk.Label(quick, text="快速定位", font=(UI_FONT, 8, "bold"),
                 bg=quick.cget("bg"), fg=s_dim).pack(side=tk.LEFT,
                                                     padx=(14, 10), pady=9)

        group_cards = {}
        self._settings_glyph_refs = []      # 分组小标 PhotoImage，必须留引用

        def scroll_to(label):
            card = group_cards.get(label)
            if card is None:
                return
            content.update_idletasks()
            total = max(1, content.winfo_height())
            canvas.yview_moveto(max(0.0, min(1.0, card.winfo_y() / total)))

        def build_quick_nav():
            qbg = quick.cget("bg")
            for text, target in (("外观", "主题"), ("字体", "界面字体"),
                                 ("壁纸", "桌面壁纸"), ("桌面", "时间与任务栏"),
                                 ("安全", "MiniOS Defender"), ("账户", "账户")):
                _ModernPill(quick, text, lambda t=target: scroll_to(t),
                            fill=minios_ui.mix(s_panel, s_bg, 0.55),
                            fg=s_text,
                            hover=minios_ui.mix(s_panel, s_accent, 0.34),
                            outline=minios_ui.mix(s_panel, s_border, 0.65),
                            font=(UI_FONT, 8), pad_x=13, height=28,
                            parent_bg=qbg).pack(side=tk.LEFT, padx=(0, 6), pady=7)
            tk.Label(quick, text=f"{len(group_cards)} 组设置", font=(UI_FONT, 8),
                     bg=qbg, fg=minios_ui.mix(s_dim, s_panel, 0.15)).pack(
                side=tk.RIGHT, padx=(8, 14))

        # 设置项变多了，正文放进可滚动的画布，窗口再小也能翻到底
        holder = tk.Frame(win, bg=s_bg)
        holder.grid(row=2, column=0, sticky="nsew", padx=(18, 8), pady=(10, 6))
        canvas = tk.Canvas(holder, bg=s_bg, bd=0, highlightthickness=0)
        vbar = tk.Canvas(holder, width=12, bg=s_bg, bd=0, highlightthickness=0,
                         cursor="hand2")
        vbar.pack_propagate(False)
        vb_state = {"first": 0.0, "last": 1.0, "drag_off": None}

        def _draw_vbar():
            try:
                if not vbar.winfo_exists():
                    return
            except Exception:
                return
            vbar.delete("all")
            h = max(1, vbar.winfo_height())
            first, last = vb_state["first"], vb_state["last"]
            if last - first >= 0.999:
                return
            y0, y1 = first * h + 2, last * h - 2
            if y1 - y0 < 26:
                y1 = min(h - 2, y0 + 26)
                y0 = max(2, y1 - 26)
            minios_ui.draw_round_rect(
                vbar, 4, 2, 10, h - 2, r=4,
                fill=minios_ui.mix(s_bg, s_border, 0.32), width=0)
            minios_ui.draw_round_rect(
                vbar, 4, y0, 10, y1, r=4,
                fill=minios_ui.mix(s_border, s_accent, 0.62),
                outline=minios_ui.mix(s_border, s_accent, 0.35), width=1)

        def _vbar_set(first, last):
            try:
                vb_state["first"] = float(first)
                vb_state["last"] = float(last)
            except Exception:
                vb_state["first"], vb_state["last"] = 0.0, 1.0
            _draw_vbar()

        def _vbar_press(e):
            h = max(1, vbar.winfo_height())
            f, l = vb_state["first"], vb_state["last"]
            y0, y1 = f * h, l * h
            if not (y0 <= e.y <= y1):
                span = max(0.02, l - f)
                canvas.yview_moveto(max(0.0, min(1.0, e.y / h - span / 2)))
                vb_state["drag_off"] = span * h / 2
            else:
                vb_state["drag_off"] = e.y - y0

        def _vbar_motion(e):
            if vb_state.get("drag_off") is None:
                return
            h = max(1, vbar.winfo_height())
            target = (e.y - vb_state["drag_off"]) / h
            canvas.yview_moveto(max(0.0, min(1.0, target)))

        def _vbar_release(e):
            vb_state["drag_off"] = None

        vbar.bind("<Button-1>", _vbar_press)
        vbar.bind("<B1-Motion>", _vbar_motion)
        vbar.bind("<ButtonRelease-1>", _vbar_release)
        vbar.bind("<Configure>", lambda e: _draw_vbar())
        canvas.configure(yscrollcommand=_vbar_set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        content = tk.Frame(canvas, bg=s_bg)
        content_id = canvas.create_window((0, 0), window=content, anchor="nw")

        def refresh_scroll():
            if not canvas.winfo_exists():
                return
            box = canvas.bbox("all")
            need = max(0, (box[3] if box else 0) > canvas.winfo_height())
            canvas.configure(scrollregion=box or (0, 0, 0, 0))
            if need:
                if not vbar.winfo_ismapped():
                    vbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(4, 0))
            else:
                if vbar.winfo_ismapped():
                    vbar.pack_forget()
                canvas.yview_moveto(0.0)

        def fit_width(width):
            canvas.itemconfig(content_id, width=width)
            refresh_scroll()

        content.bind("<Configure>", lambda e: refresh_scroll())
        canvas.bind("<Configure>", lambda e: fit_width(e.width))
        # 打开时从最上面看起，别一进来就停在底部
        win.after(120, lambda: canvas.winfo_exists() and canvas.yview_moveto(0.0))

        def on_wheel(event):
            if not canvas.winfo_exists():
                return
            inside = False
            w = canvas.winfo_containing(event.x_root, event.y_root)
            while w is not None:
                if w is holder:
                    inside = True
                    break
                w = getattr(w, "master", None)
            if not inside:
                return
            step = -1 if getattr(event, "delta", 0) > 0 else 1
            canvas.yview_scroll(step * 2, "units")

        canvas.bind_all("<MouseWheel>", on_wheel, add="+")

        def unbind_wheel(event=None):
            if event is not None and event.widget is not win:
                return
            try:
                canvas.unbind_all("<MouseWheel>")
            except Exception:
                pass

        win.bind("<Destroy>", unbind_wheel, add="+")

        def make_group(title):
            """一块设置卡片：着色圆角图标 + 标题 + 细分隔线 + 内容区。"""
            raw = title.strip()
            parts = raw.split(" ", 1)
            if len(parts) == 2 and parts[0] and not parts[0][0].isalnum():
                icon, label = parts[0], parts[1]
            else:
                icon, label = "", raw
            tone = {
                "主题": s_accent, "界面字体": s_accent2,
                "语言": "#4cc9f0", "桌面壁纸": s_gold,
                "时间与任务栏": "#6fd6a5", "桌面": s_accent,
                "桌面小组件": "#8ef0c0", "第三方应用": "#c07bff",
                "MiniOS Defender": s_ok, "账户": "#f06ea9",
                "关于": "#8ba3c0",
            }.get(label, s_accent)

            card = tk.Frame(content, bg=s_bg, highlightthickness=1,
                            highlightbackground=minios_ui.mix(s_border, s_bg, 0.35))
            card.pack(fill=tk.X, pady=(0, 12))
            rail = tk.Frame(card, bg=tone, width=4)
            rail.pack(side=tk.LEFT, fill=tk.Y)
            wrap = tk.Frame(card, bg=s_bg)
            wrap.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            head = tk.Frame(wrap, bg=s_bg)
            head.pack(fill=tk.X, padx=16, pady=(12, 0))
            # 标题旁的小标：圆角着色芯片 + 染色线稿；旧版图标/拿不到线稿就退回 emoji
            tile = tk.Canvas(head, width=30, height=30, bg=s_bg,
                             highlightthickness=0, bd=0)
            tile.pack(side=tk.LEFT, padx=(0, 10))
            minios_ui.draw_round_rect(tile, 1, 1, 29, 29, r=9,
                                      fill=minios_ui.mix(s_bg, tone, 0.15),
                                      outline=minios_ui.mix(s_bg, tone, 0.44),
                                      width=1)
            glyph = self._settings_glyph(SETTINGS_GLYPHS.get(label, ""), tone, 18)
            if glyph is not None:
                self._settings_glyph_refs.append(glyph)
                tile.create_image(15, 15, image=glyph)
            else:
                tile.create_text(15, 15, text=icon or "•", font=(UI_FONT, 10),
                                 fill=tone)
            tk.Label(head, text=label, font=(UI_FONT, 11, "bold"),
                     bg=s_bg, fg=s_text, anchor="w").pack(side=tk.LEFT)
            line = tk.Frame(wrap, bg=minios_ui.mix(s_border, s_bg, 0.62), height=1)
            line.pack(fill=tk.X, padx=16, pady=(9, 0))

            body = tk.Frame(wrap, bg=s_bg)
            body.pack(fill=tk.X, padx=16, pady=(9, 13))
            group_cards[label] = card
            return body

        def make_check(parent_, text, var, key):
            return tk.Checkbutton(parent_, text=text, variable=var,
                                  bg=Theme.BG_MAIN, fg=Theme.TEXT,
                                  activebackground=Theme.BG_MAIN,
                                  activeforeground=Theme.TEXT,
                                  selectcolor=Theme.BG_PANEL, bd=0,
                                  font=(UI_FONT, 10), cursor="hand2",
                                  command=lambda: self._toggle_setting(key, var))

        # ================= 0. 主题 =================
        gt = make_group("🎨 主题")
        rowt = tk.Frame(gt, bg=s_bg)
        rowt.pack(fill=tk.X, padx=12, pady=(8, 2))
        var_theme = tk.StringVar(value=Theme.CURRENT)
        theme_cards = []
        theme_cols = [4]
        CARD_W, CARD_H = 152, 96

        def redraw_theme_card(cv):
            name = cv._theme_name
            pal = Theme.THEMES[name]
            selected = (name == var_theme.get())
            hover = bool(getattr(cv, "_hover", False))
            w, h = CARD_W, CARD_H
            cv.configure(bg=s_bg)
            cv.delete("all")
            edge = (s_accent if selected else
                    (minios_ui.mix(s_border, s_accent, 0.55) if hover
                     else minios_ui.mix(s_border, s_bg, 0.35)))
            minios_ui.draw_round_rect(cv, 2, 2, w - 2, 68, r=12,
                                      fill=pal["BG_MAIN"], outline=edge,
                                      width=2 if selected else 1)
            minios_ui.draw_round_rect(cv, 10, 10, w - 10, 26, r=7,
                                      fill=pal["BG_PANEL"], width=0)
            for i, c in enumerate((pal["ACCENT"], pal["ACCENT2"], pal["GOLD"])):
                cv.create_oval(16 + i * 9, 15, 21 + i * 9, 20, fill=c, outline="")
            minios_ui.draw_round_rect(
                cv, 10, 32, 45, 59, r=5, fill=pal["BG_PANEL"],
                outline=minios_ui.mix(pal["BG_PANEL"], pal["BORDER"], 0.75),
                width=1)
            cv.create_oval(18, 38, 26, 46, fill=pal["BTN_PRIMARY"], outline="")
            cv.create_line(17, 52, 37, 52, fill=pal["TEXT_DIM"], width=2)
            minios_ui.draw_round_rect(cv, 51, 32, w - 11, 43, r=4,
                                      fill=pal["BG_PANEL"], width=0)
            minios_ui.draw_round_rect(cv, 51, 48, w - 34, 59, r=4,
                                      fill=pal["BTN_PRIMARY"], width=0)
            cv.create_oval(w - 30, 47, w - 19, 58, fill=pal["GOLD"], outline="")
            lab = ("✓ " if selected else "") + Theme.label(name)
            cv.create_text(w // 2, 83, text=lab,
                           font=(UI_FONT, 9, "bold" if selected else "normal"),
                           fill=(s_accent if selected else s_text))
            if selected:
                cv.create_oval(w - 30, 8, w - 14, 24, fill=s_accent, outline="")
                cv.create_text(w - 22, 16, text="✓", font=(UI_FONT, 8, "bold"),
                               fill="#ffffff")

        def redraw_theme_cards():
            for cv in theme_cards:
                redraw_theme_card(cv)

        def set_theme():
            name = var_theme.get()
            Theme.apply(name)
            self.prefs["theme"] = name
            # 主题自带墙纸：不跟着换的话浅色主题会配个黑桌面，字看不清
            # 但用户自己导了图片壁纸时不动它，别把人家图片冲掉
            wp = THEME_WALLPAPER.get(name)
            if wp and not self.wallpaper_image_path():
                self.current_wallpaper = wp
                self.apply_wallpaper(wp, save=False)
                try:
                    self.refresh_desktop_icons(force=True)
                except Exception:
                    pass
            self.save_settings()
            theme_tip.config(
                text=f"已切到「{Theme.label()}」：桌面已换配色，新开的窗口也是新配色，重开 MiniOS 全部生效",
                fg=s_ok)
            redraw_theme_cards()
            self.toast(f"主题已切换：{Theme.label()}", icon="🎨")

        def reflow_theme_cards(event=None):
            try:
                if not rowt.winfo_exists():
                    return
                avail = getattr(event, "width", 0) or rowt.winfo_width()
            except Exception:
                return
            if avail < 60:
                return
            cols = 4 if avail >= 4 * CARD_W + 3 * 8 else (2 if avail >= 2 * CARD_W + 8 else 1)
            if cols == theme_cols[0]:
                return
            theme_cols[0] = cols
            for cv in theme_cards:
                cv.grid_forget()
            for c in range(4):
                rowt.grid_columnconfigure(c, weight=0)
            for i, cv in enumerate(theme_cards):
                cv.grid(row=i // cols, column=i % cols, padx=(0, 8),
                        pady=(0, 8), sticky="w")

        for name in Theme.names():
            cv = tk.Canvas(rowt, width=CARD_W, height=CARD_H, bg=s_bg,
                           highlightthickness=0, bd=0, cursor="hand2")
            cv._theme_name = name
            cv._hover = False

            def _pick(n=name):
                var_theme.set(n)
                set_theme()

            cv.bind("<Button-1>", lambda e, f=_pick: f())
            cv.bind("<Enter>", lambda e, c=cv: (setattr(c, "_hover", True),
                                                redraw_theme_card(c)))
            cv.bind("<Leave>", lambda e, c=cv: (setattr(c, "_hover", False),
                                                redraw_theme_card(c)))
            theme_cards.append(cv)
            cv.grid(row=0, column=len(theme_cards) - 1, padx=(0, 8),
                    pady=(0, 8), sticky="w")
            redraw_theme_card(cv)
        rowt.bind("<Configure>", reflow_theme_cards)
        win.after(80, reflow_theme_cards)

        theme_tip = tk.Label(gt, text="四套配色：暗夜蓝 / 浅色 / 高对比 / 赛博霓虹 · 点卡片即时切换，新窗口立即生效",
                             font=(UI_FONT, 9), bg=s_bg,
                             fg=s_dim, justify="left")
        theme_tip.pack(anchor="w", padx=12, pady=(2, 8))

        # ---- 全局图标风格：新版彩色/线性图标 ↔ 旧版 emoji，一键切回 ----
        rowt2 = tk.Frame(gt, bg=Theme.BG_MAIN)
        rowt2.pack(anchor="w", padx=12, pady=(0, 10))
        var_legacy = tk.BooleanVar(value=self._legacy_icons_on())

        def toggle_legacy_icons():
            on = bool(var_legacy.get())
            self.prefs["legacy_icons"] = on
            self.save_settings()
            self.toast("全部图标已换回旧版 emoji" if on
                       else "全部图标已换回新版样式", icon="🎨")

            def reopen():
                # 桌面 / 任务栏条目 / 开始菜单 / 宠物立刻刷新；
                # 设置中心自己的图标是建窗口时画的，重开一个让改动可见
                try:
                    self.refresh_icon_style()
                except Exception:
                    pass
                try:
                    self._open_windows.discard(win)
                    self.close_window_now(win)
                except Exception:
                    pass
                try:
                    self.settings()
                except Exception:
                    pass

            try:
                self.root.after(80, reopen)
            except Exception:
                reopen()

        tk.Checkbutton(rowt2, text="用回旧版图标", variable=var_legacy,
                       bg=Theme.BG_MAIN, fg=Theme.TEXT,
                       activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                       selectcolor=Theme.BG_PANEL, bd=0, font=(UI_FONT, 10),
                       cursor="hand2",
                       command=toggle_legacy_icons).pack(side=tk.LEFT)
        tk.Label(rowt2, text="桌面、任务栏、开始菜单、宠物和设置中心都回到旧版样式\n"
                             "再勾一次换回新版",
                 font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
                 justify="left").pack(side=tk.LEFT, padx=(10, 0))

        # ================= 0.5 界面字体 =================
        gg = make_group("🅰 界面字体")
        try:
            _fams = sorted(set(tkfont.families()), key=lambda v: v.lower())
        except Exception:
            _fams = ["微软雅黑"]
        _head = [f for f in minios_ui.UI_FONT_CHOICES if f in _fams]
        _rest = [f for f in _fams if f not in _head]

        rowf = tk.Frame(gg, bg=Theme.BG_MAIN)
        rowf.pack(anchor="w", padx=12, pady=(8, 2))
        tk.Label(rowf, text="字体", font=(UI_FONT, 10), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT).pack(side=tk.LEFT, padx=(0, 6))
        var_font = tk.StringVar(value=self.prefs.get("ui_font", "微软雅黑"))
        cb_font = ttk.Combobox(rowf, textvariable=var_font, state="readonly",
                               values=_head + _rest, width=20, height=14,
                               font=(UI_FONT, 9))
        cb_font.pack(side=tk.LEFT)
        tk.Label(rowf, text="（上面是推荐字体，下面是系统里装的全部字体）",
                 font=(UI_FONT, 8), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT_DIM).pack(side=tk.LEFT, padx=(8, 0))

        rows = tk.Frame(gg, bg=Theme.BG_MAIN)
        rows.pack(anchor="w", padx=12, pady=(2, 0))
        tk.Label(rows, text="字号", font=(UI_FONT, 10), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT).pack(side=tk.LEFT, padx=(0, 8))
        var_scale = tk.DoubleVar(value=float(self.prefs.get("ui_scale", 1.0)))
        scale_lbl = tk.Label(rows, text=f"×{float(var_scale.get()):.2f}",
                             font=("Consolas", 10, "bold"), bg=Theme.BG_MAIN,
                             fg=Theme.GOLD, width=6, anchor="w")
        scale_lbl.pack(side=tk.LEFT, padx=(10, 0))

        def set_scale(v):
            var_scale.set(v)
            scale_lbl.config(text=f"×{float(v):.2f}")
            _refresh_preview()

        for text, val in (("小", 0.9), ("标准", 1.0), ("大", 1.15), ("特大", 1.3)):
            tk.Button(rows, text=f"{text} ×{val:g}", command=lambda v=val: set_scale(v),
                      bg=Theme.BG_CARD, fg=Theme.TEXT, activebackground=Theme.BG_HOVER,
                      activeforeground=Theme.TEXT, relief="flat", bd=0,
                      font=(UI_FONT, 9), cursor="hand2", padx=8, pady=2
                      ).pack(side=tk.LEFT, padx=(0, 6))

        prev = tk.Label(gg, text="预览：猛鬼宿舍 MiniOS 0123 Aa",
                        font=(var_font.get(), 10), bg=Theme.BG_PANEL,
                        fg=Theme.TEXT, padx=10, pady=6)

        def _refresh_preview(*_):
            fam = var_font.get()
            size = int(round(10 * float(var_scale.get())))
            prev.config(font=(fam, size),
                        text=f"预览（{fam} · {size}pt）：猛鬼宿舍 MiniOS 0123 Aa")
        var_font.trace_add("write", lambda *a: _refresh_preview())
        _refresh_preview()
        prev.pack(anchor="w", padx=12, pady=(6, 2))

        font_tip = tk.Label(gg, text="", font=(UI_FONT, 9), bg=Theme.BG_MAIN,
                            fg=Theme.TEXT_DIM, justify="left", wraplength=580)
        font_tip.pack(anchor="w", padx=12, pady=(0, 2))

        def do_apply_font():
            self.prefs["ui_font"] = var_font.get()
            self.prefs["ui_scale"] = round(float(var_scale.get()), 2)
            fam = self.apply_ui_look()
            font_tip.config(fg=Theme.BTN_SUCCESS,
                            text=f"已应用：{fam} · ×{self.prefs['ui_scale']:.2f}；"
                                 f"桌面和已经打开的窗口都换好了")
            self.toast(f"界面字体：{fam}", icon="🅰")

        def do_reset_font():
            self.prefs["ui_font"] = "微软雅黑"
            self.prefs["ui_scale"] = 1.0
            var_font.set("微软雅黑")
            var_scale.set(1.0)
            self.apply_ui_look()
            font_tip.config(fg=Theme.TEXT_DIM, text="已恢复默认：微软雅黑 ×1.00")

        brow = tk.Frame(gg, bg=Theme.BG_MAIN)
        brow.pack(anchor="w", padx=12, pady=(2, 4))
        HoverButton(brow, "✔ 应用字体", do_apply_font, Theme.BTN_SUCCESS,
                    width=11).pack(side=tk.LEFT)
        HoverButton(brow, "↺ 恢复默认", do_reset_font, Theme.BTN_DEFAULT,
                    width=11).pack(side=tk.LEFT, padx=(8, 0))

        # ---- 界面整体缩放 ----
        rowz = tk.Frame(gg, bg=Theme.BG_MAIN)
        rowz.pack(anchor="w", padx=12, pady=(0, 2))
        tk.Label(rowz, text="界面", font=(UI_FONT, 10), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT).pack(side=tk.LEFT, padx=(0, 8))
        zoom_lbl = tk.Label(rowz, text=f"{self.zoom() * 100:.0f}%",
                            font=("Consolas", 10, "bold"), bg=Theme.BG_MAIN,
                            fg=Theme.GOLD, width=6, anchor="w")
        zoom_lbl.pack(side=tk.LEFT, padx=(10, 0))

        def do_zoom(v):
            z = self.set_ui_zoom(v)
            zoom_lbl.config(text=f"{z * 100:.0f}%")
            zoom_tip.config(fg=Theme.BTN_SUCCESS,
                            text=f"界面已缩放到 {z * 100:.0f}%：窗口、图标、任务栏一起变")
            self.toast(f"界面缩放 {z * 100:.0f}%", icon="🖥")

        for text, val in (("小", 0.85), ("标准", 1.0), ("大", 1.15), ("特大", 1.3)):
            tk.Button(rowz, text=f"{text} {val * 100:.0f}%",
                      command=lambda v=val: do_zoom(v),
                      bg=Theme.BG_CARD, fg=Theme.TEXT, activebackground=Theme.BG_HOVER,
                      activeforeground=Theme.TEXT, relief="flat", bd=0,
                      font=(UI_FONT, 9), cursor="hand2", padx=8, pady=2
                      ).pack(side=tk.LEFT, padx=(0, 6))
        zoom_tip = tk.Label(gg, text="整个桌面外壳按比例缩放（窗口、桌面图标、任务栏、开始菜单）；"
                                     "应用窗口本身尺寸不变，里面的字用上面的「字号」调",
                            font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
                            justify="left", wraplength=580)
        zoom_tip.pack(anchor="w", padx=12, pady=(0, 6))

        # ---- 高 DPI 清晰渲染 ----
        rowc = tk.Frame(gg, bg=Theme.BG_MAIN)
        rowc.pack(anchor="w", padx=12, pady=(0, 4))
        var_crisp = tk.BooleanVar(value=bool(self.prefs.get("dpi_aware", False)))
        _sc = _display_scale()

        def toggle_crisp():
            on = bool(var_crisp.get())
            self.prefs["dpi_aware"] = on
            self.save_settings()
            if on:
                messagebox.showinfo(
                    "下次启动生效",
                    "已打开清晰渲染。\n\n"
                    "原理：现在系统是 %.0f%% 缩放，程序没声明 DPI 感知时 Windows 会把"
                    "整个窗口当图片放大 %.0f%%，字边缘因此发虚。声明之后按真实像素绘制，"
                    "字会变锐利；但同样的像素尺寸看起来会小一圈，\n"
                    "配合把上面的「字号」调到 ×1.15~×1.25 就基本等于现在的观感。"
                    % (_sc * 100, (_sc - 1) * 100),
                    parent=win)
            else:
                messagebox.showinfo("下次启动生效", "已关闭清晰渲染（回到原来的拉伸方式）。",
                                    parent=win)

        tk.Checkbutton(rowc, text="高 DPI 清晰渲染（重启 MiniOS 生效）",
                       variable=var_crisp, bg=Theme.BG_MAIN, fg=Theme.TEXT,
                       activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                       selectcolor=Theme.BG_PANEL, bd=0, font=(UI_FONT, 10),
                       cursor="hand2", command=toggle_crisp).pack(side=tk.LEFT)

        crisp_tip = tk.Label(
            gg,
            text=(f"当前系统缩放 {_sc * 100:.0f}%：程序没声明 DPI 感知，Windows 会把窗口"
                  f"整块放大 {(_sc - 1) * 100:.0f}%，字就是这么糊的。勾上还不够清晰的话，"
                  f"再把字号调到 ×1.1 以上。"),
            font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
            justify="left", wraplength=580)
        crisp_tip.pack(anchor="w", padx=12, pady=(0, 8))

        # ================= 0.8 语言 =================
        gl = make_group("🌐 语言")
        rowl = tk.Frame(gl, bg=Theme.BG_MAIN)
        rowl.pack(anchor="w", padx=12, pady=(8, 2))
        tk.Label(rowl, text="显示语言", font=(UI_FONT, 10), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT).pack(side=tk.LEFT, padx=(0, 8))
        tk.Label(rowl, text="简体中文（中国）", font=(UI_FONT, 10, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.GOLD).pack(side=tk.LEFT)

        def lang_notice():
            messagebox.showinfo(
                "语言设置",
                "当前系统是 MiniOS Lite 家庭单语言版。\n\n"
                "这个版本只预装并支持一种显示语言，不能像多语言版那样安装 English 语言包，\n"
                "所以设置里不提供语言切换。",
                parent=win)

        HoverButton(rowl, "🌐 语言设置", lang_notice, Theme.BTN_DEFAULT,
                    width=12).pack(side=tk.LEFT, padx=(18, 0))
        tk.Label(gl, text="当前版本：MiniOS Lite 家庭单语言版（Single Language），仅支持简体中文。",
                 font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
                 justify="left", wraplength=580).pack(anchor="w", padx=12, pady=(0, 8))

        # ================= 1. 壁纸 =================
        g1 = make_group("🎨 桌面壁纸")
        wall_tip = tk.Label(g1, text=f"当前：{self.wallpaper_name()}", font=(UI_FONT, 9),
                            bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM)
        wall_tip.pack(anchor="w", padx=12, pady=(2, 0))

        swatch_row = tk.Frame(g1, bg=Theme.BG_MAIN)
        swatch_row.pack(anchor="w", padx=10, pady=6)
        swatches = {}
        builtin_btns = {}

        def mark_current():
            img_on = bool(self.wallpaper_image_path())
            for color, btn in swatches.items():
                try:
                    on = (color == self.current_wallpaper) and not img_on
                    btn.config(relief=tk.SOLID if on else tk.FLAT,
                               bd=2 if on else 0,
                               highlightthickness=1 if on else 0,
                               highlightbackground=Theme.ACCENT,
                               highlightcolor=Theme.ACCENT)
                except Exception:
                    pass
            cur_img = self.wallpaper_image_path()
            cur_bn = builtin_wallpaper_name_of(cur_img) if cur_img else ""
            for bname, holder in builtin_btns.items():
                try:
                    # 缩略图外面套 2px 描边：选中的那张亮起主题强调色
                    holder.config(bg=Theme.ACCENT if bname == cur_bn else Theme.BG_MAIN)
                except Exception:
                    pass

        def pick(color, name):
            if not self.apply_wallpaper(color):
                return
            wall_tip.config(text=f"当前：{name}", fg=Theme.BTN_SUCCESS)
            mark_current()

        for i, (name, color) in enumerate(WALLPAPER_THEMES):
            b = tk.Button(swatch_row, text=name, bg=color, fg=Theme.TEXT_DIM,
                          font=(UI_FONT, 8), width=7, height=2, bd=0,
                          relief=tk.FLAT, activebackground=color,
                          activeforeground=Theme.TEXT, cursor="hand2",
                          command=lambda c=color, n=name: pick(c, n))
            b.grid(row=i // 5, column=i % 5, padx=3, pady=3)
            swatches[color] = b
        mark_current()

        # ---- 内置图片壁纸：系统自带，点缩略图直接铺上桌面 ----
        if BUILTIN_WALLPAPERS:
            tk.Label(g1, text="🖼 内置图片壁纸（系统自带，点击缩略图直接设为壁纸）",
                     font=(UI_FONT, 9, "bold"), bg=Theme.BG_MAIN,
                     fg=Theme.TEXT).pack(anchor="w", padx=12, pady=(6, 2))
            builtin_row = tk.Frame(g1, bg=Theme.BG_MAIN)
            builtin_row.pack(anchor="w", padx=10, pady=(0, 4))
            self._builtin_thumb_refs = []

            def make_thumb(b64, tw=196, th=110):
                """缩略图：有 Pillow 就等比裁切缩小；没有就用 Tk 自己解 PNG 再缩"""
                Image, ImageTk = _pil_module()
                if Image is not None:
                    try:
                        im = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
                        sw, sh = im.size
                        sc = max(tw / sw, th / sh)
                        nw, nh = max(tw, int(sw * sc + 0.5)), max(th, int(sh * sc + 0.5))
                        im = im.resize((nw, nh), Image.LANCZOS)
                        left, top = (nw - tw) // 2, (nh - th) // 2
                        im = im.crop((left, top, left + tw, top + th))
                        return ImageTk.PhotoImage(im)
                    except Exception:
                        pass
                try:
                    ph = tk.PhotoImage(data=b64)
                    z = max(1, -(-ph.width() // tw), -(-ph.height() // th))
                    if z > 1:
                        ph = ph.subsample(z)
                    return ph
                except Exception:
                    return None

            def pick_builtin(name):
                if not self.apply_builtin_wallpaper(name):
                    wall_tip.config(text=f"内置壁纸「{name}」设置失败", fg=Theme.BTN_DANGER)
                    return
                wall_tip.config(text=f"当前：{self.wallpaper_name()}", fg=Theme.BTN_SUCCESS)
                mark_current()
                try:
                    self.toast(f"壁纸已换成内置图片：{name}", icon="🖼")
                except Exception:
                    pass

            for idx, (bname, b64) in enumerate(BUILTIN_WALLPAPERS):
                cell = tk.Frame(builtin_row, bg=Theme.BG_MAIN)
                cell.grid(row=idx // 3, column=idx % 3, padx=5, pady=4)
                pic = tk.Frame(cell, bg=Theme.BG_MAIN)
                pic.pack()
                thumb = make_thumb(b64)
                if thumb is not None:
                    self._builtin_thumb_refs.append(thumb)
                    b = tk.Button(pic, image=thumb, bd=0, relief=tk.FLAT,
                                  bg=Theme.BG_PANEL, activebackground=Theme.BG_MAIN,
                                  cursor="hand2", highlightthickness=0,
                                  command=lambda n=bname: pick_builtin(n))
                else:
                    b = tk.Button(pic, text="🖼 " + bname, width=22, height=5,
                                  bd=0, relief=tk.FLAT, bg=Theme.BG_PANEL,
                                  fg=Theme.TEXT, activebackground=Theme.BG_HOVER,
                                  activeforeground=Theme.TEXT, cursor="hand2",
                                  font=(UI_FONT, 9),
                                  command=lambda n=bname: pick_builtin(n))
                b.pack(padx=2, pady=2)
                tk.Label(cell, text=bname, font=(UI_FONT, 8),
                         bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(pady=(2, 0))
                builtin_btns[bname] = pic
            mark_current()

        def custom_color():
            c = colorchooser.askcolor(title="选择壁纸颜色", parent=win)[1]
            if not c:
                return
            c = self._normalize_color(c)
            if not c:
                messagebox.showerror("颜色无效", "无法识别的颜色值。", parent=win)
                return
            pick(c, f"自定义 {c}")

        bottom_row = tk.Frame(g1, bg=Theme.BG_MAIN)
        bottom_row.pack(anchor="w", padx=12, pady=(0, 8))
        HoverButton(bottom_row, "🎨 自定义颜色", custom_color, Theme.BTN_PURPLE,
                    width=12).pack(side=tk.LEFT)

        def do_import():
            if self.import_wallpaper_image(win):
                wall_tip.config(text=f"当前：{self.wallpaper_name()}",
                                fg=Theme.BTN_SUCCESS)
                mark_current()

        def do_clear_image():
            if not self.wallpaper_image_path():
                wall_tip.config(text="当前没有用图片壁纸", fg=Theme.TEXT_DIM)
                return
            self.clear_wallpaper_image()
            wall_tip.config(text=f"当前：{self.wallpaper_name()}", fg=Theme.BTN_SUCCESS)
            mark_current()

        HoverButton(bottom_row, "🖼 导入图片", do_import, Theme.BTN_SUCCESS,
                    width=12).pack(side=tk.LEFT, padx=(8, 0))
        HoverButton(bottom_row, "✕ 取消图片", do_clear_image, Theme.BTN_DANGER,
                    width=12).pack(side=tk.LEFT, padx=(8, 0))

        # ================= 2. 时间 =================
        g2 = make_group("🕐 时间与任务栏")
        row2 = tk.Frame(g2, bg=Theme.BG_MAIN)
        row2.pack(anchor="w", padx=12, pady=8)
        var_24h = tk.BooleanVar(value=self.prefs.get("clock_24h", True))
        var_sec = tk.BooleanVar(value=self.prefs.get("show_seconds", False))
        make_check(row2, "24 小时制", var_24h, "clock_24h").pack(side=tk.LEFT, padx=(0, 24))
        make_check(row2, "显示秒", var_sec, "show_seconds").pack(side=tk.LEFT)

        # ================= 3. 桌面 =================
        g3 = make_group("🖥️ 桌面")
        row3 = tk.Frame(g3, bg=Theme.BG_MAIN)
        row3.pack(anchor="w", padx=12, pady=8)
        var_icons = tk.BooleanVar(value=self.prefs.get("show_desktop_icons", True))
        var_anim = tk.BooleanVar(value=self.prefs.get("animations", True))
        var_still = tk.BooleanVar(value=self.prefs.get("pet_still", True))

        def toggle_icons():
            self.prefs["show_desktop_icons"] = bool(var_icons.get())
            self.save_settings()
            self.refresh_desktop_icons(force=True)

        tk.Checkbutton(row3, text="显示桌面图标", variable=var_icons,
                       bg=Theme.BG_MAIN, fg=Theme.TEXT,
                       activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                       selectcolor=Theme.BG_PANEL, bd=0, font=(UI_FONT, 10),
                       cursor="hand2", command=toggle_icons).pack(side=tk.LEFT)

        make_check(row3, "界面动画", var_anim, "animations").pack(
            side=tk.LEFT, padx=(22, 0))

        make_check(row3, "宠物待在原地", var_still, "pet_still").pack(
            side=tk.LEFT, padx=(22, 0))

        # ---- 圆角按钮开关（正式功能，默认开启） ----
        row3b = tk.Frame(g3, bg=Theme.BG_MAIN)
        row3b.pack(anchor="w", padx=12, pady=(0, 8))
        round_on_now = bool(self.prefs.get("round_ui", True))
        var_round = tk.BooleanVar(value=round_on_now)

        def toggle_round():
            on = bool(var_round.get())
            self.prefs["round_ui"] = on
            self.prefs["round_ui_promoted"] = True
            self.save_settings()
            minios_ui.set_round(on)
            round_tip.config(
                fg=Theme.BTN_SUCCESS if on else Theme.TEXT_DIM,
                text=("圆角按钮已开启（默认）：新开的窗口使用圆角按钮"
                      if on else
                      "圆角按钮已关闭：新开的窗口回到系统原生直角按钮"))
            self.toast("圆角按钮已开启" if on else "圆角按钮已关闭",
                       icon="🔘")

        tk.Checkbutton(row3b, text="圆角按钮", variable=var_round,
                       bg=Theme.BG_MAIN, fg=Theme.TEXT,
                       activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                       selectcolor=Theme.BG_PANEL, bd=0, font=(UI_FONT, 10),
                       cursor="hand2", command=toggle_round).pack(side=tk.LEFT)

        round_tip = tk.Label(
            row3b,
            text=("圆角按钮已开启（默认）：新开的窗口使用圆角按钮"
                  if round_on_now else
                  "圆角按钮已关闭：新开的窗口使用系统原生直角按钮"),
            font=(UI_FONT, 9), bg=Theme.BG_MAIN,
            fg=Theme.BTN_SUCCESS if round_on_now else Theme.TEXT_DIM,
            justify="left")
        round_tip.pack(side=tk.LEFT, padx=(12, 0))

        # ---- 开机动画开关 ----
        row3c = tk.Frame(g3, bg=Theme.BG_MAIN)
        row3c.pack(anchor="w", padx=12, pady=(0, 8))
        var_boot = tk.BooleanVar(value=self.prefs.get("boot_anim", True))

        def toggle_boot():
            on = bool(var_boot.get())
            self.prefs["boot_anim"] = on
            self.save_settings()
            boot_tip.config(
                fg=Theme.BTN_SUCCESS if on else Theme.TEXT_DIM,
                text=("开机动画已打开：下次启动会先播启动画面再进登录"
                      if on else "开机动画已关闭，下次启动直接进登录"))
            self.toast("开机动画已开启" if on else "开机动画已关闭", icon="🎬")

        tk.Checkbutton(row3c, text="开机动画", variable=var_boot,
                       bg=Theme.BG_MAIN, fg=Theme.TEXT,
                       activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                       selectcolor=Theme.BG_PANEL, bd=0, font=(UI_FONT, 10),
                       cursor="hand2", command=toggle_boot).pack(side=tk.LEFT)
        boot_tip = tk.Label(
            row3c, text="启动时播 2 秒启动画面（进度条 + 加载状态），嫌慢可以关",
            font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, justify="left")
        boot_tip.pack(side=tk.LEFT, padx=(16, 0))

        # ================= 3.5 桌面小组件 =================
        gw = make_group("🧩 桌面小组件")
        roww = tk.Frame(gw, bg=Theme.BG_MAIN)
        roww.pack(anchor="w", padx=12, pady=(8, 2))
        widget_vars = {}
        for kind, icon, name in self.WIDGET_KINDS:
            v = tk.BooleanVar(value=bool(self._widget_spec(kind).get("on")))
            widget_vars[kind] = v
            tk.Checkbutton(roww, text=f"{icon} {name}", variable=v,
                           bg=Theme.BG_MAIN, fg=Theme.TEXT,
                           activebackground=Theme.BG_MAIN,
                           activeforeground=Theme.TEXT,
                           selectcolor=Theme.BG_PANEL, bd=0,
                           font=(UI_FONT, 10), cursor="hand2",
                           command=lambda k=kind, var=v:
                           self._widget_toggle(k, bool(var.get()))).pack(
                side=tk.LEFT, padx=(0, 20))
        tk.Label(gw, text="桌面上拖动可换位置，位置自动记住；右键小组件能刷新/移除",
                 font=(UI_FONT, 9), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT_DIM).pack(anchor="w", padx=12, pady=(0, 8))

        # ================= 3.8 第三方应用 =================
        gp = make_group("🧩 第三方应用")
        rowp = tk.Frame(gp, bg=Theme.BG_MAIN)
        rowp.pack(anchor="w", padx=12, pady=(8, 2))
        HoverButton(rowp, "📥 安装应用", lambda: self.install_plugin(parent=win),
                    Theme.BTN_PRIMARY, width=12).pack(side=tk.LEFT)
        HoverButton(rowp, "📂 打开应用文件夹", self.open_plugin_dir,
                    Theme.BTN_DEFAULT, width=15).pack(side=tk.LEFT, padx=Theme.GAP)
        HoverButton(rowp, "🧪 生成示例", lambda: self.install_plugin_sample(parent=win),
                    Theme.BTN_PURPLE, width=12).pack(side=tk.LEFT)
        tk.Label(gp, text="把 .py 放进 MiniOS\\apps 目录，文件里写 NAME / ICON / run(app) 三样东西，"
                          "就会自动出现在开始菜单，装完即时生效",
                 font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
                 justify="left", wraplength=600).pack(anchor="w", padx=12, pady=(0, 8))

        # ================= 4. MiniOS Defender =================
        gd = make_group("🛡️ MiniOS Defender")

        var_def = tk.BooleanVar(value=self.prefs.get("defender_enabled", False))
        var_mode = tk.StringVar(value=self.prefs.get("defender_mode", "warn"))

        def toggle_defender():
            self.prefs["defender_enabled"] = bool(var_def.get())
            self.save_settings()
            self.toast("Defender " + ("已启用" if var_def.get() else "已停用"), icon="🛡️")

        def set_defender_mode():
            self.prefs["defender_mode"] = var_mode.get()
            self.save_settings()

        tk.Checkbutton(gd, text="运行 Python 代码前检查危险写法",
                       variable=var_def, bg=Theme.BG_MAIN, fg=Theme.TEXT,
                       activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                       selectcolor=Theme.BG_PANEL, bd=0, font=(UI_FONT, 10),
                       cursor="hand2", command=toggle_defender
                       ).pack(anchor="w", padx=12, pady=(8, 0))

        tk.Label(gd, text="只读代码做静态检查，不执行、不改文件；关掉之后写什么都不拦。",
                 font=(UI_FONT, 9), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM,
                 anchor="w").pack(fill=tk.X, padx=16, pady=(2, 4))

        mode_row = tk.Frame(gd, bg=Theme.BG_MAIN)
        mode_row.pack(anchor="w", padx=14, pady=(0, 4))
        for value, text in (("warn", "提示（弹窗提醒后可继续）"), ("block", "拦截（高危直接禁止）")):
            tk.Radiobutton(mode_row, text=text, variable=var_mode, value=value,
                           bg=Theme.BG_MAIN, fg=Theme.TEXT,
                           activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                           selectcolor=Theme.BG_PANEL, bd=0, font=(UI_FONT, 9),
                           cursor="hand2", command=set_defender_mode
                           ).pack(side=tk.LEFT, padx=(0, 16))

        HoverButton(gd, "🛡️ 打开 Defender 扫一扫", self.defender, Theme.BTN_PURPLE,
                    width=20).pack(anchor="w", padx=12, pady=(0, 8))

        # ================= 5. 账户 =================
        g4 = make_group("🔒 账户")

        def modify_pwd():
            old = simpledialog.askstring("验证旧密码", "请输入当前登录密码：", show="*", parent=win)
            if not old:
                return
            users = self.load_users()
            if users.get(self.login_user, "") != old:
                messagebox.showerror("错误", "原密码不正确！", parent=win)
                return
            new_p = simpledialog.askstring("设置新密码", "请输入新密码：", show="*", parent=win)
            if not new_p:
                return
            try:
                lines = []
                with open(USER_DB_PATH, "r", encoding="utf-8") as f:
                    for line in f.readlines():
                        u, p = line.strip().split("|")
                        if u == self.login_user:
                            lines.append(f"{u}|{new_p}\n")
                        else:
                            lines.append(line)
                with open(USER_DB_PATH, "w", encoding="utf-8") as f:
                    f.writelines(lines)
                messagebox.showinfo("成功", "密码修改成功！下次登录请使用新密码。", parent=win)
            except Exception as e:
                messagebox.showerror("失败", str(e), parent=win)

        HoverButton(g4, "修改登录密码", modify_pwd, Theme.BTN_WARNING,
                    width=12).pack(anchor="w", padx=12, pady=(6, 8))

        # ================= 6. 关于（信息与更新入口统一收进「关于」窗口） =================
        g5 = make_group("ℹ️ 关于")
        row = tk.Frame(g5, bg=Theme.BG_MAIN)
        row.pack(fill=tk.X, padx=12, pady=(4, 8))
        tk.Label(row, text=f"{SYS_NAME} · 用户 {self.login_user or '未登录'}",
                 font=(UI_FONT, 9), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT_DIM, anchor="w").pack(side=tk.LEFT)
        # 版本 / Python / 屏幕 / 仓库 / 更新日志 / 检查更新 / 一键体检 都在「关于」里，
        # 设置里不再各放一份，避免同一件事两个入口、改一处漏一处。
        HoverButton(row, "ℹ️ 打开关于", self.about, Theme.BTN_PURPLE,
                    width=10).pack(side=tk.RIGHT)

        # 所有分组都建好之后，再把快速定位按钮插进顶部导航。
        build_quick_nav()

        # ================= 底部按钮（固定在窗口底部，不随正文滚动） =================

        def do_reset():
            if not messagebox.askyesno("恢复默认设置",
                                       "壁纸、时间格式、桌面图标显示都会回到默认，确定吗？",
                                       parent=win):
                return
            self.reset_settings()
            self.apply_wallpaper(DEFAULT_SETTINGS["wallpaper"], save=False)
            self.refresh_desktop_icons(force=True)
            self._last_time_text = ""
            messagebox.showinfo("完成", "已恢复默认设置，重新打开设置中心即可看到变化。", parent=win)
            try:
                win._on_close()
            except Exception:
                pass

        def footer_pill(text, cmd, color):
            return _ModernPill(bar, text, cmd, fill=color, fg=_pill_fg(color),
                               hover=minios_ui.shade(color, 22),
                               font=(UI_FONT, 9, "bold"), pad_x=15, height=34,
                               parent_bg=s_panel)

        # 先占住右侧「关闭」，窗口变窄也不会把关闭按钮挤出去
        p_close = footer_pill("关闭", lambda: win._on_close(), s_danger)
        p_close.pack(side=tk.RIGHT)
        bar_hint = tk.Label(bar, text="设置会自动保存到 data/settings.json",
                            font=(UI_FONT, 8), bg=s_panel, fg=s_dim)
        bar_hint.pack(side=tk.LEFT, padx=(2, 12))
        p_reset = footer_pill("恢复默认设置", do_reset, s_default)
        p_reset.pack(side=tk.LEFT, padx=(0, 8))
        p_disk = footer_pill("打开虚拟磁盘", self.file_manager, s_primary)
        p_disk.pack(side=tk.LEFT)

        def fit_footer(event=None):
            try:
                if not bar.winfo_exists():
                    return
                narrow = bar.winfo_width() < 720
                if narrow and bar_hint.winfo_ismapped():
                    bar_hint.pack_forget()
                elif not narrow and not bar_hint.winfo_ismapped():
                    bar_hint.pack(side=tk.LEFT, padx=(2, 12), before=p_reset)
            except Exception:
                pass

        bar.bind("<Configure>", fit_footer)
        win.after(60, fit_footer)

        # ---------- 长文字自动换行 ----------
        # 换成大字（字号 ×1.3）以后，原来那些「一行到底」的说明文字会超出窗口右边，
        # 直接被切掉看不见。这里给放不下的 Label / 勾选框 / 单选框算一个换行宽度。
        def wrap_texts(*_a):
            def group_width(c):
                """按所在分组（LabelFrame）的宽度算换行宽度，而不是按紧邻的小 Frame ——
                小 Frame 只有几十像素宽，按它算会把一句话切成三四行。"""
                w = c.master
                while w is not None and not isinstance(w, tk.LabelFrame):
                    w = getattr(w, "master", None)
                return (w.winfo_width() if w is not None else content.winfo_width())

            def walk(w):
                for c in w.winfo_children():
                    try:
                        if (isinstance(c, (tk.Label, tk.Checkbutton, tk.Radiobutton))
                                and str(c.cget("text") or "").strip()):
                            avail = max(220, min(group_width(c), content.winfo_width()) - 44)
                            cur = int(float(c.cget("wraplength") or 0))
                            if c.winfo_reqwidth() > avail and cur != avail:
                                c.configure(wraplength=avail)
                            elif cur and c.winfo_reqwidth() < avail // 2:
                                c.configure(wraplength=0)
                    except Exception:
                        pass
                    walk(c)
            walk(content)
            try:
                content.update_idletasks()
            except Exception:
                pass

        content.bind("<Configure>", lambda e: wrap_texts(), add="+")
        win.after(120, wrap_texts)
        win.after(500, wrap_texts)
        return win

    def _toggle_setting(self, key, var):
        """开关类设置统一入口：写内存 -> 落盘 -> 立刻刷新时间显示"""
        self.prefs[key] = bool(var.get())
        self.save_settings()
        self._last_time_text = ""
        try:
            self._refresh_time_once()
        except Exception:
            pass

    def _refresh_time_once(self):
        try:
            dt = datetime.datetime.now()
            sec = self.prefs.get("show_seconds", False)
            if self.prefs.get("clock_24h", True):
                clock = dt.strftime("%H:%M:%S" if sec else "%H:%M")
            else:
                h = dt.hour % 12 or 12
                clock = f"{h:02d}:{dt.minute:02d}"
                if sec:
                    clock += f":{dt.second:02d}"
                clock += " AM" if dt.hour < 12 else " PM"
            self._last_time_text = dt.strftime("%Y-%m-%d ") + clock
            self.time_label.config(text=self._last_time_text)
            try:
                week = "一二三四五六日"[dt.weekday()]
                self.date_label.config(text=dt.strftime("%m-%d ") + f"周{week}")
            except Exception:
                pass
        except Exception:
            pass

    def _disk_stats(self):
        """虚拟磁盘概况：(文件数, 占用字节)。设置中心和「关于」共用一份统计。"""
        try:
            names = os.listdir(DISK_PATH)
            total = sum(os.path.getsize(os.path.join(DISK_PATH, n))
                        for n in names if os.path.isfile(os.path.join(DISK_PATH, n)))
            return len(names), total
        except Exception:
            return 0, 0

    # ====================== 系统更新 ======================
    def about(self):
        """ℹ️ 关于 MiniOS：一屏看清版本、用户、仓库，顺手给几个快捷入口"""
        old = getattr(self, "_about_win", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.deiconify(); old.lift()
                    return old
            except Exception:
                pass

        s_bg, s_panel, s_border = Theme.BG_MAIN, Theme.BG_PANEL, Theme.BORDER
        s_text, s_dim = Theme.TEXT, Theme.TEXT_DIM
        s_accent, s_accent2, s_gold = Theme.ACCENT, Theme.ACCENT2, Theme.GOLD
        s_ok, s_warn, s_danger = Theme.BTN_SUCCESS, Theme.BTN_WARNING, Theme.BTN_DANGER
        s_purple, s_default = Theme.BTN_PURPLE, Theme.BTN_DEFAULT
        s_primary = Theme.BTN_PRIMARY
        s_light = _ui_lum(s_bg) > 140

        win = self.register_window(tk.Toplevel(self.root))
        win.title("ℹ️ 关于 MiniOS")
        win.configure(bg=s_bg)
        minios_ui.fit_window(win, 640, 640, min_w=560, min_h=520)
        win.resizable(False, False)

        # 顶部渐变 hero
        header = tk.Canvas(win, height=152, bg=s_panel, highlightthickness=0, bd=0)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        ver = SYS_NAME.replace("MiniOS Lite", "").strip()
        try:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            screen = f"{sw} × {sh}"
        except Exception:
            screen = "—"
        import sys as _sys
        pyver = ".".join(str(x) for x in _sys.version_info[:3])
        sub_col = minios_ui.mix(s_text, s_panel, 0.36)

        def redraw_header(event=None):
            try:
                if not header.winfo_exists():
                    return
            except Exception:
                return
            w = max(300, header.winfo_width() or 640)
            h = 152
            header.delete("all")
            _paint_hero_bg(header, w, h, s_panel, s_accent, s_accent2,
                           light=s_light, seed=1)
            # 徽标：新版图标 → 通用图标 → 线稿 → emoji
            logo_img = None
            if not self._legacy_icons_on():
                logo_img = self._settings_badge("info", s_accent, 72)
                if logo_img is None:
                    logo_img = self._icon_photo("关于 MiniOS", 68)
            if logo_img is None:
                logo_img = self._settings_glyph("info", s_accent, 44)
            if logo_img is not None:
                self._about_logo = logo_img
                header.create_image(64, 76, image=logo_img)
            else:
                header.create_text(64, 76, text="🐾", font=(UI_FONT, 30),
                                   fill=s_accent)
            tx, ty = 116, 48
            title_font = (UI_FONT, 24, "bold")
            header.create_text(tx, ty, anchor="w", text="MiniOS Lite",
                               font=title_font, fill=s_text)
            try:
                t_w = tkfont.Font(root=self.root, font=title_font).measure("MiniOS Lite")
            except Exception:
                t_w = 170
            if ver:
                px0, px1 = tx + t_w + 12, tx + t_w + 12 + 58
                py0, py1 = ty - 15, ty + 13
                pfg = _pill_fg(s_accent)
                minios_ui.draw_round_rect(header, px0, py0, px1, py1, r=10,
                                          fill=s_accent, width=0)
                header.create_text((px0 + px1) / 2, (py0 + py1) / 2, text=ver,
                                   font=("Consolas", 10, "bold"), fill=pfg)
            header.create_text(tx + 1, 83, anchor="w",
                               text="轻量 · 好玩 · 全凭兴趣维护的桌面模拟系统",
                               font=(UI_FONT, 9), fill=sub_col)
            header.create_text(tx + 1, 106, anchor="w",
                               text="Python + Tkinter  ·  GitHub 开源  ·  本地数据",
                               font=(UI_FONT, 8), fill=minios_ui.mix(sub_col, s_panel, 0.25))
            # 右侧小终端装饰
            px1r = w - 26
            px0r = px1r - 152
            if px0r > tx + 270:
                py0r, py1r = 34, 116
                if s_light:
                    pane_fill = minios_ui.mix(s_panel, "#ffffff", 0.45)
                    pane_edge = minios_ui.mix(s_border, s_panel, 0.25)
                    code_col = minios_ui.mix(s_text, s_panel, 0.25)
                else:
                    pane_fill = minios_ui.mix(s_panel, "#000000", 0.45)
                    pane_edge = minios_ui.mix(s_panel, s_accent, 0.30)
                    code_col = minios_ui.mix(s_text, s_panel, 0.22)
                minios_ui.draw_round_rect(header, px0r, py0r, px1r, py1r, r=12,
                                          fill=pane_fill, outline=pane_edge, width=1)
                for i, c in enumerate((s_danger, s_warn, s_ok)):
                    cx = px0r + 17 + i * 13
                    header.create_oval(cx - 4, py0r + 12, cx + 4, py0r + 20,
                                       fill=c, outline="")
                header.create_text(px0r + 14, py0r + 38, anchor="w",
                                   text="> python main_os.py",
                                   font=("Consolas", 8), fill=code_col)
                for i, (ln, col) in enumerate(((112, s_accent), (86, s_accent2),
                                               (126, code_col), (64, s_gold))):
                    yy = py0r + 52 + i * 12
                    header.create_line(px0r + 14, yy, px0r + 14 + ln, yy,
                                       fill=minios_ui.mix(pane_fill, col, 0.70),
                                       width=3, capstyle=tk.ROUND)

        header.bind("<Configure>", redraw_header)
        redraw_header()

        # 底部动作栏先 pack，保证窗口再矮也不会把它挤掉
        body = tk.Frame(win, bg=s_bg)
        body.pack(fill=tk.BOTH, expand=True)

        def action_btn(parent, text, cmd, color):
            return _ModernPill(parent, text, cmd, fill=color, fg=_pill_fg(color),
                               hover=minios_ui.shade(color, 22),
                               font=(UI_FONT, 9, "bold"), pad_x=15, height=34,
                               parent_bg=s_bg)

        act = tk.Frame(body, bg=s_bg)
        act.pack(side=tk.BOTTOM, fill=tk.X, padx=22, pady=(10, 16))

        def open_repo():
            try:
                import webbrowser
                webbrowser.open("https://github.com/pandajunjie/MiniOS")
            except Exception:
                messagebox.showinfo("仓库地址",
                                    "https://github.com/pandajunjie/MiniOS", parent=win)

        action_btn(act, "更新日志", self.changelog, s_purple).pack(side=tk.LEFT, padx=(0, 8))
        action_btn(act, "检查更新", self.system_update, s_primary).pack(side=tk.LEFT, padx=(0, 8))
        action_btn(act, "体检", self.doctor, s_default).pack(side=tk.LEFT, padx=(0, 8))
        action_btn(act, "仓库", open_repo, s_ok).pack(side=tk.LEFT, padx=(0, 8))
        action_btn(act, "关闭", lambda: win._on_close(), s_danger).pack(side=tk.RIGHT)

        main = tk.Frame(body, bg=s_bg)
        main.pack(fill=tk.BOTH, expand=True, padx=22, pady=(14, 0))

        # ---- 4 个概览统计卡 ----
        store = getattr(self, "app_store", None)
        apps = len(getattr(store, "installed_apps", []) or [])
        n_files, total = self._disk_stats()
        stats = tk.Frame(main, bg=s_bg)
        stats.pack(fill=tk.X)
        stat_data = (
            ("版本", ver or "—", "MiniOS Lite", s_accent),
            ("当前用户", self.login_user or "未登录", "本地账户", s_ok),
            ("已装应用", f"{apps} 个", "应用商店", s_purple),
            ("虚拟磁盘", f"{n_files} 文件", f"{total / 1024:.1f} KB", s_gold),
        )
        for i, (lab, val, sub, color) in enumerate(stat_data):
            stats.grid_columnconfigure(i, weight=1, uniform="about_stat")
            sc = tk.Frame(stats, bg=s_panel, height=84, highlightthickness=1,
                          highlightbackground=minios_ui.mix(s_border, s_panel, 0.45))
            sc.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            sc.grid_propagate(False)
            strip = tk.Frame(sc, bg=color, width=3)
            strip.pack(side=tk.LEFT, fill=tk.Y)
            inner = tk.Frame(sc, bg=s_panel)
            inner.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=12, pady=10)
            tk.Label(inner, text=lab, font=(UI_FONT, 8), bg=s_panel,
                     fg=s_dim, anchor="w").pack(anchor="w")
            tk.Label(inner, text=val, font=(UI_FONT, 13, "bold"), bg=s_panel,
                     fg=s_text, anchor="w").pack(anchor="w", pady=(2, 1))
            tk.Label(inner, text=sub, font=(UI_FONT, 8), bg=s_panel,
                     fg=minios_ui.mix(color, s_dim, 0.35), anchor="w").pack(anchor="w")

        # ---- 系统信息卡片（两列 + 仓库一行） ----
        info = tk.Frame(main, bg=s_panel, highlightthickness=1,
                        highlightbackground=minios_ui.mix(s_border, s_panel, 0.45))
        info.pack(fill=tk.X, pady=(12, 0))
        ih = tk.Frame(info, bg=s_panel)
        ih.pack(fill=tk.X, padx=14, pady=(11, 0))
        tk.Label(ih, text="🧩 运行环境", font=(UI_FONT, 10, "bold"),
                 bg=s_panel, fg=s_text, anchor="w").pack(side=tk.LEFT)
        tk.Label(ih, text="Python + Tkinter", font=("Consolas", 8),
                 bg=s_panel, fg=s_dim).pack(side=tk.RIGHT)
        tk.Frame(info, bg=minios_ui.mix(s_border, s_panel, 0.62), height=1).pack(
            fill=tk.X, padx=14, pady=(8, 4))

        grid = tk.Frame(info, bg=s_panel)
        grid.pack(fill=tk.X, padx=14, pady=(2, 10))
        grid.grid_columnconfigure(0, weight=1, uniform="about_info")
        grid.grid_columnconfigure(1, weight=1, uniform="about_info")

        def info_cell(col, row_, label, value, mono=False):
            cell = tk.Frame(grid, bg=s_panel)
            cell.grid(row=row_, column=col, sticky="nw",
                      padx=(0, 10 if col == 0 else 0), pady=5)
            tk.Label(cell, text=label, font=(UI_FONT, 8), bg=s_panel,
                     fg=s_dim, anchor="w").pack(anchor="w")
            tk.Label(cell, text=value, anchor="w",
                     font=("Consolas", 9) if mono else (UI_FONT, 9),
                     bg=s_panel, fg=s_text).pack(anchor="w", pady=(1, 0))

        font_now = self.prefs.get("ui_font") or UI_FONT
        try:
            zoom_now = float(self.prefs.get("ui_zoom", 1.0))
        except Exception:
            zoom_now = 1.0
        info_cell(0, 0, "Python 版本", pyver, mono=True)
        info_cell(1, 0, "屏幕分辨率", screen, mono=True)
        info_cell(0, 1, "当前主题", Theme.label(Theme.CURRENT))
        info_cell(1, 1, "界面字体 / 缩放", f"{font_now} · {zoom_now:.2f}×")
        repo_row = tk.Frame(grid, bg=s_panel)
        repo_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(7, 0))
        tk.Label(repo_row, text="开源仓库", font=(UI_FONT, 8), bg=s_panel,
                 fg=s_dim, anchor="w").pack(side=tk.LEFT)
        tk.Label(repo_row, text="github.com/pandajunjie/MiniOS",
                 font=("Consolas", 9), bg=s_panel, fg=s_accent,
                 anchor="e").pack(side=tk.RIGHT)

        # ---- 小彩蛋提示条 ----
        tip_bg = minios_ui.mix(s_panel, s_gold, 0.10 if not s_light else 0.16)
        tip = tk.Frame(main, bg=tip_bg, highlightthickness=1,
                       highlightbackground=minios_ui.mix(tip_bg, s_gold, 0.40))
        tip.pack(fill=tk.X, pady=(12, 0))
        tk.Frame(tip, bg=s_gold, width=3).pack(side=tk.LEFT, fill=tk.Y)
        tk.Label(tip, text="💡 小彩蛋：在桌面空白处敲 panda 试试",
                 font=(UI_FONT, 9), bg=tip_bg, fg=s_text,
                 anchor="w").pack(side=tk.LEFT, padx=12, pady=10)
        tk.Label(tip, text="Easter Egg", font=("Consolas", 8), bg=tip_bg,
                 fg=minios_ui.mix(s_gold, s_dim, 0.35)).pack(side=tk.RIGHT, padx=12)

        self._about_win = win
        return win

    def doctor(self):
        """🩺 一键体检：语法能不能过、import 的模块在不在、版本号对不对。

        「一改更新就炸」那种伤（比如主程序还在 import 已经合并掉的模块）
        不用等双击打不开才发现，这里一秒查出来。
        """
        here = os.path.dirname(os.path.abspath(__file__))
        expect = SYS_NAME.split()[-1].lstrip("v")
        try:
            from updater import health_check
        except Exception as e:
            messagebox.showerror("体检不可用", f"无法加载 updater 模块：\n{e}")
            return
        ok, problems = health_check(here, expect)
        n = len([f for f in os.listdir(here) if f.endswith(".py")])
        if ok:
            messagebox.showinfo(
                "体检通过",
                f"检查了 {n} 个 .py 文件：\n"
                f"· 语法全部编译通过\n"
                f"· 所有 import 的模块都存在\n"
                f"· 版本号与清单一致（v{expect}）\n\n"
                "可以放心用，也可以放心发更新。")
            return
        messagebox.showwarning(
            "体检查出问题",
            f"共 {len(problems)} 处，前 8 条：\n\n" +
            "\n".join("· " + p for p in problems[:8]) +
            "\n\n这些问题会导致启动报错，先别发这个版本。")

    def system_update(self):
        """打开系统更新窗口（从 GitHub 拉取新版本）"""
        try:
            from updater import open_updater
            open_updater(self)
        except Exception as e:
            messagebox.showerror("更新模块不可用",
                                 f"无法加载 updater 模块：\n{e}\n"
                                 "请确认 updater.py 与 main_os.py 在同一目录。")

    def _update_boot_notice(self):
        """启动后检查上次更新结果，有就弹一条 Toast"""
        try:
            from updater import boot_notice
            boot_notice(self)
        except Exception:
            pass


def _enable_dpi_aware():
    """按设置决定是否声明 DPI 感知。

    不声明的话，Windows 在 125%/150% 缩放屏上会把整个窗口当图片放大 —— 字边缘被插值糊掉；
    声明之后界面按真实像素画，边缘是清晰的，代价是同样的像素尺寸在屏幕上显得小一点。
    """
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            pref = json.load(f)
    except Exception:
        return False
    if not pref.get("dpi_aware", False):
        return False
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)     # per-monitor v1
        return True
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
            return True
        except Exception:
            return False


def _display_scale():
    """Windows 显示缩放（1.0 / 1.25 / 1.5 …），读不到就当 1.0"""
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Control Panel\Desktop\WindowMetrics")
        dpi = winreg.QueryValueEx(k, "AppliedDPI")[0]
        winreg.CloseKey(k)
        return round(float(dpi) / 96.0, 2)
    except Exception:
        return 1.0


# ====================== 入口 ======================
if __name__ == "__main__":
    _enable_dpi_aware()
    root = tk.Tk()
    app = MiniOSGUI(root)
    root.mainloop()
