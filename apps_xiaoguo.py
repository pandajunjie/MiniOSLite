# -*- coding: utf-8 -*-
"""《小国寡民》—— MiniOS Lite 内置休闲建造国家类小游戏。

纯逻辑（VillageSim）与 Tkinter 界面（XiaoguoGame）分层：
  * 45×45 大世界斜 45° 2.5D 等距沙盘：村外是云海，人口壮大逐块解锁新土地；
  * 开局两种模式：从零开始 / 旧村残骸（残破旧城墙、旧井与旧屋基）；
  * 采集 → 建造 → 人口增长 → 满意度 → 解锁建筑 → 继续采集；
  * 山匪小人在图上可见，走到墙边自动暂停并弹决策卡；
  * 三条灭国路径（粮尽 / 人散 / 城破）各自独立计时，黄纸→橙纸→红纸；
  * 年会、季节事件、随机事件、里程碑、长乐未央、编年史与史册；
  * 离线只累计四种资源，按 8 小时封顶且不超仓储上限。
"""

import json
import math
import os
import random
import re
import time
import traceback
from collections import deque
from pathlib import Path

import tkinter as tk
from tkinter import messagebox

from minios_ui import UI_FONT, fit_window, draw_round_rect, shade, mix


APP_TITLE = "小国寡民"
SAVE_VERSION = 2
OLD_GRID = 20                 # v4.3.2 及以前的 20×20 地图，读旧存档时迁移坐标

# ------------------------------ 时间尺度 ------------------------------
# 1× 下：1 天 = 30 秒，1 季 = 3 天，1 年 = 12 天 ≈ 6 分钟；4× 时 1 年 ≈ 1.5 分钟
GRID = 45                     # 45×45 大世界：初始只见中心 9×9，其余藏在云海里
HOME_C = GRID // 2            # 22：村子中心（老版本的 10,10 迁到这里）
START_RECT = (HOME_C - 4, HOME_C + 4, HOME_C - 4, HOME_C + 4)   # 初始可见 9×9
EXPANSION_SIDE_NAMES = {"E": "东边", "N": "北边", "W": "西边", "S": "南边"}
EXPANSION_SIDES = ("E", "N", "W", "S") * 3
EXPANSION_BAND = 5            # 每解锁一块，向外多 5 格
EXPANSION_CLOUD_MARGIN = 3    # 世界最外圈 3 格永远留在云海里，当远景
EXPANSION_POP_THRESHOLDS = (4, 6, 8, 10, 13, 16, 20, 24, 28, 32, 36, 40)
CELL = 28
MAP_PX = GRID * CELL          # 兼容旧别名（现在画布 796×606，地图靠相机平移）
START_HOUR = 6.0              # 开局时刻：06:00
HOURS_PER_DAY = 24
DAYS_PER_SEASON = 3
SEASONS_PER_YEAR = 4
DAYS_PER_YEAR = DAYS_PER_SEASON * SEASONS_PER_YEAR     # 12
HOURS_PER_SEASON = HOURS_PER_DAY * DAYS_PER_SEASON      # 72
HOURS_PER_YEAR = HOURS_PER_DAY * DAYS_PER_YEAR          # 288
REAL_SECONDS_PER_DAY = 30.0
GAME_HOURS_PER_REAL_SEC = HOURS_PER_DAY / REAL_SECONDS_PER_DAY   # 0.8
SPEEDS = (0, 1, 2, 4)
OFFLINE_MAX_SECONDS = 8 * 3600
AUTOSAVE_REAL_SECONDS = 8.0

SEASON_NAMES = ("春", "夏", "秋", "冬")
RES_KEYS = ("wood", "stone", "grain", "coin")
RES_NAMES = {"wood": "木材", "stone": "石料", "grain": "粮食", "coin": "铜钱"}
RES_ICONS = {"wood": "wood", "stone": "stone", "grain": "grain", "coin": "coin"}
RES_UNITS = {"wood": "木", "stone": "石", "grain": "粮", "coin": "钱"}
RES_CAPS_BASE = 200
WAREHOUSE_CAP_BONUS = 300
FOOD_PER_PERSON_HOUR = 0.025
GROWTH_BASE_CAP = 6
HOUSE_CAP_BONUS = 2
WELL_MOOD_DOC = 1
HEALTHY_CAP_PER_YARD = 3
MAX_ADAPTATIONS = 3
BANDIT_MAX = 6
BANDIT_SPEED = 1.2              # 格 / 游戏小时
SIEGE_HOURS = 12.0              # 一次拆墙的围攻时长
CITY_REPAIR_RATIO = 0.30
DEMOLISH_REFUND_RATIO = 0.50    # 拆除已建成建筑返还五成建材；城墙按剩余耐久折算
RAID_FIRST_YEAR = 5
RAID_START_MIN = 10
LONGEVITY_STEP = 50
WALL_KINDS = ("wood_wall", "stone_wall", "gate")
BARRICADE_KINDS = ("wood_wall", "stone_wall", "gate")
ADAPT_NAMES = {"fire": "火把", "ram": "攻城锤", "detour": "绕路"}
ADAPT_ICONS = {"fire": "fire", "ram": "ram", "detour": "detour"}
RAID_DIRECTIONS = ("东边", "南边", "西边", "北边")

# ------------------------------ 建筑定义 ------------------------------
# 数值说明：
#   * 木墙 4木/100HP、石墙 6石/240HP、城门 4木+4石/160HP、望楼 6木+4石/80HP、校场 8木+6石+10钱/120HP
#   * 普通山匪一次来袭拆墙预算约 25 耐久（木墙约 4 次，石墙约 9~10 次）
#   * 满意度内部按 0~100 计分，文案里的“满意度 +1”折算成 +5 分
BUILDINGS = {
    # —— 居所 ——
    "hut": {
        "name": "茅屋", "icon": "hut", "category": "居所", "cost": {"wood": 8},
        "cap": 2, "mood_doc": 0, "desc": "木架茅顶的小屋，能住 2 口人。",
        "tip": "人口增长需要空床位。",
    },
    "wood_house": {
        "name": "木屋", "icon": "wood_house", "category": "居所", "cost": {"wood": 14, "stone": 6},
        "cap": 4, "mood_doc": 1, "desc": "能住 4 口人，满意度 +1。",
        "tip": "比茅屋宽敞，住得也踏实。",
    },
    "brick_house": {
        "name": "砖房", "icon": "brick_house", "category": "居所", "cost": {"stone": 12, "coin": 8},
        "cap": 6, "mood_doc": 2, "desc": "能住 6 口人，满意度 +2。",
        "tip": "冬暖夏凉，是村里最体面的屋子。",
    },
    # —— 生产 ——
    "lumber": {
        "name": "伐木场", "icon": "lumber", "category": "生产", "cost": {"wood": 10},
        "output": "wood", "rate": 0.16, "jobs": 1,
        "desc": "每小时产木材，春天 +50%。需要 1 名工人。",
        "tip": "靠近林子，砍伐晾晒都在这里。",
    },
    "quarry": {
        "name": "采石场", "icon": "quarry", "category": "生产", "cost": {"wood": 8, "stone": 6},
        "output": "stone", "rate": 0.11, "jobs": 1,
        "desc": "每小时产石料。需要 1 名工人。",
        "tip": "凿石砌墙，全靠这一处。",
    },
    "farm": {
        "name": "农田", "icon": "farm", "category": "生产", "cost": {"wood": 6},
        "output": "grain", "rate": 0.14, "jobs": 1,
        "desc": "每小时产粮食。春耕 +50%，秋收 +100%。需要 1 名工人。",
        "tip": "放在城里受保护，放在城外要多留个心眼。",
    },
    "market": {
        "name": "集市", "icon": "market", "category": "生产", "cost": {"wood": 12, "coin": 8},
        "output": "coin", "rate": 0.08, "jobs": 1,
        "desc": "每小时产铜钱。建成后可粮钱互市。需要 1 名工人。",
        "tip": "红纸年铜钱换粮比率 1.5 倍。",
    },
    "warehouse": {
        "name": "仓库", "icon": "warehouse", "category": "生产", "cost": {"wood": 8, "stone": 4},
        "cap_bonus": WAREHOUSE_CAP_BONUS,
        "desc": "四种资源上限各 +300（初始各 200）。",
        "tip": "产出超出上限的部分会被浪费。",
    },
    # —— 公共 ——
    "well": {
        "name": "水井", "icon": "well", "category": "公共", "cost": {"stone": 10},
        "mood_doc": WELL_MOOD_DOC,
        "desc": "满意度 +1。暑热时水井效果翻倍，旱年减灾。",
        "tip": "一口井，半个村子的闲话都在这里。",
    },
    "school": {
        "name": "学堂", "icon": "school", "category": "公共", "cost": {"wood": 12, "coin": 8},
        "mood_doc": 1,
        "desc": "满意度 +1，人口增长概率提高。",
        "tip": "先生敲着戒尺，窗里传出念书声。",
    },
    "stage": {
        "name": "戏台", "icon": "stage", "category": "公共", "cost": {"wood": 16, "coin": 12},
        "mood_doc": 2,
        "desc": "满意度 +2。每年开春全村落座看一场戏。",
        "tip": "台子一搭，四乡八里都听得见锣鼓。",
    },
    "ancestral": {
        "name": "祠堂", "icon": "ancestral", "category": "公共", "cost": {"stone": 12, "coin": 10},
        "mood_doc": 1,
        "desc": "满意度 +1。冬寒口粮只增至 1.5 倍；被抢时粮食铜钱损失 -25%。",
        "tip": "香火不断，村里人心里就有底。",
    },
    # —— 防御 ——
    "wood_wall": {
        "name": "木墙", "icon": "wood_wall", "category": "防御", "cost": {"wood": 4},
        "hp": 100, "wall": True, "barrier": True, "build_hours": 4,
        "desc": "HP 100，占 1 格。可拖拽成线逐格建造；山匪火把对它 ×2。",
        "tip": "省木料，撑不了几回。",
    },
    "stone_wall": {
        "name": "石墙", "icon": "stone_wall", "category": "防御", "cost": {"stone": 6},
        "hp": 240, "wall": True, "barrier": True, "build_hours": 4,
        "desc": "HP 240，占 1 格。可拖拽成线逐格建造；山匪攻城锤对它 ×2.5。",
        "tip": "贵是贵些，能多顶几回。",
    },
    "gate": {
        "name": "城门", "icon": "gate", "category": "防御", "cost": {"wood": 4, "stone": 4},
        "hp": 160, "wall": True, "barrier": True, "build_hours": 6,
        "desc": "HP 160，建在城墙上。山匪优先攻城门；有城门时城外损失从 50% 降到 25%。",
        "tip": "一扇门，护住半个村子的收成。",
    },
    "watchtower": {
        "name": "望楼", "icon": "watchtower", "category": "防御", "cost": {"wood": 6, "stone": 4},
        "hp": 80,
        "desc": "HP 80。山匪预警从提前 1 年变 2 年；山匪会绕到离望楼最远的山边。",
        "tip": "登高望远，山那边的动静看得清楚。",
    },
    "school_yard": {
        "name": "校场", "icon": "school_yard", "category": "防御", "cost": {"wood": 8, "stone": 6, "coin": 10},
        "hp": 120,
        "desc": "HP 120。提供 3 名民兵；每名民兵抵消 1 名山匪，不占生产人手。",
        "tip": "民兵受伤后要养一年，但不会死。",
    },
}
CATEGORIES = ("居所", "生产", "公共", "防御")
CATEGORY_TINTS = {
    "居所": "#b98255",
    "生产": "#7f9a58",
    "公共": "#6d8ca8",
    "防御": "#9a6a5e",
}
QUICK_KINDS = {
    "居所": ("hut", "wood_house", "brick_house"),
    "生产": ("lumber", "quarry", "farm", "market", "warehouse"),
    "公共": ("well", "school", "stage", "ancestral"),
    "防御": ("wood_wall", "stone_wall", "gate", "watchtower", "school_yard"),
}
CATEGORY_HINTS = {
    "居所": "点格子空地即建；居所决定能住几口人。",
    "生产": "生产建筑需要 1 名村民；墙上画一条线可连续建墙。",
    "公共": "公共建筑提升满意度，各有季节妙用。",
    "防御": "木墙/石墙/城门可拖拽成线；城门与墙围满一圈才算合围。",
}

# 文案里的“满意度 +1”折算成 5 分（内部 0~100）
MOOD_DOC_SCALE = 5
MOOD_TIER_HAPPY = 60
MOOD_TIER_OK = 35

ENDING_TEXTS = {
    "grain": "仓中无粮，国人散尽。最后一间茅屋的门开着，风吹进去，没有人关。村子还在，但没有人了。",
    "people": "人一户户走了，屋一间间空了。最后走的人回头看了一眼，村口的老槐树还在，只是再没人坐在树下。",
    "walls": "山匪连破三次，村里再没人敢守夜，最后一户也搬走了。山匪没有占村，他们抢完就走了；只留下被拆开的墙，和一座空村。",
}

MILESTONE_INFO = {
    "first_hut": ("第一间茅屋", "村中搭起第一间茅屋。国号未定，暂以“永安”纪年。"),
    "first_well": ("第一口水井", "井水清冽，村人终于不用去溪边挑水了。"),
    "first_child": ("第一个孩子", "新添丁一口，村里第一次听见娃娃的哭声。"),
    "first_house": ("第一座砖房", "青砖灰瓦盖起来了，人人都绕过去看两眼。"),
    "first_wall": ("第一道墙", "墙立起来了。夜里关上门，心里踏实了一点。"),
    "first_school": ("第一声读书", "学堂里传出念书声，连山那头的鸟都安静了。"),
    "first_stage": ("戏台开锣", "戏台搭好，第一场戏开锣，全村都挤在台下。"),
    "first_ancestral": ("香火初燃", "祠堂落成，祖先的牌位有地方安放了。"),
    "enclosed": ("城墙合围", "一圈城墙首尾相连，村子终于被完整地围在了里面。"),
    "pop_100": ("百口之村", "国中人口破百，晨起炊烟连成一片。"),
    "bandit_repelled": ("山匪退却", "民兵把山匪打回了山里，村口有人放了一挂鞭炮。"),
    "meeting_10": ("十年大会", "十年大会，定下国号，大典的鼓声传出去很远。"),
    "meeting_20": ("二十年大会", "二十年了，当初的茅屋早不见了，村子还在长。"),
    "goal_guangsha": ("广厦千万间", "五年之约已成：居所翻倍，来投的人更多了。"),
    "goal_jigu": ("仓廪实", "五年之约已成：仓廪充实，冬寒不再吃掉双倍口粮。"),
    "goal_zhucheng": ("金城汤池", "五年之约已成：城墙合围，山匪拆墙速度减半。"),
    "longevity": ("长乐未央", "仓廪实，居室安，孩童在巷口追逐，老人坐在井边晒太阳。"),
}

RANDOM_EVENT_TITLES = {
    "harvest": "丰收年",
    "drought": "旱年",
    "migrants": "流民来投",
    "caravan": "商队路过",
    "blessing": "祠堂显灵",
    "child": "孩童晚归",
    "scout": "山匪探子",
}


# ------------------------------ 文本与彩色图标 ------------------------------
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]"
)


def plain_text(text):
    """去掉 emoji / 符号图标，只留下文字（Linux 下 emoji 会变成黑白，对话框统一用纯文字）。"""
    t = _EMOJI_RE.sub("", str(text))
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()


def _rounded(d, box, r, fill=None, outline=None, width=1):
    d.rounded_rectangle([int(round(v)) for v in box], radius=max(0, int(round(r))),
                        fill=fill, outline=outline, width=max(1, int(round(width))))


def make_icon_image(name, size=18):
    """用 Pillow 手绘一个彩色小图标（抗锯齿），跨平台不再依赖黑白 emoji 字体。"""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    try:
        S = max(48, int(size) * 4)
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)

        def pt(x, y):
            return (x * S, y * S)

        def box(x0, y0, x1, y1):
            return [x0 * S, y0 * S, x1 * S, y1 * S]

        def ell(x0, y0, x1, y1, fill, outline=None, width=0.02):
            d.ellipse(box(x0, y0, x1, y1), fill=fill, outline=outline,
                      width=max(1, int(round(width * S))) if outline else 0)

        def poly(points, fill, outline=None, width=0.02):
            d.polygon([pt(x, y) for x, y in points], fill=fill)
            if outline:
                d.line([pt(x, y) for x, y in points + [points[0]]], fill=outline,
                       width=max(1, int(round(width * S))), joint="curve")

        def line(points, fill, width=0.06):
            d.line([pt(x, y) for x, y in points], fill=fill,
                   width=max(1, int(round(width * S))), joint="curve")

        def rrect(x0, y0, x1, y1, r, fill, outline=None, width=0.025):
            _rounded(d, box(x0, y0, x1, y1), r * S, fill=fill, outline=outline,
                     width=max(1, int(round(width * S))) if outline else 1)

        def arc(x0, y0, x1, y1, start, end, fill, width=0.06):
            d.arc(box(x0, y0, x1, y1), start=start, end=end, fill=fill,
                  width=max(1, int(round(width * S))))

        if name == "wood":
            rrect(.06, .30, .94, .58, .14, "#8f5d33", "#623d1f", .035)
            ell(.08, .31, .30, .57, "#ddb47e", "#623d1f", .03)
            ell(.14, .37, .24, .51, "#c69660", None)
            rrect(.14, .57, .96, .85, .14, "#a46d3b", "#623d1f", .035)
            ell(.16, .58, .38, .84, "#e3bc87", "#623d1f", .03)
            ell(.22, .64, .32, .78, "#c69660", None)
            poly([(.66, .30), (.78, .08), (.92, .24), (.80, .36)], "#6fa85a", "#3f7238", .025)
            line([(.78, .32), (.80, .20)], "#3f7238", .03)
        elif name == "stone":
            poly([(.08, .76), (.16, .42), (.36, .24), (.64, .22), (.84, .42), (.92, .74), (.72, .86), (.25, .86)],
                 "#6f8b9c", "#435b6a", .035)
            poly([(.16, .42), (.36, .24), (.64, .22), (.52, .44), (.28, .52)], "#b8d0da")
            poly([(.52, .44), (.64, .22), (.84, .42), (.70, .60)], "#8faebe")
            ell(.68, .66, .92, .90, "#9fb6be", "#4e6670", .03)
            ell(.26, .36, .36, .43, "#e8f4f6", None)
            ell(.12, .80, .28, .92, "#7fae5b", "#4b7537", .02)
        elif name == "grain":
            line([(.50, .94), (.50, .30)], "#4f8a45", .06)
            poly([(.48, .74), (.20, .56), (.34, .82), (.48, .82)], "#78a955", "#3d6d3a", .025)
            poly([(.52, .66), (.80, .46), (.68, .74), (.52, .76)], "#8cb760", "#3d6d3a", .025)
            for cx, cy in ((.50, .18), (.34, .28), (.66, .28), (.30, .44), (.70, .44), (.42, .34), (.58, .34)):
                ell(cx - .085, cy - .12, cx + .085, cy + .12, "#f0bd45", "#a56f1d", .025)
                line([(cx, cy - .05), (cx, cy + .05)], "#c88d28", .025)
        elif name == "coin":
            ell(.08, .08, .92, .92, "#f2c23f", "#9a6a14", .045)
            ell(.20, .17, .80, .82, "#f9d95f", None)
            rrect(.34, .34, .66, .66, .04, "#b98322", "#80600f", .03)
            rrect(.42, .42, .58, .58, .01, "#fff0b0", None)
            ell(.26, .22, .44, .34, "#fff5c9", None)
        elif name in ("hut", "wood_house", "brick_house"):
            door = "#5a3a22"
            if name == "hut":
                wall, roof, roof2, trim, door = "#e7d3a8", "#d59a41", "#bd7e2f", "#7d5a35", "#5a3a22"
                poly([(.18, .94), (.82, .94), (.78, .52), (.22, .52)], wall, trim, .035)
                poly([(.06, .54), (.50, .10), (.94, .54)], roof, "#7c4f27", .04)
                poly([(.50, .10), (.94, .54), (.50, .50)], roof2)
                line([(.18, .52), (.82, .52)], "#ecc984", .025)
            elif name == "wood_house":
                wall, roof, roof2, trim = "#ecd5b0", "#9a5a3a", "#7f452c", "#5e3a22"
                rrect(.18, .46, .82, .94, .03, wall, trim, .035)
                poly([(.06, .50), (.26, .16), (.74, .16), (.94, .50)], roof, "#5e3824", .04)
                poly([(.26, .16), (.74, .16), (.50, .08), (.06, .50)], roof2)
            else:
                wall, roof, roof2, trim = "#c9d1d0", "#a34f40", "#813a31", "#5b3830"
                rrect(.16, .44, .84, .94, .02, wall, trim, .035)
                for yy in (.58, .72, .86):
                    line([(.18, yy), (.82, yy)], "#8d9998", .025)
                poly([(.05, .48), (.24, .14), (.76, .14), (.95, .48)], roof, "#5c2a24", .04)
            rrect(.34, .66, .63, .94, .02, door, "#3d2718", .025)
            rrect(.68, .62, .79, .74, .015, "#f6dc86", "#8c6b34", .02)
        elif name == "lumber":
            rrect(.08, .56, .86, .82, .12, "#9a6637", "#5e3d21", .035)
            ell(.08, .56, .28, .82, "#dfb47d", "#5e3d21", .03)
            rrect(.18, .28, .94, .54, .12, "#b07a45", "#5e3d21", .035)
            ell(.74, .28, .94, .54, "#e7c08b", "#5e3d21", .03)
            poly([(.30, .28), (.38, .06), (.64, .08), (.66, .30)], "#9aa5a8", "#4f5a5e", .03)
            line([(.48, .28), (.48, .08)], "#6d797c", .03)
        elif name == "quarry":
            poly([(.08, .86), (.16, .52), (.38, .34), (.64, .42), (.82, .68), (.76, .88)], "#929a9c", "#51595b", .035)
            poly([(.16, .52), (.38, .34), (.64, .42), (.46, .58)], "#c4ccca")
            line([(.34, .78), (.80, .20)], "#8b5c33", .07)
            arc(.36, .06, .94, .56, 195, 330, "#566166", .09)
            arc(.40, .10, .90, .52, 195, 330, "#b7c1c4", .05)
        elif name == "farm":
            rrect(.08, .56, .92, .90, .06, "#86a853", "#4e6d35", .035)
            for yy in (.64, .74, .84):
                line([(.14, yy), (.86, yy)], "#b9874d", .035)
            line([(.50, .58), (.50, .16)], "#4a7c3d", .05)
            for cx, cy in ((.50, .12), (.38, .24), (.62, .24), (.42, .36), (.58, .36)):
                ell(cx - .075, cy - .1, cx + .075, cy + .1, "#f0bd45", "#9c6a1c", .02)
        elif name == "market":
            rrect(.14, .40, .86, .90, .03, "#d8b684", "#6d4a2d", .035)
            for x in (.20, .50, .80):
                line([(x, .42), (x, .92)], "#7c5435", .055)
            poly([(.08, .42), (.22, .14), (.78, .14), (.92, .42)], "#c64a3c", "#7c2b22", .035)
            for x0, x1 in ((.22, .36), (.50, .64)):
                poly([(x0, .20), (x1, .20), (x1 + .04, .41), (x0 + .04, .41)], "#f5ead2")
            rrect(.28, .58, .72, .74, .04, "#e7c26f", "#8a6524", .025)
        elif name == "warehouse":
            rrect(.14, .42, .86, .92, .03, "#c8a77a", "#695035", .035)
            poly([(.06, .46), (.24, .14), (.76, .14), (.94, .46)], "#8c5d3f", "#563622", .04)
            rrect(.34, .58, .66, .92, .02, "#6c4a2f", "#422b1a", .03)
            line([(.50, .60), (.50, .90)], "#d8b37f", .035)
            line([(.36, .76), (.64, .76)], "#d8b37f", .035)
        elif name == "well":
            ell(.16, .48, .84, .88, "#9a958a", "#5e594f", .035)
            ell(.22, .38, .78, .66, "#d1cabe", "#5e594f", .03)
            ell(.30, .42, .70, .60, "#4f98b5", "#2e6a82", .03)
            line([(.22, .42), (.22, .18)], "#7a5435", .055)
            line([(.78, .42), (.78, .18)], "#7a5435", .055)
            poly([(.10, .20), (.50, .04), (.90, .20)], "#b95d3b", "#6f3624", .035)
            line([(.22, .30), (.78, .30)], "#6a472d", .035)
        elif name == "school":
            poly([(.06, .32), (.46, .40), (.50, .88), (.10, .78)], "#f6f1e4", "#7d6c50", .03)
            poly([(.94, .32), (.54, .40), (.50, .88), (.90, .78)], "#e7dfcf", "#7d6c50", .03)
            line([(.50, .40), (.50, .88)], "#8f7a58", .035)
            for i, y in enumerate((.46, .58, .70)):
                line([(.15, y), (.40, y + .055)], "#9aa7b1", .025)
                line([(.60, y + .055), (.85, y)], "#9aa7b1", .025)
            poly([(.46, .16), (.58, .16), (.58, .54), (.52, .46), (.46, .54)], "#cf4e40", "#7e2b24", .025)
        elif name == "stage":
            rrect(.08, .12, .92, .90, .03, "#8f332c", "#571d1a", .035)
            poly([(.08, .12), (.42, .12), (.30, .42), (.16, .48), (.08, .42)], "#c74238")
            poly([(.92, .12), (.58, .12), (.70, .42), (.84, .48), (.92, .42)], "#c74238")
            ell(.34, .38, .66, .76, "#f2cf7a", "#7c5a20", .03)
            ell(.30, .46, .42, .58, "#2f2622", None)
            ell(.58, .46, .70, .58, "#2f2622", None)
            arc(.38, .50, .62, .70, 20, 160, "#6d3b24", .05)
            line([(.10, .88), (.90, .88)], "#5e2a22", .05)
        elif name == "ancestral":
            poly([(.06, .40), (.18, .24), (.50, .10), (.82, .24), (.94, .40), (.76, .36), (.50, .26), (.24, .36)],
                 "#5f8265", "#344e3a", .035)
            rrect(.20, .42, .80, .86, .02, "#e2d2b2", "#6e573d", .03)
            for x in (.30, .50, .70):
                line([(x, .44), (x, .84)], "#a84436", .06)
            rrect(.06, .84, .94, .94, .03, "#bfa77f", "#6e573d", .03)
            ell(.46, .64, .54, .74, "#d69a3a", None)
            line([(.50, .48), (.50, .62)], "#8d6a3c", .03)
        elif name == "wood_wall":
            for x in (.20, .50, .80):
                rrect(x - .10, .12, x + .10, .92, .03, "#b98049", "#5e3d22", .03)
                line([(x - .03, .22), (x - .03, .82)], "#d7a56d", .022)
            for y in (.34, .72):
                rrect(.06, y - .07, .94, y + .07, .025, "#8e5e33", "#54351d", .03)
        elif name == "stone_wall":
            rrect(.06, .16, .94, .92, .03, "#7f99a9", "#435b69", .035)
            for row, y in enumerate((.36, .56, .76)):
                line([(.08, y), (.92, y)], "#46606f", .025)
                xs = (.30, .66) if row % 2 == 0 else (.18, .52, .82)
                for x in xs:
                    line([(x, y - .18), (x, y)], "#46606f", .025)
            line([(.10, .22), (.88, .22)], "#c6dbe3", .03)
            # 墙根青苔，避免石墙图标看起来像黑白
            ell(.10, .78, .34, .94, "#78a957", "#466f36", .025)
            ell(.66, .80, .90, .94, "#86b562", "#466f36", .025)
            line([(.20, .80), (.28, .86)], "#c1e09f", .025)
        elif name == "gate":
            rrect(.08, .24, .92, .94, .03, "#a7a39b", "#55514a", .035)
            poly([(.18, .90), (.18, .52), (.50, .32), (.82, .52), (.82, .90)], "#4d3322", "#2c1c11", .035)
            for x in (.14, .86):
                line([(x, .28), (x, .90)], "#777268", .03)
            for x, y in ((.38, .60), (.62, .60), (.50, .74)):
                ell(x - .045, y - .045, x + .045, y + .045, "#e7bd4d", "#8d6a1d", .02)
        elif name == "watchtower":
            poly([(.32, .94), (.40, .30), (.60, .30), (.68, .94)], "#b27e4b", "#5e3e22", .035)
            for y in (.46, .62, .78):
                line([(.38, y), (.62, y)], "#7a532d", .03)
            poly([(.24, .32), (.50, .08), (.76, .32)], "#7a4c34", "#462919", .035)
            line([(.50, .08), (.50, .01)], "#5c3d24", .025)
            poly([(.52, .04), (.86, .12), (.52, .20)], "#cf463a", "#7d241c", .025)
            line([(.40, .50), (.60, .50)], "#e7bd6c", .03)
        elif name == "school_yard":
            ell(.10, .10, .90, .90, "#f4e8cf", "#7c4a35", .035)
            ell(.24, .24, .76, .76, "#cf4a3d", None)
            ell(.36, .36, .64, .64, "#f4e8cf", None)
            ell(.44, .44, .56, .56, "#cf4a3d", None)
            line([(.78, .78), (.96, .96)], "#7b5a38", .045)
            poly([(.74, .80), (.86, .82), (.82, .96), (.72, .90)], "#7fa45a")
        elif name == "village":
            poly([(.02, .78), (.28, .48), (.98, .48), (.72, .78)], "#7ea55e", None)
            rrect(.20, .44, .48, .80, .03, "#f1ddb8", "#6c4a2e", .035)
            poly([(.12, .48), (.34, .20), (.56, .48)], "#d69a43", "#774b26", .035)
            rrect(.56, .52, .82, .82, .03, "#e8d6bd", "#6c4a2e", .03)
            poly([(.48, .56), (.69, .28), (.90, .56)], "#a95842", "#5e2f23", .035)
            rrect(.30, .62, .40, .80, .01, "#5c3a22", None)
        elif name == "people":
            ell(.08, .28, .44, .64, "#f2c9a2", "#8c5a3c", .03)
            ell(.14, .16, .38, .40, "#5b4638", None)
            rrect(.04, .56, .48, .94, .12, "#5f8a9c", "#365a69", .03)
            ell(.54, .26, .90, .62, "#f2c9a2", "#8c5a3c", .03)
            ell(.60, .14, .84, .38, "#6c4a32", None)
            rrect(.50, .54, .94, .94, .12, "#b46b4f", "#6e3b2b", .03)
        elif name in ("happy", "ok", "bad"):
            face = {"happy": "#f4c84d", "ok": "#e8c97d", "bad": "#d98d74"}[name]
            ell(.08, .08, .92, .92, face, "#7a5a22", .04)
            ell(.30, .36, .40, .48, "#4a3520", None)
            ell(.60, .36, .70, .48, "#4a3520", None)
            if name == "happy":
                arc(.28, .40, .72, .78, 20, 160, "#5a3a20", .055)
            elif name == "ok":
                line([(.34, .66), (.66, .66)], "#5a3a20", .055)
            else:
                arc(.28, .64, .72, .94, 200, 340, "#5a3a20", .055)
            ell(.24, .54, .34, .60, "#e68b78" if name != "bad" else "#bd6a58", None)
            ell(.66, .54, .76, .60, "#e68b78" if name != "bad" else "#bd6a58", None)
        elif name == "scroll":
            rrect(.14, .12, .86, .90, .06, "#f0e0bb", "#8c6d45", .035)
            rrect(.06, .12, .94, .26, .07, "#c9a46c", "#7e5d38", .03)
            rrect(.06, .76, .94, .90, .07, "#c9a46c", "#7e5d38", .03)
            for yy in (.38, .50, .62):
                line([(.26, yy), (.74, yy)], "#a58960", .03)
            line([(.50, .14), (.50, .88)], "#bf4e3e", .05)
        elif name == "repair":
            line([(.26, .76), (.72, .28)], "#8b5a2f", .13)
            line([(.26, .76), (.72, .28)], "#c28a4d", .08)
            arc(.42, .04, .96, .58, 185, 335, "#7e8a8f", .11)
            arc(.46, .09, .90, .52, 195, 325, "#c3ced2", .06)
        elif name == "demolish":
            line([(.22, .84), (.72, .26)], "#8b5a2f", .10)
            arc(.22, .08, .94, .60, 195, 340, "#5c676c", .10)
            arc(.28, .13, .88, .54, 200, 332, "#c6d1d5", .055)
            poly([(.16, .80), (.30, .92), (.22, .98), (.08, .90)], "#6f4a2e")
        elif name == "fire":
            poly([(.50, .04), (.72, .34), (.84, .60), (.72, .86), (.50, .96), (.26, .86), (.14, .58), (.30, .40)],
                 "#d9532f", "#8c2d1a", .035)
            poly([(.50, .30), (.64, .52), (.62, .74), (.50, .86), (.36, .74), (.38, .52)],
                 "#f5b93e", None)
            poly([(.50, .50), (.56, .64), (.50, .78), (.44, .64)], "#fff0a8", None)
        elif name == "ram":
            rrect(.10, .36, .82, .66, .10, "#8c5b32", "#58391e", .035)
            ell(.68, .26, .96, .76, "#8b969b", "#4b555a", .035)
            ell(.76, .36, .92, .66, "#c2ccd0", "#59646a", .025)
            for x in (.24, .44, .64):
                line([(x, .38), (x, .64)], "#4f3320", .035)
        elif name == "detour":
            arc(.10, .12, .90, .88, 35, 300, "#4f8fb0", .115)
            poly([(.22, .18), (.42, .20), (.27, .36)], "#3f7794")
            ell(.34, .34, .50, .50, "#f1c84f", "#8f6a1c", .03)
        elif name == "sprout":
            ell(.16, .72, .84, .92, "#9c7a52", None)
            line([(.50, .80), (.50, .40)], "#4f8d44", .065)
            poly([(.48, .56), (.12, .36), (.28, .64), (.48, .68)], "#6ca453", "#386b36", .03)
            poly([(.52, .48), (.88, .24), (.74, .56), (.52, .62)], "#84b85b", "#386b36", .03)
            ell(.42, .26, .62, .44, "#a7cd6b", "#4f7e3f", .03)
        elif name == "ruin":
            rrect(.10, .36, .42, .90, .02, "#cdbb9c", "#6b563d", .035)
            rrect(.42, .22, .62, .90, .02, "#b39d7b", "#6b563d", .035)
            poly([(.58, .58), (.80, .46), (.92, .90), (.58, .90)], "#c2aa84", "#6b563d", .035)
            poly([(.26, .66), (.34, .40), (.42, .62)], "#eadcc0", None)
            # 断墙上的青苔与小草，让旧村残骸图标带一点生气
            line([(.16, .92), (.86, .92)], "#6f9a4e", .06)
            ell(.56, .24, .72, .36, "#7fb05a", "#4d763a", .025)
            line([(.22, .38), (.26, .30)], "#6c9a4a", .04)
            line([(.26, .40), (.32, .33)], "#6c9a4a", .04)
            rrect(.68, .68, .80, .86, .02, "#d99a4e", "#7a4d24", .03)
        elif name == "pause":
            rrect(.24, .18, .42, .82, .04, "#f0e2c2", None)
            rrect(.58, .18, .76, .82, .04, "#f0e2c2", None)
        else:
            ell(.18, .18, .82, .82, "#c9a46c", "#6d4e2c", .04)
        return im.resize((int(size), int(size)), Image.LANCZOS)
    except Exception:
        return None


def _cn_digit(n):
    return "零一二三四五六七八九"[n]


def cn_year(n):
    """年份转中文数字：1→元，2→二，10→十，17→十七，20→二十，105→一百零五。"""
    n = int(max(1, n))
    if n == 1:
        return "元"
    if n < 10:
        return _cn_digit(n)
    units = ["", "十", "百", "千"]
    digits = []
    s = str(n)
    length = len(s)
    for i, ch in enumerate(s):
        d = int(ch)
        pos = length - 1 - i
        if d == 0:
            if digits and digits[-1] != "零":
                digits.append("零")
            continue
        digits.append(_cn_digit(d) + units[pos])
    out = "".join(digits).rstrip("零")
    if out.startswith("一十"):
        out = out[1:]
    return out


def cell_key(r, c):
    return f"{int(r)},{int(c)}"


def key_cell(key):
    a, b = key.split(",")
    return int(a), int(b)


def in_grid(r, c):
    return 0 <= r < GRID and 0 <= c < GRID


def cost_text(cost):
    parts = []
    for k in RES_KEYS:
        if cost.get(k):
            parts.append(f"{cost[k]}{RES_UNITS[k]}")
    return " ".join(parts) if parts else "免费"


def _bresenham(r0, c0, r1, c1):
    pts = []
    dr = abs(r1 - r0)
    dc = abs(c1 - c0)
    sr = 1 if r1 >= r0 else -1
    sc = 1 if c1 >= c0 else -1
    err = dr - dc
    r, c = r0, c0
    while True:
        pts.append((r, c))
        if r == r1 and c == c1:
            break
        e2 = err * 2
        if e2 > -dc:
            err -= dc
            r += sr
        if e2 < dr:
            err += dr
            c += sc
    return pts


# ======================================================================
#                             纯逻辑：VillageSim
# ======================================================================


class VillageSim:
    """《小国寡民》全部规则逻辑，不依赖任何界面控件。"""

    def __init__(self, rng=None, load_save=True, save_path=None, now_func=None,
                 push_intro=True):
        self.rng = rng if rng is not None else random.Random()
        self.save_path = Path(save_path) if save_path else Path(SAVE_PATH)
        self.now_func = now_func if now_func is not None else time.time
        self._inside_cache = None
        self.loaded_from_save = False
        self.last_offline_gain = {k: 0.0 for k in RES_KEYS}
        self.archive = []
        self._init_defaults()
        if load_save:
            loaded = False
            try:
                if self.save_path.exists():
                    with open(self.save_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    self._load_state(data)
                    loaded = True
                    self.loaded_from_save = True
            except Exception:
                loaded = False
            if loaded:
                elapsed = max(0.0, self.now_func() - float(self.saved_real_ts or 0.0))
                self.last_offline_gain = self.apply_offline(elapsed)
                self.saved_real_ts = self.now_func()
                gain_sum = sum(self.last_offline_gain.values())
                if gain_sum > 0.5:
                    lines = []
                    for k in RES_KEYS:
                        g = self.last_offline_gain.get(k, 0.0)
                        if g >= 0.5:
                            lines.append(f"{RES_NAMES[k]} +{int(g)}")
                    if lines:
                        lines.append("（离线最多累计 8 小时，且不会超过仓库上限；不扣口粮、不推进年份、不触发山匪。）")
                        self._push_dialog("info", "离线收成", lines, tone="parchment",
                                          options=[{"id": "ok", "label": "收下"}])
                return
        self.new_game(keep_archive=False, push_intro=push_intro)

    # ------------------------- 初始状态 / 存档 -------------------------
    def _init_defaults(self):
        self.version = SAVE_VERSION
        self.grid_size = GRID
        self.unlocked_rect = list(START_RECT)   # [r0, r1, c0, c1] 当前云海散开的土地
        self.expansion_step = 0                 # 已解锁块数
        self.last_unlock = None
        self.total_hours = START_HOUR
        self.saved_real_ts = float(self.now_func())
        self._next_uid = 1
        self._next_dialog_id = 1
        self.resources = {"wood": 60.0, "stone": 30.0, "grain": 50.0, "coin": 15.0}
        self.buildings = {}
        self.wall_queue = []
        self.population = []
        self.peak_pop = 0
        self.nation = "永安"
        self.chronicle = []
        self.milestones = []
        self.milestone_ids = []
        self.archive = list(getattr(self, "archive", []) or [])
        self.start_mode = "scratch"
        self.grain_prod_year = 0.0
        self.grain_need_year = 0.0
        self.pop_year_start = 0
        self.year_breached = False
        self.last_raid_year = None
        self.next_raid_year = RAID_FIRST_YEAR
        self.warned_raid_year = None
        self.planned_raid_year = None
        self.greed_level = 0
        self.goodwill_level = 0
        self.adaptations = []
        self.paths = {
            "grain": {"streak": 0, "level": 0},
            "people": {"streak": 0, "level": 0},
            "walls": {"streak": 0, "level": 0},
        }
        self.red_paths = []
        self.raid = None
        self.injured_militia = []
        self.mood_bonuses = []          # [{"label","value","until"}]
        self.growth_bonus_until = 0.0
        self.goal = None
        self.goal_buffs = {"growth": False, "winter": False, "wall": False}
        self.red_food_discount_people = 0
        self.red_food_discount_until = 0.0
        self.child_event_off = False
        self.red_event_year = None
        self.drought_until = 0.0
        self.meeting_ref = None
        self.pending_dialogs = []
        self.frozen = False
        self.game_over = False
        self.ending_path = None

    def new_game(self, keep_archive=True, push_intro=True, mode="scratch"):
        archive = [dict(r) for r in self.archive] if keep_archive else []
        self._init_defaults()
        self.archive = archive
        self._inside_cache = None
        if mode not in GAME_MODES:
            mode = "scratch"
        self.start_mode = mode
        # 初始：王二、李婶和村里第一间茅屋（地图中心）
        hut = self._make_building("hut", HOME_C, HOME_C)
        self.next_raid_year = RAID_FIRST_YEAR
        self.injured_militia = []
        for nm in ("王二", "李婶"):
            self.population.append({"name": nm, "home": hut["uid"], "job": None})
        if mode == "ruins":
            self._apply_ruins_start()
        self._assign_jobs()
        self.peak_pop = len(self.population)
        self.pop_year_start = len(self.population)
        if mode == "ruins":
            self._log("旧村的石墙还歪歪斜斜立着，王二和李婶清出一间茅屋，在残垣里重新落了脚。",
                      tag="开篇")
        else:
            self._log(f"{self.nation}{cn_year(self.year)}年，春。王二和李婶在村中搭起第一间茅屋，算是落了脚。",
                      tag="开篇")
        if push_intro:
            self._unlock_milestone("first_hut")
        self.frozen = bool(self.pending_dialogs)

    def _apply_ruins_start(self):
        """旧村残骸开局：旧石墙 / 旧城门 / 断壁 / 旧井，以及少量旧屋基装饰。"""
        self.resources = {"wood": 46.0, "stone": 26.0, "grain": 46.0, "coin": 12.0}
        off = HOME_C - 10
        for r, c, kind, frac in RUIN_WALLS:
            r, c = r + off, c + off
            if self.building_at(r, c) is not None:
                continue
            b = self._make_building(kind, r, c)
            b["hp"] = float(b["max_hp"]) * float(frac)
            b["from_ruin"] = True
        # 一口还冒着水的旧井
        if self.building_at(HOME_C - 1, HOME_C - 1) is None:
            old_well = self._make_building("well", HOME_C - 1, HOME_C - 1)
            old_well["from_ruin"] = True
        self._inside_cache = None

    def _load_state(self, data):
        self._init_defaults()
        old_ver = int(data.get("version", 1) or 1)
        old_grid = int(data.get("grid_size", OLD_GRID) or OLD_GRID)
        old_map = (old_ver < 2) or (old_grid != GRID) or ("unlocked_rect" not in data)
        transient = {"version", "loaded_from_save"}
        for k, v in data.items():
            if k in transient:
                continue
            setattr(self, k, v)
        # 兼容缺省字段
        for k in ("wood", "stone", "grain", "coin"):
            self.resources.setdefault(k, 0.0)
        for p in ("grain", "people", "walls"):
            self.paths.setdefault(p, {"streak": 0, "level": 0})
        self.goal_buffs = dict({"growth": False, "winter": False, "wall": False},
                               **(self.goal_buffs or {}))
        # v4.4 大世界迁移：把老 20×20 存档整体平移到 45×45 地图中心，
        # 老地图 20×20 全部保留为已解锁土地（12..31），村子、墙、山匪都不丢。
        if old_map and old_grid == OLD_GRID:
            sh = HOME_C - (OLD_GRID // 2)   # 22 - 10 = 12
            new_buildings = {}
            for b in self.buildings.values():
                b["r"] = int(b["r"]) + sh
                b["c"] = int(b["c"]) + sh
                new_buildings[cell_key(b["r"], b["c"])] = b
            self.buildings = new_buildings
            for item in self.wall_queue:
                item["r"] = int(item["r"]) + sh
                item["c"] = int(item["c"]) + sh
                item["key"] = cell_key(item["r"], item["c"])
            rp = getattr(self, "raid", None)
            if isinstance(rp, dict):
                if isinstance(rp.get("spawn"), (list, tuple)):
                    rp["spawn"] = [int(rp["spawn"][0]) + sh, int(rp["spawn"][1]) + sh]
                if isinstance(rp.get("path"), list):
                    rp["path"] = [[int(p[0]) + sh, int(p[1]) + sh] for p in rp["path"]]
                if rp.get("target_key"):
                    tr, tc = key_cell(rp["target_key"])
                    rp["target_key"] = cell_key(tr + sh, tc + sh)
            self.unlocked_rect = [sh, sh + OLD_GRID - 1, sh, sh + OLD_GRID - 1]
            self.expansion_step = 0
            self.grid_size = GRID
            self._log("村外云雾翻涌，老村子搬进了更大的天地（旧地图 20×20 完整保留）。", tag="村务")
        else:
            # 新存档：校正解锁矩形，至少包住所有已建建筑
            ur = getattr(self, "unlocked_rect", None)
            try:
                r0, r1, c0, c1 = [int(v) for v in ur]
            except Exception:
                r0, r1, c0, c1 = list(START_RECT)
            r0 = max(0, min(r0, GRID - 1)); r1 = max(0, min(r1, GRID - 1))
            c0 = max(0, min(c0, GRID - 1)); c1 = max(0, min(c1, GRID - 1))
            if r0 > r1: r0, r1 = r1, r0
            if c0 > c1: c0, c1 = c1, c0
            for b in self.buildings.values():
                r0 = min(r0, int(b["r"])); r1 = max(r1, int(b["r"]))
                c0 = min(c0, int(b["c"])); c1 = max(c1, int(b["c"]))
            for item in self.wall_queue:
                r0 = min(r0, int(item["r"])); r1 = max(r1, int(item["r"]))
                c0 = min(c0, int(item["c"])); c1 = max(c1, int(item["c"]))
            self.unlocked_rect = [r0, r1, c0, c1]
            self.expansion_step = int(getattr(self, "expansion_step", 0) or 0)
            self.grid_size = GRID
        # v4.3 之前存的旧村残骸没有 from_ruin 标记：按残骸坐标补上，避免拆旧墙白拿石料
        if getattr(self, "start_mode", "scratch") == "ruins":
            off = HOME_C - 10
            for rr, cc, kd, _frac in RUIN_WALLS:
                rb = self.building_at(rr + off, cc + off)
                if rb is not None and rb.get("kind") == kd and "from_ruin" not in rb:
                    rb["from_ruin"] = True
            ob = self.building_at(HOME_C - 1, HOME_C - 1)
            if ob is not None and ob.get("kind") == "well" and "from_ruin" not in ob:
                ob["from_ruin"] = True
        self._inside_cache = None
        self.frozen = bool(self.pending_dialogs) or bool(self.game_over)

    def to_dict(self):
        skip = {"rng", "save_path", "now_func", "_inside_cache", "last_offline_gain",
                "loaded_from_save"}
        out = {k: v for k, v in self.__dict__.items() if k not in skip}
        out["version"] = SAVE_VERSION
        return out

    def save(self):
        try:
            self.saved_real_ts = float(self.now_func())
            self.save_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.save_path.with_suffix(self.save_path.suffix + ".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.save_path)
            return True
        except Exception:
            return False

    def apply_offline(self, elapsed_seconds):
        gains = {k: 0.0 for k in RES_KEYS}
        if elapsed_seconds is None or elapsed_seconds < 1.0:
            return gains
        # 已灭国、或正卡在山匪决策时不结算离线收益
        if self.game_over or self.raid is not None:
            return gains
        real = min(float(elapsed_seconds), OFFLINE_MAX_SECONDS)
        hours = real * GAME_HOURS_PER_REAL_SEC
        rates = self._production_rates()
        cap = self.storage_cap()
        for k in RES_KEYS:
            raw = rates.get(k, 0.0) * hours
            if raw <= 0:
                continue
            before = self.resources.get(k, 0.0)
            after = min(cap, before + raw)
            if after > before:
                self.resources[k] = after
                gains[k] = after - before
        return gains

    def restart_after_ending(self, mode="scratch"):
        arc = [dict(r) for r in self.archive]
        self._init_defaults()
        self.archive = arc
        self.new_game(keep_archive=True, push_intro=True, mode=mode)
        self.save()

    # ------------------------- 时间 / 纪元 -------------------------
    @property
    def day_index(self):
        return int(self.total_hours // HOURS_PER_DAY)

    @property
    def year(self):
        return 1 + self.day_index // DAYS_PER_YEAR

    @property
    def season_idx(self):
        return (self.day_index % DAYS_PER_YEAR) // DAYS_PER_SEASON

    @property
    def season_name(self):
        return SEASON_NAMES[self.season_idx]

    @property
    def day_of_season(self):
        return (self.day_index % DAYS_PER_SEASON) + 1

    @property
    def day_of_year(self):
        return (self.day_index % DAYS_PER_YEAR) + 1

    @property
    def hour(self):
        return int(self.total_hours % HOURS_PER_DAY)

    @property
    def minute(self):
        return int(((self.total_hours % 1.0) * 60.0) % 60)

    @property
    def clock_str(self):
        return f"{self.hour:02d}:{self.minute:02d}"

    @property
    def era_str(self):
        return f"{self.nation}{cn_year(self.year)}年 · {self.season_name} · 第{self.day_of_season}天"

    @property
    def red_active(self):
        return bool(self.red_paths)

    def _log(self, text, tag="村务"):
        self.chronicle.append({
            "year": self.year, "season": self.season_name, "text": text, "tag": tag,
        })
        if len(self.chronicle) > 800:
            self.chronicle = self.chronicle[-800:]

    # ------------------------- 弹窗队列 -------------------------
    def _push_dialog(self, kind, title, body, tone="parchment", options=None,
                     meta=None, persistent=False):
        if isinstance(body, str):
            body = [body]
        if not options:
            options = [{"id": "ok", "label": "知道了", "desc": ""}]
        dlg = {
            "id": self._next_dialog_id,
            "kind": kind,
            "title": title,
            "body": list(body),
            "tone": tone,
            "options": options,
            "meta": dict(meta or {}),
            "persistent": bool(persistent),
        }
        self._next_dialog_id += 1
        self.pending_dialogs.append(dlg)
        self.frozen = True
        return dlg

    def resolve_dialog(self, dialog_id, choice="ok"):
        """处理当前最前面的弹窗；ending 持久卡片不通过这里关闭。"""
        if not self.pending_dialogs:
            return False
        dlg = self.pending_dialogs[0]
        if dlg["id"] != dialog_id:
            return False
        if dlg.get("persistent"):
            return False
        self.pending_dialogs.pop(0)
        handler = getattr(self, "_resolve_" + str(dlg["kind"]), None)
        if handler is not None:
            handler(dlg, choice)
        self.frozen = bool(self.pending_dialogs) or bool(self.game_over)
        return True

    # ------------------------- 资源 / 仓储 -------------------------
    def storage_cap(self):
        n = sum(1 for b in self.buildings.values() if b["kind"] == "warehouse")
        return RES_CAPS_BASE + WAREHOUSE_CAP_BONUS * n

    def can_afford(self, cost):
        return all(self.resources.get(k, 0.0) + 1e-9 >= v for k, v in cost.items() if v)

    def _pay(self, cost):
        for k, v in cost.items():
            if v:
                self.resources[k] = max(0.0, self.resources.get(k, 0.0) - v)

    def _gain(self, key, amount, cap=True):
        if amount <= 0:
            return 0.0
        before = self.resources.get(key, 0.0)
        after = before + amount
        if cap:
            after = min(self.storage_cap(), after)
        after = max(0.0, after)
        self.resources[key] = after
        return after - before

    # ------------------------- 云海与外扩土地 -------------------------
    def is_unlocked(self, r, c):
        r0, r1, c0, c1 = self.unlocked_rect
        return r0 <= r <= r1 and c0 <= c <= c1

    def _next_expansion_plan(self):
        """算出下一块要解锁的土地；方向按 东→北→西→南 轮转，已到云海边缘就跳过。"""
        if getattr(self, "expansion_step", 0) >= len(EXPANSION_POP_THRESHOLDS):
            return None
        r0, r1, c0, c1 = self.unlocked_rect
        lo, hi = EXPANSION_CLOUD_MARGIN, GRID - 1 - EXPANSION_CLOUD_MARGIN
        side = None
        nr0, nr1, nc0, nc1 = r0, r1, c0, c1
        for off in range(4):
            cand = EXPANSION_SIDES[(self.expansion_step + off) % 4]
            a0, a1, b0, b1 = r0, r1, c0, c1
            if cand == "E" and b1 < hi:
                b1 = min(hi, b1 + EXPANSION_BAND)
            elif cand == "W" and b0 > lo:
                b0 = max(lo, b0 - EXPANSION_BAND)
            elif cand == "N" and a0 > lo:
                a0 = max(lo, a0 - EXPANSION_BAND)
            elif cand == "S" and a1 < hi:
                a1 = min(hi, a1 + EXPANSION_BAND)
            else:
                continue
            side, nr0, nr1, nc0, nc1 = cand, a0, a1, b0, b1
            break
        if side is None:
            return None
        step = int(getattr(self, "expansion_step", 0))
        threshold = EXPANSION_POP_THRESHOLDS[min(step, len(EXPANSION_POP_THRESHOLDS) - 1)]
        new_cells = (nr1 - nr0 + 1) * (nc1 - nc0 + 1) - (r1 - r0 + 1) * (c1 - c0 + 1)
        # 新地块中心：用于解锁后镜头看向新开的土地
        fr, fc = (nr0 + nr1) / 2.0, (nc0 + nc1) / 2.0
        if side == "E":
            fr, fc = (r0 + r1) / 2.0, (c1 + nc1) / 2.0
        elif side == "W":
            fr, fc = (r0 + r1) / 2.0, (c0 + nc0) / 2.0
        elif side == "N":
            fr, fc = (r0 + nr0) / 2.0, (c0 + c1) / 2.0
        elif side == "S":
            fr, fc = (r1 + nr1) / 2.0, (c0 + c1) / 2.0
        return {
            "step": step, "threshold": int(threshold), "side": side,
            "dir": EXPANSION_SIDE_NAMES[side], "rect": [nr0, nr1, nc0, nc1],
            "added": int(new_cells), "focus": (fr, fc),
            "size": (nr1 - nr0 + 1, nc1 - nc0 + 1),
        }

    def next_expansion_info(self):
        plan = self._next_expansion_plan()
        if plan is None:
            return None
        r0, r1, c0, c1 = self.unlocked_rect
        return {
            "step": plan["step"] + 1, "threshold": plan["threshold"],
            "side": plan["side"], "dir": plan["dir"], "added": plan["added"],
            "size": plan["size"],
        }

    def _check_expansions(self):
        """人口达到阈值就解锁下一块土地；可能一次跨过多个阈值（读旧档时）。"""
        unlocked = []
        while not self.game_over:
            plan = self._next_expansion_plan()
            if plan is None:
                break
            if len(self.population) < plan["threshold"]:
                break
            self.unlocked_rect = list(plan["rect"])
            self.expansion_step = int(self.expansion_step) + 1
            self._inside_cache = None
            info = dict(plan)
            info["step"] = self.expansion_step
            info["size"] = (plan["rect"][1] - plan["rect"][0] + 1,
                            plan["rect"][3] - plan["rect"][2] + 1)
            self.last_unlock = info
            self._log(f"村外{info['dir']}的云雾散开，解锁了一块新土地（+{info['added']} 格，已探明 {info['size'][0]}×{info['size'][1]}）。",
                      tag="里")
            unlocked.append(info)
        return unlocked

    # ------------------------- 建筑 / 地图 -------------------------
    def _make_building(self, kind, r, c):
        info = BUILDINGS[kind]
        b = {
            "kind": kind,
            "r": int(r), "c": int(c),
            "uid": self._next_uid,
            "hp": float(info.get("hp", 100)),
            "max_hp": float(info.get("hp", 100)),
        }
        self._next_uid += 1
        self.buildings[cell_key(r, c)] = b
        if info.get("barrier"):
            self._inside_cache = None
        return b

    def building_at(self, r, c):
        return self.buildings.get(cell_key(r, c))

    def queued_at(self, r, c):
        key = cell_key(r, c)
        for item in self.wall_queue:
            if item["key"] == key:
                return item
        return None

    def count_kind(self, kind):
        return sum(1 for b in self.buildings.values() if b["kind"] == kind)

    def building_by_uid(self, uid):
        for b in self.buildings.values():
            if b["uid"] == uid:
                return b
        return None

    def housing_capacity(self):
        return sum(BUILDINGS[b["kind"]].get("cap", 0) for b in self.buildings.values())

    def free_beds(self):
        return max(0, self.housing_capacity() - len(self.population))

    def _next_uid_value(self, uid):
        return uid

    @property
    def inside_set(self):
        if self._inside_cache is not None:
            return self._inside_cache
        barriers = set()
        for key, b in self.buildings.items():
            if b["kind"] in BARRICADE_KINDS and b["hp"] > 1e-6:
                barriers.add(key)
        outside = set()
        q = deque()
        for r in range(GRID):
            for c in (0, GRID - 1):
                k = cell_key(r, c)
                if k not in barriers and k not in outside:
                    outside.add(k)
                    q.append((r, c))
        for c in range(GRID):
            for r in (0, GRID - 1):
                k = cell_key(r, c)
                if k not in barriers and k not in outside:
                    outside.add(k)
                    q.append((r, c))
        while q:
            r, c = q.popleft()
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nr, nc = r + dr, c + dc
                if not in_grid(nr, nc):
                    continue
                nk = cell_key(nr, nc)
                if nk in barriers or nk in outside:
                    continue
                outside.add(nk)
                q.append((nr, nc))
        inside = set()
        for r in range(GRID):
            for c in range(GRID):
                k = cell_key(r, c)
                if k not in barriers and k not in outside:
                    inside.add(k)
        self._inside_cache = inside
        return inside

    def is_inside(self, r, c):
        return cell_key(r, c) in self.inside_set

    def is_enclosed(self):
        return bool(self.inside_set)

    def has_standing_barrier(self):
        return any(b["kind"] in BARRICADE_KINDS and b["hp"] > 1e-6
                   for b in self.buildings.values())

    def has_standing_gate(self):
        return any(b["kind"] == "gate" and b["hp"] > 1e-6 for b in self.buildings.values())

    def repair_cost_for(self, b):
        if b["kind"] not in WALL_KINDS:
            return {}
        missing = max(0.0, b["max_hp"] - b["hp"])
        if missing <= 1e-6:
            return {}
        frac = missing / max(1.0, b["max_hp"])
        cost = {}
        for k, amt in BUILDINGS[b["kind"]]["cost"].items():
            v = math.ceil(amt * CITY_REPAIR_RATIO * frac - 1e-9)
            cost[k] = max(1, int(v))
        return cost

    def repair_all_cost(self):
        total = {}
        for b in self.buildings.values():
            for k, v in self.repair_cost_for(b).items():
                total[k] = total.get(k, 0) + v
        return total

    def repair_all(self):
        cost = self.repair_all_cost()
        if not cost:
            return False, "城墙都完好着。"
        if not self.can_afford(cost):
            return False, f"修墙需要 {cost_text(cost)}，仓里不够。"
        self._pay(cost)
        for b in self.buildings.values():
            if b["kind"] in WALL_KINDS and b["hp"] < b["max_hp"]:
                b["hp"] = b["max_hp"]
        self._inside_cache = None
        self._log(f"修补城墙，花费 {cost_text(cost)}。", tag="村务")
        return True, f"城墙已全部修满，花费 {cost_text(cost)}。"

    def repair_building(self, r, c):
        b = self.building_at(r, c)
        if not b or b["kind"] not in WALL_KINDS:
            return False, "这里没有可修的墙。"
        cost = self.repair_cost_for(b)
        if not cost:
            return False, "这面墙完好无损。"
        if not self.can_afford(cost):
            return False, f"修这面墙需要 {cost_text(cost)}。"
        self._pay(cost)
        b["hp"] = b["max_hp"]
        self._inside_cache = None
        self._log(f"修好了{self.cell_name(r, c)}的{BUILDINGS[b['kind']]['name']}。", tag="村务")
        return True, f"修好了，花费 {cost_text(cost)}。"

    # ------------------------------ 拆除 ------------------------------
    def demolish_refund_for(self, b):
        """拆掉已建成建筑可回收的建材：普通建筑五成，城墙按剩余耐久折算；旧村残骸不返还。"""
        if b.get("from_ruin"):
            return {}
        info = BUILDINGS.get(b["kind"])
        if not info:
            return {}
        frac = 1.0
        if info.get("wall"):
            frac = max(0.0, min(1.0, float(b.get("hp", 0.0)) / max(1.0, float(b.get("max_hp", 1.0)))))
        refund = {}
        for k, v in info.get("cost", {}).items():
            amt = int(math.floor(float(v) * DEMOLISH_REFUND_RATIO * frac + 1e-9))
            if amt > 0:
                refund[k] = amt
        return refund

    def _demolish_residents(self, b):
        return [p for p in self.population if p.get("home") == b["uid"]]

    def _demolish_free_beds_excluding(self, uid):
        occ = {}
        for p in self.population:
            h = p.get("home")
            if h != uid:
                occ[h] = occ.get(h, 0) + 1
        free = 0
        for ob in self.buildings.values():
            if ob["uid"] == uid:
                continue
            cap = BUILDINGS[ob["kind"]].get("cap", 0)
            if cap:
                free += max(0, cap - occ.get(ob["uid"], 0))
        return free

    def demolish_block_reason(self, r, c):
        if self.game_over:
            return "这一局已经结束了。"
        b = self.building_at(r, c)
        if b is None:
            return "这里没有可拆的建筑。"
        if self.raid is not None:
            return "山匪还在村里，等这一阵过去再拆。"
        residents = self._demolish_residents(b)
        if residents:
            free = self._demolish_free_beds_excluding(b["uid"])
            if free < len(residents):
                return f"还有 {len(residents)} 口人住在这里，别的屋子腾不出空床；先盖够房子再拆。"
        return ""

    def demolish_preview(self, r, c):
        b = self.building_at(r, c)
        if b is None:
            return {"ok": False, "reason": "这里没有可拆的建筑。", "name": "", "kind": None,
                    "refund": {}, "residents": [], "from_ruin": False}
        info = BUILDINGS[b["kind"]]
        reason = self.demolish_block_reason(r, c)
        residents = self._demolish_residents(b)
        pv = {
            "ok": not reason,
            "reason": reason,
            "name": info["name"],
            "kind": b["kind"],
            "refund": self.demolish_refund_for(b),
            "residents": [p.get("name", "") for p in residents],
            "from_ruin": bool(b.get("from_ruin")),
        }
        if b["kind"] == "warehouse":
            new_cap = max(RES_CAPS_BASE, self.storage_cap() - WAREHOUSE_CAP_BONUS)
            overflow = {}
            for k in RES_KEYS:
                over = self.resources.get(k, 0.0) - new_cap
                if over > 0.5:
                    overflow[k] = over
            pv["cap_after"] = new_cap
            pv["overflow"] = overflow
        return pv

    def demolish_building(self, r, c):
        reason = self.demolish_block_reason(r, c)
        if reason:
            return False, reason
        b = self.building_at(r, c)
        info = BUILDINGS[b["kind"]]
        uid = b["uid"]
        refund = self.demolish_refund_for(b)
        residents = self._demolish_residents(b)
        del self.buildings[cell_key(r, c)]
        self._inside_cache = None
        # 仓库拆掉后先按新上限收拢库存
        if b["kind"] == "warehouse":
            cap = self.storage_cap()
            for k in RES_KEYS:
                if self.resources.get(k, 0.0) > cap:
                    self.resources[k] = float(cap)
        # 让原住户搬进其他有空床的屋子
        moved_names = []
        if residents:
            occ = {}
            for p in self.population:
                if p.get("home") != uid:
                    occ[p.get("home")] = occ.get(p.get("home"), 0) + 1
            for p in residents:
                target = None
                for hb in sorted(self.buildings.values(), key=lambda x: x["uid"]):
                    cap = BUILDINGS[hb["kind"]].get("cap", 0)
                    if cap and occ.get(hb["uid"], 0) < cap:
                        target = hb
                        break
                if target is not None:
                    p["home"] = target["uid"]
                    occ[target["uid"]] = occ.get(target["uid"], 0) + 1
                    moved_names.append(p.get("name", ""))
        # 回收旧料（仓满时多出的会浪费）
        got = {}
        for k, amt in refund.items():
            gained = self._gain(k, amt)
            whole = int(math.floor(gained + 1e-6))
            if whole > 0:
                got[k] = whole
        # 拆掉最后一座校场时，受伤民兵名册一并清空
        if b["kind"] == "school_yard" and self.count_kind("school_yard") == 0:
            self.injured_militia = []
        self._assign_jobs()
        pos = self.cell_name(r, c)
        msg = f"拆掉了{pos}的{info['name']}。"
        if got:
            msg += f"回收 {cost_text(got)}。"
        if moved_names:
            shown = "、".join(moved_names[:4])
            if len(moved_names) > 4:
                shown += f" 等 {len(moved_names)} 口"
            msg += f"{shown}搬进了别的屋子。"
        self._log(msg, tag="村务")
        return True, msg

    def ask_demolish(self, r, c):
        pv = self.demolish_preview(r, c)
        if not pv["ok"]:
            return False, pv["reason"]
        lines = [f"确定拆掉{self.cell_name(r, c)}的{pv['name']}吗？拆了就没了，改不回来。"]
        if pv.get("from_ruin"):
            lines.append("这是旧村留下的残骸，拆掉没有材料返还。")
        elif pv["refund"]:
            lines.append(f"拆下后能回收：{cost_text(pv['refund'])}（仓里放不下的部分会浪费）。")
        else:
            lines.append("这座建筑已经残破得拆不出可用的材料。")
        if pv["residents"]:
            names = "、".join(pv["residents"][:5])
            if len(pv["residents"]) > 5:
                names += f" 等 {len(pv['residents'])} 口"
            lines.append(f"住在里面的 {names} 会搬到其他空床位。")
        if pv["kind"] in WALL_KINDS:
            if self.is_enclosed():
                lines.append("墙一拆，城墙可能不再合围，城内格子会失去保护。")
            else:
                lines.append("拆掉后这格就空出来了，可以重新建别的。")
        if pv["kind"] == "warehouse":
            cap_after = pv.get("cap_after", RES_CAPS_BASE)
            lines.append(f"拆掉后仓储上限降为 {cap_after}。")
            overflow = pv.get("overflow") or {}
            if overflow:
                bits = "、".join(f"{RES_NAMES[k]} {int(overflow[k])}" for k in RES_KEYS if k in overflow)
                lines.append(f"超出的部分会散失：{bits}。")
        if pv["kind"] == "school_yard" and self.count_kind("school_yard") == 1:
            lines.append("这是最后一座校场，拆掉后民兵会解散。")
        self._push_dialog(
            "confirm_demolish", f"拆除{pv['name']}？", lines, tone="parchment",
            options=[
                {"id": "confirm", "label": "拆掉", "desc": "确认拆除这块地上的建筑。"},
                {"id": "cancel", "label": "留着", "desc": "先不拆，回去想想。"},
            ],
            meta={"r": int(r), "c": int(c)},
        )
        return True, ""

    def cell_name(self, r, c):
        return f"第{r + 1}排第{c + 1}列"

    def build_instant(self, r, c, kind):
        info = BUILDINGS.get(kind)
        if not info:
            return False, "没有这种建筑。"
        if info.get("wall"):
            return False, "城墙需要排队建造。"
        if not in_grid(r, c):
            return False, "这里出了地图边界。"
        if not self.is_unlocked(r, c):
            return False, "云雾还没散开，这块地还没解锁。"
        if self.building_at(r, c) is not None:
            return False, "这格已经盖了房子。"
        if self.queued_at(r, c) is not None:
            return False, "这格已经排了墙。"
        if not self.can_afford(info["cost"]):
            return False, f"建造{info['name']}需要 {cost_text(info['cost'])}，仓里不够。"
        self._pay(info["cost"])
        self._make_building(kind, r, c)
        self._on_building_completed(kind, r, c)
        return True, f"{info['name']}建好了。"

    def queue_wall(self, r, c, kind):
        info = BUILDINGS.get(kind)
        if not info or not info.get("wall"):
            return False, "这不是城墙建筑。"
        if not in_grid(r, c):
            return False, "这里出了地图边界。"
        if not self.is_unlocked(r, c):
            return False, "云雾还没散开，这块地还没解锁。"
        if self.building_at(r, c) is not None:
            return False, "这格已经有建筑了。"
        if self.queued_at(r, c) is not None:
            return False, "这格已经在排队了。"
        if not self.can_afford(info["cost"]):
            return False, f"{info['name']}需要 {cost_text(info['cost'])}，仓里不够。"
        self._pay(info["cost"])
        self.wall_queue.append({
            "key": cell_key(r, c), "r": int(r), "c": int(c), "kind": kind,
            "hours_total": float(info["build_hours"]),
            "hours_left": float(info["build_hours"]),
        })
        return True, f"已排队：{info['name']}（{info['build_hours']} 游戏小时）"

    def cancel_queued_wall(self, r, c):
        key = cell_key(r, c)
        for i, item in enumerate(self.wall_queue):
            if item["key"] == key:
                self.wall_queue.pop(i)
                info = BUILDINGS[item["kind"]]
                for k, v in info["cost"].items():
                    self._gain(k, v)
                self._assign_jobs()
                return True, f"取消建造，退回 {cost_text(info['cost'])}。"
        return False, "这格没有排队的墙。"

    def _on_building_completed(self, kind, r, c):
        info = BUILDINGS[kind]
        if info.get("jobs"):
            self._assign_jobs()
        if kind in ("wood_wall", "stone_wall", "gate"):
            self._inside_cache = None
            if "first_wall" not in self.milestone_ids:
                self._unlock_milestone("first_wall")
            if self.is_enclosed() and "enclosed" not in self.milestone_ids:
                self._unlock_milestone("enclosed")
            return
        if kind == "well":
            self._try_milestone("first_well")
        elif kind == "school":
            self._try_milestone("first_school")
        elif kind == "stage":
            self._try_milestone("first_stage")
        elif kind == "ancestral":
            self._try_milestone("first_ancestral")
        elif kind == "brick_house":
            self._try_milestone("first_house")
        elif kind == "watchtower":
            self._maybe_warn_raid()

    def _try_milestone(self, mid, body=None, tag="里", title=None):
        if mid in self.milestone_ids:
            return False
        return self._unlock_milestone(mid, body=body, tag=tag, title=title)

    def _unlock_milestone(self, mid, body=None, tag="里", title=None):
        if mid in self.milestone_ids:
            return False
        if mid == "longevity":
            title = title or "长乐未央"
            body = body or MILESTONE_INFO["longevity"][1]
        else:
            t, b = MILESTONE_INFO.get(mid, (title or mid, body or ""))
            title = title or t
            body = body or b
        text = f"{self.nation}{cn_year(self.year)}年，{self.season_name}。{body}"
        rec = {
            "tag": tag, "id": mid, "title": title, "text": text,
            "year": self.year, "season": self.season_name,
        }
        self.milestones.append(rec)
        self.milestone_ids.append(mid)
        self._log(f"【{tag}】{title}——{body}", tag=tag)
        if mid == "longevity":
            self._push_dialog("longevity", "长乐未央", [text], tone="parchment",
                              options=[{"id": "ok", "label": "继续走下去"}],
                              meta={"years": self.year})
        else:
            self._push_dialog("milestone", f"{title}", [text], tone="parchment",
                              options=[{"id": "ok", "label": "收进史册"}],
                              meta={"id": mid})
        return True

    # ------------------------- 人口 / 满意度 -------------------------
    def _assign_jobs(self):
        valid_uids = {b["uid"] for b in self.buildings.values() if BUILDINGS[b["kind"]].get("jobs")}
        for p in self.population:
            if p.get("job") not in valid_uids:
                p["job"] = None
        taken = {p["job"] for p in self.population if p.get("job")}
        prod = sorted(
            (b for b in self.buildings.values() if BUILDINGS[b["kind"]].get("jobs")),
            key=lambda x: x["uid"],
        )
        for b in prod:
            if b["uid"] in taken:
                continue
            idle = next((p for p in self.population if not p.get("job")), None)
            if idle is None:
                break
            idle["job"] = b["uid"]
            taken.add(b["uid"])

    def _make_name(self):
        pool = [
            "狗剩", "大柱", "小禾", "阿福", "阿满", "石头", "铁蛋", "二丫", "春妮", "秋生",
            "水生", "木生", "金宝", "银锁", "来福", "有田", "有粮", "招娣", "盼儿", "念祖",
            "栓子", "顺子", "根子", "满仓", "小满", "谷雨", "立夏", "青梅", "竹生", "松年",
            "杏儿", "枣花", "麦穗", "稻香", "南山", "北生", "长庚", "阿牛", "阿驴", "小翠",
            "老蔫", "二柱", "三娃", "四喜", "五斤", "六顺", "七巧", "八斗", "九斤", "十全",
        ]
        used = {p["name"] for p in self.population}
        free = [n for n in pool if n not in used]
        if free:
            return self.rng.choice(free)
        base = self.rng.choice(pool)
        i = 2
        while f"{base}{i}" in used:
            i += 1
        return f"{base}{i}"

    def _first_house_with_space(self):
        occ = {}
        for p in self.population:
            occ[p.get("home")] = occ.get(p.get("home"), 0) + 1
        for b in sorted(self.buildings.values(), key=lambda x: x["uid"]):
            cap = BUILDINGS[b["kind"]].get("cap", 0)
            if cap and occ.get(b["uid"], 0) < cap:
                return b
        return None

    def _add_person(self, name=None, source="born", home=None):
        house = home or self._first_house_with_space()
        if house is None:
            return None
        name = name or self._make_name()
        existing = {p["name"] for p in self.population}
        if name in existing:
            i = 2
            base = name
            while f"{base}{i}" in existing:
                i += 1
            name = f"{base}{i}"
        person = {"name": name, "home": house["uid"], "job": None, "source": source}
        self.population.append(person)
        self.peak_pop = max(self.peak_pop, len(self.population))
        if self.housing_capacity() < len(self.population):
            # 理论上不会发生；若发生，回滚
            self.population.pop()
            return None
        self._assign_jobs()
        if len(self.population) >= 100 and "pop_100" not in self.milestone_ids:
            self._unlock_milestone("pop_100")
        return person

    def _remove_people(self, n, reason=""):
        removed = []
        for _ in range(n):
            if len(self.population) <= 1:
                break
            # 优先送走没活干的，再送走最后来的
            idx = None
            for i in range(len(self.population) - 1, -1, -1):
                if not self.population[i].get("job"):
                    idx = i
                    break
            if idx is None:
                idx = len(self.population) - 1
            removed.append(self.population.pop(idx))
        self._assign_jobs()
        return removed

    def _has_working_well(self, wells=None):
        wells = self.count_kind("well") if wells is None else wells
        if wells <= 0:
            return False
        working = {p.get("job") for p in self.population if p.get("job")}
        return True  # 水井不需要工人；保留参数供季节计算复用

    def satisfaction_score(self):
        pop = len(self.population)
        score = 50.0
        counts = {}
        for b in self.buildings.values():
            counts[b["kind"]] = counts.get(b["kind"], 0) + 1
        for kind, num in counts.items():
            md = BUILDINGS[kind].get("mood_doc", 0)
            if md:
                score += num * md * MOOD_DOC_SCALE
        # 水井暑热效果翻倍（额外再 +5）
        if self.season_idx == 1 and counts.get("well", 0) > 0:
            score += counts["well"] * MOOD_DOC_SCALE
        # 季节
        if self.season_idx in (1, 3):
            score -= 1 * MOOD_DOC_SCALE
        # 拥挤：没床位时的临时浮分
        if pop > self.housing_capacity():
            score -= 5
        # 官员 / 粮食
        cap = self.storage_cap()
        if self.resources.get("grain", 0.0) < max(1.0, pop * 0.5):
            score -= 5
        elif self.resources.get("grain", 0.0) > cap * 0.75 and cap > 0:
            score += 1
        # 粮尽路径：红纸 -10，橙纸/黄纸统一在下面按最高档扣
        level = max(self.paths[p]["level"] for p in ("grain", "people", "walls"))
        if level == 1:
            score -= 1 * MOOD_DOC_SCALE
        elif level == 2:
            score -= 2 * MOOD_DOC_SCALE
        elif level >= 3:
            score -= 2 * MOOD_DOC_SCALE
            if "grain" in self.red_paths:
                score -= 10
        # 临时加成 / 减成
        active = [b for b in self.mood_bonuses if self.total_hours < b.get("until", 0)]
        score += sum(b.get("value", 0) for b in active)
        return max(0.0, min(100.0, score))

    def mood_tier(self):
        s = self.satisfaction_score()
        if s >= MOOD_TIER_HAPPY:
            return "happy", "happy", "欢喜"
        if s >= MOOD_TIER_OK:
            return "ok", "ok", "尚可"
        return "bad", "bad", "不满"

    def healthy_militia(self):
        total = self.count_kind("school_yard") * HEALTHY_CAP_PER_YARD
        injured = sum(1 for until in self.injured_militia if until > self.total_hours + 1e-6)
        return max(0, total - injured)

    def _prune_temp(self):
        self.mood_bonuses = [b for b in self.mood_bonuses if b.get("until", 0) > self.total_hours]
        self.injured_militia = [u for u in self.injured_militia if u > self.total_hours]

    # ------------------------- 产出与消耗 -------------------------
    def _production_rates(self):
        rates = {k: 0.0 for k in RES_KEYS}
        spring = self.season_idx == 0
        autumn = self.season_idx == 2
        wood_mult = 1.5 if spring else 1.0
        grain_mult = 1.5 if spring else (2.0 if autumn else 1.0)
        wells = self.count_kind("well")
        if self.total_hours < self.drought_until:
            grain_mult *= 0.75 if wells > 0 else 0.5
        staffed = {p.get("job") for p in self.population if p.get("job")}
        for b in self.buildings.values():
            info = BUILDINGS[b["kind"]]
            out = info.get("output")
            if not out or b["uid"] not in staffed:
                continue
            m = 1.0
            if out == "wood":
                m = wood_mult
            elif out == "grain":
                m = grain_mult
            rates[out] += info.get("rate", 0.0) * m
        return rates

    def food_winter_mult(self):
        if self.season_idx != 3:
            return 1.0
        if self.goal_buffs.get("winter"):
            return 1.0
        if self.count_kind("ancestral") > 0:
            return 1.5
        return 2.0

    def effective_food_pop(self):
        n = len(self.population)
        if n <= 1:
            return n
        discount = 0
        if self.total_hours < self.red_food_discount_until:
            discount = min(self.red_food_discount_people, n - 1)
        return max(1, n - discount)

    def _tick_resources(self, dt):
        rates = self._production_rates()
        cap = self.storage_cap()
        for k in RES_KEYS:
            rate = rates.get(k, 0.0)
            if rate <= 0:
                continue
            amt = rate * dt
            self.resources[k] = min(cap, self.resources.get(k, 0.0) + amt)
            if k == "grain":
                self.grain_prod_year += amt
        n = len(self.population)
        if n > 0:
            eff = self.effective_food_pop()
            demand = FOOD_PER_PERSON_HOUR * eff * self.food_winter_mult() * dt
            self.grain_need_year += demand
            used = min(self.resources.get("grain", 0.0), demand)
            self.resources["grain"] = max(0.0, self.resources.get("grain", 0.0) - used)

    # ------------------------- 主时间推进 -------------------------
    def advance(self, hours):
        if self.frozen or self.game_over or hours is None or hours <= 0:
            return
        remaining = float(hours)
        guard = 0
        while remaining > 1e-9 and not self.frozen and not self.game_over and guard < 2048:
            guard += 1
            day_idx = math.floor(self.total_hours / HOURS_PER_DAY + 1e-9)
            next_boundary = (day_idx + 1) * HOURS_PER_DAY
            dt = min(remaining, max(0.0, next_boundary - self.total_hours))
            if dt <= 1e-9:
                self.total_hours = float(next_boundary)
                self._after_day_boundary()
                if self.frozen or self.game_over:
                    break
                continue
            self._tick_resources(dt)
            self._tick_wall_queue(dt)
            if self.frozen:
                break
            self._tick_raid(dt)
            self.total_hours += dt
            remaining -= dt
            if self.frozen or self.game_over:
                break
            if self.total_hours >= next_boundary - 1e-7:
                self.total_hours = float(next_boundary)
                self._after_day_boundary()
            if self.pending_dialogs:
                break
        if not self.game_over:
            self._check_expansions()

    def _tick_wall_queue(self, dt):
        remaining = dt
        while remaining > 1e-9 and self.wall_queue and not self.frozen:
            item = self.wall_queue[0]
            used = min(remaining, item["hours_left"])
            item["hours_left"] -= used
            remaining -= used
            if item["hours_left"] <= 1e-7:
                self.wall_queue.pop(0)
                r, c, kind = item["r"], item["c"], item["kind"]
                if in_grid(r, c) and cell_key(r, c) not in self.buildings:
                    self._make_building(kind, r, c)
                    self._on_building_completed(kind, r, c)
                if self.frozen:
                    break

    def _after_day_boundary(self):
        days_done = int(round(self.total_hours / HOURS_PER_DAY))
        if days_done <= 0:
            return
        if days_done % DAYS_PER_YEAR == 0:
            old_year = days_done // DAYS_PER_YEAR
            self._on_year_end(old_year)
            if self.game_over:
                return
            self._on_year_start(old_year + 1)
            self._on_season_start(0)
            if self.game_over:
                return
        elif days_done % DAYS_PER_SEASON == 0:
            season_idx = (days_done % DAYS_PER_YEAR) // DAYS_PER_SEASON
            self._on_season_start(season_idx)
        # 每日人口变化（每年第一天也照常结算）
        if not self.game_over:
            self._daily_population_step()

    def _on_season_start(self, season_idx):
        texts = {
            0: "春耕开始：农田粮食产出 +50%。",
            1: "暑热：满意度 -1，水井的清凉效果翻倍。",
            2: "秋收：农田粮食产出 +100%。山匪若来，多半挑这时候。",
            3: "冬寒：口粮消耗翻倍，满意度 -1。祠堂可把口粮消耗压到 1.5 倍。",
        }
        if season_idx == 3 and self.count_kind("ancestral") > 0:
            texts[3] = "冬寒：祠堂备好了炭火，口粮消耗只增至 1.5 倍，满意度 -1。"
        self._log(texts[season_idx], tag="节令")
        if season_idx == 3:
            self._maybe_plan_raid_tools()
        if season_idx == 2 and self.raid is None and self.year == self.next_raid_year:
            self._spawn_raid()

    def _daily_population_step(self):
        if not self.population or self.game_over:
            return
        mood = self.satisfaction_score()
        if mood >= MOOD_TIER_OK and self.free_beds() > 0:
            chance = 1.0 if mood >= MOOD_TIER_HAPPY else 0.5
            if self.total_hours < self.growth_bonus_until:
                chance = 1.0
            if self.count_kind("school") > 0:
                chance = min(1.0, chance + 0.35)
            if self.goal_buffs.get("growth"):
                chance = min(1.0, chance + 0.25)
            if self.rng.random() < chance:
                name = self._make_name()
                person = self._add_person(name, source="born")
                if person is not None:
                    self._log(f"新添丁一口：{name}。", tag="人口")
                    if "first_child" not in self.milestone_ids:
                        self._unlock_milestone("first_child", body=f"新添丁一口，取名{name}。")
        elif mood < MOOD_TIER_OK and len(self.population) > 1:
            chance = 0.25 if mood >= 20 else 0.5
            if self.rng.random() < chance:
                removed = self._remove_people(1, "不满意")
                if removed:
                    self._log(f"{removed[0]['name']}觉得日子没盼头，搬走了。", tag="人口")

    # ------------------------- 预警与国祚 -------------------------
    def _issue_warning(self, path, tier):
        tier_val = {"yellow": 1, "orange": 2, "red": 3}[tier]
        st = self.paths[path]
        st["level"] = tier_val
        if tier == "red" and path not in self.red_paths:
            self.red_paths.append(path)
        texts = {
            "grain": {
                "yellow": ("仓廪将空", "去年仓中存粮见底，入不敷出。\n今年若还这样，国人就要饿肚子了。"),
                "orange": ("国人已饿", "存粮连续两年为负，已经有人饿着肚子睡觉。\n再熬不过今年，就撑不住了。"),
                "red": ("国祚将尽 · 粮尽", "这是最后一年。\n集市已经挂出紧急粮价，铜钱换粮更划算。\n年底仓中若还无粮，这一局就到此为止。"),
            },
            "people": {
                "yellow": ("人烟渐稀", "村里的人口连着两年不见起色，今年又少了几口。\n再这样下去，人心就散了。"),
                "orange": ("户户闭门", "人口连续三年下降，已不足从前的六成。\n门前的锁多了，炊烟少了。"),
                "red": ("国祚将尽 · 人散", "这是最后一年。\n今年年底若人口还没回升，村子就真要散了。\n红纸年会有流民来投，收留不扣满意度，口粮也只算一半。"),
            },
            "walls": {
                "yellow": ("墙有裂痕", "山匪攻破了城墙，在村里抢了一回。\n山匪没有占村，抢够就走了——可下次再来呢？"),
                "orange": ("门户洞开", "山匪第二次破墙而入。\n村口再没人敢说“他们进不来”了。"),
                "red": ("国祚将尽 · 城破", "山匪已经两次破墙。\n下一年年初起，民兵战力 +50%，送粮求和成本减半且山匪必答应。\n下一次来袭若再被攻破——就守不住了。"),
            },
        }
        color_name = {"yellow": "黄纸", "orange": "橙纸", "red": "红纸"}[tier]
        subtle, body = texts[path][tier]
        lines = [body]
        if tier == "orange":
            lines.append("【预警】 Satisfaction -2；今年额外流失 2 口人（最低留 1 口）。".replace("Satisfaction", "满意度"))
        elif tier == "yellow":
            lines.append("【预警】满意度 -1。")
        elif tier == "red":
            lines.append("【紧急优惠】" + self._emergency_buff_text())
        if path == "people" and self.housing_capacity() > 0:
            empty = self.housing_capacity() - len(self.population)
            if empty * 2 > self.housing_capacity():
                lines.append(f"【居所】房子空了一半（空床 {empty} 张）。")
        title = f"{color_name} · {subtle}"
        self._push_dialog("warning", title, lines, tone=tier, options=[{"id": "ok", "label": "知道了"}],
                          meta={"path": path, "tier": tier})
        self._log(f"【{color_name}】{subtle}。", tag="国祚")

    def _emergency_buff_text(self):
        bits = ["集市铜钱换粮 1.5 倍", "流民来投翻倍且收留不扣满意度、口粮减半", "送粮求和成本减半且山匪必答应、贪心不涨", "民兵战力 +50%"]
        return "；".join(bits) + "。"

    def _penalize_population(self, n, reason):
        if len(self.population) <= 1:
            return 0
        removed = self._remove_people(n, reason)
        if removed:
            names = "、".join(p["name"] for p in removed)
            self._log(f"【预警】{reason}：{names}搬走了。", tag="国祚")
        return len(removed)

    def _on_year_end(self, old_year):
        self._prune_temp()
        # 一整年没有城破，城破连续计数清零
        if self.year_breached and self.raid is None:
            pass
        elif not self.year_breached and self.paths["walls"]["streak"] > 0:
            self._reset_path("walls", log=True)
        if old_year < 4:
            return
        # 粮尽
        grain_bad = (self.resources.get("grain", 0.0) <= 1e-4 and
                     self.grain_prod_year < self.grain_need_year - 1e-6)
        # 人散
        threshold = self.peak_pop * 0.6
        pop_now = len(self.population)
        people_bad = (self.peak_pop > 0 and pop_now < self.pop_year_start and pop_now < threshold - 1e-6)
        for p, bad in (("grain", grain_bad), ("people", people_bad)):
            st = self.paths[p]
            if bad:
                if p in self.red_paths:
                    self._trigger_ending(p)
                    return
                st["streak"] += 1
                if st["streak"] == 1:
                    self._issue_warning(p, "yellow")
                elif st["streak"] == 2:
                    self._issue_warning(p, "orange")
                    self._penalize_population(2, "橙纸预警")
                else:
                    self._issue_warning(p, "red")
                    st["level"] = 3
            else:
                if st["streak"] or st["level"] or p in self.red_paths:
                    self._reset_path(p, log=True)

    def _reset_path(self, path, log=False):
        was = self.paths[path]["streak"] or self.paths[path]["level"] or path in self.red_paths
        self.paths[path]["streak"] = 0
        self.paths[path]["level"] = 0
        if path in self.red_paths:
            self.red_paths.remove(path)
        if log and was:
            name = {"grain": "粮尽", "people": "人散", "walls": "城破"}[path]
            self._log(f"「{name}」之危解除，国祚复安。", tag="国祚")

    def _on_year_start(self, new_year):
        self.year_breached = False
        self.grain_prod_year = 0.0
        self.grain_need_year = 0.0
        # 连续两年坏 → 第 3 年年初红纸 + 紧急优惠
        for p in ("grain", "people", "walls"):
            st = self.paths[p]
            if st["streak"] >= 2 and p not in self.red_paths:
                self._issue_warning(p, "red")
        # 橙纸惩罚已在年末结算；这里设定新一年人口基准
        self.pop_year_start = len(self.population)
        # 五年目标结算
        if self.goal and new_year >= self.goal.get("deadline", 0):
            self._evaluate_goal()
        # 戏台：每年开春一场戏
        if self.count_kind("stage") > 0:
            self.mood_bonuses.append({"label": "看戏", "value": 2 * MOOD_DOC_SCALE,
                                      "until": self.total_hours + HOURS_PER_SEASON})
            self._log("戏台开锣，全村人挤在台下看了一场戏。", tag="村务")
        # 年度编年史
        tier_key, tier_icon, tier_name = self.mood_tier()
        self._log(
            f"{self.nation}{cn_year(new_year)}年，春。国中{len(self.population)}口，"
            f"居所{self.count_kind('hut') + self.count_kind('wood_house') + self.count_kind('brick_house')}座，"
            f"仓中存粮{int(self.resources.get('grain', 0))}石，铜钱{int(self.resources.get('coin', 0))}贯，"
            f"民心{tier_name}。",
            tag="编年",
        )
        self._maybe_warn_raid()
        # 十年大会 / 五年小会
        if new_year % 10 == 0:
            self._open_big_meeting(new_year)
        elif new_year % 5 == 0:
            self._open_small_meeting(new_year)
        # 长乐未央（每 50 年，弹卡后继续玩）
        if new_year % LONGEVITY_STEP == 0:
            ly = new_year
            body = (f"仓廪实，居室安，孩童在巷口追逐，老人坐在井边晒太阳。\n"
                    f"{ly}年了，这个小小的国家，还在。")
            self._unlock_milestone("longevity", body=body, tag="长", title="长乐未央")
        # 随机事件
        self._maybe_random_event(new_year)

    def _trigger_ending(self, path):
        if self.game_over:
            return
        self.game_over = True
        self.ending_path = path
        self.frozen = True
        label = {"grain": "粮尽", "people": "人散", "walls": "城破"}[path]
        title = f"终 · {label}"
        head = f"{self.nation}{cn_year(self.year)}年，{self.season_name}。"
        text = head + ENDING_TEXTS[path]
        self._log(f"【终】{label}——本局终。", tag="终")
        rec = self._archive_snapshot(tag="终", title=title, text=text, path=path)
        self.archive.append(rec)
        self._push_dialog(
            "ending", title, [text], tone="ending",
            options=[
                {"id": "restart", "label": "重开", "desc": "新开一局，从第一年开始"},
                {"id": "archive", "label": "翻看史册", "desc": "这一局的编年史和里程碑都在里面"},
            ],
            meta={"path": path, "tag": "终"}, persistent=True,
        )

    def _archive_snapshot(self, tag, title, text, path=None):
        return {
            "tag": tag, "title": title, "text": text, "path": path,
            "nation": self.nation, "year": self.year, "season": self.season_name,
            "chronicle": [dict(c) for c in self.chronicle],
            "milestones": [dict(m) for m in self.milestones],
        }

    # ------------------------- 山匪 -------------------------
    def bandit_demand(self):
        base = 20.0 * (1.25 ** min(self.greed_level, 12)) * (0.85 ** min(self.goodwill_level, 10))
        if self.red_active:
            base *= 0.5
        return max(5, int(math.ceil(base)))

    def _maybe_warn_raid(self):
        if self.game_over or self.next_raid_year is None or self.raid is not None:
            return
        lead = 2 if self.count_kind("watchtower") > 0 else 1
        if self.year >= self.next_raid_year - lead and self.warned_raid_year != self.next_raid_year:
            self.warned_raid_year = self.next_raid_year
            lines = [
                f"村里老人说，山那边最近不太平，怕是要来一伙山匪。按往年经验，大约在{self.nation}{cn_year(self.next_raid_year)}年秋天到。",
                "不建墙也能活，只是要被抢走一些存粮和铜钱；建了墙，就得想好守不守得住。",
            ]
            if self.count_kind("watchtower") > 0:
                lines.insert(1, "望楼上的后生说，他远远看见山道上有烟尘，比往年早了一年看见。")
            else:
                lines.append("（建望楼可以提前两年预警，还能让山匪绕路。）")
            self._push_dialog("info", "山匪预警", lines, tone="parchment",
                              options=[{"id": "ok", "label": "知道了"}])
            self._log(f"【预警】山匪可能在{self.nation}{cn_year(self.next_raid_year)}年秋天来袭。", tag="匪讯")

    def _maybe_plan_raid_tools(self):
        if self.raid is not None:
            return
        if self.next_raid_year is None:
            return
        if self.next_raid_year != self.year + 1:
            return
        if self.planned_raid_year == self.next_raid_year:
            return
        self._plan_raid_tools()

    def _plan_raid_tools(self):
        wood = sum(1 for b in self.buildings.values() if b["kind"] == "wood_wall" and b["hp"] > 0)
        stone = sum(1 for b in self.buildings.values() if b["kind"] == "stone_wall" and b["hp"] > 0)
        gate = sum(1 for b in self.buildings.values() if b["kind"] == "gate" and b["hp"] > 0)
        cands = []
        if wood > 0 and wood >= stone + gate:
            cands.append("fire")
        if (stone + gate) > 0 and (stone + gate) > wood:
            cands.append("ram")
        if self.count_kind("watchtower") > 0:
            cands.append("detour")
        new = None
        for c in cands:
            if c not in self.adaptations:
                if len(self.adaptations) >= MAX_ADAPTATIONS:
                    break
                self.adaptations.append(c)
                new = c
                break
        self.planned_raid_year = self.next_raid_year
        if new:
            desc = {
                "fire": "山那边在扎火把——下次来袭，木墙受火把伤害 ×2。",
                "ram": "山那边在砍树做攻城锤——下次来袭，石墙与城门受攻城锤伤害 ×2.5。",
                "detour": "山匪在打听望楼的位置，怕是要绕路——下次会从离望楼最远的山边来。",
            }[new]
            lines = [f"斥候远远看见：{desc}", "他们每次只会学一种新适应，最多同时生效 3 种。"]
            self._push_dialog("info", "斥候回报", lines, tone="ink",
                              options=[{"id": "ok", "label": "记下了"}])
            self._log(f"【匪讯】山匪学会了新适应：{ADAPT_NAMES[new]}。{desc}", tag="匪讯")

    def _pick_spawn_and_path(self):
        towers = [(b["r"], b["c"]) for b in self.buildings.values() if b["kind"] == "watchtower"]
        far = None
        if towers:
            avg_r = sum(r for r, _ in towers) / len(towers)
            avg_c = sum(c for _, c in towers) / len(towers)
            far = max(towers, key=lambda p: abs(p[0] - avg_r) + abs(p[1] - avg_c))
        # 四个方向的外围 + 随机偏移 ±4：离村中心 10 格，延续老 20×20 地图边缘到村子的脚程；
        # 小村子时这圈还在云海里，山匪像从云边摸出来；村子长大后就是从城外远处压来。
        ring = OLD_GRID // 2
        off = self.rng.randint(-4, 4)
        candidates = [
            (HOME_C - ring, max(1, min(GRID - 2, HOME_C + off))),
            (HOME_C + ring, max(1, min(GRID - 2, HOME_C - off))),
            (max(1, min(GRID - 2, HOME_C - off)), HOME_C - ring),
            (max(1, min(GRID - 2, HOME_C + off)), HOME_C + ring),
        ]
        if far is None:
            spawn = self.rng.choice(candidates)
        else:
            # 到离望楼群最远的望楼取曼哈顿距离最大的边缘点
            best_d = max(abs(p[0] - far[0]) + abs(p[1] - far[1]) for p in candidates)
            spawn = self.rng.choice([p for p in candidates
                                     if abs(p[0] - far[0]) + abs(p[1] - far[1]) == best_d])
        center = (HOME_C, HOME_C)
        target_key = None
        path = None
        for cand in self._raiding_targets():
            rr, cc = key_cell(cand)
            p = self._find_path(spawn, {(rr, cc)}, center)
            if p is not None:
                target_key = cand
                path = p
                break
        if path is None:
            path = self._find_path(spawn, {center}, center) or self._line_cells(spawn, center)
            target_key = None
        return spawn, path, target_key

    def _raiding_targets(self):
        """候选目标：山匪最想打的墙格。优先城门，其次离中心最近的墙。"""
        gates = []
        walls = []
        for key, b in self.buildings.items():
            if b["kind"] in BARRICADE_KINDS and b["hp"] > 1e-6:
                d = abs(b["r"] - HOME_C) + abs(b["c"] - HOME_C)
                if b["kind"] == "gate":
                    gates.append((d, key))
                else:
                    walls.append((d, key))
        gates.sort()
        walls.sort()
        return [key for _, key in gates] + [key for _, key in walls]

    def _raid_goal_cells(self, center):
        targets = self._raiding_targets()
        if targets:
            cells = set()
            for key in targets[:8]:
                r, c = key_cell(key)
                cells.add((r, c))
                # 墙的外侧与内侧相邻格都可作为到达点
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if in_grid(r + dr, c + dc):
                        cells.add((r + dr, c + dc))
            return cells
        if self.is_enclosed() or self.has_standing_barrier():
            # 有墙/围栏：走到最靠近村子中心的墙外沿；找不到就回到中心附近
            return {(center[0], center[1])}
        return {(center[0], center[1])}

    def _find_path(self, start, goal_cells, center):
        """BFS：允许经过非城墙格；不允许穿过木/石/城门；无墙时目标是村中心。"""
        if start in goal_cells:
            return [start]
        barriers = {key for key, b in self.buildings.items()
                    if b["kind"] in BARRICADE_KINDS and b["hp"] > 1e-6}
        q = deque([start])
        prev = {start: None}
        found = None
        while q:
            r, c = q.popleft()
            if (r, c) in goal_cells:
                found = (r, c)
                break
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nr, nc = r + dr, c + dc
                if not in_grid(nr, nc):
                    continue
                pos = (nr, nc)
                if pos in prev:
                    continue
                # 目标是墙格时，允许 BFS 终点走到墙上；其他城墙格仍然绕行
                if cell_key(nr, nc) in barriers and pos not in goal_cells:
                    continue
                prev[pos] = (r, c)
                q.append(pos)
        if found is None:
            return None
        path = []
        cur = found
        while cur is not None:
            path.append((cur[0], cur[1]))
            cur = prev[cur]
        path.reverse()
        return path

    def _line_cells(self, a, b):
        dr = (b[0] > a[0]) - (b[0] < a[0])
        dc = (b[1] > a[1]) - (b[1] < a[1])
        pts = [a]
        r, c = a
        steps = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
        for i in range(1, steps + 1):
            nr = a[0] + dr * i if abs(b[0] - a[0]) >= abs(b[1] - a[1]) else r
            nc = a[1] + dc * i if abs(b[1] - a[1]) >= abs(b[0] - a[0]) else c
            if abs(b[0] - a[0]) >= abs(b[1] - a[1]):
                nc = round(a[1] + (b[1] - a[1]) * i / max(1, steps))
            else:
                nr = round(a[0] + (b[0] - a[0]) * i / max(1, steps))
            if (nr, nc) != pts[-1] and in_grid(nr, nc):
                pts.append((nr, nc))
            r, c = nr, nc
        if pts[-1] != b:
            pts.append(b)
        return pts

    def _spawn_raid(self):
        if self.raid is not None or self.game_over:
            return
        n = min(BANDIT_MAX, 3 + max(0, (self.year - RAID_FIRST_YEAR) // 2))
        spawn, path, target_key = self._pick_spawn_and_path()
        has_wall = bool(target_key and self.buildings.get(target_key))
        # 工具学习（通常已在冬季学完；这里兜底）
        if self.planned_raid_year != self.year:
            self._plan_raid_tools()
        base_budget = 25.0 + 5.0 * max(0, n - 3)
        progs = [-0.35 * i for i in range(n)]
        self.raid = {
            "phase": "walking",
            "year": self.year,
            "count": n,
            "initial_count": n,
            "spawn": [spawn[0], spawn[1]],
            "path": [[p[0], p[1]] for p in path],
            "target_key": target_key,
            "target_kind": self.buildings[target_key]["kind"] if target_key else None,
            "has_wall_target": has_wall,
            "budget": base_budget,
            "progress": 0.0,
            "dealt": 0.0,
            "bandits": [{"prog": float(p)} for p in progs],
            "siege_elapsed": 0.0,
            "siege_hours": SIEGE_HOURS,
            "decision_open": False,
            "battle_note": "",
            "result": None,
        }
        side = "山那边"
        self._log(f"【匪讯】山匪来袭！{n}名山匪自{side}摸来，冲着{self._target_label()}去了。", tag="匪讯")

    def _target_label(self):
        r = self.raid
        if not r:
            return "村子"
        if r.get("has_wall_target") and r.get("target_key"):
            b = self.buildings.get(r["target_key"])
            if b:
                return BUILDINGS[b["kind"]]["name"]
        return "村口"

    def _wall_tool_multiplier(self, kind):
        mult = 1.0
        if kind == "wood_wall" and "fire" in self.adaptations:
            mult *= 2.0
        if kind in ("stone_wall", "gate") and "ram" in self.adaptations:
            mult *= 2.5
        if self.goal_buffs.get("wall"):
            mult *= 0.5
        return mult

    def raid_tools_active(self):
        if not self.raid:
            return []
        k = self.raid.get("target_kind")
        icons = []
        for a in self.adaptations:
            if a == "fire" and k == "wood_wall":
                icons.append(ADAPT_ICONS[a])
            elif a == "ram" and k in ("stone_wall", "gate"):
                icons.append(ADAPT_ICONS[a])
            elif a == "detour":
                icons.append(ADAPT_ICONS[a])
        return icons

    def _tick_raid(self, dt):
        r = self.raid
        if not r or self.frozen or self.game_over:
            return
        if r["phase"] == "walking":
            path = r["path"]
            L = len(path)
            for bd in r["bandits"]:
                bd["prog"] = min(float(L - 1), bd["prog"] + BANDIT_SPEED * dt)
            if all(bd["prog"] >= L - 1 - 1e-6 for bd in r["bandits"]):
                r["phase"] = "arrived"
                r["decision_open"] = True
                self._open_raid_decision()
            elif L <= 1:
                r["phase"] = "arrived"
                r["decision_open"] = True
                self._open_raid_decision()
        elif r["phase"] == "siege":
            self._tick_siege(dt)

    def _tick_siege(self, dt):
        r = self.raid
        if not r:
            return
        target = self.buildings.get(r.get("target_key"))
        if target is None or target["hp"] <= 1e-6 or r["siege_elapsed"] >= r["siege_hours"] - 1e-9:
            self._finish_raid("held_outer_loot")
            return
        remaining_h = r["siege_hours"] - r["siege_elapsed"]
        step = min(dt, remaining_h)
        raw = r["budget"] * (step / r["siege_hours"])
        mult = self._wall_tool_multiplier(target["kind"])
        dmg = raw * mult
        target["hp"] = max(0.0, target["hp"] - dmg)
        r["dealt"] += dmg
        r["siege_elapsed"] += step
        if target["hp"] <= 1e-6:
            self._inside_cache = None
            r["breached"] = True
            self._finish_raid("breach")
            return
        if r["siege_elapsed"] >= r["siege_hours"] - 1e-9:
            self._finish_raid("held_outer_loot")

    def _open_raid_decision(self):
        r = self.raid
        if not r:
            return
        r["phase"] = "deciding"
        r["decision_open"] = True
        self.frozen = True
        demand = self.bandit_demand()
        red = self.red_active
        militia = self.healthy_militia()
        tools = self.raid_tools_active()
        tool_txt = "、".join(ADAPT_NAMES.get(a, a) for a in tools) or "无特殊工具"
        if r.get("has_wall_target") and r.get("target_key"):
            label = self._target_label()
            b = self.buildings.get(r["target_key"])
            hp_txt = f"{int(math.ceil(b['hp']))}/{int(b['max_hp'])}" if b else "—"
            wall_line = f"目标：{label}（耐久 {hp_txt}）　山匪：{r['count']} 人　携带：{tool_txt}"
        else:
            wall_line = f"目标：村口（没有可拆的墙）　山匪：{r['count']} 人　携带：{tool_txt}"
        lines = [
            wall_line,
            f"山匪索要 {demand} 粮才肯走。红纸年送粮求和成本减半、山匪必答应且贪心不涨。" if red else
            f"山匪索要 {demand} 粮才肯走。正式送粮求和会让贪心值 +25%。",
            f"民兵：{militia} 人（每座校场 3 人，不占生产；每名民兵抵消 1 名山匪；红纸年战力 +50%）。"
            if militia else "村里没有校场，也没有民兵。",
            "不送不守：山匪会拆墙；墙被拆开就会进村抢粮抢钱。",
        ]
        options = [
            {"id": "appease", "label": f"送粮求和（{demand} 粮）",
             "desc": "山匪立刻离开，不拆墙。" + ("（贪心不涨）" if red else "（贪心 +25%）"),
             "disabled": not self.can_afford({"grain": demand})},
            {"id": "fight", "label": f"迎战（民兵 {militia} 人）" if militia else "迎战（没有民兵）",
             "desc": "自动结算：民兵抵消同数山匪；若没全灭，剩下的继续拆墙。民兵受伤一年后恢复。",
             "disabled": militia <= 0},
            {"id": "endure", "label": "不送，硬扛",
             "desc": "山匪开始拆墙；拆开后进村抢 40% 存粮和 15% 铜钱（至少留 10 粮）。", "disabled": False},
        ]
        self._push_dialog("raid_decision", "山匪已到墙边！", lines, tone="red" if red else "parchment",
                          options=options, meta={})

    def _resolve_raid_decision(self, dlg, choice):
        r = self.raid
        if not r:
            return
        r["decision_open"] = False
        if choice == "appease":
            demand = self.bandit_demand()
            if not self.can_afford({"grain": demand}):
                self._finish_raid("no_wall_loot", note="粮不够，求和不成，山匪直接动手。")
                return
            self.resources["grain"] = max(0.0, self.resources["grain"] - demand)
            red = self.red_active
            if not red:
                self.greed_level += 1
            self._log(
                f"送粮 {demand} 石求和，山匪扛着粮走了。" + ("（红纸年：成本减半，贪心不涨）" if red else "（贪心 +25%）"),
                tag="匪讯")
            self._finish_raid("appeased", note=f"送粮 {demand} 石，山匪退去。")
        elif choice == "fight":
            militia = self.healthy_militia()
            if militia <= 0:
                r["phase"] = "siege" if r.get("has_wall_target") else "loot"
                if not r.get("has_wall_target"):
                    self._finish_raid("no_wall_loot")
                else:
                    self._log("没有民兵能出战，只能眼睁睁看着山匪拆墙。", tag="匪讯")
                return
            total = r["count"]
            power = militia * (1.5 if self.red_active else 1.0)
            repelled = min(total, int(power + 1e-9))
            remaining = total - repelled
            injured = min(militia, max(1, math.ceil(total / 2.0)))
            for _ in range(injured):
                self.injured_militia.append(self.total_hours + HOURS_PER_YEAR)
            note = f"民兵迎战：击退 {repelled} 人，伤 {injured} 人"
            if remaining <= 0:
                note += "，山匪全跑了。"
                self._unlock_milestone("bandit_repelled")
                self._finish_raid("repelled", note=note)
                return
            note += f"，还剩 {remaining} 人。"
            r["battle_note"] = note
            ratio = remaining / max(1, total)
            r["count"] = remaining
            r["bandits"] = r["bandits"][:remaining]
            r["budget"] *= ratio
            self._log(note, tag="匪讯")
            if r.get("has_wall_target"):
                r["phase"] = "siege"
                r["siege_elapsed"] = 0.0
            else:
                self._finish_raid("no_wall_loot")
        else:  # endure
            if r.get("has_wall_target"):
                r["phase"] = "siege"
                r["siege_elapsed"] = 0.0
                self._log("没人送粮，山匪开始拆墙。", tag="匪讯")
            else:
                self._finish_raid("no_wall_loot")

    def _apply_outer_losses(self):
        """有城墙时，城外生产建筑被抢：有城门亏 25%，无城门亏 50% 当季产出。"""
        if not self.has_standing_barrier():
            return {}
        rate = 0.25 if self.has_standing_gate() else 0.50
        losses = {}
        inside = self.inside_set
        spring = self.season_idx == 0
        autumn = self.season_idx == 2
        wells = self.count_kind("well")
        for b in self.buildings.values():
            info = BUILDINGS[b["kind"]]
            out = info.get("output")
            if not out:
                continue
            if cell_key(b["r"], b["c"]) in inside:
                continue
            base = info.get("rate", 0.0) * HOURS_PER_SEASON
            mult = 1.0
            if out == "wood":
                mult = 1.5 if spring else 1.0
            elif out == "grain":
                mult = 1.5 if spring else (2.0 if autumn else 1.0)
                if self.total_hours < self.drought_until:
                    mult *= 0.75 if wells > 0 else 0.5
            loss = base * mult * rate
            before = self.resources.get(out, 0.0)
            after = max(0.0, before - loss)
            self.resources[out] = after
            losses[out] = losses.get(out, 0.0) + (before - after)
        return losses

    def _apply_inside_loot(self):
        grain_before = self.resources.get("grain", 0.0)
        take_grain = max(0.0, grain_before * 0.40)
        if grain_before - take_grain < 10.0:
            take_grain = max(0.0, grain_before - 10.0)
        self.resources["grain"] = max(0.0, grain_before - take_grain)
        coin_before = self.resources.get("coin", 0.0)
        take_coin = coin_before * 0.15
        self.resources["coin"] = max(0.0, coin_before - take_coin)
        if self.count_kind("ancestral") > 0:
            grain_refund = take_grain * 0.25
            coin_refund = take_coin * 0.25
            self.resources["grain"] = min(self.storage_cap(), self.resources["grain"] + grain_refund)
            self.resources["coin"] = min(self.storage_cap(), self.resources["coin"] + coin_refund)
            take_grain -= grain_refund
            take_coin -= coin_refund
        return {"grain": take_grain, "coin": take_coin}

    def _finish_raid(self, outcome, note=""):
        r = self.raid
        if not r:
            return
        raid_year = int(r.get("year", self.year))
        target_key = r.get("target_key")
        target_kind = r.get("target_kind")
        target_name = BUILDINGS[target_kind]["name"] if target_kind else "城墙"
        lines = []
        battle_note = note or r.get("battle_note", "")
        losses = {}
        outer_losses = {}
        if outcome == "breach":
            lines.append(f"{target_name}被拆开了！山匪涌进村里。")
            outer_losses = self._apply_outer_losses()
            losses = self._apply_inside_loot()
        elif outcome == "no_wall_loot":
            lines.append("山匪没有遇到像样的墙，直接进了村。")
            losses = self._apply_inside_loot()
        elif outcome == "held_outer_loot":
            lines.append(f"{target_name}撑住了，山匪没拆开，抢了城外就退走了。")
            outer_losses = self._apply_outer_losses()
        elif outcome == "repelled":
            lines.append("山匪被打退了，村里没有损失。")
        elif outcome == "appeased":
            lines.append("山匪收了粮，转身回山了。")
        if battle_note:
            lines.append(battle_note)
        # 战损描述
        if losses:
            gl = losses.get("grain", 0.0)
            cl = losses.get("coin", 0.0)
            if gl >= 0.5 or cl >= 0.5:
                seg = []
                if gl >= 0.5:
                    seg.append(f"粮食 -{int(round(gl))} 石")
                if cl >= 0.5:
                    seg.append(f"铜钱 -{int(round(cl))} 贯")
                lines.append("被抢走：" + "，".join(seg) + "（粮仓至少留了 10 石）。")
            elif gl > 0 or cl > 0:
                lines.append("被抢走：只丢了几把粮食。")
            self._log("山匪进村抢掠：粮食 -%d，铜钱 -%d。" % (int(round(losses.get('grain', 0))), int(round(losses.get('coin', 0)))), tag="匪讯")
        if outer_losses:
            seg = []
            for k in RES_KEYS:
                v = outer_losses.get(k, 0.0)
                if v >= 0.5:
                    seg.append(f"{RES_NAMES[k]} -{int(round(v))}")
            if seg:
                lines.append("城外生产建筑被抢：" + "，".join(seg) + "（有城门只亏 25% 当季产出）。")
        if target_key and target_kind in WALL_KINDS:
            b = self.buildings.get(target_key)
            if b:
                lines.append(f"{target_name}耐久：{int(math.ceil(b['hp']))}/{int(b['max_hp'])}。")
        # 城破与倒计时
        self.raid = None
        pre_streak = self.paths["walls"]["streak"]
        pre_red = "walls" in self.red_paths
        will_end = (outcome == "breach" and (pre_red or pre_streak >= 2))
        rcost = self.repair_all_cost()
        if rcost and not will_end:
            can = self.can_afford(rcost)
            lines.append(f"修墙：一键修满所有受损城墙，需 {cost_text(rcost)}。")
            options = [
                {"id": "repair", "label": f"一键修墙（{cost_text(rcost)}）",
                 "desc": "把受损的墙一次性修满。", "disabled": not can},
                {"id": "later", "label": "稍后再说", "desc": "墙上还带着伤，下次来袭前可以再修。", "disabled": False},
            ]
        else:
            options = [{"id": "ok", "label": "知道了", "desc": ""}]
        title_map = {
            "breach": "墙被拆开了",
            "no_wall_loot": "山匪进村抢了一回",
            "held_outer_loot": "城墙守住了",
            "repelled": "山匪退却",
            "appeased": "山匪收了粮",
        }
        # 先弹战报，再弹黄纸/橙纸/灭国卡（顺序对玩家更顺）
        self._push_dialog("raid_summary", title_map.get(outcome, "山匪退去"), lines,
                          tone="red" if outcome in ("breach", "no_wall_loot") else "parchment",
                          options=options, meta={"outcome": outcome})
        # 记录战损后立即写入编年史
        self._log(
            {"breach": "山匪破墙入村。", "no_wall_loot": "无墙可守，山匪进村抢掠后离开。",
             "held_outer_loot": "城墙守住了，山匪抢了城外便退走。", "repelled": "民兵击退了山匪。",
             "appeased": "送粮求和，山匪退走。"}[outcome],
            tag="匪讯")
        if outcome == "breach":
            self._city_breach()
        else:
            # 守住 / 求和 / 山匪没破墙 / 没墙直接进村，均不构成城破
            if pre_streak > 0 or pre_red:
                self._reset_path("walls", log=(outcome in ("repelled", "appeased", "held_outer_loot")))
        # 安排下一次来袭（第 11 年起每年，之前隔年）
        if not self.game_over:
            self.last_raid_year = raid_year
            gap = 1 if raid_year >= 11 else 2
            self.next_raid_year = raid_year + gap
            self.warned_raid_year = None
            self.planned_raid_year = None
            self._maybe_warn_raid()

    def _city_breach(self):
        st = self.paths["walls"]
        self.year_breached = True
        if "walls" in self.red_paths or st["streak"] >= 3:
            self._trigger_ending("walls")
            return
        st["streak"] += 1
        if st["streak"] == 1:
            self._issue_warning("walls", "yellow")
        elif st["streak"] == 2:
            self._issue_warning("walls", "orange")
            self._penalize_population(2, "橙纸预警")
        else:
            self._trigger_ending("walls")

    def _resolve_raid_summary(self, dlg, choice):
        if choice == "repair":
            ok, msg = self.repair_all()
            self._log(msg, tag="村务")
            if not ok:
                self._push_dialog("info", "修墙", [msg], tone="parchment",
                                  options=[{"id": "ok", "label": "知道了"}])

    def _resolve_warning(self, dlg, choice):
        pass

    def _resolve_info(self, dlg, choice):
        pass

    def _resolve_confirm_demolish(self, dlg, choice):
        if choice != "confirm":
            return
        meta = dlg.get("meta") or {}
        if meta.get("r") is None or meta.get("c") is None:
            return
        ok, msg = self.demolish_building(meta.get("r"), meta.get("c"))
        if not ok:
            self._push_dialog("info", "拆不了", [msg], tone="parchment",
                              options=[{"id": "ok", "label": "知道了"}])

    def _resolve_milestone(self, dlg, choice):
        pass

    def _resolve_longevity(self, dlg, choice):
        pass

    # ------------------------- 年会 / 目标 -------------------------
    def _meeting_stats(self):
        houses = (self.count_kind("hut") + self.count_kind("wood_house") + self.count_kind("brick_house"))
        walls = sum(1 for b in self.buildings.values() if b["kind"] in BARRICADE_KINDS)
        return {"year": self.year, "pop": len(self.population), "houses": houses,
                "walls": walls, "grain": int(self.resources.get("grain", 0)),
                "coin": int(self.resources.get("coin", 0)), "mood": self.mood_tier()[2]}

    def _open_small_meeting(self, y):
        cur = self._meeting_stats()
        ref = self.meeting_ref or {"year": y - 5, "pop": cur["pop"], "houses": cur["houses"]}
        d_pop = cur["pop"] - ref["pop"]
        d_house = cur["houses"] - ref["houses"]
        lines = [
            f"{y - 5}年 → {y}年：人口{'+' if d_pop >= 0 else ''}{d_pop} 口，居所{'+' if d_house >= 0 else ''}{d_house} 座。",
            f"眼下国中 {cur['pop']} 口人，居所 {cur['houses']} 座，城墙 {cur['walls']} 格；存粮 {cur['grain']} 石，铜钱 {cur['coin']} 贯。",
            f"民心：{cur['mood']}。",
            "可选一个五年目标（不选也行，跳过即可）：",
        ]
        options = [
            {"id": "广厦", "label": "广厦", "desc": "五年内居所数量翻倍。达成：之后人口增长概率 +25%。"},
            {"id": "积谷", "label": "积谷", "desc": "五年内存粮达到现在的两倍。达成：冬寒不再消耗双倍口粮。"},
            {"id": "筑城", "label": "筑城", "desc": "五年内让城墙首尾合围。达成：山匪拆墙速度减半。"},
            {"id": "skip", "label": "暂不设目标", "desc": "这五年先自由经营。", "disabled": False},
        ]
        self.meeting_ref = {"year": y, "pop": cur["pop"], "houses": cur["houses"]}
        self._push_dialog("annual_small", f"{y}年 · 五年小会", lines, tone="ink",
                          options=options, meta={"year": y, "stats": cur})

    def _resolve_annual_small(self, dlg, choice):
        if choice == "skip":
            self._log("五年小会：这五年先不设目标。", tag="年会")
            return
        if choice not in ("广厦", "积谷", "筑城"):
            return
        cur = self._meeting_stats()
        base = 1
        if choice == "广厦":
            base = cur["houses"]
        elif choice == "积谷":
            base = max(20, cur["grain"])
        elif choice == "筑城":
            base = 0
        self.goal = {"type": choice, "deadline": self.year + 5, "baseline": base}
        self._log(f"五年小会定下目标：{choice}（{self.year + 5}年结算）。", tag="年会")

    def _open_big_meeting(self, y):
        cur = self._meeting_stats()
        recent = [c for c in self.chronicle if c.get("year", 0) >= y - 10][-18:]
        lines = [
            f"十年弹指。国中 {cur['pop']} 口，居所 {cur['houses']} 座，城墙 {cur['walls']} 格，存粮 {cur['grain']} 石，铜钱 {cur['coin']} 贯。",
            f"民心：{cur['mood']}。",
            "先定国号，再行大典（都可跳过）：",
        ]
        options = [
            {"id": "祭天", "label": "祭天", "desc": "告慰天地，祈福一年：满意度 +3（持续一年）。"},
            {"id": "大赦", "label": "大赦", "desc": "释放劳役、抚恤伤者：所有受伤民兵立刻康复；山匪好感提升，下次索粮少 15%。"},
            {"id": "赐宴", "label": "赐宴", "desc": "办一场全村宴（耗粮 30）：来年人口增长概率提高，直到下一年。"},
            {"id": "skip", "label": "跳过", "desc": "不办大典，国号暂不更改。", "disabled": False},
        ]
        if cur["grain"] < 30:
            options[2]["disabled"] = True
        self._push_dialog("annual_big", f"{y}年 · 十年大会", lines, tone="ink",
                          options=options, meta={"year": y, "chronicle": recent, "nation": self.nation})
        if y == 10:
            self._unlock_milestone("meeting_10")
        elif y == 20:
            self._unlock_milestone("meeting_20")

    def _resolve_annual_big(self, dlg, choice):
        if isinstance(choice, dict):
            feast = choice.get("feast", "skip")
            nation = str(choice.get("nation", "")).strip()
            if nation:
                if len(nation) > 4:
                    nation = nation[:4]
                if nation != self.nation:
                    self._log(f"十年大会：定国号为「{nation}」。", tag="年会")
                    self.nation = nation
            choice = feast
        if choice == "skip" or choice not in ("祭天", "大赦", "赐宴"):
            self._log("十年大会：大典跳过。", tag="年会")
            return
        if choice == "祭天":
            self.mood_bonuses.append({"label": "祭天", "value": 3 * MOOD_DOC_SCALE,
                                      "until": self.total_hours + HOURS_PER_YEAR})
            self._log("十年大会：祭天，祈福一年。", tag="年会")
        elif choice == "大赦":
            healed = len([u for u in self.injured_militia if u > self.total_hours])
            self.injured_militia = []
            self.goodwill_level = min(10, self.goodwill_level + 1)
            self._log(f"十年大会：大赦，{healed} 名民兵归队，山匪好感提升。", tag="年会")
        elif choice == "赐宴":
            if self.resources.get("grain", 0.0) >= 30:
                self.resources["grain"] -= 30
                self.growth_bonus_until = self.total_hours + HOURS_PER_YEAR
                self._log("十年大会：赐宴全村，来年添丁进口更旺。", tag="年会")

    def _evaluate_goal(self):
        goal = self.goal
        self.goal = None
        if not goal:
            return
        gtype = goal.get("type")
        ok = False
        if gtype == "广厦":
            houses = (self.count_kind("hut") + self.count_kind("wood_house") + self.count_kind("brick_house"))
            ok = houses >= max(2, int(goal.get("baseline", 1)) * 2)
        elif gtype == "积谷":
            ok = self.resources.get("grain", 0.0) >= max(20.0, float(goal.get("baseline", 20)) * 2.0)
        elif gtype == "筑城":
            ok = self.is_enclosed()
        if ok:
            self.goal_buffs[{"广厦": "growth", "积谷": "winter", "筑城": "wall"}[gtype]] = True
            mid = {"广厦": "goal_guangsha", "积谷": "goal_jigu", "筑城": "goal_zhucheng"}[gtype]
            self._unlock_milestone(mid)
            self._log(f"五年目标「{gtype}」达成！", tag="年会")
        else:
            self._log(f"五年目标「{gtype}」未达成，约定作废。", tag="年会")

    # ------------------------- 季节与随机事件 -------------------------
    def _maybe_random_event(self, y):
        if self.game_over:
            return
        # 红纸年：保证流民来投（紧急招人）
        if self.red_paths and self.red_event_year != y:
            self.red_event_year = y
            self._open_random_event("migrants", red=True)
            return
        if self.rng.random() >= 0.30:
            return
        pool = ["harvest", "drought", "migrants", "caravan"]
        if self.count_kind("ancestral") > 0:
            pool.append("blessing")
        if not self.child_event_off:
            pool.append("child")
        if y >= 4 and self.next_raid_year is not None and self.raid is None:
            pool.append("scout")
        ev = self.rng.choice(pool)
        self._open_random_event(ev, red=False)

    def _open_random_event(self, ev, red=False):
        title = RANDOM_EVENT_TITLES.get(ev, "村中见闻")
        options = [{"id": "ok", "label": "知道了"}]
        lines = []
        if ev == "harvest":
            amt = max(10.0, self.resources.get("grain", 0.0) * 0.30)
            got = self._gain("grain", amt)
            lines = [f"今年风调雨顺，仓里平白多出 {int(got)} 石粮。", "（可别让粮仓超了上限。）"]
        elif ev == "drought":
            self.drought_until = self.total_hours + HOURS_PER_SEASON
            wells = self.count_kind("well")
            extra = "村里有水井，旱情能缓一缓：农田只减产 25%。" if wells else "农田这季减产 50%。建水井可以减灾。"
            lines = [f"一季少雨，田土裂了口子。{extra}"]
            self._log(f"旱年：一季少雨，农田减产。{'有水井缓解。' if wells else '无水井更严重。'}", tag="事件")
        elif ev == "migrants":
            free = self.free_beds()
            if red:
                lines = [
                    f"一伙流民逃到村口，约 {free} 人能住下。",
                    "【红纸年 · 紧急招人】收留不扣满意度；每 2 人里只算 1 人口粮（口粮消耗减半）；按空床收留，不硬塞。",
                ]
                options = [
                    {"id": "take", "label": f"收留（按空床收 {min(10, free)} 人）",
                     "desc": "红纸年：不扣满意度，口粮只算一半；只收到有空床为止。",
                     "disabled": free <= 0},
                    {"id": "gift", "label": "送粮打发（50 粮）", "desc": "山匪好感 +1，下次索粮少 15%。",
                     "disabled": self.resources.get("grain", 0.0) < 50},
                    {"id": "refuse", "label": "关门不纳", "desc": "不扣人，也不添麻烦。", "disabled": False},
                ]
            else:
                lines = [
                    f"一伙流民逃到村口，约 {free} 人能住下。",
                    "收留：按空床收留，最多 10 人；满意度 -1（持续一年）。送粮打发：耗粮 50，山匪好感 +1。",
                ]
                options = [
                    {"id": "take", "label": f"收留（最多收 {min(10, free)} 人）",
                     "desc": "按空床收留；满意度 -1（持续一年）。", "disabled": free <= 0},
                    {"id": "gift", "label": "送粮打发（50 粮）", "desc": "山匪好感 +1，下次索粮少 15%。",
                     "disabled": self.resources.get("grain", 0.0) < 50},
                    {"id": "refuse", "label": "拒之门外", "desc": "他们骂骂咧咧走了，村里人心里不大舒服（满意度 +1）。",
                     "disabled": False},
                ]
        elif ev == "caravan":
            lines = ["一支商队停在村口，想换些粮木。"]
            options = [
                {"id": "sell_grain", "label": "卖粮 50 → 铜钱 80", "desc": "把粮换成钱。",
                 "disabled": self.resources.get("grain", 0.0) < 50.0},
                {"id": "buy_wood", "label": "铜钱 50 → 木材 100", "desc": "用钱买木料。",
                 "disabled": self.resources.get("coin", 0.0) < 50.0},
                {"id": "skip", "label": "不换", "desc": "看看就走。", "disabled": False},
            ]
        elif ev == "blessing":
            self.mood_bonuses.append({"label": "祠堂显灵", "value": 2 * MOOD_DOC_SCALE,
                                      "until": self.total_hours + HOURS_PER_YEAR})
            lines = ["夜里祠堂的灯无缘无故亮了一宿，早上有人看见香炉里结了一小团暖灰。", "满意度 +2（持续一年）。"]
            self._log("祠堂显灵：族人心里安稳，满意度 +2（一年）。", tag="事件")
        elif ev == "child":
            lines = ["天黑了，有个孩子还没回家。村里人举着火把找到很晚。", "好在孩子只是贪玩，最后平安回来了。"]
            options = [
                {"id": "guard", "label": "加强看管", "desc": "以后不让小孩单独乱跑。满意度 -1（一年），之后不再触发孩童事件。", "disabled": False},
                {"id": "ignore", "label": "算了，孩子没事就好", "desc": "不多追究。", "disabled": False},
            ]
        elif ev == "scout":
            ny = self.next_raid_year
            lines = [
                "村口来了个卖山货的外乡人，说话带着山那边的口音，眼睛却一直往粮仓瞟。",
                f"他走后，村里人才想起来：可能是山匪探子。（下次山匪：{self.nation}{cn_year(ny) if ny else '—'}年）",
            ]
            options = [
                {"id": "drive", "label": "把人赶走", "desc": "山匪会恼，下次来袭提前一年。", "disabled": False},
                {"id": "gift", "label": "塞点粮打发（30 粮）", "desc": "探子回去说好话，下次来袭推迟一年。",
                 "disabled": self.resources.get("grain", 0.0) < 30.0},
                {"id": "ignore", "label": "装作没看见", "desc": "什么也不做。", "disabled": False},
            ]
        self._push_dialog("random_event", title, lines, tone="parchment", options=options,
                          meta={"event": ev, "red": red})

    def _resolve_random_event(self, dlg, choice):
        ev = dlg.get("meta", {}).get("event")
        red = bool(dlg.get("meta", {}).get("red"))
        if ev == "migrants":
            if choice == "take":
                free = self.free_beds()
                n = min(10, free)
                names = []
                for _ in range(n):
                    p = self._add_person(self._make_name(), source="migrant")
                    if p:
                        names.append(p["name"])
                if names:
                    if red:
                        half = (n + 1) // 2 if n >= 1 else 0
                        self.red_food_discount_people = half
                        self.red_food_discount_until = self.total_hours + HOURS_PER_YEAR
                        self._log(f"红纸年收留流民 {n} 口（{('、'.join(names[:4]))}{'等' if n > 4 else ''}），口粮减半，不扣满意度。", tag="事件")
                    else:
                        self.mood_bonuses.append({"label": "收留流民", "value": -1 * MOOD_DOC_SCALE,
                                                  "until": self.total_hours + HOURS_PER_YEAR})
                        self._log(f"收留流民 {n} 口（{('、'.join(names[:4]))}{'等' if n > 4 else ''}），口粮紧了，满意度 -1（一年）。", tag="事件")
                else:
                    self._log("全村没有空床，流民只得离开。", tag="事件")
            elif choice == "gift":
                if self.resources.get("grain", 0.0) >= 50.0:
                    self.resources["grain"] -= 50.0
                    self.goodwill_level = min(10, self.goodwill_level + 1)
                    self._log("送流民 50 石粮打发走，山匪好感 +1。", tag="事件")
            elif choice == "refuse":
                if not red:
                    self.mood_bonuses.append({"label": "拒纳流民", "value": 1 * MOOD_DOC_SCALE,
                                              "until": self.total_hours + HOURS_PER_YEAR})
                    self._log("把关门的流民拒之门外，村里人心里不是滋味，满意度 +1（一年）。", tag="事件")
        elif ev == "caravan":
            if choice == "sell_grain" and self.resources.get("grain", 0.0) >= 50.0:
                self.resources["grain"] -= 50.0
                got = self._gain("coin", 80.0)
                self._log(f"商队买卖：卖粮 50，得铜钱 {int(got)}。", tag="事件")
            elif choice == "buy_wood" and self.resources.get("coin", 0.0) >= 50.0:
                self.resources["coin"] -= 50.0
                got = self._gain("wood", 100.0)
                self._log(f"商队买卖：花铜钱 50，得木材 {int(got)}。", tag="事件")
        elif ev == "child":
            if choice == "guard":
                self.mood_bonuses.append({"label": "加强看管", "value": -1 * MOOD_DOC_SCALE,
                                          "until": self.total_hours + HOURS_PER_YEAR})
                self.child_event_off = True
                self._log("加强看管孩子：满意度 -1（一年），孩童事件不再触发。", tag="事件")
        elif ev == "scout":
            if choice == "drive":
                if self.next_raid_year is not None:
                    self.next_raid_year = max(self.year, self.next_raid_year - 1)
                    self.warned_raid_year = None
                    self.planned_raid_year = None
                    self._log(f"赶走探子：山匪下次来袭提前到{self.nation}{cn_year(self.next_raid_year)}年。", tag="事件")
                    self._maybe_warn_raid()
            elif choice == "gift":
                if self.resources.get("grain", 0.0) >= 30.0:
                    self.resources["grain"] -= 30.0
                    if self.next_raid_year is not None:
                        self.next_raid_year += 1
                        self.warned_raid_year = None
                        self.planned_raid_year = None
                        self._log(f"塞粮打发探子：山匪下次来袭推迟到{self.nation}{cn_year(self.next_raid_year)}年。", tag="事件")
                        self._maybe_warn_raid()

    # ------------------------- 集市 / 交易 -------------------------
    def trade_rate(self):
        """1 铜钱换多少粮。红纸年 1.5 倍。"""
        return 6 if self.red_active else 4

    def trade_grain(self, coin_spend):
        coin_spend = int(coin_spend)
        if self.count_kind("market") <= 0:
            return False, "还没有集市。"
        if coin_spend < 1:
            return False, "铜钱太少。"
        if self.resources.get("coin", 0.0) < coin_spend:
            return False, "铜钱不够。"
        cap = self.storage_cap()
        if self.resources.get("grain", 0.0) >= cap - 1e-6:
            return False, "粮仓已经满了。"
        self.resources["coin"] -= coin_spend
        gain = coin_spend * self.trade_rate()
        got = self._gain("grain", gain)
        self._log(f"集市买粮：花铜钱 {coin_spend}，换粮 {int(got)} 石。", tag="村务")
        return True, f"花铜钱 {coin_spend}，换到粮食 {int(got)} 石（1 钱 = {self.trade_rate()} 粮）。"

    def trade_coin(self, grain_spend):
        grain_spend = int(grain_spend)
        if self.count_kind("market") <= 0:
            return False, "还没有集市。"
        if grain_spend < self.trade_rate():
            return False, "至少卖够一份粮。"
        if self.resources.get("grain", 0.0) < grain_spend:
            return False, "粮食不够。"
        rate = self.trade_rate()
        got_coin = int(grain_spend // rate)
        gain = grain_spend % rate
        self.resources["grain"] -= gain
        got = self._gain("coin", got_coin)
        self._log(f"集市卖粮：卖粮 {grain_spend} 石，得铜钱 {int(got)}。", tag="村务")
        return True, f"卖粮 {grain_spend} 石，得铜钱 {int(got)}。"

    # ------------------------- 界面用的只读查询 -------------------------
    def recent_chronicle(self, n=6):
        return list(reversed(self.chronicle[-n:]))

    def active_buffs(self):
        out = []
        if self.red_active:
            paths = "、".join({"grain": "粮尽", "people": "人散", "walls": "城破"}[p] for p in self.red_paths)
            out.append(("红纸", f"紧急优惠生效（{paths}）"))
        for b in self.mood_bonuses:
            if self.total_hours < b.get("until", 0):
                sign = "+" if b.get("value", 0) >= 0 else ""
                out.append(("民心", f"{b['label']} {sign}{b['value'] / MOOD_DOC_SCALE:g}（至 {int(max(0, b.get('until', 0))) // 24 + 1} 天）"))
        if self.total_hours < self.growth_bonus_until:
            out.append(("人口", "赐宴：来年添丁更旺"))
        if self.total_hours < self.drought_until:
            out.append(("天气", "旱年：农田减产"))
        if self.adaptations:
            out.append(("匪讯", "山匪已学会：" + "、".join(ADAPT_NAMES[a] for a in self.adaptations)))
        return out


# ======================================================================
#                             界面（Tkinter Canvas）
# ======================================================================

PALETTE = {
    "bg": "#e6d8b8",
    "panel": "#f3e7cc",
    "panel2": "#eadcbc",
    "panel_dark": "#d9c69d",
    "line": "#b6a077",
    "line_soft": "#cdbb94",
    "ink": "#3d2e20",
    "ink_soft": "#5a4634",
    "dim": "#7d6a54",
    "faint": "#9c886a",
    "accent": "#a63d2f",
    "accent_dark": "#7e2b20",
    "gold": "#b8892c",
    "good": "#5f7d45",
    "bad": "#a63d2f",
    "blue": "#4f6f86",
    "button": "#e3d2ad",
    "button_hover": "#d8c39a",
    "button_sel": "#f7edd5",
    "map_grass1": "#d6d3a1",
    "map_grass2": "#cfcb97",
    "map_dirt": "#d9c7a3",
    "map_dirt2": "#d3c09a",
    "map_border": "#8e7a58",
    "map_inside": "#f0dfaa",
    "wall_wood": "#a9743e",
    "wall_stone": "#98938a",
    "wall_gate": "#6e4b33",
    "hp_good": "#6f9a4e",
    "hp_mid": "#c79a36",
    "hp_bad": "#b24b3b",
    "yellow": "#d9b24c",
    "orange": "#d58a3a",
    "red": "#b5422f",
    "cream": "#f6ecd2",
}

SAVE_PATH = Path(__file__).resolve().parent / "data" / "xiaoguo_save.json"


WINDOW_W = 1200
WINDOW_H = 720
SIDE_W = 368
INFO_H = 152
INFO_MAX_H = 220
HAND_FONT = "楷体"
MAP_W = 796
MAP_H = 606
MAP_PX = MAP_W  # 旧代码兼容别名（原为正方形 560）

# 可移动视角性能：静态图层额外缓存 PAN_CACHE_X/Y 像素（拖动一小段只需 cv.move，不必重画）；
# 拖动/按键平移的帧间隔下限（毫秒），把高频鼠标移动事件合并为约 30~35fps 的重绘。
PAN_CACHE_X = 140.0
PAN_CACHE_Y = 110.0
PAN_FRAME_MS = 28

# 2.5D 斜 45° 等距投影：格子 (r,c) 的中心 = (OX + (c-r)*HW, OY + (c+r)*HH)
# 20×20 的整张地图呈菱形：宽 40*HW=760、高 40*HH=580，底下再加一层地形厚度。
ISO_OX = 398.0
ISO_OY = 17.0
ISO_HW = 19.0
ISO_HH = 14.5
ISO_SLAB = 14.0
# v4.4 大世界：视口中心固定为沙盘中心，相机平移量 cam_x / cam_y 叠加在投影上
VIEW_CX = MAP_W / 2.0
VIEW_CY = MAP_H / 2.0 + 3.0

CATEGORY_FILL = {
    "居所": "#e7c69f",
    "生产": "#cfd9a8",
    "公共": "#c6d6de",
    "防御": "#dbb9ae",
}
TONE_STYLE = {
    "parchment": ("#f5ebd2", "#b6a077", "#3d2e20"),
    "yellow": ("#f4e2a8", "#a47c25", "#3d2e20"),
    "orange": ("#f3d0a6", "#a86126", "#3d2e20"),
    "red": ("#efc2b4", "#8f3325", "#3d2e20"),
    "ink": ("#ece1c8", "#8a7359", "#3d2e20"),
    "ending": ("#eadcc2", "#7e2b20", "#3d2e20"),
}

# 2.5D 建筑体块：h=墙体高度(px)，roof_h=屋顶高度(px)
ISO_STYLE = {
    "hut": {"h": 15, "roof_h": 14, "style": "thatch", "wall": "#e6d4ae", "roof": "#cc9f58", "trim": "#8a6234"},
    "wood_house": {"h": 21, "roof_h": 15, "style": "hip", "wall": "#dcbf93", "roof": "#9c6040", "trim": "#6b4224", "chimney": True},
    "brick_house": {"h": 26, "roof_h": 16, "style": "hip", "wall": "#e2d6c2", "roof": "#8f5a4c", "trim": "#5c382e", "windows": 2, "chimney": True},
    "lumber": {"h": 17, "roof_h": 11, "style": "hip", "wall": "#cfa474", "roof": "#7e5738", "trim": "#5b3a21"},
    "quarry": {"h": 10, "roof_h": 0, "style": "quarry", "wall": "#b9b3a6", "roof": "#cbc5b9", "trim": "#777165"},
    "farm": {"h": 4, "roof_h": 0, "style": "plot", "wall": "#cfb26a", "roof": "#dcc27a", "trim": "#8f753f"},
    "market": {"h": 14, "roof_h": 10, "style": "market", "wall": "#e3d1ac", "roof": "#b8513d", "trim": "#7a4c30"},
    "warehouse": {"h": 22, "roof_h": 11, "style": "barn", "wall": "#cdb58c", "roof": "#84705a", "trim": "#5c4935"},
    "well": {"h": 9, "roof_h": 0, "style": "well", "wall": "#b9b2a4", "roof": "#8b5b3c", "trim": "#5f4a36"},
    "school": {"h": 22, "roof_h": 14, "style": "hip", "wall": "#e5d8bb", "roof": "#6c7f8c", "trim": "#3f4f59", "windows": 2},
    "stage": {"h": 15, "roof_h": 12, "style": "stage", "wall": "#a95a45", "roof": "#8f3931", "trim": "#6a2a24"},
    "ancestral": {"h": 22, "roof_h": 15, "style": "temple", "wall": "#d6c7ab", "roof": "#5e7260", "trim": "#7c3a2c"},
    "wood_wall": {"h": 20, "roof_h": 0, "style": "wall", "wall": "#bb8a52", "roof": "#d2a36a", "trim": "#7a5229"},
    "stone_wall": {"h": 25, "roof_h": 0, "style": "wall", "wall": "#a8a295", "roof": "#c2bcb0", "trim": "#6d685e"},
    "gate": {"h": 27, "roof_h": 11, "style": "gate", "wall": "#a1805d", "roof": "#6e4d36", "trim": "#4b3120"},
    "watchtower": {"h": 46, "roof_h": 14, "style": "tower", "wall": "#b68756", "roof": "#6b4b32", "trim": "#4c3320"},
    "school_yard": {"h": 5, "roof_h": 0, "style": "plot", "wall": "#c9ad7d", "roof": "#d7bd8c", "trim": "#8b6c42"},
}

# 开局模式：从零开始 / 旧村残骸
GAME_MODES = {
    "scratch": {
        "name": "从零开始", "icon": "sprout", "short": "从零开始",
        "desc": "一片空地，王二和李婶搭起第一间茅屋，从第一块木料开始。",
    },
    "ruins": {
        "name": "旧村残骸", "icon": "ruin", "short": "旧村残骸",
        "desc": "不知哪一年留下的旧村：断墙半圯、旧井还在。收拾收拾，还能住人。",
    },
}

# 旧村残骸开局：7×7 旧墙圈（r,c ∈ 7..13）上的残存墙段 / 断壁。
# 数值为耐久比例；0 表示只剩断壁残基（可以修，也可以留着当缺口）。
RUIN_WALLS = (
    (7, 7, "stone_wall", 0.55), (7, 8, "stone_wall", 0.42), (7, 9, "stone_wall", 0.60),
    (7, 11, "stone_wall", 0.35), (7, 12, "stone_wall", 0.48), (7, 13, "stone_wall", 0.28),
    (8, 13, "stone_wall", 0.0),
    (9, 13, "stone_wall", 0.50), (10, 13, "stone_wall", 0.22), (11, 13, "wood_wall", 0.45),
    (12, 13, "stone_wall", 0.45), (13, 12, "stone_wall", 0.32), (13, 11, "stone_wall", 0.58),
    (13, 10, "gate", 0.40), (13, 9, "stone_wall", 0.0), (13, 8, "stone_wall", 0.40),
    (13, 7, "stone_wall", 0.25), (12, 7, "stone_wall", 0.0), (11, 7, "stone_wall", 0.52),
    (10, 7, "stone_wall", 0.36), (9, 7, "stone_wall", 0.58), (8, 7, "wood_wall", 0.55),
)
RUIN_DECOR = {
    (8, 8): "ruin_pillar", (8, 11): "ruin_floor",
    (11, 8): "ruin_floor", (11, 12): "ruin_pillar", (12, 11): "ruin_floor",
}


class XiaoguoGame:
    """《小国寡民》主窗口：地图 + 侧栏 + 弹窗 + 史册。"""

    def __init__(self, main_app):
        self.main = main_app
        parent = getattr(main_app, "root", None)
        top = tk.Toplevel(parent)
        if hasattr(main_app, "register_window"):
            self.win = main_app.register_window(top)
        else:
            self.win = top
        self.win.title(f"{APP_TITLE} — MiniOS Lite")
        self.win.configure(bg=PALETTE["bg"])
        fit_window(self.win, WINDOW_W, WINDOW_H, min_w=1080, min_h=680)
        self.win.resizable(False, False)

        self.sim = VillageSim(load_save=True)
        self.speed = 1
        self._resume_speed = 1
        self.build_mode = None
        self.selected_key = None
        self.category = "居所"
        self._mouse_cell = None
        self._dragging = False
        self._drag_last = None
        self._alive = True
        self._frame = 0
        self._last = time.perf_counter()
        self._last_autosave = time.perf_counter()
        self._job = None
        self._dialog_open = False
        self._dialog_id = None
        self._overlay = None
        self._nation_entry = None
        self._mode_flow = None
        self._info_sig = None
        self._last_log_sig = None
        self._flash_msg = ""
        self._flash_ok = True
        self._flash_until = 0.0
        self._sub_windows = {}
        self._layer_tag = "dyn"
        self._drawn_decor_sig = None
        self._drawn_struct_sig = None
        self._icon_cache = {}
        self._drawn_view_sig = None
        self._shown_unlocked_rect = tuple(self.sim.unlocked_rect)
        self.cam_x = 0.0
        self.cam_y = 0.0
        self._pan_candidate = None
        self._panning = False
        self._hud_rects = {}
        self._hud_layer_sig = None
        self._drawn_fog_sig = None
        self._scene_anchor_cam = None      # 静态图层锚点镜头（缓存原点）
        self._scene_applied_cam = None     # 静态图层当前平移到的镜头
        self._scene_rect = None
        self._pan_render_job = None
        self._pan_last_render = 0.0

        self.era_var = tk.StringVar()
        self.time_var = tk.StringVar()
        self.hint_var = tk.StringVar()
        self.pop_title_var = tk.StringVar()
        self.pop_val_var = tk.StringVar()
        self.mood_val_var = tk.StringVar()

        self._build_ui()
        self._draw_map_base()
        self._update_hint()
        self._refresh_vars()
        self._refresh_side(force_info=True)
        # 全新开局（没有读到旧存档）：先让玩家选开局模式
        if not getattr(self.sim, "loaded_from_save", True):
            self._open_mode_select({"kind": "startup", "from_ending": False,
                                    "cancelable": False, "save_on_close": False})

        self.win.bind("<KeyPress>", self._on_key)
        self.win.bind("<Destroy>", self._on_destroy, add="+")
        self.win.protocol("WM_DELETE_WINDOW", self._close)
        self.win.after(50, self._tick)

    # ------------------------------ 界面搭建 ------------------------------
    def _build_ui(self):
        P = PALETTE
        # 顶栏
        head = tk.Frame(self.win, bg=P["ink"], height=38)
        head.pack(fill=tk.X)
        head.pack_propagate(False)
        left = tk.Frame(head, bg=P["ink"])
        left.pack(side=tk.LEFT, padx=(10, 0))
        self._icon_label(left, "village", "小国寡民", font=(UI_FONT, 12, "bold"),
                         bg=P["ink"], fg=P["cream"], size=22, gap=6).pack(side=tk.LEFT)
        tk.Label(left, textvariable=self.era_var, font=(HAND_FONT, 12, "bold"),
                 bg=P["ink"], fg="#e8ca86").pack(side=tk.LEFT, padx=(10, 0))

        right = tk.Frame(head, bg=P["ink"])
        right.pack(side=tk.RIGHT, padx=(0, 8))
        tk.Label(right, textvariable=self.time_var, font=(UI_FONT, 9, "bold"),
                 bg=P["ink"], fg=P["cream"]).pack(side=tk.LEFT, padx=(0, 8))
        self.speed_btns = {}
        for sp, label in ((0, "暂停"), (1, "1×"), (2, "2×"), (4, "4×")):
            btn = tk.Button(right, text=label, font=(UI_FONT, 9, "bold"),
                            command=lambda s=sp: self._set_speed(s),
                            relief=tk.FLAT, bd=0, padx=6, pady=2,
                            cursor="hand2", highlightthickness=0)
            btn.pack(side=tk.LEFT, padx=1)
            self.speed_btns[sp] = btn
        tk.Frame(right, bg="#6b5744", width=1, height=18).pack(side=tk.LEFT, padx=6)
        for label, cmd, tip in (
            ("史册", self._open_archive, "编年史与历代终卷"),
            ("名册", self._open_villagers, "村民名册"),
            ("？", self._open_help, "玩法说明"),
            ("重开", self._confirm_restart, "重新开一局"),
        ):
            btn = tk.Button(right, text=label, font=(UI_FONT, 8, "bold"),
                            command=cmd, bg="#544233", fg=P["cream"],
                            activebackground="#6b5744", activeforeground=P["cream"],
                            relief=tk.FLAT, bd=0, padx=6, pady=3,
                            cursor="hand2", highlightthickness=0)
            btn.pack(side=tk.LEFT, padx=2)

        # 资源条
        bar = tk.Frame(self.win, bg=P["bg"])
        bar.pack(fill=tk.X, padx=8, pady=(4, 0))
        self.res_vars = {}
        self.res_rate_vars = {}
        self.res_val_lbl = {}
        for i, k in enumerate(RES_KEYS):
            card = tk.Frame(bar, bg=P["panel2"], highlightbackground=P["line_soft"],
                            highlightthickness=1)
            card.grid(row=0, column=i, sticky="nsew", padx=3, pady=2)
            top_row = tk.Frame(card, bg=P["panel2"])
            top_row.pack(fill=tk.X, padx=6, pady=(2, 0))
            self._icon_label(top_row, RES_ICONS[k], RES_NAMES[k], font=(UI_FONT, 8, "bold"),
                             bg=P["panel2"], fg=P["ink_soft"], size=15, gap=3).pack(side=tk.LEFT)
            rv = tk.StringVar(value="")
            self.res_rate_vars[k] = rv
            tk.Label(top_row, textvariable=rv, font=(UI_FONT, 7),
                     bg=P["panel2"], fg=P["dim"]).pack(side=tk.RIGHT)
            vv = tk.StringVar(value="")
            self.res_vars[k] = vv
            vl = tk.Label(card, textvariable=vv, font=(UI_FONT, 11, "bold"),
                          bg=P["panel2"], fg=P["ink"], anchor="w")
            vl.pack(fill=tk.X, padx=6, pady=(0, 2))
            self.res_val_lbl[k] = vl
            bar.grid_columnconfigure(i, weight=1, uniform="res")

        # 人口卡
        pop_card = tk.Frame(bar, bg=P["panel2"], highlightbackground=P["line_soft"],
                            highlightthickness=1)
        pop_card.grid(row=0, column=4, sticky="nsew", padx=3, pady=2)
        pop_head = tk.Frame(pop_card, bg=P["panel2"])
        pop_head.pack(fill=tk.X, padx=6, pady=(2, 0))
        self._icon_label(pop_head, "people", "", font=(UI_FONT, 8, "bold"),
                         bg=P["panel2"], fg=P["ink_soft"], size=15).pack(side=tk.LEFT)
        tk.Label(pop_head, textvariable=self.pop_title_var, font=(UI_FONT, 8, "bold"),
                 bg=P["panel2"], fg=P["ink_soft"], anchor="w").pack(side=tk.LEFT, padx=(3, 0))
        pop_lbl = tk.Label(pop_card, textvariable=self.pop_val_var, font=(UI_FONT, 11, "bold"),
                           bg=P["panel2"], fg=P["ink"], anchor="w")
        pop_lbl.pack(fill=tk.X, padx=6, pady=(0, 2))
        # 民心卡
        mood_card = tk.Frame(bar, bg=P["panel2"], highlightbackground=P["line_soft"],
                             highlightthickness=1)
        mood_card.grid(row=0, column=5, sticky="nsew", padx=3, pady=2)
        mood_head = tk.Frame(mood_card, bg=P["panel2"])
        mood_head.pack(fill=tk.X, padx=6, pady=(2, 0))
        self._icon_label(mood_head, "happy", "民心", font=(UI_FONT, 8, "bold"),
                         bg=P["panel2"], fg=P["ink_soft"], size=15, gap=3).pack(side=tk.LEFT)
        mood_val_row = tk.Frame(mood_card, bg=P["panel2"])
        mood_val_row.pack(fill=tk.X, padx=6, pady=(0, 2))
        self.mood_val_icon = tk.Label(mood_val_row, bg=P["panel2"], bd=0)
        self.mood_val_icon.pack(side=tk.LEFT)
        self.mood_lbl = tk.Label(mood_val_row, textvariable=self.mood_val_var, font=(UI_FONT, 11, "bold"),
                                 bg=P["panel2"], fg=P["ink"], anchor="w")
        self.mood_lbl.pack(side=tk.LEFT, padx=(3, 0))
        bar.grid_columnconfigure(4, weight=1, uniform="popmood")
        bar.grid_columnconfigure(5, weight=1, uniform="popmood")
        for w in (pop_card, pop_lbl, pop_head, mood_card, mood_head, mood_val_row, self.mood_val_icon, self.mood_lbl):
            w.bind("<Button-1>", lambda e: self._open_villagers())
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass

        # 主体：地图 + 侧栏
        self.body = tk.Frame(self.win, bg=P["bg"])
        self.body.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        self.cv = tk.Canvas(self.body, width=MAP_W, height=MAP_H, bg="#e9dfc6",
                            highlightthickness=2, highlightbackground=P["map_border"])
        self.cv.pack(side=tk.LEFT)
        self.cv.bind("<ButtonPress-1>", self._on_map_press)
        self.cv.bind("<B1-Motion>", self._on_map_drag)
        self.cv.bind("<ButtonRelease-1>", self._on_map_release)
        self.cv.bind("<Button-3>", self._on_map_right)
        self.cv.bind("<Motion>", self._on_map_motion)
        self.cv.bind("<Leave>", self._on_map_leave)

        self.side = tk.Frame(self.body, bg=P["bg"], width=SIDE_W)
        self.side.pack(side=tk.LEFT, padx=(10, 0), fill=tk.Y)
        self.side.pack_propagate(False)

        self.info_outer = tk.Frame(self.side, bg=P["panel"], height=INFO_H,
                                   highlightbackground=P["line"], highlightthickness=1)
        self.info_outer.pack(fill=tk.X)
        self.info_outer.pack_propagate(False)
        self.info_inner = tk.Frame(self.info_outer, bg=P["panel"])
        self.info_inner.pack(fill=tk.BOTH, expand=True)

        tabs = tk.Frame(self.side, bg=P["bg"])
        tabs.pack(fill=tk.X, pady=(5, 2))
        self.cat_btns = {}
        for i, cat in enumerate(CATEGORIES):
            btn = tk.Button(tabs, text=cat, font=(UI_FONT, 9, "bold"),
                            command=lambda c=cat: self._set_category(c),
                            relief=tk.FLAT, bd=0, padx=4, pady=4,
                            cursor="hand2", highlightthickness=0)
            btn.grid(row=0, column=i, sticky="nsew", padx=2)
            tabs.grid_columnconfigure(i, weight=1, uniform="tabs")
            self.cat_btns[cat] = btn
        self.hint_lbl = tk.Label(self.side, textvariable=self.hint_var, font=(UI_FONT, 8),
                                 bg=P["bg"], fg=P["dim"], justify=tk.LEFT, anchor="w",
                                 wraplength=SIDE_W - 4)
        self.hint_lbl.pack(fill=tk.X, pady=(0, 2))

        self.build_grid = tk.Frame(self.side, bg=P["bg"])
        self.build_grid.pack(fill=tk.X)
        self.build_btns = {}
        self._rebuild_build_grid()

        log_head = tk.Frame(self.side, bg=P["bg"])
        log_head.pack(fill=tk.X, pady=(5, 1))
        self._icon_label(log_head, "scroll", "村中纪事", font=(UI_FONT, 8, "bold"),
                         bg=P["bg"], fg=P["ink_soft"], size=15, gap=3).pack(side=tk.LEFT)
        self.raid_lbl_var = tk.StringVar(value="")
        tk.Label(log_head, textvariable=self.raid_lbl_var, font=(UI_FONT, 8, "bold"),
                 bg=P["bg"], fg=P["accent"]).pack(side=tk.RIGHT)
        self.log_text = tk.Text(self.side, height=5, bg=P["panel"], fg=P["ink_soft"],
                                relief=tk.FLAT, bd=0, font=(UI_FONT, 8), wrap=tk.WORD,
                                padx=6, pady=4, highlightthickness=1,
                                highlightbackground=P["line_soft"], highlightcolor=P["line_soft"],
                                state=tk.DISABLED, cursor="arrow", spacing1=1, spacing3=1)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self._style_cat_tabs()
        self._style_build_buttons()

    # ------------------------------ 彩色图标辅助 ------------------------------
    def _icon_photo(self, name, size=18):
        key = (str(name), int(size))
        if key in self._icon_cache:
            return self._icon_cache[key]
        photo = None
        try:
            from PIL import ImageTk
            img = make_icon_image(name, int(size))
            if img is not None:
                photo = ImageTk.PhotoImage(img)
        except Exception:
            photo = None
        self._icon_cache[key] = photo
        return photo

    def _icon_label(self, parent, name, text, font=None, bg=None, fg=None,
                    size=18, gap=4, **kw):
        wrap = tk.Frame(parent, bg=bg or parent.cget("bg"))
        photo = self._icon_photo(name, size)
        if photo is not None:
            tk.Label(wrap, image=photo, bg=bg, bd=0, highlightthickness=0).pack(side=tk.LEFT)
        if text != "":
            tk.Label(wrap, text=text, font=font, bg=bg, fg=fg, **kw).pack(
                side=tk.LEFT, padx=(gap if photo is not None else 0, 0))
        return wrap

    def _icon_button(self, parent, text, command, icon=None, size=16, **kw):
        photo = self._icon_photo(icon, size) if icon else None
        if photo is not None:
            return tk.Button(parent, text=" " + str(text), image=photo, compound=tk.LEFT,
                             command=command, **kw)
        return tk.Button(parent, text=str(text), command=command, **kw)

    # ------------------------------ 2.5D 等距投影工具 / 地图静态底图 ------------------------------
    def _iso_default(self, r, c):
        """未加相机平移的默认屏幕坐标（用于相机边界与回村）。"""
        return (VIEW_CX + (c - r) * ISO_HW, VIEW_CY + (c + r - 2 * HOME_C) * ISO_HH)

    def _iso_center(self, r, c):
        return (VIEW_CX + (c - r) * ISO_HW - self.cam_x,
                VIEW_CY + (c + r - 2 * HOME_C) * ISO_HH - self.cam_y)

    def _iso_diamond(self, r, c, scale=1.0, lift=0.0):
        cx, cy = self._iso_center(r, c)
        hw, hh = ISO_HW * scale, ISO_HH * scale
        cy -= lift
        return [(cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)]

    def _iso_poly(self, pts):
        out = []
        for x, y in pts:
            out.extend((x, y))
        return out

    # ------------------------------ 相机平移 ------------------------------
    def _land_bbox_default(self):
        """解锁土地在默认坐标里的外接矩形（含沙盘边、不含投影偏移）。"""
        r0, r1, c0, c1 = self.sim.unlocked_rect
        pts = [self._iso_default(r0, c0), self._iso_default(r0, c1),
               self._iso_default(r1, c1), self._iso_default(r1, c0)]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return (min(xs) - ISO_HW, max(xs) + ISO_HW,
                min(ys) - ISO_HH, max(ys) + ISO_HH)

    def _clamp_camera(self):
        x0, x1, y0, y1 = self._land_bbox_default()
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        tx = cx - self.cam_x     # 当前镜头中心对应的默认坐标
        ty = cy - self.cam_y
        # 镜头中心可以在解锁土地的外接框里自由移动，再向外多留 48px 看云海边缘
        tx = max(x0 - 48.0, min(x1 + 48.0, tx))
        ty = max(y0 - 48.0, min(y1 + 48.0, ty))
        tx = max(90.0, min(MAP_W - 90.0, tx))
        ty = max(80.0, min(MAP_H - 80.0, ty))
        self.cam_x = cx - tx
        self.cam_y = cy - ty

    def _focus_cell(self, r, c, clamp=True):
        px, py = self._iso_default(r, c)
        self.cam_x = px - VIEW_CX
        self.cam_y = py - VIEW_CY
        if clamp:
            self._clamp_camera()

    def _center_camera_home(self):
        r0, r1, c0, c1 = self.sim.unlocked_rect
        px, py = self._iso_default(HOME_C, HOME_C)
        self.cam_x = px - VIEW_CX
        self.cam_y = py - VIEW_CY
        self._clamp_camera()
        self._flash("回到村子中心。", True, 1.6)

    def _focus_new_land(self):
        s = self.sim
        lu = getattr(s, "last_unlock", None)
        if lu:
            fr, fc = lu["focus"]
            self._focus_cell(fr, fc)
            w, h = lu["size"]
            self._flash(f"镜头看向{lu['dir']}边新解锁的土地（已探明 {w}×{h}）。", True, 2.4)
            return
        info = s.next_expansion_info()
        if info:
            # 还没解锁过：把镜头挪到云海边上，让玩家看见下一块地大概在哪个方向
            r0, r1, c0, c1 = s.unlocked_rect
            side = info["side"]
            if side == "E":
                fr, fc = (r0 + r1) / 2.0, c1 + 2.5
            elif side == "W":
                fr, fc = (r0 + r1) / 2.0, c0 - 2.5
            elif side == "N":
                fr, fc = r0 - 2.5, (c0 + c1) / 2.0
            else:
                fr, fc = r1 + 2.5, (c0 + c1) / 2.0
            self._focus_cell(fr, fc)
            self._flash(f"{info['dir']}边还是云海：人口到 {info['threshold']} 口，云雾会散开一块新土地（现在 {len(s.population)} 口）。",
                        True, 3.4)
        else:
            self._flash("整片天地都已探明，再没有云海挡路了。", True, 2.4)

    def _move_camera_keys(self, dx, dy):
        self.cam_x += dx
        self.cam_y += dy
        self._clamp_camera()
        self._render_map()

    def _reset_render_cache(self):
        """整局重开 / 切换世界时清空静态图层缓存，强制下次完整重建。"""
        self._drawn_view_sig = None
        self._drawn_decor_sig = None
        self._drawn_struct_sig = None
        self._drawn_fog_sig = None
        self._scene_anchor_cam = None
        self._scene_applied_cam = None
        self._scene_rect = None
        self._hud_layer_sig = None

    def _cancel_pan_render(self):
        job = self._pan_render_job
        self._pan_render_job = None
        if job is not None:
            try:
                self.win.after_cancel(job)
            except Exception:
                pass

    def _request_pan_render(self):
        """拖动镜头时合并高频 Motion 事件：最多每 PAN_FRAME_MS 重绘一帧。"""
        if not self._alive:
            return
        if self._pan_render_job is not None:
            return
        now = time.perf_counter()
        wait = self._pan_last_render + PAN_FRAME_MS / 1000.0 - now
        if wait <= 0.004:
            self._pan_last_render = now
            self._render_map()
        else:
            try:
                self._pan_render_job = self.win.after(max(1, int(wait * 1000)), self._flush_pan_render)
            except Exception:
                self._pan_last_render = now
                self._render_map()

    def _flush_pan_render(self):
        self._pan_render_job = None
        if not self._alive:
            return
        self._pan_last_render = time.perf_counter()
        self._render_map()

    # ---------- 可移动视角：限制可见范围 + 静态图层缓存 ----------
    def _in_scene_window(self, cx, cy, margin_x=0.0, margin_y=0.0):
        """当前缓存窗口（视口 + PAN_CACHE 余量）内的屏幕坐标是否要继续绘制。"""
        return (-PAN_CACHE_X - margin_x <= cx <= MAP_W + PAN_CACHE_X + margin_x
                and -PAN_CACHE_Y - margin_y <= cy <= MAP_H + PAN_CACHE_Y + margin_y)

    def _visible_rc_bounds(self, margin_x=0.0, margin_y=0.0, pad=2):
        """把缓存窗口的四个角反投影成 (r0, r1, c0, c1)，循环只遍历看得见 + 即将露出的地格。"""
        x0 = -PAN_CACHE_X - margin_x
        x1 = MAP_W + PAN_CACHE_X + margin_x
        y0 = -PAN_CACHE_Y - margin_y
        y1 = MAP_H + PAN_CACHE_Y + margin_y
        rs, cs = [], []
        for x in (x0, x1):
            a = (x + self.cam_x - VIEW_CX) / ISO_HW
            for y in (y0, y1):
                b = (y + self.cam_y - VIEW_CY + 2 * HOME_C * ISO_HH) / ISO_HH
                rs.append((b - a) / 2.0)
                cs.append((a + b) / 2.0)
        return (max(0, int(math.floor(min(rs))) - pad), min(GRID - 1, int(math.ceil(max(rs))) + pad),
                max(0, int(math.floor(min(cs))) - pad), min(GRID - 1, int(math.ceil(max(cs))) + pad))

    # ------------------------------ 云海与沙盘底图 ------------------------------
    def _draw_cloud_puff(self, cv, cx, cy, scale=1.0, far=False):
        s = float(scale)
        if far:
            shadow, mid, light, hi, line = "#d2e0e0", "#e8efea", "#f2f3ea", "#f8f7ee", "#c6d6d8"
        else:
            shadow, mid, light, hi, line = "#c3d4d7", "#dfeae7", "#eef2e9", "#f9f8ef", "#adc4ca"
        cv.create_oval(cx - 34 * s, cy - 5 * s, cx + 34 * s, cy + 17 * s,
                       fill=shadow, outline=line, width=1, tags="fog")
        cv.create_oval(cx - 31 * s, cy - 14 * s, cx + 12 * s, cy + 12 * s,
                       fill=mid, outline="", tags="fog")
        cv.create_oval(cx - 8 * s, cy - 23 * s, cx + 26 * s, cy + 8 * s,
                       fill=light, outline="", tags="fog")
        cv.create_oval(cx - 18 * s, cy - 19 * s, cx + 6 * s, cy - 1 * s,
                       fill=hi, outline="", tags="fog")
        if not far:
            cv.create_arc(cx - 17 * s, cy - 17 * s, cx + 5 * s, cy - 2 * s,
                          start=20, extent=115, style=tk.ARC, outline=line, width=1.2, tags="fog")

    def _draw_fog_layer(self, view_sig):
        cv = self.cv
        s = self.sim
        cv.delete("fog")
        r0, r1, c0, c1 = s.unlocked_rect
        # 1) 远处零星漂浮的薄云（世界坐标锚定，随镜头移动，不闪烁）
        for i in range(28):
            rr = (i * 13 + 4) % GRID
            cc = (i * 29 + 7) % GRID
            if s.is_unlocked(rr, cc):
                continue
            cx, cy = self._iso_center(rr, cc)
            if not self._in_scene_window(cx, cy, 70, 60):
                continue
            self._draw_cloud_puff(cv, cx, cy + 4, 0.62 + (i % 3) * 0.16, far=True)
        # 2) 贴着解锁土地四边的厚云墙：没去过的地方都被云盖住
        #    先铺一层更远、更淡的大云团做云海纵深，再铺贴边的清晰云团
        outer = []
        outer += [(r0 - 2, c) for c in range(c0 - 2, c1 + 3)]
        outer += [(r1 + 2, c) for c in range(c0 - 2, c1 + 3)]
        outer += [(r, c0 - 2) for r in range(r0 - 1, r1 + 2)]
        outer += [(r, c1 + 2) for r in range(r0 - 1, r1 + 2)]
        for i, (rr, cc) in enumerate(outer):
            if rr < 0 or rr >= GRID or cc < 0 or cc >= GRID:
                continue
            cx, cy = self._iso_center(rr, cc)
            if rr < r0:
                cy -= 6
            elif rr > r1:
                cy += 6
            if cc < c0:
                cx -= 6
            elif cc > c1:
                cx += 6
            if not self._in_scene_window(cx, cy, 76, 56):
                continue
            sc = 1.08 + ((rr * 7 + cc * 11 + i) % 4) * 0.10
            self._draw_cloud_puff(cv, cx, cy + 4, sc, far=True)
        border = []
        border += [(r0 - 1, c) for c in range(c0 - 1, c1 + 2)]
        border += [(r1 + 1, c) for c in range(c0 - 1, c1 + 2)]
        border += [(r, c0 - 1) for r in range(r0, r1 + 1)]
        border += [(r, c1 + 1) for r in range(r0, r1 + 1)]
        for i, (rr, cc) in enumerate(border):
            if rr < 0 or rr >= GRID or cc < 0 or cc >= GRID:
                continue
            cx, cy = self._iso_center(rr, cc)
            # 云团整体往云海方向偏一点，让土地边缘还看得清；每团略微错落，不排成机械直线
            jitter = ((rr * 13 + cc * 29 + i * 7) % 5) - 2
            if rr < r0:
                cy -= 8 + jitter
            elif rr > r1:
                cy += 6 + jitter
            if cc < c0:
                cx -= 7 + jitter
            elif cc > c1:
                cx += 7 + jitter
            if not self._in_scene_window(cx, cy, 58, 46):
                continue
            sc = 0.86 + ((rr * 17 + cc * 31) % 6) * 0.065
            self._draw_cloud_puff(cv, cx, cy, sc, far=False)
        self._drawn_fog_sig = view_sig

    def _draw_cloud_sea_bg(self, cv):
        # 整片背景是柔和的云海：几条横向色带 + 轻柔的雾团。独立 bg 标签，不随镜头平移重画
        cv.delete("bg")
        bands = ((0.00, 0.14, "#d4e3e5"), (0.14, 0.28, "#d9e6e6"),
                 (0.28, 0.44, "#dfeae7"), (0.44, 0.60, "#e4ede7"),
                 (0.60, 0.76, "#e8efe6"), (0.76, 0.90, "#ecf1e5"),
                 (0.90, 1.00, "#eef2e4"))
        for a, b, col in bands:
            cv.create_rectangle(0, MAP_H * a, MAP_W, MAP_H * b + 1,
                                fill=col, outline="", tags="bg")
        for i in range(12):
            gx = (i * 173 + 80) % (MAP_W + 140) - 70
            gy = (i * 97 + 60) % (MAP_H + 60) - 30
            rr = 58 + (i % 4) * 20
            cv.create_oval(gx - rr, gy - rr * 0.32, gx + rr, gy + rr * 0.32,
                           fill="#e9f0ec" if i % 2 else "#e6eee9", outline="", tags="bg")
        cv.tag_lower("bg")

    def _draw_map_base(self):
        cv = self.cv
        s = self.sim
        cv.delete("base")
        cv.configure(bg="#dfeae7")
        self._draw_cloud_sea_bg(cv)
        r0, r1, c0, c1 = s.unlocked_rect
        # 解锁土地菱形的四个角（随相机平移）
        ct = self._iso_center(r0, c0); cr = self._iso_center(r0, c1)
        cb = self._iso_center(r1, c1); cl = self._iso_center(r1, c0)
        top = (ct[0], ct[1] - ISO_HH)
        right = (cr[0] + ISO_HW, cr[1])
        bottom = (cb[0], cb[1] + ISO_HH)
        left = (cl[0] - ISO_HW, cl[1])
        T = ISO_SLAB
        # 1) 沙盘下的两层云影 / 台面投影，让浮在云海上的土地有厚度
        cx0 = (left[0] + right[0]) / 2.0
        cy0 = (top[1] + bottom[1]) / 2.0
        hw = max(1.0, (right[0] - left[0]) / 2.0)
        hh = max(1.0, (bottom[1] - top[1]) / 2.0)
        for pad, dy, col in ((26.0, 24.0, "#c3d4d6"), (17.0, 15.0, "#cbd9d7")):
            sx, sy = (hw + pad) / hw, (hh + pad * 0.72) / hh
            pts = [(cx0 + (p[0] - cx0) * sx, cy0 + (p[1] - cy0) * sy + dy)
                   for p in (top, right, bottom, left)]
            cv.create_polygon(self._iso_poly(pts), fill=col, outline="", tags="base")
        # 2) 地形底座：草皮唇边 + 土层侧壁（左前亮 / 右前暗）
        cv.create_polygon(self._iso_poly([left, bottom,
                                          (bottom[0], bottom[1] + 4.5), (left[0], left[1] + 4.5)]),
                          fill="#8d9a62", outline="#6f7b4b", width=1, tags="base")
        cv.create_polygon(self._iso_poly([bottom, right,
                                          (right[0], right[1] + 4.5), (bottom[0], bottom[1] + 4.5)]),
                          fill="#7e8b56", outline="#647044", width=1, tags="base")
        cv.create_polygon(self._iso_poly([(left[0], left[1] + 4.5), (bottom[0], bottom[1] + 4.5),
                                          (bottom[0], bottom[1] + T), (left[0], left[1] + T)]),
                          fill="#a58a61", outline="#7c6546", width=1, tags="base")
        cv.create_polygon(self._iso_poly([(bottom[0], bottom[1] + 4.5), (right[0], right[1] + 4.5),
                                          (right[0], right[1] + T), (bottom[0], bottom[1] + T)]),
                          fill="#8d7350", outline="#685338", width=1, tags="base")
        for dy, col_l, col_r in ((9.0, "#b2966c", "#9c8160"), (12.0, "#97805c", "#866d4e")):
            cv.create_line(left[0] + 2, left[1] + dy, bottom[0] - 2, bottom[1] + dy,
                           fill=col_l, width=1, tags="base")
            cv.create_line(bottom[0] + 2, bottom[1] + dy, right[0] - 2, right[1] + dy,
                           fill=col_r, width=1, tags="base")
        # 3) 菱形地格：只遍历缓存窗口（视口 + 缓存余量）内的已解锁地格，不再全图扫描
        vr0, vr1, vc0, vc1 = self._visible_rc_bounds(ISO_HW + 8, 40.0)
        rr0, rr1 = max(r0, vr0), min(r1, vr1)
        cc0, cc1 = max(c0, vc0), min(c1, vc1)
        if rr0 <= rr1 and cc0 <= cc1:
            for r in range(rr0, rr1 + 1):
                for c in range(cc0, cc1 + 1):
                    cx, cy = self._iso_center(r, c)
                    if not self._in_scene_window(cx, cy, ISO_HW + 8, 40.0):
                        continue
                    dist = max(abs(r - HOME_C), abs(c - HOME_C))
                    if dist <= 3:
                        fill = "#e3d0a9" if (r + c) % 2 == 0 else "#dcc8a0"
                    elif dist == 4:
                        fill = "#d2cf95" if (r + c) % 2 == 0 else "#cbca8d"
                    elif dist >= 9:
                        fill = "#c8d089" if (r + c) % 2 == 0 else "#c0c882"
                    else:
                        fill = "#d0d691" if (r + c) % 2 == 0 else "#c8ce87"
                    cv.create_polygon(self._iso_poly(self._iso_diamond(r, c)),
                                      fill=fill, outline="", tags="base")
                    if dist <= 3:
                        if (r * 7 + c * 11) % 13 == 0:
                            px = cx - 5 + ((r * 5 + c * 3) % 9)
                            py = cy - 1 + ((r * 3 + c * 7) % 4)
                            cv.create_oval(px - 1.8, py - 1.0, px + 1.8, py + 1.2,
                                           fill="#cdb88f", outline="", tags="base")
                    elif (r * 11 + c * 7) % 4 == 0:
                        gx = cx - 6 + ((r * 5 + c * 3) % 11)
                        gy = cy + 2 + ((r * 3 + c * 7) % 3)
                        for dx, dy, col in ((-2.4, 0.0, "#9ca968"), (0.2, -1.5, "#93a061"),
                                            (2.6, 0.4, "#9ca968")):
                            cv.create_line(gx + dx, gy, gx + dx + dx * 0.4, gy + dy - 3.0,
                                           fill=col, width=1, tags="base")
                    if dist > 4 and (r * 13 + c * 5 + 3) % 17 == 0:
                        fx = cx - 3 + ((r * 7 + c * 2) % 7)
                        fy = cy - 2 + ((r * 3 + c * 5) % 4)
                        for dx, dy, col in ((-2.5, 1.0, "#f5edd6"), (1.8, 0.6, "#f2d778"),
                                            (0.0, -2.0, "#e9b3aa")):
                            cv.create_oval(fx + dx - 1.3, fy + dy - 1.3, fx + dx + 1.3, fy + dy + 1.3,
                                           fill=col, outline="", tags="base")
        # 整块土地外沿描边（淡淡的浅色草沿）
        cv.create_polygon(self._iso_poly([top, right, bottom, left]),
                          fill="", outline="#897a59", width=1, tags="base")
        cv.tag_lower("bg")

    # ------------------------------ 鼠标命中（屏幕 → 2.5D 地格） ------------------------------
    def _cell_from_screen(self, x, y):
        a = (x + self.cam_x - VIEW_CX) / ISO_HW
        b = (y + self.cam_y - VIEW_CY + 2 * HOME_C * ISO_HH) / ISO_HH
        r = int(math.floor((b - a) / 2.0 + 0.5))
        c = int(math.floor((a + b) / 2.0 + 0.5))
        if not in_grid(r, c):
            return None
        cx, cy = self._iso_center(r, c)
        if abs(x - cx) / ISO_HW + abs(y - cy) / ISO_HH > 1.0 + 1e-6:
            return None
        return r, c

    def _building_hit(self, x, y, b):
        st = ISO_STYLE.get(b["kind"])
        if not st:
            return False
        cx, cy = self._iso_center(b["r"], b["c"])
        narrow = st["style"] == "tower"
        hw = ISO_HW * (0.62 if narrow else 0.86)
        top_h = st["h"] + (14 if narrow else 0) + st.get("roof_h", 0)
        top_y = cy - top_h - ISO_HH * 0.45
        # 竖直的棱柱投影（近似）：从屋顶到基座菱形下沿
        if abs(x - cx) > hw:
            return False
        if y < top_y or y > cy + ISO_HH * 0.62:
            return False
        # 底部菱形区域精确判断；上方屋顶区域按矩形判断
        if y > cy - ISO_HH * 0.4:
            return abs(x - cx) / hw + abs(y - cy) / (ISO_HH * 0.86) <= 1.0
        return True

    def _pick_cell(self, x, y):
        """先按从前往后的遮挡顺序点立体建筑，再退回它脚下的地格。"""
        s = self.sim
        for b in sorted(s.buildings.values(), key=lambda b: -(b["r"] + b["c"])):
            if self._building_hit(x, y, b):
                return b["r"], b["c"]
        return self._cell_from_screen(x, y)

    # ------------------------------ 侧栏：分类 / 建筑按钮 ------------------------------
    def _style_cat_tabs(self):
        P = PALETTE
        for cat, btn in self.cat_btns.items():
            if cat == self.category:
                btn.config(bg=P["ink"], fg=P["cream"], activebackground=P["ink"],
                           activeforeground=P["cream"])
            else:
                btn.config(bg=P["button"], fg=P["ink_soft"], activebackground=P["button_hover"],
                           activeforeground=P["ink"])

    def _rebuild_build_grid(self):
        for w in self.build_grid.winfo_children():
            w.destroy()
        self.build_btns = {}
        kinds = QUICK_KINDS[self.category]
        for idx, kind in enumerate(kinds):
            info = BUILDINGS[kind]
            text = f" {info['name']}\n{cost_text(info['cost'])}"
            btn = tk.Button(self.build_grid, text=text, command=lambda k=kind: self._select_build(k),
                            image=self._icon_photo(kind, 22), compound=tk.LEFT,
                            font=(UI_FONT, 9), justify=tk.LEFT, anchor="w",
                            relief=tk.FLAT, bd=0, highlightthickness=2,
                            highlightbackground=PALETTE["panel"], padx=5, pady=3,
                            cursor="hand2")
            rr, cc = divmod(idx, 2)
            btn.grid(row=rr, column=cc, sticky="nsew", padx=2, pady=2)
            self.build_btns[kind] = btn
        self.build_grid.grid_columnconfigure(0, weight=1, uniform="build")
        self.build_grid.grid_columnconfigure(1, weight=1, uniform="build")
        self._style_build_buttons()

    def _style_build_buttons(self):
        P = PALETTE
        for kind, btn in getattr(self, "build_btns", {}).items():
            info = BUILDINGS[kind]
            if self.build_mode == kind:
                btn.config(bg=P["accent"], fg=P["cream"], activebackground=P["accent_dark"],
                           activeforeground=P["cream"])
            elif self.sim.can_afford(info["cost"]):
                btn.config(bg=P["button"], fg=P["ink"], activebackground=P["button_hover"],
                           activeforeground=P["ink"])
            else:
                btn.config(bg=P["panel2"], fg=P["faint"], activebackground=P["panel2"],
                           activeforeground=P["faint"])

    def _set_category(self, cat):
        if cat not in QUICK_KINDS:
            return
        self.category = cat
        self.build_mode = None
        self._style_cat_tabs()
        self._rebuild_build_grid()
        self._update_hint()
        self._flash_msg = ""
        self._render_info_panel(force=True)

    def _select_build(self, kind):
        if self.build_mode == kind:
            self.build_mode = None
        else:
            self.build_mode = kind
            self.selected_key = None
        self._style_build_buttons()
        self._update_hint()
        self._render_info_panel(force=True)

    def _cancel_build_mode(self):
        self.build_mode = None
        self._dragging = False
        self._drag_last = None
        self._style_build_buttons()
        self._update_hint()
        self._render_info_panel(force=True)

    def _update_hint(self):
        now = time.perf_counter()
        if self._flash_msg and now < self._flash_until:
            self.hint_var.set(self._flash_msg)
            self.hint_lbl.config(fg=PALETTE["good"] if self._flash_ok else PALETTE["accent"])
            return
        self._flash_msg = ""
        self.hint_lbl.config(fg=PALETTE["dim"])
        if self.build_mode:
            info = BUILDINGS[self.build_mode]
            if info.get("wall"):
                self.hint_var.set(f"建造 {info['name']}：按住左键拖过空地，成线排队；右键/Esc 取消。")
            else:
                self.hint_var.set(f"建造 {info['name']}：左键点地图上的空格；右键/Esc 取消。")
        else:
            self.hint_var.set(CATEGORY_HINTS.get(self.category, ""))

    def _flash(self, msg, ok=True, seconds=2.8):
        self._flash_msg = msg
        self._flash_ok = ok
        self._flash_until = time.perf_counter() + seconds
        self._update_hint()

    # ------------------------------ 地图交互 ------------------------------
    def _event_cell(self, ev):
        return self._cell_from_screen(ev.x, ev.y)

    def _on_map_press(self, ev):
        if self._dialog_open or self.sim.game_over:
            return
        hud = self._hud_button_at(ev.x, ev.y)
        if hud:
            self._on_hud_button(hud)
            return
        self._pan_candidate = None
        self._panning = False
        if self.build_mode:
            cell = self._event_cell(ev)
            if cell is None:
                return
            r, c = cell
            self._mouse_cell = cell
            if BUILDINGS[self.build_mode].get("wall"):
                self._dragging = True
                self._drag_last = cell
                self._paint_wall_cell(r, c)
            else:
                ok, msg = self.sim.build_instant(r, c, self.build_mode)
                self._flash(msg, ok)
                if ok:
                    self._last_autosave = 0.0
                self._render_info_panel(force=True)
            return
        cell = self._pick_cell(ev.x, ev.y)
        self._mouse_cell = cell
        if cell is None:
            # 点在云海 / 空地外：先取消选中，按住拖动就能平移镜头
            if self.selected_key:
                self.selected_key = None
                self._render_info_panel(force=True)
            self._pan_candidate = (ev.x, ev.y, self.cam_x, self.cam_y)
            return
        r, c = cell
        key = cell_key(r, c)
        has_obj = self.sim.building_at(r, c) is not None or self.sim.queued_at(r, c) is not None
        if has_obj:
            self.selected_key = key
        else:
            self.selected_key = None
        self._render_info_panel(force=True)
        if not has_obj:
            # 点在空地：不拖动=取消选中；按住拖动=平移镜头
            self._pan_candidate = (ev.x, ev.y, self.cam_x, self.cam_y)

    def _paint_wall_cell(self, r, c):
        if not self.build_mode:
            return False
        ok, msg = self.sim.queue_wall(r, c, self.build_mode)
        if not ok:
            self._flash(msg, False, 2.2)
            return False
        return True

    def _on_map_drag(self, ev):
        if self._dialog_open:
            return
        if self._pan_candidate is not None and not self.build_mode:
            x0, y0, cx0, cy0 = self._pan_candidate
            dx, dy = ev.x - x0, ev.y - y0
            if not self._panning:
                if max(abs(dx), abs(dy)) < 6:
                    return
                self._panning = True
                self._mouse_cell = None
            self.cam_x = cx0 - dx
            self.cam_y = cy0 - dy
            self._clamp_camera()
            self._request_pan_render()
            return
        if not self._dragging or not self.build_mode:
            return
        cell = self._event_cell(ev)
        if cell is None or cell == self._drag_last:
            return
        last = self._drag_last
        cells = _bresenham(last[0], last[1], cell[0], cell[1])
        for pt in cells[1:]:
            if not self._paint_wall_cell(*pt):
                self._dragging = False
                self._drag_last = None
                self._render_info_panel(force=True)
                return
        self._drag_last = cell
        self._mouse_cell = cell
        self._render_info_panel(force=True)

    def _on_map_release(self, ev):
        self._dragging = False
        self._drag_last = None
        self._pan_candidate = None
        if self._panning:
            self._panning = False
            self._cancel_pan_render()
            self._render_map()

    def _on_map_right(self, ev):
        if self._dialog_open:
            return
        if self.build_mode:
            self._cancel_build_mode()
        elif self.selected_key:
            self.selected_key = None
            self._render_info_panel(force=True)

    def _on_map_motion(self, ev):
        if self._panning:
            self._mouse_cell = None
            return
        self._mouse_cell = self._event_cell(ev)

    def _on_map_leave(self, ev):
        if not self._panning:
            self._mouse_cell = None

    # ------------------------------ 侧栏：信息卡 ------------------------------
    def _render_info_panel(self, force=False):
        s = self.sim
        sel = self.selected_key
        queued = s.queued_at(*key_cell(sel)) if sel else None
        b = s.building_at(*key_cell(sel)) if sel else None
        queued_sig = "queued" if queued else ""
        b_sig = None
        if b:
            occ = sum(1 for p in s.population if p.get("home") == b["uid"])
            worker = next((p["name"] for p in s.population if p.get("job") == b["uid"]), "")
            b_sig = (b["kind"], int(round(b["hp"])), occ, worker)
        res_bucket = tuple(int(s.resources[k]) for k in RES_KEYS)
        sig = (self.build_mode, sel, queued_sig, b_sig, res_bucket,
               s.red_active, s.trade_rate(), s.mood_tier()[0], len(s.inside_set),
               s.has_standing_barrier(), s.next_raid_year if not s.raid else "raid",
               s.goal.get("type") if s.goal else None,
               len(s.population), s.housing_capacity(), len(s.buildings),
               s.count_kind("school_yard"), bool(s.raid),
               getattr(s, "start_mode", "scratch"))
        if not force and sig == self._info_sig:
            return
        self._info_sig = sig
        P = PALETTE
        panel = P["panel"]
        for w in self.info_inner.winfo_children():
            w.destroy()

        def title(icon, name, extra=""):
            row = tk.Frame(self.info_inner, bg=panel)
            row.pack(fill=tk.X, padx=10, pady=(8, 1))
            self._icon_label(row, icon, plain_text(name), font=(UI_FONT, 11, "bold"),
                             bg=panel, fg=P["ink"], size=20, gap=5).pack(side=tk.LEFT)
            if extra:
                tk.Label(row, text=extra, font=(UI_FONT, 8, "bold"),
                         bg=panel, fg=P["dim"]).pack(side=tk.RIGHT)

        def text(t, fg=None, font=None):
            tk.Label(self.info_inner, text=t, font=font or (UI_FONT, 8),
                     bg=panel, fg=fg or P["ink_soft"], justify=tk.LEFT, anchor="w",
                     wraplength=SIDE_W - 24).pack(fill=tk.X, padx=10, pady=1)

        def button_row(buttons):
            row = tk.Frame(self.info_inner, bg=panel)
            row.pack(fill=tk.X, padx=10, pady=(5, 0))
            for item in buttons:
                label, cmd, enabled, tip = item[:4]
                icon = item[4] if len(item) > 4 else None
                photo = self._icon_photo(icon, 15) if icon else None
                kw = {}
                if photo is not None:
                    kw["image"] = photo
                    kw["compound"] = tk.LEFT
                    label = " " + plain_text(label)
                btn = tk.Button(row, text=label, command=cmd, font=(UI_FONT, 8, "bold"),
                                bg=P["accent"] if enabled else P["panel2"],
                                fg=P["cream"] if enabled else P["faint"],
                                activebackground=P["accent_dark"], activeforeground=P["cream"],
                                relief=tk.FLAT, bd=0, padx=8, pady=3,
                                cursor="hand2" if enabled else "",
                                state=tk.NORMAL if enabled else tk.DISABLED,
                                highlightthickness=0, **kw)
                btn.pack(side=tk.LEFT, padx=(0, 5))
                if not enabled:
                    tip_lbl = tk.Label(row, text=tip, font=(UI_FONT, 7), bg=panel, fg=P["faint"])
                    tip_lbl.pack(side=tk.LEFT)
            return row

        def demolish_button(b, r, c):
            pv = s.demolish_preview(r, c)
            if pv.get("from_ruin"):
                refund_txt = "旧村残骸：拆掉不返还材料。"
            elif pv["refund"]:
                refund_txt = f"拆除可回收：{cost_text(pv['refund'])}（仓满时多出的会浪费）。"
            else:
                refund_txt = "拆除没有材料返还。"
            tk.Frame(self.info_inner, bg=P["line_soft"], height=1).pack(fill=tk.X, padx=10, pady=(7, 3))
            text(refund_txt, fg=P["dim"], font=(UI_FONT, 7))
            row = tk.Frame(self.info_inner, bg=panel)
            row.pack(fill=tk.X, padx=10, pady=(3, 2))
            ok = bool(pv["ok"])
            photo = self._icon_photo("demolish", 16)
            btn = tk.Button(row, text=" 拆除这座建筑", image=photo, compound=tk.LEFT,
                            command=self._ask_demolish_selected,
                            font=(UI_FONT, 8, "bold"),
                            bg=P["accent"] if ok else P["panel2"],
                            fg=P["cream"] if ok else P["faint"],
                            activebackground=P["accent_dark"], activeforeground=P["cream"],
                            relief=tk.FLAT, bd=0, padx=8, pady=3,
                            cursor="hand2" if ok else "",
                            state=tk.NORMAL if ok else tk.DISABLED,
                            highlightthickness=0)
            btn.pack(side=tk.LEFT)
            if not ok:
                tk.Label(row, text=pv["reason"], font=(UI_FONT, 7), bg=panel, fg=P["faint"],
                         wraplength=SIDE_W - 160, justify=tk.LEFT, anchor="w").pack(side=tk.LEFT, padx=(6, 0))

        def fit_info_height():
            """信息面板按内容自适应高度：保证受损城墙等较多内容时拆除按钮不被裁掉。"""
            try:
                self.info_inner.update_idletasks()
                need = int(self.info_inner.winfo_reqheight()) + 2
            except Exception:
                need = INFO_H
            h = max(INFO_H, min(INFO_MAX_H, need))
            try:
                cur = int(float(self.info_outer.cget("height")))
            except Exception:
                cur = -1
            if cur != h:
                self.info_outer.configure(height=h)

        if self.build_mode:
            info = BUILDINGS[self.build_mode]
            afford = s.can_afford(info["cost"])
            title(info["icon"], info["name"], info["category"])
            text(cost_text(info["cost"]) + ("　资源足够" if afford else "　资源不足"),
                 fg=P["good"] if afford else P["accent"], font=(UI_FONT, 9, "bold"))
            text(info["desc"])
            text(info["tip"], fg=P["dim"])
            if info.get("wall"):
                text("按住左键拖成线排队；松手结束。右键/Esc 取消。", fg=P["blue"])
            else:
                text("左键点地图空格即建；右键/Esc 取消。", fg=P["blue"])
            fit_info_height()
            return

        if sel and queued is not None:
            info = BUILDINGS[queued["kind"]]
            title(info["icon"], info["name"], "排队建造中")
            text(f"位置：{s.cell_name(queued['r'], queued['c'])}")
            text(f"工期：每格 {queued['hours_total']:g} 游戏小时，按排队顺序施工。进度见地图上的小工。")
            button_row([("取消排队并退全款", self._cancel_selected_queue, True, "")])
            fit_info_height()
            return

        if sel and b is not None:
            info = BUILDINGS[b["kind"]]
            kind = b["kind"]
            rr, cc = key_cell(sel)
            extra = ""
            if kind in WALL_KINDS:
                extra = f"耐久 {int(math.ceil(b['hp']))}/{int(b['max_hp'])}"
            elif info.get("cap"):
                occ = sum(1 for p in s.population if p.get("home") == b["uid"])
                extra = f"{occ}/{info['cap']} 人"
            elif info.get("jobs"):
                worker = next((p["name"] for p in s.population if p.get("job") == b["uid"]), "")
                extra = f"工人 {worker}" if worker else "缺工人"
            title(info["icon"], info["name"], extra)
            text(info["desc"])
            if kind in WALL_KINDS and b["hp"] < b["max_hp"] - 1e-6:
                cost = s.repair_cost_for(b)
                afford = s.can_afford(cost)
                text(f"修好需：{cost_text(cost)}" + ("" if afford else "（资源不足）"),
                     fg=P["good"] if afford else P["bad"], font=(UI_FONT, 8, "bold"))
                button_row([("修好这面墙", self._repair_selected, afford,
                             f"还差一点：{cost_text(cost)}", "repair")])
            elif kind in WALL_KINDS:
                text("完好无损。" if b["hp"] >= b["max_hp"] - 1e-6 else "已经拆毁，需要修补。",
                     fg=P["good"] if b["hp"] >= b["max_hp"] - 1e-6 else P["bad"])
                if b["hp"] <= 1e-6:
                    cost = s.repair_cost_for(b)
                    afford = s.can_afford(cost)
                    button_row([("重砌这面墙", self._repair_selected, afford, cost_text(cost), "repair")])
            elif kind == "market":
                rate = s.trade_rate()
                text(f"今日牌价：1 铜钱 = {rate} 粮" + ("（红纸年 1.5 倍）" if s.red_active else ""),
                     fg=P["blue"], font=(UI_FONT, 8, "bold"))
                can_buy = s.resources.get("coin", 0.0) >= 10 and s.resources.get("grain", 0.0) < s.storage_cap() - 1e-6
                can_sell = s.resources.get("grain", 0.0) >= 40
                button_row([
                    ("花 10 钱买粮", lambda: self._do_trade("buy", 10), can_buy, "缺钱或粮仓已满", "coin"),
                    ("卖 40 石粮", lambda: self._do_trade("sell", 40), can_sell, "粮不够 40 石", "grain"),
                ])
            elif info.get("jobs"):
                worker = next((p["name"] for p in s.population if p.get("job") == b["uid"]), "")
                if not worker:
                    idle = sum(1 for p in s.population if not p.get("job"))
                    text(f"还没有工人。建成新生产建筑时会自动派闲置村民；现有闲置 {idle} 人。",
                         fg=P["bad"])
                else:
                    text(f"{worker}在这里上工。", fg=P["dim"])
                text(info["tip"], fg=P["dim"])
            else:
                text(info["tip"], fg=P["dim"])
            demolish_button(b, rr, cc)
            fit_info_height()
            return

        # 默认：村子概况
        tier_key, tier_icon, tier_name = s.mood_tier()
        mode_short = GAME_MODES.get(getattr(s, "start_mode", "scratch"),
                                    GAME_MODES["scratch"])["short"]
        title("village", s.era_str, mode_short)
        pop = len(s.population)
        text(f"国中 {pop} 口 · 床位 {s.housing_capacity()} 张 · 民心{tier_name}（{int(s.satisfaction_score())}/100）。",
             fg=P["ink"], font=(UI_FONT, 9, "bold"))
        inside_n = len(s.inside_set)
        if inside_n:
            wall_txt = f"城墙已合围，城内 {inside_n} 格受保护。"
        elif s.has_standing_barrier():
            wall_txt = "有城墙但还没合围（城墙要首尾连成一圈）。"
        else:
            wall_txt = "尚未建墙：无墙进村只抢 40% 存粮、15% 铜钱，至少留 10 粮。"
        text(wall_txt, fg=P["ink_soft"])
        if s.raid:
            text(f"山匪来袭：{s.raid['count']} 人，{('正在拆墙' if s.raid['phase'] == 'siege' else '正在逼近')}。",
                 fg=P["accent"], font=(UI_FONT, 8, "bold"))
        elif s.next_raid_year is not None:
            text(f"下次山匪：预计{s.nation}{cn_year(s.next_raid_year)}年秋。", fg=P["dim"])
        if s.red_active:
            names = "、".join({"grain": "粮尽", "people": "人散", "walls": "城破"}[p] for p in s.red_paths)
            text(f"红纸年（{names}）：紧急优惠生效中。", fg=P["accent"], font=(UI_FONT, 8, "bold"))
        elif s.goal:
            text(f"五年目标：{s.goal['type']}（{s.goal['deadline']}年结算）。", fg=P["ink_soft"])
        text("点地图上的建筑看详情；下方选建筑后点空地建造。", fg=P["dim"], font=(UI_FONT, 7))
        fit_info_height()

    # ------------------------------ 侧栏：操作按钮 ------------------------------
    def _cancel_selected_queue(self):
        if not self.selected_key:
            return
        r, c = key_cell(self.selected_key)
        ok, msg = self.sim.cancel_queued_wall(r, c)
        self._flash(msg, ok)
        self._render_info_panel(force=True)
        self._style_build_buttons()

    def _repair_selected(self):
        if not self.selected_key:
            return
        r, c = key_cell(self.selected_key)
        ok, msg = self.sim.repair_building(r, c)
        self._flash(msg, ok)
        self._render_info_panel(force=True)

    def _ask_demolish_selected(self):
        if not self.selected_key:
            return
        r, c = key_cell(self.selected_key)
        ok, msg = self.sim.ask_demolish(r, c)
        if not ok:
            self._flash(msg, False)
            self._render_info_panel(force=True)
            return
        if self.sim.pending_dialogs and not self._dialog_open:
            self._open_dialog(self.sim.pending_dialogs[0])

    def _do_trade(self, mode, amount):
        if mode == "buy":
            ok, msg = self.sim.trade_grain(amount)
        else:
            ok, msg = self.sim.trade_coin(amount)
        self._flash(msg, ok)
        self._render_info_panel(force=True)

    # ------------------------------ 地图动态渲染（2.5D） ------------------------------
    def _cell_visible(self, r, c, margin=70):
        cx, cy = self._iso_center(r, c)
        return self._in_scene_window(cx, cy, margin, margin)

    def _redraw_decor_layer(self, decor_sig, inside, queued_keys):
        cv = self.cv
        s = self.sim
        self._layer_tag = "decor"
        cv.delete("decor")
        if not s.game_over:
            r0, r1, c0, c1 = s.unlocked_rect
            vr0, vr1, vc0, vc1 = self._visible_rc_bounds(80, 80)
            rr0, rr1 = max(r0, vr0), min(r1, vr1)
            cc0, cc1 = max(c0, vc0), min(c1, vc1)
            if rr0 <= rr1 and cc0 <= cc1:
                for r in range(rr0, rr1 + 1):
                    for c in range(cc0, cc1 + 1):
                        if not self._cell_visible(r, c, 80):
                            continue
                        k = cell_key(r, c)
                        if k in s.buildings or k in queued_keys:
                            continue
                        decor = self._decor_kind(r, c, inside)
                        if decor:
                            self._draw_decor(cv, r, c, decor)
        self._drawn_decor_sig = decor_sig

    def _redraw_struct_layer(self, inside, struct_sig):
        cv = self.cv
        s = self.sim
        self._layer_tag = "struct"
        cv.delete("struct")
        # 城内格子铺一层淡淡的暖金色，像被城墙罩住一样（只扫描缓存窗口内的地格）
        if inside:
            vr0, vr1, vc0, vc1 = self._visible_rc_bounds(60, 60)
            for r in range(vr0, vr1 + 1):
                for c in range(vc0, vc1 + 1):
                    if cell_key(r, c) not in inside:
                        continue
                    if not self._cell_visible(r, c, 60):
                        continue
                    pts = self._iso_diamond(r, c, scale=0.95)
                    cv.create_polygon(self._iso_poly(pts), fill="#eedc9f",
                                      outline="", tags="struct")
        items = [(it["r"] + it["c"], 1, "queued", it) for it in s.wall_queue
                 if self._cell_visible(it["r"], it["c"], 130)]
        for key, b in s.buildings.items():
            if self._cell_visible(b["r"], b["c"], 130):
                items.append((b["r"] + b["c"], 0, "building", b))
        # 画家算法：r+c 越大越靠前，后画的盖住先画的
        items.sort(key=lambda it: (it[0], it[1]))
        for depth, order, typ, payload in items:
            if typ == "queued":
                self._draw_queued_wall(cv, payload)
            else:
                self._draw_building(cv, payload)
        self._drawn_struct_sig = struct_sig

    def _draw_hud(self, cv):
        P = PALETTE
        s = self.sim
        self._hud_rects = {}
        for key, x0, x1, label, icon in (
            ("home", 10, 68, "回村", "village"),
            ("new", 73, 131, "新地", "sprout"),
        ):
            draw_round_rect(cv, x0, 10, x1, 35, r=10, fill="#3d2e20",
                            outline="#e7d5ae", width=1, tags="hud")
            photo = self._icon_photo(icon, 14)
            tx = x0 + 8
            if photo is not None:
                cv.create_image(tx + 7, 22, image=photo, tags="hud")
                tx += 17
            cv.create_text((tx + x1) / 2.0, 22, text=label, fill=P["cream"],
                           font=(UI_FONT, 8, "bold"), tags="hud")
            self._hud_rects[key] = (x0, 10, x1, 35)
        r0, r1, c0, c1 = s.unlocked_rect
        w, h = r1 - r0 + 1, c1 - c0 + 1
        info = s.next_expansion_info()
        if info:
            txt = f"已探明 {w}×{h} · 下一块 {info['threshold']} 口"
        else:
            txt = f"已探明 {w}×{h} · 全境已开"
        bw = max(132, 20 + len(txt) * 10)
        x1 = MAP_W - 8
        x0 = x1 - bw
        draw_round_rect(cv, x0, 10, x1, 31, r=9, fill="#f3ead4",
                        outline="#bfae8c", width=1, tags="hud")
        cv.create_text((x0 + x1) / 2.0, 20.5, text=txt, fill=P["ink_soft"],
                       font=(UI_FONT, 8, "bold"), tags="hud")

    def _hud_button_at(self, x, y):
        for key, (x0, y0, x1, y1) in getattr(self, "_hud_rects", {}).items():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key
        return None

    def _on_hud_button(self, key):
        if key == "home":
            self._center_camera_home()
        elif key == "new":
            self._focus_new_land()
        self._render_map()

    def _order_canvas_layers(self):
        """图层顺序：bg < base < decor < struct < fog < dyn。只在静态层重建/局部刷新时调用。"""
        cv = self.cv
        cv.tag_lower("bg")
        cv.tag_raise("decor")
        cv.tag_raise("struct")
        cv.tag_raise("fog")
        cv.tag_raise("dyn")
        cv.tag_raise("hud")

    def _rebuild_static_scene(self, rect_now, inside, queued_keys, decor_sig, struct_sig, fog_sig):
        """围绕当前镜头一次性重建缓存窗口内的全部静态图层，并建立新的锚点。"""
        cv = self.cv
        self._drawn_decor_sig = None
        self._drawn_struct_sig = None
        self._drawn_fog_sig = None
        self._draw_map_base()
        self._redraw_decor_layer(decor_sig, inside, queued_keys)
        self._redraw_struct_layer(inside, struct_sig)
        self._draw_fog_layer(fog_sig)
        for tag in ("base", "decor", "struct", "fog"):
            cv.addtag_withtag("scene", tag)
        self._scene_anchor_cam = (self.cam_x, self.cam_y)
        self._scene_applied_cam = (self.cam_x, self.cam_y)
        self._scene_rect = rect_now
        self._drawn_view_sig = (round(self.cam_x, 1), round(self.cam_y, 1), rect_now)
        self._order_canvas_layers()

    def _refresh_static_layer(self, tag, redraw):
        """内容变化时只重画受影响的静态层：在锚点镜头坐标下绘制，再平移到当前镜头，不重建其余层。"""
        ax, ay = self._scene_anchor_cam
        px, py = self._scene_applied_cam
        cur = (self.cam_x, self.cam_y)
        self.cam_x, self.cam_y = ax, ay
        try:
            redraw()
        finally:
            self.cam_x, self.cam_y = cur
        self.cv.move(tag, ax - px, ay - py)
        self.cv.addtag_withtag("scene", tag)
        self._order_canvas_layers()

    def _render_map(self):
        cv = self.cv
        s = self.sim
        P = PALETTE
        if self._dialog_open:
            self._layer_tag = "dyn"
            return
        # 云海解锁了：镜头自动飞向新土地，并提示玩家
        rect_now = tuple(s.unlocked_rect)
        if rect_now != self._shown_unlocked_rect:
            old_rect = self._shown_unlocked_rect
            self._shown_unlocked_rect = rect_now
            lu = getattr(s, "last_unlock", None)
            old_area = ((old_rect[1] - old_rect[0] + 1) * (old_rect[3] - old_rect[2] + 1)) if old_rect else 0
            new_area = (rect_now[1] - rect_now[0] + 1) * (rect_now[3] - rect_now[2] + 1)
            # 只有土地变大才算「云开雾散」；整局被替换成较小开局时不弹解锁提示
            if lu and new_area > old_area:
                self._focus_cell(lu["focus"][0], lu["focus"][1])
                r0, r1, c0, c1 = rect_now
                self._flash(f"云开雾散：{lu['dir']}边解锁了一块新土地（已探明 {r1 - r0 + 1}×{c1 - c0 + 1}），可以继续建造了。",
                            True, 4.5)
        inside = s.inside_set
        queued_keys = {cell_key(it["r"], it["c"]) for it in s.wall_queue}
        inside_sig = tuple(sorted(inside))
        decor_sig = (rect_now, tuple(sorted(s.buildings.keys())), tuple(sorted(queued_keys)), inside_sig)
        worker_flags = tuple(sorted(
            b["uid"] for b in s.buildings.values()
            if BUILDINGS[b["kind"]].get("jobs")
            and any(p.get("job") == b["uid"] for p in s.population)))
        struct_sig = (
            rect_now,
            tuple(sorted((k, b["kind"], int(round(b["hp"] * 2.0)), b["uid"]) for k, b in s.buildings.items())),
            tuple(sorted(cell_key(it["r"], it["c"]) + ":" + it["kind"] for it in s.wall_queue)),
            inside_sig, worker_flags,
        )
        fog_sig = rect_now
        # 1) 静态图层缓存：
        #    - 镜头在锚点 ±PAN_CACHE 内：只 cv.move 平移整组 scene items，一次重建后可连续平移数十帧；
        #    - 超出余量 / 解锁区域变化 / 首次绘制：在缓存窗口（视口+余量）内重建；
        #    - 建造、拆墙、耐久等局部变化：只重画对应图层，其余层保持缓存。
        need_rebuild = (self._scene_anchor_cam is None or self._scene_applied_cam is None
                        or self._scene_rect != rect_now)
        if not need_rebuild:
            ax, ay = self._scene_anchor_cam
            if abs(self.cam_x - ax) > PAN_CACHE_X + 1e-6 or abs(self.cam_y - ay) > PAN_CACHE_Y + 1e-6:
                need_rebuild = True
        if need_rebuild:
            self._rebuild_static_scene(rect_now, inside, queued_keys, decor_sig, struct_sig, fog_sig)
        else:
            px, py = self._scene_applied_cam
            dx = px - self.cam_x
            dy = py - self.cam_y
            if abs(dx) > 1e-6 or abs(dy) > 1e-6:
                cv.move("scene", dx, dy)
                self._scene_applied_cam = (self.cam_x, self.cam_y)
                self._drawn_view_sig = (round(self.cam_x, 1), round(self.cam_y, 1), rect_now)
            if decor_sig != self._drawn_decor_sig:
                self._refresh_static_layer("decor", lambda: self._redraw_decor_layer(decor_sig, inside, queued_keys))
            if struct_sig != self._drawn_struct_sig:
                self._refresh_static_layer("struct", lambda: self._redraw_struct_layer(inside, struct_sig))
            if fog_sig != self._drawn_fog_sig:
                self._refresh_static_layer("fog", lambda: self._draw_fog_layer(fog_sig))
        # 2) 每帧重绘的动态层：排队进度、施工小人、山匪、拆墙条、建造预览、选中框、按钮角标
        cv.delete("dyn")
        self._layer_tag = "dyn"
        for item in s.wall_queue:
            if item.get("hours_total", 0) > 0:
                cx, cy = self._iso_center(item["r"], item["c"])
                tt_y = cy - ISO_HH * 0.68 - 20.0
                prog = max(0.0, min(1.0, 1.0 - item["hours_left"] / item["hours_total"]))
                self._draw_bar(cv, cx - 12, tt_y - 15, 24, 3.4, prog, P["accent"], tags="dyn")
        if s.wall_queue:
            item = s.wall_queue[0]
            frac = max(0.0, min(1.0, 1.0 - item["hours_left"] / max(0.01, item["hours_total"])))
            x0, y0 = self._iso_center(HOME_C, HOME_C)
            x1, y1 = self._iso_center(item["r"], item["c"])
            f = min(1.0, frac * 1.35)
            px = x0 + (x1 - x0) * f
            py = y0 + (y1 - y0) * f - 1
            self._draw_worker(cv, px, py)
        bandits, siege_info = self._raid_visuals()
        for depth, px, py, tool in sorted(bandits, key=lambda t: t[0]):
            self._draw_bandit(cv, px, py, tool)
        if siege_info:
            self._draw_siege_overlay(cv, siege_info)
        if self.build_mode and self._mouse_cell and not s.game_over:
            self._draw_build_preview(cv)
        if self.selected_key and not self.build_mode:
            r, c = key_cell(self.selected_key)
            if s.building_at(r, c) is not None or s.queued_at(r, c) is not None:
                pts = self._iso_diamond(r, c, scale=0.97, lift=1.0)
                cv.create_polygon(self._iso_poly(pts), fill="", outline=P["gold"],
                                  width=2, tags="dyn")
        # 3) HUD + 底部状态胶囊：屏幕固定元素走独立 hud 标签，按内容签名缓存，不随动态层每帧重建
        self._render_hud_layers(cv, inside)

    def _hud_layer_sig_value(self):
        s = self.sim
        r0, r1, c0, c1 = s.unlocked_rect
        info = s.next_expansion_info()
        return (r1 - r0 + 1, c1 - c0 + 1, info["threshold"] if info else None)

    def _render_hud_layers(self, cv, inside):
        s = self.sim
        P = PALETTE
        status = self._status_pill()
        sig = (self._hud_layer_sig_value(), len(inside) if inside else 0, status)
        if sig != self._hud_layer_sig or not cv.find_withtag("hud"):
            cv.delete("hud")
            if inside:
                txt = f"城墙内 {len(inside)} 格 · 受保护"
                self._draw_pill(cv, 8, MAP_H - 27, txt, bg="#3d5a3a", fg=P["cream"])
            if status:
                txt, bg = status
                w = max(120, 14 + len(txt) * 11)
                self._draw_pill(cv, MAP_W - 8 - w, MAP_H - 27, txt, bg=bg, fg=P["cream"], fixed_w=w)
            self._draw_hud(cv)
            self._hud_layer_sig = sig
        # dyn 每帧新建会在最上层；只有确实存在 dyn items 时才把 hud 提到最上面
        if cv.find_withtag("dyn"):
            cv.tag_raise("hud")

    def _decor_kind(self, r, c, inside):
        if getattr(self.sim, "start_mode", "scratch") == "ruins":
            off = HOME_C - 10
            rk = (r - off, c - off)
            if rk in RUIN_DECOR:
                return RUIN_DECOR[rk]
        dist = max(abs(r - HOME_C), abs(c - HOME_C))
        if dist <= 3 or cell_key(r, c) in inside:
            return None
        h = (r * 37 + c * 19 + 11) % 34
        if h in (0, 1):
            return "pine"
        if h in (2, 3):
            return "tree"
        if h in (4, 5, 6):
            return "bush"
        if h in (7, 8):
            return "rock"
        if h in (9, 10, 11):
            return "flowers"
        return None

    def _draw_decor(self, cv, r, c, kind):
        cx, cy = self._iso_center(r, c)
        tag = self._layer_tag
        ground_shadow = "#c7b58f" if max(abs(r - HOME_C), abs(c - HOME_C)) <= 3 else "#b4b685"
        if kind == "ruin_floor":
            # 旧屋基：碎成几块的青石地基
            for dx, dy, pts, col in (
                (0, 0, [(-9, 0), (0, -5.2), (9, 0), (0, 5.2)], "#c5baa3"),
                (-6, 6, [(-5, 0), (0, -2.6), (6, 1.0), (0, 4.6)], "#b8ad96"),
                (8, -3, [(-4.5, 0.8), (0.4, -2.2), (5, 0.4), (0.2, 3.4)], "#cfc4ac"),
            ):
                cv.create_polygon(self._iso_poly([(cx + dx + x, cy + dy + y) for x, y in pts]),
                                  fill=col, outline="#8f8471", width=1, tags=tag)
            cv.create_line(cx - 5, cy - 0.5, cx - 1, cy + 0.6, cx + 3, cy - 1.4,
                           fill="#8f8471", width=1, tags=tag)
            for gx, gy in ((cx - 6, cy - 3), (cx + 5, cy + 3)):
                cv.create_line(gx, gy, gx - 1.6, gy - 4, fill="#849358", width=1, tags=tag)
                cv.create_line(gx + 1, gy, gx + 2.4, gy - 3.4, fill="#96a566", width=1, tags=tag)
            return
        if kind == "ruin_pillar":
            # 半截断柱 + 柱础
            cv.create_polygon(self._iso_poly(self._iso_diamond(r, c, scale=0.5)),
                              fill="#cfc4ab", outline="#9a8f7a", width=1, tags=tag)
            hw, hh = ISO_HW * 0.28, ISO_HH * 0.28
            T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy - 1, hw, hh, 11.0)
            cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#bdb29c",
                              outline="#817765", width=1, tags=tag)
            cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#a59881",
                              outline="#817765", width=1, tags=tag)
            # 断裂的柱顶（锯齿）
            cv.create_polygon(self._iso_poly([Lt, Tt, (Tt[0] + 1.5, Tt[1] - 2.2),
                                              (cx, Bt[1] - 1.0), (Lt[0] + 2.0, Lt[1] - 1.6)]),
                              fill="#d3c8b2", outline="#817765", width=1, tags=tag)
            cv.create_line(L[0] + 1, L[1] - 6, L[0] + 4, L[1] - 5, fill="#8f8471", tags=tag)
            return
        if kind == "flowers":
            cv.create_oval(cx - 8, cy - 1.5, cx + 8, cy + 3.8, fill=ground_shadow, outline="", tags=tag)
            colors = ("#f7f0dd", "#f1d06c", "#e7aaa2", "#f7f0dd")
            for i, (dx, dy) in enumerate(((-5, 1), (0, -2), (5, 1), (2.5, 3))):
                bx, by = cx + dx, cy + dy
                cv.create_line(bx, by, bx - 0.8, by - 6.0, fill="#7c9951", width=1, tags=tag)
                cv.create_oval(bx - 3.4, by - 9.2, bx + 1.8, by - 4.6,
                               fill=colors[i % len(colors)], outline="#9a8560", tags=tag)
                cv.create_oval(bx - 1.6, by - 7.6, bx - 0.2, by - 6.2, fill="#d9a13d",
                               outline="", tags=tag)
            return
        if kind == "rock":
            cv.create_oval(cx - 8, cy - 1.5, cx + 9, cy + 4, fill=ground_shadow, outline="", tags=tag)
            cv.create_polygon(self._iso_poly([
                (cx - 8, cy + 2), (cx - 6, cy - 5), (cx - 1, cy - 8.5),
                (cx + 5, cy - 6), (cx + 8.5, cy), (cx + 4, cy + 4), (cx - 3.5, cy + 4.2)]),
                fill="#a8a39a", outline="#777168", width=1, tags=tag)
            cv.create_polygon(self._iso_poly([
                (cx - 6, cy - 5), (cx - 1, cy - 8.5), (cx + 5, cy - 6), (cx + 1, cy - 3)]),
                fill="#c6c0b5", outline="", tags=tag)
            cv.create_line(cx + 1, cy - 3, cx + 3, cy + 2.5, fill="#7c766d", tags=tag)
            cv.create_oval(cx + 10, cy + 1.5, cx + 14, cy + 4, fill="#b9b3a8", outline="#7c766d", tags=tag)
            return
        if kind == "bush":
            cv.create_oval(cx - 9, cy - 1.5, cx + 9, cy + 4.2, fill=ground_shadow, outline="", tags=tag)
            for dx, dy, rr, col in ((-3.5, 0, 5.4, "#7b9858"), (3.5, 0.6, 5.0, "#718f50"),
                                    (0, -3.4, 6.2, "#88a664")):
                cv.create_oval(cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr * 0.78,
                               fill=col, outline="#557039", tags=tag)
            cv.create_oval(cx - 4.5, cy - 8.4, cx - 0.5, cy - 4.6, fill="#a5c181",
                           outline="", tags=tag)
            return
        if kind == "tree":
            cv.create_oval(cx - 11, cy - 2.5, cx + 11, cy + 5.0, fill=ground_shadow, outline="", tags=tag)
            cv.create_polygon(self._iso_poly([(cx - 2.4, cy + 2.5), (cx - 1.4, cy - 8),
                                              (cx + 1.6, cy - 8), (cx + 2.6, cy + 2.5)]),
                              fill="#7c5838", outline="#573c24", width=1, tags=tag)
            cv.create_oval(cx - 12, cy - 22, cx + 12, cy - 2, fill="#6d8a4e",
                           outline="#4c6737", tags=tag)
            cv.create_oval(cx - 8, cy - 26.5, cx + 8.5, cy - 8, fill="#7f9d5c",
                           outline="#55723e", tags=tag)
            cv.create_oval(cx - 7.5, cy - 25.5, cx - 0.5, cy - 16.5, fill="#98b574",
                           outline="", tags=tag)
            if (r * 3 + c * 5) % 3 == 0:
                for fx, fy in ((cx + 4.5, cy - 13), (cx - 3.5, cy - 8.5), (cx + 1.5, cy - 19)):
                    cv.create_oval(fx - 1.6, fy - 1.6, fx + 1.6, fy + 1.6, fill="#d98b3d",
                                   outline="#955a24", tags=tag)
            return
        # pine
        cv.create_oval(cx - 10, cy - 2.5, cx + 10, cy + 4.8, fill=ground_shadow, outline="", tags=tag)
        cv.create_polygon(self._iso_poly([(cx - 2.0, cy + 3), (cx - 1.2, cy - 7),
                                          (cx + 1.4, cy - 7), (cx + 2.2, cy + 3)]),
                          fill="#765334", outline="#513a23", width=1, tags=tag)
        for half, tip, base, col_l, col_r in ((1, -17, 1, "#789658", "#5f7d45"),
                                              (2, -23, -7, "#85a462", "#6a8a4f"),
                                              (3, -29, -13, "#97b572", "#7a9a5a")):
            cv.create_polygon(self._iso_poly([(cx - 10.5, cy + base), (cx, cy + tip), (cx, cy + base)]),
                              fill=col_l, outline="#4b6636", width=1, tags=tag)
            cv.create_polygon(self._iso_poly([(cx, cy + base), (cx, cy + tip), (cx + 10.5, cy + base)]),
                              fill=col_r, outline="#4b6636", width=1, tags=tag)

    def _draw_queued_wall(self, cv, item):
        cx, cy = self._iso_center(item["r"], item["c"])
        P = PALETTE
        pts = self._iso_diamond(item["r"], item["c"], scale=0.92)
        cv.create_polygon(self._iso_poly(pts), fill="#f3e7cc",
                          outline=P["accent"], dash=(3, 2), width=1, tags=self._layer_tag)
        hw, hh = ISO_HW * 0.66, ISO_HH * 0.66
        h = 16.0
        T = (cx, cy - hh); R = (cx + hw, cy); B = (cx, cy + hh); L = (cx - hw, cy)
        Lt = (L[0], L[1] - h); Bt = (B[0], B[1] - h); Rt = (R[0], R[1] - h); Tt = (T[0], T[1] - h)
        cv.create_polygon(self._iso_poly([Lt, Bt, Rt, Tt]), fill="#eadcbd",
                          outline="#b49a72", width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#ddcdab",
                          outline=P["accent"], dash=(2, 2), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#c7b28c",
                          outline=P["accent"], dash=(2, 2), width=1, tags=self._layer_tag)
        photo = self._icon_photo(item["kind"], 18)
        if photo is not None:
            cv.create_image(cx, Tt[1] - 10, image=photo, tags=self._layer_tag)

    def _draw_build_preview(self, cv):
        s = self.sim
        r, c = self._mouse_cell
        info = BUILDINGS[self.build_mode]
        P = PALETTE
        pts = self._iso_diamond(r, c, scale=0.97)
        valid = (in_grid(r, c) and s.is_unlocked(r, c) and s.building_at(r, c) is None
                 and s.queued_at(r, c) is None and s.can_afford(info["cost"]))
        if not valid:
            cv.create_polygon(self._iso_poly(pts), fill="#e7c3b8",
                              outline=P["accent"], width=2, dash=(4, 2), tags=self._layer_tag)
            cv.create_line(pts[0][0], pts[0][1], pts[2][0], pts[2][1],
                           fill=P["accent"], width=2, tags=self._layer_tag)
            cv.create_line(pts[3][0], pts[3][1], pts[1][0], pts[1][1],
                           fill=P["accent"], width=2, tags=self._layer_tag)
            return
        cv.create_polygon(self._iso_poly(pts), fill="#fbf2dc", outline="#3d7a3d",
                          width=2, tags=self._layer_tag)
        st = ISO_STYLE[self.build_mode]
        cx, cy = self._iso_center(r, c)
        hw, hh = ISO_HW * 0.68, ISO_HH * 0.68
        h = max(8.0, float(st["h"]))
        T = (cx, cy - hh); R = (cx + hw, cy); B = (cx, cy + hh); L = (cx - hw, cy)
        Lt = (L[0], L[1] - h); Bt = (B[0], B[1] - h); Rt = (R[0], R[1] - h); Tt = (T[0], T[1] - h)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#f2e6c8",
                          outline="#3d7a3d", dash=(3, 2), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#dfd0ae",
                          outline="#3d7a3d", dash=(3, 2), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill="#f7eed7",
                          outline="#3d7a3d", dash=(3, 2), width=1, tags=self._layer_tag)
        top_y = Tt[1] - st.get("roof_h", 0) - 9
        photo = self._icon_photo(self.build_mode, 20)
        if photo is not None:
            cv.create_image(cx, max(14.0, top_y), image=photo, tags=self._layer_tag)

    def _raid_visuals(self):
        """返回 (山匪屏幕位置列表, 拆墙进度覆盖层信息)；供画家算法与覆盖层使用。"""
        s = self.sim
        r = s.raid
        if not r:
            return [], None
        path = r.get("path") or [[r["spawn"][0], r["spawn"][1]]]
        L = len(path)

        def pos_at(prog):
            if L <= 1:
                rr, cc = path[0]
                return float(rr), float(cc)
            f = max(0.0, min(float(L - 1), float(prog)))
            i = int(math.floor(f))
            if i >= L - 1:
                rr, cc = path[-1]
                return float(rr), float(cc)
            frac = f - i
            r0, c0 = path[i]
            r1, c1 = path[i + 1]
            return r0 + (r1 - r0) * frac, c0 + (c1 - c0) * frac

        tool_txt = "+".join(ADAPT_ICONS.get(a, a) for a in s.adaptations
                            if (a == "detour") or (a == "fire" and r.get("target_kind") == "wood_wall")
                            or (a == "ram" and r.get("target_kind") in ("stone_wall", "gate")))
        out = []
        if r["phase"] in ("walking", "arrived", "deciding"):
            for idx, bd in enumerate(r["bandits"]):
                rr, cc = pos_at(bd.get("prog", 0.0))
                bx, by = self._iso_center(rr, cc)
                px = bx + ((idx % 2) * 7.0) - 3.5
                py = by + ((idx // 2) * 3.0) - 1.0
                if px < -20 or px > MAP_W + 20 or py < 12 or py > MAP_H + 20:
                    continue
                out.append((rr + cc + 0.01, px, py, tool_txt if idx == 0 else ""))
            return out, None
        if r["phase"] == "siege":
            key = r.get("target_key")
            target_b = s.buildings.get(key) if key else None
            if target_b is not None:
                tr, tc = target_b["r"], target_b["c"]
                st = ISO_STYLE.get(target_b["kind"], {})
            elif key:
                tr, tc = key_cell(key)
                st = ISO_STYLE.get(r.get("target_kind"), {})
            else:
                tr, tc = HOME_C, HOME_C
                st = ISO_STYLE.get(r.get("target_kind"), {})
            tx, ty = self._iso_center(tr, tc)
            sr, sc = r["spawn"]
            sx, sy = self._iso_center(sr, sc)
            vx, vy = sx - tx, sy - ty
            nrm = max(1e-6, math.hypot(vx, vy))
            dx, dy = vx / nrm, vy / nrm
            ppx, ppy = -dy, dx
            for idx in range(min(r["count"], len(r["bandits"]))):
                along = ((idx % 3) - 1) * 8.0
                depth_off = (idx // 3) * 4.0
                px = tx + dx * (ISO_HW * 1.02 + depth_off) + ppx * along
                py = ty + dy * (ISO_HH * 1.02 + depth_off * 0.6) + ppy * along + 3.5
                if px < -20 or px > MAP_W + 20 or py < 12 or py > MAP_H + 20:
                    continue
                out.append((tr + tc + 0.55 + depth_off * 0.01, px, py,
                            tool_txt if idx == 0 else ""))
            frac = max(0.0, min(1.0, r.get("siege_elapsed", 0.0) / max(0.01, r.get("siege_hours", 12.0))))
            if frac < 0.06 and target_b is not None:
                frac = max(0.06, 1.0 - target_b["hp"] / max(1.0, target_b["max_hp"]))
            wall_top = st.get("h", 18) + st.get("roof_h", 0) + ISO_HH
            return out, {"cx": tx, "cy": ty, "frac": frac, "wall_top": wall_top}
        return out, None

    def _draw_siege_overlay(self, cv, info):
        P = PALETTE
        y = max(22.0, info["cy"] - info["wall_top"] - 16)
        self._draw_bar(cv, info["cx"] - 12, y, 24, 3.5, info["frac"], P["accent"], tags=self._layer_tag)
        cv.create_text(info["cx"], y - 8, text="拆墙", font=(UI_FONT, 7, "bold"),
                       fill=P["accent"], tags=self._layer_tag)

    def _draw_bar(self, cv, x, y, w, h, ratio, fill, tags=None):
        if tags is None:
            tags = self._layer_tag
        ratio = max(0.0, min(1.0, ratio))
        cv.create_rectangle(x, y, x + w, y + h, fill="#43331f", outline="", tags=tags)
        if ratio > 0.01:
            color = fill
            if fill == "hp":
                color = PALETTE["hp_good"] if ratio > 0.55 else (PALETTE["hp_mid"] if ratio > 0.25 else PALETTE["hp_bad"])
            cv.create_rectangle(x, y, x + max(1.0, w * ratio), y + h, fill=color, outline="", tags=tags)

    def _iso_box_faces(self, cx, cy, hw, hh, h):
        T = (cx, cy - hh); R = (cx + hw, cy); B = (cx, cy + hh); L = (cx - hw, cy)
        Lt = (L[0], L[1] - h); Bt = (B[0], B[1] - h)
        Rt = (R[0], R[1] - h); Tt = (T[0], T[1] - h)
        return T, R, B, L, Tt, Rt, Bt, Lt

    def _pt_lerp(self, a, b, t):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    def _face_pt(self, a, b, t, up=0.0):
        """along a→b 上取 t 处，再竖直抬高 up 像素"""
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t - up)

    def _draw_shadow(self, cv, r, c, scale=0.86, dx=3.0, dy=3.5):
        dist = max(abs(r - 10), abs(c - 10))
        col = "#c7b58f" if dist <= 3 else ("#c1b58c" if dist == 4 else "#b4b685")
        pts = self._iso_diamond(r, c, scale=scale)
        pts = [(x + dx, y + dy) for x, y in pts]
        cv.create_polygon(self._iso_poly(pts), fill=col, outline="", tags=self._layer_tag)

    def _draw_roof_hip(self, cv, cx, cy, hw, hh, h, rh, roof, ridge=0.44, over=1.12,
                       thatch=False):
        """四坡屋顶（带出檐和屋脊）：左后坡受光、右前坡背光。"""
        tag = self._layer_tag
        hw_e, hh_e = hw * over, hh * over
        yb = cy - h
        Tt = (cx, yb - hh_e); Rt = (cx + hw_e, yb)
        Bt = (cx, yb + hh_e); Lt = (cx - hw_e, yb)
        A = (cx + hw_e * ridge, yb - hh_e * ridge - rh)
        Bp = (cx - hw_e * ridge, yb + hh_e * ridge - rh)
        cv.create_polygon(self._iso_poly([Tt, Rt, A]), fill=shade(roof, 4),
                          outline=shade(roof, -48), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Lt, Tt, A, Bp]), fill=shade(roof, 18),
                          outline=shade(roof, -46), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Bt, Rt, A, Bp]), fill=shade(roof, -8),
                          outline=shade(roof, -50), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Lt, Bt, Bp]), fill=shade(roof, -20),
                          outline=shade(roof, -50), width=1, tags=tag)
        for t in (0.34, 0.67):
            p1 = self._pt_lerp(Lt, Bp, t); p2 = self._pt_lerp(Tt, A, t)
            cv.create_line(p1[0], p1[1], p2[0], p2[1], fill=shade(roof, -26), width=1, tags=tag)
            q1 = self._pt_lerp(Bt, Bp, t); q2 = self._pt_lerp(Rt, A, t)
            cv.create_line(q1[0], q1[1], q2[0], q2[1], fill=shade(roof, -32), width=1, tags=tag)
        cv.create_line(Bp[0], Bp[1], A[0], A[1], fill=shade(roof, 36), width=2, tags=tag)
        if thatch:
            for t in (0.14, 0.34, 0.54, 0.74, 0.92):
                p = self._pt_lerp(Lt, Bt, t)
                cv.create_line(p[0], p[1] + 1, p[0] - 0.6, p[1] + 4.5,
                               fill=shade(roof, -30), tags=tag)
                q = self._pt_lerp(Bt, Rt, t)
                cv.create_line(q[0], q[1] + 1, q[0] + 0.6, q[1] + 4.5,
                               fill=shade(roof, -36), tags=tag)
        return (Lt, Tt, Rt, Bt, A, Bp)

    def _draw_house_body(self, cv, cx, cy, hw, hh, h, wall, trim, windows=1, door=True):
        tag = self._layer_tag
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, h)
        # 左墙（受光）/ 右墙（背光）
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=wall,
                          outline=shade(wall, -54), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -17),
                          outline=shade(wall, -54), width=1, tags=tag)
        # 墙脚基座
        pl = min(4.4, max(2.2, h * 0.17))
        cv.create_polygon(self._iso_poly([L, B, (B[0], B[1] - pl), (L[0], L[1] - pl)]),
                          fill=shade(wall, -9), outline="", tags=tag)
        cv.create_polygon(self._iso_poly([B, R, (R[0], R[1] - pl), (B[0], B[1] - pl)]),
                          fill=shade(wall, -27), outline="", tags=tag)
        # 檐下阴影线
        for A2, B2, col in ((L, B, shade(wall, -34)), (B, R, shade(wall, -46))):
            p1 = self._face_pt(A2, B2, 0.03, h - 1.8); p2 = self._face_pt(A2, B2, 0.97, h - 1.8)
            cv.create_line(p1[0], p1[1], p2[0], p2[1], fill=col, width=1, tags=tag)
        # 前棱
        cv.create_line(B[0], B[1], Bt[0], Bt[1], fill=shade(wall, -42), width=1, tags=tag)
        # 左面窗（暖光）
        centers = [] if windows <= 0 else ([0.5] if windows == 1 else [0.30, 0.70])
        span = 0.09 if windows <= 1 else 0.072
        for tc in centers:
            a = self._face_pt(L, B, tc - span, 0); b = self._face_pt(L, B, tc + span, 0)
            up0 = max(pl + 1.4, h * 0.40); up1 = h * 0.76
            win = [(a[0], a[1] - up0), (b[0], b[1] - up0),
                   (b[0], b[1] - up1), (a[0], a[1] - up1)]
            cv.create_polygon(self._iso_poly(win), fill="#f8e7b2",
                              outline=trim, width=1.3, tags=tag)
            m1 = self._face_pt(L, B, tc, up0); m2 = self._face_pt(L, B, tc, up1)
            cv.create_line(m1[0], m1[1], m2[0], m2[1], fill=trim, width=1, tags=tag)
            if h >= 20:
                mu = (up0 + up1) / 2.0
                c1 = self._face_pt(L, B, tc - span, mu); c2 = self._face_pt(L, B, tc + span, mu)
                cv.create_line(c1[0], c1[1], c2[0], c2[1], fill=trim, width=1, tags=tag)
        # 右面小门
        if door:
            ft = 0.115; dh = min(h * 0.56, 12.5)
            a = self._face_pt(B, R, 0.5 - ft, 0); b = self._face_pt(B, R, 0.5 + ft, 0)
            pts = [(a[0], a[1]), (a[0], a[1] - dh), (b[0], b[1] - dh), (b[0], b[1])]
            cv.create_polygon(self._iso_poly(pts), fill="#4a3020",
                              outline="#2f1d10", width=1, tags=tag)
            # 门楣
            l1 = self._face_pt(B, R, 0.5 - ft - 0.03, dh + 1.4)
            l2 = self._face_pt(B, R, 0.5 + ft + 0.03, dh + 1.4)
            cv.create_line(l1[0], l1[1], l2[0], l2[1], fill=trim, width=2, tags=tag)
            # 门缝
            m0 = self._face_pt(B, R, 0.5, 0.6); m1 = self._face_pt(B, R, 0.5, dh - 0.8)
            cv.create_line(m0[0], m0[1], m1[0], m1[1], fill="#6b4a30", width=1, tags=tag)
        return T, R, B, L, Tt, Rt, Bt, Lt

    def _draw_chimney(self, cv, cx, cy, hw, hh, h, rh, color="#a08469"):
        tag = self._layer_tag
        bx = cx + hw * 0.44; by = cy - hh * 0.2 - h - rh * 0.52
        w = 3.2; hc = 10.0
        cv.create_rectangle(bx - w, by - hc, bx + w, by + 1.5, fill=color,
                            outline=shade(color, -45), tags=tag)
        cv.create_rectangle(bx - w - 1.4, by - hc - 2.4, bx + w + 1.4, by - hc + 0.4,
                            fill=shade(color, -16), outline=shade(color, -48), tags=tag)
        cv.create_oval(bx + 0.5, by - hc - 9.5, bx + 5.0, by - hc - 5.0, fill="#efe8d7",
                       outline="", tags=tag)
        cv.create_oval(bx + 4.0, by - hc - 16.5, bx + 8.2, by - hc - 11.0, fill="#efe8d7",
                       outline="", tags=tag)

    def _draw_crate(self, cv, cx, cy, hw=6.0, h=8.0):
        tag = self._layer_tag
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hw * 0.72, h)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#c8a16d",
                          outline="#7a5a36", width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#a8814f",
                          outline="#7a5a36", width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill="#dcb986",
                          outline="#7a5a36", width=1, tags=tag)
        cv.create_line(Lt[0], Lt[1], Bt[0], Bt[1], fill="#8f6a3f", width=1, tags=tag)

    def _draw_stone_block(self, cv, cx, cy, s):
        tag = self._layer_tag
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, s, s * 0.72, s * 0.9)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#c2bcb0",
                          outline="#7f796d", width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#a8a295",
                          outline="#7f796d", width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill="#d6d0c4",
                          outline="#7f796d", width=1, tags=tag)

    def _draw_plot(self, cv, b, cx, cy, wall, roof, trim, h):
        tag = self._layer_tag
        self._draw_shadow(cv, b["r"], b["c"], scale=0.84, dx=2.2, dy=2.8)
        hw, hh = ISO_HW * 0.78, ISO_HH * 0.78
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, max(3.4, h))
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=shade(wall, -8),
                          outline=shade(wall, -42), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -24),
                          outline=shade(wall, -42), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill=roof,
                          outline=shade(roof, -30), width=1, tags=tag)
        if b["kind"] == "farm":
            season = self.sim.season_idx
            crop_cols = (("#7fae55", "#9ac36c"), ("#5d9440", "#79ab56"),
                         ("#dfa739", "#c48c26"), ("#b8ac82", "#a3976f"))
            c1, c2 = crop_cols[season % 4]
            for t in (0.22, 0.50, 0.78):
                a = self._pt_lerp(Tt, Lt, t); bb = self._pt_lerp(Rt, Bt, t)
                cv.create_line(a[0], a[1], bb[0], bb[1], fill=shade(roof, -26), width=1, tags=tag)
                for s in (0.18, 0.40, 0.62, 0.84):
                    p = self._pt_lerp(a, bb, s)
                    if season == 0:
                        cv.create_line(p[0], p[1], p[0], p[1] - 3.2, fill=c1, tags=tag)
                        cv.create_line(p[0], p[1] - 1.2, p[0] - 2.0, p[1] - 3.6, fill=c2, tags=tag)
                        cv.create_line(p[0], p[1] - 1.2, p[0] + 2.0, p[1] - 3.6, fill=c2, tags=tag)
                    elif season == 1:
                        cv.create_oval(p[0] - 2.4, p[1] - 3.4, p[0] + 2.4, p[1] + 0.6,
                                       fill=c1, outline="", tags=tag)
                        cv.create_oval(p[0] - 1.2, p[1] - 3.0, p[0] + 0.8, p[1] - 1.4,
                                       fill=c2, outline="", tags=tag)
                    elif season == 2:
                        cv.create_line(p[0], p[1], p[0] - 1.0, p[1] - 4.2,
                                       fill="#b2872e", tags=tag)
                        cv.create_oval(p[0] - 2.2, p[1] - 7.0, p[0] + 2.2, p[1] - 1.8,
                                       fill=c1, outline=c2, tags=tag)
                    else:
                        cv.create_line(p[0], p[1], p[0], p[1] - 2.6, fill=c1, tags=tag)
                        cv.create_line(p[0] - 1.8, p[1], p[0] + 1.8, p[1], fill=c2, tags=tag)
            for px, py in (Lt, Bt, Rt):
                cv.create_line(px, py, px, py - 4.5, fill="#8c6a3f", width=1.6, tags=tag)
            return
        # 校场：三面靶子 + 小红旗
        for fx, fy in ((cx - hw * 0.55, cy - h * 0.4), (cx + 1.0, cy - h * 0.9),
                       (cx + hw * 0.55, cy - h * 0.35)):
            cv.create_line(fx, fy, fx, fy - 12, fill="#6b4b2f", width=1.8, tags=tag)
            cv.create_oval(fx - 4.4, fy - 17, fx + 4.4, fy - 8.4, fill="#f3e9d2",
                           outline="#8f3b2e", width=1.4, tags=tag)
            cv.create_oval(fx - 2.2, fy - 14.8, fx + 2.2, fy - 10.6, fill="#b84133",
                           outline="", tags=tag)
        for fx in (cx - hw * 0.82, cx + hw * 0.82):
            cv.create_line(fx, cy - 1.5, fx, cy - 14.5, fill="#6b4b2f", width=1.5, tags=tag)
            cv.create_polygon(self._iso_poly([(fx, cy - 14.5), (fx + 7, cy - 12),
                                              (fx, cy - 9.5)]),
                              fill="#a63d2f", outline="", tags=tag)

    def _draw_well(self, cv, b, cx, cy, wall, roof, trim):
        tag = self._layer_tag
        self._draw_shadow(cv, b["r"], b["c"], scale=0.68, dx=2.4, dy=3.0)
        rx = ISO_HW * 0.46; ry = ISO_HH * 0.50
        cy0 = cy + 2.0
        cv.create_oval(cx - rx * 1.08, cy0 - ry + 3, cx + rx * 1.08, cy0 + ry + 6,
                       fill="#a79f90", outline="#7b7568", tags=tag)
        cv.create_oval(cx - rx * 1.08, cy0 - ry, cx + rx * 1.08, cy0 + ry + 1,
                       fill="#c9c2b4", outline="#7b7568", tags=tag)
        cv.create_oval(cx - rx * 0.68, cy0 - ry * 0.68, cx + rx * 0.68, cy0 + ry * 0.68,
                       fill="#8e8779", outline="#7b7568", tags=tag)
        cv.create_oval(cx - rx * 0.58, cy0 - ry * 0.58 + 2, cx + rx * 0.58, cy0 + ry * 0.58 + 1,
                       fill="#5b9ab2", outline="#3f7489", tags=tag)
        cv.create_oval(cx - rx * 0.42, cy0 - ry * 0.40 + 1.5, cx - rx * 0.02, cy0 - ry * 0.06 + 1.5,
                       fill="#86bdd0", outline="", tags=tag)
        top_y = cy0 - 24
        for sx in (-rx * 0.9, rx * 0.9):
            cv.create_line(cx + sx, cy0, cx + sx * 0.68, top_y + 7, fill="#6b4a2f",
                           width=2.4, tags=tag)
        cv.create_line(cx - rx * 0.62, top_y + 8, cx + rx * 0.62, top_y + 8, fill="#5a3d27",
                       width=2, tags=tag)
        self._draw_roof_hip(cv, cx, top_y + 2, ISO_HW * 0.52, ISO_HH * 0.48, 0, 10, roof,
                            ridge=0.36, over=1.04)
        cv.create_line(cx, top_y + 1, cx, cy0 - 8, fill="#3d2e20", width=1, tags=tag)
        cv.create_polygon(self._iso_poly([(cx - 3.6, cy0 - 12), (cx - 2.8, cy0 - 4.6),
                                          (cx + 2.8, cy0 - 4.6), (cx + 3.6, cy0 - 12)]),
                          fill="#9a6c44", outline="#573b23", tags=tag)

    def _draw_quarry(self, cv, b, cx, cy, wall, roof, trim):
        tag = self._layer_tag
        self._draw_shadow(cv, b["r"], b["c"], scale=0.86, dx=2.6, dy=3.2)
        hw, hh = ISO_HW * 0.80, ISO_HH * 0.80
        h = 7.0
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, h)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=shade(wall, -10),
                          outline=shade(wall, -42), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -26),
                          outline=shade(wall, -42), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill=roof,
                          outline=shade(roof, -34), width=1, tags=tag)
        for ox, oy, s in ((-8, cy - 6, 5.0), (2, cy - 8, 6.2), (9, cy - 4, 4.2)):
            self._draw_stone_block(cv, cx + ox, oy, s)
        # 木吊架
        cv.create_line(cx - hw * 0.55, cy - 6, cx - hw * 0.32, cy - 32, fill="#6b4a2f",
                       width=2.4, tags=tag)
        cv.create_line(cx + hw * 0.22, cy - 8, cx - hw * 0.32, cy - 32, fill="#5a3d27",
                       width=2.0, tags=tag)
        cv.create_line(cx - hw * 0.55, cy - 29, cx + hw * 0.10, cy - 29, fill="#6b4a2f",
                       width=2.2, tags=tag)
        cv.create_line(cx + hw * 0.02, cy - 29, cx + hw * 0.02, cy - 12, fill="#3d2e20",
                       width=1, tags=tag)
        cv.create_oval(cx + hw * 0.02 - 3, cy - 15, cx + hw * 0.02 + 3, cy - 9,
                       fill="#b7b0a2", outline="#716b60", tags=tag)

    def _draw_market(self, cv, b, cx, cy, wall, roof, trim):
        tag = self._layer_tag
        self._draw_shadow(cv, b["r"], b["c"], scale=0.86, dx=2.6, dy=3.2)
        hw, hh = ISO_HW * 0.78, ISO_HH * 0.78
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw * 0.94, hh * 0.86, 8.0)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=wall,
                          outline=shade(wall, -45), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -20),
                          outline=shade(wall, -45), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill="#ead9b6",
                          outline=trim, width=1, tags=tag)
        # 摊上的货品
        ty = cy - 8.0
        for dx, dy, col in ((-9, -2, "#d77a3b"), (-4, -4, "#cf5a47"), (2, -3, "#e0b84a"),
                            (8, -2, "#7fa354"), (-1, 2, "#c98a4c")):
            cv.create_oval(cx + dx - 2.3, ty + dy - 2.0, cx + dx + 2.3, ty + dy + 2.0,
                           fill=col, outline="#6b5032", tags=tag)
        # 立柱
        for px in (cx - hw * 0.86, cx + hw * 0.86):
            cv.create_line(px, cy + 3, px, cy - 28, fill=trim, width=2.4, tags=tag)
        cv.create_line(cx, cy + hh * 0.8, cx, cy - 30, fill=trim, width=2.2, tags=tag)
        # 红白条纹遮阳棚
        cyc = cy - 29
        hw_c, hh_c = hw * 1.16, hh * 0.98
        Tt2 = (cx, cyc - hh_c); Rt2 = (cx + hw_c, cyc)
        Bt2 = (cx, cyc + hh_c); Lt2 = (cx - hw_c, cyc)
        for i in range(6):
            s0, s1 = i / 6.0, (i + 1) / 6.0
            p1 = self._pt_lerp(Tt2, Lt2, s0); p2 = self._pt_lerp(Tt2, Lt2, s1)
            p3 = self._pt_lerp(Rt2, Bt2, s1); p4 = self._pt_lerp(Rt2, Bt2, s0)
            col = roof if i % 2 == 0 else "#f3e6c8"
            cv.create_polygon(self._iso_poly([p1, p2, p3, p4]), fill=col, outline="", tags=tag)
        cv.create_polygon(self._iso_poly([Tt2, Rt2, Bt2, Lt2]), fill="",
                          outline=trim, width=1.4, tags=tag)
        for t in (0.16, 0.36, 0.56, 0.76, 0.92):
            p = self._pt_lerp(Lt2, Bt2, t); q = self._pt_lerp(Bt2, Rt2, t)
            cv.create_line(p[0], p[1], p[0], p[1] + 3.2, fill=roof, tags=tag)
            cv.create_line(q[0], q[1], q[0], q[1] + 3.2, fill=roof, tags=tag)
        self._draw_crate(cv, cx - hw * 1.02, cy + hh * 0.40, 5.5, 7.0)

    def _draw_stage(self, cv, b, cx, cy, wall, roof, trim):
        tag = self._layer_tag
        self._draw_shadow(cv, b["r"], b["c"], scale=0.88, dx=2.6, dy=3.2)
        hw, hh = ISO_HW * 0.82, ISO_HH * 0.82
        h_p = 6.0
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, h_p)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#c19366",
                          outline="#7c5837", width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#a67b51",
                          outline="#7c5837", width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill="#d8b184",
                          outline="#7c5837", width=1, tags=tag)
        # 红柱（台前与两角）
        base_y = cy - h_p
        for px, py in ((cx - hw * 0.76, base_y + hh * 0.08), (cx + hw * 0.76, base_y + hh * 0.08),
                       (cx, base_y + hh * 0.70)):
            cv.create_line(px, py, px, py - 20, fill="#9c3f33", width=3.0, tags=tag)
        # 后台红幕
        cv.create_polygon(self._iso_poly([(cx - hw * 0.42, base_y + 1),
                                          (cx - hw * 0.42, base_y - 20),
                                          (cx + hw * 0.42, base_y - 23),
                                          (cx + hw * 0.42, base_y - 2)]),
                          fill="#7c2c27", outline="#5a1f1b", width=1, tags=tag)
        self._draw_roof_hip(cv, cx, cy - h_p, hw * 0.94, hh * 0.94, 20.0, 12.0, roof,
                            ridge=0.36, over=1.14)
        # 檐下两盏小红灯笼
        for sx in (-hw * 0.82, hw * 0.82):
            cv.create_line(cx + sx, base_y - 19, cx + sx, base_y - 15, fill="#4a3220",
                           width=1, tags=tag)
            cv.create_oval(cx + sx - 2.4, base_y - 15.5, cx + sx + 2.4, base_y - 10.0,
                           fill="#c8422f", outline="#7a2318", tags=tag)

    def _draw_tower(self, cv, b, cx, cy, wall, roof, trim, h, rh):
        tag = self._layer_tag
        self._draw_shadow(cv, b["r"], b["c"], scale=0.62, dx=3.4, dy=3.8)
        hw, hh = ISO_HW * 0.48, ISO_HH * 0.48
        h1 = h * 0.56
        self._draw_house_body(cv, cx, cy, hw, hh, h1, wall, trim, windows=0, door=False)
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, h1)
        for A2, B2 in ((L, B), (B, R)):
            a0 = self._face_pt(A2, B2, 0.15, 2); a1 = self._face_pt(A2, B2, 0.85, h1 - 2)
            b0 = self._face_pt(A2, B2, 0.15, h1 - 2); b1 = self._face_pt(A2, B2, 0.85, 2)
            cv.create_line(a0[0], a0[1], a1[0], a1[1], fill=shade(wall, -42), width=1, tags=tag)
            cv.create_line(b0[0], b0[1], b1[0], b1[1], fill=shade(wall, -48), width=1, tags=tag)
        ft = 0.16; dh = 9.0
        a = self._face_pt(B, R, 0.5 - ft, 0); bb = self._face_pt(B, R, 0.5 + ft, 0)
        cv.create_polygon(self._iso_poly([(a[0], a[1]), (a[0], a[1] - dh),
                                          (bb[0], bb[1] - dh), (bb[0], bb[1])]),
                          fill="#4a3020", outline="#2f1d10", width=1, tags=tag)
        # 中层挑台
        cy1 = cy - h1
        hw2, hh2 = hw * 1.30, hh * 1.30
        T2, R2, B2, L2, Tt2, Rt2, Bt2, Lt2 = self._iso_box_faces(cx, cy1 + 2.5, hw2, hh2, 3.0)
        cv.create_polygon(self._iso_poly([L2, B2, Bt2, Lt2]), fill="#c99769",
                          outline=trim, width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B2, R2, Rt2, Bt2]), fill="#a97b50",
                          outline=trim, width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt2, Rt2, Bt2, Lt2]), fill="#dfb383",
                          outline=trim, width=1, tags=tag)
        for A2, B2f in ((Lt2, Bt2), (Bt2, Rt2)):
            p1 = self._face_pt(A2, B2f, 0.15, 6); p2 = self._face_pt(A2, B2f, 0.85, 6)
            cv.create_line(p1[0], p1[1], p2[0], p2[1], fill=trim, width=1, tags=tag)
            for t in (0.15, 0.5, 0.85):
                q = self._face_pt(A2, B2f, t, 0); q2 = self._face_pt(A2, B2f, t, 6)
                cv.create_line(q[0], q[1], q2[0], q2[1], fill=trim, width=1.4, tags=tag)
        # 上层小楼与屋顶
        cy2 = cy1 - 1.0
        hw_u, hh_u = hw * 0.84, hh * 0.84
        h2 = 12.0
        self._draw_house_body(cv, cx, cy2, hw_u, hh_u, h2, wall, trim, windows=1, door=False)
        self._draw_roof_hip(cv, cx, cy2, hw_u, hh_u, h2, rh, roof, ridge=0.38, over=1.24)
        top_y = cy2 - h2 - rh - 2
        cv.create_line(cx, top_y, cx, top_y - 11, fill="#5a3d27", width=1.5, tags=tag)
        cv.create_polygon(self._iso_poly([(cx, top_y - 11), (cx + 9, top_y - 8),
                                          (cx, top_y - 5)]),
                          fill="#b74435", outline="#7a2a20", tags=tag)

    def _draw_building(self, cv, b):
        kind = b["kind"]
        info = BUILDINGS[kind]
        st = ISO_STYLE.get(kind) or {"h": 12, "roof_h": 6, "style": "hip",
                                     "wall": "#d5c4a1", "roof": "#8a6a4f", "trim": "#6d513d"}
        cx, cy = self._iso_center(b["r"], b["c"])
        if kind in WALL_KINDS:
            self._draw_wall_block(cv, b, cx, cy, st)
            return
        tag = self._layer_tag
        style = st["style"]
        wall = st["wall"]; roof = st["roof"]; trim = st.get("trim", shade(wall, -62))
        h = float(st["h"]); rh = float(st.get("roof_h", 0))
        if style == "plot":
            self._draw_plot(cv, b, cx, cy, wall, roof, trim, h)
            return
        if style == "well":
            self._draw_well(cv, b, cx, cy, wall, roof, trim)
            return
        if style == "quarry":
            self._draw_quarry(cv, b, cx, cy, wall, roof, trim)
            return
        if style == "market":
            self._draw_market(cv, b, cx, cy, wall, roof, trim)
            return
        if style == "stage":
            self._draw_stage(cv, b, cx, cy, wall, roof, trim)
            return
        if style == "tower":
            self._draw_tower(cv, b, cx, cy, wall, roof, trim, h, rh)
            return
        # 普通房屋：影子 → 墙体门窗 → 四坡屋顶（+烟囱 / 附属物）
        hw = ISO_HW * 0.72; hh = ISO_HH * 0.72
        if style == "barn":
            hw, hh = ISO_HW * 0.80, ISO_HH * 0.80
        self._draw_shadow(cv, b["r"], b["c"], scale=0.88, dx=3.2, dy=3.8)
        windows = int(st.get("windows", 1))
        T, R, B, L, Tt, Rt, Bt, Lt = self._draw_house_body(
            cv, cx, cy, hw, hh, h, wall, trim, windows=windows, door=(style != "barn"))
        if style == "barn":
            for tc in (0.37, 0.63):
                a = self._face_pt(B, R, tc - 0.115, 0)
                bb = self._face_pt(B, R, tc + 0.115, 0)
                dh = min(h * 0.58, 13.5)
                pts = [(a[0], a[1]), (a[0], a[1] - dh), (bb[0], bb[1] - dh), (bb[0], bb[1])]
                cv.create_polygon(self._iso_poly(pts), fill="#5a4330",
                                  outline="#38261a", width=1, tags=tag)
                cv.create_line(a[0] + 1.5, a[1] - dh * 0.45, bb[0] - 1.5, bb[1] - dh * 0.45,
                               fill="#8a6a4c", width=1, tags=tag)
            self._draw_crate(cv, cx - hw * 0.95, cy + hh * 0.25, 5.5, 7.0)
        elif style == "temple":
            for tc in (0.2, 0.8):
                a = self._face_pt(B, R, tc, 0); t = self._face_pt(B, R, tc, h - 1)
                cv.create_line(a[0], a[1], t[0], t[1], fill=trim, width=2.6, tags=tag)
            cv.create_oval(cx - hw * 0.82 - 3, cy + hh * 0.35 - 3,
                           cx - hw * 0.82 + 3, cy + hh * 0.35 + 3,
                           fill="#8f7b5d", outline="#56493a", tags=tag)
        elif kind == "lumber":
            for i in range(3):
                ly = cy + hh * 0.36 - i * 3.3
                cv.create_oval(cx - hw * 0.98 - 4, ly - 2.6, cx - hw * 0.98 + 4, ly + 2.6,
                               fill="#a9784a", outline="#6a4627", tags=tag)
                cv.create_oval(cx - hw * 0.98 - 1.6, ly - 1.2, cx - hw * 0.98 + 1.6, ly + 1.2,
                               fill="#d2a777", outline="", tags=tag)
        self._draw_roof_hip(cv, cx, cy, hw, hh, h, rh, roof,
                            ridge=0.42 if style != "thatch" else 0.36,
                            over=1.14, thatch=(style == "thatch"))
        if st.get("chimney"):
            self._draw_chimney(cv, cx, cy, hw, hh, h, rh)
        if info.get("jobs"):
            worker = any(p.get("job") == b["uid"] for p in self.sim.population)
            if not worker:
                by = cy - h - rh - 2
                cv.create_oval(cx + hw * 0.82 - 3.5, by - 3.5, cx + hw * 0.82 + 3.5, by + 3.5,
                               fill="#d58a3a", outline="#7d4a1c", width=1, tags=tag)

    def _draw_wall_block(self, cv, b, cx, cy, st):
        tag = self._layer_tag
        kind = b["kind"]
        h = float(st["h"])
        hw, hh = ISO_HW * 0.80, ISO_HH * 0.80
        self._draw_shadow(cv, b["r"], b["c"], scale=0.86, dx=2.8, dy=3.4)
        hp_ratio = b["hp"] / max(1.0, b["max_hp"])
        is_sel = self.selected_key == cell_key(b["r"], b["c"])
        show_bar = (is_sel or self.sim.raid is not None) and hp_ratio < 0.999
        if b["hp"] <= 1e-6:
            # 断壁残基
            pts = self._iso_diamond(b["r"], b["c"], scale=0.78)
            cv.create_polygon(self._iso_poly(pts), fill="#c0b7a4", outline="#8d8475",
                              width=1, tags=tag)
            if kind == "wood_wall":
                for dx, dy, ln, up in ((-9, 2, 11, 2), (0, -2, 10, 3), (6, 3, 9, 1)):
                    cv.create_line(cx + dx, cy + dy, cx + dx + ln, cy + dy - up,
                                   fill="#8c6238", width=2, tags=tag)
                    cv.create_line(cx + dx + 2, cy + dy - up * 0.5 - 1.5,
                                   cx + dx + ln - 1, cy + dy - up * 0.5 - 1.5,
                                   fill="#b28150", width=1, tags=tag)
            else:
                for dx, dy, rx, ry, col in ((-7.5, 1, 4.2, 3.0, "#b6ad9c"),
                                            (1.5, 3, 4.8, 3.4, "#c8bfae"),
                                            (7, -1, 3.2, 2.4, "#a79e8e"),
                                            (-1, -4, 2.8, 2.2, "#cfc6b5")):
                    cv.create_oval(cx + dx - rx, cy + dy - ry, cx + dx + rx, cy + dy + ry,
                                   fill=col, outline="#857d6f", tags=tag)
                cv.create_polygon(self._iso_poly([(cx - 7, cy + 1), (cx - 5, cy - 5),
                                                  (cx + 1, cy - 4), (cx + 3, cy + 2)]),
                                  fill="#b1a998", outline="#7c7568", tags=tag)
            if show_bar:
                self._draw_bar(cv, cx - 13, cy - 14, 26, 3.6, 0.0, "hp", tags=tag)
            return
        wall = st["wall"]; roof = st["roof"]; trim = st["trim"]
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, h)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=wall,
                          outline=shade(wall, -54), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -18),
                          outline=shade(wall, -54), width=1, tags=tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill=roof,
                          outline=shade(roof, -44), width=1, tags=tag)
        inner = [(cx, cy - h - hh * 0.5), (cx + hw * 0.5, cy - h),
                 (cx, cy - h + hh * 0.5), (cx - hw * 0.5, cy - h)]
        cv.create_polygon(inner, fill="", outline=shade(roof, -24), tags=tag)
        cv.create_line(B[0], B[1], Bt[0], Bt[1], fill=shade(wall, -40), width=1, tags=tag)
        if kind == "wood_wall":
            for t in (0.2, 0.4, 0.6, 0.8):
                lx, ly = self._face_pt(L, B, t, 0)
                cv.create_line(lx, ly, lx, ly - h, fill=trim, width=1, tags=tag)
                rx, ry = self._face_pt(B, R, t, 0)
                cv.create_line(rx, ry, rx, ry - h, fill=shade(trim, -10), width=1, tags=tag)
            for up in (h * 0.34, h * 0.72):
                p1 = self._face_pt(L, B, 0, up); p2 = self._face_pt(L, B, 1, up)
                cv.create_line(p1[0], p1[1], p2[0], p2[1], fill=shade(wall, -32),
                               width=1.5, tags=tag)
                p1 = self._face_pt(B, R, 0, up); p2 = self._face_pt(B, R, 1, up)
                cv.create_line(p1[0], p1[1], p2[0], p2[1], fill=shade(wall, -42),
                               width=1.5, tags=tag)
            for tx in (-hw * 0.25, hw * 0.22):
                cv.create_line(cx + tx, cy - h, cx + tx, cy - h - 5, fill="#c89a60",
                               width=2.2, tags=tag)
        elif kind == "stone_wall":
            # 石块错缝
            for ri, row in enumerate((0.26, 0.52, 0.78)):
                for A2, B2 in ((L, B), (B, R)):
                    a = self._face_pt(A2, B2, 0, h * row)
                    bb = self._face_pt(A2, B2, 1, h * row)
                    col = "#928c80" if A2 is L else "#837d72"
                    cv.create_line(a[0], a[1], bb[0], bb[1], fill=col, width=1, tags=tag)
                    offs = (0.25, 0.6, 0.88) if ri % 2 == 0 else (0.42, 0.76, 0.96)
                    for t in offs:
                        if t > 0.94:
                            continue
                        q0 = self._face_pt(A2, B2, t, h * row)
                        q1 = self._face_pt(A2, B2, t, h * (row - 0.24))
                        cv.create_line(q0[0], q0[1], q1[0], q1[1], fill=col, width=1, tags=tag)
            # 顶部垛口
            for bx, by in ((cx - hw * 0.46, cy - h - hh * 0.28),
                           (cx + hw * 0.46, cy - h - hh * 0.28),
                           (cx, cy - h - hh * 0.62)):
                cv.create_polygon(self._iso_poly([(bx, by - 3.6), (bx + 2.6, by - 1.4),
                                                  (bx, by + 0.8), (bx - 2.6, by - 1.4)]),
                                  fill=shade(roof, 18), outline=shade(roof, -46), tags=tag)
            if b["uid"] % 2 == 0:
                for gx, gy, rr in ((-hw * 0.55, hh * 0.22, 2.6), (-hw * 0.25, hh * 0.55, 2.0)):
                    cv.create_oval(cx + gx - rr, cy + gy - rr * 0.7, cx + gx + rr, cy + gy + rr * 0.7,
                                   fill="#7d966a", outline="", tags=tag)
        elif kind == "gate":
            rh = float(st.get("roof_h", 11))
            # 门洞（石拱门框 + 双扇木门 + 门钉）
            ft = 0.26
            dh = h - 3.5
            o0 = self._face_pt(B, R, 0.5 - ft - 0.06, 0)
            o1 = self._face_pt(B, R, 0.5 - ft - 0.06, dh + 1.2)
            o2 = self._face_pt(B, R, 0.5 + ft + 0.06, dh + 1.2)
            o3 = self._face_pt(B, R, 0.5 + ft + 0.06, 0)
            cv.create_polygon(self._iso_poly([o0, o1, o2, o3]), fill="#d6c6a4",
                              outline="#6e6250", width=1, tags=tag)
            a = self._face_pt(B, R, 0.5 - ft, 0); bb = self._face_pt(B, R, 0.5 + ft, 0)
            d0 = self._face_pt(B, R, 0.5 - ft, dh); d1 = self._face_pt(B, R, 0.5 + ft, dh)
            cv.create_polygon(self._iso_poly([a, d0, d1, bb]), fill="#3a271b",
                              outline="#261810", width=1, tags=tag)
            for tt in (0.33, 0.67):
                e0 = self._face_pt(B, R, tt, 0.6); e1 = self._face_pt(B, R, tt, dh - 0.8)
                cv.create_line(e0[0], e0[1], e1[0], e1[1], fill="#8a6238", width=1.4, tags=tag)
            mid = self._face_pt(B, R, 0.5, dh * 0.5)
            for k in (-1, 0, 1):
                cv.create_oval(mid[0] - 3 + k * 2.6, mid[1] - 1.2, mid[0] - 1 + k * 2.6, mid[1] + 0.6,
                               fill="#d8b77a", outline="", tags=tag)
            self._draw_roof_hip(cv, cx, cy, hw, hh, h, rh, roof, ridge=0.36, over=1.14)
        # 受损裂纹
        if hp_ratio < 0.82:
            seed = b["uid"] % 3
            n_cracks = 2 if hp_ratio < 0.5 else 1
            for i in range(n_cracks):
                face_a, face_b = (L, B) if (i + seed) % 2 == 0 else (B, R)
                t0 = 0.32 + 0.14 * ((seed + i) % 3)
                p0 = self._face_pt(face_a, face_b, t0, h * 0.9)
                p1 = (p0[0] + 3.0, p0[1] + 4.6)
                p2 = (p1[0] - 2.4, p1[1] + 4.4)
                p3 = (p2[0] + 2.0, p2[1] + 3.8)
                cv.create_line(p0[0], p0[1], p1[0], p1[1], p2[0], p2[1], p3[0], p3[1],
                               fill=shade(wall, -56), width=1.2, tags=tag)
        if show_bar:
            roof_h = float(st.get("roof_h", 0)) if kind == "gate" else 0.0
            self._draw_bar(cv, cx - 13, cy - h - roof_h - 9, 26, 3.6, hp_ratio, "hp", tags=tag)

    def _draw_bandit(self, cv, px, py, tool_txt=""):
        tag = self._layer_tag
        cv.create_oval(px - 5.6, py - 1.8, px + 5.6, py + 2.8, fill="#b0a984",
                       outline="", tags=tag)
        cv.create_line(px - 1.9, py - 4.0, px - 2.8, py, fill="#3b2c20", width=2.2, tags=tag)
        cv.create_line(px + 1.9, py - 4.0, px + 2.8, py, fill="#3b2c20", width=2.2, tags=tag)
        draw_round_rect(cv, px - 4.2, py - 11.4, px + 4.2, py - 3.4, r=3,
                        fill="#a63d2f", outline="#5e1f16", width=1, tags=tag)
        cv.create_line(px - 4.0, py - 6.4, px + 4.0, py - 6.4, fill="#3d2e20", width=1.2, tags=tag)
        # 背后的大刀
        cv.create_line(px + 4.2, py - 10.2, px + 7.4, py - 18.4, fill="#5a5f66", width=2.0, tags=tag)
        cv.create_line(px + 3.6, py - 9.6, px + 5.2, py - 12.6, fill="#4a3320", width=2.2, tags=tag)
        cv.create_oval(px - 3.4, py - 17.4, px + 3.4, py - 10.8, fill="#e5bd93",
                       outline="#5e1f16", tags=tag)
        # 黑头巾 + 蒙面布
        cv.create_polygon(self._iso_poly([(px - 3.6, py - 14.8), (px, py - 18.8),
                                          (px + 3.6, py - 14.8), (px + 3.4, py - 13.2),
                                          (px - 3.4, py - 13.2)]),
                          fill="#3d2e20", outline="", tags=tag)
        cv.create_polygon(self._iso_poly([(px - 3.2, py - 12.6), (px + 3.2, py - 12.6),
                                          (px + 2.8, py - 11.2), (px - 2.8, py - 11.2)]),
                          fill="#3d2e20", outline="", tags=tag)
        if tool_txt:
            keys = [k for k in str(tool_txt).split("+") if k]
            n = len(keys)
            for i, key in enumerate(keys):
                ix = px + (i - (n - 1) / 2.0) * 15.0
                photo = self._icon_photo(key, 14)
                if photo is not None:
                    cv.create_image(ix, py - 25, image=photo, tags=tag)
                else:
                    cv.create_text(ix, py - 25, text=key, font=(UI_FONT, 8, "bold"),
                                   fill="#7e2b20", tags=tag)

    def _draw_worker(self, cv, px, py):
        tag = self._layer_tag
        cv.create_oval(px - 4.8, py - 1.4, px + 4.8, py + 2.4, fill="#b2af82",
                       outline="", tags=tag)
        cv.create_line(px - 1.6, py - 3.8, px - 2.4, py, fill="#4a3a2a", width=2.0, tags=tag)
        cv.create_line(px + 1.6, py - 3.8, px + 2.4, py, fill="#4a3a2a", width=2.0, tags=tag)
        draw_round_rect(cv, px - 3.6, py - 10.2, px + 3.6, py - 3.2, r=2.6,
                        fill="#6c7f64", outline="#3f4c39", width=1, tags=tag)
        cv.create_oval(px - 2.9, py - 15.2, px + 2.9, py - 9.4, fill="#e8c49c",
                       outline="#5e4a35", tags=tag)
        # 斗笠
        cv.create_polygon(self._iso_poly([(px - 5.2, py - 12.9), (px, py - 17.2),
                                          (px + 5.2, py - 12.9)]),
                          fill="#d9b25f", outline="#8a6a33", width=1, tags=tag)
        # 小锤
        cv.create_line(px + 4.0, py - 8.6, px + 6.4, py - 12.0, fill="#6b4a2f", width=1.4, tags=tag)
        cv.create_rectangle(px + 5.0, py - 13.8, px + 8.0, py - 11.4, fill="#8b8b8b",
                            outline="#4f4f4f", tags=tag)

    def _draw_pill(self, cv, x, y, text, bg="#3d2e20", fg="#f6ecd2", fixed_w=None):
        w = fixed_w if fixed_w is not None else max(80, 16 + len(text) * 11)
        draw_round_rect(cv, x, y, x + w, y + 20, r=8, fill=bg, outline="", tags="hud")
        cv.create_text(x + w / 2, y + 10, text=text, fill=fg,
                       font=(UI_FONT, 7, "bold"), tags="hud")

    def _status_pill(self):
        s = self.sim
        P = PALETTE
        if s.raid:
            r = s.raid
            if r["phase"] == "siege":
                return (f"山匪 {r['count']} 人 · 拆墙中", "#7e2b20")
            return (f"山匪 {r['count']} 人 · 逼近中", "#7e2b20")
        if s.red_active:
            return ("红纸年 · 紧急优惠生效", "#8f3325")
        lvl = max(s.paths[p]["level"] for p in ("grain", "people", "walls"))
        if lvl == 2:
            return ("橙纸预警", "#8f5a22")
        if lvl == 1:
            return ("黄纸预警", "#7d6420")
        if s.next_raid_year is not None:
            return (f"山匪预计{cn_year(s.next_raid_year)}年秋来", "#3d2e20")
        return None

    # ------------------------------ 状态刷新 ------------------------------
    def _refresh_vars(self):
        s = self.sim
        P = PALETTE
        self.era_var.set(f"{s.nation}{cn_year(s.year)}年 · {s.season_name}")
        self.time_var.set(f"第{s.year}年 · {s.season_name} · 第{s.day_of_season}天 {s.clock_str}")
        cap = s.storage_cap()
        rates = s._production_rates()
        prod_active = s._production_rates()
        for k in RES_KEYS:
            v = s.resources.get(k, 0.0)
            self.res_vars[k].set(f"{int(v + 0.5)} / {cap}")
            r = rates.get(k, 0.0)
            self.res_rate_vars[k].set(f"+{r:.2f}/时" if r > 1e-9 else "无产出")
            self.res_val_lbl[k].config(fg=P["accent"] if v >= cap - 0.5 else P["ink"])
        workers = sum(1 for p in s.population if p.get("job"))
        self.pop_title_var.set(f"人口 · 工人 {workers}")
        self.pop_val_var.set(f"{len(s.population)} / {s.housing_capacity()} 床")
        tier_key, icon, name = s.mood_tier()
        self.mood_val_var.set(f"{name} {int(s.satisfaction_score())}")
        self.mood_lbl.config(fg=P["good"] if tier_key == "happy" else
                             (P["ink"] if tier_key == "ok" else P["bad"]))
        photo = self._icon_photo(tier_key, 17)
        if photo is not None:
            self.mood_val_icon.config(image=photo)
        if s.red_active:
            self.raid_lbl_var.set("红纸年")
        elif s.raid:
            self.raid_lbl_var.set(f"山匪 {s.raid['count']} 人")
        else:
            self.raid_lbl_var.set("")

    def _refresh_side(self, force_info=False):
        self._render_info_panel(force=force_info)
        self._style_build_buttons()
        self._update_hint()
        self._update_speed_buttons()
        # 侧栏最近纪事
        s = self.sim
        recent = s.recent_chronicle(7)
        sig = tuple((c.get("year"), c.get("season"), c.get("text")) for c in recent)
        if sig != self._last_log_sig:
            self._last_log_sig = sig
            self.log_text.config(state=tk.NORMAL)
            self.log_text.delete("1.0", tk.END)
            for c in recent:
                self.log_text.insert(tk.END, f"{c['season']}｜{c['text']}\n")
            self.log_text.config(state=tk.DISABLED)

    def _update_speed_buttons(self):
        P = PALETTE
        for sp, btn in self.speed_btns.items():
            if sp == self.speed:
                btn.config(bg=P["gold"], fg=P["ink"], activebackground=P["gold"],
                           activeforeground=P["ink"])
            else:
                btn.config(bg="#544233", fg=P["cream"], activebackground="#6b5744",
                           activeforeground=P["cream"])

    def _set_speed(self, sp):
        if sp not in SPEEDS:
            return
        self.speed = sp
        if sp > 0:
            self._resume_speed = sp
        self._update_speed_buttons()

    # ------------------------------ 主循环 ------------------------------
    def _tick(self):
        if not self._alive:
            return
        try:
            now = time.perf_counter()
            dt = max(0.0, min(0.25, now - self._last))
            self._last = now
            s = self.sim
            if self._mode_flow:
                # 正在选开局模式：不推进时间、不弹队列里的旧弹窗
                self._frame += 1
                self._refresh_vars()
                self._render_map()
                return
            # 弹窗同步：有新弹窗就盖上来
            if s.pending_dialogs:
                top = s.pending_dialogs[0]
                if not self._dialog_open or self._dialog_id != top["id"]:
                    self._close_overlay()
                    self._open_dialog(top)
            else:
                if self._dialog_open:
                    self._close_overlay()
            # 推进时间
            if not self._dialog_open and self.speed > 0 and not s.frozen and not s.game_over:
                s.advance(dt * GAME_HOURS_PER_REAL_SEC * self.speed)
                if s.pending_dialogs:
                    top = s.pending_dialogs[0]
                    if not self._dialog_open or self._dialog_id != top["id"]:
                        self._close_overlay()
                        self._open_dialog(top)
            self._frame += 1
            self._refresh_vars()
            # 正在拖动且已排好下一帧：让节流器接管；没有待执行帧时（拖动停止/状态异常）照常刷新，避免卡住
            if self._pan_render_job is None:
                self._render_map()
            if self._frame % 3 == 0:
                self._refresh_side()
            if now - self._last_autosave > AUTOSAVE_REAL_SECONDS:
                s.save()
                self._last_autosave = now
        except Exception:
            traceback.print_exc()
        finally:
            if self._alive:
                try:
                    self._job = self.win.after(50, self._tick)
                except Exception:
                    self._alive = False

    # ------------------------------ 键盘 / 关闭 ------------------------------
    def _on_key(self, ev):
        try:
            if isinstance(self.win.focus_get(), (tk.Entry, tk.Text)):
                if not isinstance(self.win.focus_get(), tk.Text) or self.win.focus_get() is not self.log_text:
                    return
        except Exception:
            pass
        ch = (ev.char or "").lower()
        if self._mode_flow:
            if ev.keysym == "Escape" and self._mode_flow.get("cancelable"):
                self._cancel_mode_select()
            elif ch == "1":
                self._pick_start_mode("scratch")
            elif ch == "2":
                self._pick_start_mode("ruins")
            return
        if self._dialog_open:
            if ev.keysym == "Escape" and not self.sim.game_over:
                # 决策/预警/年会都必须点选项，不允许 Esc 关掉；这里只清建造模式
                self.build_mode = None
            return
        pan_step = 74.0
        if ev.keysym in ("Left", "a", "A"):
            self._move_camera_keys(-pan_step, 0.0)
            return
        if ev.keysym in ("Right", "d", "D"):
            self._move_camera_keys(pan_step, 0.0)
            return
        if ev.keysym in ("Up", "w", "W"):
            self._move_camera_keys(0.0, -pan_step)
            return
        if ev.keysym in ("Down", "s", "S"):
            self._move_camera_keys(0.0, pan_step)
            return
        if ev.keysym == "Home":
            self._center_camera_home()
            self._render_map()
            return
        if ev.keysym == "Escape":
            if self.build_mode:
                self._cancel_build_mode()
            elif self.selected_key:
                self.selected_key = None
                self._render_info_panel(force=True)
        elif ch == " ":
            if self.speed > 0:
                self._resume_speed = self.speed
                self._set_speed(0)
            else:
                self._set_speed(self._resume_speed or 1)
        elif ch == "1":
            self._set_speed(1)
        elif ch == "2":
            self._set_speed(2)
        elif ch == "4":
            self._set_speed(4)
        elif ch == "0":
            self._set_speed(0)

    def _on_destroy(self, ev):
        if ev.widget is self.win:
            self._alive = False
            self._cancel_pan_render()
            if self._job:
                try:
                    self.win.after_cancel(self._job)
                except Exception:
                    pass

    def _close(self):
        if not self._alive:
            return
        self._alive = False
        self._cancel_pan_render()
        try:
            if self._job:
                self.win.after_cancel(self._job)
        except Exception:
            pass
        flow = self._mode_flow
        if not (flow and not flow.get("save_on_close", True)):
            try:
                self.sim.save()
            except Exception:
                pass
        try:
            on_close = getattr(self.win, "_on_close", None)
            if on_close:
                on_close()
            else:
                self.win.destroy()
        except Exception:
            pass

    # ------------------------------ 弹窗 ------------------------------
    def _close_overlay(self):
        if self._overlay is not None:
            try:
                self._overlay.destroy()
            except Exception:
                pass
        self._overlay = None
        self._dialog_open = False
        self._dialog_id = None
        self._nation_entry = None

    # ------------------------------ 开局模式选择 ------------------------------
    def _open_mode_select(self, flow):
        """在 body 上盖一层开局模式选择：从零开始 / 旧村残骸。"""
        P = PALETTE
        flow = dict(flow or {})
        flow.setdefault("kind", "startup")
        flow.setdefault("cancelable", False)
        flow.setdefault("save_on_close", True)
        flow.setdefault("from_ending", False)
        self._mode_flow = flow
        self._close_overlay()
        self._cancel_pan_render()
        self._panning = False
        self._pan_candidate = None
        self.build_mode = None
        self.selected_key = None
        self._dragging = False
        self._overlay = tk.Frame(self.body, bg="#c7b48c")
        self._overlay.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        card = tk.Frame(self._overlay, bg="#f7efdb", highlightbackground="#7d6546",
                        highlightthickness=2)
        card.place(relx=0.5, rely=0.5, anchor="center")
        inner = tk.Frame(card, bg="#f7efdb")
        inner.pack(padx=26, pady=14)
        top_row = tk.Frame(inner, bg="#f7efdb")
        top_row.pack(fill=tk.X)
        self._icon_label(top_row, "village", "小国寡民 · 选一种开局",
                         font=(HAND_FONT, 20, "bold"), bg="#f7efdb", fg="#3d2e20",
                         size=30, gap=8).pack(side=tk.LEFT)
        if flow.get("cancelable"):
            tk.Button(top_row, text="取消", command=self._cancel_mode_select,
                      font=(UI_FONT, 9, "bold"), bg="#e6d9bd", fg="#5d4a36",
                      activebackground="#d6c6a6", activeforeground="#3d2e20",
                      relief=tk.FLAT, bd=0, padx=10, pady=3, cursor="hand2",
                      highlightthickness=0).pack(side=tk.RIGHT)
        tk.Label(inner, text="一片被云海围住的天地：可以白手起家，也可以收拾旧村残骸；人口壮大，云雾会一块块散开。",
                 font=(UI_FONT, 9), bg="#f7efdb", fg="#6b5744").pack(anchor="w", pady=(2, 4))
        tk.Frame(inner, bg="#c9b88f", height=1).pack(fill=tk.X, pady=(0, 8))
        row = tk.Frame(inner, bg="#f7efdb")
        row.pack()
        details = {
            "scratch": ("初始：木 60 · 石 30 · 粮 50 · 钱 15",
                        "云海中央 9×9 空地，只有一间茅屋和两口人。人口到 4 口，东边先散开一块新地。"),
            "ruins": ("初始：木 46 · 石 26 · 粮 46 · 钱 12",
                      "旧石墙只剩半圈（7×7）：三处断壁、一扇旧城门、一口旧井。村外是云海大世界。"),
        }
        for mode in ("scratch", "ruins"):
            info = GAME_MODES[mode]
            detail = details[mode]
            cardf = tk.Frame(row, bg="#fbf5e6", highlightbackground="#bca77f",
                             highlightthickness=1)
            cardf.pack(side=tk.LEFT, padx=9)
            content = tk.Frame(cardf, bg="#fbf5e6")
            content.pack(padx=12, pady=10)
            pv = tk.Canvas(content, width=250, height=150, bg="#e9dfc6",
                           highlightthickness=0, cursor="hand2")
            pv.pack()
            self._draw_mode_preview(pv, mode)
            hrow = tk.Frame(content, bg="#fbf5e6")
            hrow.pack(fill=tk.X, pady=(8, 0))
            self._icon_label(hrow, info["icon"], info["name"], font=(HAND_FONT, 16, "bold"),
                             bg="#fbf5e6", fg="#3d2e20", size=28, gap=5).pack(side=tk.LEFT)
            tk.Label(content, text=info["desc"], font=(UI_FONT, 8), bg="#fbf5e6",
                     fg="#5d4a36", justify=tk.LEFT, anchor="w",
                     wraplength=238).pack(fill=tk.X, pady=(3, 2))
            tk.Label(content, text=detail[0], font=(UI_FONT, 8, "bold"), bg="#fbf5e6",
                     fg="#8a6420", anchor="w").pack(fill=tk.X)
            tk.Label(content, text=detail[1], font=(UI_FONT, 8), bg="#fbf5e6",
                     fg="#6b5744", justify=tk.LEFT, anchor="w",
                     wraplength=238).pack(fill=tk.X, pady=(1, 6))
            btn = tk.Button(content, text=f"从这里开始 · {info['name']}",
                            font=(UI_FONT, 10, "bold"), bg=P["accent"], fg=P["cream"],
                            activebackground=P["accent_dark"], activeforeground=P["cream"],
                            relief=tk.FLAT, bd=0, padx=10, pady=5, cursor="hand2",
                            highlightthickness=0,
                            command=lambda m=mode: self._pick_start_mode(m))
            btn.pack(fill=tk.X)
            for w in (pv, cardf, content):
                w.bind("<Button-1>", lambda e, m=mode: self._pick_start_mode(m))
                try:
                    w.configure(cursor="hand2")
                except Exception:
                    pass
        foot = "按 1 选「从零开始」，按 2 选「旧村残骸」"
        foot += "，Esc 取消。" if flow.get("cancelable") else "。"
        tk.Label(inner, text=foot, font=(UI_FONT, 8), bg="#f7efdb",
                 fg="#8a7359").pack(pady=(10, 0))

    def _draw_mode_preview(self, cv, mode):
        """模式卡片里的迷你 2.5D 场景插画（外面一圈云海）。"""
        cv.configure(bg="#dfeae7")
        for gx, gy, rx, ry, col in ((26, 25, 23, 11, "#f4f5ec"), (224, 122, 25, 12, "#eef2e9"),
                                    (224, 28, 19, 9, "#f7f6ee"), (20, 122, 23, 11, "#eaf0ea"),
                                    (126, 16, 36, 8, "#edf2eb"), (130, 138, 42, 8, "#e9f0ea")):
            cv.create_oval(gx - rx, gy - ry, gx + rx, gy + ry, fill=col, outline="#cfdedf")
        cx, cy, hw, hh = 124.0, 86.0, 86.0, 40.0
        top = (cx, cy - hh); right = (cx + hw, cy); bottom = (cx, cy + hh); left = (cx - hw, cy)
        cv.create_polygon(left[0], left[1], bottom[0], bottom[1],
                          bottom[0], bottom[1] + 9, left[0], left[1] + 9,
                          fill="#a58a61", outline="#7c6546")
        cv.create_polygon(bottom[0], bottom[1], right[0], right[1],
                          right[0], right[1] + 9, bottom[0], bottom[1] + 9,
                          fill="#8d7350", outline="#685338")
        cv.create_polygon(top[0], top[1], right[0], right[1], bottom[0], bottom[1],
                          left[0], left[1], fill="#cfd693", outline="#aab67a", width=1)
        cv.create_polygon(cx, cy - 24, cx + 54, cy, cx, cy + 24, cx - 54, cy,
                          fill="#e0cfa6", outline="")
        for gx, gy in ((-58, -6), (-46, 12), (56, 8), (44, -14), (-70, 2), (72, -2)):
            cv.create_oval(cx + gx - 2, cy + gy - 1.2, cx + gx + 2, cy + gy + 1.2,
                           fill="#bcc783", outline="")
        if mode == "scratch":
            # 后左的松树
            tx, ty = cx - 44, cy - 15
            cv.create_oval(tx - 9, ty - 2, tx + 9, ty + 4, fill="#b4b685", outline="")
            cv.create_line(tx, ty + 3, tx, ty - 8, fill="#765334", width=2.2)
            for base, tip, w, col in ((0, -14, 10, "#739158"), (-8, -24, 8.5, "#83a264"),
                                      (-15, -33, 7, "#94b271")):
                cv.create_polygon(tx - w, ty + base, tx, ty + tip, tx + w, ty + base,
                                  fill=col, outline="#4b6636")
            # 主屋：茅屋
            hx, hy = cx + 4, cy + 3
            bhw, bhh, bh = 29.0, 14.0, 19.0
            cv.create_polygon(hx, hy - bhh + 4, hx + bhw + 3, hy + 4,
                              hx, hy + bhh + 4, hx - bhw - 3, hy + 4,
                              fill="#c7b58f", outline="")
            T = (hx, hy - bhh); R = (hx + bhw, hy); B = (hx, hy + bhh); L = (hx - bhw, hy)
            Lt = (L[0], L[1] - bh); Bt = (B[0], B[1] - bh)
            Rt = (R[0], R[1] - bh); Tt = (T[0], T[1] - bh)
            cv.create_polygon(L[0], L[1], B[0], B[1], Bt[0], Bt[1], Lt[0], Lt[1],
                              fill="#d8ba8c", outline="#6b5038")
            cv.create_polygon(B[0], B[1], R[0], R[1], Rt[0], Rt[1], Bt[0], Bt[1],
                              fill="#c2a274", outline="#6b5038")
            cv.create_line(B[0], B[1], Bt[0], Bt[1], fill="#8f7355")
            w0 = (L[0] + (B[0] - L[0]) * 0.28, L[1] + (B[1] - L[1]) * 0.28)
            w1 = (L[0] + (B[0] - L[0]) * 0.60, L[1] + (B[1] - L[1]) * 0.60)
            cv.create_polygon(w0[0], w0[1] - 12, w1[0], w1[1] - 12,
                              w1[0], w1[1] - 4.5, w0[0], w0[1] - 4.5,
                              fill="#f8e7b2", outline="#6b4b2f")
            d0 = (B[0] + (R[0] - B[0]) * 0.40, B[1] + (R[1] - B[1]) * 0.40)
            d1 = (B[0] + (R[0] - B[0]) * 0.62, B[1] + (R[1] - B[1]) * 0.62)
            cv.create_polygon(d0[0], d0[1], d0[0], d0[1] - 11.5,
                              d1[0], d1[1] - 11.5, d1[0], d1[1],
                              fill="#4a3020", outline="#2f1d10")
            ehw, ehh, rh = 34.0, 16.5, 15.0
            eL = (hx - ehw, hy - bh); eT = (hx, hy - bh - ehh)
            eR = (hx + ehw, hy - bh); eB = (hx, hy - bh + ehh)
            A = (hx + ehw * 0.36, hy - bh - ehh * 0.36 - rh)
            Bp = (hx - ehw * 0.36, hy - bh + ehh * 0.36 - rh)
            cv.create_polygon(eT[0], eT[1], eR[0], eR[1], A[0], A[1],
                              fill="#c79a52", outline="#7c5a2c")
            cv.create_polygon(eL[0], eL[1], eT[0], eT[1], A[0], A[1], Bp[0], Bp[1],
                              fill="#e2b96b", outline="#7c5a2c")
            cv.create_polygon(eB[0], eB[1], eR[0], eR[1], A[0], A[1], Bp[0], Bp[1],
                              fill="#cf9f55", outline="#7c5a2c")
            cv.create_polygon(eL[0], eL[1], eB[0], eB[1], Bp[0], Bp[1],
                              fill="#b98a45", outline="#7c5a2c")
            cv.create_line(Bp[0], Bp[1], A[0], A[1], fill="#f1d08a", width=2)
            for t in (0.2, 0.45, 0.7, 0.9):
                px = eL[0] + (eB[0] - eL[0]) * t; py = eL[1] + (eB[1] - eL[1]) * t
                cv.create_line(px, py + 1, px - 0.5, py + 4.5, fill="#a6793b")
                qx = eB[0] + (eR[0] - eB[0]) * t; qy = eB[1] + (eR[1] - eB[1]) * t
                cv.create_line(qx, qy + 1, qx + 0.5, qy + 4.5, fill="#9a6f35")
            # 门前原木堆
            for i in range(3):
                ly = cy + 20 - i * 4.2
                cv.create_oval(cx + 46, ly - 2.6, cx + 57, ly + 2.6,
                               fill="#b4854f", outline="#6a4627")
                cv.create_oval(cx + 49, ly - 1.2, cx + 53, ly + 1.2,
                               fill="#d9b183", outline="")
            cv.create_oval(28, 16, 46, 34, fill="#f3ddb0", outline="")
            return
        # 旧村残骸：断墙圈 + 旧城门 + 旧井 + 断壁残基
        BX, BY = cx + 4, cy + 11
        step_x, step_y = 12.5, 6.4
        whw, whh = 12.5, 6.4

        def wall_block(px, py, h, gate=False, rubble=False):
            if rubble:
                cv.create_polygon(px, py - whh, px + whw, py, px, py + whh, px - whw, py,
                                  fill="#cfc7b7", outline="#8d8475")
                for dx, dy, rx, ry in ((-4, 0, 4.4, 2.2), (2, -1, 3.6, 2.0),
                                       (4, 2, 3.0, 1.8)):
                    cv.create_oval(px + dx - rx, py + dy - ry, px + dx + rx, py + dy + ry,
                                   fill="#bbb3a2", outline="#857d6f")
                return
            cv.create_polygon(px + 2.5, py - whh + 3, px + whw + 2.5, py + 3,
                              px + 2.5, py + whh + 3, px - whw + 2.5, py + 3,
                              fill="#c2ba9b", outline="")
            T = (px, py - whh); R = (px + whw, py); B = (px, py + whh); L = (px - whw, py)
            Lt = (L[0], L[1] - h); Bt = (B[0], B[1] - h)
            Rt = (R[0], R[1] - h); Tt = (T[0], T[1] - h)
            cv.create_polygon(L[0], L[1], B[0], B[1], Bt[0], Bt[1], Lt[0], Lt[1],
                              fill="#c9c1b1", outline="#6f685c")
            cv.create_polygon(B[0], B[1], R[0], R[1], Rt[0], Rt[1], Bt[0], Bt[1],
                              fill="#aba393", outline="#6f685c")
            cv.create_polygon(Tt[0], Tt[1], Rt[0], Rt[1], Bt[0], Bt[1], Lt[0], Lt[1],
                              fill="#dad3c4", outline="#6f685c")
            if h >= 8:
                cv.create_line(Lt[0], Lt[1], Bt[0], Bt[1], fill="#8a8377")
                mx = (Lt[0] + Bt[0]) / 2; my = (Lt[1] + Bt[1]) / 2
                cv.create_line(mx, my, mx, my + h, fill="#8a8377")
            if gate:
                dh = h - 3.0
                d0 = (B[0] + (R[0] - B[0]) * 0.36, B[1] + (R[1] - B[1]) * 0.36)
                d1 = (B[0] + (R[0] - B[0]) * 0.70, B[1] + (R[1] - B[1]) * 0.70)
                cv.create_polygon(d0[0], d0[1], d0[0], d0[1] - dh,
                                  d1[0], d1[1] - dh, d1[0], d1[1],
                                  fill="#3a271b", outline="#261810")

        # 旧井（画面中前部）
        wx, wy = BX, BY + 4
        cv.create_oval(wx - 11, wy - 5, wx + 11, wy + 7, fill="#a79f90", outline="#7b7568")
        cv.create_oval(wx - 11, wy - 8, wx + 11, wy + 3, fill="#cbc4b6", outline="#7b7568")
        cv.create_oval(wx - 6, wy - 6, wx + 6, wy + 1, fill="#5b9ab2", outline="#3f7489")
        cv.create_line(wx - 8, wy - 6, wx - 5, wy - 20, fill="#6b4a2f", width=2)
        cv.create_line(wx + 8, wy - 6, wx + 5, wy - 20, fill="#6b4a2f", width=2)
        cv.create_line(wx - 9, wy - 16, wx + 9, wy - 16, fill="#5a3d27", width=2)
        cv.create_polygon(wx - 13, wy - 17, wx, wy - 26, wx + 13, wy - 17,
                          fill="#b96a44", outline="#7c4a2c")
        walls = [
            (0, 0, 17, False, False), (0, 1, 12, False, False),
            (0, 2, 4, False, False), (0, 3, 0, False, True),
            (1, 0, 15, False, False), (1, 3, 11, False, False),
            (2, 0, 0, False, True), (2, 3, 18, True, False),
            (3, 0, 0, False, True), (3, 1, 9, False, False),
            (3, 2, 13, False, False), (3, 3, 0, False, True),
        ]
        walls.sort(key=lambda w: w[0] + w[1])
        for rr, cc, h, gate, rubble in walls:
            px = BX + (cc - rr) * step_x
            py = BY + (cc + rr - 3) * step_y
            wall_block(px, py, h, gate=gate, rubble=rubble)
        # 墙根青苔与前景乱草
        for gx, gy, rr in ((-54, 28, 4.5), (48, 30, 5.0), (-30, 36, 3.6), (58, 12, 3.2)):
            cv.create_oval(cx + gx - rr, cy + gy - rr * 0.55,
                           cx + gx + rr, cy + gy + rr * 0.55,
                           fill="#91a56d", outline="#6f8250")
        cv.create_oval(30, 16, 46, 31, fill="#e8d8b6", outline="")

    def _pick_start_mode(self, mode):
        flow = self._mode_flow
        if not flow:
            return
        if mode not in GAME_MODES:
            mode = "scratch"
        self._mode_flow = None
        if flow.get("kind") == "startup":
            self.sim.new_game(keep_archive=True, push_intro=True, mode=mode)
        else:
            self.sim.restart_after_ending(mode)
        self._close_overlay()
        self.speed = 1
        self._resume_speed = 1
        self.build_mode = None
        self.selected_key = None
        self._dragging = False
        self._mouse_cell = None
        self._last_log_sig = None
        self._info_sig = None
        self._cancel_pan_render()
        self._reset_render_cache()
        self._last_autosave = time.perf_counter()
        self.cam_x = 0.0
        self.cam_y = 0.0
        self._shown_unlocked_rect = tuple(self.sim.unlocked_rect)
        self._pan_candidate = None
        self._panning = False
        self._hud_rects = {}
        nxt = self.sim.next_expansion_info()
        tip = f"开局：{GAME_MODES[mode]['name']}"
        if nxt:
            tip += f" · 人口到 {nxt['threshold']} 口会解锁第一块新地"
        self._flash(tip, True, 4.5)
        self._refresh_vars()
        self._refresh_side(force_info=True)
        self._render_map()
        if self.sim.pending_dialogs:
            self._open_dialog(self.sim.pending_dialogs[0])

    def _cancel_mode_select(self):
        flow = self._mode_flow
        if not flow or not flow.get("cancelable"):
            return
        self._mode_flow = None
        self._close_overlay()
        self._refresh_vars()
        self._refresh_side(force_info=True)
        self._render_map()
        if self.sim.pending_dialogs:
            self._open_dialog(self.sim.pending_dialogs[0])

    def _open_dialog(self, dlg):
        P = PALETTE
        settings = {}
        self._cancel_pan_render()
        self._panning = False
        self._pan_candidate = None
        self._dragging = False
        self._dialog_open = True
        self._dialog_id = dlg["id"]
        self._nation_entry = None
        tone = dlg.get("tone", "parchment")
        card_bg, border, ink = TONE_STYLE.get(tone, TONE_STYLE["parchment"])
        self._overlay = tk.Frame(self.body, bg="#b8a57e")
        self._overlay.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        card = tk.Frame(self._overlay, bg=card_bg, highlightbackground=border,
                        highlightthickness=2)
        card.place(relx=0.5, rely=0.5, anchor="center")
        inner = tk.Frame(card, bg=card_bg)
        inner.pack(fill=tk.BOTH, expand=True, padx=22, pady=14)

        kind = dlg.get("kind")
        title_text = plain_text(dlg.get("title", ""))
        title_font = (HAND_FONT, 20, "bold") if kind in ("ending", "longevity") or tone in ("yellow", "orange", "red") else (UI_FONT, 14, "bold")
        if kind == "raid_decision":
            title_font = (UI_FONT, 15, "bold")
        head_row = tk.Frame(inner, bg=card_bg)
        head_row.pack(fill=tk.X, pady=(0, 4))
        icon_map = {
            "ending": "ruin", "longevity": "scroll", "milestone": "scroll",
            "annual_small": "village", "annual_big": "village",
            "confirm_demolish": "demolish", "raid_decision": "fire",
            "raid_summary": "fire", "offline": "grain",
        }
        icon_key = icon_map.get(kind)
        if icon_key is None:
            raw_title = str(dlg.get("title", ""))
            if "修墙" in raw_title:
                icon_key = "repair"
            elif "红纸" in raw_title or "灭国" in raw_title or "终" in raw_title:
                icon_key = "bad"
            elif "山匪" in raw_title or "斥候" in raw_title:
                icon_key = "fire"
            elif "流民" in raw_title or "村民" in raw_title:
                icon_key = "people"
            elif "粮" in raw_title or "收成" in raw_title:
                icon_key = "grain"
            else:
                icon_key = "scroll"
        photo = self._icon_photo(icon_key, 26 if kind in ("ending", "longevity") else 21)
        if photo is not None:
            tk.Label(head_row, image=photo, bg=card_bg, bd=0, highlightthickness=0).pack(
                side=tk.LEFT, padx=(0, 7), anchor="n")
        title_lbl = tk.Label(head_row, text=title_text, font=title_font, bg=card_bg,
                             fg=("#8f3325" if tone in ("red", "ending") else ink),
                             anchor="w", justify=tk.LEFT, wraplength=500)
        title_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        if kind == "ending":
            stamp = tk.Label(head_row, text="终", font=(HAND_FONT, 20, "bold"), bg=card_bg,
                             fg="#a63d2f", padx=4)
            stamp.pack(side=tk.RIGHT, padx=(8, 0))
        # 分隔线
        tk.Frame(inner, bg=border, height=1).pack(fill=tk.X, pady=(2, 6))
        # 正文
        for line in dlg.get("body", []):
            lbl = tk.Label(inner, text=plain_text(line),
                           font=(HAND_FONT, 12) if kind == "ending" else (UI_FONT, 9),
                           bg=card_bg, fg=ink, justify=tk.LEFT, anchor="w",
                           wraplength=510)
            lbl.pack(fill=tk.X, pady=2)
        # 十年大会：编年史长卷 + 国号输入
        meta = dlg.get("meta") or {}
        if kind == "annual_big":
            chron = meta.get("chronicle") or []
            if chron:
                tk.Label(inner, text="编年史长卷（近十年）", font=(UI_FONT, 8, "bold"),
                         bg=card_bg, fg="#7d6a54", anchor="w").pack(fill=tk.X, pady=(4, 1))
                txt = tk.Text(inner, height=5, bg=P["panel2"], fg=P["ink_soft"],
                              relief=tk.FLAT, bd=0, font=(UI_FONT, 8), wrap=tk.WORD,
                              padx=6, pady=3, highlightthickness=0, cursor="arrow")
                txt.pack(fill=tk.X, pady=(0, 3))
                for c in chron:
                    txt.insert(tk.END, f"{c.get('year')}年{c.get('season')}：{c.get('text')}\n")
                txt.config(state=tk.DISABLED)
            nrow = tk.Frame(inner, bg=card_bg)
            nrow.pack(fill=tk.X, pady=(4, 0))
            tk.Label(nrow, text="国号（最多 4 字）：", font=(UI_FONT, 9, "bold"),
                     bg=card_bg, fg=ink).pack(side=tk.LEFT)
            self._nation_entry = tk.Entry(nrow, width=8, font=(UI_FONT, 10, "bold"),
                                           bg=P["panel"], fg=ink, relief=tk.FLAT,
                                           highlightthickness=1, highlightbackground=border)
            self._nation_entry.insert(0, meta.get("nation") or self.sim.nation)
            self._nation_entry.pack(side=tk.LEFT, padx=(4, 0))
            tk.Label(nrow, text="（选“跳过”则不改国号）", font=(UI_FONT, 7),
                     bg=card_bg, fg="#8a7359").pack(side=tk.LEFT, padx=(6, 0))
        # 选项卡片
        opts = dlg.get("options") or []
        opt_wrap = tk.Frame(inner, bg=card_bg)
        opt_wrap.pack(fill=tk.X, pady=(8, 0))
        opt_icons = {
            "confirm": "demolish", "restart": "sprout", "archive": "scroll",
            "take": "people", "gift": "grain", "guard": "people", "drive": "bad",
            "appease": "grain", "fight": "fire", "endure": "stone_wall",
            "repair": "repair", "skip": "scroll", "广厦": "hut",
            "积谷": "grain", "筑城": "stone_wall", "祭天": "ancestral",
            "大赦": "ok", "赐宴": "grain",
        }
        for opt in opts:
            dis = bool(opt.get("disabled"))
            row_bg = "#d8cbb0" if dis else P["button"]
            row = tk.Frame(opt_wrap, bg=row_bg, highlightbackground=P["line_soft"],
                           highlightthickness=1)
            row.pack(fill=tk.X, pady=3)
            left = tk.Frame(row, bg=row_bg)
            left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10, pady=5)
            lbl1_row = tk.Frame(left, bg=row_bg)
            lbl1_row.pack(fill=tk.X)
            opt_icon = opt_icons.get(opt.get("id")) or opt_icons.get(str(opt.get("label", ""))[:2] if str(opt.get("label", ""))[:2] in opt_icons else "")
            o_photo = self._icon_photo(opt_icon, 16) if opt_icon else None
            if o_photo is not None:
                tk.Label(lbl1_row, image=o_photo, bg=row_bg, bd=0, highlightthickness=0).pack(
                    side=tk.LEFT, padx=(0, 6))
            lbl1 = tk.Label(lbl1_row, text=plain_text(opt.get("label", "")), font=(UI_FONT, 10, "bold"),
                            bg=row_bg, fg=(P["faint"] if dis else ink), anchor="w",
                            justify=tk.LEFT, wraplength=400)
            lbl1.pack(side=tk.LEFT, fill=tk.X, expand=True)
            desc = plain_text(opt.get("desc") or "")
            widgets_to_bind = [row, left, lbl1_row, lbl1]
            if desc:
                lbl2 = tk.Label(left, text=desc, font=(UI_FONT, 8),
                                bg=row_bg, fg=(P["faint"] if dis else "#6b5744"),
                                anchor="w", justify=tk.LEFT, wraplength=400)
                lbl2.pack(fill=tk.X)
                widgets_to_bind.append(lbl2)
            btn = tk.Button(
                row,
                text="不可选" if dis else "选择",
                font=(UI_FONT, 9, "bold"),
                bg=(P["panel2"] if dis else P["accent"]),
                fg=(P["faint"] if dis else P["cream"]),
                activebackground=P["accent_dark"], activeforeground=P["cream"],
                relief=tk.FLAT, bd=0, padx=10, pady=4,
                state=tk.DISABLED if dis else tk.NORMAL,
                cursor="" if dis else "hand2",
                command=lambda oid=opt.get("id"), d=dis: self._choose_dialog(oid, d),
                highlightthickness=0,
            )
            btn.pack(side=tk.RIGHT, padx=8)
            if not dis:
                for w in widgets_to_bind:
                    w.configure(cursor="hand2")
                    w.bind("<Button-1>", lambda e, oid=opt.get("id"): self._choose_dialog(oid, False))
        # 小提示：本弹窗不显示右上角关闭键（必须做选择）
        self._overlay.update_idletasks()
        # 卡片太高时整体缩放一点间距（防极端长文本溢出屏幕）
        try:
            h = card.winfo_reqheight()
            body_h = self.body.winfo_height() or MAP_H
            if h > body_h - 12:
                card.pack_propagate(False)
                card.configure(height=body_h - 12)
        except Exception:
            pass
        self._refresh_vars()
        self._render_map()

    def _choose_dialog(self, opt_id, disabled=False):
        if disabled or not self.sim.pending_dialogs:
            return
        dlg = self.sim.pending_dialogs[0]
        if self._dialog_id != dlg["id"]:
            return
        if dlg.get("kind") == "ending":
            if opt_id == "restart":
                self._open_mode_select({"kind": "ending", "from_ending": True,
                                        "cancelable": True, "save_on_close": True})
            elif opt_id == "archive":
                self._open_archive()
            return
        was_demolish = dlg.get("kind") == "confirm_demolish" and opt_id == "confirm"
        choice = opt_id
        if dlg.get("kind") == "annual_big":
            if opt_id == "skip":
                choice = {"nation": "", "feast": "skip"}
            else:
                nation = ""
                try:
                    nation = self._nation_entry.get().strip() if self._nation_entry else ""
                except Exception:
                    nation = ""
                choice = {"nation": nation, "feast": opt_id}
        if not self.sim.resolve_dialog(dlg["id"], choice):
            return
        self._close_overlay()
        if was_demolish:
            self.selected_key = None
            self._flash("已拆除。", True)
        self._last_autosave = 0.0
        self._refresh_vars()
        self._refresh_side(force_info=True)
        self._render_map()
        # 若还有下一个弹窗，立即显示
        if self.sim.pending_dialogs:
            top = self.sim.pending_dialogs[0]
            if not self._dialog_open or self._dialog_id != top["id"]:
                self._open_dialog(top)

    def _restart_after_ending(self, mode="scratch"):
        self._mode_flow = None
        self._close_overlay()
        self.sim.restart_after_ending(mode)
        self.speed = 1
        self._resume_speed = 1
        self.build_mode = None
        self.selected_key = None
        self._dragging = False
        self._mouse_cell = None
        self._last_log_sig = None
        self._info_sig = None
        self._cancel_pan_render()
        self._reset_render_cache()
        self.cam_x = 0.0
        self.cam_y = 0.0
        self._pan_candidate = None
        self._panning = False
        self._shown_unlocked_rect = tuple(self.sim.unlocked_rect)
        self._hud_rects = {}
        self._last_autosave = time.perf_counter()
        self._refresh_vars()
        self._refresh_side(force_info=True)
        self._render_map()
        if self.sim.pending_dialogs:
            self._open_dialog(self.sim.pending_dialogs[0])

    def _confirm_restart(self):
        if not messagebox.askyesno("重开一局", "确定重开一局吗？\n当前这局的进度会清空，但已经记下的史册会保留。",
                                   parent=self.win):
            return
        ending_open = bool(self.sim.game_over and self.sim.pending_dialogs
                           and self.sim.pending_dialogs[0].get("persistent"))
        self._open_mode_select({"kind": "ending" if ending_open else "restart",
                                "from_ending": ending_open,
                                "cancelable": True, "save_on_close": True})

    # ------------------------------ 二级窗口：史册 / 名册 / 帮助 ------------------------------
    def _make_scroll_window(self, key, title, width=660, height=620):
        win = self._sub_windows.get(key)
        try:
            if win is not None and win.winfo_exists():
                win.lift()
                win.focus_force()
                return win, None
        except Exception:
            pass
        top = tk.Toplevel(self.win)
        top.title(plain_text(title))
        top.configure(bg=PALETTE["panel"])
        top.transient(self.win)
        fit_window(top, width, height, min_w=480, min_h=360)
        box = tk.Frame(top, bg=PALETTE["panel"])
        box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 8))
        txt = tk.Text(box, bg=PALETTE["panel"], fg=PALETTE["ink"], relief=tk.FLAT, bd=0,
                      font=(UI_FONT, 9), wrap=tk.WORD, padx=10, pady=6,
                      highlightthickness=0, spacing1=2, spacing3=2, cursor="arrow")
        sb = tk.Scrollbar(box, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        txt.tag_configure("h1", font=(HAND_FONT, 18, "bold"), foreground=PALETTE["ink"],
                          spacing1=4, spacing3=4)
        txt.tag_configure("h2", font=(UI_FONT, 10, "bold"), foreground=PALETTE["accent"],
                          spacing1=8, spacing3=2)
        txt.tag_configure("b", font=(UI_FONT, 9, "bold"), foreground=PALETTE["ink"])
        txt.tag_configure("dim", font=(UI_FONT, 8), foreground=PALETTE["dim"])
        txt.tag_configure("long", font=(HAND_FONT, 12, "bold"), foreground="#8a6420")
        txt.tag_configure("end", font=(UI_FONT, 9, "bold"), foreground="#8f3325")
        txt.tag_configure("body", font=(UI_FONT, 9), foreground=PALETTE["ink_soft"])
        self._sub_windows[key] = top
        return top, txt

    def _open_archive(self):
        top, txt = self._make_scroll_window("archive", "史册 — 小国寡民", 680, 640)
        if txt is None:
            return
        s = self.sim
        txt.insert(tk.END, "《小国寡民》史册\n", "h1")
        txt.insert(tk.END, "「长」是长乐未央的里程碑，「终」是一局封存；同一局可以既长过，也终过。\n\n", "dim")
        live = not s.game_over
        if live:
            txt.insert(tk.END, f"本期 · {s.nation}{cn_year(s.year)}年\n", "h2")
            txt.insert(tk.END, f"当前：{len(s.population)} 口人，存粮 {int(s.resources['grain'])} 石，铜钱 {int(s.resources['coin'])} 贯，民心{s.mood_tier()[2]}。\n", "body")
            longs = [m for m in s.milestones if m.get("tag") == "长"]
            if longs:
                txt.insert(tk.END, "\n长乐未央\n", "h2")
                for m in longs:
                    txt.insert(tk.END, f"【长】{m['text']}\n", "long")
            txt.insert(tk.END, "\n编年史\n", "h2")
            if not s.chronicle:
                txt.insert(tk.END, "（还没有故事。）\n", "dim")
            for c in s.chronicle:
                txt.insert(tk.END, f"{c['year']}年{c['season']}　{c['text']}\n", "body")
            others = [m for m in s.milestones if m.get("tag") not in ("长",)]
            if others:
                txt.insert(tk.END, "\n里程碑\n", "h2")
                for m in others:
                    txt.insert(tk.END, f"【{m['tag']}】{m['text']}\n", "body")
        # 历代终卷
        if s.archive:
            txt.insert(tk.END, "\n历代终卷\n", "h2")
            for idx, rec in enumerate(reversed(s.archive), 1):
                tag = rec.get("tag", "终")
                is_this = s.game_over and idx == 1
                txt.insert(tk.END, f"【{tag}】{rec.get('title', '终')} · {rec.get('nation', '')}{cn_year(rec.get('year', 1))}年{rec.get('season', '')}，{len(rec.get('chronicle', []))} 条纪事\n", "end")
                txt.insert(tk.END, f"{rec.get('text', '')}\n", "body")
                longs = [m for m in rec.get("milestones", []) if m.get("tag") == "长"]
                for m in longs:
                    txt.insert(tk.END, f"  【长】{m['text']}\n", "long")
                if is_this:
                    txt.insert(tk.END, "  （本局 · 已封存）\n", "dim")
        elif not live:
            txt.insert(tk.END, "\n暂无终卷。\n", "dim")
        if not live and not s.archive:
            txt.insert(tk.END, "还没有留下故事。\n", "dim")
        txt.config(state=tk.DISABLED)

    def _open_villagers(self):
        top, txt = self._make_scroll_window("villagers", "村民名册 — 小国寡民", 620, 560)
        if txt is None:
            return
        s = self.sim
        tier_key, _icon, name = s.mood_tier()
        workers = [p for p in s.population if p.get("job")]
        idle = [p for p in s.population if not p.get("job")]
        txt.insert(tk.END, f"{s.era_str}\n", "h1")
        txt.insert(tk.END, f"人口 {len(s.population)} / 床位 {s.housing_capacity()}；工人 {len(workers)}，闲置 {len(idle)}；"
                           f"民心 {name}（{int(s.satisfaction_score())}/100）。\n", "b")
        r0, r1, c0, c1 = s.unlocked_rect
        land_txt = f"已探明土地 {r1 - r0 + 1}×{c1 - c0 + 1}"
        nxt = s.next_expansion_info()
        if nxt:
            land_txt += f"；下一块云雾会在人口达到 {nxt['threshold']} 口时从{('东','北','西','南')['ENWS'.index(nxt['side'])]}边散开。"
        else:
            land_txt += "；整片 45×45 天地都已探明。"
        txt.insert(tk.END, land_txt + "\n", "body")
        txt.insert(tk.END, f"民兵：健康 {s.healthy_militia()} 人，受伤 {len([u for u in s.injured_militia if u > s.total_hours])} 人（3 人/校场，不占生产；受伤一年归队）。\n\n", "body")
        if not s.population:
            txt.insert(tk.END, "村里一个人也没有。\n", "dim")
        for i, p in enumerate(s.population, 1):
            home = s.building_by_uid(p.get("home"))
            hname = BUILDINGS[home["kind"]]["name"] if home else "露宿"
            htxt = f"{hname} {s.cell_name(home['r'], home['c'])}" if home else "没有住所"
            job = s.building_by_uid(p.get("job")) if p.get("job") else None
            jtxt = f"{BUILDINGS[job['kind']]['name']} {s.cell_name(job['r'], job['c'])}" if job else "闲置"
            txt.insert(tk.END, f"{i:>3}. {p['name']}　住：{htxt}　工：{jtxt}\n", "body")
        txt.config(state=tk.DISABLED)

    def _open_help(self):
        top, txt = self._make_scroll_window("help", "玩法说明 — 小国寡民", 680, 640)
        if txt is None:
            return
        def h2(t): txt.insert(tk.END, t + "\n", "h2")
        def b(t): txt.insert(tk.END, t + "\n", "body")
        txt.insert(tk.END, "《小国寡民》怎么玩\n", "h1")
        h2("一、基本操作")
        b("· 新开局时（首次进入、顶栏「重开」或灭国后「重开」）先选开局模式：「从零开始」是一片空草地和第一间茅屋（木 60 / 石 30 / 粮 50 / 钱 15）；「旧村残骸」接手 7×7 的半圈旧石墙（三处断壁、一扇旧城门、一口旧井）和旧屋基（木 46 / 石 26 / 粮 46 / 钱 12），城墙还没合围，要自己补口子。")
        b("· 下方选建筑，再点地图上的空格子建造；木墙/石墙/城门可在地图上按住左键拖成一条线，逐格排队（每格 4 游戏小时，城门 6 小时）。")
        b("· 排队中的墙在地图上显示进度条和小工；点击它可以取消并全额退款。右键或 Esc 取消当前建造模式。")
        b("· 顶栏：暂停、1× / 2× / 4× 调速；空格暂停/继续，数字键 1/2/4 调速，0 暂停。1× 下 1 天 30 秒，1 季 3 天，1 年 12 天（约 6 分钟）。")
        b("· 云海大世界：整张地图 45×45 格，初始只有村子周围 9×9 土地露在云外；人口达到 4 / 6 / 8 / 10 / 13 / 16 / 20 / 24 / 28 / 32 / 36 / 40 口时，云雾依次向东、北、西、南散开一块新土地（每次约 5 格宽），最多可探明 39×39，最外圈永远留给云海。")
        b("· 看四周：在空地或云海上按住左键拖动，或按方向键 / WASD 平移镜头；地图左上角「回村」立刻回到村子中心，「新地」看向刚解锁的土地（还没解锁时会提示下一块需要多少口人）。右上角显示当前已探明尺寸和下一块所需人口。云雾遮住的格子不能建造或排队城墙。")
        b("· 旧存档会自动搬到 45×45 新世界中心：原来的 20×20 土地完整保留为已解锁区域，村子、城墙、库存、人口、史册都不会丢。")
        b("· 点地图上的建筑可看详情：修墙、集市买卖、查看工人与居住人数。点顶栏「名册」看每个村民的住所和工作。")
        b("· 选中已建成的建筑，面板下方有「拆除这座建筑」：确认后拆掉并腾出格子；普通建筑返还五成建材（城墙按剩余耐久折算），旧村残骸不返还，仓满时多出的回收料会浪费。拆仓库会降低仓储上限、超出库存会散失；拆居所前要确保原住户在其他屋子有空床位；山匪来袭时不能拆。")
        h2("二、资源与建筑")
        b("· 四种资源：木材、石料、粮食、铜钱；初始各自上限 200，每座仓库 +300，超出上限的产出会浪费。")
        b("· 生产建筑需要 1 名工人（有闲置村民会自动上工）。伐木场、采石场、农田、集市、仓库归生产；居所、公共、防御各有用处。")
        b("· 春天农田 +50%，秋天 +100%；夏天暑热满意度 -1、水井效果翻倍；冬寒口粮翻倍、满意度 -1，祠堂可把口粮压到 1.5 倍。")
        b("· 初始 2 口人住满 2 张床。建居所腾出空床，民心尚可时每天会添丁；没有空床就不会来人。")
        b("· 城墙要首尾连成一圈才算「合围」：城内格子会泛黄受保护，城外生产建筑被山匪抢时会有损失（有城门只亏 25% 当季产出，无城门亏 50%）。")
        h2("三、山匪")
        b("· 第 4 年预警、第 5 年秋第一次来袭（有望楼提前两年预警，且山匪从离望楼最远的边缘绕来）；之后前期隔年、第 11 年起每年，最多 6 人。")
        b("· 山匪走到墙边/村口会自动暂停并弹决策卡：送粮求和（首次 20 粮；正式送粮每次让贪心值 +25%）、迎战（每座校场提供 3 名民兵，不占生产；每名民兵抵消 1 名山匪）、或硬扛。")
        b("· 大赦/送粮打发会提高「好感值」，让下次索粮变少；贪心值与好感值是两个独立计数，不合并成一个好感度。")
        b("· 每年来袭前，山匪最多新学 1 种适应（木墙多→火把 ×2；石墙/城门多→攻城锤 ×2.5；有望楼→绕路；校场不在适应列表），最多同时生效 3 种；来袭前冬季会在编年史和斥候回报里预告。")
        b("· 山匪不杀人、不占村、不毁普通建筑；拆墙、抢粮、抢钱，抢够就走。")
        b("· 无墙进村：只抢 40% 存粮和 15% 铜钱，至少留 10 粮；不计「城破」。不建墙也能活，只是慢。")
        b("· 有墙但被拆开并进村得手才算一次「城破」；城门优先被攻。")
        b("· 每次战斗结算卡可一键修墙：修满全部受损墙只花建造成本的 30%（向上取整到整数资源）。")
        h2("四、三条灭国路径（从第 4 年开始检查）")
        b("· 粮尽：年末存粮为 0 且当年净收支 < 0。第 1 坏年→黄纸（满意度 -1）；第 2 坏年→橙纸（满意度 -2、额外流失 2 人，最低留 1 口）；第 3 年年初红纸 + 紧急优惠，年底仍坏年则灭国；存粮 > 0 或当年净收支 ≥ 0 则清零。")
        b("· 人散：人口连续下降且低于历史峰值 60%。预警同上；人口持平或回升都会打断连续下降并清零。空置居所过半只做辅助提示，不单独触发。")
        b("· 城破：连续 3 次有墙被攻破并得手。第 1 次→黄纸；第 2 次→橙纸 + 额外流失 2 人；下一年年初红纸 + 紧急优惠，下一次山匪来袭是最终考验：守住、求和成功或一整年未被攻破就清零；红纸期间再被攻破则灭国。")
        b("· 红纸年紧急优惠：集市铜钱换粮 1.5 倍；流民来投概率翻倍（甚至必来），收留不扣满意度、口粮消耗减半、按空床收留；送粮求和成本减半、山匪必答应且贪心不涨；民兵战力 +50%。多条路径同时红时优惠只一份、不叠加；任一红纸路径失败即灭国。")
        b("· 灭国后弹出结局卡，可「重开」或「翻看史册」；史册标「终」并封存本局。每 50 年弹「长乐未央」卡片，史册标「长」，弹卡后继续玩——同一局可以既「长」过，也「终」过。")
        h2("五、年会与随机事件")
        b("· 每年 30% 概率触发随机事件（丰收年、旱年、流民来投、商队路过、祠堂显灵、孩童晚归、山匪探子）；选择和结果都会记进编年史。")
        b("· 每 5 年小会：可定「广厦 / 积谷 / 筑城」五年目标或跳过；达成得永久增益（人口增长 +25% / 冬寒不再翻倍 / 山匪拆墙速度减半）。")
        b("· 每 10 年大会：编年史长卷、定国号（最多 4 字）、大典三选一（祭天：满意度 +3 持续一年；大赦：受伤民兵归队且山匪好感 +1；赐宴：耗粮 30，来年人口增长更旺），都可跳过。")
        h2("六、存档与离线")
        b("· 每 8 秒自动存档，关窗也会保存。读档时按离线时长累计四种资源产出（最多 8 小时，不超仓储上限），不扣口粮、不推进年份/季节、不触发山匪和人口事件。")
        b("· 存档位置：MiniOS/data/xiaoguo_save.json。点顶栏「重开」会清空当前局，但保留已封存的史册终卷。")
        txt.config(state=tk.DISABLED)


def open_xiaoguo(main_app):
    return XiaoguoGame(main_app)