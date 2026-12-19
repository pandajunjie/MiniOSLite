# -*- coding: utf-8 -*-
"""《凝视者》——望山村 / 潜行恐怖（2.5D 斜 45° 俯视）。

2D 纸片人 + 等距投影的立体建筑。它们不追你，它们只是看着你：
被盯着的人理智会一点点掉光；等它走到你面前，你就成了它们中的一个。
唯一能救它们的，是用三种原料炼出来的醒神药水——泼上去，它们会变回人。
但母体不行，它只会被激怒。

视线是锥形的：站在锥外是安全的，但锥会转。墙、关着的门、柱子、柜子
和别的凝视者都会挡住视线，窗户和开着的门挡不住。

村子中央立着一块望石，它是「望病」的源头。结局不止一个：
推倒望石 / 不推望石从村口离开 / 在望石前把自己喂给母体 / 推倒望石但凝视值归零。
"""

import json
import math
import random
import threading
import time
from collections import deque
from pathlib import Path

import tkinter as tk
from tkinter import messagebox

from minios_ui import UI_FONT, UI_MONO, fit_window

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
    _PIL = True
except Exception:                                     # 没装 Pillow 就画不了光照和半透明
    _PIL = False

APP_TITLE = "凝视者"
SUB_TITLE = "THE STARE · 望山村 / 潜行恐怖"
SAVE_PATH = Path(__file__).resolve().parent / "data" / "stalker_save.json"

# 41 × 29 的望山村。# 墙  . 地板  P 你  S 望人  M 母体（站在望石背面，不移动）  L 灯
# C 坩埚  B 柜子  D 门  W 窗  O 柱子  a 望山草 / b 井底泥 / c 童子尿  E 村口  T 望石
MAP = [
    "#########################################",
    "#.......................................#",
    "#.###W#######..###W###W###..#######W###.#",
    "#.#.........#..#.........#..#.........#.#",
    "#.#.a.......#..#.........#..#..c....a.#.#",
    "#.#.........W..W.......SbW..W.........#.#",
    "#.#..O.S....#..#...c.....#..#.....SO..#.#",
    "#.W.......b.#..#.........#..#.........W.#",
    "#.#B........#..#.........#..#........B#.#",
    "#.#####D#####..#####D#####..#####D#####.#",
    "#.......................................#",
    "#...............O.......O...............#",
    "#.......................................#",
    "#...................M...................#",
    "#...................T...................#",
    "#................L......................#",
    "#...............S.....C.L...............#",
    "#...............O.......O...............#",
    "#.......................................#",
    "#.#####D#####...............#####D#####.#",
    "#.#.........#...............#.........#.#",
    "#.#.........#...P...L.......#.........#.#",
    "#.#.........W...............W.........#.#",
    "#.W.b....c..#...O.......O...#.a.......W.#",
    "#.#.........#...........S...#.........#.#",
    "#.#.........#...............#.B.......#.#",
    "#.####W######...............#######W###.#",
    "#...................E...................#",
    "#########################################",
]

COLS = len(MAP[0])
ROWS = len(MAP)

# ---- 等距投影：世界 (x, y, z) → 世界像素。镜头跟着你走，只显示你身边一圈 ----
HW, HH = 38, 19          # 一格菱形的半宽 / 半高
ZS = 60                  # 1.0 高度对应的像素
VIEW_W, VIEW_H = 945, 630
SIDE_W = 280
WX0 = ROWS * HW + 60     # 世界像素原点：保证整张地图的坐标都是正的
WY0 = 170
WORLD_W = (COLS + ROWS) * HW + 120
WORLD_H = (COLS + ROWS) * HH + WY0 + 80

C = {
    "bg": "#06080b", "panel": "#0b0f14", "line": "#1d2631",
    "text": "#e6edf5", "dim": "#7d8b9c", "faint": "#4d5967",
    "you_edge": "#6dc8ff", "stalker_edge": "#9d7bd8", "mother_edge": "#ff4f73",
    "lamp": "#ffd98a", "cauldron": "#4fe0c0", "potion": "#5ee4d0",
    "exit_closed": "#3a2b2f", "exit_open": "#3be08a",
    "san_ok": "#5ee4d0", "san_warn": "#ffd072", "san_bad": "#ff4f73",
}

ITEM_NAME = {"a": "望山草", "b": "井底泥", "c": "童子尿"}
NAMES = ["李婶", "老周", "小满", "王伯", "阿宁"]

# 望石村的人管凝视者叫「望人」；母体在望石背面，不移动，盯着整个村子
WHISPERS = ["睁开吧，它走了。", "是我，开门呀。", "你身后是谁？", "……别装了……",
            "它在你后面。", "没人看着你，睁开吧。", "你看，它不是在看你吗。"]
SAVED_LINES = ["……我刚才在干什么？", "……它一直在我脑子里看。",
               "母体在望石左边……不对，我记反了。", "望石……背面。它看不见背面。",
               "别信你看见的方向，都是反的。"]
# 推望石时从石头里传出来的声音（很多人的声音一句一句叠在一起）
PUSH_VOICES = [
    (0.18, "（望石里传出很多人的声音）「……吃饭了吗？」"),
    (0.42, "「……看见了……你也看见了……」"),
    (0.66, "「……别回头，别回头，别回头……」"),
    (0.86, "「……推吧，推吧，推吧——」"),
]

# ---- 数值（单位：格 / 秒）----
V_WALK = 4.6
V_SPRINT = 7.8
STAMINA_DRAIN = 38.0
STAMINA_REGEN = 16.0
STAMINA_IDLE = 24.0

LAMP_R = 1.7
SAN_LAMP = 10.0
SAN_IDLE = 2.0
SAN_SAVED = 12.0

INV_MAX = 3
POTION_MAX = 3
HIDE_TIME = 7.0
HIDE_CD = 5.0
ALERT_TIME = 2.5
RAGE_TIME = 3.5
SPAWN_EVERY = 20.0
MAX_ITEMS = 9
PICK_R = 0.62
PUSH_TIME = 4.0           # 推倒望石要按住的秒数
PUSH_SAN_DRAIN = 10.0     # 推的时候每秒掉的凝视值
FEED_R = 2.6              # 在望石这个半径内凝视值归零 = 把自己喂给母体
BREW_TIME = 3.0           # 熬药要站定几秒
BLIND_SLOW = 0.55         # 闭眼移动速度倍率
BLIND_NOISE_R = 7.0       # 闭眼撞墙的声响半径
STARE_COOL_AFTER = 7.0    # 凝视者盯你超过这么久就移开视线冷却
STARE_COOL_TIME = 3.5
DODGE_TIME = 0.45         # 学乖后的望人侧身躲药水
DODGE_SPEED = 3.6
THROW_RANGE = 9.0         # 药水最远抛物线落点
THROW_HIT_R = 0.72        # 落点溅射半径
LIGHT_BASE = 112          # 亮度图底色：没灯的夜里也还看得清路和大体轮廓


# ======================================================================
# 工具
# ======================================================================
def iso(x, y, z=0.0):
    return ((x - y) * HW + WX0, (x + y) * HH + WY0 - z * ZS)


def _parse_map():
    walls = set()
    spots = {}
    for r, row in enumerate(MAP):
        if len(row) != COLS:
            raise ValueError(f"地图第 {r} 行长度是 {len(row)}，应为 {COLS}")
        for c, ch in enumerate(row):
            if ch == "#":
                walls.add((c, r))
            elif ch != ".":
                spots.setdefault(ch, []).append((c, r))
    return walls, spots


def _center(cell):
    return cell[0] + 0.5, cell[1] + 0.5


def _seg_dist(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    n = dx * dx + dy * dy
    if n <= 1e-9:
        return math.hypot(px - x0, py - y0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / n))
    return math.hypot(px - (x0 + dx * t), py - (y0 + dy * t))


def _font(size, bold=False):
    names = ("msyhbd.ttc", "simhei.ttf") if bold else ("msyh.ttc", "simhei.ttf")
    for n in names:
        try:
            return ImageFont.truetype(rf"C:\Windows\Fonts\{n}", size)
        except Exception:
            continue
    return ImageFont.load_default()


def _load_save():
    try:
        data = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _save_game(data):
    try:
        SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
        SAVE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                             encoding="utf-8")
    except Exception:
        pass


def _fmt_time(sec):
    sec = int(sec)
    return f"{sec // 60:02d}:{sec % 60:02d}"


# ======================================================================
# 纯逻辑（不依赖 tkinter / Pillow）
# ======================================================================
class StalkerSim:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.walls, self.spots = _parse_map()
        self.pillars = set(self.spots.get("O", []))
        self.windows = set(self.spots.get("W", []))
        self.cabinets = set(self.spots.get("B", []))
        self.stone_cells = set(self.spots.get("T", []))
        self.reset()

    # ---------------- 初始化 ----------------
    def reset(self):
        self.doors = {c: False for c in self.spots.get("D", [])}
        px, py = _center(self.spots["P"][0])
        self.player = {"x": px, "y": py, "r": 0.28, "face": math.pi / 2,
                       "stamina": 100.0, "hidden": 0.0, "hide_cd": 0.0,
                       "san": 100.0, "dir": "front", "eyes": False}

        self.enemies = []
        names = list(NAMES)
        self.rng.shuffle(names)
        for i, cell in enumerate(self.spots.get("S", [])):
            self.enemies.append(self._make_enemy("stalker", cell,
                                                 names[i % len(names)]))
        for cell in self.spots.get("M", []):
            self.enemies.append(self._make_enemy("mother", cell, "母体"))
        self.total = sum(1 for e in self.enemies if e["kind"] == "stalker")

        self.lamps = [_center(c) for c in self.spots.get("L", [])]
        self.cauldron = _center(self.spots["C"][0])
        self.hides = [_center(c) for c in self.spots.get("B", [])]
        self.exit = _center(self.spots["E"][0])
        self.stone = _center(self.spots["T"][0])

        self.items = []
        for k in "abc":
            for cell in self.spots.get(k, []):
                x, y = _center(cell)
                self.items.append({"kind": k, "x": x, "y": y})

        self.inv = {"a": 0, "b": 0, "c": 0}
        self.potions = 0
        self.saved = 0
        self.bottles = []
        self.humans = []
        self.noises = []          # 闭眼撞墙的声波圈
        self.log = []
        self.time = 0.0
        self.spawn_t = 14.0
        self.over = None
        self.stare_time = 0.0
        self.thrown = 0
        self.gaze = 0.0           # 当前凝视强度（给暗角/嗡鸣用）
        self.gaze_from = None     # 最强的那个凝视者（给暗角方向用）
        self.pushing = False      # 正在推望石
        self.push_prog = 0.0
        self.push_voiced = {}
        self.brewing = False      # 正在站着熬药
        self.brew_prog = 0.0
        self.learned = 0          # 药水扔空过几次（>0 = 望人都学会躲了）
        self.whiff_t = 0.0        # 扔空后的激怒时间：凝视值掉得快一倍
        self.blind_t = 0.0        # 连续闭眼的秒数
        self.noise_cd = 0.0
        self.whisper = ""
        self.whisper_next = 0.0
        self.say("望山村。望石立在村中央，母体就在石头背面，看着整个村子。")

    def _make_enemy(self, kind, cell, name):
        x, y = _center(cell)
        if kind == "mother":
            # 母体：不移动、不追人，只盯着村子；被它盯上没有缓冲
            return {"kind": "mother", "name": name, "x": x, "y": y, "r": 0.40,
                    "sight": 14.0, "fov": math.radians(62), "dmg": 28.0,
                    "v_walk": 0.0, "v_hunt": 0.0, "turn": 0.55, "stare_slow": 1.0,
                    "state": "idle", "sees": False, "alert": 0.0, "rage": 0.0,
                    "last": None, "face": math.pi / 2, "base_face": math.pi / 2,
                    "path": [], "wait": 0.0, "step": None, "step_t": 0.0,
                    "stare_t": 0.0, "cool": 0.0, "dodge": None, "dodge_t": 0.0,
                    "phase": self.rng.uniform(0, 6.28)}
        return {"kind": "stalker", "name": name, "x": x, "y": y, "r": 0.32,
                "sight": 10.5, "fov": math.radians(55), "dmg": 8.0,
                "v_walk": 1.6, "v_hunt": 3.1, "turn": 1.6, "stare_slow": 0.5,
                "state": "wander", "sees": False, "alert": 0.0, "rage": 0.0,
                "last": None, "face": self.rng.uniform(0, 6.28), "path": [],
                "wait": self.rng.uniform(0.5, 3.0), "step": None, "step_t": 0.0,
                "stare_t": 0.0, "cool": 0.0, "dodge": None, "dodge_t": 0.0,
                "phase": self.rng.uniform(0, 6.28)}

    def say(self, msg):
        self.log.append(msg)
        del self.log[:-8]

    # ---------------- 地形 ----------------
    def blocked(self, cx, cy):
        """挡不挡路"""
        cell = (cx, cy)
        if (cell in self.walls or cell in self.pillars or cell in self.windows
                or cell in self.cabinets or cell in self.stone_cells):
            return True
        return cell in self.doors and not self.doors[cell]

    def opaque(self, cx, cy):
        """挡不挡视线（窗、开了的门不挡）"""
        cell = (cx, cy)
        if (cell in self.walls or cell in self.pillars or cell in self.cabinets
                or cell in self.stone_cells):
            return True
        return cell in self.doors and not self.doors[cell]

    def _hits(self, x, y, r):
        for cy in range(int(y - r), int(y + r) + 1):
            for cx in range(int(x - r), int(x + r) + 1):
                if not self.blocked(cx, cy):
                    continue
                nx = min(max(x, cx), cx + 1)
                ny = min(max(y, cy), cy + 1)
                if (x - nx) ** 2 + (y - ny) ** 2 < r * r:
                    return True
        return False

    def _los(self, x0, y0, x1, y1, ignore=None):
        dist = max(abs(x1 - x0), abs(y1 - y0))
        steps = int(dist / 0.2) + 1
        for i in range(1, steps):
            t = i / steps
            if self.opaque(int(x0 + (x1 - x0) * t), int(y0 + (y1 - y0) * t)):
                return False
        for e in self.enemies:                        # 别的凝视者也挡视线
            if e is ignore:
                continue
            if _seg_dist(e["x"], e["y"], x0, y0, x1, y1) < e["r"] * 0.85:
                return False
        return True

    def ray(self, x, y, ang, maxd):
        """从 (x, y) 沿 ang 打出去，返回被挡住前的距离"""
        dx, dy = math.cos(ang), math.sin(ang)
        t = 0.35
        while t < maxd:
            if self.opaque(int(x + dx * t), int(y + dy * t)):
                return t
            t += 0.2
        return maxd

    def _bfs(self, start, goal):
        if start == goal:
            return []
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == goal:
                break
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (cur[0] + dc, cur[1] + dr)
                if nxt in prev or not (0 <= nxt[0] < COLS and 0 <= nxt[1] < ROWS):
                    continue
                if self.blocked(*nxt):
                    continue
                prev[nxt] = cur
                q.append(nxt)
        if goal not in prev:
            return []
        path, cur = [], goal
        while cur != start:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        return path

    # ---------------- 主循环 ----------------
    def update(self, dt, inp):
        if self.over:
            return
        self.time += dt
        self._update_player(dt, inp)
        if self.over:
            return
        self._update_enemies(dt)
        if self.over:
            return
        self._update_bottles(dt)
        self._update_world(dt)

    # ---------------- 玩家 ----------------
    def _update_player(self, dt, inp):
        p = self.player
        if p["hide_cd"] > 0:
            p["hide_cd"] = max(0.0, p["hide_cd"] - dt)
        if self.noise_cd > 0:
            self.noise_cd = max(0.0, self.noise_cd - dt)

        if p["hidden"] > 0:
            p["hidden"] -= dt
            p["eyes"] = False
            p["stamina"] = min(100.0, p["stamina"] + STAMINA_IDLE * dt)
            if p["hidden"] <= 0:
                p["hidden"] = 0.0
                p["hide_cd"] = HIDE_CD
                self.say("柜子里太闷，你还是推开了门。")
            return

        dx, dy = inp.get("dx", 0.0), inp.get("dy", 0.0)
        eyes = bool(inp.get("eyes")) and not self.pushing and not self.brewing
        p["eyes"] = eyes
        if eyes:
            self.blind_t += dt
            if self.blind_t > 4.5 and self.time >= self.whisper_next:
                self.whisper_next = self.time + 2.6
                self.whisper = self.rng.choice(WHISPERS)
                self.say(f"耳边有人轻声说：「{self.whisper}」")
        else:
            self.blind_t = 0.0
            self.whisper = ""

        skip_interact = False
        if self.pushing:
            if dx or dy or inp.get("interact"):
                self.pushing = False
                self.push_prog = 0.0
                skip_interact = True
                self.say("你松开了手。望石还在那里。")
            else:
                self.push_prog += dt / PUSH_TIME
                p["san"] = max(0.0, p["san"] - PUSH_SAN_DRAIN * dt)
                for k, msg in PUSH_VOICES:
                    if not self.push_voiced.get(k) and self.push_prog >= k:
                        self.push_voiced[k] = True
                        self.say(msg)
                if p["san"] <= 0:
                    self._stone_falls(zero=True)
                elif self.push_prog >= 1.0:
                    self._stone_falls(zero=False)
                return                                    # 推的时候做不了别的

        if self.brewing:
            if dx or dy:
                self.brewing = False
                self.brew_prog = 0.0
                self.say("你走开了——这一锅材料全废了。")
            else:
                self.brew_prog += dt / BREW_TIME
                if self.brew_prog >= 1.0:
                    self.brewing = False
                    self.brew_prog = 0.0
                    self.potions += 1
                    self.say(f"坩埚咕嘟了一声，炼出一瓶醒神药水（{self.potions}/{POTION_MAX}）。")
                return                                    # 熬药时不能动

        if dx or dy:
            n = math.hypot(dx, dy)
            dx, dy = dx / n, dy / n
            p["face"] = math.atan2(dy, dx)
            sx, sy = dx - dy, dx + dy          # 屏幕方向
            if abs(sy) >= abs(sx):
                p["dir"] = "front" if sy > 0 else "back"
            else:
                p["dir"] = "right" if sx > 0 else "left"
            sprint = bool(inp.get("sprint")) and p["stamina"] > 1.0 and not eyes
            v = (V_SPRINT if sprint else V_WALK) * (BLIND_SLOW if eyes else 1.0)
            if sprint:
                p["stamina"] = max(0.0, p["stamina"] - STAMINA_DRAIN * dt)
            else:
                p["stamina"] = min(100.0, p["stamina"] + STAMINA_REGEN * dt)
            hit = self._move(p, dx * v * dt, dy * v * dt)
            if eyes and hit and self.noise_cd <= 0:
                self.noise_cd = 0.7
                self._make_noise(p["x"], p["y"])
        else:
            p["stamina"] = min(100.0, p["stamina"] + STAMINA_IDLE * dt)

        if inp.get("interact") and not skip_interact:
            self._interact()

        target = inp.get("throw")
        if target and self.potions > 0 and not self.brewing:
            self._throw_at(target)

    def _throw_at(self, target):
        """抛物线扔药水：落点就是鼠标指的地方（最远 THROW_RANGE 格）"""
        p = self.player
        tx, ty = target
        if abs(tx - p["x"]) < 1e-6 and abs(ty - p["y"]) < 1e-6:
            tx, ty = p["x"] + math.cos(p["face"]) * 3.5, p["y"] + math.sin(p["face"]) * 3.5
        d = math.hypot(tx - p["x"], ty - p["y"])
        if d > THROW_RANGE:
            tx = p["x"] + (tx - p["x"]) * THROW_RANGE / d
            ty = p["y"] + (ty - p["y"]) * THROW_RANGE / d
            d = THROW_RANGE
        d = max(d, 1.0)
        self.bottles.append({"x0": p["x"], "y0": p["y"], "tx": tx, "ty": ty,
                             "x": p["x"], "y": p["y"], "z": 0.5,
                             "t": 0.0, "T": max(0.28, d / 10.0),
                             "h": 0.8 + 0.10 * d})
        self.potions -= 1
        self.thrown += 1
        if self.learned:                                  # 学乖过的望人会侧身躲
            self._stalkers_dodge(tx, ty)

    def _stalkers_dodge(self, tx, ty):
        p = self.player
        ang = math.atan2(ty - p["y"], tx - p["x"])
        for e in self.enemies:
            if e["kind"] != "stalker" or e["cool"] > 0:
                continue
            if math.hypot(e["x"] - tx, e["y"] - ty) > 2.2:
                continue
            for sgn in (1.0, -1.0):
                ddx, ddy = -math.sin(ang) * sgn, math.cos(ang) * sgn
                if not self._hits(e["x"] + ddx, e["y"] + ddy, e["r"]):
                    e["dodge"] = (ddx, ddy)
                    e["dodge_t"] = DODGE_TIME
                    self.say(f"{e['name']} 侧身躲开了——它学聪明了。")
                    break

    def _make_noise(self, x, y):
        """闭眼撞墙：声响把附近的望人引过来"""
        self.noises.append({"x": x, "y": y, "t": 0.0})
        del self.noises[:-4]
        self.say("你撞到了东西，声响在夜里传得很远。")
        for e in self.enemies:
            if e["kind"] != "stalker":
                continue
            if math.hypot(e["x"] - x, e["y"] - y) < BLIND_NOISE_R and not e["sees"]:
                e["alert"] = max(e["alert"], 1.6)
                e["last"] = (x, y)
                e["cool"] = 0.0
                e["stare_t"] = 0.0
                e["path"] = []

    def _interact(self):
        p = self.player
        if math.hypot(self.stone[0] - p["x"], self.stone[1] - p["y"]) < 1.55:
            self.pushing = True
            self.push_prog = 0.0
            self.push_voiced = {}
            self.say("你把手按在望石上。它在看你——别松手，别移动。")
            return
        for cell, opened in list(self.doors.items()):
            cx, cy = _center(cell)
            if math.hypot(cx - p["x"], cy - p["y"]) < 1.35:
                if opened and any(math.hypot(e["x"] - cx, e["y"] - cy) < 0.9
                                  for e in self.enemies):
                    self.say("它就卡在门口，门关不上。")
                    return
                self.doors[cell] = not opened
                self.say("门开了。" if not opened else "你把门关上了。")
                return
        cx, cy = self.cauldron
        if math.hypot(cx - p["x"], cy - p["y"]) < 1.4:
            if self.brewing:
                return
            missing = [ITEM_NAME[k] for k in "abc" if self.inv[k] < 1]
            if self.potions >= POTION_MAX:
                self.say("药水已经带满了，先用掉再熬。")
            elif missing:
                self.say("材料不够，还缺：" + "、".join(missing))
            else:
                for k in "abc":
                    self.inv[k] -= 1
                self.brewing = True
                self.brew_prog = 0.0
                self.say("你把材料倒进坩埚，站定别动——这一锅要熬一会儿。")
            return
        for hx, hy in self.hides:
            if math.hypot(hx - p["x"], hy - p["y"]) < 1.35:
                if p["hide_cd"] > 0:
                    self.say("刚才躲过，柜门还卡着。")
                else:
                    p["hidden"] = HIDE_TIME
                    p["x"], p["y"] = hx, hy
                    self.say("你缩进柜子，从缝里往外看。")
                return

    def _move(self, o, mx, my):
        r = o["r"]
        hit = False
        nx = o["x"] + mx
        if not self._hits(nx, o["y"], r):
            o["x"] = nx
        else:
            hit = True
        ny = o["y"] + my
        if not self._hits(o["x"], ny, r):
            o["y"] = ny
        else:
            hit = True
        return hit

    # ---------------- 凝视者 ----------------
    def in_lamp(self, x, y):
        return any(math.hypot(lx - x, ly - y) < LAMP_R for lx, ly in self.lamps)

    def _sees(self, e, p):
        d = math.hypot(p["x"] - e["x"], p["y"] - e["y"])
        if d > e["sight"]:
            return False, d
        ang = math.atan2(p["y"] - e["y"], p["x"] - e["x"])
        diff = abs((ang - e["face"] + math.pi) % (2 * math.pi) - math.pi)
        if diff > e["fov"]:
            return False, d
        return self._los(e["x"], e["y"], p["x"], p["y"], ignore=e), d

    def _turn(self, e, target, dt, speed=1.0):
        diff = (target - e["face"] + math.pi) % (2 * math.pi) - math.pi
        step = e["turn"] * dt * speed
        if abs(diff) <= step:
            e["face"] = target
        else:
            e["face"] += step if diff > 0 else -step

    def _update_enemies(self, dt):
        p = self.player
        lit = self.in_lamp(p["x"], p["y"])
        danger = 0.0
        self.gaze_from = None
        if self.whiff_t > 0:
            self.whiff_t = max(0.0, self.whiff_t - dt)

        for e in self.enemies:
            mother = e["kind"] == "mother"

            if not mother and e["dodge_t"] > 0:      # 学乖的望人：侧身躲药水
                e["dodge_t"] -= dt
                if e["dodge_t"] > 0:
                    self._move(e, e["dodge"][0] * DODGE_SPEED * dt,
                               e["dodge"][1] * DODGE_SPEED * dt)
                else:
                    e["dodge"] = None
                    e["alert"] = 0.0
                    e["last"] = None
                    e["cool"] = STARE_COOL_TIME * 0.8   # 躲完顺势移开视线
                e["sees"] = False
                e["state"] = "dodge"
                continue

            sees, d = self._sees(e, p)
            cornered = p["hidden"] > 0 and d < e["r"] + p["r"] + 0.3
            if cornered:
                sees = True                       # 柜子被堵住了
            elif lit:
                sees = False                      # 灯下它看不见你

            if not mother:                        # 盯久了会移开视线，冷却时换位置
                if e["cool"] > 0:
                    e["cool"] = max(0.0, e["cool"] - dt)
                    e["stare_t"] = 0.0
                    sees = False
                elif sees:
                    e["stare_t"] += dt
                    if e["stare_t"] > STARE_COOL_AFTER:
                        e["stare_t"] = 0.0
                        e["cool"] = STARE_COOL_TIME
                        e["alert"] = 0.0
                        e["last"] = None
                        e["path"] = []
                        e["wait"] = 0.0
                        sees = False
                else:
                    e["stare_t"] = max(0.0, e["stare_t"] - dt * 0.5)
            e["sees"] = sees

            if sees:
                e["alert"] = ALERT_TIME
                e["last"] = (p["x"], p["y"])
            elif mother:
                e["alert"] = 0.0
                e["last"] = None
            else:
                e["alert"] = max(0.0, e["alert"] - dt)
                if e["alert"] <= 0:
                    e["last"] = None
            if e["rage"] > 0:
                e["rage"] = max(0.0, e["rage"] - dt)

            if mother:                            # 母体不移动，只慢慢把头转向你
                if sees:
                    e["state"] = "stare"
                    self._turn(e, math.atan2(p["y"] - e["y"], p["x"] - e["x"]), dt,
                               speed=2.2 if e["rage"] > 0 else 1.0)
                else:
                    e["state"] = "idle"
                    e["face"] = e["base_face"] + 0.42 * math.sin(
                        self.time * 0.26 + e["phase"])
            elif sees or e["alert"] > 0:
                tx, ty = (p["x"], p["y"]) if sees else e["last"]
                speed = e["v_hunt"] * (1.35 if e["rage"] > 0 else 1.0)
                if sees:
                    speed *= e["stare_slow"]       # 盯着你的时候，它走得慢
                e["state"] = "stare" if sees else "hunt"
                self._steer(e, tx, ty, speed, dt)
                self._turn(e, math.atan2(ty - e["y"], tx - e["x"]), dt)
            else:
                e["state"] = "wander"
                self._wander(e, dt)

            if not mother:                        # 光里它进不来（母体不动，不受此限）
                for lx, ly in self.lamps:
                    dd = math.hypot(e["x"] - lx, e["y"] - ly)
                    lim = LAMP_R + e["r"]
                    if 0.01 < dd < lim:
                        e["x"] = lx + (e["x"] - lx) / dd * lim
                        e["y"] = ly + (e["y"] - ly) / dd * lim

            if sees:
                k = 1.0 - d / e["sight"]
                base = e["dmg"] * (0.45 + 0.55 * k)
                if mother and e["rage"] > 0:
                    base *= 1.4
                ang = math.atan2(e["y"] - p["y"], e["x"] - p["x"])
                diff = abs((ang - p["face"] + math.pi) % (2 * math.pi) - math.pi)
                if diff < math.radians(60):
                    base *= 1.5                    # 你也在看它，掉得更快
                if self.whiff_t > 0:
                    base *= 2.0                    # 药水扔空，被激怒了
                danger += base
                if self.gaze_from is None or base > self.gaze_from[1]:
                    self.gaze_from = (e, base)
                if d < e["r"] + p["r"] + 0.05:
                    self._lose("caught", e)
                    return

        self.gaze = danger
        if danger > 0:
            if not p.get("eyes"):
                p["san"] -= danger * dt            # 闭着眼：凝视值不掉
            self.stare_time += dt
        else:
            p["san"] = min(100.0, p["san"] + (SAN_LAMP if lit else SAN_IDLE) * dt)
        if p["san"] <= 0:
            p["san"] = 0.0
            if self.pushing:
                self._stone_falls(zero=True)            # 推倒望石时凝视值归零
            elif math.hypot(p["x"] - self.stone[0], p["y"] - self.stone[1]) < FEED_R:
                self._lose("feed", None)                # 在望石前把自己喂给母体
            else:
                self._lose("san", None)

    def _steer(self, e, tx, ty, speed, dt):
        start = (int(e["x"]), int(e["y"]))
        goal = (int(tx), int(ty))
        gx, gy = tx, ty
        if start != goal:
            e["step_t"] -= dt
            if e["step"] is None or e["step_t"] <= 0:
                path = self._bfs(start, goal)
                e["step"] = path[0] if path else None
                e["step_t"] = 0.35
            if e["step"] is not None:
                gx, gy = _center(e["step"])
        dx, dy = gx - e["x"], gy - e["y"]
        n = math.hypot(dx, dy)
        if n > 0.02:
            step = min(n, speed * dt)
            self._move(e, dx / n * step, dy / n * step)

    def _wander(self, e, dt):
        if not e["path"]:
            e["wait"] -= dt
            if e["wait"] > 0:
                return
            target = self._random_floor()
            e["path"] = self._bfs((int(e["x"]), int(e["y"])), target)
            e["wait"] = self.rng.uniform(1.5, 4.0)
            if not e["path"]:
                return
        wp = e["path"][0]
        gx, gy = _center(wp)
        dx, dy = gx - e["x"], gy - e["y"]
        n = math.hypot(dx, dy)
        step = e["v_walk"] * dt
        if n <= step:
            e["path"].pop(0)
        else:
            self._move(e, dx / n * step, dy / n * step)
        if n > 0.02:                                # 朝前走，同时左右扫视
            base = math.atan2(dy, dx)
            sweep = 0.55 * math.sin(self.time * 1.1 + e["phase"])
            self._turn(e, base + sweep, dt)

    def _random_floor(self):
        for _ in range(80):
            c = self.rng.randrange(1, COLS - 1)
            r = self.rng.randrange(1, ROWS - 1)
            if self.blocked(c, r):
                continue
            x, y = _center((c, r))
            if self.in_lamp(x, y):
                continue
            if any(math.hypot(x - sx, y - sy) < 1.6
                   for sx, sy in [self.cauldron, self.exit] + self.hides):
                continue
            return (c, r)
        return (int(self.player["x"]), int(self.player["y"]))

    # ---------------- 药水 ----------------
    def _update_bottles(self, dt):
        p = self.player
        for b in list(self.bottles):
            b["t"] += dt
            k = min(1.0, b["t"] / b["T"])
            b["x"] = b["x0"] + (b["tx"] - b["x0"]) * k
            b["y"] = b["y0"] + (b["ty"] - b["y0"]) * k
            b["z"] = 0.3 + 4.0 * b["h"] * k * (1.0 - k)      # 抛物线
            if k < 1.0:
                continue
            self.bottles.remove(b)
            hit_any = False
            for e in list(self.enemies):
                if math.hypot(e["x"] - b["tx"], e["y"] - b["ty"]) > THROW_HIT_R + e["r"] * 0.5:
                    continue
                hit_any = True
                if e["kind"] == "mother":
                    e["rage"] = RAGE_TIME
                    self.say("药水泼在母体身上，瞬间蒸发了——它转过来盯着你。")
                else:
                    self.enemies.remove(e)
                    self.humans.append({"x": e["x"], "y": e["y"], "t": 0.0, "warn_cd": 4.0,
                                        "name": e["name"],
                                        "line": SAVED_LINES[sum(map(ord, e["name"])) % len(SAVED_LINES)]})
                    self.saved += 1
                    p["san"] = min(100.0, p["san"] + SAN_SAVED)
                    self.say(f"{e['name']} 眨了眨眼，变回了人。（{self.saved}/{self.total}）")
                    if self.saved >= self.total:
                        self.say("望人都变回了人。村口一直开着——去推望石，或者离开。")
            if not hit_any:
                self._on_whiff(b["tx"], b["ty"])

    def _on_whiff(self, x, y):
        """药水扔空：被激怒（凝视值掉快一倍），望人立刻转向你、主动靠近；从此学会躲药水"""
        self.say("药水摔碎在地上，没溅到任何人。")
        first = self.learned == 0
        self.learned += 1
        self.whiff_t = 3.0
        p = self.player
        for e in self.enemies:
            if e["kind"] != "stalker":
                continue
            e["dodge_t"] = 0.0
            e["dodge"] = None
            if math.hypot(e["x"] - x, e["y"] - y) < 8.0:
                e["alert"] = ALERT_TIME
                e["last"] = (p["x"], p["y"])
                e["cool"] = 0.0
                e["stare_t"] = 0.0
                e["path"] = []
        if first:
            self.say("望人们记住了药水的味道——下一次，它们会侧身躲开。")

    # ---------------- 场景 ----------------
    def _update_world(self, dt):
        p = self.player
        if p["hidden"] == 0.0:
            for it in list(self.items):
                if math.hypot(it["x"] - p["x"], it["y"] - p["y"]) < PICK_R:
                    if self.inv[it["kind"]] < INV_MAX:
                        self.inv[it["kind"]] += 1
                        self.items.remove(it)
                        self.say(f"捡到{ITEM_NAME[it['kind']]}（{self.inv[it['kind']]}/{INV_MAX}）")

        for h in list(self.humans):
            h["t"] += dt
            h["warn_cd"] = h.get("warn_cd", 3.0) - dt
            if h["warn_cd"] <= 0:
                if any(math.hypot(e["x"] - h["x"], e["y"] - h["y"]) < 5.0
                       for e in self.enemies):
                    h["warn_cd"] = 5.5
                    self.say(f"{h['name']} 压低声音：「那边……有东西在看。」")
                else:
                    h["warn_cd"] = 2.0
            if h["t"] > 16.0:
                self.humans.remove(h)
                self.say(f"{h['name']} 朝村口走了。")
                continue

        for nz in list(self.noises):
            nz["t"] += dt
            if nz["t"] > 1.2:
                self.noises.remove(nz)

        self.spawn_t -= dt
        if self.spawn_t <= 0:
            self.spawn_t = SPAWN_EVERY
            if len(self.items) < MAX_ITEMS:
                x, y = _center(self._random_floor())
                if all(math.hypot(x - i["x"], y - i["y"]) > 1.2 for i in self.items):
                    self.items.append({"kind": self.rng.choice("abc"), "x": x, "y": y})

        if (p["hidden"] == 0.0 and not self.pushing
                and math.hypot(p["x"] - self.exit[0], p["y"] - self.exit[1]) < 0.75):
            self.over = ("leave", None)               # 不推望石，自己离开
            self.say("你走出了村口。可你的凝视值没有归零。")

    def _lose(self, reason, enemy):
        self.pushing = False
        if reason == "caught":
            self.over = ("caught", enemy)
            self.say(f"{enemy['name']}走到你面前，很轻地叫了你的名字。")
        elif reason == "feed":
            self.over = ("feed", None)
            self.say("你没有动。母体看着你，一直看到最后一点凝视值也归零。")
        else:
            self.over = ("san", None)
            self.say("你不再害怕了。你只是很想让某个人也看看你。")

    def _stone_falls(self, zero):
        """望石倒下。zero=True：最后一刻你自己也归零了。"""
        p = self.player
        self.pushing = False
        self.push_prog = 1.0
        if zero:
            self.over = ("stone_zero", None)
            self.say("望石倒下的那一刻，你的凝视值归零了。")
            return
        for e in list(self.enemies):
            if e["kind"] == "stalker":
                self.enemies.remove(e)
                self.humans.append({"x": e["x"], "y": e["y"], "t": 0.0, "warn_cd": 4.0,
                                    "name": e["name"],
                                    "line": SAVED_LINES[sum(map(ord, e["name"])) % len(SAVED_LINES)]})
                self.saved += 1
        self.enemies = [e for e in self.enemies if e["kind"] != "mother"]
        self.saved = self.total
        self.over = ("stone", None)
        self.say("望石倒了。所有望人都变回了人，母体也消失了。")


# ======================================================================
# 2.5D 渲染（Pillow 离屏画）
# ======================================================================
class IsoRenderer:
    SPR_K = 1.75                                  # 纸片人放大倍数：再也不是一个小点点了

    def __init__(self, sim):
        self.sim = sim
        self.f11 = _font(12)
        self.f13 = _font(14)
        self.f16b = _font(17, True)
        self.f24b = _font(26, True)
        self.cam_x = self.cam_y = 0                   # 镜头（视野在世界像素图上的左上角）
        self.base = self._floor()                     # 整张地图的地面（世界尺寸）
        self.light0 = self._light()                   # 整张地图的静态光照
        self.spr = self._sprites()
        self.endings_seen = set()                     # 已解锁的四个结局（由 StalkerGame 灌入）
        self.blur_soft = {}                           # 远处模糊：它越清晰，你越危险
        self.blur_hard = {}
        for k, v in self.spr.items():
            if isinstance(v, Image.Image):
                self.blur_soft[k] = v.filter(ImageFilter.GaussianBlur(1.8))
                self.blur_hard[k] = v.filter(ImageFilter.GaussianBlur(3.6))

    # ---------------- 镜头 ----------------
    @staticmethod
    def camera_for(px, py):
        sx, sy = iso(px, py)
        cx = max(0, min(WORLD_W - VIEW_W, int(round(sx - VIEW_W / 2))))
        cy = max(0, min(WORLD_H - VIEW_H, int(round(sy - VIEW_H / 2))))
        return cx, cy

    def _s(self, x, y, z=0.0):
        """世界坐标 → 当前这一帧的画面坐标（已减去镜头偏移）"""
        sx, sy = iso(x, y, z)
        return (sx - self.cam_x, sy - self.cam_y)

    def _vis(self, x, y, pad=130):
        """粗筛：这一格在不在画面附近（屏幕外的不画，大地图才跑得动）"""
        sx, sy = iso(x, y)
        sx -= self.cam_x
        sy -= self.cam_y
        return -pad <= sx <= VIEW_W + pad and -pad <= sy <= VIEW_H + pad

    # ---------------- 静态 ----------------
    def _floor(self):
        img = Image.new("RGBA", (WORLD_W, WORLD_H), (6, 8, 11, 255))
        d = ImageDraw.Draw(img)
        for r in range(ROWS):
            for c in range(COLS):
                if (c, r) in self.sim.walls:
                    continue
                pts = [iso(c, r), iso(c + 1, r), iso(c + 1, r + 1), iso(c, r + 1)]
                d.polygon(pts, fill=(70, 82, 102) if (c + r) % 2 == 0 else (60, 70, 88))
                d.line(pts + [pts[0]], fill=(92, 108, 130), width=1)
        return img

    def _add_glow(self, L, cx, cy, rx, ry, peak, power=1.5, steps=10):
        """在 L 上叠一圈光：中心 peak，边缘回到 LIGHT_BASE（只画包围盒，快）"""
        x0, y0 = max(0, int(cx - rx) - 2), max(0, int(cy - ry) - 2)
        x1, y1 = min(WORLD_W, int(cx + rx) + 3), min(WORLD_H, int(cy + ry) + 3)
        if x1 <= x0 or y1 <= y0:
            return L
        small = Image.new("L", (x1 - x0, y1 - y0), LIGHT_BASE)
        gd = ImageDraw.Draw(small)
        ox, oy = cx - x0, cy - y0
        for i in range(steps, 0, -1):
            k = i / steps
            v = int(LIGHT_BASE + (peak - LIGHT_BASE) * (1 - k) ** power)
            gd.ellipse((ox - rx * k, oy - ry * k, ox + rx * k, oy + ry * k), fill=v)
        box = (x0, y0, x1, y1)
        L.paste(ImageChops.lighter(L.crop(box), small), box)
        return L

    def _light(self):
        L = Image.new("L", (WORLD_W, WORLD_H), LIGHT_BASE)
        for lx, ly in self.sim.lamps:
            sx, sy = iso(lx, ly)
            self._add_glow(L, sx, sy, 4.6 * HW, 4.6 * HH, 255, 1.7, 12)
        cx, cy = iso(*self.sim.cauldron)
        self._add_glow(L, cx, cy, 2.0 * HW, 2.0 * HH, 205, 1.5, 8)
        sx, sy = iso(*self.sim.stone)                 # 望石自己发着光：地面一圈 + 碑身一柱
        self._add_glow(L, sx, sy, 3.4 * HW, 3.4 * HH, 205, 1.5, 10)
        self._add_glow(L, sx, sy - 60, 1.3 * HW, 3.6 * HH, 230, 1.4, 9)
        return L

    def _sprites(self):
        S = {}

        def blank(w, h):
            return Image.new("RGBA", (w, h), (0, 0, 0, 0))

        for name in ("front", "back", "left", "right"):
            im = blank(30, 54)
            d = ImageDraw.Draw(im)
            d.ellipse((9, 3, 21, 15), fill=(232, 244, 255), outline=(109, 200, 255), width=2)
            d.polygon([(8, 16), (22, 16), (26, 40), (4, 40)], fill=(52, 78, 112),
                      outline=(109, 200, 255))
            d.rectangle((9, 40, 13, 51), fill=(36, 52, 74))
            d.rectangle((17, 40, 21, 51), fill=(36, 52, 74))
            if name == "front":
                d.ellipse((12, 7, 14, 9), fill=(20, 30, 44))
                d.ellipse((16, 7, 18, 9), fill=(20, 30, 44))
            elif name == "left":
                d.ellipse((10, 7, 12, 9), fill=(20, 30, 44))
            elif name == "right":
                d.ellipse((18, 7, 20, 9), fill=(20, 30, 44))
            else:
                d.line((11, 12, 19, 12), fill=(150, 190, 220), width=1)
            S["you_" + name] = im

        im = blank(36, 60)                            # 凝视者：脸永远朝镜头
        d = ImageDraw.Draw(im)
        d.polygon([(9, 30), (27, 30), (30, 54), (6, 54)], fill=(28, 20, 40),
                  outline=(157, 123, 216))
        d.ellipse((4, 5, 32, 33), fill=(36, 26, 51), outline=(157, 123, 216), width=2)
        d.ellipse((10, 12, 26, 27), fill=(243, 236, 255))
        S["stalker"] = im
        S["stalker_eye"] = (18, 19)                   # 眼白中心（精灵坐标）

        im = blank(48, 68)                            # 母体
        d = ImageDraw.Draw(im)
        d.polygon([(11, 42), (37, 42), (41, 64), (7, 64)], fill=(22, 11, 28),
                  outline=(255, 79, 115))
        d.ellipse((4, 6, 44, 46), fill=(29, 15, 36), outline=(255, 79, 115), width=3)
        d.ellipse((16, 18, 32, 34), fill=(243, 236, 255))
        d.ellipse((8, 11, 17, 20), fill=(243, 236, 255))
        d.ellipse((31, 11, 40, 20), fill=(243, 236, 255))
        S["mother"] = im
        S["mother_eye"] = [(24, 26), (12, 15), (35, 15)]

        im = blank(30, 54)                            # 变回的人
        d = ImageDraw.Draw(im)
        d.ellipse((9, 3, 21, 15), fill=(242, 201, 164), outline=(180, 140, 110))
        d.polygon([(8, 16), (22, 16), (25, 40), (5, 40)], fill=(120, 110, 100),
                  outline=(180, 140, 110))
        d.rectangle((9, 40, 13, 51), fill=(70, 64, 58))
        d.rectangle((17, 40, 21, 51), fill=(70, 64, 58))
        d.ellipse((12, 7, 14, 9), fill=(40, 30, 24))
        d.ellipse((16, 7, 18, 9), fill=(40, 30, 24))
        S["human"] = im
        # 统一放大：小纸片人太小了，放大 1.75 倍才看得清脸和身体
        K = self.SPR_K
        for k, v in list(S.items()):
            if isinstance(v, Image.Image):
                S[k] = v.resize((max(1, round(v.width * K)), max(1, round(v.height * K))),
                                Image.LANCZOS)
        S["stalker_eye"] = (round(18 * K), round(19 * K))
        S["mother_eye"] = [(round(24 * K), round(26 * K)),
                           (round(12 * K), round(15 * K)),
                           (round(35 * K), round(15 * K))]
        return S

    # ---------------- 小工具 ----------------
    def _cube(self, d, x, y, w, h, top, left, right, z0=0.0):
        p = [self._s(x, y, z0), self._s(x + w, y, z0), self._s(x + w, y + w, z0),
             self._s(x, y + w, z0)]
        t = [self._s(x, y, z0 + h), self._s(x + w, y, z0 + h), self._s(x + w, y + w, z0 + h),
             self._s(x, y + w, z0 + h)]
        d.polygon([t[3], t[2], p[2], p[3]], fill=left)
        d.polygon([t[2], t[1], p[1], p[2]], fill=right)
        d.polygon(t, fill=top)

    def _paste(self, img, spr, x, y, z=0.0, alpha=1.0):
        sx, sy = self._s(x, y, z)
        if alpha < 1.0:
            spr = spr.copy()
            spr.putalpha(spr.getchannel("A").point(lambda a: int(a * alpha)))
        img.paste(spr, (int(sx - spr.width / 2), int(sy - spr.height + 5)), spr)

    def _cone_pts(self, e):
        pts = []
        n = 24
        for i in range(n + 1):
            ang = e["face"] - e["fov"] + 2 * e["fov"] * i / n
            r = self.sim.ray(e["x"], e["y"], ang, e["sight"])
            pts.append(self._s(e["x"] + math.cos(ang) * r, e["y"] + math.sin(ang) * r, 0.3))
        pts.append(self._s(e["x"], e["y"], 0.3))
        return pts

    # ---------------- 一帧 ----------------
    def render(self, mode, t):
        sim = self.sim
        p = sim.player
        self.cam_x, self.cam_y = self.camera_for(p["x"], p["y"])
        img = self.base.crop((self.cam_x, self.cam_y,
                              self.cam_x + VIEW_W, self.cam_y + VIEW_H))

        # 视线锥：只画它当前盯着的区域
        cone = Image.new("RGBA", (VIEW_W, VIEW_H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cone)
        stx, sty = sim.stone                             # 望石脚下的一圈微光
        glow = []
        for i in range(18):
            a = i * 2 * math.pi / 18
            glow.append(self._s(stx + math.cos(a) * 1.45, sty + math.sin(a) * 1.45, 0.02))
        cd.polygon(glow, fill=(157, 123, 216, 46))
        for e in sim.enemies:
            hot = e["sees"]
            cd.polygon(self._cone_pts(e),
                       fill=(255, 60, 95, 92 if hot else 44))
        for b in sim.bottles:                            # 药水抛物线落点
            lx, ly = self._s(b["tx"], b["ty"])
            cd.ellipse((lx - 13, ly - 7, lx + 13, ly + 7),
                       outline=(94, 228, 208, 190), width=2)
        img = Image.alpha_composite(img, cone)
        d = ImageDraw.Draw(img)

        # 按深度排序画立体物（只收画面附近的）
        items = []
        for cell in sim.walls:
            if self._vis(cell[0] + 0.5, cell[1] + 0.5):
                items.append((cell[0] + cell[1] + 1.0, 0, "wall", cell))
        for cell in sim.windows:
            if self._vis(cell[0] + 0.5, cell[1] + 0.5):
                items.append((cell[0] + cell[1] + 1.0, 0, "window", cell))
        for cell in sim.pillars:
            if self._vis(cell[0] + 0.5, cell[1] + 0.5):
                items.append((cell[0] + cell[1] + 1.0, 0, "pillar", cell))
        for cell in sim.cabinets:
            if self._vis(cell[0] + 0.5, cell[1] + 0.5):
                items.append((cell[0] + cell[1] + 1.0, 0, "cabinet", cell))
        for cell, opened in sim.doors.items():
            if self._vis(cell[0] + 0.5, cell[1] + 0.5):
                items.append((cell[0] + cell[1] + 1.0, 0, "door", (cell, opened)))
        items.append((sim.cauldron[0] + sim.cauldron[1], 1, "cauldron", None))
        items.append((sim.stone[0] + sim.stone[1], 1, "stone", None))
        for lx, ly in sim.lamps:
            if self._vis(lx, ly):
                items.append((lx + ly, 1, "lamp", (lx, ly)))
        for it in sim.items:
            if self._vis(it["x"], it["y"]):
                items.append((it["x"] + it["y"], 1, "item", it))
        for h in sim.humans:
            if self._vis(h["x"], h["y"]):
                items.append((h["x"] + h["y"], 2, "human", h))
        for e in sim.enemies:
            if self._vis(e["x"], e["y"]):
                items.append((e["x"] + e["y"], 2, "enemy", e))
        for b in sim.bottles:
            items.append((b["x"] + b["y"], 2, "bottle", b))
        items.append((p["x"] + p["y"], 2, "you", p))
        items.sort(key=lambda it: (it[0], it[1]))

        light = self.light0.crop((self.cam_x, self.cam_y,
                                  self.cam_x + VIEW_W, self.cam_y + VIEW_H))
        ld = ImageDraw.Draw(light)
        psx, psy = self._s(p["x"], p["y"])
        for i in range(6, 0, -1):                      # 你自己带一点微光
            rr = 1.5 * i / 6
            v = int(LIGHT_BASE + (215 - LIGHT_BASE) * (1 - i / 6) ** 1.5)
            ld.ellipse((psx - rr * HW, psy - rr * HH, psx + rr * HW, psy + rr * HH),
                       fill=v)

        for _, _, kind, obj in items:
            if kind == "wall":
                c, r = obj
                self._cube(d, c, r, 1.0, 1.0, (88, 104, 124), (54, 64, 80), (68, 82, 100))
            elif kind == "window":
                c, r = obj
                self._cube(d, c, r, 1.0, 1.0, (88, 104, 124), (54, 64, 80), (68, 82, 100))
                self._window(d, c, r)
            elif kind == "pillar":
                c, r = obj
                self._cube(d, c + 0.3, r + 0.3, 0.4, 1.15, (104, 122, 144),
                           (62, 74, 92), (78, 92, 112))
            elif kind == "cabinet":
                c, r = obj
                self._cube(d, c + 0.1, r + 0.1, 0.8, 1.0, (112, 90, 68),
                           (70, 56, 42), (88, 70, 52))
                a = self._s(c + 0.5, r + 0.9, 0.1)
                b = self._s(c + 0.5, r + 0.9, 0.9)
                d.line([a, b], fill=(36, 28, 20), width=2)
            elif kind == "door":
                cell, opened = obj
                c, r = cell
                if opened:
                    self._cube(d, c + 0.42, r, 0.16, 1.0, (124, 92, 66),
                               (82, 60, 44), (100, 74, 52))
                    a, b = self._s(c, r + 0.5), self._s(c + 1, r + 0.5)
                    d.line([a, b], fill=(92, 72, 52), width=2)
                else:
                    self._cube(d, c, r, 1.0, 1.0, (134, 98, 68), (88, 64, 46),
                               (106, 76, 54))
                    a = self._s(c + 0.5, r + 1.0, 0.45)
                    d.ellipse((a[0] - 3, a[1] - 3, a[0] + 3, a[1] + 3),
                              fill=(200, 170, 110))
            elif kind == "cauldron":
                cx, cy = self._s(*sim.cauldron)
                d.ellipse((cx - 20, cy - 12, cx + 20, cy + 12), fill=(15, 42, 39),
                          outline=(79, 224, 192), width=2)
                d.ellipse((cx - 14, cy - 9, cx + 14, cy + 7), fill=(26, 74, 66))
                d.text((cx - 14, cy + 14), "坩埚", font=self.f11, fill=(79, 224, 192))
            elif kind == "stone":
                self._stone(d, t)
            elif kind == "lamp":
                lx, ly = obj
                self._cube(d, lx - 0.08, ly - 0.08, 0.16, 0.95, (160, 148, 114),
                           (104, 96, 74), (128, 118, 92))
                sx, sy = self._s(lx, ly, 1.05)
                d.ellipse((sx - 9, sy - 9, sx + 9, sy + 9), fill=(255, 217, 138))
            elif kind == "item":
                self._item(d, obj, t)
            elif kind == "human":
                al = 1.0 if obj["t"] <= 14.5 else max(0.0, 1.0 - (obj["t"] - 14.5) / 1.5)
                self._paste(img, self.spr["human"], obj["x"], obj["y"], alpha=al)
                sx, sy = self._s(obj["x"], obj["y"])
                if obj["t"] < 4.5:
                    d.text((sx - 100, sy - 104),
                           f"{obj['name']}：{obj.get('line', '……我刚才在干什么？')}",
                           font=self.f11, fill=(242, 201, 164))
                else:
                    d.text((sx - 16, sy - 100), obj["name"], font=self.f11,
                           fill=(242, 201, 164))
            elif kind == "enemy":
                self._enemy(img, d, obj, p, light)
            elif kind == "bottle":
                sx, sy = self._s(obj["x"], obj["y"], obj.get("z", 0.4))
                d.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(94, 228, 208),
                          outline=(234, 255, 251))
            elif kind == "you":
                self._you(img, d, obj)

        # 村口（一直开着：不推望石，也可以从这里离开）
        ex, ey = sim.exit
        col = (59, 224, 138)
        self._cube(d, ex - 0.45, ey - 0.45, 0.9, 0.12, col,
                   tuple(int(v * 0.7) for v in col), tuple(int(v * 0.85) for v in col))
        sx, sy = self._s(ex, ey)
        d.text((sx - 16, sy - 44), "村口", font=self.f11, fill=col)

        # 光照：只有走进光里才看得清它们的脸
        img = ImageChops.multiply(img.convert("RGB"), light.convert("RGB"))

        # 方向性暗角：从盯着你的那个方向压过来
        if sim.gaze > 0 and sim.gaze_from:
            e, base = sim.gaze_from
            k = min(1.0, base / 18.0)
            esx, esy = self._s(e["x"], e["y"])
            vx, vy = esx - psx, esy - psy
            n = math.hypot(vx, vy) or 1.0
            vx, vy = vx / n, vy / n
            ov = Image.new("RGBA", (VIEW_W, VIEW_H), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            cx, cy = psx + vx * 420, psy + vy * 300
            for i in range(7):
                rr = 760 - i * 80
                od.ellipse((cx - rr * 1.25, cy - rr * 0.9, cx + rr * 1.25, cy + rr * 0.9),
                           fill=(0, 0, 0, int(22 + i * 26 * k)))
            img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")

        if mode == "play" and (sim.pushing or sim.brewing):   # 推望石 / 熬药的进度条
            d2 = ImageDraw.Draw(img)
            bx0, by0, bx1, by1 = VIEW_W // 2 - 130, 14, VIEW_W // 2 + 130, 36
            if sim.pushing:
                prog, edge, fill = sim.push_prog, (157, 123, 216), (96, 74, 150)
                label = "推倒望石中…别松手"
            else:
                prog, edge, fill = sim.brew_prog, (79, 224, 192), (40, 120, 108)
                label = "熬药中…站着别动"
            d2.rectangle((bx0, by0, bx1, by1), fill=(12, 14, 22), outline=edge, width=2)
            w = int((bx1 - bx0 - 4) * max(0.0, min(1.0, prog)))
            d2.rectangle((bx0 + 2, by0 + 2, bx0 + 2 + w, by1 - 2), fill=fill)
            d2.text(((bx0 + bx1) // 2, (by0 + by1) // 2), label,
                    font=self.f11, fill=(243, 236, 255), anchor="mm")

        if mode == "play" and p.get("eyes"):             # 闭眼：画面变黑，只剩声波
            ov = Image.new("RGBA", (VIEW_W, VIEW_H), (3, 4, 7, 236))
            od = ImageDraw.Draw(ov)
            for nz in sim.noises:
                k = min(1.0, nz["t"] / 1.2)
                rr = 0.6 + k * 3.4
                cx, cy = self._s(nz["x"], nz["y"])
                od.ellipse((cx - rr * HW, cy - rr * HH, cx + rr * HW, cy + rr * HH),
                           outline=(109, 200, 255, int(170 * (1.0 - k))), width=2)
            sx, sy = self._s(p["x"], p["y"])
            for i in range(3):
                rr = 0.85 + i * 0.55 + 0.25 * math.sin(t * 3.4)
                od.ellipse((sx - rr * HW, sy - rr * HH, sx + rr * HW, sy + rr * HH),
                           outline=(109, 200, 255, max(10, 80 - i * 22)), width=1)
            img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
            d2 = ImageDraw.Draw(img)
            d2.text((VIEW_W // 2, VIEW_H - 30), "闭眼中……（松开 Q 睁眼）",
                    font=self.f13, fill=(125, 139, 156), anchor="mm")
            if sim.whisper:
                d2.text((VIEW_W // 2, VIEW_H // 2 - 30), f"「{sim.whisper}」",
                        font=self.f16b, fill=(206, 210, 224), anchor="mm")
            if sim.noises:
                d2.text((VIEW_W // 2, VIEW_H // 2 + 6), "（刚才撞到了什么东西……）",
                        font=self.f11, fill=(109, 200, 255), anchor="mm")

        if mode == "intro":
            self._intro(img)
        elif mode == "over":
            self._over(img)
        return img

    # ---------------- 细节 ----------------
    def _window(self, d, c, r):
        for (ax, ay, bx, by, zz) in ((c, r + 1, c + 1, r + 1, 0.25),
                                     (c + 1, r, c + 1, r + 1, 0.25)):
            p0 = self._s(ax, ay, zz)
            p1 = self._s(bx, by, zz)
            p2 = self._s(bx, by, zz + 0.5)
            p3 = self._s(ax, ay, zz + 0.5)
            d.polygon([p0, p1, p2, p3], fill=(34, 60, 88), outline=(120, 156, 190))
            m0 = self._s((ax + bx) / 2, (ay + by) / 2, zz)
            m1 = self._s((ax + bx) / 2, (ay + by) / 2, zz + 0.5)
            d.line([m0, m1], fill=(120, 156, 190), width=1)

    def _item(self, d, it, t):
        sx, sy = self._s(it["x"], it["y"], 0.15 + 0.04 * math.sin(t * 2.4 + it["x"]))
        k = it["kind"]
        if k == "a":                                      # 望山草：一丛绿叶子
            for dx, dy in ((-7, 3), (0, -5), (7, 3), (0, 7)):
                d.ellipse((sx + dx - 5, sy + dy - 4, sx + dx + 5, sy + dy + 4),
                          fill=(88, 214, 141))
        elif k == "b":                                    # 井底泥：一罐蓝黑色的泥
            d.rectangle((sx - 6, sy - 5, sx + 6, sy + 10), fill=(74, 168, 255),
                        outline=(207, 232, 255))
            d.rectangle((sx - 3, sy - 11, sx + 3, sy - 5), fill=(207, 232, 255))
        else:                                             # 童子尿：一个白罐子
            d.polygon([(sx - 10, sy + 8), (sx, sy - 9), (sx + 10, sy + 8)],
                      fill=(232, 226, 212))

    def _stone(self, d, t):
        """望石：底座 + 上窄下宽的碑身 + 碑顶一只一直在看的「眼」"""
        x, y = self.sim.stone
        self._cube(d, x - 0.46, y - 0.46, 0.92, 0.16, (58, 54, 80),
                   (32, 30, 46), (44, 41, 62))
        self._cube(d, x - 0.30, y - 0.30, 0.60, 1.05, (150, 132, 200),
                   (76, 64, 110), (104, 90, 150), z0=0.16)
        self._cube(d, x - 0.20, y - 0.20, 0.40, 0.66, (196, 176, 246),
                   (96, 82, 136), (128, 112, 176), z0=1.21)
        for k in range(3):                                # 碑身符文
            px, py = self._s(x, y, 0.42 + 0.26 * k)
            d.line([(px - 9, py), (px + 9, py)], fill=(196, 177, 255), width=2)
        sx, sy = self._s(x, y, 1.92)                      # 碑顶的眼
        pulse = 0.5 + 0.5 * math.sin(t * 1.8)
        d.ellipse((sx - 15, sy - 9, sx + 15, sy + 9), fill=(24, 16, 40),
                  outline=(196, 177, 255), width=2)
        r = 4.0 + 1.8 * pulse
        d.ellipse((sx - r, sy - r + 1, sx + r, sy + r + 1), fill=(196, 177, 255))
        d.ellipse((sx - 2, sy - 1, sx + 2, sy + 4), fill=(52, 28, 88))
        d.text((sx - 16, sy - 40), "望石", font=self.f11, fill=(196, 177, 255))

    def _enemy(self, img, d, e, p, light):
        sx, sy = self._s(e["x"], e["y"])
        mother = e["kind"] == "mother"
        key = "mother" if mother else "stalker"
        spr = self.spr[key]
        dist = math.hypot(e["x"] - p["x"], e["y"] - p["y"])
        if dist > 7.0:                                # 远处模糊：它越清晰，你越危险
            spr = self.blur_hard.get(key, spr)
        elif dist > 4.2:
            spr = self.blur_soft.get(key, spr)
        eyes = self.spr["mother_eye"] if mother else [self.spr["stalker_eye"]]
        lum = light.getpixel((max(0, min(VIEW_W - 1, int(sx))),
                              max(0, min(VIEW_H - 1, int(sy - spr.height * 0.5)))))
        ox, oy = int(sx - spr.width / 2), int(sy - spr.height + 5)
        if lum >= 140:                                # 亮处：看清它的脸
            img.paste(spr, (ox, oy), spr)
            psx, psy = self._s(p["x"], p["y"])
            for (ex, ey) in eyes:
                cx, cy = ox + ex, oy + ey
                vx, vy = psx - cx, psy - cy
                n = math.hypot(vx, vy) or 1.0
                px, py = cx + vx / n * 5.0, cy + vy / n * 3.5
                pr = 7 if mother and ex == eyes[0][0] else 4
                d.ellipse((px - pr, py - pr, px + pr, py + pr),
                          fill=(255, 79, 115) if e["sees"] else (26, 16, 36))
        else:                                         # 暗处：只看得见眼睛的反光
            for (ex, ey) in eyes:
                cx, cy = ox + ex, oy + ey
                d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3),
                          fill=(255, 90, 120) if e["sees"] else (190, 180, 220))
        if e["state"] != "wander":
            d.text((sx - 16, sy - spr.height - 8),
                   "母体" if mother else e["name"], font=self.f11,
                   fill=(255, 79, 115) if mother else (157, 123, 216))

    def _you(self, img, d, p):
        if p["hidden"] > 0:
            self._paste(img, self.spr["you_back"], p["x"], p["y"], alpha=0.35)
            sx, sy = self._s(p["x"], p["y"])
            d.text((sx - 28, sy - 104), f"躲着 {p['hidden']:.0f}s", font=self.f11,
                   fill=(109, 200, 255))
            return
        self._paste(img, self.spr["you_" + p["dir"]], p["x"], p["y"])

    def _panel(self, img, x0, y0, x1, y1):
        ov = Image.new("RGBA", (VIEW_W, VIEW_H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        od.rectangle((x0, y0, x1, y1), fill=(5, 7, 10, 236), outline=(29, 38, 49, 255),
                     width=2)
        img.paste(ov, (0, 0), ov)

    def _intro(self, img):
        x0, y0, x1, y1 = 150, 60, VIEW_W - 150, VIEW_H - 60
        self._panel(img, x0, y0, x1, y1)
        d = ImageDraw.Draw(img)
        d.text((VIEW_W / 2, y0 + 40), "凝视者", font=self.f24b, fill=(230, 237, 245),
               anchor="mm")
        d.text((VIEW_W / 2, y0 + 74), "THE STARE · 望山村", font=self.f13, fill=(157, 123, 216),
               anchor="mm")
        y = y0 + 118
        for line in RULES:
            d.text((x0 + 56, y), line, font=self.f13, fill=(125, 139, 156))
            y += 30
        d.text((VIEW_W / 2, y1 - 34), "点击画面，或按任意键开始", font=self.f16b,
               fill=(255, 217, 138), anchor="mm")

    def _over(self, img):
        sim = self.sim
        kind = sim.over[0] if sim.over else "san"
        label, title, body, col = ENDING.get(kind, ENDING["san"])
        x0, y0, x1, y1 = 170, 86, VIEW_W - 170, VIEW_H - 90
        self._panel(img, x0, y0, x1, y1)
        d = ImageDraw.Draw(img)
        if label:
            d.text((VIEW_W / 2, y0 + 32), label, font=self.f11, fill=(125, 139, 156),
                   anchor="mm")
        d.text((VIEW_W / 2, y0 + 76), title, font=self.f24b, fill=col, anchor="mm")
        d.multiline_text((VIEW_W / 2, y0 + 205), body, font=self.f13,
                         fill=(230, 237, 245), anchor="mm", align="center", spacing=8)
        seen = sum(1 for k in CORE_ENDINGS if k in self.endings_seen)
        d.text((VIEW_W / 2, y1 - 64), f"结局收集 {seen}/{len(CORE_ENDINGS)}",
               font=self.f11, fill=(125, 139, 156), anchor="mm")
        d.text((VIEW_W / 2, y1 - 32), "按 R 重来      Esc 关闭", font=self.f16b,
               fill=(255, 217, 138), anchor="mm")


# ======================================================================
# 界面
# ======================================================================
RULES = [
    "望山村的人得了「望病」：被望人看久了，自己也会变成望人。",
    "望人不追不碰，只是看着你。红色扇形是它正盯着的区域，会转。",
    "站进扇形，凝视值会一直掉；掉光、或被它走到面前，你就回不去了。",
    "墙、关着的门、柱子、柜子、别的望人都能挡住视线；窗和开着的门不挡。",
    "按住 Q 闭眼：凝视值不掉，但你看不见，撞到墙的声响会招来它们。",
    "望山草 + 井底泥 + 童子尿，在坩埚按 E 站着熬成醒神药水；泼中望人会变回人。",
    "母体不移动，只盯着村子，药水对它没用。灯下它们看不见你。",
    "望石立在村中央：绕到母体看不见的那一面（背面），按住 E 推倒它。",
    "结局不止一个：推倒望石 / 从村口离开 / 在望石前把自己喂给母体。",
]

# 每个结局：(小标签, 标题, 正文, 颜色)
ENDING = {
    "caught": ("", "你成了它们中的一个",
               "它走到你面前，很轻地叫了你的名字。\n你没有喊。\n\n"
               "下回轮到你站在村道中间，\n盯着下一个进村的人。", (255, 79, 115)),
    "san": ("", "你也开始看着别人了",
            "你不再害怕了。\n你只是很想让某个人也看看你。\n\n"
            "凝视值归零的那一刻，\n你才明白它们为什么这么安静。", (255, 79, 115)),
    "stone": ("结局 · 推倒望石", "望石倒了",
              "所有凝视者都变回了人，母体消失了。\n"
              "但村里人忘了自己当过凝视者，\n也忘了你救过他们。\n\n"
              "你走出村子，没人送你。", (59, 224, 138)),
    "leave": ("结局 · 不推望石，自己离开", "你成了新的母体",
              "你逃出了村子。\n"
              "但你的凝视值没有归零——你带着它走了。\n\n"
              "你走到下一个村子，发现有人在看你。\n不是凝视者，是普通人。\n"
              "可你开始分不清了。", (157, 123, 216)),
    "feed": ("结局 · 把自己喂给母体", "你用自己换了全村",
             "你走到望石前，让母体看着你，看到归零。\n\n"
             "你变成了凝视者，但母体停了——\n它不再看别人了，它只看着你。\n\n"
             "你用自己换了全村。\n村里人不知道，他们只是觉得「望病」突然好了。", (255, 217, 138)),
    "stone_zero": ("结局 · 推倒望石，凝视值归零", "你成了新的母体",
                   "望石倒了，但你也在最后一刻变成了凝视者。\n\n"
                   "所有被你救回来的人看着你站在望石废墟上，盯着他们。\n"
                   "他们不知道该怎么办。\n\n"
                   "你成了新的母体。", (255, 79, 115)),
}
CORE_ENDINGS = ("stone", "leave", "feed", "stone_zero")


class StalkerGame:
    def __init__(self, main_app):
        self.main = main_app
        parent = getattr(main_app, "root", None)
        top = tk.Toplevel(parent)
        if hasattr(main_app, "register_window"):
            self.win = main_app.register_window(top)
        else:
            self.win = top
        self.win.title(f"👁 {APP_TITLE}")
        self.win.configure(bg=C["bg"])
        fit_window(self.win, VIEW_W + SIDE_W + 34, VIEW_H + 96,
                   min_w=VIEW_W + SIDE_W + 10, min_h=VIEW_H + 70)
        self.win.resizable(False, False)

        self.sim = StalkerSim()
        self.rd = IsoRenderer(self.sim)
        self.save = _load_save()
        self.rd.endings_seen = set(self.save.get("endings", []) or [])
        self.mode = "intro"
        self.keys = set()
        self.mouse = None
        self._alive = True
        self._last = time.perf_counter()
        self._frame = 0
        self._job = None
        self._hum_next = 0.0

        self._build_ui()
        self._refresh_hud()
        self._render()

        self.win.bind("<KeyPress>", self._on_key)
        self.win.bind("<KeyRelease>", self._on_key_up)
        self.cv.bind("<Button-1>", self._on_click)
        self.win.bind("<Destroy>", self._on_destroy, add="+")
        self.win.after(60, self._focus)
        self.win.after(700, self._focus)
        self._job = self.win.after(16, self._tick)

    # ---------------- 布局 ----------------
    def _build_ui(self):
        head = tk.Frame(self.win, bg=C["panel"], height=56)
        head.pack(fill=tk.X)
        head.pack_propagate(False)
        tk.Label(head, text="👁", font=("Segoe UI Emoji", 17), bg=C["panel"],
                 fg=C["stalker_edge"]).pack(side=tk.LEFT, padx=(16, 8))
        box = tk.Frame(head, bg=C["panel"])
        box.pack(side=tk.LEFT, pady=5)
        tk.Label(box, text=APP_TITLE, font=(UI_FONT, 15, "bold"),
                 bg=C["panel"], fg=C["text"]).pack(anchor="w")
        tk.Label(box, text=SUB_TITLE, font=(UI_MONO, 8), bg=C["panel"],
                 fg=C["faint"]).pack(anchor="w")

        right = tk.Frame(head, bg=C["panel"])
        right.pack(side=tk.RIGHT, padx=16, pady=6)
        self.saved_var = tk.StringVar()
        self.time_var = tk.StringVar()
        tk.Label(right, textvariable=self.saved_var, font=(UI_MONO, 11, "bold"),
                 bg=C["panel"], fg=C["potion"]).pack(anchor="e")
        tk.Label(right, textvariable=self.time_var, font=(UI_MONO, 9),
                 bg=C["panel"], fg=C["dim"]).pack(anchor="e")

        body = tk.Frame(self.win, bg=C["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 4))
        self.cv = tk.Canvas(body, width=VIEW_W, height=VIEW_H, bg=C["bg"],
                            highlightthickness=1, highlightbackground=C["line"])
        self.cv.pack(side=tk.LEFT)
        self._img_id = self.cv.create_image(0, 0, anchor="nw")
        self._photo = None

        side = tk.Frame(body, bg=C["panel"], width=SIDE_W)
        side.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
        side.pack_propagate(False)

        tk.Label(side, text="凝视值 SAN", font=(UI_FONT, 10, "bold"),
                 bg=C["panel"], fg=C["text"]).pack(anchor="w", padx=14, pady=(12, 2))
        self.san_cv = tk.Canvas(side, width=SIDE_W - 28, height=16, bg=C["panel"],
                                highlightthickness=0)
        self.san_cv.pack(padx=14)
        self.san_var = tk.StringVar()
        tk.Label(side, textvariable=self.san_var, font=(UI_MONO, 9),
                 bg=C["panel"], fg=C["dim"]).pack(anchor="w", padx=14, pady=(2, 8))

        tk.Label(side, text="体力", font=(UI_FONT, 9), bg=C["panel"],
                 fg=C["dim"]).pack(anchor="w", padx=14)
        self.sta_cv = tk.Canvas(side, width=SIDE_W - 28, height=8, bg=C["panel"],
                                highlightthickness=0)
        self.sta_cv.pack(padx=14, pady=(2, 10))

        self.potion_var = tk.StringVar()
        tk.Label(side, textvariable=self.potion_var, font=(UI_FONT, 10, "bold"),
                 bg=C["panel"], fg=C["potion"]).pack(anchor="w", padx=14)
        self.inv_var = tk.StringVar()
        tk.Label(side, textvariable=self.inv_var, font=(UI_FONT, 9),
                 bg=C["panel"], fg=C["dim"], justify="left").pack(anchor="w", padx=14,
                                                                  pady=(3, 8))
        self.goal_var = tk.StringVar()
        tk.Label(side, textvariable=self.goal_var, font=(UI_FONT, 9),
                 bg=C["panel"], fg=C["lamp"], wraplength=SIDE_W - 28,
                 justify="left").pack(anchor="w", padx=14, pady=(0, 8))

        tk.Label(side, text="刚才发生了什么", font=(UI_FONT, 9, "bold"),
                 bg=C["panel"], fg=C["dim"]).pack(anchor="w", padx=14)
        self.log_var = tk.StringVar()
        tk.Label(side, textvariable=self.log_var, font=(UI_FONT, 8),
                 bg=C["panel"], fg=C["text"], wraplength=SIDE_W - 28,
                 justify="left", anchor="n").pack(fill=tk.X, padx=14, pady=(2, 8))

        tk.Label(side, text="WASD / 方向键  移动      Shift  冲刺\n"
                            "E  开门/关门 · 熬药 · 躲柜子 · 推望石\n"
                            "Q  按住闭眼（凝视值不掉，但看不见）\n"
                            "鼠标左键 / 空格  抛物线扔药水\n"
                            "R  重来      Esc  关闭",
                 font=(UI_FONT, 8), bg=C["panel"], fg=C["faint"],
                 justify="left").pack(anchor="w", padx=14, pady=(4, 0))

        foot = tk.Frame(self.win, bg=C["panel"], height=22)
        foot.pack(fill=tk.X, side=tk.BOTTOM)
        foot.pack_propagate(False)
        self.foot_var = tk.StringVar(value="它们不追你，它们只是看着你。")
        tk.Label(foot, textvariable=self.foot_var, font=(UI_FONT, 8),
                 bg=C["panel"], fg=C["dim"]).pack(side=tk.LEFT, padx=12)

    def _focus(self):
        try:
            self.win.lift()
            self.win.attributes("-topmost", True)
            self.win.after(400, lambda: self.win.attributes("-topmost", False))
            self.win.focus_force()
        except Exception:
            pass

    # ---------------- 渲染 ----------------
    def _render(self):
        img = self.rd.render(self.mode, self.sim.time)
        mod = getattr(self, "ImageTk", None)          # open_stalker 里挂上来的 PIL.ImageTk
        self._photo = mod.PhotoImage(img) if mod is not None else None
        if self._photo is None:
            return
        self.cv.itemconfig(self._img_id, image=self._photo)

    def _refresh_hud(self):
        sim = self.sim
        p = sim.player
        san = p["san"]
        col = C["san_ok"] if san > 60 else (C["san_warn"] if san > 30 else C["san_bad"])
        w = SIDE_W - 28
        self.san_cv.delete("all")
        self.san_cv.create_rectangle(0, 0, w, 16, fill="#111820", outline=C["line"])
        if san > 0:
            self.san_cv.create_rectangle(1, 1, max(2, w * san / 100.0), 15, fill=col,
                                         outline="")
        self.san_var.set(f"{san:5.1f}" + ("   它在看你" if sim.gaze > 0 and not p.get("eyes") else ""))
        self.sta_cv.delete("all")
        self.sta_cv.create_rectangle(0, 0, w, 8, fill="#111820", outline=C["line"])
        if p["stamina"] > 0:
            self.sta_cv.create_rectangle(1, 1, max(2, w * p["stamina"] / 100.0), 7,
                                         fill=C["you_edge"], outline="")

        self.potion_var.set(f"醒神药水  {sim.potions}/{POTION_MAX}")
        self.inv_var.set("   ".join(f"{ITEM_NAME[k]} {sim.inv[k]}/{INV_MAX}" for k in "abc"))
        if sim.pushing:
            self.goal_var.set(f"推倒望石中… {int(min(1.0, sim.push_prog) * 100)}%（别动）")
        elif sim.brewing:
            self.goal_var.set(f"熬药中… {int(min(1.0, sim.brew_prog) * 100)}%（别走开）")
        elif p.get("eyes"):
            self.goal_var.set("你闭着眼。凝视值不会掉——但它们在靠近你。")
        elif sim.saved >= sim.total:
            self.goal_var.set("村子安静了。推倒望石，或从村口离开。")
        elif sim.potions:
            self.goal_var.set("把药水扔到它们身上（母体除外）。扔空一次它们就学会躲了。")
        elif all(sim.inv[k] >= 1 for k in "abc"):
            self.goal_var.set("材料齐了，去坩埚按 E 站着熬药。")
        else:
            self.goal_var.set("捡齐望山草、井底泥、童子尿，去坩埚熬药。母体在望石背面。")
        self.saved_var.set(f"已救回 {sim.saved}/{sim.total}")
        self.time_var.set(_fmt_time(sim.time))
        self.log_var.set("\n".join("· " + m for m in sim.log[-6:]))
        if sim.pushing:
            self.foot_var.set("别松手——望石在吸你的凝视值。")
        elif sim.brewing:
            self.foot_var.set("站着别动——它可不会等你熬完。")
        elif p.get("eyes"):
            self.foot_var.set("闭眼：凝视值不掉，但撞墙的声响会把它引来。")
        elif sim.gaze > 0:
            self.foot_var.set("它在看你——绕到墙后、关上门，或者跑出红色扇形。")
        elif math.hypot(p["x"] - sim.stone[0], p["y"] - sim.stone[1]) < 1.9:
            self.foot_var.set("望石。按 E 推倒它——绕到母体看不见的那一面（背面）再推。")
        elif sim.in_lamp(p["x"], p["y"]):
            self.foot_var.set("灯下它们看不见你。")
        else:
            self.foot_var.set("望人不追你，它们只是看着你。")

    # ---------------- 输入 ----------------
    def _on_key(self, ev):
        k = ev.keysym
        if self.mode == "intro":
            self._start()
            return
        if self.mode == "over":
            if k.lower() == "r":
                self._restart()
            elif k == "Escape":
                self._close()
            return
        self.keys.add(k)
        if k == "Escape":
            self._close()
        elif k.lower() == "e":
            self.mouse = ("interact",)
        elif k == "space":
            p = self.sim.player
            wx, wy = iso(p["x"] + math.cos(p["face"]) * 3.5,
                         p["y"] + math.sin(p["face"]) * 3.5)
            self.mouse = ("throw", wx - self.rd.cam_x, wy - self.rd.cam_y)

    def _on_key_up(self, ev):
        self.keys.discard(ev.keysym)

    def _on_click(self, ev):
        if self.mode == "intro":
            self._start()
        elif self.mode == "play":
            self.mouse = ("throw", ev.x, ev.y)

    def _gather(self):
        """按键 → 世界方向。屏幕上的上下左右对应等距视角的四个斜向"""
        ks = self.keys
        dx = dy = 0.0
        if "w" in ks or "Up" in ks:
            dx -= 1; dy -= 1
        if "s" in ks or "Down" in ks:
            dx += 1; dy += 1
        if "a" in ks or "Left" in ks:
            dx -= 1; dy += 1
        if "d" in ks or "Right" in ks:
            dx += 1; dy -= 1
        inp = {"dx": dx, "dy": dy,
               "sprint": "Shift_L" in ks or "Shift_R" in ks,
               "eyes": ("q" in ks) or ("Q" in ks)}
        m = self.mouse
        self.mouse = None
        if m:
            if m[0] == "interact":
                inp["interact"] = True
            else:
                inp["throw"] = (m[1], m[2])
        return inp

    def _screen_to_world(self, sx, sy):
        """鼠标点 → 地面坐标（扔药水用；要加上镜头偏移）"""
        px = (sx + self.rd.cam_x - WX0) / HW
        py = (sy + self.rd.cam_y - WY0) / HH
        return ((px + py) / 2.0, (py - px) / 2.0)

    # ---------------- 流程 ----------------
    def _start(self):
        self.mode = "play"
        self._last = time.perf_counter()

    def _restart(self):
        self.sim.reset()
        self.keys.clear()
        self.mouse = None
        self.mode = "play"
        self._refresh_hud()
        self._last = time.perf_counter()

    def _finish(self):
        self.mode = "over"
        sim = self.sim
        kind = sim.over[0] if sim.over else "san"
        self.save["plays"] = int(self.save.get("plays", 0)) + 1
        self.save["best_saved"] = max(int(self.save.get("best_saved", 0)), sim.saved)
        if kind == "stone":
            best = self.save.get("best_time")
            if not best or sim.time < best:
                self.save["best_time"] = round(sim.time, 1)
            self.save["clears"] = int(self.save.get("clears", 0)) + 1
        if kind in CORE_ENDINGS:
            seen = list(self.save.get("endings", []) or [])
            if kind not in seen:
                seen.append(kind)
            self.save["endings"] = seen
            self.save["last_ending"] = kind
        self.rd.endings_seen = set(self.save.get("endings", []) or [])
        _save_game(self.save)

    def _hum(self, strength, now):
        """被盯着时的低频嗡鸣：越被盯，响得越密、越低"""
        if strength <= 0.02 or now < self._hum_next:
            return
        k = min(1.0, strength / 18.0)
        self._hum_next = now + 0.95 - 0.5 * k
        freq = int(52 + 38 * k)

        def play():
            try:
                import winsound
                winsound.Beep(freq, 150)
            except Exception:
                pass
        threading.Thread(target=play, daemon=True).start()

    def _tick(self):
        if not self._alive:
            return
        now = time.perf_counter()
        dt = min(0.05, max(0.0, now - self._last))
        self._last = now
        if self.mode == "play":
            inp = self._gather()
            m = inp.get("throw")
            if m and not isinstance(m, bool):
                inp["throw"] = self._screen_to_world(*m)
            self.sim.update(dt, inp)
            if self.sim.over:
                self._finish()
            self._hum(self.sim.gaze, now)
        self._render()
        self._frame += 1
        if self._frame % 4 == 0:
            self._refresh_hud()
        self._job = self.win.after(33, self._tick)      # 30fps 足够，光照每帧成本不低

    def _on_destroy(self, ev):
        if ev.widget is self.win:
            self._alive = False
            if self._job:
                try:
                    self.win.after_cancel(self._job)
                except Exception:
                    pass

    def _close(self):
        self._alive = False
        try:
            on_close = getattr(self.win, "_on_close", None)
            if on_close:
                on_close()          # 走系统统一的关窗流程（任务栏/工作区都要清）
            else:
                self.win.destroy()
        except Exception:
            pass


def open_stalker(main_app):
    if not _PIL:
        messagebox.showerror("启动失败",
                             "《凝视者》需要 Pillow 才能画光照和半透明视线。\n"
                             "请先在命令行执行：pip install pillow")
        return None
    import PIL.ImageTk as _ImageTk
    StalkerGame.ImageTk = _ImageTk
    return StalkerGame(main_app)
