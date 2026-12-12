# apps_webview.py
# MiniOS 网页浏览器（WebView2 内核）
#
# 设计要点：
# 1. pywebview 的 start() 强制要求在主线程，无法和 tkinter 的 mainloop 共存，
#    所以浏览器跑在「独立子进程」里：崩了不拖垮 MiniOS，关掉立刻回收内存。
# 2. 全程只维护一个浏览器进程，多个地址栏窗口复用它，避免 300MB+ 重复占用。
# 3. 子进程用本地 socket（127.0.0.1 随机端口）接收指令，MiniOS 侧保留原生地址栏。
# 4. pywebview 未安装时提示一键安装（走清华镜像），装完即可用。

import os
import sys
import json
import socket
import tempfile
import subprocess

from minios_ui import UI_FONT

APP_TITLE = "MiniOS 浏览器"
STATE_FILE = os.path.join(tempfile.gettempdir(), "minios_webview_state.json")
DEFAULT_HOME = "https://www.bing.com"
PIP_MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"


# ==================== 子进程：真正的浏览器窗口 ====================
def _browser_main(url):
    """子进程入口：起一个 WebView2 窗口，并监听本地指令。"""
    import threading
    import webview

    # pywebview 默认把「新窗口打开」的链接丢给系统浏览器（Bing 搜索结果全是 target=_blank 的），
    # 这里关掉，让它们都在本窗口内跳转。
    try:
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    except Exception:
        pass

    win = webview.create_window(
        APP_TITLE, url,
        width=1100, height=760,
        min_size=(640, 420),
        text_select=True,
    )

    def serve():
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(8)
        port = srv.getsockname()[1]
        try:
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "port": port}, f)
        except Exception:
            pass

        def loop():
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    return
                try:
                    data = conn.recv(4096).decode("utf-8", "ignore").strip()
                    conn.sendall(_handle(win, data).encode("utf-8"))
                except Exception as e:
                    try:
                        conn.sendall(("ERR " + str(e)).encode("utf-8"))
                    except Exception:
                        pass
                finally:
                    try:
                        conn.close()
                    except Exception:
                        pass

        threading.Thread(target=loop, daemon=True).start()

    webview.start(serve)
    # 窗口关闭后清理状态文件
    try:
        if os.path.exists(STATE_FILE):
            os.remove(STATE_FILE)
    except Exception:
        pass


def _handle(win, cmd):
    """执行一条指令，返回给调用方的响应文本。"""
    try:
        if cmd.startswith("GOTO "):
            win.load_url(cmd[5:].strip())
            return "OK"
        if cmd == "BACK":
            win.evaluate_js("history.back()")
            return "OK"
        if cmd == "FORWARD":
            win.evaluate_js("history.forward()")
            return "OK"
        if cmd == "RELOAD":
            win.evaluate_js("location.reload()")
            return "OK"
        if cmd == "URL":
            return win.get_current_url() or ""
        if cmd == "TITLE":
            return win.evaluate_js("document.title") or ""
        if cmd == "QUIT":
            for w in __import__("webview").windows:
                try:
                    w.destroy()
                except Exception:
                    pass
            return "OK"
        return "ERR unknown command"
    except Exception as e:
        return "ERR " + str(e)


# ==================== 主进程侧：启动 / 复用 / 通信 ====================
def _read_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return int(d["port"]), int(d["pid"])
    except Exception:
        return None, None


def _send(cmd, timeout=5):
    """向已在运行的浏览器进程发一条指令。成功返回响应文本，失败返回 None。"""
    port, _ = _read_state()
    if not port:
        return None
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        s.sendall(cmd.encode("utf-8"))
        resp = s.recv(65536).decode("utf-8", "ignore")
        s.close()
        return resp
    except Exception:
        return None


def is_running():
    return _send("URL", timeout=2) is not None


def open_webview(main_app, url=None):
    """入口：由 App Store / 桌面图标调用。"""
    url = (url or DEFAULT_HOME).strip()
    if not url.startswith(("http://", "https://", "about:", "file:")):
        url = "https://" + url

    # 已有浏览器进程 -> 复用它（不新开，省 300MB）
    if is_running():
        _send("GOTO " + url)
    else:
        if not _ensure_webview(main_app):
            return
        _spawn(url)

    _open_control_panel(main_app, url)


def _spawn(url):
    """启动浏览器子进程（隐藏控制台）。"""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--browser", url]
    else:
        cmd = [sys.executable, os.path.abspath(__file__), "--browser", url]
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(cmd, creationflags=flags, close_fds=True)


def _ensure_webview(main_app):
    """检查 pywebview 是否可用；不可用时询问是否自动安装。"""
    try:
        import webview  # noqa: F401
        return True
    except Exception:
        pass

    from tkinter import messagebox
    parent = getattr(main_app, "root", None)
    ok = messagebox.askyesno(
        "需要安装组件",
        "网页浏览器需要 pywebview（约 1 MB，另带 pythonnet 等依赖）。\n\n"
        "现在从镜像自动安装吗？装一次以后不用再装。",
        parent=parent,
    )
    if not ok:
        return False
    return _pip_install(parent)


def _pip_install(parent):
    """在后台装 pywebview，并显示进度窗口。"""
    import tkinter as tk
    import threading

    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.title("正在安装 pywebview")
    win.configure(bg="#16213e")
    win.geometry("560x300")
    txt = tk.Text(win, bg="#0d1b2a", fg="#a0a8b8", bd=0, font=("Consolas", 9))
    txt.pack(fill="both", expand=True, padx=10, pady=10)
    state = {"done": False, "ok": False}

    def worker():
        try:
            cmd = [sys.executable, "-m", "pip", "install", "pywebview",
                   "-i", PIP_MIRROR, "--disable-pip-version-check"]
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="ignore",
                                 creationflags=flags)
            for line in p.stdout:
                txt.insert("end", line)
                txt.see("end")
            p.wait()
            state["ok"] = (p.returncode == 0)
        except Exception as e:
            txt.insert("end", f"\n安装失败: {e}\n")
        state["done"] = True

    def watch():
        if state["done"]:
            if state["ok"]:
                txt.insert("end", "\n✅ 安装完成，正在启动浏览器…\n")
                win.after(800, win.destroy)
            else:
                txt.insert("end", "\n❌ 安装失败，请检查网络后重试。\n")
        else:
            win.after(400, watch)

    threading.Thread(target=worker, daemon=True).start()
    win.after(400, watch)

    if parent:
        parent.wait_window(win)
    return state["ok"]


def _open_control_panel(main_app, url):
    """MiniOS 侧的原生地址栏窗口。"""
    import tkinter as tk

    parent = getattr(main_app, "root", None)
    top = tk.Toplevel(parent) if parent else tk.Tk()
    if hasattr(main_app, "register_window"):
        try:
            win = main_app.register_window(top)
        except Exception:
            win = top
    else:
        win = top

    BG, PANEL, CARD = "#1a1a2e", "#16213e", "#0f3460"
    ACCENT, TEXT, DIM = "#00d4ff", "#ffffff", "#a0a8b8"

    win.title("🌐 网页浏览器")
    win.configure(bg=BG)
    win.geometry("820x124")
    win.resizable(True, False)

    bar = tk.Frame(win, bg=PANEL)
    bar.pack(fill="x", padx=10, pady=(12, 6))

    entry_var = tk.StringVar(value=url)

    def act(cmd):
        r = _send(cmd)
        if r is None:
            status_var.set("浏览器窗口已关闭，点「启动」重开")
        elif r.startswith("ERR"):
            status_var.set(r)
        else:
            status_var.set("就绪")

    def goto(*_):
        u = entry_var.get().strip()
        if not u:
            return
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        act("GOTO " + u)

    for label, cmd, wide in (("‹", "BACK", 3), ("›", "FORWARD", 3), ("⟳", "RELOAD", 3)):
        tk.Button(bar, text=label, width=wide, bg=CARD, fg=TEXT, relief="flat",
                  font=("Segoe UI", 11, "bold"), cursor="hand2",
                  command=lambda c=cmd: act(c)).pack(side="left", padx=(0, 4))

    entry = tk.Entry(bar, textvariable=entry_var, bg="#0d1b2a", fg=TEXT,
                     insertbackground=ACCENT, relief="flat", font=("Consolas", 10))
    entry.pack(side="left", fill="x", expand=True, padx=6, ipady=5)
    entry.bind("<Return>", goto)

    tk.Button(bar, text="前往", bg=ACCENT, fg="#08101f", relief="flat",
              font=(UI_FONT, 9, "bold"), cursor="hand2", width=6,
              command=goto).pack(side="left", padx=(4, 0))

    status_var = tk.StringVar(value="浏览器在独立进程中运行，关掉那个窗口即可释放内存")
    tk.Label(win, textvariable=status_var, bg=BG, fg=DIM,
             font=(UI_FONT, 9), anchor="w").pack(fill="x", padx=14)

    foot = tk.Frame(win, bg=BG)
    foot.pack(fill="x", padx=10, pady=8)

    def relaunch():
        _spawn(entry_var.get().strip() or DEFAULT_HOME)
        status_var.set("已重新启动浏览器窗口")

    def close_browser():
        if _send("QUIT") is None:
            status_var.set("浏览器本来就没开")
        else:
            status_var.set("已关闭浏览器，内存已释放")

    tk.Button(foot, text="启动窗口", bg=CARD, fg=TEXT, relief="flat",
              font=(UI_FONT, 9), cursor="hand2",
              command=relaunch).pack(side="left")
    tk.Button(foot, text="关闭浏览器", bg=CARD, fg=TEXT, relief="flat",
              font=(UI_FONT, 9), cursor="hand2",
              command=close_browser).pack(side="left", padx=8)
    tk.Label(foot, text="提示：浏览器是独立进程，不会拖慢 MiniOS",
             bg=BG, fg=DIM, font=(UI_FONT, 8)).pack(side="right")


# ==================== 子进程入口 ====================
if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--browser":
        _browser_main(sys.argv[2])
    else:
        print("这是 MiniOS 的应用模块，请从应用商店启动。")