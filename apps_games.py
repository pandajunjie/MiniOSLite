# -*- coding: utf-8 -*-
"""MiniOS 应用模块（apps_dorm.py + pvz.py 合并而来）。

原来是分开的多个文件，运行时都要一起用，合并成一个减少文件数；
各段前面保留了原文件名，方便对照。
"""

import math
import random
import tkinter as tk
from tkinter import messagebox




# ======================================================================
# 来自 apps_dorm.py
# ======================================================================
APP_TITLE = "猛鬼宿舍"

# ---------- 房间 ----------
ROOM_W, ROOM_H = 720, 420
BED_X, BED_Y = 96, 250
BED_W, BED_H = 124, 168
DOOR_X = ROOM_W - 44
DOOR_Y = 246
DOOR_HALF = 74
DOOR_HALF_W = 19              # 门板半宽
GHOST_STOP_X = DOOR_X - 46    # 鬼在门外站定的位置，离最右一列设施留出空隙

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

# 五种设施：三种打鬼，一种控场（电磁塔），一种产闪电（游戏机）
BUILD_ICON = {"gun": "🔫", "bomb": "💥", "spike": "🕸", "bolt": "⚡", "game": "🎮"}

FURN = {
    "gun":   {"name": "单体炮台", "cost": 80, "dmg": 13, "cd": 0.65, "range": 155,
              "hp": 130, "aoe": False, "color": "#00d4ff"},
    "bomb":  {"name": "范围炮台", "cost": 70, "dmg": 8, "cd": 0.9, "range": 115,
              "hp": 110, "aoe": True, "color": "#ffd700"},
    "spike": {"name": "减速陷阱", "cost": 50, "dmg": 3, "cd": 0.5, "range": 78,
              "hp": 90, "aoe": False, "slow": 0.55, "color": "#b06bff"},
    "bolt":  {"name": "电磁塔", "cost": 110, "dmg": 15, "cd": 1.15, "range": 150,
              "hp": 100, "aoe": False, "stun": 0.55, "color": "#ffe066"},
    "game":  {"name": "游戏机", "cost": 140, "dmg": 0, "cd": 1.0, "range": 0,
              "hp": 150, "gen": True, "color": "#8ef0c0"},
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


class DormGame:
    """纯逻辑，不 import tkinter"""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.reset()

    # ==================== 状态 ====================
    def reset(self):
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
        self.msg = "先点「躺下睡觉」攒金币，再给门和炮台升级。"

    @property
    def bed_max(self):
        return BED_HP * (1 + BED_HP_STEP * (self.bed_lv - 1))

    @property
    def income(self):
        return (BED_INCOME * (1 + BED_INCOME_STEP * (self.bed_lv - 1))
                * (SLEEP_MULT if self.sleeping else 1.0))

    @property
    def door_max(self):
        return DOOR_HP * (DOOR_HP_MULT ** (self.door_lv - 1))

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
        if self.phase == "over":
            return False, "已经结束了"
        if not (0 <= idx < len(SLOTS)):
            return False, "位子不对"
        if idx in self.furn:
            return False, "这里已经有东西了"
        spec = FURN[kind]
        if self.coins < spec["cost"]:
            return False, f"金币不够（要 {spec['cost']}）"
        self.coins -= spec["cost"]
        self.furn[idx] = {"kind": kind, "lv": 1, "hp": float(spec["hp"]),
                          "max": float(spec["hp"]), "cd": 0.0, "slot": idx,
                          "hit": 0.0}
        return True, f"放好了{spec['name']}"

    def upgrade_furn(self, idx):
        b = self.furn.get(idx)
        if not b:
            return False, "这里什么都没有"
        spec = FURN[b["kind"]]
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
        back = FURN[b["kind"]]["cost"] // 2
        self.coins += back
        return True, f"拆掉，返还 {back}"

    # ==================== 波次 ====================
    def night_kind(self, n):
        """一夜只出一只鬼，种类按夜数轮换：小幽灵为主，偶尔快鬼、大鬼"""
        return ("small", "small", "fast", "small", "big")[(n - 1) % 5]

    def start_night(self):
        if self.phase == "over":
            return
        self.phase = "fight"
        self.night += 1
        self.night_t = 0.0
        kind = self.night_kind(self.night)
        self.spawn_plan = [kind]
        self.spawn_left = 1
        self.spawn_cd = 0.5
        self.events.append({"type": "wave", "n": self.night,
                            "count": 1, "kind": kind})
        self.msg = (f"第 {self.night} 夜：{GHOSTS[kind]['name']} "
                    f"Lv{self.night} 来了")

    def _spawn(self):
        kind = self.spawn_plan.pop() if self.spawn_plan else "small"
        spec = GHOSTS[kind]
        n = self.night
        hp = GHOST_HP * (GHOST_HP_MULT ** (n - 1)) * spec["hp"]
        self.ghosts.append({
            "kind": kind,
            "lv": n,
            "uid": self.uid,
            "x": float(ROOM_W) + self.rng.uniform(30, 110),
            "y": DOOR_Y + self.rng.uniform(-DOOR_HALF + 30, DOOR_HALF - 30),
            "stopx": GHOST_STOP_X + self.rng.uniform(-14, 4),
            "hp": hp, "max": hp,
            "spd": (GHOST_SPD + GHOST_SPD_PER_NIGHT * n) * spec["spd"],
            "atk": (GHOST_DPS * (GHOST_DPS_MULT ** (n - 1))) * spec["atk"],
            "r": spec["r"] + min(7, n * 0.35),
            "reward": int((8 + 4 * n) * spec["reward"]),
            "hit": 0.0, "stun": 0.0,
        })
        self.spawn_left -= 1

    # ==================== 一步 ====================
    def step(self, dt):
        if self.phase == "over":
            return
        dt = max(0.0, min(0.2, dt))
        self.t += dt

        self.coins += self.income * dt
        self.lightning += self.bolt_rate * dt     # 游戏机准备阶段也在转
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
        self._update_furn(dt)
        self._update_bullets(dt)

        alive = []
        for gh in self.ghosts:
            if gh["hp"] <= 0:
                self.kills += 1
                self.coins += gh["reward"]
                self.events.append({"type": "kill", "x": gh["x"], "y": gh["y"],
                                    "value": gh["reward"], "kind": gh["kind"]})
            else:
                alive.append(gh)
        self.ghosts = alive

        for idx in [i for i, b in self.furn.items() if b["hp"] <= 0]:
            del self.furn[idx]

        if self.bed_hp <= 0:
            self.bed_hp = 0.0
            self.sleeping = False
            self.phase = "over"
            self.msg = f"床被拆了……坚持到第 {self.night} 夜，击杀 {self.kills} 只"
            self.events.append({"type": "over"})
            return

        if self.spawn_left == 0 and not self.ghosts:
            self.phase = "prep"
            self.timer = float(max(9.0, PREP_TIME - 2 * self.night))
            self.coins += CLEAR_BONUS + 3 * self.night
            self.msg = f"第 {self.night} 夜守住了！下一波 {int(self.timer)} 秒后"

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
            gh["x"] += dx / d * spd * dt
            gh["y"] += dy / d * spd * dt
            if math.hypot(BED_X - gh["x"], BED_Y - gh["y"]) < 52 + gh["r"]:
                self.bed_hp -= gh["atk"] * rage * dt
                self.flash = 0.18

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
                   if math.hypot(gh["x"] - sx, gh["y"] - sy) <= spec["range"]]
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
                    "color": "#ffe066" if spec["aoe"] else "#7ef0ff",
                })
            b["cd"] = spec["cd"]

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
                        if math.hypot(gh["x"] - bl["tx"], gh["y"] - bl["ty"]) <= bl["radius"]:
                            gh["hp"] -= bl["dmg"]
                            gh["hit"] = 0.12
                    self.blasts.append({"x": bl["tx"], "y": bl["ty"], "life": 0.22,
                                        "color": bl["color"]})
                elif tgt is not None:
                    tgt["hp"] -= bl["dmg"]
                    tgt["hit"] = 0.10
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
    # 门外走廊
    cv.create_rectangle(ROOM_W - 14, 0, ROOM_W, ROOM_H, fill="#080b14", width=0)
    for gy in range(0, ROOM_H, 26):
        cv.create_line(ROOM_W - 14, gy, ROOM_W, gy + 12, fill="#101423")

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
                   font=("微软雅黑", 9, "bold"), fill="#8fd6a8")


def draw_door(cv, game):
    dy0, dy1 = DOOR_Y - DOOR_HALF, DOOR_Y + DOOR_HALF
    # 有鬼在砸门时，门跟着抖
    being_hit = game.door_alive and any(gh["x"] <= gh.get("stopx", GHOST_STOP_X) + 1
                                        for gh in game.ghosts)
    dx = math.sin(game.t * 34) * 1.8 if being_hit else 0

    # 墙上的门洞（门开着时能看到外面一片黑）
    cv.create_rectangle(ROOM_W - 18, dy0 - 10, ROOM_W, dy1 + 10,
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
                       font=("微软雅黑", 8, "bold"), fill="#e8b74a")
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
                       font=("微软雅黑", 8, "bold"), fill="#e94560")


def draw_furn(cv, game):
    for b in game.furn.values():
        spec = FURN[b["kind"]]
        sx, sy = SLOTS[b["slot"]]
        col = spec["color"]
        r = 17 + min(6, b["lv"] * 2)
        cv.create_oval(sx - r - 2, sy - r + 4, sx + r + 2, sy + r + 8,
                       fill="#12161f", width=0)
        cv.create_oval(sx - r, sy - r, sx + r, sy + r,
                       fill="#2a1220" if b["hit"] > 0 else "#141a2a",
                       outline=col, width=2)
        if b["kind"] == "gun":
            ang = math.atan2(DOOR_Y - sy, DOOR_X - sx)
            ex = sx + math.cos(ang) * (r + 9)
            ey = sy + math.sin(ang) * (r + 9)
            cv.create_line(sx, sy, ex, ey, fill=col, width=7, capstyle="round")
            cv.create_oval(ex - 4, ey - 4, ex + 4, ey + 4, fill="#ffffff", width=0)
            cv.create_oval(sx - 6, sy - 6, sx + 6, sy + 6, fill="#0a2630",
                           outline=col, width=1)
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
        elif b["kind"] == "game":
            # 游戏机：机柜 + 屏幕 + 摇杆 + 顶上的灯条
            cv.create_rectangle(sx - 14, sy - r - 6, sx + 14, sy + r + 4,
                                fill="#243447", outline=col, width=2)
            cv.create_rectangle(sx - 12, sy - r - 4, sx + 12, sy - r + 1,
                                fill="#7cf3ff", width=0)      # 灯箱
            cv.create_rectangle(sx - 10, sy - r + 4, sx + 10, sy - r + 21,
                                fill="#061019", width=0)      # 屏幕
            for k in range(3):                                # 屏幕上跳的像素
                px = sx - 7 + (math.sin(game.t * 3.1 + k * 2.1) * 0.5 + 0.5) * 14
                py = sy - r + 8 + k * 5
                cv.create_rectangle(px - 2, py - 2, px + 2, py + 2,
                                    fill="#7cf3ff", width=0)
            cv.create_line(sx - 12, sy - r + 24, sx + 12, sy - r + 24,
                           fill="#3a4b60")                    # 操作面板
            cv.create_oval(sx - 9, sy - r + 28, sx - 3, sy - r + 34,
                           fill="#ff5a5a", width=0)           # 摇杆球
            cv.create_oval(sx + 2, sy - r + 28, sx + 7, sy - r + 33,
                           fill="#ffd166", width=0)           # 按钮
            cv.create_oval(sx + 8, sy - r + 28, sx + 13, sy - r + 33,
                           fill="#7cf3ff", width=0)
            cv.create_text(sx, sy + r - 4, text="⚡",
                           font=("Segoe UI Emoji", 8), fill="#ffe066")
        else:
            for k in (-1, 0, 1):
                cv.create_line(sx - r * 0.8, sy + k * 8,
                               sx + r * 0.8, sy - k * 8, fill=col, width=2)

        if b["kind"] == "game":
            cv.create_text(sx, sy + r + 12,
                           text=f"⚡{ARCADE_RATE * (1 + ARCADE_LV_STEP * (b['lv'] - 1)):.2f}/s",
                           font=("Consolas", 8, "bold"), fill=col)
        else:
            cv.create_text(sx, sy + r + 12, text=f"{b['lv']}",
                           font=("Consolas", 8, "bold"), fill=C["dim"])
        if b["hp"] < b["max"]:
            _bar(cv, sx - r, sy - r - 7, sx + r, sy - r - 3,
                 b["hp"] / b["max"], "#2ecc71")


def draw_ghosts(cv, game):
    for gh in game.ghosts:
        spec = GHOSTS[gh["kind"]]
        gx, gy = int(gh["x"]), int(gh["y"])
        r = gh["r"]
        bob = math.sin(game.t * 3.2 + gh["x"] * 0.05) * 2.5
        body = spec["body"] if gh["hit"] <= 0 else "#ffffff"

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
                            cy + 11, fill="#cf3350", width=0)
    cv.create_text(cx, cy, text=f"{spec['name']}  Lv{gh['lv']}   "
                                f"{int(max(0, gh['hp']))}/{int(gh['max'])}",
                   font=("微软雅黑", 9, "bold"), fill="#ffffff")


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
    lv = max(1, min(5, bl.get("lv", 1)))
    bx, by, dx, dy = bl["x"], bl["y"], bl["dx"], bl["dy"]
    # 等级越高颜色越“高能”：青 → 亮蓝 → 紫
    if bl["aoe"]:
        col = ("#ffe066", "#ffd54a", "#ffc93c", "#ff9f1c", "#ff5a5a")[lv - 1]
    else:
        col = ("#7ef0ff", "#7ef0ff", "#5cd2ff", "#39b6ff", "#c07bff")[lv - 1]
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


def draw_preview(cv, game, ui):
    if game.phase == "over":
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
                   font=("微软雅黑", 22, "bold"), fill="#ffffff")
    cv.create_text(cx, cy + 24, text=b["sub"],
                   font=("微软雅黑", 9), fill="#9fb0cc")


def draw_over(cv, game):
    if game.phase != "over":
        return
    cv.create_rectangle(0, 0, ROOM_W, ROOM_H, fill="#000000",
                        stipple="gray50", width=0)
    cv.create_text(ROOM_W // 2, ROOM_H // 2 - 30, text="宿 舍 沦 陷",
                   font=("微软雅黑", 26, "bold"), fill=C["ghost"])
    cv.create_text(ROOM_W // 2, ROOM_H // 2 + 10,
                   text=f"守住 {game.night} 夜 · 击杀 {game.kills} 只",
                   font=("微软雅黑", 12), fill=C["text"])
    cv.create_text(ROOM_W // 2, ROOM_H // 2 + 40, text="点右侧「重新开始」再来一局",
                   font=("微软雅黑", 10), fill=C["dim"])


def draw_scene(cv, game, ui, dt):
    cv.delete("all")
    draw_room(cv, game)
    draw_bed(cv, game)
    draw_door(cv, game)
    draw_furn(cv, game)
    draw_ghosts(cv, game)
    draw_bullets(cv, game)          # 子弹画在最上层，别被鬼挡住
    draw_boss(cv, game)
    draw_preview(cv, game, ui)
    draw_floats(cv, ui, dt)
    draw_banner(cv, ui)
    draw_over(cv, game)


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
    win.geometry(f"{ROOM_W + 262}x{ROOM_H + 150}")

    game = DormGame()
    ui = {"kind": "gun", "running": True, "job": None,
          "floats": [], "banner": None, "mx": -999, "my": -999}

    # ---------- 顶栏 ----------
    head = tk.Frame(win, bg=C["panel"], height=50)
    head.pack(fill=tk.X)
    head.pack_propagate(False)
    tk.Label(head, text="🏚", font=("Segoe UI Emoji", 15), bg=C["panel"],
             fg=C["ghost"]).pack(side=tk.LEFT, padx=(14, 6))
    tk.Label(head, text=APP_TITLE, font=("微软雅黑", 14, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    hud = tk.StringVar()
    tk.Label(head, textvariable=hud, font=("Consolas", 10, "bold"),
             bg=C["panel"], fg=C["gold"]).pack(side=tk.RIGHT, padx=12)

    body = tk.Frame(win, bg=C["bg"])
    body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 4))

    cv = tk.Canvas(body, width=ROOM_W, height=ROOM_H, bg=C["wall_dark"],
                   highlightthickness=0)
    cv.pack(side=tk.LEFT)

    side = tk.Frame(body, bg=C["panel"], width=230)
    side.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
    side.pack_propagate(False)

    msg_var = tk.StringVar(value=game.msg)
    tk.Label(side, textvariable=msg_var, font=("微软雅黑", 9), bg=C["panel"],
             fg=C["dim"], wraplength=205, justify="left").pack(
        anchor="w", padx=12, pady=(8, 6))

    kind_var = tk.StringVar(value="当前：🔫 单体炮台")

    def make_btn(text, cmd, color=C["card"]):
        b = tk.Button(side, text=text, command=cmd, bg=color, fg=C["text"],
                      activebackground=C["hover"], activeforeground=C["text"],
                      relief="flat", bd=0, font=("微软雅黑", 10), cursor="hand2",
                      anchor="w", padx=10, pady=3)
        b.pack(fill=tk.X, padx=12, pady=1)
        return b

    def pick(k):
        ui["kind"] = k
        kind_var.set({"gun": "当前：🔫 单体炮台", "bomb": "当前：💥 范围炮台",
                      "spike": "当前：🕸 减速陷阱", "bolt": "当前：⚡ 电磁塔",
                      "game": "当前：🎮 游戏机（产闪电）"}[k])

    tk.Label(side, textvariable=kind_var, font=("微软雅黑", 9, "bold"),
             bg=C["panel"], fg=FURN["gun"]["color"]).pack(
        anchor="w", padx=12, pady=(2, 3))

    def make_build(k):
        b = tk.Button(side, text=f"{BUILD_ICON[k]} {FURN[k]['name']} {FURN[k]['cost']}",
                      command=lambda kk=k: pick(kk), bg=C["card"], fg=C["text"],
                      activebackground=C["hover"], activeforeground=C["text"],
                      relief="flat", bd=0, font=("微软雅黑", 9), cursor="hand2",
                      anchor="w", padx=10, pady=2)
        b.pack(fill=tk.X, padx=12, pady=0)
        return b

    for k in ("gun", "bomb", "spike", "bolt", "game"):
        make_build(k)

    sleep_var = tk.StringVar()

    def do_sleep():
        ok, info = game.toggle_sleep()
        msg_var.set(info)
        refresh()

    tk.Button(side, textvariable=sleep_var, command=do_sleep,
              bg="#1b6b46", fg=C["text"], activebackground="#27a862",
              activeforeground=C["text"], relief="flat", bd=0,
              font=("微软雅黑", 10), cursor="hand2", anchor="w",
              padx=10, pady=5).pack(fill=tk.X, padx=12, pady=(8, 2))

    door_btn_text = tk.StringVar()
    bed_btn_text = tk.StringVar()

    def door_btn():
        b = tk.Button(side, textvariable=door_btn_text, command=do_door,
                      bg=C["card"], fg=C["text"], activebackground=C["hover"],
                      activeforeground=C["text"], relief="flat", bd=0,
                      font=("微软雅黑", 10), cursor="hand2", anchor="w",
                      padx=10, pady=3)
        b.pack(fill=tk.X, padx=12, pady=1)

    def bed_btn():
        b = tk.Button(side, textvariable=bed_btn_text, command=do_bed,
                      bg=C["card"], fg=C["text"], activebackground=C["hover"],
                      activeforeground=C["text"], relief="flat", bd=0,
                      font=("微软雅黑", 10), cursor="hand2", anchor="w",
                      padx=10, pady=3)
        b.pack(fill=tk.X, padx=12, pady=1)

    def do_door():
        ok, info = game.repair_door()
        if not ok:
            ok, info = game.upgrade_door()
        msg_var.set(info)
        refresh()

    door_btn()

    def do_bed():
        ok, info = game.upgrade_bed()
        msg_var.set(info)
        refresh()

    bed_btn()
    make_btn("▶ 立即开始这一夜",
             lambda: (game.start_night(), msg_var.set(game.msg), refresh()))

    def do_restart():
        game.reset()
        ui["floats"].clear()
        ui["banner"] = None
        pick("gun")
        msg_var.set(game.msg)
        refresh()

    make_btn("↻ 重新开始", do_restart, "#4a2040")

    tk.Label(side, text="左键摆/升级 · 右键拆 · 塔离门越近越好",
             font=("微软雅黑", 8), bg=C["panel"], fg=C["dim"],
             justify="left", wraplength=205).pack(anchor="w", padx=12, pady=(6, 0))
    tk.Label(side, text="⚡ 闪电只有游戏机产，门和床三级以上要用",
             font=("微软雅黑", 8), bg=C["panel"], fg="#ffe066",
             justify="left", wraplength=205).pack(anchor="w", padx=12, pady=(2, 0))

    # ---------- 交互 ----------
    def on_move(e):
        ui["mx"], ui["my"] = e.x, e.y

    def on_leave(e):
        ui["mx"] = ui["my"] = -999

    def on_click(event, right=False):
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

    cv.bind("<Button-1>", lambda e: on_click(e))
    cv.bind("<Button-3>", lambda e: on_click(e, True))
    cv.bind("<Motion>", on_move)
    cv.bind("<Leave>", on_leave)

    # ---------- 状态刷新 ----------
    def refresh():
        left = game.spawn_left + len(game.ghosts)
        door_txt = (f"门 {int(game.door_hp)}/{int(game.door_max)}"
                    if game.door_alive else "门已破")
        hud.set(f"💰{int(game.coins)}  ⚡{int(game.lightning)}"
                f"({game.bolt_rate:.2f}/s)  🌙{game.night}  👻{left}  "
                f"{door_txt}  床Lv{game.bed_lv} {game.income:.1f}/s")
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
        for ev in game.events:
            t = ev["type"]
            if t == "kill":
                ui["floats"].append({"x": ev["x"], "y": ev["y"] - 10,
                                     "text": f"+{ev['value']}",
                                     "color": "#ffd700", "life": 0.9})
            elif t == "wave":
                nm = GHOSTS[ev["kind"]]["name"]
                ui["banner"] = {"title": f"第 {ev['n']} 夜",
                                "sub": f"{nm} Lv{ev['n']} 冲过来了，守住门",
                                "kind": "wave", "life": 1.7}
            elif t == "door_break":
                ui["banner"] = {"title": "门 被 砸 开", "sub": "鬼进屋了！",
                                "kind": "door_break", "life": 1.4}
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

        game.step(DT)
        drain_events()
        if ui["banner"]:
            ui["banner"]["life"] -= DT
        draw_scene(cv, game, ui, DT)
        refresh()
        if game.phase in ("fight", "over") and game.msg != msg_var.get():
            msg_var.set(game.msg)
        ui["job"] = win.after(33, tick)

    def on_close():
        ui["running"] = False
        try:
            if ui["job"]:
                win.after_cancel(ui["job"])
        except Exception:
            pass

    win.bind("<Destroy>", lambda e: on_close() if e.widget is win else None)

    refresh()
    draw_scene(cv, game, ui, DT)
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
# 来自 pvz.py
# ======================================================================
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
        TASKBAR = "#0d0d1a"
        TASKBAR_HOVER = "#2a2a4a"
        START_BG = "#0d0d1a"
        START_HOVER = "#1e4d8c"

# ---------------- 节奏参数（单位：tick，1 tick = TICK_MS 毫秒） ----------------
TICK_MS = 50
SUN_INTERVAL = 140          # 每 7 秒天上掉一朵阳光
SUNFLOWER_INTERVAL = 160    # 向日葵每 8 秒产一朵
WAVE_INTERVAL = 380         # 两波之间约 19 秒
EAT_TICKS = 8               # 僵尸每 0.4 秒咬一口
SHOOT_INTERVAL = 40         # 豌豆射手每 2 秒一发
CHERRY_FUSE = 30            # 樱桃 1.5 秒后爆炸
PEA_SPEED = 7
PEA_DAMAGE = 25
ICE_DAMAGE = 18
SLOW_TICKS = 300            # 寒冰减速持续 15 秒

PLANTS = {
    "sunflower": {"name": "向日葵", "icon": "🌻", "cost": 50, "hp": 30,
                  "color": "#FFD700", "desc": "定时产出阳光"},
    "peashooter": {"name": "豌豆射手", "icon": "🌱", "cost": 100, "hp": 40,
                   "color": "#2ECC71", "desc": "向前发射豌豆"},
    "ice": {"name": "寒冰射手", "icon": "❄️", "cost": 150, "hp": 40,
            "color": "#66D9FF", "desc": "豌豆附带减速"},
    "wall": {"name": "坚果墙", "icon": "🥜", "cost": 75, "hp": 240,
             "color": "#D2A679", "desc": "高血量肉盾"},
    "cherry": {"name": "樱桃炸弹", "icon": "🍒", "cost": 200, "hp": 1,
               "color": "#E74C3C", "desc": "放下即爆，清一圈僵尸"},
}
PLANT_ORDER = ("sunflower", "peashooter", "ice", "wall", "cherry")

ZOMBIES = {
    "normal": {"icon": "🧟", "hp": 100, "speed": 1.5, "damage": 12, "name": "普通僵尸"},
    "fast": {"icon": "🏃", "hp": 80, "speed": 2.6, "damage": 10, "name": "快速僵尸"},
    "bucket": {"icon": "🪣", "hp": 280, "speed": 1.2, "damage": 18, "name": "铁桶僵尸"},
}

# 每关解锁一种新植物：第 1 关只有豌豆射手，越往后越多
LEVELS = [
    {"waves": [1], "hp": 1.0, "speed": 0.9, "types": ["normal"],
     "plants": ["peashooter"], "sun": 100},
    {"waves": [2, 3], "hp": 1.0, "speed": 1.0, "types": ["normal"],
     "plants": ["peashooter", "sunflower"], "sun": 150},
    {"waves": [3, 4, 4], "hp": 1.05, "speed": 1.0,
     "types": ["normal", "fast"],
     "plants": ["peashooter", "sunflower", "wall"], "sun": 160},
    {"waves": [3, 4, 4, 5], "hp": 1.15, "speed": 1.05,
     "types": ["normal", "fast"],
     "plants": ["peashooter", "sunflower", "wall", "ice"], "sun": 170},
    {"waves": [4, 4, 5, 5], "hp": 1.3, "speed": 1.1,
     "types": ["normal", "fast", "bucket"],
     "plants": ["peashooter", "sunflower", "wall", "ice", "cherry"],
     "sun": 180},
]


class PlantVsZombieGame:
    COLS, ROWS = 9, 5
    CELL_W, CELL_H = 80, 90
    OFF_X, OFF_Y = 100, 50

    def __init__(self, main_app, parent):
        self.main_app = main_app
        self.parent = parent

        self.running = True
        self.afters = []
        self.tick = 0
        self.round_on = False

        self.settings = dict(self._default_settings())

        self.plants = []
        self.zombies = []
        self.suns = []
        self.projectiles = []

        self.win = main_app.register_window(tk.Toplevel(parent))
        self.win.title("🌻 植物大战僵尸")
        self.win.geometry("900x600")
        self.win.configure(bg=Theme.BG_MAIN)
        self.win.resizable(False, False)

        self.sun_var = tk.StringVar(value="☀️ 150")
        self.info_var = tk.StringVar(value="第 1 关")
        self.status_var = tk.StringVar(value="把卡片拖到草坪上种植")

        self.cards = {}
        self.drag = {"on": False, "plant": None, "ghost": None}

        self._build_ui()
        self._start_round()
        self._loop()

    # ====================== 基础 ======================
    @staticmethod
    def _default_settings():
        return {"level": 0, "sun": 150, "sun_timer": 0, "wave_timer": 0,
                "wave_queue": [], "wave_index": 0, "total_waves": 0}

    def _later(self, ms, fn):
        if not self.running:
            return None
        aid = self.win.after(ms, fn)
        self.afters.append(aid)
        return aid

    def close(self):
        self.running = False
        for aid in self.afters:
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
        top = tk.Frame(self.win, bg=Theme.BG_PANEL, height=78)
        top.pack(fill=tk.X)
        top.pack_propagate(False)

        left = tk.Frame(top, bg=Theme.BG_PANEL)
        left.pack(side=tk.LEFT, padx=(14, 4), pady=8)
        tk.Label(left, textvariable=self.sun_var, font=("微软雅黑", 15, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.GOLD).pack(anchor="w")
        tk.Label(left, textvariable=self.info_var, font=("微软雅黑", 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(anchor="w")

        self.card_row = tk.Frame(top, bg=Theme.BG_PANEL)
        self.card_row.pack(side=tk.LEFT, padx=8, pady=6)
        self._refresh_cards()

        self.canvas = tk.Canvas(self.win, width=900, height=500, bg="#4CAF50",
                                highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        bar = tk.Frame(self.win, bg=Theme.BG_CARD, height=26)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)
        tk.Label(bar, textvariable=self.status_var, font=("微软雅黑", 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.LEFT, padx=12)
        tk.Label(bar, text="拖动卡片到草坪种植 · 点阳光收集", font=("微软雅黑", 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=12)

    def _unlocked_plants(self):
        """本关允许种哪些植物（按卡片固定顺序返回）"""
        allowed = self._level_cfg().get("plants")
        if allowed is None:
            return list(PLANT_ORDER)
        return [k for k in PLANT_ORDER if k in allowed]

    def _unlock_level(self, key):
        """这种植物在第几关解锁"""
        for i, lv in enumerate(LEVELS):
            if key in lv.get("plants", []):
                return i + 1
        return len(LEVELS) + 1

    def _refresh_cards(self):
        """重画卡片槽：没解锁的植物显示成灰锁"""
        for w in self.card_row.winfo_children():
            w.destroy()
        self.cards = {}
        for key in self._unlocked_plants():
            self.cards[key] = self._make_card(self.card_row, key)

    def _make_card(self, parent, key):
        info = PLANTS[key]
        locked = key not in self._unlocked_plants()
        bg = "#232336" if locked else Theme.BG_CARD
        fg = "#5a5a70" if locked else Theme.TEXT
        tip = "arrow" if locked else "hand2"
        card = tk.Frame(parent, bg=bg, cursor=tip, highlightthickness=2,
                        highlightbackground="#2b2b44" if locked else info["color"])
        card.pack(side=tk.LEFT, padx=3)

        icon = tk.Label(card, text="🔒" if locked else info["icon"],
                        font=("Segoe UI Emoji", 15), bg=bg, fg=fg, cursor=tip)
        icon.pack(pady=(4, 0))
        name = tk.Label(card, text=info["name"], font=("微软雅黑", 7),
                        bg=bg, fg=fg, cursor=tip)
        name.pack()
        price = tk.Label(card, text="未解锁" if locked else f"{info['cost']}☀️",
                         font=("微软雅黑", 7), bg=bg,
                         fg=fg if locked else Theme.GOLD, cursor=tip)
        price.pack(pady=(0, 4))

        if locked:
            for wg in (card, icon, name, price):
                wg.bind("<Button-1>", lambda e, k=key: self._flash_status(
                    f"{PLANTS[k]['name']}要在第 {self._unlock_level(k)} 关解锁"))
        else:
            for wg in (card, icon, name, price):
                wg.bind("<ButtonPress-1>", lambda e, k=key: self._drag_start(e, k))
                wg.bind("<B1-Motion>", self._drag_move)
                wg.bind("<ButtonRelease-1>", self._drag_end)
        card.price_label = price
        return card

    def _draw_grid(self):
        self.canvas.delete("all")
        for r in range(self.ROWS):
            for c in range(self.COLS):
                x1 = self.OFF_X + c * self.CELL_W
                y1 = self.OFF_Y + r * self.CELL_H
                fill = "#5CD65C" if (r + c) % 2 == 0 else "#4CAF50"
                self.canvas.create_rectangle(x1, y1, x1 + self.CELL_W,
                                             y1 + self.CELL_H,
                                             fill=fill, outline="#388E3C")

    # ====================== 拖拽种植 ======================
    def _to_canvas(self, event):
        return (event.x_root - self.canvas.winfo_rootx(),
                event.y_root - self.canvas.winfo_rooty())

    def _drag_start(self, event, key):
        if not self.running:
            return
        if key not in self._unlocked_plants():
            self._flash_status(f"{PLANTS[key]['name']}还没解锁")
            return
        self.drag["on"] = True
        self.drag["plant"] = key
        x, y = self._to_canvas(event)
        try:
            self.canvas.delete(self.drag["ghost"])
        except Exception:
            pass
        self.drag["ghost"] = self.canvas.create_text(
            x, y, text=PLANTS[key]["icon"], font=("Segoe UI Emoji", 28),
            tags=("ghost",))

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
        self.drag["on"] = False
        key = self.drag["plant"]
        self.drag["plant"] = None
        try:
            self.canvas.delete(self.drag["ghost"])
        except Exception:
            pass
        self.drag["ghost"] = None

        x, y = self._to_canvas(event)
        if x < self.OFF_X or y < self.OFF_Y:
            return
        c = int((x - self.OFF_X) // self.CELL_W)
        r = int((y - self.OFF_Y) // self.CELL_H)
        if not (0 <= r < self.ROWS and 0 <= c < self.COLS):
            return
        self._plant(r, c, key)

    # ====================== 种植 ======================
    def _cell_center(self, r, c):
        return (self.OFF_X + c * self.CELL_W + self.CELL_W / 2,
                self.OFF_Y + r * self.CELL_H + self.CELL_H / 2)

    def _plant(self, r, c, key):
        if not self.round_on:
            return
        if key not in self._unlocked_plants():
            self._flash_status(f"{PLANTS[key]['name']}还没解锁")
            return
        if any(p["row"] == r and p["col"] == c for p in self.plants):
            self._flash_status("这一格已经有植物了")
            return
        info = PLANTS[key]
        if self.settings["sun"] < info["cost"]:
            self._flash_status("阳光不够，先收集金色阳光")
            return

        self.settings["sun"] -= info["cost"]
        x, y = self._cell_center(r, c)
        cid = self.canvas.create_text(x, y, text=info["icon"],
                                      font=("Segoe UI Emoji", 32))
        self.plants.append({
            "type": key, "row": r, "col": c, "cid": cid,
            "hp": info["hp"], "max_hp": info["hp"],
            "born": self.tick, "last": self.tick,
        })
        self._update_sun_label()

    def _remove_plant(self, plant):
        if plant in self.plants:
            self.plants.remove(plant)
        try:
            self.canvas.delete(plant["cid"])
        except Exception:
            pass

    # ====================== 阳光 ======================
    def _drop_sun(self, x, y):
        sid = self.canvas.create_oval(x - 20, y - 20, x + 20, y + 20,
                                      fill="#FFD700", outline="#FF8C00",
                                      tags=("sun_obj",))
        self.canvas.tag_bind(sid, "<Button-1>",
                             lambda e, s=sid: self._collect_sun(s))
        self.suns.append({"cid": sid, "born": self.tick})

    def _collect_sun(self, cid):
        self.settings["sun"] += 25
        self._update_sun_label()
        try:
            self.canvas.delete(cid)
        except Exception:
            pass
        self.suns = [s for s in self.suns if s["cid"] != cid]

    def _update_sun_label(self):
        self.sun_var.set(f"☀️ {self.settings['sun']}")

    # ====================== 僵尸 ======================
    def _level_cfg(self):
        lv = self.settings["level"]
        if lv < len(LEVELS):
            return dict(LEVELS[lv], extra=0)
        extra = lv - len(LEVELS) + 1
        return {"waves": [5 + extra + i for i in range(5)],
                "hp": 1.3 + extra * 0.25,
                "speed": 1.1 + extra * 0.08,
                "types": ["normal", "fast", "bucket"],
                "plants": list(PLANT_ORDER), "sun": 180,
                "extra": extra}

    def _spawn_wave(self, count):
        cfg = self._level_cfg()
        for i in range(count):
            kind = random.choice(cfg["types"])
            base = ZOMBIES[kind]
            r = random.randint(0, self.ROWS - 1)
            y = self.OFF_Y + r * self.CELL_H + self.CELL_H / 2
            x = 890 + i * random.randint(15, 55)
            zid = self.canvas.create_text(x, y, text=base["icon"],
                                          font=("Segoe UI Emoji", 38),
                                          tags=("zombie",))
            self.zombies.append({
                "id": zid, "row": r, "kind": kind,
                "hp": base["hp"] * cfg["hp"],
                "damage": base["damage"],
                "speed": base["speed"] * cfg["speed"],
                "eat": 0, "slow_until": 0,
            })

    def _zombie_x(self, z):
        coords = self.canvas.coords(z["id"])
        return coords[0] if coords else None

    def _plant_under_zombie(self, row, x):
        """僵尸前面（同一行、紧贴左侧）的那株植物"""
        best = None
        for p in self.plants:
            if p["row"] != row:
                continue
            px = self.OFF_X + p["col"] * self.CELL_W + self.CELL_W / 2
            if 0 < x - px <= 48:
                if best is None or px > self.OFF_X + best["col"] * self.CELL_W:
                    best = p
        return best

    def _update_zombies(self):
        for z in list(self.zombies):
            x = self._zombie_x(z)
            if x is None:
                self.zombies.remove(z)
                continue

            target = self._plant_under_zombie(z["row"], x)
            if target:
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
            self.canvas.move(z["id"], -step, 0)
            nx = self._zombie_x(z)
            if nx is not None and nx < self.OFF_X - 12:
                self._restart_level("🧟 僵尸吃掉了你的脑子！")
                return

    def _flash_plant(self, plant):
        """被啃的时候变红一下，方便看出它在掉血"""
        try:
            self.canvas.itemconfig(plant["cid"], fill="#FF5252")
            self._later(120, lambda c=plant["cid"]:
                        self._restore_plant_color(c))
        except Exception:
            pass

    def _restore_plant_color(self, cid):
        for p in self.plants:
            if p["cid"] == cid:
                try:
                    self.canvas.itemconfig(cid, fill="")
                except Exception:
                    pass

    # ====================== 植物行为 ======================
    def _zombie_ahead(self, plant):
        px = self.OFF_X + plant["col"] * self.CELL_W + self.CELL_W / 2
        best = None
        for z in self.zombies:
            if z["row"] != plant["row"]:
                continue
            x = self._zombie_x(z)
            if x is None or x <= px:
                continue
            if best is None or x < self._zombie_x(best):
                best = z
        return best

    def _update_plants(self):
        for p in list(self.plants):
            kind = p["type"]
            if kind == "sunflower":
                if self.tick - p["last"] >= SUNFLOWER_INTERVAL:
                    p["last"] = self.tick
                    x, y = self._cell_center(p["row"], p["col"])
                    self._drop_sun(x, y + 20)
            elif kind in ("peashooter", "ice"):
                if self._zombie_ahead(p) and self.tick - p["last"] >= SHOOT_INTERVAL:
                    p["last"] = self.tick
                    self._shoot(p, kind)
            elif kind == "cherry":
                if self.tick - p["born"] >= CHERRY_FUSE:
                    self._explode(p)

    def _shoot(self, plant, kind):
        x, y = self._cell_center(plant["row"], plant["col"])
        px = x + 26
        pid = self.canvas.create_oval(px, y - 6, px + 14, y + 6,
                                      fill="#00FF00" if kind == "peashooter" else "#7FE7FF",
                                      tags=("pea",))
        self.projectiles.append({"id": pid, "row": plant["row"], "kind": kind})

    def _explode(self, plant):
        cx, cy = self._cell_center(plant["row"], plant["col"])
        x1, y1 = cx - self.CELL_W, cy - self.CELL_H
        x2, y2 = cx + self.CELL_W, cy + self.CELL_H
        boom = self.canvas.create_text(cx, cy, text="💥",
                                       font=("Segoe UI Emoji", 54))
        self._later(400, lambda: self._safe_delete(boom))
        for z in list(self.zombies):
            zx = self._zombie_x(z)
            zy = self.canvas.coords(z["id"])
            if zx is None or not zy:
                continue
            if x1 <= zx <= x2 and y1 <= zy[1] <= y2:
                self._kill_zombie(z)
        self._remove_plant(plant)

    def _safe_delete(self, cid):
        try:
            self.canvas.delete(cid)
        except Exception:
            pass

    def _kill_zombie(self, z):
        try:
            self.canvas.delete(z["id"])
        except Exception:
            pass
        if z in self.zombies:
            self.zombies.remove(z)

    def _update_projectiles(self):
        for pea in list(self.projectiles):
            coords = self.canvas.coords(pea["id"])
            if not coords:
                self.projectiles.remove(pea)
                continue
            self.canvas.move(pea["id"], PEA_SPEED, 0)
            pc = self.canvas.coords(pea["id"])
            if not pc:
                self.projectiles.remove(pea)
                continue
            if pc[0] > 905:
                self._safe_delete(pea["id"])
                self.projectiles.remove(pea)
                continue
            for z in list(self.zombies):
                zc = self.canvas.coords(z["id"])
                if not zc or z["row"] != pea["row"]:
                    continue
                if abs(zc[0] - pc[0]) < 34:
                    dmg = PEA_DAMAGE if pea["kind"] == "peashooter" else ICE_DAMAGE
                    if pea["kind"] == "ice":
                        z["slow_until"] = self.tick + SLOW_TICKS
                    z["hp"] -= dmg
                    self._safe_delete(pea["id"])
                    if pea in self.projectiles:
                        self.projectiles.remove(pea)
                    if z["hp"] <= 0:
                        self._kill_zombie(z)
                    break

    def _update_suns(self):
        self.settings["sun_timer"] += 1
        if self.settings["sun_timer"] >= SUN_INTERVAL:
            self.settings["sun_timer"] = 0
            x = random.randint(self.OFF_X + 30,
                               self.OFF_X + self.COLS * self.CELL_W - 30)
            y = random.randint(self.OFF_Y + 30,
                               self.OFF_Y + self.ROWS * self.CELL_H - 30)
            self._drop_sun(x, y)
        for s in list(self.suns):
            if self.tick - s["born"] >= 240:
                self._safe_delete(s["cid"])
                self.suns.remove(s)

    # ====================== 波次与关卡 ======================
    def _update_waves(self):
        if not self.round_on:
            return
        if self.settings["wave_queue"]:
            self.settings["wave_timer"] -= 1
            if self.settings["wave_timer"] <= 0:
                count = self.settings["wave_queue"].pop(0)
                self.settings["wave_index"] += 1
                self._spawn_wave(count)
                self.settings["wave_timer"] = WAVE_INTERVAL
        elif not self.zombies:
            self._level_clear()

    def _update_info(self):
        lv = self.settings["level"]
        name = f"第 {lv + 1} 关" if lv < len(LEVELS) else f"无尽 {lv - len(LEVELS) + 1}"
        wave = self.settings["wave_index"]
        total = self.settings["total_waves"]
        self.info_var.set(f"{name} · 第 {min(wave, total)}/{total} 波 · 僵尸 {len(self.zombies)}")

    def _start_round(self):
        cfg = self._level_cfg()
        self._draw_grid()
        self.plants.clear()
        self.zombies.clear()
        self.suns.clear()
        self.projectiles.clear()
        self.drag["on"] = False
        self.drag["plant"] = None
        self.drag["ghost"] = None

        self.settings["sun"] = cfg.get("sun", 180)
        self.settings["sun_timer"] = 0
        self.settings["wave_queue"] = list(cfg["waves"])
        self.settings["total_waves"] = len(self.settings["wave_queue"])
        self.settings["wave_index"] = 0
        self.settings["wave_timer"] = 110
        self.round_on = True
        self._refresh_cards()
        self._update_sun_label()
        self._update_info()
        self.status_var.set("拖动卡片到草坪上种植")

    def _restart_level(self, reason=""):
        self.round_on = False
        if reason:
            messagebox.showerror("游戏结束", reason + "\n\n本关重新开始。", parent=self.win)
        self._start_round()

    def _level_clear(self):
        self.round_on = False
        lv = self.settings["level"]
        if lv < len(LEVELS):
            title = "🎉 过关！"
            msg = f"第 {lv + 1} 关通过，进入第 {lv + 2} 关。"
        else:
            title = "🎉 又撑过一关！"
            msg = "无尽模式继续，难度递增。"
        messagebox.showinfo(title, msg, parent=self.win)
        self.settings["level"] += 1
        self._start_round()

    def _flash_status(self, text):
        self.status_var.set(text)
        self._later(1500, lambda: self.status_var.set("拖动卡片到草坪上种植"))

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
                self._update_projectiles()
                self._update_info()
        if self.running:
            self._later(TICK_MS, self._loop)


def open_game(main_app, parent):
    """给 app_store 用：打开一局植物大战僵尸"""
    return PlantVsZombieGame(main_app, parent)
