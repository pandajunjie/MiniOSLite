# -*- coding: utf-8 -*-
"""《小国寡民》—— MiniOS Lite 内置休闲建造国家类小游戏。

纯逻辑（VillageSim）与 Tkinter 界面（XiaoguoGame）分层：
  * 20×20 俯视格子地图，2D 手绘羊皮纸风；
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
import time
import traceback
from collections import deque
from pathlib import Path

import tkinter as tk
from tkinter import messagebox

from minios_ui import UI_FONT, fit_window, draw_round_rect, shade, mix


APP_TITLE = "小国寡民"
SAVE_VERSION = 1

# ------------------------------ 时间尺度 ------------------------------
# 1× 下：1 天 = 30 秒，1 季 = 3 天，1 年 = 12 天 ≈ 6 分钟；4× 时 1 年 ≈ 1.5 分钟
GRID = 20
CELL = 28
MAP_PX = GRID * CELL          # 560 × 560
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
RES_ICONS = {"wood": "🪵", "stone": "🪨", "grain": "🌾", "coin": "🪙"}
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
RAID_FIRST_YEAR = 5
RAID_START_MIN = 10
LONGEVITY_STEP = 50
WALL_KINDS = ("wood_wall", "stone_wall", "gate")
BARRICADE_KINDS = ("wood_wall", "stone_wall", "gate")
ADAPT_NAMES = {"fire": "火把", "ram": "攻城锤", "detour": "绕路"}
ADAPT_ICONS = {"fire": "🔥", "ram": "🪵", "detour": "🌀"}
RAID_DIRECTIONS = ("东边", "南边", "西边", "北边")

# ------------------------------ 建筑定义 ------------------------------
# 数值说明：
#   * 木墙 4木/100HP、石墙 6石/240HP、城门 4木+4石/160HP、望楼 6木+4石/80HP、校场 8木+6石+10钱/120HP
#   * 普通山匪一次来袭拆墙预算约 25 耐久（木墙约 4 次，石墙约 9~10 次）
#   * 满意度内部按 0~100 计分，文案里的“满意度 +1”折算成 +5 分
BUILDINGS = {
    # —— 居所 ——
    "hut": {
        "name": "茅屋", "icon": "🛖", "category": "居所", "cost": {"wood": 8},
        "cap": 2, "mood_doc": 0, "desc": "木架茅顶的小屋，能住 2 口人。",
        "tip": "人口增长需要空床位。",
    },
    "wood_house": {
        "name": "木屋", "icon": "🏠", "category": "居所", "cost": {"wood": 14, "stone": 6},
        "cap": 4, "mood_doc": 1, "desc": "能住 4 口人，满意度 +1。",
        "tip": "比茅屋宽敞，住得也踏实。",
    },
    "brick_house": {
        "name": "砖房", "icon": "🏡", "category": "居所", "cost": {"stone": 12, "coin": 8},
        "cap": 6, "mood_doc": 2, "desc": "能住 6 口人，满意度 +2。",
        "tip": "冬暖夏凉，是村里最体面的屋子。",
    },
    # —— 生产 ——
    "lumber": {
        "name": "伐木场", "icon": "🪵", "category": "生产", "cost": {"wood": 10},
        "output": "wood", "rate": 0.16, "jobs": 1,
        "desc": "每小时产木材，春天 +50%。需要 1 名工人。",
        "tip": "靠近林子，砍伐晾晒都在这里。",
    },
    "quarry": {
        "name": "采石场", "icon": "⛏️", "category": "生产", "cost": {"wood": 8, "stone": 6},
        "output": "stone", "rate": 0.11, "jobs": 1,
        "desc": "每小时产石料。需要 1 名工人。",
        "tip": "凿石砌墙，全靠这一处。",
    },
    "farm": {
        "name": "农田", "icon": "🌾", "category": "生产", "cost": {"wood": 6},
        "output": "grain", "rate": 0.14, "jobs": 1,
        "desc": "每小时产粮食。春耕 +50%，秋收 +100%。需要 1 名工人。",
        "tip": "放在城里受保护，放在城外要多留个心眼。",
    },
    "market": {
        "name": "集市", "icon": "🏪", "category": "生产", "cost": {"wood": 12, "coin": 8},
        "output": "coin", "rate": 0.08, "jobs": 1,
        "desc": "每小时产铜钱。建成后可粮钱互市。需要 1 名工人。",
        "tip": "红纸年铜钱换粮比率 1.5 倍。",
    },
    "warehouse": {
        "name": "仓库", "icon": "📦", "category": "生产", "cost": {"wood": 8, "stone": 4},
        "cap_bonus": WAREHOUSE_CAP_BONUS,
        "desc": "四种资源上限各 +300（初始各 200）。",
        "tip": "产出超出上限的部分会被浪费。",
    },
    # —— 公共 ——
    "well": {
        "name": "水井", "icon": "💧", "category": "公共", "cost": {"stone": 10},
        "mood_doc": WELL_MOOD_DOC,
        "desc": "满意度 +1。暑热时水井效果翻倍，旱年减灾。",
        "tip": "一口井，半个村子的闲话都在这里。",
    },
    "school": {
        "name": "学堂", "icon": "📚", "category": "公共", "cost": {"wood": 12, "coin": 8},
        "mood_doc": 1,
        "desc": "满意度 +1，人口增长概率提高。",
        "tip": "先生敲着戒尺，窗里传出念书声。",
    },
    "stage": {
        "name": "戏台", "icon": "🎭", "category": "公共", "cost": {"wood": 16, "coin": 12},
        "mood_doc": 2,
        "desc": "满意度 +2。每年开春全村落座看一场戏。",
        "tip": "台子一搭，四乡八里都听得见锣鼓。",
    },
    "ancestral": {
        "name": "祠堂", "icon": "🏯", "category": "公共", "cost": {"stone": 12, "coin": 10},
        "mood_doc": 1,
        "desc": "满意度 +1。冬寒口粮只增至 1.5 倍；被抢时粮食铜钱损失 -25%。",
        "tip": "香火不断，村里人心里就有底。",
    },
    # —— 防御 ——
    "wood_wall": {
        "name": "木墙", "icon": "🪵", "category": "防御", "cost": {"wood": 4},
        "hp": 100, "wall": True, "barrier": True, "build_hours": 4,
        "desc": "HP 100，占 1 格。可拖拽成线逐格建造；山匪火把对它 ×2。",
        "tip": "省木料，撑不了几回。",
    },
    "stone_wall": {
        "name": "石墙", "icon": "🧱", "category": "防御", "cost": {"stone": 6},
        "hp": 240, "wall": True, "barrier": True, "build_hours": 4,
        "desc": "HP 240，占 1 格。可拖拽成线逐格建造；山匪攻城锤对它 ×2.5。",
        "tip": "贵是贵些，能多顶几回。",
    },
    "gate": {
        "name": "城门", "icon": "🚪", "category": "防御", "cost": {"wood": 4, "stone": 4},
        "hp": 160, "wall": True, "barrier": True, "build_hours": 6,
        "desc": "HP 160，建在城墙上。山匪优先攻城门；有城门时城外损失从 50% 降到 25%。",
        "tip": "一扇门，护住半个村子的收成。",
    },
    "watchtower": {
        "name": "望楼", "icon": "🗼", "category": "防御", "cost": {"wood": 6, "stone": 4},
        "hp": 80,
        "desc": "HP 80。山匪预警从提前 1 年变 2 年；山匪会绕到离望楼最远的山边。",
        "tip": "登高望远，山那边的动静看得清楚。",
    },
    "school_yard": {
        "name": "校场", "icon": "🏹", "category": "防御", "cost": {"wood": 8, "stone": 6, "coin": 10},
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
    "harvest": "🌦 丰收年",
    "drought": "☀ 旱年",
    "migrants": "🚶 流民来投",
    "caravan": "🐫 商队路过",
    "blessing": "🕯 祠堂显灵",
    "child": "🌙 孩童晚归",
    "scout": "👀 山匪探子",
}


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
                            lines.append(f"{RES_ICONS[k]} {RES_NAMES[k]} +{int(g)}")
                    if lines:
                        lines.append("（离线最多累计 8 小时，且不会超过仓库上限；不扣口粮、不推进年份、不触发山匪。）")
                        self._push_dialog("info", "🌾 离线收成", lines, tone="parchment",
                                          options=[{"id": "ok", "label": "收下"}])
                return
        self.new_game(keep_archive=False, push_intro=push_intro)

    # ------------------------- 初始状态 / 存档 -------------------------
    def _init_defaults(self):
        self.version = SAVE_VERSION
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

    def new_game(self, keep_archive=True, push_intro=True):
        archive = [dict(r) for r in self.archive] if keep_archive else []
        self._init_defaults()
        self.archive = archive
        self._inside_cache = None
        # 初始：王二、李婶和村里第一间茅屋
        hut = self._make_building("hut", 10, 10)
        self.next_raid_year = RAID_FIRST_YEAR
        self.injured_militia = []
        for nm in ("王二", "李婶"):
            self.population.append({"name": nm, "home": hut["uid"], "job": None})
        self._assign_jobs()
        self.peak_pop = len(self.population)
        self.pop_year_start = len(self.population)
        self._log(f"{self.nation}{cn_year(self.year)}年，春。王二和李婶在村中搭起第一间茅屋，算是落了脚。",
                  tag="开篇")
        if push_intro:
            self._unlock_milestone("first_hut")
        self.frozen = bool(self.pending_dialogs)

    def _load_state(self, data):
        self._init_defaults()
        transient = {"version"}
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
        self._inside_cache = None
        self.frozen = bool(self.pending_dialogs) or bool(self.game_over)

    def to_dict(self):
        skip = {"rng", "save_path", "now_func", "_inside_cache", "last_offline_gain"}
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

    def restart_after_ending(self):
        arc = [dict(r) for r in self.archive]
        self._init_defaults()
        self.archive = arc
        self.new_game(keep_archive=True, push_intro=True)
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
        if self.building_at(r, c) is not None:
            return False, "这格已经盖了房子。"
        if self.queued_at(r, c) is not None:
            return False, "这格已经排了墙。"
        if not self.can_afford(info["cost"]):
            return False, f"建造{info['name']}需要 {cost_text(info['cost'])}，仓里不够。"
        self._pay(info["cost"])
        self._make_building(kind, r, c)
        self._on_building_completed(kind, r, c)
        return True, f"{info['icon']} {info['name']}建好了。"

    def queue_wall(self, r, c, kind):
        info = BUILDINGS.get(kind)
        if not info or not info.get("wall"):
            return False, "这不是城墙建筑。"
        if not in_grid(r, c):
            return False, "这里出了地图边界。"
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
            self._push_dialog("longevity", "✦ 长乐未央", [text], tone="parchment",
                              options=[{"id": "ok", "label": "继续走下去"}],
                              meta={"years": self.year})
        else:
            self._push_dialog("milestone", f"📜 {title}", [text], tone="parchment",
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
            return "happy", "😊", "欢喜"
        if s >= MOOD_TIER_OK:
            return "ok", "🙂", "尚可"
        return "bad", "😟", "不满"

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
                {"id": "restart", "label": "🔄 重开", "desc": "新开一局，从第一年开始"},
                {"id": "archive", "label": "📜 翻看史册", "desc": "这一局的编年史和里程碑都在里面"},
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
            self._push_dialog("info", "📣 山匪预警", lines, tone="parchment",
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
            self._push_dialog("info", "🔭 斥候回报", lines, tone="ink",
                              options=[{"id": "ok", "label": "记下了"}])
            self._log(f"【匪讯】山匪学会了新适应：{ADAPT_NAMES[new]}。{desc}", tag="匪讯")

    def _pick_spawn_and_path(self):
        towers = [(b["r"], b["c"]) for b in self.buildings.values() if b["kind"] == "watchtower"]
        far = None
        if towers:
            avg_r = sum(r for r, _ in towers) / len(towers)
            avg_c = sum(c for _, c in towers) / len(towers)
            far = max(towers, key=lambda p: abs(p[0] - avg_r) + abs(p[1] - avg_c))
        # 四个方向的边缘中点 + 随机偏移 ±4
        off = self.rng.randint(-4, 4)
        candidates = [
            (0, max(1, min(GRID - 2, 10 + off))),
            (GRID - 1, max(1, min(GRID - 2, 10 - off))),
            (max(1, min(GRID - 2, 10 - off)), 0),
            (max(1, min(GRID - 2, 10 + off)), GRID - 1),
        ]
        if far is None:
            spawn = self.rng.choice(candidates)
        else:
            # 到离望楼群最远的望楼取曼哈顿距离最大的边缘点
            best_d = max(abs(p[0] - far[0]) + abs(p[1] - far[1]) for p in candidates)
            spawn = self.rng.choice([p for p in candidates
                                     if abs(p[0] - far[0]) + abs(p[1] - far[1]) == best_d])
        center = (10, 10)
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
                d = abs(b["r"] - 10) + abs(b["c"] - 10)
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
        tool_txt = "、".join(f"{i}{ADAPT_NAMES[a]}" for i, a in zip(tools, [x for x in ("fire", "ram", "detour")
                                                                             if (x == "fire" and r.get("target_kind") == "wood_wall") or
                                                                             (x == "ram" and r.get("target_kind") in ("stone_wall", "gate")) or x == "detour"])) or "无特殊工具"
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
            {"id": "appease", "label": f"🌾 送粮求和（{demand} 粮）",
             "desc": "山匪立刻离开，不拆墙。" + ("（贪心不涨）" if red else "（贪心 +25%）"),
             "disabled": not self.can_afford({"grain": demand})},
            {"id": "fight", "label": f"⚔ 迎战（民兵 {militia} 人）" if militia else "⚔ 迎战（没有民兵）",
             "desc": "自动结算：民兵抵消同数山匪；若没全灭，剩下的继续拆墙。民兵受伤一年后恢复。",
             "disabled": militia <= 0},
            {"id": "endure", "label": "🛡 不送，硬扛",
             "desc": "山匪开始拆墙；拆开后进村抢 40% 存粮和 15% 铜钱（至少留 10 粮）。", "disabled": False},
        ]
        self._push_dialog("raid_decision", "⚔ 山匪已到墙边！", lines, tone="red" if red else "parchment",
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
            lines.append(f"💥 {target_name}被拆开了！山匪涌进村里。")
            outer_losses = self._apply_outer_losses()
            losses = self._apply_inside_loot()
        elif outcome == "no_wall_loot":
            lines.append("山匪没有遇到像样的墙，直接进了村。")
            losses = self._apply_inside_loot()
        elif outcome == "held_outer_loot":
            lines.append(f"🧱 {target_name}撑住了，山匪没拆开，抢了城外就退走了。")
            outer_losses = self._apply_outer_losses()
        elif outcome == "repelled":
            lines.append("⚔ 山匪被打退了，村里没有损失。")
        elif outcome == "appeased":
            lines.append("🌾 山匪收了粮，转身回山了。")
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
                {"id": "repair", "label": f"🧱 一键修墙（{cost_text(rcost)}）",
                 "desc": "把受损的墙一次性修满。", "disabled": not can},
                {"id": "later", "label": "稍后再说", "desc": "墙上还带着伤，下次来袭前可以再修。", "disabled": False},
            ]
        else:
            options = [{"id": "ok", "label": "知道了", "desc": ""}]
        title_map = {
            "breach": "💥 墙被拆开了",
            "no_wall_loot": "🪙 山匪进村抢了一回",
            "held_outer_loot": "🧱 城墙守住了",
            "repelled": "⚔ 山匪退却",
            "appeased": "🌾 山匪收了粮",
        }
        # 先弹战报，再弹黄纸/橙纸/灭国卡（顺序对玩家更顺）
        self._push_dialog("raid_summary", title_map.get(outcome, "⚔ 山匪退去"), lines,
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
                self._push_dialog("info", "🧱 修墙", [msg], tone="parchment",
                                  options=[{"id": "ok", "label": "知道了"}])

    def _resolve_warning(self, dlg, choice):
        pass

    def _resolve_info(self, dlg, choice):
        pass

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
            f"⏳ {y - 5}年 → {y}年：人口{'+' if d_pop >= 0 else ''}{d_pop} 口，居所{'+' if d_house >= 0 else ''}{d_house} 座。",
            f"眼下国中 {cur['pop']} 口人，居所 {cur['houses']} 座，城墙 {cur['walls']} 格；存粮 {cur['grain']} 石，铜钱 {cur['coin']} 贯。",
            f"民心：{cur['mood']}。",
            "可选一个五年目标（不选也行，跳过即可）：",
        ]
        options = [
            {"id": "广厦", "label": "🏠 广厦", "desc": "五年内居所数量翻倍。达成：之后人口增长概率 +25%。"},
            {"id": "积谷", "label": "🌾 积谷", "desc": "五年内存粮达到现在的两倍。达成：冬寒不再消耗双倍口粮。"},
            {"id": "筑城", "label": "🧱 筑城", "desc": "五年内让城墙首尾合围。达成：山匪拆墙速度减半。"},
            {"id": "skip", "label": "暂不设目标", "desc": "这五年先自由经营。", "disabled": False},
        ]
        self.meeting_ref = {"year": y, "pop": cur["pop"], "houses": cur["houses"]}
        self._push_dialog("annual_small", f"🏛 {y}年 · 五年小会", lines, tone="ink",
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
            {"id": "祭天", "label": "🕯 祭天", "desc": "告慰天地，祈福一年：满意度 +3（持续一年）。"},
            {"id": "大赦", "label": "🕊 大赦", "desc": "释放劳役、抚恤伤者：所有受伤民兵立刻康复；山匪好感提升，下次索粮少 15%。"},
            {"id": "赐宴", "label": "🍚 赐宴", "desc": "办一场全村宴（耗粮 30）：来年人口增长概率提高，直到下一年。"},
            {"id": "skip", "label": "跳过", "desc": "不办大典，国号暂不更改。", "disabled": False},
        ]
        if cur["grain"] < 30:
            options[2]["disabled"] = True
        self._push_dialog("annual_big", f"🏛 {y}年 · 十年大会", lines, tone="ink",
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
        title = RANDOM_EVENT_TITLES.get(ev, "🌦 村中见闻")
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
                    {"id": "take", "label": f"🚶 收留（按空床收 {min(10, free)} 人）",
                     "desc": "红纸年：不扣满意度，口粮只算一半；只收到有空床为止。",
                     "disabled": free <= 0},
                    {"id": "gift", "label": "🌾 送粮打发（50 粮）", "desc": "山匪好感 +1，下次索粮少 15%。",
                     "disabled": self.resources.get("grain", 0.0) < 50},
                    {"id": "refuse", "label": "关门不纳", "desc": "不扣人，也不添麻烦。", "disabled": False},
                ]
            else:
                lines = [
                    f"一伙流民逃到村口，约 {free} 人能住下。",
                    "收留：按空床收留，最多 10 人；满意度 -1（持续一年）。送粮打发：耗粮 50，山匪好感 +1。",
                ]
                options = [
                    {"id": "take", "label": f"🚶 收留（最多收 {min(10, free)} 人）",
                     "desc": "按空床收留；满意度 -1（持续一年）。", "disabled": free <= 0},
                    {"id": "gift", "label": "🌾 送粮打发（50 粮）", "desc": "山匪好感 +1，下次索粮少 15%。",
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
                {"id": "guard", "label": "🕯 加强看管", "desc": "以后不让小孩单独乱跑。满意度 -1（一年），之后不再触发孩童事件。", "disabled": False},
                {"id": "ignore", "label": "算了，孩子没事就好", "desc": "不多追究。", "disabled": False},
            ]
        elif ev == "scout":
            ny = self.next_raid_year
            lines = [
                "村口来了个卖山货的外乡人，说话带着山那边的口音，眼睛却一直往粮仓瞟。",
                f"他走后，村里人才想起来：可能是山匪探子。（下次山匪：{self.nation}{cn_year(ny) if ny else '—'}年）",
            ]
            options = [
                {"id": "drive", "label": "👊 把人赶走", "desc": "山匪会恼，下次来袭提前一年。", "disabled": False},
                {"id": "gift", "label": "🌾 塞点粮打发（30 粮）", "desc": "探子回去说好话，下次来袭推迟一年。",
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


WINDOW_W = 948
WINDOW_H = 690
SIDE_W = 360
INFO_H = 148
HAND_FONT = "楷体"

# 2.5D 斜 45° 等距投影：格子 (r,c) 的中心 = (OX + (c-r)*HW, OY + (c+r)*HH)
# 20×20 的整张地图呈菱形，宽 40*HW=540、高 40*HH=460，底下再加一层地形厚度。
ISO_OX = 280.0
ISO_OY = 80.0
ISO_HW = 13.5
ISO_HH = 11.5
ISO_SLAB = 12.0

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

# 2.5D 建筑体块：h=墙体高度(px)，roof_h=屋顶高度(px)，样式 none=平顶、hip=攒尖屋顶、plot=田地
ISO_STYLE = {
    "hut": {"h": 10, "roof_h": 9, "style": "hip", "wall": "#dac59a", "roof": "#b6854b"},
    "wood_house": {"h": 16, "roof_h": 11, "style": "hip", "wall": "#d2b183", "roof": "#8e5a3c"},
    "brick_house": {"h": 20, "roof_h": 12, "style": "hip", "wall": "#d8ccba", "roof": "#7b4b41"},
    "lumber": {"h": 12, "roof_h": 8, "style": "hip", "wall": "#c49b6b", "roof": "#7c5636"},
    "quarry": {"h": 9, "roof_h": 0, "style": "quarry", "wall": "#b4ada1", "roof": "#c2bcb0"},
    "farm": {"h": 3, "roof_h": 0, "style": "plot", "wall": "#c9ad5d", "roof": "#d8bd66"},
    "market": {"h": 12, "roof_h": 8, "style": "hip", "wall": "#e0cda6", "roof": "#b95a40"},
    "warehouse": {"h": 16, "roof_h": 7, "style": "hip", "wall": "#c8ae85", "roof": "#806b51"},
    "well": {"h": 7, "roof_h": 0, "style": "well", "wall": "#b8b1a4", "roof": "#7fb2c4"},
    "school": {"h": 16, "roof_h": 10, "style": "hip", "wall": "#ddcfae", "roof": "#6f808a"},
    "stage": {"h": 10, "roof_h": 8, "style": "hip", "wall": "#b98255", "roof": "#9b3c32"},
    "ancestral": {"h": 16, "roof_h": 11, "style": "hip", "wall": "#cebea5", "roof": "#5e6e5b"},
    "wood_wall": {"h": 17, "roof_h": 0, "style": "wall", "wall": "#bd8c55", "roof": "#cd9d64"},
    "stone_wall": {"h": 21, "roof_h": 0, "style": "wall", "wall": "#a49f95", "roof": "#b8b3a9"},
    "gate": {"h": 23, "roof_h": 8, "style": "gate", "wall": "#9a7755", "roof": "#6d4b35"},
    "watchtower": {"h": 40, "roof_h": 11, "style": "hipslim", "wall": "#b08453", "roof": "#6c4b31"},
    "school_yard": {"h": 4, "roof_h": 0, "style": "plot", "wall": "#c2a678", "roof": "#b0905f"},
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
        self.win.title(f"🏘 {APP_TITLE}")
        self.win.configure(bg=PALETTE["bg"])
        fit_window(self.win, WINDOW_W, WINDOW_H, min_w=WINDOW_W, min_h=660)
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
        self._info_sig = None
        self._last_log_sig = None
        self._flash_msg = ""
        self._flash_ok = True
        self._flash_until = 0.0
        self._sub_windows = {}
        self._layer_tag = "dyn"
        self._drawn_decor_sig = None
        self._drawn_struct_sig = None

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
        tk.Label(left, text="🏘 小国寡民", font=(UI_FONT, 12, "bold"),
                 bg=P["ink"], fg=P["cream"]).pack(side=tk.LEFT)
        tk.Label(left, textvariable=self.era_var, font=(HAND_FONT, 12, "bold"),
                 bg=P["ink"], fg="#e8ca86").pack(side=tk.LEFT, padx=(10, 0))

        right = tk.Frame(head, bg=P["ink"])
        right.pack(side=tk.RIGHT, padx=(0, 8))
        tk.Label(right, textvariable=self.time_var, font=(UI_FONT, 9, "bold"),
                 bg=P["ink"], fg=P["cream"]).pack(side=tk.LEFT, padx=(0, 8))
        self.speed_btns = {}
        for sp, label in ((0, "⏸"), (1, "1×"), (2, "2×"), (4, "4×")):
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
            tk.Label(top_row, text=f"{RES_ICONS[k]} {RES_NAMES[k]}", font=(UI_FONT, 8, "bold"),
                     bg=P["panel2"], fg=P["ink_soft"]).pack(side=tk.LEFT)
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
        tk.Label(pop_card, textvariable=self.pop_title_var, font=(UI_FONT, 8, "bold"),
                 bg=P["panel2"], fg=P["ink_soft"], anchor="w").pack(fill=tk.X, padx=6, pady=(2, 0))
        pop_lbl = tk.Label(pop_card, textvariable=self.pop_val_var, font=(UI_FONT, 11, "bold"),
                           bg=P["panel2"], fg=P["ink"], anchor="w")
        pop_lbl.pack(fill=tk.X, padx=6, pady=(0, 2))
        # 民心卡
        mood_card = tk.Frame(bar, bg=P["panel2"], highlightbackground=P["line_soft"],
                             highlightthickness=1)
        mood_card.grid(row=0, column=5, sticky="nsew", padx=3, pady=2)
        tk.Label(mood_card, text="🙂 民心", font=(UI_FONT, 8, "bold"),
                 bg=P["panel2"], fg=P["ink_soft"], anchor="w").pack(fill=tk.X, padx=6, pady=(2, 0))
        self.mood_lbl = tk.Label(mood_card, textvariable=self.mood_val_var, font=(UI_FONT, 11, "bold"),
                                 bg=P["panel2"], fg=P["ink"], anchor="w")
        self.mood_lbl.pack(fill=tk.X, padx=6, pady=(0, 2))
        bar.grid_columnconfigure(4, weight=1, uniform="popmood")
        bar.grid_columnconfigure(5, weight=1, uniform="popmood")
        for w in (pop_card, pop_lbl, mood_card, self.mood_lbl):
            w.bind("<Button-1>", lambda e: self._open_villagers())
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass

        # 主体：地图 + 侧栏
        self.body = tk.Frame(self.win, bg=P["bg"])
        self.body.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        self.cv = tk.Canvas(self.body, width=MAP_PX, height=MAP_PX, bg="#e2d5b3",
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
        tk.Label(log_head, text="📜 村中纪事", font=(UI_FONT, 8, "bold"),
                 bg=P["bg"], fg=P["ink_soft"]).pack(side=tk.LEFT)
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

    # ------------------------------ 2.5D 等距投影工具 / 地图静态底图 ------------------------------
    def _iso_center(self, r, c):
        return (ISO_OX + (c - r) * ISO_HW, ISO_OY + (c + r) * ISO_HH)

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

    def _draw_map_base(self):
        P = PALETTE
        cv = self.cv
        cv.delete("all")
        # 底景：暖色桌面 + 地图底座投影
        cv.create_oval(ISO_OX - 262, ISO_OY + 64, ISO_OX + 262, ISO_OY + 512,
                       fill="#d3c5a1", outline="", tags="base")
        G = GRID - 1
        top = (ISO_OX, ISO_OY - ISO_HH)
        right = (ISO_OX + (G + 1) * ISO_HW, ISO_OY + G * ISO_HH)
        bottom = (ISO_OX, ISO_OY + (2 * G + 1) * ISO_HH)
        left = (ISO_OX - (G + 1) * ISO_HW, ISO_OY + G * ISO_HH)
        T = ISO_SLAB
        # 整块地形板的厚度（左前侧面亮、右前侧面暗），一上来就有“立体沙盘”的感觉
        cv.create_polygon(self._iso_poly([left, bottom, (bottom[0], bottom[1] + T), (left[0], left[1] + T)]),
                          fill="#8d7957", outline="#6f5d42", width=1, tags="base")
        cv.create_polygon(self._iso_poly([bottom, right, (right[0], right[1] + T), (bottom[0], bottom[1] + T)]),
                          fill="#766246", outline="#5d4c35", width=1, tags="base")
        # 土层线
        for dy, col_l, col_r in ((4.5, "#a18b66", "#8a7352"), (8.5, "#9a835f", "#83704f")):
            cv.create_line(left[0], left[1] + dy, bottom[0], bottom[1] + dy, fill=col_l, width=1, tags="base")
            cv.create_line(bottom[0], bottom[1] + dy, right[0], right[1] + dy, fill=col_r, width=1, tags="base")
        # 菱形地格
        for r in range(GRID):
            for c in range(GRID):
                cx, cy = self._iso_center(r, c)
                edge = (r in (0, GRID - 1) or c in (0, GRID - 1))
                dist = max(abs(r - 10), abs(c - 10))
                if edge:
                    fill = "#bab583" if (r + c) % 2 == 0 else "#b3ae7d"
                elif dist <= 2:
                    fill = "#ddcca9" if (r + c) % 2 == 0 else "#d6c4a0"
                elif dist == 3:
                    fill = "#d3cb9d" if (r + c) % 2 == 0 else "#cdc596"
                else:
                    fill = "#d0d09b" if (r + c) % 2 == 0 else "#c9c994"
                pts = self._iso_diamond(r, c)
                cv.create_polygon(self._iso_poly(pts), fill=fill, outline="#b3aa7e", width=1, tags="base")
                # 零星草叶 / 小石子
                if not edge and dist > 3 and (r * 7 + c * 13) % 9 == 0:
                    gx = cx - 4 + ((r * 5 + c * 3) % 8)
                    gy = cy + 1 + ((r * 3 + c * 7) % 4)
                    cv.create_line(gx, gy + 3, gx - 2, gy, fill="#a6a873", tags="base")
                    cv.create_line(gx, gy + 3, gx + 1, gy - 1, fill="#a6a873", tags="base")
                    cv.create_line(gx + 3, gy + 3, gx + 4, gy + 1, fill="#a6a873", tags="base")
        # 地图外沿描一圈深色，强调整块沙盘
        cv.create_polygon(self._iso_poly([top, right, bottom, left]),
                          fill="", outline="#9b8b66", width=1, tags="base")

    # ------------------------------ 鼠标命中（屏幕 → 2.5D 地格） ------------------------------
    def _cell_from_screen(self, x, y):
        a = (x - ISO_OX) / ISO_HW
        b = (y - ISO_OY) / ISO_HH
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
        hw = ISO_HW * (0.55 if st["style"] == "hipslim" else 0.82)
        top_y = cy - st["h"] - st.get("roof_h", 0) - ISO_HH * 0.45
        # 竖直的棱柱投影（近似）：从屋顶到基座菱形下沿
        if abs(x - cx) > hw:
            return False
        if y < top_y or y > cy + ISO_HH * 0.6:
            return False
        # 底部菱形区域精确判断；上方屋顶区域按矩形判断
        if y > cy - ISO_HH * 0.4:
            return abs(x - cx) / hw + abs(y - cy) / (ISO_HH * 0.82) <= 1.0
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
            text = f"{info['icon']} {info['name']}\n{cost_text(info['cost'])}"
            btn = tk.Button(self.build_grid, text=text, command=lambda k=kind: self._select_build(k),
                            font=(UI_FONT, 9), justify=tk.LEFT, anchor="w",
                            relief=tk.FLAT, bd=0, highlightthickness=2,
                            highlightbackground=PALETTE["panel"], padx=6, pady=3,
                            height=2, cursor="hand2")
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
        if self.build_mode:
            cell = self._event_cell(ev)
        else:
            cell = self._pick_cell(ev.x, ev.y)
        if cell is None:
            return
        r, c = cell
        self._mouse_cell = cell
        if self.build_mode:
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
        key = cell_key(r, c)
        if self.sim.building_at(r, c) is not None or self.sim.queued_at(r, c) is not None:
            self.selected_key = key
        else:
            self.selected_key = None
        self._render_info_panel(force=True)

    def _paint_wall_cell(self, r, c):
        if not self.build_mode:
            return False
        ok, msg = self.sim.queue_wall(r, c, self.build_mode)
        if not ok:
            self._flash(msg, False, 2.2)
            return False
        return True

    def _on_map_drag(self, ev):
        if not self._dragging or self._dialog_open or not self.build_mode:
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

    def _on_map_right(self, ev):
        if self._dialog_open:
            return
        if self.build_mode:
            self._cancel_build_mode()
        elif self.selected_key:
            self.selected_key = None
            self._render_info_panel(force=True)

    def _on_map_motion(self, ev):
        self._mouse_cell = self._event_cell(ev)

    def _on_map_leave(self, ev):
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
               s.goal.get("type") if s.goal else None)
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
            tk.Label(row, text=f"{icon} {name}", font=(UI_FONT, 11, "bold"),
                     bg=panel, fg=P["ink"]).pack(side=tk.LEFT)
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
            for label, cmd, enabled, tip in buttons:
                btn = tk.Button(row, text=label, command=cmd, font=(UI_FONT, 8, "bold"),
                                bg=P["accent"] if enabled else P["panel2"],
                                fg=P["cream"] if enabled else P["faint"],
                                activebackground=P["accent_dark"], activeforeground=P["cream"],
                                relief=tk.FLAT, bd=0, padx=8, pady=3,
                                cursor="hand2" if enabled else "",
                                state=tk.NORMAL if enabled else tk.DISABLED,
                                highlightthickness=0)
                btn.pack(side=tk.LEFT, padx=(0, 5))
                if not enabled:
                    tip_lbl = tk.Label(row, text=tip, font=(UI_FONT, 7), bg=panel, fg=P["faint"])
                    tip_lbl.pack(side=tk.LEFT)
            return row

        if self.build_mode:
            info = BUILDINGS[self.build_mode]
            afford = s.can_afford(info["cost"])
            title(info["icon"], info["name"], info["category"])
            text(cost_text(info["cost"]) + ("　✅ 资源足够" if afford else "　⚠ 资源不足"),
                 fg=P["good"] if afford else P["accent"], font=(UI_FONT, 9, "bold"))
            text(info["desc"])
            text(info["tip"], fg=P["dim"])
            if info.get("wall"):
                text("按住左键拖成线排队；松手结束。右键/Esc 取消。", fg=P["blue"])
            else:
                text("左键点地图空格即建；右键/Esc 取消。", fg=P["blue"])
            return

        if sel and queued is not None:
            info = BUILDINGS[queued["kind"]]
            title(info["icon"], info["name"], "排队建造中")
            text(f"位置：{s.cell_name(queued['r'], queued['c'])}")
            text(f"工期：每格 {queued['hours_total']:g} 游戏小时，按排队顺序施工。进度见地图上的小工。")
            button_row([("取消排队并退全款", self._cancel_selected_queue, True, "")])
            return

        if sel and b is not None:
            info = BUILDINGS[b["kind"]]
            kind = b["kind"]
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
                button_row([(f"🔧 修好这面墙", self._repair_selected, afford,
                             f"还差一点：{cost_text(cost)}")])
            elif kind in WALL_KINDS:
                text("完好无损。" if b["hp"] >= b["max_hp"] - 1e-6 else "已经拆毁，需要修补。",
                     fg=P["good"] if b["hp"] >= b["max_hp"] - 1e-6 else P["bad"])
                if b["hp"] <= 1e-6:
                    cost = s.repair_cost_for(b)
                    afford = s.can_afford(cost)
                    button_row([("🔧 重砌这面墙", self._repair_selected, afford, cost_text(cost))])
            elif kind == "market":
                rate = s.trade_rate()
                text(f"今日牌价：1 铜钱 = {rate} 粮" + ("（红纸年 1.5 倍）" if s.red_active else ""),
                     fg=P["blue"], font=(UI_FONT, 8, "bold"))
                can_buy = s.resources.get("coin", 0.0) >= 10 and s.resources.get("grain", 0.0) < s.storage_cap() - 1e-6
                can_sell = s.resources.get("grain", 0.0) >= 40
                button_row([
                    ("🪙 花 10 钱买粮", lambda: self._do_trade("buy", 10), can_buy, "缺钱或粮仓已满"),
                    ("🌾 卖 40 石粮", lambda: self._do_trade("sell", 40), can_sell, "粮不够 40 石"),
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
            return

        # 默认：村子概况
        tier_key, tier_icon, tier_name = s.mood_tier()
        title("🏘", s.era_str)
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
            text(f"🔴 红纸年（{names}）：紧急优惠生效中。", fg=P["accent"], font=(UI_FONT, 8, "bold"))
        elif s.goal:
            text(f"五年目标：{s.goal['type']}（{s.goal['deadline']}年结算）。", fg=P["ink_soft"])
        text("点地图上的建筑看详情；下方选建筑后点空地建造。", fg=P["dim"], font=(UI_FONT, 7))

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

    def _do_trade(self, mode, amount):
        if mode == "buy":
            ok, msg = self.sim.trade_grain(amount)
        else:
            ok, msg = self.sim.trade_coin(amount)
        self._flash(msg, ok)
        self._render_info_panel(force=True)

    # ------------------------------ 地图动态渲染（2.5D） ------------------------------
    def _redraw_decor_layer(self, decor_sig, inside, queued_keys):
        cv = self.cv
        s = self.sim
        self._layer_tag = "decor"
        cv.delete("decor")
        if not s.game_over:
            for r in range(GRID):
                for c in range(GRID):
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
        # 城内格子铺一层暖金色，像被城墙罩住一样
        for key in inside:
            r, c = key_cell(key)
            pts = self._iso_diamond(r, c, scale=0.94)
            cv.create_polygon(self._iso_poly(pts), fill="#f1dc9f", stipple="gray25",
                              outline="", tags="struct")
        items = [(it["r"] + it["c"], 1, "queued", it) for it in s.wall_queue]
        for key, b in s.buildings.items():
            items.append((b["r"] + b["c"], 0, "building", b))
        # 画家算法：r+c 越大越靠前，后画的盖住先画的
        items.sort(key=lambda it: (it[0], it[1]))
        for depth, order, typ, payload in items:
            if typ == "queued":
                self._draw_queued_wall(cv, payload)
            else:
                self._draw_building(cv, payload)
        self._drawn_struct_sig = struct_sig

    def _render_map(self):
        cv = self.cv
        s = self.sim
        P = PALETTE
        cv.delete("dyn")
        if self._dialog_open:
            self._layer_tag = "dyn"
            return
        inside = s.inside_set
        queued_keys = {cell_key(it["r"], it["c"]) for it in s.wall_queue}
        # 1) 装饰层 / 建筑层只在布局或状态变化时重绘；静止时缓存住，不每帧重画
        decor_sig = (tuple(sorted(s.buildings.keys())), tuple(sorted(queued_keys)))
        if decor_sig != self._drawn_decor_sig:
            self._redraw_decor_layer(decor_sig, inside, queued_keys)
        worker_flags = tuple(sorted(
            b["uid"] for b in s.buildings.values()
            if BUILDINGS[b["kind"]].get("jobs")
            and any(p.get("job") == b["uid"] for p in s.population)))
        struct_sig = (
            tuple(sorted((k, b["kind"], int(round(b["hp"] * 2.0)), b["uid"]) for k, b in s.buildings.items())),
            tuple(sorted(cell_key(it["r"], it["c"]) + ":" + it["kind"] for it in s.wall_queue)),
            tuple(sorted(inside)), worker_flags,
        )
        if struct_sig != self._drawn_struct_sig:
            self._redraw_struct_layer(inside, struct_sig)
        # 2) 每帧重绘的动态层：排队进度、施工小人、山匪、拆墙条、建造预览、选中框、角标
        self._layer_tag = "dyn"
        for item in s.wall_queue:
            if item.get("hours_total", 0) > 0:
                cx, cy = self._iso_center(item["r"], item["c"])
                tt_y = cy - ISO_HH * 0.72 - 12.0
                prog = max(0.0, min(1.0, 1.0 - item["hours_left"] / item["hours_total"]))
                self._draw_bar(cv, cx - 10, tt_y - 16, 20, 3.0, prog, P["accent"], tags="dyn")
        if s.wall_queue:
            item = s.wall_queue[0]
            frac = max(0.0, min(1.0, 1.0 - item["hours_left"] / max(0.01, item["hours_total"])))
            x0, y0 = self._iso_center(10, 10)
            x1, y1 = self._iso_center(item["r"], item["c"])
            f = min(1.0, frac * 1.35)
            px = x0 + (x1 - x0) * f
            py = y0 + (y1 - y0) * f - 3
            cv.create_text(px, py, text="🚶", font=("Segoe UI Emoji", 12), tags="dyn")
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
        if inside:
            txt = f"⛨ 城墙内 {len(inside)} 格 · 受保护"
            self._draw_pill(cv, 8, MAP_PX - 26, txt, bg="#3d5a3a", fg=P["cream"])
        pill = self._status_pill()
        if pill:
            txt, bg = pill
            w = max(120, 14 + len(txt) * 11)
            self._draw_pill(cv, MAP_PX - 8 - w, MAP_PX - 26, txt, bg=bg, fg=P["cream"], fixed_w=w)

    def _decor_kind(self, r, c, inside):
        dist = max(abs(r - 10), abs(c - 10))
        if dist <= 3 or cell_key(r, c) in inside:
            return None
        h = (r * 37 + c * 19 + 11) % 29
        if h in (0, 1):
            return "pine"
        if h in (3, 4):
            return "bush"
        if h == 6:
            return "rock"
        return None

    def _draw_decor(self, cv, r, c, kind):
        cx, cy = self._iso_center(r, c)
        # 落在地上的小影子
        cv.create_oval(cx - 5, cy - 0.5, cx + 5, cy + 3.5, fill="#6f6043",
                       stipple="gray50", outline="", tags=self._layer_tag)
        if kind == "rock":
            cv.create_polygon(self._iso_poly([
                (cx - 5, cy + 1), (cx - 3.5, cy - 4), (cx + 1.5, cy - 5.5),
                (cx + 5, cy - 0.5), (cx + 2.5, cy + 3), (cx - 2, cy + 3)]),
                fill="#a8a294", outline="#7e786c", width=1, tags=self._layer_tag)
            cv.create_line(cx - 3, cy - 3, cx + 1, cy - 1, fill="#c3bdaf", tags=self._layer_tag)
        elif kind == "bush":
            for dx, dy, rr in ((-3, 0, 4), (2.5, 0.2, 4), (0, -2.4, 4.6)):
                cv.create_oval(cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr * 0.8,
                               fill="#8ca35f", outline="#637a41", tags=self._layer_tag)
            cv.create_oval(cx - 2.5, cy - 5.5, cx + 1, cy - 2.5, fill="#a4b878",
                           outline="", tags=self._layer_tag)
        else:  # 松树
            cv.create_rectangle(cx - 1.2, cy - 3, cx + 1.2, cy + 1.5, fill="#7c5a39",
                                outline="#5a3f26", tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([(cx - 7, cy - 2), (cx, cy - 13), (cx + 7, cy - 2)]),
                              fill="#6d8a4d", outline="#4f6a38", width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([(cx - 6, cy - 7), (cx, cy - 17), (cx + 6, cy - 7)]),
                              fill="#7f9c5b", outline="#4f6a38", width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([(cx - 4.5, cy - 12), (cx, cy - 21), (cx + 4.5, cy - 12)]),
                              fill="#92ae6b", outline="#55713c", width=1, tags=self._layer_tag)

    def _draw_queued_wall(self, cv, item):
        cx, cy = self._iso_center(item["r"], item["c"])
        P = PALETTE
        pts = self._iso_diamond(item["r"], item["c"], scale=0.92)
        cv.create_polygon(self._iso_poly(pts), fill="#f4e7c9", stipple="gray50",
                          outline=P["accent"], dash=(3, 2), width=1, tags=self._layer_tag)
        hw, hh = ISO_HW * 0.72, ISO_HH * 0.72
        h = 12.0
        T = (cx, cy - hh); R = (cx + hw, cy); B = (cx, cy + hh); L = (cx - hw, cy)
        Lt = (L[0], L[1] - h); Bt = (B[0], B[1] - h); Rt = (R[0], R[1] - h); Tt = (T[0], T[1] - h)
        cv.create_polygon(self._iso_poly([Lt, Bt, Rt, Tt]), fill="#eadcbd",
                          outline="#b49a72", width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#ddcdab",
                          outline=P["accent"], dash=(2, 2), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#c7b28c",
                          outline=P["accent"], dash=(2, 2), width=1, tags=self._layer_tag)
        info = BUILDINGS[item["kind"]]
        cv.create_text(cx, Tt[1] - 6, text=info["icon"], font=("Segoe UI Emoji", 10),
                       tags=self._layer_tag)

    def _draw_build_preview(self, cv):
        s = self.sim
        r, c = self._mouse_cell
        info = BUILDINGS[self.build_mode]
        P = PALETTE
        pts = self._iso_diamond(r, c, scale=0.97)
        valid = (in_grid(r, c) and s.building_at(r, c) is None
                 and s.queued_at(r, c) is None and s.can_afford(info["cost"]))
        if not valid:
            cv.create_polygon(self._iso_poly(pts), fill="#e8b3a6", stipple="gray50",
                              outline=P["accent"], width=2, dash=(4, 2), tags=self._layer_tag)
            cv.create_line(pts[0][0], pts[0][1], pts[2][0], pts[2][1],
                           fill=P["accent"], width=2, tags=self._layer_tag)
            cv.create_line(pts[3][0], pts[3][1], pts[1][0], pts[1][1],
                           fill=P["accent"], width=2, tags=self._layer_tag)
            return
        cv.create_polygon(self._iso_poly(pts), fill="#fbf2dc", stipple="gray50",
                          outline="#3d7a3d", width=2, tags=self._layer_tag)
        st = ISO_STYLE[self.build_mode]
        cx, cy = self._iso_center(r, c)
        hw, hh = ISO_HW * 0.72, ISO_HH * 0.72
        h = max(7.0, float(st["h"]))
        T = (cx, cy - hh); R = (cx + hw, cy); B = (cx, cy + hh); L = (cx - hw, cy)
        Lt = (L[0], L[1] - h); Bt = (B[0], B[1] - h); Rt = (R[0], R[1] - h); Tt = (T[0], T[1] - h)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill="#f2e6c8", stipple="gray50",
                          outline="#3d7a3d", dash=(3, 2), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill="#dfd0ae", stipple="gray50",
                          outline="#3d7a3d", dash=(3, 2), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill="#f7eed7", stipple="gray50",
                          outline="#3d7a3d", dash=(3, 2), width=1, tags=self._layer_tag)
        top_y = Tt[1] - st.get("roof_h", 0) - 7
        cv.create_text(cx, max(10.0, top_y), text=info["icon"], font=("Segoe UI Emoji", 12),
                       tags=self._layer_tag)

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

        tool_txt = "".join(ADAPT_ICONS.get(a, "") for a in s.adaptations
                           if (a == "detour") or (a == "fire" and r.get("target_kind") == "wood_wall")
                           or (a == "ram" and r.get("target_kind") in ("stone_wall", "gate")))
        out = []
        if r["phase"] in ("walking", "arrived", "deciding"):
            for idx, bd in enumerate(r["bandits"]):
                rr, cc = pos_at(bd.get("prog", 0.0))
                px = ISO_OX + (cc - rr) * ISO_HW + ((idx % 2) * 7.0) - 3.5
                py = ISO_OY + (cc + rr) * ISO_HH + ((idx // 2) * 3.0) - 1.0
                px = max(10.0, min(MAP_PX - 10.0, px))
                py = max(24.0, min(MAP_PX - 14.0, py))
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
                tr, tc = 10, 10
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
                px = max(10.0, min(MAP_PX - 10.0, px))
                py = max(24.0, min(MAP_PX - 14.0, py))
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
        cv.create_text(info["cx"], y - 8, text="🪓 拆墙", font=(UI_FONT, 7, "bold"),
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

    def _draw_shadow(self, cv, r, c, scale=0.86, dx=3.0, dy=3.5):
        pts = self._iso_diamond(r, c, scale=scale)
        pts = [(x + dx, y + dy) for x, y in pts]
        cv.create_polygon(self._iso_poly(pts), fill="#6f6043", stipple="gray50",
                          outline="", tags=self._layer_tag)

    def _draw_building(self, cv, b):
        P = PALETTE
        kind = b["kind"]
        info = BUILDINGS[kind]
        st = ISO_STYLE.get(kind) or {"h": 12, "roof_h": 6, "style": "hip",
                                     "wall": "#d5c4a1", "roof": "#8a6a4f"}
        cx, cy = self._iso_center(b["r"], b["c"])
        if kind in WALL_KINDS:
            self._draw_wall_block(cv, b, cx, cy, st)
            return
        style = st["style"]
        wall = st["wall"]; roof = st["roof"]; h = float(st["h"]); rh = float(st.get("roof_h", 0))
        if style == "plot":
            # 农田 / 校场：一块低矮的土台，顶面画垄沟或靶柱
            self._draw_shadow(cv, b["r"], b["c"], scale=0.82, dx=2.0, dy=2.5)
            hw, hh = ISO_HW * 0.8, ISO_HH * 0.8
            T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, max(3.0, h))
            cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=wall,
                              outline=shade(wall, -40), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -20),
                              outline=shade(wall, -40), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill=roof,
                              outline=shade(roof, -30), width=1, tags=self._layer_tag)
            if kind == "farm":
                for t in (0.3, 0.5, 0.7):
                    x1 = Lt[0] + (Bt[0] - Lt[0]) * t; y1 = Lt[1] + (Bt[1] - Lt[1]) * t
                    x2 = Tt[0] + (Rt[0] - Tt[0]) * t; y2 = Tt[1] + (Rt[1] - Tt[1]) * t
                    cv.create_line(x1, y1, x2, y2, fill="#a8873a", width=1, tags=self._layer_tag)
                for t in (0.36, 0.58):
                    x1 = Tt[0] + (Lt[0] - Tt[0]) * t; y1 = Tt[1] + (Lt[1] - Tt[1]) * t
                    x2 = Rt[0] + (Bt[0] - Rt[0]) * t; y2 = Rt[1] + (Bt[1] - Rt[1]) * t
                    cv.create_line(x1, y1, x2, y2, fill="#8e9a4d", width=1, tags=self._layer_tag)
            else:  # school_yard：三根靶柱 + 小红旗
                for fx, fy in ((cx - 6, cy - 1), (cx, cy - 5), (cx + 6, cy - 1)):
                    cv.create_line(fx, fy, fx, fy - 10, fill="#6b4b2f", width=1.5, tags=self._layer_tag)
                    cv.create_polygon(self._iso_poly([(fx, fy - 10), (fx + 4.5, fy - 8), (fx, fy - 6)]),
                                      fill="#a63d2f", outline="", tags=self._layer_tag)
            return
        # 普通建筑：地面影子 → 两面墙 → 屋顶
        self._draw_shadow(cv, b["r"], b["c"], scale=0.86, dx=3.0, dy=3.5)
        narrow = (style == "hipslim")
        hw = ISO_HW * (0.55 if narrow else 0.82)
        hh = ISO_HH * (0.55 if narrow else 0.82)
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, h)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=wall,
                          outline=shade(wall, -48), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -24),
                          outline=shade(wall, -48), width=1, tags=self._layer_tag)
        # 左面小窗
        lx = (L[0] + B[0]) / 2.0; ly = (L[1] + B[1]) / 2.0 - h * 0.52
        cv.create_polygon(self._iso_poly([(lx - 1.7, ly - 0.7), (lx - 1.7, ly - 1.9),
                                          (lx + 1.7, ly - 0.8), (lx + 1.7, ly + 0.4)]),
                          fill="#f6e7b8", outline="#6b4b2f", width=1, tags=self._layer_tag)
        # 右面小门（望楼不开门）
        if not narrow:
            mx = (B[0] + R[0]) / 2.0; my = (B[1] + R[1]) / 2.0
            dw = 2.4; dh = max(4.5, min(9.0, h * 0.55))
            cv.create_polygon(self._iso_poly([(mx - dw, my), (mx - dw, my - dh), (mx, my - dh - 1.2),
                                              (mx + dw, my - dh), (mx + dw, my)]),
                              fill="#5b3e28", outline="#3c2818", width=1, tags=self._layer_tag)
        if style == "well":
            wi = 0.48
            wd = [(cx, cy - h - hh * wi), (cx + hw * wi, cy - h),
                  (cx, cy - h + hh * wi), (cx - hw * wi, cy - h)]
            cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill=roof,
                              outline=shade(roof, -35), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly(wd), fill="#6fa7bd", outline="#e9dfc8",
                              width=1.2, tags=self._layer_tag)
            top_icon_y = Tt[1] - 7
        elif style in ("none", "quarry"):
            cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill=roof,
                              outline=shade(roof, -35), width=1, tags=self._layer_tag)
            if kind == "quarry":
                for bx, by, rr in ((cx - 4, cy - h - 1, 3.2), (cx + 2, cy - h - 2, 4.0),
                                   (cx + 6, cy - h + 1, 2.4)):
                    cv.create_polygon(self._iso_poly([
                        (bx - rr, by), (bx - rr * 0.4, by - rr), (bx + rr * 0.6, by - rr * 0.7),
                        (bx + rr, by + rr * 0.2), (bx, by + rr * 0.7)]),
                        fill="#beb8ac", outline="#807a6f", width=1, tags=self._layer_tag)
            top_icon_y = Tt[1] - 6
        else:
            apex = (cx, cy - h - max(1.0, rh) - hh * 0.25)
            cv.create_polygon(self._iso_poly([Lt, Tt, apex]), fill=shade(roof, 18),
                              outline=shade(roof, -42), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([Tt, Rt, apex]), fill=shade(roof, 6),
                              outline=shade(roof, -42), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([Lt, Bt, apex]), fill=roof,
                              outline=shade(roof, -48), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([Bt, Rt, apex]), fill=shade(roof, -26),
                              outline=shade(roof, -48), width=1, tags=self._layer_tag)
            cv.create_line(apex[0], apex[1], Bt[0], Bt[1], fill=shade(roof, 22), tags=self._layer_tag)
            top_icon_y = apex[1] - 6
        if info.get("jobs"):
            worker = any(p.get("job") == b["uid"] for p in self.sim.population)
            if not worker:
                cv.create_oval(cx + hw * 0.7 - 3, cy - h - 3, cx + hw * 0.7 + 3, cy - h + 3,
                               fill="#d58a3a", outline="#7d4a1c", width=1, tags=self._layer_tag)

    def _draw_wall_block(self, cv, b, cx, cy, st):
        P = PALETTE
        kind = b["kind"]
        h = float(st["h"])
        hw, hh = ISO_HW * 0.88, ISO_HH * 0.88
        self._draw_shadow(cv, b["r"], b["c"], scale=0.9, dx=2.5, dy=3.0)
        if b["hp"] <= 1e-6:
            pts = self._iso_diamond(b["r"], b["c"], scale=0.86)
            cv.create_polygon(self._iso_poly(pts), fill="#b9b0a0", outline="#7d7568",
                              dash=(2, 2), width=1, tags=self._layer_tag)
            for dx, dy, rr in ((-5, 1, 3.2), (1, -2, 4.0), (5, 2, 2.8)):
                cv.create_polygon(self._iso_poly([
                    (cx + dx - rr, cy + dy), (cx + dx - rr * 0.3, cy + dy - rr),
                    (cx + dx + rr * 0.7, cy + dy - rr * 0.6), (cx + dx + rr, cy + dy + rr * 0.2),
                    (cx + dx, cy + dy + rr * 0.6)]),
                    fill="#c0b7a6", outline="#80776a", width=1, tags=self._layer_tag)
            self._draw_bar(cv, cx - 11, cy - 12, 22, 3.2, 0.0, "hp", tags=self._layer_tag)
            return
        wall = st["wall"]; roof = st["roof"]
        T, R, B, L, Tt, Rt, Bt, Lt = self._iso_box_faces(cx, cy, hw, hh, h)
        cv.create_polygon(self._iso_poly([L, B, Bt, Lt]), fill=wall,
                          outline=shade(wall, -45), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([B, R, Rt, Bt]), fill=shade(wall, -22),
                          outline=shade(wall, -45), width=1, tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([Tt, Rt, Bt, Lt]), fill=roof,
                          outline=shade(roof, -40), width=1, tags=self._layer_tag)
        if kind == "wood_wall":
            for t in (0.3, 0.55, 0.8):
                lx = L[0] + (B[0] - L[0]) * t; ly = L[1] + (B[1] - L[1]) * t
                cv.create_line(lx, ly, lx, ly - h, fill="#7c5327", width=1, tags=self._layer_tag)
                rx = B[0] + (R[0] - B[0]) * t; ry = B[1] + (R[1] - B[1]) * t
                cv.create_line(rx, ry, rx, ry - h, fill="#6f4a22", width=1, tags=self._layer_tag)
            for t in (0.38, 0.68):
                cv.create_line(L[0], L[1] - h * t, B[0], B[1] - h * t, fill="#8a5c2c", tags=self._layer_tag)
                cv.create_line(B[0], B[1] - h * t, R[0], R[1] - h * t, fill="#7d5227", tags=self._layer_tag)
        elif kind == "stone_wall":
            for t in (0.36, 0.68):
                cv.create_line(L[0], L[1] - h * t, B[0], B[1] - h * t, fill="#7c776f", tags=self._layer_tag)
                cv.create_line(B[0], B[1] - h * t, R[0], R[1] - h * t, fill="#6f6a62", tags=self._layer_tag)
            cv.create_line((L[0] + B[0]) / 2, (L[1] + B[1]) / 2,
                           (L[0] + B[0]) / 2, (L[1] + B[1]) / 2 - h * 0.36, fill="#7c776f", tags=self._layer_tag)
            cv.create_line((B[0] + R[0]) / 2, (B[1] + R[1]) / 2 - h * 0.68,
                           (B[0] + R[0]) / 2, (B[1] + R[1]) / 2 - h, fill="#6f6a62", tags=self._layer_tag)
        elif kind == "gate":
            mx = (B[0] + R[0]) / 2.0; my = (B[1] + R[1]) / 2.0
            dw = 3.6; dh = min(15.0, h * 0.66)
            cv.create_polygon(self._iso_poly([
                (mx - dw - 1.2, my), (mx - dw - 1.2, my - dh - 0.6), (mx, my - dh - 2.8),
                (mx + dw + 1.2, my - dh - 0.6), (mx + dw + 1.2, my)]),
                fill="#c7a56d", outline="#4a3220", width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([
                (mx - dw, my), (mx - dw, my - dh), (mx, my - dh - 2.0),
                (mx + dw, my - dh), (mx + dw, my)]),
                fill="#35231a", outline="#2a1c14", width=1, tags=self._layer_tag)
            for k in range(-1, 2):
                cv.create_oval(mx + k * 2.0 - 0.8, my - dh * 0.45 - 0.8,
                               mx + k * 2.0 + 0.8, my - dh * 0.45 + 0.8,
                               fill="#d8b77a", outline="", tags=self._layer_tag)
            apex = (cx, cy - h - float(st.get("roof_h", 8)) - hh * 0.2)
            cv.create_polygon(self._iso_poly([Lt, Tt, apex]), fill=shade(roof, 18),
                              outline=shade(roof, -40), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([Tt, Rt, apex]), fill=shade(roof, 6),
                              outline=shade(roof, -40), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([Lt, Bt, apex]), fill=roof,
                              outline=shade(roof, -45), width=1, tags=self._layer_tag)
            cv.create_polygon(self._iso_poly([Bt, Rt, apex]), fill=shade(roof, -24),
                              outline=shade(roof, -45), width=1, tags=self._layer_tag)
        hp_ratio = b["hp"] / max(1.0, b["max_hp"])
        if hp_ratio < 0.999:
            top_y = cy - h - (float(st.get("roof_h", 0)) + hh * 0.2 if kind == "gate" else 0)
            self._draw_bar(cv, cx - 11, top_y - 9, 22, 3.2, hp_ratio, "hp", tags=self._layer_tag)

    def _draw_bandit(self, cv, px, py, tool_txt=""):
        cv.create_oval(px - 4.6, py - 1.6, px + 4.6, py + 2.4, fill="#5f5038",
                       stipple="gray50", outline="", tags=self._layer_tag)
        cv.create_line(px - 1.6, py - 3.2, px - 2.6, py, fill="#3b2c20", width=2, tags=self._layer_tag)
        cv.create_line(px + 1.6, py - 3.2, px + 2.6, py, fill="#3b2c20", width=2, tags=self._layer_tag)
        draw_round_rect(cv, px - 3.6, py - 9.2, px + 3.6, py - 3.0, r=3,
                        fill="#a63d2f", outline="#5e1f16", width=1, tags=self._layer_tag)
        cv.create_line(px + 4.0, py - 9.0, px + 6.2, py - 15.0, fill="#4a3320", width=1.6, tags=self._layer_tag)
        cv.create_oval(px - 3.0, py - 14.6, px + 3.0, py - 8.6, fill="#e5bd93",
                       outline="#5e1f16", tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([(px - 3.3, py - 13.2), (px + 3.3, py - 13.2),
                                          (px + 3.0, py - 11.8), (px - 3.0, py - 11.8)]),
                          fill="#3d2e20", outline="", tags=self._layer_tag)
        cv.create_polygon(self._iso_poly([(px - 4.4, py - 12.9), (px, py - 16.8), (px + 4.4, py - 12.9)]),
                          fill="#3d2e20", outline="", tags=self._layer_tag)
        if tool_txt:
            cv.create_text(px, py - 22, text=tool_txt, font=("Segoe UI Emoji", 9), tags=self._layer_tag)

    def _draw_pill(self, cv, x, y, text, bg="#3d2e20", fg="#f6ecd2", fixed_w=None):
        w = fixed_w if fixed_w is not None else max(80, 16 + len(text) * 11)
        draw_round_rect(cv, x, y, x + w, y + 20, r=8, fill=bg, outline="", tags="dyn")
        cv.create_text(x + w / 2, y + 10, text=text, fill=fg,
                       font=(UI_FONT, 7, "bold"), tags="dyn")

    def _status_pill(self):
        s = self.sim
        P = PALETTE
        if s.raid:
            r = s.raid
            if r["phase"] == "siege":
                return (f"⚔ 山匪 {r['count']} 人 · 拆墙中", "#7e2b20")
            return (f"⚔ 山匪 {r['count']} 人 · 逼近中", "#7e2b20")
        if s.red_active:
            return ("🔴 红纸年 · 紧急优惠生效", "#8f3325")
        lvl = max(s.paths[p]["level"] for p in ("grain", "people", "walls"))
        if lvl == 2:
            return ("🟠 橙纸预警", "#8f5a22")
        if lvl == 1:
            return ("🟡 黄纸预警", "#7d6420")
        if s.next_raid_year is not None:
            return (f"⚔ 山匪预计{cn_year(s.next_raid_year)}年秋来", "#3d2e20")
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
        self.pop_title_var.set(f"👥 人口 · 工人 {workers}")
        self.pop_val_var.set(f"{len(s.population)} / {s.housing_capacity()} 床")
        tier_key, icon, name = s.mood_tier()
        self.mood_val_var.set(f"{icon} {name} {int(s.satisfaction_score())}")
        self.mood_lbl.config(fg=P["good"] if tier_key == "happy" else
                             (P["ink"] if tier_key == "ok" else P["bad"]))
        if s.red_active:
            self.raid_lbl_var.set("🔴 红纸年")
        elif s.raid:
            self.raid_lbl_var.set(f"⚔ 山匪 {s.raid['count']} 人")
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
        if self._dialog_open:
            if ev.keysym == "Escape" and not self.sim.game_over:
                # 决策/预警/年会都必须点选项，不允许 Esc 关掉；这里只清建造模式
                self.build_mode = None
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
            if self._job:
                try:
                    self.win.after_cancel(self._job)
                except Exception:
                    pass

    def _close(self):
        if not self._alive:
            return
        self._alive = False
        try:
            if self._job:
                self.win.after_cancel(self._job)
        except Exception:
            pass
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

    def _open_dialog(self, dlg):
        P = PALETTE
        settings = {}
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
        title_text = dlg.get("title", "")
        title_font = (HAND_FONT, 20, "bold") if kind in ("ending", "longevity") or tone in ("yellow", "orange", "red") else (UI_FONT, 14, "bold")
        if kind == "raid_decision":
            title_font = (UI_FONT, 15, "bold")
        head_row = tk.Frame(inner, bg=card_bg)
        head_row.pack(fill=tk.X, pady=(0, 4))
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
            lbl = tk.Label(inner, text=line,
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
        for opt in opts:
            dis = bool(opt.get("disabled"))
            row_bg = "#d8cbb0" if dis else P["button"]
            row = tk.Frame(opt_wrap, bg=row_bg, highlightbackground=P["line_soft"],
                           highlightthickness=1)
            row.pack(fill=tk.X, pady=3)
            left = tk.Frame(row, bg=row_bg)
            left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10, pady=5)
            lbl1 = tk.Label(left, text=opt.get("label", ""), font=(UI_FONT, 10, "bold"),
                            bg=row_bg, fg=(P["faint"] if dis else ink), anchor="w",
                            justify=tk.LEFT, wraplength=400)
            lbl1.pack(fill=tk.X)
            desc = opt.get("desc") or ""
            widgets_to_bind = [row, left, lbl1]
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
            body_h = self.body.winfo_height() or MAP_PX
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
                self._restart_after_ending()
            elif opt_id == "archive":
                self._open_archive()
            return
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
        self._last_autosave = 0.0
        self._refresh_vars()
        self._refresh_side(force_info=True)
        self._render_map()
        # 若还有下一个弹窗，立即显示
        if self.sim.pending_dialogs:
            top = self.sim.pending_dialogs[0]
            if not self._dialog_open or self._dialog_id != top["id"]:
                self._open_dialog(top)

    def _restart_after_ending(self):
        self._close_overlay()
        self.sim.restart_after_ending()
        self.speed = 1
        self._resume_speed = 1
        self.build_mode = None
        self.selected_key = None
        self._dragging = False
        self._mouse_cell = None
        self._last_log_sig = None
        self._info_sig = None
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
        if self.sim.game_over and self.sim.pending_dialogs and self.sim.pending_dialogs[0].get("persistent"):
            self._restart_after_ending()
            return
        self._close_overlay()
        # 中局重开也保留已完结的史册
        self.sim.restart_after_ending()
        # 中局未灭国，不该多一条终卷；restart_after_ending 只重置当前局，不动 archive
        self.speed = 1
        self._resume_speed = 1
        self.build_mode = None
        self.selected_key = None
        self._dragging = False
        self._mouse_cell = None
        self._last_log_sig = None
        self._info_sig = None
        self._last_autosave = time.perf_counter()
        self._refresh_vars()
        self._refresh_side(force_info=True)
        self._render_map()
        if self.sim.pending_dialogs:
            self._open_dialog(self.sim.pending_dialogs[0])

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
        top.title(title)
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
        top, txt = self._make_scroll_window("archive", "📜 史册 — 小国寡民", 680, 640)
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
        top, txt = self._make_scroll_window("villagers", "👥 村民名册 — 小国寡民", 620, 560)
        if txt is None:
            return
        s = self.sim
        tier_key, icon, name = s.mood_tier()
        workers = [p for p in s.population if p.get("job")]
        idle = [p for p in s.population if not p.get("job")]
        txt.insert(tk.END, f"{s.era_str}\n", "h1")
        txt.insert(tk.END, f"人口 {len(s.population)} / 床位 {s.housing_capacity()}；工人 {len(workers)}，闲置 {len(idle)}；"
                           f"民心 {icon} {name}（{int(s.satisfaction_score())}/100）。\n", "b")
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
        top, txt = self._make_scroll_window("help", "？ 玩法说明 — 小国寡民", 680, 640)
        if txt is None:
            return
        def h2(t): txt.insert(tk.END, t + "\n", "h2")
        def b(t): txt.insert(tk.END, t + "\n", "body")
        txt.insert(tk.END, "《小国寡民》怎么玩\n", "h1")
        h2("一、基本操作")
        b("· 下方选建筑，再点地图上的空格子建造；木墙/石墙/城门可在地图上按住左键拖成一条线，逐格排队（每格 4 游戏小时，城门 6 小时）。")
        b("· 排队中的墙在地图上显示进度条和小工；点击它可以取消并全额退款。右键或 Esc 取消当前建造模式。")
        b("· 顶栏：⏸ 暂停、1× / 2× / 4× 调速；空格暂停/继续，数字键 1/2/4 调速，0 暂停。1× 下 1 天 30 秒，1 季 3 天，1 年 12 天（约 6 分钟）。")
        b("· 点地图上的建筑可看详情：修墙、集市买卖、查看工人与居住人数。点顶栏「名册」看每个村民的住所和工作。")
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