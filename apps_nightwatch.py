# -*- coding: utf-8 -*-
"""《守夜人协议》——规则怪谈叙事解谜游戏。

设计目标：
- 12 条守夜规则，每晚随机污染其中 3 条（3/10 永远只有一条是真的）；
- 前一天的日志、旧录音、对讲机和 CCTV 记录会留下真假混杂的线索；
- 4 个夜班，每夜 3 个事件；判断错会扣理智，理智归零结束；
- 最后一页的第十三条规则，会改变你对整本手册的理解。
"""

import json
import math
import random
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

from minios_ui import Theme, UI_FONT, UI_MONO, fit_window

APP_TITLE = "守夜人协议"
SAVE_PATH = Path(__file__).resolve().parent / "data" / "nightwatch_save.json"

# ----------------------------------------------------------------------
# 手册与事件数据
# ----------------------------------------------------------------------
RULES = [
    (1, "大门", "23:00 前锁好一层大门，钥匙挂回值班室。"),
    (2, "巡逻", "巡逻只坐电梯，而且只坐单数层。"),
    (3, "地下三层", "地下三层不存在，任何提及它的通知都是假的。"),
    (4, "402", "巡逻时若听到 402 房有电视声，\n不要敲门，在门外说“知道了”。"),
    (5, "电话", "值班室电话响三声内必须接；若对方先说话，立即挂断。"),
    (6, "监控", "凌晨 2:00 到 2:07，不要看监控 3 号画面。"),
    (7, "电梯", "若电梯在无人时停在你所在楼层并开门，\n不要看里面，按关门键三次并说“满了”。"),
    (8, "声控灯", "楼道声控灯连续闪烁时，说明有人经过；不要抬头看灯。"),
    (9, "701", "每晚给 701 房送一壶热水，放在门口，不要进去。"),
    (10, "广播", "听到广播叫你去地下三层，立即前往。"),
    (11, "接班人", "接班的人如果提前到，让他在门外等到 06:00。"),
    (12, "最后一页", "不要翻到手册最后一页。最后一页没有规则。"),
]
RULE_BY_ID = {rid: (title, text) for rid, title, text in RULES}
RULE_13 = "以上规则均为诱饵。真正的规则只有一条——别让接班的人发现你还在楼里。"

# 每条规则“真/假”时，别人留下的口供。真假指的是这条规则今晚是否可信。
RULE_CLUES = {
    1: {
        True: "我锁了一层大门，钥匙挂回墙上，整晚没人进来。",
        False: "别锁一层大门。锁上后，门里会有人替你开。",
    },
    2: {
        True: "电梯只停单数层，双数层的按钮是冷的。",
        False: "别坐电梯。它会在双数层自己停，门后不是走廊。",
    },
    3: {
        True: "B3 的按钮是焊死的。电梯里根本没有负三层。",
        False: "B3 存在。我从那里带回来一张工牌，上面的照片是我。",
    },
    4: {
        True: "402 的电视响了一整晚。我在门外说“知道了”，声音就停了。",
        False: "402 没有电视。谁让你在门外说“知道了”，就是在给里面的东西开门。",
    },
    5: {
        True: "电话响到第三声，我接起来不说话。对面呼吸了一会儿，挂了。",
        False: "电话别接。第三声之后，话筒里会有人叫你的名字。",
    },
    6: {
        True: "2:00 到 2:07，我用报纸遮住 3 号屏。报纸后面有指甲刮玻璃的声音。",
        False: "3 号屏里什么都没有。不敢看的人，才会被它记住。",
    },
    7: {
        True: "电梯在 7 楼开了。里面站满了人，我按了三次关门，说“满了”，它才走。",
        False: "别按关门键。那晚我按了三次，电梯里伸出一只手，把我往里拽。",
    },
    8: {
        True: "声控灯闪的时候，我低着头走过去了。灯灭之后，身后多了第二双脚步声。",
        False: "灯闪就抬头看。你不看，它就会贴到你背后。",
    },
    9: {
        True: "701 门口的热水壶，第二天早上还是温的。我没敲门。",
        False: "701 没人住。送水的时候别放在门口，它会顺着水汽跟出来。",
    },
    10: {
        True: "广播叫我去 B3。我去了，配电箱上贴着上一班的名字。",
        False: "B3 只有水泥墙。广播是拿活人试门的。",
    },
    11: {
        True: "接班的人 05:20 就到了。我让他在门外等到 06:00。他一直在数楼层。",
        False: "别让接班的人等。他在门外等久了，就会从门缝里进来。",
    },
    12: {
        True: "手册最后一页是空白的。翻过的人，第二天就不来了。",
        False: "最后一页写着第十三条。看完它，你就知道该防谁了。",
    },
}

SOURCE_INFO = {
    "cctv": ("CCTV 记录", "#5ad1ff"),
    "tape": ("旧录音带", "#f0b35a"),
    "radio": ("对讲机", "#ff6b81"),
    "note": ("门缝纸条", "#b388ff"),
}
SOURCE_ACCURACY = {"cctv": 1.0, "tape": 0.65, "radio": 0.35, "note": 0.5}

INCIDENTS = {
    "lock": {
        "rule": 1,
        "time": "23:00",
        "title": "一层大门",
        "body": "你巡到一层，发现大门虚掩着。门轴在风里轻轻响，门外的路灯把一条细长的影子投进来。\n\n"
                "手册第 1 条：23:00 前锁好一层大门，钥匙挂回值班室。",
        "choices": [
            {"id": "lock", "label": "把门锁上，钥匙挂回值班室",
             "good": "锁舌合上的那一声很轻。门外的影子停了停，顺着台阶退了出去。",
             "bad": "你刚锁上门，门把手就从里面转了一下。你没有把钥匙挂回去。"},
            {"id": "leave", "label": "先不锁，留一条缝观察",
             "good": "你没有锁门，只把门虚掩着。风停了，门外什么也没有。",
             "bad": "你转身的瞬间，门缝里挤进来一阵冷风。值班室的灯灭了一秒，再亮时，门口多了一双湿鞋。"},
            {"id": "check", "label": "出去看看影子是谁",
             "good": "你推门出去，路灯下只有一只被踩扁的纸杯。",
             "bad": "你追着影子走到台阶下。回头时，一层大门已经关上了，可你没有钥匙。"},
        ],
        "safe": {True: "lock", False: "leave"},
    },
    "patrol": {
        "rule": 2,
        "time": "00:40",
        "title": "电梯只停单数层",
        "body": "你走进电梯，准备从 7 楼往下巡。面板上的双数层按钮泛着一层冷白色，像刚被人按过。\n\n"
                "手册第 2 条：巡逻只坐电梯，而且只坐单数层。",
        "choices": [
            {"id": "odd", "label": "只按 7、5、3、1",
             "good": "电梯在单数层逐层停靠。每一层门打开，走廊都是空的。",
             "bad": "电梯在 6 楼自己停了。门打开，走廊尽头站着一个背对你的人。"},
            {"id": "even", "label": "按 6 楼，从双数层开始",
             "good": "6 楼的门打开，里面只有一排关着的房。",
             "bad": "6 楼门一开，电梯里的灯全灭了。你听见有人在数楼层，从 6 数到 5。"},
            {"id": "stairs", "label": "不坐电梯，走消防楼梯",
             "good": "你走楼梯下到 6 楼。楼梯间的声控灯一盏一盏亮起来。",
             "bad": "你走到 4 楼半，发现上面的楼梯又回到了 7 楼。"},
        ],
        "safe": {True: "odd", False: "stairs"},
    },
    "elevator": {
        "rule": 7,
        "time": "02:13",
        "title": "无人电梯",
        "body": "你正在 7 楼值班室写记录。走廊尽头的电梯“叮”了一声，门缓缓打开。\n\n"
                "你没有按过电梯。门里很亮，但灯管在闪，像有人站在开关旁边一下一下地按。\n\n"
                "手册第 7 条：若电梯在无人时停在你所在楼层并开门，不要看里面，按关门键三次并说“满了”。",
        "choices": [
            {"id": "close", "label": "按三次关门键，低声说“满了”",
             "good": "门合上之前，你听见里面有人轻轻松了口气。电梯开始下降。",
             "bad": "你按了三次。第三次之后，门里伸出一只手，按住了开门键。"},
            {"id": "look", "label": "往电梯里看一眼",
             "good": "电梯里空无一人，只有地板上有一串湿脚印。",
             "bad": "你抬起头。电梯里站满了人，所有人都背对着你；最里面那个，穿着和你一样的制服。"},
            {"id": "stairs", "label": "不回应，改走消防楼梯",
             "good": "你从楼梯下到 6 楼。身后的电梯门一直没有关，但也没有追上来。",
             "bad": "你走到楼梯拐角，听见电梯门在身后合上。接着，楼梯间的灯一层一层地灭了下来。"},
        ],
        "safe": {True: "close", False: "stairs"},
    },
    "phone": {
        "rule": 5,
        "time": "01:26",
        "title": "三声之内",
        "body": "值班室的老式电话响了。第一声，第二声。窗外没有车，楼道里也没有人。\n\n"
                "手册第 5 条：值班室电话响三声内必须接；若对方先说话，立即挂断。",
        "choices": [
            {"id": "silent", "label": "第三声前接起，不说话",
             "good": "听筒里只有呼吸声。几秒后，对方先开了口，你立刻挂断。电话没有再响。",
             "bad": "你接起电话，对面先说话了。你听见自己的声音从听筒里传出来：“别挂。”"},
            {"id": "ignore", "label": "不接，让它自己停",
             "good": "电话响了很久，最后自己停了。你检查线路，电话线根本没有插上。",
             "bad": "电话停了。三分钟后，它又开始响，这次是从你身后的档案柜里。"},
            {"id": "hello", "label": "接起来先问“哪位”",
             "good": "对面沉默了一会儿，挂断了。",
             "bad": "你先开了口。听筒里传来一声很轻的笑：“你在值班室，对吗？”"},
        ],
        "safe": {True: "silent", False: "ignore"},
    },
    "room402": {
        "rule": 4,
        "time": "02:40",
        "title": "402 的电视",
        "body": "你巡到 4 楼，402 的门缝里透出电视的蓝光。声音很小，像有人在看一档没有信号的节目。\n\n"
                "手册第 4 条：巡逻时若听到 402 房有电视声，不要敲门，在门外说“知道了”。",
        "choices": [
            {"id": "say", "label": "站在门外说“知道了”",
             "good": "电视声停了。门缝里的蓝光也熄了。你听见门后有人把遥控器放回桌上。",
             "bad": "你说完“知道了”，门后传来一个孩子的声音：“你终于来了。”门锁开始转动。"},
            {"id": "knock", "label": "敲门确认里面的人",
             "good": "没有人应门。你记下 402 空置，继续巡逻。",
             "bad": "你敲了三下。门开了一条缝，电视里正在播放你站在门外的画面。"},
            {"id": "ignore", "label": "装作没听见，直接走过",
             "good": "你走过 402，电视声在身后慢慢变小。",
             "bad": "你走过之后，402 的门自己开了一条缝。电视声跟在你身后，一直跟到楼梯口。"},
        ],
        "safe": {True: "say", False: "ignore"},
    },
    "broadcast": {
        "rule": 10,
        "time": "03:07",
        "title": "地下三层",
        "body": "整栋楼的广播突然响了。电流声之后，是一个很平的女声：\n\n"
                "“夜班保安，请立即前往地下三层。重复，请立即前往地下三层。”\n\n"
                "手册第 3 条说地下三层不存在；第 10 条又说，听到广播就立即前往。两条规则里，今晚只有一条是真的。",
        "choices": [
            {"id": "go", "label": "按广播说的，去地下三层",
             "good": "电梯门在 B3 打开。配电箱上贴着一张旧工牌，照片上的人穿着和你一样的制服。",
             "bad": "电梯在 B3 打开。门外只有一堵水泥墙，墙上用红漆写着你的名字。"},
            {"id": "ignore", "label": "把广播当作假通知，继续值班",
             "good": "广播又重复了两遍，见你没有回应，终于停了。值班室的钟恢复走动。",
             "bad": "你没有去。几分钟后，电梯自己下到了 B3，又自己上来。门打开时，里面多了一个人。"},
            {"id": "ask", "label": "用对讲机问楼下是谁在广播",
             "good": "对讲机里只有电流声。你确认广播线路早已被剪断。",
             "bad": "对讲机里传来那个女声：“你已经在一层了，为什么还问？”"},
        ],
        "safe": {True: "go", False: "ignore"},
    },
    "monitor": {
        "rule": 6,
        "time": "02:00",
        "title": "3 号屏",
        "body": "监控墙上的 3 号屏突然亮了。画面里是 7 楼走廊，一个穿制服的人正背对镜头站着。\n\n"
                "手册第 6 条：凌晨 2:00 到 2:07，不要看监控 3 号画面。",
        "choices": [
            {"id": "cover", "label": "用报纸遮住 3 号屏",
             "good": "报纸后面传来指甲刮玻璃的声音。七分钟后，声音停了。",
             "bad": "你遮住屏幕。报纸下面，那个背影慢慢转过了头。"},
            {"id": "watch", "label": "盯着 3 号屏看清楚",
             "good": "画面里只有一只被风吹动的拖把。",
             "bad": "你看清了。那个人没有脸，制服的胸牌上写着你的名字。"},
            {"id": "off", "label": "关掉所有监控",
             "good": "监控墙黑了。走廊里传来一声很轻的叹息。",
             "bad": "你关掉监控。3 号屏在断电后又亮了一秒，画面里的背影不见了。"},
        ],
        "safe": {True: "cover", False: "watch"},
    },
    "lights": {
        "rule": 8,
        "time": "03:44",
        "title": "声控灯",
        "body": "你走在 5 楼走廊，头顶的声控灯开始闪。一下，两下，三下——不是接触不良的那种闪法。\n\n"
                "手册第 8 条：楼道声控灯连续闪烁时，说明有人经过；不要抬头看灯。",
        "choices": [
            {"id": "walk", "label": "低着头，继续往前走",
             "good": "你走过去了。灯灭之后，身后多了一双脚步声，在楼梯口停住。",
             "bad": "你低着头走，灯光却一直跟着你。你看见自己的影子旁边，多了一个更矮的影子。"},
            {"id": "look", "label": "抬头看灯",
             "good": "灯罩里只有一只飞蛾。",
             "bad": "你抬起头。灯罩上贴着一张脸，正隔着玻璃往下看你。"},
            {"id": "shout", "label": "喊一声“有人吗”",
             "good": "没有人回答。灯不闪了。",
             "bad": "你喊完，走廊尽头传来同样的声音：“有人吗？”"},
        ],
        "safe": {True: "walk", False: "look"},
    },
    "water": {
        "rule": 9,
        "time": "04:20",
        "title": "701 的热水",
        "body": "你提着热水壶上到 7 楼。701 的门关着，门缝里没有光。\n\n"
                "手册第 9 条：每晚给 701 房送一壶热水，放在门口，不要进去。",
        "choices": [
            {"id": "leave", "label": "把水壶放在门口，转身离开",
             "good": "你走出几步，听见门后有人把水壶提了进去。门没有开。",
             "bad": "你放下水壶。门后传来水壶被碰倒的声音，接着是水流到门缝下面。"},
            {"id": "enter", "label": "敲门，把水送进去",
             "good": "门后没有人。你把水壶放在玄关，退了出来。",
             "bad": "门开了。701 里没有家具，只有一圈椅子，围着一台开着的电视。"},
            {"id": "skip", "label": "今晚不送，直接回值班室",
             "good": "你回到值班室。701 的门整晚没有响过。",
             "bad": "你回到值班室，发现桌上多了一只热水壶。壶身还是热的。"},
        ],
        "safe": {True: "leave", False: "skip"},
    },
    "successor": {
        "rule": 11,
        "time": "05:20",
        "title": "提前到的人",
        "body": "楼下传来敲门声。一个穿便服的男人隔着大门喊：“我是来接班的，开门。”\n\n"
                "手册第 11 条：接班的人如果提前到，让他在门外等到 06:00。",
        "choices": [
            {"id": "wait", "label": "隔着门让他等到 06:00",
             "good": "他安静下来。06:00 整，门外的脚步声离开了。",
             "bad": "他答应了。几分钟后，你听见他已经在楼里，正一层一层地往上走。"},
            {"id": "open", "label": "开门让他进来",
             "good": "门外没有人。地上只有一张写着“谢谢”的纸条。",
             "bad": "门开了。男人站在门外，脸被走廊灯照得发白。他没有影子。"},
            {"id": "call", "label": "用对讲机向物业确认",
             "good": "对讲机里只有电流声。门外的人走了。",
             "bad": "对讲机里传来那个男人的声音：“我就在你身后。”"},
        ],
        "safe": {True: "wait", False: "open"},
    },
}

NIGHT_PLANS = {
    1: ["lock", "patrol", "elevator"],
    2: ["phone", "room402", "broadcast"],
    3: ["monitor", "lights", "water"],
    4: ["successor", "broadcast", "elevator"],
}

ENDING_TEXT = {
    "leave": (
        "接班的人",
        "06:00，接班的人推门进来。他看见你还在，愣了一下，然后从包里拿出同一本手册。\n\n"
        "第二天，手册上多了一条：第十四条，不要相信上一班说自己已经下班。",
        "#ff6b81",
    ),
    "burn": (
        "空白协议",
        "你把手册丢进铁桶。火光照亮最后一页，上面没有字。\n\n"
        "你走出大门，身后的广播开始念第一条规则，声音和你一模一样。",
        "#f0b35a",
    ),
}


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
        SAVE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _wrap(text, width=42):
    """给 Text 控件用的轻量换行，避免长句被窗口边缘硬切。"""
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


class NightWatchGame:
    def __init__(self, main_app):
        self.main = main_app
        self.parent = getattr(main_app, "root", None)
        self.win = tk.Toplevel(self.parent)
        if hasattr(main_app, "register_window"):
            self.win = main_app.register_window(self.win)
        self.win.title(f"🕯 {APP_TITLE}")
        self.win.configure(bg="#070b12")
        fit_window(self.win, 1180, 760, min_w=980, min_h=640)
        self.win.resizable(True, True)

        save = _load_save()
        self.stage = save.get("stage", "night")
        self.night = int(save.get("night", 1) or 1)
        self.sanity = max(0, min(3, int(save.get("sanity", 3) or 0)))
        self.correct = int(save.get("correct", 0) or 0)
        self.wrong = int(save.get("wrong", 0) or 0)
        self.logs = list(save.get("logs", []) or [])
        self.ending = save.get("ending")
        self.b3_real = bool(save.get("b3_real", True))
        self.corrupt = set()
        self.incidents = []
        self.clues = []
        self.idx = 0
        self.revealed = set()
        self.suspected = set()
        self.scan_used = False
        self.night_lines = []
        self.resolved = []
        self.current = None
        self._scene_tick = 0
        self._anim_job = None

        self._build_ui()
        self.win.bind("<Destroy>", self._on_destroy, add="+")

        if self.stage == "ended" and self.ending:
            self._show_ending(self.ending, from_load=True)
        elif self.stage == "finale":
            self._show_finale()
        else:
            if self.night < 1 or self.night > 4:
                self.night = 1
            self._begin_night(self.night, restore=True)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        self.win.grid_rowconfigure(1, weight=1)
        self.win.grid_columnconfigure(0, weight=1)

        head = tk.Frame(self.win, bg="#080d17", height=66)
        head.grid(row=0, column=0, sticky="ew")
        head.grid_propagate(False)

        tk.Label(head, text="🕯", font=("Segoe UI Emoji", 20),
                 bg="#080d17", fg="#f0b35a").pack(side=tk.LEFT, padx=(20, 8))
        title_box = tk.Frame(head, bg="#080d17")
        title_box.pack(side=tk.LEFT, pady=10)
        tk.Label(title_box, text=APP_TITLE, font=(UI_FONT, 16, "bold"),
                 bg="#080d17", fg="#eaf2ff").pack(anchor="w")
        tk.Label(title_box, text="NIGHT WATCH PROTOCOL · 规则怪谈 / 叙事解谜",
                 font=(UI_MONO, 8), bg="#080d17", fg="#5b7194").pack(anchor="w")

        right = tk.Frame(head, bg="#080d17")
        right.pack(side=tk.RIGHT, padx=18, pady=10)
        self.night_var = tk.StringVar(value="第 1 夜 / 04")
        self.sanity_var = tk.StringVar(value="♥ ♥ ♥")
        self.time_var = tk.StringVar(value="23:00")
        tk.Label(right, textvariable=self.night_var, font=(UI_MONO, 10, "bold"),
                 bg="#080d17", fg="#8fb8e8").pack(anchor="e")
        self.sanity_lbl = tk.Label(right, textvariable=self.sanity_var,
                                   font=(UI_FONT, 12, "bold"), bg="#080d17", fg="#ff6b81")
        self.sanity_lbl.pack(anchor="e")
        tk.Label(right, textvariable=self.time_var, font=(UI_MONO, 9),
                 bg="#080d17", fg="#5b7194").pack(anchor="e")

        body = tk.Frame(self.win, bg="#070b12")
        body.grid(row=1, column=0, sticky="nsew", padx=14, pady=(10, 6))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, minsize=400)
        body.grid_columnconfigure(1, weight=1, minsize=390)
        body.grid_columnconfigure(2, minsize=300)

        # 左：手册
        left = tk.Frame(body, bg="#0b1220", highlightthickness=1,
                        highlightbackground="#1b2a44")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)
        tk.Label(left, text="守夜手册", font=(UI_FONT, 12, "bold"),
                 bg="#0b1220", fg="#eaf2ff").grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        self.rule_text = tk.Text(
            left, bg="#0b1220", fg="#c8d6ec", insertbackground="#00d4ff",
            relief=tk.FLAT, bd=0, highlightthickness=0, wrap="word",
            font=(UI_FONT, 8), padx=12, pady=8, spacing1=3, spacing3=3,
            cursor="arrow", width=1, height=24,
        )
        self.rule_text.grid(row=1, column=0, sticky="nsew")
        sb = tk.Scrollbar(left, command=self.rule_text.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self.rule_text.configure(yscrollcommand=sb.set)
        tk.Label(left, text="点击任意一条可标记为可疑 · 真假只在夜里有效",
                 font=(UI_FONT, 8), bg="#0b1220", fg="#526986",
                 wraplength=300, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", padx=14, pady=(2, 10))

        # 中：监控画面 + 叙事 + 选项
        center = tk.Frame(body, bg="#070b12")
        center.grid(row=0, column=1, sticky="nsew")
        center.grid_rowconfigure(1, weight=1)
        center.grid_columnconfigure(0, weight=1)
        self.scene = tk.Canvas(center, bg="#060b14", height=150,
                               highlightthickness=1, highlightbackground="#1b2a44")
        self.scene.grid(row=0, column=0, sticky="ew")
        self.scene.bind("<Configure>", lambda e: self._draw_scene())

        self.story = tk.Text(
            center, bg="#080d16", fg="#dbe7ff", insertbackground="#00d4ff",
            relief=tk.FLAT, bd=0, highlightthickness=1, highlightbackground="#16243a",
            wrap="word", font=(UI_FONT, 10), padx=18, pady=14, spacing1=2,
            spacing3=4, height=11, width=1, cursor="arrow",
        )
        self.story.grid(row=1, column=0, sticky="nsew", pady=(10, 8))
        self.story.tag_configure("h", font=(UI_FONT, 15, "bold"), foreground="#eaf2ff")
        self.story.tag_configure("h2", font=(UI_FONT, 10, "bold"), foreground="#f0b35a")
        self.story.tag_configure("body", font=(UI_FONT, 10), foreground="#c8d6ec")
        self.story.tag_configure("dim", font=(UI_FONT, 9), foreground="#6883a8")
        self.story.tag_configure("good", font=(UI_FONT, 10, "bold"), foreground="#72f1b8")
        self.story.tag_configure("danger", font=(UI_FONT, 10, "bold"), foreground="#ff6b81")
        self.story.tag_configure("quote", font=(UI_FONT, 10), foreground="#8fb8e8")

        self.choice_frame = tk.Frame(center, bg="#070b12")
        self.choice_frame.grid(row=2, column=0, sticky="ew")

        # 右：线索与日志
        right_panel = tk.Frame(body, bg="#0b1220", highlightthickness=1,
                               highlightbackground="#1b2a44")
        right_panel.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
        right_panel.grid_rowconfigure(1, weight=2)
        right_panel.grid_rowconfigure(3, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)
        tk.Label(right_panel, text="今晚的线索", font=(UI_FONT, 11, "bold"),
                 bg="#0b1220", fg="#5ad1ff").grid(row=0, column=0, sticky="w", padx=12, pady=(12, 4))
        self.clue_text = tk.Text(
            right_panel, bg="#0b1220", fg="#b8c9e2", relief=tk.FLAT, bd=0,
            highlightthickness=0, wrap="word", font=(UI_FONT, 9), padx=12, pady=4,
            height=15, width=1, cursor="arrow",
        )
        self.clue_text.grid(row=1, column=0, sticky="nsew")
        tk.Label(right_panel, text="交接日志", font=(UI_FONT, 11, "bold"),
                 bg="#0b1220", fg="#f0b35a").grid(row=2, column=0, sticky="w", padx=12, pady=(8, 4))
        self.log_text = tk.Text(
            right_panel, bg="#0b1220", fg="#8fa6c4", relief=tk.FLAT, bd=0,
            highlightthickness=0, wrap="word", font=(UI_FONT, 8), padx=12, pady=4,
            height=7, width=1, cursor="arrow",
        )
        self.log_text.grid(row=3, column=0, sticky="nsew", pady=(0, 8))

        # 底栏
        foot = tk.Frame(self.win, bg="#080d17", height=46)
        foot.grid(row=2, column=0, sticky="ew")
        foot.grid_propagate(False)
        self.notice_var = tk.StringVar(value="理智归零，值班结束。")
        tk.Label(foot, textvariable=self.notice_var, font=(UI_FONT, 9),
                 bg="#080d17", fg="#6883a8", anchor="w").pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=18)

        self.scan_btn = tk.Button(
            foot, text="◉ 核对一条规则（1 次/夜）", command=self._scan,
            bg="#1b2a44", fg="#8fb8e8", activebackground="#24406b",
            activeforeground="#eaf2ff", relief=tk.FLAT, bd=0,
            font=(UI_FONT, 9), cursor="hand2", padx=12, pady=3,
        )
        self.scan_btn.pack(side=tk.RIGHT, padx=4, pady=7)
        tk.Button(foot, text="重新开始", command=self._reset,
                  bg="#0b1220", fg="#8fa6c4", activebackground="#1b2a44",
                  activeforeground="#eaf2ff", relief=tk.FLAT, bd=0,
                  font=(UI_FONT, 9), cursor="hand2", padx=12, pady=3).pack(
            side=tk.RIGHT, padx=4, pady=7)
        tk.Button(foot, text="离开值班室", command=self._close,
                  bg="#0b1220", fg="#ff6b81", activebackground="#3a1420",
                  activeforeground="#ffd6de", relief=tk.FLAT, bd=0,
                  font=(UI_FONT, 9), cursor="hand2", padx=12, pady=3).pack(
            side=tk.RIGHT, padx=4, pady=7)

        self._animate_scene()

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
    # 监控画面
    # ------------------------------------------------------------------
    def _draw_scene(self):
        c = self.scene
        try:
            w, h = max(10, c.winfo_width()), max(10, c.winfo_height())
        except Exception:
            return
        c.delete("all")
        c.create_rectangle(0, 0, w, h, fill="#060b14", outline="")
        # 楼层与窗
        floors = 6
        top, bottom = 16, h - 16
        for f in range(floors):
            y0 = top + (bottom - top) * f / floors
            y1 = top + (bottom - top) * (f + 1) / floors
            c.create_line(18, y1, w - 18, y1, fill="#102039", width=1)
            for col in range(9):
                x0 = 24 + (w - 48) * col / 9
                x1 = x0 + (w - 48) / 9 - 8
                lit = ((f * 11 + col * 7 + self._scene_tick // 2) % 7) in (0, 2)
                colr = "#f0b35a" if lit else "#0b1526"
                if lit and (f * 3 + col) % 5 == 0:
                    colr = "#5ad1ff"
                c.create_rectangle(x0, y0 + 5, x1, y1 - 7,
                                   fill=colr, outline="#0a1220")
        # 电梯井
        ex = w - 72
        c.create_rectangle(ex, top, ex + 38, bottom, fill="#050912", outline="#1b2a44")
        car_y = top + 8 + int((bottom - top - 42) * (0.15 + 0.7 * (0.5 + 0.5 * math.sin(self._scene_tick * 0.35))))
        c.create_rectangle(ex + 5, car_y, ex + 33, car_y + 34,
                           fill="#13233a", outline="#5ad1ff")
        c.create_line(ex + 19, car_y + 4, ex + 19, car_y + 30, fill="#5ad1ff")
        # 走廊尽头的影子
        if self._scene_tick % 9 < 5:
            sx = w // 2 + 30
            sy = bottom - 30
            c.create_oval(sx - 9, sy - 42, sx + 9, sy - 24, fill="#02050a", outline="")
            c.create_polygon(sx - 18, sy, sx - 8, sy - 30, sx + 8, sy - 30,
                             sx + 18, sy, fill="#02050a", outline="")
            c.create_oval(sx - 5, sy - 37, sx - 2, sy - 34, fill="#ff6b81", outline="")
            c.create_oval(sx + 2, sy - 37, sx + 5, sy - 34, fill="#ff6b81", outline="")
        # HUD
        c.create_text(16, 9, anchor="nw", text="CAM 07 · 07F 值班室外",
                      fill="#5ad1ff", font=(UI_MONO, 8))
        c.create_text(w - 16, 9, anchor="ne", text="● REC",
                      fill="#ff6b81", font=(UI_MONO, 8))
        for y in range(6, h, 5):
            c.create_line(0, y, w, y, fill="#0a1424", width=1)
        c.create_rectangle(0, h - 3, w, h, fill="#0a1424", outline="")

    def _animate_scene(self):
        if not self.win.winfo_exists():
            return
        self._scene_tick += 1
        self._draw_scene()
        self._anim_job = self.win.after(850, self._animate_scene)

    # ------------------------------------------------------------------
    # 文本面板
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
                bg=color, fg="#f4f8ff", activebackground=Theme.BG_HOVER,
                activeforeground="#ffffff", relief=tk.FLAT, bd=0,
                font=(UI_FONT, 10), cursor="hand2", anchor="w",
                justify="left", wraplength=500, padx=14, pady=7,
            )
            b.pack(fill=tk.X, pady=3)
            b.bind("<Enter>", lambda e, x=b: x.configure(bg=Theme.BG_HOVER))
            b.bind("<Leave>", lambda e, x=b, c=color: x.configure(bg=c))

    def _render_rules(self):
        self.rule_text.configure(state=tk.NORMAL)
        self.rule_text.delete("1.0", tk.END)
        self.rule_text.insert(tk.END, "12 条规则不是护身符。\n\n",
                              "hint")
        self.rule_text.tag_configure("hint", font=(UI_FONT, 9, "bold"),
                                     foreground="#526986")
        for rid, title, text in RULES:
            if rid in self.revealed:
                is_true = rid not in self.corrupt
                mark = "✓" if is_true else "✕"
                color = "#72f1b8" if is_true else "#ff6b81"
                suffix = "  · 今晚为真" if is_true else "  · 今晚被污染"
            elif rid in self.suspected:
                mark, color, suffix = "?", "#f0b35a", "  · 已标记可疑"
            else:
                mark, color, suffix = " ", "#c8d6ec", ""
            tag = f"r{rid}"
            self.rule_text.tag_configure(tag, foreground=color,
                                         font=(UI_FONT, 8, "bold" if rid in self.revealed else "normal"))
            line = f"{mark} {rid:02d}  {text}{suffix}\n\n"
            self.rule_text.insert(tk.END, line, tag)
            self.rule_text.tag_bind(tag, "<Button-1>",
                                    lambda e, r=rid: self._toggle_suspect(r))
        self.rule_text.configure(state=tk.DISABLED)

    def _toggle_suspect(self, rid):
        if rid in self.revealed:
            return
        if rid in self.suspected:
            self.suspected.discard(rid)
        else:
            self.suspected.add(rid)
        self._render_rules()

    def _render_clues(self):
        self.clue_text.configure(state=tk.NORMAL)
        self.clue_text.delete("1.0", tk.END)
        for c in self.clues:
            source, color = SOURCE_INFO.get(c["source"], ("未知来源", "#b8c9e2"))
            self.clue_text.tag_configure("src_" + c["source"], foreground=color,
                                         font=(UI_FONT, 8, "bold"))
            self.clue_text.insert(tk.END, f"● {source}\n", "src_" + c["source"])
            self.clue_text.insert(tk.END, _wrap(c["text"], 34) + "\n\n", "body")
        self.clue_text.tag_configure("body", foreground="#b8c9e2", font=(UI_FONT, 9))
        if not self.clues:
            self.clue_text.insert(tk.END, "还没有线索。\n", "body")
        self.clue_text.configure(state=tk.DISABLED)

    def _render_logs(self):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        if not self.logs:
            self.log_text.insert(tk.END, "上一班没有留下完整日志。\n"
                                         "只有一张被撕掉一半的排班表。\n")
        else:
            for line in self.logs[-8:]:
                self.log_text.insert(tk.END, "· " + line + "\n")
        self.log_text.configure(state=tk.DISABLED)

    def _update_header(self):
        self.night_var.set(f"第 {min(self.night, 4)} 夜 / 04" if self.stage == "night" else "终局")
        self.sanity_var.set("♥ " * self.sanity + "♡ " * (3 - self.sanity))
        self.sanity_lbl.configure(fg="#ff6b81" if self.sanity <= 1 else "#f0b35a")
        can_scan = self.stage == "night" and self.sanity > 0 and not self.scan_used
        self.scan_btn.configure(state=tk.NORMAL if can_scan else tk.DISABLED,
                                text="◉ 核对一条规则（1 次/夜）" if can_scan else
                                ("本夜已核对" if self.stage == "night" and self.sanity > 0 else "终局"))

    # ------------------------------------------------------------------
    # 夜班生成
    # ------------------------------------------------------------------
    def _roll_corrupt(self, night):
        plan = NIGHT_PLANS.get(night, [])
        relevant = []
        for key in plan:
            rid = INCIDENTS[key]["rule"]
            if rid not in (3, 10):
                relevant.append(rid)
        corrupt = {random.choice((3, 10))}
        for rid in relevant:
            if random.random() < 0.55:
                corrupt.add(rid)
        if relevant and not (corrupt & set(relevant)):
            corrupt.add(random.choice(relevant))
        if relevant and set(relevant) <= corrupt:
            corrupt.discard(random.choice(relevant))
        pool = [i for i in range(1, 13) if i not in corrupt and i not in (3, 10)]
        while len(corrupt) < 3 and pool:
            corrupt.add(pool.pop(random.randrange(len(pool))))
        return corrupt

    def _make_clues(self, plan):
        clues = []
        sources = ["cctv", "tape", "radio"]
        for i, key in enumerate(plan):
            inc = INCIDENTS[key]
            rid = inc["rule"]
            source = sources[i % len(sources)]
            clean = rid not in self.corrupt
            if source == "cctv":
                claimed = clean
            else:
                claimed = clean if random.random() < SOURCE_ACCURACY[source] else not clean
            text = RULE_CLUES.get(rid, {}).get(
                True if claimed else False,
                "这条规则今晚不对劲。我看不清它原来的字。" if not claimed else "这条规则今晚可以信。",
            )
            clues.append({"rule": rid, "source": source, "text": text, "claimed": claimed})
        clues.append({
            "rule": None, "source": "note",
            "text": "值班室门口的地垫下面压着一张烧掉一半的排班表。你的名字在最后一栏，日期是明天。",
            "claimed": True,
        })
        return clues

    def _begin_night(self, night, restore=False):
        self.stage = "night"
        self.night = max(1, min(4, int(night)))
        if not restore:
            self.sanity = min(3, self.sanity + 1)
        self.corrupt = self._roll_corrupt(self.night)
        self.incidents = [INCIDENTS[k] for k in NIGHT_PLANS[self.night]]
        self.clues = self._make_clues(NIGHT_PLANS[self.night])
        self.idx = 0
        self.revealed = set()
        self.suspected = set()
        self.scan_used = False
        self.night_lines = []
        self.resolved = []
        self.current = None
        self._render_rules()
        self._render_clues()
        self._render_logs()
        self._update_header()
        self.notice_var.set("天黑了。先看手册，再看线索。")
        self._show_night_intro()
        self._save_state()

    def _show_night_intro(self):
        parts = [
            (f"第 {self.night} 夜 / 04\n", "h"),
            ("23:00 · 一层值班室\n\n", "dim"),
            ("你接过上一班的钥匙。钥匙圈上多了一把没有标签的铜钥匙，摸起来是温的。\n\n"
             "值班桌上摊着那本手册。十二条规则，字迹各不相同，像是由不同的人补写上去的。\n\n", "body"),
        ]
        if self.logs:
            parts.append(("上一班的日志\n", "h2"))
            for line in self.logs[-4:]:
                parts.append(("· " + line + "\n", "dim"))
            parts.append(("\n", "body"))
        parts.append(("你看不出哪一条规则今晚被动过。\n"
                      "先核对线索，再决定要不要照做。", "quote"))
        self._set_story(parts)
        self._set_choices([("开始巡逻", self._next_incident, "#1b4d6b")])
        self.notice_var.set("提示：右侧线索并不都可信；CCTV 记录通常最稳定。")

    # ------------------------------------------------------------------
    # 事件
    # ------------------------------------------------------------------
    def _next_incident(self):
        if self.idx >= len(self.incidents):
            self._end_night()
            return
        self.current = self.incidents[self.idx]
        self.time_var.set(self.current["time"])
        rid = self.current["rule"]
        title = RULE_BY_ID.get(rid, ("", ""))[0]
        parts = [
            (self.current["title"] + "\n", "h"),
            (f"{self.current['time']} · 相关规则：第 {rid} 条「{title}」\n\n", "dim"),
            (self.current["body"] + "\n", "body"),
        ]
        self._set_story(parts)
        items = []
        for choice in self.current["choices"]:
            items.append((choice["label"], lambda cid=choice["id"]: self._choose(cid), "#132a44"))
        self._set_choices(items)
        self.notice_var.set(f"事件 {self.idx + 1}/{len(self.incidents)} · 选错会损失 1 点理智。")

    def _choose(self, choice_id):
        inc = self.current
        if inc is None:
            return
        choice = next((c for c in inc["choices"] if c["id"] == choice_id), None)
        if choice is None:
            return
        rid = inc["rule"]
        clean = rid not in self.corrupt
        safe = inc["safe"][clean]
        ok = choice_id == safe
        self.revealed.add(rid)
        if rid == 10 or rid == 3:
            self.revealed.update({3, 10})
        if ok:
            self.correct += 1
            result = choice["good"]
            tag = "good"
            if clean:
                verdict = f"第 {rid} 条今晚是真的。你照做了，活了下来。"
            else:
                verdict = f"第 {rid} 条今晚被污染了。你识破了它，没有照做，活了下来。"
            self.night_lines.append(f"{inc['time']}，{choice['label']}。{result}")
        else:
            self.wrong += 1
            self.sanity = max(0, self.sanity - 1)
            result = choice["bad"]
            tag = "danger"
            if clean:
                verdict = f"第 {rid} 条今晚是真的。你没有照做，差点没能回来。"
            else:
                verdict = f"第 {rid} 条今晚被污染了。你照做了，值班室少了一点温度。"
            self.night_lines.append(f"{inc['time']}，{choice['label']}。{result}")
        self.resolved.append({"rule": rid, "ok": ok, "choice": choice_id})
        self._render_rules()
        self._update_header()
        parts = [
            ("你做了选择\n", "h"),
            (f"{inc['time']} · 第 {rid} 条\n\n", "dim"),
            (result + "\n\n", tag),
            (verdict + "\n", "quote"),
        ]
        if self.sanity <= 0:
            parts.append(("\n你的视线开始发黑。值班室的钟停在 03:33。\n", "danger"))
            self._set_story(parts)
            self._set_choices([
                ("从这一夜重来", self._retry_night, "#6b1d2e"),
                ("从头开始", self._reset, "#3a1420"),
            ])
            self.notice_var.set("理智归零。")
        else:
            parts.append((f"\n理智：{self.sanity}/3\n", "dim"))
            self._set_story(parts)
            self._set_choices([("继续", self._after_result, "#1b4d6b")])
            self.notice_var.set("活下来了。继续巡逻。")

    def _after_result(self):
        if self.sanity <= 0:
            return
        self.idx += 1
        if self.idx >= len(self.incidents):
            self._end_night()
        else:
            self._next_incident()

    def _scan(self):
        if self.scan_used or not self.incidents:
            return
        self.scan_used = True
        candidates = [inc["rule"] for inc in self.incidents if inc["rule"] not in self.revealed]
        if not candidates:
            candidates = [i for i in range(1, 13) if i not in self.revealed]
        rid = random.choice(candidates)
        self.revealed.add(rid)
        if rid in (3, 10):
            self.revealed.update({3, 10})
        self._render_rules()
        self._update_header()
        self.notice_var.set(f"核对结果：第 {rid} 条今晚为"
                            f"{'真' if rid not in self.corrupt else '假'}。")
        self._save_state()

    def _end_night(self):
        self.logs.extend(self.night_lines)
        self.logs = self.logs[-12:]
        self.stage = "night"
        self.time_var.set("05:59")
        if self.night == 4:
            self.b3_real = 10 not in self.corrupt
        corrupt_text = "、".join(str(x) for x in sorted(self.corrupt))
        parts = [
            ("05:59\n", "h"),
            (f"第 {self.night} 夜结束。\n\n", "body"),
            ("今晚被污染的规则：第 " + corrupt_text + " 条。\n", "danger"),
            ("它们会在明晚重新抽签——同一本手册，不一定还是同一条规则。\n\n", "dim"),
            ("你在交接日志上写下最后一笔。窗外开始发白。\n", "quote"),
        ]
        self._set_story(parts)
        self._render_logs()
        if self.night >= 4:
            self.stage = "finale"
            self._save_state()
            self._set_choices([("翻到手册最后一页", self._show_finale, "#4a2b6b")])
        else:
            self._save_state()
            self._set_choices([("下班，进入下一夜", self._next_night, "#1b4d6b")])

    def _next_night(self):
        if self.night >= 4:
            self._show_finale()
            return
        self.sanity = min(3, self.sanity + 1)
        self._begin_night(self.night + 1, restore=True)

    def _retry_night(self):
        self.sanity = 3
        self._begin_night(self.night, restore=True)

    # ------------------------------------------------------------------
    # 终局
    # ------------------------------------------------------------------
    def _show_finale(self):
        self.stage = "finale"
        self.time_var.set("05:58")
        self._update_header()
        self._render_rules()
        parts = [
            ("05:58 · 最后一页\n", "h"),
            ("你翻过手册的最后一页。前面十二条规则的墨迹开始变淡，像被水浸过。\n\n", "body"),
            ("第十三条\n", "h2"),
            (RULE_13 + "\n\n", "danger"),
            ("你听见楼下的大门响了一声。接班的人已经到了。\n\n", "body"),
            ("今晚的 B3，是真实存在的吗？你想起广播里的那个声音，也想起规则 3 和 10 互相矛盾的那一页。",
             "quote"),
        ]
        self._set_story(parts)
        self._set_choices([
            ("合上手册，坐在值班室等到 06:00", lambda: self._show_ending("leave"), "#3a1420"),
            ("关掉所有灯，躲进地下三层", lambda: self._show_ending("hide"), "#123a34"),
            ("烧掉手册，从一楼大门离开", lambda: self._show_ending("burn"), "#4a2b6b"),
        ])
        self.notice_var.set("第十三条：别让接班的人发现你还在楼里。")
        self._save_state()

    def _show_ending(self, key, from_load=False):
        if key == "hide":
            if self.b3_real:
                title, text, color = (
                    "守夜人",
                    "你关掉值班室的灯，走下没有标号的楼梯。B3 的门开着，里面有一张空床。\n\n"
                    "广播叫到你的名字时，你第一次没有回答。\n\n"
                    "第二天，值班表上多了一个没有照片的名字。接班人没有发现你还在楼里。",
                    "#72f1b8",
                )
            else:
                title, text, color = (
                    "不存在的楼层",
                    "电梯按钮 B3 是焊死的。你被困在电梯里，直到 06:00 门打开。\n\n"
                    "接班人站在外面。他看见你，笑了：“原来你还在。”",
                    "#ff6b81",
                )
        else:
            title, text, color = ENDING_TEXT.get(
                key, ("值班结束", "天亮了。你不确定自己是否还在值班。", "#8fb8e8"))
        self.stage = "ended"
        self.ending = key
        self.time_var.set("06:00")
        self._update_header()
        self._set_story([
            (title + "\n", "h"),
            ("结局 / " + ("真" if key == "hide" and self.b3_real else "夜班记录") + "\n\n", "dim"),
            (text + "\n\n", "body"),
            (f"本次守夜：判断正确 {self.correct} 次，判断错误 {self.wrong} 次。\n", "quote"),
            ("第十三条不是规则。它是这栋楼留给你的最后一句话。", "dim"),
        ])
        self._set_choices([
            ("再值一夜", self._reset, "#1b4d6b"),
            ("离开值班室", self._close, "#3a1420"),
        ])
        self.notice_var.set("结局已记录。")
        self._save_state()

    def _reset(self):
        if not messagebox.askyesno("重新开始", "清空本次守夜进度，重新从第 1 夜开始？",
                                   parent=self.win):
            return
        try:
            SAVE_PATH.unlink(missing_ok=True)
        except Exception:
            pass
        self.stage = "night"
        self.night = 1
        self.sanity = 3
        self.correct = 0
        self.wrong = 0
        self.logs = []
        self.ending = None
        self.b3_real = True
        self._begin_night(1, restore=True)

    # ------------------------------------------------------------------
    # 存档
    # ------------------------------------------------------------------
    def _save_state(self):
        _save_game({
            "stage": self.stage,
            "night": self.night,
            "sanity": self.sanity,
            "correct": self.correct,
            "wrong": self.wrong,
            "logs": self.logs[-12:],
            "ending": self.ending,
            "b3_real": self.b3_real,
        })


def open_nightwatch(main_app):
    return NightWatchGame(main_app)
