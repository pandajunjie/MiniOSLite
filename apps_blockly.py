# apps_blockly.py
# MiniOS 图形化编程（积木编程）
# 设计要点：积木 -> 内部指令表 -> 自解释执行，全程不使用 eval / exec。
# 用户输入的参数只在“数值/文本”两个方向上被解释，不能变成代码。

import tkinter as tk
import math
from tkinter import messagebox, scrolledtext

# ==================== 配色（与主系统深色主题一致） ====================
C = {
    "bg": "#1a1a2e",
    "panel": "#16213e",
    "card": "#0f3460",
    "hover": "#1e4d8c",
    "accent": "#00d4ff",
    "accent2": "#e94560",
    "gold": "#ffd700",
    "text": "#ffffff",
    "dim": "#a0a8b8",
    "border": "#2b3a55",
    "stage": "#0d1b2a",
    "grid": "#14213d",
}

# ==================== 积木定义 ====================
BLOCK_SPEC = {
    "start":     ("🏁 开始",     "#2ecc71", []),
    "move":      ("➡ 前进",      "#3498db", ["步数"]),
    "turn":      ("🔄 转向",      "#f39c12", ["角度"]),
    "say":       ("💬 说话",      "#9b59b6", ["内容"]),
    "wait":      ("⏳ 等待",      "#e74c3c", ["秒"]),
    "repeat":    ("🔁 重复 N 次",  "#00bcd4", ["次数"]),
    "endrepeat": ("⏹ 循环结束",   "#00bcd4", []),
    "set":       ("📦 设变量",    "#e91e63", ["变量", "值"]),
    "show":      ("🖨 显示变量",  "#795548", ["变量"]),
}

MAX_STEPS = 20000      # 单次运行最多展开的指令条数，防死循环
TICK_MS = 90           # 每步间隔


def _num(s, default, lo=None, hi=None):
    """把输入安全地转成数字，失败则用默认值。"""
    try:
        v = float(str(s).strip())
    except Exception:
        v = float(default)
    if lo is not None and v < lo:
        v = float(lo)
    if hi is not None and v > hi:
        v = float(hi)
    return v


def open_blockly(main_app):
    """入口：由 App Store / 桌面图标调用。"""
    parent = getattr(main_app, "root", None)
    if parent is None:
        return

    top = tk.Toplevel(parent)
    if hasattr(main_app, "register_window"):
        win = main_app.register_window(top)
    else:
        win = top
    win.title("🧩 积木编程")
    win.configure(bg=C["bg"])
    win.resizable(True, True)
    win.geometry("1020x660")
    try:
        win.geometry(f"+{(win.winfo_screenwidth() - 1020) // 2}+{max(0, (win.winfo_screenheight() - 660) // 3)}")
    except Exception:
        pass

    blocks = []               # 程序区里的积木（按顺序）
    variables = {}            # 变量表
    turtle_state = {"x": 240.0, "y": 160.0, "a": 0.0}
    run_state = {"timer": None, "steps": [], "idx": 0}

    # ==================== 顶栏 ====================
    head = tk.Frame(win, bg=C["panel"], height=54)
    head.pack(fill=tk.X)
    head.pack_propagate(False)

    tk.Label(head, text="🧩", font=("Segoe UI Emoji", 16), bg=C["panel"], fg=C["accent"]).pack(side=tk.LEFT, padx=(14, 6))
    tk.Label(head, text="积木编程", font=("微软雅黑", 15, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    tk.Label(head, text="点左侧积木添加 · 拖动不了也没事 · 右键/✕ 删除",
             font=("微软雅黑", 9), bg=C["panel"], fg=C["dim"]).pack(side=tk.LEFT, padx=12)

    status_var = tk.StringVar(value="就绪")

    # ==================== 主区域 ====================
    body = tk.Frame(win, bg=C["bg"])
    body.pack(fill=tk.BOTH, expand=True, padx=8, pady=(6, 2))

    # ---------- 左：工具箱 ----------
    left = tk.Frame(body, bg=C["panel"], width=170)
    left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))
    left.pack_propagate(False)

    tk.Label(left, text="积木工具箱", font=("微软雅黑", 11, "bold"),
             bg=C["panel"], fg=C["text"]).pack(pady=(10, 8))

    # ---------- 中：程序区 ----------
    mid = tk.Frame(body, bg=C["panel"], width=300)
    mid.pack(side=tk.LEFT, fill=tk.BOTH, padx=(0, 6))
    mid.pack_propagate(False)

    mid_head = tk.Frame(mid, bg=C["panel"])
    mid_head.pack(fill=tk.X, padx=8, pady=(8, 4))
    tk.Label(mid_head, text="程序", font=("微软雅黑", 11, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    block_count = tk.Label(mid_head, text="0 块", font=("微软雅黑", 9),
                           bg=C["panel"], fg=C["dim"])
    block_count.pack(side=tk.RIGHT)

    prog_canvas = tk.Canvas(mid, bg=C["panel"], highlightthickness=0, bd=0)
    prog_canvas.pack(fill=tk.BOTH, expand=True, padx=(4, 0), pady=(0, 4))
    prog_scroll = tk.Scrollbar(mid, orient=tk.VERTICAL, command=prog_canvas.yview)
    prog_scroll.pack(side=tk.RIGHT, fill=tk.Y)
    prog_canvas.configure(yscrollcommand=prog_scroll.set)

    inner = tk.Frame(prog_canvas, bg=C["panel"])
    inner_id = prog_canvas.create_window((0, 0), window=inner, anchor="nw")

    def _inner_conf(_e=None):
        prog_canvas.configure(scrollregion=prog_canvas.bbox("all"))
        prog_canvas.itemconfigure(inner_id, width=max(prog_canvas.winfo_width(), 10))

    inner.bind("<Configure>", _inner_conf)
    prog_canvas.bind("<Configure>", _inner_conf)

    # 空态提示
    empty_hint = tk.Label(inner, text="这里还是空的\n\n从左边点一块积木开始",
                          font=("微软雅黑", 10), bg=C["panel"], fg=C["dim"], justify=tk.CENTER)

    # ---------- 右：舞台 + 日志 ----------
    right = tk.Frame(body, bg=C["panel"])
    right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    stage_head = tk.Frame(right, bg=C["panel"])
    stage_head.pack(fill=tk.X, padx=10, pady=(8, 2))
    tk.Label(stage_head, text="舞台（海龟从这里出发）", font=("微软雅黑", 10, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    tk.Label(stage_head, textvariable=status_var, font=("微软雅黑", 9),
             bg=C["panel"], fg=C["accent"]).pack(side=tk.RIGHT)

    stage = tk.Canvas(right, width=480, height=320, bg=C["stage"],
                      highlightthickness=1, highlightbackground=C["border"])
    stage.pack(fill=tk.X, padx=10, pady=(2, 6))

    var_line = tk.Label(right, text="变量：无", font=("Consolas", 9),
                        bg=C["panel"], fg=C["dim"], anchor="w")
    var_line.pack(fill=tk.X, padx=12)

    tk.Label(right, text="运行输出", font=("微软雅黑", 10, "bold"),
             bg=C["panel"], fg=C["text"], anchor="w").pack(fill=tk.X, padx=10, pady=(8, 0))

    log_box = scrolledtext.ScrolledText(right, height=7, font=("Consolas", 10),
                                        bg="#0d1b2a", fg="#7fdbca", relief=tk.FLAT,
                                        insertbackground="#7fdbca", wrap=tk.WORD)
    log_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(2, 10))

    # ==================== 舞台绘制 ====================
    def draw_stage_bg():
        stage.delete("all")
        for i in range(0, 480, 40):
            stage.create_line(i, 0, i, 320, fill=C["grid"])
        for j in range(0, 320, 40):
            stage.create_line(0, j, 480, j, fill=C["grid"])
        stage.create_text(8, 8, text="480×320 · 起点在中心", anchor="nw",
                          fill="#4a5a78", font=("微软雅黑", 8))
        draw_turtle()

    def draw_turtle():
        stage.delete("turtle")
        x, y = turtle_state["x"], turtle_state["y"]
        a = math.radians(turtle_state["a"])
        pts = []
        for dx, dy in [(15, 0), (-9, 9), (-9, -9)]:
            rx = dx * math.cos(a) - dy * math.sin(a)
            ry = -(dx * math.sin(a) + dy * math.cos(a))
            pts += [x + rx, y + ry]
        stage.create_polygon(pts, fill=C["accent"], outline=C["gold"], width=1, tags="turtle")

    def refresh_vars():
        if variables:
            txt = " · ".join(f"{k}={v}" for k, v in variables.items())
            var_line.config(text="变量：" + txt, fg=C["text"])
        else:
            var_line.config(text="变量：无", fg=C["dim"])

    def log(msg):
        log_box.insert(tk.END, msg + "\n")
        log_box.see(tk.END)

    # ==================== 程序区渲染 ====================
    def refresh_counter():
        for i, b in enumerate(blocks):
            b["num"].config(text=str(i + 1))
        block_count.config(text=f"{len(blocks)} 块")
        if blocks:
            empty_hint.pack_forget()
        else:
            empty_hint.pack(pady=40)

    def reorder():
        for b in blocks:
            b["frame"].pack_forget()
        for b in blocks:
            b["frame"].pack(fill=tk.X, padx=6, pady=3)
        refresh_counter()

    def delete_block(blk):
        try:
            blk["frame"].destroy()
        except Exception:
            pass
        if blk in blocks:
            blocks.remove(blk)
        reorder()

    def move_block(blk, delta):
        if blk not in blocks:
            return
        i = blocks.index(blk)
        j = i + delta
        if 0 <= j < len(blocks):
            blocks[i], blocks[j] = blocks[j], blocks[i]
            reorder()

    def add_block(kind):
        name, color, params = BLOCK_SPEC[kind]
        outer = tk.Frame(inner, bg=C["border"])
        outer.pack(fill=tk.X, padx=6, pady=3)

        card = tk.Frame(outer, bg=color)
        card.pack(fill=tk.X, padx=1, pady=1)

        row = tk.Frame(card, bg=color)
        row.pack(fill=tk.X, padx=4, pady=3)

        num = tk.Label(row, text="", width=2, font=("Consolas", 9, "bold"),
                       bg=color, fg="#ffffff")
        num.pack(side=tk.LEFT)
        tk.Label(row, text=name, font=("微软雅黑", 10, "bold"),
                 bg=color, fg="#ffffff").pack(side=tk.LEFT, padx=2)

        rec = {"type": kind, "frame": outer, "num": num, "params": {}}

        xb = tk.Label(row, text="✕", font=("Arial", 9, "bold"), bg=color, fg="#ffffff", cursor="hand2")
        xb.pack(side=tk.RIGHT, padx=(0, 2))
        xb.bind("<Button-1>", lambda e, b=rec: delete_block(b))
        db = tk.Label(row, text="▼", font=("Arial", 9, "bold"), bg=color, fg="#ffffff", cursor="hand2")
        db.pack(side=tk.RIGHT, padx=4)
        db.bind("<Button-1>", lambda e, b=rec: move_block(b, 1))
        ub = tk.Label(row, text="▲", font=("Arial", 9, "bold"), bg=color, fg="#ffffff", cursor="hand2")
        ub.pack(side=tk.RIGHT, padx=4)
        ub.bind("<Button-1>", lambda e, b=rec: move_block(b, -1))

        if params:
            prow = tk.Frame(card, bg=color)
            prow.pack(fill=tk.X, padx=(22, 6), pady=(0, 5))
            for p_name in params:
                tk.Label(prow, text=p_name, font=("微软雅黑", 9),
                         bg=color, fg="#ffffff").pack(side=tk.LEFT)
                ent = tk.Entry(prow, width=9, font=("Consolas", 9), bg="#ffffff",
                               fg="#1a1a2e", relief=tk.FLAT, insertbackground="#1a1a2e")
                ent.pack(side=tk.LEFT, padx=(3, 12))
                placeholder = f"<{p_name}>"
                ent.insert(0, placeholder)
                ent.bind("<FocusIn>", lambda e, en=ent, ph=placeholder: (
                    en.delete(0, tk.END) if en.get() == ph else None))
                ent.bind("<FocusOut>", lambda e, en=ent, ph=placeholder: (
                    en.insert(0, ph) if not en.get().strip() else None))
                rec["params"][p_name] = ent

        blocks.append(rec)
        reorder()

    # ==================== 读取参数 / 编译 ====================
    def param(blk, key, default=""):
        ent = blk["params"].get(key)
        if ent is None:
            return default
        s = ent.get().strip()
        if not s or (s.startswith("<") and s.endswith(">")):
            return default
        return s

    def build_instrs():
        """把积木列表解析成嵌套指令表；未闭合的 repeat 视为到末尾结束。"""
        def parse(seq):
            out = []
            i = 0
            while i < len(seq):
                b = seq[i]
                t = b["type"]
                if t == "endrepeat":
                    i += 1
                    continue
                if t == "repeat":
                    n = int(_num(param(b, "次数", "3"), 3, 1, 999))
                    body = []
                    depth = 1
                    j = i + 1
                    while j < len(seq):
                        tj = seq[j]["type"]
                        if tj == "repeat":
                            depth += 1
                        elif tj == "endrepeat":
                            depth -= 1
                            if depth == 0:
                                break
                        body.append(seq[j])
                        j += 1
                    out.append(("repeat", n, parse(body)))
                    i = j + 1 if j < len(seq) else len(seq)
                    continue
                out.append((t, {k: param(b, k) for k in b["params"].keys()}) if b["params"]
                           else (t, {}))
                i += 1
            return out
        return parse(blocks)

    # ==================== 执行 ====================
    def do_action(kind, p):
        """执行一步，返回额外延时（毫秒）。"""
        if kind == "start":
            turtle_state.update({"x": 240.0, "y": 160.0, "a": 0.0})
            stage.delete("pen")
            draw_turtle()
            log("🏁 程序开始")
            return 0

        if kind == "move":
            n = _num(p.get("步数", "20"), 20, -500, 500)
            a = math.radians(turtle_state["a"])
            nx = turtle_state["x"] + n * math.cos(a)
            ny = turtle_state["y"] - n * math.sin(a)
            nx = min(max(nx, 4), 476)
            ny = min(max(ny, 4), 316)
            stage.create_line(turtle_state["x"], turtle_state["y"], nx, ny,
                              fill=C["gold"], width=2, tags="pen")
            turtle_state["x"], turtle_state["y"] = nx, ny
            draw_turtle()
            return 0

        if kind == "turn":
            turtle_state["a"] = (turtle_state["a"] + _num(p.get("角度", "90"), 90, -360, 360)) % 360
            draw_turtle()
            return 0

        if kind == "say":
            log("💬 " + str(p.get("内容", "Hello")))
            return 0

        if kind == "wait":
            s = _num(p.get("秒", "1"), 1, 0, 5)
            log(f"⏳ 等待 {s:g} 秒")
            return int(s * 1000)

        if kind == "set":
            name = (p.get("变量", "x") or "x").strip()
            raw = (p.get("值", "0") or "0").strip()
            try:
                variables[name] = float(raw)
                if variables[name].is_integer():
                    variables[name] = int(variables[name])
            except Exception:
                variables[name] = raw
            refresh_vars()
            log(f"📦 {name} = {variables[name]}")
            return 0

        if kind == "show":
            name = (p.get("变量", "x") or "x").strip()
            log(f"🖨 {name} = {variables.get(name, '未定义')}")
            return 0

        return 0

    def tick():
        rs = run_state
        if rs["idx"] >= len(rs["steps"]):
            rs["timer"] = None
            status_var.set(f"✅ 完成 · {len(rs['steps'])} 步")
            log("✅ 程序结束")
            return
        kind, p = rs["steps"][rs["idx"]]
        rs["idx"] += 1
        extra = 0
        try:
            extra = do_action(kind, p) or 0
        except Exception as ex:
            log(f"❌ 第 {rs['idx']} 步出错：{ex}")
        status_var.set(f"运行中 {rs['idx']}/{len(rs['steps'])}")
        rs["timer"] = win.after(TICK_MS + extra, tick)

    def run():
        if run_state["timer"]:
            return
        if not blocks:
            messagebox.showinfo("提示", "程序区还是空的，先从左边点一块积木。", parent=win)
            return

        instrs = build_instrs()
        flat = []

        def flatten(seq):
            for it in seq:
                if len(flat) > MAX_STEPS:
                    return
                if it[0] == "repeat":
                    for _ in range(it[1]):
                        flatten(it[2])
                        if len(flat) > MAX_STEPS:
                            return
                else:
                    flat.append(it)

        flatten(instrs)
        if not flat:
            messagebox.showinfo("提示", "没有可执行的内容。", parent=win)
            return
        if len(flat) >= MAX_STEPS:
            log(f"⚠ 步骤超过 {MAX_STEPS}，已截断")

        run_state.update({"steps": flat, "idx": 0, "timer": None})
        turtle_state.update({"x": 240.0, "y": 160.0, "a": 0.0})
        stage.delete("pen")
        draw_turtle()
        variables.clear()
        refresh_vars()
        log_box.delete("1.0", tk.END)
        status_var.set(f"运行中 0/{len(flat)}")
        tick()

    def stop():
        if run_state["timer"]:
            try:
                win.after_cancel(run_state["timer"])
            except Exception:
                pass
            run_state["timer"] = None
            status_var.set(f"⏹ 已停止 · 第 {run_state['idx']} 步")
            log("⏹ 已停止")

    # ==================== 生成 Python 代码 ====================
    def gen_code():
        instrs = build_instrs()
        if not instrs:
            messagebox.showinfo("提示", "程序区是空的，先生成几条指令吧。", parent=win)
            return
        lines = [
            "# 由 MiniOS 积木编程生成（Python + turtle）",
            "# 注意：这是给你看的代码，MiniOS 内部并不执行它",
            "import turtle",
            "import time",
            "",
            "t = turtle.Turtle()",
            "t.speed(3)",
            "",
        ]

        def emit(seq, ind):
            pad = "    " * ind
            for it in seq:
                if it[0] == "repeat":
                    lines.append(f"{pad}for _ in range({it[1]}):")
                    emit(it[2], ind + 1)
                    continue
                k, p = it
                if k == "start":
                    lines.append(f"{pad}print('程序开始')")
                elif k == "move":
                    lines.append(f"{pad}t.forward({_num(p.get('步数', '20'), 20, -500, 500):g})")
                elif k == "turn":
                    lines.append(f"{pad}t.left({_num(p.get('角度', '90'), 90, -360, 360):g})")
                elif k == "say":
                    lines.append(f"{pad}print({str(p.get('内容', 'Hello'))!r})")
                elif k == "wait":
                    lines.append(f"{pad}time.sleep({_num(p.get('秒', '1'), 1, 0, 5):g})")
                elif k == "set":
                    lines.append(f"{pad}{p.get('变量', 'x')} = {p.get('值', '0')}")
                elif k == "show":
                    lines.append(f"{pad}print({p.get('变量', 'x')})")

        emit(instrs, 1)
        log_box.delete("1.0", tk.END)
        log_box.insert("1.0", "\n".join(lines))
        status_var.set("已生成代码（仅展示，不执行）")

    # ==================== 清空 / 示例 ====================
    def clear_all():
        if not blocks:
            return
        if messagebox.askyesno("清空", "清空程序区所有积木？", parent=win):
            for b in blocks:
                try:
                    b["frame"].destroy()
                except Exception:
                    pass
            blocks.clear()
            reorder()
            log_box.delete("1.0", tk.END)
            status_var.set("就绪")

    def load_demo():
        if blocks and not messagebox.askyesno("示例", "会先清空当前程序，继续吗？", parent=win):
            return
        for b in blocks:
            try:
                b["frame"].destroy()
            except Exception:
                pass
        blocks.clear()

        add_block("start")
        add_block("repeat")
        add_block("move")
        add_block("turn")
        add_block("endrepeat")
        add_block("say")
        # 填参数
        for b in blocks:
            if b["type"] == "repeat":
                b["params"]["次数"].delete(0, tk.END)
                b["params"]["次数"].insert(0, "4")
            elif b["type"] == "move":
                b["params"]["步数"].delete(0, tk.END)
                b["params"]["步数"].insert(0, "80")
            elif b["type"] == "turn":
                b["params"]["角度"].delete(0, tk.END)
                b["params"]["角度"].insert(0, "90")
            elif b["type"] == "say":
                b["params"]["内容"].delete(0, tk.END)
                b["params"]["内容"].insert(0, "画完一个正方形")
        status_var.set("已载入示例：画正方形")

    # 工具箱按钮（在定义完 add_block 后填充）
    # 底部两个按钮先占位，保证贴底不被积木列表挤掉
    tk.Button(left, text="🗑 清空程序", command=clear_all,
              font=("微软雅黑", 9), bg="#7f8c8d", fg="#ffffff", relief=tk.FLAT,
              cursor="hand2", bd=0, pady=4,
              activebackground=C["hover"], activeforeground="#ffffff").pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(2, 8))
    tk.Button(left, text="⭐ 示例：画正方形", command=load_demo,
              font=("微软雅黑", 9), bg=C["card"], fg=C["text"], relief=tk.FLAT,
              cursor="hand2", bd=0, pady=4,
              activebackground=C["hover"], activeforeground="#ffffff").pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=2)
    tk.Frame(left, bg=C["border"], height=1).pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=6)

    for kind in BLOCK_SPEC.keys():
        name, color, _ = BLOCK_SPEC[kind]
        b = tk.Button(left, text=name, command=lambda k=kind: add_block(k),
                      font=("微软雅黑", 10), bg=color, fg="#ffffff",
                      relief=tk.FLAT, cursor="hand2", bd=0, pady=5,
                      activebackground=C["hover"], activeforeground="#ffffff")
        b.pack(fill=tk.X, padx=8, pady=2)

    # 右侧按钮（在 head 里，靠右）
    btn_opts = dict(font=("微软雅黑", 10, "bold"), fg="#ffffff", relief=tk.FLAT,
                    cursor="hand2", bd=0, padx=14, pady=5,
                    activebackground=C["hover"], activeforeground="#ffffff")
    tk.Button(head, text="🗑 清空", command=clear_all, bg="#7f8c8d", **btn_opts).pack(side=tk.RIGHT, padx=(0, 12), pady=10)
    tk.Button(head, text="📋 生成代码", command=gen_code, bg="#3498db", **btn_opts).pack(side=tk.RIGHT, padx=4, pady=10)
    tk.Button(head, text="⏹ 停止", command=stop, bg="#e94560", **btn_opts).pack(side=tk.RIGHT, padx=4, pady=10)
    tk.Button(head, text="▶ 运行", command=run, bg="#2ecc71", **btn_opts).pack(side=tk.RIGHT, padx=4, pady=10)

    # 初始状态
    draw_stage_bg()
    refresh_vars()
    refresh_counter()
    log("就绪：拼几块积木，然后点「▶ 运行」。新手先点左边的「⭐ 示例：画正方形」。")

    def on_close():
        stop()
        try:
            win.destroy()
        except Exception:
            pass

    try:
        win.protocol("WM_DELETE_WINDOW", on_close)
    except Exception:
        pass

    return win
