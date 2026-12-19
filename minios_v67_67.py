# -*- coding: utf-8 -*-
"""MiniOS Lite v67.67 —— 完全重写 · 纯属整活版

独立单文件整活小程序，和 D:\\MiniOS 里的正经 v3.7 没有任何关系（一行主程序代码都没 import）。
直接运行：  python minios_v67_67.py

因为 v67.67 不是正式版：每次启动前都会「自动把原版程序全部备份」成一个 zip，
放在原版程序目录的  archive/backups/official_pre_v67_67_<时间>.zip（最多留最近 5 份，
原版文件没变就沿用上次那份，不会重复堆包）。整活版自己不会写坏原版任何文件。

声明：本版本中所有「系统更新 / 关机 / 蓝屏 / 恢复出厂设置」均为整活演出，
      全部是假的、假的、假的，不会动你电脑上的任何东西。
"""

import datetime
import hashlib
import json
import math
import os
import random
import time
import tkinter as tk
import zipfile

VERSION = "67.67"
APP_TITLE = "MiniOS Lite v67.67"
TAGLINE = "完全重写 · 纯属整活版"

# ==================== 原版程序自动备份 ====================
# 备份放在原版目录的 archive/backups/ 下（archive 本来就是这个项目的本地备份区）
BACKUP_PREFIX = "official_pre_v67_67_"
BACKUP_KEEP = 5                 # 最多保留最近几份
BACKUP_SKIP_TOPS = {"archive", "updates", "__pycache__", ".idea", ".git",
                    "backups", ".venv", "venv"}
BACKUP_SKIP_FILES = {"minios_v67_67.py"}   # 整活版自己不算「原版程序」，不进备份


def _original_program_files(base):
    """收集原版 MiniOS 的全部文件：根目录文件 + apps/ tools/ data/ screenshots/ mini_system_disk/ 等"""
    out = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return out
    for name in names:
        p = os.path.join(base, name)
        if os.path.isfile(p):
            if name in BACKUP_SKIP_FILES or name.endswith((".pyc", ".pyo")):
                continue
            out.append(name)
        elif os.path.isdir(p):
            if name in BACKUP_SKIP_TOPS:
                continue
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs
                                 if d not in ("__pycache__", ".idea", ".git"))
                for fn in sorted(files):
                    if fn.endswith((".pyc", ".pyo")):
                        continue
                    out.append(os.path.relpath(os.path.join(root, fn), base))
    return out


def _backup_fingerprint(base, files):
    """给原版程序算个指纹：文件没变就不重复备份"""
    h = hashlib.sha256()
    for rel in files:
        p = os.path.join(base, rel)
        h.update(rel.encode("utf-8", "replace"))
        h.update(b"\0")
        try:
            h.update(str(os.path.getsize(p)).encode())
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(hashlib.sha256(chunk).digest())
        except OSError:
            h.update(b"?")
    return h.hexdigest()


def auto_backup_original(base=None):
    """自动把原版 MiniOS 程序完整备份成一个 zip。

    返回 {"ok": bool, "created": bool, "path": str, "files": int, "note": str}
    - 原版程序旁边没有 main_os.py（比如整活版被单独拷走）→ ok=False，跳过备份
    - 原版文件没变化 → 沿用上次那份备份，created=False（不重复生成）
    """
    base = os.path.abspath(base or os.path.dirname(os.path.abspath(__file__)))
    main_py = os.path.join(base, "main_os.py")
    if not os.path.isfile(main_py):
        return {"ok": False, "created": False, "path": "", "files": 0,
                "note": "旁边没有原版 main_os.py，跳过备份"}
    files = _original_program_files(base)
    fp = _backup_fingerprint(base, files)
    bdir = os.path.join(base, "archive", "backups")
    try:
        os.makedirs(bdir, exist_ok=True)
    except OSError as e:
        return {"ok": False, "created": False, "path": "", "files": len(files),
                "note": f"建备份目录失败：{e}"}
    olds = sorted(f for f in os.listdir(bdir)
                  if f.startswith(BACKUP_PREFIX) and f.endswith(".zip"))
    # 原版没变：沿用最近那份
    if olds:
        last = os.path.join(bdir, olds[-1])
        try:
            with zipfile.ZipFile(last) as z:
                info = json.loads(z.read("_backup_info.json").decode("utf-8"))
            if info.get("fingerprint") == fp:
                return {"ok": True, "created": False, "path": last,
                        "files": len(files), "note": "原版程序没变，沿用上次备份"}
        except Exception:
            pass
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    zpath = os.path.join(bdir, BACKUP_PREFIX + stamp + ".zip")
    info = {
        "what": "MiniOS Lite 原版（正式版）完整备份",
        "why": "运行 v67.67 整活版前自动备份（整活版不是正式版）",
        "created": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "base": base,
        "count": len(files),
        "files": files,
        "fingerprint": fp,
    }
    try:
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for rel in files:
                z.write(os.path.join(base, rel), rel)
            z.writestr("_backup_info.json",
                       json.dumps(info, ensure_ascii=False, indent=2))
    except Exception as e:
        return {"ok": False, "created": False, "path": "", "files": len(files),
                "note": f"写备份包失败：{e}"}
    # 只留最近 BACKUP_KEEP 份
    olds = sorted(f for f in os.listdir(bdir)
                  if f.startswith(BACKUP_PREFIX) and f.endswith(".zip"))
    for name in olds[:-BACKUP_KEEP]:
        try:
            os.remove(os.path.join(bdir, name))
        except OSError:
            pass
    return {"ok": True, "created": True, "path": zpath, "files": len(files),
            "note": f"已自动备份原版程序 {len(files)} 个文件"}

# 土味赛博 Win98 配色
C_BG = "#14002e"
C_BAR = "#2d2a45"
C_PANEL = "#e8e4d0"
C_NAVY = "#000080"
C_TEXT = "#1a1a1a"
C_NEON = "#39ff14"
C_PINK = "#ff5fd2"
C_CYAN = "#00f0ff"
C_YELLOW = "#ffe14d"
UI_FONT = "Microsoft YaHei UI"
EMOJI_FONT = "Segoe UI Emoji"
MONO_FONT = "Consolas"


def F(size, bold=False):
    return (UI_FONT, size, "bold") if bold else (UI_FONT, size)


JOKE_LINES = [
    "通知：你已经连续盯着屏幕 67 秒了，眨一下眼吧 👀",
    "系统提示：检测到 67 个未读消息，已帮你全部假装读过 ✅",
    "提示：你的内存不太够用了，建议少开点表情包 🧠",
    "恭喜！你获得了「今日最会点鼠标的人」称号（虚拟的）🏆",
    "通知：桌面上的熊猫刚才偷偷吃了你的文件，它说很好吃 🐼",
    "提示：C 盘只剩下 67.67 MB，其中 67.67 MB 是它自己占的 💾",
    "系统体检：你的电脑很健康，就是有点抽象 🩺",
    "催更：v67.68 已经在写了（在梦里）✍️",
]

PET_LINES = [
    "🐼 熊猫：别点了，我也是被整活拉来的。",
    "🐼 熊猫：67.67 是我的幸运数字，现在也是你的了。",
    "🐼 熊猫：你假装在工作，我假装在吃竹子。",
    "🐼 熊猫：饿了，能给我转 67.67 金币吗（并没有用）。",
    "🐼 熊猫：听说点我 67 下会触发隐藏彩蛋……骗你的。",
]

RAIN_CHARS = ["🐼", "💀", "🧠", "🍅", "✨", "💰", "🫠", "🌧", "👀", "🔥",
              "💩", "🥔", "🐭", "🎉", "❓", "🪙"]

TRASH_ITEMS = [
    "2023 年的作业.docx",
    "前女友的照片（删了又恢复，恢复了又删）.jpg",
    "我的发量.png",
    "上周立的 flag.txt",
    "正经人.txt（0 字节）",
    "已读不回.exe",
    "说要早睡的聊天记录.txt",
]

CHANGELOG_TEXT = """━━━━ v67.67（就是今天）━━━━
• 完全重写（指把文件新建了一遍，然后重新写）
• 修复了 67 个 bug，并贴心地新增了 67 个 bug，保持生态平衡
• 性能提升 67.67%，因为数字看着吉利
• 新增 67 种 emoji，关闭了 0 种
• 修复了「点击开始菜单会打开开始菜单」的严重问题（没修好）
• 移除了上个版本的 67 个功能，因为它们太正常了
• 更新包体积缩小 67.67%（内容其实变多了）
• 优化了蓝屏的蓝：现在蓝得更有层次感
• 修复了「关机的时候真的会关机」的问题
• 本次更新由量子土豆驱动，感谢土豆

━━━━ v67.66（忘了）━━━━
• 据说是有的，但是没人记得更新了什么

━━━━ v67.65（同上）━━━━
• 同 v67.66

━━━━ 远古版本 v3.7 ━━━━
• 这是正经版，和本版本没有任何关系（真的）
"""

BOOT_LINES = [
    "MiniOS BIOS v67.67 (C) 1899-3026 整活科技",
    "CPU：量子土豆 67.67 核 ........................ OK（差点）",
    "内存检测：67.67 TB ............................ 其实只有 67 字节",
    "加载内核：kernel_抽象.sys ...................... 加载失败，忽略失败，继续",
    "挂载硬盘：/dev/土豆 ............................ 已挂载成一个表情包",
    "启动桌面环境：dfsjkfhsd ........................ 已放弃",
    "欢迎使用 MiniOS Lite v67.67 整活版！",
]


class JokeOS:
    taskbar_h = 42

    def __init__(self, root, boot=True):
        self.root = root
        self.boot = boot
        self.backup_info = None      # main() 里自动备份原版的结果，启动画面会显示
        self.wins = {}
        self.rain = []
        self.abstract = False
        self.start_menu = None
        self.dw, self.dh = 980, 600
        self.build_ui()

    # ==================== 画面搭建 ====================
    def build_ui(self):
        root = self.root
        root.configure(bg=C_BG)

        # ---------- 任务栏 ----------
        self.bar = tk.Frame(root, bg=C_BAR, height=self.taskbar_h)
        self.bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.bar.pack_propagate(False)
        self.start_btn = tk.Button(self.bar, text="🫠 开始", command=self.toggle_start,
                                   bg="#7b2ff7", fg="white", activebackground="#9d5cff",
                                   activeforeground="white", relief="flat", bd=0,
                                   font=F(11, True), cursor="hand2", padx=14)
        self.start_btn.pack(side=tk.LEFT, padx=(8, 4), pady=5, fill=tk.Y)
        self.abs_btn = tk.Button(self.bar, text="🌧 抽象模式：关",
                                 command=lambda: self.set_abstract(not self.abstract),
                                 bg="#12203a", fg=C_NEON, activebackground="#1e355c",
                                 activeforeground=C_NEON, relief="flat", bd=0,
                                 font=F(9, True), cursor="hand2", padx=10)
        self.abs_btn.pack(side=tk.LEFT, padx=6, pady=7)
        tk.Label(self.bar, text=f"⚡ MiniOS Lite v{VERSION} · {TAGLINE}",
                 bg=C_BAR, fg="#9fb0cc", font=F(9)).pack(side=tk.LEFT, padx=8)
        self.clock_var = tk.StringVar(value="🕐 --:--:-- · 67.67GHz · 整活中")
        tk.Label(self.bar, textvariable=self.clock_var, bg=C_BAR, fg=C_YELLOW,
                 font=(MONO_FONT, 10, "bold")).pack(side=tk.RIGHT, padx=12)

        # ---------- 桌面 ----------
        self.desk = tk.Canvas(root, bg=C_BG, highlightthickness=0)
        self.desk.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.desk.bind("<Configure>", self._on_desk_resize)
        self._draw_wallpaper()
        self._build_rain(10)
        self._build_icons()
        self._build_pet()

        root.protocol("WM_DELETE_WINDOW", self._quit)
        root.bind("<Escape>", lambda e: self._close_menu())

    def _quit(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _draw_wallpaper(self):
        c = self.desk
        w, h = self.dw, self.dh
        try:
            c.delete("wall")
            c.create_text(w // 2, h // 2 - 20, text="67.67", fill="#2c0a52",
                          font=(UI_FONT, int(min(170, max(84, w // 7))), "bold"),
                          tags=("wall",))
            c.create_text(w // 2, h // 2 + 78, text="MiniOS Lite · 完全重写 · 纯属整活版",
                          fill="#5a2a9a", font=F(13, True), tags=("wall",))
            c.create_text(w // 2, h - 22,
                          text="提示：单击图标就能开（本系统懒得要命，不搞双击）",
                          fill="#4a2a7a", font=F(9), tags=("wall",))
            c.tag_lower("wall")
        except tk.TclError:
            pass

    def _on_desk_resize(self, e):
        self.dw, self.dh = max(200, e.width), max(150, e.height)
        self._draw_wallpaper()

    # ---------- 桌面图标 ----------
    ICONS = [
        ("🖥", "我的电脑", "pc"),
        ("🗑", "回收站", "trash"),
        ("🧮", "计算器", "calc"),
        ("📝", "记事本", "note"),
        ("🔨", "打地鼠", "mole"),
        ("💀", "蓝屏.exe", "bsod"),
        ("⏫", "假更新.exe", "update"),
        ("⚙", "设置", "settings"),
        ("📖", "关于本机", "about"),
        ("📜", "更新日志", "changelog"),
    ]

    def _build_icons(self):
        for i, (emo, label, key) in enumerate(self.ICONS):
            col, row = divmod(i, 5)
            x = 62 + col * 106
            y = 76 + row * 96
            tag = f"ic_{key}"
            self.desk.create_text(x, y, text=emo, font=(EMOJI_FONT, 28),
                                  tags=("icon", tag))
            self.desk.create_text(x, y + 33, text=label, font=F(10), fill="#e8e0ff",
                                  tags=("icon", tag))
            self.desk.tag_bind(tag, "<Button-1>",
                               lambda e, k=key: self.open_app(k))

    # ---------- 熊猫桌宠 ----------
    def _build_pet(self):
        self.pet = {"x": 780.0, "y": 400.0, "vx": 0.0, "vy": 0.0, "turn": 0.0}
        self.pet_item = self.desk.create_text(self.pet["x"], self.pet["y"], text="🐼",
                                              font=(EMOJI_FONT, 30), tags=("pet",))
        self.desk.tag_bind("pet", "<Button-1>",
                           lambda e: self.toast(random.choice(PET_LINES), 2.6))

    # ---------- 表情雨 ----------
    def _new_rain(self):
        ch = random.choice(RAIN_CHARS)
        x = random.uniform(20.0, max(40.0, self.dw - 20.0))
        y = random.uniform(-self.dh, 0.0)
        vy = random.uniform(20, 60) * (1.7 if self.abstract else 1.0)
        it = self.desk.create_text(x, y, text=ch,
                                   font=(EMOJI_FONT, random.choice((10, 12, 14, 16))),
                                   fill="#ffffff", tags=("rain",))
        try:
            self.desk.tag_lower(it, "icon")     # 在壁纸之上、图标之下
        except tk.TclError:
            pass
        self.rain.append({"id": it, "x": x, "y": y, "vy": vy})

    def _build_rain(self, n):
        for _ in range(n):
            self._new_rain()

    def set_abstract(self, on):
        self.abstract = bool(on)
        try:
            self.abs_btn.configure(text=f"🌧 抽象模式：{'开' if self.abstract else '关'}")
        except tk.TclError:
            pass
        target = 30 if self.abstract else 10
        while len(self.rain) < target:
            self._new_rain()
        while len(self.rain) > target:
            r = self.rain.pop()
            try:
                self.desk.delete(r["id"])
            except tk.TclError:
                pass
        if self.abstract:
            self.toast("🌧 抽象模式已开启：表情雨 ×3，熊猫跑得更疯（它本来就疯）", 3.0)

    # ==================== 启动 ====================
    def start(self):
        self._tick_clock()
        self._loop()
        self._auto_joke()
        if self.boot:
            self._boot_screen()

    def _tick_clock(self):
        try:
            if not self.root.winfo_exists():
                return
            self.clock_var.set(f"🕐 {time.strftime('%H:%M:%S')} · 67.67GHz · 整活中")
        except tk.TclError:
            return
        self.root.after(500, self._tick_clock)

    def _auto_joke(self):
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        if random.random() < 0.8:
            self.toast(random.choice(JOKE_LINES), 4.0)
        try:
            self.root.after(26000, self._auto_joke)
        except tk.TclError:
            pass

    def _boot_screen(self):
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        try:
            self.root.update_idletasks()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            rw, rh = self.root.winfo_width(), self.root.winfo_height()
        except Exception:
            rx, ry, rw, rh = 100, 100, 980, 640
        w.geometry(f"{rw}x{rh}+{rx}+{ry}")
        cv = tk.Canvas(w, bg="#03060a", highlightthickness=0)
        cv.pack(fill=tk.BOTH, expand=True)
        cv.create_text(rw // 2, rh // 2, text="67.67", fill="#0f2a12",
                       font=(UI_FONT, 150, "bold"))
        cv.create_text(rw // 2, 26, text="MiniOS BIOS v67.67 · 整活科技（点一下跳过）",
                       fill="#c8ffc8", font=F(10, True))
        lines = list(BOOT_LINES)
        bk = self.backup_info or {}
        if bk.get("ok"):
            _tag = "已自动备份" if bk.get("created") else "沿用上次备份"
            lines.insert(2, f"自动备份原版程序：{bk.get('files', 0)} 个文件 ...... OK（{_tag}）")
        elif bk:
            lines.insert(2, f"自动备份原版程序 ...... 跳过（{bk.get('note', '原因不明')}）")
        st = {"i": 0, "done": False}

        def close(e=None):
            if st["done"]:
                return
            st["done"] = True
            try:
                w.destroy()
            except tk.TclError:
                pass
            # 启动画面收起后，角落再提醒一句「原版已经备份好了」
            bk2 = self.backup_info or {}
            try:
                if bk2.get("ok") and bk2.get("created"):
                    self.toast(f"🛡 已自动备份原版程序（{bk2.get('files', 0)} 个文件）"
                               f"→ archive/backups/{os.path.basename(bk2.get('path', ''))}", 4.5)
                elif bk2.get("ok"):
                    self.toast(f"🛡 原版程序没变，沿用上次备份："
                               f"{os.path.basename(bk2.get('path', ''))}", 3.5)
            except tk.TclError:
                pass

        def step():
            if st["done"]:
                return
            try:
                if not w.winfo_exists():
                    return
            except tk.TclError:
                return
            if st["i"] >= len(lines):
                cv.create_text(rw // 2, rh - 66,
                               text="✅ 启动完成，即将进入桌面…（其实已经进了）",
                               fill=C_NEON, font=(MONO_FONT, 12, "bold"))
                w.after(800, close)
                return
            cv.create_text(40, 64 + st["i"] * 34, anchor="w", text=lines[st["i"]],
                           fill="#7CFC00", font=(MONO_FONT, 12))
            st["i"] += 1
            w.after(230, step)

        w.bind("<Button-1>", close)
        w.bind("<Key>", close)
        try:
            w.focus_force()
        except Exception:
            pass
        w.after(350, step)

    def _loop(self):
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        # 表情雨
        for r in self.rain:
            r["y"] += r["vy"] * 0.06
            if r["y"] > self.dh + 20:
                r["y"] = -20.0
                r["x"] = random.uniform(20.0, max(40.0, self.dw - 20.0))
            try:
                self.desk.coords(r["id"], r["x"], r["y"])
            except tk.TclError:
                pass
        # 熊猫
        p = self.pet
        p["turn"] -= 0.06
        if p["turn"] <= 0:
            p["turn"] = random.uniform(0.5, 1.4)
            ang = random.uniform(0, math.tau)
            sp = random.uniform(18, 48) * (1.5 if self.abstract else 1.0)
            p["vx"], p["vy"] = math.cos(ang) * sp, math.sin(ang) * sp
        p["x"] += p["vx"] * 0.06
        p["y"] += p["vy"] * 0.06
        if p["x"] < 40:
            p["x"], p["vx"] = 40.0, abs(p["vx"])
        if p["x"] > self.dw - 40:
            p["x"], p["vx"] = self.dw - 40, -abs(p["vx"])
        if p["y"] < 40:
            p["y"], p["vy"] = 40.0, abs(p["vy"])
        if p["y"] > self.dh - 30:
            p["y"], p["vy"] = self.dh - 30, -abs(p["vy"])
        try:
            self.desk.coords(self.pet_item, p["x"], p["y"])
            self.root.after(60, self._loop)
        except tk.TclError:
            return

    # ==================== 提示条 / 弹窗 ====================
    def toast(self, text, dur=3.5):
        try:
            w = tk.Toplevel(self.root)
        except tk.TclError:
            return
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        tk.Label(w, text=text, bg="#1d1d2e", fg="#9dff8a", font=F(9),
                 padx=14, pady=8, wraplength=280, justify="left",
                 highlightbackground="#7b2ff7", highlightthickness=2).pack()
        try:
            w.update_idletasks()
            x = self.root.winfo_rootx() + self.root.winfo_width() - w.winfo_reqwidth() - 16
            y = self.root.winfo_rooty() + self.root.winfo_height() - self.taskbar_h - w.winfo_reqheight() - 12
            w.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:
            pass

        def _close():
            try:
                w.destroy()
            except tk.TclError:
                pass

        try:
            w.after(int(dur * 1000), _close)
        except tk.TclError:
            pass

    # ==================== 开始菜单 ====================
    def _close_menu(self):
        m = self.start_menu
        self.start_menu = None
        if m is not None:
            try:
                m.destroy()
            except tk.TclError:
                pass

    def toggle_start(self):
        m = self.start_menu
        if m is not None:
            try:
                if m.winfo_exists():
                    self._close_menu()
                    return
            except tk.TclError:
                pass
            self.start_menu = None
        m = tk.Toplevel(self.root)
        m.overrideredirect(True)
        m.attributes("-topmost", True)
        items = [
            ("🖥  我的电脑", "pc"),
            ("🗑  回收站", "trash"),
            ("🧮  计算器", "calc"),
            ("📝  记事本", "note"),
            ("🔨  打地鼠", "mole"),
            ("💀  蓝屏（假的）", "bsod"),
            ("⏫  假更新.exe", "update"),
            ("⚙  设置", "settings"),
            ("📖  关于 v67.67", "about"),
            None,
            ("🔌  关机（假）", "__shutdown__"),
            ("🚪  真的关了（退出）", "__quit__"),
        ]
        w, h = 224, 34 + len(items) * 31 + 8
        try:
            x = self.root.winfo_rootx() + 6
            y = self.root.winfo_rooty() + self.root.winfo_height() - self.taskbar_h - h - 2
        except Exception:
            x, y = 100, 300
        m.geometry(f"{w}x{h}+{x}+{y}")
        m.configure(bg="#2a0a4a")
        head = tk.Frame(m, bg="#7b2ff7", height=30)
        head.pack(fill=tk.X)
        tk.Label(head, text="🫠 panda · 已登录（没人管）", bg="#7b2ff7", fg="white",
                 font=F(9, True)).pack(side=tk.LEFT, padx=8)
        for it in items:
            if it is None:
                tk.Frame(m, bg="#5a3a8a", height=2).pack(fill=tk.X, pady=3)
                continue
            txt, key = it
            tk.Button(m, text=txt, anchor="w", bg="#2a0a4a", fg="#f2e9ff",
                      activebackground="#7b2ff7", activeforeground="white",
                      relief="flat", bd=0, font=F(10), cursor="hand2",
                      padx=12, pady=3,
                      command=lambda k=key: self._start_pick(k)).pack(fill=tk.X)
        self.start_menu = m

    def _start_pick(self, key):
        self._close_menu()
        if key == "__quit__":
            self._quit()
        elif key == "__shutdown__":
            self.fake_shutdown()
        else:
            self.open_app(key)

    # ==================== 关机（假） ====================
    def fake_shutdown(self):
        try:
            self.root.update_idletasks()
            g = (f"{self.root.winfo_width()}x{self.root.winfo_height()}"
                 f"+{self.root.winfo_rootx()}+{self.root.winfo_rooty()}")
        except Exception:
            g = "980x640+100+100"
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.geometry(g)
        cv = tk.Canvas(w, bg="black", highlightthickness=0)
        cv.pack(fill=tk.BOTH, expand=True)
        try:
            sw, sh = w.winfo_width() or 980, w.winfo_height() or 640
        except Exception:
            sw, sh = 980, 640
        t1 = cv.create_text(sw // 2, sh // 2 - 30, text="正在关机…\n请不要关闭电源",
                            fill="#dddddd", font=F(24, True), justify="center")
        cv.create_rectangle(sw // 2 - 170, sh // 2 + 46, sw // 2 + 170, sh // 2 + 66,
                            outline="#555555", width=2)
        fill = cv.create_rectangle(sw // 2 - 168, sh // 2 + 48, sw // 2 - 168, sh // 2 + 64,
                                   fill="#39ff14", width=0)
        pv = cv.create_text(sw // 2, sh // 2 + 86, text="0.00%", fill=C_NEON,
                            font=(MONO_FONT, 12, "bold"))
        hint = cv.create_text(sw // 2, sh - 40, text="（假的，按任意键跳过）",
                              fill="#666666", font=F(9))
        st = {"p": 0.0, "failed": False, "closed": False}

        def close(e=None):
            if st["closed"]:
                return
            st["closed"] = True
            try:
                w.destroy()
            except tk.TclError:
                pass

        def step():
            if st["closed"]:
                return
            try:
                if not w.winfo_exists():
                    return
            except tk.TclError:
                return
            st["p"] = min(67.67, st["p"] + random.uniform(1.5, 5.0))
            try:
                cv.coords(fill, sw // 2 - 168, sh // 2 + 48,
                          sw // 2 - 168 + 336 * st["p"] / 100.0, sh // 2 + 64)
                cv.itemconfigure(pv, text=f"{st['p']:.2f}%")
            except tk.TclError:
                return
            if st["p"] >= 67.67 and not st["failed"]:
                st["failed"] = True
                cv.itemconfigure(t1, text="😌\n\n关机失败\n原因：电脑舍不得你")
                cv.itemconfigure(hint, text="（按任意键回到桌面 · 真的想关就点窗口右上角 × 或开始菜单「真的关了」）",
                                 fill="#aaaaaa")
                return
            w.after(60, step)

        w.bind("<Key>", close)
        w.bind("<Button-1>", close)
        w.bind("<Escape>", close)
        try:
            w.focus_force()
        except Exception:
            pass
        w.after(60, step)

    # ==================== 通用小工具 ====================
    def _btn(self, parent, text, cmd, bg="#7b2ff7", fg="white", size=10):
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg,
                         activebackground=C_NEON, activeforeground="#000000",
                         relief="raised", bd=2, font=F(size, True),
                         cursor="hand2", padx=10, pady=3)

    def _win_frame(self, key, title, w, h, bg=C_PANEL):
        """开一个仿 Win98 的窗口；同一个应用只开一个，已开就提到最前"""
        old = self.wins.get(key)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.deiconify()
                    old.lift()
                    old.focus_set()
                    return old, old.body
            except tk.TclError:
                pass
        top = tk.Toplevel(self.root)
        top.title(f"{title} · {APP_TITLE}")
        top.configure(bg=C_NAVY)
        top.resizable(False, False)
        off = (len(self.wins) % 7) * 26
        try:
            x = self.root.winfo_rootx() + 210 + off
            y = self.root.winfo_rooty() + 58 + off // 2
        except Exception:
            x, y = 200, 80
        top.geometry(f"{w}x{h}+{x}+{y}")
        top.attributes("-topmost", False)
        strip = tk.Frame(top, bg=C_NAVY, height=26)
        strip.pack(fill=tk.X)
        strip.pack_propagate(False)
        tk.Label(strip, text=f" {title}", bg=C_NAVY, fg="white",
                 font=F(10, True)).pack(side=tk.LEFT)
        tk.Button(strip, text="✕", command=lambda: self._close_win(key, top),
                  bg="#c0392b", fg="white", activebackground="#e74c3c",
                  activeforeground="white", relief="flat", bd=0,
                  font=F(9, True), cursor="hand2", padx=8).pack(side=tk.RIGHT, fill=tk.Y)
        body = tk.Frame(top, bg=bg)
        body.pack(fill=tk.BOTH, expand=True)
        top.body = body
        self.wins[key] = top
        top.protocol("WM_DELETE_WINDOW", lambda: self._close_win(key, top))
        return top, body

    def _close_win(self, key, top):
        if self.wins.get(key) is top:
            self.wins.pop(key, None)
        try:
            top.destroy()
        except tk.TclError:
            pass

    # ==================== 应用分发 ====================
    def open_app(self, key):
        fn = {
            "pc": self.app_pc,
            "trash": self.app_trash,
            "calc": self.app_calc,
            "note": self.app_note,
            "mole": self.app_mole,
            "bsod": self.app_bsod,
            "update": self.app_update,
            "settings": self.app_settings,
            "about": self.app_about,
            "changelog": self.app_changelog,
        }.get(key)
        if fn is None:
            self.toast(f"不认识这个应用：{key}（连整活版都不认识）")
            return
        fn()

    # ==================== 应用：我的电脑 ====================
    def app_pc(self):
        win, body = self._win_frame("pc", "🖥 我的电脑", 470, 390)
        tk.Label(body, text="🖥 我的电脑", font=F(16, True), bg=C_PANEL, fg=C_TEXT).pack(pady=(12, 2))
        info = ("处理器：67.67 核 量子土豆 @ 6.767 GHz\n"
                "内存：67.67 TB（当前可用 0.67 KB）\n"
                "硬盘：67.67 PB，其中 67.67% 是表情包\n"
                "显卡：核显（核弹的核）\n"
                "显示器：你的眼睛\n"
                f"操作系统：MiniOS Lite v{VERSION} {TAGLINE}\n"
                "系统评分：5.9 / 67.67（满分 10）")
        tk.Label(body, text=info, justify="left", font=F(10), bg=C_PANEL,
                 fg=C_TEXT).pack(anchor="w", padx=20, pady=8)
        var = tk.StringVar(value="跑分：还没跑（它懒得动）")
        tk.Label(body, textvariable=var, bg=C_PANEL, fg="#7a2a00",
                 font=F(9, True), wraplength=420, justify="left").pack(pady=(2, 4))

        def bench():
            var.set(f"跑分：{random.randint(1, 9)}.9 / 67.67 —— 超越全国 67.67% 的电脑（剩下的是它自己）")

        self._btn(body, "🏃 重新跑分", bench).pack(pady=4)

    # ==================== 应用：回收站 ====================
    def app_trash(self):
        win, body = self._win_frame("trash", "🗑 回收站", 430, 360)
        tk.Label(body, text="🗑 回收站 （已满 67.67 GB）", font=F(13, True),
                 bg=C_PANEL, fg=C_TEXT).pack(pady=(10, 4))
        row = tk.Frame(body, bg=C_PANEL)
        row.pack(side=tk.BOTTOM, pady=8)

        lb = tk.Listbox(body, font=F(10), bg="#fffbee", fg=C_TEXT, height=8,
                        activestyle="none", selectbackground="#7b2ff7")
        lb.pack(fill=tk.X, padx=16)
        for it in TRASH_ITEMS:
            lb.insert(tk.END, "  " + it)
        st = tk.StringVar(value="提示：删掉的东西会在这里陪你，直到天荒地老。")
        tk.Label(body, textvariable=st, bg=C_PANEL, fg="#7a2a00", font=F(9),
                 wraplength=390, justify="left").pack(anchor="w", padx=16, pady=6)

        def clear():
            lb.delete(0, tk.END)
            lb.insert(tk.END, "  （系统：才不给你清空）")
            st.set("清空失败：这些文件对你有感情，删掉又自己爬回来了。")

        def restore():
            for it in TRASH_ITEMS:
                lb.insert(tk.END, "  " + it)
            st.set("恢复成功：回收站更满了（67.67 GB → 134.67 GB）。")

        self._btn(row, "🧹 清空回收站", clear, bg="#c0392b").pack(side=tk.LEFT, padx=6)
        self._btn(row, "♻ 恢复全部", restore, bg="#1f8a4c").pack(side=tk.LEFT, padx=6)

    # ==================== 应用：计算器 ====================
    def app_calc(self):
        win, body = self._win_frame("calc", "🧮 计算器（只认 67.67）", 340, 440)
        expr = tk.StringVar(value="")
        tk.Label(body, textvariable=expr, bg="#04130a", fg=C_NEON,
                 font=(MONO_FONT, 22, "bold"), anchor="e", padx=10, height=2,
                 relief="sunken", bd=2).pack(fill=tk.X, padx=12, pady=(12, 4))
        res = tk.StringVar(value="结果：等你想好再按 =")
        sub = tk.StringVar(value="本计算器信条：不管算出来是多少，答案都是 67.67。")
        tk.Label(body, textvariable=res, bg=C_PANEL, fg="#7a2a00",
                 font=F(12, True)).pack(anchor="w", padx=14)
        tk.Label(body, textvariable=sub, bg=C_PANEL, fg="#555555", font=F(8),
                 wraplength=300, justify="left").pack(anchor="w", padx=14)
        pad = tk.Frame(body, bg=C_PANEL)
        pad.pack(pady=8)

        def press(k):
            cur = expr.get()
            if k == "C":
                expr.set("")
                res.set("结果：已清空，脑子也清空了")
                sub.set("本计算器信条：不管算出来是多少，答案都是 67.67。")
                return
            if k == "=":
                if not cur.strip():
                    res.set("结果：你还没输入呢")
                    sub.set("空气算出来当然是 67.67。")
                    return
                code = cur.replace("×", "*").replace("÷", "/").replace("−", "-")
                real = None
                if all(ch in "0123456789.+-*/() " for ch in code):
                    try:
                        real = eval(code, {"__builtins__": {}}, {})
                    except ZeroDivisionError:
                        res.set("结果：≈ 67.67")
                        sub.set("（0 表示：拒绝被除。但按规矩，答案还是 67.67）")
                        return
                    except Exception:
                        real = None
                if real is None or isinstance(real, complex):
                    res.set("结果：≈ 67.67")
                    sub.set("（这式子太抽象了，真实结果算不出来，但按规矩还是 67.67）")
                    return
                res.set("结果：≈ 67.67")
                try:
                    sub.set(f"（真实结果其实是 {real:g}，但本计算器只认 67.67）")
                except Exception:
                    sub.set("（真实结果太长懒得显示，反正只认 67.67）")
                return
            if len(cur) < 28:
                expr.set(cur + k)

        keys = [
            ("7", "8", "9", "÷"),
            ("4", "5", "6", "×"),
            ("1", "2", "3", "−"),
            ("C", "0", ".", "+"),
            ("(", ")", "="),
        ]
        for r, row in enumerate(keys):
            for c, k in enumerate(row):
                bg = {True: "#f39c12", }.get(k in ("=",), "#d9d3b8")
                if k == "C":
                    bg = "#c0392b"
                fg = "white" if k == "C" else C_TEXT
                span = 2 if (k == "=" and len(row) == 3) else 1
                tk.Button(pad, text=k, command=lambda kk=k: press(kk),
                          width=4 * span + (span - 1) * 2, height=1,
                          bg=bg, fg=fg, activebackground="#ffd24a",
                          activeforeground="#000", relief="raised", bd=2,
                          font=F(13, True), cursor="hand2").grid(
                    row=r, column=c, columnspan=span, padx=2, pady=2, sticky="ew")

    # ==================== 应用：记事本 ====================
    def app_note(self):
        win, body = self._win_frame("note", "📝 记事本（不记事）", 500, 410)
        tk.Label(body, text="📝 无标题.txt — 记事本", anchor="w", bg="#f4efe3",
                 fg="#333333", font=F(9)).pack(fill=tk.X, padx=2, pady=(2, 0))
        row = tk.Frame(body, bg=C_PANEL)
        row.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=4)
        st = tk.StringVar(value="字数：0 · 手速：67.67 字/秒（吹的）")
        tk.Label(row, textvariable=st, bg=C_PANEL, fg="#7a2a00",
                 font=F(9)).pack(side=tk.LEFT)
        txt = tk.Text(body, height=12, font=F(11), bg="#fffbe0", fg="#222222",
                      wrap="word", undo=True, insertbackground="#7b2ff7",
                      relief="sunken", bd=2)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=(6, 2))
        txt.insert("1.0", "在这里随便写点什么……\n（反正保存也只是保存到你心里）\n")

        def on_key(e=None):
            n = len(txt.get("1.0", "end-1c"))
            st.set(f"已输入 {n} 字 · 距离 67.67 万字还差 {max(0, 676700 - n)} 字")

        def save():
            n = len(txt.get("1.0", "end-1c"))
            st.set(f"💾 已保存到你心里（磁盘上半个字都没写，心里多存了 {n} 字）")

        txt.bind("<KeyRelease>", on_key)
        self._btn(row, "💾 保存", save, size=9).pack(side=tk.RIGHT)

    # ==================== 应用：打地鼠 ====================
    def app_mole(self):
        win, body = self._win_frame("mole", "🔨 打地鼠 · 67.67 版", 370, 450, bg="#2b1a0e")
        tk.Label(body, text="🔨 打地鼠（整活版）", bg="#2b1a0e", fg=C_YELLOW,
                 font=F(14, True)).pack(pady=(10, 2))
        hud = tk.StringVar(value="⏱ 15.0s · 得分 0 · 点「开始」放地鼠出来")
        tk.Label(body, textvariable=hud, bg="#2b1a0e", fg="#e8e0ff",
                 font=F(10)).pack()
        grid = tk.Frame(body, bg="#2b1a0e")
        grid.pack(pady=8)
        st = {"score": 0, "left": 0.0, "running": False, "mole": None,
              "until": 0.0, "job": None}
        btns = []
        for i in range(9):
            b = tk.Button(grid, text="", width=4, height=1,
                          font=(EMOJI_FONT, 20), bg="#3e2a18",
                          activebackground="#5a3d22", relief="raised", bd=2,
                          cursor="hand2", command=lambda i=i: whack(i))
            b.grid(row=i // 3, column=i % 3, padx=3, pady=3)
            btns.append(b)
        msg = tk.StringVar(value="地鼠们表示：就这？")
        tk.Label(body, textvariable=msg, bg="#2b1a0e", fg="#ffb86b", font=F(9),
                 wraplength=330, justify="center").pack(pady=(0, 2))

        def hide_mole():
            m = st["mole"]
            if m is not None:
                try:
                    btns[m].configure(text="")
                except tk.TclError:
                    pass
                st["mole"] = None

        def whack(i):
            if not st["running"] or st["mole"] != i:
                msg.set("打空气 +0（地鼠：略略略）")
                return
            st["score"] += 1
            st["mole"] = None
            try:
                btns[i].configure(text="💥")
            except tk.TclError:
                return

            def clear():
                try:
                    if win.winfo_exists():
                        btns[i].configure(text="")
                except tk.TclError:
                    pass

            try:
                win.after(150, clear)
            except tk.TclError:
                pass

        def tick():
            try:
                if not win.winfo_exists():
                    return
            except tk.TclError:
                return
            now = time.time()
            st["left"] = max(0.0, st["left"] - 0.1)
            if st["mole"] is not None and now >= st["until"]:
                hide_mole()
            if st["mole"] is None and random.random() < 0.42:
                free = [i for i in range(9)
                        if not str(btns[i].cget("text")).strip()]
                if free:
                    i = random.choice(free)
                    st["mole"] = i
                    st["until"] = now + random.uniform(0.55, 0.85)
                    btns[i].configure(text=random.choice(("🐭", "🐹", "🐭", "🐼", "💩", "🍅")))
            hud.set(f"⏱ {st['left']:.1f}s · 得分 {st['score']}")
            if st["left"] <= 0:
                st["running"] = False
                st["job"] = None
                hide_mole()
                sc = st["score"]
                if sc >= 12:
                    r = "🏆 神之一手！奖励：空气一份 + 地鼠的敬意"
                elif sc >= 6:
                    r = "🥈 还行，地鼠说明天还来找你"
                else:
                    r = "🐭 地鼠毫无压力，并送了你 67.67 个白眼"
                msg.set(f"时间到！得分 {sc} —— {r}")
                return
            st["job"] = win.after(100, tick)

        def start():
            if st["job"] is not None:
                try:
                    win.after_cancel(st["job"])
                except tk.TclError:
                    pass
                st["job"] = None
            hide_mole()
            for b in btns:
                try:
                    b.configure(text="")
                except tk.TclError:
                    pass
            st.update(score=0, left=15.0, running=True, mole=None)
            msg.set("开始了！看到就点，别客气。")
            tick()

        self._btn(body, "▶ 开始（15 秒）", start, size=11).pack(pady=(2, 10))

    # ==================== 应用：蓝屏.exe（假的） ====================
    def app_bsod(self):
        old = self.wins.get("bsod")
        if old is not None:
            try:
                if old.winfo_exists():
                    old.lift()
                    return
            except tk.TclError:
                pass
        w = tk.Toplevel(self.root)
        w.title("蓝屏（假的，别慌）")
        w.configure(bg="#0a1f8f")
        w.attributes("-topmost", True)
        try:
            w.geometry(f"{self.root.winfo_width()}x{self.root.winfo_height()}"
                       f"+{self.root.winfo_rootx()}+{self.root.winfo_rooty()}")
        except Exception:
            w.geometry("980x640+100+100")
        self.wins["bsod"] = w
        cv = tk.Canvas(w, bg="#0a1f8f", highlightthickness=0)
        cv.pack(fill=tk.BOTH, expand=True)
        cv.create_text(70, 86, anchor="w", text=":(", fill="white", font=(UI_FONT, 96))
        lines = ("你的电脑遇到了问题，需要重新启动。我们只收集某些错误信息，然后为你重新启动。\n\n"
                 "如果你的电脑已经准备好，请假装自己看懂了下边这行字：\n"
                 "STOP CODE：SMILE_AND_FORGOT_67\n\n"
                 "（这是假的蓝屏！按任意键 / Esc / 点一下就能回到桌面）")
        cv.create_text(74, 244, anchor="nw", text=lines, fill="white",
                       font=F(15), width=830)
        pct = cv.create_text(74, 470, anchor="w", text="0% 完成", fill="white",
                             font=F(17, True))
        st = {"v": 0.0, "t": 0.0}

        def step():
            try:
                if not w.winfo_exists():
                    return
            except tk.TclError:
                return
            st["t"] += 0.09
            if st["v"] < 67:
                st["v"] = min(67.67, st["v"] + random.uniform(1.5, 6.0))
            else:
                st["v"] = 66.67 if int(st["t"] * 3) % 2 else 67.67
            txt = f"{st['v']:.2f}% 完成" + ("（卡住了，别等了）" if st["v"] >= 66 else "")
            try:
                cv.itemconfigure(pct, text=txt)
                w.after(90, step)
            except tk.TclError:
                return

        def close(e=None):
            if self.wins.get("bsod") is w:
                self.wins.pop("bsod", None)
            try:
                w.destroy()
            except tk.TclError:
                pass

        w.bind("<Key>", close)
        w.bind("<Button-1>", close)
        w.bind("<Escape>", close)
        w.protocol("WM_DELETE_WINDOW", close)
        try:
            w.focus_force()
        except Exception:
            pass
        step()

    # ==================== 应用：假更新.exe ====================
    def app_update(self):
        win, body = self._win_frame("update", "⏫ MiniOS 更新程序（假的）", 480, 330, bg="#1a1030")
        tk.Label(body, text=f"正在更新  MiniOS Lite v{VERSION}  →  v67.68",
                 bg="#1a1030", fg=C_CYAN, font=F(13, True)).pack(pady=(16, 4))
        cv = tk.Canvas(body, width=420, height=26, bg="#2a1a4a", highlightthickness=0)
        cv.pack(pady=4)
        fill = cv.create_rectangle(2, 2, 2, 24, fill=C_NEON, width=0)
        pv = tk.StringVar(value="0.00%")
        tk.Label(body, textvariable=pv, bg="#1a1030", fg=C_YELLOW,
                 font=(MONO_FONT, 15, "bold")).pack()
        lv = tk.StringVar(value="准备中…")
        tk.Label(body, textvariable=lv, bg="#1a1030", fg="#d8d0ff",
                 font=F(10), wraplength=430).pack(pady=(2, 4))
        st = {"p": 0.0, "t": 0.0, "cancel": False}
        lines = [
            "正在连接更新服务器……（已连接到一个土豆）",
            "正在下载更新包（67.67 GB）……",
            "正在校验文件…… 已校验 67.67%",
            "正在删除上个版本的 67 个 bug…… 又长出 68 个",
            "正在备份你的表情包……",
            "正在向你的电脑道歉……",
            "进度卡在 67.67%：这是特性，不是 bug",
        ]
        row = tk.Frame(body, bg="#1a1030")
        row.pack(side=tk.BOTTOM, pady=10)

        def step():
            try:
                if not win.winfo_exists():
                    return
            except tk.TclError:
                return
            st["t"] += 0.1
            if st["p"] < 67.67:
                st["p"] = min(67.67, st["p"] + random.uniform(2.0, 7.0))
            i = int(st["t"] / 0.9)
            if st["cancel"]:
                lv.set("取消请求已收到，已忽略（更新程序比你有主见）")
            elif st["t"] > 8.0 and st["p"] >= 67.6:
                lv.set("更新失败，已为你回滚到 v67.67（就是同一个版本）")
            else:
                lv.set(lines[min(i, len(lines) - 1)])
            try:
                cv.coords(fill, 2, 2, max(2, 2 + 416 * st["p"] / 100.0), 24)
                pv.set(f"{st['p']:.2f}%" + ("  ·  剩余时间：约 67 年" if st["p"] >= 67.6 else ""))
                win.after(100, step)
            except tk.TclError:
                return

        def cancel():
            st["cancel"] = True
            lv.set("取消请求已收到，已忽略（更新程序比你有主见）")

        self._btn(row, "取消更新", cancel, bg="#444444").pack(side=tk.LEFT, padx=6)
        self._btn(row, "算了不更了", lambda: self._close_win("update", win),
                  bg="#c0392b").pack(side=tk.LEFT, padx=6)
        step()

    # ==================== 应用：设置 ====================
    def app_settings(self):
        win, body = self._win_frame("settings", "⚙ 设置（改不动版）", 450, 440)
        tk.Label(body, text="⚙ 设置中心 v67.67", bg=C_PANEL, fg=C_TEXT,
                 font=F(14, True)).pack(pady=(10, 4))
        st = tk.StringVar(value="温馨提示：这里的开关大部分只是摆设，图个乐。")
        tk.Label(body, textvariable=st, bg=C_PANEL, fg="#7a2a00", font=F(9),
                 wraplength=400, justify="left").pack(anchor="w", padx=16, pady=4)
        box = tk.Frame(body, bg=C_PANEL)
        box.pack(fill=tk.X, padx=18)
        v_abs = tk.BooleanVar(value=self.abstract)
        v_dark = tk.BooleanVar(value=True)
        v_perf = tk.BooleanVar(value=False)
        v_auto = tk.BooleanVar(value=True)

        def toggle_abs():
            self.set_abstract(v_abs.get())
            st.set("🌧 抽象模式：表情雨 ×3，熊猫跑得更疯。")

        def toggle_dark():
            v_dark.set(True)
            st.set("🌑 已经是宇宙最深的紫了，再深就伸手不见五指了。")

        def toggle_perf():
            if v_perf.get():
                st.set("⚡ 性能模式已开启：电脑表示它精神上支持你。")
            else:
                st.set("性能模式关了：电脑松了口气。")

        def toggle_auto():
            v_auto.set(True)
            st.set("🌀 开机自启：它一直都在，根本关不掉——这才是真正的自启。")

        rows = [
            ("🌧 抽象模式（表情雨 ×3 + 整活拉满）", v_abs, toggle_abs),
            ("🌑 深色模式（已经很深了）", v_dark, toggle_dark),
            ("⚡ 性能模式（让电脑物理上更快）", v_perf, toggle_perf),
            ("🌀 开机自启（其实关不掉）", v_auto, toggle_auto),
        ]
        for text, var, cmd in rows:
            tk.Checkbutton(box, text=text, variable=var, command=cmd, bg=C_PANEL,
                           fg=C_TEXT, activebackground=C_PANEL, activeforeground=C_TEXT,
                           selectcolor="#fffbee", font=F(10), anchor="w",
                           highlightthickness=0).pack(fill=tk.X, pady=1)
        srow = tk.Frame(body, bg=C_PANEL)
        srow.pack(fill=tk.X, padx=18, pady=(8, 0))
        tk.Label(srow, text="🚀 宇宙速度：", bg=C_PANEL, fg=C_TEXT,
                 font=F(9)).pack(side=tk.LEFT)
        spd = tk.Scale(srow, from_=1, to=67, orient=tk.HORIZONTAL, bg=C_PANEL,
                       highlightthickness=0, troughcolor="#bfa8ff", fg=C_TEXT,
                       length=250, font=F(8))
        spd.set(67)
        spd.pack(side=tk.LEFT, padx=4)
        btns = tk.Frame(body, bg=C_PANEL)

        def rotate():
            st.set("🖥 屏幕害羞，不想转。（其实是懒得写旋转）")

        def reset():
            self._fake_reset()

        self._btn(btns, "🔄 屏幕转 180°", rotate, bg="#444444").pack(side=tk.LEFT, padx=6)
        self._btn(btns, "💣 恢复出厂设置", reset, bg="#c0392b").pack(side=tk.LEFT, padx=6)

    def _fake_reset(self):
        w = tk.Toplevel(self.root)
        w.title("恢复出厂设置（假的）")
        w.configure(bg="#1a1030")
        w.attributes("-topmost", True)
        w.resizable(False, False)
        try:
            w.geometry(f"390x180+{self.root.winfo_rootx() + 260}+{self.root.winfo_rooty() + 170}")
        except Exception:
            pass
        tk.Label(w, text="正在恢复出厂设置……", bg="#1a1030", fg=C_CYAN,
                 font=F(12, True)).pack(pady=(22, 8))
        cv = tk.Canvas(w, width=330, height=22, bg="#2a1a4a", highlightthickness=0)
        cv.pack()
        fill = cv.create_rectangle(2, 2, 2, 20, fill=C_NEON, width=0)
        lv = tk.StringVar(value="0%")
        tk.Label(w, textvariable=lv, bg="#1a1030", fg=C_YELLOW, font=F(10),
                 wraplength=350, justify="center").pack(pady=8)
        st = {"p": 0.0}

        def step():
            try:
                if not w.winfo_exists():
                    return
            except tk.TclError:
                return
            if st["p"] < 67.67:
                st["p"] = min(67.67, st["p"] + random.uniform(3, 9))
                cv.coords(fill, 2, 2, max(2, 2 + 326 * st["p"] / 100.0), 20)
                lv.set(f"{st['p']:.2f}%")
                w.after(90, step)
            else:
                lv.set("恢复失败：出厂设置不想见你。\n（按任意键关闭）")

        def close(e=None):
            try:
                w.destroy()
            except tk.TclError:
                pass

        w.bind("<Key>", close)
        w.bind("<Button-1>", close)
        w.bind("<Escape>", close)
        step()

    # ==================== 应用：关于本机 ====================
    def app_about(self):
        win, body = self._win_frame("about", "📖 关于本机", 470, 400)
        tk.Label(body, text="🧠 MiniOS Lite v67.67", bg=C_PANEL, fg=C_TEXT,
                 font=F(20, True)).pack(pady=(14, 0))
        tk.Label(body, text="完全重写 · 纯属整活版", bg=C_PANEL, fg="#7b2ff7",
                 font=F(12, True)).pack(pady=(0, 8))
        info = ("这是一个和正经 MiniOS 毫无关系的单文件整活版：\n"
                "• 没 import 主程序的任何一行，完全独立\n"
                "• 不是正式版：每次启动前自动把原版程序全部文件备份成 zip\n"
                "  （放 archive/backups/official_pre_v67_67_*.zip，最多留 5 份）\n"
                "• 所有「更新 / 关机 / 蓝屏 / 恢复出厂」都是演出，不会动你电脑\n"
                "• 作者：🐼 panda（整活时精神状态良好）\n"
                "• 构建时间：昨天，或者前天，记不清了\n"
                "• 代码行数：67 的倍数（大概）\n"
                "• 开源协议：随便吧，反正也是整活")
        tk.Label(body, text=info, justify="left", bg=C_PANEL, fg=C_TEXT,
                 font=F(10)).pack(anchor="w", padx=22, pady=4)
        st = tk.StringVar(value="")
        tk.Label(body, textvariable=st, bg=C_PANEL, fg="#c0392b",
                 font=F(9, True)).pack(pady=(2, 0))
        row = tk.Frame(body, bg=C_PANEL)
        row.pack(side=tk.BOTTOM, pady=10)
        self._btn(row, "🔎 检查更新",
                  lambda: st.set("您已是最新版本（也是最离谱的版本）。"),
                  bg="#1f8a4c").pack(side=tk.LEFT, padx=6)
        self._btn(row, "📜 假更新日志",
                  lambda: self.open_app("changelog"),
                  bg="#7b2ff7").pack(side=tk.LEFT, padx=6)

    # ==================== 应用：更新日志 ====================
    def app_changelog(self):
        win, body = self._win_frame("changelog", "📜 更新日志 v67.67", 510, 470)
        row = tk.Frame(body, bg=C_PANEL)
        row.pack(side=tk.BOTTOM, pady=6)
        txt = tk.Text(body, font=F(10), bg="#fffbe0", fg="#222222", wrap="word",
                      relief="sunken", bd=2)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 4))
        txt.insert("1.0", CHANGELOG_TEXT)
        txt.configure(state="disabled")
        self._btn(row, "😂 笑死，根本没有更新",
                  lambda: self.toast("你点了按钮，但是什么也没发生（这就是整活）", 2.5),
                  bg="#7b2ff7", size=9).pack()


def main():
    # 第 0 步（自动）：整活版不是正式版 —— 启动前先把原版 MiniOS 全部文件备份成一个 zip
    bk = auto_backup_original()
    try:
        if bk.get("ok"):
            print(("[备份] 已自动备份原版程序：%s（%d 个文件）"
                   if bk.get("created") else "[备份] 原版程序没变，沿用上次备份：%s（%d 个文件）")
                  % (bk.get("path"), bk.get("files", 0)))
        else:
            print("[备份] 没备份原版程序：", bk.get("note"))
    except Exception:
        pass
    root = tk.Tk()
    root.title(f"{APP_TITLE} · {TAGLINE}")
    root.geometry("980x640")
    root.minsize(860, 560)
    root.configure(bg=C_BG)
    app = JokeOS(root)
    app.backup_info = bk
    app.start()
    root.mainloop()


if __name__ == "__main__":
    main()