# -*- coding: utf-8 -*-
"""《门外人》——山村规则怪谈 / 心理恐怖。

玩家在奔丧期间守着老宅的门。门外的东西能变成任何人的样子，
但它不能自己进门；每一次开门或不开门，都会改变屋里和屋外的关系。
"""

import json
import random
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from minios_ui import UI_FONT, UI_MONO, fit_window

APP_TITLE = "门外人"
SAVE_PATH = Path(__file__).resolve().parent / "data" / "outsider_save.json"
MAX_NIGHTS = 4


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


def _wrap(text, width=40):
    out = []
    for para in str(text).split("\n"):
        line = ""
        for ch in para:
            if len(line) >= width:
                out.append(line)
                line = ""
            line += ch
        out.append(line)
    return "\n".join(out)


QUESTIONS = {
    "妈": [
        ("我小时候养的狗叫什么？", "阿黄。你七岁那年，它总跟着你上山。"),
        ("去年生日你送了我什么？", "一条灰围巾。你说我总不肯戴。"),
        ("我出门前，你最后说了什么？", "你说，早点回来，别走夜路。"),
    ],
    "阿诚": [
        ("我们小时候在哪棵树下埋过铁盒？", "村口老槐树。盒子里面是一枚玻璃弹珠。"),
        ("你去年借我的那本书叫什么？", "《山村夜话》。封皮早掉了。"),
        ("我奶奶出殡那天，你站在哪边？", "灵堂左边。你看了我一眼，没说话。"),
    ],
    "你": [
        ("我左手上那道疤是怎么来的？", "九岁那年翻墙，被瓦片划的。"),
        ("我最后一次见奶奶是什么时候？", "上个月。她坐在门口择菜。"),
        ("我为什么回村？", "奔丧。你本来不想回来。"),
    ],
}

ENDING_TEXT = {
    "leave": (
        "天亮之前",
        "你从后窗翻出去，没有回头。雨停了，村口的老槐树下多了一双湿鞋。\n\n"
        "走到镇上时，你摸了摸口袋，里面有一把不属于你的钥匙。",
        "#8fb8e8",
    ),
    "burn": (
        "火里的敲门声",
        "你点着了堂屋里的纸钱。火顺着门框往上爬，门外的人开始敲门。\n\n"
        "你听见自己的声音在门外喊：“开门，是我。”\n\n"
        "你没有开。天亮后，村里人说老宅里烧死了两个人，但只找到一具骨头。",
        "#ff6b81",
    ),
    "stay": (
        "守门人",
        "你没有走。你把门闩重新插紧，背靠着门坐下，把顶门的木棍横在膝上。\n\n"
        "敲门声一直响到天快亮，然后忽然静了。你站起来——墙上的钟停在 05:58，窗外还是夜，雨还在下。\n\n"
        "从那天起，你成了老宅的守门人：白天睡在门后，天一黑就插好门闩。开过门的人第二天会换一张脸；守在门后的人不会。\n\n"
        "后来村里再办丧事，都会留一个人在老宅守夜。他们只说：别开门，坐到天亮。\n"
        "没人提过——天亮以后，守门的人去了哪里。",
        "#f0b35a",
        "门外的雨没有停。你也没有再站起来。",
    ),
    "outside": (
        "门外人",
        "门开了。\n\n"
        "屋里的“你”后退了一步。你终于看清自己的脸——它比你年轻，也比你更像你。\n\n"
        "你走进屋里，接过那本守夜笔记。门外又响起了敲门声。",
        "#ff6b81",
    ),
    "walkaway": (
        "雨里的名字",
        "你没有回答，转身走进雨里。\n\n"
        "身后那扇门一直开着。你走了很远，仍听见屋里有人在叫你的名字。\n\n"
        "你没有回头。第二天，村里少了一个人，多了一扇没有名字的门。",
        "#8fb8e8",
    ),
}


class DoorGame:
    def __init__(self, main_app):
        self.main = main_app
        self.parent = getattr(main_app, "root", None)
        self.win = tk.Toplevel(self.parent)
        if hasattr(main_app, "register_window"):
            self.win = main_app.register_window(self.win)
        self.win.title(f"🚪 {APP_TITLE}")
        self.win.configure(bg="#070a0d")
        fit_window(self.win, 1180, 760, min_w=1080, min_h=680)
        self.win.resizable(True, True)

        save = _load_save()
        self.stage = save.get("stage", "night")
        self.night = max(1, min(MAX_NIGHTS, int(save.get("night", 1) or 1)))
        self.inside = list(save.get("inside", []) or [])
        self.first_open = bool(save.get("first_open", False))
        self.wrong_opens = int(save.get("wrong_opens", 0) or 0)
        self.wrong_streak = int(save.get("wrong_streak", 0) or 0)
        self.denied = int(save.get("denied", 0) or 0)
        self.logs = list(save.get("logs", []) or [])
        self.facts = list(save.get("facts", []) or [])
        self.ending = save.get("ending")
        self.current = save.get("current") if isinstance(save.get("current"), dict) else None
        self.evidence = list(save.get("evidence", []) or [])
        self.used = set(save.get("used", []) or [])
        self.ask_count = int(save.get("ask_count", 0) or 0)
        self.actions_left = int(save.get("actions_left", 3) or 0)
        self.night_lines = list(save.get("night_lines", []) or [])
        self.door_open = bool(save.get("door_open", False))
        self._time = save.get("time", "23:00")
        self.morning_text = save.get("morning_text", "")
        self._tick = 0
        self._anim_job = None

        self._build_ui()
        self.win.bind("<Destroy>", self._on_destroy, add="+")

        if self.stage == "ending" and self.ending:
            self._show_ending(self.ending, from_load=True)
        elif self.stage == "reversal":
            self._show_reversal(from_load=True)
        elif self.stage == "finale":
            self._show_finale()
        elif self.stage in ("knock", "result") and self.current is not None:
            if self.stage == "knock":
                self._restore_knock()
            else:
                self._restore_result()
        elif self.stage == "morning" and self.morning_text:
            self._restore_morning()
        else:
            self._start_night(self.night, restore=True)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        self.win.grid_rowconfigure(1, weight=1)
        self.win.grid_columnconfigure(0, weight=1)

        head = tk.Frame(self.win, bg="#070a0d", height=66)
        head.grid(row=0, column=0, sticky="ew")
        head.grid_propagate(False)
        tk.Label(head, text="🚪", font=("Segoe UI Emoji", 20),
                 bg="#070a0d", fg="#d6b178").pack(side=tk.LEFT, padx=(20, 8))
        title_box = tk.Frame(head, bg="#070a0d")
        title_box.pack(side=tk.LEFT, pady=10)
        tk.Label(title_box, text=APP_TITLE, font=(UI_FONT, 16, "bold"),
                 bg="#070a0d", fg="#ede3d2").pack(anchor="w")
        tk.Label(title_box, text="THE ONE OUTSIDE · 山村怪谈 / 心理恐怖",
                 font=(UI_MONO, 8), bg="#070a0d", fg="#776b5c").pack(anchor="w")

        right = tk.Frame(head, bg="#070a0d")
        right.pack(side=tk.RIGHT, padx=18, pady=10)
        self.night_var = tk.StringVar(value="第 1 夜 / 04")
        self.inside_var = tk.StringVar(value="门内 1 人")
        self.time_var = tk.StringVar(value="23:00")
        tk.Label(right, textvariable=self.night_var, font=(UI_MONO, 10, "bold"),
                 bg="#070a0d", fg="#b8a382").pack(anchor="e")
        tk.Label(right, textvariable=self.inside_var, font=(UI_FONT, 9),
                 bg="#070a0d", fg="#8f7d68").pack(anchor="e")
        tk.Label(right, textvariable=self.time_var, font=(UI_MONO, 9),
                 bg="#070a0d", fg="#6f6254").pack(anchor="e")

        body = tk.Frame(self.win, bg="#070a0d")
        body.grid(row=1, column=0, sticky="nsew", padx=14, pady=(10, 6))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, minsize=290)
        body.grid_columnconfigure(1, weight=1, minsize=420)
        body.grid_columnconfigure(2, minsize=300)

        # 左：门内
        left = tk.Frame(body, bg="#0d1113", highlightthickness=1,
                        highlightbackground="#2a241d")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_rowconfigure(1, weight=3)
        left.grid_rowconfigure(3, weight=2)
        left.grid_columnconfigure(0, weight=1)
        tk.Label(left, text="门内", font=(UI_FONT, 12, "bold"),
                 bg="#0d1113", fg="#ede3d2").grid(row=0, column=0, sticky="w",
                                                  padx=14, pady=(12, 3))
        self.inside_text = tk.Text(
            left, bg="#0d1113", fg="#c4b8a6", relief=tk.FLAT, bd=0,
            highlightthickness=0, wrap="word", font=(UI_FONT, 9),
            padx=12, pady=6, height=15, width=1, cursor="arrow",
        )
        self.inside_text.grid(row=1, column=0, sticky="nsew")
        tk.Label(left, text="你记得的事", font=(UI_FONT, 10, "bold"),
                 bg="#0d1113", fg="#b8a382").grid(row=2, column=0, sticky="w",
                                                  padx=14, pady=(6, 3))
        self.facts_text = tk.Text(
            left, bg="#0d1113", fg="#817665", relief=tk.FLAT, bd=0,
            highlightthickness=0, wrap="word", font=(UI_FONT, 8),
            padx=12, pady=6, height=8, width=1, cursor="arrow",
        )
        self.facts_text.grid(row=3, column=0, sticky="nsew", pady=(0, 8))

        # 中：门与叙事
        center = tk.Frame(body, bg="#070a0d")
        center.grid(row=0, column=1, sticky="nsew")
        center.grid_rowconfigure(1, weight=1)
        center.grid_columnconfigure(0, weight=1)
        self.scene = tk.Canvas(center, bg="#080b0d", height=220,
                               highlightthickness=1, highlightbackground="#2a241d")
        self.scene.grid(row=0, column=0, sticky="ew")
        self.scene.bind("<Configure>", lambda e: self._draw_scene())
        self.story = tk.Text(
            center, bg="#0a0d0f", fg="#ded4c4", insertbackground="#d6b178",
            relief=tk.FLAT, bd=0, highlightthickness=1, highlightbackground="#211c17",
            wrap="word", font=(UI_FONT, 10), padx=18, pady=14, spacing1=2,
            spacing3=4, height=11, width=1, cursor="arrow",
        )
        self.story.grid(row=1, column=0, sticky="nsew", pady=(10, 8))
        story_sb = tk.Scrollbar(center, command=self.story.yview)
        story_sb.grid(row=1, column=1, sticky="ns", pady=(10, 8))
        self.story.configure(yscrollcommand=story_sb.set)
        self.story.tag_configure("h", font=(UI_FONT, 15, "bold"), foreground="#ede3d2")
        self.story.tag_configure("h2", font=(UI_FONT, 10, "bold"), foreground="#d6b178")
        self.story.tag_configure("body", font=(UI_FONT, 10), foreground="#c4b8a6")
        self.story.tag_configure("dim", font=(UI_FONT, 9), foreground="#776b5c")
        self.story.tag_configure("good", font=(UI_FONT, 10, "bold"), foreground="#8fbf9f")
        self.story.tag_configure("danger", font=(UI_FONT, 10, "bold"), foreground="#d66a6a")
        self.story.tag_configure("quote", font=(UI_FONT, 10), foreground="#b8a382")

        self.choice_frame = tk.Frame(center, bg="#070a0d")
        self.choice_frame.grid(row=2, column=0, sticky="ew")

        # 右：门外
        right_panel = tk.Frame(body, bg="#0d1113", highlightthickness=1,
                               highlightbackground="#2a241d")
        right_panel.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
        right_panel.grid_rowconfigure(1, weight=1)
        right_panel.grid_rowconfigure(3, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)
        tk.Label(right_panel, text="门外", font=(UI_FONT, 12, "bold"),
                 bg="#0d1113", fg="#d6b178").grid(row=0, column=0, sticky="w",
                                                  padx=12, pady=(12, 3))
        self.outside_text = tk.Text(
            right_panel, bg="#0d1113", fg="#c4b8a6", relief=tk.FLAT, bd=0,
            highlightthickness=0, wrap="word", font=(UI_FONT, 9),
            padx=12, pady=4, height=7, width=1, cursor="arrow",
        )
        self.outside_text.grid(row=1, column=0, sticky="nsew")
        tk.Label(right_panel, text="门缝里的证据", font=(UI_FONT, 10, "bold"),
                 bg="#0d1113", fg="#b8a382").grid(row=2, column=0, sticky="w",
                                                  padx=12, pady=(4, 3))
        self.evidence_text = tk.Text(
            right_panel, bg="#0d1113", fg="#918574", relief=tk.FLAT, bd=0,
            highlightthickness=0, wrap="word", font=(UI_FONT, 8),
            padx=12, pady=4, height=10, width=1, cursor="arrow",
        )
        self.evidence_text.grid(row=3, column=0, sticky="nsew")

        self.action_frame = tk.Frame(right_panel, bg="#0d1113")
        self.action_frame.grid(row=4, column=0, sticky="ew", padx=12, pady=(6, 4))
        self.peek_btn = self._make_small_button(
            self.action_frame, "👁 猫眼观察", self._peek)
        self.listen_btn = self._make_small_button(
            self.action_frame, "👂 听门缝", self._listen)
        self.ask_btn = self._make_small_button(
            self.action_frame, "❓ 问一句", self._toggle_ask)
        self.ask_frame = tk.Frame(right_panel, bg="#0d1113")
        self.ask_frame.grid(row=5, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.action_hint = tk.Label(
            right_panel, text="", font=(UI_FONT, 8), bg="#0d1113",
            fg="#776b5c", wraplength=270, justify="left",
        )
        self.action_hint.grid(row=6, column=0, sticky="w", padx=12, pady=(0, 8))

        # 底栏
        foot = tk.Frame(self.win, bg="#070a0d", height=46)
        foot.grid(row=2, column=0, sticky="ew")
        foot.grid_propagate(False)
        self.notice_var = tk.StringVar(value="门闩在你手边。")
        tk.Label(foot, textvariable=self.notice_var, font=(UI_FONT, 9),
                 bg="#070a0d", fg="#776b5c", anchor="w").pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=18)
        tk.Button(foot, text="离开老宅", command=self._close,
                  bg="#0d1113", fg="#d66a6a", activebackground="#2a1717",
                  activeforeground="#ffe0e0", relief=tk.FLAT, bd=0,
                  font=(UI_FONT, 9), cursor="hand2", padx=12, pady=3).pack(
            side=tk.RIGHT, padx=4, pady=7)
        tk.Button(foot, text="重新开始", command=self._reset,
                  bg="#0d1113", fg="#918574", activebackground="#2a241d",
                  activeforeground="#ede3d2", relief=tk.FLAT, bd=0,
                  font=(UI_FONT, 9), cursor="hand2", padx=12, pady=3).pack(
            side=tk.RIGHT, padx=4, pady=7)

        self._animate_scene()

    def _make_small_button(self, parent, text, command):
        b = tk.Button(parent, text=text, command=command,
                      bg="#1a1712", fg="#c4b8a6", activebackground="#332b21",
                      activeforeground="#ede3d2", relief=tk.FLAT, bd=0,
                      font=(UI_FONT, 9), cursor="hand2", padx=8, pady=4,
                      anchor="w")
        b.pack(fill=tk.X, pady=2)
        return b

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self.win:
            return
        if self._anim_job is not None:
            try:
                self.win.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None

    def _close(self):
        try:
            if hasattr(self.main, "close_window_now"):
                self.main.close_window_now(self.win)
            else:
                self.win.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 场景
    # ------------------------------------------------------------------
    def _draw_scene(self):
        c = self.scene
        try:
            w, h = max(10, c.winfo_width()), max(10, c.winfo_height())
        except Exception:
            return
        c.delete("all")
        c.create_rectangle(0, 0, w, h, fill="#080b0d", outline="")
        if self.stage == "ending" and self.ending == "stay":
            self._draw_gatekeeper(c, w, h)
            return
        # 雨
        for i in range(18):
            x = (i * 97 + self._tick * 7) % w
            y = (i * 43 + self._tick * 13) % h
            c.create_line(x, y, x - 5, y + 13, fill="#172027", width=1)
        # 墙
        c.create_rectangle(12, 12, w - 12, h - 12, fill="#0d1012",
                           outline="#2a241d")
        if self.stage == "reversal":
            self._draw_outside_door(c, w, h)
            return
        # 门
        door_x0, door_x1 = w * 0.30, w * 0.70
        door_y0, door_y1 = 28, h - 24
        c.create_rectangle(door_x0 - 7, door_y0 - 7, door_x1 + 7, door_y1 + 7,
                           fill="#211b13", outline="#4a3825")
        c.create_rectangle(door_x0, door_y0, door_x1, door_y1,
                           fill="#3a2b1b", outline="#6c4d2b", width=2)
        for i in range(1, 6):
            x = door_x0 + (door_x1 - door_x0) * i / 6
            c.create_line(x, door_y0 + 2, x, door_y1 - 2, fill="#553d24")
        c.create_oval(w / 2 - 5, 60, w / 2 + 5, 70, fill="#050708",
                      outline="#b08a4f", width=2)
        # 门缝底部的光
        c.create_rectangle(door_x0, door_y1 - 4, door_x1, door_y1 + 3,
                           fill="#b08a4f", outline="")
        # 门外的人影
        if self.current is not None and self.stage in ("knock", "result"):
            sx = w / 2
            c.create_oval(sx - 12, door_y0 + 64, sx + 12, door_y0 + 88,
                          fill="#020304", outline="")
            c.create_polygon(sx - 26, door_y1 - 30, sx - 12, door_y0 + 86,
                             sx + 12, door_y0 + 86, sx + 26, door_y1 - 30,
                             fill="#020304", outline="")
            c.create_oval(sx - 5, door_y0 + 72, sx - 2, door_y0 + 76,
                          fill="#d66a6a", outline="")
            c.create_oval(sx + 2, door_y0 + 72, sx + 5, door_y0 + 76,
                          fill="#d66a6a", outline="")
        # 门内的人
        for i, person in enumerate(self.inside[:3]):
            px = 38 + i * 24
            py = h - 38
            c.create_oval(px - 6, py - 22, px + 6, py - 10,
                          fill="#17140f", outline="")
            c.create_polygon(px - 12, py, px - 6, py - 12, px + 6, py - 12,
                             px + 12, py, fill="#17140f", outline="")
        # HUD
        c.create_text(18, 14, anchor="nw", text="老宅 · 堂屋",
                      fill="#b8a382", font=(UI_MONO, 8))
        if self.current is not None and self.stage in ("knock", "result"):
            c.create_text(w - 18, 14, anchor="ne", text="● 门外有人",
                          fill="#d66a6a", font=(UI_MONO, 8))
        for y in range(4, h, 5):
            c.create_line(0, y, w, y, fill="#0c1012", width=1)

    def _draw_gatekeeper(self, c, w, h):
        """守门人结局：门闩插死的门 + 背靠门坐着的人 + 停在 05:58 的钟"""
        # 雨（窗外）
        for i in range(18):
            x = (i * 97 + self._tick * 7) % w
            y = (i * 43 + self._tick * 13) % h
            c.create_line(x, y, x - 5, y + 13, fill="#131b21", width=1)
        # 墙
        c.create_rectangle(12, 12, w - 12, h - 12, fill="#0b0c0d",
                           outline="#2a241d")
        # 油灯的一圈暗黄光晕（左下）
        for r, col in ((74, "#151008"), (54, "#1e160a"), (34, "#2b1f0e")):
            c.create_oval(34 - r, h - 42 - r, 34 + r, h - 42 + r,
                          fill=col, outline="")
        c.create_oval(28, h - 48, 40, h - 36, fill="#d6a24a", outline="#6c4d2b")
        # 门：比平时更暗，门闩横在中间
        door_x0, door_x1 = w * 0.32, w * 0.68
        door_y0, door_y1 = 26, h - 22
        c.create_rectangle(door_x0 - 7, door_y0 - 7, door_x1 + 7, door_y1 + 7,
                           fill="#1b160f", outline="#3a2d1e")
        c.create_rectangle(door_x0, door_y0, door_x1, door_y1,
                           fill="#2a1f14", outline="#5a4026", width=2)
        for i in range(1, 6):
            x = door_x0 + (door_x1 - door_x0) * i / 6
            c.create_line(x, door_y0 + 2, x, door_y1 - 2, fill="#3f2d1a")
        # 门闩：木杠 + 两端铁扣
        lat_y = door_y0 + (door_y1 - door_y0) * 0.46
        c.create_rectangle(door_x0 - 10, lat_y - 5, door_x1 + 10, lat_y + 5,
                           fill="#6c4d2b", outline="#b08a4f", width=2)
        c.create_rectangle(door_x0 - 16, lat_y - 9, door_x0 + 2, lat_y + 9,
                           fill="#2a241d", outline="#8a6a3f")
        c.create_rectangle(door_x1 - 2, lat_y - 9, door_x1 + 16, lat_y + 9,
                           fill="#2a241d", outline="#8a6a3f")
        # 背靠门坐着的人（守门人），木棍横在膝上
        px = w / 2
        py = h - 34
        c.create_oval(px - 10, py - 46, px + 10, py - 26,
                      fill="#050607", outline="#2a241d")
        c.create_polygon(px - 17, py - 28, px - 24, py, px + 24, py,
                         px + 17, py - 28, fill="#050607", outline="#2a241d")
        c.create_line(px - 30, py - 12, px + 30, py - 16,
                      fill="#6c4d2b", width=3)
        # 门缝里透进来的一点冷光
        c.create_rectangle(door_x0, door_y1 - 4, door_x1, door_y1 + 2,
                           fill="#5a6b73", outline="")
        # HUD
        c.create_text(18, 14, anchor="nw", text="老宅 · 堂屋",
                      fill="#b8a382", font=(UI_MONO, 8))
        c.create_text(w - 18, 14, anchor="ne", text="● 守门人 · 05:58",
                      fill="#f0b35a", font=(UI_MONO, 8))
        c.create_text(w / 2, 22, text="天亮以后，守门的人去了哪里",
                      fill="#776b5c", font=(UI_FONT, 8))
        for y in range(4, h, 5):
            c.create_line(0, y, w, y, fill="#0a0d0f", width=1)

    def _draw_outside_door(self, c, w, h):
        c.create_rectangle(0, 0, w, h, fill="#050708", outline="")
        c.create_rectangle(w * 0.25, 24, w * 0.75, h - 20,
                           fill="#1d1711", outline="#4a3825")
        c.create_rectangle(w * 0.28, 48, w * 0.72, h - 42,
                           fill="#0b0d0f", outline="#6c4d2b")
        c.create_text(w / 2, 26, text="从门外看", fill="#b8a382",
                      font=(UI_MONO, 8))
        # 手
        hx, hy = w * 0.56, h * 0.52
        c.create_oval(hx - 12, hy - 8, hx + 12, hy + 16,
                      fill="#9f8065", outline="#3a2b1b")
        c.create_line(hx + 8, hy + 8, w * 0.70, h * 0.62,
                      fill="#9f8065", width=5)
        c.create_text(w / 2, h - 18, text="你站在门外。", fill="#d66a6a",
                      font=(UI_FONT, 9))

    def _animate_scene(self):
        if not self.win.winfo_exists():
            return
        self._tick += 1
        self._draw_scene()
        self._anim_job = self.win.after(900, self._animate_scene)

    # ------------------------------------------------------------------
    # 文本
    # ------------------------------------------------------------------
    def _set_story(self, parts):
        self.story.configure(state=tk.NORMAL)
        self.story.delete("1.0", tk.END)
        for text, tag in parts:
            self.story.insert(tk.END, text, tag)
        self.story.configure(state=tk.DISABLED)
        self.story.see("1.0")

    def _set_choices(self, items):
        for child in self.choice_frame.winfo_children():
            child.destroy()
        for text, cmd, color in items:
            b = tk.Button(
                self.choice_frame, text=text, command=cmd,
                bg=color, fg="#f4ead8", activebackground="#332b21",
                activeforeground="#ffffff", relief=tk.FLAT, bd=0,
                font=(UI_FONT, 10), cursor="hand2", anchor="w",
                justify="left", wraplength=500, padx=14, pady=7,
            )
            b.pack(fill=tk.X, pady=3)
            b.bind("<Enter>", lambda e, x=b: x.configure(bg="#332b21"))
            b.bind("<Leave>", lambda e, x=b, c=color: x.configure(bg=c))

    def _set_decision(self):
        self._set_choices([
            ("开门", self._open_door, "#5b1f24"),
            ("不开门", self._close_door, "#1a1712"),
        ])

    def _update_header(self):
        self.night_var.set(f"第 {min(self.night, MAX_NIGHTS)} 夜 / 04"
                           if self.stage not in ("ending", "reversal") else "终局")
        self.inside_var.set(f"门内 {len(self.inside) + 1} 人")
        self.time_var.set(getattr(self, "_time", "23:00"))

    def _render_inside(self):
        self.inside_text.configure(state=tk.NORMAL)
        self.inside_text.delete("1.0", tk.END)
        self.inside_text.insert(tk.END, "你\n", "you")
        self.inside_text.tag_configure("you", foreground="#d6b178",
                                        font=(UI_FONT, 10, "bold"))
        self.inside_text.insert(tk.END, "站在门后。门闩在你手边。\n\n", "dim")
        self.inside_text.tag_configure("dim", foreground="#776b5c",
                                        font=(UI_FONT, 8))
        if not self.inside:
            self.inside_text.insert(tk.END, "屋里没有别人。\n", "body")
        else:
            counts = {}
            for p in self.inside:
                name = p.get("name", "？")
                counts[name] = counts.get(name, 0) + 1
            for p in self.inside:
                name = p.get("name", "？")
                extra = "（？）" if counts.get(name, 0) > 1 else ""
                self.inside_text.insert(tk.END, f"{name}{extra}\n", "body")
                self.inside_text.insert(tk.END, random.choice([
                    "坐在桌边，背对着你。\n",
                    "站在厨房门口，手里端着一只碗。\n",
                    "看着门，像是在等你先说话。\n",
                ]), "dim")
        self.inside_text.configure(state=tk.DISABLED)

    def _render_facts(self):
        self.facts_text.configure(state=tk.NORMAL)
        self.facts_text.delete("1.0", tk.END)
        if not self.facts:
            self.facts_text.insert(tk.END, "你回村奔丧的第三天。\n", "body")
            self.facts_text.insert(tk.END, "村里人说山魈进了村，会变成人的样子敲门。\n", "body")
        else:
            for fact in self.facts[-5:]:
                self.facts_text.insert(tk.END, "· " + fact + "\n", "body")
        self.facts_text.tag_configure("body", foreground="#817665",
                                       font=(UI_FONT, 8))
        self.facts_text.configure(state=tk.DISABLED)

    def _render_outside(self):
        self.outside_text.configure(state=tk.NORMAL)
        self.outside_text.delete("1.0", tk.END)
        if self.stage == "reversal":
            self.outside_text.insert(tk.END, "门内有人。\n\n你听见自己的声音从门后传来。\n")
        elif self.current is None or self.stage not in ("knock", "result"):
            self.outside_text.insert(tk.END, "门外没有人。雨还在下。\n")
        else:
            self.outside_text.insert(tk.END, "门外的人\n", "name")
            self.outside_text.tag_configure("name", foreground="#d6b178",
                                             font=(UI_FONT, 11, "bold"))
            self.outside_text.insert(tk.END, self.current.get("claim", "") + "\n\n", "body")
            self.outside_text.tag_configure("body", foreground="#c4b8a6",
                                             font=(UI_FONT, 9))
            status = "门已经开了。你没有退路。" if self.door_open else "你还没有开门。"
            self.outside_text.insert(tk.END, status + "\n", "dim")
            self.outside_text.tag_configure("dim", foreground="#776b5c",
                                             font=(UI_FONT, 8))
        self.outside_text.configure(state=tk.DISABLED)
        self._render_evidence()

    def _render_evidence(self):
        self.evidence_text.configure(state=tk.NORMAL)
        self.evidence_text.delete("1.0", tk.END)
        if not self.evidence:
            self.evidence_text.insert(tk.END, "你还没有验证。\n", "dim")
        else:
            for source, text in self.evidence:
                self.evidence_text.insert(tk.END, f"【{source}】\n", "src")
                self.evidence_text.insert(tk.END, _wrap(text, 28) + "\n\n", "body")
        self.evidence_text.tag_configure("src", foreground="#b8a382",
                                          font=(UI_FONT, 8, "bold"))
        self.evidence_text.tag_configure("body", foreground="#918574",
                                          font=(UI_FONT, 8))
        self.evidence_text.tag_configure("dim", foreground="#665d52",
                                          font=(UI_FONT, 8))
        self.evidence_text.configure(state=tk.DISABLED)

    def _update_actions(self):
        alive = self.stage == "knock" and self.current is not None
        for btn, used in ((self.peek_btn, "peek" in self.used),
                          (self.listen_btn, "listen" in self.used),
                          (self.ask_btn, "ask" in self.used and self.ask_count >= 2)):
            try:
                btn.configure(state=tk.NORMAL if alive and not used else tk.DISABLED)
            except Exception:
                pass
        if alive:
            self.action_hint.configure(
                text=f"你还能确认 {max(0, self.actions_left)} 次。"
                     "门外的人每等一会儿，就会换一种说法。")
        else:
            self.action_hint.configure(text="")

    def _clear_ask(self):
        for child in self.ask_frame.winfo_children():
            child.destroy()

    def _toggle_ask(self):
        if self.stage != "knock" or self.ask_count >= 2 or self.actions_left <= 0:
            return
        self._clear_ask()
        qs = self.current.get("questions", [])
        for i, (q, _ans) in enumerate(qs):
            b = tk.Button(self.ask_frame, text=q, command=lambda x=i: self._ask(x),
                          bg="#17140f", fg="#c4b8a6", activebackground="#332b21",
                          activeforeground="#ede3d2", relief=tk.FLAT, bd=0,
                          font=(UI_FONT, 8), cursor="hand2", anchor="w",
                          wraplength=250, padx=6, pady=3)
            b.pack(fill=tk.X, pady=1)
        self.ask_btn.configure(state=tk.DISABLED)

    def _ask(self, index):
        if self.stage != "knock" or self.ask_count >= 2 or self.actions_left <= 0:
            return
        qs = self.current.get("questions", [])
        if not qs or index >= len(qs):
            return
        q, answer = qs[index]
        self.ask_count += 1
        self.actions_left -= 1
        self.used.add("ask")
        self._clear_ask()
        # 回答本身永远是“对的”；只有语气和停顿可能露出一点破绽
        if self.current.get("mimic") and random.random() < 0.65:
            tell = "\n\n他回答得没有停顿，连你忘了的细节都替你补全了。"
        elif not self.current.get("mimic") and random.random() < 0.55:
            tell = "\n\n她/他停了一会儿，像是在记忆里翻找。"
        else:
            tell = ""
        self.evidence.append((f"问：{q}", answer + tell))
        self._render_evidence()
        self._update_actions()
        self.notice_var.set("门外的人回答了。回答越完整，你越不确定。")

    def _peek(self):
        if self.stage != "knock" or "peek" in self.used or self.actions_left <= 0:
            return
        self.used.add("peek")
        self.actions_left -= 1
        text = self.current.get("appearance", "你看见一个模糊的人影。")
        if self.current.get("mimic") and random.random() < 0.62:
            text += "\n\n" + self.current.get("anomaly", "他的影子比动作慢了半拍。")
        else:
            text += "\n\n你看不出明显不对。"
        self.evidence.append(("猫眼", text))
        self._render_evidence()
        self._update_actions()
        self.notice_var.set("猫眼只能看到皮相。皮相是会骗人的。")

    def _listen(self):
        if self.stage != "knock" or "listen" in self.used or self.actions_left <= 0:
            return
        self.used.add("listen")
        self.actions_left -= 1
        text = self.current.get("behavior", "门外只有雨声。")
        self.evidence.append(("门缝", text))
        self._render_evidence()
        self._update_actions()
        self.notice_var.set("你听见了呼吸。呼吸也有可能是学来的。")

    # ------------------------------------------------------------------
    # 夜班流程
    # ------------------------------------------------------------------
    def _start_night(self, night, restore=False):
        self.stage = "intro"
        self.night = max(1, min(MAX_NIGHTS, int(night)))
        self.current = None
        self.evidence = []
        self.used = set()
        self.ask_count = 0
        self.actions_left = 3
        self.night_lines = []
        self.door_open = False
        self._time = "23:00"
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        self._show_night_intro()
        self._save_state()

    def _show_night_intro(self):
        intros = {
            1: (
                "第一夜 / 04",
                "你回村奔丧的第三天。\n\n"
                "村里人说，山魈进了村。它会变成人的样子，在夜里敲门。\n"
                "开过门的人，第二天就换了个人。\n\n"
                "你把老宅的门闩插好，坐在堂屋里。雨从屋檐上滴下来，像有人在数数。",
            ),
            2: (
                "第二夜 / 04",
                "白天没有人来串门。\n\n"
                "厨房里多了一双筷子。你没有问是谁摆的。\n\n"
                "天刚黑，门又被敲响了。",
            ),
            3: (
                "第三夜 / 04",
                "村里静得不像有人住。\n\n"
                "你把桌子推到门后，桌上放着一盏快没油的灯。\n\n"
                "敲门声比前两夜更轻，像怕惊动屋里的人。",
            ),
            4: (
                "第四夜 / 04",
                "你几乎一夜没睡。\n\n"
                "天快亮的时候，门外传来三下敲门声。\n"
                "那节奏和你自己平时敲门一模一样。",
            ),
        }
        title, body = intros.get(self.night, intros[4])
        parts = [(title + "\n", "h"),
                 ("23:00 · 老宅堂屋\n\n", "dim"),
                 (body + "\n", "body")]
        if self.facts:
            parts.append(("你记得的事\n", "h2"))
            for fact in self.facts[-3:]:
                parts.append(("· " + fact + "\n", "dim"))
            parts.append(("\n", "body"))
        self._set_story(parts)
        self._set_choices([("走到门后", self._show_knock, "#1a1712")])
        self.notice_var.set("门闩在你手边。开门之前，先想清楚你凭什么确定。")

    def _show_knock(self):
        self.stage = "knock"
        self.current = self._make_knock()
        self.evidence = []
        self.used = set()
        self.ask_count = 0
        self.actions_left = 3
        self.door_open = False
        self._time = self.current.get("time", "23:00")
        self._render_inside()
        self._render_outside()
        self._render_evidence()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        parts = [
            (self.current["title"] + "\n", "h"),
            (f"{self._time} · 门外\n\n", "dim"),
            (self.current["body"] + "\n", "body"),
            (self.current["claim"] + "\n", "quote"),
        ]
        self._set_story(parts)
        self._set_decision()
        self.notice_var.set("你可以先验证，也可以直接决定。门一开，就关不上了。")
        self._save_state()

    def _make_knock(self):
        if self.night == 1:
            return self._knock_mother_first()
        if self.night == 2:
            return self._knock_mother_second()
        if self.night == 3:
            return self._knock_friend()
        return self._knock_self()

    def _knock_mother_first(self):
        mimic = random.random() < 0.5
        return {
            "name": "妈",
            "mimic": mimic,
            "time": "23:40",
            "title": "第一夜 · 门外有人",
            "body": "门被敲了三下。不重，但很急。\n\n"
                    "你从门缝里看见一件湿透的深色外套。妈站在台阶下，头发贴在脸上。\n\n"
                    "她说她去过村口，回来时发现门从里面锁上了。",
            "claim": "“开门啊，是我。你连妈都不认了？”",
            "appearance": "门缝里是妈。她的眉毛、嘴角、说话时偏头的习惯，都对。",
            "anomaly": "她的影子落在台阶上，比她的动作慢了半拍。",
            "behavior": "她一直在轻轻跺脚，像是冷得受不了。偶尔吸一下鼻子。",
            "questions": QUESTIONS["妈"],
        }

    def _knock_mother_second(self):
        if self.first_open:
            mimic = True
            body = ("门又被敲响了。\n\n"
                    "屋里的妈站在桌边，手里的碗没有放下。\n"
                    "门外也传来妈的声音，带着哭腔，说她才是真的。\n\n"
                    "两个声音一模一样。你分不清哪一个先停。")
            claim = "“昨晚那个是假的！她把你妈关在门外冻了一夜，我才是真的！”"
            behavior = ("门外的那个一直在哭，哭声很轻，像是怕吵到邻居。\n"
                        "屋里的那个没有出声。你回头时，她正看着门。")
        else:
            mimic = False
            body = ("门被敲响了。\n\n"
                    "你从猫眼里看见妈。她还穿着昨晚那件深色外套，裤脚全是泥。\n\n"
                    "她说她在门外站了一夜，脚已经没知觉了。")
            claim = "“昨晚你锁了门。我不怪你。让我进去，好吗？”"
            behavior = "她说话时牙齿在打颤，手一直扶着门框。"
        return {
            "name": "妈",
            "mimic": mimic,
            "time": "23:55",
            "title": "第二夜 · 两个妈" if self.first_open else "第二夜 · 门外的人",
            "body": body,
            "claim": claim,
            "appearance": "门缝里的脸和屋里的脸一模一样。连左眼角那颗小痣都在同一个位置。",
            "anomaly": "门外的影子有两条。一条跟着她，另一条贴在门板上，像在听。",
            "behavior": behavior,
            "questions": QUESTIONS["妈"],
        }

    def _knock_friend(self):
        mimic = random.random() < 0.55
        body = ("敲门声很重，像是用拳头砸的。\n\n"
                "阿诚的声音从门外传来。他是你从小一起长大的朋友，奶奶出殡那天也在。\n\n"
                "他说村长家出事了，村里已经有好几户换了人。他让你快开门，跟他走。")
        claim = "“是我，阿诚！村长家出事了，你妈让我来叫你！”"
        if self._has_inside("妈"):
            body += "\n\n屋里的妈没有动。她只是把碗放回了桌上。"
        return {
            "name": "阿诚",
            "mimic": mimic,
            "time": "00:30",
            "title": "第三夜 · 熟人",
            "body": body,
            "claim": claim,
            "appearance": "门缝里是阿诚。他瘦了，下巴上有一道新划伤，和你记忆里一样。",
            "anomaly": "他的外套是干的。外面下了这么久的雨，他的肩头却没有一点水。",
            "behavior": "他砸门的节奏很稳，每隔三下停一次。像在数。",
            "questions": QUESTIONS["阿诚"],
        }

    def _knock_self(self):
        body = ("三下敲门声。\n\n"
                "你听见自己的声音在门外说：开门。\n\n"
                "你从猫眼看出去。门外站着的人穿着你的衣服，连左手那道疤都在同一个位置。\n\n"
                "他说，屋里那个是假的。他说，你已经被换了。")
        return {
            "name": "你",
            "mimic": True,
            "time": "05:40",
            "title": "第四夜 · 你自己",
            "body": body,
            "claim": "“开门。我才是你。屋里那个在骗你。”",
            "appearance": "门外的人和你一模一样。他抬手时，你先看见了自己的动作。",
            "anomaly": "他的影子没有跟着抬手。影子垂在身侧，像另一个人。",
            "behavior": "他没有催你。他只是站在那里，耐心地等。",
            "questions": QUESTIONS["你"],
        }

    def _has_inside(self, name):
        return any(p.get("name") == name for p in self.inside)

    def _open_door(self):
        if self.stage != "knock" or self.current is None:
            return
        cur = self.current
        self.stage = "result"
        self.door_open = True
        name = cur["name"]
        mimic = bool(cur.get("mimic"))
        if mimic:
            self.wrong_opens += 1
            self.wrong_streak += 1
            self.inside.append({"name": name, "mimic": True,
                                "night": self.night})
            result = random.choice([
                f"你把门打开。{name}走进来，身上没有一滴雨。\n"
                "你关上门，才发现门槛上也没有脚印。",
                f"门开了。{name}站在门口看了你一会儿，才跨进来。\n"
                "你后退一步，听见门闩自己落下的声音。",
            ])
            verdict = "你说不清哪里不对。只是从这一刻起，屋里多了一个人。"
            tag = "danger"
        else:
            self.wrong_streak = 0
            self.inside.append({"name": name, "mimic": False,
                                "night": self.night})
            result = random.choice([
                f"你把门打开。{name}进来时带着一身冷气，鞋底在门槛上蹭了两下。\n"
                "你关上门，听见她/他长长地呼了口气。",
                f"门开了。{name}没有立刻进来，先回头看了一眼雨里。\n"
                "然后才跨过门槛。",
            ])
            verdict = "至少现在，屋里的人看起来还是你认识的那个。"
            tag = "good"

        if self.night == 1:
            self.first_open = True
        self.facts.append(f"第 {self.night} 夜，你给「{name}」开了门。")
        self.night_lines.append(f"你给{name}开了门。")
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        parts = [
            ("门开了\n", "h"),
            (f"第 {self.night} 夜 · {name}\n\n", "dim"),
            (result + "\n\n", tag),
            (verdict + "\n", "quote"),
        ]
        self._set_story(parts)
        self._set_choices([("关上门", self._after_decision, "#1a1712")])
        self.notice_var.set("门已经开过一次。现在你只能承担后果。")
        self._save_state()

    def _close_door(self):
        if self.stage != "knock" or self.current is None:
            return
        cur = self.current
        self.stage = "result"
        name = cur["name"]
        mimic = bool(cur.get("mimic"))
        self.door_open = False
        if mimic:
            self.wrong_streak = 0
            result = random.choice([
                f"你没有开门。门外的{name}安静了一会儿。\n"
                "然后你听见指甲从门板上慢慢划下去。",
                f"你后退一步，把门闩插紧。\n"
                "门外的人没有骂你，也没有走。他只是又敲了三下，很轻。",
            ])
            verdict = "门没有开。至少这一次，它进不来。"
            tag = "good"
        else:
            self.denied += 1
            self.wrong_streak = 0
            result = random.choice([
                f"你没有开门。{name}在门外站了很久。\n"
                "最后，脚步声慢慢远了。你听见她/他在雨里叫了你的名字。",
                f"门外的{name}又敲了两下，停了。\n"
                "你贴着门板，听见她/他叹了口气。",
            ])
            verdict = "你不知道自己刚才关在门外的是什么。"
            tag = "danger"
        self.facts.append(f"第 {self.night} 夜，你没有给「{name}」开门。")
        self.night_lines.append(f"你没有给{name}开门。")
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        parts = [
            ("你没有开门\n", "h"),
            (f"第 {self.night} 夜 · {name}\n\n", "dim"),
            (result + "\n\n", tag),
            (verdict + "\n", "quote"),
        ]
        self._set_story(parts)
        self._set_choices([("回到堂屋", self._after_decision, "#1a1712")])
        self.notice_var.set("门还锁着。可门外的声音没有完全消失。")
        self._save_state()

    def _after_decision(self):
        if self.stage not in ("knock", "result", "intro"):
            return
        self._end_night()

    def _end_night(self):
        self.logs.extend(self.night_lines)
        self.logs = self.logs[-12:]
        self.stage = "morning"
        self._time = "05:50"
        if self.wrong_streak >= 2:
            self._show_reversal()
            return
        if self.night >= MAX_NIGHTS:
            self._show_finale()
            return
        if self.night == 1:
            if self.first_open:
                morning = ("天亮时，厨房里有动静。\n\n"
                           "妈背对着你煮面。你叫她，她过了半秒才回头。\n"
                           "她说：“醒了？昨晚吓坏了吧。”\n\n"
                           "你看见她的鞋底是干的。")
            else:
                morning = ("天亮时，门外没有人。\n\n"
                           "门槛上有一小片湿痕，像有人在那里站了一夜。\n"
                           "厨房里冷着。你第一次觉得，老宅这么大。")
        elif self.night == 2:
            if self._has_inside("妈"):
                morning = ("天亮时，桌上摆着两副碗筷。\n\n"
                           "妈坐在对面，给你夹了一筷子菜。\n"
                           "你低头时，看见桌下有三双鞋。")
            else:
                morning = ("天亮时，门外的雨停了。\n\n"
                           "你在门槛上发现一根白发。你把它捡起来，它在你手心里动了一下。")
        elif self.night == 3:
            morning = ("天快亮时，阿诚走了。\n\n"
                       "他留下的脚印从门口一直延伸到院墙边，然后突然断了。\n"
                       "墙头上有一道新鲜的手印。")
        else:
            morning = "天快亮了。门外安静得不像有人。"

        parts = [
            ("天亮了\n", "h"),
            (f"第 {self.night} 夜结束\n\n", "dim"),
            (morning + "\n\n", "body"),
            ("你听见鸡叫。可村里已经没有鸡了。", "quote"),
        ]
        self._set_story(parts)
        self._set_choices([("熬到天黑", self._next_night, "#1a1712")])
        self.notice_var.set("白天不会发生什么。至少看起来不会。")
        self.morning_text = morning
        self._save_state()

    def _next_night(self):
        if self.night >= MAX_NIGHTS:
            self._show_finale()
            return
        self._start_night(self.night + 1)

    def _show_finale(self):
        self.stage = "finale"
        self._time = "05:58"
        self._update_header()
        parts = [
            ("最后一夜\n", "h"),
            ("05:58 · 天快亮了\n\n", "dim"),
            ("门外又响了三下。这次没有脚步声。\n\n"
             "你走到门后，手放在门闩上。\n"
             "你不知道门外是谁，也不知道屋里的人是不是你认识的那个。\n\n"
             "你只知道，门一开，就会有人进来。", "body"),
            ("你凭什么确定，门内的人还是你？", "quote"),
        ]
        self._set_story(parts)
        self._save_state()
        self._set_choices([
            ("从后窗离开，不再回头", lambda: self._show_ending("leave"), "#1a1712"),
            ("点着堂屋，把门封死", lambda: self._show_ending("burn"), "#5b1f24"),
            ("留下来，坐在门后守到天亮", lambda: self._show_ending("stay"), "#2a241d"),
        ])
        self.notice_var.set("这是最后一次选择。")

    def _show_reversal(self, from_load=False):
        self.stage = "reversal"
        self._time = "??:??"
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        parts = [
            ("你站在门外\n", "h"),
            ("??:?? · 老宅门口\n\n", "dim"),
            ("你在一阵敲门声里醒来。\n\n"
             "手背贴着木门，指节上沾着门漆。雨从你后颈流进衣领。\n\n"
             "门内有人问：“谁？”\n\n"
             "那是你的声音。", "body"),
            ("你终于成了那个敲门的东西。", "danger"),
        ]
        self._set_story(parts)
        self._set_choices([
            ("敲门，说“是我”", lambda: self._show_ending("outside"), "#5b1f24"),
            ("不回答，转身走进雨里", lambda: self._show_ending("walkaway"), "#1a1712"),
        ])
        self.notice_var.set("门内的人还在等你回答。")
        self._save_state()

    def _show_ending(self, key, from_load=False):
        info = ENDING_TEXT.get(
            key, ("天亮", "雨停了。你不确定自己是否还在老宅。", "#8fb8e8"))
        title, text, color = info[0], info[1], info[2]
        closing = info[3] if len(info) >= 4 else "你没有再听见敲门声。"
        self.stage = "ending"
        self.ending = key
        self._time = "06:00"
        self._update_header()
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._update_actions()
        self._clear_ask()
        self._set_story([
            (title + "\n", "h"),
            ("结局 · 门外人\n\n", "dim"),
            (text + "\n\n", "body"),
            (f"错误开门 {self.wrong_opens} 次 · 拒绝 {self.denied} 次\n", "quote"),
            (closing, "dim"),
        ])
        self._set_choices([
            ("重新守一夜", self._reset, "#1a1712"),
            ("离开老宅", self._close, "#5b1f24"),
        ])
        self.notice_var.set("结局已记录。")
        self._save_state()

    def _restore_knock(self):
        self.stage = "knock"
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._render_evidence()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        parts = [
            (self.current["title"] + "\n", "h"),
            (f"{self._time} · 门外\n\n", "dim"),
            (self.current["body"] + "\n", "body"),
            (self.current["claim"] + "\n", "quote"),
        ]
        self._set_story(parts)
        self._set_decision()
        self.notice_var.set("你回到门后。门还没有开。")

    def _restore_result(self):
        self.stage = "result"
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._render_evidence()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        status = "门已经开过。" if self.door_open else "门还锁着。"
        parts = [
            ("你回到门前\n", "h"),
            (f"第 {self.night} 夜\n\n", "dim"),
            (status + "屋里和门外都没有新的声音。\n\n", "body"),
            ("你只能决定，怎么面对刚才发生的事。", "quote"),
        ]
        self._set_story(parts)
        self._set_choices([("回到堂屋", self._after_decision, "#1a1712")])
        self.notice_var.set("刚才的选择已经留在这间屋子里了。")

    def _restore_morning(self):
        self.stage = "morning"
        self._render_inside()
        self._render_facts()
        self._render_outside()
        self._update_header()
        self._update_actions()
        self._clear_ask()
        parts = [
            ("天亮了\n", "h"),
            (f"第 {self.night} 夜结束\n\n", "dim"),
            (self.morning_text + "\n\n", "body"),
            ("你听见鸡叫。可村里已经没有鸡了。", "quote"),
        ]
        self._set_story(parts)
        self._set_choices([("熬到天黑", self._next_night, "#1a1712")])
        self.notice_var.set("白天不会发生什么。至少看起来不会。")

    def _reset(self):
        if not messagebox.askyesno("重新开始", "清空这次守夜的记录，从第一夜开始？",
                                   parent=self.win):
            return
        try:
            SAVE_PATH.unlink(missing_ok=True)
        except Exception:
            pass
        self.stage = "night"
        self.night = 1
        self.inside = []
        self.first_open = False
        self.wrong_opens = 0
        self.wrong_streak = 0
        self.denied = 0
        self.logs = []
        self.facts = []
        self.ending = None
        self.current = None
        self.evidence = []
        self.morning_text = ""
        self._start_night(1)

    def _save_state(self):
        _save_game({
            "stage": self.stage,
            "night": self.night,
            "inside": self.inside,
            "first_open": self.first_open,
            "wrong_opens": self.wrong_opens,
            "wrong_streak": self.wrong_streak,
            "denied": self.denied,
            "logs": self.logs,
            "facts": self.facts,
            "ending": self.ending,
            "current": self.current,
            "evidence": self.evidence,
            "used": sorted(self.used),
            "ask_count": self.ask_count,
            "actions_left": self.actions_left,
            "door_open": self.door_open,
            "time": getattr(self, "_time", "23:00"),
            "night_lines": self.night_lines,
            "morning_text": self.morning_text,
        })


def open_outsider(main_app):
    return DoorGame(main_app)
