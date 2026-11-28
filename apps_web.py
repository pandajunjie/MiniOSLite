# -*- coding: utf-8 -*-
"""MiniOS 联网相关的两个应用：天气预报 / 任务栏网络状态

合并成一个文件，更新时少下几个文件；两部分分别还是独立的 mixin。
"""
import datetime
import json
import os
import queue
import socket
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
from minios_ui import HoverButton, Theme

# ======================================================================
# 1. 天气预报 WeatherMixin
# ======================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_PATH = os.path.join(BASE_DIR, "weather_cache.json")
CACHE_TTL = 30 * 60          # 30 分钟
DEFAULT_CITY = "北京"

# WMO 天气代码 -> (图标, 中文)
WMO = {
    0: ("☀️", "晴"), 1: ("🌤️", "晴间多云"), 2: ("⛅", "多云"), 3: ("☁️", "阴"),
    45: ("🌫️", "雾"), 48: ("🌫️", "雾凇"),
    51: ("🌦️", "细毛雨"), 53: ("🌦️", "毛雨"), 55: ("🌧️", "大毛雨"),
    56: ("🌧️", "冻毛雨"), 57: ("🌧️", "强冻毛雨"),
    61: ("🌦️", "小雨"), 63: ("🌧️", "中雨"), 65: ("🌧️", "大雨"),
    66: ("🌧️", "冻雨"), 67: ("🌧️", "强冻雨"),
    71: ("🌨️", "小雪"), 73: ("🌨️", "中雪"), 75: ("❄️", "大雪"), 77: ("❄️", "米雪"),
    80: ("🌦️", "阵雨"), 81: ("🌧️", "强阵雨"), 82: ("⛈️", "暴雨"),
    85: ("🌨️", "阵雪"), 86: ("❄️", "强阵雪"),
    95: ("⛈️", "雷阵雨"), 96: ("⛈️", "雷雨冰雹"), 99: ("⛈️", "强雷雨冰雹"),
}


def wmo(code):
    try:
        return WMO.get(int(code), ("🌡️", "未知"))
    except (TypeError, ValueError):
        return ("🌡️", "未知")


def _get_json(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "MiniOS-Weather/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(city):
    """城市名 -> 经纬度。支持中文名。"""
    q = urllib.parse.quote(city.strip())
    data = _get_json(
        "https://geocoding-api.open-meteo.com/v1/search"
        f"?name={q}&count=1&language=zh&format=json")
    results = data.get("results") or []
    if not results:
        raise RuntimeError(f"找不到城市「{city}」，换个写法试试")
    r = results[0]
    region = " ".join(str(x) for x in (r.get("admin1"), r.get("country")) if x)
    return {
        "name": r.get("name") or city,
        "region": region,
        "lat": float(r["latitude"]),
        "lon": float(r["longitude"]),
    }


def fetch_forecast(lat, lon, days=7):
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
        "weather_code,wind_speed_10m"
        f"&daily=weather_code,temperature_2m_max,temperature_2m_min,"
        f"precipitation_probability_max&timezone=auto&forecast_days={days}"
    )
    return _get_json(url, timeout=15)


def load_cache():
    try:
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(data):
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class WeatherMixin:
    """主程序通过继承获得 self.weather()"""

    def weather(self):
        win = self.register_window(tk.Toplevel(self.root))
        win.title("🌤️ 天气预报")
        win.geometry("540x660")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        cache = load_cache()
        city_name = (cache.get("city") or {}).get("name") or DEFAULT_CITY

        # ---------- 头部 ----------
        header = tk.Frame(win, bg=Theme.BG_CARD, height=56)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🌤️ 天气预报", font=("微软雅黑", 16, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=12)
        tk.Label(header, text="数据源 Open-Meteo", font=("微软雅黑", 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=18)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=18, pady=12)

        # ---------- 城市输入 ----------
        row = tk.Frame(body, bg=Theme.BG_MAIN)
        row.pack(fill=tk.X)
        city_var = tk.StringVar(value=city_name)
        entry = tk.Entry(row, textvariable=city_var, font=("微软雅黑", 11),
                         bg=Theme.BG_PANEL, fg=Theme.TEXT,
                         insertbackground=Theme.ACCENT, relief=tk.FLAT, bd=0)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7)
        query_btn = HoverButton(row, text="🌍 查询", color=Theme.BTN_PRIMARY, width=8)
        query_btn.pack(side=tk.LEFT, padx=(8, 0))

        # ---------- 当前天气卡 ----------
        card = tk.Frame(body, bg=Theme.BG_PANEL)
        card.pack(fill=tk.X, pady=(12, 0))
        card_inner = tk.Frame(card, bg=Theme.BG_PANEL)
        card_inner.pack(fill=tk.X, padx=16, pady=14)

        icon_lbl = tk.Label(card_inner, text="🌡️", font=("Segoe UI Emoji", 40),
                            bg=Theme.BG_PANEL, fg=Theme.TEXT)
        icon_lbl.pack(side=tk.LEFT, padx=(0, 14))

        temp_box = tk.Frame(card_inner, bg=Theme.BG_PANEL)
        temp_box.pack(side=tk.LEFT, fill=tk.X, expand=True)
        temp_var = tk.StringVar(value="--°")
        tk.Label(temp_box, textvariable=temp_var, font=("Segoe UI", 30, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.ACCENT, anchor="w").pack(fill=tk.X)
        desc_var = tk.StringVar(value="等待数据")
        tk.Label(temp_box, textvariable=desc_var, font=("微软雅黑", 11),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT, anchor="w").pack(fill=tk.X)
        detail_var = tk.StringVar(value="")
        tk.Label(temp_box, textvariable=detail_var, font=("微软雅黑", 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(4, 0))

        # ---------- 未来几天 ----------
        tk.Label(body, text="未来 7 天", font=("微软雅黑", 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(14, 6))
        days_frame = tk.Frame(body, bg=Theme.BG_PANEL)
        days_frame.pack(fill=tk.BOTH, expand=True)

        status_var = tk.StringVar(value="")
        tk.Label(body, textvariable=status_var, font=("微软雅黑", 8),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(8, 0))

        # ---------- 渲染 ----------
        def render(city, data):
            cur = data.get("current") or {}
            code = cur.get("weather_code")
            emoji, text = wmo(code)
            icon_lbl.config(text=emoji)
            t = cur.get("temperature_2m")
            temp_var.set("--°" if t is None else f"{round(float(t))}°")
            desc_var.set(f"{text}　{city.get('name', '')}")
            bits = []
            if cur.get("apparent_temperature") is not None:
                bits.append(f"体感 {round(float(cur['apparent_temperature']))}°")
            if cur.get("relative_humidity_2m") is not None:
                bits.append(f"湿度 {round(float(cur['relative_humidity_2m']))}%")
            if cur.get("wind_speed_10m") is not None:
                bits.append(f"风 {round(float(cur['wind_speed_10m']))} km/h")
            if city.get("region"):
                bits.append(city["region"])
            detail_var.set("　".join(bits))

            for w in days_frame.winfo_children():
                w.destroy()
            daily = data.get("daily") or {}
            times = daily.get("time") or []
            wk = "一二三四五六日"
            for i, day in enumerate(times):
                try:
                    d = datetime.date.fromisoformat(day)
                    left = f"{'周' + wk[d.weekday()]}  {d.month:02d}-{d.day:02d}"
                except Exception:
                    left = str(day)
                de, dt = wmo((daily.get("weather_code") or [])[i] if i < len(daily.get("weather_code") or []) else None)
                hi = (daily.get("temperature_2m_max") or [None])[i]
                lo = (daily.get("temperature_2m_min") or [None])[i]
                rain = (daily.get("precipitation_probability_max") or [None])[i]
                bg = Theme.BG_CARD if i % 2 else Theme.BG_PANEL
                line = tk.Frame(days_frame, bg=bg)
                line.pack(fill=tk.X)
                tk.Label(line, text=left, font=("Consolas", 10), bg=bg,
                         fg=Theme.TEXT_DIM, width=13, anchor="w").pack(side=tk.LEFT, padx=(12, 4), pady=6)
                tk.Label(line, text=de, font=("Segoe UI Emoji", 13), bg=bg,
                         fg=Theme.TEXT, width=3).pack(side=tk.LEFT)
                tk.Label(line, text=dt, font=("微软雅黑", 10), bg=bg,
                         fg=Theme.TEXT, width=9, anchor="w").pack(side=tk.LEFT)
                temp_txt = "--" if hi is None or lo is None else \
                    f"{round(float(lo))}° / {round(float(hi))}°"
                tk.Label(line, text=temp_txt, font=("Consolas", 10, "bold"), bg=bg,
                         fg=Theme.ACCENT, width=11, anchor="e").pack(side=tk.LEFT)
                rain_txt = "" if rain is None else f"💧{round(float(rain))}%"
                tk.Label(line, text=rain_txt, font=("微软雅黑", 9), bg=bg,
                         fg=Theme.TEXT_DIM, width=7, anchor="e").pack(side=tk.RIGHT, padx=(0, 12))

        # ---------- 加载 ----------
        state = {"busy": False, "result": None}

        def poll():
            try:
                if not win.winfo_exists():
                    return
            except Exception:
                return
            if state["result"]:
                kind, payload = state["result"]
                state["result"] = None
                state["busy"] = False
                query_btn.config(state=tk.NORMAL)
                if kind == "ok":
                    city, data = payload
                    render(city, data)
                    status_var.set(
                        "更新于 " + datetime.datetime.now().strftime("%H:%M") +
                        "　缓存 30 分钟，想立刻刷新就再点一次查询")
                else:
                    status_var.set("✗ " + str(payload))
            win.after(150, poll)

        def load(city, force=False):
            if state["busy"]:
                return
            state["busy"] = True
            query_btn.config(state=tk.DISABLED)
            status_var.set(f"正在查询「{city}」…")

            def work():
                try:
                    c = geocode(city)
                    data = fetch_forecast(c["lat"], c["lon"])
                    save_cache({"city": c, "data": data, "ts": time.time()})
                    state["result"] = ("ok", (c, data))
                except Exception as e:
                    state["result"] = ("err", str(e))

            threading.Thread(target=work, daemon=True).start()

        def on_query(event=None):
            city = city_var.get().strip()
            if not city:
                status_var.set("先输入城市名")
                return
            load(city, force=True)

        query_btn.config(command=on_query)
        entry.bind("<Return>", on_query)

        # 先用缓存顶上，缓存超过 30 分钟或没有就后台拉一次
        if cache.get("data") and cache.get("city"):
            render(cache["city"], cache["data"])
            age = time.time() - float(cache.get("ts") or 0)
            if age < CACHE_TTL:
                status_var.set(
                    "缓存来自 " + datetime.datetime.fromtimestamp(
                        float(cache.get("ts") or 0)).strftime("%m-%d %H:%M") +
                    "，点查询可强制刷新")
                win.after(150, poll)
                return win
            status_var.set("缓存已过期，正在刷新…")
        win.after(150, poll)
        win.after(60, lambda: load(city_name, force=True))

        return win


# ======================================================================
# 2. 任务栏网络状态 NetMixin
# ======================================================================

PROBES = [
    ("DNS 114", "114.114.114.114", 53),
    ("国际 DNS", "1.1.1.1", 53),
    ("GitHub", "github.com", 443),
    ("Open-Meteo", "api.open-meteo.com", 443),
]

STATE_OK = "ok"
STATE_SLOW = "slow"
STATE_DOWN = "down"
STATE_CHECKING = "checking"

STATE_TEXT = {
    STATE_OK: "网络正常",
    STATE_SLOW: "网络较慢",
    STATE_DOWN: "无法联网",
    STATE_CHECKING: "正在检测…",
}
STATE_COLOR = {
    STATE_OK: "#7fd87f",
    STATE_SLOW: "#ffb86c",
    STATE_DOWN: "#ff6b81",
    STATE_CHECKING: "#8fa3b8",
}

# 判定：最快的一条 < 150ms 算正常，< 600ms 算慢，全部超时算断网
FAST_MS = 150
SLOW_MS = 600


def local_ip():
    """拿本机在局域网里的地址：连一个不出流量的外网地址，看系统选了哪块网卡"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 53))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def tcp_ping(host, port, timeout=2.5):
    """返回毫秒延迟，失败返回 None"""
    start = time.perf_counter()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        return int((time.perf_counter() - start) * 1000)
    except Exception:
        return None
    finally:
        try:
            s.close()
        except Exception:
            pass


def probe_all():
    """跑完所有目标，返回一份结果"""
    detail = []
    for name, host, port in PROBES:
        ms = tcp_ping(host, port)
        detail.append({"name": name, "host": host, "ms": ms})

    ok_ms = [d["ms"] for d in detail if d["ms"] is not None]
    if not ok_ms:
        state, best = STATE_DOWN, None
    else:
        best = min(ok_ms)
        state = STATE_OK if best < FAST_MS else (
            STATE_SLOW if best < SLOW_MS else STATE_SLOW)

    return {
        "state": state,
        "best": best,
        "detail": detail,
        "local_ip": local_ip(),
        "ts": time.time(),
    }


class NetMixin:
    NET_INTERVAL = 30          # 秒：自动重测间隔
    NET_POLL_MS = 1200         # 毫秒：UI 轮询队列的节奏

    # ------------------------------------------------------------ 生命周期
    def net_init(self):
        self._net_q = queue.Queue()
        self._net_state = None
        self._net_last_probe = 0.0
        self._net_thread = None
        self._net_history = []      # 最近若干次的最优延迟
        self._net_auto = tk.BooleanVar(value=True)
        self._net_panel = None
        self._net_dock = None
        self._net_dot = None
        self._net_tip = None

    def net_start(self):
        """建好任务栏之后调一次：先测一次，然后按间隔自动重测"""
        if getattr(self, "_net_q", None) is None:
            self.net_init()
        self._net_trigger(force=True)
        self.safe_after(self.NET_POLL_MS, self._net_poll)

    def net_shutdown(self):
        self._net_panel = None
        self._net_dock = None

    # ------------------------------------------------------------ 任务栏图标
    def net_build_dock(self, tray):
        """在任务栏托盘里挂一个网络图标；颜色就是状态"""
        self._net_dock = tk.Label(
            tray, text="🌐", font=("Segoe UI Emoji", 13),
            bg=Theme.TASKBAR, fg=STATE_COLOR[STATE_CHECKING],
            cursor="hand2", padx=6,
        )
        self._net_dock.pack(side=tk.RIGHT, padx=(2, 4))
        self._net_dock.bind("<Button-1>", lambda e: self.net_panel_window())
        self._net_dock.bind("<Enter>", self._net_enter)
        self._net_dock.bind("<Leave>", self._net_leave)
        self._render_dock()

    def _net_enter(self, _=None):
        if self._net_dock is None:
            return
        try:
            self._net_dock.config(bg=Theme.TASKBAR_HOVER)
        except tk.TclError:
            return
        # 悬停直接看延迟，不用点开面板
        txt = "检测中…"
        if self._net_state:
            txt = STATE_TEXT[self._net_state["state"]] + (
                f" · {self._net_state['best']} ms"
                if self._net_state["best"] is not None else "")
        self._net_show_tip(txt)

    def _net_leave(self, _=None):
        try:
            if self._net_dock is not None:
                self._net_dock.config(bg=Theme.TASKBAR)
        except tk.TclError:
            pass
        self._net_hide_tip()

    def _net_show_tip(self, text):
        self._net_hide_tip()
        try:
            self._net_tip = tk.Toplevel(self.root)
            self._net_tip.overrideredirect(True)
            self._net_tip.attributes("-topmost", True)
            tk.Label(self._net_tip, text=text, font=("微软雅黑", 9),
                     bg=Theme.BG_CARD, fg=Theme.TEXT, padx=10, pady=5,
                     bd=1, relief=tk.SOLID).pack()
            x = self._net_dock.winfo_rootx() - 90
            y = self._net_dock.winfo_rooty() - 44
            self._net_tip.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:
            self._net_tip = None

    def _net_hide_tip(self):
        if self._net_tip is not None:
            try:
                self._net_tip.destroy()
            except Exception:
                pass
            self._net_tip = None

    def _render_dock(self):
        if self._net_dock is None:
            return
        state = STATE_CHECKING if not self._net_state else self._net_state["state"]
        try:
            self._net_dock.config(fg=STATE_COLOR[state])
        except tk.TclError:
            pass

    # ------------------------------------------------------------ 探测循环
    def _net_trigger(self, force=False):
        """发起一次探测；已经在测就直接跳过，返回这次有没有真的发出去"""
        if not force and not self._net_auto.get():
            return False
        if self._net_thread is not None and self._net_thread.is_alive():
            return False
        self._net_last_probe = time.time()

        def work():
            try:
                self._net_q.put(probe_all())
            except Exception:
                pass

        self._net_thread = threading.Thread(target=work, daemon=True)
        self._net_thread.start()
        return True

    def _net_poll(self):
        try:
            got = False
            while True:
                try:
                    result = self._net_q.get_nowait()
                except queue.Empty:
                    break
                got = True
                self._net_state = result
                self._net_history.append(result["best"])
                del self._net_history[:-40]
                self._render_dock()
                if self._net_panel is not None:
                    self._net_safe_fill()
            if got and time.time() - self._net_last_probe >= self.NET_INTERVAL:
                self._net_trigger()
            elif not got and time.time() - self._net_last_probe >= self.NET_INTERVAL:
                self._net_trigger()
        except Exception:
            pass
        try:
            if self.root.winfo_exists():
                self.safe_after(self.NET_POLL_MS, self._net_poll)
        except Exception:
            pass

    # ------------------------------------------------------------ 面板
    def net_panel_window(self):
        if self._net_panel is not None:
            try:
                self._net_panel.lift()
                self._net_panel.focus_force()
                self._net_fill_panel()
                return self._net_panel
            except tk.TclError:
                self._net_panel = None

        win = self.register_window(tk.Toplevel())
        win.title("🌐 网络状态")
        win.geometry("500x480")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(True, True)
        win.minsize(460, 480)

        header = tk.Frame(win, bg=Theme.BG_CARD, height=52)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🌐 网络状态", font=("微软雅黑", 14, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=16, pady=12)
        tk.Label(header, text="每 30 秒自动重测", font=("微软雅黑", 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=16)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        self._net_head = tk.Label(body, text="…", font=("微软雅黑", 18, "bold"),
                                  bg=Theme.BG_MAIN, fg=Theme.TEXT, anchor="w")
        self._net_head.pack(fill=tk.X)

        self._net_sub = tk.Label(body, text="", font=("微软雅黑", 9),
                                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w")
        self._net_sub.pack(fill=tk.X, pady=(2, 8))

        self._net_list = tk.Text(body, font=("Consolas", 10), bg=Theme.BG_PANEL,
                                 fg=Theme.TEXT, bd=0, highlightthickness=0,
                                 height=6, padx=8, pady=6, wrap="none")
        self._net_list.pack(fill=tk.X)
        self._net_list.tag_config("ok", foreground=STATE_COLOR[STATE_OK])
        self._net_list.tag_config("slow", foreground=STATE_COLOR[STATE_SLOW])
        self._net_list.tag_config("down", foreground=STATE_COLOR[STATE_DOWN])

        tk.Label(body, text="最近 40 次最优延迟", font=("微软雅黑", 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(
            fill=tk.X, pady=(10, 2))
        self._net_spark = tk.Canvas(body, height=54, bg=Theme.BG_PANEL,
                                    bd=0, highlightthickness=0)
        self._net_spark.pack(fill=tk.X)
        self._net_spark.bind("<Configure>", lambda e: self._net_draw_spark())

        row = tk.Frame(body, bg=Theme.BG_MAIN)
        row.pack(fill=tk.X, pady=(10, 0))
        HoverButton(row, "🔄 重新检测", self._net_manual, Theme.BTN_PRIMARY,
                    width=11).pack(side=tk.LEFT)
        tk.Checkbutton(row, text="自动检测", variable=self._net_auto,
                       bg=Theme.BG_MAIN, fg=Theme.TEXT,
                       activebackground=Theme.BG_MAIN, activeforeground=Theme.TEXT,
                       selectcolor=Theme.BG_PANEL, bd=0,
                       font=("微软雅黑", 9), cursor="hand2").pack(
            side=tk.LEFT, padx=(12, 0))

        self._net_panel = win
        self._net_fill_panel()
        return win

    def _net_manual(self):
        started = self._net_trigger(force=True)
        if started:
            self._net_state = None
            self._render_dock()
        self._net_safe_fill()

    def _net_safe_fill(self):
        """面板可能已经被关掉了，刷新前先确认它还活着"""
        win = self._net_panel
        if win is None:
            return
        try:
            if not win.winfo_exists():
                self._net_panel = None
                return
            self._net_fill_panel()
        except tk.TclError:
            self._net_panel = None

    def _net_fill_panel(self):
        win = self._net_panel
        if win is None:
            return
        st = self._net_state
        if st is None:
            self._net_head.config(text="检测中…", fg=STATE_COLOR[STATE_CHECKING])
            self._net_sub.config(text="正在和几个固定地址握手，最多等 2.5 秒")
            self._net_list.delete("1.0", tk.END)
            self._net_spark.delete("all")
            return

        self._net_head.config(text=STATE_TEXT[st["state"]],
                             fg=STATE_COLOR[st["state"]])
        best = st["best"]
        when = time.strftime("%H:%M:%S", time.localtime(st["ts"]))
        self._net_sub.config(
            text=f"本机地址 {st['local_ip']}　·　最快 {best} ms　·　测于 {when}"
            if best is not None else
            f"本机地址 {st['local_ip']}　·　所有目标都没连上　·　测于 {when}")

        self._net_list.delete("1.0", tk.END)
        for d in st["detail"]:
            if d["ms"] is None:
                self._net_list.insert(tk.END, f"  {d['name']:<12}{d['host']:<24}超时\n", "down")
            else:
                tag = "ok" if d["ms"] < FAST_MS else (
                    "slow" if d["ms"] < SLOW_MS else "down")
                self._net_list.insert(
                    tk.END, f"  {d['name']:<12}{d['host']:<24}{d['ms']} ms\n", tag)

        self._net_draw_spark()

    def _net_draw_spark(self):
        c = self._net_spark
        c.delete("all")
        w = max(c.winfo_width(), 200)
        h = 54
        slots = 40
        data = [v if v is not None else -1 for v in self._net_history][-slots:]
        if not data:
            c.create_text(w // 2, h // 2, text="还没有样本", fill=Theme.TEXT_DIM,
                          font=("微软雅黑", 9))
            return
        c.create_line(0, h - 12, w, h - 12, fill=Theme.BG_HOVER)
        sample_max = max([v for v in data if v > 0] or [200])
        span = max(1, sample_max * 1.2)
        gap = w / slots
        bw = max(2, min(9, gap - 2))
        offset = slots - len(data)
        for i, v in enumerate(data):
            x = (offset + i) * gap + 1
            if v < 0:
                c.create_rectangle(x, h - 12, x + bw, h - 6,
                                   fill=STATE_COLOR[STATE_DOWN], outline="")
                continue
            bar = max(3, (v / span) * (h - 22))
            color = (STATE_COLOR[STATE_OK] if v < FAST_MS
                     else STATE_COLOR[STATE_SLOW] if v < SLOW_MS
                     else STATE_COLOR[STATE_DOWN])
            c.create_rectangle(x, h - 12 - bar, x + bw, h - 12, fill=color, outline="")
        c.create_text(w - 12, 5, text=f"峰值 {sample_max} ms", anchor="ne",
                      fill=Theme.TEXT_DIM, font=("微软雅黑", 8))

    # ------------------------------------------------------------ 系统信息用
    def net_summary(self):
        if not self._net_state:
            return "网络未知"
        st = self._net_state
        return (STATE_TEXT[st["state"]]
                + (f"（{st['best']} ms）" if st["best"] is not None else "")
                + f" {st['local_ip']}")
