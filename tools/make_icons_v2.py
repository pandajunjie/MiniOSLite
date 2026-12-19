# -*- coding: utf-8 -*-
"""MiniOS 图标重构：用一套统一的“夜色圆角牌 + 线性图形”重新生成应用图标。

旧的 make_icons.py 直接把 emoji 渲染成 PNG。这样做的问题是：
- 图标来自不同字体，线条粗细、留白、颜色完全不统一；
- 放到开始菜单里只能当文字前缀，不能单独作为图片显示；
- 高倍缩放时边缘容易糊。

本脚本不再依赖 emoji，而是用 Pillow 在同一块 48×48 画布上绘制：
- 2px 透明留白；
- 44×44 的深色圆角底板，按应用类别着色；
- 统一的 2px 线性图标，颜色从底板强调色取；
- 先按 4 倍尺寸绘制再 LANCZOS 缩到 48px，保证小尺寸边缘干净。

运行：
    python tools/make_icons_v2.py

输出：
    icons_data.py
    tools/_preview_v2/sheet.png
    tools/_preview_v2/<应用名>.png
"""
from __future__ import annotations

import base64
import io
import math
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
OUT = ROOT / "icons_data.py"
PREVIEW = HERE / "_preview_v2"
SIZE = 48
S = 4  # 先画 192×192，最后缩小
CANVAS = SIZE * S


# 深色底板 + 明亮线条。所有图标共用同一套色板，避免开始菜单像“emoji 大杂烩”。
PALETTES = {
    "blue":   ("#13283d", "#6dc8ff", "#b9ebff"),
    "cyan":   ("#10333a", "#5ee4d0", "#c5fff4"),
    "teal":   ("#10352f", "#75e0b0", "#d1ffe2"),
    "green":  ("#1a3423", "#8ee08a", "#dbffd1"),
    "amber":  ("#3a2a16", "#ffd072", "#fff0c2"),
    "red":    ("#3b1d26", "#ff8b9b", "#ffd6dc"),
    "rose":   ("#321d31", "#e8a6ff", "#f6dbff"),
    "violet": ("#271f45", "#c4b1ff", "#ece6ff"),
    "slate":  ("#252b36", "#b8c7dc", "#e8f0ff"),
}


# 应用名 -> (色板, 图形函数名)
SPECS = {
    "文件管理器": ("blue", "folder"),
    "记事本": ("blue", "note"),
    "计算器": ("cyan", "calculator"),
    "倒计时": ("cyan", "timer"),
    "天气预报": ("amber", "weather"),
    "守夜人协议": ("amber", "candle"),
    "门外人": ("rose", "outsider"),
    "凝视者": ("violet", "eye"),

    "小游戏合集": ("violet", "gamepad"),
    "像素鸟": ("amber", "bird"),
    "番茄钟": ("red", "tomato"),
    "待办清单": ("green", "todo"),
    "系统信息": ("slate", "monitor"),
    "世界时钟": ("cyan", "worldclock"),
    "贪吃蛇": ("green", "snake"),
    "画图工具": ("violet", "brush"),
    "俄罗斯方块": ("violet", "blocks"),
    "植物大战僵尸": ("green", "plant"),
    "记忆翻牌": ("blue", "cards"),
    "极恶病毒 (高危)": ("red", "virus"),
    "井字棋": ("cyan", "gridox"),
    "积木编程": ("amber", "puzzle"),
    "网页浏览器": ("blue", "globe"),
    "猛鬼宿舍": ("violet", "ghost"),

    "小鱼干": ("cyan", "fish"),
    "骨头": ("amber", "bone"),
    "吃的": ("amber", "bowl"),

    "App Store": ("cyan", "bag"),
    "进程管理器": ("slate", "bars"),
    "设置中心": ("slate", "gear"),
    "画图": ("violet", "brush"),
    "RGB调色盘": ("rose", "rgb"),
    "数字时钟": ("cyan", "clock"),
    "随机抽签": ("amber", "dice"),
    "猜数字": ("violet", "question"),
    "五子棋": ("slate", "gridstone"),
    "扫雷": ("slate", "mine"),
    "更换壁纸": ("blue", "wallpaper"),
    "网络状态": ("cyan", "wifi"),
    "Python 编辑器": ("blue", "code"),
    "MiniOS Defender": ("red", "shield"),
    "更新日志": ("amber", "scroll"),
    "浏览器": ("blue", "globe"),
    "关于 MiniOS": ("cyan", "info"),
    "关机": ("red", "power"),
    "锁屏": ("slate", "lock"),
    "重启": ("green", "restart"),
}

# 开始菜单顶部/搜索框/电源用的小型 UI 图标；和桌面应用图标同一套视觉语言。
UI_SPECS = {
    "user": ("blue", "user"),
    "search": ("slate", "search"),
    "power": ("red", "power"),
}


def _c(v):
    return int(round(v * S))


def _w(v=2.0):
    return max(1, int(round(v * S)))


def line(d, pts, color, width=2.0, joint="curve"):
    d.line([(_c(x), _c(y)) for x, y in pts], fill=color,
           width=_w(width), joint=joint)


def rect(d, x1, y1, x2, y2, color, width=2.0, radius=0):
    if radius:
        d.rounded_rectangle((_c(x1), _c(y1), _c(x2), _c(y2)),
                            radius=_c(radius), outline=color, width=_w(width))
    else:
        d.rectangle((_c(x1), _c(y1), _c(x2), _c(y2)),
                    outline=color, width=_w(width))


def fill_rect(d, x1, y1, x2, y2, color, radius=0):
    if radius:
        d.rounded_rectangle((_c(x1), _c(y1), _c(x2), _c(y2)),
                            radius=_c(radius), fill=color)
    else:
        d.rectangle((_c(x1), _c(y1), _c(x2), _c(y2)), fill=color)


def circle(d, x, y, r, color, width=2.0):
    d.ellipse((_c(x - r), _c(y - r), _c(x + r), _c(y + r)),
              outline=color, width=_w(width))


def fill_circle(d, x, y, r, color):
    d.ellipse((_c(x - r), _c(y - r), _c(x + r), _c(y + r)), fill=color)


def dot(d, x, y, r, color):
    fill_circle(d, x, y, r, color)


def poly(d, pts, color, width=2.0):
    d.polygon([(_c(x), _c(y)) for x, y in pts], outline=color, width=_w(width))


def arc(d, x1, y1, x2, y2, start, end, color, width=2.0):
    d.arc((_c(x1), _c(y1), _c(x2), _c(y2)), start=start, end=end,
          fill=color, width=_w(width))


# ---------------------------------------------------------------------------
# 图形
# ---------------------------------------------------------------------------

def g_folder(d, fg, soft):
    line(d, [(9, 17), (9, 14), (18, 14), (21, 17), (38, 17),
             (38, 34), (9, 34), (9, 17)], fg, 2.0)
    line(d, [(10, 21), (37, 21)], soft, 1.3)


def g_note(d, fg, soft):
    rect(d, 13, 9, 35, 39, fg, 2.0, 3)
    line(d, [(18, 17), (30, 17)], fg, 2.0)
    line(d, [(18, 23), (30, 23)], soft, 1.4)
    line(d, [(18, 29), (26, 29)], soft, 1.4)


def g_calculator(d, fg, soft):
    rect(d, 12, 8, 36, 40, fg, 2.0, 3)
    fill_rect(d, 16, 13, 32, 18, soft, 1.5)
    for yy in (24, 30, 36):
        for xx in (18, 24, 30):
            dot(d, xx, yy, 1.6, fg)


def g_timer(d, fg, soft):
    circle(d, 24, 27, 11, fg, 2.0)
    line(d, [(24, 27), (24, 20)], fg, 1.8)
    line(d, [(24, 27), (29, 30)], fg, 1.8)
    line(d, [(20, 10), (28, 10)], fg, 2.0)
    line(d, [(24, 10), (24, 13)], fg, 2.0)
    line(d, [(34, 13), (37, 16)], soft, 1.3)


def g_weather(d, fg, soft):
    circle(d, 30, 17, 5, fg, 1.8)
    line(d, [(30, 9), (30, 7)], soft, 1.4)
    line(d, [(38, 17), (40, 17)], soft, 1.4)
    # cloud
    arc(d, 9, 22, 22, 34, 160, 360, fg, 1.8)
    arc(d, 15, 17, 28, 31, 180, 345, fg, 1.8)
    line(d, [(13, 32), (34, 32)], fg, 2.0)


def g_candle(d, fg, soft):
    fill_rect(d, 17, 22, 31, 38, soft, 2)
    rect(d, 16, 22, 32, 39, fg, 1.8, 2)
    line(d, [(24, 22), (24, 17)], fg, 1.8)
    # flame
    poly(d, [(24, 8), (28, 14), (25, 18), (21, 15)], fg, 1.4)
    line(d, [(12, 41), (36, 41)], soft, 1.4)


def g_outsider(d, fg, soft):
    # door
    rect(d, 13, 8, 35, 40, fg, 2.0, 2)
    line(d, [(18, 8), (18, 40)], soft, 1.2)
    dot(d, 31, 26, 1.6, fg)
    # gap of warm light + an eye outside
    line(d, [(35, 14), (39, 14), (39, 34), (35, 34)], soft, 1.3)
    circle(d, 43, 24, 4, fg, 1.5)
    dot(d, 43, 24, 1.1, fg)


def g_eye(d, fg, soft):
    # 一只盯着你的眼睛
    line(d, [(8, 24), (14, 16), (24, 13), (34, 16), (40, 24)], fg, 2.0)
    line(d, [(8, 24), (14, 32), (24, 35), (34, 32), (40, 24)], fg, 2.0)
    circle(d, 24, 24, 6.5, fg, 1.8)
    dot(d, 24, 24, 2.6, fg)
    line(d, [(14, 13), (11, 9)], soft, 1.4)
    line(d, [(24, 11), (24, 7)], soft, 1.4)
    line(d, [(34, 13), (37, 9)], soft, 1.4)


def g_gamepad(d, fg, soft):
    fill_rect(d, 8, 18, 40, 32, soft, 5)
    rect(d, 8, 18, 40, 32, fg, 1.8, 5)
    line(d, [(16, 25), (22, 25)], fg, 2.0)
    line(d, [(19, 22), (19, 28)], fg, 2.0)
    dot(d, 30, 24, 1.5, fg)
    dot(d, 34, 28, 1.5, fg)


def g_bird(d, fg, soft):
    # chunky pixel bird
    for x, y in ((12, 20), (16, 16), (20, 12), (24, 12),
                 (28, 16), (32, 20), (20, 20), (24, 20)):
        fill_rect(d, x, y, x + 4, y + 4, fg)
    fill_rect(d, 26, 24, 34, 28, soft)
    dot(d, 29, 17, 1.2, "#1a1012")


def g_tomato(d, fg, soft):
    circle(d, 24, 26, 11, fg, 1.8)
    line(d, [(24, 16), (24, 12)], fg, 1.8)
    line(d, [(18, 14), (24, 18), (30, 14)], fg, 1.8)
    arc(d, 18, 20, 30, 32, 20, 160, soft, 1.2)


def g_todo(d, fg, soft):
    rect(d, 15, 8, 35, 39, fg, 1.8, 2)
    line(d, [(21, 8), (21, 5), (29, 5), (29, 8)], soft, 1.5)
    for yy in (17, 24, 31):
        line(d, [(19, yy), (22, yy + 3), (28, yy - 3)], fg, 1.6)
        line(d, [(30, yy), (33, yy)], soft, 1.2)


def g_monitor(d, fg, soft):
    rect(d, 8, 12, 40, 31, fg, 1.8, 2)
    line(d, [(14, 37), (34, 37)], fg, 2.0)
    line(d, [(24, 31), (24, 37)], fg, 1.8)
    line(d, [(13, 18), (22, 18)], soft, 1.3)
    line(d, [(13, 24), (18, 24)], soft, 1.3)


def g_worldclock(d, fg, soft):
    circle(d, 24, 24, 13, fg, 1.8)
    arc(d, 14, 14, 34, 34, 100, 260, soft, 1.2)
    line(d, [(24, 24), (24, 17)], fg, 1.8)
    line(d, [(24, 24), (30, 27)], fg, 1.8)
    dot(d, 24, 24, 1.2, fg)


def g_snake(d, fg, soft):
    line(d, [(12, 34), (12, 25), (20, 22), (28, 22), (33, 18),
             (33, 13)], fg, 2.2)
    dot(d, 33, 11, 2.0, soft)
    dot(d, 12, 36, 1.6, fg)
    dot(d, 13, 36, 0.6, "#102018")


def g_brush(d, fg, soft):
    line(d, [(14, 38), (31, 17)], fg, 3.0)
    line(d, [(31, 17), (36, 11)], soft, 3.6)
    poly(d, [(12, 40), (18, 38), (15, 34)], fg, 1.2)
    circle(d, 35, 9, 2.2, soft, 1.2)


def g_blocks(d, fg, soft):
    for x, y in ((10, 10), (26, 10), (10, 26), (26, 26)):
        fill_rect(d, x, y, x + 12, y + 12, fg, 2)
    fill_rect(d, 27, 27, 37, 37, soft, 2)
    line(d, [(11, 22), (21, 22)], "#ffffff", 1.0)


def g_plant(d, fg, soft):
    line(d, [(24, 40), (24, 22)], fg, 2.0)
    polygon = [(24, 28), (16, 21), (17, 16), (24, 22)]
    poly(d, polygon, fg, 1.2)
    poly(d, [(24, 25), (32, 18), (33, 13), (24, 20)], soft, 1.2)
    circle(d, 30, 12, 4, soft, 1.4)
    line(d, [(15, 40), (33, 40)], fg, 1.4)


def g_cards(d, fg, soft):
    fill_rect(d, 14, 13, 32, 37, soft, 2)
    rect(d, 14, 13, 32, 37, fg, 1.6, 2)
    rect(d, 19, 9, 37, 33, fg, 1.6, 2)
    line(d, [(24, 17), (32, 17)], fg, 1.5)
    line(d, [(24, 23), (30, 23)], soft, 1.2)


def g_virus(d, fg, soft):
    circle(d, 24, 24, 9, fg, 1.8)
    for ang in range(0, 360, 45):
        a = math.radians(ang)
        x1, y1 = 24 + 9 * math.cos(a), 24 + 9 * math.sin(a)
        x2, y2 = 24 + 14 * math.cos(a), 24 + 14 * math.sin(a)
        line(d, [(x1, y1), (x2, y2)], fg, 2.0)
    dot(d, 24, 24, 2.0, soft)


def g_gridox(d, fg, soft):
    for x in (14, 24, 34):
        line(d, [(x, 10), (x, 38)], soft, 1.0)
    for y in (10, 20, 30, 38):
        line(d, [(10, y), (38, y)], soft, 1.0)
    line(d, [(13, 13), (19, 19)], fg, 1.8)
    line(d, [(19, 13), (13, 19)], fg, 1.8)
    circle(d, 27, 27, 3, fg, 1.8)


def g_puzzle(d, fg, soft):
    fill_rect(d, 10, 10, 22, 22, fg, 2)
    fill_rect(d, 26, 10, 38, 22, soft, 2)
    fill_rect(d, 10, 26, 22, 38, soft, 2)
    fill_rect(d, 26, 26, 38, 38, fg, 2)
    dot(d, 24, 24, 2.2, "#2a1b12")


def g_globe(d, fg, soft):
    circle(d, 24, 24, 12, fg, 1.8)
    arc(d, 15, 12, 33, 36, 90, 270, soft, 1.2)
    line(d, [(24, 12), (24, 36)], soft, 1.2)
    arc(d, 14, 19, 34, 29, 0, 180, soft, 1.2)


def g_ghost(d, fg, soft):
    # head + body, then little eyes
    arc(d, 12, 10, 36, 32, 180, 360, fg, 2.0)
    line(d, [(12, 21), (12, 37), (17, 33), (21, 39), (25, 34),
             (29, 39), (34, 33), (36, 37), (36, 21)], fg, 2.0)
    dot(d, 20, 22, 1.6, soft)
    dot(d, 28, 22, 1.6, soft)


def g_fish(d, fg, soft):
    d.ellipse((_c(10), _c(20), _c(32), _c(32)), outline=fg, width=_w(1.8))
    poly(d, [(32, 22), (39, 16), (39, 34), (32, 30)], fg, 1.2)
    dot(d, 17, 24, 1.4, fg)
    line(d, [(24, 18), (27, 14)], soft, 1.2)


def g_bone(d, fg, soft):
    line(d, [(17, 29), (31, 19)], fg, 2.4)
    for x, y in ((14, 30), (17, 34), (31, 14), (34, 18)):
        dot(d, x, y, 3.2, fg)
    line(d, [(14, 34), (17, 30)], soft, 1.2)


def g_bowl(d, fg, soft):
    arc(d, 9, 20, 39, 38, 0, 180, fg, 2.0)
    line(d, [(9, 26), (39, 26)], fg, 1.4)
    line(d, [(17, 17), (20, 12)], soft, 1.2)
    line(d, [(24, 15), (27, 10)], soft, 1.2)
    line(d, [(31, 17), (34, 12)], soft, 1.2)


def g_bag(d, fg, soft):
    rect(d, 10, 17, 38, 39, fg, 1.8, 3)
    arc(d, 17, 10, 31, 24, 180, 360, fg, 1.8)
    line(d, [(17, 21), (17, 19)], soft, 1.2)
    line(d, [(31, 21), (31, 19)], soft, 1.2)
    dot(d, 24, 28, 1.5, soft)


def g_bars(d, fg, soft):
    for x, h in ((12, 12), (21, 20), (30, 28)):
        fill_rect(d, x, 38 - h, x + 6, 38, fg, 1.5)
    line(d, [(9, 41), (39, 41)], soft, 1.2)


def g_gear(d, fg, soft):
    circle(d, 24, 24, 8, fg, 2.0)
    circle(d, 24, 24, 3, soft, 1.4)
    for ang in range(0, 360, 45):
        a = math.radians(ang)
        x1, y1 = 24 + 10 * math.cos(a), 24 + 10 * math.sin(a)
        x2, y2 = 24 + 14 * math.cos(a), 24 + 14 * math.sin(a)
        line(d, [(x1, y1), (x2, y2)], fg, 2.4)


def g_rgb(d, fg, soft):
    fill_circle(d, 19, 19, 7, (255, 90, 120, 170))
    fill_circle(d, 29, 19, 7, (90, 220, 255, 170))
    fill_circle(d, 24, 28, 7, (150, 255, 130, 170))
    circle(d, 24, 23, 12, fg, 1.0)


def g_clock(d, fg, soft):
    circle(d, 24, 24, 12, fg, 1.8)
    line(d, [(24, 24), (24, 17)], fg, 1.8)
    line(d, [(24, 24), (30, 27)], fg, 1.8)
    dot(d, 24, 24, 1.3, fg)
    for ang in range(0, 360, 30):
        a = math.radians(ang)
        x1, y1 = 24 + 10 * math.cos(a), 24 + 10 * math.sin(a)
        x2, y2 = 24 + 11.5 * math.cos(a), 24 + 11.5 * math.sin(a)
        line(d, [(x1, y1), (x2, y2)], soft, 0.8)


def g_dice(d, fg, soft):
    rect(d, 11, 11, 37, 37, fg, 1.8, 3)
    for x, y in ((17, 17), (31, 17), (24, 24), (17, 31), (31, 31)):
        dot(d, x, y, 1.7, fg)
    dot(d, 24, 17, 0.8, soft)


def g_question(d, fg, soft):
    arc(d, 16, 9, 33, 27, 180, 40, fg, 2.2)
    line(d, [(28, 24), (24, 28), (24, 32)], fg, 2.0)
    dot(d, 24, 37, 1.8, fg)
    dot(d, 11, 12, 1.2, soft)


def g_gridstone(d, fg, soft):
    for x in (14, 24, 34):
        line(d, [(x, 10), (x, 38)], soft, 1.0)
    for y in (10, 20, 30, 38):
        line(d, [(10, y), (38, y)], soft, 1.0)
    fill_circle(d, 17, 17, 3.2, fg)
    circle(d, 31, 31, 3.2, fg, 1.2)


def g_mine(d, fg, soft):
    circle(d, 24, 29, 7, fg, 2.0)
    for ang in range(0, 360, 45):
        a = math.radians(ang)
        line(d, [(24 + 7 * math.cos(a), 29 + 7 * math.sin(a)),
                 (24 + 12 * math.cos(a), 29 + 12 * math.sin(a))], fg, 1.8)
    line(d, [(24, 15), (24, 10)], fg, 2.0)
    line(d, [(21, 12), (27, 12)], fg, 1.6)


def g_wallpaper(d, fg, soft):
    rect(d, 8, 10, 40, 38, fg, 1.8, 3)
    poly(d, [(10, 32), (20, 21), (27, 29), (32, 23), (39, 32)], fg, 1.2)
    circle(d, 32, 17, 3.2, soft, 1.2)
    line(d, [(10, 36), (38, 36)], soft, 1.0)


def g_wifi(d, fg, soft):
    for r in (6, 12, 18):
        arc(d, 24 - r, 25 - r, 24 + r, 25 + r, 215, 325, fg, 2.0)
    dot(d, 24, 32, 2.2, fg)
    line(d, [(24, 34), (24, 38)], soft, 1.2)


def g_code(d, fg, soft):
    rect(d, 11, 8, 37, 40, fg, 1.8, 3)
    line(d, [(19, 20), (14, 24), (19, 28)], fg, 1.8)
    line(d, [(29, 20), (34, 24), (29, 28)], fg, 1.8)
    line(d, [(26, 16), (22, 32)], soft, 1.4)


def g_shield(d, fg, soft):
    poly(d, [(24, 7), (38, 13), (35, 29), (24, 40), (13, 29), (10, 13)], fg, 2.0)
    line(d, [(18, 23), (22, 27), (31, 18)], soft, 2.0)


def g_scroll(d, fg, soft):
    fill_rect(d, 14, 10, 35, 38, soft, 2)
    rect(d, 14, 10, 35, 38, fg, 1.6, 2)
    line(d, [(19, 16), (30, 16)], fg, 1.5)
    line(d, [(19, 22), (30, 22)], fg, 1.5)
    line(d, [(19, 28), (27, 28)], fg, 1.5)
    circle(d, 13, 12, 3, fg, 1.2)
    circle(d, 36, 36, 3, fg, 1.2)


def g_info(d, fg, soft):
    circle(d, 24, 24, 13, fg, 1.8)
    dot(d, 24, 16, 2.0, fg)
    line(d, [(24, 21), (24, 32)], fg, 2.2)
    dot(d, 24, 34, 1.5, soft)


def g_power(d, fg, soft):
    arc(d, 13, 12, 35, 34, 300, 240, fg, 2.2)
    line(d, [(24, 10), (24, 23)], fg, 2.4)
    dot(d, 24, 10, 2.0, soft)


def g_lock(d, fg, soft):
    rect(d, 13, 21, 35, 39, fg, 1.8, 2)
    arc(d, 17, 9, 31, 25, 180, 360, fg, 2.0)
    dot(d, 24, 29, 2.2, fg)
    line(d, [(24, 30), (24, 34)], fg, 1.8)


def g_restart(d, fg, soft):
    arc(d, 12, 12, 36, 36, 40, 320, fg, 2.2)
    poly(d, [(34, 10), (37, 16), (31, 17)], fg, 1.2)
    dot(d, 24, 24, 2.0, soft)


def g_user(d, fg, soft):
    circle(d, 24, 16, 5, fg, 1.8)
    arc(d, 12, 20, 36, 42, 180, 360, fg, 2.0)
    line(d, [(13, 36), (35, 36)], fg, 1.8)


def g_search(d, fg, soft):
    circle(d, 20, 20, 8, fg, 2.0)
    line(d, [(26, 26), (36, 36)], fg, 2.4)
    arc(d, 14, 14, 26, 26, 120, 300, soft, 1.0)


def g_generic(d, fg, soft):
    # 未知应用也不留空：画一个统一的四角徽记
    poly(d, [(24, 8), (34, 18), (24, 28), (14, 18)], fg, 1.6)
    poly(d, [(24, 20), (34, 30), (24, 40), (14, 30)], soft, 1.2)
    dot(d, 24, 18, 1.8, fg)


GLYPHS = {
    "folder": g_folder, "note": g_note, "calculator": g_calculator,
    "timer": g_timer, "weather": g_weather, "candle": g_candle,
    "outsider": g_outsider, "eye": g_eye, "gamepad": g_gamepad, "bird": g_bird,
    "tomato": g_tomato, "todo": g_todo, "monitor": g_monitor,
    "worldclock": g_worldclock, "snake": g_snake, "brush": g_brush,
    "blocks": g_blocks, "plant": g_plant, "cards": g_cards,
    "virus": g_virus, "gridox": g_gridox, "puzzle": g_puzzle,
    "globe": g_globe, "ghost": g_ghost, "fish": g_fish,
    "bone": g_bone, "bowl": g_bowl, "bag": g_bag, "bars": g_bars,
    "gear": g_gear, "rgb": g_rgb, "clock": g_clock, "dice": g_dice,
    "question": g_question, "gridstone": g_gridstone, "mine": g_mine,
    "wallpaper": g_wallpaper, "wifi": g_wifi, "code": g_code,
    "shield": g_shield, "scroll": g_scroll, "info": g_info,
    "power": g_power, "lock": g_lock, "restart": g_restart,
    "user": g_user, "search": g_search,
    "generic": g_generic,
}


def draw_icon(name, size=SIZE):
    spec = SPECS.get(name) or UI_SPECS.get(name) or ("slate", "generic")
    palette_name, glyph_name = spec
    bg, fg, soft = PALETTES.get(palette_name, PALETTES["slate"])
    img = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 底板：统一 44×44，四角留 2px 透明边
    d.rounded_rectangle((_c(2), _c(2), _c(46), _c(46)),
                        radius=_c(11), fill=bg,
                        outline=(*_rgb(fg), 70), width=_w(0.9))
    glyph = GLYPHS.get(glyph_name, g_generic)
    try:
        glyph(d, fg, soft)
    except Exception:
        g_generic(d, fg, soft)

    return img.resize((size, size), Image.LANCZOS)


def _rgb(color):
    if isinstance(color, tuple):
        return color[:3]
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def to_b64(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def write_dict(f, var, items, indent="    "):
    f.write(f"{var} = {{\n")
    for key, b64 in items.items():
        f.write(f'{indent}"{key}": (\n')
        for i in range(0, len(b64), 96):
            f.write(f'{indent}    "{b64[i:i + 96]}"\n')
        f.write(f"{indent}),\n")
    f.write("}\n")


def load_pets():
    """保留旧的宠物帧，不把它们一起重画成应用图标。"""
    try:
        sys.path.insert(0, str(ROOT))
        import icons_data as old
        return dict(old.PETS)
    except Exception:
        return {}


def make_sheet(icons):
    PREVIEW.mkdir(parents=True, exist_ok=True)
    names = list(icons)
    cols = 7
    cell_w, cell_h = 150, 128
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), "#0b1018")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 15)
    except Exception:
        font = ImageFont.load_default()
    for i, name in enumerate(names):
        x = (i % cols) * cell_w
        y = (i // cols) * cell_h
        raw = Image.open(io.BytesIO(base64.b64decode(icons[name])))
        raw = raw.resize((72, 72), Image.LANCZOS)
        sheet.alpha_composite(raw, (x + 39, y + 18))
        d.text((x + cell_w // 2, y + 100), name, fill="#d7e0ef",
               font=font, anchor="ma")
        raw.save(PREVIEW / f"{name}.png")
    sheet.save(PREVIEW / "sheet.png")
    sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS).save(
        ROOT / "_icons_preview_v2.png")
    return PREVIEW / "sheet.png"


def main():
    icons = {}
    missing = []
    for name in SPECS:
        icons[name] = to_b64(draw_icon(name))
    # 兼容旧清单里曾经有的键，保证运行时不掉图标
    try:
        sys.path.insert(0, str(ROOT))
        import icons_data as old
        for name in old.ICONS:
            if name not in icons:
                icons[name] = to_b64(draw_icon(name))
                missing.append(name)
    except Exception:
        pass
    pets = load_pets()
    ui_icons = {name: to_b64(draw_icon(name, 32)) for name in UI_SPECS}

    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        f.write('# -*- coding: utf-8 -*-\n')
        f.write('"""MiniOS 图标（PNG base64）。由 make_icons_v2.py 生成，别手改。"""\n\n')
        write_dict(f, "ICONS", icons)
        f.write("\n")
        write_dict(f, "PETS", pets)
        f.write("\n")
        write_dict(f, "UI_ICONS", ui_icons)

    sheet = make_sheet(icons)
    print(f"生成 {len(icons)} 个应用图标，{len(pets)} 个宠物帧，{len(ui_icons)} 个 UI 图标")
    print(f"预览：{sheet}")
    print(f"写入：{OUT}（{os.path.getsize(OUT)} B）")
    if missing:
        print("旧清单中补画的键：", missing)


if __name__ == "__main__":
    main()
