"""跨平台局域网联机：JSON Lines + 房主权威。

不依赖 PyQt，可在 Kivy/桌面 Python 中复用。所有回调在后台线程触发，
UI 层负责用 Clock 切回主线程。
"""
from __future__ import annotations

import json
import random
import socket
import threading
from typing import Any, Callable, Dict, Optional, Tuple

from .constants import BLACK, RED

DEFAULT_PORT = 8765


class NetworkError(RuntimeError):
    pass


def local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.4)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def parse_address(text: str, default_port: int = DEFAULT_PORT) -> Tuple[str, int]:
    text = (text or "").strip()
    if not text:
        raise NetworkError("请输入服务器地址")
    if ":" in text:
        host, _, port_text = text.rpartition(":")
        if not host:
            raise NetworkError("地址格式应为 IP:端口")
        try:
            port = int(port_text)
        except ValueError:
            raise NetworkError("端口必须是数字")
    else:
        host, port = text, default_port
    if not (1 <= port <= 65535):
        raise NetworkError("端口范围是 1–65535")
    return host, port


def _clean_name(name: str) -> str:
    text = "".join(ch for ch in str(name or "").strip() if ch not in "\r\n")[:20]
    return text or "棋手"


class NetworkSession:
    def __init__(self):
        self.is_host = False
        self.is_guest = False
        self.local_side: Optional[int] = None
        self.opponent_name = ""
        self.peer_joined: Optional[Callable[[str], None]] = None
        self.game_started: Optional[Callable[[Dict[str, Any]], None]] = None
        self.move_received: Optional[Callable[[str, str], None]] = None
        self.move_rejected: Optional[Callable[[str, str], None]] = None
        self.resigned: Optional[Callable[[str], None]] = None
        self.peer_left: Optional[Callable[[str], None]] = None
        self.error: Optional[Callable[[str], None]] = None
        self._name = "棋手"
        self._sock: Optional[socket.socket] = None
        self._conn: Optional[socket.socket] = None
        self._send_lock = threading.Lock()
        self._closed = False
        self._threads = []

    # ------------------------------------------------------------------ 创建
    def start_host(self, name: str, port: int = DEFAULT_PORT) -> str:
        self.is_host = True
        self.is_guest = False
        self._name = _clean_name(name)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", int(port)))
            sock.listen(1)
        except OSError as exc:
            sock.close()
            raise NetworkError(f"无法监听端口 {port}：{exc}")
        self._sock = sock
        thread = threading.Thread(target=self._accept_loop, name="xq-accept", daemon=True)
        thread.start()
        self._threads.append(thread)
        return f"{local_ip()}:{int(port)}"

    def connect_to(self, host: str, port: int, name: str):
        self.is_guest = True
        self.is_host = False
        self._name = _clean_name(name)
        thread = threading.Thread(target=self._connect_loop, args=(host, int(port)),
                                  name="xq-connect", daemon=True)
        thread.start()
        self._threads.append(thread)

    # ------------------------------------------------------------------ 线程
    def _accept_loop(self):
        try:
            conn, _addr = self._sock.accept()
            self._conn = conn
            line = conn.makefile("r", encoding="utf-8").readline()
            if not line:
                raise NetworkError("连接已关闭")
            self._handle(json.loads(line))
            if self.peer_joined:
                self.peer_joined(self.opponent_name)
            self._read_loop(conn)
        except Exception as exc:
            if not self._closed:
                self._emit_error(f"等待连接失败：{exc}")

    def _connect_loop(self, host: str, port: int):
        try:
            sock = socket.create_connection((host, port), timeout=8)
            sock.settimeout(None)
            self._conn = sock
            self._send({"t": "hello", "name": self._name})
            self._read_loop(sock)
        except Exception as exc:
            if not self._closed:
                self._emit_error(f"无法连接 {host}:{port}：{exc}")

    def _read_loop(self, conn: socket.socket):
        try:
            for line in conn.makefile("r", encoding="utf-8"):
                if self._closed:
                    return
                line = line.strip()
                if not line:
                    continue
                try:
                    self._handle(json.loads(line))
                except Exception:
                    continue
        except Exception as exc:
            if not self._closed:
                self._emit_error(f"连接中断：{exc}")
        finally:
            if not self._closed:
                self._emit_left(self.opponent_name or "对方")

    def _handle(self, msg: dict):
        kind = msg.get("t")
        if kind == "hello":
            self.opponent_name = _clean_name(msg.get("name", "对手"))
            return
        if kind == "start":
            side = msg.get("side", RED)
            self.local_side = RED if side in (RED, "red") else BLACK
            self.opponent_name = _clean_name(msg.get("opponent", self.opponent_name))
            payload = {
                "side": self.local_side,
                "opponent": self.opponent_name,
                "initial_fen": msg.get("initial_fen"),
                "host_side": msg.get("host_side", RED),
            }
            if self.game_started:
                self.game_started(payload)
            return
        if kind == "move":
            uci = str(msg.get("uci", ""))
            side = str(msg.get("side", "red"))
            if self.move_received:
                self.move_received(uci, side)
            return
        if kind == "resign":
            if self.resigned:
                self.resigned(str(msg.get("side", "red")))
            return
        if kind == "reject":
            if self.move_rejected:
                self.move_rejected(str(msg.get("uci", "")), str(msg.get("reason", "对方未接受这步棋")))
            return
        if kind == "error":
            self._emit_error(str(msg.get("message", "联机出现错误")))
            return
        if kind == "leave":
            self._emit_left(self.opponent_name or "对方")

    # ------------------------------------------------------------------ 发送
    def start_game(self, host_side: Optional[int] = None) -> Dict[str, Any]:
        if not self.is_host or self._conn is None:
            raise NetworkError("当前不是房主或连接尚未建立")
        side = RED if host_side == RED else BLACK if host_side == BLACK else random.choice((RED, BLACK))
        guest_side = BLACK if side == RED else RED
        self.local_side = side
        payload = {
            "side": guest_side,
            "opponent": self._name,
            "host_side": side,
            "initial_fen": None,
        }
        self._send({
            "t": "start", "side": guest_side, "opponent": self._name,
            "host_side": side, "initial_fen": None,
        })
        return {"side": side, "opponent": self.opponent_name, "initial_fen": None}

    def send_move(self, uci: str, side) -> bool:
        return self._send({"t": "move", "uci": str(uci), "side": self._side_name(side)})

    def send_resign(self, side) -> bool:
        return self._send({"t": "resign", "side": self._side_name(side)})

    def send_reject(self, uci: str, reason: str) -> bool:
        return self._send({"t": "reject", "uci": str(uci), "reason": str(reason)[:120]})

    def send_error(self, message: str) -> bool:
        return self._send({"t": "error", "message": str(message)[:200]})

    def _side_name(self, side) -> str:
        return "red" if side == RED or side == "red" else "black"

    def _send(self, payload: dict) -> bool:
        conn = self._conn
        if conn is None or self._closed:
            return False
        data = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            with self._send_lock:
                conn.sendall(data)
            return True
        except OSError as exc:
            self._emit_error(f"发送失败：{exc}")
            return False

    # ------------------------------------------------------------------ 关闭
    def close(self, notify: bool = True):
        if self._closed:
            return
        if notify:
            try:
                self._send({"t": "leave"})
            except Exception:
                pass
        self._closed = True
        for sock in (self._conn, self._sock):
            if sock is None:
                continue
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        self._conn = None
        self._sock = None

    def _emit_error(self, message: str):
        if self.error:
            try:
                self.error(message)
            except Exception:
                pass

    def _emit_left(self, name: str):
        if self.peer_left:
            try:
                self.peer_left(name)
            except Exception:
                pass
