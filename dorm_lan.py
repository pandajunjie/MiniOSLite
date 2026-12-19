# -*- coding: utf-8 -*-
"""猛鬼宿舍 · 局域网联机（纯标准库，不碰 tkinter）

房主开一个 TCP 房间（端口从 39010 开始试），同一 Wi-Fi / 手机热点下的朋友填房主 IP、
或者在局域网列表里点一下就能进来；最多 3 位客人（加上房主一共 4 间房）。

协议：TCP 上一行一条 JSON（utf-8，\\n 结尾）
  客人 → 房主  {"op": "hello", "name": "小明"}
              {"op": "act", "act": "bed"}        # 游戏中：bed/door/gun/gun_up/mine/auto
  房主 → 客人  {"op": "welcome", "seat": 1, "host": "房主"}
              {"op": "lobby", "players": [{"seat": 1, "name": "小明"}]}
              {"op": "start"}                    # 房主点了开始 / 重开了一局
              {"op": "state", "s": {...}}        # 约 10 次/秒的快照
              {"op": "toast", "text": "..."}     # 只发给某一个人的操作反馈
              {"op": "deny", "msg": "房间满了"}

线程只负责收发并把消息丢进队列（inbox）；界面在主线程里 poll() 取，绝不在子线程里碰 tkinter。
"""

import json
import os
import queue
import socket
import threading
import time

DEFAULT_PORT = 39010          # 房主 TCP 监听端口（被占用就从 39010 往后试）
DISCOVER_PORT = 39011         # UDP 局域网发现端口
MAX_SEATS = 3                 # 最多 3 位客人
MAGIC = "MINIOS-DORM-LAN"


# ----------------------------------------------------------------------
# 本机 IP / 局域网发现
# ----------------------------------------------------------------------
def local_ips():
    """本机局域网 IPv4 地址（可能有多张网卡，排在最前面的最像 Wi-Fi 地址）"""
    ips = []
    # 1) 对几个外网地址做一次「假 connect」：UDP 不会真的发包，只问系统走哪张网卡
    for probe in ("10.255.255.255", "192.168.1.1", "8.8.8.8"):
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.05)
            s.connect((probe, 1))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
        except OSError:
            pass
        finally:
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
    # 2) 兜底：主机名解析
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def _broadcast_targets():
    """广播地址：全网广播 + 每张网卡的 /24 广播（有的路由器只转发后者）"""
    targets = ["255.255.255.255"]
    for ip in local_ips():
        parts = ip.split(".")
        if len(parts) == 4:
            b = ".".join(parts[:3] + ["255"])
            if b not in targets:
                targets.append(b)
    return targets


def discover_hosts(timeout=1.0, port=DISCOVER_PORT):
    """UDP 广播找同一局域网里开着的猛鬼宿舍房间。

    返回 [{"ip": "192.168.1.5", "port": 39010, "host": "房主昵称", "players": 1}]
    """
    found = {}
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(0.12)
        ping = (MAGIC + "?").encode("utf-8")
        t0 = time.time()
        last_ping = -1.0
        while time.time() - t0 < timeout:
            now = time.time()
            if now - last_ping > 0.28:
                last_ping = now
                for tgt in _broadcast_targets():
                    try:
                        s.sendto(ping, (tgt, port))
                    except OSError:
                        pass
            try:
                data, addr = s.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                info = json.loads(data.decode("utf-8", "replace"))
            except ValueError:
                continue
            if not isinstance(info, dict) or info.get("magic") != MAGIC:
                continue
            key = (addr[0], int(info.get("port", DEFAULT_PORT)))
            found[key] = {
                "ip": addr[0], "port": key[1],
                "host": str(info.get("host", "房主"))[:12],
                "players": int(info.get("players", 0)),
            }
    finally:
        if s is not None:
            try:
                s.close()
            except OSError:
                pass
    return list(found.values())


# ----------------------------------------------------------------------
# 房主端
# ----------------------------------------------------------------------
class HostLink:
    """房主端：TCP 监听 + 群发 + UDP 应答局域网搜索。线程只往 inbox 里丢消息。"""

    def __init__(self, host_name="房主", port=DEFAULT_PORT, discover=True):
        self.host_name = str(host_name or "房主")[:8]
        self.max = MAX_SEATS
        self.inbox = queue.Queue()
        self.seat_count = 0            # 给 UDP 应答用的「房间里现在几个人」
        self._lock = threading.Lock()
        self._conns = {}               # cid -> socket
        self._seq = 0
        self._running = True
        self._srv = None
        self._udp = None
        self.port = None

        last_err = None
        for p in range(int(port), int(port) + 12):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("0.0.0.0", p))
                s.listen(4)
                s.settimeout(0.3)
            except OSError as e:
                last_err = e
                try:
                    s.close()
                except OSError:
                    pass
                continue
            self._srv = s
            self.port = p
            break
        if self._srv is None:
            raise OSError(f"39010~39021 端口都被占用了：{last_err}")

        threading.Thread(target=self._accept_loop, daemon=True).start()

        if discover:
            try:
                u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                u.bind(("", DISCOVER_PORT))
                u.settimeout(0.4)
                self._udp = u
                threading.Thread(target=self._udp_loop, daemon=True).start()
            except OSError:
                self._udp = None      # 端口被占（比如开了两个房）就不应答发现，手动填 IP 照样能连

    # ---------- 对外 ----------
    def alive(self):
        return self._running

    def poll(self):
        """取走 inbox 里所有消息（主线程调用）"""
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                break
        return out

    def send(self, cid, obj):
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            conn = self._conns.get(cid)
        if conn is None:
            return False
        try:
            conn.sendall(data)
            return True
        except OSError:
            return False

    def broadcast(self, obj):
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            conns = list(self._conns.values())
        for conn in conns:
            try:
                conn.sendall(data)
            except OSError:
                pass

    def kick(self, cid):
        with self._lock:
            conn = self._conns.pop(cid, None)
        if conn is not None:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass

    def close(self):
        self._running = False
        with self._lock:
            conns = list(self._conns.values())
            self._conns.clear()
        for conn in conns:
            try:
                conn.close()
            except OSError:
                pass
        for s in (self._srv, self._udp):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
        self._srv = None
        self._udp = None

    # ---------- 线程 ----------
    def _accept_loop(self):
        while self._running:
            srv = self._srv
            if srv is None:
                break
            try:
                conn, _addr = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self._lock:
                if len(self._conns) >= self.max + 2:   # 多留 2 个缓冲，防止被乱连刷爆
                    try:
                        conn.close()
                    except OSError:
                        pass
                    continue
                self._seq += 1
                cid = self._seq
                self._conns[cid] = conn
            threading.Thread(target=self._read_loop, args=(cid, conn),
                             daemon=True).start()

    def _read_loop(self, cid, conn):
        buf = b""
        while self._running:
            try:
                chunk = conn.recv(4096)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    self.inbox.put({"type": "line", "cid": cid, "data": obj})
        with self._lock:
            self._conns.pop(cid, None)
        try:
            conn.close()
        except OSError:
            pass
        self.inbox.put({"type": "gone", "cid": cid})

    def _udp_loop(self):
        while self._running:
            u = self._udp
            if u is None:
                break
            try:
                data, addr = u.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data.startswith(MAGIC.encode("utf-8")):
                continue
            info = {"magic": MAGIC, "port": self.port, "host": self.host_name,
                    "players": int(self.seat_count) + 1}   # 客人 + 房主自己
            try:
                u.sendto(json.dumps(info, ensure_ascii=False).encode("utf-8"), addr)
            except OSError:
                pass


# ----------------------------------------------------------------------
# 客人端
# ----------------------------------------------------------------------
class ClientLink:
    """客人端：连上房主后起一个读线程，把 JSON 消息丢进 inbox。"""

    def __init__(self, host, port=DEFAULT_PORT, timeout=4.0):
        self.host = host
        self.port = int(port)
        self.sock = socket.create_connection((host, self.port), timeout=timeout)
        self.sock.settimeout(None)
        self.inbox = queue.Queue()
        self._lock = threading.Lock()
        self._running = True
        self.closed = False
        threading.Thread(target=self._read_loop, daemon=True).start()

    def send(self, obj):
        if self.closed:
            return False
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            try:
                self.sock.sendall(data)
                return True
            except OSError:
                return False

    def poll(self):
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                break
        return out

    def close(self):
        self._running = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def _read_loop(self):
        buf = b""
        while self._running:
            try:
                chunk = self.sock.recv(8192)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    self.inbox.put(obj)
        self.closed = True
        try:
            self.sock.close()
        except OSError:
            pass
        self.inbox.put({"op": "__closed__"})


def join(host, port, name, timeout=4.0):
    """连房主并报昵称，等 welcome / deny。

    返回 (link, reply)；失败时 link 为 None。
    """
    try:
        link = ClientLink(host, port, timeout=timeout)
    except OSError as e:
        return None, {"op": "deny", "msg": f"连不上 {host}:{port}（{e}）"}
    link.send({"op": "hello", "name": str(name or "")[:8]})
    t0 = time.time()
    early = []                       # welcome 之前先到的 lobby 之类，稍后塞回去
    while time.time() - t0 < timeout:
        try:
            msg = link.inbox.get(timeout=0.1)
        except queue.Empty:
            continue
        op = msg.get("op")
        if op in ("welcome", "deny"):
            for m in early:
                link.inbox.put(m)
            return link, msg
        if op == "__closed__":
            link.close()
            return None, {"op": "deny", "msg": "房主把连接断了"}
        early.append(msg)
    link.close()
    return None, {"op": "deny", "msg": "房主没回应（是不是 IP 填错了，或者被防火墙拦了）"}


# ----------------------------------------------------------------------
# 自测：python dorm_lan.py —— 本机开一个房、用一个客人连进来互发几条
# ----------------------------------------------------------------------
if __name__ == "__main__":
    print("本机 IP：", local_ips())
    host = HostLink("测试房主")
    print("房间开在端口", host.port)
    got = []

    def host_side():            # 模拟房主主循环：收到 hello 就回 welcome
        t0 = time.time()
        while time.time() - t0 < 3 and not got:
            for item in host.poll():
                if item["type"] == "line" and item["data"].get("op") == "hello":
                    got.append(item)
                    host.send(item["cid"], {"op": "welcome", "seat": 1, "host": "测试房主"})
                    host.send(item["cid"], {"op": "toast", "text": "收到，欢迎"})
            time.sleep(0.02)

    threading.Thread(target=host_side, daemon=True).start()
    link, reply = join("127.0.0.1", host.port, "小明")
    print("客人收到：", reply)
    time.sleep(0.2)
    print("房主收到：", got)
    print("客人再收到：", link.poll())
    link.close()
    host.close()
    print("OK")