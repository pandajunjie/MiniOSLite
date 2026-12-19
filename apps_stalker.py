# -*- coding: utf-8 -*-
"""《凝视者》——夜班疗养院 / 潜行恐怖（实时）。

它们不追你，它们只是看着你。被看着的人，理智会一点点掉光；
等它走到你面前，你就成了它们中的一个。
唯一能救它们的，是用三种原料炼出来的醒神药水——泼上去，它们会变回人。
但母体不行，它只会被激怒。
"""

import json
import math
import random
import time
from collections import deque
from pathlib import Path

import tkinter as tk

from minios_ui import UI_FONT, UI_MONO, fit_window

APP_TITLE = "凝视者"
SUB_TITLE = "THE STARE · 夜班疗养院 / 潜行恐怖"
SAVE_PATH = Path(__file__).resolve().parent / "data" / "stalker_save.json"

TILE = 35
SIDE_W = 290

# 27 × 18。# 墙  . 地板  P 你  S 凝视者  M 母体  L 灯  C 坩埚  B 柜子
# a 荧光苔 / b 蓝试剂 / c 骨粉  E 大门
MAP = [
    "###########################",
    "#..........#..............#",
    "#.P...a....#..S.......b...#",
    "#..........#..............#",
    "#....###...###...###......#",
    "#....###............L.....#",
    "#..........#....S.........#",
    "#..B.......#.....##..B....#",
    "#..........#.....##..S....#",
    "#....###...#..............#",
    "#....###...###...###......#",
    "#.....L....#..............#",
    "#.S........#..C......S....#",
    "#..........#..............#",
    "#....###...###...###......#",
    "#....###....M.....##.....c#",
    "#....b.....#...##.......E.#",
    "###########################",
]

COLS = len(MAP[0])
ROWS = len(MAP)
VIEW_W = COLS * TILE
VIEW_H = ROWS * TILE

C = {
    "bg": "#06080b", "floor": "#0d1116", "floor2": "#0f141a",
    "wall": "#1b232d", "wall_hi": "#2a3644",
    "panel": "#0b0f14", "line": "#1d2631",
    "text": "#e6edf5", "dim": "#7d8b9c", "faint": "#4d5967",
    "you": "#e8f4ff", "you_edge": "#6dc8ff",
    "stalker": "#241a33", "stalker_edge": "#9d7bd8",
    "eye": "#f3ecff", "pupil": "#1a1024", "pupil_hot": "#ff4f73",
    "mother": "#1d0f24", "mother_edge": "#ff4f73",
    "lamp": "#ffd98a", "cauldron": "#4fe0c0",
    "potion": "#5ee4d0", "human": "#f2c9a4",
    "exit_closed": "#3a2b2f", "exit_open": "#3be08a",
    "san_ok": "#5ee4d0", "san_warn": "#ffd072", "san_bad": "#ff4f73",
}

ITEM_NAME = {"a": "荧光苔", "b": "蓝试剂", "c": "骨粉"}
NAMES = ["陈护士", "老周", "小满", "许医生", "阿宁"]

# ---- 数值 ----
V_WALK = 170.0
V_SPRINT = 290.0
STAMINA_DRAIN = 38.0
STAMINA_REGEN = 16.0
STAMINA_IDLE = 24.0

LAMP_R = 62.0
SAN_LAMP = 10.0
SAN_IDLE = 2.0
SAN_SAVED = 12.0

INV_MAX = 3
POTION_MAX = 3
V_BOTTLE = 560.0
BOTTLE_LIFE = 0.75
HIDE_TIME = 7.0
HIDE_CD = 5.0
ALERT_TIME = 2.5
RAGE_TIME = 3.5
SPAWN_EVERY = 20.0
MAX_ITEMS = 9
PICK_R = 22.0


# ======================================================================
# 工具
# ======================================================================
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
    return cell[0] * TILE + TILE / 2.0, cell[1] * TILE + TILE / 2.0


def _cell(x, y):
    return int(x // TILE), int(y // TILE)


def _hits_wall(walls, x, y, r):
    c0, c1 = int((x - r) // TILE), int((x + r) // TILE)
    r0, r1 = int((y - r) // TILE), int((y + r) // TILE)
    for cy in range(r0, r1 + 1):
        for cx in range(c0, c1 + 1):
            if (cx, cy) not in walls:
                continue
            nx = min(max(x, cx * TILE), cx * TILE + TILE)
            ny = min(max(y, cy * TILE), cy * TILE + TILE)
            if (x - nx) ** 2 + (y - ny) ** 2 < r * r:
                return True
    return False


def _los(walls, x0, y0, x1, y1):
    dist = max(abs(x1 - x0), abs(y1 - y0))
    steps = int(dist / (TILE / 2.0)) + 1
    for i in range(1, steps):
        t = i / steps
        if _cell(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t) in walls:
            return False
    return True


def _bfs_path(walls, start, goal):
    """从 start 到 goal 的格子路径（不含 start）；不可达返回 []"""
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
            if nxt in prev or nxt in walls:
                continue
            if not (0 <= nxt[0] < COLS and 0 <= nxt[1] < ROWS):
                continue
            prev[nxt] = cur
            q.append(nxt)
    if goal not in prev:
        return []
    path = []
    cur = goal
    while cur != start:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path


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
# 纯逻辑（不依赖 tkinter，方便单独跑模拟）
# ======================================================================
class StalkerSim:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.walls, self.spots = _parse_map()
        self.reset()

    # ---------------- 初始化 ----------------
    def reset(self):
        self.player = None
        px, py = _center(self.spots["P"][0])
        self.player = {"x": px, "y": py, "r": 10.0, "face": 0.0,
                       "stamina": 100.0, "hidden": 0.0, "hide_cd": 0.0,
                       "san": 100.0}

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
        self.log = []
        self.time = 0.0
        self.spawn_t = 14.0
        self.over = None
        self.stare_time = 0.0
        self.thrown = 0
        self.say("走廊尽头有人站着。它没有动，只是看着你。")

    def _make_enemy(self, kind, cell, name):
        x, y = _center(cell)
        if kind == "mother":
            return {"kind": "mother", "name": name, "x": x, "y": y, "r": 15.0,
                    "sight": 520.0, "dmg": 13.0, "v_walk": 52.0, "v_hunt": 128.0,
                    "stare_slow": 0.62, "state": "wander", "sees": False,
                    "alert": 0.0, "rage": 0.0, "last": None, "face": 0.0,
                    "path": [], "wait": 1.0, "step": None, "step_t": 0.0}
        return {"kind": "stalker", "name": name, "x": x, "y": y, "r": 12.0,
                "sight": 420.0, "dmg": 8.0, "v_walk": 60.0, "v_hunt": 116.0,
                "stare_slow": 0.5, "state": "wander", "sees": False,
                "alert": 0.0, "rage": 0.0, "last": None, "face": 0.0,
                "path": [], "wait": self.rng.uniform(0.5, 3.0), "step": None,
                "step_t": 0.0}

    def say(self, msg):
        self.log.append(msg)
        del self.log[:-8]

    # ---------------- 主循环 ----------------
    def update(self, dt, inp):
        if self.over:
            return
        self.time += dt
        p = self.player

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

        if p["hidden"] > 0:
            p["hidden"] -= dt
            p["stamina"] = min(100.0, p["stamina"] + STAMINA_IDLE * dt)
            if p["hidden"] <= 0:
                p["hidden"] = 0.0
                p["hide_cd"] = HIDE_CD
                self.say("柜子里太闷，你还是推开了门。")
            return

        dx, dy = inp.get("dx", 0.0), inp.get("dy", 0.0)
        if dx or dy:
            n = math.hypot(dx, dy)
            dx, dy = dx / n, dy / n
            p["face"] = math.atan2(dy, dx)
            sprint = bool(inp.get("sprint")) and p["stamina"] > 1.0
            v = V_SPRINT if sprint else V_WALK
            if sprint:
                p["stamina"] = max(0.0, p["stamina"] - STAMINA_DRAIN * dt)
            else:
                p["stamina"] = min(100.0, p["stamina"] + STAMINA_REGEN * dt)
            self._move(p, dx * v * dt, dy * v * dt)
        else:
            p["stamina"] = min(100.0, p["stamina"] + STAMINA_IDLE * dt)

        if inp.get("interact"):
            self._interact()

        target = inp.get("throw")
        if target and self.potions > 0:
            tx, ty = target
            if abs(tx - p["x"]) < 1 and abs(ty - p["y"]) < 1:
                ang = p["face"]
            else:
                ang = math.atan2(ty - p["y"], tx - p["x"])
            self.bottles.append({"x": p["x"], "y": p["y"],
                                 "vx": math.cos(ang) * V_BOTTLE,
                                 "vy": math.sin(ang) * V_BOTTLE,
                                 "life": BOTTLE_LIFE})
            self.potions -= 1
            self.thrown += 1

    def _interact(self):
        p = self.player
        cx, cy = self.cauldron
        if math.hypot(cx - p["x"], cy - p["y"]) < 54:
            missing = [ITEM_NAME[k] for k in "abc" if self.inv[k] < 1]
            if self.potions >= POTION_MAX:
                self.say("药水已经带满了，先用掉再炼。")
            elif missing:
                self.say("材料不够，还缺：" + "、".join(missing))
            else:
                for k in "abc":
                    self.inv[k] -= 1
                self.potions += 1
                self.say(f"坩埚咕嘟了一声，炼出一瓶醒神药水（{self.potions}/{POTION_MAX}）。")
            return
        for hx, hy in self.hides:
            if math.hypot(hx - p["x"], hy - p["y"]) < 46:
                if p["hide_cd"] > 0:
                    self.say("刚才躲过，柜门还卡着。")
                else:
                    p["hidden"] = HIDE_TIME
                    p["x"], p["y"] = hx, hy
                    self.say("你缩进柜子，从缝里往外看。")
                return

    def _move(self, o, mx, my):
        r = o["r"]
        nx = o["x"] + mx
        if not _hits_wall(self.walls, nx, o["y"], r):
            o["x"] = nx
        ny = o["y"] + my
        if not _hits_wall(self.walls, o["x"], ny, r):
            o["y"] = ny

    # ---------------- 凝视者 ----------------
    def in_lamp(self, x, y):
        for lx, ly in self.lamps:
            if math.hypot(lx - x, ly - y) < LAMP_R:
                return True
        return False

    def _update_enemies(self, dt):
        p = self.player
        lit = self.in_lamp(p["x"], p["y"])
        danger = 0.0

        for e in self.enemies:
            d = math.hypot(e["x"] - p["x"], e["y"] - p["y"])
            sees = (p["hidden"] == 0.0 and not lit and d < e["sight"]
                    and _los(self.walls, e["x"], e["y"], p["x"], p["y"]))
            if p["hidden"] > 0.0 and d < e["r"] + p["r"] + 8:
                sees = True                      # 柜子被堵住了
            e["sees"] = sees

            if sees:
                e["alert"] = ALERT_TIME
                e["last"] = (p["x"], p["y"])
            else:
                e["alert"] = max(0.0, e["alert"] - dt)
                if e["alert"] <= 0:
                    e["last"] = None
            if e["rage"] > 0:
                e["rage"] = max(0.0, e["rage"] - dt)

            if sees or e["alert"] > 0:
                tx, ty = (p["x"], p["y"]) if sees else e["last"]
                speed = e["v_hunt"] * (1.35 if e["rage"] > 0 else 1.0)
                if sees:
                    speed *= e["stare_slow"]     # 盯着你的时候，它走得慢
                e["state"] = "stare" if sees else "hunt"
                self._steer(e, tx, ty, speed, dt)
            else:
                e["state"] = "wander"
                self._wander(e, dt)

            for lx, ly in self.lamps:            # 光里它进不来
                dd = math.hypot(e["x"] - lx, e["y"] - ly)
                lim = LAMP_R + e["r"]
                if 0.01 < dd < lim:
                    e["x"] = lx + (e["x"] - lx) / dd * lim
                    e["y"] = ly + (e["y"] - ly) / dd * lim

            if sees:
                k = 1.0 - d / e["sight"]
                base = e["dmg"] * (0.45 + 0.55 * k)
                ang = math.atan2(e["y"] - p["y"], e["x"] - p["x"])
                diff = abs((ang - p["face"] + math.pi) % (2 * math.pi) - math.pi)
                if diff < math.radians(60):
                    base *= 1.5                  # 你也在看它，掉得更快
                danger += base
                if d < e["r"] + p["r"] + 2:
                    self._lose("caught", e)
                    return

        if danger > 0:
            p["san"] -= danger * dt
            self.stare_time += dt
        else:
            p["san"] = min(100.0, p["san"] + (SAN_LAMP if lit else SAN_IDLE) * dt)
        if p["san"] <= 0:
            p["san"] = 0.0
            self._lose("san", None)

    def _steer(self, e, tx, ty, speed, dt):
        start = _cell(e["x"], e["y"])
        goal = _cell(tx, ty)
        gx, gy = tx, ty
        if start != goal:
            e["step_t"] -= dt
            if e["step"] is None or e["step_t"] <= 0:
                path = _bfs_path(self.walls, start, goal)
                e["step"] = path[0] if path else None
                e["step_t"] = 0.35
            if e["step"] is not None:
                gx, gy = _center(e["step"])
        dx, dy = gx - e["x"], gy - e["y"]
        n = math.hypot(dx, dy)
        if n > 0.5:
            step = min(n, speed * dt)
            self._move(e, dx / n * step, dy / n * step)
            e["face"] = math.atan2(dy, dx)

    def _wander(self, e, dt):
        if not e["path"]:
            e["wait"] -= dt
            if e["wait"] > 0:
                return
            target = self._random_floor()
            e["path"] = _bfs_path(self.walls, _cell(e["x"], e["y"]), target)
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
            e["face"] = math.atan2(dy, dx)

    def _random_floor(self):
        for _ in range(60):
            c = self.rng.randrange(1, COLS - 1)
            r = self.rng.randrange(1, ROWS - 1)
            if (c, r) in self.walls:
                continue
            x, y = _center((c, r))
            if self.in_lamp(x, y):
                continue
            if any(math.hypot(x - sx, y - sy) < 60
                   for sx, sy in [self.cauldron, self.exit] + self.hides):
                continue
            return (c, r)
        return _cell(self.player["x"], self.player["y"])

    # ---------------- 药水 ----------------
    def _update_bottles(self, dt):
        p = self.player
        for b in list(self.bottles):
            b["x"] += b["vx"] * dt
            b["y"] += b["vy"] * dt
            b["life"] -= dt
            if b["life"] <= 0 or _hits_wall(self.walls, b["x"], b["y"], 5):
                self.bottles.remove(b)
                self.say("药水摔碎在地上，没溅到任何人。")
                continue
            for e in list(self.enemies):
                if math.hypot(e["x"] - b["x"], e["y"] - b["y"]) > e["r"] + 9:
                    continue
                self.bottles.remove(b)
                if e["kind"] == "mother":
                    e["rage"] = RAGE_TIME
                    e["alert"] = ALERT_TIME
                    e["last"] = (p["x"], p["y"])
                    self.say("药水泼在母体身上，它只是抖了一下——然后更快了。")
                else:
                    self.enemies.remove(e)
                    self.humans.append({"x": e["x"], "y": e["y"],
                                        "name": e["name"], "t": 0.0})
                    self.saved += 1
                    p["san"] = min(100.0, p["san"] + SAN_SAVED)
                    self.say(f"{e['name']} 眨了眨眼，变回了人。（{self.saved}/{self.total}）")
                    if self.saved >= self.total:
                        self.say("走廊尽头的大门开了。出去！")
                break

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
            if h["t"] > 2.6:
                self.humans.remove(h)

        self.spawn_t -= dt
        if self.spawn_t <= 0:
            self.spawn_t = SPAWN_EVERY
            if len(self.items) < MAX_ITEMS:
                c = self._random_floor()
                x, y = _center(c)
                if all(math.hypot(x - i["x"], y - i["y"]) > 40 for i in self.items):
                    self.items.append({"kind": self.rng.choice("abc"), "x": x, "y": y})

        if (self.saved >= self.total and p["hidden"] == 0.0
                and math.hypot(p["x"] - self.exit[0], p["y"] - self.exit[1]) < 26):
            self.over = ("won", None)
            self.say("你推开门，把它们留在了身后。")

    def _lose(self, reason, enemy):
        self.over = ("lost", reason)
        if reason == "caught":
            self.say(f"{enemy['name']}走到你面前，很轻地叫了你的名字。")
        else:
            self.say("你不再害怕了。你只是很想让某个人也看看你。")


# ======================================================================
# 界面
# ======================================================================
RULES = [
    "它们不追你，它们只是看着你。",
    "被它盯着，理智（SAN）会一直掉；掉光，你就是它们中的一个。",
    "别看它的眼睛——你回看它，掉得更快。",
    "它走到你面前，你就再也回不来了。",
    "荧光苔 + 蓝试剂 + 骨粉，在坩埚炼成醒神药水。",
    "药水泼在它们身上，它们会变回人。母体不行，母体只会更生气。",
    "灯下它们看不见你，但也进不来。柜子能躲几秒。",
]

ENDING = {
    "caught": ("你成了它们中的一个",
               "它走到你面前，很轻地叫了你的名字。\n你没有喊。\n\n"
               "下回轮到你站在走廊里，\n盯着下一个值班的人。"),
    "san": ("你也开始看着别人了",
            "你不再害怕了。\n你只是很想让某个人也看看你。\n\n"
            "理智归零的那一刻，\n你才明白它们为什么这么安静。"),
}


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
        self.save = _load_save()
        self.mode = "intro"           # intro / play / over
        self.keys = set()
        self.mouse = None
        self._alive = True
        self._last = time.perf_counter()
        self._frame = 0
        self._job = None

        self._build_ui()
        self._draw_static()
        self._render()
        self._refresh_hud()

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

        side = tk.Frame(body, bg=C["panel"], width=SIDE_W)
        side.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
        side.pack_propagate(False)

        tk.Label(side, text="理智 SAN", font=(UI_FONT, 10, "bold"),
                 bg=C["panel"], fg=C["text"]).pack(anchor="w", padx=14,
                                                   pady=(12, 2))
        self.san_cv = tk.Canvas(side, width=SIDE_W - 28, height=16, bg=C["panel"],
                                highlightthickness=0)
        self.san_cv.pack(padx=14)
        self.san_var = tk.StringVar()
        tk.Label(side, textvariable=self.san_var, font=(UI_MONO, 9),
                 bg=C["panel"], fg=C["dim"]).pack(anchor="w", padx=14,
                                                  pady=(2, 8))

        tk.Label(side, text="体力", font=(UI_FONT, 9), bg=C["panel"],
                 fg=C["dim"]).pack(anchor="w", padx=14)
        self.sta_cv = tk.Canvas(side, width=SIDE_W - 28, height=8,
                                bg=C["panel"], highlightthickness=0)
        self.sta_cv.pack(padx=14, pady=(2, 10))

        self.potion_var = tk.StringVar()
        tk.Label(side, textvariable=self.potion_var, font=(UI_FONT, 10, "bold"),
                 bg=C["panel"], fg=C["potion"]).pack(anchor="w", padx=14)
        self.inv_var = tk.StringVar()
        tk.Label(side, textvariable=self.inv_var, font=(UI_FONT, 9),
                 bg=C["panel"], fg=C["dim"], justify="left").pack(anchor="w",
                                                                  padx=14, pady=(3, 8))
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
                            "E  炼药 · 躲柜子\n"
                            "鼠标左键 / 空格  扔药水\n"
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
    # ---------------- 静态层 ----------------
    def _draw_static(self):
        cv = self.cv
        cv.delete("static")
        cv.create_rectangle(0, 0, VIEW_W, VIEW_H, fill=C["floor"],
                            outline="", tags="static")
        for r in range(ROWS):
            for c in range(COLS):
                if (c, r) in self.sim.walls:
                    x, y = c * TILE, r * TILE
                    cv.create_rectangle(x, y, x + TILE, y + TILE,
                                        fill=C["wall"], outline="",
                                        tags="static")
                    cv.create_line(x + 1, y + 1, x + TILE - 1, y + 1,
                                   fill=C["wall_hi"], tags="static")
                elif (c + r) % 2 == 0:
                    cv.create_rectangle(c * TILE, r * TILE,
                                        c * TILE + TILE, r * TILE + TILE,
                                        fill=C["floor2"], outline="",
                                        tags="static")

        for lx, ly in self.sim.lamps:
            cv.create_oval(lx - LAMP_R, ly - LAMP_R, lx + LAMP_R, ly + LAMP_R,
                           fill="#191710", outline="#3a3220", tags="static")
            for i in range(3, 0, -1):
                rr = LAMP_R * 0.82 * i / 3.0
                cv.create_oval(lx - rr, ly - rr, lx + rr, ly + rr,
                               fill="#5a4c28", outline="", stipple="gray25",
                               tags="static")
            cv.create_oval(lx - 6, ly - 6, lx + 6, ly + 6, fill=C["lamp"],
                           outline="", tags="static")
            cv.create_text(lx, ly - LAMP_R - 8, text="灯", font=(UI_FONT, 8),
                           fill="#8a7a4a", tags="static")

        cx, cy = self.sim.cauldron
        cv.create_oval(cx - 20, cy - 20, cx + 20, cy + 20, fill="#0f2a27",
                       outline=C["cauldron"], width=2, tags="static")
        cv.create_oval(cx - 13, cy - 13, cx + 13, cy + 13, fill="#16423c",
                       outline="", tags="static")
        cv.create_text(cx, cy + 30, text="坩埚", font=(UI_FONT, 8),
                       fill=C["cauldron"], tags="static")

        for hx, hy in self.sim.hides:
            cv.create_rectangle(hx - 15, hy - 18, hx + 15, hy + 18,
                                fill="#1a2029", outline="#56657a", width=1,
                                tags="static")
            cv.create_line(hx, hy - 18, hx, hy + 18, fill="#56657a",
                           tags="static")
            cv.create_text(hx, hy + 28, text="柜子", font=(UI_FONT, 8),
                           fill=C["faint"], tags="static")

        self._draw_exit()

    def _draw_exit(self):
        cv = self.cv
        cv.delete("exit")
        ex, ey = self.sim.exit
        opened = self.sim.saved >= self.sim.total
        col = C["exit_open"] if opened else C["exit_closed"]
        cv.create_rectangle(ex - 17, ey - 17, ex + 17, ey + 17, fill=col,
                            outline="#ffffff" if opened else "#5a4a50",
                            width=2, tags="exit")
        cv.create_text(ex, ey - 28, text="大门" if opened else "大门（锁着）",
                       font=(UI_FONT, 8), fill=col, tags="exit")

    # ---------------- 动态层 ----------------
    def _render(self):
        cv = self.cv
        cv.delete("dyn")
        sim = self.sim
        p = sim.player
        t = sim.time

        for it in sim.items:
            self._draw_item(it, t)

        for h in sim.humans:
            k = min(1.0, h["t"] / 2.6)
            r = 11
            cv.create_oval(h["x"] - r, h["y"] - r, h["x"] + r, h["y"] + r,
                           fill=C["human"], outline="", stipple="gray50" if k > 0.6 else "",
                           tags="dyn")
            cv.create_text(h["x"], h["y"] - 22,
                           text=f"{h['name']}：……我刚才在干什么？",
                           font=(UI_FONT, 8), fill=C["human"], tags="dyn")

        for e in sim.enemies:
            self._draw_enemy(e, p)

        for b in sim.bottles:
            cv.create_oval(b["x"] - 5, b["y"] - 5, b["x"] + 5, b["y"] + 5,
                           fill=C["potion"], outline="#eafffb", tags="dyn")

        self._draw_player(p)
        self._draw_fx(p, t)

        if self.mode == "intro":
            self._draw_intro()
        elif self.mode == "over":
            self._draw_over()

    def _draw_item(self, it, t):
        cv = self.cv
        x = it["x"]
        y = it["y"] + math.sin(t * 2.4 + x) * 1.6
        k = it["kind"]
        if k == "a":       # 荧光苔
            for dx, dy in ((-5, 2), (0, -4), (5, 2), (0, 5)):
                cv.create_oval(x + dx - 4, y + dy - 4, x + dx + 4, y + dy + 4,
                               fill="#58d68d", outline="", tags="dyn")
        elif k == "b":     # 蓝试剂
            cv.create_rectangle(x - 5, y - 4, x + 5, y + 8, fill="#4aa8ff",
                                outline="#cfe8ff", tags="dyn")
            cv.create_rectangle(x - 2, y - 9, x + 2, y - 4, fill="#cfe8ff",
                                outline="", tags="dyn")
        else:              # 骨粉
            cv.create_polygon(x - 8, y + 6, x, y - 7, x + 8, y + 6,
                              fill="#e8e2d4", outline="", tags="dyn")

    def _draw_enemy(self, e, p):
        cv = self.cv
        x, y, r = e["x"], e["y"], e["r"]
        mother = e["kind"] == "mother"
        body = C["mother"] if mother else C["stalker"]
        edge = C["mother_edge"] if mother else C["stalker_edge"]

        if e["sees"]:
            cv.create_line(x, y, p["x"], p["y"], fill=C["pupil_hot"],
                           width=2 if mother else 1, dash=(4, 6), tags="dyn")
        cv.create_oval(x - r, y - r, x + r, y + r, fill=body, outline=edge,
                       width=3 if e["rage"] > 0 else 2, tags="dyn")

        eyes = [(0, 0, r * 0.52)]
        if mother:
            eyes += [(-r * 0.5, -r * 0.45, r * 0.26), (r * 0.5, -r * 0.45, r * 0.26)]
        for ox, oy, er in eyes:
            ex, ey = x + ox, y + oy
            cv.create_oval(ex - er, ey - er, ex + er, ey + er, fill=C["eye"],
                           outline="", tags="dyn")
            pr = max(2.0, er * 0.45)
            dx, dy = math.cos(e["face"]), math.sin(e["face"])
            px, py = ex + dx * er * 0.42, ey + dy * er * 0.42
            cv.create_oval(px - pr, py - pr, px + pr, py + pr,
                           fill=C["pupil_hot"] if e["sees"] else C["pupil"],
                           outline="", tags="dyn")
        if e["state"] != "wander":
            cv.create_text(x, y - r - 10,
                           text="母体" if mother else e["name"],
                           font=(UI_FONT, 8), fill=edge, tags="dyn")

    def _draw_player(self, p):
        cv = self.cv
        x, y, r = p["x"], p["y"], p["r"]
        if p["hidden"] > 0:
            cv.create_oval(x - r, y - r, x + r, y + r, fill=C["you"],
                           outline=C["you_edge"], stipple="gray50", tags="dyn")
            cv.create_text(x, y - r - 12,
                           text=f"躲着 {p['hidden']:.0f}s", font=(UI_FONT, 8),
                           fill=C["you_edge"], tags="dyn")
            return
        cv.create_oval(x - r, y - r, x + r, y + r, fill=C["you"],
                       outline=C["you_edge"], width=2, tags="dyn")
        dx, dy = math.cos(p["face"]), math.sin(p["face"])
        cv.create_line(x + dx * r * 0.4, y + dy * r * 0.4,
                       x + dx * (r + 7), y + dy * (r + 7),
                       fill=C["you_edge"], width=3, tags="dyn")

    def _draw_fx(self, p, t):
        cv = self.cv
        san = p["san"]
        if san < 45:
            n = int((45 - san) / 3) + 2
            for _ in range(n):
                x = random.randrange(0, VIEW_W)
                y = random.randrange(0, VIEW_H)
                s = random.randrange(2, 7)
                cv.create_rectangle(x, y, x + s, y + s, fill="#6b3fa0",
                                    outline="", stipple="gray25", tags="dyn")
        if san < 25:
            w = 2 + int(4 * abs(math.sin(t * 5)))
            cv.create_rectangle(1, 1, VIEW_W - 1, VIEW_H - 1,
                                outline=C["san_bad"], width=w, tags="dyn")

    def _draw_intro(self):
        cv = self.cv
        x0, y0 = 150, 70
        x1, y1 = VIEW_W - 150, VIEW_H - 70
        cv.create_rectangle(x0, y0, x1, y1, fill="#05070a", outline=C["line"],
                            width=2, tags="dyn")
        cv.create_text(VIEW_W / 2, y0 + 44, text="凝视者", font=(UI_FONT, 26, "bold"),
                       fill=C["text"], tags="dyn")
        cv.create_text(VIEW_W / 2, y0 + 76, text="THE STARE", font=(UI_MONO, 10),
                       fill=C["stalker_edge"], tags="dyn")
        y = y0 + 120
        for line in RULES:
            cv.create_text(x0 + 60, y, text=line, font=(UI_FONT, 11),
                           fill=C["dim"], anchor="w", tags="dyn")
            y += 28
        cv.create_text(VIEW_W / 2, y1 - 38, text="点击画面，或按任意键开始",
                       font=(UI_FONT, 12, "bold"), fill=C["lamp"], tags="dyn")

    def _draw_over(self):
        cv = self.cv
        sim = self.sim
        won = sim.over and sim.over[0] == "won"
        x0, y0 = 210, 130
        x1, y1 = VIEW_W - 210, VIEW_H - 130
        cv.create_rectangle(x0, y0, x1, y1, fill="#05070a", outline=C["line"],
                            width=2, tags="dyn")
        if won:
            title = "你带着他们出来了"
            body = (f"{sim.saved} 个人变回了人。\n"
                    f"身后还有东西在看着你，但它没有跟出来。\n\n"
                    f"用时 {_fmt_time(sim.time)}    被盯着 {_fmt_time(sim.stare_time)}")
            col = C["exit_open"]
        else:
            title, body = ENDING[sim.over[1]]
            col = C["san_bad"]
        cv.create_text(VIEW_W / 2, y0 + 52, text=title, font=(UI_FONT, 22, "bold"),
                       fill=col, tags="dyn")
        cv.create_text(VIEW_W / 2, y0 + 150, text=body, font=(UI_FONT, 11),
                       fill=C["text"], justify="center", tags="dyn")
        cv.create_text(VIEW_W / 2, y1 - 34, text="按 R 重来      Esc 关闭",
                       font=(UI_FONT, 11, "bold"), fill=C["lamp"], tags="dyn")

    # ---------------- HUD ----------------
    def _refresh_hud(self):
        sim = self.sim
        p = sim.player
        san = p["san"]
        col = C["san_ok"] if san > 60 else (C["san_warn"] if san > 30 else C["san_bad"])
        w = SIDE_W - 28
        self.san_cv.delete("all")
        self.san_cv.create_rectangle(0, 0, w, 16, fill="#111820", outline=C["line"])
        if san > 0:
            self.san_cv.create_rectangle(1, 1, max(2, w * san / 100.0), 15,
                                         fill=col, outline="")
        self.san_var.set(f"{san:5.1f}" + ("   它在看你" if any(e["sees"] for e in sim.enemies)
                                           else ""))
        self.sta_cv.delete("all")
        self.sta_cv.create_rectangle(0, 0, w, 8, fill="#111820", outline=C["line"])
        if p["stamina"] > 0:
            self.sta_cv.create_rectangle(1, 1, max(2, w * p["stamina"] / 100.0), 7,
                                         fill=C["you_edge"], outline="")

        self.potion_var.set(f"醒神药水  {sim.potions}/{POTION_MAX}")
        self.inv_var.set("   ".join(f"{ITEM_NAME[k]} {sim.inv[k]}/{INV_MAX}"
                                    for k in "abc"))
        if sim.saved >= sim.total:
            self.goal_var.set("大门开了——跑向出口。")
        elif sim.potions:
            self.goal_var.set("把药水泼到它们身上（母体除外）。")
        elif all(sim.inv[k] >= 1 for k in "abc"):
            self.goal_var.set("材料齐了，去坩埚按 E 炼药。")
        else:
            self.goal_var.set("捡齐三种材料，去坩埚炼药。")
        self.saved_var.set(f"已救回 {sim.saved}/{sim.total}")
        self.time_var.set(_fmt_time(sim.time))
        self.log_var.set("\n".join("· " + m for m in sim.log[-6:]))
        if any(e["sees"] for e in sim.enemies):
            self.foot_var.set("它在看你——移开视线，别回看。")
        elif sim.in_lamp(p["x"], p["y"]):
            self.foot_var.set("灯下它们看不见你。")
        else:
            self.foot_var.set("它们不追你，它们只是看着你。")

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
            self.mouse = ("throw", self.sim.player["x"] + math.cos(self.sim.player["face"]),
                          self.sim.player["y"] + math.sin(self.sim.player["face"]))

    def _on_key_up(self, ev):
        self.keys.discard(ev.keysym)

    def _on_click(self, ev):
        if self.mode == "intro":
            self._start()
        elif self.mode == "play":
            self.mouse = ("throw", ev.x, ev.y)

    def _gather(self):
        ks = self.keys
        dx = dy = 0.0
        if "w" in ks or "Up" in ks:
            dy -= 1
        if "s" in ks or "Down" in ks:
            dy += 1
        if "a" in ks or "Left" in ks:
            dx -= 1
        if "d" in ks or "Right" in ks:
            dx += 1
        inp = {"dx": dx, "dy": dy,
               "sprint": "Shift_L" in ks or "Shift_R" in ks}
        m = self.mouse
        self.mouse = None
        if m:
            if m[0] == "interact":
                inp["interact"] = True
            else:
                inp["throw"] = (m[1], m[2])
        return inp

    # ---------------- 流程 ----------------
    def _start(self):
        self.mode = "play"
        self._last = time.perf_counter()

    def _restart(self):
        self.sim.reset()
        self.keys.clear()
        self.mouse = None
        self.mode = "play"
        self._draw_static()
        self._refresh_hud()
        self._last = time.perf_counter()

    def _finish(self):
        self.mode = "over"
        sim = self.sim
        self.save["plays"] = int(self.save.get("plays", 0)) + 1
        self.save["best_saved"] = max(int(self.save.get("best_saved", 0)), sim.saved)
        if sim.over[0] == "won":
            best = self.save.get("best_time")
            if not best or sim.time < best:
                self.save["best_time"] = round(sim.time, 1)
            self.save["clears"] = int(self.save.get("clears", 0)) + 1
        _save_game(self.save)
        self._draw_exit()

    def _tick(self):
        if not self._alive:
            return
        now = time.perf_counter()
        dt = min(0.05, max(0.0, now - self._last))
        self._last = now
        if self.mode == "play":
            self.sim.update(dt, self._gather())
            if self.sim.over:
                self._finish()
        self._render()
        self._frame += 1
        if self._frame % 4 == 0:
            self._refresh_hud()
        self._job = self.win.after(16, self._tick)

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
    return StalkerGame(main_app)
