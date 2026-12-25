# -*- coding: utf-8 -*-
"""MiniOS 应用模块（apps_basic.py + apps_tools.py + apps_web.py + apps_blockly.py 合并而来）。

原来是分开的多个文件，运行时都要一起用，合并成一个减少文件数；
各段前面保留了原文件名，方便对照。
"""

import os
import re
import ast
import time
import random
import ctypes
import shutil
import datetime
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext, colorchooser, filedialog
from minios_ui import UI_FONT
from minios_ui import Theme, HoverButton, fit_window, draw_round_rect, shade
import math
from tkinter import messagebox, scrolledtext


# ======================================================================
# 来自 apps_basic.py
# ======================================================================
_IS_WIN = os.name == "nt"
_last_cpu = [None, None]          # 上次的 (idle, total) 计数，用来算两次之间的占用


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _cpu_percent():
    """两次 GetSystemTimes 的差值算 CPU 占用；第一次没有基准，返回 None。"""
    if not _IS_WIN:
        return None
    idle, kernel, user = (ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong())
    if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None
    i, t = idle.value, kernel.value + user.value      # kernel 时间已含 idle
    pi, pt = _last_cpu[0], _last_cpu[1]
    _last_cpu[0], _last_cpu[1] = i, t
    if pt is None:
        return None
    di, dt = i - pi, t - pt
    if dt <= 0:
        return None
    return max(0.0, min(100.0, 100.0 * (1.0 - di / dt)))


def _mem_usage():
    if not _IS_WIN:
        return None
    m = _MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    return m.ullTotalPhys, m.ullAvailPhys


def sys_metrics():
    """采一次系统负载：CPU % / 内存 % 与已用总量 / 当前盘剩余空间。"""
    out = {"cpu": None, "mem_pct": 0.0, "mem_used": 0.0, "mem_total": 0.0,
           "disk": "", "disk_free": 0.0, "disk_pct": 0.0}
    out["cpu"] = _cpu_percent()
    mem = _mem_usage()
    if mem:
        total, avail = mem[0], mem[1]
        out["mem_total"] = total / 1024 ** 3
        out["mem_used"] = (total - avail) / 1024 ** 3
        out["mem_pct"] = 100.0 * (total - avail) / total if total else 0.0
    try:
        root_dir = os.path.abspath(os.sep)
        du = shutil.disk_usage(root_dir)
        out["disk"] = os.path.splitdrive(root_dir)[0] or "/"
        out["disk_free"] = du.free / 1024 ** 3
        out["disk_pct"] = 100.0 * du.used / du.total if du.total else 0.0
    except Exception:
        pass
    return out


# ======================================================================
# 计算器：安全表达式求值（AST 白名单，不执行任意代码）
# ======================================================================
_CALC_FUNCS = ("sin", "cos", "tan", "asin", "acos", "atan",
               "ln", "log", "sqrt", "fact")


def _calc_factorial(n):
    try:
        n = float(n)
    except Exception:
        raise ValueError("阶乘需要数字")
    if math.isnan(n) or math.isinf(n):
        raise ValueError("阶乘需要数字")
    if abs(n - round(n)) > 1e-9:
        raise ValueError("阶乘只支持整数")
    k = int(round(n))
    if k < 0:
        raise ValueError("负数没有阶乘")
    if k > 170:
        raise ValueError("阶乘太大")
    return math.factorial(k)


def _calc_eval_node(node, degrees=True):
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("只支持数字")
        return node.value
    if isinstance(node, ast.Name):
        if node.id == "pi":
            return math.pi
        if node.id == "e":
            return math.e
        raise ValueError("未知名称")
    if isinstance(node, ast.UnaryOp):
        val = _calc_eval_node(node.operand, degrees)
        if isinstance(node.op, ast.USub):
            return -val
        if isinstance(node.op, ast.UAdd):
            return +val
        raise ValueError("不支持的单目运算")
    if isinstance(node, ast.BinOp):
        a = _calc_eval_node(node.left, degrees)
        b = _calc_eval_node(node.right, degrees)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            if b == 0:
                raise ZeroDivisionError("不能除以零")
            return a / b
        if isinstance(node.op, ast.Mod):
            if b == 0:
                raise ZeroDivisionError("不能除以零")
            return a % b
        if isinstance(node.op, ast.Pow):
            if abs(b) > 1000:
                raise ValueError("指数太大")
            if isinstance(a, int) and isinstance(b, int) and b >= 0:
                return a ** b
            try:
                return math.pow(a, b)
            except (OverflowError, ValueError):
                raise ValueError("超出计算范围")
        raise ValueError("不支持的运算")
    if isinstance(node, ast.Call):
        if (not isinstance(node.func, ast.Name) or node.func.id not in _CALC_FUNCS
                or len(node.args) != 1 or node.keywords):
            raise ValueError("不支持的函数")
        name = node.func.id
        arg = _calc_eval_node(node.args[0], degrees)
        try:
            if name == "sin":
                return math.sin(math.radians(arg)) if degrees else math.sin(arg)
            if name == "cos":
                return math.cos(math.radians(arg)) if degrees else math.cos(arg)
            if name == "tan":
                return math.tan(math.radians(arg)) if degrees else math.tan(arg)
            if name == "asin":
                r = math.asin(arg)
                return math.degrees(r) if degrees else r
            if name == "acos":
                r = math.acos(arg)
                return math.degrees(r) if degrees else r
            if name == "atan":
                r = math.atan(arg)
                return math.degrees(r) if degrees else r
            if name == "ln":
                if arg <= 0:
                    raise ValueError("对数的真数必须大于 0")
                return math.log(arg)
            if name == "log":
                if arg <= 0:
                    raise ValueError("对数的真数必须大于 0")
                return math.log10(arg)
            if name == "sqrt":
                if arg < 0:
                    raise ValueError("负数不能开平方")
                return math.sqrt(arg)
            if name == "fact":
                return _calc_factorial(arg)
        except ZeroDivisionError:
            raise
        except ValueError:
            raise
        except Exception:
            raise ValueError("函数计算出错")
    raise ValueError("不支持的表达式")


def calc_safe_eval(expr, degrees=True):
    """计算器表达式求值：数字 / 四则 / 乘方 / 括号 / 后缀百分号 / 白名单函数。"""
    s = str(expr or "").strip()
    if not s:
        raise ValueError("空表达式")
    if len(s) > 160:
        raise ValueError("表达式太长")
    s = (s.replace("×", "*").replace("÷", "/").replace("−", "-")
          .replace("π", "pi").replace("√", "sqrt"))
    # 乘方：界面显示 ^，内部允许 **；避免把已经写好的 ** 再替一次
    s = s.replace("^", "**")
    try:
        opens, closes = s.count("("), s.count(")")
    except Exception:
        raise ValueError("括号错误")
    if closes > opens:
        raise ValueError("括号不匹配")
    s += ")" * (opens - closes)            # 没闭合的括号自动补齐
    s = s.replace("%", "/100")             # 后缀百分号 = 除以 100
    if not re.fullmatch(r"[0-9a-zA-Z_+\-*/().\s]+", s):
        raise ValueError("包含不支持的字符")
    try:
        tree = ast.parse(s, mode="eval")
    except SyntaxError:
        raise ValueError("表达式不完整")
    value = _calc_eval_node(tree.body, bool(degrees))
    if isinstance(value, complex):
        raise ValueError("结果不是实数")
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        raise ValueError("结果无效")
    return value


def calc_format(value):
    """把计算结果格式化成适合显示的一行文字。"""
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, int):
        if abs(value) < 10 ** 15:
            return str(value)
        return format(value, ".8e")
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ValueError("结果无效")
        if abs(value) < 1e-12:
            return "0"
        if abs(value) >= 1e15:
            return format(value, ".8e")
        if abs(value - round(value)) < 1e-10:
            return str(int(round(value)))
        return format(value, ".10g")
    return str(value)


def calc_pretty(expr):
    """内部表达式 -> 界面显示（× ÷ ^ √）。"""
    s = str(expr or "")
    s = s.replace("sqrt(", "√(")
    s = s.replace("**", "^").replace("*", "×").replace("/", "÷")
    return s


_CALC_HISTORY = []          # 计算器会话内历史：(显示表达式, 结果字符串)


# ======================================================================
# 贪吃蛇：最高分存取（纯文本，坏了就当 0）
# ======================================================================
SNAKE_BEST_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "data", "snake_best.txt")


def _snake_load_best():
    try:
        with open(SNAKE_BEST_FILE, "r", encoding="utf-8") as f:
            return max(0, int(str(f.read()).strip() or "0"))
    except Exception:
        return 0


def _snake_save_best(score):
    try:
        os.makedirs(os.path.dirname(SNAKE_BEST_FILE), exist_ok=True)
        with open(SNAKE_BEST_FILE, "w", encoding="utf-8") as f:
            f.write(str(int(score)))
        return True
    except Exception:
        return False


class AppMixin:
    def notepad(self):
        win = self.register_window(tk.Toplevel())
        win.title("记事本")
        win.geometry("620x500")
        win.configure(bg=Theme.BG_MAIN)
        win._modified = False

        text = scrolledtext.ScrolledText(win, font=(UI_FONT, 11),
                                          bg=Theme.BG_PANEL, fg=Theme.TEXT,
                                          insertbackground=Theme.ACCENT,
                                          relief=tk.FLAT, bd=0,
                                          padx=10, pady=10)

        def on_modify(event=None): win._modified = True
        text.bind("<<Modified>>", on_modify)
        text.edit_modified(False)

        cur_file = tk.StringVar(value="未命名文档")
        title_var = tk.StringVar(value="未命名文档")

        def save():
            fn = cur_file.get()
            if fn == "未命名文档":
                fn = simpledialog.askstring("保存文件", "文件名", parent=win)
                if not fn: return
                if not fn.endswith(".txt"): fn += ".txt"
                cur_file.set(fn)
            try:
                with open(os.path.join(self.DISK_PATH, fn), "w", encoding="utf-8") as f:
                    f.write(text.get("1.0", tk.END))
                win._modified = False
                title_var.set(fn)
                messagebox.showinfo("成功", "文件已保存", parent=win)
            except Exception as e:
                messagebox.showerror("错误", str(e), parent=win)

        def open_doc():
            try: flist = os.listdir(self.DISK_PATH)
            except Exception: flist = []
            if not flist:
                messagebox.showinfo("提示", "暂无文件", parent=win)
                return
            sel = simpledialog.askstring("打开文件", "现有文件：\n" + "\n".join(flist) + "\n\n输入文件名", parent=win)
            if sel and sel in flist:
                try:
                    cur_file.set(sel)
                    title_var.set(sel)
                    with open(os.path.join(self.DISK_PATH, sel), "r", encoding="utf-8") as f:
                        text.delete("1.0", tk.END)
                        text.insert(tk.END, f.read())
                    win._modified = False
                except Exception as e:
                    messagebox.showerror("错误", str(e), parent=win)

        bar = tk.Frame(win, bg=Theme.BG_MAIN)
        # 先占住底栏，再把文本框铺满剩余空间；否则文本框请求尺寸太大时会把底栏挤没
        bar.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(0, 10))
        HoverButton(bar, "📂 打开", open_doc, Theme.BTN_PRIMARY).pack(side=tk.LEFT, padx=3)
        HoverButton(bar, "💾 保存", save, Theme.BTN_SUCCESS).pack(side=tk.LEFT, padx=3)
        tk.Label(bar, textvariable=title_var, bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, font=(UI_FONT, 9)).pack(side=tk.RIGHT, padx=10)
        text.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 5))

        def on_close():
            if win._modified:
                r = messagebox.askyesnocancel("提示", "内容未保存，是否保存？", parent=win)
                if r is None: return
                if r:
                    save()
                    if win._modified: return
            self._open_windows.discard(win)
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", on_close)

    def calculator(self):
        win = self.register_window(tk.Toplevel())
        win.title("🔢 计算器")
        win.geometry("640x640")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        expr_var = tk.StringVar(value="")
        preview_var = tk.StringVar(value="")
        mem_var = tk.StringVar(value="")
        status_var = tk.StringVar(value="就绪 · 支持键盘输入")
        state = {"expr": "", "showing_result": False, "degrees": True,
                 "memory": 0.0, "has_memory": False}
        history = _CALC_HISTORY
        _FUNCS = ("sin(", "cos(", "tan(", "ln(", "log(", "sqrt(", "fact(")

        # ---------------- 逻辑 ----------------
        def update_mem_indicator():
            mem_var.set("M" if state["has_memory"] else "")

        def update_display():
            e = state["expr"]
            if state["showing_result"]:
                expr_var.set(e or "0")
            else:
                shown = calc_pretty(e)
                if len(shown) > 28:
                    shown = "…" + shown[-27:]
                expr_var.set(shown or "0")
            if not state["showing_result"] and e.strip():
                tail = e.rstrip()[-1:]
                if tail in "+-*/^(.":
                    preview_var.set("")
                    return
                try:
                    preview_var.set("= " + calc_format(calc_safe_eval(e, state["degrees"])))
                except ZeroDivisionError:
                    preview_var.set("⚠ 不能除以零")
                except Exception:
                    preview_var.set("")
            else:
                preview_var.set("")

        def smart_append(token, number=False, keep_showing=False):
            """把 token 接在表达式后面；数字/常量/函数紧跟在数字或右括号后自动补 ×。"""
            e = state["expr"]
            starts_value = (number or token[:1].isdigit() or token[:1] in ".("
                            or token.startswith(_FUNCS))
            if e and starts_value:
                last = e[-1]
                # 只有「右括号 / 常量 / 左括号或函数」紧跟在值后面才补乘号；
                # 两个数字、数字和小数点必须直接拼接（否则 30 会变成 3×0）
                group_start = token.startswith(_FUNCS) or token.startswith("(") or number
                if (last == ")" or e.endswith("pi") or last == "e"
                        or (group_start and (last.isdigit() or last == "."))):
                    e += "*"
            state["expr"] = e + token
            if not keep_showing:
                state["showing_result"] = False
            update_display()

        def insert(token, number=False):
            if state["showing_result"]:
                state["showing_result"] = False
                starts_value = (number or token[:1].isdigit() or token[:1] in ".("
                                or token.startswith(_FUNCS))
                if starts_value:
                    state["expr"] = ""          # 结果后面接数字：开始新算式
            smart_append(token, number=number)

        def clear():
            state["expr"] = ""
            state["showing_result"] = False
            status_var.set("已清空")
            update_display()

        def backspace():
            if state["showing_result"]:
                clear()
                return
            e = state["expr"]
            for tok in ("sin(", "cos(", "tan(", "sqrt(", "ln(", "log(", "fact(", "**"):
                if e.endswith(tok):
                    e = e[:-len(tok)]
                    break
            else:
                e = e[:-1]
            state["expr"] = e
            update_display()

        def negate():
            e = state["expr"].strip()
            if not e:
                return
            state["showing_result"] = False
            if e.startswith("-(") and e.endswith(")"):
                inner = e[2:-1]
                if inner.count("(") == inner.count(")"):
                    state["expr"] = inner
                else:
                    state["expr"] = f"-({e})"
            else:
                state["expr"] = f"-({e})"
            update_display()

        def wrap_unary(kind):
            e = state["expr"].strip()
            if not e:
                status_var.set("请先输入数字")
                return
            state["showing_result"] = False
            if kind == "sq":
                state["expr"] = f"({e})**2"
            elif kind == "inv":
                state["expr"] = f"1/({e})"
            elif kind == "fact":
                state["expr"] = f"fact({e})"
            update_display()

        def equals():
            if state["showing_result"]:
                return
            e = state["expr"].strip()
            if not e:
                status_var.set("请先输入算式")
                return
            try:
                result = calc_format(calc_safe_eval(e, state["degrees"]))
            except ZeroDivisionError:
                preview_var.set("⚠ 不能除以零")
                status_var.set("不能除以零")
                return
            except Exception:
                preview_var.set("⚠ 表达式错误")
                status_var.set("表达式有误，请检查")
                return
            history.append((calc_pretty(e), result))
            if len(history) > 60:
                del history[:-60]
            hist_render()
            state["expr"] = result
            state["showing_result"] = True
            expr_var.set(result)
            preview_var.set("")
            status_var.set("计算完成 · 可继续输入运算符")

        def current_value():
            e = state["expr"].strip()
            if not e:
                return None
            return calc_safe_eval(e, state["degrees"])

        def mem_store():
            try:
                v = current_value()
            except Exception:
                status_var.set("当前没有可存储的结果")
                return
            if v is None:
                status_var.set("当前没有可存储的结果")
                return
            state["memory"] = v
            state["has_memory"] = True
            update_mem_indicator()
            status_var.set("已存入内存 M = " + calc_format(v))

        def mem_change(sign):
            try:
                v = current_value()
            except Exception:
                status_var.set("当前没有可用的结果")
                return
            if v is None:
                status_var.set("当前没有可用的结果")
                return
            base = state["memory"] if state["has_memory"] else 0
            state["memory"] = base + sign * v
            state["has_memory"] = True
            update_mem_indicator()
            status_var.set("内存 M = " + calc_format(state["memory"]))

        def mem_recall():
            if not state["has_memory"]:
                status_var.set("内存为空")
                return
            insert(calc_format(state["memory"]), number=True)
            status_var.set("已读取内存 M")

        def mem_clear():
            state["memory"] = 0.0
            state["has_memory"] = False
            update_mem_indicator()
            status_var.set("内存已清空")

        def copy_result():
            if not state["expr"]:
                status_var.set("没有可复制的内容")
                return
            if state["showing_result"]:
                text = state["expr"]
            else:
                try:
                    text = calc_format(calc_safe_eval(state["expr"], state["degrees"]))
                except Exception:
                    text = calc_pretty(state["expr"])
            try:
                win.clipboard_clear()
                win.clipboard_append(text)
                status_var.set("已复制：" + text)
            except Exception:
                status_var.set("复制失败")

        def toggle_deg():
            state["degrees"] = not state["degrees"]
            deg_btn.config(text="DEG" if state["degrees"] else "RAD")
            status_var.set("角度模式：度数 DEG" if state["degrees"] else "角度模式：弧度 RAD")
            update_display()

        def hist_render():
            try:
                hist_list.delete(0, tk.END)
                if not history:
                    hist_list.insert(tk.END, "暂无记录")
                    hist_list.itemconfig(0, fg=Theme.TEXT_DIM)
                    return
                for ed, res in history:
                    line = f"{ed} = {res}"
                    if len(line) > 30:
                        line = line[:29] + "…"
                    hist_list.insert(tk.END, line)
                hist_list.see(tk.END)
            except Exception:
                pass

        def hist_use(event=None):
            sel = hist_list.curselection()
            if not sel or not history:
                return
            idx = sel[0]
            if idx < 0 or idx >= len(history):
                return
            res = history[idx][1]
            if state["showing_result"] or not state["expr"].strip():
                state["showing_result"] = False
                state["expr"] = res
                update_display()
            else:
                insert(res, number=True)
            status_var.set("已载入历史结果：" + res)

        def clear_history():
            history.clear()
            hist_render()
            status_var.set("历史记录已清空")

        # ---------------- 界面 ----------------
        head = tk.Frame(win, bg=Theme.BG_PANEL, height=52)
        head.pack(fill=tk.X)
        head.pack_propagate(False)
        tk.Label(head, text="🔢 计算器", font=(UI_FONT, 16, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT).pack(side=tk.LEFT, padx=(16, 10))
        tk.Label(head, text="标准 · 科学函数 · 内存 · 历史记录", font=(UI_FONT, 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        deg_btn = HoverButton(head, "DEG", toggle_deg, Theme.BTN_PRIMARY,
                              font=(UI_FONT, 9, "bold"), padx=10, pady=5, shadow=False)
        deg_btn.pack(side=tk.RIGHT, padx=14, pady=10)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=(10, 8))
        left = tk.Frame(body, bg=Theme.BG_MAIN)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        right = tk.Frame(body, bg=Theme.BG_PANEL, width=188,
                         highlightthickness=1, highlightbackground=Theme.BORDER)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))
        right.pack_propagate(False)

        disp = tk.Frame(left, bg=Theme.BG_PANEL, highlightthickness=1,
                        highlightbackground=Theme.BORDER)
        disp.pack(fill=tk.X)
        top_row = tk.Frame(disp, bg=Theme.BG_PANEL)
        top_row.pack(fill=tk.X, padx=10, pady=(7, 0))
        tk.Label(top_row, textvariable=mem_var, font=(UI_FONT, 10, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.GOLD, width=2, anchor="w").pack(side=tk.LEFT)
        HoverButton(top_row, "📋 复制", copy_result, Theme.BG_HOVER,
                    font=(UI_FONT, 8), padx=8, pady=3, shadow=False).pack(side=tk.RIGHT)
        tk.Label(disp, textvariable=expr_var, font=("Consolas", 24, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT, anchor="e").pack(
            fill=tk.X, padx=14, pady=(0, 0))
        tk.Label(disp, textvariable=preview_var, font=(UI_FONT, 11),
                 bg=Theme.BG_PANEL, fg=Theme.ACCENT, anchor="e").pack(
            fill=tk.X, padx=14, pady=(1, 2))

        mem_row = tk.Frame(disp, bg=Theme.BG_PANEL)
        mem_row.pack(fill=tk.X, padx=8, pady=(2, 8))
        for i in range(5):
            mem_row.grid_columnconfigure(i, weight=1, uniform="mem")
        mem_keys = [("MC", mem_clear), ("MR", mem_recall), ("M+", lambda: mem_change(1)),
                    ("M−", lambda: mem_change(-1)), ("MS", mem_store)]
        for i, (txt, cmd) in enumerate(mem_keys):
            HoverButton(mem_row, txt, cmd, Theme.BG_HOVER, font=(UI_FONT, 9),
                        padx=5, pady=4, shadow=False).grid(
                row=0, column=i, sticky="ew", padx=2)

        sci = tk.Frame(left, bg=Theme.BG_MAIN)
        sci.pack(fill=tk.X, pady=(8, 4))
        for c in range(5):
            sci.grid_columnconfigure(c, weight=1, uniform="sci")
        sci_keys = [
            ("sin", lambda: insert("sin(")), ("cos", lambda: insert("cos(")),
            ("tan", lambda: insert("tan(")), ("ln", lambda: insert("ln(")),
            ("log", lambda: insert("log(")),
            ("√", lambda: insert("sqrt(")), ("x²", lambda: wrap_unary("sq")),
            ("xʸ", lambda: insert("**")), ("1/x", lambda: wrap_unary("inv")),
            ("n!", lambda: wrap_unary("fact")),
        ]
        for idx, (txt, cmd) in enumerate(sci_keys):
            HoverButton(sci, txt, cmd, Theme.BTN_PURPLE, font=(UI_FONT, 10, "bold"),
                        padx=4, pady=8).grid(row=idx // 5, column=idx % 5,
                                             sticky="nsew", padx=2, pady=2)

        pad = tk.Frame(left, bg=Theme.BG_MAIN)
        pad.pack(fill=tk.BOTH, expand=True)
        for c in range(4):
            pad.grid_columnconfigure(c, weight=1, uniform="calccol")
        for r in range(6):
            pad.grid_rowconfigure(r, weight=1, uniform="calcrow")
        palette = {"num": Theme.BTN_DEFAULT, "op": Theme.BTN_WARNING,
                   "util": Theme.BG_HOVER, "danger": Theme.BTN_DANGER,
                   "eq": Theme.BTN_SUCCESS}
        keys = [
            ("AC", clear, "danger"), ("⌫", backspace, "util"),
            ("(", lambda: insert("("), "util"), (")", lambda: insert(")"), "util"),
            ("7", lambda: insert("7"), "num"), ("8", lambda: insert("8"), "num"),
            ("9", lambda: insert("9"), "num"), ("÷", lambda: insert("/"), "op"),
            ("4", lambda: insert("4"), "num"), ("5", lambda: insert("5"), "num"),
            ("6", lambda: insert("6"), "num"), ("×", lambda: insert("*"), "op"),
            ("1", lambda: insert("1"), "num"), ("2", lambda: insert("2"), "num"),
            ("3", lambda: insert("3"), "num"), ("−", lambda: insert("-"), "op"),
            ("±", negate, "util"), ("0", lambda: insert("0"), "num"),
            (".", lambda: insert("."), "num"), ("+", lambda: insert("+"), "op"),
            ("%", lambda: insert("%"), "op"), ("π", lambda: insert("pi", number=True), "util"),
            ("e", lambda: insert("e", number=True), "util"), ("=", equals, "eq"),
        ]
        for idx, (txt, cmd, kind) in enumerate(keys):
            btn = HoverButton(pad, txt, cmd, palette[kind],
                              font=(UI_FONT, 12, "bold"), padx=6, pady=8)
            btn.grid(row=idx // 4, column=idx % 4, sticky="nsew", padx=2, pady=2)

        tk.Label(left, textvariable=status_var, font=(UI_FONT, 9), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(4, 0))

        hist_head = tk.Frame(right, bg=Theme.BG_PANEL)
        hist_head.pack(fill=tk.X, padx=10, pady=(8, 4))
        tk.Label(hist_head, text="🕘 历史记录", font=(UI_FONT, 10, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT).pack(side=tk.LEFT)
        HoverButton(hist_head, "清空", clear_history, Theme.BTN_DANGER,
                    font=(UI_FONT, 8), padx=8, pady=3, shadow=False).pack(side=tk.RIGHT)
        tk.Label(right, text="点一条记录可复用它的结果", font=(UI_FONT, 8),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(anchor="w", padx=10)
        hist_list = tk.Listbox(right, bg=Theme.BG_PANEL, fg=Theme.TEXT,
                               selectbackground=Theme.BG_CARD, selectforeground=Theme.TEXT,
                               highlightthickness=0, bd=0, relief=tk.FLAT,
                               activestyle="none", font=(UI_FONT, 9),
                               exportselection=False, width=22)
        hist_list.pack(fill=tk.BOTH, expand=True, padx=(8, 4), pady=(4, 8))
        hist_list.bind("<<ListboxSelect>>", hist_use)
        hist_list.bind("<MouseWheel>",
                       lambda e: (hist_list.yview_scroll(int(-e.delta / 120), "units"), "break")[1])

        def on_key(event):
            k, ch = event.keysym, event.char
            if k in ("Return", "KP_Enter") or ch == "=":
                equals(); return "break"
            if k == "BackSpace":
                backspace(); return "break"
            if k in ("Escape", "Delete"):
                clear(); return "break"
            if ch and ch in "0123456789.":
                insert(ch); return "break"
            if ch and ch in "+-*/()%":
                insert(ch); return "break"
            if ch == "^":
                insert("**"); return "break"
            if ch in ("p", "P"):
                insert("pi", number=True); return "break"
            if ch in ("e", "E"):
                insert("e", number=True); return "break"
            kp = {"KP_Add": "+", "KP_Subtract": "-", "KP_Multiply": "*",
                  "KP_Divide": "/", "KP_Decimal": "."}
            if k in kp:
                insert(kp[k]); return "break"
            return None

        win.bind("<KeyPress>", on_key)
        hist_render()
        update_mem_indicator()
        update_display()
        try:
            win.after(80, win.focus_force)
        except Exception:
            pass

    def timer_tool(self):
        win = self.register_window(tk.Toplevel())
        win.title("⏱ 计时器")
        win.geometry("560x550")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        closed = {"v": False}
        active_tab = {"name": "countdown"}

        # -------- 倒计时状态 --------
        cd = {"mode": "idle", "total": 60.0, "remaining": 60.0,
              "end_at": 0.0, "task": None}
        h_var = tk.StringVar(value="0")
        m_var = tk.StringVar(value="1")
        s_var = tk.StringVar(value="0")
        cd_msg_var = tk.StringVar(value="")
        mute_var = tk.BooleanVar(value=True)
        # -------- 秒表状态 --------
        sw = {"running": False, "elapsed": 0.0, "start_at": 0.0,
              "task": None, "laps": []}
        sw_time_var = tk.StringVar(value="00:00.00")
        sw_sub_var = tk.StringVar(value="准备开始")

        # ---------------- 通用工具 ----------------
        def fmt_cd(sec):
            sec = max(0, int(math.ceil(float(sec) - 1e-9)))
            h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
            return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

        def fmt_sw(sec):
            cs = int(max(0.0, float(sec)) * 100)
            h, cs = divmod(cs, 360000)
            m, cs = divmod(cs, 6000)
            s, c = divmod(cs, 100)
            return f"{h}:{m:02d}:{s:02d}.{c:02d}" if h else f"{m:02d}:{s:02d}.{c:02d}"

        def play_alert():
            try:
                if mute_var.get():
                    return
            except Exception:
                pass
            def beep():
                try:
                    import winsound
                    for _ in range(2):
                        winsound.Beep(880, 180)
                        winsound.Beep(660, 180)
                except Exception:
                    try:
                        win.bell()
                    except Exception:
                        pass
            try:
                threading.Thread(target=beep, daemon=True).start()
            except Exception:
                pass

        # ---------------- 倒计时逻辑 ----------------
        def draw_cd_ring(frac, text, sub, color=None):
            color = color or Theme.ACCENT
            cd_ring.delete("all")
            cd_ring.create_oval(20, 20, 260, 260, outline=shade(Theme.BG_PANEL, 26), width=14)
            frac = max(0.0, min(1.0, float(frac)))
            if frac > 0.0005:
                cd_ring.create_arc(20, 20, 260, 260, start=90,
                                   extent=-359.999 * frac, style=tk.ARC,
                                   outline=color, width=14)
            fsize = 34 if len(str(text)) <= 7 else 28
            cd_ring.create_text(140, 122, text=text, fill=Theme.TEXT,
                                font=("Consolas", fsize, "bold"))
            cd_ring.create_text(140, 166, text=sub, fill=Theme.TEXT_DIM,
                                font=(UI_FONT, 10))

        def read_inputs():
            total = 0
            for var in (h_var, m_var, s_var):
                t = var.get().strip()
                if t == "":
                    t = "0"
                if not t.isdigit():
                    raise ValueError("只能输入非负整数")
                total = total * 60 + int(t)
            return total

        def refresh_cd_preview():
            try:
                total = read_inputs()
            except ValueError:
                draw_cd_ring(0, "00:00", "请输入数字", Theme.BTN_DANGER)
                cd_msg_var.set("只能输入非负整数")
                return
            if total <= 0:
                draw_cd_ring(0, "00:00", "准备开始")
                cd_msg_var.set("请输入大于 0 的时间")
                return
            cd["total"] = float(total)
            cd["remaining"] = float(total)
            draw_cd_ring(1.0, fmt_cd(total), "准备开始")
            cd_msg_var.set("")

        def cancel_cd_task():
            if cd["task"] is not None:
                try:
                    win.after_cancel(cd["task"])
                except Exception:
                    pass
                cd["task"] = None

        def set_cd_button():
            mode = cd["mode"]
            text = {"running": "⏸ 暂停", "paused": "▶ 继续",
                    "done": "🔄 再来一次"}.get(mode, "▶ 开始")
            try:
                cd_btn.config(text=text)
            except Exception:
                pass

        def set_entries_enabled(enabled):
            for e in entries:
                try:
                    e.config(state=tk.NORMAL if enabled else tk.DISABLED)
                except Exception:
                    pass

        def cd_finish():
            cancel_cd_task()
            cd["mode"] = "done"
            cd["remaining"] = 0.0
            set_cd_button()
            set_entries_enabled(True)
            draw_cd_ring(0, "00:00", "⏰ 时间到！", Theme.ACCENT2)
            cd_msg_var.set("倒计时结束")
            play_alert()
            try:
                win.lift()
            except Exception:
                pass
            def notify():
                if closed["v"]:
                    return
                try:
                    messagebox.showinfo("倒计时结束", "时间到了！", parent=win)
                except Exception:
                    pass
            win.after(140, notify)

        def cd_tick():
            if closed["v"] or cd["mode"] != "running":
                return
            cd["task"] = None
            left = cd["end_at"] - time.monotonic()
            if left <= 0:
                cd_finish()
                return
            cd["remaining"] = left
            frac = left / cd["total"] if cd["total"] > 0 else 0.0
            draw_cd_ring(frac, fmt_cd(left), "运行中…")
            cd["task"] = win.after(80, cd_tick)

        def start_pause_cd():
            mode = cd["mode"]
            if mode == "running":
                left = max(0.0, cd["end_at"] - time.monotonic())
                cd["remaining"] = left
                cd["mode"] = "paused"
                cancel_cd_task()
                set_cd_button()
                frac = left / cd["total"] if cd["total"] > 0 else 0.0
                draw_cd_ring(frac, fmt_cd(left), "⏸ 已暂停", Theme.BTN_WARNING)
                cd_msg_var.set("已暂停 · 点「继续」或按空格恢复")
            elif mode == "paused":
                cd["mode"] = "running"
                cd["end_at"] = time.monotonic() + cd["remaining"]
                set_cd_button()
                cd_msg_var.set("")
                frac = cd["remaining"] / cd["total"] if cd["total"] > 0 else 0.0
                draw_cd_ring(frac, fmt_cd(cd["remaining"]), "运行中…")
                cd_tick()
            else:
                try:
                    total = read_inputs()
                except ValueError:
                    cd_msg_var.set("只能输入非负整数")
                    return
                if total <= 0:
                    cd_msg_var.set("请输入大于 0 的时间")
                    return
                cd["total"] = float(total)
                cd["remaining"] = float(total)
                cd["end_at"] = time.monotonic() + total
                cd["mode"] = "running"
                cancel_cd_task()
                set_cd_button()
                set_entries_enabled(False)
                cd_msg_var.set("")
                cd_tick()

        def reset_cd():
            cancel_cd_task()
            cd["mode"] = "idle"
            set_cd_button()
            set_entries_enabled(True)
            refresh_cd_preview()

        def preset_click(minutes):
            cancel_cd_task()
            cd["mode"] = "idle"
            h_var.set("0")
            m_var.set(str(minutes))
            s_var.set("0")
            set_cd_button()
            set_entries_enabled(True)
            refresh_cd_preview()

        def plus_minute():
            if cd["mode"] == "running":
                cd["end_at"] += 60
                cd["total"] += 60
                cd_msg_var.set("已增加 1 分钟")
            elif cd["mode"] == "paused":
                cd["remaining"] += 60
                cd["total"] += 60
                frac = cd["remaining"] / cd["total"] if cd["total"] > 0 else 0.0
                draw_cd_ring(frac, fmt_cd(cd["remaining"]), "⏸ 已暂停", Theme.BTN_WARNING)
                cd_msg_var.set("已增加 1 分钟")
            else:
                cancel_cd_task()
                cd["mode"] = "idle"
                set_cd_button()
                set_entries_enabled(True)
                try:
                    total = read_inputs()
                except ValueError:
                    total = 0
                total += 60
                h_var.set(str(total // 3600))
                m_var.set(str((total % 3600) // 60))
                s_var.set(str(total % 60))
                refresh_cd_preview()
                cd_msg_var.set("已增加 1 分钟")

        def on_cd_input(event=None):
            if cd["mode"] in ("idle", "done"):
                cd["mode"] = "idle"
                set_cd_button()
                refresh_cd_preview()

        # ---------------- 秒表逻辑 ----------------
        def sw_current():
            if sw["running"]:
                return sw["elapsed"] + (time.monotonic() - sw["start_at"])
            return sw["elapsed"]

        def cancel_sw_task():
            if sw["task"] is not None:
                try:
                    win.after_cancel(sw["task"])
                except Exception:
                    pass
                sw["task"] = None

        def sw_render_laps():
            try:
                lap_list.delete(0, tk.END)
            except Exception:
                return
            laps = sw["laps"]
            if not laps:
                lap_list.insert(tk.END, "还没有圈速记录")
                lap_list.itemconfig(0, fg=Theme.TEXT_DIM)
                return
            splits = [laps[0]] + [laps[i] - laps[i - 1] for i in range(1, len(laps))]
            best_i = worst_i = -1
            if len(splits) >= 2:
                best_i = min(range(len(splits)), key=lambda i: splits[i])
                worst_i = max(range(len(splits)), key=lambda i: splits[i])
                if abs(splits[best_i] - splits[worst_i]) < 1e-9:
                    worst_i = -1
            for i, (total, split) in enumerate(zip(laps, splits)):
                tag = ""
                if i == best_i:
                    tag = "  ⚡ 最快"
                elif i == worst_i:
                    tag = "  🐢 最慢"
                lap_list.insert(tk.END, f"第 {i + 1:02d} 圈   +{fmt_sw(split)}   总 {fmt_sw(total)}{tag}")
                color = (Theme.BTN_SUCCESS if i == best_i
                         else (Theme.ACCENT2 if i == worst_i else Theme.TEXT))
                lap_list.itemconfig(i, fg=color)
            lap_list.see(tk.END)

        def sw_update_controls():
            if sw["running"]:
                sw_btn.config(text="⏸ 暂停")
                lap_btn.config(state=tk.NORMAL)
                sw_sub_var.set("计时中…")
            else:
                sw_btn.config(text="▶ 继续" if sw["elapsed"] > 0 else "▶ 开始")
                lap_btn.config(state=tk.DISABLED)
                sw_sub_var.set("⏸ 已暂停" if sw["elapsed"] > 0 else "准备开始")

        def sw_tick():
            if closed["v"] or not sw["running"]:
                return
            sw["task"] = None
            sw_time_var.set(fmt_sw(sw_current()))
            sw["task"] = win.after(33, sw_tick)

        def sw_start_pause():
            if sw["running"]:
                sw["elapsed"] += time.monotonic() - sw["start_at"]
                sw["running"] = False
                cancel_sw_task()
                sw_time_var.set(fmt_sw(sw["elapsed"]))
                sw_update_controls()
            else:
                sw["start_at"] = time.monotonic()
                sw["running"] = True
                sw_update_controls()
                sw_tick()

        def sw_lap():
            if not sw["running"]:
                return
            sw["laps"].append(sw_current())
            sw_render_laps()

        def sw_reset():
            cancel_sw_task()
            sw["running"] = False
            sw["elapsed"] = 0.0
            sw["laps"].clear()
            sw_time_var.set("00:00.00")
            sw_update_controls()
            sw_render_laps()

        # ---------------- 界面 ----------------
        head = tk.Frame(win, bg=Theme.BG_PANEL, height=62)
        head.pack(fill=tk.X)
        head.pack_propagate(False)
        tk.Frame(head, bg=Theme.ACCENT, width=4).pack(side=tk.LEFT, fill=tk.Y)
        title_box = tk.Frame(head, bg=Theme.BG_PANEL)
        title_box.pack(side=tk.LEFT, padx=14)
        tk.Label(title_box, text="⏱ 计时器", font=(UI_FONT, 17, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT).pack(anchor="w")
        tk.Label(title_box, text="倒计时 · 秒表 · 专注每一秒", font=(UI_FONT, 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(anchor="w")

        tab_bar = tk.Frame(win, bg=Theme.BG_MAIN)
        tab_bar.pack(fill=tk.X, padx=18, pady=(12, 6))
        tab_btns = {}
        for key, label in (("countdown", "⏳ 倒计时"), ("stopwatch", "⏲ 秒表")):
            b = HoverButton(tab_bar, label, lambda k=key: switch_tab(k), Theme.BTN_DEFAULT,
                            font=(UI_FONT, 10, "bold"), padx=16, pady=7)
            b.pack(side=tk.LEFT, padx=(0, 8))
            tab_btns[key] = b

        content = tk.Frame(win, bg=Theme.BG_MAIN)
        content.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 14))
        countdown_frame = tk.Frame(content, bg=Theme.BG_MAIN)
        stopwatch_frame = tk.Frame(content, bg=Theme.BG_MAIN)

        # ---- 倒计时页 ----
        cd_ring = tk.Canvas(countdown_frame, width=280, height=280, bg=Theme.BG_MAIN,
                            highlightthickness=0)
        cd_ring.pack(pady=(0, 4))

        inp = tk.Frame(countdown_frame, bg=Theme.BG_MAIN)
        inp.pack(pady=(0, 2))
        entries = []
        for lbl, var in (("时", h_var), ("分", m_var), ("秒", s_var)):
            tk.Label(inp, text=lbl, font=(UI_FONT, 10), bg=Theme.BG_MAIN,
                     fg=Theme.TEXT_DIM).pack(side=tk.LEFT, padx=(8, 3))
            e = tk.Entry(inp, textvariable=var, width=3, font=("Consolas", 14, "bold"),
                         justify="center", bg=Theme.BG_PANEL, fg=Theme.TEXT,
                         insertbackground=Theme.ACCENT, relief=tk.FLAT, bd=0,
                         highlightthickness=1, highlightbackground=Theme.BORDER,
                         highlightcolor=Theme.ACCENT, disabledbackground=Theme.BG_PANEL,
                         disabledforeground=Theme.TEXT_DIM)
            e.pack(side=tk.LEFT, ipady=4)
            e.bind("<KeyRelease>", on_cd_input)
            entries.append(e)

        preset = tk.Frame(countdown_frame, bg=Theme.BG_MAIN)
        preset.pack(pady=(6, 4))
        for mins in (1, 3, 5, 10, 25):
            HoverButton(preset, f"{mins} 分", lambda v=mins: preset_click(v), Theme.BTN_DEFAULT,
                        font=(UI_FONT, 9), padx=10, pady=5, shadow=False).pack(side=tk.LEFT, padx=3)

        cd_ctrl = tk.Frame(countdown_frame, bg=Theme.BG_MAIN)
        cd_ctrl.pack(pady=(6, 2))
        cd_btn = HoverButton(cd_ctrl, "▶ 开始", start_pause_cd, Theme.BTN_SUCCESS,
                             font=(UI_FONT, 11, "bold"), padx=18, pady=9)
        cd_btn.pack(side=tk.LEFT, padx=4)
        HoverButton(cd_ctrl, "⏹ 重置", reset_cd, Theme.BTN_DEFAULT, font=(UI_FONT, 10),
                    padx=12, pady=9).pack(side=tk.LEFT, padx=4)
        HoverButton(cd_ctrl, "＋1 分钟", plus_minute, Theme.BTN_WARNING, font=(UI_FONT, 10),
                    padx=12, pady=9).pack(side=tk.LEFT, padx=4)

        cd_foot = tk.Frame(countdown_frame, bg=Theme.BG_MAIN)
        cd_foot.pack(pady=(6, 0))
        tk.Checkbutton(cd_foot, text="🔔 结束提示音", variable=mute_var, bg=Theme.BG_MAIN,
                       fg=Theme.TEXT_DIM, activebackground=Theme.BG_MAIN,
                       activeforeground=Theme.TEXT, selectcolor=Theme.BG_PANEL,
                       highlightthickness=0, bd=0, takefocus=0,
                       font=(UI_FONT, 9)).pack(side=tk.LEFT, padx=6)
        tk.Label(cd_foot, textvariable=cd_msg_var, font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT, padx=8)

        # ---- 秒表页 ----
        sw_card = tk.Frame(stopwatch_frame, bg=Theme.BG_PANEL, highlightthickness=1,
                           highlightbackground=Theme.BORDER)
        sw_card.pack(fill=tk.X, pady=(2, 10))
        tk.Label(sw_card, textvariable=sw_time_var, font=("Consolas", 42, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.ACCENT).pack(pady=(18, 0))
        tk.Label(sw_card, textvariable=sw_sub_var, font=(UI_FONT, 10),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(pady=(2, 16))

        sw_ctrl = tk.Frame(stopwatch_frame, bg=Theme.BG_MAIN)
        sw_ctrl.pack(pady=(0, 8))
        sw_btn = HoverButton(sw_ctrl, "▶ 开始", sw_start_pause, Theme.BTN_SUCCESS,
                             font=(UI_FONT, 11, "bold"), padx=18, pady=9)
        sw_btn.pack(side=tk.LEFT, padx=4)
        lap_btn = HoverButton(sw_ctrl, "🚩 记一圈", sw_lap, Theme.BTN_PRIMARY,
                              font=(UI_FONT, 10), padx=14, pady=9)
        lap_btn.pack(side=tk.LEFT, padx=4)
        HoverButton(sw_ctrl, "⏹ 重置", sw_reset, Theme.BTN_DEFAULT, font=(UI_FONT, 10),
                    padx=14, pady=9).pack(side=tk.LEFT, padx=4)

        lap_card = tk.Frame(stopwatch_frame, bg=Theme.BG_PANEL, highlightthickness=1,
                            highlightbackground=Theme.BORDER)
        lap_card.pack(fill=tk.BOTH, expand=True)
        lap_head = tk.Frame(lap_card, bg=Theme.BG_PANEL)
        lap_head.pack(fill=tk.X, padx=12, pady=(8, 2))
        tk.Label(lap_head, text="🚩 圈速记录", font=(UI_FONT, 10, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT).pack(side=tk.LEFT)
        tk.Label(lap_card, text="自动标出最快（绿）与最慢（红）的一圈", font=(UI_FONT, 8),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(anchor="w", padx=12)
        lap_list = tk.Listbox(lap_card, bg=Theme.BG_PANEL, fg=Theme.TEXT,
                              selectbackground=Theme.BG_CARD, selectforeground=Theme.TEXT,
                              highlightthickness=0, bd=0, relief=tk.FLAT,
                              activestyle="none", font=("Consolas", 10),
                              exportselection=False)
        lap_list.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 8))

        # ---------------- 切换与快捷键 ----------------
        def switch_tab(name):
            active_tab["name"] = name
            countdown_frame.pack_forget()
            stopwatch_frame.pack_forget()
            if name == "countdown":
                countdown_frame.pack(fill=tk.BOTH, expand=True)
            else:
                stopwatch_frame.pack(fill=tk.BOTH, expand=True)
            for k, b in tab_btns.items():
                try:
                    b.config(bg=Theme.BTN_PRIMARY if k == name else Theme.BTN_DEFAULT)
                except Exception:
                    pass

        def on_key(event):
            k = event.keysym
            if k == "space":
                if active_tab["name"] == "countdown":
                    start_pause_cd()
                else:
                    sw_start_pause()
                return "break"
            if k in ("r", "R"):
                if active_tab["name"] == "countdown":
                    reset_cd()
                else:
                    sw_reset()
                return "break"
            if k in ("l", "L") and active_tab["name"] == "stopwatch":
                sw_lap()
                return "break"
            return None

        for e in entries:
            e.bind("<Return>", lambda ev: (start_pause_cd(), "break")[1])
            e.bind("<KeyPress-space>", lambda ev: (start_pause_cd(), "break")[1])
        win.bind("<KeyPress>", on_key)

        def close_window():
            closed["v"] = True
            cancel_cd_task()
            cancel_sw_task()
            self._open_windows.discard(win)
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close_window)

        switch_tab("countdown")
        set_cd_button()
        set_entries_enabled(True)
        refresh_cd_preview()
        sw_update_controls()
        sw_render_laps()
        try:
            win.after(80, win.focus_force)
        except Exception:
            pass

    def paint_tool(self):
        win = self.register_window(tk.Toplevel())
        win.title("画图")
        win.geometry("760x620")
        win.configure(bg=Theme.BG_MAIN)

        canvas = tk.Canvas(win, bg="white", width=680, height=470, relief=tk.FLAT, bd=0, highlightthickness=0)
        canvas.pack(pady=10)
        color = ["black"]
        size_var = tk.IntVar(value=3)
        current_image = {"img": None, "path": None}

        def pick_color():
            c = colorchooser.askcolor()[1]
            if c: color[0] = c

        def draw_line(event):
            x, y = event.x, event.y
            r = size_var.get()
            if hasattr(draw_line, "last"):
                lx, ly = draw_line.last
                canvas.create_line(lx, ly, x, y, fill=color[0], width=r * 2, capstyle=tk.ROUND, smooth=True)
            draw_line.last = (x, y)

        def start_draw(event): draw_line.last = (event.x, event.y)
        def stop_draw(event):
            if hasattr(draw_line, "last"): del draw_line.last

        canvas.bind("<Button-1>", start_draw)
        canvas.bind("<B1-Motion>", draw_line)
        canvas.bind("<ButtonRelease-1>", stop_draw)

        def save_as_image():
            try:
                from PIL import Image, ImageDraw
            except ImportError:
                messagebox.showerror("缺少依赖", "需要安装 Pillow 库才能保存图片\n\n请在命令行运行：\n\npip install Pillow", parent=win)
                return

            path = filedialog.asksaveasfilename(parent=win, title="保存图片", defaultextension=".png", filetypes=[("PNG 图片", "*.png"), ("所有文件", "*.*")])
            if not path: return

            try:
                w = canvas.winfo_width()
                h = canvas.winfo_height()
                if w <= 1: w, h = 680, 470
                img = Image.new("RGB", (w, h), "white")
                draw = ImageDraw.Draw(img)

                for item in canvas.find_all():
                    item_type = canvas.type(item)
                    coords = canvas.coords(item)
                    fill = canvas.itemcget(item, "fill")

                    if item_type == "oval" and len(coords) == 4:
                        try: draw.ellipse(coords, fill=fill or "black")
                        except: pass
                    elif item_type == "line":
                        try:
                            width = int(float(canvas.itemcget(item, "width")))
                        except: width = 1
                        try: draw.line(coords, fill=fill or "black", width=width)
                        except: pass
                    elif item_type == "rectangle":
                        try: draw.rectangle(coords, fill=fill or "black")
                        except: pass

                img.save(path)
                current_image["path"] = path
                messagebox.showinfo("成功", f"✅ 图片已保存到：\n{path}", parent=win)
            except Exception as e:
                messagebox.showerror("保存失败", str(e), parent=win)

        def open_image():
            try:
                from PIL import Image, ImageTk
            except ImportError:
                messagebox.showerror("缺少依赖", "需要安装 Pillow 库才能打开图片\n\n请在命令行运行：\n\npip install Pillow", parent=win)
                return

            path = filedialog.askopenfilename(parent=win, title="打开图片", filetypes=[("图片文件", "*.png *.jpg *.jpeg *.bmp *.gif"), ("所有文件", "*.*")])
            if not path: return

            try:
                img = Image.open(path)
                max_w = canvas.winfo_width() if canvas.winfo_width() > 1 else 680
                max_h = canvas.winfo_height() if canvas.winfo_height() > 1 else 470
                img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)

                photo = ImageTk.PhotoImage(img)
                canvas.delete("all")
                cx, cy = (max_w - img.width) // 2, (max_h - img.height) // 2
                canvas.create_image(cx, cy, anchor="nw", image=photo)

                current_image["img"] = photo
                current_image["path"] = path
            except Exception as e:
                messagebox.showerror("打开失败", str(e), parent=win)

        def clear_canvas():
            if messagebox.askyesno("清空", "确认清空画布？", parent=win):
                canvas.delete("all")
                current_image["img"] = None
                current_image["path"] = None

        bar = tk.Frame(win, bg=Theme.BG_MAIN)
        bar.pack(fill=tk.X, padx=10, pady=5)

        left_btns = tk.Frame(bar, bg=Theme.BG_MAIN)
        left_btns.pack(side=tk.LEFT)
        HoverButton(left_btns, "🎨 调色板", pick_color, Theme.BTN_PURPLE).pack(side=tk.LEFT, padx=3)
        HoverButton(left_btns, "🧹 橡皮擦", lambda: color.__setitem__(0, "white"), Theme.BTN_DEFAULT).pack(side=tk.LEFT, padx=3)
        tk.Label(left_btns, text="笔刷:", bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(side=tk.LEFT, padx=(10, 3))
        tk.Scale(left_btns, from_=1, to=20, orient=tk.HORIZONTAL, variable=size_var, bg=Theme.BG_MAIN, fg=Theme.TEXT, troughcolor=Theme.BG_PANEL, highlightthickness=0, length=100).pack(side=tk.LEFT)

        right_btns = tk.Frame(bar, bg=Theme.BG_MAIN)
        right_btns.pack(side=tk.RIGHT)
        HoverButton(right_btns, "📂 打开", open_image, Theme.BTN_PRIMARY).pack(side=tk.RIGHT, padx=3)
        HoverButton(right_btns, "💾 保存", save_as_image, Theme.BTN_SUCCESS).pack(side=tk.RIGHT, padx=3)
        HoverButton(right_btns, "🗑 清空", clear_canvas, Theme.BTN_DANGER).pack(side=tk.RIGHT, padx=3)

    # ====================== 其他小工具 & 游戏 ======================

    # ====================== 其他小工具 & 游戏 ======================
    def rgb_color_picker(self):
        win = self.register_window(tk.Toplevel())
        win.title("RGB调色盘")
        win.geometry("520x520")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        preview_label = tk.Label(win, bg="#000000", width=22, height=5, relief=tk.FLAT, bd=0)
        preview_label.pack(pady=20)

        hex_var = tk.StringVar(value="#000000")
        tk.Label(win, textvariable=hex_var, font=("Consolas", 16, "bold"), bg=Theme.BG_MAIN, fg=Theme.ACCENT).pack()

        r_var, g_var, b_var = tk.IntVar(value=0), tk.IntVar(value=0), tk.IntVar(value=0)

        def update_color(*args):
            r, g, b = r_var.get(), g_var.get(), b_var.get()
            hex_color = f"#{r:02x}{g:02x}{b:02x}"
            preview_label.config(bg=hex_color)
            hex_var.set(hex_color.upper())

        frame = tk.Frame(win, bg=Theme.BG_MAIN)
        frame.pack(pady=15)

        for i, (label, var, color) in enumerate([("R", r_var, "#e74c3c"), ("G", g_var, "#2ecc71"), ("B", b_var, "#3498db")]):
            tk.Label(frame, text=label, bg=Theme.BG_MAIN, fg=color, font=(UI_FONT, 14, "bold"), width=2).grid(row=i, column=0, padx=5, pady=8)
            scale = tk.Scale(frame, from_=0, to=255, orient=tk.HORIZONTAL, variable=var, length=280, bg=Theme.BG_MAIN, fg=Theme.TEXT, troughcolor=Theme.BG_PANEL, highlightthickness=0, command=update_color)
            scale.grid(row=i, column=1, padx=5)
            tk.Label(frame, textvariable=var, bg=Theme.BG_MAIN, fg=Theme.TEXT, width=4, font=("Consolas", 11)).grid(row=i, column=2)

        tk.Label(win, text="快捷颜色：", bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, font=(UI_FONT, 10)).pack()

        presets = ["#FF0000", "#FF8800", "#FFFF00", "#00FF00", "#00FFFF", "#0000FF", "#8800FF", "#FF00FF", "#FFFFFF", "#000000"]
        def set_preset(color):
            r_var.set(int(color[1:3], 16))
            g_var.set(int(color[3:5], 16))
            b_var.set(int(color[5:7], 16))
            update_color()

        color_row = tk.Frame(win, bg=Theme.BG_MAIN)
        color_row.pack(pady=8)
        for color in presets:
            tk.Button(color_row, bg=color, width=3, height=1, relief=tk.FLAT, bd=1, cursor="hand2", command=lambda c=color: set_preset(c)).pack(side=tk.LEFT, padx=2)

        update_color()

    def clock_widget(self):
        win = self.register_window(tk.Toplevel())
        win.title("数字时钟")
        win.geometry("420x260")
        win.configure(bg=Theme.BG_MAIN)

        time_text = tk.StringVar(value="00:00:00")
        date_text = tk.StringVar(value="2000-01-01")

        tk.Label(win, textvariable=date_text, font=(UI_FONT, 14), bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(pady=25)
        tk.Label(win, textvariable=time_text, font=("Consolas", 48, "bold"), bg=Theme.BG_MAIN, fg=Theme.ACCENT).pack()

        task_id = [None]
        def close_window():
            if task_id[0] is not None:
                try: win.after_cancel(task_id[0])
                except: pass
            self._open_windows.discard(win)
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close_window)

        def update_clock():
            if not win.winfo_exists(): return
            now = datetime.datetime.now()
            date_text.set(now.strftime("%Y年%m月%d日 %A"))
            time_text.set(now.strftime("%H:%M:%S"))
            task_id[0] = win.after(1000, update_clock)

        update_clock()

    def random_draw(self):
        win = self.register_window(tk.Toplevel())
        win.title("随机抽签")
        win.geometry("450x400")
        win.configure(bg=Theme.BG_MAIN)

        tk.Label(win, text="📝 名单（每行一个）", font=(UI_FONT, 11), bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(pady=(15, 5))
        text_box = scrolledtext.ScrolledText(win, height=10, bg=Theme.BG_PANEL, fg=Theme.TEXT, font=(UI_FONT, 10), relief=tk.FLAT, bd=0)
        text_box.pack(padx=15, fill=tk.BOTH, expand=True)

        result_var = tk.StringVar(value="✨ 等待抽签")
        tk.Label(win, textvariable=result_var, font=(UI_FONT, 16, "bold"), bg=Theme.BG_MAIN, fg=Theme.ACCENT).pack(pady=15)

        def draw():
            names = [n.strip() for n in text_box.get("1.0", tk.END).splitlines() if n.strip()]
            if not names:
                result_var.set("⚠ 请输入名单！")
                return
            result_var.set(f"🎉 抽中: {random.choice(names)}")

        HoverButton(win, "🎲 开始抽签", draw, Theme.BTN_PRIMARY, width=14).pack(pady=5)

    def game_nightwatch(self):
        """规则怪谈叙事解谜：守夜人协议。"""
        try:
            from apps_nightwatch import open_nightwatch
            return open_nightwatch(self)
        except Exception as e:
            messagebox.showerror("启动失败", f"守夜人协议启动失败：\n{e}")

    def game_outsider(self):
        """山村敲门怪谈：门外人。"""
        try:
            from apps_outsider import open_outsider
            return open_outsider(self)
        except Exception as e:
            messagebox.showerror("启动失败", f"门外人启动失败：\n{e}")

    def game_stalker(self):
        """夜班疗养院潜行恐怖：凝视者。"""
        try:
            from apps_stalker import open_stalker
            return open_stalker(self)
        except Exception as e:
            messagebox.showerror("启动失败", f"凝视者启动失败：\n{e}")

    def game_xiaoguo(self):
        """20×20 格子建国经营：小国寡民（2.5D 等距沙盘）。"""
        try:
            from apps_xiaoguo import open_xiaoguo
            return open_xiaoguo(self)
        except Exception as e:
            messagebox.showerror("启动失败", f"小国寡民启动失败：\n{e}")

    def game_guess(self):
        win = self.register_window(tk.Toplevel())
        win.title("猜数字")
        win.geometry("400x300")
        win.configure(bg=Theme.BG_MAIN)

        state = {"target": random.randint(1, 100), "tries": 0}

        tk.Label(win, text="🔢 猜数字（1~100）", font=(UI_FONT, 14, "bold"), bg=Theme.BG_MAIN, fg=Theme.ACCENT).pack(pady=20)
        msg = tk.StringVar(value="请输入你猜的数字")
        tk.Label(win, textvariable=msg, font=(UI_FONT, 12), bg=Theme.BG_MAIN, fg=Theme.TEXT).pack(pady=10)

        var = tk.StringVar()
        entry = tk.Entry(win, textvariable=var, font=(UI_FONT, 14), width=10, justify="center", bg=Theme.BG_PANEL, fg=Theme.TEXT, insertbackground=Theme.ACCENT, relief=tk.FLAT, bd=0)
        entry.pack(pady=5, ipady=5)
        entry.focus_force()

        def check(event=None):
            try:
                n = int(var.get())
                state["tries"] += 1
                if n == state["target"]: msg.set(f"🎉 答对了！共猜 {state['tries']} 次")
                elif n < state["target"]: msg.set(f"⬆ 偏小（已猜 {state['tries']} 次）")
                else: msg.set(f"⬇ 偏大（已猜 {state['tries']} 次）")
            except ValueError:
                msg.set("⚠ 请输入数字")

        entry.bind("<Return>", check)
        HoverButton(win, "提交", check, Theme.BTN_PRIMARY).pack(pady=10)

    def game_snake(self):
        win = self.register_window(tk.Toplevel())
        win.title("🐍 贪吃蛇")
        win.geometry("500x620")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        GRID, CELL = 20, 22
        W = GRID * CELL
        board_bg, grid_col = "#0b1020", "#182238"
        DIFFICULTIES = [("悠闲", 150), ("标准", 115), ("极速", 85)]
        closed = {"v": False}
        state = {
            "snake": [], "dir": (1, 0), "queue": [], "food": None,
            "bonus": None, "bonus_ttl": 0, "bonus_max": 58,
            "score": 0, "eaten": 0, "level": 1, "mode": "running",
            "task": None, "delay": 115, "diff_idx": 1, "wrap": False,
            "best": _snake_load_best(), "win": False, "over_reason": "",
        }
        score_var = tk.StringVar(value="0")
        best_var = tk.StringVar(value=str(state["best"]))
        len_var = tk.StringVar(value="3")
        level_var = tk.StringVar(value="Lv.1")
        hint_var = tk.StringVar(value="方向键 / WASD 移动 · 空格 暂停 · R 重开")

        # ---------------- 逻辑 ----------------
        def empty_cells():
            occupied = set(state["snake"])
            if state["food"] is not None:
                occupied.add(state["food"])
            if state["bonus"] is not None:
                occupied.add(state["bonus"])
            return [(x, y) for x in range(GRID) for y in range(GRID)
                    if (x, y) not in occupied]

        def spawn_cell():
            cells = empty_cells()
            return random.choice(cells) if cells else None

        def calc_delay():
            base = DIFFICULTIES[state["diff_idx"]][1]
            return max(55, base - (state["level"] - 1) * 7)

        def cancel_task():
            if state["task"] is not None:
                try:
                    win.after_cancel(state["task"])
                except Exception:
                    pass
                state["task"] = None

        def schedule_next():
            cancel_task()
            if state["mode"] == "running" and not closed["v"]:
                state["task"] = win.after(state["delay"], step)

        def update_stats():
            score_var.set(str(state["score"]))
            best_var.set(str(state["best"]))
            len_var.set(str(len(state["snake"])))
            level_var.set(f"Lv.{state['level']}")

        def update_buttons():
            text = {"running": "⏸ 暂停", "paused": "▶ 继续", "over": "▶ 开始"}.get(state["mode"], "▶ 暂停")
            try:
                pause_btn.config(text=text)
            except Exception:
                pass

        def end_game(reason, win_flag=False):
            cancel_task()
            state["mode"] = "over"
            state["win"] = win_flag
            state["over_reason"] = reason
            if state["score"] > state["best"]:
                state["best"] = state["score"]
                _snake_save_best(state["best"])
            update_stats()
            update_buttons()
            draw()

        def new_game():
            cancel_task()
            cx, cy = GRID // 2, GRID // 2
            state["snake"] = [(cx, cy), (cx - 1, cy), (cx - 2, cy)]
            state["dir"] = (1, 0)
            state["queue"] = []
            state["bonus"] = None
            state["bonus_ttl"] = 0
            state["food"] = None
            state["score"] = 0
            state["eaten"] = 0
            state["level"] = 1
            state["delay"] = calc_delay()
            state["mode"] = "running"
            state["win"] = False
            state["over_reason"] = ""
            state["food"] = spawn_cell()
            update_stats()
            update_buttons()
            draw()
            schedule_next()

        def toggle_pause():
            if state["mode"] == "over":
                new_game()
            elif state["mode"] == "running":
                state["mode"] = "paused"
                cancel_task()
                update_buttons()
                draw()
            elif state["mode"] == "paused":
                state["mode"] = "running"
                update_buttons()
                draw()
                schedule_next()

        def toggle_wrap():
            state["wrap"] = not state["wrap"]
            try:
                wrap_btn.config(text="🌀 穿墙" if state["wrap"] else "🧱 撞墙")
            except Exception:
                pass
            draw()

        def cycle_speed():
            state["diff_idx"] = (state["diff_idx"] + 1) % len(DIFFICULTIES)
            state["delay"] = calc_delay()
            try:
                speed_btn.config(text="🎯 " + DIFFICULTIES[state["diff_idx"]][0])
            except Exception:
                pass
            if state["mode"] == "running":
                schedule_next()

        def step():
            state["task"] = None
            if closed["v"] or state["mode"] != "running":
                return
            # 方向队列：每个 tick 只消费一个方向，并按「上一个真正生效的方向」拦截掉头
            while state["queue"]:
                nd = state["queue"].pop(0)
                if nd == state["dir"] or nd == (-state["dir"][0], -state["dir"][1]):
                    continue
                state["dir"] = nd
                break
            hx, hy = state["snake"][0]
            dx, dy = state["dir"]
            nx, ny = hx + dx, hy + dy
            if state["wrap"]:
                nx %= GRID
                ny %= GRID
            elif nx < 0 or nx >= GRID or ny < 0 or ny >= GRID:
                end_game("撞到墙了")
                return
            eat_food = state["food"] is not None and (nx, ny) == state["food"]
            eat_bonus = state["bonus"] is not None and (nx, ny) == state["bonus"]
            will_grow = eat_food or eat_bonus
            # 没吃到东西时，尾巴这一拍会移走，不算碰撞
            body = state["snake"] if will_grow else state["snake"][:-1]
            if (nx, ny) in body:
                end_game("咬到自己了")
                return
            state["snake"].insert(0, (nx, ny))
            if eat_food:
                state["score"] += 10
                state["eaten"] += 1
                state["food"] = None
                state["food"] = spawn_cell()
                if state["eaten"] % 4 == 0 and state["bonus"] is None:
                    state["bonus"] = spawn_cell()
                    state["bonus_ttl"] = state["bonus_max"]
            elif eat_bonus:
                state["score"] += 50
                state["bonus"] = None
                state["bonus_ttl"] = 0
            else:
                state["snake"].pop()

            state["level"] = min(12, 1 + state["score"] // 40)
            state["delay"] = calc_delay()

            if state["bonus"] is not None:
                state["bonus_ttl"] -= 1
                if state["bonus_ttl"] <= 0:
                    state["bonus"] = None
                    state["bonus_ttl"] = 0

            if len(state["snake"]) >= GRID * GRID:
                end_game("满屏通关", win_flag=True)
                return
            update_stats()
            draw()
            schedule_next()

        # ---------------- 绘制 ----------------
        def draw_apple(cx, cy):
            x1, y1 = cx * CELL + 3, cy * CELL + 3
            x2, y2 = (cx + 1) * CELL - 3, (cy + 1) * CELL - 3
            canvas.create_oval(x1, y1 + 1, x2, y2 + 1, fill="#5c0f1d", outline="")
            canvas.create_oval(x1, y1 - 1, x2 - 1, y2 - 1, fill="#f43f5e", outline="#9f1239")
            canvas.create_oval(x1 + 4, y1 + 3, x1 + 8, y1 + 7, fill="#fecdd3", outline="")
            canvas.create_rectangle(cx * CELL + CELL / 2 - 1, cy * CELL + 1,
                                    cx * CELL + CELL / 2 + 1, cy * CELL + 5,
                                    fill="#4ade80", outline="")

        def star_points(cx, cy, r1, r2, n=5):
            pts = []
            for i in range(n * 2):
                ang = -math.pi / 2 + i * math.pi / n
                r = r1 if i % 2 == 0 else r2
                pts.extend([cx + math.cos(ang) * r, cy + math.sin(ang) * r])
            return pts

        def draw_bonus(cx, cy):
            x1, y1 = cx * CELL, cy * CELL
            x2, y2 = (cx + 1) * CELL, (cy + 1) * CELL
            c0x, c0y = x1 + CELL / 2, y1 + CELL / 2
            canvas.create_oval(x1 + 1, y1 + 1, x2 - 1, y2 - 1, fill="", outline="#78350f", width=2)
            canvas.create_polygon(star_points(c0x, c0y, 9, 4.2), fill="#fbbf24", outline="#fef3c7")
            frac = state["bonus_ttl"] / max(1, state["bonus_max"])
            if frac > 0.02:
                canvas.create_arc(x1 + 1, y1 + 1, x2 - 1, y2 - 1, start=90,
                                  extent=-359.999 * frac, style=tk.ARC,
                                  outline="#fde68a", width=2)

        def draw_snake():
            n = len(state["snake"])
            for i in range(n - 1, -1, -1):
                cx, cy = state["snake"][i]
                x1, y1 = cx * CELL + 1.5, cy * CELL + 1.5
                x2, y2 = (cx + 1) * CELL - 1.5, (cy + 1) * CELL - 1.5
                if i == 0:
                    fill, outline = "#4ade80", "#166534"
                else:
                    t = i / max(1, n - 1)
                    fill, outline = shade("#22c55e", int(-20 * t)), "#14532d"
                draw_round_rect(canvas, x1, y1, x2, y2, r=7, fill=fill, outline=outline)
            hx, hy = state["snake"][0]
            dx, dy = state["dir"]
            ccx, ccy = hx * CELL + CELL / 2, hy * CELL + CELL / 2
            px, py = -dy, dx
            for sgn in (-1, 1):
                ex = ccx + dx * 4.5 + px * 4.0 * sgn
                ey = ccy + dy * 4.5 + py * 4.0 * sgn
                canvas.create_oval(ex - 2.3, ey - 2.3, ex + 2.3, ey + 2.3, fill="#ffffff", outline="")
                canvas.create_oval(ex - 1.1 + dx * 0.8, ey - 1.1 + dy * 0.8,
                                   ex + 1.1 + dx * 0.8, ey + 1.1 + dy * 0.8,
                                   fill="#0f172a", outline="")

        def draw_overlay(title, lines, accent):
            canvas.create_rectangle(0, 0, W, W, fill="#050914", stipple="gray50", outline="")
            cx, cy = W / 2, W / 2
            cw, ch = 340, 176
            draw_round_rect(canvas, cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2,
                            r=18, fill="#0f172a", outline=accent)
            canvas.create_text(cx, cy - 54, text=title, fill="#f8fafc",
                               font=(UI_FONT, 20, "bold"))
            for i, line in enumerate(lines):
                canvas.create_text(cx, cy - 12 + i * 24, text=line, fill="#cbd5e1",
                                   font=(UI_FONT, 10))

        def draw():
            try:
                if closed["v"] or not canvas.winfo_exists():
                    return
                canvas.delete("all")
                canvas.create_rectangle(0, 0, W, W, fill=board_bg, outline="")
                for i in range(1, GRID):
                    p = i * CELL
                    canvas.create_line(p, 0, p, W, fill=grid_col)
                    canvas.create_line(0, p, W, p, fill=grid_col)
                if state["food"] is not None:
                    draw_apple(*state["food"])
                if state["bonus"] is not None:
                    draw_bonus(*state["bonus"])
                if state["snake"]:
                    draw_snake()
                if state["mode"] == "paused":
                    draw_overlay("⏸ 已暂停",
                                 ["按 空格 或点「继续」回到游戏", "R 重开 · 方向键也可继续"],
                                 Theme.BTN_WARNING)
                elif state["mode"] == "over":
                    if state["win"]:
                        draw_overlay("🎉 满屏通关！",
                                     [f"得分 {state['score']} · 长度 {len(state['snake'])}",
                                      "按 空格 / 回车 再来一局"], Theme.BTN_SUCCESS)
                    else:
                        draw_overlay("💀 游戏结束",
                                     [f"{state['over_reason']} · 得分 {state['score']}",
                                      f"最高分 {state['best']} · 长度 {len(state['snake'])}",
                                      "按 空格 / 回车 再来一局"], Theme.BTN_DANGER)
            except Exception:
                pass

        def on_key(event):
            k = event.keysym
            if k in ("r", "R"):
                new_game()
                return "break"
            if k == "space":
                toggle_pause()
                return "break"
            if k == "Return":
                if state["mode"] == "over":
                    new_game()
                elif state["mode"] == "paused":
                    toggle_pause()
                return "break"
            keymap = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1),
                      "a": (-1, 0), "d": (1, 0), "w": (0, -1), "s": (0, 1),
                      "A": (-1, 0), "D": (1, 0), "W": (0, -1), "S": (0, 1)}
            if k in keymap:
                if state["mode"] == "over":
                    new_game()
                elif state["mode"] == "paused":
                    toggle_pause()
                if state["mode"] != "running":
                    return "break"
                nd = keymap[k]
                last = state["queue"][-1] if state["queue"] else state["dir"]
                if nd == last or nd == (-last[0], -last[1]):
                    return "break"
                if len(state["queue"]) < 2:
                    state["queue"].append(nd)
                return "break"
            return None

        # ---------------- 界面 ----------------
        stats = tk.Frame(win, bg=Theme.BG_PANEL, highlightthickness=1,
                         highlightbackground=Theme.BORDER)
        stats.pack(fill=tk.X, padx=22, pady=(10, 4))
        for i in range(4):
            stats.grid_columnconfigure(i, weight=1, uniform="snakestat")
        for i, (caption, var, col) in enumerate((
                ("分数", score_var, Theme.ACCENT),
                ("最高分", best_var, Theme.GOLD),
                ("长度", len_var, Theme.BTN_SUCCESS),
                ("等级", level_var, Theme.BTN_PURPLE))):
            cell = tk.Frame(stats, bg=Theme.BG_PANEL)
            cell.grid(row=0, column=i, sticky="nsew", pady=6)
            tk.Label(cell, textvariable=var, font=("Consolas", 14, "bold"),
                     bg=Theme.BG_PANEL, fg=col).pack()
            tk.Label(cell, text=caption, font=(UI_FONT, 8),
                     bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack()

        board_wrap = tk.Frame(win, bg=Theme.BORDER, padx=1, pady=1)
        board_wrap.pack(pady=(4, 2))
        canvas = tk.Canvas(board_wrap, width=W, height=W, bg=board_bg, highlightthickness=0)
        canvas.pack()
        canvas.bind("<Button-1>", lambda e: win.focus_force())

        tk.Label(win, textvariable=hint_var, font=(UI_FONT, 9), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT_DIM).pack(pady=(2, 2))

        ctrl = tk.Frame(win, bg=Theme.BG_MAIN)
        ctrl.pack(pady=(2, 6))
        pause_btn = HoverButton(ctrl, "⏸ 暂停", toggle_pause, Theme.BTN_WARNING,
                                font=(UI_FONT, 10, "bold"), padx=12, pady=8)
        pause_btn.pack(side=tk.LEFT, padx=3)
        HoverButton(ctrl, "🔄 重来", new_game, Theme.BTN_SUCCESS, font=(UI_FONT, 10),
                    padx=12, pady=8).pack(side=tk.LEFT, padx=3)
        wrap_btn = HoverButton(ctrl, "🧱 撞墙", toggle_wrap, Theme.BTN_DEFAULT,
                               font=(UI_FONT, 10), padx=10, pady=8)
        wrap_btn.pack(side=tk.LEFT, padx=3)
        speed_btn = HoverButton(ctrl, "🎯 标准", cycle_speed, Theme.BTN_PRIMARY,
                                font=(UI_FONT, 10), padx=10, pady=8)
        speed_btn.pack(side=tk.LEFT, padx=3)

        win.bind("<KeyPress>", on_key)

        def close_window():
            closed["v"] = True
            cancel_task()
            self._open_windows.discard(win)
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close_window)
        new_game()
        try:
            win.after(80, win.focus_force)
        except Exception:
            pass

    def game_gobang(self):
        win = self.register_window(tk.Toplevel())
        win.title("五子棋")
        win.geometry("520x620")
        win.configure(bg=Theme.BG_MAIN)
        win.resizable(False, False)

        board_size, cell, margin = 15, 30, 40
        canvas_size = cell * (board_size - 1) + margin * 2

        canvas = tk.Canvas(win, bg="#ddb888", width=canvas_size, height=canvas_size, highlightthickness=0)
        canvas.pack(pady=8)

        state = {"board": [[0] * board_size for _ in range(board_size)], "turn": 1, "game_over": False, "win_line": []}
        info_frame = tk.Frame(win, bg=Theme.BG_MAIN)
        info_frame.pack(pady=6)

        tip = tk.StringVar(value="⚫ 黑棋落子")
        tip_label = tk.Label(info_frame, textvariable=tip, font=(UI_FONT, 15, "bold"), bg=Theme.BG_MAIN, fg=Theme.TEXT)
        tip_label.pack()

        def restart():
            state["board"] = [[0] * board_size for _ in range(board_size)]
            state["turn"] = 1
            state["game_over"] = False
            state["win_line"] = []
            tip.set("⚫ 黑棋落子")
            tip_label.config(fg=Theme.TEXT)
            canvas.delete("all")
            draw_board()
            canvas.bind("<Button-1>", click)

        HoverButton(info_frame, "🔄 重新开始", restart, Theme.BTN_DEFAULT).pack(pady=4)

        def draw_board():
            for i in range(board_size):
                pos = margin + i * cell
                canvas.create_line(margin, pos, margin + (board_size - 1) * cell, pos, fill="black")
                canvas.create_line(pos, margin, pos, margin + (board_size - 1) * cell, fill="black")
            for r, c in [(3, 3), (3, 11), (11, 3), (11, 11), (7, 7)]:
                x, y = margin + c * cell, margin + r * cell
                canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill="black", outline="black")

        draw_board()

        def check_win(row, col, player):
            directions = [(0, 1), (1, 0), (1, 1), (1, -1)]
            for dr, dc in directions:
                line = [(row, col)]
                r, c = row + dr, col + dc
                while (0 <= r < board_size and 0 <= c < board_size and state["board"][r][c] == player):
                    line.append((r, c)); r += dr; c += dc
                r, c = row - dr, col - dc
                while (0 <= r < board_size and 0 <= c < board_size and state["board"][r][c] == player):
                    line.insert(0, (r, c)); r -= dr; c -= dc
                if len(line) >= 5: return line
            return None

        def click(event):
            if state["game_over"]: return
            col = round((event.x - margin) / cell)
            row = round((event.y - margin) / cell)
            if not (0 <= row < board_size and 0 <= col < board_size): return
            cx, cy = margin + col * cell, margin + row * cell
            if abs(event.x - cx) > cell * 0.45 or abs(event.y - cy) > cell * 0.45: return
            if state["board"][row][col] != 0: return

            player = state["turn"]
            state["board"][row][col] = player
            color = "black" if player == 1 else "white"
            radius = cell // 2 - 3
            canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, fill=color, outline="#555", width=1)

            win_line = check_win(row, col, player)
            if win_line:
                state["game_over"] = True
                winner_name = "黑棋" if player == 1 else "白棋"
                tip.set(f"🎉 {winner_name} 五子连珠，获胜！")
                tip_label.config(fg=Theme.GOLD, font=(UI_FONT, 16, "bold"))
                for (r, c) in win_line:
                    hx, hy = margin + c * cell, margin + r * cell
                    canvas.create_oval(hx - radius - 4, hy - radius - 4, hx + radius + 4, hy + radius + 4, outline=Theme.GOLD, width=3)
                center = canvas_size // 2
                canvas.create_text(center, center - 40, text=f"🎉 {winner_name} 获胜！", font=(UI_FONT, 34, "bold"), fill=Theme.GOLD)
                canvas.create_text(center, center + 15, text="点击「重新开始」再战", font=(UI_FONT, 14), fill="#333333")
                win.after(200, lambda: messagebox.showinfo("🎉 游戏结束", f"{winner_name} 五子连珠，获胜！", parent=win))
                return

            state["turn"] = 2 if player == 1 else 1
            tip.set("⚫ 黑棋落子" if state["turn"] == 1 else "⚪ 白棋落子")
            tip_label.config(fg=Theme.TEXT)

        canvas.bind("<Button-1>", click)

    def game_mine(self):
        win = self.register_window(tk.Toplevel())
        win.title("扫雷")
        win.geometry("380x460")
        win.configure(bg=Theme.BG_MAIN)

        rows, cols, mines = 9, 9, 10
        board = [[0] * cols for _ in range(rows)]
        revealed = [[False] * cols for _ in range(rows)]
        flagged = [[False] * cols for _ in range(rows)]
        game_over = [False]

        placed = 0
        while placed < mines:
            r, c = random.randint(0, rows - 1), random.randint(0, cols - 1)
            if board[r][c] != -1:
                board[r][c] = -1
                placed += 1

        for r in range(rows):
            for c in range(cols):
                if board[r][c] == -1: continue
                count = 0
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        nr, nc = r + dr, c + dc
                        if (0 <= nr < rows and 0 <= nc < cols and board[nr][nc] == -1): count += 1
                board[r][c] = count

        info = tk.Frame(win, bg=Theme.BG_MAIN)
        info.pack(pady=10)
        status_var = tk.StringVar(value="🙂")
        tk.Label(info, textvariable=status_var, font=("Segoe UI Emoji", 24), bg=Theme.BG_MAIN).pack(side=tk.LEFT, padx=10)

        def restart():
            game_over[0] = False
            status_var.set("🙂")
            for r in range(rows):
                for c in range(cols):
                    revealed[r][c] = False
                    flagged[r][c] = False
            nonlocal board
            board = [[0] * cols for _ in range(rows)]
            placed = 0
            while placed < mines:
                r, c = random.randint(0, rows - 1), random.randint(0, cols - 1)
                if board[r][c] != -1:
                    board[r][c] = -1
                    placed += 1
            for r in range(rows):
                for c in range(cols):
                    if board[r][c] == -1: continue
                    count = 0
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            nr, nc = r + dr, c + dc
                            if (0 <= nr < rows and 0 <= nc < cols and board[nr][nc] == -1): count += 1
                    board[r][c] = count
            draw_board()

        HoverButton(info, "🔄", restart, Theme.BTN_DEFAULT, width=3).pack(side=tk.LEFT, padx=10)

        canvas = tk.Canvas(win, bg="#c0c0c0", width=270, height=270, highlightthickness=0)
        canvas.pack(pady=10)

        def draw_board():
            if not canvas.winfo_exists(): return
            canvas.delete("all")
            cell_size = 30
            for r in range(rows):
                for c in range(cols):
                    x, y = c * cell_size, r * cell_size
                    tag = f"cell_{r}_{c}"
                    if game_over[0] and board[r][c] == -1:
                        canvas.create_rectangle(x, y, x + cell_size, y + cell_size, fill="#e74c3c", outline="#999", tags=tag)
                        canvas.create_text(x + 15, y + 15, text="💣", font=("Segoe UI Emoji", 12), tags=tag)
                    elif flagged[r][c]:
                        canvas.create_rectangle(x, y, x + cell_size, y + cell_size, fill="#f39c12", outline="#999", tags=tag)
                        canvas.create_text(x + 15, y + 15, text="🚩", font=("Segoe UI Emoji", 12), tags=tag)
                    elif revealed[r][c]:
                        canvas.create_rectangle(x, y, x + cell_size, y + cell_size, fill="#ecf0f1", outline="#999", tags=tag)
                        if board[r][c] > 0:
                            colors = ['', '#3498db', '#27ae60', '#e74c3c', '#8e44ad', '#d35400', '#16a085', '#2c3e50', '#7f8c8d']
                            canvas.create_text(x + 15, y + 15, text=str(board[r][c]), fill=colors[board[r][c]], font=("Consolas", 13, "bold"), tags=tag)
                    else:
                        canvas.create_rectangle(x, y, x + cell_size, y + cell_size, fill="#bdc3c7", outline="#95a5a6", tags=tag)

                    if not revealed[r][c] and not flagged[r][c] and not game_over[0]:
                        canvas.tag_bind(tag, "<Button-1>", lambda e, rr=r, cc=c: reveal(rr, cc))
                        canvas.tag_bind(tag, "<Button-3>", lambda e, rr=r, cc=c: flag(rr, cc))

        def _reveal(r, c):
            if (r < 0 or r >= rows or c < 0 or c >= cols or revealed[r][c] or flagged[r][c] or board[r][c] == -1): return
            revealed[r][c] = True
            if board[r][c] == 0:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        _reveal(r + dr, c + dc)

        def reveal(r, c):
            if game_over[0] or flagged[r][c]: return
            if board[r][c] == -1:
                game_over[0] = True
                status_var.set("😵")
                draw_board()
                messagebox.showerror("游戏结束", "踩到地雷了！", parent=win)
                return
            _reveal(r, c)
            draw_board()
            if sum(1 for rr in range(rows) for cc in range(cols) if not revealed[rr][cc] and board[rr][cc] != -1) == 0:
                game_over[0] = True
                status_var.set("😎")
                messagebox.showinfo("恭喜", "你赢了！", parent=win)

        def flag(r, c):
            if game_over[0] or revealed[r][c]: return
            flagged[r][c] = not flagged[r][c]
            draw_board()

        draw_board()


    # ====================== 基础应用 ======================
    def file_manager(self):
        win = self.register_window(tk.Toplevel())
        win.title("文件管理器")
        win.geometry("720x460")
        win.configure(bg=Theme.BG_MAIN)

        title = tk.Frame(win, bg=Theme.BG_CARD, height=40)
        title.pack(fill=tk.X)
        title.pack_propagate(False)
        tk.Label(title, text="📁 文件管理器（虚拟磁盘）", font=(UI_FONT, 12, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=15, pady=10)

        main = tk.Frame(win, bg=Theme.BG_MAIN)
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        left = tk.Frame(main, bg=Theme.BG_PANEL)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        listbox = tk.Listbox(left, font=(UI_FONT, 11), bg=Theme.BG_PANEL,
                             fg=Theme.TEXT, selectbackground=Theme.BG_HOVER,
                             selectforeground=Theme.TEXT, relief=tk.FLAT, bd=0,
                             highlightthickness=0)
        listbox.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        right = tk.Frame(main, bg=Theme.BG_MAIN, width=120)
        # 不再关掉几何传播：右侧栏没有显式高度，关掉后会塌成 1px，按钮全看不见
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))

        def refresh():
            if not listbox.winfo_exists(): return
            listbox.delete(0, tk.END)
            try:
                for f in os.listdir(self.DISK_PATH):
                    listbox.insert(tk.END, f"  📄  {f}")
            except Exception: pass

        def get_selected():
            sel = listbox.curselection()
            if not sel: return None
            return listbox.get(sel[0]).replace("📄", "").strip()

        DEFAULT_EXT = ".txt"
        ILLEGAL_CHARS = '\\/:*?"<>|'

        def clean_name(name):
            """去掉路径部分和非法字符，空则返回 None"""
            if not name:
                return None
            name = os.path.basename(name.strip())
            for ch in ILLEGAL_CHARS:
                name = name.replace(ch, "_")
            name = name.strip()
            return name or None

        def normalize_name(name, keep_ext_from=None):
            """没有扩展名时自动补后缀；重命名沿用原文件的后缀"""
            name = clean_name(name)
            if not name:
                return None
            if not os.path.splitext(name)[1]:
                ext = os.path.splitext(keep_ext_from)[1] if keep_ext_from else ""
                name += ext or DEFAULT_EXT
            return name

        def new_file():
            n = simpledialog.askstring("新建文件", "输入文件名（不写后缀默认 .txt）", parent=win)
            n = normalize_name(n)
            if not n:
                return
            if os.path.exists(os.path.join(self.DISK_PATH, n)):
                messagebox.showwarning("提示", f"{n} 已存在", parent=win)
                return
            try:
                open(os.path.join(self.DISK_PATH, n), "w", encoding="utf-8").close()
                refresh()
            except Exception as e:
                messagebox.showerror("错误", str(e), parent=win)

        def rename_file():
            old = get_selected()
            if not old: return
            new = simpledialog.askstring("重命名", "新文件名（不写后缀沿用原后缀）", parent=win)
            new = normalize_name(new, keep_ext_from=old)
            if not new:
                return
            if new == old:
                return
            if os.path.exists(os.path.join(self.DISK_PATH, new)):
                messagebox.showwarning("提示", f"{new} 已存在", parent=win)
                return
            try:
                os.rename(os.path.join(self.DISK_PATH, old),
                          os.path.join(self.DISK_PATH, new))
                refresh()
            except Exception as e:
                messagebox.showerror("错误", str(e), parent=win)

        def del_file():
            name = get_selected()
            if not name: return
            if messagebox.askyesno("删除", f"确认删除 {name}？", parent=win):
                try:
                    os.remove(os.path.join(self.DISK_PATH, name))
                    refresh()
                except Exception as e:
                    messagebox.showerror("错误", str(e), parent=win)

        def open_file():
            name = get_selected()
            if not name: return
            fp = os.path.join(self.DISK_PATH, name)

            w = self.register_window(tk.Toplevel())
            w.title(f"查看 - {name}")
            w.geometry("600x450")
            w.configure(bg=Theme.BG_MAIN)
            st = scrolledtext.ScrolledText(w, font=("Consolas", 10),
                                            bg=Theme.BG_PANEL, fg=Theme.TEXT,
                                            relief=tk.FLAT, bd=0)
            st.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    st.insert(tk.END, f.read())
            except Exception as e:
                st.insert(tk.END, f"读取失败：{e}")
            st.config(state=tk.DISABLED)

        HoverButton(right, "➕ 新建", new_file, Theme.BTN_SUCCESS, width=8).pack(pady=4, fill=tk.X)
        HoverButton(right, "✏️ 重命名", rename_file, Theme.BTN_WARNING, width=8).pack(pady=4, fill=tk.X)
        HoverButton(right, "📂 打开", open_file, Theme.BTN_PRIMARY, width=8).pack(pady=4, fill=tk.X)
        HoverButton(right, "🗑 删除", del_file, Theme.BTN_DANGER, width=8).pack(pady=4, fill=tk.X)
        HoverButton(right, "🔄 刷新", refresh, Theme.BTN_DEFAULT, width=8).pack(pady=4, fill=tk.X)

        listbox.bind("<Double-Button-1>", lambda e: open_file())
        refresh()

    def task_manager(self):
        """📊 任务管理器：性能面板 + 窗口列表"""
        win = self.register_window(tk.Toplevel())
        win.title("📊 任务管理器")
        fit_window(win, 600, 660)
        win.configure(bg=Theme.BG_MAIN)

        # 顶部标题
        header = tk.Frame(win, bg=Theme.BG_CARD, height=50)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="📊 任务管理器", font=(UI_FONT, 12, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.ACCENT).pack(side=tk.LEFT, padx=15)
        tk.Label(header, text="性能 · 进程", font=(UI_FONT, 8),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.LEFT, pady=(4, 0))
        count_var = tk.StringVar(value="窗口 -- 个")
        tk.Label(header, textvariable=count_var, font=(UI_FONT, 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=15)

        # ---------------- 性能面板 ----------------
        perf = tk.Frame(win, bg=Theme.BG_MAIN)
        perf.pack(fill=tk.X, padx=12, pady=(10, 0))

        stats = tk.Frame(perf, bg=Theme.BG_MAIN)
        stats.pack(fill=tk.X)

        CARD_BG = Theme.BG_CARD

        def stat_card(parent, title, color):
            """一块圆角卡片：左侧色条 + 标题 + 大数字 + 说明 + 底部进度条"""
            c = tk.Canvas(parent, bg=Theme.BG_MAIN, highlightthickness=0, height=96, width=150)
            c.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
            st = {"v": "--", "sub": "正在采样…", "pct": 0.0}

            def redraw(*_):
                c.delete("all")
                w, h = c.winfo_width(), c.winfo_height()
                if w <= 1:
                    return
                draw_round_rect(c, 1, 1, w - 1, h - 1, 14,
                                fill=CARD_BG, outline=shade(CARD_BG, 16))
                draw_round_rect(c, 15, 15, 19, 45, 2, fill=color)      # 左侧色条
                c.create_text(29, 20, text=title, anchor="w",
                              fill=Theme.TEXT_DIM, font=(UI_FONT, 9))
                c.create_text(27, 32, text=st["v"], anchor="nw",
                              fill=color, font=(UI_FONT, 16, "bold"))
                c.create_text(27, 62, text=st["sub"], anchor="nw",
                              fill=Theme.TEXT_DIM, font=(UI_FONT, 8))
                bx1, bx2, by = 27, w - 16, h - 12                  # 底部细进度条
                draw_round_rect(c, bx1, by, bx2, by + 5, 2, fill=shade(CARD_BG, -18))
                fw = (bx2 - bx1) * max(0.0, min(100.0, st["pct"])) / 100.0
                if fw > 4:
                    draw_round_rect(c, bx1, by, bx1 + fw, by + 5, 2, fill=color)

            c.bind("<Configure>", redraw)

            def update(v, sub, pct):
                st["v"], st["sub"], st["pct"] = v, sub, pct
                redraw()

            return update

        upd_cpu = stat_card(stats, "CPU 占用", Theme.ACCENT)
        upd_mem = stat_card(stats, "内存占用", "#9b59b6")
        upd_disk = stat_card(stats, "磁盘可用", Theme.GOLD)

        # ---- 曲线卡片：圆角底 + 面积填充 + 最新点高亮 ----
        chart = tk.Canvas(perf, bg=Theme.BG_MAIN, highlightthickness=0, height=104, width=560)
        chart.pack(fill=tk.X, pady=(10, 0))

        chart.bind("<Configure>", lambda e: draw_graph())

        LEG = 74    # 左侧留给刻度，右边留空
        HIST = 60
        cpu_hist, mem_hist = [], []

        def draw_graph():
            chart.delete("all")
            w_, h_ = chart.winfo_width(), chart.winfo_height()
            if w_ <= 1:
                return
            top, bottom = 10, h_ - 18
            draw_round_rect(chart, 1, 1, w_ - 1, h_ - 1, 14,
                            fill=CARD_BG, outline=shade(CARD_BG, 16))
            gx1, gx2 = LEG, w_ - 14
            for pct in (25, 50, 75):
                y = bottom - (bottom - top) * pct / 100.0
                chart.create_line(gx1, y, gx2, y, fill=shade(CARD_BG, -12), dash=(2, 4))
                chart.create_text(gx1 - 10, y, text=str(pct), anchor="e",
                                  fill=Theme.TEXT_DIM, font=(UI_FONT, 7))
            chart.create_line(gx1, bottom, gx2, bottom, fill=shade(CARD_BG, -20))

            span = gx2 - gx1
            step = span / float(HIST - 1)

            def curve(hist, color, stipple):
                if len(hist) < 2:
                    return
                xs = [gx1 + i * step for i in range(len(hist))]
                ys = [bottom - (bottom - top) * min(100.0, v) / 100.0 for v in hist]
                pts = []
                for x, y in zip(xs, ys):
                    pts += [x, y]
                # 面积填充：tkinter 没有 alpha，用 stipple 做出半透明感
                chart.create_polygon(pts + [xs[-1], bottom, xs[0], bottom],
                                     fill=color, outline="", stipple=stipple)
                chart.create_line(*pts, fill=color, width=2, smooth=True)
                chart.create_oval(xs[-1] - 3, ys[-1] - 3, xs[-1] + 3, ys[-1] + 3,
                                  fill=color, outline=shade(color, 40))

            curve(cpu_hist, Theme.ACCENT, "gray25")
            curve(mem_hist, "#9b59b6", "gray25")

            # 底部图例
            chart.create_text(gx1, h_ - 8, text="● CPU", anchor="w",
                              fill=Theme.ACCENT, font=(UI_FONT, 8))
            chart.create_text(gx1 + 56, h_ - 8, text="● 内存", anchor="w",
                              fill="#9b59b6", font=(UI_FONT, 8))
            chart.create_text(gx2, h_ - 8, text="最近 60 秒 · 每秒采样", anchor="e",
                              fill=Theme.TEXT_DIM, font=(UI_FONT, 8))

        def tick():
            try:
                if not win.winfo_exists():
                    return
                m = sys_metrics()
                cpu = m["cpu"]
                if cpu is None:
                    upd_cpu("--", "首次采样，下一秒出数", cpu_hist[-1] if cpu_hist else 0.0)
                    cpu_plot = cpu_hist[-1] if cpu_hist else 0.0
                else:
                    upd_cpu(f"{cpu:.0f}%", f"{os.cpu_count() or 0} 个逻辑核心", cpu)
                    cpu_plot = cpu
                cpu_hist.append(cpu_plot)
                mem_hist.append(m["mem_pct"])
                del cpu_hist[:-HIST], mem_hist[:-HIST]

                if m["mem_total"]:
                    upd_mem(f"{m['mem_pct']:.0f}%",
                            f"{m['mem_used']:.1f} / {m['mem_total']:.1f} GB",
                            m["mem_pct"])
                if m["disk"]:
                    upd_disk(f"{m['disk_free']:.1f} GB",
                             f"{m['disk']} 已用 {m['disk_pct']:.0f}%",
                             m["disk_pct"])
                draw_graph()
                win.after(1000, tick)
            except Exception:
                pass

        win.after(300, tick)

        # ---------------- 窗口列表 ----------------
        list_head = tk.Frame(win, bg=Theme.BG_MAIN)
        list_head.pack(fill=tk.X, padx=14, pady=(10, 0))
        tk.Label(list_head, text="运行中的窗口", font=(UI_FONT, 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        tk.Label(list_head, text="双击可直接结束", font=(UI_FONT, 8),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT)

        list_frame = tk.Frame(win, bg=Theme.BG_PANEL)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 8))

        columns = ("win_id", "title")
        tree = ttk.Treeview(list_frame, columns=columns, show="headings",
                            style="Custom.Treeview", height=5)
        tree.heading("win_id", text="窗口 ID")
        tree.heading("title", text="窗口名称 / 应用名")
        tree.column("win_id", width=100, anchor="center")
        tree.column("title", width=440, anchor="w")

        vsb = ttk.Scrollbar(list_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        def scan_windows():
            """重扫一遍 self._open_windows，列表和窗口计数一起更新。"""
            sel = set(tree.selection())
            for item in tree.get_children():
                tree.delete(item)
            n = 0
            for w in list(self._open_windows):
                if w.winfo_exists():
                    title = w.title() if w.title() else "未命名窗口"
                    if title != self.SYS_NAME and w is not win:   # 主窗口和它自己不列
                        wid = w.winfo_id()
                        tree.insert("", "end", values=(str(wid), title), iid=str(wid))
                        n += 1
            for iid in sel:
                if tree.exists(iid):
                    tree.selection_add(iid)
            count_var.set(f"窗口 {n} 个")

        def kill_process():
            sel = tree.selection()
            if not sel:
                status.set("先在列表里选中一个窗口")
                return
            win_id = int(sel[0])
            target = None
            for w in list(self._open_windows):
                if w.winfo_exists() and w.winfo_id() == win_id:
                    target = w
                    break
            if target is None:
                status.set("这个窗口已经不在了，列表已刷新")
                scan_windows()
                return
            title = target.title() or "未命名窗口"
            if not messagebox.askyesno("结束进程",
                                       f"确定要结束「{title}」吗？\n未保存的内容会丢。",
                                       parent=win):
                status.set(f"已取消，没动「{title}」")
                return
            try:
                handler = getattr(target, "_on_close", None)
                if handler:
                    handler()               # 走正规关闭：先取消定时器再销毁
                else:
                    target.destroy()
            except Exception:
                pass
            self._open_windows.discard(target)
            status.set(f"已结束「{title}」")
            scan_windows()

        # 底部按钮
        bottom = tk.Frame(win, bg=Theme.BG_MAIN)
        bottom.pack(fill=tk.X, padx=10, pady=(0, 8))
        HoverButton(bottom, "🔄 刷新列表", scan_windows, Theme.BTN_PRIMARY).pack(side=tk.LEFT, padx=4)
        HoverButton(bottom, "🛑 结束进程", kill_process, Theme.BTN_DANGER).pack(side=tk.LEFT, padx=4)

        status = tk.StringVar(value="选中一个窗口，点「结束进程」把它关掉")
        tk.Label(win, textvariable=status, font=(UI_FONT, 9), bg=Theme.BG_MAIN,
                 fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, padx=14, pady=(0, 4))

        tree.bind("<Double-Button-1>", lambda e: kill_process())
        scan_windows()


# ======================================================================
# 来自 apps_tools.py
# ======================================================================
"""MiniOS 内置小工具合集：Python 编辑器 / Defender / 更新日志 / 浏览器

原来这四个各自一个文件，合并成一个，更新时少下几个文件。
每部分仍是独立的 mixin，主程序照旧把它们加进继承列表。
"""
import html as html_mod
import io
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import tokenize
import urllib.error
import urllib.parse
import urllib.request
from minios_ui import HoverButton, Theme
from tkinter import filedialog, messagebox

# ======================================================================
# 1. Python 编辑器 PyEditorMixin
# ======================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 关键字高亮。只高亮，不参与运行，所以不用追求完整
KEYWORDS = {
    "False", "None", "True", "and", "as", "assert", "async", "await", "break",
    "class", "continue", "def", "del", "elif", "else", "except", "finally",
    "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
    "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
    "match", "case",
}
BUILTINS = {
    "print", "len", "range", "str", "int", "float", "list", "dict", "set",
    "tuple", "open", "input", "type", "sum", "min", "max", "sorted", "enumerate",
    "zip", "map", "filter", "abs", "round", "isinstance", "super", "self", "cls",
}

TOKEN_RE = re.compile(
    r"""
      (?P<comment>\#[^\n]*)
    | (?P<string>\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
    | (?P<number>\b\d+(?:\.\d+)?\b)
    | (?P<word>\b[A-Za-z_][A-Za-z0-9_]*\b)
    """,
    re.VERBOSE,
)

SUFFIXES = (".py", ".txt", ".json", ".md")
SKIP_DIRS = {"__pycache__", "updates", "archive", "_icons_preview", "mini_system_disk"}


def _rel(path):
    """相对路径优先；跨盘（比如临时目录在 C:）就直接显示绝对路径。"""
    try:
        return _rel(path)
    except Exception:
        return str(path)


class PyEditorMixin:

    def pyeditor(self, path=None):
        win = self.register_window(tk.Toplevel(self.root))
        win.title("💻 Python 编辑器")
        win.geometry("980x680")
        win.configure(bg=Theme.BG_MAIN)
        win.minsize(760, 520)

        state = {"path": None, "dirty": False, "proc": None, "queue": queue.Queue(), "running": False}
        ui = {}

        # ---------------- 顶部工具栏 ----------------
        bar = tk.Frame(win, bg=Theme.BG_CARD, height=52)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)

        tk.Label(bar, text="💻 Python 编辑器", font=(UI_FONT, 14, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=(16, 14))

        def btn(text, color, cmd, width=7):
            b = HoverButton(bar, text=text, color=color, width=width, command=cmd)
            b.pack(side=tk.LEFT, padx=3, pady=11)
            return b

        ui["run_btn"] = btn("▶ 运行", Theme.BTN_SUCCESS, lambda: run(), 8)
        ui["stop_btn"] = btn("■ 停止", Theme.BTN_DANGER, lambda: stop(), 7)
        ui["stop_btn"].config(state=tk.DISABLED)
        btn("新建", Theme.BTN_DEFAULT, lambda: new_file(), 5)
        btn("保存", Theme.BTN_PRIMARY, lambda: save(), 5)
        btn("另存为", Theme.BTN_DEFAULT, lambda: save_as(), 6)
        btn("打开", Theme.BTN_DEFAULT, lambda: open_dialog(), 5)

        ui["title_lbl"] = tk.Label(bar, text="未命名.py（未保存）", font=(UI_FONT, 9),
                                   bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, anchor="e")
        ui["title_lbl"].pack(side=tk.RIGHT, padx=(6, 16))

        # ---------------- 主体：左文件列表 + 右编辑器 ----------------
        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(body, bg=Theme.BG_PANEL, width=190)
        left.pack(side=tk.LEFT, fill=tk.Y)
        left.pack_propagate(False)

        lh = tk.Frame(left, bg=Theme.BG_PANEL)
        lh.pack(fill=tk.X, padx=10, pady=(8, 4))
        tk.Label(lh, text="项目文件", font=(UI_FONT, 9, "bold"),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        HoverButton(lh, text="⟳", color=Theme.BTN_DEFAULT, width=2,
                    command=lambda: refresh_list()).pack(side=tk.RIGHT)

        ui["files"] = tk.Listbox(left, bg=Theme.BG_CARD, fg=Theme.TEXT,
                                 selectbackground=Theme.BG_HOVER, selectforeground=Theme.TEXT,
                                 font=("Consolas", 9), bd=0, highlightthickness=0,
                                 activestyle="none")
        ui["files"].pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        right = tk.Frame(body, bg=Theme.BG_MAIN)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 8), pady=4)

        # 行号 + 文本区
        edit_wrap = tk.Frame(right, bg=Theme.BG_CARD)
        edit_wrap.pack(fill=tk.BOTH, expand=True)

        ui["lines"] = tk.Text(edit_wrap, width=4, padx=6, font=("Consolas", 11),
                              bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM, bd=0,
                              highlightthickness=0, takefocus=0, cursor="arrow")
        ui["lines"].pack(side=tk.LEFT, fill=tk.Y)
        ui["lines"].config(state=tk.DISABLED)

        ui["scroll"] = tk.Scrollbar(edit_wrap, orient=tk.VERTICAL, bg=Theme.BG_PANEL, bd=0)
        ui["scroll"].pack(side=tk.RIGHT, fill=tk.Y)

        ui["text"] = tk.Text(edit_wrap, font=("Consolas", 11), bg=Theme.BG_CARD,
                             fg=Theme.TEXT, insertbackground=Theme.ACCENT,
                             selectbackground=Theme.BG_HOVER, bd=0, relief=tk.FLAT,
                             highlightthickness=0, undo=True, wrap="none",
                             tabs="4c", spacing1=1, spacing3=2, padx=8, pady=6,
                             yscrollcommand=ui["scroll"].set)
        ui["text"].pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ui["scroll"].config(command=lambda *a: (ui["text"].yview(*a), ui["lines"].yview(*a)))

        # 语法高亮配色
        t = ui["text"]
        t.tag_config("kw", foreground="#ff7b92")
        t.tag_config("bi", foreground="#4fd2ff")
        t.tag_config("str", foreground="#9ae66e")
        t.tag_config("com", foreground="#6b7a90")
        t.tag_config("num", foreground="#ffb86c")

        # 输出区
        out_head = tk.Frame(right, bg=Theme.BG_MAIN)
        out_head.pack(fill=tk.X, pady=(6, 2))
        tk.Label(out_head, text="▤ 运行输出", font=(UI_FONT, 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)
        HoverButton(out_head, text="清空", color=Theme.BTN_DEFAULT, width=4,
                    command=lambda: clear_output()).pack(side=tk.RIGHT)

        ui["out"] = tk.Text(right, height=7, font=("Consolas", 10), bg=Theme.BG_PANEL,
                            fg=Theme.TEXT, bd=0, highlightthickness=0, wrap="word",
                            padx=8, pady=6, state=tk.DISABLED)

        # 重新排一次 pack 顺序：pack 是按调用先后分配空间的，先 pack 的优先拿到位置。
        # 所以要让输出区和状态栏先占位，最后才让编辑区吃掉剩余空间，否则它们会被挤出窗口。
        edit_wrap.pack_forget()
        out_head.pack_forget()
        ui["out"].pack(side=tk.BOTTOM, fill=tk.X, padx=(0, 8))
        out_head.pack(side=tk.BOTTOM, fill=tk.X, padx=(0, 8))
        edit_wrap.pack(fill=tk.BOTH, expand=True)

        # 状态栏
        status = tk.Frame(win, bg=Theme.BG_CARD, height=26)
        status.pack(fill=tk.X, side=tk.BOTTOM)
        status.pack_propagate(False)
        ui["status"] = tk.Label(status, text="就绪", font=(UI_FONT, 9),
                               bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, anchor="w")
        ui["status"].pack(side=tk.LEFT, padx=12)
        ui["pos"] = tk.Label(status, text="行 1，列 1", font=("Consolas", 9),
                             bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, anchor="e")
        ui["pos"].pack(side=tk.RIGHT, padx=12)

        # 状态栏也要排在 body 前面 pack，否则会被撑满的 body 挤出可视区
        body.pack_forget()
        body.pack(fill=tk.BOTH, expand=True)

        # ---------------- 小工具 ----------------
        def say(msg):
            ui["status"].config(text=msg)

        def set_dirty(flag):
            state["dirty"] = flag
            name = os.path.basename(state["path"]) if state["path"] else "未命名.py"
            ui["title_lbl"].config(
                text=(f"● {name}" if flag else name) + ("" if state["path"] else "（未保存）"),
                fg=Theme.GOLD if flag else Theme.TEXT_DIM)

        def write_output(text, tag=None):
            ui["out"].config(state=tk.NORMAL)
            ui["out"].insert(tk.END, text, tag or ())
            ui["out"].see(tk.END)
            ui["out"].config(state=tk.DISABLED)

        def clear_output():
            ui["out"].config(state=tk.NORMAL)
            ui["out"].delete("1.0", tk.END)
            ui["out"].config(state=tk.DISABLED)

        # ---------------- 行号同步 ----------------
        def sync_lines(*_):
            content = t.get("1.0", "end-1c")
            count = content.count("\n") + 1
            cur = ui["lines"]
            cur.config(state=tk.NORMAL)
            cur.delete("1.0", tk.END)
            cur.insert("1.0", "\n".join(str(i) for i in range(1, count + 1)))
            cur.config(state=tk.DISABLED)
            cur.yview_moveto(t.yview()[0])
            ui["lines"].config(width=max(3, len(str(count)) + 1))

        # ---------------- 语法高亮 ----------------
        def highlight():
            content = t.get("1.0", "end-1c")
            for tag in ("kw", "bi", "str", "com", "num"):
                t.tag_remove(tag, "1.0", tk.END)
            for m in TOKEN_RE.finditer(content):
                kind = m.lastgroup
                start = f"1.0+{m.start()}c"
                end = f"1.0+{m.end()}c"
                if kind == "comment":
                    t.tag_add("com", start, end)
                elif kind == "string":
                    t.tag_add("str", start, end)
                elif kind == "number":
                    t.tag_add("num", start, end)
                else:
                    word = m.group()
                    if word in KEYWORDS:
                        t.tag_add("kw", start, end)
                    elif word in BUILTINS:
                        t.tag_add("bi", start, end)

        pending = {"id": None}

        def on_modified(event=None):
            sync_lines()
            set_dirty(True)
            if pending["id"]:
                try:
                    win.after_cancel(pending["id"])
                except Exception:
                    pass
            pending["id"] = win.after(320, highlight)

        def on_cursor(event=None):
            try:
                idx = t.index(tk.INSERT).split(".")
                ui["pos"].config(text=f"行 {idx[0]}，列 {int(idx[1]) + 1}")
            except Exception:
                pass

        # ---------------- 文件列表 ----------------
        def scan_files():
            found = []
            for root_dir, dirs, files in os.walk(BASE_DIR):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
                depth = os.path.relpath(root_dir, BASE_DIR).count(os.sep)
                if depth > 1:
                    dirs[:] = []
                    continue
                for f in files:
                    if f.endswith(SUFFIXES):
                        full = os.path.join(root_dir, f)
                        found.append((os.path.relpath(full, BASE_DIR), full))
            found.sort(key=lambda x: (x[0].count(os.sep), x[0].lower()))
            return found

        def refresh_list():
            lb = ui["files"]
            lb.delete(0, tk.END)
            ui["file_paths"] = []
            for rel, full in scan_files():
                lb.insert(tk.END, ("  " if os.sep in rel else "") + rel)
                ui["file_paths"].append(full)
            if state["path"] and state["path"] in ui["file_paths"]:
                idx = ui["file_paths"].index(state["path"])
                lb.selection_clear(0, tk.END)
                lb.selection_set(idx)
                lb.see(idx)

        def confirm_discard():
            if not state["dirty"]:
                return True
            ans = messagebox.askyesnocancel("未保存", "当前文件有改动，先保存吗？", parent=win)
            if ans is None:
                return False
            if ans:
                return save()
            return True

        # ---------------- 打开 / 新建 / 保存 ----------------
        def load(path):
            try:
                with open(path, "rb") as f:
                    raw = f.read()
            except Exception as e:
                messagebox.showerror("打不开", str(e), parent=win)
                return
            for enc in ("utf-8-sig", "utf-8", "gbk"):
                try:
                    content = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                content = raw.decode("utf-8", "replace")
            # Windows 上有些文件是 CRLF，Tk Text 里会多出一个 \r 字符，统一成 \n
            content = content.replace("\r\n", "\n").replace("\r", "\n")
            t.delete("1.0", tk.END)
            t.insert("1.0", content)
            t.edit_reset()
            state["path"] = path
            set_dirty(False)
            sync_lines()
            highlight()
            refresh_list()
            win.title(f"💻 Python 编辑器 — {os.path.basename(path)}")
            say(f"已打开 {_rel(path)}")

        def open_selected():
            sel = ui["files"].curselection()
            if not sel or not getattr(ui, "file_paths", None):
                return
            path = ui["file_paths"][sel[0]]
            if os.path.abspath(path) == os.path.abspath(state["path"] or ""):
                return
            if confirm_discard():
                load(path)

        def new_file():
            if not confirm_discard():
                return
            t.delete("1.0", tk.END)
            t.edit_reset()
            state["path"] = None
            set_dirty(False)
            sync_lines()
            highlight()
            win.title("💻 Python 编辑器")
            say("新建文件，保存时会让你选位置")

        def open_dialog():
            if not confirm_discard():
                return
            p = filedialog.askopenfilename(
                parent=win, initialdir=BASE_DIR, title="打开文件",
                filetypes=[("Python", "*.py"), ("文本", "*.txt *.json *.md"), ("全部", "*.*")])
            if p:
                load(p)

        def do_save(path):
            try:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(t.get("1.0", "end-1c"))
            except Exception as e:
                messagebox.showerror("保存失败", str(e), parent=win)
                return False
            state["path"] = path
            set_dirty(False)
            refresh_list()
            win.title(f"💻 Python 编辑器 — {os.path.basename(path)}")
            say(f"已保存 {_rel(path)}")
            return True

        def save():
            if not state["path"]:
                return save_as()
            return do_save(state["path"])

        def save_as():
            p = filedialog.asksaveasfilename(
                parent=win, initialdir=BASE_DIR, defaultextension=".py",
                initialfile=os.path.basename(state["path"]) if state["path"] else "new_script.py",
                title="保存为",
                filetypes=[("Python", "*.py"), ("文本", "*.txt"), ("全部", "*.*")])
            if not p:
                return False
            return do_save(p)

        # ---------------- 运行 ----------------
        def run():
            if state["running"]:
                return
            if not state["path"]:
                if not save_as():
                    return
            elif state["dirty"]:
                if not save():
                    return
            path = state["path"]

            # 交给 MiniOS Defender 过一遍（没启用就直接放行）
            gate = getattr(self, "defender_gate", None)
            if callable(gate):
                try:
                    if not gate(path):
                        say("已取消运行")
                        return
                except Exception:
                    pass

            clear_output()
            write_output(f"$ python {os.path.basename(path)}\n\n", ("head",))
            say("运行中…")
            ui["run_btn"].config(state=tk.DISABLED)
            ui["stop_btn"].config(state=tk.NORMAL)
            state["running"] = True

            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            flags = 0
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-u", path],
                    cwd=os.path.dirname(path) or BASE_DIR,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    env=env, creationflags=flags,
                )
            except Exception as e:
                say("启动失败")
                write_output(f"[启动失败] {e}\n", ("err",))
                ui["run_btn"].config(state=tk.NORMAL)
                ui["stop_btn"].config(state=tk.DISABLED)
                state["running"] = False
                return
            state["proc"] = proc
            q = state["queue"]

            def reader():
                try:
                    for line in iter(proc.stdout.readline, b""):
                        q.put(line.decode("utf-8", "replace"))
                except Exception as e:
                    q.put(f"[读取输出失败] {e}\n")
                finally:
                    proc.wait()
                    q.put(None)

            threading.Thread(target=reader, daemon=True).start()

        def finish(code):
            state["running"] = False
            state["proc"] = None
            ui["run_btn"].config(state=tk.NORMAL)
            ui["stop_btn"].config(state=tk.DISABLED)
            if code == 0:
                write_output("\n[结束] 程序正常退出（返回码 0）\n", ("ok",))
                say("运行结束，返回码 0")
            elif code is None:
                write_output("\n[已停止]\n", ("err",))
                say("已停止")
            else:
                write_output(f"\n[结束] 返回码 {code}，说明出错了\n", ("err",))
                say(f"运行结束，返回码 {code}")

        def poll():
            q = state["queue"]
            proc_now = state["proc"]
            while True:
                try:
                    item = q.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    if proc_now is not None:
                        finish(proc_now.returncode)
                    break
                write_output(item)
            if win.winfo_exists():
                win.after(80, poll)

        def stop():
            proc = state["proc"]
            if not proc:
                return
            try:
                proc.terminate()
            except Exception:
                pass
            say("正在停止…")

        t.tag_config("head", foreground=Theme.ACCENT)
        t.tag_config("ok", foreground="#7fd87f")
        t.tag_config("err", foreground=Theme.ACCENT2)
        ui["out"].tag_config("head", foreground=Theme.ACCENT)
        ui["out"].tag_config("ok", foreground="#7fd87f")
        ui["out"].tag_config("err", foreground=Theme.ACCENT2)

        # ---------------- 快捷键 / 事件 ----------------
        def on_tab(event):
            t.insert(tk.INSERT, "    ")
            return "break"

        t.bind("<Tab>", on_tab)
        t.bind("<<Modified>>", on_modified)
        t.bind("<KeyRelease>", on_cursor)
        t.bind("<ButtonRelease-1>", on_cursor)
        win.bind("<Control-s>", lambda e: (save(), "break")[1])
        win.bind("<Control-S>", lambda e: (save(), "break")[1])
        win.bind("<Control-n>", lambda e: (new_file(), "break")[1])
        win.bind("<Control-o>", lambda e: (open_dialog(), "break")[1])
        win.bind("<F5>", lambda e: (run(), "break")[1])
        win.bind("<Control-r>", lambda e: (run(), "break")[1])
        ui["files"].bind("<Double-Button-1>", lambda e: open_selected())
        ui["files"].bind("<Return>", lambda e: open_selected())

        def on_close():
            if state["running"] and state["proc"]:
                try:
                    state["proc"].kill()
                except Exception:
                    pass
            if not confirm_discard():
                return
            try:
                win.destroy()
            except Exception:
                pass

        win.protocol("WM_DELETE_WINDOW", on_close)

        # ---------------- 初值 ----------------
        refresh_list()
        if path and os.path.isfile(path):
            load(path)
        else:
            sample = ('# 在这里写点什么，Ctrl+S 保存，F5 运行\n'
                      'print("Hello, MiniOS!")\n')
            t.insert("1.0", sample)
            state["path"] = None
            set_dirty(False)
            sync_lines()
            highlight()
        t.focus_set()
        win.after(80, poll)
        return win


# ======================================================================
# 2. MiniOS Defender（危险写法静态检查）
# ======================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 被保护的系统文件：用户脚本不该去覆盖它们
PROTECTED = ("main_os.py", "updater.py", "app_store.py",
             "apps_core.py", "apps_games.py", "apps_stalker.py",
             "apps_xiaoguo.py",
             "dorm_lan.py",
             "minios_ui.py", "icons_data.py", "icons_data_legacy.py",
             "settings_icons.py", "CHANGELOG.md")

# (规则名, 正则, 级别, 提示)
RULES = [
    ("递归删除", r"\b(shutil\.rmtree|os\.removedirs)\s*\(", "高",
     "会一次性删掉整棵目录树，误删很难恢复"),
    ("执行系统命令", r"\bos\.(system|popen|spawn[a-z]*|startfile)\s*\(", "高",
     "可以把任意命令交给操作系统执行"),
    ("启动外部程序", r"\bsubprocess\.(Popen|run|call|check_call|check_output)\s*\(", "高",
     "能拉起系统里的其它程序"),
    ("动态执行代码", r"\b(eval|exec)\s*\(", "高",
     "把字符串当代码跑，传给它的内容你未必看得懂"),
    ("注册表操作", r"\bwinreg\.", "高",
     "会改 Windows 注册表，影响系统设置"),
    ("底层 API 调用", r"\bctypes\.", "高",
     "直接调 DLL，破坏力没有上限"),
    ("删除或改名文件", r"\bos\.(remove|unlink|rmdir|rename|replace)\s*\(", "中",
     "会删掉或移动磁盘上的文件"),
    ("网络访问", r"\b(socket|requests)\b|urllib\.request", "中",
     "会把数据发到本机以外的地方"),
    ("动态导入", r"\b(__import__|importlib)\s*\(", "中",
     "按字符串加载模块，绕过了 import 的可见性"),
    ("编译源码", r"(?<![\w.])compile\s*\(", "中",
     "通常和 exec 一起用来跑动态代码"),
    ("改写全局名字", r"\b(globals|locals)\s*\(\s*\)", "中",
     "直接操作运行时命名空间，行为难追踪"),
    ("改写环境变量", r"\bos\.environ\s*[\.\[]", "中",
     "会影响本进程以及它拉起的子进程"),
    ("递归上限", r"\bsys\.setrecursionlimit\s*\(", "低",
     "调高容易直接把解释器顶崩"),
    ("多线程 / 多进程", r"\b(threading|multiprocessing|concurrent\.futures)\.", "低",
     "起太多线程会把界面拖住"),
    ("疑似死循环", r"\bwhile\s+True\s*:", "低",
     "没有退出条件的循环会让脚本一直跑"),
]

SEVERITY_ORDER = {"高": 3, "中": 2, "低": 1}
SEVERITY_COLOR = {"高": "#ff6b81", "中": "#ffb86c", "低": "#7fd87f"}

OPEN_CALL = re.compile(
    r"open\s*\(\s*[frbu]*\s*(?:['\"]([^'\"]+)['\"])"
    r"\s*(?:,\s*(?:mode\s*=\s*)?['\"]([^'\"]*)['\"])?"
)


def mask_source(src):
    """把注释和字符串内容替换成空格（保留换行），剩下的就是"真代码"。

    这样文档字符串里写一句 os.system 不会误报，同时行号位置完全不变。
    """
    chars = list(src)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type not in (tokenize.STRING, tokenize.COMMENT):
                continue
            (sr, sc), (er, ec) = tok.start, tok.end
            lines = src.splitlines(True)
            # 逐行抹掉 [sc, ec) 区间
            for ln in range(sr, er + 1):
                if ln - 1 >= len(lines):
                    break
                base = sum(len(x) for x in lines[:ln - 1])
                start = base + (sc if ln == sr else 0)
                end = base + (ec if ln == er else len(lines[ln - 1]))
                for i in range(start, min(end, len(chars))):
                    if chars[i] != "\n":
                        chars[i] = " "
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return "".join(chars)


def scan_source(src):
    """返回 [{'rule','severity','line','snippet','hint','category'}]"""
    findings = []
    masked = mask_source(src)
    lines = src.splitlines()

    def add(rule, severity, line_no, snippet, hint, category="代码"):
        item = {
            "rule": rule, "severity": severity, "line": line_no,
            "snippet": (snippet or "").strip()[:110], "hint": hint,
            "category": category,
        }
        for old in findings:
            if old["line"] == line_no and old["rule"] == rule:
                return
        findings.append(item)

    for rule, pattern, severity, hint in RULES:
        for m in re.finditer(pattern, masked):
            line_no = masked.count("\n", 0, m.start()) + 1
            add(rule, severity, line_no, lines[line_no - 1] if line_no <= len(lines) else "", hint)

    # 单独处理：覆盖系统自身文件（文件名在字符串里，上一步被抹掉了）
    # v2.6.1：先把路径解析成真实落点再判断——不然写 `../../../../Windows/...`
    # 只按字面看永远"只是带了个 .."，等于门口贴纸条。
    for m in OPEN_CALL.finditer(src):
        path, mode = m.group(1) or "", m.group(2) or "r"
        if not any(ch in mode for ch in "wax+"):
            continue
        line_no = src.count("\n", 0, m.start()) + 1
        raw = path.replace("\\", "/")
        base = os.path.basename(raw)
        tip = lines[line_no - 1] if line_no <= len(lines) else ""
        resolved = _resolve_target(raw)

        # 1) 落点在 MiniOS 目录里且是系统模块
        in_home = resolved.upper().startswith(BASE_DIR.upper().replace("\\", "/"))
        if in_home and base in PROTECTED:
            add("覆盖系统文件", "高", line_no, tip,
                f"会覆盖系统模块 {base}，写坏了整个系统可能起不来", "文件")
        # 2) 落点在 Windows / Program Files / 盘符根目录
        elif _is_system_target(resolved):
            add("写入系统目录", "高", line_no, tip,
                f"解析后的真实落点是 {resolved}，属于系统目录区域", "文件")
        # 3) 带 .. 但落点没到危险区，只是跳出了当前目录
        elif ".." in raw.split("/"):
            add("跳目录写入", "中", line_no, tip,
                f"路径里带 ..，解析后写到 {resolved}，已经跳出当前目录", "文件")
        # 4) 原始路径就是盘符根
        elif re.match(r"^(?:[A-Za-z]:[^/]?$|/)[^/]*$", raw):
            add("写盘符根目录", "中", line_no, tip,
                "直接往盘符根目录写文件，容易顶掉系统文件", "文件")

    findings.sort(key=lambda x: (-SEVERITY_ORDER.get(x["severity"], 0), x["line"]))
    return findings


SYS_ROOTS = ("WINDOWS", "PROGRAM FILES", "PROGRAM FILES (X86)", "PROGRAMDATA")


def _resolve_target(raw):
    """把脚本里写的路径（可能带 ..、可能是相对 MiniOS 目录的）解析成真实落点。"""
    p = raw.replace("\\", "/")
    try:
        if re.match(r"^[A-Za-z]:", p) or p.startswith("/"):
            full = os.path.normpath(p)
        else:
            full = os.path.normpath(os.path.join(BASE_DIR, p))
    except Exception:
        full = p
    if os.path.isdir(full):
        # 写的是文件夹：看它落在哪个区域就够了
        return full.replace("\\", "/")
    return full.replace("\\", "/")


def _is_system_target(resolved):
    """落点是不是在系统目录 / 盘符根这种一写就出事的地方"""
    up = resolved.upper().replace("/", "\\")
    if re.match(r"^[A-Za-z]:\\$", up):
        return True
    for root in SYS_ROOTS:
        if re.match(r"^[A-Za-z]:\\" + re.escape(root) + r"(\\|$)", up):
            return True
    return False


def scan_file(path):
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            with open(path, encoding=enc) as f:
                return scan_source(f.read())
        except UnicodeDecodeError:
            continue
        except OSError as e:
            return [{"rule": "读取失败", "severity": "低", "line": 0,
                     "snippet": "", "hint": str(e), "category": "文件"}]
    return []


def summarize(findings):
    if not findings:
        return "没有发现可疑写法"
    counts = {}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    parts = [f"{k}危 {v} 处" for k, v in
             sorted(counts.items(), key=lambda x: -SEVERITY_ORDER.get(x[0], 0))]
    return "，".join(parts)


class DefenderMixin:
    """主程序继承后拿到 defender() 窗口和 defender_gate() 运行前检查"""

    def defender_enabled(self):
        return bool(self.prefs.get("defender_enabled", False))

    def defender_mode(self):
        return "block" if self.prefs.get("defender_mode") == "block" else "warn"

    def defender_gate(self, path):
        """运行前检查。返回 True 表示可以继续运行。"""
        if not self.defender_enabled():
            return True
        findings = scan_file(path)
        if not findings:
            return True
        high = [f for f in findings if f["severity"] == "高"]
        lines = "\n".join(
            f"  第{f['line']}行  [{f['severity']}] {f['rule']} —— {f['hint']}"
            for f in findings[:8])
        more = "" if len(findings) <= 8 else f"\n  …还有 {len(findings) - 8} 处"
        body = (f"文件：{os.path.basename(path)}\n"
                f"扫描结果：{summarize(findings)}\n\n{lines}{more}")

        if high and self.defender_mode() == "block":
            from tkinter import messagebox
            messagebox.showerror(
                "MiniOS Defender 已拦截",
                body + "\n\n当前是「拦截」模式，危险写法（高危）不允许直接运行。\n"
                       "确实要跑就先去设置中心把 Defender 关掉或改成「提示」。",
                parent=self.root)
            return False

        from tkinter import messagebox
        return messagebox.askyesno(
            "MiniOS Defender 提醒",
            body + "\n\nDefender 只做了静态检查，没有运行代码。确定继续吗？",
            parent=self.root)

    def defender(self):
        """🛡️ Defender 主界面：看状态、扫项目、扫单个文件"""
        win = self.register_window(tk.Toplevel(self.root))
        win.title("🛡️ MiniOS Defender")
        win.geometry("760x600")
        win.configure(bg=Theme.BG_MAIN)

        header = tk.Frame(win, bg=Theme.BG_CARD, height=56)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="🛡️ MiniOS Defender", font=(UI_FONT, 15, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=12)
        state_lbl = tk.Label(header, text="", font=(UI_FONT, 9),
                             bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        state_lbl.pack(side=tk.RIGHT, padx=18)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=(12, 10))

        stat = tk.Frame(body, bg=Theme.BG_PANEL)
        stat.pack(fill=tk.X)
        tk.Label(stat, text="运行 Python 代码前的静态检查：只读代码，不执行、不改文件。",
                 font=(UI_FONT, 9), bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM,
                 anchor="w", justify="left").pack(fill=tk.X, padx=12, pady=(8, 2))

        btn_row = tk.Frame(stat, bg=Theme.BG_PANEL)
        btn_row.pack(fill=tk.X, padx=10, pady=(4, 10))

        def refresh_state():
            on = self.defender_enabled()
            mode = "拦截" if self.defender_mode() == "block" else "提示"
            state_lbl.config(
                text=(f"● 已启用（{mode}）" if on else "○ 未启用（去设置中心打开）"),
                fg=Theme.BTN_SUCCESS if on else Theme.TEXT_DIM)
            toggle_btn.config(text="停用检查" if on else "启用检查")

        def toggle():
            self.prefs["defender_enabled"] = not self.defender_enabled()
            self.save_settings()
            refresh_state()
            self.toast("Defender " + ("已启用" if self.defender_enabled() else "已停用"),
                       icon="🛡️")

        toggle_btn = HoverButton(btn_row, text="启用检查", color=Theme.BTN_PRIMARY,
                                 width=9, command=toggle)
        toggle_btn.pack(side=tk.LEFT, padx=(2, 6))

        def set_mode(v):
            self.prefs["defender_mode"] = v
            self.save_settings()
            refresh_state()
            write(f"模式已切换为：{'拦截（高危直接不许运行）' if v == 'block' else '提示（弹窗提醒后可继续）'}\n")

        HoverButton(btn_row, text="提示模式", color=Theme.BTN_WARNING, width=8,
                    command=lambda: set_mode("warn")).pack(side=tk.LEFT, padx=3)
        HoverButton(btn_row, text="拦截模式", color=Theme.BTN_DANGER, width=8,
                    command=lambda: set_mode("block")).pack(side=tk.LEFT, padx=3)

        def scan_project():
            clear()
            total, hit, high = 0, 0, 0
            write("▤ 扫描整个 MiniOS 目录…\n\n", "head")
            for root_dir, dirs, files in os.walk(BASE_DIR):
                dirs[:] = [d for d in dirs if d not in
                           ("__pycache__", "updates", "archive", "_icons_preview", "mini_system_disk")]
                for name in sorted(files):
                    if not name.endswith(".py"):
                        continue
                    total += 1
                    path = os.path.join(root_dir, name)
                    findings = scan_file(path)
                    if not findings:
                        continue
                    hit += 1
                    rel = os.path.relpath(path, BASE_DIR)
                    write(f"◆ {rel}　{summarize(findings)}\n", "file")
                    for f in findings[:6]:
                        high += 1 if f["severity"] == "高" else 0
                        write(f"    第{f['line']}行 [{f['severity']}] {f['rule']}：{f['snippet']}\n",
                              "高" if f["severity"] == "高" else ("中" if f["severity"] == "中" else "低"))
                    if len(findings) > 6:
                        write(f"    …还有 {len(findings) - 6} 处\n")
            write(f"\n扫描完成：{total} 个 .py，{hit} 个有命中，高危 {high} 处。\n", "head")

        def scan_one():
            from tkinter import filedialog
            path = filedialog.askopenfilename(parent=win, initialdir=BASE_DIR,
                                              title="选择要扫描的 .py 文件",
                                              filetypes=[("Python", "*.py"), ("全部", "*.*")])
            if not path:
                return
            clear()
            findings = scan_file(path)
            write(f"▤ {os.path.basename(path)}：{summarize(findings)}\n\n", "head")
            if not findings:
                write("看起来挺干净的。\n")
                return
            for f in findings:
                write(f"第{f['line']}行 [{f['severity']}] {f['rule']}\n", 
                      "高" if f["severity"] == "高" else ("中" if f["severity"] == "中" else "低"))
                write(f"    {f['snippet']}\n    ↳ {f['hint']}\n")

        HoverButton(btn_row, text="扫描项目", color=Theme.BTN_SUCCESS, width=8,
                    command=scan_project).pack(side=tk.LEFT, padx=3)
        HoverButton(btn_row, text="扫描文件", color=Theme.BTN_DEFAULT, width=8,
                    command=scan_one).pack(side=tk.LEFT, padx=3)

        out_head = tk.Frame(body, bg=Theme.BG_MAIN)
        out_head.pack(fill=tk.X, pady=(10, 4))
        tk.Label(out_head, text="▤ 扫描结果", font=(UI_FONT, 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM).pack(side=tk.LEFT)

        out_wrap = tk.Frame(body, bg=Theme.BG_MAIN)
        out_wrap.pack(fill=tk.BOTH, expand=True)
        sb = tk.Scrollbar(out_wrap, orient=tk.VERTICAL)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        out = tk.Text(out_wrap, font=("Consolas", 10), bg=Theme.BG_PANEL, fg=Theme.TEXT,
                      bd=0, highlightthickness=0, wrap="word", padx=10, pady=8,
                      yscrollcommand=sb.set)
        out.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.config(command=out.yview)
        out.tag_config("head", foreground=Theme.ACCENT)
        out.tag_config("file", foreground=Theme.TEXT)
        out.tag_config("高", foreground=SEVERITY_COLOR["高"])
        out.tag_config("中", foreground=SEVERITY_COLOR["中"])
        out.tag_config("低", foreground=SEVERITY_COLOR["低"])

        def write(text, tag=None):
            out.insert(tk.END, text, tag or ())
            out.see(tk.END)

        def clear():
            out.delete("1.0", tk.END)

        HoverButton(out_head, text="清空", color=Theme.BTN_DEFAULT, width=4,
                    command=clear).pack(side=tk.RIGHT)

        refresh_state()
        write("点「扫描项目」看看当前目录里的 .py，或者「扫描文件」挑一个单独查。\n")
        write(f"当前规则 {len(RULES)} 条，另外单独保护 {len(PROTECTED)} 个系统模块不被脚本覆盖。\n")
        return win


# ======================================================================
# 3. 更新日志窗口 ChangelogMixin
# ======================================================================

CHANGELOG_NAME = "CHANGELOG.md"

# "## v2.3 · 2026-11-28" 里的版本号 / 日期
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
HEAD_RE = re.compile(r"^##\s+(.+?)\s*$")
BULLET_RE = re.compile(r"^\s*[-*]\s+(.+?)\s*$")


def root_dir():
    """项目目录：以 main_os.py 所在目录为准，跟着文件走"""
    import main_os
    return os.path.dirname(os.path.abspath(main_os.__file__))


def _clean(text):
    """去掉 markdown 的行内标记，日志窗口里不必显示星号"""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return text.strip()


def parse_changelog(text):
    """CHANGELOG.md → [{'version': 'v2.3', 'date': '2026-11-28', 'items': [...]}]

    以 "## " 开头的是一个版本，下面的 "- " 是条目；
    条目下缩进但不是新条目的行，接到上一条后面。
    """
    versions = []
    cur = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        head = HEAD_RE.match(line)
        if head:
            title = head.group(1).strip()
            date = ""
            m = DATE_RE.search(title)
            if m:
                date = m.group(1)
                title = title.replace(date, "").strip(" ·-|")
            if not title:
                title = "未命名版本"
            cur = {"version": title, "date": date, "items": []}
            versions.append(cur)
            continue
        if cur is None:
            continue        # 首个版本标题之前的说明文字，忽略
        bullet = BULLET_RE.match(line)
        if bullet:
            cur["items"].append(_clean(bullet.group(1)))
        elif cur["items"] and line.startswith((" ", "\t")):
            # 续行：并到上一条，别丢信息
            cur["items"][-1] = cur["items"][-1] + " " + _clean(line)
        elif line.startswith("#"):
            # 其它级别的标题（如分组）当普通一行说明
            cur["items"].append(_clean(line.lstrip("#")))
    return versions


def fallback_versions(rd):
    """没有 CHANGELOG.md 时的兜底：当前 update.json + 本地历史缓存"""
    out = []
    try:
        with open(os.path.join(rd, "update.json"), "r", encoding="utf-8") as f:
            m = json.load(f)
        notes = m.get("notes") or []
        out.append({"version": "v" + str(m.get("version", "?")),
                    "date": "", "items": [_clean(n) for n in notes]})
    except Exception:
        pass
    try:
        with open(os.path.join(rd, "updates", "history.json"), "r", encoding="utf-8") as f:
            h = json.load(f)
        for e in h.get("entries", [])[:8]:
            ver = e.get("version")
            date = (e.get("date") or "")[:10]
            items = [_clean(n) for n in (e.get("notes") or [])]
            msg = (e.get("message") or "").strip()
            if msg and msg not in items:
                items.append(msg)
            out.append({"version": f"v{ver}" if ver else e.get("short", "?"),
                        "date": date, "items": items})
    except Exception:
        pass
    return out


def load_versions(rd=None):
    """返回 (版本列表, 数据来源文字)"""
    rd = rd or root_dir()
    path = os.path.join(rd, CHANGELOG_NAME)
    try:
        with open(path, "r", encoding="utf-8") as f:
            versions = parse_changelog(f.read())
        if versions:
            return versions, CHANGELOG_NAME
    except Exception:
        pass
    return fallback_versions(rd), "update.json + 历史缓存（没有找到 CHANGELOG.md）"


def current_version_text():
    try:
        import main_os
        name = getattr(main_os, "SYS_NAME", "")
        return name.replace("MiniOS Lite", "").strip() or name
    except Exception:
        return ""


class ChangelogMixin:
    """混进主窗口：self.changelog() 打开更新日志"""

    def changelog(self):
        # 已经开着就提到前面，不叠第二个窗
        old = getattr(self, "_changelog_win", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.deiconify()
                    old.lift()
                    old.focus_force()
                    return old
            except Exception:
                pass

        win = self.register_window(tk.Toplevel(self.root))
        self._changelog_win = win
        win.title("📜 更新日志")
        win.geometry("660x640")
        win.minsize(560, 420)
        win.configure(bg=Theme.BG_MAIN)

        header = tk.Frame(win, bg=Theme.BG_CARD, height=58)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="📜 更新日志", font=(UI_FONT, 16, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=13)
        self._cl_cur = tk.StringVar(value="当前 " + (current_version_text() or "?"))
        tk.Label(header, textvariable=self._cl_cur, font=("Consolas", 11, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.ACCENT).pack(side=tk.RIGHT, padx=18)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        self._cl_src = tk.StringVar(value="")
        tk.Label(body, textvariable=self._cl_src, font=(UI_FONT, 8),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(0, 6))

        box = tk.Frame(body, bg=Theme.BG_PANEL)
        box.pack(fill=tk.BOTH, expand=True)
        self._cl_text = tk.Text(
            box, bg=Theme.BG_PANEL, fg=Theme.TEXT, bd=0, relief=tk.FLAT,
            wrap="word", padx=12, pady=10,
            font=(UI_FONT, 10), insertbackground=Theme.TEXT,
            spacing1=1, spacing3=3, cursor="arrow",
        )
        sb = tk.Scrollbar(box, command=self._cl_text.yview)
        self._cl_text.configure(yscrollcommand=sb.set)
        self._cl_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self._cl_text.tag_configure(
            "ver", font=("Consolas", 13, "bold"), foreground=Theme.ACCENT,
            spacing1=14, spacing3=4)
        self._cl_text.tag_configure(
            "date", font=("Consolas", 9), foreground=Theme.TEXT_DIM)
        self._cl_text.tag_configure(
            "latest", font=(UI_FONT, 8, "bold"), foreground=Theme.BTN_SUCCESS)
        self._cl_text.tag_configure(
            "item", font=(UI_FONT, 10), foreground=Theme.TEXT,
            lmargin1=20, lmargin2=38, spacing3=3)
        self._cl_text.tag_configure(
            "none", font=(UI_FONT, 10), foreground=Theme.TEXT_DIM)

        row = tk.Frame(body, bg=Theme.BG_MAIN)
        row.pack(fill=tk.X, pady=(10, 0))
        tk.Button(row, text="🔄 重新读取", command=self.changelog_render,
                  font=(UI_FONT, 10, "bold"), bg=Theme.BTN_DEFAULT, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=11, pady=6
                  ).pack(side=tk.LEFT)
        tk.Button(row, text="🛒 系统更新", command=self._changelog_updater,
                  font=(UI_FONT, 10, "bold"), bg=Theme.BTN_PRIMARY, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=11, pady=6
                  ).pack(side=tk.LEFT, padx=8)
        tk.Button(row, text="关闭", command=lambda: win._on_close(),
                  font=(UI_FONT, 10, "bold"), bg=Theme.BTN_DANGER, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=6, pady=6
                  ).pack(side=tk.RIGHT)

        # 滚轮：只有鼠标在日志区才滚，不抢别的窗口
        self._cl_text.bind("<MouseWheel>", self._changelog_wheel)

        self.changelog_render()
        win.after(120, lambda: self._cl_text.see("1.0"))
        return win

    def _changelog_updater(self):
        try:
            import updater
            updater.open_updater(self)
        except Exception as e:
            try:
                from tkinter import messagebox
                messagebox.showerror("打不开", f"系统更新模块不可用：{e}")
            except Exception:
                pass

    def _changelog_wheel(self, event):
        try:
            self._cl_text.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass
        return "break"

    def changelog_render(self):
        """重新读文件并填进文本框（刷新按钮和打开窗口共用）"""
        t = self._cl_text
        if t is None:
            return
        versions, src = load_versions()
        try:
            self._cl_src.set("来源：" + src)
        except Exception:
            pass
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not versions:
            t.insert("end", "还没有更新日志。\n", "none")
            t.insert("end", "在项目根目录建一个 CHANGELOG.md，按「## v2.4 · 2026-11-28」的"
                            "格式写版本，这里就会自动显示。\n", "none")
            t.configure(state="disabled")
            return
        for i, v in enumerate(versions):
            t.insert("end", v["version"], "ver")
            if i == 0:
                t.insert("end", "  最新", "latest")
            if v["date"]:
                t.insert("end", "  " + v["date"] + "\n", "date")
            else:
                t.insert("end", "\n")
            items = v["items"] or ["（这个版本没写说明）"]
            for item in items:
                t.insert("end", "• " + item + "\n", "item")
        t.configure(state="disabled")


# ======================================================================
# 4. 简易浏览器 BrowserMixin
# ======================================================================

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MiniOS-Browser/1.0"
HOME_TITLE = "MiniOS 浏览器"
SEARCH_URL = "https://cn.bing.com/search?q={q}"
MAX_BYTES = 4 * 1024 * 1024

QUICK_LINKS = [
    ("必应", "https://cn.bing.com/"),
    ("GitHub", "https://github.com/"),
    ("Open-Meteo", "https://open-meteo.com/"),
    ("维基百科", "https://zh.wikipedia.org/"),
]

# 这些标签前后的文字要断开，否则整页挤成一大坨
BLOCK_TAGS = r"br|p|div|li|tr|td|h1|h2|h3|h4|h5|h6|ul|ol|table|section|article|header|footer|pre|blockquote"
DROP_RE = re.compile(r"<(script|style|svg|iframe)[^>]*>.*?</\1>", re.I | re.S)
BLOCK_RE = re.compile(r"</?(%s)[^>]*>" % BLOCK_TAGS, re.I)
TAG_RE = re.compile(r"<[^>]+>")
# 标题里的 emoji 在 h1 字号下会被撑成一大坨，单独剔掉
EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF]")


def clean_title(text):
    text = EMOJI_RE.sub("", text or "")
    text = SPACE_RE.sub(" ", text).strip()
    return text
A_RE = re.compile(r"<a\s[^>]*href=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
CHARSET_RE = re.compile(r"charset=[\"']?([\w-]+)", re.I)
SPACE_RE = re.compile(r"[ \t\u00a0]{2,}")
BLANK_RE = re.compile(r"\n{3,}")


def normalize_url(text):
    """用户输入 → 真正要抓的地址。像关键词就当搜索词。"""
    text = (text or "").strip()
    if not text:
        return HOME_TITLE
    if re.match(r"^https?://", text, re.I):
        return text
    if text == "about:home":
        return HOME_TITLE
    # 带点且没有空格，按域名补协议
    if "." in text and " " not in text:
        return "http://" + text
    return SEARCH_URL.format(q=urllib.parse.quote(text))


def fetch(url, timeout=14):
    """返回 (最终地址, 文本, 编码)——只接受文本页面"""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
        "Accept-Encoding": "identity",      # 不要 gzip，省得解压
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(MAX_BYTES + 1)
        final = resp.geturl()
        ctype = resp.headers.get("Content-Type", "")
        charset = ""
        m = CHARSET_RE.search(ctype)
        if m:
            charset = m.group(1)
    if len(data) > MAX_BYTES:
        raise RuntimeError("页面超过 4MB，太大了，不读了")
    if not (ctype.startswith("text/") or "html" in ctype or "xml" in ctype or not ctype):
        raise RuntimeError(f"这个地址不是网页（{ctype or '未知类型'}），用系统浏览器打开它吧")

    if "html" in ctype or "xml" in ctype or ctype.startswith("text/html"):
        m2 = CHARSET_RE.search(data[:4000].decode("latin-1", "ignore"))
        if m2 and not charset:
            charset = m2.group(1)
    for enc in (charset, "utf-8", "gb18030", "latin-1"):
        if not enc:
            continue
        try:
            return final, data.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    return final, data.decode("utf-8", "replace"), "utf-8"


def html_to_blocks(text):
    """HTML → (标题, [(kind, 文本)], [(文字, 绝对链接)])"""
    title = ""
    m = TITLE_RE.search(text)
    if m:
        title = html_mod.unescape(TAG_RE.sub("", m.group(1))).strip()

    links = []
    for href, label in A_RE.findall(text):
        label = html_mod.unescape(TAG_RE.sub("", label)).strip()
        label = SPACE_RE.sub(" ", label)
        if not label or len(label) > 60:
            continue
        links.append([label, href])

    body = DROP_RE.sub("\n", text)
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    body = BLOCK_RE.sub("\n", body)
    body = TAG_RE.sub("", body)
    body = html_mod.unescape(body)
    body = SPACE_RE.sub(" ", body)
    body = "\n".join(line.strip() for line in body.splitlines())
    body = BLANK_RE.sub("\n\n", body).strip()

    blocks = []
    for para in body.split("\n\n"):
        para = para.strip()
        if len(para) < 2:
            continue
        blocks.append(("p", para))
    return title, blocks, links


class BrowserMixin:
    """混进主窗口：self.browser() 打开浏览器"""

    def browser(self):
        old = getattr(self, "_browser_win", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.deiconify()
                    old.lift()
                    old.focus_force()
                    return old
            except Exception:
                pass

        win = self.register_window(tk.Toplevel(self.root))
        self._browser_win = win
        win.title("🌐 浏览器")
        win.geometry("880x640")
        win.minsize(620, 420)
        win.configure(bg=Theme.BG_MAIN)

        # ---------- 工具条 ----------
        bar = tk.Frame(win, bg=Theme.BG_CARD)
        bar.pack(fill=tk.X)
        self._br_back = self._br_tool(bar, "←", self.browser_back)
        self._br_fwd = self._br_tool(bar, "→", self.browser_forward)
        self._br_reload = self._br_tool(bar, "⟳", self.browser_reload)
        self._br_home = self._br_tool(bar, "🏠", self.browser_home)

        self._br_url = tk.StringVar(value="输入网址或关键词，回车搜索")
        entry_box = tk.Frame(bar, bg=Theme.BG_PANEL,
                             highlightbackground=Theme.BG_HOVER, highlightthickness=1)
        entry_box.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 6), pady=8)
        self._br_entry = tk.Entry(entry_box, textvariable=self._br_url,
                                  font=(UI_FONT, 10), bg=Theme.BG_PANEL,
                                  fg=Theme.TEXT, insertbackground=Theme.ACCENT,
                                  relief=tk.FLAT, bd=0)
        self._br_entry.pack(fill=tk.X, padx=8, pady=5)
        self._br_entry.bind("<Return>", lambda e: self.browser_go())
        self._br_entry.bind("<Control-a>", lambda e: (self._br_entry.select_range(0, "end"), "break")[1])

        tk.Button(bar, text="打开", command=self.browser_go,
                  font=(UI_FONT, 9, "bold"), bg=Theme.BTN_PRIMARY, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=6, pady=4
                  ).pack(side=tk.LEFT, pady=8)
        tk.Button(bar, text="系统浏览器", command=self.browser_external,
                  font=(UI_FONT, 9), bg=Theme.BTN_DEFAULT, fg="#ffffff",
                  relief=tk.FLAT, bd=0, cursor="hand2", width=10, pady=4
                  ).pack(side=tk.LEFT, padx=(6, 10), pady=8)

        # ---------- 正文 ----------
        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 4))
        self._br_text = tk.Text(
            body, bg=Theme.BG_PANEL, fg=Theme.TEXT, bd=0, relief=tk.FLAT,
            wrap="word", padx=14, pady=10, font=(UI_FONT, 10),
            insertbackground=Theme.TEXT, cursor="arrow",
            spacing1=2, spacing3=6, undo=False,
        )
        sb = tk.Scrollbar(body, command=self._br_text.yview, width=10,
                          bg=Theme.BG_CARD, troughcolor=Theme.BG_MAIN,
                          activebackground=Theme.BG_HOVER, bd=0,
                          relief=tk.FLAT, highlightthickness=0)
        self._br_text.configure(yscrollcommand=sb.set)
        self._br_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self._br_text.tag_configure("h1", font=(UI_FONT, 15, "bold"), foreground=Theme.ACCENT,
                                    spacing1=10, spacing3=8)
        self._br_text.tag_configure("p", font=(UI_FONT, 10), foreground=Theme.TEXT,
                                    lmargin1=2, lmargin2=2)
        self._br_text.tag_configure("dim", font=(UI_FONT, 8), foreground=Theme.TEXT_DIM)
        self._br_text.tag_configure("link", font=(UI_FONT, 10), foreground="#7ec8ff",
                                    underline=True)
        self._br_text.tag_configure("sep", font=(UI_FONT, 10), foreground=Theme.TEXT_DIM)

        # ---------- 状态栏 ----------
        self._br_status = tk.StringVar(value="就绪")
        tk.Label(win, textvariable=self._br_status, font=(UI_FONT, 9),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w"
                 ).pack(fill=tk.X, padx=12, pady=(0, 6))

        # ---------- 状态 ----------
        self._br_q = queue.Queue()
        self._br_busy = False
        self._br_push = False
        self._br_history = []
        self._br_pos = -1
        self._br_links = {}
        self._br_link_no = 0
        self._br_page_url = ""
        self._br_text.bind("<Button-1>", self._br_click)
        self._br_text.bind("<MouseWheel>", self._br_wheel)

        self.browser_home()
        win.after(80, self._br_pump)
        return win

    # ------------------------------------------------------------ 小部件
    def _br_tool(self, parent, text, cmd):
        b = tk.Button(parent, text=text, command=cmd,
                      font=(UI_FONT, 11), bg=Theme.BG_CARD, fg=Theme.TEXT,
                      activebackground=Theme.BG_HOVER, activeforeground=Theme.TEXT,
                      relief=tk.FLAT, bd=0, cursor="hand2", width=3, pady=4)
        b.pack(side=tk.LEFT, padx=(2, 0), pady=8)
        b.bind("<Enter>", lambda e, w=b: w.config(bg=Theme.BG_HOVER))
        b.bind("<Leave>", lambda e, w=b: w.config(bg=Theme.BG_CARD))
        return b

    def _br_wheel(self, event):
        try:
            self._br_text.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass
        return "break"

    def _br_click(self, event):
        """点到 link tag 就跳转"""
        try:
            idx = self._br_text.index(f"@{event.x},{event.y}")
            tags = self._br_text.tag_names(idx)
            for name in tags:
                if name.startswith("lk") and name[2:].isdigit():
                    url = self._br_links.get(name)
                    if url:
                        self.browser_open(url, push=True)
                        return "break"
        except Exception:
            pass
        return None

    # ------------------------------------------------------------ 渲染
    def _br_write(self, title, blocks, links, final_url="", note=""):
        t = self._br_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self._br_links = {}
        self._br_link_no = 0

        shown = clean_title(title) or (title or "").strip()

        if shown:
            t.insert("end", shown + "\n", "h1")
        if note:
            t.insert("end", note + "\n", "dim")
        if final_url:
            t.insert("end", final_url + "\n", "dim")

        for kind, para in blocks:
            # 页面自己的大标题已经在最上面显示过了，正文里再来一次很难看
            if clean_title(para) and clean_title(para) == shown:
                continue
            t.insert("end", para + "\n", "p")

        if links:
            t.insert("end", "本页链接（点一下就打开）\n", "sep")
            for label, href in links[:40]:
                name = f"lk{self._br_link_no}"
                self._br_link_no += 1
                self._br_links[name] = href
                t.insert("end", "• " + label + "\n", ("link", name))
        t.configure(state="disabled")
        t.see("1.0")

    def browser_home(self):
        blocks = [
            ("p", "地址栏输入网址（可以不带 http://），或者直接打一句话当搜索词，回车就行。"),
            ("p", "这个浏览器只能读文字和链接，页面样式、图片、需要 JS 的内容都拿不到；"
                  "碰上那种站点，点右上角「系统浏览器」用真实的浏览器打开。"),
            ("p", "下面几个是常用入口："),
        ]
        t = self._br_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self._br_links = {}
        self._br_link_no = 0
        t.insert("end", HOME_TITLE + "\n", "h1")
        for kind, para in blocks:
            t.insert("end", para + "\n\n", "p")
        for label, url in QUICK_LINKS:
            name = f"lk{self._br_link_no}"
            self._br_link_no += 1
            self._br_links[name] = url
            t.insert("end", "• " + label + "  ", ("link", name))
            t.insert("end", url + "\n", "dim")
        t.configure(state="disabled")
        self._br_url.set("")
        self._br_status.set("开始页")
        self._br_page_url = ""

    # ------------------------------------------------------------ 动作
    def browser_go(self):
        url = normalize_url(self._br_url.get())
        if url == HOME_TITLE:
            self.browser_home()
            return
        self.browser_open(url, push=True)

    def browser_open(self, url, push=True):
        if self._br_busy:
            self._br_status.set("上一个页面还没读完，稍等")
            return
        self._br_busy = True
        self._br_push = bool(push)
        self._br_status.set("正在读取 " + url)
        try:
            self._br_url.set(url)
        except Exception:
            pass

        def work():
            t0 = time.time()
            try:
                final, text, enc = fetch(url)
                title, blocks, links = html_to_blocks(text)
                links = [(l, urllib.parse.urljoin(final, h)) for l, h in links]
                self._br_q.put(("ok", final, title, blocks, links, time.time() - t0, enc, url))
            except urllib.error.HTTPError as e:
                self._br_q.put(("err", url, f"HTTP {e.code}（{e.reason}）"))
            except urllib.error.URLError as e:
                self._br_q.put(("err", url, f"连不上：{e.reason}"))
            except Exception as e:
                self._br_q.put(("err", url, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _br_pump(self):
        try:
            while True:
                item = self._br_q.get_nowait()
                self._br_busy = False
                if item[0] == "ok":
                    _, final, title, blocks, links, cost, enc, asked = item
                    if not blocks and not links:
                        blocks = [("p", "这个页面没读出正文（可能整页都是脚本或图片），"
                                       "换「系统浏览器」打开更靠谱。")]
                    self._br_write(title or final, blocks, links, final,
                                   note=f"读取 {cost * 1000:.0f} ms · {enc}")
                    self._br_status.set(f"完成  {final}")
                    self._br_page_url = final
                    if asked != final:
                        self._br_url.set(final)
                    if self._br_push:
                        self._br_history = self._br_history[:self._br_pos + 1]
                        self._br_history.append(final)
                        self._br_pos = len(self._br_history) - 1
                    elif not self._br_history:
                        self._br_history = [final]
                        self._br_pos = 0
                else:
                    _, url, msg = item
                    self._br_status.set("读取失败：" + msg)
                    self._br_write("打不开这个页面", [
                        ("p", msg),
                        ("p", "可以试试：检查代理/网络，或者点「系统浏览器」用真浏览器打开。"),
                    ], [], note=url)
        except queue.Empty:
            pass
        win = getattr(self, "_browser_win", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.after(80, self._br_pump)
            except Exception:
                pass

    def browser_back(self):
        if self._br_pos > 0:
            self._br_pos -= 1
            self.browser_open(self._br_history[self._br_pos], push=False)

    def browser_forward(self):
        if self._br_pos + 1 < len(self._br_history):
            self._br_pos += 1
            self.browser_open(self._br_history[self._br_pos], push=False)

    def browser_reload(self):
        url = self._br_page_url or self._br_url.get().strip()
        if url:
            self.browser_open(url, push=False)

    def browser_external(self):
        url = self._br_page_url or self._br_url.get().strip()
        if not url:
            self._br_status.set("先输入个网址")
            return
        try:
            import webbrowser
            webbrowser.open(normalize_url(url))
            self._br_status.set("已交给系统浏览器：" + url)
        except Exception as e:
            self._br_status.set("调用系统浏览器失败：" + str(e))


# ======================================================================
# 来自 apps_web.py
# ======================================================================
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
DATA_DIR = os.path.join(BASE_DIR, "data")
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    pass
CACHE_PATH = os.path.join(DATA_DIR, "weather_cache.json")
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
        tk.Label(header, text="🌤️ 天气预报", font=(UI_FONT, 16, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=18, pady=12)
        tk.Label(header, text="数据源 Open-Meteo", font=(UI_FONT, 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=18)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=18, pady=12)

        # ---------- 城市输入 ----------
        row = tk.Frame(body, bg=Theme.BG_MAIN)
        row.pack(fill=tk.X)
        city_var = tk.StringVar(value=city_name)
        entry = tk.Entry(row, textvariable=city_var, font=(UI_FONT, 11),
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
        tk.Label(temp_box, textvariable=desc_var, font=(UI_FONT, 11),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT, anchor="w").pack(fill=tk.X)
        detail_var = tk.StringVar(value="")
        tk.Label(temp_box, textvariable=detail_var, font=(UI_FONT, 9),
                 bg=Theme.BG_PANEL, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(4, 0))

        # ---------- 未来几天 ----------
        tk.Label(body, text="未来 7 天", font=(UI_FONT, 9, "bold"),
                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w").pack(fill=tk.X, pady=(14, 6))
        days_frame = tk.Frame(body, bg=Theme.BG_PANEL)
        days_frame.pack(fill=tk.BOTH, expand=True)

        status_var = tk.StringVar(value="")
        tk.Label(body, textvariable=status_var, font=(UI_FONT, 8),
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
                tk.Label(line, text=dt, font=(UI_FONT, 10), bg=bg,
                         fg=Theme.TEXT, width=9, anchor="w").pack(side=tk.LEFT)
                temp_txt = "--" if hi is None or lo is None else \
                    f"{round(float(lo))}° / {round(float(hi))}°"
                tk.Label(line, text=temp_txt, font=("Consolas", 10, "bold"), bg=bg,
                         fg=Theme.ACCENT, width=11, anchor="e").pack(side=tk.LEFT)
                rain_txt = "" if rain is None else f"💧{round(float(rain))}%"
                tk.Label(line, text=rain_txt, font=(UI_FONT, 9), bg=bg,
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
            tk.Label(self._net_tip, text=text, font=(UI_FONT, 9),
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
        tk.Label(header, text="🌐 网络状态", font=(UI_FONT, 14, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(side=tk.LEFT, padx=16, pady=12)
        tk.Label(header, text="每 30 秒自动重测", font=(UI_FONT, 9),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).pack(side=tk.RIGHT, padx=16)

        body = tk.Frame(win, bg=Theme.BG_MAIN)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        self._net_head = tk.Label(body, text="…", font=(UI_FONT, 18, "bold"),
                                  bg=Theme.BG_MAIN, fg=Theme.TEXT, anchor="w")
        self._net_head.pack(fill=tk.X)

        self._net_sub = tk.Label(body, text="", font=(UI_FONT, 9),
                                 bg=Theme.BG_MAIN, fg=Theme.TEXT_DIM, anchor="w")
        self._net_sub.pack(fill=tk.X, pady=(2, 8))

        self._net_list = tk.Text(body, font=("Consolas", 10), bg=Theme.BG_PANEL,
                                 fg=Theme.TEXT, bd=0, highlightthickness=0,
                                 height=6, padx=8, pady=6, wrap="none")
        self._net_list.pack(fill=tk.X)
        self._net_list.tag_config("ok", foreground=STATE_COLOR[STATE_OK])
        self._net_list.tag_config("slow", foreground=STATE_COLOR[STATE_SLOW])
        self._net_list.tag_config("down", foreground=STATE_COLOR[STATE_DOWN])

        tk.Label(body, text="最近 40 次最优延迟", font=(UI_FONT, 9),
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
                       font=(UI_FONT, 9), cursor="hand2").pack(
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
                          font=(UI_FONT, 9))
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
                      fill=Theme.TEXT_DIM, font=(UI_FONT, 8))

    # ------------------------------------------------------------ 系统信息用


# ======================================================================
# 来自 apps_blockly.py
# ======================================================================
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
    tk.Label(head, text="积木编程", font=(UI_FONT, 15, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    tk.Label(head, text="点左侧积木添加 · 拖动不了也没事 · 右键/✕ 删除",
             font=(UI_FONT, 9), bg=C["panel"], fg=C["dim"]).pack(side=tk.LEFT, padx=12)

    status_var = tk.StringVar(value="就绪")

    # ==================== 主区域 ====================
    body = tk.Frame(win, bg=C["bg"])
    body.pack(fill=tk.BOTH, expand=True, padx=8, pady=(6, 2))

    # ---------- 左：工具箱 ----------
    left = tk.Frame(body, bg=C["panel"], width=170)
    left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))
    left.pack_propagate(False)

    tk.Label(left, text="积木工具箱", font=(UI_FONT, 11, "bold"),
             bg=C["panel"], fg=C["text"]).pack(pady=(10, 8))

    # ---------- 中：程序区 ----------
    mid = tk.Frame(body, bg=C["panel"], width=300)
    mid.pack(side=tk.LEFT, fill=tk.BOTH, padx=(0, 6))
    mid.pack_propagate(False)

    mid_head = tk.Frame(mid, bg=C["panel"])
    mid_head.pack(fill=tk.X, padx=8, pady=(8, 4))
    tk.Label(mid_head, text="程序", font=(UI_FONT, 11, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    block_count = tk.Label(mid_head, text="0 块", font=(UI_FONT, 9),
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
                          font=(UI_FONT, 10), bg=C["panel"], fg=C["dim"], justify=tk.CENTER)

    # ---------- 右：舞台 + 日志 ----------
    right = tk.Frame(body, bg=C["panel"])
    right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    stage_head = tk.Frame(right, bg=C["panel"])
    stage_head.pack(fill=tk.X, padx=10, pady=(8, 2))
    tk.Label(stage_head, text="舞台（海龟从这里出发）", font=(UI_FONT, 10, "bold"),
             bg=C["panel"], fg=C["text"]).pack(side=tk.LEFT)
    tk.Label(stage_head, textvariable=status_var, font=(UI_FONT, 9),
             bg=C["panel"], fg=C["accent"]).pack(side=tk.RIGHT)

    stage = tk.Canvas(right, width=480, height=320, bg=C["stage"],
                      highlightthickness=1, highlightbackground=C["border"])
    stage.pack(fill=tk.X, padx=10, pady=(2, 6))

    var_line = tk.Label(right, text="变量：无", font=("Consolas", 9),
                        bg=C["panel"], fg=C["dim"], anchor="w")
    var_line.pack(fill=tk.X, padx=12)

    tk.Label(right, text="运行输出", font=(UI_FONT, 10, "bold"),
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
                          fill="#4a5a78", font=(UI_FONT, 8))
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
        tk.Label(row, text=name, font=(UI_FONT, 10, "bold"),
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
                tk.Label(prow, text=p_name, font=(UI_FONT, 9),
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
              font=(UI_FONT, 9), bg="#7f8c8d", fg="#ffffff", relief=tk.FLAT,
              cursor="hand2", bd=0, pady=4,
              activebackground=C["hover"], activeforeground="#ffffff").pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(2, 8))
    tk.Button(left, text="⭐ 示例：画正方形", command=load_demo,
              font=(UI_FONT, 9), bg=C["card"], fg=C["text"], relief=tk.FLAT,
              cursor="hand2", bd=0, pady=4,
              activebackground=C["hover"], activeforeground="#ffffff").pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=2)
    tk.Frame(left, bg=C["border"], height=1).pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=6)

    for kind in BLOCK_SPEC.keys():
        name, color, _ = BLOCK_SPEC[kind]
        b = tk.Button(left, text=name, command=lambda k=kind: add_block(k),
                      font=(UI_FONT, 10), bg=color, fg="#ffffff",
                      relief=tk.FLAT, cursor="hand2", bd=0, pady=5,
                      activebackground=C["hover"], activeforeground="#ffffff")
        b.pack(fill=tk.X, padx=8, pady=2)

    # 右侧按钮（在 head 里，靠右）
    btn_opts = dict(font=(UI_FONT, 10, "bold"), fg="#ffffff", relief=tk.FLAT,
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
