# -*- coding: utf-8 -*-
"""MiniOS 应用模块（apps_dorm.py + pvz.py 合并而来）。

原来是分开的多个文件，运行时都要一起用，合并成一个减少文件数；
各段前面保留了原文件名，方便对照。
"""

import getpass
import math
import random
import threading
import time
import tkinter as tk
from minios_ui import UI_FONT, mix
from dorm_tech import TechTree, TechPanel
import dorm_lan
from tkinter import messagebox




# ======================================================================
# 来自 apps_dorm.py
# ======================================================================
APP_TITLE = "猛鬼宿舍"

# ---------- 房间 ----------
ROOM_W, ROOM_H = 720, 420
BED_X, BED_Y = 96, 250
BED_W, BED_H = 124, 168
DOOR_X = ROOM_W - 116         # 门装在右侧墙上，右边留出真正的门外走廊
DOOR_Y = 246
DOOR_HALF = 74
DOOR_HALF_W = 19              # 门板半宽
CORRIDOR_X = DOOR_X + 25      # 门外走廊起点（门框外沿）
GHOST_STOP_X = CORRIDOR_X + 23  # 小幽灵在走廊里站定的位置（门外）

# 屋里可摆设施的位置（55px 网格，避开床和门；
# 最右一列停到 540，给门口留出走道，免得跟砸门的鬼叠在一起）
SLOTS = [(x, y) for y in range(70, 401, 55) for x in range(210, 541, 55)]

# ---------- 配色 ----------
C = {
    "bg": "#0e0e18",
    "floor_a": "#242a3c",
    "floor_b": "#1f2434",
    "wall": "#2f3550",
    "wall_dark": "#1a1e2e",
    "panel": "#16213e",
    "card": "#0f3460",
    "hover": "#1e4d8c",
    "text": "#ffffff",
    "dim": "#a0a8b8",
    "gold": "#ffd700",
    "ghost": "#e94560",
}

# ---------- 数值 ----------
# 原版节奏：一夜只来一只鬼，但这只鬼每夜都变强（等级 = 夜数）。
# 所以门和床的升级必须是「倍数」跳，而不是一点点加。
START_COINS = 150

BED_HP = 300                 # 一级床的耐久
BED_HP_STEP = 0.9            # 每升一级，床耐久 +90% 基础值
BED_INCOME = 2.0             # 一级床每秒金币（醒着）
BED_INCOME_STEP = 0.85       # 每升一级，产金 +85% 基础值（约 +1.7/秒）
SLEEP_MULT = 3.0             # 躺着时产金倍率
BED_UP_COST = 90             # 一级升二级的价钱
BED_UP_COST_MULT = 2.0       # 每级涨价倍数
MAX_BED_LV = 10              # 床封顶

DOOR_HP = 420                # 一级门耐久
DOOR_HP_MULT = 2.1           # 每升一级，门耐久 ×2.1（升门是真的扛揍）
DOOR_UP_COST = 110
DOOR_UP_COST_MULT = 1.9
MAX_DOOR_LV = 10
DOOR_REPAIR_RATE = 0.32      # 修一次回满耐久的 32%
DOOR_REPAIR_COST = 26        # × 当前门等级
DOOR_REBUILD_COST = 150      # 门被打烂后重新装一扇

# 鬼的成长（只来一只，所以每项都随夜数指数上涨）
GHOST_HP = 200
GHOST_HP_MULT = 1.40
GHOST_DPS = 13.0
GHOST_DPS_MULT = 1.27
GHOST_SPD = 46.0
GHOST_SPD_PER_NIGHT = 2.2
GHOST_RAGE_AFTER = 60.0      # 一夜打超过这么多秒，鬼开始暴怒
GHOST_RAGE_STEP = 0.04       # 暴怒后每秒伤害 +6%，逼出结局，别让一夜拖几分钟
GHOST_FLEE_AT = 0.15         # 血量低于 15% 时转身逃跑：真正的濒死补刀窗口
GHOST_FLEE_SPD = 0.80        # 逃跑速度：比正常慢，给炮台留出补刀时间
GHOST_ESCAPE_X = ROOM_W + 150  # 跑出这条线就逃掉了

# ---------- 矿场：只能用闪电建/升，产金更猛 ----------
MINE_COST = 120              # 人机参考造价（玩家不花金币）
MINE_BOLT_COST = 3           # 玩家建一座矿场要几道闪电
MINE_UP_BOLTS = {1: 2, 2: 3, 3: 4, 4: 5}   # 当前等级 → 升下一级要的闪电
MINE_INCOME = 3.2            # 一级矿场每秒金币（之前 1.6 太慢）
MINE_LV_MULT = 2.0           # 每升一级，产量 ×2
MINE_MAX_LV = 5              # 矿场封顶（铁 → 银 → 金 → 钻石 → 水晶）
MINE_BURST_EVERY = 2.0       # 每 2 秒冒一次「金币+N」
MINE_TIERS = [("铁矿", "#9aa7bd"), ("银矿", "#d8e2f0"), ("金矿", "#ffd24a"),
              ("钻石", "#7ef0ff"), ("水晶", "#c07bff")]

# 游戏机按等级换外观：Lv1-2 街机 / Lv3-4 双屏 / Lv5-6 霓虹 / Lv7+ 旗舰
ARCADE_TIER_NAMES = ["街机", "双屏", "霓虹", "旗舰"]
ARCADE_TIER_COLORS = ["#8ef0c0", "#ff9fe0", "#7cf3ff", "#ffd24a"]


def arcade_tier(lv):
    lv = max(1, int(lv))
    return 0 if lv < 3 else 1 if lv < 5 else 2 if lv < 7 else 3

# 六种设施：三种打鬼，一种控场（电磁塔），一种产闪电（游戏机），一种产金币（矿场）
BUILD_ICON = {"gun": "🔫", "bomb": "💥", "spike": "🕸", "bolt": "⚡",
              "game": "🎮", "mine": "⛏"}

FURN = {
    "gun":   {"name": "单体炮台", "cost": 80, "dmg": 13, "cd": 0.65, "range": 172,
              "hp": 130, "aoe": False, "color": "#00d4ff"},
    "bomb":  {"name": "范围炮台", "cost": 70, "dmg": 8, "cd": 0.9, "range": 132,
              "hp": 110, "aoe": True, "color": "#ffd700"},
    "spike": {"name": "减速陷阱", "cost": 50, "dmg": 3, "cd": 0.5, "range": 92,
              "hp": 90, "aoe": False, "slow": 0.55, "color": "#b06bff"},
    "bolt":  {"name": "电磁塔", "cost": 110, "dmg": 15, "cd": 1.15, "range": 168,
              "hp": 100, "aoe": False, "stun": 0.55, "color": "#ffe066"},
    "game":  {"name": "游戏机", "cost": 140, "dmg": 0, "cd": 1.0, "range": 0,
              "hp": 150, "gen": True, "color": "#8ef0c0"},
    "mine":  {"name": "矿场", "cost": 0, "dmg": 0, "cd": 1.0, "range": 0,
              "hp": 120, "mine": True, "color": "#ffd24a", "bolt": MINE_BOLT_COST},
}

# 闪电：后期升级材料，只能靠游戏机产
ARCADE_RATE = 0.15           # 每台游戏机每秒产多少闪电
ARCADE_LV_STEP = 0.6         # 游戏机每升一级，产量 +60% 基础值

# 门 / 床 升到三级以上，除了金币还要闪电（键是「当前等级」）
DOOR_LV_COST = {3: 4, 4: 6, 5: 8, 6: 10, 7: 14, 8: 18, 9: 24}
BED_LV_COST = {3: 3, 4: 4, 5: 6, 6: 8, 7: 10, 8: 14, 9: 20}

# 三种鬼：小幽灵 / 快鬼 / 大鬼。一夜只出一只，靠等级（夜数）变强
GHOSTS = {
    "small": {"name": "小幽灵", "hp": 1.0, "spd": 1.0, "atk": 1.0, "r": 15,
              "reward": 1.0, "body": "#e8eef8", "eye": "#151a2e"},
    "fast":  {"name": "快鬼", "hp": 0.7, "spd": 1.75, "atk": 0.85, "r": 13,
              "reward": 1.3, "body": "#9fe6ff", "eye": "#08303f"},
    "big":   {"name": "大鬼", "hp": 1.9, "spd": 0.72, "atk": 1.5, "r": 24,
              "reward": 2.0, "body": "#ffb3c0", "eye": "#3a0a14"},
}

PREP_TIME = 18
CLEAR_BONUS = 25

# ---------- 金币：床每攒一阵冒一次「金币+N」，不再一帧加一点 ----------
COIN_BURST_EVERY = 1.6       # 每 1.6 秒结算一次
COIN_BURST_MIN = 1           # 一次至少冒 1 个

# ---------- 好运盲盒：白捡，点开随机给好东西 ----------
BOX_SPAWN_MIN, BOX_SPAWN_MAX = 30.0, 46.0
BOX_LIFE = 30.0

# ---------- 三个人机邻居 ----------
# 邻居房间里炮台摆的位置：挑最靠门的四格，看起来才像在守门
VIEW_GUN_SLOTS = sorted(range(len(SLOTS)),
                        key=lambda i: (-SLOTS[i][0],
                                       abs(SLOTS[i][1] - DOOR_Y)))[:4]

AI_NAMES = [("阿强", "#ff9f6e"), ("小美", "#9fe6ff"), ("老王", "#c0a6ff")]
AI_START_COINS = 140.0
AI_SLEEP_MULT = 2.4          # 人机默认“躺着”，产金比自己起床高
AI_THINK_MIN, AI_THINK_MAX = 2.2, 3.6
AI_GUN_DPS = 5.2             # 人机每级炮台的每秒伤害（比玩家的炮弱）
AI_MAX_GUNS = 4              # 人机最多摆几台炮
AI_BED_REGEN = 0.012         # 人机床每秒自回 1.2% 上限，别一晚上被打穿

# ---------- 局域网联机：4 人合作守门模式 ----------
# 4 个真人玩家同住一间屋、共守一扇公共门；每人有自己的金币 / 床 / 炮台 / 科研。
COOP_COLORS = ("#7cf3ff", "#ff9f6e", "#ff8ad8", "#9be37a")
# 四张床在屋里左边摆 2×2（中心点），把右边留给公共设施格子
COOP_BED_POS = ((64.0, 105.0), (176.0, 105.0), (64.0, 300.0), (176.0, 300.0))
COOP_BED_W, COOP_BED_H = 100, 130
# 合作模式的公共建造格子：从床铺右边开始，排到公共门前的走道边
# 故意对齐单机 SLOTS 的 x 列（320~540），这样可以直接借用单机的 draw_furn 画设施
COOP_SLOT_XS = (320, 375, 430, 485, 540)
COOP_SLOT_YS = tuple(range(72, 400, 50))
COOP_SLOTS = [(x, y) for y in COOP_SLOT_YS for x in COOP_SLOT_XS]   # 5 列 × 7 行 = 35 格
COOP_RANGE_BONUS = 80        # 4 人共用 21 个战斗位，射程统一加长一点才够得着走廊里的鬼

def coop_slot_to_global(cidx):
    """合作模式格子下标 → 单机 SLOTS 下标（两者网格对齐，仅用于复用 draw_furn）"""
    row, col = divmod(int(cidx), 5)
    return row * 7 + (2 + col)

# 标准模式只有一只鬼：打死它才算彻底通关；没打死它会逃回巢穴回血，下一夜满血回来。
WIN_NIGHT = 1

# 炮台每 5 级换一次外观
GUN_TIER_COLORS = ["#00d4ff", "#7cf3ff", "#ffd24a", "#ff9f6e", "#ff6ad5"]
GUN_TIER_NAMES = ["单管", "双管", "三联", "四联", "星环"]


def gun_tier(lv):
    """Lv1~4 单管，Lv5 双管，Lv10 三联，Lv15 四联，Lv20 星环"""
    return max(0, min(len(GUN_TIER_NAMES) - 1, max(1, int(lv)) // 5))


class DormGame:
    """纯逻辑，不 import tkinter"""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.tech = TechTree(3)
        self.mode = "standard"        # standard / endless
        self.reset()

    # ==================== 状态 ====================
    def reset(self):
        self.mode = getattr(self, "mode", "standard")
        self.slots = COOP_SLOTS if self.mode == "coop" else SLOTS
        self.tech.reset(3)             # 重开一局：科研回到 3 点
        # ---- 4 人合作守门：每人独立经济 / 贡献统计 / 事件队列 ----
        self.coop_active = [True, False, False, False]
        self.coop_names = ["房主", AI_NAMES[0][0], AI_NAMES[1][0], AI_NAMES[2][0]]
        self.coop_pick = ["gun", "gun", "gun", "gun"]
        self.coop_door_contrib = [0, 0, 0, 0]   # 每人修/建/升公共门的次数
        self.coop_door_paid = [0.0, 0.0, 0.0, 0.0]
        self.coop_kills = [0, 0, 0, 0]
        self.coop_coin_pool = [0.0, 0.0, 0.0, 0.0]
        self.coop_coin_cd = [COIN_BURST_EVERY] * 4
        self.coop_fx = []              # 发给客户端的横幅事件（带 seq，防重复）
        self.coop_seq = 0
        self.coop_scale = 1.0          # 鬼的血量倍率（按真人数放大）
        self.coop_atk_scale = 1.0      # 鬼的攻击倍率
        self.coop_night_kills = 0
        self.coop_night_total = 0
        self.coop_auto_cd = [2.0, 2.0, 2.0, 2.0]
        self.coins = float(START_COINS)
        self.lightning = 0.0           # 闪电：后期升级材料
        self.bed_lv = 1
        self.bed_hp = float(BED_HP)
        self.sleeping = False
        self.door_lv = 1
        self.door_hp = float(self.door_max)
        self.furn = {}
        self.ghosts = []
        self.night = 0
        self.phase = "prep"
        self.timer = float(PREP_TIME)
        self.spawn_left = 0
        self.spawn_cd = 0.0
        self.spawn_plan = []
        self.kills = 0
        self.night_killed = False      # 今晚这只鬼是否被真正打死
        self.night_escaped = False     # 今晚这只鬼是否逃掉了
        self.escaped = 0              # 逃跑次数：标准模式是同一只鬼回巢回血
        self.boss_kind = None          # 标准模式固定一只鬼，逃跑后还是它回来
        self.boss_lv = 1               # 标准模式的鬼等级（回血不加等级）
        self.lose_reason = ""          # bed
        self.won = False               # 通关标记
        self.mode = getattr(self, "mode", "standard")
        self.win_night = 10 ** 9 if self.mode in ("endless", "lan") else WIN_NIGHT
        self.alive0 = True             # 联机：房主自己的床还在不在（被拆后还能观战）
        self.view = 0                  # 0 = 自己房间，1~3 = 看邻居家
        self.flash = 0.0
        self.t = 0.0                   # 累计时间，给抖动/浮动动画用
        self.night_t = 0.0             # 这一夜打了多久（给鬼暴怒用）
        self.bullets = []              # 飞行中的子弹
        self.zaps = []                 # 电磁塔的电弧
        self.blasts = []               # 范围炮台的爆炸圈
        self.sparks = []               # 子弹命中的火花
        self.flashes = []              # 炮口火光
        self.uid = 1                   # 给每只鬼发个编号，子弹靠它锁定
        self.events = []
        self.msg = ("先造游戏机产⚡，再用闪电建矿场；矿场躺着出金币；"
                    "🎁盲盒白开；守过一夜 +1 科技点，右下角科研中心升级。")
        # 金币结算：攒在池子里，到点一次性冒出来
        self.coin_cd = COIN_BURST_EVERY
        self.coin_pool = 0.0
        # 地上的好运盲盒
        self.box = None                    # {"x","y","life"}
        self.box_cd = self.rng.uniform(18.0, 26.0)
        # 三个人机邻居：各自有房间、门、床、炮台，自己会升级
        self.ai = []
        for i, (nm, col) in enumerate(AI_NAMES):
            self.ai.append({
                "name": nm, "color": col, "alive": True,
                "coins": AI_START_COINS,
                "bed_lv": 1, "bed_hp": float(BED_HP),
                "door_lv": 1, "door_hp": float(DOOR_HP),
                "guns": [],                # 每台炮台的等级
                "mines": 0,                # 人机的矿场数量
                "fx": [],                  # 邻居炮台的曳光弹（看邻居家时画出来）
                "fx_cd": 0.0,
                "think": self.rng.uniform(1.5, 4.0),
                "hit": 0.0, "msg": "在铺床单",
                "human": False,            # 局域网联机：这个房间被真人玩家接管了
                "auto": False,             # 联机玩家开了「AI 托管」
                "active": False,           # 合作守门：这个座位这局有没有真人（或托管玩家）
            })

    # ==================== 局域网联机（房主侧） ====================
    def _seat_full(self, room):
        """这个座位是不是「完整房」（和房主同一套规则：六种设施 + 闪电 + 科研）"""
        return isinstance(room.get("furn"), dict)

    @staticmethod
    def seat_bolt_rate(room):
        """座位房的游戏机每秒产多少闪电（跟房主同一个公式）"""
        total = 0.0
        for b in (room.get("furn") or {}).values():
            if FURN[b["kind"]].get("gen"):
                total += ARCADE_RATE * (1 + ARCADE_LV_STEP * (b["lv"] - 1))
        return total

    def _seat_sync(self, room):
        """完整房改了设施之后，把老字段 guns / mines 同步好，老界面照样能读"""
        furn = room.get("furn")
        if not isinstance(furn, dict):
            return
        room["guns"] = [b["lv"] for b in furn.values() if b["kind"] == "gun"]
        room["mines"] = sum(1 for b in furn.values() if FURN[b["kind"]].get("mine"))

    def _seat_to_full(self, room):
        """把 AI 简配房升级成完整房：原来的炮台/矿场原样保留，再补上闪电和 3 点科研"""
        if self._seat_full(room):
            return
        furn = {}
        for i, lv in enumerate(room.get("guns", [])[:4]):
            slot = VIEW_GUN_SLOTS[i]
            spec = FURN["gun"]
            furn[slot] = {"kind": "gun", "lv": int(lv), "hp": float(spec["hp"]),
                          "max": float(spec["hp"]), "cd": 0.0, "slot": slot, "hit": 0.0}
        for _ in range(int(room.get("mines", 0))):
            slot = self._seat_free_slot(furn)
            if slot is None:
                break
            spec = FURN["mine"]
            furn[slot] = {"kind": "mine", "lv": 1, "hp": float(spec["hp"]),
                          "max": float(spec["hp"]), "cd": 0.0, "slot": slot, "hit": 0.0}
        room["furn"] = furn
        room["lightning"] = 0.0
        room["tech"] = TechTree(3)
        room["sleeping"] = True
        room["pick"] = "gun"
        room["box"] = None                      # 地上的好运盲盒（和房主屋里同规则）
        room["box_cd"] = self.rng.uniform(BOX_SPAWN_MIN, BOX_SPAWN_MAX)
        self._seat_sync(room)

    def _seat_to_simple(self, room):
        """完整房退回 AI 简配房（玩家掉线、AI 接管时）"""
        furn = room.get("furn")
        if not isinstance(furn, dict):
            return
        room["guns"] = [b["lv"] for b in sorted(furn.values(), key=lambda b: b.get("slot", 0))
                        if b["kind"] == "gun"]
        room["mines"] = sum(1 for b in furn.values() if FURN[b["kind"]].get("mine"))
        for k in ("furn", "tech", "lightning", "pick", "sleeping", "box", "box_cd"):
            room.pop(k, None)

    def _seat_free_slot(self, furn):
        """自动摆放：挑离门最近的空格"""
        empty = [i for i in range(len(SLOTS)) if i not in furn]
        if not empty:
            return None
        empty.sort(key=lambda i: (SLOTS[i][0] - DOOR_X) ** 2 + (SLOTS[i][1] - DOOR_Y) ** 2)
        return empty[0]

    def _seat_free_spot(self, room, clear=34):
        """给座位房的好运盲盒找块空地：不压床、不压门、不压设施"""
        furn = room.get("furn") or {}
        box = room.get("box")
        for _ in range(40):
            x = self.rng.uniform(215, 535)
            y = self.rng.uniform(70, 380)
            if math.hypot(x - BED_X, y - BED_Y) < 92:
                continue
            if x > DOOR_X - 70 and abs(y - DOOR_Y) < 80:
                continue
            if any(math.hypot(x - SLOTS[i][0], y - SLOTS[i][1]) < clear + 8 for i in furn):
                continue
            if box and math.hypot(x - box["x"], y - box["y"]) < clear:
                continue
            return x, y
        return None

    def _seat_tick_box(self, room, dt):
        """座位房的好运盲盒：和房主屋里一样会刷新、会过期"""
        room["box_cd"] = room.get("box_cd", 20.0) - dt
        if room["box_cd"] <= 0:
            if room.get("box") is None:
                sp = self._seat_free_spot(room)
                if sp is not None:
                    room["box"] = {"x": sp[0], "y": sp[1], "life": BOX_LIFE}
            room["box_cd"] = self.rng.uniform(BOX_SPAWN_MIN, BOX_SPAWN_MAX)
        if room.get("box") is not None:
            room["box"]["life"] -= dt
            if room["box"]["life"] <= 0:
                room["box"] = None

    def _seat_open_box(self, room, x, y, reach=30):
        """点开座位房地上的盲盒：奖励表和房主那套一模一样"""
        box = room.get("box")
        if box is None or math.hypot(box["x"] - x, box["y"] - y) > reach:
            return False, ""
        bx, by = box["x"], box["y"]
        room["box"] = None
        roll = self.rng.choices(
            ["coins", "coins", "lightning", "door", "bed", "repair", "gun"],
            weights=[26, 22, 14, 12, 12, 7, 7], k=1)[0]
        if roll == "coins":
            n = self.rng.randint(150, 420)
            room["coins"] += n
            text = f"💰 金币大礼包 +{n}"
        elif roll == "lightning":
            n = self.rng.randint(3, 8)
            room["lightning"] = room.get("lightning", 0.0) + n
            text = f"⚡ 一袋闪电 +{n}"
        elif roll == "door" and room["door_lv"] < MAX_DOOR_LV:
            room["door_lv"] += 1
            room["door_hp"] = float(self.ai_door_max(room))
            text = f"🔑 门白嫖一级 → Lv{room['door_lv']}"
        elif roll == "bed" and room["bed_lv"] < MAX_BED_LV:
            old = self.ai_bed_max(room)
            room["bed_lv"] += 1
            room["bed_hp"] = min(self.ai_bed_max(room),
                                 room["bed_hp"] + (self.ai_bed_max(room) - old))
            text = f"🛏 床白嫖一级 → Lv{room['bed_lv']}"
        elif roll == "repair":
            room["door_hp"] = float(self.ai_door_max(room))
            text = "🔧 门被免费修满"
        else:
            idx = self._seat_free_slot(room["furn"])
            if idx is not None:
                spec = FURN["gun"]
                room["furn"][idx] = {"kind": "gun", "lv": 2, "hp": float(spec["hp"]),
                                     "max": float(spec["hp"]), "cd": 0.0, "slot": idx,
                                     "hit": 0.0}
                self._seat_sync(room)
                text = "🔫 白送一台 2 级炮台"
            else:
                room["coins"] += 120
                text = "屋里摆满了，折算 💰+120"
        room["msg"] = f"好运盲盒：{text}"
        return True, f"🎁 好运盲盒：{text} @({int(bx)},{int(by)})"

    def seat_human(self, seat, name):
        """让局域网玩家接管第 seat 个邻居房间（1~3）：升级成和房主同一套的完整房"""
        seat = int(seat)
        if not (1 <= seat <= len(self.ai)):
            return False
        room = self.ai[seat - 1]
        room["human"] = True
        room["auto"] = False
        room["name"] = (str(name or "").strip() or f"玩家{seat}")[:8]
        room["msg"] = "联机加入"
        self._seat_to_full(room)
        return True

    def unseat_human(self, seat):
        """联机玩家掉线：完整房退回 AI 简配房，交给 AI 托管"""
        seat = int(seat)
        if not (1 <= seat <= len(self.ai)):
            return False
        room = self.ai[seat - 1]
        if not room.get("human"):
            return False
        room["human"] = False
        room["auto"] = False
        room["msg"] = "掉线了，AI 接管"
        self._seat_to_simple(room)
        return True

    # ---------- 完整房（联机座位）的建造 / 升级 / 拆除：和房主同一套价格和公式 ----------
    def _seat_build(self, room, slot, kind):
        spec = FURN.get(kind)
        if spec is None:
            return False, "没有这种设施"
        if slot in room["furn"]:
            return False, "这里已经有东西了"
        if room["coins"] < spec["cost"]:
            return False, f"金币不够（{spec['name']}要 {spec['cost']}）"
        bolt = spec.get("bolt", 0)
        if bolt and room.get("lightning", 0.0) < bolt:
            return False, f"闪电不够（{spec['name']}要 ⚡{bolt}，先造游戏机）"
        room["coins"] -= spec["cost"]
        if bolt:
            room["lightning"] -= bolt
        room["furn"][slot] = {"kind": kind, "lv": 1, "hp": float(spec["hp"]),
                              "max": float(spec["hp"]), "cd": 0.0, "slot": slot, "hit": 0.0}
        self._seat_sync(room)
        room["msg"] = f"放好了{spec['name']}"
        return True, (f"{BUILD_ICON.get(kind, '')} 放好了{spec['name']}（耗⚡{bolt}）"
                      if bolt else f"{BUILD_ICON.get(kind, '')} 放好了{spec['name']}")

    def _seat_upgrade(self, room, slot):
        b = room["furn"].get(slot)
        if not b:
            return False, "这里什么都没有"
        spec = FURN[b["kind"]]
        if spec.get("mine"):
            if b["lv"] >= MINE_MAX_LV:
                return False, f"矿场已经满级（Lv{MINE_MAX_LV}）"
            bolts = self.mine_up_bolt(b["lv"])
            if room.get("lightning", 0.0) < bolts:
                return False, f"闪电不够（要 ⚡{bolts}，矿场只能靠闪电升级）"
            room["lightning"] -= bolts
            b["lv"] += 1
            b["max"] += 25
            b["hp"] = b["max"]
            self._seat_sync(room)
            tier = MINE_TIERS[b["lv"] - 1][0]
            room["msg"] = f"矿场升级成{tier}"
            return True, (f"⛏ 矿场升级成{tier}（耗⚡{bolts}）："
                          f"{self.mine_income(b['lv']):.1f}/秒")
        cost = int(spec["cost"] * 0.7) * b["lv"]
        if room["coins"] < cost:
            return False, f"金币不够（升级{spec['name']}要 {cost}）"
        room["coins"] -= cost
        b["lv"] += 1
        b["max"] += 30
        b["hp"] = b["max"]
        self._seat_sync(room)
        room["msg"] = f"{spec['name']}升到 {b['lv']} 级"
        return True, f"{BUILD_ICON.get(b['kind'], '')} {spec['name']}升到 Lv{b['lv']}"

    def _seat_remove(self, room, slot):
        b = room["furn"].pop(slot, None)
        if not b:
            return False, "这里什么都没有"
        spec = FURN[b["kind"]]
        self._seat_sync(room)
        if spec.get("mine"):
            room["lightning"] = room.get("lightning", 0.0) + 1
            room["msg"] = "拆掉矿场"
            return True, "⛏ 拆掉矿场，返还 ⚡1"
        back = spec["cost"] // 2
        room["coins"] += back
        room["msg"] = f"拆掉{spec['name']}"
        return True, f"拆掉{spec['name']}，返还 {back}"

    def _seat_bed(self, room):
        if room["bed_lv"] >= MAX_BED_LV:
            return False, f"床已经满级（Lv{MAX_BED_LV}）"
        cost = self.ai_bed_cost(room)
        bolts = BED_LV_COST.get(room["bed_lv"], 0)
        if room["coins"] < cost:
            return False, f"金币不够（升床要 {cost}）"
        if bolts and room.get("lightning", 0.0) < bolts:
            return False, f"闪电不够（要 ⚡{bolts}，去造游戏机）"
        old = self.ai_bed_max(room)
        room["coins"] -= cost
        room["lightning"] = room.get("lightning", 0.0) - bolts
        room["bed_lv"] += 1
        room["bed_hp"] = min(self.ai_bed_max(room),
                             room["bed_hp"] + (self.ai_bed_max(room) - old))
        room["msg"] = f"床升到 {room['bed_lv']} 级"
        return True, (f"🛏 床升到 {room['bed_lv']} 级：产金 "
                      f"{self.ai_income(room):.1f}/秒，耐久 {int(self.ai_bed_max(room))}")

    def _seat_door(self, room):
        dmax = self.ai_door_max(room)
        if room["door_hp"] <= 0:
            if room["coins"] < DOOR_REBUILD_COST:
                return False, f"金币不够（重建门要 {DOOR_REBUILD_COST}）"
            room["coins"] -= DOOR_REBUILD_COST
            room["door_hp"] = float(dmax)
            room["msg"] = "门重新装上了"
            return True, f"🔑 门重新装上了（{int(dmax)} 耐久）"
        if room["door_hp"] < dmax - 0.01:
            cost = int(DOOR_REPAIR_COST * room["door_lv"])
            if room["coins"] < cost:
                return False, f"金币不够（修门要 {cost}）"
            room["coins"] -= cost
            room["door_hp"] = min(dmax, room["door_hp"] + dmax * DOOR_REPAIR_RATE)
            room["msg"] = "在修门"
            return True, f"🔑 修门 +{int(dmax * DOOR_REPAIR_RATE)} 耐久"
        if room["door_lv"] >= MAX_DOOR_LV:
            return False, f"门已经满级（Lv{MAX_DOOR_LV}）"
        cost = self.ai_door_cost(room)
        bolts = DOOR_LV_COST.get(room["door_lv"], 0)
        if room["coins"] < cost:
            return False, f"金币不够（升门要 {cost}）"
        if bolts and room.get("lightning", 0.0) < bolts:
            return False, f"闪电不够（要 ⚡{bolts}，去造游戏机）"
        room["coins"] -= cost
        room["lightning"] = room.get("lightning", 0.0) - bolts
        room["door_lv"] += 1
        room["door_hp"] = float(self.ai_door_max(room))
        room["msg"] = f"门升到 Lv{room['door_lv']}"
        return True, f"🔑 门升到 Lv{room['door_lv']}（{int(room['door_hp'])} 耐久）"

    def _seat_tech(self, room, key):
        t = room.get("tech")
        if t is None:
            return False, "这个房间没有科研"
        ok, info = t.upgrade(key)
        if ok:
            if key == "door" and room["door_hp"] > 0:
                room["door_hp"] = min(self.ai_door_max(room),
                                      room["door_hp"] + DOOR_HP * 0.15)
            room["msg"] = info[:12]
        return ok, info

    def _seat_auto(self, room):
        """托管：替开了托管的联机玩家花钱，跟房主一样能造六种设施"""
        furn = room["furn"]
        coins = room["coins"]
        dmax = self.ai_door_max(room)
        if room["door_hp"] <= 0 and coins >= DOOR_REBUILD_COST:
            self._seat_door(room)
            return
        if 0 < room["door_hp"] < dmax * 0.55:
            if coins >= int(DOOR_REPAIR_COST * room["door_lv"]):
                self._seat_door(room)
                return
        guns = [b for b in furn.values() if b["kind"] == "gun"]
        if len(guns) < 2 and coins >= FURN["gun"]["cost"]:
            slot = self._seat_free_slot(furn)
            if slot is not None:
                self._seat_build(room, slot, "gun")
                return
        mines = [b for b in furn.values() if FURN[b["kind"]].get("mine")]
        arcs = [b for b in furn.values() if FURN[b["kind"]].get("gen")]
        if not arcs and coins >= FURN["game"]["cost"] and len(furn) < 12:
            slot = self._seat_free_slot(furn)
            if slot is not None:
                self._seat_build(room, slot, "game")
                return
        if mines or arcs:
            if len(mines) < 3 and room.get("lightning", 0.0) >= MINE_BOLT_COST:
                slot = self._seat_free_slot(furn)
                if slot is not None:
                    self._seat_build(room, slot, "mine")
                    return
            lo_m = [b for b in mines if b["lv"] < MINE_MAX_LV]
            if lo_m and room.get("lightning", 0.0) >= self.mine_up_bolt(min(b["lv"] for b in lo_m)):
                self._seat_upgrade(room, min(lo_m, key=lambda b: b["lv"])["slot"])
                return
        if guns:
            lo = min(guns, key=lambda b: b["lv"])
            if coins >= int(FURN["gun"]["cost"] * 0.7) * lo["lv"]:
                self._seat_upgrade(room, lo["slot"])
                return
        t = room.get("tech")
        if t is not None and t.points > 0:
            for key in ("gold", "door", "rate"):
                c = t.cost(key)
                if c is not None and t.points >= c:
                    ok, _info = self._seat_tech(room, key)
                    if ok:
                        return
        if room["bed_lv"] < MAX_BED_LV:
            cost = self.ai_bed_cost(room)
            bolts = BED_LV_COST.get(room["bed_lv"], 0)
            if coins >= cost and room.get("lightning", 0.0) >= bolts:
                self._seat_bed(room)
                return
        if room["door_lv"] < MAX_DOOR_LV and room["door_hp"] >= dmax - 0.01:
            cost = self.ai_door_cost(room)
            bolts = DOOR_LV_COST.get(room["door_lv"], 0)
            if coins >= cost and room.get("lightning", 0.0) >= bolts:
                self._seat_door(room)
                return
        room["msg"] = "托管中"

    def room_action(self, seat, act):
        """联机客人对自己房间的操作：跟房主同一套 —— 六种设施 / 科研 / 床 / 门 / 托管。
        动作格式：click:x:y（点格子摆或升）· rclick:x:y（拆）· pick:<种类> ·
        build:<种类> / upg:<种类> / sell:<种类>（自动找位/最低级那个，兼容老按钮）·
        bed / door / tech:<rate|gold|door> / auto"""
        if self.mode == "coop":
            return self.coop_action(seat, act)
        seat = int(seat)
        if not (1 <= seat <= len(self.ai)):
            return False, "座位不对"
        room = self.ai[seat - 1]
        if self.phase == "over":
            return False, "这一局已经结束了，等房主重开"
        if not room["alive"]:
            return False, "你的床已经被拆了，正在观战"
        if not room.get("human"):
            return False, "这个房间现在不归你管"
        if not self._seat_full(room):
            self._seat_to_full(room)
        furn = room["furn"]
        act = str(act or "")
        if act == "auto":
            room["auto"] = not room.get("auto", False)
            room["msg"] = "托管中" if room["auto"] else "手动操作"
            return True, ("🤖 AI 托管已开，房主帮你点" if room["auto"]
                          else "🎮 已收回手动操作")
        if act.startswith("pick:"):
            k = act.split(":", 1)[1]
            if k not in FURN:
                return False, "没有这种设施"
            room["pick"] = k
            return True, f"当前要摆：{BUILD_ICON.get(k, '')} {FURN[k]['name']}"
        if act == "bed":
            return self._seat_bed(room)
        if act == "door":
            return self._seat_door(room)
        if act.startswith("tech:"):
            return self._seat_tech(room, act.split(":", 1)[1])
        if act.startswith("click:") or act.startswith("rclick:"):
            right = act.startswith("r")
            try:
                _op, xs, ys = act.split(":", 2)
                x, y = float(xs), float(ys)
            except Exception:
                return False, "点子的位置不对"
            idx = self.nearest_slot(x, y)
            if right:
                if idx is None or idx not in furn:
                    return False, "这里没有设施可拆"
                return self._seat_remove(room, idx)
            # 先看有没有点到地上的好运盲盒（和房主 on_click 的顺序一致）
            if room.get("box") is not None:
                ok_box, info_box = self._seat_open_box(room, x, y)
                if ok_box:
                    return True, info_box
            if idx is not None:
                if idx in furn:
                    return self._seat_upgrade(room, idx)
                return self._seat_build(room, idx, room.get("pick", "gun"))
            if math.hypot(x - BED_X, y - BED_Y) < 78:
                room["sleeping"] = not room.get("sleeping", True)
                room["msg"] = "躺下了" if room["sleeping"] else "起床了"
                return True, ("😴 躺下了：产金 ×3" if room["sleeping"] else "😴 起床了")
            return False, "没点到格子上"
        if act.startswith("build:") or act in ("gun", "mine"):
            k = act.split(":", 1)[1] if ":" in act else act
            if k not in FURN:
                return False, "没有这种设施"
            idx = self._seat_free_slot(furn)
            if idx is None:
                return False, "屋里摆满了"
            return self._seat_build(room, idx, k)
        if act.startswith("upg:") or act == "gun_up":
            k = act.split(":", 1)[1] if ":" in act else "gun"
            if k not in FURN:
                return False, "没有这种设施"
            cand = [b for b in furn.values() if b["kind"] == k]
            if not cand:
                return False, f"还没有{FURN[k]['name']}，先造一个"
            lo = min(cand, key=lambda b: b["lv"])
            return self._seat_upgrade(room, lo["slot"])
        if act.startswith("sell:"):
            k = act.split(":", 1)[1]
            cand = [b for b in furn.values() if b["kind"] == k]
            if not cand:
                return False, "没有可拆的"
            lo = min(cand, key=lambda b: b["lv"])
            return self._seat_remove(room, lo["slot"])
        return False, "不认识这个操作"

    # ==================== 4 人合作守门模式（房主权威模拟） ====================
    def coop_setup(self, players):
        """开一局合作守门。players = [(seat, name), ...]，seat 0 是房主，1~3 是客人。
        4 个真人同住一间屋、共守一扇公共门；每人独立金币 / 床 / 炮台 / 科研。"""
        prev_seq = int(getattr(self, "coop_seq", 0))
        self.mode = "coop"
        self.slots = COOP_SLOTS
        self.reset()
        self.coop_seq = prev_seq          # 重开一局也保持递增，客户端不会把新事件当成看过的旧事件
        self.mode = "coop"
        self.slots = COOP_SLOTS
        names = {}
        for seat, nm in players:
            try:
                s = int(seat)
            except Exception:
                continue
            if 0 <= s <= 3:
                names[s] = (str(nm or "").strip() or f"玩家{s}")[:8]
        names[0] = names.get(0, "房主")
        self.coop_active = [s in names for s in range(4)]
        self.coop_active[0] = True
        self.coop_names = [names.get(s, f"玩家{s}") for s in range(4)]
        # 房主自己的初始状态
        self.coins = float(START_COINS)
        self.lightning = 0.0
        self.bed_lv = 1
        self.bed_hp = float(BED_HP)
        self.sleeping = False
        self.furn = {}
        self.tech.reset(3)
        self.alive0 = True
        self.coop_door_contrib = [0, 0, 0, 0]
        self.coop_door_paid = [0.0, 0.0, 0.0, 0.0]
        self.coop_kills = [0, 0, 0, 0]
        self.coop_coin_pool = [0.0, 0.0, 0.0, 0.0]
        self.coop_coin_cd = [COIN_BURST_EVERY] * 4
        self.coop_pick = ["gun", "gun", "gun", "gun"]
        self.coop_auto_cd = [2.0, 2.0, 2.0, 2.0]
        # 客人玩家（1~3 号座位）：完整房状态，床/炮台都在公共屋里
        for seat in range(1, 4):
            room = self.ai[seat - 1]
            if self.coop_active[seat]:
                room["active"] = True
                room["alive"] = True
                room["human"] = True
                room["auto"] = False
                room["name"] = self.coop_names[seat]
                room["color"] = COOP_COLORS[seat]
                room["coins"] = float(START_COINS)
                room["bed_lv"] = 1
                room["bed_hp"] = float(BED_HP)
                self._seat_to_full(room)      # 建 furn 字典 / 科研 / 闪电
                room["coins"] = float(START_COINS)
                room["bed_lv"] = 1
                room["bed_hp"] = float(BED_HP)
                room["sleeping"] = False
                room["auto"] = False
                room["furn"] = {}
                room["lightning"] = 0.0
                room["tech"].reset(3)
                room["pick"] = "gun"
                room["msg"] = "合作守门"
                room["think"] = self.rng.uniform(1.5, 3.0)
                room["fx"] = []
                room["fx_cd"] = 0.0
                room["hit"] = 0.0
                room["box"] = None
                room["box_cd"] = self.rng.uniform(BOX_SPAWN_MIN, BOX_SPAWN_MAX)
                room["door_lv"] = 1
                room["door_hp"] = float(DOOR_HP)
                room["active"] = True
                room["alive"] = True
                room["human"] = True
                self._seat_sync(room)
            else:
                room["active"] = False
                room["alive"] = False
                room["human"] = False
                room["auto"] = False
                room["msg"] = "空位"
        self.door_lv = 1
        self.door_hp = float(self.door_max)
        n = max(1, sum(1 for a in self.coop_active if a))
        self.coop_scale = 1.0 + 0.85 * (n - 1)      # 4 人：鬼血 ×3.55
        self.coop_atk_scale = 1.0 + 0.30 * (n - 1)  # 4 人：鬼攻 ×1.90
        self.phase = "prep"
        self.night = 0
        self.timer = float(PREP_TIME)
        self.kills = 0
        self.ghosts = []
        self.spawn_left = 0
        self.spawn_plan = []
        self.spawn_cd = 0.0
        self.bullets = []
        self.zaps = []
        self.blasts = []
        self.sparks = []
        self.flashes = []
        self.box = None
        self.box_cd = self.rng.uniform(18.0, 26.0)
        self.uid = 1
        self.events = []
        self.msg = ("👥 4 人合作守门：共守一扇公共门，每人独立金币 / 自己的床 / 自己的炮台；"
                    "鬼从走廊来砸门，门破进屋拆床——谁不修门，谁就是内鬼")
        self._coop_announce("wave", "👥 4 人合作守门",
                            "共守公共门，谁不修门谁是内鬼")

    # ---------- 合作模式的读写小助手（seat 0 = 房主属性，1~3 = self.ai 里的玩家） ----------
    def _coop_is_active(self, seat):
        seat = int(seat)
        if seat == 0:
            return True
        return 1 <= seat <= 3 and bool(self.ai[seat - 1].get("active", False))

    def _coop_alive(self, seat):
        seat = int(seat)
        if seat == 0:
            return bool(getattr(self, "alive0", True)) and self.bed_hp > 0
        if not (1 <= seat <= 3):
            return False
        r = self.ai[seat - 1]
        return (bool(r.get("active", False)) and bool(r.get("alive", False))
                and r.get("bed_hp", 0) > 0)

    def _coop_active_seats(self):
        return [s for s in range(4) if self._coop_is_active(s)]

    def _coop_alive_seats(self):
        return [s for s in range(4) if self._coop_alive(s)]

    def coop_name(self, seat):
        seat = int(seat)
        return self.coop_names[seat] if 0 <= seat < 4 else "?"

    def coop_color(self, seat):
        seat = int(seat)
        return COOP_COLORS[seat] if 0 <= seat < 4 else "#ffffff"

    def _coop_furn(self, seat):
        if int(seat) == 0:
            return self.furn
        r = self.ai[int(seat) - 1]
        if not isinstance(r.get("furn"), dict):
            self._seat_to_full(r)
        return r["furn"]

    def _coop_tech(self, seat):
        if int(seat) == 0:
            return self.tech
        r = self.ai[int(seat) - 1]
        if r.get("tech") is None:
            self._seat_to_full(r)
        return r["tech"]

    def _coop_coins(self, seat):
        if int(seat) == 0:
            return self.coins
        return self.ai[int(seat) - 1].get("coins", 0.0)

    def _coop_add_coins(self, seat, d):
        if int(seat) == 0:
            self.coins += d
        else:
            r = self.ai[int(seat) - 1]
            r["coins"] = r.get("coins", 0.0) + d

    def _coop_light(self, seat):
        if int(seat) == 0:
            return self.lightning
        return self.ai[int(seat) - 1].get("lightning", 0.0)

    def _coop_add_light(self, seat, d):
        if int(seat) == 0:
            self.lightning += d
        else:
            r = self.ai[int(seat) - 1]
            r["lightning"] = r.get("lightning", 0.0) + d

    def _coop_bed_lv(self, seat):
        if int(seat) == 0:
            return self.bed_lv
        return self.ai[int(seat) - 1].get("bed_lv", 1)

    def _coop_bed_hp(self, seat):
        if int(seat) == 0:
            return self.bed_hp
        return self.ai[int(seat) - 1].get("bed_hp", 0.0)

    @staticmethod
    def _coop_bed_max_lv(lv):
        return BED_HP * (1 + BED_HP_STEP * (max(1, int(lv)) - 1))

    def _coop_bed_max(self, seat):
        return self._coop_bed_max_lv(self._coop_bed_lv(seat))

    def _coop_sleeping(self, seat):
        if int(seat) == 0:
            return bool(self.sleeping)
        return bool(self.ai[int(seat) - 1].get("sleeping", True))

    def _coop_set_sleeping(self, seat, val):
        if int(seat) == 0:
            self.sleeping = bool(val)
        else:
            self.ai[int(seat) - 1]["sleeping"] = bool(val)

    def _coop_income(self, seat):
        lv = self._coop_bed_lv(seat)
        base = BED_INCOME * (1 + BED_INCOME_STEP * (lv - 1))
        t = self._coop_tech(seat)
        mul = (SLEEP_MULT if self._coop_sleeping(seat) else 1.0)
        return base * mul * (t.gold_mul if t is not None else 1.0)

    def _coop_bolt_rate(self, seat):
        if int(seat) == 0:
            return self.bolt_rate
        return self.seat_bolt_rate(self.ai[int(seat) - 1])

    def _coop_note(self, seat, text):
        """把一条短消息记在玩家自己那一侧（房主侧界面直接看 msg_var，客人靠 toast）"""
        if int(seat) == 0:
            return
        r = self.ai[int(seat) - 1]
        r["msg"] = str(text)[:12]

    def _coop_announce(self, kind, title, sub=""):
        """给客户端广播的一条横幅事件（带递增 seq，客户端只显示没看过的）"""
        self.coop_seq += 1
        self.coop_fx.append({"seq": self.coop_seq, "kind": kind,
                             "title": title, "sub": sub})
        if len(self.coop_fx) > 24:
            self.coop_fx = self.coop_fx[-24:]

    def _coop_slot_owner(self, idx):
        if idx is None:
            return None
        for s in self._coop_active_seats():
            if idx in self._coop_furn(s):
                return s
        return None

    def coop_nearest_slot(self, x, y, limit=64):
        best, bd = None, limit
        for i, (sx, sy) in enumerate(COOP_SLOTS):
            d = math.hypot(sx - x, sy - y)
            if d <= bd:
                best, bd = i, d
        return best

    def _coop_bed_at(self, x, y):
        for s in self._coop_active_seats():
            bx, by = COOP_BED_POS[s]
            if abs(x - bx) <= COOP_BED_W / 2 + 6 and abs(y - by) <= COOP_BED_H / 2 + 6:
                return s
        return None

    def _coop_free_slot(self):
        empty = [i for i in range(len(COOP_SLOTS))
                 if self._coop_slot_owner(i) is None]
        if not empty:
            return None
        empty.sort(key=lambda i: (COOP_SLOTS[i][0] - DOOR_X) ** 2
                   + (COOP_SLOTS[i][1] - DOOR_Y) ** 2)
        return empty[0]

    def coop_dropout(self, seat):
        """客人中途掉线：床和炮台都留着，交给 AI 托管（不拆掉队友的家当）"""
        seat = int(seat)
        if not (1 <= seat <= 3):
            return
        room = self.ai[seat - 1]
        if not room.get("active", False):
            return
        room["human"] = False
        room["auto"] = True
        room["msg"] = "掉线托管"
        room["think"] = 0.5

    # ---------- 玩家操作（房主 seat 0 和客人 1~3 走同一套） ----------
    def coop_action(self, seat, act):
        try:
            seat = int(seat)
        except Exception:
            return False, "座位不对"
        if not (0 <= seat <= 3) or not self._coop_is_active(seat):
            return False, "这个位置现在没有玩家"
        if self.phase == "over":
            return False, "这一局已经结束了，等房主重开"
        act = str(act or "")
        if act.startswith("pick:"):
            k = act.split(":", 1)[1]
            if k not in FURN:
                return False, "没有这种设施"
            self.coop_pick[seat] = k
            return True, f"当前要摆：{BUILD_ICON.get(k, '')} {FURN[k]['name']}"
        if act == "auto":
            if seat == 0:
                return False, "房主自己操作，不能 AI 托管"
            room = self.ai[seat - 1]
            room["auto"] = not room.get("auto", False)
            room["msg"] = "托管中" if room["auto"] else "手动操作"
            room["think"] = 0.4
            return True, ("🤖 AI 托管已开，房主帮你点" if room["auto"]
                          else "🎮 已收回手动操作")
        if not self._coop_alive(seat):
            return False, "你的床已经被拆了，正在观战"
        if act == "sleep":
            cur = self._coop_sleeping(seat)
            self._coop_set_sleeping(seat, not cur)
            return True, ("😴 躺下了：产金 ×%.0f" % SLEEP_MULT if not cur
                          else "😴 起床了")
        if act == "bed":
            return self.coop_bed_up(seat)
        if act == "door":
            return self.coop_door(seat)
        if act.startswith("tech:"):
            return self.coop_tech(seat, act.split(":", 1)[1])
        if act.startswith("click:") or act.startswith("rclick:"):
            right = act.startswith("r")
            try:
                _op, xs, ys = act.split(":", 2)
                x, y = float(xs), float(ys)
            except Exception:
                return False, "位置不对"
            return self.coop_click(seat, x, y, right)
        if act.startswith("build:") or act in ("gun", "mine"):
            k = act.split(":", 1)[1] if ":" in act else act
            if k not in FURN:
                return False, "没有这种设施"
            idx = self._coop_free_slot()
            if idx is None:
                return False, "屋里摆满了"
            return self.coop_build(seat, idx, k)
        if act.startswith("upg:") or act == "gun_up":
            k = act.split(":", 1)[1] if ":" in act else "gun"
            if k not in FURN:
                return False, "没有这种设施"
            cand = [b for b in self._coop_furn(seat).values() if b["kind"] == k]
            if not cand:
                return False, f"还没有{FURN[k]['name']}，先造一个"
            lo = min(cand, key=lambda b: b["lv"])
            return self.coop_upgrade(seat, lo["slot"])
        if act.startswith("sell:"):
            k = act.split(":", 1)[1]
            cand = [b for b in self._coop_furn(seat).values() if b["kind"] == k]
            if not cand:
                return False, "没有可拆的"
            lo = min(cand, key=lambda b: b["lv"])
            return self.coop_remove(seat, lo["slot"])
        return False, "不认识这个操作"

    def coop_click(self, seat, x, y, right=False):
        if not self._coop_alive(seat):
            return False, "你的床已经被拆了，正在观战"
        if not right and self.box is not None and math.hypot(
                self.box["x"] - x, self.box["y"] - y) <= 30:
            return self._coop_open_box(seat)
        idx = self.coop_nearest_slot(x, y)
        if right:
            if idx is None:
                return False, "这里没有设施可拆"
            owner = self._coop_slot_owner(idx)
            if owner is None:
                return False, "这里没有设施可拆"
            if owner != seat:
                return False, f"这是 {self.coop_name(owner)} 的设施，不能拆"
            return self.coop_remove(seat, idx)
        if idx is not None:
            owner = self._coop_slot_owner(idx)
            if owner is not None:
                if owner == seat:
                    return self.coop_upgrade(seat, idx)
                return False, f"这是 {self.coop_name(owner)} 的设施，让 TA 自己升"
            kind = self.coop_pick[seat] if 0 <= seat < 4 else "gun"
            return self.coop_build(seat, idx, kind)
        bs = self._coop_bed_at(x, y)
        if bs is not None:
            if bs == seat:
                return self.coop_bed_up(seat)
            return False, f"这是 {self.coop_name(bs)} 的床，不能动"
        return False, "点公共房间的空格子摆设施，点自己的床升床"

    def coop_build(self, seat, idx, kind):
        if not (0 <= idx < len(COOP_SLOTS)):
            return False, "位子不对"
        owner = self._coop_slot_owner(idx)
        if owner is not None:
            return False, f"这个格子已经有 {self.coop_name(owner)} 的设施了"
        spec = FURN.get(kind)
        if spec is None:
            return False, "没有这种设施"
        have = self._coop_coins(seat)
        if have < spec["cost"]:
            return False, f"金币不够（{spec['name']}要 {spec['cost']}）"
        bolt = spec.get("bolt", 0)
        if bolt and self._coop_light(seat) + 1e-9 < bolt:
            return False, f"闪电不够（要 ⚡{bolt}，先造游戏机）"
        self._coop_add_coins(seat, -spec["cost"])
        if bolt:
            self._coop_add_light(seat, -bolt)
        self._coop_furn(seat)[idx] = {
            "kind": kind, "lv": 1, "hp": float(spec["hp"]),
            "max": float(spec["hp"]), "cd": 0.0, "slot": idx,
            "gslot": coop_slot_to_global(idx), "hit": 0.0, "owner": seat}
        self._coop_note(seat, f"放好了{spec['name']}")
        return True, (f"{BUILD_ICON.get(kind, '')} 放好了{spec['name']}"
                      + (f"（耗⚡{bolt}）" if bolt else f"（{spec['cost']} 金币）")
                      + f" · 余 {int(self._coop_coins(seat))}")

    def coop_upgrade(self, seat, idx):
        furn = self._coop_furn(seat)
        b = furn.get(idx)
        if not b:
            return False, "这里什么都没有"
        if b.get("owner", seat) != seat:
            return False, "这不是你的设施"
        spec = FURN[b["kind"]]
        if spec.get("mine"):
            if b["lv"] >= MINE_MAX_LV:
                return False, f"矿场已经满级（Lv{MINE_MAX_LV}）"
            bolts = self.mine_up_bolt(b["lv"])
            if self._coop_light(seat) + 1e-9 < bolts:
                return False, f"闪电不够（要 ⚡{bolts}，矿场只能靠闪电升级）"
            self._coop_add_light(seat, -bolts)
            b["lv"] += 1
            b["max"] += 25
            b["hp"] = b["max"]
            tier = MINE_TIERS[b["lv"] - 1][0]
            self._coop_note(seat, f"矿场升级成{tier}")
            return True, (f"⛏ 矿场升级成{tier}（耗⚡{bolts}）："
                          f"{self.mine_income(b['lv']):.1f}/秒")
        cost = int(spec["cost"] * 0.7) * b["lv"]
        if self._coop_coins(seat) < cost:
            return False, f"金币不够（升级{spec['name']}要 {cost}）"
        self._coop_add_coins(seat, -cost)
        b["lv"] += 1
        b["max"] += 30
        b["hp"] = b["max"]
        self._coop_note(seat, f"{spec['name']}升到 {b['lv']} 级")
        return True, f"{BUILD_ICON.get(b['kind'], '')} {spec['name']}升到 Lv{b['lv']}（花 {cost}）"

    def coop_remove(self, seat, idx):
        furn = self._coop_furn(seat)
        b = furn.get(idx)
        if not b:
            return False, "这里什么都没有"
        if b.get("owner", seat) != seat:
            return False, "这不是你的设施"
        furn.pop(idx, None)
        spec = FURN[b["kind"]]
        if spec.get("mine"):
            self._coop_add_light(seat, 1)
            self._coop_note(seat, "拆掉矿场")
            return True, "⛏ 拆掉矿场，返还 ⚡1"
        back = spec["cost"] // 2
        self._coop_add_coins(seat, back)
        self._coop_note(seat, f"拆掉{spec['name']}")
        return True, f"拆掉{spec['name']}，返还 {back}"

    def coop_bed_up(self, seat):
        lv = self._coop_bed_lv(seat)
        if lv >= MAX_BED_LV:
            return False, f"床已经满级（Lv{MAX_BED_LV}）"
        cost = int(BED_UP_COST * BED_UP_COST_MULT ** (lv - 1))
        bolts = BED_LV_COST.get(lv, 0)
        if self._coop_coins(seat) < cost:
            return False, f"金币不够（升床要 {cost}）"
        if bolts and self._coop_light(seat) + 1e-9 < bolts:
            return False, f"闪电不够（要 ⚡{bolts}，去造游戏机）"
        old = self._coop_bed_max(seat)
        self._coop_add_coins(seat, -cost)
        if bolts:
            self._coop_add_light(seat, -bolts)
        if int(seat) == 0:
            self.bed_lv += 1
            self.bed_hp = min(self.bed_max, self.bed_hp + (self.bed_max - old))
        else:
            r = self.ai[int(seat) - 1]
            r["bed_lv"] = int(r.get("bed_lv", 1)) + 1
            r["bed_hp"] = min(self._coop_bed_max(seat),
                              r.get("bed_hp", 0.0) + (self._coop_bed_max(seat) - old))
        self._coop_note(seat, f"床升到 {lv + 1} 级")
        return True, (f"🛏 {self.coop_name(seat)} 的床升到 Lv{lv + 1}：产金 "
                      f"{self._coop_income(seat):.1f}/秒，耐久 {int(self._coop_bed_max(seat))}")

    def coop_door(self, seat):
        """公共门：破烂了重建 / 掉血修 32% / 满血升下一级 —— 全花操作者自己的金币"""
        if self.door_hp <= 0:
            cost = DOOR_REBUILD_COST
            if self._coop_coins(seat) < cost:
                return False, f"金币不够（重建公共门要 {cost}）"
            self._coop_add_coins(seat, -cost)
            self.door_hp = float(self.door_max)
            verb = "重建了公共门"
            sub = f"公共门重新装上了（{int(self.door_hp)} 耐久）"
        elif self.door_hp < self.door_max - 0.5:
            cost = int(DOOR_REPAIR_COST * self.door_lv)
            if self._coop_coins(seat) < cost:
                return False, f"金币不够（修公共门要 {cost}）"
            heal = min(self.door_max - self.door_hp, self.door_max * DOOR_REPAIR_RATE)
            self._coop_add_coins(seat, -cost)
            self.door_hp = min(self.door_max, self.door_hp + heal)
            verb = "修了公共门"
            sub = f"修门 +{int(heal)} 耐久（{int(self.door_hp)}/{int(self.door_max)}）"
        else:
            if self.door_lv >= MAX_DOOR_LV:
                return False, f"公共门已经满级（Lv{MAX_DOOR_LV}）"
            cost = int(DOOR_UP_COST * DOOR_UP_COST_MULT ** (self.door_lv - 1))
            bolts = DOOR_LV_COST.get(self.door_lv, 0)
            if self._coop_coins(seat) < cost:
                return False, f"金币不够（升公共门要 {cost}）"
            if bolts and self._coop_light(seat) + 1e-9 < bolts:
                return False, f"闪电不够（要 ⚡{bolts}，去造游戏机）"
            self._coop_add_coins(seat, -cost)
            if bolts:
                self._coop_add_light(seat, -bolts)
            self.door_lv += 1
            self.door_hp = float(self.door_max)
            verb = f"升门 → Lv{self.door_lv}"
            sub = f"花了 {cost} 金币，公共门 {int(self.door_hp)}/{int(self.door_max)}"
        self.coop_door_contrib[seat] += 1
        self.coop_door_paid[seat] += cost
        nm = self.coop_name(seat)
        self.events.append({"type": "coop_door", "name": nm, "verb": verb, "sub": sub})
        self._coop_announce("wave", f"🔑 {nm} {verb}", sub + " · 修门榜 +1")
        self._coop_note(seat, f"{verb}")
        return True, f"🔑 {nm} {verb}：{sub}（花 {cost} 金币）"

    def coop_tech(self, seat, key):
        t = self._coop_tech(seat)
        ok, info = t.upgrade(key)
        if ok:
            if key == "door" and self.door_hp > 0:
                self.door_hp = min(self.door_max, self.door_hp + DOOR_HP * 0.10)
            self._coop_note(seat, info[:12])
            self.events.append({"type": "coop_tech", "seat": seat, "text": info})
        return ok, info

    def _coop_open_box(self, seat):
        bx, by = self.box["x"], self.box["y"]
        self.box = None
        roll = self.rng.choices(
            ["coins", "coins", "lightning", "door", "bed", "repair", "gun"],
            weights=[26, 22, 14, 12, 12, 7, 7], k=1)[0]
        if roll == "coins":
            n = self.rng.randint(150, 420)
            self._coop_add_coins(seat, n)
            text = f"💰 金币大礼包 +{n}"
        elif roll == "lightning":
            n = self.rng.randint(3, 8)
            self._coop_add_light(seat, n)
            text = f"⚡ 一袋闪电 +{n}"
        elif roll == "door" and self.door_lv < MAX_DOOR_LV:
            self.door_lv += 1
            self.door_hp = float(self.door_max)
            self.coop_door_contrib[seat] += 1
            text = f"🔑 公共门白嫖一级 → Lv{self.door_lv}"
        elif roll == "bed" and self._coop_bed_lv(seat) < MAX_BED_LV:
            old = self._coop_bed_max(seat)
            if int(seat) == 0:
                self.bed_lv += 1
                self.bed_hp = min(self.bed_max, self.bed_hp + (self.bed_max - old))
            else:
                r = self.ai[int(seat) - 1]
                r["bed_lv"] = int(r.get("bed_lv", 1)) + 1
                r["bed_hp"] = min(self._coop_bed_max(seat),
                                  r.get("bed_hp", 0.0) + (self._coop_bed_max(seat) - old))
            text = f"🛏 床白嫖一级 → Lv{self._coop_bed_lv(seat)}"
        elif roll == "repair":
            self.door_hp = float(self.door_max)
            self.coop_door_contrib[seat] += 1
            text = "🔧 公共门被免费修满"
        else:
            idx = self._coop_free_slot()
            if idx is not None:
                spec = FURN["gun"]
                self._coop_furn(seat)[idx] = {
                    "kind": "gun", "lv": 2, "hp": float(spec["hp"]),
                    "max": float(spec["hp"]), "cd": 0.0, "slot": idx,
                    "gslot": coop_slot_to_global(idx), "hit": 0.0, "owner": seat}
                text = "🔫 白送一台 2 级炮台"
            else:
                self._coop_add_coins(seat, 120)
                text = "屋里摆满了，折算 💰+120"
        self.events.append({"type": "box", "x": bx, "y": by, "text": text})
        self._coop_announce("wave", "🎁 好运盲盒", f"{self.coop_name(seat)}：{text}")
        return True, f"🎁 好运盲盒：{text}"

    # ---------- 合作模式：AI 托管（掉线 / 主动托管都靠它） ----------
    def _coop_auto_act(self, seat):
        if not self._coop_alive(seat):
            return
        coins = self._coop_coins(seat)
        light = self._coop_light(seat)
        furn = self._coop_furn(seat)
        # 1) 公共门救命：破了先重建，残血修
        if self.door_hp <= 0 and coins >= DOOR_REBUILD_COST:
            self.coop_door(seat)
            return
        dmax = self.door_max
        if 0 < self.door_hp < dmax * 0.55:
            cost = int(DOOR_REPAIR_COST * self.door_lv)
            if coins >= cost + 20:
                self.coop_door(seat)
                return
        # 2) 先把炮台补到 2~4 台
        guns = [b for b in furn.values() if b["kind"] == "gun"]
        want = min(4, 2 + self.night // 2)
        if len(guns) < want and coins >= FURN["gun"]["cost"]:
            idx = self._coop_free_slot()
            if idx is not None and self.coop_build(seat, idx, "gun")[0]:
                return
        # 3) 经济：游戏机 → 矿场 → 升矿
        arcs = [b for b in furn.values() if FURN[b["kind"]].get("gen")]
        mines = [b for b in furn.values() if FURN[b["kind"]].get("mine")]
        if not arcs and coins >= FURN["game"]["cost"] + 80:
            idx = self._coop_free_slot()
            if idx is not None and self.coop_build(seat, idx, "game")[0]:
                return
        if arcs and len(mines) < 3 and light >= MINE_BOLT_COST:
            idx = self._coop_free_slot()
            if idx is not None and self.coop_build(seat, idx, "mine")[0]:
                return
        lo_m = [b for b in mines if b["lv"] < MINE_MAX_LV]
        if lo_m and light >= self.mine_up_bolt(min(b["lv"] for b in lo_m)):
            lo_slot = min(lo_m, key=lambda b: b["lv"])["slot"]
            if self.coop_upgrade(seat, lo_slot)[0]:
                return
        # 4) 升炮台
        if guns:
            lo = min(guns, key=lambda b: b["lv"])
            cost = int(FURN["gun"]["cost"] * 0.7) * lo["lv"]
            if coins >= cost + 30 and self.coop_upgrade(seat, lo["slot"])[0]:
                return
        # 5) 科研
        t = self._coop_tech(seat)
        if t.points > 0:
            for key in ("gold", "door", "rate"):
                c = t.cost(key)
                if c is not None and t.points >= c and self.coop_tech(seat, key)[0]:
                    return
        # 6) 床 / 公共门升级
        lv = self._coop_bed_lv(seat)
        if lv < MAX_BED_LV:
            cost = int(BED_UP_COST * BED_UP_COST_MULT ** (lv - 1))
            bolts = BED_LV_COST.get(lv, 0)
            if coins >= cost + 40 and light + 1e-9 >= bolts and self.coop_bed_up(seat)[0]:
                return
        if self.door_hp >= self.door_max - 0.5 and self.door_lv < MAX_DOOR_LV:
            cost = int(DOOR_UP_COST * DOOR_UP_COST_MULT ** (self.door_lv - 1))
            bolts = DOOR_LV_COST.get(self.door_lv, 0)
            if coins >= cost + 80 and light + 1e-9 >= bolts and self.coop_door(seat)[0]:
                return
        r = self.ai[int(seat) - 1] if int(seat) > 0 else None
        if r is not None:
            r["msg"] = "托管中"

    # ---------- 合作模式：一步模拟 ----------
    def _coop_spawn_box(self):
        for _ in range(50):
            x = self.rng.uniform(240, 288)
            y = self.rng.uniform(60, 370)
            if any(math.hypot(x - bx, y - by) < 70 for bx, by in COOP_BED_POS):
                continue
            if x > DOOR_X - 60 and abs(y - DOOR_Y) < 80:
                continue
            return {"x": x, "y": y, "life": BOX_LIFE}
        return None

    def _coop_start_night(self):
        if self.phase == "over":
            return
        self.phase = "fight"
        self.night += 1
        self.night_t = 0.0
        self.night_killed = False
        self.night_escaped = False
        self.coop_night_kills = 0
        base = self.night_kind(self.night)
        cnt = 1 + min(2, (self.night - 1) // 3)     # 第 4 夜起 2 只，第 7 夜起 3 只
        plan = [base]
        extras = ("small", "fast")
        for i in range(cnt - 1):
            plan.append(extras[i % 2])
        self.spawn_plan = plan
        self.spawn_left = len(plan)
        self.spawn_cd = 0.5
        self.coop_night_total = len(plan)
        names = "、".join(GHOSTS[k]["name"] for k in plan)
        self.events.append({"type": "wave", "n": self.night, "lv": self.night,
                            "kind": base, "count": cnt, "target": 0,
                            "healed": bool(self.escaped), "names": names})
        self.msg = f"第 {self.night} 夜：{names} 来了，守住公共门！"
        self._coop_announce("wave", f"第 {self.night} 夜",
                            f"{cnt} 只鬼（{names}）从走廊来砸公共门了！")

    def _coop_spawn(self):
        kind = self.spawn_plan.pop(0) if self.spawn_plan else "small"
        spec = GHOSTS[kind]
        n = max(1, self.night)
        hp = (GHOST_HP * (GHOST_HP_MULT ** (n - 1)) * spec["hp"]
              * getattr(self, "coop_scale", 1.0))
        atk = (GHOST_DPS * (GHOST_DPS_MULT ** (n - 1)) * spec["atk"]
               * getattr(self, "coop_atk_scale", 1.0))
        rr = spec["r"] + min(7, n * 0.35)
        self.ghosts.append({
            "kind": kind, "lv": n, "uid": self.uid, "room": 0,
            "x": float(ROOM_W) + self.rng.uniform(30, 110),
            "y": DOOR_Y + self.rng.uniform(-DOOR_HALF + 30, DOOR_HALF - 30),
            "stopx": self.ghost_stop(rr) + self.rng.uniform(2, 12),
            "hp": hp, "max": hp, "atk": atk,
            "spd": (GHOST_SPD + GHOST_SPD_PER_NIGHT * n) * spec["spd"],
            "r": rr, "reward": int((8 + 4 * n) * spec["reward"]),
            "hit": 0.0, "stun": 0.0,
            "fleeing": False, "escape_x": float(GHOST_ESCAPE_X),
            "last_hit": None, "target_seat": None,
        })
        self.spawn_left -= 1
        self.uid += 1

    def _coop_slow_factor(self, gh):
        for s in self._coop_active_seats():
            if not self._coop_alive(s):
                continue
            for b in self._coop_furn(s).values():
                if b["kind"] != "spike":
                    continue
                sx, sy = COOP_SLOTS[b["slot"]]
                if math.hypot(gh["x"] - sx, gh["y"] - sy) <= FURN["spike"]["range"] + 40:
                    return FURN["spike"]["slow"]
        return 1.0

    def _coop_pick_bed(self, gh):
        alive = self._coop_alive_seats()
        if not alive:
            return None
        cur = gh.get("target_seat")
        if cur in alive:
            return cur
        idx = (self.night + int(gh.get("uid", 0))) % len(alive)
        gh["target_seat"] = alive[idx]
        return gh["target_seat"]

    def _coop_damage_bed(self, seat, dmg):
        if not self._coop_alive(seat):
            return
        if int(seat) == 0:
            self.bed_hp -= dmg
            if self.bed_hp <= 0:
                self.bed_hp = 0.0
                self.sleeping = False
                was = bool(getattr(self, "alive0", True))
                self.alive0 = False
                if was:
                    self.msg = "你的床被拆了！继续观战，队友还在守"
                    self.events.append({"type": "host_down"})
                    self._coop_announce("door_break",
                                        f"{self.coop_names[0]} 的床被拆了",
                                        "TA 出局了，队友继续守")
            return
        r = self.ai[int(seat) - 1]
        r["bed_hp"] = r.get("bed_hp", 0.0) - dmg
        if r["bed_hp"] <= 0:
            r["bed_hp"] = 0.0
            r["alive"] = False
            r["sleeping"] = False
            r["msg"] = "床被拆了"
            nm = self.coop_names[int(seat)]
            self.events.append({"type": "ai_dead", "idx": int(seat) - 1, "name": nm})
            self._coop_announce("door_break", f"{nm} 的床被拆了", "TA 出局了，队友继续守")

    def _coop_update_flee(self, gh, dt):
        gh["y"] += (DOOR_Y - gh["y"]) * min(1.0, dt * 2.2)
        gh["x"] += gh["spd"] * GHOST_FLEE_SPD * dt
        if gh["x"] < gh.get("escape_x", GHOST_ESCAPE_X):
            return
        gh["escaped"] = True
        self.night_escaped = True
        self.escaped += 1
        self.events.append({"type": "escape", "x": gh["x"], "y": gh["y"]})
        self._coop_announce("door_break", "鬼 逃 了", "它回巢回血了，下一夜满血回来")

    def _coop_update_ghosts(self, dt):
        rage = self.rage_mult()
        for gh in self.ghosts:
            if gh.get("escaped"):
                continue
            if gh.get("hit", 0.0) > 0:
                gh["hit"] = max(0.0, gh["hit"] - dt)
            if gh.get("stun", 0.0) > 0:
                gh["stun"] = max(0.0, gh["stun"] - dt)
                continue
            if gh.get("fleeing"):
                self._coop_update_flee(gh, dt)
                continue
            if gh.get("hp", 0) > 0 and gh["hp"] <= gh["max"] * GHOST_FLEE_AT:
                gh["fleeing"] = True
                self.msg = "鬼要跑了！补刀，别让它逃出走廊！"
                self.events.append({"type": "flee", "x": gh["x"], "y": gh["y"]})
                self._coop_announce("door_break", "鬼 要 跑 了",
                                    "它只剩一口气，补刀！别让它逃出走廊")
                self._coop_update_flee(gh, dt)
                continue
            spd = gh["spd"] * self._coop_slow_factor(gh)
            # 1) 在门外走廊：门还活着就砸公共门
            if gh["x"] > DOOR_X + 24:
                if self.door_hp > 0:
                    if gh["x"] > gh["stopx"]:
                        gh["x"] = max(gh["stopx"], gh["x"] - spd * dt)
                    else:
                        self.door_hp -= gh["atk"] * rage * dt
                        self.flash = 0.10
                        if self.door_hp <= 0:
                            self.door_hp = 0.0
                            self.msg = "公共门被砸开了！鬼进屋拆床了，快修门 / 重建！"
                            self.events.append({"type": "door_break"})
                            self._coop_announce("door_break", "公 共 门 破 了",
                                                "鬼进屋拆床了！有钱的快修门 / 重建")
                    continue
                # 门已破：先对齐门洞，再往屋里走
                dy = DOOR_Y - gh["y"]
                if abs(dy) > 4:
                    gh["y"] += max(-spd * dt, min(spd * dt, dy))
                gh["x"] -= spd * dt
                continue
            # 2) 已经进屋：追着某位玩家的床砸（床拆光就全队输）
            seat = self._coop_pick_bed(gh)
            if seat is None:
                continue
            bx, by = COOP_BED_POS[seat]
            dx, dy = bx - gh["x"], by - gh["y"]
            d = math.hypot(dx, dy) or 1.0
            reach = COOP_BED_W / 2 + gh["r"] + 4
            # 留 0.6px 容差：贴着床沿时浮点误差会导致 d 永远差一点点、卡在床边不咬床
            if d > reach + 0.6:
                step = min(spd * dt, d - reach)
                gh["x"] += dx / d * step
                gh["y"] += dy / d * step
            else:
                self._coop_damage_bed(seat, gh["atk"] * rage * dt)
                self.flash = 0.12

    def _coop_update_furn(self, dt):
        """四位玩家的所有炮台 / 电磁塔 / 陷阱一起打鬼"""
        for s in self._coop_active_seats():
            if not self._coop_alive(s):
                continue
            t = self._coop_tech(s)
            cd_mul = t.cd_mul if t is not None else 1.0
            furn = self._coop_furn(s)
            for b in list(furn.values()):
                spec = FURN[b["kind"]]
                if b.get("hit", 0.0) > 0:
                    b["hit"] = max(0.0, b["hit"] - dt)
                if spec.get("gen") or spec.get("mine"):
                    continue
                b["cd"] = max(0.0, b.get("cd", 0.0) - dt)
                if b["cd"] > 0:
                    continue
                sx, sy = COOP_SLOTS[b["slot"]]
                rng = spec["range"] + (40 if b["kind"] == "spike" else COOP_RANGE_BONUS)
                ht = [gh for gh in self.ghosts
                      if not gh.get("escaped") and gh.get("hp", 0) > 0
                      and math.hypot(gh["x"] - sx, gh["y"] - sy) <= rng]
                if not ht:
                    continue
                dmg = spec["dmg"] * b["lv"]
                if b["kind"] == "spike":
                    nearest = min(ht, key=lambda g: math.hypot(g["x"] - sx, g["y"] - sy))
                    nearest["hp"] -= dmg
                    nearest["hit"] = 0.12
                    nearest["last_hit"] = s
                elif b["kind"] == "bolt":
                    nearest = min(ht, key=lambda g: math.hypot(g["x"] - sx, g["y"] - sy))
                    nearest["hp"] -= dmg
                    nearest["hit"] = 0.12
                    nearest["stun"] = max(nearest.get("stun", 0.0), spec["stun"])
                    nearest["last_hit"] = s
                    self.zaps.append({"x0": sx, "y0": sy - 4, "x1": nearest["x"],
                                      "y1": nearest["y"], "life": 0.16, "lv": b["lv"]})
                else:
                    nearest = min(ht, key=lambda g: math.hypot(g["x"] - sx, g["y"] - sy))
                    ux, uy = nearest["x"] - sx, nearest["y"] - sy
                    ud = math.hypot(ux, uy) or 1.0
                    self.flashes.append({"x": sx + ux / ud * 20, "y": sy + uy / ud * 20,
                                         "life": 0.09, "color": spec["color"],
                                         "lv": b["lv"]})
                    self.bullets.append({
                        "x": sx + ux / ud * 18, "y": sy + uy / ud * 18,
                        "dx": ux / ud, "dy": uy / ud,
                        "tx": nearest["x"], "ty": nearest["y"],
                        "spd": 430.0, "dmg": dmg, "uid": nearest["uid"],
                        "lv": b["lv"], "owner": s,
                        "aoe": bool(spec["aoe"]), "radius": 42.0,
                        "color": ("#ffe066" if spec["aoe"]
                                  else GUN_TIER_COLORS[gun_tier(b["lv"])]),
                    })
                b["cd"] = spec["cd"] * cd_mul

    def _step_coop(self, dt):
        if self.phase == "over":
            return
        dt = max(0.0, min(0.2, dt))
        self.t += dt
        # 每位玩家独立经济：床产金（攒一阵冒一次） + 矿场 + 游戏机产闪电 + AI 托管
        for s in self._coop_active_seats():
            if not self._coop_alive(s):
                continue
            self.coop_coin_pool[s] += self._coop_income(s) * dt
            self.coop_coin_cd[s] -= dt
            if self.coop_coin_cd[s] <= 0:
                n = int(self.coop_coin_pool[s])
                if n >= COIN_BURST_MIN:
                    self.coop_coin_pool[s] -= n
                    self._coop_add_coins(s, n)
                    self.events.append({"type": "coop_coin", "seat": s, "value": n})
                else:
                    self.coop_coin_pool[s] = max(0.0, self.coop_coin_pool[s])
                self.coop_coin_cd[s] = COIN_BURST_EVERY
            self._coop_add_light(s, self._coop_bolt_rate(s) * dt)
            t = self._coop_tech(s)
            gmul = t.gold_mul if t is not None else 1.0
            for b in list(self._coop_furn(s).values()):
                if not FURN[b["kind"]].get("mine"):
                    continue
                b["acc"] = b.get("acc", 0.0) + self.mine_income(b["lv"]) * gmul * dt
                b["mcd"] = b.get("mcd", MINE_BURST_EVERY * 0.5) - dt
                if b["mcd"] <= 0:
                    m = int(b["acc"])
                    if m >= 1:
                        b["acc"] -= m
                        self._coop_add_coins(s, m)
                        self.events.append({"type": "coop_mine", "seat": s,
                                            "slot": b["slot"], "value": m})
                    b["mcd"] = MINE_BURST_EVERY
            if s > 0:
                r = self.ai[s - 1]
                if r.get("auto") or not r.get("human"):
                    r["think"] = r.get("think", 0.0) - dt
                    if r["think"] <= 0:
                        r["think"] = self.rng.uniform(1.8, 3.0)
                        self._coop_auto_act(s)
        # 共享好运盲盒
        self.box_cd -= dt
        if self.box_cd <= 0:
            if self.box is None:
                self.box = self._coop_spawn_box()
            self.box_cd = self.rng.uniform(BOX_SPAWN_MIN, BOX_SPAWN_MAX)
        if self.box is not None:
            self.box["life"] -= dt
            if self.box["life"] <= 0:
                self.box = None
        if self.flash > 0:
            self.flash = max(0.0, self.flash - dt)
        if self.phase == "prep":
            self.timer -= dt
            if self.timer <= 0:
                self._coop_start_night()
            return
        self.night_t += dt
        if self.spawn_left > 0:
            self.spawn_cd -= dt
            if self.spawn_cd <= 0:
                self._coop_spawn()
                base = max(0.55, 1.5 - 0.08 * self.night)
                self.spawn_cd = base * self.rng.uniform(0.9, 1.3)
        self._coop_update_ghosts(dt)
        self._coop_update_furn(dt)
        self._update_bullets(dt)
        # 结算被打死的鬼：击杀奖励记给最后一击的玩家
        rest = []
        for gh in self.ghosts:
            if gh.get("escaped"):
                continue
            if gh.get("hp", 0) <= 0:
                self.kills += 1
                self.coop_night_kills += 1
                owner = gh.get("last_hit")
                reward = int(gh.get("reward", 10))
                if owner is not None and 0 <= int(owner) < 4 \
                        and self._coop_is_active(int(owner)):
                    owner = int(owner)
                    self._coop_add_coins(owner, reward)
                    self.coop_kills[owner] += 1
                    if gh.get("kind") == "big":
                        self._coop_tech(owner).add(1)
                        self.events.append({"type": "coop_tech", "seat": owner,
                                            "text": "大鬼科研 +1"})
                else:
                    owner = 0
                    if self._coop_alive(0):
                        self._coop_add_coins(0, reward)
                self.night_killed = True
                self.events.append({"type": "kill", "x": gh["x"], "y": gh["y"],
                                    "value": reward, "seat": int(owner)})
            else:
                rest.append(gh)
        self.ghosts = rest
        if not self._coop_alive_seats():
            self.phase = "over"
            self.lose_reason = "bed"
            self.msg = f"全队的床都被拆了……守到第 {self.night} 夜，共击杀 {self.kills} 只"
            self.events.append({"type": "over"})
            self._coop_announce("door_break", "全 队 沦 陷",
                                f"守到第 {self.night} 夜 · 共击杀 {self.kills} 只")
            return
        if self.spawn_left == 0 and not self.ghosts:
            self.phase = "prep"
            self.timer = float(PREP_TIME)
            nkill = self.coop_night_kills
            ntot = max(1, self.coop_night_total)
            if nkill > 0:
                bonus = CLEAR_BONUS + 3 * self.night
                for s in self._coop_alive_seats():
                    self._coop_add_coins(s, bonus)
                    self._coop_tech(s).add(1)
                self.events.append({"type": "coop_clear", "night": self.night,
                                    "killed": nkill, "total": ntot, "bonus": bonus})
                title = ("本 夜 守 住 了" if nkill >= ntot
                         else f"击 退 鬼 群（{nkill}/{ntot}）")
                sub = f"每人 +{bonus} 金币、+1 科技点；下一波 {int(self.timer)} 秒后"
                self._coop_announce("wave", title, sub)
                self.msg = (f"第 {self.night} 夜守住：打死 {nkill}/{ntot} 只，"
                            f"每人 +{bonus} 金币、科研 +1")
            else:
                self.events.append({"type": "coop_clear", "night": self.night,
                                    "killed": 0, "total": ntot, "bonus": 0})
                self.msg = "鬼全逃回巢穴回血了，下一夜满血回来"

    def coop_players(self):
        """给绘制和快照统一用的 4 人状态表（长度固定 4，seat 对上下标）"""
        out = []
        for s in range(4):
            active = self._coop_is_active(s)
            if s == 0:
                furn = self.furn
                out.append({
                    "seat": 0, "name": self.coop_names[0], "color": COOP_COLORS[0],
                    "active": True, "alive": self._coop_alive(0),
                    "coins": self.coins, "lightning": self.lightning,
                    "bed_lv": self.bed_lv, "bed_hp": self.bed_hp,
                    "bed_max": self.bed_max, "income": self._coop_income(0),
                    "bolt_rate": self.bolt_rate, "sleeping": bool(self.sleeping),
                    "tech_points": self.tech.points,
                    "tech_levels": dict(self.tech.levels),
                    "furn": furn, "pick": self.coop_pick[0], "auto": False,
                    "contrib": self.coop_door_contrib[0],
                    "paid": self.coop_door_paid[0], "kills": self.coop_kills[0],
                })
            else:
                r = self.ai[s - 1]
                furn = self._coop_furn(s) if active else {}
                t = r.get("tech")
                out.append({
                    "seat": s, "name": self.coop_names[s], "color": COOP_COLORS[s],
                    "active": active, "alive": self._coop_alive(s),
                    "coins": r.get("coins", 0.0), "lightning": r.get("lightning", 0.0),
                    "bed_lv": r.get("bed_lv", 1), "bed_hp": r.get("bed_hp", 0.0),
                    "bed_max": self._coop_bed_max_lv(r.get("bed_lv", 1)),
                    "income": self._coop_income(s) if active else 0.0,
                    "bolt_rate": self._coop_bolt_rate(s) if active else 0.0,
                    "sleeping": bool(r.get("sleeping", False)),
                    "tech_points": int(t.points) if t is not None else 0,
                    "tech_levels": dict(t.levels) if t is not None else {},
                    "furn": furn, "pick": r.get("pick", "gun"),
                    "auto": bool(r.get("auto", False)),
                    "contrib": int(self.coop_door_contrib[s]),
                    "paid": self.coop_door_paid[s],
                    "kills": int(self.coop_kills[s]),
                })
        return out

    # ==================== 联机：互相帮忙 ====================
    def _help_owner(self, seat):
        """某位「玩家」的钱袋子：0 = 房主（属性在 game 自己身上），1~3 = 客人坐着的完整房；
        不是玩家（AI 邻居）或已出局返回 None"""
        seat = int(seat)
        if seat == 0:
            if getattr(self, "alive0", True) and self.bed_hp > 0:
                return self
            return None
        if 1 <= seat <= len(self.ai):
            room = self.ai[seat - 1]
            if room["alive"] and room.get("human"):
                if not self._seat_full(room):
                    self._seat_to_full(room)
                return room
        return None

    def _help_name(self, seat):
        if int(seat) == 0:
            return getattr(self, "lan_host_name", "房主")
        return self.ai[int(seat) - 1]["name"]

    @staticmethod
    def _help_get(owner, key):
        if isinstance(owner, dict):
            return owner.get(key, 0)
        return getattr(owner, key, 0)

    @staticmethod
    def _help_add(owner, key, delta):
        if isinstance(owner, dict):
            owner[key] = owner.get(key, 0) + delta
        else:
            setattr(owner, key, getattr(owner, key, 0) + delta)

    @staticmethod
    def _help_door(owner):
        """(门血, 门上限, 门等级)"""
        if isinstance(owner, dict):
            return (owner["door_hp"], DormGame.ai_door_max(owner), owner["door_lv"])
        return (owner.door_hp, owner.door_max, owner.door_lv)

    @staticmethod
    def _help_set_door(owner, hp):
        if isinstance(owner, dict):
            owner["door_hp"] = hp
        else:
            owner.door_hp = hp

    def _help_note(self, owner, text, banner_text=None):
        """把「被帮忙」告诉被帮的人：座位房写进房间 msg（卡片/侧栏看得到），房主发事件弹横幅"""
        if isinstance(owner, dict):
            owner["msg"] = text[:16]
            owner["help_flash"] = 1.6
        else:
            self.events.append({"type": "help", "text": banner_text or text})

    def help_action(self, actor, target, act):
        """联机互相帮忙：用「自己」的金币 / 闪电去帮另一位玩家。
        actor / target：0 = 房主，1~3 = 客人座位；act：
          coins:<n>  送 n 金币 · bolt:<n>  送 n 闪电
          door       帮修门（门破了帮重建、掉血了帮修 +32%，都花帮忙者自己的金币）"""
        if self.phase == "over":
            return False, "这一局已经结束了，等房主重开"
        if self.mode != "lan":
            return False, "单机模式没有队友可帮"
        try:
            actor = int(actor)
            target = int(target)
        except Exception:
            return False, "要帮谁？"
        if actor == target:
            return False, "那是你自己家"
        src = self._help_owner(actor)
        if src is None:
            return False, "你的床已经被拆了，帮不了别人"
        dst = self._help_owner(target)
        if dst is None:
            return False, "那位不是联机队友（AI 邻居或已出局的帮不了）"
        an = self._help_name(actor)
        bn = self._help_name(target)
        act = str(act or "")
        if act.startswith("coins:"):
            try:
                n = int(float(act.split(":", 1)[1]))
            except Exception:
                return False, "数目不对"
            if n <= 0:
                return False, "数目要大于 0"
            have = self._help_get(src, "coins")
            if have < n:
                return False, f"金币不够（你有 {int(have)}）"
            self._help_add(src, "coins", -n)
            self._help_add(dst, "coins", n)
            self._help_note(dst, f"🤝 {an}送{n}金", f"{an} 送了 {n} 金币给你")
            return True, f"🤝 {an} 送了 {n} 金币给 {bn}"
        if act.startswith("bolt:"):
            try:
                n = int(float(act.split(":", 1)[1]))
            except Exception:
                return False, "数目不对"
            if n <= 0:
                return False, "数目要大于 0"
            have = self._help_get(src, "lightning")
            if have + 1e-9 < n:
                return False, f"闪电不够（你有 {have:.1f}）"
            self._help_add(src, "lightning", -n)
            self._help_add(dst, "lightning", n)
            self._help_note(dst, f"⚡ {an}送{n}电", f"{an} 送了 {n} 个闪电给你")
            return True, f"⚡ {an} 送了 {n} 闪电给 {bn}"
        if act == "door":
            dhp, dmax, dlv = self._help_door(dst)
            if dhp <= 0:
                cost = DOOR_REBUILD_COST
                verb = "重建了门"
                new_hp = float(dmax)
            elif dhp < dmax - 0.5:
                cost = int(DOOR_REPAIR_COST * dlv)
                verb = "修了门 +32%"
                new_hp = min(dmax, dhp + dmax * DOOR_REPAIR_RATE)
            else:
                return False, f"{bn} 的门是满血的，不用修"
            have = self._help_get(src, "coins")
            if have < cost:
                return False, f"金币不够，帮修要 {cost}（你有 {int(have)}）"
            self._help_add(src, "coins", -cost)
            self._help_set_door(dst, new_hp)
            self._help_note(dst, f"🔑 {an}帮修门", f"{an} 帮你{verb}，花了 {cost} 金币")
            return True, f"🔑 {an} 帮 {bn} {verb}（花 {cost} 金币）"
        return False, "不认识这个帮忙操作"

    @property
    def bed_max(self):
        return BED_HP * (1 + BED_HP_STEP * (self.bed_lv - 1))

    @property
    def income(self):
        return (BED_INCOME * (1 + BED_INCOME_STEP * (self.bed_lv - 1))
                * (SLEEP_MULT if self.sleeping else 1.0)
                * self.tech.gold_mul)

    @staticmethod
    def mine_income(lv):
        return MINE_INCOME * (MINE_LV_MULT ** (max(1, lv) - 1))

    @staticmethod
    def mine_up_bolt(lv):
        return MINE_UP_BOLTS.get(max(1, int(lv)), 5)

    @property
    def mine_rate(self):
        total = sum(self.mine_income(b["lv"]) for b in self.furn.values()
                    if FURN[b["kind"]].get("mine"))
        return total * self.tech.gold_mul

    @property
    def mine_count(self):
        return sum(1 for b in self.furn.values() if FURN[b["kind"]].get("mine"))

    @property
    def door_max(self):
        base = DOOR_HP * (DOOR_HP_MULT ** (self.door_lv - 1))
        if getattr(self, "mode", "") == "coop":
            # 合作守门：公共门吃全队「门血」科研的总加成（每人每级 +6%）
            return base * (1.0 + 0.06 * self.coop_team_door_levels())
        return base * self.tech.door_mul

    def coop_team_door_levels(self):
        lv = 0
        t = getattr(self, "tech", None)
        if t is not None:
            lv += int(t.levels.get("door", 0))
        for i, room in enumerate(getattr(self, "ai", []) or []):
            if not room.get("active", False):
                continue
            rt = room.get("tech")
            if rt is not None:
                lv += int(rt.levels.get("door", 0))
        return lv

    @property
    def door_alive(self):
        return self.door_hp > 0

    def bed_up_cost(self):
        return int(BED_UP_COST * (BED_UP_COST_MULT ** (self.bed_lv - 1)))

    def door_up_cost(self):
        return int(DOOR_UP_COST * (DOOR_UP_COST_MULT ** (self.door_lv - 1)))

    def door_repair_cost(self):
        return int(DOOR_REPAIR_COST * self.door_lv)

    def door_bolt_cost(self):
        """升到下一级要多少闪电（前两级不要）"""
        return DOOR_LV_COST.get(self.door_lv, 0)

    def bed_bolt_cost(self):
        return BED_LV_COST.get(self.bed_lv, 0)

    @property
    def bolt_rate(self):
        """所有游戏机加起来每秒产多少闪电"""
        total = 0.0
        for b in self.furn.values():
            if FURN[b["kind"]].get("gen"):
                total += ARCADE_RATE * (1 + ARCADE_LV_STEP * (b["lv"] - 1))
        return total

    # ==================== 人机邻居 ====================
    @staticmethod
    def ai_bed_max(room):
        return BED_HP * (1 + BED_HP_STEP * (room["bed_lv"] - 1))

    @staticmethod
    def ai_door_max(room):
        t = room.get("tech")
        return DOOR_HP * (DOOR_HP_MULT ** (room["door_lv"] - 1)) * (t.door_mul if t is not None else 1.0)

    @staticmethod
    def ai_income(room):
        """人机默认躺着睡，产金比玩家醒着高；
        联机座位（完整房）跟房主同公式：基础 × 躺着 3 倍（可起床）× 科研金币加成"""
        base = BED_INCOME * (1 + BED_INCOME_STEP * (room["bed_lv"] - 1))
        t = room.get("tech")
        if t is not None:
            return base * (SLEEP_MULT if room.get("sleeping", True) else 1.0) * t.gold_mul
        return base * AI_SLEEP_MULT

    @staticmethod
    def ai_door_cost(room):
        return int(DOOR_UP_COST * (DOOR_UP_COST_MULT ** (room["door_lv"] - 1)))

    @staticmethod
    def ai_bed_cost(room):
        return int(BED_UP_COST * (BED_UP_COST_MULT ** (room["bed_lv"] - 1)))

    def alive_rooms(self):
        """[0] 是自己（联机出局后不再算），1~3 是活着的邻居 / 合作模式里的队友"""
        out = [0] if getattr(self, "alive0", True) and (
            getattr(self, "bed_hp", 1) > 0 or self.mode != "coop") else []
        for i, room in enumerate(self.ai):
            if self.mode == "coop" and not room.get("active", False):
                continue
            if self.mode == "coop" and room.get("bed_hp", 1) <= 0:
                continue
            if room["alive"]:
                out.append(i + 1)
        return out

    def _ai_act(self, room):
        """人机攒够钱就花：先保门，再稳经济，最后才是火力"""
        if not room["alive"]:
            return
        night = max(1, self.night)
        dmax = self.ai_door_max(room)

        # 1. 门破了先补，别等鬼进屋
        if room["door_hp"] <= 0 and room["coins"] >= DOOR_REBUILD_COST:
            room["coins"] -= DOOR_REBUILD_COST
            room["door_hp"] = float(dmax)
            room["msg"] = "门被打烂了，重新装了一扇"
            return
        # 2. 门等级追着夜数涨：至少 Lv(1 + 夜数/2)。升门顺便回满血，优先干这个
        want_door = min(MAX_DOOR_LV, 1 + night // 2)
        if room["door_lv"] < want_door:
            cost = self.ai_door_cost(room)
            if room["coins"] >= cost:
                room["coins"] -= cost
                room["door_lv"] += 1
                room["door_hp"] = float(self.ai_door_max(room))
                room["msg"] = f"门升到 Lv{room['door_lv']}"
                return
        # 3. 门掉到 62% 以下就修，别拖到破
        if room["door_hp"] > 0 and room["door_hp"] < dmax * 0.62:
            cost = int(DOOR_REPAIR_COST * room["door_lv"])
            if room["coins"] >= cost:
                room["coins"] -= cost
                room["door_hp"] = min(dmax, room["door_hp"] + dmax * DOOR_REPAIR_RATE)
                room["msg"] = "在修门"
                return
        # 4. 床落后门两级就先补经济
        if room["bed_lv"] + 2 <= room["door_lv"] and room["bed_lv"] < MAX_BED_LV:
            cost = self.ai_bed_cost(room)
            if room["coins"] >= cost:
                room["coins"] -= cost
                room["bed_lv"] += 1
                room["bed_hp"] = self.ai_bed_max(room)
                room["msg"] = f"床升到 Lv{room['bed_lv']}"
                return
        # 5. 火力：先凑两台，再挑等级最低的升
        want_guns = min(AI_MAX_GUNS, 2 + night // 3)
        if len(room["guns"]) < want_guns:
            if room["coins"] >= FURN["gun"]["cost"]:
                room["coins"] -= FURN["gun"]["cost"]
                room["guns"].append(1)
                room["msg"] = "装了一台炮台"
                return
        if room["guns"]:
            i = min(range(len(room["guns"])), key=lambda k: room["guns"][k])
            cost = int(FURN["gun"]["cost"] * 0.7) * room["guns"][i]
            if room["coins"] >= cost:
                room["coins"] -= cost
                room["guns"][i] += 1
                room["msg"] = f"炮台升到 Lv{room['guns'][i]}"
                return
        # 6. 余钱造矿场，慢慢滚雪球
        if room["mines"] < 3 and room["coins"] >= MINE_COST * 1.6:
            room["coins"] -= MINE_COST
            room["mines"] += 1
            room["msg"] = "挖了一座矿场"
            return
        # 7. 还闲就升床
        if room["bed_lv"] < MAX_BED_LV:
            cost = self.ai_bed_cost(room)
            if room["coins"] >= cost:
                room["coins"] -= cost
                room["bed_lv"] += 1
                room["bed_hp"] = self.ai_bed_max(room)
                room["msg"] = f"床升到 Lv{room['bed_lv']}"
                return
        room["msg"] = "在数金币"

    def _drop_dead_view(self):
        if not self.view:
            return
        # 正在看的那家没了，或者自己家门破了（人还活着），都赶紧切回自己家；
        # 联机里自己已经出局的话，就让人接着看别人家
        if (not self.ai[self.view - 1]["alive"]
                or (self.door_hp <= 0 and getattr(self, "alive0", True))):
            self.view = 0

    def _update_ai(self, dt):
        for room in self.ai:
            # 邻居炮台的曳光弹：不管这家还活着没，都先让旧弹自然消失
            for e in room.get("fx", []):
                e["life"] -= dt
            if room.get("fx"):
                room["fx"] = [e for e in room["fx"] if e["life"] > 0]
            if not room["alive"]:
                continue
            if self._seat_full(room):
                # 联机座位（完整房）：跟房主同一套经济 —— 床产金 ×3（躺着）· 科研加成 ·
                # 游戏机产闪电 · 矿场靠闪电产出金币；床不回血（房主也没有）
                room["coins"] += self.ai_income(room) * dt
                t = room.get("tech")
                gmul = t.gold_mul if t is not None else 1.0
                for b in room["furn"].values():
                    if FURN[b["kind"]].get("mine"):
                        room["coins"] += self.mine_income(b["lv"]) * gmul * dt
                room["lightning"] = (room.get("lightning", 0.0)
                                     + self.seat_bolt_rate(room) * dt)
                self._seat_tick_box(room, dt)   # 好运盲盒也照常刷
            else:
                room["coins"] += (self.ai_income(room)
                                  + room["mines"] * MINE_INCOME * 1.15) * dt
                # 人机床也会慢慢修，不然被打一次就永远半血
                bmax = self.ai_bed_max(room)
                if room["bed_hp"] < bmax:
                    room["bed_hp"] = min(bmax, room["bed_hp"] + bmax * AI_BED_REGEN * dt)
            if room["hit"] > 0:
                room["hit"] = max(0.0, room["hit"] - dt)
            room["think"] -= dt
            if room["think"] <= 0:
                room["think"] = self.rng.uniform(AI_THINK_MIN, AI_THINK_MAX)
                # 联机玩家接管的房间：除非开了「AI 托管」，不然由玩家自己花钱
                if not (room.get("human") and not room.get("auto")):
                    if self._seat_full(room):
                        self._seat_auto(room)
                    else:
                        self._ai_act(room)

    # ==================== 地上的矿石 / 好运盲盒 ====================
    def _free_floor_spot(self, clear=40):
        """在屋里找一块空地：不压床、不压门、不压设施和别的东西"""
        for _ in range(40):
            x = self.rng.uniform(215, 535)
            y = self.rng.uniform(70, 380)
            if math.hypot(x - BED_X, y - BED_Y) < 92:
                continue
            if x > DOOR_X - 70 and abs(y - DOOR_Y) < 80:
                continue
            bad = False
            for b in self.furn.values():
                sx, sy = SLOTS[b["slot"]]
                if math.hypot(x - sx, y - sy) < clear + 8:
                    bad = True
                    break
            if bad:
                continue
            if self.box and math.hypot(x - self.box["x"], y - self.box["y"]) < clear:
                continue
            return x, y
        return None

    def _spawn_box(self):
        if self.box is not None:
            return
        spot = self._free_floor_spot(34)
        if spot is None:
            return
        self.box = {"x": spot[0], "y": spot[1], "life": BOX_LIFE}

    def _update_pickups(self, dt):
        """盲盒的出现与过期"""
        self.box_cd -= dt
        if self.box_cd <= 0:
            self._spawn_box()
            self.box_cd = self.rng.uniform(BOX_SPAWN_MIN, BOX_SPAWN_MAX)
        if self.box is not None:
            self.box["life"] -= dt
            if self.box["life"] <= 0:
                self.box = None

    def _free_slot_near_door(self):
        """给盲盒送的炮台找个靠近门的空位"""
        empty = [i for i in range(len(SLOTS)) if i not in self.furn]
        if not empty:
            return None
        empty.sort(key=lambda i: (SLOTS[i][1] - DOOR_Y) ** 2
                   + (ROOM_W - 40 - SLOTS[i][0]) ** 2)
        return empty[0]

    def open_box(self, x, y, reach=30):
        if self.box is None or math.hypot(self.box["x"] - x, self.box["y"] - y) > reach:
            return False, ""
        bx, by = self.box["x"], self.box["y"]
        self.box = None
        roll = self.rng.choices(
            ["coins", "coins", "lightning", "door", "bed", "repair", "gun"],
            weights=[26, 22, 14, 12, 12, 7, 7], k=1)[0]
        if roll == "coins":
            n = self.rng.randint(150, 420)
            self.coins += n
            text = f"💰 金币大礼包 +{n}"
        elif roll == "lightning":
            n = self.rng.randint(3, 8)
            self.lightning += n
            text = f"⚡ 一袋闪电 +{n}"
        elif roll == "door" and self.door_lv < MAX_DOOR_LV:
            self.door_lv += 1
            self.door_hp = float(self.door_max)
            text = f"🔑 门白嫖一级 → Lv{self.door_lv}"
        elif roll == "bed" and self.bed_lv < MAX_BED_LV:
            old = self.bed_max
            self.bed_lv += 1
            self.bed_hp = min(self.bed_max, self.bed_hp + (self.bed_max - old))
            text = f"🛏 床白嫖一级 → Lv{self.bed_lv}"
        elif roll == "repair":
            self.door_hp = float(self.door_max)
            text = "🔧 门被免费修满"
        else:                                    # gun / 满级时的兜底
            idx = self._free_slot_near_door()
            if idx is not None:
                self.furn[idx] = {"kind": "gun", "lv": 2, "hp": 160.0, "max": 160.0,
                                  "cd": 0.0, "slot": idx, "hit": 0.0}
                text = "🔫 白送一台 2 级炮台"
            else:
                self.coins += 120
                text = "屋里摆满了，折算 💰+120"
        self.events.append({"type": "box", "x": bx, "y": by, "text": text})
        return True, f"好运盲盒：{text}"

    # ==================== 操作 ====================
    def toggle_sleep(self):
        if self.phase == "over":
            return False, "已经结束了"
        self.sleeping = not self.sleeping
        if self.sleeping:
            return True, f"躺下了：产金 ×{SLEEP_MULT:.0f}（{self.income:.1f}/秒）"
        return True, "起床了"

    def upgrade_bed(self):
        if self.phase == "over":
            return False, "已经结束了"
        if self.bed_lv >= MAX_BED_LV:
            return False, f"床已经满级（Lv{MAX_BED_LV}）"
        cost = self.bed_up_cost()
        bolts = self.bed_bolt_cost()
        if self.coins < cost:
            return False, f"金币不够（要 {cost}）"
        if bolts and self.lightning < bolts:
            return False, f"闪电不够（要 {bolts} 道，去造游戏机）"
        old = self.bed_max
        self.coins -= cost
        self.lightning -= bolts
        self.bed_lv += 1
        self.bed_hp = min(self.bed_max, self.bed_hp + (self.bed_max - old))
        return True, (f"床升到 {self.bed_lv} 级：产金 {self.income:.1f}/秒，"
                      f"耐久 {int(self.bed_max)}")

    def upgrade_door(self):
        if self.phase == "over":
            return False, "已经结束了"
        if not self.door_alive:
            if self.coins < DOOR_REBUILD_COST:
                return False, f"重建门要 {DOOR_REBUILD_COST} 金币"
            self.coins -= DOOR_REBUILD_COST
            self.door_hp = float(self.door_max)
            return True, f"门重新装上了（{int(self.door_max)} 耐久）"
        if self.door_lv >= MAX_DOOR_LV:
            return False, f"门已经满级（Lv{MAX_DOOR_LV}）"
        cost = self.door_up_cost()
        if self.coins < cost:
            return False, f"金币不够（要 {cost}）"
        bolts = self.door_bolt_cost()
        if bolts and self.lightning < bolts:
            return False, f"闪电不够（要 {bolts} 道，去造游戏机）"
        old = self.door_max
        self.coins -= cost
        self.lightning -= bolts
        self.door_lv += 1
        self.door_hp = float(self.door_max)
        return True, (f"门升到 {self.door_lv} 级：耐久 {int(old)} → "
                      f"{int(self.door_max)}")

    def repair_door(self):
        if self.phase == "over":
            return False, "已经结束了"
        if not self.door_alive:
            return False, "门已经破了，得重建"
        if self.door_hp >= self.door_max:
            return False, "门是满耐久的"
        cost = self.door_repair_cost()
        if self.coins < cost:
            return False, f"金币不够（要 {cost}）"
        heal = self.door_max * DOOR_REPAIR_RATE
        self.coins -= cost
        self.door_hp = min(self.door_max, self.door_hp + heal)
        return True, f"修门 +{int(heal)} 耐久"

    def nearest_slot(self, x, y, limit=64):
        best, bd = None, limit
        for i, (sx, sy) in enumerate(SLOTS):
            d = math.hypot(sx - x, sy - y)
            if d <= bd:
                best, bd = i, d
        return best

    def build_furn(self, idx, kind):
        if self.phase in ("over", "win"):
            return False, "已经结束了"
        if not (0 <= idx < len(SLOTS)):
            return False, "位子不对"
        if idx in self.furn:
            return False, "这里已经有东西了"
        spec = FURN[kind]
        if self.coins < spec["cost"]:
            return False, f"金币不够（要 {spec['cost']}）"
        bolt = spec.get("bolt", 0)
        if bolt and self.lightning < bolt:
            return False, f"闪电不够（要 {bolt} 道，先造游戏机）"
        self.coins -= spec["cost"]
        self.lightning -= bolt
        self.furn[idx] = {"kind": kind, "lv": 1, "hp": float(spec["hp"]),
                          "max": float(spec["hp"]), "cd": 0.0, "slot": idx,
                          "hit": 0.0}
        return True, (f"放好了{spec['name']}（耗⚡{bolt}）"
                      if bolt else f"放好了{spec['name']}")

    def upgrade_furn(self, idx):
        b = self.furn.get(idx)
        if not b:
            return False, "这里什么都没有"
        spec = FURN[b["kind"]]
        if spec.get("mine"):
            if b["lv"] >= MINE_MAX_LV:
                return False, f"矿场已经满级（Lv{MINE_MAX_LV}）"
            bolts = self.mine_up_bolt(b["lv"])
            if self.lightning < bolts:
                return False, f"闪电不够（要 ⚡{bolts}，矿场只能靠闪电升级）"
            self.lightning -= bolts
            b["lv"] += 1
            b["max"] += 25
            b["hp"] = b["max"]
            tier = MINE_TIERS[b["lv"] - 1][0]
            return True, (f"矿场升级成{tier}（耗⚡{bolts}）："
                          f"{self.mine_income(b['lv']):.1f}/秒")
        cost = int(spec["cost"] * 0.7) * b["lv"]
        if self.coins < cost:
            return False, f"金币不够（要 {cost}）"
        self.coins -= cost
        b["lv"] += 1
        b["max"] += 30
        b["hp"] = b["max"]
        return True, f"{spec['name']}升到 {b['lv']} 级"

    def remove_furn(self, idx):
        b = self.furn.pop(idx, None)
        if not b:
            return False, "这里什么都没有"
        if FURN[b["kind"]].get("mine"):
            self.lightning += 1
            return True, "拆掉矿场，返还 ⚡1"
        back = FURN[b["kind"]]["cost"] // 2
        self.coins += back
        return True, f"拆掉，返还 {back}"

    # ==================== 波次 ====================
    def night_kind(self, n):
        """一夜只出一只鬼，种类按夜数轮换：小幽灵为主，偶尔快鬼、大鬼"""
        return ("small", "small", "fast", "small", "big")[(n - 1) % 5]

    def start_night(self):
        if self.mode == "coop":
            if self.phase == "prep":
                self._coop_start_night()
            return
        if self.phase in ("over", "win"):
            return
        self.phase = "fight"
        self.night += 1
        self.night_t = 0.0
        self.night_killed = False
        self.night_escaped = False
        if self.mode == "standard":
            if self.boss_kind is None:
                self.boss_kind = self.night_kind(1)
            kind = self.boss_kind
            lv = self.boss_lv
        else:
            kind = self.night_kind(self.night)
            lv = self.night
        self.spawn_plan = [kind]
        self.spawn_left = 1
        self.spawn_cd = 0.5
        rooms = self.alive_rooms()
        # 标准模式的胜利条件是「把鬼打死」，所以鬼必须来玩家门口；
        # 无尽 / 联机模式轮流砸各个活着的房间（联机就是轮着找每个人）
        if self.mode == "standard" or not rooms:
            self._night_target = 0
        else:
            self._night_target = rooms[self.night % len(rooms)]
        self.events.append({"type": "wave", "n": self.night, "lv": lv,
                            "count": 1, "kind": kind,
                            "target": self._night_target,
                            "healed": bool(self.mode == "standard" and self.escaped)})
        if self.mode == "standard" and self.escaped:
            self.msg = (f"第 {self.night} 夜：{GHOSTS[kind]['name']} "
                        f"Lv{lv} 回血回来了")
        else:
            self.msg = (f"第 {self.night} 夜：{GHOSTS[kind]['name']} "
                        f"Lv{lv} 来了")

    @staticmethod
    def ghost_stop(r):
        """鬼站在门外走廊里砸门：身体左缘在门框外侧，不进屋里"""
        return DOOR_X + DOOR_HALF_W + 14 + r

    def _spawn(self):
        kind = self.spawn_plan.pop() if self.spawn_plan else "small"
        spec = GHOSTS[kind]
        n = self.boss_lv if self.mode == "standard" else self.night
        hp = GHOST_HP * (GHOST_HP_MULT ** (n - 1)) * spec["hp"]
        room = getattr(self, "_night_target", 0)
        if room and not self.ai[room - 1]["alive"]:
            room = 0
        rr = spec["r"] + min(7, n * 0.35)
        self.ghosts.append({
            "kind": kind,
            "lv": n,
            "uid": self.uid,
            "room": room,                 # 0 = 自己的房间，1~3 = 邻居家
            "x": float(ROOM_W) + self.rng.uniform(30, 110),
            "y": DOOR_Y + self.rng.uniform(-DOOR_HALF + 30, DOOR_HALF - 30),
            "stopx": self.ghost_stop(rr) + self.rng.uniform(2, 12),
            "hp": hp, "max": hp,
            "spd": (GHOST_SPD + GHOST_SPD_PER_NIGHT * n) * spec["spd"],
            "atk": (GHOST_DPS * (GHOST_DPS_MULT ** (n - 1))) * spec["atk"],
            "r": rr,
            "reward": int((8 + 4 * n) * spec["reward"]),
            "hit": 0.0, "stun": 0.0,
            "fleeing": False,             # 低血量后转身往走廊外跑
            "escape_x": float(GHOST_ESCAPE_X),
        })
        self.spawn_left -= 1
        if room:
            self.msg = (f"第 {self.night} 夜的鬼去砸 {self.ai[room - 1]['name']} 的门了")
        self.uid += 1

    def _update_mines(self, dt):
        """矿场：自己慢慢攒，每 2.4 秒冒一次「金币+N」，跟床一样是整笔进账"""
        for b in self.furn.values():
            if not FURN[b["kind"]].get("mine"):
                continue
            b["acc"] = b.get("acc", 0.0) + (self.mine_income(b["lv"])
                                            * self.tech.gold_mul * dt)
            b["mcd"] = b.get("mcd", MINE_BURST_EVERY * 0.5) - dt
            if b["mcd"] <= 0:
                n = int(b["acc"])
                if n >= 1:
                    b["acc"] -= n
                    self.coins += n
                    self.events.append({"type": "mine", "slot": b["slot"],
                                        "value": n})
                b["mcd"] = MINE_BURST_EVERY

    # ==================== 一步 ====================
    def step(self, dt):
        if self.mode == "coop":
            self._step_coop(dt)
            return
        if self.phase in ("over", "win"):
            return
        dt = max(0.0, min(0.2, dt))
        self.t += dt

        # 金币不再一帧加一点：先攒进池子，每 COIN_BURST_EVERY 秒从床上冒一次「金币+N」
        self.coin_pool += self.income * dt
        self.coin_cd -= dt
        if self.coin_cd <= 0:
            burst = int(self.coin_pool)
            if burst >= COIN_BURST_MIN:
                self.coin_pool -= burst
                self.coins += burst
                self.events.append({"type": "coin", "value": burst})
            else:
                self.coin_pool = max(0.0, self.coin_pool)
            self.coin_cd = COIN_BURST_EVERY
        self.lightning += self.bolt_rate * dt     # 游戏机准备阶段也在转
        self._update_mines(dt)
        self._update_ai(dt)
        self._drop_dead_view()
        self._update_pickups(dt)
        if self.flash > 0:
            self.flash = max(0.0, self.flash - dt)

        if self.phase == "prep":
            self.timer -= dt
            if self.timer <= 0:
                self.start_night()
            return

        self.night_t += dt

        if self.spawn_left > 0:
            self.spawn_cd -= dt
            if self.spawn_cd <= 0:
                self._spawn()
                base = max(0.55, 1.5 - 0.08 * self.night)
                self.spawn_cd = base * self.rng.uniform(0.8, 1.2)

        self._update_ghosts(dt)
        if self.phase == "over":
            return
        self._update_furn(dt)
        self._update_bullets(dt)

        alive = []
        for gh in self.ghosts:
            if gh.get("escaped"):
                continue                   # 逃掉的鬼不算击杀，也不再参与场景
            if gh["hp"] <= 0:
                self.kills += 1
                room = gh.get("room", 0)
                if room == 0 and not gh.get("escaped"):
                    self.night_killed = True
                if room == 0:
                    self.coins += gh["reward"]
                    self.events.append({"type": "kill", "x": gh["x"], "y": gh["y"],
                                        "value": gh["reward"], "kind": gh["kind"]})
                    if gh["kind"] == "big":     # 大鬼额外给科研点
                        self.tech.add(1)
                        self.events.append({"type": "tech", "value": 1})
                else:
                    # 是邻居的炮台打死的：金币记在人家账上，玩家没份
                    self.ai[room - 1]["coins"] += gh["reward"]
                    t = self.ai[room - 1].get("tech")
                    if gh["kind"] == "big" and t is not None:
                        t.add(1)        # 联机座位房：大鬼死在这家，这家的科研 +1（同房主）
                        self.events.append({"type": "ai_tech", "idx": room - 1, "value": 1})
                    if self.mode == "lan":
                        # 联机：鬼死在哪家都算全队守住了这一夜，人人拿守夜奖励
                        self.night_killed = True
                    self.events.append({"type": "ai_kill", "idx": room - 1,
                                        "kind": gh["kind"]})
            else:
                alive.append(gh)
        self.ghosts = alive

        for idx in [i for i, b in self.furn.items() if b["hp"] <= 0]:
            del self.furn[idx]

        if self.bed_hp <= 0:
            self.bed_hp = 0.0
            self.sleeping = False
            if self.mode != "lan":
                self.lose_reason = "bed"
                self.phase = "over"
                self.msg = f"床被拆了……坚持到第 {self.night} 夜，击杀 {self.kills} 只"
                self.events.append({"type": "over"})
                return
            if getattr(self, "alive0", True):
                # 联机：房主自己的床没了不算完，切去还活着的队友家观战，全队继续守
                self.alive0 = False
                self.lose_reason = "bed"
                self.msg = f"你的床被拆了，联机继续——全队守到第 {self.night} 夜"
                self.events.append({"type": "host_down"})
                others = self.alive_rooms()
                if others:
                    self.view = others[0]
        if self.mode == "lan" and not self.alive_rooms():
            self.lose_reason = "bed"
            self.phase = "over"
            self.msg = f"全队的床都被拆了……守到第 {self.night} 夜"
            self.events.append({"type": "over"})
            return

        if self.spawn_left == 0 and not self.ghosts:
            if (self.mode == "standard" and self.kills >= 1
                    and self.night_killed and not self.won):
                self.phase = "win"
                self.won = True
                self.tech.add(2)       # 通关额外奖励
                self.msg = f"第 {self.night} 夜把鬼打死了，彻底通关！科研 +2 点"
                self.events.append({"type": "win"})
                self.events.append({"type": "tech", "value": 2})
                return
            self.phase = "prep"
            if self.mode == "endless":
                self.timer = max(9.0, PREP_TIME - 2 * self.night)
            else:
                self.timer = float(PREP_TIME)   # 标准 / 联机：准备时间固定 18 秒
            if self.night_escaped:
                # 逃掉不判负，但这只不计击杀，也不给守夜奖励
                self.msg = (f"鬼逃回巢穴回血了，下一夜会满血回来"
                            f"（{int(self.timer)} 秒后）")
            elif self.night_killed:
                self.coins += CLEAR_BONUS + 3 * self.night
                self.tech.add(1)           # 打死鬼并守过一夜：科研 +1 点
                for r0 in self.ai:         # 联机座位房：每人同样 +1 点，跟房主平权
                    t0 = r0.get("tech")
                    if t0 is not None and r0.get("alive"):
                        t0.add(1)
                self.events.append({"type": "tech", "value": 1})
                self.msg = (f"第 {self.night} 夜的鬼已打死！科研 +1 点，"
                            f"下一波 {int(self.timer)} 秒后")
            else:
                self.msg = (f"第 {self.night} 夜结束，下一波 "
                            f"{int(self.timer)} 秒后")

    def continue_endless(self):
        """打完标准模式的那只鬼后，进入无尽：鬼重新按夜数变强。"""
        if self.phase != "win":
            return False, "还没通关，先把这只鬼打死"
        if self.mode == "standard":
            self.mode = "endless"
            self.win_night = 10 ** 9
            self.won = False
            self.phase = "prep"
            self.timer = float(PREP_TIME)
            self.msg = "进入无尽模式：鬼会越来越强，杀到床被拆"
            return True, self.msg
        return False, "无尽模式没有终点，守住就行"

    def rage_mult(self):
        """一夜拖太久，鬼会越来越凶"""
        over = self.night_t - GHOST_RAGE_AFTER
        return 1.0 if over <= 0 else 1.0 + over * GHOST_RAGE_STEP

    def _update_ghosts(self, dt):
        rage = self.rage_mult()
        for gh in self.ghosts:
            if gh["hit"] > 0:
                gh["hit"] = max(0.0, gh["hit"] - dt)
            # 被闪电麻痹：既不砸门也不走
            if gh.get("stun", 0.0) > 0:
                gh["stun"] = max(0.0, gh["stun"] - dt)
                continue

            # 血量见底：不再砸门，转身往走廊外逃；必须在它逃出去前补掉
            if gh.get("fleeing"):
                self._update_fleeing(gh, dt)
                continue
            if (gh.get("hp", 0) > 0 and not gh.get("room", 0)
                    and gh["hp"] <= gh["max"] * GHOST_FLEE_AT):
                gh["fleeing"] = True
                self.msg = "鬼要跑了！补刀，别让它逃出走廊！"
                self.events.append({"type": "flee", "x": gh["x"], "y": gh["y"]})
                self._update_fleeing(gh, dt)
                continue

            # 联机：要砸的那家已经没了（房主出局 / 邻居被淘汰）→ 这只鬼改去下一家
            if self.mode == "lan":
                r = gh.get("room", 0)
                gone = (r == 0 and not getattr(self, "alive0", True)) or \
                       (r > 0 and not self.ai[r - 1]["alive"])
                if gone:
                    nxt = self._other_alive_room(exclude=r)
                    if nxt is not None:
                        self._send_ghost_to_room(gh, nxt)
                    continue

            # 这一只正跑去邻居家：不在自己的画布里，单独结算
            if gh.get("room", 0):
                self._update_ghost_vs_ai(gh, dt, rage)
                continue

            if self.door_alive and gh["x"] > gh["stopx"]:
                gh["x"] -= gh["spd"] * dt
                if gh["x"] < gh["stopx"]:
                    gh["x"] = gh["stopx"]
                continue

            if self.door_alive:
                self.door_hp -= gh["atk"] * rage * dt
                if self.door_hp <= 0:
                    self.door_hp = 0.0
                    self.msg = "门被砸开了！"
                    self.events.append({"type": "door_break"})
                continue

            target = self._blocking_furn(gh)
            if target is not None:
                target["hp"] -= gh["atk"] * rage * dt
                target["hit"] = 0.15
                continue

            spd = gh["spd"] * self._slow_factor(gh)
            dx, dy = BED_X - gh["x"], BED_Y - gh["y"]
            d = math.hypot(dx, dy) or 1.0
            reach = BED_W / 2 + gh["r"] + 6     # 床沿 + 身体半径，别再插进床里
            if d > reach:
                step = min(spd * dt, d - reach)  # 最后一步只走到床沿，不冲过头
                gh["x"] += dx / d * step
                gh["y"] += dy / d * step
                d -= step
            if d <= reach:
                self.bed_hp -= gh["atk"] * rage * dt
                self.flash = 0.18

    def _update_fleeing(self, gh, dt):
        """濒死逃跑：只往门口/走廊外跑，不再造成伤害。"""
        gh["y"] += (DOOR_Y - gh["y"]) * min(1.0, dt * 2.2)
        gh["x"] += gh["spd"] * GHOST_FLEE_SPD * dt
        gh["hit"] = max(0.0, gh.get("hit", 0.0))
        if gh["x"] < gh.get("escape_x", GHOST_ESCAPE_X):
            return
        gh["escaped"] = True
        self.night_escaped = True
        self.escaped += 1
        self.msg = "鬼逃回巢穴回血了，下一夜满血回来"
        self.events.append({"type": "escape", "x": gh["x"], "y": gh["y"]})

    def _other_alive_room(self, exclude=0):
        """联机：给鬼挑下一个还活着的房间（0=房主，1~3=邻居），没有就返回 None"""
        cands = [r for r in self.alive_rooms() if r != exclude]
        if not cands:
            return None
        return cands[self.night % len(cands)]

    def _send_ghost_to_room(self, gh, room):
        """联机：把鬼从一家门口挪到另一家门外走廊"""
        gh["room"] = room
        gh["x"] = float(ROOM_W) + self.rng.uniform(20, 60)
        gh["stopx"] = self.ghost_stop(gh["r"])
        gh["stun"] = 0.0

    def _seat_furn_hit(self, room, seat, dt):
        """联机座位房（完整房）：六种设施按房主的数值打鬼 —— 单体/范围炮台、减速陷阱、电磁塔。
        鬼在座位房门口是「站定在走廊 stopx、DOOR_Y」的（和画面上看到的一致），按这个位置算距离。"""
        t = room.get("tech")
        cd_mul = t.cd_mul if t is not None else 1.0
        foes = []
        for g in self.ghosts:
            if g.get("room", 0) != seat or g.get("hp", 0) <= 0 or g.get("fleeing"):
                continue
            foes.append((float(g.get("stopx", GHOST_STOP_X)), float(DOOR_Y), g))
        for b in room["furn"].values():
            spec = FURN[b["kind"]]
            if b.get("hit", 0.0) > 0:
                b["hit"] = max(0.0, b["hit"] - dt)
            if spec.get("gen") or spec.get("mine"):
                continue
            b["cd"] = max(0.0, b.get("cd", 0.0) - dt)
            if b["cd"] > 0 or not foes:
                continue
            sx, sy = SLOTS[b["slot"]]
            hit = [f for f in foes if math.hypot(f[0] - sx, f[1] - sy) <= spec["range"]]
            if not hit:
                continue
            dmg = spec["dmg"] * b["lv"]
            fx_, fy_, nearest = min(hit, key=lambda f: math.hypot(f[0] - sx, f[1] - sy))
            if b["kind"] == "spike":
                nearest["hp"] -= dmg
                nearest["hit"] = 0.12
            elif b["kind"] == "bolt":
                nearest["hp"] -= dmg
                nearest["hit"] = 0.12
                nearest["stun"] = max(nearest.get("stun", 0.0), spec["stun"])
            elif b["kind"] == "bomb":
                # 范围炮台：落点 42 半径内全炸
                for fx2, fy2, g in foes:
                    if math.hypot(fx2 - fx_, fy2 - fy_) <= 42.0:
                        g["hp"] -= dmg
                        g["hit"] = 0.12
            else:
                nearest["hp"] -= dmg
                nearest["hit"] = 0.12
            b["cd"] = spec["cd"] * cd_mul
            room.setdefault("fx", []).append({
                "x0": sx, "y0": sy, "x1": fx_, "y1": fy_,
                "life": 0.16, "dur": 0.16, "lv": b["lv"]})

    def _update_ghost_vs_ai(self, gh, dt, rage):
        """鬼在邻居家：砸那边的门，人家的炮台也还手"""
        room = self.ai[gh["room"] - 1]
        if not room["alive"]:
            # 那家已经没了 → 联机改去下一家，单人模式掉头来砸自己
            if self.mode == "lan":
                nxt = self._other_alive_room(exclude=gh["room"])
                if nxt is not None:
                    self._send_ghost_to_room(gh, nxt)
                return
            gh["room"] = 0
            gh["x"] = float(ROOM_W) + self.rng.uniform(20, 60)
            gh["stopx"] = self.ghost_stop(gh["r"])
            gh["stun"] = 0.0
            return

        if self._seat_full(room):
            # 联机玩家的完整房：跟房主一样，设施按冷却一发一发实打实扣血
            self._seat_furn_hit(room, gh["room"], dt)
        else:
            dps = sum(AI_GUN_DPS * lv * (1 + 0.18 * gun_tier(lv)) for lv in room["guns"])
            if dps > 0:
                gh["hp"] -= dps * dt

            # 邻居的炮台也打曳光弹：看邻居家时能看见炮口到鬼身上的弹道
            if room["guns"]:
                room["fx_cd"] = room.get("fx_cd", 0.0) - dt
                if room["fx_cd"] <= 0:
                    room["fx_cd"] = 0.22
                    tx = gh.get("stopx", GHOST_STOP_X)
                    ty = DOOR_Y - 14
                    for i, lv in enumerate(room["guns"][:4]):
                        sx, sy = SLOTS[VIEW_GUN_SLOTS[i]]
                        room.setdefault("fx", []).append({
                            "x0": sx, "y0": sy, "x1": tx, "y1": ty,
                            "life": 0.16, "dur": 0.16, "lv": lv})

        # 门快破了，人机自己也会掏钱修（不再傻等「思考」那一下）；联机玩家自己修，不代劳
        if (not room.get("human") and room["door_hp"] > 0
                and room["door_hp"] < self.ai_door_max(room) * 0.25):
            cost = int(DOOR_REPAIR_COST * room["door_lv"])
            if room["coins"] >= cost:
                room["coins"] -= cost
                room["door_hp"] = min(self.ai_door_max(room),
                                      room["door_hp"] + self.ai_door_max(room) * DOOR_REPAIR_RATE)
                room["msg"] = "边打边修门"
        if room["door_hp"] > 0:
            room["door_hp"] -= gh["atk"] * rage * dt
            room["hit"] = 0.15
            if room["door_hp"] <= 0:
                room["door_hp"] = 0.0
                self.events.append({"type": "ai_door", "idx": gh["room"] - 1,
                                    "name": room["name"]})
        else:
            room["bed_hp"] -= gh["atk"] * rage * dt
            room["hit"] = 0.2
            if room["bed_hp"] <= 0:
                room["bed_hp"] = 0.0
                room["alive"] = False
                room["msg"] = "床被拆了"
                self.events.append({"type": "ai_dead", "idx": gh["room"] - 1,
                                    "name": room["name"]})
                gh["room"] = 0
                gh["x"] = float(ROOM_W) + self.rng.uniform(20, 60)
                gh["stopx"] = self.ghost_stop(gh["r"])

    def _blocking_furn(self, gh):
        for b in self.furn.values():
            sx, sy = SLOTS[b["slot"]]
            if math.hypot(sx - gh["x"], sy - gh["y"]) < 40 + gh["r"]:
                return b
        return None

    def _slow_factor(self, gh):
        for b in self.furn.values():
            if b["kind"] != "spike":
                continue
            sx, sy = SLOTS[b["slot"]]
            if math.hypot(sx - gh["x"], sy - gh["y"]) <= FURN["spike"]["range"]:
                return FURN["spike"]["slow"]
        return 1.0

    def _update_furn(self, dt):
        for b in self.furn.values():
            spec = FURN[b["kind"]]
            if b["hit"] > 0:
                b["hit"] = max(0.0, b["hit"] - dt)
            # 游戏机不打架；闪电在 step() 里统一结算
            if spec.get("gen"):
                continue
            if b["cd"] > 0:
                b["cd"] -= dt
                continue
            sx, sy = SLOTS[b["slot"]]
            hit = [gh for gh in self.ghosts
                   if gh.get("room", 0) == 0
                   and math.hypot(gh["x"] - sx, gh["y"] - sy) <= spec["range"]]
            if not hit:
                continue
            dmg = spec["dmg"] * b["lv"]
            if b["kind"] == "spike":
                # 陷阱不发射东西，踩到就挨打
                nearest = min(hit, key=lambda g: math.hypot(g["x"] - sx, g["y"] - sy))
                nearest["hp"] -= dmg
                nearest["hit"] = 0.12
            elif b["kind"] == "bolt":
                # 电磁塔：瞬间一道电弧，命中即麻痹
                nearest = min(hit, key=lambda g: math.hypot(g["x"] - sx, g["y"] - sy))
                nearest["hp"] -= dmg
                nearest["hit"] = 0.12
                nearest["stun"] = max(nearest.get("stun", 0.0), spec["stun"])
                self.zaps.append({"x0": sx, "y0": sy - 4,
                                  "x1": nearest["x"], "y1": nearest["y"],
                                  "life": 0.16, "lv": b["lv"]})
            else:
                # 炮台：真的打出一发子弹，飞到身上才算伤害
                nearest = min(hit, key=lambda g: math.hypot(g["x"] - sx, g["y"] - sy))
                ux, uy = nearest["x"] - sx, nearest["y"] - sy
                ud = math.hypot(ux, uy) or 1.0
                self.flashes.append({"x": sx + ux / ud * 20, "y": sy + uy / ud * 20,
                                     "life": 0.09, "color": spec["color"],
                                     "lv": b["lv"]})
                self.bullets.append({
                    "x": sx + ux / ud * 18, "y": sy + uy / ud * 18,
                    "dx": ux / ud, "dy": uy / ud,
                    "tx": nearest["x"], "ty": nearest["y"],
                    "spd": 430.0, "dmg": dmg, "uid": nearest["uid"],
                    "lv": b["lv"],
                    "aoe": bool(spec["aoe"]), "radius": 42.0,
                    "color": ("#ffe066" if spec["aoe"]
                              else GUN_TIER_COLORS[gun_tier(b["lv"])]),
                })
            b["cd"] = spec["cd"] * self.tech.cd_mul

    def _ghost_by_uid(self, uid):
        for gh in self.ghosts:
            if gh["uid"] == uid:
                return gh
        return None

    def _update_bullets(self, dt):
        rest = []
        for bl in self.bullets:
            tgt = None if bl["aoe"] else self._ghost_by_uid(bl["uid"])
            if tgt is not None:                    # 追着鬼跑
                bl["tx"], bl["ty"] = tgt["x"], tgt["y"]
                ux, uy = bl["tx"] - bl["x"], bl["ty"] - bl["y"]
                ud = math.hypot(ux, uy) or 1.0
                bl["dx"], bl["dy"] = ux / ud, uy / ud

            dx, dy = bl["tx"] - bl["x"], bl["ty"] - bl["y"]
            d = math.hypot(dx, dy)
            step = bl["spd"] * dt
            if d <= step:                          # 命中
                if bl["aoe"]:
                    for gh in self.ghosts:
                        if gh.get("room", 0) != 0:
                            continue
                        if math.hypot(gh["x"] - bl["tx"], gh["y"] - bl["ty"]) <= bl["radius"]:
                            gh["hp"] -= bl["dmg"]
                            gh["hit"] = 0.12
                            if "owner" in bl:
                                gh["last_hit"] = bl["owner"]
                    self.blasts.append({"x": bl["tx"], "y": bl["ty"], "life": 0.22,
                                        "color": bl["color"]})
                elif tgt is not None:
                    tgt["hp"] -= bl["dmg"]
                    tgt["hit"] = 0.10
                    if "owner" in bl:
                        tgt["last_hit"] = bl["owner"]
                self.sparks.append({"x": bl["tx"], "y": bl["ty"], "life": 0.13})
                continue

            bl["x"] += dx / d * step
            bl["y"] += dy / d * step
            rest.append(bl)
        self.bullets = rest

        for z in self.zaps:
            z["life"] -= dt
        self.zaps = [z for z in self.zaps if z["life"] > 0]
        for e in self.blasts:
            e["life"] -= dt
        self.blasts = [e for e in self.blasts if e["life"] > 0]
        for e in self.sparks:
            e["life"] -= dt
        self.sparks = [e for e in self.sparks if e["life"] > 0]
        for e in self.flashes:
            e["life"] -= dt
        self.flashes = [e for e in self.flashes if e["life"] > 0]


# ==================== 局域网联机：快照 + 房主会话 ====================
def coop_snapshot(game, host_name="房主"):
    """4 人合作守门模式的快照：公共门 + 4 位玩家各自的钱/床/炮台/科研 + 鬼群 + 横幅事件"""
    seats = []
    for p in game.coop_players():
        seats.append({
            "seat": p["seat"], "name": p["name"], "color": p["color"],
            "active": bool(p["active"]), "alive": bool(p["alive"]),
            "coins": int(p["coins"]), "lightning": round(p["lightning"], 1),
            "bed_lv": int(p["bed_lv"]), "bed_hp": round(p["bed_hp"], 1),
            "bed_max": round(max(1.0, p["bed_max"]), 1),
            "income": round(p["income"], 2), "bolt_rate": round(p["bolt_rate"], 2),
            "sleeping": bool(p["sleeping"]),
            "tech": {"points": int(p["tech_points"]),
                     "levels": dict(p["tech_levels"])},
            "furn": [[int(b["slot"]), b["kind"], int(b["lv"]),
                      round(b.get("hp", 0)), round(b.get("max", 0)),
                      int(b.get("owner", p["seat"]))]
                     for b in p["furn"].values()],
            "pick": p["pick"], "auto": bool(p["auto"]),
            "contrib": int(p["contrib"]), "paid": round(p["paid"], 1),
            "kills": int(p["kills"]),
        })
    return {
        "t": round(game.t, 2),
        "mode": "coop",
        "phase": game.phase,
        "night": game.night,
        "timer": round(game.timer, 1),
        "msg": game.msg,
        "kills": game.kills,
        "door": {"lv": game.door_lv, "hp": round(game.door_hp, 1),
                 "max": round(max(1.0, game.door_max), 1),
                 "alive": game.door_hp > 0},
        "seats": seats,
        "box": ([round(game.box["x"]), round(game.box["y"])]
                if game.box is not None else None),
        "ghosts": [{
            "kind": g["kind"], "lv": g["lv"], "room": 0,
            "x": round(g["x"], 1), "y": round(g["y"], 1),
            "hp": round(g["hp"], 1), "max": round(max(1.0, g["max"]), 1),
            "r": g["r"], "stopx": round(g.get("stopx", GHOST_STOP_X), 1),
            "fleeing": bool(g.get("fleeing")),
        } for g in game.ghosts],
        "fx": list(game.coop_fx[-12:]),
    }


def dorm_snapshot(game, host_name="房主"):
    """把房主这一帧的状态压成一份可以 JSON 化的快照，发给联机客户端"""
    if getattr(game, "mode", "") == "coop":
        return coop_snapshot(game, host_name)
    return {
        "t": round(game.t, 2),
        "phase": game.phase,
        "night": game.night,
        "timer": round(game.timer, 1),
        "msg": game.msg,
        "host": {
            "name": host_name,
            "alive": bool(getattr(game, "alive0", True)) and game.bed_hp > 0,
            "bed_lv": game.bed_lv,
            "bed_hp": round(game.bed_hp, 1),
            "bed_max": round(game.bed_max, 1),
            "door_lv": game.door_lv,
            "door_hp": round(game.door_hp, 1),
            "door_max": round(game.door_max, 1),
            "sleeping": bool(game.sleeping),
            "coins": int(game.coins),
            "furn": [[b["slot"], b["kind"], b["lv"], round(b["hp"]), round(b["max"])]
                     for b in game.furn.values()],
        },
        "rooms": [{
            "name": r["name"], "color": r["color"], "alive": bool(r["alive"]),
            "human": bool(r.get("human")), "auto": bool(r.get("auto")),
            "coins": int(r["coins"]),
            "bed_lv": r["bed_lv"], "bed_hp": round(r["bed_hp"], 1),
            "bed_max": round(game.ai_bed_max(r), 1),
            "door_lv": r["door_lv"], "door_hp": round(r["door_hp"], 1),
            "door_max": round(game.ai_door_max(r), 1),
            "income": round(game.ai_income(r), 2),
            "guns": list(r["guns"]), "mines": r["mines"],
            "lightning": round(r.get("lightning", 0.0), 1),
            "bolt_rate": round(game.seat_bolt_rate(r), 2),
            "sleeping": bool(r.get("sleeping", True)),
            "pick": r.get("pick", "gun"),
            "furn": [[b["slot"], b["kind"], b["lv"], round(b.get("hp", 0)),
                      round(b.get("max", 0))]
                     for b in (r.get("furn") or {}).values()],
            "tech": ({"points": r["tech"].points, "levels": dict(r["tech"].levels)}
                     if r.get("tech") is not None else None),
            "box": ([round(r["box"]["x"]), round(r["box"]["y"])]
                    if r.get("box") is not None else None),
            "msg": r.get("msg", ""),
        } for r in game.ai],
        "ghosts": [{
            "kind": g["kind"], "lv": g["lv"], "room": g.get("room", 0),
            "x": round(g["x"], 1), "y": round(g["y"], 1),
            "hp": round(g["hp"], 1), "max": round(max(1.0, g["max"]), 1),
            "r": g["r"], "stopx": round(g.get("stopx", GHOST_STOP_X), 1),
            "fleeing": bool(g.get("fleeing")),
        } for g in game.ghosts],
    }


class DormLanHost:
    """局域网房主会话：谁坐哪个座位、把客人操作转给 DormGame、定时广播快照。
    纯逻辑，不碰 tkinter；界面每帧调 poll() 拿提示、调 tick() 广播快照。
    """

    def __init__(self, game, host_name, link, coop=True):
        self.game = game
        self.host_name = (str(host_name or "").strip() or "房主")[:8]
        self.link = link
        self.coop = bool(coop)         # 默认「4 人合作守门」；False 才是旧版各守一间
        self._init_common()

    def _init_common(self):
        game = self.game
        game.lan_host_name = self.host_name
        self.started = False
        self.seat_of = {}      # cid -> seat(1~3)
        self.name_of = {}      # cid -> 昵称
        self.last_snap = 0.0
        self.last_players = []

    # ---------- 大厅 ----------
    def players(self):
        out = [{"seat": 0, "name": self.host_name}]
        for cid, seat in sorted(self.seat_of.items(), key=lambda kv: kv[1]):
            out.append({"seat": seat, "name": self.name_of.get(cid, f"玩家{seat}")})
        self.last_players = out
        return out

    def _free_seat(self):
        used = set(self.seat_of.values())
        for s in range(1, len(self.game.ai) + 1):
            if s not in used:
                return s
        return None

    def _resync(self):
        """把「谁坐在哪」重新按到 game 上（开局 / 重开 / 掉线后用）"""
        self.link.seat_count = len(self.seat_of)
        for seat in range(1, len(self.game.ai) + 1):
            cid = None
            for c, s in self.seat_of.items():
                if s == seat:
                    cid = c
                    break
            self.game.unseat_human(seat)
            if cid is not None:
                self.game.seat_human(seat, self.name_of.get(cid, f"玩家{seat}"))

    # ---------- 收消息 ----------
    def poll(self):
        """处理网络消息，返回要显示给房主的提示文本列表"""
        toasts = []
        for item in self.link.poll():
            if item.get("type") == "gone":
                cid = item.get("cid")
                seat = self.seat_of.pop(cid, None)
                nm = self.name_of.pop(cid, "")
                if seat:
                    self.link.seat_count = len(self.seat_of)
                    if self.coop:
                        if self.started and self.game.mode == "coop":
                            self.game.coop_dropout(seat)
                            what = "TA 的床和炮台进入 AI 托管"
                        else:
                            what = "TA 离开了大厅"
                        self.link.broadcast({"op": "lobby", "players": self.players(),
                                             "started": self.started})
                        toasts.append(f"「{nm or ('玩家' + str(seat))}」掉线了，{what}")
                        self.broadcast_state(force=True)
                    else:
                        self.game.unseat_human(seat)
                        self.link.broadcast({"op": "lobby", "players": self.players(),
                                             "started": self.started})
                        toasts.append(f"「{nm or ('座位' + str(seat))}」掉线了，"
                                      f"{seat} 号房交给 AI 托管")
                        self.broadcast_state(force=True)
                continue
            if item.get("type") != "line":
                continue
            cid = item.get("cid")
            obj = item.get("data") or {}
            op = obj.get("op")
            if op == "hello":
                if self.started:
                    self.link.send(cid, {"op": "deny",
                                         "msg": "这一局已经开始了，等房主开下一局再来"})
                    self.link.kick(cid)
                    continue
                seat = self._free_seat()
                if seat is None:
                    self.link.send(cid, {"op": "deny", "msg": "房间满了（最多 3 位客人）"})
                    self.link.kick(cid)
                    continue
                name = str(obj.get("name") or "").strip()[:8] or f"玩家{seat}"
                self.seat_of[cid] = seat
                self.name_of[cid] = name
                self.link.seat_count = len(self.seat_of)
                self.game.seat_human(seat, name)
                self.link.send(cid, {"op": "welcome", "seat": seat, "host": self.host_name,
                                     "coop": bool(self.coop)})
                self.link.broadcast({"op": "lobby", "players": self.players(),
                                     "started": False})
                toasts.append(f"{name} 加入了，" + (f"坐 {seat} 号位" if self.coop
                                                   else f"坐 {seat} 号房"))
            elif op == "act":
                seat = self.seat_of.get(cid)
                if seat is None:
                    continue
                act = str(obj.get("act") or "")
                if self.coop:
                    _ok, info = self.game.coop_action(seat, act)
                else:
                    _ok, info = self.game.room_action(seat, act)
                self.link.send(cid, {"op": "toast", "text": info})
                if _ok and info:
                    toasts.append(info)
                if self.started:
                    self.broadcast_state(force=True)
            elif op == "help":
                # 客人帮另一位玩家（别人或房主）：用客人自己的金币 / 闪电
                seat = self.seat_of.get(cid)
                if seat is None:
                    continue
                if self.coop:
                    self.link.send(cid, {"op": "toast",
                                         "text": "合作守门：大家同守一扇公共门，直接修门 / 升自己的床和炮台就行"})
                    continue
                try:
                    target = int(obj.get("target"))
                except Exception:
                    continue
                ok, info = self.game.help_action(seat, target,
                                                 str(obj.get("act") or ""))
                self.link.send(cid, {"op": "toast", "text": info})
                if ok:
                    self.toast_seat(target, f"🤝 收到帮忙：{info}")
                    if self.started:
                        self.broadcast_state(force=True)
            # 其它不认识的 op 直接忽略
        return toasts

    def toast_seat(self, seat, text):
        """给坐在 seat 的客人发一条提示（座位空着 / 是房主就忽略）"""
        try:
            seat = int(seat)
        except Exception:
            return
        for c, s in self.seat_of.items():
            if s == seat and self.link.alive():
                self.link.send(c, {"op": "toast", "text": text})
                return

    # ---------- 开局 / 重开 ----------
    def start(self):
        """房主点开始：重开一局联机模式，把在座的客人放进座位，广播开局"""
        g = self.game
        if self.coop:
            players = [(0, self.host_name)]
            for cid, seat in sorted(self.seat_of.items(), key=lambda kv: kv[1]):
                players.append((seat, self.name_of.get(cid, f"玩家{seat}")))
            g.coop_setup(players)
            g.lan_host_name = self.host_name
            g.msg = ("👥 4 人合作守门：大家同守一扇公共门，每人独立金币、自己的床和炮台；"
                     "鬼从走廊来砸门，门破进屋拆床——谁不修门，谁就是内鬼")
            self.link.seat_count = len(self.seat_of)
            self.started = True
            self.link.broadcast({"op": "start", "coop": True})
            self.broadcast_state(force=True)
            return
        g.mode = "lan"
        g.reset()
        g.mode = "lan"
        g.lan_host_name = self.host_name      # 帮忙提示里显示「谁帮了谁」
        g.win_night = 10 ** 9
        g.msg = ("🌐 联机模式：每人守一间，鬼每夜轮流砸一家；"
                 "床被拆就出局，全队守得越久越好")
        self._resync()
        self.started = True
        self.link.broadcast({"op": "start", "coop": False})
        self.broadcast_state(force=True)

    def restart(self):
        self.start()

    # ---------- 广播 ----------
    def broadcast_state(self, force=False):
        if not self.started or not self.link.alive():
            return
        now = time.time()
        if not force and now - self.last_snap < 0.08:
            return
        self.last_snap = now
        self.link.broadcast({"op": "state", "s": dorm_snapshot(self.game, self.host_name)})

    def tick(self):
        self.broadcast_state()


# ==================== 绘制 ====================
# 这一层只调用 canvas 的 create_* / delete 接口，
# 所以 Tk 的 Canvas 和自己实现的离屏画布都能拿来画同一套画面。

def _bar(cv, x0, y0, x1, y1, ratio, color, back="#000000"):
    cv.create_rectangle(x0, y0, x1, y1, fill=back, width=0)
    r = max(0.0, min(1.0, ratio))
    if r <= 0:
        return
    if (y1 - y0) > (x1 - x0):          # 竖条：从下往上
        cv.create_rectangle(x0, y1 - (y1 - y0) * r, x1, y1, fill=color, width=0)
    else:
        cv.create_rectangle(x0, y0, x0 + (x1 - x0) * r, y1, fill=color, width=0)


def draw_room(cv, game):
    for gy in range(0, ROOM_H, 60):
        for gx in range(0, ROOM_W, 60):
            fill = C["floor_a"] if (gx // 60 + gy // 60) % 2 == 0 else C["floor_b"]
            cv.create_rectangle(gx, gy, gx + 60, gy + 60, fill=fill, width=0)
    cv.create_rectangle(0, 0, ROOM_W, 14, fill=C["wall"], width=0)
    cv.create_rectangle(0, ROOM_H - 12, ROOM_W, ROOM_H, fill=C["wall"], width=0)
    cv.create_rectangle(0, 0, 10, ROOM_H, fill=C["wall"], width=0)
    # 后墙的窗，外面是夜色
    cv.create_rectangle(250, 0, 400, 13, fill="#0a0f1e", width=0)
    cv.create_line(325, 0, 325, 13, fill="#3a4460")
    cv.create_line(250, 6, 400, 6, fill="#3a4460")
    cv.create_text(380, 7, text="🌙", font=("Segoe UI Emoji", 7), fill="#7b88b0")

    # 门外走廊：门右侧整条暗走廊，鬼站在这里砸门，不再出现在屋里
    cv.create_rectangle(CORRIDOR_X, 0, ROOM_W, ROOM_H, fill="#080b14", width=0)
    cv.create_rectangle(CORRIDOR_X, 0, CORRIDOR_X + 3, ROOM_H, fill="#1a1f30", width=0)
    for gy in range(18, ROOM_H, 30):                 # 走廊地砖缝
        cv.create_line(CORRIDOR_X + 4, gy, ROOM_W, gy - 8, fill="#121728")
    for gx in range(CORRIDOR_X + 16, ROOM_W, 18):
        cv.create_line(gx, 14, ROOM_W - 6, ROOM_H - 12, fill="#0d1220")
    cv.create_oval(ROOM_W - 52, 6, ROOM_W - 24, 20, fill="#20283c", width=0)
    cv.create_text(ROOM_W - 38, 13, text="💡", font=("Segoe UI Emoji", 7), fill="#ffe9a8")

    # 空位小点
    for i, (sx, sy) in enumerate(SLOTS):
        if i in game.furn:
            continue
        cv.create_oval(sx - 3, sy - 3, sx + 3, sy + 3, fill="#2c3348", width=0)


def draw_bed(cv, game):
    bx0, by0 = BED_X - BED_W // 2, BED_Y - BED_H // 2
    bx1, by1 = BED_X + BED_W // 2, BED_Y + BED_H // 2

    # 床头柜 + 小台灯
    cv.create_rectangle(bx1 + 6, by0 + 20, bx1 + 34, by0 + 62,
                        fill="#3a2a1e", outline="#26160e")
    cv.create_oval(bx1 + 14, by0 + 26, bx1 + 26, by0 + 38, fill="#ffd97a", width=0)
    cv.create_line(bx1 + 6, by0 + 48, bx1 + 34, by0 + 48, fill="#26160e")

    # 床架 / 床垫：等级越高，床架越讲究（1-2 破木床 / 3-4 带金边 / 5-6 有床头板 / 7-8 带床柱帐篷 / 9-10 黄金大床）
    lv = game.bed_lv
    tier = min(5, (lv + 1) // 2)
    frame = ("#4a2f1c", "#3f2a18", "#4a3418", "#2f2a4a", "#8a6a1e")[tier - 1]
    sheet = ("#e8e2d4", "#eee8da", "#f2ecdf", "#e9e4f6", "#fff6de")[tier - 1]
    cv.create_rectangle(bx0 - 6, by0 - 6, bx1 + 6, by1 + 6,
                        fill=frame if game.flash <= 0 else C["ghost"], width=0)
    cv.create_rectangle(bx0, by0, bx1, by1, fill=sheet, width=0)

    if tier >= 3:                 # 床头板
        cv.create_rectangle(bx0 - 4, by0 - 14, bx1 + 4, by0 - 3,
                            fill=frame, outline="#ffd97a" if tier >= 4 else frame)
    if tier >= 4:                 # 四角床柱 + 顶篷边
        for px in (bx0 - 8, bx1 + 8):
            for py in (by0 - 16, by1 + 2):
                cv.create_oval(px - 5, py - 5, px + 5, py + 5,
                               fill="#c8a24a", width=0)
        cv.create_line(bx0 - 8, by0 - 16, bx1 + 8, by0 - 16, fill="#c8a24a", width=2)

    # 枕头（高级床多一只）
    cv.create_rectangle(bx0 + 10, by0 + 8, bx1 - 10, by0 + 44,
                        fill="#ffffff", outline="#c9c2b2")
    if tier >= 2:
        cv.create_rectangle(bx0 + 12, by0 + 34, bx1 - 12, by0 + 50,
                            fill="#f4f6ff", outline="#c9c2b2")

    # 被子：等级越高越花哨
    blanket = ("#2e6fb8", "#3a7fd0", "#2f8f6b", "#7a3f9e", "#b8860b")[tier - 1]
    trim = ("#4a8fd8", "#5a9ee6", "#49b184", "#a05fc4", "#ffd97a")[tier - 1]
    bump = ("#3f86d4", "#4f96e4", "#3fa87e", "#9450b8", "#d4a017")[tier - 1]
    vy = by0 + 62
    cv.create_rectangle(bx0 + 4, vy, bx1 - 4, by1 - 4, fill=blanket, width=0)
    cv.create_rectangle(bx0 + 4, vy, bx1 - 4, vy + 10, fill=trim, width=0)
    # 被面花纹（先画，再让身体盖上去）
    if tier <= 2:
        for k in range(3):
            cv.create_line(bx0 + 16 + k * 34, vy + 40, bx0 + 16 + k * 34, by1 - 10,
                           fill="#255a96")
    else:
        for k in range(4):
            for j in range(2):
                cx0 = bx0 + 16 + k * 26
                cy0 = vy + 46 + j * 24
                cv.create_rectangle(cx0, cy0, cx0 + 10, cy0 + 10, fill=trim, width=0)
    # 被子下面隆起的身体
    cv.create_oval(BED_X - 50, vy + 6, BED_X + 50, vy + 40, fill=bump, width=0)
    if tier >= 4:                 # 金边
        cv.create_rectangle(bx0 + 4, vy, bx1 - 4, by1 - 4,
                            outline="#ffd97a", width=2)
    if tier == 5:                 # 会呼吸的金光
        glow = 0.5 + 0.5 * math.sin(game.t * 2.6)
        cv.create_rectangle(bx0 - 7, by0 - 7, bx1 + 7, by1 + 7,
                            outline="#fff2b0" if glow > 0.6 else "#ffd97a", width=2)

    # 躺着的人
    hx, hy = BED_X, by0 + 27
    cv.create_oval(hx - 16, hy - 17, hx + 16, hy + 9,
                   fill="#3a2a1e", width=0)          # 头发
    cv.create_oval(hx - 13, hy - 11, hx + 13, hy + 13,
                   fill="#f0c9a0", outline="#c99a6d")  # 脸
    cv.create_line(hx - 8, hy - 2, hx - 3, hy - 2, fill="#3a2a1e", width=2)
    cv.create_line(hx + 3, hy - 2, hx + 8, hy - 2, fill="#3a2a1e", width=2)
    if game.sleeping:
        cv.create_oval(hx - 5, hy + 5, hx + 5, hy + 11, fill="#a05a5a", width=0)
        for k, z in enumerate(("z", "Z", "Z")):
            cv.create_text(hx + 30 + k * 15, hy - 20 - k * 15, text=z,
                           font=("Consolas", 10 + k * 3, "bold"), fill="#7fd6a0")

    _bar(cv, bx0, by1 + 10, bx1, by1 + 18, game.bed_hp / game.bed_max, "#2ecc71")
    cv.create_text(BED_X, by1 + 30, text=f"床 Lv{game.bed_lv}",
                   font=(UI_FONT, 9, "bold"), fill="#8fd6a8")


def draw_door(cv, game):
    dy0, dy1 = DOOR_Y - DOOR_HALF, DOOR_Y + DOOR_HALF
    # 有鬼在砸门时，门跟着抖
    being_hit = game.door_alive and any(gh["x"] <= gh.get("stopx", GHOST_STOP_X) + 1
                                        for gh in game.ghosts)
    dx = math.sin(game.t * 34) * 1.8 if being_hit else 0

    # 门洞：门就装在走廊入口，黑的是门外
    cv.create_rectangle(DOOR_X - DOOR_HALF_W - 8, dy0 - 10,
                        CORRIDOR_X + 2, dy1 + 10,
                        fill="#080b14", width=0)

    if game.door_alive:
        lv = game.door_lv
        tier = min(5, (lv + 1) // 2)      # 1-2 / 3-4 / 5-6 / 7-8 / 9-10
        # 门框随等级换材质：木头 → 铁 → 装甲 → 会发光的能量框
        frame = ("#3a2a1e", "#3a2a1e", "#333b46", "#2b3a4e", "#2a1f4a")[tier - 1]
        cv.create_rectangle(DOOR_X - DOOR_HALF_W - 6, dy0 - 10,
                            DOOR_X + DOOR_HALF_W + 6, dy1 + 10,
                            fill=frame, width=0)
        if tier == 1:                     # 木板门
            wood, plank, band = "#8a5a2b", "#a06a34", None
        elif tier == 2:                   # 木板 + 铁条
            wood, plank, band = "#7d5226", "#96632f", "#b8c2d0"
        elif tier == 3:                   # 铁门
            wood, plank, band = "#5d6470", "#757d8a", "#d6dde8"
        elif tier == 4:                   # 装甲门：蓝灰 + 黄黑警示条
            wood, plank, band = "#42506a", "#596a86", "#ffd166"
        else:                             # 能量门：紫黑 + 青色光带
            wood, plank, band = "#241a44", "#3a2c66", None

        x0 = DOOR_X - DOOR_HALF_W + dx
        x1 = DOOR_X + DOOR_HALF_W + dx
        cv.create_rectangle(x0, dy0, x1, dy1, fill=wood, width=0)
        seg = (DOOR_HALF * 2 - 14) / 3
        for k in range(3):
            yy = dy0 + 7 + k * seg
            cv.create_rectangle(x0 + 2, yy, x1 - 2, yy + seg - 6,
                                fill=plank, width=0)
        if band:                          # 横向加固条 + 铆钉
            for yy in (dy0 + 30, dy0 + 100):
                cv.create_rectangle(x0 - 1, yy, x1 + 1, yy + 7, fill=band, width=0)
                for px in (x0 + 6, x1 - 6):
                    cv.create_oval(px - 2, yy + 2, px + 2, yy + 6,
                                   fill="#3a4250", width=0)
        if tier >= 3:                     # 四角铆钉，越高级越像工业件
            for px in (x0 + 4, x1 - 4):
                for py in (dy0 + 10, dy1 - 10):
                    cv.create_oval(px - 3, py - 3, px + 3, py + 3,
                                   fill="#c8d2e0", width=0)
        if tier == 4:                     # 警示斜纹
            for k in range(3):
                yy = DOOR_Y - 26 + k * 26
                cv.create_line(x0 + 3, yy, x1 - 3, yy + 14, fill="#111827", width=4)
                cv.create_line(x0 + 3, yy + 7, x1 - 3, yy + 21, fill="#ffd166", width=3)
        if tier == 5:                     # 能量门：中间一道会呼吸的光带
            glow = 0.5 + 0.5 * math.sin(game.t * 3.4)
            cv.create_rectangle(x0 + 6, dy0 + 18, x0 + 11, dy1 - 18,
                                fill="#7cf3ff", width=0)
            cv.create_rectangle(x1 - 11, dy0 + 18, x1 - 6, dy1 - 18,
                                fill="#7cf3ff", width=0)
            cv.create_oval(DOOR_X - 9 + dx, DOOR_Y - 9, DOOR_X + 9 + dx, DOOR_Y + 9,
                           outline="#7cf3ff", width=2)
            gr = max(2, int(6 * glow))
            cv.create_oval(DOOR_X - gr + dx, DOOR_Y - gr,
                           DOOR_X + gr + dx, DOOR_Y + gr,
                           fill="#d9fffe", width=0)
        # 门把手（高级门换成发光圆环）
        if tier <= 3:
            cv.create_oval(x1 - 9, DOOR_Y - 5, x1 - 1, DOOR_Y + 5,
                           fill="#ffd97a", width=0)
        else:
            cv.create_oval(x1 - 10, DOOR_Y - 6, x1 - 2, DOOR_Y + 6,
                           outline="#7cf3ff", width=2)

        ratio = game.door_hp / game.door_max
        # 耐久条放到门框上沿，避免和门口站着的鬼叠在一起
        _bar(cv, DOOR_X - 28, dy0 - 30, DOOR_X + 28, dy0 - 24,
             ratio, "#e8b74a" if ratio > 0.35 else "#e94560", back="#2a1f14")
        cv.create_rectangle(DOOR_X - 28, dy0 - 30, DOOR_X + 28, dy0 - 24,
                            outline="#5a4a2a", width=1)
        cv.create_text(DOOR_X, dy0 - 40, text=f"门 Lv{lv}  {int(game.door_hp)}",
                       font=(UI_FONT, 8, "bold"), fill="#e8b74a")
    else:
        # 门框残骸：木板被撞断，边缘全是毛刺
        cv.create_polygon([DOOR_X - 22, dy0 - 8, DOOR_X + 20, dy0 - 10,
                           DOOR_X + 6, dy0 + 20, DOOR_X - 18, dy0 + 12],
                          fill="#4a2f1c", width=0)
        cv.create_polygon([DOOR_X - 20, dy1 + 10, DOOR_X + 18, dy1 + 6,
                           DOOR_X + 4, dy1 - 18, DOOR_X - 16, dy1 - 6],
                          fill="#4a2f1c", width=0)
        cv.create_line(DOOR_X - DOOR_HALF_W, dy0 + 8, DOOR_X - DOOR_HALF_W, dy1 - 8,
                       fill="#e94560", width=2, dash=(6, 8))
        cv.create_line(DOOR_X + DOOR_HALF_W, dy0 + 8, DOOR_X + DOOR_HALF_W, dy1 - 8,
                       fill="#e94560", width=2, dash=(6, 8))
        # 整块门板被撞下来，斜靠在门边的墙上
        cv.create_polygon([DOOR_X - 66, dy1 - 4, DOOR_X - 46, dy0 + 22,
                           DOOR_X - 26, dy0 + 30, DOOR_X - 44, dy1 + 4],
                          fill="#8a5a2b", outline="#3a2a1e", width=2)
        for k in (1, 2):
            t = k / 3
            cv.create_line(DOOR_X - 62 + 18 * t, dy1 - 2 - 60 * t,
                           DOOR_X - 44 + 18 * t, dy1 + 2 - 60 * t,
                           fill="#6d4520", width=1)
        cv.create_text(DOOR_X, dy0 - 40, text="门 已 破",
                       font=(UI_FONT, 8, "bold"), fill="#e94560")


def draw_gun(cv, sx, sy, lv, t, r=None, color=None):
    """炮台：每 5 级换一次外观（单管 → 双管 → 三联 → 四联 → 星环）"""
    tier = gun_tier(lv)
    col = color or GUN_TIER_COLORS[tier]
    if r is None:
        r = 17 + min(8, lv * 1.4)
    ang = math.atan2(DOOR_Y - sy, DOOR_X - sx)

    cv.create_oval(sx - r - 2, sy - r + 4, sx + r + 2, sy + r + 8,
                   fill="#12161f", width=0)
    cv.create_oval(sx - r, sy - r, sx + r, sy + r,
                   fill="#141a2a", outline=col, width=2)
    # 外圈：每高一个档次多一层
    for k in range(tier):
        rr = r + 3 + k * 4
        cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr, outline=col, width=1)
    # 炮管：数量 = 档位 + 1，越高级越长
    n = tier + 1
    spread = 0.16 + 0.05 * tier
    for k in range(n):
        a = ang + (k - (n - 1) / 2) * spread
        ln = r + 8 + tier * 4
        ex, ey = sx + math.cos(a) * ln, sy + math.sin(a) * ln
        cv.create_line(sx, sy, ex, ey, fill=col,
                       width=max(3, 7 - tier), capstyle="round")
        cv.create_oval(ex - 2.5, ey - 2.5, ex + 2.5, ey + 2.5,
                       fill="#ffffff", width=0)
    cv.create_oval(sx - 6, sy - 6, sx + 6, sy + 6,
                   fill="#0a2630", outline=col, width=1)
    if tier >= 2:
        cv.create_oval(sx - 2.5, sy - 2.5, sx + 2.5, sy + 2.5, fill=col, width=0)
    if tier >= 3:
        ph = t * 2.2
        for k in range(3):
            a = math.degrees(ph + k * 2.09)
            cv.create_arc(sx - r - 6, sy - r - 6, sx + r + 6, sy + r + 6,
                          start=a, extent=70, style="arc", outline=col, width=2)
    if tier >= 4:
        for k in range(8):
            a = t * 1.6 + k * math.pi / 4
            px = sx + math.cos(a) * (r + 9)
            py = sy + math.sin(a) * (r + 9)
            cv.create_oval(px - 1.6, py - 1.6, px + 1.6, py + 1.6,
                           fill=col, width=0)
    return r


def draw_arcade(cv, sx, sy, lv, t, r, col):
    """游戏机：Lv1 街机 / Lv3 双屏 / Lv5 霓虹 / Lv7 旗舰，档位越高越花"""
    tier = arcade_tier(lv)
    body = ("#243447", "#2d2440", "#12303c", "#3a2a12")[tier]
    trim = ARCADE_TIER_COLORS[tier]
    w = (14, 17, 19, 22)[tier]
    top = sy - r - 4 - tier * 2
    bot = min(ROOM_H - 6, sy + r + 2)

    if tier >= 2:                                   # 机身两侧的灯条
        ph = t * 4.2
        for side in (-1, 1):
            for k in range(4):
                yy = top + 10 + k * (bot - top - 16) / 3
                c = ("#7cf3ff", "#ff6ad5", "#ffd24a", "#8ef0c0")[(k + int(ph)) % 4]
                cv.create_rectangle(sx + side * (w + 2), yy - 2,
                                    sx + side * (w + 5), yy + 2, fill=c, width=0)

    cv.create_rectangle(sx - w, top, sx + w, bot,
                        fill=body, outline=trim, width=2)
    # 顶部灯箱：越高越宽，旗舰加金边
    cv.create_rectangle(sx - w + 2, top + 2, sx + w - 2, top + 8 + tier,
                        fill=trim, outline="#fff6d0" if tier >= 3 else trim)

    if tier == 3:                                   # 旗舰：小皇冠
        cv.create_polygon(sx - 11, top - 1, sx - 8, top - 11, sx - 3, top - 5,
                          sx, top - 14, sx + 3, top - 5, sx + 8, top - 11,
                          sx + 11, top - 1, fill="#ffd24a", outline="#8a6a1e")

    # 屏幕区
    st = top + 12 + (2 if tier >= 2 else 0)
    sb = st + 16 + tier * 2
    if tier == 1:                                   # 双屏：左右各一块
        cv.create_rectangle(sx - w + 4, st, sx - 2, sb, fill="#061019", width=0)
        cv.create_rectangle(sx + 2, st, sx + w - 4, sb, fill="#061019", width=0)
        screens = [(sx - w + 4, sx - 2), (sx + 2, sx + w - 4)]
    elif tier == 3:                                 # 旗舰：上下双屏
        cv.create_rectangle(sx - w + 4, st, sx + w - 4, st + 11,
                            fill="#061019", width=0)
        cv.create_rectangle(sx - w + 4, st + 13, sx + w - 4, sb + 2,
                            fill="#061019", width=0)
        screens = [(sx - w + 4, sx + w - 4)]
    else:
        cv.create_rectangle(sx - w + 4, st, sx + w - 4, sb,
                            fill="#061019", width=0)
        screens = [(sx - w + 4, sx + w - 4)]

    # 屏幕上的像素小游戏：数量随档位变多，颜色也换
    pix_cols = ("#7cf3ff", "#ff9fe0", "#ffd24a")[tier % 3]
    for k in range(3 + tier):
        px = sx - w + 7 + (math.sin(t * 3.1 + k * 2.1) * 0.5 + 0.5) * (w * 2 - 14)
        py = st + 4 + (k % 4) * 4
        cv.create_rectangle(px - 2, py - 2, px + 2, py + 2,
                            fill=pix_cols if k % 2 else trim, width=0)
    if tier >= 2:                                   # 屏幕扫描线
        for yy in range(st + 3, sb, 4):
            cv.create_line(sx - w + 5, yy, sx + w - 5, yy,
                           fill="#123044" if tier < 3 else "#3a2f10")

    # 操作面板
    panel_y = sb + 3
    cv.create_line(sx - w + 3, panel_y, sx + w - 3, panel_y, fill="#3a4b60")
    joy = 1 if tier == 0 else 2
    for k in range(joy):
        jx = sx - w + 8 + k * 10
        cv.create_oval(jx - 3, panel_y + 3, jx + 3, panel_y + 9,
                       fill="#ff5a5a", width=0)
    for k in range(2 + tier):
        bx = sx - 1 + k * 5
        cv.create_oval(bx - 2, panel_y + 4, bx + 2, panel_y + 8,
                       fill=("#ffd166", "#7cf3ff", "#8ef0c0", "#ff9fe0")[k % 4],
                       width=0)
    if tier >= 2:                                   # 两侧喇叭孔
        for k in range(3):
            for side in (-1, 1):
                cv.create_oval(sx + side * (w - 2) - 1, top + 14 + k * 4,
                               sx + side * (w - 2) + 1, top + 16 + k * 4,
                               fill="#0a0f18", width=0)

    if tier >= 2:                                   # 霓虹拱门
        glow = 0.5 + 0.5 * math.sin(t * 3.6)
        cv.create_arc(sx - w - 4, top - 7, sx + w + 4, top + 13,
                      start=0, extent=180, style="arc",
                      outline=trim if glow > 0.5 else "#ffffff", width=2)
    if tier >= 3:                                   # 旗舰：绕机身的闪电星点
        for k in range(6):
            a = t * 1.8 + k * math.pi / 3
            px = sx + math.cos(a) * (w + 10)
            py = sy + math.sin(a) * (r + 8)
            cv.create_oval(px - 1.8, py - 1.8, px + 1.8, py + 1.8,
                           fill="#ffe066", width=0)

    cv.create_text(sx, bot - 4, text="⚡", font=("Segoe UI Emoji", 8),
                   fill="#ffe066")


def draw_furn(cv, game):
    for b in game.furn.values():
        spec = FURN[b["kind"]]
        sx, sy = SLOTS[b["slot"]]
        col = spec["color"]
        r = 17 + min(6, b["lv"] * 2)
        ty = sy + r + 12
        if ty + 7 > ROOM_H - 3:       # 贴着地面的格子，标签改画在上方
            ty = sy - r - 12
        cv.create_oval(sx - r - 2, sy - r + 4, sx + r + 2, sy + r + 8,
                       fill="#12161f", width=0)
        cv.create_oval(sx - r, sy - r, sx + r, sy + r,
                       fill="#2a1220" if b["hit"] > 0 else "#141a2a",
                       outline=col, width=2)
        if b["kind"] == "gun":
            draw_gun(cv, sx, sy, b["lv"], game.t, r=r)
        elif b["kind"] == "bomb":
            cv.create_polygon([sx, sy - r, sx + r, sy + r * 0.7,
                               sx - r, sy + r * 0.7], fill=col, outline="")
            cv.create_oval(sx - 4, sy - 4, sx + 4, sy + 4, fill="#2a1a00", width=0)
        elif b["kind"] == "bolt":
            # 电磁塔：三层线圈 + 噼里啪啦的电弧
            cv.create_rectangle(sx - 7, sy + r * 0.15, sx + 7, sy + r,
                                fill="#4a3a10", width=0)
            for k in range(3):
                yy = sy - r * 0.55 + k * 9
                cv.create_oval(sx - r * 0.72, yy - 5, sx + r * 0.72, yy + 5,
                               outline=col, width=2)
            ph = game.t * 9
            for k in (-1, 1):
                cv.create_line(sx + k * 5, sy - r * 0.75,
                               sx + k * 10 + math.sin(ph + k) * 5, sy - r * 1.25,
                               fill="#fff6b0", width=2)
        elif b["kind"] == "mine":
            # 矿场：一堆石头，里面长晶体；等级越高晶体越多越大
            name, mcol = MINE_TIERS[min(b["lv"], MINE_MAX_LV) - 1]
            cv.create_oval(sx - r - 1, sy + r * 0.2, sx + r + 1, sy + r,
                           fill="#2b3247", width=0)                 # 石堆影子
            cv.create_oval(sx - r * 0.95, sy + r * 0.05, sx + r * 0.1,
                           sy + r * 0.75, fill="#49536e", width=0)
            cv.create_oval(sx - r * 0.2, sy + r * 0.12, sx + r * 0.95,
                           sy + r * 0.8, fill="#3d4760", width=0)
            cv.create_oval(sx - r * 0.55, sy - r * 0.1, sx + r * 0.35,
                           sy + r * 0.42, fill="#586382", width=0)
            # 晶体簇：中间一根最高的，两边依次变矮
            spikes = [(-0.45, 0.62), (0.42, 0.66), (0.0, 1.0)]
            if b["lv"] >= 3:
                spikes += [(-0.15, 0.8), (0.18, 0.78)]
            if b["lv"] >= 5:
                spikes += [(-0.62, 0.45), (0.6, 0.48)]
            for fx, fh in spikes:
                h = (7 + b["lv"] * 2.6) * fh
                cx = sx + fx * r
                w = 3.4 + b["lv"] * 0.35
                cv.create_polygon(cx, sy + 2 - h,
                                  cx + w, sy - h * 0.32,
                                  cx + w * 0.75, sy + 5,
                                  cx - w * 0.75, sy + 5,
                                  cx - w, sy - h * 0.32,
                                  fill=mcol, outline="#ffffff", width=1)
                cv.create_line(cx, sy + 2 - h, cx - w * 0.3, sy - h * 0.1,
                               fill="#ffffff")
            if b["lv"] >= 4:                       # 高级矿场自带呼吸光晕
                gl = 0.5 + 0.5 * math.sin(game.t * 3.4 + sx)
                cv.create_oval(sx - r - 3 - gl * 4, sy - r - 1 - gl * 4,
                               sx + r + 3 + gl * 4, sy + r + 2,
                               outline=mcol, width=1)
        elif b["kind"] == "game":
            draw_arcade(cv, sx, sy, b["lv"], game.t, r, col)
        else:
            for k in (-1, 0, 1):
                cv.create_line(sx - r * 0.8, sy + k * 8,
                               sx + r * 0.8, sy - k * 8, fill=col, width=2)

        if b["kind"] == "game":
            cv.create_text(sx, ty,
                           text=f"Lv{b['lv']}⚡{ARCADE_RATE * (1 + ARCADE_LV_STEP * (b['lv'] - 1)):.2f}",
                           font=("Consolas", 7, "bold"),
                           fill=ARCADE_TIER_COLORS[arcade_tier(b["lv"])])
        elif b["kind"] == "mine":
            nm, mc = MINE_TIERS[min(b["lv"], MINE_MAX_LV) - 1]
            cv.create_text(sx, ty,
                           text=f"{nm} {game.mine_income(b['lv']):.1f}/s",
                           font=(UI_FONT, 7, "bold"), fill=mc)
        elif b["kind"] == "gun":
            cv.create_text(sx, ty,
                           text=f"Lv{b['lv']} {GUN_TIER_NAMES[gun_tier(b['lv'])]}",
                           font=(UI_FONT, 7, "bold"),
                           fill=GUN_TIER_COLORS[gun_tier(b['lv'])])
        else:
            cv.create_text(sx, ty, text=f"{b['lv']}",
                           font=("Consolas", 8, "bold"), fill=C["dim"])
        if b["hp"] < b["max"]:
            _bar(cv, sx - r, sy - r - 7, sx + r, sy - r - 3,
                 b["hp"] / b["max"], "#2ecc71")


def draw_ghosts(cv, game):
    for gh in game.ghosts:
        if gh.get("room", 0):
            continue                   # 在邻居家的鬼不画在这张画布上
        spec = GHOSTS[gh["kind"]]
        gx, gy = int(gh["x"]), int(gh["y"])
        r = gh["r"]
        bob = math.sin(game.t * 3.2 + gh["x"] * 0.05) * 2.5
        body = spec["body"] if gh.get("hit", 0.0) <= 0 else "#ffffff"

        cv.create_oval(gx - r, gy - r + bob, gx + r, gy + r * 0.75 + bob,
                       fill=body, width=0)
        for k in (-1, 0, 1):
            cv.create_oval(gx + k * r * 0.55 - r * 0.32, gy + r * 0.35 + bob,
                           gx + k * r * 0.55 + r * 0.32, gy + r * 0.98 + bob,
                           fill=body, width=0)
        er = max(2.0, r * 0.19)
        for k in (-1, 1):
            cv.create_oval(gx + k * r * 0.38 - er, gy - r * 0.28 + bob - er,
                           gx + k * r * 0.38 + er, gy - r * 0.28 + bob + er,
                           fill=spec["eye"], width=0)
        if gh["kind"] == "big":
            cv.create_oval(gx - r * 0.28, gy + r * 0.05 + bob,
                           gx + r * 0.28, gy + r * 0.45 + bob,
                           fill=spec["eye"], width=0)
        # 逃跑状态：金色虚线圈 + 头顶“逃”字，明确告诉玩家补刀窗口
        if gh.get("fleeing"):
            cv.create_oval(gx - r - 8, gy - r - 8 + bob,
                           gx + r + 8, gy + r * 0.9 + bob,
                           outline="#ffd24a", width=2, dash=(3, 3))
            cv.create_text(gx, gy - r - 22 + bob, text="逃!",
                           font=(UI_FONT, 9, "bold"), fill="#ffd24a")
        # 头顶留一条小血条，等级信息统一放到顶部 boss 条
        _bar(cv, gx - r, gy - r - 12 + bob, gx + r, gy - r - 7 + bob,
             gh["hp"] / gh["max"], "#e94560", back="#2a0d16")


def draw_boss(cv, game):
    """一夜只有一只鬼，顶部常驻它的等级和血量"""
    if not game.ghosts:
        return
    gh = game.ghosts[0]
    spec = GHOSTS[gh["kind"]]
    cx, cy, hw = ROOM_W // 2, 30, 150
    cv.create_rectangle(cx - hw, cy - 12, cx + hw, cy + 12,
                        fill="#12060a", outline="#7a2a3c", width=1)
    ratio = max(0.0, min(1.0, gh["hp"] / gh["max"]))
    if ratio > 0:
        cv.create_rectangle(cx - hw + 1, cy - 11, cx - hw + 1 + (hw * 2 - 2) * ratio,
                            cy + 11, fill="#ffd24a" if gh.get("fleeing") else "#cf3350",
                            width=0)
    cv.create_text(cx, cy, text=f"{spec['name']}  Lv{gh['lv']}   "
                                f"{int(max(0, gh['hp']))}/{int(gh['max'])}"
                                + ("   ▶ 逃跑中!" if gh.get("fleeing") else ""),
                   font=(UI_FONT, 9, "bold"), fill="#ffffff")


def draw_bullets(cv, game):
    # 炮口火光（炮台等级越高，火光越大）
    for e in game.flashes:
        k = max(0.0, e["life"]) / 0.09
        lv = max(1, min(5, e.get("lv", 1)))
        r = 4 + 5 * k + lv * 0.9
        cv.create_oval(e["x"] - r, e["y"] - r, e["x"] + r, e["y"] + r,
                       fill="#ffffff", width=0)
        if lv >= 3:
            cv.create_oval(e["x"] - r - 3, e["y"] - r - 3,
                           e["x"] + r + 3, e["y"] + r + 3,
                           outline=e["color"], width=1)
    # 爆炸圈
    for e in game.blasts:
        r = 40 * (1.0 - max(0.0, e["life"]) / 0.22) + 10
        cv.create_oval(e["x"] - r, e["y"] - r, e["x"] + r, e["y"] + r,
                       outline=e["color"], width=2)
    # 命中火花
    for e in game.sparks:
        k = max(0.0, e["life"]) / 0.13
        r = 2 + 5 * (1 - k)
        cv.create_oval(e["x"] - r, e["y"] - r, e["x"] + r, e["y"] + r,
                       outline="#fff3b0", width=1)
    # 电磁塔的电弧（等级越高，抖得越凶、越粗）
    for z in game.zaps:
        lv = max(1, min(5, z.get("lv", 1)))
        seg = 4 + lv
        amp = 4 + lv * 1.6
        pts = []
        for k in range(seg + 1):
            t = k / float(seg)
            px = z["x0"] + (z["x1"] - z["x0"]) * t
            py = z["y0"] + (z["y1"] - z["y0"]) * t
            if 0 < k < seg:
                px += math.sin(k * 7.3 + game.t * 40) * amp
                py += math.cos(k * 5.1 + game.t * 40) * amp
            pts.extend((px, py))
        cv.create_line(*pts, fill="#fff9c4", width=2 + lv)
        cv.create_line(*pts, fill="#ffe066", width=max(1, lv - 1))
        if lv >= 4:
            cv.create_oval(z["x1"] - 9, z["y1"] - 9, z["x1"] + 9, z["y1"] + 9,
                           outline="#fff9c4", width=2)
    # 飞行中的子弹（等级越高越花）
    for bl in game.bullets:
        _draw_shot(cv, bl, game)


def _draw_shot(cv, bl, game):
    """一颗子弹。lv 1~5 逐级加料：细光点 → 长尾 → 光晕 → 拖影 → 等离子"""
    lv = max(1, min(9, bl.get("lv", 1)))
    tier = gun_tier(bl.get("lv", 1))
    bx, by, dx, dy = bl["x"], bl["y"], bl["dx"], bl["dy"]
    # 颜色跟着炮台档位走：青 → 亮蓝 → 金 → 橙 → 粉
    if bl["aoe"]:
        col = ("#ffe066", "#ffd54a", "#ffc93c", "#ff9f1c", "#ff5a5a")[min(lv, 5) - 1]
    else:
        col = GUN_TIER_COLORS[tier]
    core = "#ffe066" if bl["aoe"] else "#ffffff"

    if bl["aoe"]:
        # 炮弹：等级越高越大，四级起转起来像钻头
        sz = 5.0 + lv * 1.2
        tail = 14 + lv * 5
        cv.create_line(bx - dx * tail, by - dy * tail, bx, by, fill=col, width=2 + lv)
        rot = (game.t * 9 * (1 if lv % 2 else -1)) if lv >= 4 else 0.3
        pts = []
        for k in range(8):
            ang = rot + k * math.pi / 4
            rr = sz if k % 2 == 0 else sz * 0.45
            pts.extend((bx + math.cos(ang) * rr, by + math.sin(ang) * rr))
        cv.create_polygon(pts, fill=col, outline="#ffffff", width=1)
        if lv >= 3:
            cv.create_oval(bx - sz * 1.7, by - sz * 1.7, bx + sz * 1.7, by + sz * 1.7,
                           outline=col, width=1)
        return

    tail = 16 + lv * 5
    tw = 2 if lv <= 2 else 3
    # 1-2 级：一条尾巴；3 级起外圈发光；4 级起断续拖影；5 级带噼啪电丝
    cv.create_line(bx - dx * tail, by - dy * tail, bx, by, fill=col, width=tw)
    cv.create_line(bx - dx * tail * 0.55, by - dy * tail * 0.55, bx, by,
                   fill=core, width=1)
    if lv >= 4:
        for k, f in ((0.75, 2.4), (1.0, 1.8), (1.25, 1.2)):
            px, py = bx - dx * tail * f, by - dy * tail * f
            cv.create_oval(px - f * 2, py - f * 2, px + f * 2, py + f * 2,
                           fill=col, width=0)
    rr = 3.4 + lv * 0.9
    if lv >= 3:
        cv.create_oval(bx - rr - 3, by - rr - 3, bx + rr + 3, by + rr + 3,
                       outline=col, width=1)
    if lv >= 5:
        for s in (-1, 1):
            cv.create_line(bx + s * (rr + 1), by - 5, bx + s * (rr + 6), by - 1,
                           fill="#fff9c4", width=1)
            cv.create_line(bx + s * (rr + 6), by - 1, bx + s * (rr + 2), by + 4,
                           fill="#fff9c4", width=1)
    cv.create_oval(bx - rr, by - rr, bx + rr, by + rr,
                   fill=core, outline=col, width=2)
    if tier >= 1:                      # 5 级起再套一圈同色光环
        cv.create_oval(bx - rr - 6, by - rr - 6, bx + rr + 6, by + rr + 6,
                       outline=col, width=1)


def draw_preview(cv, game, ui):
    if game.phase in ("over", "win"):
        return
    idx = game.nearest_slot(ui["mx"], ui["my"])
    if idx is None or idx in game.furn:
        return
    sx, sy = SLOTS[idx]
    spec = FURN[ui["kind"]]
    cv.create_oval(sx - spec["range"], sy - spec["range"],
                   sx + spec["range"], sy + spec["range"],
                   outline=spec["color"], dash=(3, 5), width=1)
    cv.create_oval(sx - 17, sy - 17, sx + 17, sy + 17,
                   outline=spec["color"], width=2)


def draw_floats(cv, ui, dt):
    keep = []
    for f in ui["floats"]:
        f["life"] -= dt
        f["y"] -= 26 * dt
        if f["life"] > 0:
            cv.create_text(f["x"], f["y"], text=f["text"],
                           font=("Consolas", 11, "bold"), fill=f["color"])
            keep.append(f)
    ui["floats"] = keep


def draw_banner(cv, ui):
    if not ui["banner"]:
        return
    if ui["banner"]["life"] <= 0:
        ui["banner"] = None
        return
    b = ui["banner"]
    # 只盖住中间一条，别把整间屋子糊掉
    cx, cy = ROOM_W // 2, ROOM_H // 2
    edge = "#e94560" if b.get("kind") == "door_break" else "#e8b74a"
    cv.create_rectangle(cx - 196, cy - 38, cx + 196, cy + 38,
                        fill="#141a2b", outline=edge, width=2)
    cv.create_line(cx - 176, cy - 22, cx + 176, cy - 22, fill=edge, width=1)
    cv.create_text(cx, cy - 2, text=b["title"],
                   font=(UI_FONT, 22, "bold"), fill="#ffffff")
    cv.create_text(cx, cy + 24, text=b["sub"],
                   font=(UI_FONT, 9), fill="#9fb0cc")


def draw_over(cv, game):
    if game.phase not in ("over", "win"):
        return
    win = game.phase == "win"
    cv.create_rectangle(0, 0, ROOM_W, ROOM_H, fill="#000000",
                        stipple="gray50", width=0)
    if win:
        for k in range(12):                 # 撒一圈金色的光
            a = game.t * 1.2 + k * math.pi / 6
            px = ROOM_W // 2 + math.cos(a) * 210
            py = ROOM_H // 2 + math.sin(a) * 130
            cv.create_oval(px - 3, py - 3, px + 3, py + 3, fill="#ffd24a", width=0)
    cv.create_text(ROOM_W // 2, ROOM_H // 2 - 34,
                   text="通 关 !" if win else "宿 舍 沦 陷",
                   font=(UI_FONT, 26, "bold"),
                   fill="#ffd24a" if win else C["ghost"])
    cv.create_text(ROOM_W // 2, ROOM_H // 2 + 8,
                   text=(f"鬼已打死 · 第 {game.night} 夜"
                         if win else
                         (f"全队守到第 {game.night} 夜" if getattr(game, "mode", "") == "lan"
                          else f"床被拆了 · 击杀 {game.kills} 只")),
                   font=(UI_FONT, 12), fill=C["text"])
    cv.create_text(ROOM_W // 2, ROOM_H // 2 + 40,
                   text=("点右下「无尽」继续挑战"
                         if win else "点右侧「重新开始」再来一局"),
                   font=(UI_FONT, 10), fill=C["dim"])


class _RoomView:
    """把邻居房间伪装成 DormGame，直接复用床/门/炮台/鬼的画法"""

    mine_income = staticmethod(DormGame.mine_income)

    def __init__(self, game, idx):
        room = game.ai[idx - 1]
        self.room = room
        self.t = game.t
        self.flash = 0.0
        self.sleeping = True
        self.bed_lv = room["bed_lv"]
        self.bed_hp = room["bed_hp"]
        self.bed_max = room.get("bed_max") or DormGame.ai_bed_max(room)
        self.door_lv = room["door_lv"]
        self.door_hp = room["door_hp"]
        self.door_max = room.get("door_max") or DormGame.ai_door_max(room)
        self.door_alive = room["door_hp"] > 0
        self.furn = {}
        furn = room.get("furn")
        if isinstance(furn, dict):
            # 房主侧：联机玩家接管的完整房（六种设施，和房主自己的 furn 同一个格式）
            self.furn = furn
        elif isinstance(furn, (list, tuple)):
            # 联机客户端：快照里压成 [[slot, kind, lv, hp, max], ...]
            for it in furn:
                try:
                    slot, kind, lv, hp, mx = it[:5]
                    self.furn[int(slot)] = {"kind": kind, "lv": int(lv),
                                            "slot": int(slot), "hp": float(hp),
                                            "max": float(mx or 1), "hit": 0.0, "cd": 0.0}
                except Exception:
                    pass
        else:
            for i, lv in enumerate(room["guns"][:4]):
                self.furn[i] = {"kind": "gun", "lv": lv,
                                "slot": VIEW_GUN_SLOTS[i],
                                "hp": FURN["gun"]["hp"], "max": FURN["gun"]["hp"],
                                "hit": 0.0, "cd": 0.0}
        bx = room.get("box")
        if isinstance(bx, dict):
            self.box = dict(bx)       # 房主侧：完整房里刷的盲盒
        elif isinstance(bx, (list, tuple)) and len(bx) >= 2:
            self.box = {"x": float(bx[0]), "y": float(bx[1])}   # 快照里是 [x, y]
        else:
            self.box = None
        self.ghosts = []
        for gh in game.ghosts:
            if gh.get("room", 0) != idx:
                continue
            g2 = dict(gh)
            # 关键：复制体要当成"本房间的鬼"，否则 draw_ghosts 看到 room!=0
            # 会直接跳过——这就是"看邻居家时只看到门在抖、看不到鬼"的原因
            g2["room"] = 0
            sx = gh.get("stopx", GHOST_STOP_X)
            g2["x"] = sx
            g2["y"] = DOOR_Y + (14 if len(self.ghosts) % 2 else -14)
            g2["stopx"] = sx
            self.ghosts.append(g2)


def draw_ai_bullets(cv, game, idx):
    """邻居家炮台的曳光弹：从炮口飞向门口那只鬼"""
    room = game.ai[idx - 1]
    for e in room.get("fx", []):
        p = max(0.0, min(1.0, 1.0 - e["life"] / max(1e-6, e["dur"])))
        x0, y0, x1, y1 = e["x0"], e["y0"], e["x1"], e["y1"]
        bx = x0 + (x1 - x0) * p
        by = y0 + (y1 - y0) * p
        tail = max(0.0, p - 0.38)
        ax = x0 + (x1 - x0) * tail
        ay = y0 + (y1 - y0) * tail
        col = GUN_TIER_COLORS[gun_tier(e.get("lv", 1))]
        cv.create_line(ax, ay, bx, by, fill=col, width=4)
        cv.create_line(ax, ay, bx, by, fill="#ffffff", width=1)
        if p < 0.32:                     # 炮口火光
            rr = 5 * (1 - p / 0.32) + 2
            cv.create_oval(x0 - rr, y0 - rr, x0 + rr, y0 + rr,
                           fill="#fff6c8", width=0)
        if p > 0.72:                     # 命中火花
            rr = 4 * ((p - 0.72) / 0.28) + 1
            cv.create_oval(x1 - rr, y1 - rr, x1 + rr, y1 + rr,
                           outline=col, width=1)


def draw_ai_room(cv, game, idx):
    view = _RoomView(game, idx)
    room = view.room
    draw_room(cv, view)
    draw_bed(cv, view)
    draw_door(cv, view)
    draw_furn(cv, view)
    draw_pickups(cv, view)
    draw_ghosts(cv, view)
    draw_ai_bullets(cv, game, idx)
    cv.create_text(22, 26, anchor="w", text=f"{room['name']} 的房间",
                   font=(UI_FONT, 13, "bold"), fill=room["color"])
    cv.create_text(ROOM_W - 26, 26, anchor="e",
                   text=(f"💰{int(room['coins'])} · 床产 "
                         f"{DormGame.ai_income(room):.1f}/s"
                         + (f" · ⚡{room.get('lightning', 0.0):.1f}"
                            if room.get("tech") is not None else "")
                         + (f" · ⛏{room['mines']}" if room["mines"] else "")),
                   font=(UI_FONT, 8), fill=C["dim"])
    cv.create_text(ROOM_W // 2, ROOM_H - 14,
                   text="这里是邻居家，看归看，动手得回自己房间（点上面的卡片或右侧按钮）",
                   font=(UI_FONT, 8), fill="#9fb0cc")


def draw_pickups(cv, game):
    """地上的好运盲盒"""
    b = game.box
    if b:
        x, y = b["x"], b["y"]
        pulse = 0.5 + 0.5 * math.sin(game.t * 3.6)
        rr = 20 + pulse * 6
        cv.create_oval(x - rr, y - rr, x + rr, y + rr, outline="#ffd24a", width=2)
        cv.create_oval(x - rr + 4, y - rr + 4, x + rr - 4, y + rr - 4,
                       outline="#b8860b", width=1)
        cv.create_rectangle(x - 15, y - 10, x + 15, y + 15,
                            fill="#b8324a", outline="#ffd24a", width=2)
        cv.create_rectangle(x - 15, y - 4, x + 15, y + 3, fill="#ffd24a", width=0)
        cv.create_rectangle(x - 3, y - 10, x + 3, y + 15, fill="#ffd24a", width=0)
        cv.create_oval(x - 7, y - 18, x, y - 10, fill="#ffd24a", width=0)
        cv.create_oval(x, y - 18, x + 7, y - 10, fill="#ffd24a", width=0)
        cv.create_text(x, y + 28, text="好运盲盒", font=(UI_FONT, 8, "bold"),
                       fill="#ffd24a")


def _coop_players_of(g):
    if hasattr(g, "coop_players"):
        return g.coop_players()
    return []


def _draw_coop_room(cv, g, players):
    for gy in range(0, ROOM_H, 60):
        for gx in range(0, ROOM_W, 60):
            fill = C["floor_a"] if (gx // 60 + gy // 60) % 2 == 0 else C["floor_b"]
            cv.create_rectangle(gx, gy, gx + 60, gy + 60, fill=fill, width=0)
    cv.create_rectangle(0, 0, ROOM_W, 14, fill=C["wall"], width=0)
    cv.create_rectangle(0, ROOM_H - 12, ROOM_W, ROOM_H, fill=C["wall"], width=0)
    cv.create_rectangle(0, 0, 10, ROOM_H, fill=C["wall"], width=0)
    # 公共宿舍后墙的窗
    cv.create_rectangle(430, 0, 560, 13, fill="#0a0f1e", width=0)
    cv.create_line(495, 0, 495, 13, fill="#3a4460")
    cv.create_line(430, 6, 560, 6, fill="#3a4460")
    cv.create_text(540, 7, text="🌙", font=("Segoe UI Emoji", 7), fill="#7b88b0")
    # 地板上画条“床位区 / 公共建造区”分隔线
    cv.create_line(252, 20, 252, ROOM_H - 16, fill="#2a3350", dash=(4, 6))
    # 门外走廊
    cv.create_rectangle(CORRIDOR_X, 0, ROOM_W, ROOM_H, fill="#080b14", width=0)
    cv.create_rectangle(CORRIDOR_X, 0, CORRIDOR_X + 3, ROOM_H, fill="#1a1f30", width=0)
    for gy in range(18, ROOM_H, 30):
        cv.create_line(CORRIDOR_X + 4, gy, ROOM_W, gy - 8, fill="#121728")
    for gx in range(CORRIDOR_X + 16, ROOM_W, 18):
        cv.create_line(gx, 14, ROOM_W - 6, ROOM_H - 12, fill="#0d1220")
    cv.create_oval(ROOM_W - 52, 6, ROOM_W - 24, 20, fill="#20283c", width=0)
    cv.create_text(ROOM_W - 38, 13, text="💡", font=("Segoe UI Emoji", 7), fill="#ffe9a8")
    # 公共建造格空位小点（被任何玩家占了的格子不画）
    taken = set()
    for p in players:
        if p.get("active"):
            taken.update(p.get("furn", {}).keys())
    for i, (sx, sy) in enumerate(COOP_SLOTS):
        if i in taken:
            continue
        cv.create_oval(sx - 3, sy - 3, sx + 3, sy + 3, fill="#2c3348", width=0)


def _draw_coop_bed(cv, g, p, seat, night_num):
    bx, by = COOP_BED_POS[seat]
    w, h = COOP_BED_W, COOP_BED_H
    x0, y0, x1, y1 = bx - w / 2, by - h / 2, bx + w / 2, by + h / 2
    col = p["color"]
    name = p["name"]
    if not p.get("active"):
        cv.create_rectangle(x0, y0, x1, y1, outline="#2c3350", dash=(4, 5), width=1)
        cv.create_text(bx, by - 6, text="空 位", font=(UI_FONT, 10, "bold"),
                       fill="#3d4868")
        cv.create_text(bx, by + 12, text="等朋友加入", font=(UI_FONT, 7),
                       fill="#35405c")
        return
    alive = bool(p.get("alive"))
    lv = int(p.get("bed_lv", 1))
    if not alive:
        cv.create_rectangle(x0 - 4, y0 - 4, x1 + 4, y1 + 4, fill="#1a1420",
                            outline="#4a2530", width=2)
        cv.create_rectangle(x0, y0, x1, y1, fill="#241a26", width=0)
        cv.create_text(bx, by - 10, text="💀", font=("Segoe UI Emoji", 22))
        cv.create_text(bx, by + 26, text="床被拆了", font=(UI_FONT, 9, "bold"),
                       fill="#b0566a")
        cv.create_text(bx, y1 + 22, text=f"{name} · 出局观战",
                       font=(UI_FONT, 8, "bold"), fill="#8a6a78")
        return
    tier = min(5, (lv + 1) // 2)
    frame = ("#4a2f1c", "#3f2a18", "#4a3418", "#2f2a4a", "#8a6a1e")[tier - 1]
    sheet = ("#e8e2d4", "#eee8da", "#f2ecdf", "#e9e4f6", "#fff6de")[tier - 1]
    blanket = ("#2e6fb8", "#3a7fd0", "#2f8f6b", "#7a3f9e", "#b8860b")[tier - 1]
    trim = ("#4a8fd8", "#5a9ee6", "#49b184", "#a05fc4", "#ffd97a")[tier - 1]
    bump = ("#3f86d4", "#4f96e4", "#3fa87e", "#9450b8", "#d4a017")[tier - 1]
    # 床架：用玩家归属色描边，一眼分清四张床是谁的
    cv.create_rectangle(x0 - 5, y0 - 5, x1 + 5, y1 + 5,
                        fill=frame, outline=col, width=2)
    cv.create_rectangle(x0, y0, x1, y1, fill=sheet, width=0)
    if tier >= 3:
        cv.create_rectangle(x0 - 3, y0 - 11, x1 + 3, y0 - 2,
                            fill=frame, outline="#ffd97a" if tier >= 4 else col)
    if tier >= 4:
        for px in (x0 - 6, x1 + 6):
            cv.create_oval(px - 4, y0 - 13, px + 4, y0 - 5, fill="#c8a24a", width=0)
    # 枕头
    cv.create_rectangle(x0 + 12, y0 + 8, x1 - 12, y0 + 38,
                        fill="#ffffff", outline="#c9c2b2")
    # 被子
    vy = y0 + 50
    cv.create_rectangle(x0 + 4, vy, x1 - 4, y1 - 4, fill=blanket, width=0)
    cv.create_rectangle(x0 + 4, vy, x1 - 4, vy + 8, fill=trim, width=0)
    cv.create_oval(bx - 38, vy + 8, bx + 38, vy + 36, fill=bump, width=0)
    if tier >= 4:
        cv.create_rectangle(x0 + 4, vy, x1 - 4, y1 - 4, outline="#ffd97a", width=2)
    # 躺着的人（睡着才冒 zZ）
    hx, hy = bx, y0 + 24
    cv.create_oval(hx - 13, hy - 13, hx + 13, hy + 7, fill="#3a2a1e", width=0)
    cv.create_oval(hx - 10, hy - 8, hx + 10, hy + 10, fill="#f0c9a0",
                   outline="#c99a6d")
    if p.get("sleeping"):
        cv.create_line(hx - 6, hy + 1, hx - 2, hy + 1, fill="#3a2a1e", width=2)
        cv.create_line(hx + 2, hy + 1, hx + 6, hy + 1, fill="#3a2a1e", width=2)
        for k, z in enumerate(("z", "Z")):
            cv.create_text(hx + 26 + k * 12, hy - 10 - k * 12, text=z,
                           font=("Consolas", 8 + k * 3, "bold"), fill="#7fd6a0")
    elif p.get("auto"):
        cv.create_text(hx, hy - 1, text="🤖", font=("Segoe UI Emoji", 8))
    # 床血条 + 名字 / 等级 / 修门次数 / 内鬼标记
    _bar(cv, x0, y1 + 8, x1, y1 + 14,
         p.get("bed_hp", 0) / max(1.0, p.get("bed_max", 1.0)), "#2ecc71")
    cv.create_text(bx, y1 + 23, text=f"{name}  Lv{lv}",
                   font=(UI_FONT, 8, "bold"), fill=col)
    if night_num >= 1 and int(p.get("contrib", 0)) == 0:
        cv.create_text(bx, y1 + 34, text="🕵 内鬼嫌疑",
                       font=(UI_FONT, 7, "bold"), fill="#ff6b81")
    else:
        extra = f"💰{int(p.get('coins', 0))}  🔑修门×{int(p.get('contrib', 0))}"
        cv.create_text(bx, y1 + 34, text=extra, font=(UI_FONT, 7), fill="#9fb0cc")


class _CoopFurnProxy:
    """给 draw_furn 用的代理：把四位玩家的设施合成一份、并把格子下标换成单机 SLOTS 下标"""
    mine_income = staticmethod(DormGame.mine_income)

    def __init__(self, g, players):
        self.t = getattr(g, "t", 0.0)
        self.furn = {}
        for p in players:
            if not p.get("active"):
                continue
            for b in p.get("furn", {}).values():
                slot = int(b.get("slot", 0))
                gslot = b.get("gslot", coop_slot_to_global(slot))
                b2 = dict(b)
                b2["slot"] = int(gslot)
                self.furn[slot] = b2


def _draw_coop_furn(cv, g, players):
    proxy = _CoopFurnProxy(g, players)
    draw_furn(cv, proxy)
    # 每个设施左上角再补一个归属色小圆点，方便看出是谁的炮台
    for p in players:
        if not p.get("active"):
            continue
        col = p["color"]
        for b in p.get("furn", {}).values():
            slot = int(b.get("slot", 0))
            if 0 <= slot < len(COOP_SLOTS):
                sx, sy = COOP_SLOTS[slot]
                r = 17 + min(6, int(b.get("lv", 1)) * 2)
                cv.create_oval(sx - r - 5, sy - r - 5, sx - r + 5, sy - r + 5,
                               fill=col, outline="#0a0f18", width=1)


def _draw_coop_boss(cv, g):
    ghosts = [gh for gh in g.ghosts if not gh.get("escaped") and gh.get("room", 0) == 0]
    if not ghosts:
        return
    x0, y0, x1, y1 = 268, 16, 528, 44
    cv.create_rectangle(x0, y0, x1, y1, fill="#101624", outline="#33405e", width=1)
    gh = ghosts[0]
    nm = GHOSTS[gh["kind"]]["name"]
    fleeing = any(x.get("fleeing") for x in ghosts)
    title = (f"👻×{len(ghosts)} " if len(ghosts) > 1 else "👻 ") + nm
    cv.create_text(x0 + 8, y0 + 9, anchor="w", text=title,
                   font=(UI_FONT, 8, "bold"),
                   fill="#ff6b81" if fleeing else "#c9d4ee")
    if fleeing:
        cv.create_text(x1 - 8, y0 + 9, anchor="e", text="🏃 要跑了",
                       font=(UI_FONT, 8, "bold"), fill="#ffd24a")
    _bar(cv, x0 + 8, y0 + 17, x1 - 8, y0 + 25,
         gh.get("hp", 0) / max(1.0, gh.get("max", 1.0)),
         "#ff4d6d" if not fleeing else "#ffd24a")
    if len(ghosts) > 1:
        bx = x0 + 8
        bw = (x1 - x0 - 16) / len(ghosts)
        for i, g2 in enumerate(ghosts):
            _bar(cv, bx + i * bw, y0 + 26, bx + (i + 1) * bw - 2, y0 + 28,
                 g2.get("hp", 0) / max(1.0, g2.get("max", 1.0)), "#e94560")


def _draw_coop_preview(cv, g, ui, my_seat=0, players=None):
    if getattr(g, "phase", "") == "over" or not ui.get("mx", -999) > 0:
        return
    players = players if players is not None else _coop_players_of(g)
    me = next((p for p in players if p.get("seat") == my_seat), None)
    if me is not None and me.get("active") and not me.get("alive"):
        return
    mx, my = ui.get("mx", -999), ui.get("my", -999)
    if mx <= 0 and my <= 0:
        return
    # 悬停盲盒
    box = getattr(g, "box", None)
    if box is not None and math.hypot(box["x"] - mx, box["y"] - my) <= 30:
        cv.create_oval(box["x"] - 30, box["y"] - 30, box["x"] + 30, box["y"] + 30,
                       outline="#fff2b0", width=2)
        return
    best, bd = None, 64.0
    for i, (sx, sy) in enumerate(COOP_SLOTS):
        d = math.hypot(sx - mx, sy - my)
        if d <= bd:
            best, bd = i, d
    if best is None:
        return
    owner = None
    for p in players:
        if p.get("active") and best in p.get("furn", {}):
            owner = p
            break
    if owner is not None:
        col = owner["color"] if (me is None or owner.get("seat") == my_seat) else "#7c8aa8"
        cv.create_oval(COOP_SLOTS[best][0] - 26, COOP_SLOTS[best][1] - 26,
                       COOP_SLOTS[best][0] + 26, COOP_SLOTS[best][1] + 26,
                       outline=col, width=2)
        return
    kind = ui.get("kind", "gun")
    spec = FURN.get(kind)
    if spec is None:
        return
    sx, sy = COOP_SLOTS[best]
    rr = spec["range"] + (40 if kind == "spike" else COOP_RANGE_BONUS)
    cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr,
                   outline=spec["color"], dash=(3, 5), width=1)
    cv.create_oval(sx - 18, sy - 18, sx + 18, sy + 18,
                   outline=spec["color"], width=2)


def _draw_coop_over(cv, g, is_client=False):
    if getattr(g, "phase", "") != "over":
        return
    cv.create_rectangle(0, 0, ROOM_W, ROOM_H, fill="#000000",
                        stipple="gray50", width=0)
    cv.create_text(ROOM_W // 2, ROOM_H // 2 - 42, text="全 队 沦 陷",
                   font=(UI_FONT, 27, "bold"), fill=C["ghost"])
    cv.create_text(ROOM_W // 2, ROOM_H // 2 + 4,
                   text=f"守到第 {g.night} 夜 · 击杀 {g.kills} 只",
                   font=(UI_FONT, 13), fill=C["text"])
    cv.create_text(ROOM_W // 2, ROOM_H // 2 + 38,
                   text=("等房主点「↻ 重开」再来一局" if is_client
                         else "点右侧「↻ 重开」让全队再来一局"),
                   font=(UI_FONT, 10), fill=C["dim"])


def _draw_coop_scene(cv, g, ui, dt, host_panel=None):
    cv.delete("all")
    players = _coop_players_of(g)
    night_num = int(getattr(g, "night", 0))
    _draw_coop_room(cv, g, players)
    for p in players:
        _draw_coop_bed(cv, g, p, int(p["seat"]), night_num)
    draw_door(cv, g)
    _draw_coop_furn(cv, g, players)
    draw_pickups(cv, g)
    draw_ghosts(cv, g)
    draw_bullets(cv, g)
    _draw_coop_boss(cv, g)
    _draw_coop_preview(cv, g, ui, ui.get("my_seat", 0), players)
    draw_floats(cv, ui, dt)
    draw_banner(cv, ui)
    _draw_coop_over(cv, g, is_client=(host_panel is None))
    if host_panel is not None and getattr(g, "phase", "") not in ("over", "win"):
        host_panel.draw()


def draw_coop_cards(cv, g, width, my_seat=0):
    """合作守门顶部四张玩家卡片：独立金币 / 床血 / 产金 / 修门次数 / 内鬼标记"""
    cv.delete("all")
    players = _coop_players_of(g)
    n = 4
    gap = 8
    cw = (width - gap * (n - 1) - 8) / n
    night_num = int(getattr(g, "night", 0))
    for p in players:
        seat = int(p["seat"])
        x0 = 4 + seat * (cw + gap)
        y0, y1 = 2, 82
        active, alive = bool(p.get("active")), bool(p.get("alive"))
        if not active:
            bg, edge = "#0e1320", "#242c46"
        elif not alive:
            bg, edge = "#16101c", "#4a2530"
        else:
            bg, edge = "#131a2c", "#34405e"
        if seat == my_seat and active:
            edge = "#e8b74a"
        cv.create_rectangle(x0, y0, x0 + cw, y1, fill=bg, outline=edge,
                            width=2 if seat == my_seat and active else 1)
        if not active:
            cv.create_text(x0 + cw / 2, y0 + 28, text=f"{seat} 号位",
                           font=(UI_FONT, 10, "bold"), fill="#44507a")
            cv.create_text(x0 + cw / 2, y0 + 50, text="空位 · 等朋友加入",
                           font=(UI_FONT, 8), fill="#35405c")
            continue
        col = p["color"]
        name = p["name"] + ("（你）" if seat == my_seat else "")
        lx = x0 + 10
        cv.create_oval(lx, y0 + 9, lx + 11, y0 + 20, fill=col,
                       outline="#0a0f18", width=1)
        tag = ""
        if p.get("sleeping") and alive:
            tag += " 😴"
        if p.get("auto"):
            tag += " 🤖"
        cv.create_text(lx + 17, y0 + 14, anchor="w", text=name + tag,
                       font=(UI_FONT, 10, "bold"), fill=col if alive else "#8a6a78")
        cv.create_text(x0 + cw - 10, y0 + 14, anchor="e",
                       text=f"💰{int(p.get('coins', 0))}",
                       font=(UI_FONT, 10, "bold"),
                       fill="#ffd24a" if alive else "#6b5a35")
        # 床血条
        hp, hmax = p.get("bed_hp", 0.0), max(1.0, p.get("bed_max", 1.0))
        _bar(cv, x0 + 10, y0 + 27, x0 + cw - 10, y0 + 35,
             hp / hmax, "#2ecc71" if alive else "#5a3a44")
        cv.create_text(x0 + 10, y0 + 35, anchor="nw",
                       text=f"🛏Lv{p.get('bed_lv', 1)} {int(hp)}/{int(hmax)}",
                       font=(UI_FONT, 7), fill="#c9d4ee")
        contrib = int(p.get("contrib", 0))
        cv.create_text(x0 + cw - 10, y0 + 35, anchor="ne",
                       text=f"🔑修门×{contrib}",
                       font=(UI_FONT, 8, "bold"),
                       fill="#7fd6a0" if contrib > 0 else "#c46a7a")
        if not alive:
            line = "💀 床被拆了 · 观战中"
            lcol = "#b0566a"
        elif night_num >= 1 and contrib == 0:
            line = "🕵 内鬼嫌疑：一次门都没修！"
            lcol = "#ff6b81"
        else:
            line = (f"⚡{p.get('lightning', 0):.1f}({p.get('bolt_rate', 0):.2f}/s)"
                    f" · 产金{p.get('income', 0):.1f}/s · 杀{int(p.get('kills', 0))}")
            lcol = "#9fb0cc"
        cv.create_text(x0 + 10, y0 + 47, anchor="nw", text=line,
                       font=(UI_FONT, 8, "bold" if lcol == "#ff6b81" else "normal"),
                       fill=lcol)
        # 第四行：状态 / 科技点
        if alive:
            extra = (f"科研 {int(p.get('tech_points', 0))} 点"
                     f" · 设施{len(p.get('furn', {}))}台")
            if p.get("auto"):
                extra += " · AI 托管"
            cv.create_text(x0 + 10, y0 + 63, anchor="nw", text=extra,
                           font=(UI_FONT, 7), fill="#7c8aa8")
    cv.create_text(width - 6, 88, anchor="e",
                   text="门是大家的：修门/重建/升门都花自己的金币，一次不修就挂「🕵内鬼」",
                   font=(UI_FONT, 7), fill="#5a6788")


def draw_scene(cv, game, ui, dt):
    cv.delete("all")
    if getattr(game, "mode", "") == "coop":
        _draw_coop_scene(cv, game, ui, dt, host_panel=ui.get("tech_panel"))
        return
    if getattr(game, "view", 0):
        draw_ai_room(cv, game, game.view)
        draw_banner(cv, ui)
        draw_over(cv, game)
        return
    draw_room(cv, game)
    draw_bed(cv, game)
    draw_door(cv, game)
    draw_furn(cv, game)
    draw_pickups(cv, game)
    draw_ghosts(cv, game)
    draw_bullets(cv, game)          # 子弹画在最上层，别被鬼挡住
    draw_boss(cv, game)
    draw_preview(cv, game, ui)
    draw_floats(cv, ui, dt)
    draw_banner(cv, ui)
    draw_over(cv, game)
    # 科研中心永远画在最上层；结算界面就不挡了
    panel = ui.get("tech_panel")
    if panel is not None and game.phase not in ("over", "win"):
        panel.draw()


# 联机帮忙：邻居卡片下面一排小按钮（房主点它们帮客人）
HELP_CARD_BTNS = (("💰+50", "coins:50"), ("⚡+2", "bolt:2"), ("🔑修门", "door"))
HELP_BAR_Y, HELP_BAR_H = 88, 26


def neighbor_help_rects(x0, cw):
    """给定某张邻居卡的左边界 x0 和宽度 cw，返回 3 个帮忙按钮的点击区 (x0,y0,x1,y1,act)"""
    gap = 4
    w = (cw - 8 - gap * 2) / 3.0
    out = []
    for i, (_t, act) in enumerate(HELP_CARD_BTNS):
        bx0 = x0 + 4 + i * (w + gap)
        out.append((bx0, HELP_BAR_Y, bx0 + w, HELP_BAR_Y + HELP_BAR_H, act))
    return out


def draw_neighbors(cv, game, width):
    """邻居面板：三张小卡片，谁家门被砸了一眼能看出来；联机时客人卡片下面多一排 🤝 帮忙按钮"""
    if getattr(game, "mode", "") == "coop":
        draw_coop_cards(cv, game, width, 0)
        return
    cv.delete("all")
    n = max(1, len(game.ai))
    gap = 8
    cw = (width - gap * (n - 1)) / n
    for i, room in enumerate(game.ai):
        x0 = i * (cw + gap)
        alive = room["alive"]
        cv.create_rectangle(x0, 0, x0 + cw, 84,
                            fill="#131a2c" if alive else "#181220",
                            outline=room["color"] if alive else "#342438", width=1)
        cv.create_text(x0 + 8, 12, anchor="w",
                       text=("🌐 " if room.get("human") else "") + room["name"],
                       font=(UI_FONT, 9, "bold"),
                       fill=room["color"] if alive else "#5c4c5c")
        cv.create_text(x0 + cw - 8, 12, anchor="e",
                       text=f"门Lv{room['door_lv']} · 床Lv{room['bed_lv']}",
                       font=(UI_FONT, 8),
                       fill="#7a5a6a" if not alive else C["dim"])
        dm = max(1.0, DormGame.ai_door_max(room))
        bm = max(1.0, DormGame.ai_bed_max(room))
        _bar(cv, x0 + 8, 22, x0 + cw * 0.47, 30,
             room["door_hp"] / dm, "#ffb04a")
        _bar(cv, x0 + cw * 0.53, 22, x0 + cw - 8, 30,
             room["bed_hp"] / bm, "#2ecc71")
        cv.create_text(x0 + 8, 37, anchor="w", text="门",
                       font=(UI_FONT, 7), fill="#c08a4a")
        cv.create_text(x0 + cw * 0.53, 37, anchor="w", text="床",
                       font=(UI_FONT, 7), fill="#4aa878")
        bars = "▮" * len(room["guns"]) if room["guns"] else "—"
        cv.create_text(x0 + 8, 54, anchor="w",
                       text=f"炮台 {len(room['guns'])} {bars}",
                       font=("Consolas", 8), fill="#8fb8ff")
        if alive:
            cv.create_text(x0 + cw - 30, 54, anchor="e", text=room["msg"][:8],
                           font=(UI_FONT, 8), fill=C["dim"])
        else:
            cv.create_text(x0 + cw / 2, 56, text="已 淘 汰",
                           font=(UI_FONT, 10, "bold"), fill="#6a4a5a")
        # 有鬼在这家砸门：红边抖一下 + 鬼影 + 鬼的血条
        here = [gh for gh in game.ghosts if gh.get("room", 0) == i + 1]
        if getattr(game, "view", 0) == i + 1:
            cv.create_rectangle(x0, 0, x0 + cw, 84, outline="#4fe3ff", width=2)
            cv.create_text(x0 + cw / 2, 66, text="正 在 看", font=(UI_FONT, 7, "bold"),
                           fill="#4fe3ff")
        if alive and here:
            sh = math.sin(game.t * 26) * 2
            cv.create_rectangle(x0 + sh, 0, x0 + cw + sh, 84,
                                outline="#ff4d6d", width=2)
            cv.create_text(x0 + cw - 15, 54, text="👻",
                           font=("Segoe UI Emoji", 11), fill="#ffd6de")
            _bar(cv, x0 + 8, 70, x0 + cw - 8, 76,
                 here[0]["hp"] / max(1.0, here[0]["max"]), "#ff6b81")
        # 联机客人还活着：卡片下面画一排 🤝 帮忙按钮（送 50 金 / 送 2 电 / 帮修门）
        if getattr(game, "mode", "") == "lan" and room.get("human") and alive:
            for (bx0, by0, bx1, by1, _act), (txt, _a) in zip(
                    neighbor_help_rects(x0, cw), HELP_CARD_BTNS):
                cv.create_rectangle(bx0, by0, bx1, by1, fill="#2a3a1c",
                                    outline="#8fbf5a", width=1)
                cv.create_text((bx0 + bx1) / 2, (by0 + by1) / 2, text=txt,
                               font=(UI_FONT, 7, "bold"), fill="#e8f5c8")


# ==================== 局域网联机：客户端视图 ====================
class _HostSnapView:
    """把房主房间的快照伪装成一个 DormGame，好直接复用现成的房间画法"""

    def __init__(self, snap, t):
        h = snap.get("host", {})
        self.t = t
        self.flash = 0.0
        self.bed_lv = h.get("bed_lv", 1)
        self.bed_hp = h.get("bed_hp", 0.0)
        self.bed_max = max(1.0, h.get("bed_max", 1.0))
        self.sleeping = bool(h.get("sleeping", False))
        self.door_lv = h.get("door_lv", 1)
        self.door_hp = h.get("door_hp", 0.0)
        self.door_max = max(1.0, h.get("door_max", 1.0))
        self.door_alive = self.door_hp > 0
        self.furn = {}
        for row in h.get("furn", []):
            slot, kind, lv, hp, mx = row
            self.furn[int(slot)] = {"kind": kind, "lv": lv, "hp": float(hp),
                                    "max": float(mx), "slot": int(slot),
                                    "hit": 0.0, "cd": 0.0}
        self.ghosts = [g for g in snap.get("ghosts", []) if g.get("room", 0) == 0]
        self.bullets = []
        self.zaps = []
        self.blasts = []
        self.sparks = []
        self.flashes = []
        self.phase = snap.get("phase", "prep")
        self.won = False
        self.night = snap.get("night", 0)
        self.kills = 0
        self.msg = snap.get("msg", "")


class LanClientGame:
    """联机客人本地的镜像：只存房主发来的快照，画图时拿来当 DormGame 用"""

    def __init__(self):
        self.snap = None
        self.t = 0.0
        self.view = 1
        self.ai = []
        self.ghosts = []
        self.phase = "prep"
        self.night = 0
        self.won = False
        self.kills = 0
        self.mode = "lan"
        self.bed_hp = 1
        self.bed_max = 1

    def feed(self, snap):
        self.snap = snap
        self.ghosts = []
        for g in snap.get("ghosts", []):
            d = dict(g)
            d.setdefault("hit", 0.0)        # 快照里没带，画图时会用到
            d.setdefault("stun", 0.0)
            d.setdefault("fleeing", False)
            d.setdefault("room", 0)
            d.setdefault("stopx", GHOST_STOP_X)
            self.ghosts.append(d)
        ai = []
        for i, r in enumerate(snap.get("rooms", [])):
            d = dict(r)
            d["color"] = d.get("color") or AI_NAMES[i % len(AI_NAMES)][1]
            d["fx"] = []
            fr = {}
            for it in (d.get("furn") or []):
                try:
                    slot, kind, lv, hp, mx = it[:5]
                    fr[int(slot)] = {"slot": int(slot), "kind": kind, "lv": int(lv),
                                     "hp": float(hp), "max": float(mx or 1),
                                     "hit": 0.0, "cd": 0.0}
                except Exception:
                    pass
            d["furn_dict"] = fr
            ai.append(d)
        self.ai = ai
        self.phase = snap.get("phase", "prep")
        self.night = snap.get("night", 0)


class CoopClientGame:
    """4 人合作守门：客人本地的镜像。只保存房主快照，绘制时当 DormGame 用。"""
    mine_income = staticmethod(DormGame.mine_income)

    def __init__(self):
        self.snap = None
        self.t = 0.0
        self.mode = "coop"
        self.phase = "prep"
        self.night = 0
        self.timer = 0.0
        self.msg = ""
        self.kills = 0
        self.my_seat = 0
        self.players = []
        self.ghosts = []
        self.box = None
        self.door_lv = 1
        self.door_hp = 0.0
        self.door_max = 1.0
        self.door_alive = False
        self.bullets = []
        self.zaps = []
        self.blasts = []
        self.sparks = []
        self.flashes = []
        self.pending_fx = []
        self.last_fx_seq = 0

    @staticmethod
    def _blank_seat(seat):
        return {"seat": seat, "name": f"玩家{seat}", "color": COOP_COLORS[seat],
                "active": False, "alive": False, "coins": 0, "lightning": 0.0,
                "bed_lv": 1, "bed_hp": 0.0, "bed_max": 1.0, "income": 0.0,
                "bolt_rate": 0.0, "sleeping": False,
                "tech_points": 0, "tech_levels": {}, "furn": {},
                "pick": "gun", "auto": False, "contrib": 0, "paid": 0.0,
                "kills": 0}

    def player(self, seat):
        try:
            seat = int(seat)
        except Exception:
            return None
        if 0 <= seat < len(self.players):
            return self.players[seat]
        return None

    def coop_players(self):
        return self.players

    def feed(self, snap):
        first = self.snap is None
        self.snap = snap
        self.phase = snap.get("phase", "prep")
        self.night = int(snap.get("night", 0))
        self.timer = float(snap.get("timer", 0.0))
        self.msg = snap.get("msg", "")
        self.kills = int(snap.get("kills", 0))
        door = snap.get("door") or {}
        self.door_lv = int(door.get("lv", 1))
        self.door_hp = float(door.get("hp", 0.0))
        self.door_max = max(1.0, float(door.get("max", 1.0)))
        self.door_alive = bool(door.get("alive", self.door_hp > 0))
        # 4 名玩家（没在座的座位补空位）
        players = [self._blank_seat(i) for i in range(4)]
        for s in snap.get("seats", []):
            try:
                seat = int(s.get("seat", 0))
            except Exception:
                continue
            if not (0 <= seat <= 3):
                continue
            p = self._blank_seat(seat)
            p.update({
                "name": s.get("name", p["name"]),
                "color": s.get("color", p["color"]),
                "active": bool(s.get("active", False)),
                "alive": bool(s.get("alive", False)),
                "coins": s.get("coins", 0),
                "lightning": float(s.get("lightning", 0.0)),
                "bed_lv": int(s.get("bed_lv", 1)),
                "bed_hp": float(s.get("bed_hp", 0.0)),
                "bed_max": max(1.0, float(s.get("bed_max", 1.0))),
                "income": float(s.get("income", 0.0)),
                "bolt_rate": float(s.get("bolt_rate", 0.0)),
                "sleeping": bool(s.get("sleeping", False)),
                "pick": s.get("pick", "gun"),
                "auto": bool(s.get("auto", False)),
                "contrib": int(s.get("contrib", 0)),
                "paid": float(s.get("paid", 0.0)),
                "kills": int(s.get("kills", 0)),
            })
            tech = s.get("tech") or {}
            p["tech_points"] = int(tech.get("points", 0))
            p["tech_levels"] = dict(tech.get("levels") or {})
            fr = {}
            for it in (s.get("furn") or []):
                try:
                    slot, kind, lv, hp, mx = it[:5]
                    slot = int(slot)
                    fr[slot] = {"slot": slot, "gslot": coop_slot_to_global(slot),
                                "kind": kind, "lv": int(lv),
                                "hp": float(hp), "max": float(mx or 1),
                                "hit": 0.0, "cd": 0.0, "owner": seat}
                except Exception:
                    pass
            p["furn"] = fr
            players[seat] = p
        self.players = players
        # 鬼
        ghosts = []
        for g in snap.get("ghosts", []):
            d = dict(g)
            d.setdefault("hit", 0.0)
            d.setdefault("stun", 0.0)
            d.setdefault("fleeing", False)
            d.setdefault("room", 0)
            d.setdefault("stopx", GHOST_STOP_X)
            d.setdefault("max", max(1.0, float(d.get("hp", 1.0))))
            ghosts.append(d)
        self.ghosts = ghosts
        bx = snap.get("box")
        self.box = ({"x": float(bx[0]), "y": float(bx[1])}
                    if isinstance(bx, (list, tuple)) and len(bx) >= 2 else None)
        # 新横幅事件（第一次收快照只记游标，不把旧横幅全弹一遍）
        fx = snap.get("fx") or []
        max_seq = self.last_fx_seq
        for it in fx:
            try:
                sq = int(it.get("seq", 0))
            except Exception:
                continue
            if first:
                max_seq = max(max_seq, sq)
            elif sq > self.last_fx_seq:
                self.pending_fx.append(it)
                max_seq = max(max_seq, sq)
        self.last_fx_seq = max_seq


def _furn_line(room):
    """房间卡上那行设施：完整房显示六种设施的图标+数量，AI 简配房还是「炮台▮▮」"""
    fl = room.get("furn")
    if isinstance(fl, (list, tuple)) and fl:
        cnt = {}
        for it in fl:
            cnt[it[1]] = cnt.get(it[1], 0) + 1
        return " ".join(f"{BUILD_ICON.get(k, '')}{cnt[k]}"
                        for k in ("gun", "bomb", "spike", "bolt", "game", "mine")
                        if k in cnt)
    guns = room.get("guns") or []
    return "炮台" + ("▮" * len(guns) if guns else "—")


def draw_lan_cards(cv, cg, width, my_seat):
    """联机客户端顶部的 4 张房间卡：房主 + 3 个邻居，点一下切过去看"""
    cv.delete("all")
    snap = cg.snap
    if snap is None:
        return
    n = 4
    gap = 8
    cw = (width - gap * (n - 1)) / float(n)
    h = snap.get("host", {})
    cards = [{
        "name": f"{h.get('name', '房主')}·房主", "color": "#ffd24a",
        "alive": bool(h.get("alive", True)),
        "door_lv": h.get("door_lv", 1), "bed_lv": h.get("bed_lv", 1),
        "door_hp": h.get("door_hp", 0.0), "door_max": max(1.0, h.get("door_max", 1.0)),
        "bed_hp": h.get("bed_hp", 0.0), "bed_max": max(1.0, h.get("bed_max", 1.0)),
        "guns": _furn_line(h),
        "msg": "躺着" if h.get("sleeping") else "醒着",
    }]
    for r in cg.ai[:3]:
        cards.append({
            "name": r["name"], "color": r["color"], "alive": bool(r["alive"]),
            "door_lv": r["door_lv"], "bed_lv": r["bed_lv"],
            "door_hp": r["door_hp"],
            "door_max": max(1.0, r.get("door_max") or DormGame.ai_door_max(r)),
            "bed_hp": r["bed_hp"],
            "bed_max": max(1.0, r.get("bed_max") or DormGame.ai_bed_max(r)),
            "guns": _furn_line(r),
            "msg": str(r.get("msg", ""))[:8],
        })
    for i, card in enumerate(cards[:4]):
        x0 = i * (cw + gap)
        alive = card["alive"]
        cv.create_rectangle(x0, 0, x0 + cw, 84,
                            fill="#131a2c" if alive else "#181220",
                            outline=card["color"] if alive else "#342438", width=1)
        nm = card["name"] + ("（你）" if i == my_seat else "")
        cv.create_text(x0 + 8, 12, anchor="w", text=nm, font=(UI_FONT, 9, "bold"),
                       fill=card["color"] if alive else "#5c4c5c")
        cv.create_text(x0 + cw - 8, 12, anchor="e",
                       text=f"门Lv{card['door_lv']} · 床Lv{card['bed_lv']}",
                       font=(UI_FONT, 8), fill="#7a5a6a" if not alive else C["dim"])
        _bar(cv, x0 + 8, 22, x0 + cw * 0.47, 30, card["door_hp"] / card["door_max"], "#ffb04a")
        _bar(cv, x0 + cw * 0.53, 22, x0 + cw - 8, 30, card["bed_hp"] / card["bed_max"], "#2ecc71")
        cv.create_text(x0 + 8, 37, anchor="w", text="门", font=(UI_FONT, 7), fill="#c08a4a")
        cv.create_text(x0 + cw * 0.53, 37, anchor="w", text="床", font=(UI_FONT, 7), fill="#4aa878")
        cv.create_text(x0 + 8, 54, anchor="w", text=card["guns"], font=("Consolas", 8), fill="#8fb8ff")
        if alive:
            cv.create_text(x0 + cw - 8, 54, anchor="e", text=card["msg"],
                           font=(UI_FONT, 8), fill=C["dim"])
        else:
            cv.create_text(x0 + cw / 2, 56, text="已 淘 汰", font=(UI_FONT, 10, "bold"),
                           fill="#6a4a5a")
        here = [g for g in cg.ghosts if g.get("room", 0) == i]
        if cg.view == i:
            cv.create_rectangle(x0, 0, x0 + cw, 84, outline="#4fe3ff", width=2)
            cv.create_text(x0 + cw / 2, 68, text="正 在 看", font=(UI_FONT, 7, "bold"),
                           fill="#4fe3ff")
        if alive and here:
            sh = math.sin(cg.t * 26) * 2
            cv.create_rectangle(x0 + sh, 0, x0 + cw + sh, 84, outline="#ff4d6d", width=2)
            cv.create_text(x0 + cw - 15, 54, text="👻", font=("Segoe UI Emoji", 11), fill="#ffd6de")
            _bar(cv, x0 + 8, 72, x0 + cw - 8, 78,
                 here[0]["hp"] / max(1.0, here[0]["max"]), "#ff6b81")


def _draw_client_room(cv, cg, idx, my_seat):
    """联机客户端看一间邻居房（1~3 号座位）"""
    view = _RoomView(cg, idx)
    room = view.room
    draw_room(cv, view)
    draw_bed(cv, view)
    draw_door(cv, view)
    draw_furn(cv, view)
    draw_pickups(cv, view)
    draw_ghosts(cv, view)
    who = "（你）" if idx == my_seat else ("· 联机玩家" if room.get("human") else "· AI 邻居")
    cv.create_text(22, 26, anchor="w", text=f"{room['name']} 的房间 {who}",
                   font=(UI_FONT, 13, "bold"), fill=room["color"])
    cv.create_text(ROOM_W - 26, 26, anchor="e",
                   text=(f"💰{int(room['coins'])} · 床产 {room.get('income', 0.0):.1f}/s"
                         + (f" · ⚡{room.get('lightning', 0.0):.1f}"
                            if room.get("tech") is not None else "")
                         + (f" · ⛏{room['mines']}" if room.get("mines") else "")),
                   font=(UI_FONT, 8), fill=C["dim"])
    cv.create_text(ROOM_W // 2, ROOM_H - 14,
                   text=("点上面的卡片切换房间；回自己房间后点格子造/升、右键拆"
                         if idx == my_seat else "点上面的卡片切换房间；右边按钮只能动自己的房间"),
                   font=(UI_FONT, 8), fill="#9fb0cc")


def _draw_client_scene(cv, cg, ui, my_seat):
    cv.delete("all")
    snap = cg.snap
    if snap is None:
        cv.create_text(ROOM_W // 2, ROOM_H // 2, text="连上房主了，正在等同画面…",
                       font=(UI_FONT, 12), fill=C["dim"])
        return
    view = cg.view if cg.view is not None else my_seat
    if view == 0:
        g = _HostSnapView(snap, cg.t)
        draw_room(cv, g)
        draw_bed(cv, g)
        draw_door(cv, g)
        draw_furn(cv, g)
        draw_ghosts(cv, g)
        draw_bullets(cv, g)
        draw_boss(cv, g)
        cv.create_text(22, 26, anchor="w",
                       text=f"{snap.get('host', {}).get('name', '房主')} 的房间（房主）",
                       font=(UI_FONT, 13, "bold"), fill="#ffd24a")
        cv.create_text(ROOM_W // 2, ROOM_H - 14,
                       text="点上面的卡片切换房间；右边按钮只能动自己的房间",
                       font=(UI_FONT, 8), fill="#9fb0cc")
    else:
        _draw_client_room(cv, cg, view, my_seat)

    rooms = snap.get("rooms") or []
    own = rooms[my_seat - 1] if 0 <= my_seat - 1 < len(rooms) else None
    if own is not None and not own.get("alive", True) and snap.get("phase") != "over":
        cv.create_rectangle(ROOM_W // 2 - 175, 4, ROOM_W // 2 + 175, 30,
                            fill="#1a0c14", outline="#e94560", width=1)
        cv.create_text(ROOM_W // 2, 17, text="你的床被拆了 · 观战中，等房主开下一局",
                       font=(UI_FONT, 9, "bold"), fill="#ff8a9c")

    draw_banner(cv, ui)
    if snap.get("phase") == "over":
        cv.create_rectangle(0, 0, ROOM_W, ROOM_H, fill="#000000", stipple="gray50", width=0)
        cv.create_text(ROOM_W // 2, ROOM_H // 2 - 24, text="全 队 沦 陷",
                       font=(UI_FONT, 26, "bold"), fill=C["ghost"])
        cv.create_text(ROOM_W // 2, ROOM_H // 2 + 14,
                       text=f"守到第 {snap.get('night', 0)} 夜 · 等房主开下一局",
                       font=(UI_FONT, 12), fill=C["text"])
        cv.create_text(ROOM_W // 2, ROOM_H // 2 + 44, text="（可以在上面点别的房间看看）",
                       font=(UI_FONT, 9), fill=C["dim"])


# ==================== 开始界面 ====================
def draw_start(cv, ui, t):
    """整窗 title screen：夜空、月亮、宿舍剪影、一个开始按钮。"""
    w = max(640, cv.winfo_width() or 0)
    h = max(460, cv.winfo_height() or 0)
    cv.delete("all")

    # 夜空：上下渐变的横向色带
    bands = 26
    for i in range(bands):
        k = i / float(bands - 1)
        col = mix("#0c1528", "#04060c", k)
        cv.create_rectangle(0, i * h / bands, w, (i + 1) * h / bands + 1,
                            fill=col, width=0)

    # 星星：位置固定，亮度按时间呼吸
    for i in range(52):
        sx = (math.sin(i * 12.9898 + 4.1) * 43758.5453) % 1.0 * w
        sy = (math.sin(i * 78.233 + 1.7) * 12345.6789) % 1.0 * h * 0.62
        tw = 0.5 + 0.5 * math.sin(t * 2.2 + i * 1.7)
        rr = 0.8 + tw * 1.3
        cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr,
                       fill=mix("#3f557a", "#e8f6ff", tw), width=0)

    # 月亮 + 两层光晕
    mx, my, mr = w * 0.79, h * 0.17, 42
    for extra in (36, 18):
        cv.create_oval(mx - mr - extra, my - mr - extra,
                       mx + mr + extra, my + mr + extra,
                       outline="#16233f", width=1)
    cv.create_oval(mx - mr, my - mr, mx + mr, my + mr, fill="#f7e8bb", width=0)
    cv.create_oval(mx - mr * 0.55, my - mr * 0.45,
                   mx - mr * 0.12, my - mr * 0.02, fill="#e3cf98", width=0)
    cv.create_oval(mx + mr * 0.12, my + mr * 0.2,
                   mx + mr * 0.52, my + mr * 0.58, fill="#e3cf98", width=0)

    # 地面 + 宿舍剪影（屋顶、亮着的窗）
    ground = h * 0.9
    cv.create_rectangle(0, ground, w, h, fill="#05070c", width=0)
    rx0, rx1 = w * 0.17, w * 0.83
    roof_y = h * 0.76
    cv.create_polygon(rx0 - 16, ground, rx0 + 36, roof_y,
                      rx1 - 36, roof_y, rx1 + 16, ground,
                      fill="#080c17", outline="#1b2a44", width=1)
    cv.create_line(rx0 + 36, roof_y, rx1 - 36, roof_y,
                   fill="#7a2a3c", width=2)
    for row in range(2):
        for col in range(8):
            wx = rx0 + 46 + col * (rx1 - rx0 - 92) / 7.0
            wy = roof_y + 26 + row * 34
            lit = (row * 8 + col) % 4 == 0
            cv.create_rectangle(wx - 11, wy - 8, wx + 11, wy + 8,
                                fill="#ffcf7a" if lit else "#121a2b",
                                outline="#1d2a44", width=1)
            if lit:
                cv.create_line(wx - 11, wy, wx + 11, wy, fill="#7a5a2a")

    # 两只在夜里晃的鬼影
    for gx, gy, ph, gr in ((w * 0.12, h * 0.54, 0.0, 22),
                           (w * 0.88, h * 0.58, 1.9, 16)):
        bob = math.sin(t * 2.0 + ph) * 5
        yy = gy + bob
        cv.create_oval(gx - gr, yy - gr, gx + gr, yy + gr * 0.8,
                       fill="#242f49", outline="#3d4f70", width=1)
        for k in (-1, 0, 1):
            cv.create_oval(gx + k * gr * 0.55 - gr * 0.3, yy + gr * 0.45,
                           gx + k * gr * 0.55 + gr * 0.3, yy + gr * 1.0,
                           fill="#242f49", outline="", width=0)
        for k in (-1, 1):
            er = max(2.0, gr * 0.16)
            cv.create_oval(gx + k * gr * 0.38 - er, yy - gr * 0.2 - er,
                           gx + k * gr * 0.38 + er, yy - gr * 0.2 + er,
                           fill="#7cf3ff", width=0)

    # 标题
    ty = h * 0.28
    cv.create_text(w / 2 + 3, ty + 3, text="猛 鬼 宿 舍",
                   font=(UI_FONT, 40, "bold"), fill="#2a0a16")
    cv.create_text(w / 2, ty, text="猛 鬼 宿 舍",
                   font=(UI_FONT, 40, "bold"), fill="#f4f8ff")
    cv.create_line(w / 2 - 96, ty + 34, w / 2 + 96, ty + 34,
                   fill="#e94560", width=3)
    cv.create_text(w / 2, ty + 58,
                   text="打死这只鬼就彻底通关 · 没打死它会回血再来",
                   font=(UI_FONT, 12), fill="#9fb0cc")

    # 三条规则
    rules = ("左键 建造 / 升级      右键 拆除",
             "床产金币 · 矿场躺赚 · 游戏机产闪电",
             "鬼残血会逃跑；没补掉就回巢回血，下一夜满血回来")
    for i, line in enumerate(rules):
        cv.create_text(w / 2, h * 0.40 + i * 20, text=line,
                       font=(UI_FONT, 9), fill="#7f90ad")

    def mode_button(bx, by, bw, bh, title, sub, fill, edge, tag):
        hot = (bx <= ui.get("smx", -9999) <= bx + bw
               and by <= ui.get("smy", -9999) <= by + bh)
        cv.create_polygon(bx + 9, by + 5, bx + bw + 5, by + 5,
                          bx + bw + 5, by + bh + 5, bx + 5, by + bh + 5,
                          bx + 5, by + 14, fill="#03060c", outline="")
        cv.create_polygon(bx + 7, by, bx + bw, by, bx + bw, by + bh,
                          bx, by + bh, bx, by + 7,
                          fill=fill if not hot else mix(fill, "#ffffff", 0.1),
                          outline=edge if not hot else "#eaffff", width=2)
        cv.create_text(w / 2, by + bh * 0.36, text=title,
                       font=(UI_FONT, 14, "bold"), fill="#eaffff")
        cv.create_text(w / 2, by + bh * 0.72, text=sub,
                       font=(UI_FONT, 8), fill="#b9d6e2")
        return (bx, by, bx + bw, by + bh)

    bw = 320
    bx = w / 2 - bw / 2
    by = h * 0.53
    ui["start_btn"] = mode_button(bx, by, bw, 58,
                                  "▶  标准模式", "打死这只鬼就彻底通关",
                                  "#0d3546", "#2d7590", "standard")
    ui["endless_btn"] = mode_button(bx, by + 70, bw, 50,
                                    "♾  无尽模式", "鬼一波接一波，杀到床被拆",
                                    "#3a2440", "#7c4a86", "endless")
    ui["lan_btn"] = mode_button(bx, by + 130, bw, 50,
                                "🌐  局域网联机 · 4 人合作守门",
                                "4 人同守一扇公共门 · 独立金币 · 谁不修门谁是内鬼",
                                "#12405a", "#3fa9d9", "lan")

    cv.create_text(w / 2, h - 22, text="MiniOS · 猛鬼宿舍",
                   font=(UI_FONT, 8), fill="#3f4d68")


# ==================== 界面 ====================
def open_dorm(main_app):
    parent = getattr(main_app, "root", None)
    if parent is None:
        return

    top = tk.Toplevel(parent)
    if hasattr(main_app, "register_window"):
        win = main_app.register_window(top)
    else:
        win = top

    win.title(f"🏚 {APP_TITLE}")
    win.configure(bg=C["bg"])
    win.resizable(False, False)
    win.geometry(f"{ROOM_W + 262}x{ROOM_H + 262}")

    game = DormGame()
    ui = {"kind": "gun", "running": True, "job": None,
          "floats": [], "banner": None, "mx": -999, "my": -999,
          "started": False, "start_t": 0.0, "smx": -9999, "smy": -9999,
          "lan": None, "lan_dlg": None}
    start_frame = [None]
    start_cv = [None]

    # ---------- 顶栏 ----------
    head = tk.Frame(win, bg=C["panel"], height=50)
    head.pack(fill=tk.X)
    head.pack_propagate(False)
    tk.Label(head, text="🏚", font=("Segoe UI Emoji", 15), bg=C["panel"],
             fg=C["ghost"]).pack(side=tk.LEFT, padx=(14, 6))
    title_lbl = tk.Label(head, text=APP_TITLE, font=(UI_FONT, 14, "bold"),
                         bg=C["panel"], fg=C["text"])
    title_lbl.pack(side=tk.LEFT)
    hud = tk.StringVar()
    tk.Label(head, textvariable=hud, font=("Consolas", 10, "bold"),
             bg=C["panel"], fg=C["gold"]).pack(side=tk.RIGHT, padx=12)

    body = tk.Frame(win, bg=C["bg"])
    body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 2))
    foot = tk.Frame(win, bg=C["panel"], height=24)
    foot.pack(fill=tk.X, side=tk.BOTTOM)
    foot.pack_propagate(False)
    foot_lbl = tk.Label(foot, text="左键摆/升级 · 右键拆 · ⛏矿场用⚡建、躺着产金 · 🎁盲盒白送 · 👥鬼也会砸邻居的门 · ⚡闪电靠游戏机",
                        font=(UI_FONT, 8), bg=C["panel"], fg=C["dim"])
    foot_lbl.pack(side=tk.LEFT, padx=12)

    # ---------- 邻居条：三张小卡，谁家挨打了直接看得见 ----------
    nbor = tk.Frame(win, bg=C["bg"])
    nbor.pack(fill=tk.X, padx=10, pady=(6, 0), before=body)
    ncv = tk.Canvas(nbor, height=84, bg=C["bg"], highlightthickness=0)
    ncv.pack(fill=tk.X)

    cv = tk.Canvas(body, width=ROOM_W, height=ROOM_H, bg=C["wall_dark"],
                   highlightthickness=0)
    cv.pack(side=tk.LEFT)

    side = tk.Frame(body, bg=C["panel"], width=230)
    side.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
    side.pack_propagate(False)

    msg_var = tk.StringVar(value=game.msg)
    tk.Label(side, textvariable=msg_var, font=(UI_FONT, 9), bg=C["panel"],
             fg=C["dim"], wraplength=205, justify="left").pack(
        anchor="w", padx=12, pady=(6, 4))

    # ---------- 科研中心（Canvas 右下角，独立模块） ----------
    def _tech_done(key, msg):
        # 门上限刚涨：把涨的这部分也补进当前门血，不然升完反而显示"不满"
        if game.mode == "coop":
            if key == "door" and game.door_hp > 0:
                game.door_hp = min(game.door_max, game.door_hp + DOOR_HP * 0.10)
            game.events.append({"type": "coop_tech", "seat": 0, "text": msg})
            game._coop_announce("wave", f"🧪 {game.coop_names[0]} 升级了科研", msg)
        elif key == "door" and game.door_alive:
            game.door_hp = min(game.door_max, game.door_hp + DOOR_HP * 0.15)
        msg_var.set(msg)

    tech_panel = TechPanel(cv, game.tech, font_family=UI_FONT,
                           on_upgrade=_tech_done)
    ui["tech_panel"] = tech_panel


    def make_btn(text, cmd, color=C["card"]):
        b = tk.Button(side, text=text, command=cmd, bg=color, fg=C["text"],
                      activebackground=C["hover"], activeforeground=C["text"],
                      relief="flat", bd=0, font=(UI_FONT, 10), cursor="hand2",
                      anchor="w", padx=10, pady=3)
        b.pack(fill=tk.X, padx=12, pady=1)
        return b

    def pick(k):
        ui["kind"] = k
        msg_var.set({"gun": "当前要摆：🔫 单体炮台（80）",
                     "bomb": "当前要摆：💥 范围炮台（70）",
                     "spike": "当前要摆：🕸 减速陷阱（50）",
                     "bolt": "当前要摆：⚡ 电磁塔（110）",
                     "game": "当前要摆：🎮 游戏机（140，产闪电）",
                     "mine": f"当前要摆：⛏ 矿场（⚡{MINE_BOLT_COST} 闪电，"
                             f"躺着产金 {MINE_INCOME:.1f}/秒）"}[k])
        if game.mode == "coop" and getattr(game, "coop_pick", None) is not None:
            game.coop_pick[0] = k

    def make_build(k):
        _spec = FURN[k]
        _bolt = _spec.get("bolt", 0)
        _price = f"{_spec['cost']}" if _spec["cost"] else ""
        _bt = f"⚡{_bolt}" if _bolt else ""
        _sep = " " if _price else ""
        b = tk.Button(side, text=f"{BUILD_ICON[k]} {_spec['name']} {_price}{_sep}{_bt}",
                      command=lambda kk=k: pick(kk), bg=C["card"], fg=C["text"],
                      activebackground=C["hover"], activeforeground=C["text"],
                      relief="flat", bd=0, font=(UI_FONT, 9), cursor="hand2",
                      anchor="w", padx=10, pady=2)
        b.pack(fill=tk.X, padx=12, pady=0)
        return b

    for k in ("gun", "bomb", "spike", "bolt", "game", "mine"):
        make_build(k)

    sleep_var = tk.StringVar()

    def do_sleep():
        if in_neighbor():
            return
        if game.mode == "coop":
            ok, info = game.coop_action(0, "sleep")
            msg_var.set(info)
            refresh()
            return
        ok, info = game.toggle_sleep()
        msg_var.set(info)
        refresh()

    tk.Button(side, textvariable=sleep_var, command=do_sleep,
              bg="#1b6b46", fg=C["text"], activebackground="#27a862",
              activeforeground=C["text"], relief="flat", bd=0,
              font=(UI_FONT, 10), cursor="hand2", anchor="w",
              padx=10, pady=4).pack(fill=tk.X, padx=12, pady=(6, 2))

    door_btn_text = tk.StringVar()
    bed_btn_text = tk.StringVar()

    def door_btn():
        b = tk.Button(side, textvariable=door_btn_text, command=do_door,
                      bg=C["card"], fg=C["text"], activebackground=C["hover"],
                      activeforeground=C["text"], relief="flat", bd=0,
                      font=(UI_FONT, 10), cursor="hand2", anchor="w",
                      padx=10, pady=2)
        b.pack(fill=tk.X, padx=12, pady=0)

    def bed_btn():
        b = tk.Button(side, textvariable=bed_btn_text, command=do_bed,
                      bg=C["card"], fg=C["text"], activebackground=C["hover"],
                      activeforeground=C["text"], relief="flat", bd=0,
                      font=(UI_FONT, 10), cursor="hand2", anchor="w",
                      padx=10, pady=2)
        b.pack(fill=tk.X, padx=12, pady=0)

    def do_door():
        if in_neighbor():
            return
        if game.mode == "coop":
            ok, info = game.coop_action(0, "door")
            msg_var.set(info)
            refresh()
            return
        ok, info = game.repair_door()
        if not ok:
            ok, info = game.upgrade_door()
        msg_var.set(info)
        refresh()

    door_btn()

    def do_bed():
        if in_neighbor():
            return
        if game.mode == "coop":
            ok, info = game.coop_action(0, "bed")
            msg_var.set(info)
            refresh()
            return
        ok, info = game.upgrade_bed()
        msg_var.set(info)
        refresh()

    bed_btn()
    make_btn("▶ 立即开始这一夜",
             lambda: (game.start_night(), msg_var.set(game.msg), refresh()))

    def do_restart():
        lh = ui.get("lan")
        if lh is not None:
            # 联机：重开一局，还在座的朋友跟着一起重来
            lh.restart()
            ui["floats"].clear()
            ui["banner"] = None
            pick("gun")
            msg_var.set(game.msg)
            refresh()
            return
        game.reset()
        ui["floats"].clear()
        ui["banner"] = None
        pick("gun")
        msg_var.set(game.msg)
        refresh()

    def go_home():
        game.view = 0
        msg_var.set("合作守门：大家都在这同一间屋，不用切房间" if game.mode == "coop"
                    else "回到自己房间了")
        refresh()

    def do_continue():
        if game.mode == "coop":
            msg_var.set("合作守门没有无尽和通关，活到最后、不被拆光床就是胜利")
            return
        if game.mode == "lan":
            msg_var.set("联机模式没有无尽，守到全队床被拆为止")
            return
        if game.mode == "endless":
            msg_var.set("无尽模式没有终点，守住就行")
            return
        ok, info = game.continue_endless()
        msg_var.set(info)
        refresh()

    # 三个短按钮挤一行，别把侧栏撑出窗口
    row = tk.Frame(side, bg=C["panel"])
    row.pack(fill=tk.X, padx=12, pady=(3, 0))

    def tiny(text, cmd, color):
        b = tk.Button(row, text=text, command=cmd, bg=color, fg=C["text"],
                      activebackground=C["hover"], activeforeground=C["text"],
                      relief="flat", bd=0, font=(UI_FONT, 8), cursor="hand2")
        b.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
        return b

    tiny("🏠 回家", go_home, "#123a4a")
    tiny("🏁 无尽", do_continue, "#4a3a10")
    tiny("↻ 重开", do_restart, "#4a2040")

    # 🤝 联机互相帮忙：点每张客人卡片下面的小按钮，花自己的金币 / 闪电帮 TA
    def do_help(target, act):
        ok, info = game.help_action(0, target, act)
        msg_var.set(info)
        if ok:
            lh = ui.get("lan")
            if lh is not None:
                lh.toast_seat(target, f"🤝 收到帮忙：{info}")
        refresh()


    # ---------- 交互 ----------
    def on_move(e):
        ui["mx"], ui["my"] = e.x, e.y
        panel = ui.get("tech_panel")
        if panel is not None:
            panel.hover(e.x, e.y)

    def on_leave(e):
        ui["mx"] = ui["my"] = -999
        panel = ui.get("tech_panel")
        if panel is not None:
            panel.hover(-999, -999)

    def in_neighbor():
        if game.view:
            msg_var.set("这是邻居家，点「🏠 回家」再动手")
            return True
        return False

    def on_click(event, right=False):
        if in_neighbor():
            return
        # 科研面板最先接点击：它盖住的区域不再当成建造/拆设施
        panel = ui.get("tech_panel")
        if panel is not None and game.phase not in ("over", "win"):
            used, info, _key = panel.click(event.x, event.y, left=not right)
            if used:
                if info and not right:
                    msg_var.set(info)
                refresh()
                return
        if game.mode == "coop":
            act = ("rclick:" if right else "click:") + f"{int(event.x)}:{int(event.y)}"
            ok, info = game.coop_action(0, act)
            if info:
                msg_var.set(info)
            refresh()
            return
        # 先看有没有点到盲盒
        if not right:
            ok, info = game.open_box(event.x, event.y)
            if ok:
                msg_var.set(info)
                refresh()
                return
        idx = game.nearest_slot(event.x, event.y)
        if right:
            if idx is None:
                return
            ok, info = game.remove_furn(idx)
        elif idx is not None:
            if idx in game.furn:
                ok, info = game.upgrade_furn(idx)
            else:
                ok, info = game.build_furn(idx, ui["kind"])
        elif math.hypot(event.x - BED_X, event.y - BED_Y) < 78:
            ok, info = game.toggle_sleep()
        else:
            return
        msg_var.set(info)
        refresh()

    def on_nbor_click(e):
        if game.mode == "coop":
            return
        if game.phase in ("over", "win"):
            return
        w = max(1, ncv.winfo_width())
        n = max(1, len(game.ai))
        gap = 8
        cw = (w - gap * (n - 1)) / n
        col = max(0, min(n - 1, int(e.x / (w / float(n)))))
        idx = col + 1
        room = game.ai[idx - 1]
        if not room["alive"]:
            msg_var.set(f"{room['name']} 已经被淘汰了")
            return
        # 联机：卡片下面那排 🤝 按钮（点按钮 = 帮 TA，不切房间）
        if e.y >= HELP_BAR_Y - 2 and game.mode == "lan":
            if not room.get("human"):
                msg_var.set("这是 AI 邻居，不是联机队友，帮不了")
                return
            for bx0, by0, bx1, by1, act in neighbor_help_rects(col * (cw + gap), cw):
                if bx0 <= e.x <= bx1 and by0 - 2 <= e.y <= by1 + 2:
                    do_help(idx, act)
                    return
            return
        game.view = 0 if game.view == idx else idx
        msg_var.set(f"正在看 {room['name']} 的房间，点同一张卡或「🏠 回家」回来")

    ncv.bind("<Button-1>", on_nbor_click)
    ncv.configure(cursor="hand2")
    cv.bind("<Button-1>", lambda e: on_click(e))
    cv.bind("<Button-3>", lambda e: on_click(e, True))
    cv.bind("<Motion>", on_move)
    cv.bind("<Leave>", on_leave)

    # ---------- 状态刷新 ----------
    def refresh():
        if game.mode == "coop":
            alive_n = sum(1 for s in range(4) if game._coop_alive(s))
            act_n = sum(1 for s in game.coop_active if s)
            left = game.spawn_left + len(game.ghosts)
            door_txt = (f"门Lv{game.door_lv} {int(game.door_hp)}/{int(game.door_max)}"
                        if game.door_alive else "门已破")
            hud.set(f"金{int(game.coins)}  电{int(game.lightning)}"
                    f"({game.bolt_rate:.2f}/s)  技{game.tech.points}  夜{game.night}  鬼{left}  "
                    f"活{alive_n}/{act_n}  击杀{game.kills}  {door_txt}  "
                    f"床Lv{game.bed_lv} {game.income:.1f}/s")
            if not game._coop_alive(0):
                sleep_var.set("💀 你的床被拆了（观战）")
            else:
                sleep_var.set("😴 起床（产金恢复）" if game.sleeping
                              else f"😴 躺下睡觉 ×{SLEEP_MULT:.0f}")
            if not game.door_alive:
                door_btn_text.set(f"🔑 重建公共门  {DOOR_REBUILD_COST}")
            elif game.door_hp < game.door_max - 0.5:
                door_btn_text.set(f"🔑 修公共门 +32%  "
                                  f"{int(DOOR_REPAIR_COST * game.door_lv)}")
            elif game.door_lv >= MAX_DOOR_LV:
                door_btn_text.set(f"🔑 公共门已满级 Lv{MAX_DOOR_LV}")
            else:
                db = DOOR_LV_COST.get(game.door_lv, 0)
                bolt_txt = f" +⚡{db}" if db else ""
                door_btn_text.set(
                    f"🔑 升公共门 →Lv{game.door_lv + 1}  "
                    f"{int(DOOR_UP_COST * DOOR_UP_COST_MULT ** (game.door_lv - 1))}{bolt_txt}")
            next_income = (BED_INCOME * (1 + BED_INCOME_STEP * game.bed_lv)
                           * (SLEEP_MULT if game.sleeping else 1.0) * game.tech.gold_mul)
            if game.bed_lv >= MAX_BED_LV:
                bed_btn_text.set(f"🛏 我的床已满级 Lv{MAX_BED_LV}")
            else:
                bb = game.bed_bolt_cost()
                bolt_txt = f" +⚡{bb}" if bb else ""
                bed_btn_text.set(f"🛏 升我的床 →Lv{game.bed_lv + 1}  "
                                 f"{game.bed_up_cost()}{bolt_txt}  ({next_income:.1f}/s)")
            return
        if game.view:
            room = game.ai[game.view - 1]
            hud.set(f"看：{room['name']} 家  金币{int(room['coins'])}  "
                    f"门Lv{room['door_lv']} {int(room['door_hp'])}/"
                    f"{int(DormGame.ai_door_max(room))}  床Lv{room['bed_lv']}  "
                    f"炮台{len(room['guns'])}  矿场{room['mines']}")
            return
        left = game.spawn_left + len(game.ghosts)
        door_txt = (f"门 {int(game.door_hp)}/{int(game.door_max)}"
                    if game.door_alive else "门已破")
        hud.set(f"金{int(game.coins)}  电{int(game.lightning)}"
                f"({game.bolt_rate:.2f}/s)  技{game.tech.points}  夜{game.night}  鬼{left}  "
                f"活{len(game.alive_rooms())}/4  "
                f"击杀{game.kills}/{'∞' if game.mode in ('endless', 'lan') else game.win_night}  "
                f"{door_txt}  床Lv{game.bed_lv} {game.income:.1f}/s"
                + (f"  ⛏{game.mine_count} {game.mine_rate:.1f}/s"
                   if game.mine_count else ""))
        sleep_var.set("😴 起床（产金恢复）" if game.sleeping
                      else f"😴 躺下睡觉 ×{SLEEP_MULT:.0f}")
        # 按钮上直接写清「花多少、得到多少」
        if not game.door_alive:
            door_btn_text.set(f"🔑 重建门  {DOOR_REBUILD_COST}")
        elif game.door_hp < game.door_max:
            door_btn_text.set(f"🔑 修门 +32%  {game.door_repair_cost()}")
        else:
            db = game.door_bolt_cost()
            bolt_txt = f" +⚡{db}" if db else ""
            door_btn_text.set(f"🔑 升门 →Lv{game.door_lv + 1}"
                              f"  {game.door_up_cost()}{bolt_txt}")
        if game.door_lv >= MAX_DOOR_LV:
            door_btn_text.set(f"🔑 门已满级 Lv{MAX_DOOR_LV}")
        next_income = (BED_INCOME * (1 + BED_INCOME_STEP * game.bed_lv)
                       * (SLEEP_MULT if game.sleeping else 1.0))
        if game.bed_lv >= MAX_BED_LV:
            bed_btn_text.set(f"🛏 床已满级 Lv{MAX_BED_LV}")
        else:
            bb = game.bed_bolt_cost()
            bolt_txt = f" +⚡{bb}" if bb else ""
            bed_btn_text.set(f"🛏 升床 →Lv{game.bed_lv + 1}"
                             f"  {game.bed_up_cost()}{bolt_txt}"
                             f"  ({next_income:.1f}/s)")

    def drain_events():
        if game.mode == "coop":
            for ev in game.events:
                t = ev["type"]
                if t == "kill":
                    s = int(ev.get("seat", 0))
                    s = s if 0 <= s < 4 else 0
                    ui["floats"].append({"x": ev["x"], "y": ev["y"] - 10,
                                         "text": f"+{ev['value']}",
                                         "color": COOP_COLORS[s], "life": 0.9})
                elif t == "coop_coin":
                    s = int(ev["seat"])
                    bx, by = COOP_BED_POS[s]
                    ui["floats"].append({"x": bx + 26, "y": by - 52,
                                         "text": f"金币+{ev['value']}",
                                         "color": COOP_COLORS[s], "life": 1.1})
                elif t == "coop_mine":
                    s = int(ev["seat"])
                    slot = int(ev["slot"])
                    mx, my = COOP_SLOTS[slot] if 0 <= slot < len(COOP_SLOTS) else (0, 0)
                    ui["floats"].append({"x": mx + 4, "y": my - 26,
                                         "text": f"金币+{ev['value']}",
                                         "color": COOP_COLORS[s], "life": 1.1})
                elif t == "box":
                    ui["floats"].append({"x": ev["x"], "y": ev["y"] - 20,
                                         "text": ev["text"], "color": "#ffe066",
                                         "life": 1.6})
                    ui["banner"] = {"title": "🎁 好运盲盒", "sub": ev["text"],
                                    "kind": "wave", "life": 1.5}
                elif t == "coop_tech":
                    s = int(ev.get("seat", 0))
                    s = s if 0 <= s < 4 else 0
                    bx, by = COOP_BED_POS[s]
                    ui["floats"].append({"x": bx, "y": by - 48,
                                         "text": ev.get("text", "科研+"),
                                         "color": COOP_COLORS[s], "life": 1.4})
                elif t == "coop_door":
                    ui["banner"] = {"title": f"🔑 {ev['name']} {ev['verb']}",
                                    "sub": ev.get("sub", ""),
                                    "kind": "wave", "life": 1.8}
                elif t == "flee":
                    ui["banner"] = {"title": "鬼 要 跑 了",
                                    "sub": "它只剩一口气，补刀！别让它逃出走廊",
                                    "kind": "door_break", "life": 1.8}
                    ui["floats"].append({"x": ev.get("x", ROOM_W - 80),
                                         "y": ev.get("y", 240),
                                         "text": "逃!", "color": "#ffd24a", "life": 1.1})
                elif t == "escape":
                    ui["banner"] = {"title": "鬼 逃 了",
                                    "sub": "它回巢回血了，下一夜满血回来",
                                    "kind": "door_break", "life": 2.2}
                elif t == "wave":
                    names = ev.get("names") or GHOSTS[ev["kind"]]["name"]
                    cnt = int(ev.get("count", 1))
                    ui["banner"] = {"title": f"第 {ev['n']} 夜",
                                    "sub": f"{cnt} 只鬼（{names}）来砸公共门了，守住！",
                                    "kind": "wave", "life": 1.8}
                elif t == "door_break":
                    ui["banner"] = {"title": "公 共 门 破 了",
                                    "sub": "鬼进屋拆床了！有钱的快修门 / 重建",
                                    "kind": "door_break", "life": 2.0}
                elif t == "host_down":
                    ui["banner"] = {"title": "你 的 床 被 拆 了",
                                    "sub": "继续观战，队友还在守",
                                    "kind": "door_break", "life": 2.4}
                elif t == "ai_dead":
                    ui["banner"] = {"title": f"{ev['name']} 的床被拆了",
                                    "sub": "TA 出局了，队友继续守",
                                    "kind": "door_break", "life": 2.0}
                elif t == "coop_clear":
                    if int(ev.get("killed", 0)) > 0:
                        ui["banner"] = {
                            "title": "本 夜 守 住 了",
                            "sub": (f"打死 {ev['killed']}/{ev['total']} 只 · "
                                    f"每人 +{ev['bonus']} 金币、科研 +1"),
                            "kind": "wave", "life": 2.0}
                    else:
                        ui["banner"] = {"title": "鬼 全 逃 了",
                                        "sub": "回巢回血了，下一夜满血回来",
                                        "kind": "door_break", "life": 2.0}
            game.events.clear()
            return
        for ev in game.events:
            t = ev["type"]
            if t == "kill":
                ui["floats"].append({"x": ev["x"], "y": ev["y"] - 10,
                                     "text": f"+{ev['value']}",
                                     "color": "#ffd700", "life": 0.9})
            elif t == "coin":
                # 床冒出来的一次性金币：往上飘一下
                ui["floats"].append({"x": BED_X + 108, "y": BED_Y - 104,
                                     "text": f"金币+{ev['value']}",
                                     "color": "#ffdd55", "life": 1.1})
            elif t == "mine":
                mx, my = SLOTS[ev["slot"]]
                ui["floats"].append({"x": mx + 4, "y": my - 26,
                                     "text": f"金币+{ev['value']}",
                                     "color": "#ffd24a", "life": 1.1})
            elif t == "box":
                ui["floats"].append({"x": ev["x"], "y": ev["y"] - 20,
                                     "text": ev["text"], "color": "#ffe066",
                                     "life": 1.6})
                ui["banner"] = {"title": "🎁 好运盲盒", "sub": ev["text"],
                                "kind": "wave", "life": 1.5}
            elif t == "tech":
                ui["floats"].append({"x": ROOM_W - 110, "y": 304,
                                     "text": f"科技点+{ev['value']}",
                                     "color": "#8fe9ff", "life": 1.5})
            elif t == "ai_door":
                ui["floats"].append({"x": ROOM_W - 60, "y": 40,
                                     "text": f"{ev['name']} 的门被砸开",
                                     "color": "#ff8a9c", "life": 1.4})
            elif t == "ai_dead":
                ui["banner"] = {"title": f"{ev['name']} 被淘汰",
                                "sub": "下一只鬼会换个目标", "kind": "door_break",
                                "life": 1.6}
            elif t == "ai_kill":
                ui["floats"].append({"x": ROOM_W - 80, "y": 64,
                                     "text": f"{game.ai[ev['idx']]['name']} 打死了鬼",
                                     "color": "#9fe6ff", "life": 1.4})
            elif t == "flee":
                ui["banner"] = {"title": "鬼 要 跑 了",
                                "sub": "它只剩一口气，补刀！别让它逃出走廊",
                                "kind": "door_break", "life": 1.8}
                ui["floats"].append({"x": ev.get("x", ROOM_W - 80),
                                     "y": ev.get("y", 240),
                                     "text": "逃!", "color": "#ffd24a", "life": 1.1})
            elif t == "escape":
                ui["banner"] = {"title": "鬼 逃 了",
                                "sub": "它回巢回血了，下一夜满血回来",
                                "kind": "door_break", "life": 2.4}
            elif t == "wave":
                nm = GHOSTS[ev["kind"]]["name"]
                tgt = ev.get("target", 0)
                if ev.get("healed"):
                    where = "回血回来了，满血"
                elif tgt:
                    where = f"先去砸 {game.ai[tgt - 1]['name']} 的门"
                else:
                    where = "冲着你家来了，守住门"
                ui["banner"] = {"title": f"第 {ev['n']} 夜",
                                "sub": f"{nm} Lv{ev.get('lv', ev['n'])} {where}",
                                "kind": "wave", "life": 1.7}
            elif t == "win":
                ui["banner"] = {"title": "🏁 通 关 !",
                                "sub": "鬼被打死了，点右侧进入无尽",
                                "kind": "wave", "life": 3.0}
            elif t == "door_break":
                ui["banner"] = {"title": "门 被 砸 开", "sub": "鬼进屋了！",
                                "kind": "door_break", "life": 1.4}
            elif t == "host_down":
                ui["banner"] = {"title": "你 的 床 被 拆 了",
                                "sub": "联机继续：已切到还活着的队友家观战",
                                "kind": "door_break", "life": 2.4}
            elif t == "help":
                ui["banner"] = {"title": "🤝 队友来帮忙了",
                                "sub": ev.get("text", ""), "kind": "wave", "life": 1.8}
        game.events.clear()

    # ---------- 帧循环 ----------
    DT = 0.033

    def tick():
        if not ui["running"]:
            return
        try:
            if not win.winfo_exists():
                ui["running"] = False
                return
        except Exception:
            ui["running"] = False
            return

        # 标题界面：游戏不推进，只让星空/鬼影动
        if not ui.get("started"):
            ui["start_t"] = ui.get("start_t", 0.0) + DT
            sc = start_cv[0]
            if sc is not None:
                try:
                    if sc.winfo_exists():
                        draw_start(sc, ui, ui["start_t"])
                except Exception:
                    pass
            ui["job"] = win.after(33, tick)
            return

        game.step(DT)
        lh = ui.get("lan")
        if lh is not None:
            # 联机房主：收客人的操作、回提示，再把这一帧的快照广播出去
            for info in lh.poll():
                msg_var.set(info)
            lh.tick()
        drain_events()
        if ui["banner"]:
            ui["banner"]["life"] -= DT
        draw_scene(cv, game, ui, DT)
        draw_neighbors(ncv, game, ncv.winfo_width() or ROOM_W)
        refresh()
        if game.phase in ("fight", "over", "win") and game.msg != msg_var.get():
            msg_var.set(game.msg)
        ui["job"] = win.after(33, tick)

    def on_close():
        ui["running"] = False
        try:
            if ui["job"]:
                win.after_cancel(ui["job"])
        except Exception:
            pass

    def switch_to_client(link, host_name, seat, my_name, coop=False):
        """客人这边房主开局了：把标题窗口关掉，换成联机客户端窗口"""
        on_close()
        try:
            win.destroy()
        except Exception:
            pass
        if coop:
            open_coop_client(main_app, link, host_name, seat, my_name)
        else:
            open_dorm_client(main_app, link, host_name, seat, my_name)

    # ---------- 标题界面（盖住整个窗口，开始后销毁） ----------
    def show_start():
        if start_frame[0] is not None:
            return
        fr = tk.Frame(win, bg="#05070d")
        fr.place(x=0, y=0, relwidth=1, relheight=1)
        sc = tk.Canvas(fr, bg="#05070d", highlightthickness=0, bd=0)
        sc.pack(fill=tk.BOTH, expand=True)
        start_frame[0] = fr
        start_cv[0] = sc
        ui["started"] = False
        ui["start_t"] = 0.0
        ui["smx"] = ui["smy"] = -9999

        def begin(mode="standard"):
            ui["started"] = True
            game.mode = mode
            game.won = False
            game.win_night = 10 ** 9 if mode == "endless" else WIN_NIGHT
            game.timer = float(PREP_TIME)
            if mode == "endless":
                game.msg = ("无尽模式：没有终点，鬼一波比一波强；"
                            "先躺下攒金币，右下角科研中心能升级")
            else:
                game.msg = ("天黑了：先躺下攒金币，把这只鬼打死就彻底通关；"
                            "没打死它会逃回巢穴回血，下一夜满血回来")
            try:
                fr.destroy()
            except Exception:
                pass
            start_frame[0] = None
            start_cv[0] = None
            msg_var.set(game.msg)
            refresh()

        def begin_lan(lh):
            # 房主已经在 DormLanHost.start() 里 reset 好了，这里只负责把开始画面收掉
            ui["lan"] = lh
            ui["started"] = True
            try:
                fr.destroy()
            except Exception:
                pass
            start_frame[0] = None
            start_cv[0] = None
            if game.mode == "coop":
                # 合作守门：顶部四张玩家卡（84 高），不需要旧版帮忙按钮那一条
                try:
                    title_lbl.configure(text=f"{APP_TITLE} · 4 人合作守门")
                    foot_lbl.configure(
                        text="合作守门：左键在公共房间摆/升自己的设施 · 右键拆 · 点自己床升床 · 公共门大家一起守，修门花自己的金币 · 一次不修就挂🕵内鬼")
                    ncv.configure(height=84)
                    win.update_idletasks()
                    win.geometry(f"{ROOM_W + 262}x{win.winfo_reqheight() + 4}")
                except Exception:
                    pass
                ui["kind"] = "gun"
                game.coop_pick[0] = "gun"
                ui["floats"].clear()
                ui["banner"] = None
            else:
                # 旧版联机：邻居卡片下面多一排 🤝 帮忙按钮，画布加高、窗口跟着长高
                try:
                    ncv.configure(height=HELP_BAR_Y + HELP_BAR_H + 4)
                    win.update_idletasks()
                    win.geometry(f"{ROOM_W + 262}x{win.winfo_reqheight() + 4}")
                except Exception:
                    pass
            msg_var.set(game.msg)
            refresh()

        def hit(rect, e):
            return bool(rect) and rect[0] <= e.x <= rect[2] and rect[1] <= e.y <= rect[3]

        def start_click(e):
            if hit(ui.get("start_btn"), e):
                begin("standard")
            elif hit(ui.get("endless_btn"), e):
                begin("endless")
            elif hit(ui.get("lan_btn"), e):
                open_lan_dialog(win, ui, game, refresh, begin_lan, switch_to_client)

        def start_move(e):
            ui["smx"], ui["smy"] = e.x, e.y

        sc.bind("<Button-1>", start_click)
        sc.bind("<Motion>", start_move)
        sc.bind("<Return>", lambda e: begin("standard"))
        sc.bind("<space>", lambda e: begin("standard"))
        sc.focus_set()
        fr.lift()
        win.update_idletasks()

    win.bind("<Destroy>", lambda e: on_close() if e.widget is win else None)

    # 高度按内容算：别让底部提示条被裁
    try:
        win.update_idletasks()
        win.geometry(f"{ROOM_W + 262}x{win.winfo_reqheight() + 4}")
    except Exception:
        pass

    refresh()
    draw_scene(cv, game, ui, DT)
    draw_neighbors(ncv, game, ROOM_W)
    show_start()
    tick()
    return win


# ==================== 局域网联机：对话框 + 客户端窗口 ====================
def open_lan_dialog(win, ui, game, refresh_cb, begin_cb, on_joined_cb):
    """『局域网联机』对话框。

    - 创建房间（当房主）：起 HostLink + DormLanHost，等人进大厅；
      点「开始游戏」时回调 begin_cb(lanhost)，之后 open_dorm 的帧循环负责收消息 + 广播快照。
    - 加入别人的房间：UDP 广播搜同一局域网里开着的房间，也可以手填 IP；
      收到房主的 start 后回调 on_joined_cb(link, host_name, seat, my_name)。
    """
    old = ui.get("lan_dlg")
    if old is not None:
        try:
            if old.winfo_exists():
                old.deiconify()
                old.lift()
                return old
        except Exception:
            pass

    dlg = tk.Toplevel(win)
    dlg.title("🌐 局域网联机")
    dlg.configure(bg=C["panel"])
    dlg.resizable(False, False)
    dlg.geometry("480x430")
    dlg.transient(win)
    ui["lan_dlg"] = dlg

    state = {"view": "home", "host": None, "link": None, "found": [],
             "busy": False, "searching": False, "me": ""}
    nick_var = tk.StringVar(value=(getpass.getuser() or "玩家")[:8])

    wrap = tk.Frame(dlg, bg=C["panel"])
    wrap.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

    def clear():
        for w in wrap.winfo_children():
            w.destroy()

    def lab(parent, text, size=9, color=C["text"], **kw):
        return tk.Label(parent, text=text, font=(UI_FONT, size), bg=C["panel"],
                        fg=color, **kw)

    def btn(parent, text, cmd, bg=C["card"], size=10, **kw):
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=C["text"],
                         activebackground=C["hover"], activeforeground=C["text"],
                         relief="flat", bd=0, font=(UI_FONT, size), cursor="hand2",
                         padx=10, pady=5, **kw)

    def listbox(parent, height=6):
        return tk.Listbox(parent, height=height, bg="#0b1628", fg=C["text"],
                          font=(UI_FONT, 10), selectbackground="#1e4d8c",
                          selectforeground="#ffffff", relief="flat",
                          highlightthickness=0, activestyle="none")

    def close_all():
        lh = state.get("host")
        if lh is not None:
            try:
                lh.link.broadcast({"op": "deny", "msg": "房主关闭了房间"})
            except Exception:
                pass
            try:
                lh.link.close()
            except Exception:
                pass
            state["host"] = None
        lnk = state.get("link")
        if lnk is not None:
            try:
                lnk.close()
            except Exception:
                pass
            state["link"] = None
        state["view"] = "done"
        if ui.get("lan_dlg") is dlg:
            ui["lan_dlg"] = None
        try:
            dlg.destroy()
        except Exception:
            pass

    dlg.protocol("WM_DELETE_WINDOW", close_all)

    # ---------- 首页 ----------
    def show_home(msg=""):
        state["view"] = "home"
        clear()
        lab(wrap, "🌐 局域网联机", 16, "#eaffff").pack(anchor="w")
        lab(wrap, "同一 Wi-Fi / 手机热点下才能连上，最多 4 个真人合作守同一扇公共门", 9,
            C["dim"]).pack(anchor="w", pady=(2, 12))
        row = tk.Frame(wrap, bg=C["panel"])
        row.pack(fill=tk.X, pady=(0, 12))
        lab(row, "昵称：", 10).pack(side=tk.LEFT)
        tk.Entry(row, textvariable=nick_var, font=(UI_FONT, 10), width=16, bg="#0b1628",
                 fg=C["text"], insertbackground=C["text"], relief="flat").pack(
            side=tk.LEFT, ipady=3, padx=(4, 0))
        btn(wrap, "🏠 创建房间（当房主）", do_host, "#12405a", 11).pack(fill=tk.X, pady=4)
        btn(wrap, "🔎 加入别人的房间", show_join, "#3a2440", 11).pack(fill=tk.X, pady=4)
        if msg:
            lab(wrap, msg, 9, "#ff8a9c", wraplength=440,
                justify="left").pack(anchor="w", pady=(8, 0))
        lab(wrap, "· 👥 4 人合作守门：4 个真人同住一间屋、共守一扇公共门\n"
                  "· 每人独立金币 / 自己的床 / 自己的炮台，修门和升门也花自己的金币\n"
                  "· 鬼从走廊来砸公共门；门破进屋拆床，全队 4 张床都被拆光才算输\n"
                  "· 谁一次门都不修，头顶卡片就挂「🕵 内鬼嫌疑」；掉线队友自动 AI 托管\n"
                  "· 第一次当房主如果弹出 Windows 防火墙提示，点「允许访问」",
            8, "#8fa3c0", justify="left").pack(anchor="w", pady=(14, 0))

    # ---------- 当房主：大厅 ----------
    def do_host():
        name = (nick_var.get() or "").strip()[:8] or "房主"
        try:
            link = dorm_lan.HostLink(name)
        except OSError as e:
            show_home(f"开房间失败：{e}")
            return
        state["host"] = DormLanHost(game, name, link)
        show_host_lobby()

    def show_host_lobby():
        state["view"] = "host"
        clear()
        lh = state["host"]
        link = lh.link
        lab(wrap, "🏠 房间已开 · 4 人合作守公共门", 14, "#eaffff").pack(anchor="w")
        ips = dorm_lan.local_ips() or ["127.0.0.1"]
        addrs = [f"{ip}:{link.port}" for ip in ips[:2]]
        lab(wrap, "把这个地址告诉同一 Wi-Fi 下的朋友（地址框里能选中 / Ctrl+C 复制）：", 9,
            C["dim"]).pack(anchor="w", pady=(8, 0))
        arow = tk.Frame(wrap, bg=C["panel"])
        arow.pack(fill=tk.X, pady=(4, 2))
        addr_var = tk.StringVar(value=addrs[0])        # 第一个通常就是 Wi-Fi 那张网卡
        ent = tk.Entry(arow, textvariable=addr_var, font=("Consolas", 15, "bold"),
                       state="readonly", readonlybackground="#0b1a2c", fg="#7cf3ff",
                       relief="flat", bd=0, width=20)
        ent.pack(side=tk.LEFT, ipady=6, padx=(0, 6))
        tip_var = tk.StringVar(value="")

        def copy_addr(text=None):
            txt = text or addr_var.get()
            try:
                dlg.clipboard_clear()
                dlg.clipboard_append(txt)
                dlg.update_idletasks()
                tip_var.set(f"✓ 已复制 {txt}")
            except Exception as e:
                tip_var.set(f"复制失败：{e}")

        def pick_addr(a):
            addr_var.set(a)
            copy_addr(a)

        def select_all(_e=None):
            # 点一下地址框就全选，再按 Ctrl+C / 直接拖选只挑端口都行
            ent.after(1, lambda: (ent.selection_range(0, tk.END), ent.icursor(tk.END)))

        ent.bind("<Button-1>", select_all)
        ent.bind("<FocusIn>", select_all)
        btn(arow, "📋 复制地址", copy_addr, "#12405a", 9).pack(side=tk.LEFT, ipady=2)
        btn(arow, "复制端口", lambda: copy_addr(str(link.port)), "#333a52", 8).pack(
            side=tk.LEFT, padx=(4, 0), ipady=2)
        tk.Label(wrap, textvariable=tip_var, font=(UI_FONT, 8), bg=C["panel"],
                 fg="#7ff0a8").pack(anchor="w")
        if len(addrs) > 1:
            erow = tk.Frame(wrap, bg=C["panel"])
            erow.pack(anchor="w", pady=(0, 2))
            lab(erow, "连不上？换另一张网卡的地址：", 8, C["dim"]).pack(side=tk.LEFT)
            for a in addrs[1:]:
                btn(erow, a, lambda a=a: pick_addr(a), "#1c2740", 8).pack(side=tk.LEFT, padx=(4, 0))
        lab(wrap, f"朋友也可以点「加入别人的房间」，同一局域网里能直接搜到「{lh.host_name}」",
            8, C["dim"]).pack(anchor="w")
        plist = listbox(wrap, 6)
        plist.pack(fill=tk.X, pady=(10, 6))
        st = tk.StringVar(value="等朋友进来…（至少 1 位客人就能开始）")
        tk.Label(wrap, textvariable=st, font=(UI_FONT, 8), bg=C["panel"],
                 fg="#9fb0cc").pack(anchor="w")
        row = tk.Frame(wrap, bg=C["panel"])
        row.pack(fill=tk.X, pady=(10, 0))
        start_btn = btn(row, "▶ 开始游戏（等朋友进来）", do_start_host, "#1b6b46", 11,
                        state=tk.DISABLED)
        start_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4))
        btn(row, "✖ 关闭房间", close_all, "#4a2040", 10).pack(side=tk.LEFT)

        def poll_lobby():
            if state["view"] != "host" or not lh.link.alive():
                return
            try:
                if not dlg.winfo_exists():
                    return
            except Exception:
                return
            for tip in lh.poll():
                st.set(tip)
            ps = lh.players()
            plist.delete(0, tk.END)
            for p in ps:
                tag = "房主" if p["seat"] == 0 else f"{p['seat']} 号位"
                plist.insert(tk.END, f"  🏠 {p['name']}   ·   {tag}")
            if len(ps) >= 2:
                start_btn.configure(state=tk.NORMAL,
                                    text=f"▶ 开始游戏（{len(ps)} 人：房主 + {len(ps) - 1} 位客人）")
            else:
                start_btn.configure(state=tk.DISABLED, text="▶ 开始游戏（等朋友进来）")
            dlg.after(150, poll_lobby)

        poll_lobby()
        try:
            # 多了复制按钮 / 提示行，高度按内容撑开，别把底部按钮裁掉
            dlg.update_idletasks()
            dlg.geometry(f"480x{max(430, dlg.winfo_reqheight() + 4)}")
        except Exception:
            pass

    def do_start_host():
        lh = state.get("host")
        if lh is None or len(lh.players()) < 2:
            return
        lh.start()
        state["view"] = "done"
        if ui.get("lan_dlg") is dlg:
            ui["lan_dlg"] = None
        try:
            dlg.destroy()
        except Exception:
            pass
        begin_cb(lh)

    # ---------- 加入别人的房间 ----------
    def show_join():
        state["view"] = "join"
        clear()
        lab(wrap, "🔎 加入房间", 14, "#eaffff").pack(anchor="w")
        lab(wrap, "同一 Wi-Fi 下搜到的房间（点一下选中，再点「连接」）：", 9,
            C["dim"]).pack(anchor="w", pady=(8, 2))
        hosts = listbox(wrap, 5)
        hosts.pack(fill=tk.X)
        st = tk.StringVar(value="正在搜索局域网…")
        row = tk.Frame(wrap, bg=C["panel"])
        row.pack(fill=tk.X, pady=(8, 0))
        lab(row, "或者手动填房主 IP：", 9, C["dim"]).pack(side=tk.LEFT)
        manual_var = tk.StringVar()
        tk.Entry(row, textvariable=manual_var, font=("Consolas", 10), width=17,
                 bg="#0b1628", fg=C["text"], insertbackground=C["text"],
                 relief="flat").pack(side=tk.LEFT, ipady=3, padx=(4, 2))
        lab(row, f"（端口默认 {dorm_lan.DEFAULT_PORT}，可写成 IP:端口）", 7,
            C["dim"]).pack(side=tk.LEFT)
        tk.Label(wrap, textvariable=st, font=(UI_FONT, 8), bg=C["panel"], fg="#9fb0cc",
                 anchor="w", justify="left", wraplength=440).pack(anchor="w", pady=(8, 0))

        def fill_found(found):
            state["found"] = found
            hosts.delete(0, tk.END)
            for hh in found:
                hosts.insert(tk.END,
                             f"  🏠 {hh['host']}  ·  {hh['ip']}:{hh['port']}  ·  已有 {hh['players']} 人")
            if not found:
                hosts.insert(tk.END, "  （没搜到房间——确认房主开了房间，并且在同一个 Wi-Fi 下）")

        def do_search():
            if state.get("searching"):
                return
            state["searching"] = True
            st.set("正在搜索局域网里的房间…")
            box = {}

            def work():
                box["found"] = dorm_lan.discover_hosts(1.0)

            threading.Thread(target=work, daemon=True).start()

            def wait():
                if state["view"] != "join":
                    state["searching"] = False
                    return
                try:
                    if not dlg.winfo_exists():
                        return
                except Exception:
                    return
                if "found" not in box:
                    dlg.after(80, wait)
                    return
                state["searching"] = False
                found = box["found"]
                fill_found(found)
                st.set(f"搜到 {len(found)} 个房间，点上面的列表选中再点「连接」"
                       if found else "没搜到——可以手动填房主的 IP，或者点「重新搜索」")

            wait()

        def do_connect():
            if state.get("busy"):
                return
            target = None
            sel = hosts.curselection()
            if sel and state["found"] and sel[0] < len(state["found"]):
                hh = state["found"][sel[0]]
                target = (hh["ip"], hh["port"])
            else:
                txt = (manual_var.get() or "").strip()
                if txt:
                    if ":" in txt:
                        h_, _, p_ = txt.partition(":")
                        try:
                            port_ = int(p_.strip())
                        except ValueError:
                            port_ = dorm_lan.DEFAULT_PORT
                        target = (h_.strip(), port_)
                    else:
                        target = (txt, dorm_lan.DEFAULT_PORT)
            if target is None:
                st.set("先在列表里选一个房间，或者填房主的 IP")
                return
            nick = (nick_var.get() or "").strip()[:8] or "玩家"
            state["busy"] = True
            st.set(f"正在连 {target[0]}:{target[1]} …")
            box = {}

            def work():
                box["res"] = dorm_lan.join(target[0], target[1], nick)

            threading.Thread(target=work, daemon=True).start()

            def wait():
                if state["view"] != "join":
                    state["busy"] = False
                    return
                try:
                    if not dlg.winfo_exists():
                        return
                except Exception:
                    return
                if "res" not in box:
                    dlg.after(80, wait)
                    return
                state["busy"] = False
                link, reply = box["res"]
                if link is None:
                    st.set("连接失败：" + str(reply.get("msg", "未知原因")))
                    return
                if reply.get("op") != "welcome":
                    st.set(str(reply.get("msg", "被房主拒绝了")))
                    link.close()
                    return
                state["link"] = link
                state["me"] = nick
                enter_client_lobby(link, reply)

            wait()

        # 按钮要等 do_search / do_connect 都定义完再建（之前写在前头，点「加入别人的房间」
        # 直接 UnboundLocalError，列表空着、也没有「连接」按钮）
        row2 = tk.Frame(wrap, bg=C["panel"])
        row2.pack(fill=tk.X, pady=(8, 0))
        btn(row2, "🔍 重新搜索", do_search, C["card"], 9).pack(side=tk.LEFT)
        btn(row2, "🔗 连接", do_connect, "#1b6b46", 10).pack(side=tk.LEFT, padx=(6, 0))
        btn(row2, "← 返回", show_home, "#333a52", 9).pack(side=tk.RIGHT)

        do_search()

    def enter_client_lobby(link, welcome):
        state["view"] = "client_lobby"
        state["coop"] = bool(welcome.get("coop", True))
        clear()
        lab(wrap, f"已加入「{welcome.get('host', '房主')}」的房间", 14, "#eaffff").pack(anchor="w")
        lab(wrap, f"你是 {welcome.get('seat', 1)} 号位 · 4 人合作守同一扇公共门 —— 等房主点「开始游戏」…",
            10, C["dim"]).pack(anchor="w", pady=(6, 8))
        plist = listbox(wrap, 6)
        plist.pack(fill=tk.X)
        st = tk.StringVar(value="等待房主开始…")
        tk.Label(wrap, textvariable=st, font=(UI_FONT, 8), bg=C["panel"], fg="#9fb0cc",
                 anchor="w", justify="left", wraplength=440).pack(anchor="w", pady=(8, 0))
        btn(wrap, "← 退出房间", close_all, "#4a2040", 9).pack(anchor="w", pady=(10, 0))

        def poll_client():
            if state["view"] != "client_lobby":
                return
            try:
                if not dlg.winfo_exists():
                    return
            except Exception:
                return
            for msg in link.poll():
                op = msg.get("op")
                if op == "lobby":
                    plist.delete(0, tk.END)
                    for p in msg.get("players", []):
                        tag = "房主" if p.get("seat") == 0 else f"{p.get('seat')} 号位"
                        plist.insert(tk.END, f"  🏠 {p.get('name', '?')}   ·   {tag}")
                elif op == "start":
                    state["view"] = "done"
                    if ui.get("lan_dlg") is dlg:
                        ui["lan_dlg"] = None
                    try:
                        dlg.destroy()
                    except Exception:
                        pass
                    on_joined_cb(link, welcome.get("host", "房主"),
                                 int(welcome.get("seat", 1)), state["me"],
                                 bool(msg.get("coop", state.get("coop", False))))
                    return
                elif op == "deny":
                    st.set(str(msg.get("msg", "被房主拒绝了")))
                    link.close()
                    state["link"] = None
                elif op == "__closed__":
                    st.set("房主关闭了房间，点「退出房间」回首页")
            dlg.after(80, poll_client)

        poll_client()

    show_home()
    return dlg


def open_coop_client(main_app, link, host_name, my_seat, my_name):
    """4 人合作守门 · 客人窗口：只显示房主快照、只发自己的操作（金币/床/炮台/科研都是自己的）"""
    parent = getattr(main_app, "root", None)
    if parent is None:
        return None
    top = tk.Toplevel(parent)
    win = main_app.register_window(top) if hasattr(main_app, "register_window") else top
    win.title(f"🏚 {APP_TITLE} · 4 人合作守门 · {my_name}")
    win.configure(bg=C["bg"])
    win.resizable(False, False)
    win.geometry(f"{ROOM_W + 262}x{ROOM_H + 262}")

    cg = CoopClientGame()
    cg.my_seat = my_seat
    ui = {"running": True, "job": None, "banner": None, "floats": [],
          "mx": -999, "my": -999, "kind": "gun", "my_seat": my_seat,
          "is_client": True, "started": True}

    # ---------- 顶栏 ----------
    head = tk.Frame(win, bg=C["panel"], height=50)
    head.pack(fill=tk.X)
    head.pack_propagate(False)
    tk.Label(head, text="👥", font=("Segoe UI Emoji", 15), bg=C["panel"],
             fg="#7cf3ff").pack(side=tk.LEFT, padx=(14, 6))
    tk.Label(head, text=f"{APP_TITLE} · 4 人合作守门", font=(UI_FONT, 14, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    hud = tk.StringVar()
    tk.Label(head, textvariable=hud, font=("Consolas", 10, "bold"), bg=C["panel"],
             fg=C["gold"]).pack(side=tk.RIGHT, padx=12)

    foot = tk.Frame(win, bg=C["panel"], height=24)
    foot.pack(fill=tk.X, side=tk.BOTTOM)
    foot.pack_propagate(False)
    tk.Label(foot, text="合作守门：左键在公共房间摆/升自己的设施 · 右键拆 · 点自己床升床 · 公共门大家一起守，修门花自己的金币 · 一次不修就挂🕵内鬼",
             font=(UI_FONT, 8), bg=C["panel"], fg=C["dim"]).pack(side=tk.LEFT, padx=12)

    body = tk.Frame(win, bg=C["bg"])
    body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 2))
    nbor = tk.Frame(win, bg=C["bg"])
    nbor.pack(fill=tk.X, padx=10, pady=(6, 0), before=body)
    ncv = tk.Canvas(nbor, height=84, bg=C["bg"], highlightthickness=0)
    ncv.pack(fill=tk.X)

    cv = tk.Canvas(body, width=ROOM_W, height=ROOM_H, bg=C["wall_dark"],
                   highlightthickness=0)
    cv.pack(side=tk.LEFT)

    side = tk.Frame(body, bg=C["panel"], width=230)
    side.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
    side.pack_propagate(False)

    msg_var = tk.StringVar(value="连上房主了，等房间画面…")
    tk.Label(side, textvariable=msg_var, font=(UI_FONT, 8), bg=C["panel"], fg="#9fb0cc",
             wraplength=208, justify="left", height=3).pack(anchor="w", padx=12, pady=(4, 2))
    me_var = tk.StringVar()
    tk.Label(side, textvariable=me_var, font=(UI_FONT, 8), bg=C["panel"], fg=C["text"],
             wraplength=208, justify="left").pack(anchor="w", padx=12, pady=(0, 4))

    btn_vars = {}
    btn_widgets = []
    kind_btns = {}

    def do_act(name):
        link.send({"op": "act", "act": name})

    def do_pick(k):
        ui["kind"] = k
        do_act(f"pick:{k}")
        _spec = FURN[k]
        _bolt = _spec.get("bolt", 0)
        msg_var.set(f"当前要摆：{BUILD_ICON[k]} {_spec['name']}"
                    + (f"（耗⚡{_bolt}）" if _bolt else f"（{_spec['cost']} 金）")
                    + " —— 点公共房间的空格子")

    pal = tk.Frame(side, bg=C["panel"])
    pal.pack(fill=tk.X, padx=12, pady=(0, 1))
    pal.columnconfigure(0, weight=1)
    pal.columnconfigure(1, weight=1)
    for i, k in enumerate(("gun", "bomb", "spike", "bolt", "game", "mine")):
        _spec = FURN[k]
        _bolt = _spec.get("bolt", 0)
        _txt = (f"{BUILD_ICON[k]} {_spec['name']} "
                + (f"{_spec['cost']}" if _spec["cost"] else "")
                + (f" ⚡{_bolt}" if _bolt else "")).strip()
        kb = tk.Button(pal, text=_txt, command=lambda kk=k: do_pick(kk),
                       bg=C["card"], fg=C["text"], activebackground=C["hover"],
                       activeforeground=C["text"], relief="flat", bd=0,
                       font=(UI_FONT, 8), cursor="hand2",
                       padx=4, pady=2, disabledforeground="#5a6478")
        kb.grid(row=i // 2, column=i % 2, sticky="ew",
                padx=(0, 1) if i % 2 == 0 else (1, 0), pady=1)
        kind_btns[k] = kb
        btn_widgets.append(kb)

    for key, bg in (("sleep", "#1b6b46"), ("door", C["card"]), ("bed", C["card"]),
                    ("auto", "#3a2440")):
        v = tk.StringVar(value=" ")
        btn_vars[key] = v
        b = tk.Button(side, textvariable=v, command=lambda kk=key: do_act(kk),
                      bg=bg, fg=C["text"], activebackground=C["hover"],
                      activeforeground=C["text"], relief="flat", bd=0,
                      font=(UI_FONT, 9), cursor="hand2", anchor="w",
                      padx=10, pady=2, disabledforeground="#5a6478")
        b.pack(fill=tk.X, padx=12, pady=1)
        btn_widgets.append(b)

    trow = tk.Frame(side, bg=C["panel"])
    trow.pack(fill=tk.X, padx=12, pady=(3, 0))
    tech_vars = {}
    for key in ("rate", "gold", "door"):
        tv = tk.StringVar(value=" ")
        tech_vars[key] = tv
        tb = tk.Button(trow, textvariable=tv, command=lambda kk=key: do_act(f"tech:{kk}"),
                       bg="#123a4a", fg=C["text"], activebackground=C["hover"],
                       activeforeground=C["text"], relief="flat", bd=0,
                       font=(UI_FONT, 8), cursor="hand2",
                       disabledforeground="#5a6478")
        tb.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
        btn_widgets.append(tb)

    tk.Label(side, text="ℹ️ 公共门是 4 个人共用的：谁的钱谁做主，\n修门/重建/升门都记在修门榜上。\n床被拆光就全队输；掉线自动 AI 托管。",
             font=(UI_FONT, 7), bg=C["panel"], fg="#6f7f9e",
             justify="left", wraplength=208).pack(anchor="w", padx=12, pady=(6, 0))

    def on_cv_click(e, right=False):
        if cg.snap is None:
            return
        own = cg.player(my_seat)
        if own is None or not own.get("active") or not own.get("alive"):
            return
        if cg.phase == "over":
            return
        link.send({"op": "act",
                   "act": ("rclick:" if right else "click:") + f"{int(e.x)}:{int(e.y)}"})

    def on_move(e):
        ui["mx"], ui["my"] = e.x, e.y

    def on_leave(e):
        ui["mx"] = ui["my"] = -999

    cv.bind("<Button-1>", lambda e: on_cv_click(e))
    cv.bind("<Button-3>", lambda e: on_cv_click(e, True))
    cv.bind("<Motion>", on_move)
    cv.bind("<Leave>", on_leave)
    cv.configure(cursor="hand2")

    # ---------- 状态刷新 ----------
    def refresh():
        snap = cg.snap
        if not snap:
            return
        own = cg.player(my_seat)
        if own is None or not own.get("active"):
            return
        ph = snap.get("phase", "prep")
        if ph == "prep":
            phase_txt = f"准备{int(snap.get('timer', 0))}s"
        elif ph == "fight":
            phase_txt = "鬼来了"
        else:
            phase_txt = "已结束"
        alive_n = sum(1 for p in cg.players if p.get("active") and p.get("alive"))
        act_n = sum(1 for p in cg.players if p.get("active"))
        left = len(cg.ghosts)
        door_txt = (f"门Lv{cg.door_lv} {int(cg.door_hp)}/{int(cg.door_max)}"
                    if cg.door_alive else "门已破")
        hud.set(f"第{cg.night}夜 {phase_txt} · 鬼{left} · 活{alive_n}/{act_n} · "
                f"金{int(own['coins'])} · 电{own.get('lightning', 0.0):.0f} · "
                f"技{own.get('tech_points', 0)} · 公共{door_txt}")
        line4 = (f"你：{my_name}（{my_seat} 号位）· 修门×{int(own.get('contrib', 0))}"
                 + (" · 🤖托管" if own.get("auto") else "")
                 + (" · 🕵内鬼嫌疑" if cg.night >= 1 and int(own.get("contrib", 0)) == 0
                    and own.get("alive") else ""))
        me_var.set(
            f"{line4}\n"
            f"💰{int(own['coins'])} · 产金{own.get('income', 0):.1f}/s · "
            f"⚡{own.get('lightning', 0):.1f}(+{own.get('bolt_rate', 0):.2f}/s)\n"
            f"🛏 Lv{own['bed_lv']} {int(own['bed_hp'])}/{int(own.get('bed_max', 1))} · "
            f"🔑 公共门 {int(cg.door_hp)}/{int(cg.door_max)} · 杀{int(own.get('kills', 0))}")
        # 按钮文案
        btn_vars["sleep"].set("💀 你的床被拆了（观战）" if not own.get("alive") else
                              ("😴 起床（产金恢复）" if own.get("sleeping")
                               else f"😴 躺下睡觉 ×{SLEEP_MULT:.0f}"))
        if not cg.door_alive:
            btn_vars["door"].set(f"🔑 重建公共门  {DOOR_REBUILD_COST}")
        elif cg.door_hp < cg.door_max - 0.5:
            btn_vars["door"].set(f"🔑 修公共门 +32%  {int(DOOR_REPAIR_COST * cg.door_lv)}")
        elif cg.door_lv >= MAX_DOOR_LV:
            btn_vars["door"].set(f"🔑 公共门已满级 Lv{MAX_DOOR_LV}")
        else:
            db = DOOR_LV_COST.get(cg.door_lv, 0)
            btn_vars["door"].set(
                f"🔑 升公共门 →Lv{cg.door_lv + 1}  "
                f"{int(DOOR_UP_COST * DOOR_UP_COST_MULT ** (cg.door_lv - 1))}"
                + (f" +⚡{db}" if db else ""))
        lv = int(own["bed_lv"])
        if lv >= MAX_BED_LV:
            btn_vars["bed"].set(f"🛏 我的床已满级 Lv{MAX_BED_LV}")
        else:
            bb = BED_LV_COST.get(lv, 0)
            btn_vars["bed"].set(f"🛏 升我的床 →Lv{lv + 1}  "
                                f"{int(BED_UP_COST * BED_UP_COST_MULT ** (lv - 1))}"
                                + (f" +⚡{bb}" if bb else ""))
        btn_vars["auto"].set("🤖 AI 托管：" + ("开" if own.get("auto") else "关"))
        tl = own.get("tech_levels") or {}
        tech_vars["rate"].set(f"攻速+{int(round(10 * tl.get('rate', 0)))}%")
        tech_vars["gold"].set(f"金币+{int(round(12 * tl.get('gold', 0)))}%")
        tech_vars["door"].set(f"门血+{int(round(6 * tl.get('door', 0)))}%")
        for k, kb in kind_btns.items():
            want_bg = "#1e4d8c" if k == ui.get("kind") else C["card"]
            if str(kb.cget("bg")) != want_bg:
                kb.configure(bg=want_bg)
        can = bool(own.get("alive")) and ph != "over"
        want = tk.NORMAL if can else tk.DISABLED
        for b in btn_widgets:
            if str(b.cget("state")) != want:
                b.configure(state=want)

    # ---------- 帧循环 ----------
    DT = 0.033

    def tick():
        if not ui["running"]:
            return
        try:
            if not win.winfo_exists():
                ui["running"] = False
                return
        except Exception:
            ui["running"] = False
            return
        cg.t += DT
        for msg in link.poll():
            op = msg.get("op")
            if op == "state":
                first = cg.snap is None
                cg.feed(msg.get("s") or {})
                if first:
                    msg_var.set("已连上房主：点右侧选设施 → 点房间空格摆/升级；点自己床升级；公共门大家一起修")
                    ui["banner"] = {
                        "title": "👥 4 人合作守门",
                        "sub": f"{my_name} 是 {my_seat} 号位 · 共守公共门，谁不修门谁是内鬼",
                        "kind": "wave", "life": 2.4}
                for it in cg.pending_fx:
                    ui["banner"] = {"title": it.get("title", ""),
                                    "sub": it.get("sub", ""),
                                    "kind": it.get("kind", "wave"),
                                    "life": 2.0}
                    msg_var.set(f"{it.get('title', '')} · {it.get('sub', '')}")
                cg.pending_fx.clear()
            elif op == "toast":
                msg_var.set(msg.get("text", ""))
            elif op == "deny":
                msg_var.set(msg.get("msg") or "被房主拒绝了")
            elif op == "__closed__":
                msg_var.set("和房主的连接断了（房主可能关了窗口）")
        if ui["banner"]:
            ui["banner"]["life"] -= DT
        _draw_coop_scene(cv, cg, ui, DT, host_panel=None)
        draw_coop_cards(ncv, cg, ncv.winfo_width() or ROOM_W, my_seat)
        refresh()
        ui["job"] = win.after(33, tick)

    def on_close():
        ui["running"] = False
        try:
            if ui["job"]:
                win.after_cancel(ui["job"])
        except Exception:
            pass
        try:
            link.close()
        except Exception:
            pass

    win.bind("<Destroy>", lambda e: on_close() if e.widget is win else None)

    try:
        win.update_idletasks()
        win.geometry(f"{ROOM_W + 262}x{win.winfo_reqheight() + 4}")
    except Exception:
        pass

    tick()
    return win


def open_dorm_client(main_app, link, host_name, my_seat, my_name):
    """联机客人的游戏窗口：画面跟房主同步（快照约 10 次/秒），操作发回给房主执行。"""
    parent = getattr(main_app, "root", None)
    if parent is None:
        return None
    top = tk.Toplevel(parent)
    win = main_app.register_window(top) if hasattr(main_app, "register_window") else top
    win.title(f"🏚 {APP_TITLE} · 联机 · {my_name}")
    win.configure(bg=C["bg"])
    win.resizable(False, False)
    win.geometry(f"{ROOM_W + 262}x{ROOM_H + 262}")

    cg = LanClientGame()
    cg.view = my_seat
    ui = {"running": True, "job": None, "banner": None, "mx": -999, "my": -999}

    # ---------- 顶栏 ----------
    head = tk.Frame(win, bg=C["panel"], height=50)
    head.pack(fill=tk.X)
    head.pack_propagate(False)
    tk.Label(head, text="🌐", font=("Segoe UI Emoji", 15), bg=C["panel"],
             fg="#7cf3ff").pack(side=tk.LEFT, padx=(14, 6))
    tk.Label(head, text=f"{APP_TITLE} · 联机", font=(UI_FONT, 14, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    hud = tk.StringVar()
    tk.Label(head, textvariable=hud, font=("Consolas", 10, "bold"), bg=C["panel"],
             fg=C["gold"]).pack(side=tk.RIGHT, padx=12)

    foot = tk.Frame(win, bg=C["panel"], height=24)
    foot.pack(fill=tk.X, side=tk.BOTTOM)
    foot.pack_propagate(False)
    tk.Label(foot, text="点上面卡片切到队友家 → 侧栏 🤝 送金币 / 送闪电 / 帮修门 · 回自己房间：点格子造/升 · 右键拆 · 点床躺/起床",
             font=(UI_FONT, 8), bg=C["panel"], fg=C["dim"]).pack(side=tk.LEFT, padx=12)

    body = tk.Frame(win, bg=C["bg"])
    body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 2))
    nbor = tk.Frame(win, bg=C["bg"])
    nbor.pack(fill=tk.X, padx=10, pady=(6, 0), before=body)
    ncv = tk.Canvas(nbor, height=84, bg=C["bg"], highlightthickness=0)
    ncv.pack(fill=tk.X)

    cv = tk.Canvas(body, width=ROOM_W, height=ROOM_H, bg=C["wall_dark"],
                   highlightthickness=0)
    cv.pack(side=tk.LEFT)

    side = tk.Frame(body, bg=C["panel"], width=230)
    side.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
    side.pack_propagate(False)

    msg_var = tk.StringVar(value="连上房主了，等画面…")
    tk.Label(side, textvariable=msg_var, font=(UI_FONT, 9), bg=C["panel"], fg="#9fb0cc",
             wraplength=205, justify="left").pack(anchor="w", padx=12, pady=(6, 2))
    me_var = tk.StringVar()
    tk.Label(side, textvariable=me_var, font=(UI_FONT, 9), bg=C["panel"], fg=C["text"],
             wraplength=205, justify="left").pack(anchor="w", padx=12, pady=(2, 6))

    btn_vars = {}
    btn_widgets = {}
    kind_btns = {}
    ui["kind"] = "gun"

    def do_act(name):
        link.send({"op": "act", "act": name})

    def do_pick(k):
        ui["kind"] = k
        do_act(f"pick:{k}")
        _spec = FURN[k]
        _bolt = _spec.get("bolt", 0)
        msg_var.set(f"当前要摆：{BUILD_ICON[k]} {_spec['name']}"
                    + (f"（耗⚡{_bolt}）" if _bolt else f"（{_spec['cost']} 金）")
                    + " —— 点屋里空格子摆放")

    def do_help(act):
        """切到队友家（房主或别的客人）后：花自己的金币/闪电去帮 TA"""
        if cg.snap is None:
            return
        target = cg.view
        if target is None or target == my_seat:
            msg_var.set("先点上面一张队友卡，切过去再点 🤝 帮忙按钮")
            return
        link.send({"op": "help", "target": int(target), "act": act})

    # 和房主同一套建造面板：六种设施都能造（点格子摆放 / 点已有设施升级 / 右键拆）
    # 侧栏窄，六种排成 2 列 × 3 行
    pal = tk.Frame(side, bg=C["panel"])
    pal.pack(fill=tk.X, padx=12, pady=(0, 1))
    pal.columnconfigure(0, weight=1)
    pal.columnconfigure(1, weight=1)
    for i, k in enumerate(("gun", "bomb", "spike", "bolt", "game", "mine")):
        _spec = FURN[k]
        _bolt = _spec.get("bolt", 0)
        _txt = (f"{BUILD_ICON[k]} {_spec['name']} "
                + (f"{_spec['cost']}" if _spec["cost"] else "")
                + (f" ⚡{_bolt}" if _bolt else "")).strip()
        kb = tk.Button(pal, text=_txt, command=lambda kk=k: do_pick(kk),
                       bg=C["card"], fg=C["text"], activebackground=C["hover"],
                       activeforeground=C["text"], relief="flat", bd=0,
                       font=(UI_FONT, 8), cursor="hand2",
                       padx=4, pady=2, disabledforeground="#5a6478")
        kb.grid(row=i // 2, column=i % 2, sticky="ew",
                padx=(0, 1) if i % 2 == 0 else (1, 0), pady=1)
        kind_btns[k] = kb
        btn_widgets["kind:" + k] = kb

    for key in ("door", "bed"):
        v = tk.StringVar(value=" ")
        btn_vars[key] = v
        b = tk.Button(side, textvariable=v, command=lambda kk=key: do_act(kk),
                      bg=C["card"], fg=C["text"], activebackground=C["hover"],
                      activeforeground=C["text"], relief="flat", bd=0,
                      font=(UI_FONT, 10), cursor="hand2", anchor="w",
                      padx=10, pady=2, disabledforeground="#5a6478")
        b.pack(fill=tk.X, padx=12, pady=1)
        btn_widgets[key] = b

    # 科研：三个小按钮一行（和房主同一棵科技树、同样的点数规则）
    trow = tk.Frame(side, bg=C["panel"])
    trow.pack(fill=tk.X, padx=12, pady=(3, 0))
    tech_vars = {}
    for key in ("rate", "gold", "door"):
        tv = tk.StringVar(value=" ")
        tech_vars[key] = tv
        tb = tk.Button(trow, textvariable=tv, command=lambda kk=key: do_act(f"tech:{kk}"),
                       bg="#123a4a", fg=C["text"], activebackground=C["hover"],
                       activeforeground=C["text"], relief="flat", bd=0,
                       font=(UI_FONT, 8), cursor="hand2",
                       disabledforeground="#5a6478")
        tb.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
        btn_widgets["tech:" + key] = tb

    v = tk.StringVar(value="🤖 AI 托管：关")
    btn_vars["auto"] = v
    b = tk.Button(side, textvariable=v, command=lambda: do_act("auto"),
                  bg="#3a2440", fg=C["text"], activebackground=C["hover"],
                  activeforeground=C["text"], relief="flat", bd=0,
                  font=(UI_FONT, 10), cursor="hand2", anchor="w",
                  padx=10, pady=2, disabledforeground="#5a6478")
    b.pack(fill=tk.X, padx=12, pady=(3, 1))
    btn_widgets["auto"] = b

    # 🤝 帮忙：切到队友家时可按，花的是自己的钱
    help_row = tk.Frame(side, bg=C["panel"])
    help_row.pack(fill=tk.X, padx=12, pady=(3, 0))
    help_btns = []
    for _htxt, _hact in (("💰送50金", "coins:50"), ("⚡送2电", "bolt:2"),
                         ("🔑帮修门", "door")):
        hb = tk.Button(help_row, text=_htxt, command=lambda a=_hact: do_help(a),
                       bg="#2a3a1c", fg=C["text"], activebackground=C["hover"],
                       activeforeground=C["text"], relief="flat", bd=0,
                       font=(UI_FONT, 8), cursor="hand2",
                       disabledforeground="#5a6478", state=tk.DISABLED)
        hb.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
        help_btns.append(hb)

    tk.Label(side, text="左键点格子造/升 · 右键拆 · 点床躺/起 · 切队友卡后 🤝 可送金/送电/帮修门",
             font=(UI_FONT, 8), bg=C["panel"], fg="#6f8099",
             wraplength=205, justify="left").pack(anchor="w", padx=12, pady=(4, 0))

    # ---------- 交互 ----------
    def on_card_click(e):
        w = max(1, ncv.winfo_width())
        cg.view = min(3, int(e.x / (w / 4.0)))

    def on_cv_click(e, right=False):
        if cg.view != my_seat:
            if not right:
                msg_var.set("这是别人家，看归看；想帮忙就点右侧 🤝（送金币 / 送闪电 / 帮修门）")
            return
        do_act(f"{'rclick' if right else 'click'}:{int(e.x)}:{int(e.y)}")

    ncv.bind("<Button-1>", on_card_click)
    ncv.configure(cursor="hand2")
    cv.bind("<Button-1>", lambda e: on_cv_click(e))
    cv.bind("<Button-3>", lambda e: on_cv_click(e, True))
    cv.configure(cursor="hand2")

    # ---------- 状态刷新 ----------
    def refresh():
        snap = cg.snap
        if not snap:
            return
        rooms = snap.get("rooms") or []
        own_idx = my_seat - 1
        own = rooms[own_idx] if 0 <= own_idx < len(rooms) else None
        if own is None:
            return
        host = snap.get("host", {})
        alive_n = sum(1 for r in rooms if r.get("alive")) + (1 if host.get("alive") else 0)
        ph = snap.get("phase", "prep")
        if ph == "prep":
            phase_txt = f"准备{int(snap.get('timer', 0))}s"
        elif ph == "fight":
            phase_txt = "鬼来了"
        else:
            phase_txt = "已结束"
        tech = own.get("tech") or {"points": 0, "levels": {}}
        tl = tech.get("levels") or {}
        fac = cg.ai[own_idx].get("furn_dict") or {}
        cnt = {}
        for b in fac.values():
            cnt.setdefault(b["kind"], []).append(b["lv"])
        parts = []
        for k in ("gun", "bomb", "spike", "bolt", "game", "mine"):
            lvs = cnt.get(k) or []
            if not lvs:
                continue
            lo_, hi_ = min(lvs), max(lvs)
            parts.append(f"{BUILD_ICON[k]}{len(lvs)}"
                         + (f"(Lv{lo_})" if lo_ == hi_ else f"(Lv{lo_}-{hi_})"))
        fac_txt = " ".join(parts) if parts else "还没摆设施"
        hud.set(f"第{snap.get('night', 0)}夜 {phase_txt} · 存活{alive_n}/4 · "
                f"金{own['coins']} · 电{own.get('lightning', 0.0):.0f} · "
                f"床Lv{own['bed_lv']} · 门Lv{own['door_lv']}")
        me_var.set(f"你：{my_name}（{my_seat} 号房）{'😴' if own.get('sleeping', True) else '🏃'}\n"
                   f"💰{own['coins']} · 产金 {own.get('income', 0):.1f}/s · "
                   f"⚡{own.get('lightning', 0):.1f}(+{own.get('bolt_rate', 0):.2f}/s)\n"
                   f"🛏 Lv{own['bed_lv']} {int(own['bed_hp'])}/{int(own.get('bed_max', 1))} · "
                   f"🔑 Lv{own['door_lv']} {int(own['door_hp'])}/{int(own.get('door_max', 1))}\n"
                   f"设施：{fac_txt} · 科技点 {tech.get('points', 0)}")

        lv = own["bed_lv"]
        if lv >= MAX_BED_LV:
            btn_vars["bed"].set(f"🛏 床已满级 Lv{MAX_BED_LV}")
        else:
            bb = BED_LV_COST.get(lv, 0)
            btn_vars["bed"].set(f"🛏 升床 →Lv{lv + 1}  "
                                f"{int(BED_UP_COST * BED_UP_COST_MULT ** (lv - 1))}"
                                + (f" +⚡{bb}" if bb else ""))
        dlv = own["door_lv"]
        dm = own.get("door_max") or DormGame.ai_door_max(own)
        if own["door_hp"] <= 0:
            btn_vars["door"].set(f"🔑 重建门  {DOOR_REBUILD_COST}")
        elif own["door_hp"] < dm - 0.5:
            btn_vars["door"].set(f"🔑 修门 +32%  {int(DOOR_REPAIR_COST * dlv)}")
        elif dlv >= MAX_DOOR_LV:
            btn_vars["door"].set(f"🔑 门已满级 Lv{MAX_DOOR_LV}")
        else:
            db = DOOR_LV_COST.get(dlv, 0)
            btn_vars["door"].set(f"🔑 升门 →Lv{dlv + 1}  "
                                 f"{int(DOOR_UP_COST * DOOR_UP_COST_MULT ** (dlv - 1))}"
                                 + (f" +⚡{db}" if db else ""))
        tech_vars["rate"].set(f"攻速+{int(round(10 * tl.get('rate', 0)))}%")
        tech_vars["gold"].set(f"金币+{int(round(12 * tl.get('gold', 0)))}%")
        tech_vars["door"].set(f"门血+{int(round(15 * tl.get('door', 0)))}%")
        btn_vars["auto"].set("🤖 AI 托管：" + ("开" if own.get("auto") else "关"))

        # 当前选中的建造种类高亮
        for k, kb in kind_btns.items():
            want_bg = "#1e4d8c" if k == ui.get("kind") else C["card"]
            if str(kb.cget("bg")) != want_bg:
                kb.configure(bg=want_bg)

        can = bool(own.get("alive")) and ph != "over"
        want = tk.NORMAL if can else tk.DISABLED
        for b in btn_widgets.values():
            if str(b.cget("state")) != want:
                b.configure(state=want)
        # 🤝 帮忙按钮：切到「活着的联机队友家」时可按（看 AI 邻居 / 自己家时禁用）
        tv = cg.view
        can_help = can and tv != my_seat
        if can_help:
            if tv == 0:
                can_help = bool(host.get("alive", True))
            else:
                tr = rooms[tv - 1] if 0 <= tv - 1 < len(rooms) else None
                can_help = bool(tr and tr.get("alive") and tr.get("human"))
        hwant = tk.NORMAL if can_help else tk.DISABLED
        for hb in help_btns:
            if str(hb.cget("state")) != hwant:
                hb.configure(state=hwant)

    # ---------- 帧循环 ----------
    DT = 0.033

    def tick():
        if not ui["running"]:
            return
        try:
            if not win.winfo_exists():
                ui["running"] = False
                return
        except Exception:
            ui["running"] = False
            return
        cg.t += DT
        for msg in link.poll():
            op = msg.get("op")
            if op == "state":
                prev = cg.snap
                cg.feed(msg.get("s") or {})
                if prev is None:
                    ui["banner"] = {"title": f"第 {cg.night} 夜",
                                    "sub": f"{my_name}，你是 {my_seat} 号房",
                                    "kind": "wave", "life": 2.0}
                elif cg.night != prev.get("night"):
                    ui["banner"] = {"title": f"第 {cg.night} 夜",
                                    "sub": "鬼换了目标，守好自己家",
                                    "kind": "wave", "life": 1.6}
                elif prev.get("phase") != cg.phase and cg.phase == "over":
                    ui["banner"] = {"title": "全 队 沦 陷", "sub": "等房主开下一局",
                                    "kind": "door_break", "life": 2.2}
            elif op == "toast":
                msg_var.set(msg.get("text", ""))
            elif op == "deny":
                msg_var.set(msg.get("msg") or "被房主拒绝了")
            elif op == "__closed__":
                msg_var.set("和房主的连接断了（房主可能关了窗口）")
        if ui["banner"]:
            ui["banner"]["life"] -= DT
        _draw_client_scene(cv, cg, ui, my_seat)
        draw_lan_cards(ncv, cg, ncv.winfo_width() or ROOM_W, my_seat)
        refresh()
        ui["job"] = win.after(33, tick)

    def on_close():
        ui["running"] = False
        try:
            if ui["job"]:
                win.after_cancel(ui["job"])
        except Exception:
            pass
        try:
            link.close()
        except Exception:
            pass

    win.bind("<Destroy>", lambda e: on_close() if e.widget is win else None)

    try:
        win.update_idletasks()
        win.geometry(f"{ROOM_W + 262}x{win.winfo_reqheight() + 4}")
    except Exception:
        pass

    tick()
    return win


if __name__ == "__main__":
    _root = tk.Tk()
    _root.withdraw()

    class _Fake:
        root = _root

    _w = open_dorm(_Fake())
    _root.mainloop()


# ======================================================================
# 植物大战僵尸（原 pvz.py，重写版：10 植物 / 8 僵尸 / 8 关 + 无尽）
# ======================================================================
import tkinter.font as tkfont

try:
    from main_os import Theme
except ImportError:                      # 单独跑时用同一套配色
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

# ---------------- 节奏参数（1 tick = TICK_MS 毫秒） ----------------
TICK_MS = 50
SUN_INTERVAL = 130          # 天上每 6.5 秒掉一朵阳光
WAVE_INTERVAL = 340         # 两波之间约 17 秒
EAT_TICKS = 8               # 僵尸每 0.4 秒咬一口
SHOOT_INTERVAL = 40         # 射手每 2 秒一发
CHERRY_FUSE = 30            # 樱桃 / 辣椒 1.5 秒后生效
PEA_SPEED = 7
SLOW_TICKS = 300            # 寒冰减速 15 秒
POTATO_ARM = 100            # 土豆雷埋 5 秒才能炸
CHOMP_CHEW = 240            # 大嘴花嚼 12 秒
SPIKE_TICK = 20             # 地刺每 1 秒结算一次

PLANTS = {
    "sunflower": {"name": "向日葵", "icon": "🌻", "cost": 50, "hp": 30, "cd": 200,
                  "kind": "sun", "every": 150, "amount": 25,
                  "color": "#FFD700", "desc": "定时产阳光"},
    "peashooter": {"name": "豌豆射手", "icon": "🌱", "cost": 100, "hp": 40, "cd": 200,
                   "kind": "shoot", "peas": 1, "damage": 25, "interval": 40,
                   "color": "#2ECC71", "desc": "向前发射豌豆"},
    "wall": {"name": "坚果墙", "icon": "🥜", "cost": 75, "hp": 320, "cd": 420,
             "kind": "wall", "color": "#D2A679", "desc": "血厚，替后排挡伤害"},
    "repeater": {"name": "双发射手", "icon": "🌿", "cost": 200, "hp": 40, "cd": 260,
                 "kind": "shoot", "peas": 2, "damage": 25, "interval": 40,
                 "color": "#27AE60", "desc": "一次打两发"},
    "ice": {"name": "寒冰射手", "icon": "❄️", "cost": 175, "hp": 40, "cd": 280,
            "kind": "shoot", "peas": 1, "damage": 18, "interval": 44, "ice": True,
            "color": "#66D9FF", "desc": "豌豆附带减速"},
    "potato": {"name": "土豆雷", "icon": "🥔", "cost": 25, "hp": 1, "cd": 500,
               "kind": "mine", "arm": POTATO_ARM,
               "color": "#C49A6C", "desc": "埋 5 秒，踩上就炸"},
    "chomper": {"name": "大嘴花", "icon": "🌺", "cost": 150, "hp": 40, "cd": 420,
                "kind": "chomp", "chew": CHOMP_CHEW,
                "color": "#E67E22", "desc": "一口吞一只，再嚼 12 秒"},
    "spike": {"name": "地刺", "icon": "🪴", "cost": 100, "hp": 1, "cd": 320,
              "kind": "spike", "damage": 12,
              "color": "#8E9BAE", "desc": "僵尸踩过持续掉血"},
    "cherry": {"name": "樱桃炸弹", "icon": "🍒", "cost": 200, "hp": 1, "cd": 700,
               "kind": "boom", "fuse": CHERRY_FUSE, "radius": 1.45,
               "color": "#E74C3C", "desc": "1.5 秒后炸一圈"},
    "jalapeno": {"name": "火爆辣椒", "icon": "🌶️", "cost": 150, "hp": 1, "cd": 700,
                 "kind": "rowboom", "fuse": CHERRY_FUSE,
                 "color": "#C0392B", "desc": "烧掉整行僵尸"},
}
PLANT_ORDER = ("sunflower", "peashooter", "wall", "repeater", "ice",
               "potato", "chomper", "spike", "cherry", "jalapeno")

ZOMBIES = {
    "normal": {"name": "普通僵尸", "icon": "🧟", "hp": 100, "speed": 1.5, "damage": 12},
    "flag": {"name": "旗帜僵尸", "icon": "🚩", "hp": 110, "speed": 1.7, "damage": 12},
    "cone": {"name": "路障僵尸", "icon": "🚧", "hp": 250, "speed": 1.4, "damage": 14},
    "fast": {"name": "快速僵尸", "icon": "🏃", "hp": 80, "speed": 2.8, "damage": 10},
    "pole": {"name": "撑杆跳僵尸", "icon": "🤾", "hp": 120, "speed": 2.6,
             "damage": 12, "jump": True},
    "bucket": {"name": "铁桶僵尸", "icon": "🪣", "hp": 340, "speed": 1.2, "damage": 18},
    "door": {"name": "铁门僵尸", "icon": "🚪", "hp": 480, "speed": 1.0, "damage": 20},
    "paper": {"name": "报纸僵尸", "icon": "📰", "hp": 160, "speed": 1.1,
              "damage": 16, "rage": True},
}

# 每关解锁新植物 / 新僵尸，8 关之后进无尽
LEVELS = [
    {"waves": [1], "hp": 1.0, "speed": 0.9, "types": ["normal"],
     "plants": ["peashooter"], "sun": 100},
    {"waves": [2, 2], "hp": 1.0, "speed": 1.0, "types": ["normal"],
     "plants": ["peashooter", "sunflower"], "sun": 150},
    {"waves": [2, 3, 3], "hp": 1.0, "speed": 1.0, "types": ["normal", "cone"],
     "plants": ["peashooter", "sunflower", "wall"], "sun": 175},
    {"waves": [3, 3, 4], "hp": 1.05, "speed": 1.0,
     "types": ["normal", "cone", "flag"],
     "plants": ["peashooter", "sunflower", "wall", "repeater"], "sun": 200},
    {"waves": [3, 4, 4], "hp": 1.1, "speed": 1.05,
     "types": ["normal", "cone", "fast"],
     "plants": ["peashooter", "sunflower", "wall", "repeater", "ice"], "sun": 200},
    {"waves": [3, 4, 4], "hp": 1.1, "speed": 1.0,
     "types": ["cone", "fast", "flag"],
     "plants": ["peashooter", "sunflower", "wall", "repeater", "ice", "potato"],
     "sun": 250},
    {"waves": [4, 4, 5], "hp": 1.2, "speed": 1.08,
     "types": ["cone", "bucket", "pole", "flag"],
     "plants": ["peashooter", "sunflower", "wall", "repeater", "ice", "potato",
                "chomper", "spike"], "sun": 275},
    {"waves": [5, 5, 6], "hp": 1.25, "speed": 1.12,
     "types": ["cone", "bucket", "door", "paper", "pole"],
     "plants": list(PLANT_ORDER), "sun": 300},
]


# Tk 8.6 的 Canvas 文字只能把 emoji 画成黑白轮廓，这里用 Pillow 先渲染成彩色小图
_PVZ_SPRITES = {}


def _pvz_sprite(emoji, px):
    key = (emoji, int(px))
    if key in _PVZ_SPRITES:
        return _PVZ_SPRITES[key]
    img = None
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageTk
        size = max(10, int(px))
        font = ImageFont.truetype(r"C:\Windows\Fonts\seguiemj.ttf", size)
        sheet = Image.new("RGBA", (size * 3, size * 3), (0, 0, 0, 0))
        ImageDraw.Draw(sheet).text((size // 2, size // 2), emoji,
                                   font=font, embedded_color=True)
        box = sheet.getbbox()
        if box:
            img = ImageTk.PhotoImage(sheet.crop((max(0, box[0] - 1), max(0, box[1] - 1),
                                                 box[2] + 1, box[3] + 1)))
    except Exception:
        img = None
    _PVZ_SPRITES[key] = img
    return img


class PlantVsZombieGame:
    COLS, ROWS = 9, 5

    def __init__(self, main_app, parent):
        self.main_app = main_app
        self.parent = parent

        self.running = True
        self.afters = set()
        self.tick = 0
        self.round_on = False
        self.level_index = 0
        self._ending = False

        self.sun = 0
        self.sun_timer = 0
        self.wave_queue = []
        self.wave_done = 0
        self.waves_total = 0
        self.wave_timer = 110
        self._next_row = 0

        self.plants = []
        self.zombies = []
        self.suns = []
        self.projectiles = []
        self.mowers = []
        self.cooldowns = {}
        self.cards = {}

        self.drag = {"on": False, "plant": None, "ghost": None}
        self.shovel = False
        self._status_after = None

        # 跟着界面缩放走：窗口、棋盘、卡片、状态条一起放大
        try:
            z = float(main_app.zoom())
        except Exception:
            z = 1.0
        self.S = max(1.0, min(1.3, z))
        self.CELL_W = int(80 * self.S)
        self.CELL_H = int(90 * self.S)
        self.OFF_X = int(100 * self.S)
        self.OFF_Y = int(50 * self.S)
        self.C_W = int(900 * self.S)
        # 底部留一点草地边，不然第五行贴着状态栏像被切了
        self.C_H = self.OFF_Y + self.ROWS * self.CELL_H + int(20 * self.S)

        self.win = main_app.register_window(tk.Toplevel(parent))
        self.win.title("🌻 植物大战僵尸")
        self.win.configure(bg=Theme.BG_MAIN)
        self.win.resizable(False, False)

        self.sun_var = tk.StringVar(value="☀️ 0")
        self.info_var = tk.StringVar(value="第 1 关")
        self.status_var = tk.StringVar(value="拖动卡片到草坪上种植")

        self._build_ui()
        self._start_level(0)
        self._loop()

    # ====================== 基础 ======================
    def _sprite(self, emoji, px):
        return _pvz_sprite(emoji, px)

    def _later(self, ms, fn):
        if not self.running:
            return None

        def run():
            self.afters.discard(aid)
            if self.running:
                fn()

        try:
            aid = self.win.after(ms, run)
            self.afters.add(aid)
            return aid
        except Exception:
            return None

    def close(self):
        self.running = False
        for aid in list(self.afters):
            try:
                self.win.after_cancel(aid)
            except Exception:
                pass
        self.afters.clear()
        handler = getattr(self.win, "_on_close", None)
        try:
            if callable(handler):
                handler()
            else:
                self.win.destroy()
        except Exception:
            pass

    # ====================== 界面 ======================
    def _build_ui(self):
        try:
            card_h = (tkfont.Font(font=("Segoe UI Emoji", 15)).metrics("linespace")
                      + 2 * tkfont.Font(font=(UI_FONT, 7)).metrics("linespace") + 14)
            bar_h = tkfont.Font(font=(UI_FONT, 9)).metrics("linespace") + 16
        except Exception:
            card_h, bar_h = 78, 28
        top_h = max(int(78 * self.S), card_h + 18)

        top = tk.Frame(self.win, bg=Theme.BG_PANEL, height=top_h)
        top.pack(fill=tk.X)
        top.pack_propagate(False)

        left = tk.Frame(top, bg=Theme.BG_PANEL)
        left.pack(side=tk.LEFT, padx=(14, 6), pady=8)
        tk.Label(left, textvariable=self.sun_var, font=(UI_FONT, 15, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.GOLD).pack(anchor="w")
        tk.Label(left, textvariable=self.info_var, font=(UI_FONT, 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(anchor="w")

        self.shovel_btn = tk.Button(top, text="🧹 铲子", font=(UI_FONT, 9),
                                    bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0,
                                    relief=tk.FLAT, cursor="hand2",
                                    activebackground=Theme.BTN_DANGER,
                                    command=self._toggle_shovel)
        self.shovel_btn.pack(side=tk.RIGHT, padx=(6, 12))

        self.card_row = tk.Frame(top, bg=Theme.BG_PANEL)
        self.card_row.pack(side=tk.LEFT, padx=4, pady=6)

        self.canvas = tk.Canvas(self.win, width=self.C_W, height=self.C_H,
                                bg="#4CAF50", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        try:
            self.win.geometry(f"{self.C_W}x{top_h + self.C_H + bar_h}")
        except Exception:
            pass

        bar = tk.Frame(self.win, bg=Theme.BG_CARD, height=bar_h)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)
        tk.Label(bar, textvariable=self.status_var, font=(UI_FONT, 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.LEFT, padx=12)
        tk.Label(bar, text="拖卡片种植 · 点阳光收 · 铲子铲植物 · 僵尸进房会触发割草机",
                 font=(UI_FONT, 9), bg=Theme.BG_CARD,
                 fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=12)

    def _toggle_shovel(self):
        self.shovel = not self.shovel
        try:
            self.shovel_btn.configure(bg=Theme.BTN_DANGER if self.shovel else Theme.BG_CARD)
        except Exception:
            pass
        self._status("点一下植物就铲掉（不退阳光）" if self.shovel else "拖动卡片到草坪上种植")

    def _status(self, text, hold_ms=1600):
        self.status_var.set(text)
        if self._status_after is not None:
            try:
                self.win.after_cancel(self._status_after)
            except Exception:
                pass
        token = object()
        self._status_token = token

        def restore():
            if getattr(self, "_status_token", None) is token and self.round_on:
                self.status_var.set("拖动卡片到草坪上种植")
        try:
            self._status_after = self.win.after(hold_ms, restore)
        except Exception:
            pass

    # ====================== 卡片 ======================
    def _unlocked_plants(self):
        if self.level_index < len(LEVELS):
            return list(LEVELS[self.level_index]["plants"])
        return list(PLANT_ORDER)

    def _refresh_cards(self):
        for w in self.card_row.winfo_children():
            w.destroy()
        self.cards = {}
        for key in self._unlocked_plants():
            self.cards[key] = self._make_card(self.card_row, key)
        self._refresh_card_states()

    def _make_card(self, parent, key):
        spec = PLANTS[key]
        frame = tk.Frame(parent, bg=Theme.BG_CARD, cursor="hand2",
                         highlightthickness=2, highlightbackground=spec["color"])
        frame.pack(side=tk.LEFT, padx=3)

        icon_img = self._sprite(spec["icon"], 26)
        if icon_img is not None:
            icon = tk.Label(frame, image=icon_img, bg=Theme.BG_CARD, cursor="hand2")
        else:
            icon = tk.Label(frame, text=spec["icon"], font=("Segoe UI Emoji", 15),
                            bg=Theme.BG_CARD, fg=Theme.TEXT, cursor="hand2")
        icon.pack(padx=(6, 6), pady=(4, 0))
        name = tk.Label(frame, text=spec["name"], font=(UI_FONT, 7),
                        bg=Theme.BG_CARD, fg=Theme.TEXT, cursor="hand2")
        name.pack()
        price = tk.Label(frame, text=f"{spec['cost']}☀️", font=(UI_FONT, 7),
                         bg=Theme.BG_CARD, fg=Theme.GOLD, cursor="hand2")
        price.pack(pady=(0, 4))

        for wg in (frame, icon, name, price):
            wg.bind("<ButtonPress-1>", lambda e, k=key: self._drag_start(e, k))
            wg.bind("<B1-Motion>", self._drag_move)
            wg.bind("<ButtonRelease-1>", self._drag_end)

        return {"frame": frame, "icon": icon, "name": name, "price": price}

    def _refresh_card_states(self):
        if not getattr(self, "cards", None):
            return
        for key, card in self.cards.items():
            spec = PLANTS[key]
            left = self.cooldowns.get(key, 0) - self.tick
            can = left <= 0 and self.sun >= spec["cost"]
            bg = Theme.BG_CARD if can else "#232336"
            try:
                card["frame"].configure(bg=bg,
                                        highlightbackground=spec["color"] if can else "#2b2b44")
                card["icon"].configure(bg=bg, fg=Theme.TEXT if can else "#6b6b85")
                card["name"].configure(bg=bg, fg=Theme.TEXT if can else "#6b6b85")
                if left > 0:
                    card["price"].configure(text=f"冷却{max(1, int(left * TICK_MS / 1000) + 1)}s",
                                            bg=bg, fg="#6b6b85")
                else:
                    card["price"].configure(text=f"{spec['cost']}☀️", bg=bg,
                                            fg=Theme.GOLD if can else "#6b6b85")
            except Exception:
                pass

    # ====================== 拖拽 / 点击 ======================
    def _to_canvas(self, event):
        return (event.x_root - self.canvas.winfo_rootx(),
                event.y_root - self.canvas.winfo_rooty())

    def _drag_start(self, event, key):
        if not self.round_on or key not in self._unlocked_plants():
            return
        if self.cooldowns.get(key, 0) > self.tick:
            self._status("这张卡还在冷却")
            return
        self.drag["on"] = True
        self.drag["plant"] = key
        x, y = self._to_canvas(event)
        self._clear_ghost()
        ghost_img = self._sprite(PLANTS[key]["icon"], 30 * self.S)
        if ghost_img is not None:
            self.drag["ghost"] = self.canvas.create_image(x, y, image=ghost_img,
                                                          tags=("ghost",))
        else:
            self.drag["ghost"] = self.canvas.create_text(
                x, y, text=PLANTS[key]["icon"],
                font=("Segoe UI Emoji", -int(28 * self.S)), tags=("ghost",))

    def _drag_move(self, event):
        if not self.drag["on"] or self.drag["ghost"] is None:
            return
        x, y = self._to_canvas(event)
        try:
            self.canvas.coords(self.drag["ghost"], x, y)
        except Exception:
            pass

    def _drag_end(self, event):
        if not self.drag["on"]:
            return
        key = self.drag["plant"]
        self.drag["on"] = False
        self.drag["plant"] = None
        self._clear_ghost()
        if key is None:
            return
        x, y = self._to_canvas(event)
        rc = self._cell_at(x, y)
        if rc is None:
            return
        self._plant(rc[0], rc[1], key)

    def _clear_ghost(self):
        try:
            self.canvas.delete(self.drag["ghost"])
        except Exception:
            pass
        self.drag["ghost"] = None

    def _cell_at(self, x, y):
        if x < self.OFF_X or y < self.OFF_Y:
            return None
        c = int((x - self.OFF_X) // self.CELL_W)
        r = int((y - self.OFF_Y) // self.CELL_H)
        if 0 <= r < self.ROWS and 0 <= c < self.COLS:
            return (r, c)
        return None

    def _on_canvas_click(self, event):
        if not self.round_on:
            return
        x, y = self._to_canvas(event)
        # 先看是不是点在阳光上，别把同一格的植物铲了
        try:
            for item in self.canvas.find_overlapping(x - 6, y - 6, x + 6, y + 6):
                if "sun_obj" in self.canvas.gettags(item):
                    return
        except Exception:
            pass
        rc = self._cell_at(x, y)
        if rc is None:
            return
        if self.shovel:
            for p in list(self.plants):
                if p["row"] == rc[0] and p["col"] == rc[1]:
                    self._remove_plant(p)
                    self._status(f"铲掉了 {PLANTS[p['type']]['name']}")
                    return
            self._status("这一格没有植物")

    # ====================== 种植 ======================
    def _cell_center(self, r, c):
        return (self.OFF_X + c * self.CELL_W + self.CELL_W / 2,
                self.OFF_Y + r * self.CELL_H + self.CELL_H / 2)

    def _row_y(self, r):
        return self.OFF_Y + r * self.CELL_H + self.CELL_H / 2

    def _plant_x(self, p):
        return self.OFF_X + p["col"] * self.CELL_W + self.CELL_W / 2

    def _plant(self, r, c, key):
        if not self.round_on:
            return False
        spec = PLANTS[key]
        if key not in self._unlocked_plants():
            self._status(f"{spec['name']}还没解锁")
            return False
        if self.cooldowns.get(key, 0) > self.tick:
            self._status(f"{spec['name']}还在冷却")
            return False
        if any(p["row"] == r and p["col"] == c for p in self.plants):
            self._status("这一格已经有植物了")
            return False
        if self.sun < spec["cost"]:
            self._status("阳光不够，先收阳光")
            return False

        self.sun -= spec["cost"]
        x, y = self._cell_center(r, c)
        img = self._sprite(spec["icon"], 32 * self.S)
        if img is not None:
            cid = self.canvas.create_image(x, y, image=img)
        else:
            cid = self.canvas.create_text(x, y, text=spec["icon"],
                                          font=("Segoe UI Emoji", -int(30 * self.S)))
        p = {"type": key, "row": r, "col": c, "cid": cid,
             "hp": spec["hp"], "max_hp": spec["hp"],
             "born": self.tick, "last": self.tick, "chew": 0,
             "arm": self.tick + int(spec.get("arm", 0))}
        self.plants.append(p)
        self.cooldowns[key] = self.tick + int(spec["cd"])
        self._refresh_card_states()
        self._update_hud()
        return True

    def _remove_plant(self, plant):
        if plant in self.plants:
            self.plants.remove(plant)
        try:
            self.canvas.delete(plant["cid"])
        except Exception:
            pass

    # ====================== 阳光 ======================
    def _drop_sun(self, x, y):
        r = 20 * self.S
        sid = self.canvas.create_oval(x - r, y - r, x + r, y + r,
                                      fill="#FFD700", outline="#FF8C00",
                                      width=2, tags=("sun_obj",))
        self.canvas.tag_bind(sid, "<Button-1>",
                             lambda e, s=sid: self._collect_sun(s))
        self.suns.append({"cid": sid, "born": self.tick})

    def _collect_sun(self, cid):
        if not self.round_on:
            return
        self.sun += 25
        self._update_hud()
        self._refresh_card_states()
        try:
            self.canvas.delete(cid)
        except Exception:
            pass
        self.suns = [s for s in self.suns if s["cid"] != cid]

    def _update_suns(self):
        self.sun_timer += 1
        if self.sun_timer >= SUN_INTERVAL:
            self.sun_timer = 0
            m = int(30 * self.S)
            x = random.randint(self.OFF_X + m, self.OFF_X + self.COLS * self.CELL_W - m)
            y = random.randint(self.OFF_Y + m, self.OFF_Y + self.ROWS * self.CELL_H - m)
            self._drop_sun(x, y)
        for s in list(self.suns):
            if self.tick - s["born"] >= 240:
                try:
                    self.canvas.delete(s["cid"])
                except Exception:
                    pass
                self.suns.remove(s)

    # ====================== 僵尸 ======================
    def _level_cfg(self):
        i = self.level_index
        if i < len(LEVELS):
            return dict(LEVELS[i])
        extra = i - len(LEVELS) + 1
        return {"waves": [5 + extra + min(k, 3) for k in range(5)],
                "hp": 1.35 + extra * 0.2,
                "speed": 1.15 + extra * 0.06,
                "types": ["cone", "bucket", "door", "paper", "pole", "fast"],
                "plants": list(PLANT_ORDER),
                "sun": 275 + min(extra, 4) * 25}

    def _spawn_wave(self, count, final=False):
        cfg = self._level_cfg()
        if final and self.waves_total >= 2:
            count += 1
            self._banner("一大波僵尸正在接近！")
        for i in range(count):
            kind = random.choice(cfg["types"])
            base = ZOMBIES[kind]
            r = self._next_row % self.ROWS
            self._next_row += 1
            y = self._row_y(r)
            x = self.C_W + int(20 * self.S) + i * int(random.randint(18, 52) * self.S)
            zimg = self._sprite(base["icon"], 40 * self.S)
            if zimg is not None:
                zid = self.canvas.create_image(x, y, image=zimg, tags=("zombie",))
            else:
                zid = self.canvas.create_text(x, y, text=base["icon"],
                                              font=("Segoe UI Emoji", -int(34 * self.S)),
                                              tags=("zombie",))
            bar = self.canvas.create_rectangle(x - 16 * self.S, y + 20 * self.S,
                                               x + 16 * self.S, y + 24 * self.S,
                                               fill="#e74c3c", outline="")
            self.zombies.append({
                "id": zid, "bar": bar, "row": r, "kind": kind,
                "hp": base["hp"] * cfg["hp"], "max_hp": base["hp"] * cfg["hp"],
                "damage": base["damage"], "speed": base["speed"] * cfg["speed"],
                "eat": 0, "slow_until": 0, "jumped": False, "raged": False,
            })

    def _banner(self, text):
        old = getattr(self, "_banner_cid", None)
        if old:
            self._safe_delete(old)
        cid = self.canvas.create_text(self.C_W // 2, self.C_H * 0.32, text=text,
                                      font=(UI_FONT, -int(30 * self.S), "bold"),
                                      fill="#fff2a8")
        self._banner_cid = cid
        self._later(2200, lambda: self._clear_banner(cid))

    def _clear_banner(self, cid):
        self._safe_delete(cid)
        if getattr(self, "_banner_cid", None) == cid:
            self._banner_cid = None

    def _zombie_x(self, z):
        coords = self.canvas.coords(z["id"])
        return coords[0] if coords else None

    def _eat_target(self, z, x):
        best = None
        for p in self.plants:
            if p["row"] != z["row"]:
                continue
            if PLANTS[p["type"]]["kind"] in ("mine", "spike", "boom", "rowboom"):
                continue
            px = self._plant_x(p)
            if 0 <= x - px <= int(46 * self.S):
                if best is None or px > self._plant_x(best):
                    best = p
        return best

    def _update_zombies(self):
        for z in list(self.zombies):
            x = self._zombie_x(z)
            if x is None:
                self.zombies.remove(z)
                continue
            y = self.canvas.coords(z["id"])[1]

            # 报纸僵尸：血过半就发飙
            if ZOMBIES[z["kind"]].get("rage") and not z["raged"] \
                    and z["hp"] <= z["max_hp"] * 0.5:
                z["raged"] = True
                z["speed"] *= 1.9
                z["damage"] += 6
                self._flash_text(x, y, "😡")

            target = self._eat_target(z, x)
            if target:
                # 撑杆跳僵尸：遇到第一株植物直接跳过去
                if ZOMBIES[z["kind"]].get("jump") and not z["jumped"]:
                    z["jumped"] = True
                    z["speed"] = max(1.2, z["speed"] * 0.4)
                    self.canvas.coords(z["id"], self._plant_x(target) - int(42 * self.S), y)
                    self.canvas.coords(z["bar"],
                                       self._plant_x(target) - int(58 * self.S), y + 20 * self.S,
                                       self._plant_x(target) - int(26 * self.S), y + 24 * self.S)
                    continue
                z["eat"] += 1
                if z["eat"] >= EAT_TICKS:
                    z["eat"] = 0
                    target["hp"] -= z["damage"]
                    self._flash_plant(target)
                    if target["hp"] <= 0:
                        self._remove_plant(target)
                continue

            z["eat"] = 0
            step = z["speed"]
            if self.tick < z.get("slow_until", 0):
                step *= 0.45
            self.canvas.move(z["id"], -step * self.S, 0)
            nx = self._zombie_x(z)
            if nx is None:
                continue
            self._move_bar(z, nx, y)

            if nx < self.OFF_X + int(4 * self.S):
                m = self._mower(z["row"])
                if m is not None and not m["used"]:
                    if not m["on"]:
                        m["on"] = True
                    continue
                if nx < self.OFF_X - int(14 * self.S):
                    self._game_over("🧟 僵尸进屋了！")
                    return

    def _move_bar(self, z, x, y):
        try:
            self.canvas.coords(z["bar"], x - 16 * self.S, y + 20 * self.S,
                               x + 16 * self.S, y + 24 * self.S)
        except Exception:
            pass

    def _update_bars(self):
        for z in list(self.zombies):
            coords = self.canvas.coords(z["id"])
            if not coords:
                continue
            x, y = coords[0], coords[1]
            ratio = max(0.0, min(1.0, z["hp"] / z["max_hp"]))
            w = 16 * self.S * ratio
            try:
                self.canvas.coords(z["bar"], x - 16 * self.S, y + 20 * self.S,
                                   x - 16 * self.S + 2 * w, y + 24 * self.S)
            except Exception:
                pass

    def _flash_plant(self, plant):
        try:
            self.canvas.itemconfig(plant["cid"], fill="#FF5252")
            self._later(120, lambda c=plant["cid"]: self._restore_color(c))
        except Exception:
            pass

    def _restore_color(self, cid):
        for p in self.plants:
            if p["cid"] == cid:
                try:
                    self.canvas.itemconfig(cid, fill="")
                except Exception:
                    pass

    def _flash_text(self, x, y, text, size=26, life=500):
        cid = self.canvas.create_text(x, y - int(30 * self.S), text=text,
                                      font=("Segoe UI Emoji", -int(size * self.S)))
        self._later(life, lambda: self._safe_delete(cid))

    def _kill_zombie(self, z):
        try:
            self.canvas.delete(z["id"])
            self.canvas.delete(z["bar"])
        except Exception:
            pass
        if z in self.zombies:
            self.zombies.remove(z)

    # ====================== 割草机 ======================
    def _make_mowers(self):
        self.mowers = []
        for r in range(self.ROWS):
            x = self.OFF_X - int(46 * self.S)
            y = self._row_y(r)
            mimg = self._sprite("🚜", 28 * self.S)
            if mimg is not None:
                cid = self.canvas.create_image(x, y, image=mimg)
            else:
                cid = self.canvas.create_text(x, y, text="🚜",
                                              font=("Segoe UI Emoji", -int(24 * self.S)))
            self.mowers.append({"row": r, "cid": cid, "x": x, "used": False, "on": False})

    def _mower(self, row):
        for m in self.mowers:
            if m["row"] == row:
                return m
        return None

    def _update_mowers(self):
        for m in self.mowers:
            if not m["on"]:
                continue
            m["x"] += 14 * self.S
            try:
                self.canvas.coords(m["cid"], m["x"], self._row_y(m["row"]))
            except Exception:
                pass
            for z in list(self.zombies):
                if z["row"] != m["row"]:
                    continue
                zx = self._zombie_x(z)
                if zx is not None and abs(zx - m["x"]) < 40 * self.S:
                    self._kill_zombie(z)
            if m["x"] > self.C_W + 20:
                m["on"] = False
                m["used"] = True
                try:
                    self.canvas.delete(m["cid"])
                except Exception:
                    pass

    # ====================== 植物行为 ======================
    def _zombie_ahead(self, plant):
        px = self._plant_x(plant)
        best = None
        for z in self.zombies:
            if z["row"] != plant["row"]:
                continue
            x = self._zombie_x(z)
            if x is None or x <= px or x > self.C_W - int(6 * self.S):
                continue
            if best is None or x < self._zombie_x(best):
                best = z
        return best

    def _update_plants(self):
        for p in list(self.plants):
            spec = PLANTS[p["type"]]
            kind = spec["kind"]

            if kind == "sun":
                if self.tick - p["last"] >= spec["every"]:
                    p["last"] = self.tick
                    x, y = self._cell_center(p["row"], p["col"])
                    self._drop_sun(x, y + 22 * self.S)

            elif kind == "shoot":
                if self._zombie_ahead(p) and self.tick - p["last"] >= spec["interval"]:
                    p["last"] = self.tick
                    self._shoot(p, spec)

            elif kind == "boom":
                if self.tick - p["born"] >= spec["fuse"]:
                    self._explode(p, spec.get("radius", 1.4))

            elif kind == "rowboom":
                if self.tick - p["born"] >= spec["fuse"]:
                    self._row_burn(p)

            elif kind == "mine":
                if self.tick >= p["arm"] and self._mine_target(p):
                    self._explode(p, 0.9)

            elif kind == "chomp":
                if p["chew"] and self.tick < p["chew"]:
                    continue
                target = self._chomp_target(p)
                if target:
                    self._kill_zombie(target)
                    p["chew"] = self.tick + spec["chew"]
                    x, y = self._cell_center(p["row"], p["col"])
                    self._flash_text(x, y - int(16 * self.S), "😋", 30, 700)
                    self._status("大嘴花吞掉了一只僵尸，正在咀嚼")

            elif kind == "spike":
                if self.tick % SPIKE_TICK == 0:
                    px = self._plant_x(p)
                    for z in list(self.zombies):
                        if z["row"] != p["row"]:
                            continue
                        zx = self._zombie_x(z)
                        if zx is not None and abs(zx - px) <= self.CELL_W / 2:
                            z["hp"] -= spec["damage"]
                            if z["hp"] <= 0:
                                self._kill_zombie(z)

    def _mine_target(self, p):
        px = self._plant_x(p)
        for z in self.zombies:
            if z["row"] != p["row"]:
                continue
            zx = self._zombie_x(z)
            if zx is not None and abs(zx - px) <= self.CELL_W * 0.6:
                return z
        return None

    def _chomp_target(self, p):
        px = self._plant_x(p)
        for z in self.zombies:
            if z["row"] != p["row"]:
                continue
            zx = self._zombie_x(z)
            if zx is not None and 0 < zx - px <= self.CELL_W * 1.1:
                return z
        return None

    def _shoot(self, plant, spec):
        x, y = self._cell_center(plant["row"], plant["col"])
        for i in range(int(spec.get("peas", 1))):
            if i == 0:
                self._spawn_pea(x, y, spec)
            else:
                self._later(220, lambda x=x, y=y, spec=spec: self._spawn_pea(x, y, spec))

    def _spawn_pea(self, x, y, spec):
        if not self.running or not self.round_on:
            return
        px = x + 26 * self.S
        pid = self.canvas.create_oval(px, y - 6 * self.S, px + 14 * self.S, y + 6 * self.S,
                                      fill="#7FE7FF" if spec.get("ice") else "#00FF3C",
                                      outline="#ffffff", width=1, tags=("pea",))
        self.projectiles.append({"id": pid, "spec": spec})

    def _explode(self, plant, radius):
        cx, cy = self._cell_center(plant["row"], plant["col"])
        r = self.CELL_W * radius
        boom = self._sprite("💥", 58 * self.S)
        if boom is not None:
            cid = self.canvas.create_image(cx, cy, image=boom)
        else:
            cid = self.canvas.create_text(cx, cy, text="💥",
                                          font=("Segoe UI Emoji", -int(54 * self.S)))
        self._later(400, lambda: self._safe_delete(cid))
        for z in list(self.zombies):
            zx = self._zombie_x(z)
            if zx is None:
                continue
            zy = self.canvas.coords(z["id"])[1]
            if abs(zx - cx) <= r and abs(zy - cy) <= self.CELL_H * radius:
                self._kill_zombie(z)
        self._remove_plant(plant)

    def _row_burn(self, plant):
        cy = self._row_y(plant["row"])
        cid = self.canvas.create_line(0, cy, self.C_W, cy, fill="#FF9800", width=10)
        self._later(500, lambda: self._safe_delete(cid))
        for z in list(self.zombies):
            if z["row"] == plant["row"]:
                self._kill_zombie(z)
        self._remove_plant(plant)

    def _safe_delete(self, cid):
        try:
            self.canvas.delete(cid)
        except Exception:
            pass

    # ====================== 豌豆 ======================
    def _update_projectiles(self):
        for pea in list(self.projectiles):
            coords = self.canvas.coords(pea["id"])
            if not coords:
                self.projectiles.remove(pea)
                continue
            self.canvas.move(pea["id"], PEA_SPEED * self.S, 0)
            pc = self.canvas.coords(pea["id"])
            if not pc:
                self.projectiles.remove(pea)
                continue
            if pc[0] > self.C_W + int(80 * self.S):
                self._safe_delete(pea["id"])
                self.projectiles.remove(pea)
                continue
            # 用豌豆右边缘去撞僵尸中心，之前用左边缘，视觉上"穿过去了才掉血"
            pea_x = pc[2]
            pea_y = (pc[1] + pc[3]) / 2
            for z in list(self.zombies):
                zc = self.canvas.coords(z["id"])
                if not zc:
                    continue
                if abs(zc[1] - pea_y) > self.CELL_H * 0.42:
                    continue
                if abs(zc[0] - pea_x) < int(24 * self.S):
                    spec = pea["spec"]
                    if spec.get("ice"):
                        z["slow_until"] = self.tick + SLOW_TICKS
                    z["hp"] -= spec["damage"]
                    self._safe_delete(pea["id"])
                    if pea in self.projectiles:
                        self.projectiles.remove(pea)
                    if z["hp"] <= 0:
                        self._kill_zombie(z)
                    break

    # ====================== 波次 / 关卡 ======================
    def _update_waves(self):
        if not self.round_on:
            return
        if self.wave_queue:
            self.wave_timer -= 1
            if self.wave_timer <= 0:
                count = self.wave_queue.pop(0)
                self.wave_done += 1
                self._spawn_wave(count, final=not self.wave_queue)
                self.wave_timer = WAVE_INTERVAL
        elif not self.zombies:
            self._level_clear()

    def _update_hud(self):
        lv = self.level_index
        name = f"第 {lv + 1} 关" if lv < len(LEVELS) else f"无尽 {lv - len(LEVELS) + 1}"
        self.sun_var.set(f"☀️ {self.sun}")
        self.info_var.set(f"{name} · 第 {min(self.wave_done, self.waves_total)}/"
                          f"{self.waves_total} 波 · 僵尸 {len(self.zombies)} · "
                          f"割草机 {sum(1 for m in self.mowers if not m['used'])}")

    def _start_level(self, idx):
        self.level_index = idx
        self.plants.clear()
        self.zombies.clear()
        self.suns.clear()
        self.projectiles.clear()
        self.cooldowns.clear()
        self.drag = {"on": False, "plant": None, "ghost": None}
        self.canvas.delete("all")

        cfg = self._level_cfg()
        self.sun = cfg.get("sun", 150)
        self.sun_timer = 0
        self.wave_queue = list(cfg["waves"])
        self.waves_total = len(self.wave_queue)
        self.wave_done = 0
        # 开局给一段布置时间：越靠后的关僵尸越多，准备时间也长一点
        self.wave_timer = 200 + min(idx, 6) * 25
        self._next_row = 0
        self._ending = False
        self.round_on = True

        self._draw_grid()
        self._make_mowers()
        self._refresh_cards()
        self._update_hud()
        self.status_var.set("拖动卡片到草坪上种植")
        lv = idx + 1
        self._banner(f"第 {lv} 关 · 准备迎战" if idx < len(LEVELS) else f"无尽第 {lv - len(LEVELS)} 关")

    def _draw_grid(self):
        for r in range(self.ROWS):
            for c in range(self.COLS):
                x1 = self.OFF_X + c * self.CELL_W
                y1 = self.OFF_Y + r * self.CELL_H
                fill = "#5CD65C" if (r + c) % 2 == 0 else "#4CAF50"
                self.canvas.create_rectangle(x1, y1, x1 + self.CELL_W, y1 + self.CELL_H,
                                             fill=fill, outline="#388E3C")

    def _game_over(self, reason):
        if self._ending:
            return
        self._ending = True
        self.round_on = False
        self._clear_ghost()
        messagebox.showerror("游戏结束", reason + "\n\n本关重新开始。", parent=self.win)
        self._start_level(self.level_index)

    def _level_clear(self):
        if self._ending:
            return
        self._ending = True
        self.round_on = False
        self._clear_ghost()
        lv = self.level_index
        if lv < len(LEVELS) - 1:
            title, msg = "🎉 过关！", f"第 {lv + 1} 关通过，进入第 {lv + 2} 关。"
        elif lv == len(LEVELS) - 1:
            title, msg = "🎉 通关！", "默认关卡全部通过，接下来是无尽模式。"
        else:
            title, msg = "🎉 又撑过一关！", "无尽模式继续，僵尸会越来越硬。"
        messagebox.showinfo(title, msg, parent=self.win)
        self._start_level(lv + 1)

    # ====================== 主循环 ======================
    def _loop(self):
        if not self.running:
            return
        self.tick += 1
        if self.round_on:
            self._update_waves()
            if self.round_on:
                self._update_suns()
                self._update_plants()
                self._update_zombies()
            if self.round_on:
                self._update_projectiles()
                self._update_mowers()
            if self.tick % 10 == 0:
                self._refresh_card_states()
            if self.tick % 5 == 0:
                self._update_bars()
                self._update_hud()
        if self.running:
            self._later(TICK_MS, self._loop)


def open_game(main_app, parent):
    """给 app_store 用：打开一局植物大战僵尸"""
    return PlantVsZombieGame(main_app, parent)
