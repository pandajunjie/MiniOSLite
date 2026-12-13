# -*- coding: utf-8 -*-
"""猛鬼宿舍 · 局内科研中心（独立模块）

这个文件不 import 游戏本体，只做两件事：
  1) TechTree  —— 科技点、三条升级线、倍率计算
  2) TechPanel —— 画在 Canvas 右下角的科研面板 + 点击命中

游戏侧只需要四个读数：
    coins   *= tree.gold_mul      # 金币产出
    door_max *= tree.door_mul     # 大门血量上限
    cooldown *= tree.cd_mul       # 炮塔冷却（攻速越快，cd 越短）
    tree.add(n)                   # 过夜/击杀时发科技点

面板每帧重画（游戏的 draw_scene 会 delete("all")，所以不能只建一次）。
点击逻辑只改 TechTree，想同步「门上限涨了，当前血量也补上」这种游戏内效果，
通过 on_upgrade 回调交给游戏自己处理，模块本身不知道 DormGame 的存在。
"""

# ----------------------------------------------------------------------
# 一、数据：三条科技线
# ----------------------------------------------------------------------
# per_lv：每级提升比例；max：封顶等级；unit：面板上显示的单位词
BRANCHES = (
    {"key": "rate", "name": "攻速", "full": "炮塔攻速", "color": "#7cf3ff",
     "per_lv": 0.10, "max": 6, "unit": "攻速"},
    {"key": "gold", "name": "金币", "full": "金币产出", "color": "#ffd24a",
     "per_lv": 0.12, "max": 6, "unit": "金币"},
    {"key": "door", "name": "门血", "full": "大门血量", "color": "#9be37a",
     "per_lv": 0.15, "max": 6, "unit": "上限"},
)

# 第 1~6 级各要多少科技点（升满一条线共 12 点）
COSTS = (1, 1, 2, 2, 3, 3)

BRANCH_BY_KEY = {b["key"]: b for b in BRANCHES}


class TechTree:
    """纯数据，不碰 UI。reset() 会保留对象本身，面板不用重新绑定。"""

    def __init__(self, start_points=3):
        self.reset(start_points)

    def reset(self, start_points=3):
        self.points = max(0, int(start_points))
        self.levels = {b["key"]: 0 for b in BRANCHES}

    # ---------- 发点 / 查询 ----------
    def add(self, n):
        n = int(n)
        if n > 0:
            self.points += n
        return self.points

    def cost(self, key):
        """下一级要几点；已满级返回 None"""
        lv = self.levels.get(key, 0)
        return COSTS[lv] if lv < len(COSTS) else None

    def percent(self, key):
        b = BRANCH_BY_KEY[key]
        return int(round(b["per_lv"] * 100 * self.levels.get(key, 0)))

    # ---------- 升级 ----------
    def upgrade(self, key):
        b = BRANCH_BY_KEY.get(key)
        if b is None:
            return False, "没有这条科技"
        lv = self.levels[key]
        if lv >= b["max"]:
            return False, f"{b.get('full', b['name'])} 已经满级了"
        cost = COSTS[lv]
        if self.points < cost:
            return False, (f"科技点不够：{b.get('full', b['name'])} "
                           f"要 {cost} 点，现有 {self.points}")
        self.points -= cost
        self.levels[key] = lv + 1
        pct = self.percent(key)
        return True, (f"{b.get('full', b['name'])} → Lv{lv + 1}"
                      f"（+{pct}% {b['unit']}），剩 {self.points} 点")

    # ---------- 给游戏读的倍率 ----------
    @property
    def rate_mul(self):
        """攻速倍率，例如 1.30 = 快 30%"""
        return 1.0 + 0.10 * self.levels["rate"]

    @property
    def cd_mul(self):
        """冷却倍率：攻速快 30% → 冷却 ×0.769"""
        return 1.0 / self.rate_mul

    @property
    def gold_mul(self):
        return 1.0 + 0.12 * self.levels["gold"]

    @property
    def door_mul(self):
        return 1.0 + 0.15 * self.levels["door"]

    def summary(self):
        return (f"科研 Lv{self.levels['rate']}/{self.levels['gold']}/"
                f"{self.levels['door']}，点数 {self.points}")


# ----------------------------------------------------------------------
# 二、面板：Canvas 右下角
# ----------------------------------------------------------------------
class TechPanel:
    """固定在画布右下角的科研中心。

    宽度只有 168：正好落在最右一列设施（x=540）右边的空地上，
    不会压住可建造格子；展开高 22 + 3×24 = 94，收起只剩标题条。

    点击用 click(x, y, left) 判定；返回 (是否消费点击, 提示文本, 升级的 key)。
    """

    W = 168
    HEAD = 22
    ROW = 24
    TAG = "dorm_tech_panel"

    def __init__(self, canvas, tree, x2=None, y2=None,
                 font_family="Microsoft YaHei", margin=6, on_upgrade=None):
        self.cv = canvas
        self.tree = tree
        self.ff = font_family
        self.on_upgrade = on_upgrade
        try:
            cw = int(canvas.cget("width"))
            chh = int(canvas.cget("height"))
        except Exception:
            cw, chh = 720, 420
        self.x2 = int(x2) if x2 is not None else cw - margin
        self.y2 = int(y2) if y2 is not None else chh - margin
        self.x1 = self.x2 - self.W
        self.collapsed = False
        self._mx = self._my = -9999

    # ---------- 几何 ----------
    @property
    def _h(self):
        return self.HEAD if self.collapsed else self.HEAD + self.ROW * len(BRANCHES)

    @property
    def _top(self):
        return self.y2 - self._h

    def _row_y(self, i):
        return self._top + self.HEAD + self.ROW * i + self.ROW / 2.0

    def _button_box(self, i):
        yc = self._row_y(i)
        return self.x2 - 30, yc - 8, self.x2 - 8, yc + 8

    def _inside(self, x, y):
        return self.x1 <= x <= self.x2 and self._top <= y <= self.y2

    def _row_hot(self, i):
        """鼠标是否停在第 i 行（整行高亮，按钮之外的空白也算）"""
        if self.collapsed:
            return False
        yc = self._row_y(i)
        return (self.x1 <= self._mx <= self.x2
                and abs(self._my - yc) <= self.ROW / 2.0)

    # ---------- 交互 ----------
    def hover(self, x, y):
        self._mx, self._my = x, y

    def click(self, x, y, left=True):
        if not self._inside(x, y):
            return False, "", None
        # 标题条：点一下收起 / 展开
        if y <= self._top + self.HEAD:
            if left:
                self.collapsed = not self.collapsed
            return True, "", None
        if not left:
            return True, "", None
        for i, b in enumerate(BRANCHES):
            bx1, by1, bx2, by2 = self._button_box(i)
            if bx1 <= x <= bx2 and by1 <= y <= by2:
                ok, msg = self.tree.upgrade(b["key"])
                if ok and self.on_upgrade is not None:
                    try:
                        self.on_upgrade(b["key"], msg)
                    except Exception:
                        pass
                return True, msg, (b["key"] if ok else None)
        return True, "", None

    # ---------- 绘制 ----------
    def draw(self):
        cv, t = self.cv, self.tree
        cv.delete(self.TAG)
        x1, x2, y1, y2 = self.x1, self.x2, self._top, self.y2
        tags = (self.TAG,)

        # 阴影 + 主体：左上角切一刀，像块科研终端而不是普通卡片
        cv.create_polygon(x1 + 8, y1 + 3, x2 + 3, y1 + 3, x2 + 3, y2 + 3,
                          x1 + 3, y2 + 3, x1 + 3, y1 + 9,
                          fill="#05080f", outline="", tags=tags)
        cv.create_polygon(x1 + 6, y1, x2, y1, x2, y2, x1, y2, x1, y1 + 6,
                          fill="#0b1424", outline="#2a4a7a", width=1, tags=tags)

        # 标题条
        cv.create_rectangle(x1 + 1, y1 + 1, x2 - 1, y1 + self.HEAD,
                            fill="#12233c", outline="", tags=tags)
        cv.create_rectangle(x1 + 1, y1 + 4, x1 + 4, y1 + self.HEAD - 4,
                            fill="#00d4ff", outline="", tags=tags)
        cv.create_line(x1 + 7, y1 + self.HEAD, x2 - 1, y1 + self.HEAD,
                       fill="#24405f", tags=tags)
        cv.create_text(x1 + 9, y1 + self.HEAD / 2.0, text="科研中心",
                       anchor="w", fill="#8fe9ff",
                       font=(self.ff, 9, "bold"), tags=tags)
        cv.create_text(x2 - 21, y1 + self.HEAD / 2.0,
                       text=f"科技点 {t.points}", anchor="e",
                       fill="#ffd24a", font=(self.ff, 8, "bold"), tags=tags)
        cv.create_text(x2 - 7, y1 + self.HEAD / 2.0 - 1,
                       text="▴" if self.collapsed else "▾", anchor="e",
                       fill="#93a4c0", font=(self.ff, 8), tags=tags)

        if self.collapsed:
            return

        for i, b in enumerate(BRANCHES):
            yc = self._row_y(i)
            if self._row_hot(i):
                cv.create_rectangle(x1 + 2, yc - self.ROW / 2.0 + 1,
                                    x2 - 2, yc + self.ROW / 2.0 - 1,
                                    fill="#101f36", outline="", tags=tags)
            if i:
                cv.create_line(x1 + 7, y1 + self.HEAD + self.ROW * i,
                               x2 - 7, y1 + self.HEAD + self.ROW * i,
                               fill="#1c2b44", tags=tags)
            cv.create_rectangle(x1 + 6, yc - 5, x1 + 8, yc + 5,
                                fill=b["color"], outline="", tags=tags)
            cv.create_text(x1 + 12, yc, text=b["name"], anchor="w",
                           fill="#dbe6f7", font=(self.ff, 8), tags=tags)

            # 6 格进度：亮几格就是几级，比只写 Lv 更快看懂
            lv = t.levels[b["key"]]
            for k in range(b["max"]):
                px = x1 + 44 + k * 7
                if k < lv:
                    cv.create_rectangle(px, yc - 3, px + 5, yc + 3,
                                        fill=b["color"], outline="", tags=tags)
                else:
                    cv.create_rectangle(px, yc - 3, px + 5, yc + 3,
                                        fill="#0e1829", outline="#263a58",
                                        tags=tags)
            cv.create_text(x1 + 92, yc, text=f"+{t.percent(b['key'])}%",
                           anchor="w", fill=b["color"],
                           font=(self.ff, 7), tags=tags)

            bx1, by1, bx2, by2 = self._button_box(i)
            cost = t.cost(b["key"])
            maxed = cost is None
            can = (not maxed) and t.points >= cost
            hot = (bx1 <= self._mx <= bx2 and by1 <= self._my <= by2)
            if maxed:
                fill, line, fg = "#1a2233", "#2a3345", "#6b7891"
            elif can:
                fill, line, fg = "#123a2a", ("#7ef0a0" if hot else "#2f8a5a"), "#8ef0b0"
            else:
                fill, line, fg = "#151d2c", ("#44506a" if hot else "#2a3345"), "#5c6a80"
            cv.create_rectangle(bx1, by1, bx2, by2, fill=fill,
                                outline=line, width=1, tags=tags)
            cv.create_text((bx1 + bx2) / 2.0, yc,
                           text="满" if maxed else f"+{cost}",
                           fill=fg, font=(self.ff, 7, "bold"), tags=tags)


# ----------------------------------------------------------------------
# 三、独立自测：直接 python dorm_tech.py
# ----------------------------------------------------------------------
if __name__ == "__main__":
    import tkinter as tk

    root = tk.Tk()
    root.title("科研中心 · 独立测试")
    cv = tk.Canvas(root, width=720, height=420, bg="#1a1e2e",
                   highlightthickness=0)
    cv.pack()
    tree = TechTree(3)
    panel = TechPanel(cv, tree, font_family="微软雅黑")

    def redraw(_=None):
        cv.delete("all")
        cv.create_rectangle(0, 0, 720, 420, fill="#1a1e2e", outline="")
        cv.create_text(20, 20, text="← 空白画布，右下角是科研面板",
                       anchor="w", fill="#5a6a85")
        panel.draw()

    def on_click(e):
        used, msg, _key = panel.click(e.x, e.y)
        if msg:
            root.title(f"科研中心 · {msg}")
        redraw()

    cv.bind("<Button-1>", on_click)
    cv.bind("<Motion>", lambda e: (panel.hover(e.x, e.y), redraw()))
    redraw()
    root.mainloop()
