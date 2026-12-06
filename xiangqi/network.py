"""局域网真人对战：一台电脑创建房间，另一台输入地址加入。

协议为按行分隔的 UTF-8 JSON。房主是权威方：客户端本地走子只发送，
收到房主回显后才落子；房主校验后应用并广播。
"""
from __future__ import annotations

import json
import random
import socket
import threading
from typing import Any, Dict, Optional, Tuple

from PyQt5.QtCore import QObject, pyqtSignal

from .constants import BLACK, RED, START_FEN

DEFAULT_PORT = 8765
_MAX_LINE = 64 * 1024


class NetworkError(Exception):
    """网络层可展示给用户的错误。"""


def _clean_name(value: Any, fallback: str = "棋手") -> str:
    name = str(value or "").strip()
    name = "".join(ch for ch in name if ch.isprintable())[:20]
    return name or fallback


def _side_name(side: int) -> str:
    return "red" if side == RED else "black"


def _side_value(name: Any) -> int:
    return RED if str(name) == "red" else BLACK


def _enemy(side: int) -> int:
    return BLACK if side == RED else RED


def local_ip() -> str:
    """返回本机局域网 IPv4；失败时回退 127.0.0.1。"""
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.25)
        sock.connect(("8.8.8.8", 80))
        address = sock.getsockname()[0]
        if address and not address.startswith("0."):
            return address
    except OSError:
        pass
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
    try:
        address = socket.gethostbyname(socket.gethostname())
        if address and not address.startswith("127."):
            return address
    except OSError:
        pass
    return "127.0.0.1"


def format_address(host: str, port: int) -> str:
    return f"{host}:{int(port)}"


def parse_address(text: str, default_port: int = DEFAULT_PORT) -> Tuple[str, int]:
    """解析 ``主机:端口``；省略端口时使用默认端口。"""
    raw = str(text or "").strip()
    if not raw:
        raise NetworkError("请输入服务器地址")
    host = raw
    port = int(default_port)
    if raw.startswith("["):
        raise NetworkError("暂不支持 IPv6 地址")
    if ":" in raw:
        host, port_text = raw.rsplit(":", 1)
        try:
            port = int(port_text)
        except ValueError as exc:
            raise NetworkError("端口必须是数字") from exc
    host = host.strip()
    if not host:
        raise NetworkError("请输入服务器地址")
    if not (1 <= port <= 65535):
        raise NetworkError("端口范围应为 1–65535")
    return host, port


def _encode(message: Dict[str, Any]) -> bytes:
    return (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


class NetworkSession(QObject):
    """一次房间会话。

    信号只在 Qt 主线程处理；内部 socket/accept 线程为 daemon。
    """

    peer_joined = pyqtSignal(str)          # 房主：客户端 hello 后
    game_started = pyqtSignal(object)      # 客户端：收到 start
    move_received = pyqtSignal(str, str)   # uci, "red"/"black"
    move_rejected = pyqtSignal(str, str)   # uci, reason
    resigned = pyqtSignal(str)             # "red"/"black"
    peer_left = pyqtSignal(str)            # 对方名称
    error = pyqtSignal(str)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.role = ""                     # "host"/"guest"
        self.name = "棋手"
        self.opponent = ""
        self.address = ""
        self.port = 0
        self._sock: Optional[socket.socket] = None
        self._server: Optional[socket.socket] = None
        self._send_lock = threading.Lock()
        self._closed = False
        self._started = False
        self._peer_joined = False
        self._peer_left_emitted = False
        self._accept_thread: Optional[threading.Thread] = None
        self._reader_thread: Optional[threading.Thread] = None

    @property
    def is_host(self) -> bool:
        return self.role == "host"

    @property
    def is_guest(self) -> bool:
        return self.role == "guest"

    # ------------------------------------------------------------------ host
    def start_host(self, name: str, port: int = DEFAULT_PORT) -> str:
        if self.role:
            raise NetworkError("会话已创建")
        self.role = "host"
        self.name = _clean_name(name)
        self.port = int(port)
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("", self.port))
            server.listen(1)
            server.settimeout(0.5)
        except OSError as exc:
            try:
                server.close()
            except OSError:
                pass
            raise NetworkError(f"无法创建房间：{exc}") from exc

        self._server = server
        self.port = int(server.getsockname()[1])
        self.address = format_address(local_ip(), self.port)
        self._accept_thread = threading.Thread(target=self._accept_loop, name="xiangqi-host", daemon=True)
        self._accept_thread.start()
        return self.address

    def _accept_loop(self) -> None:
        assert self._server is not None
        while not self._closed:
            try:
                client, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                if not self._closed:
                    self._emit_error("房间监听已停止")
                return
            if self._closed:
                try:
                    client.close()
                except OSError:
                    pass
                return
            if self._sock is not None or self._peer_joined:
                # 只允许一位对手
                try:
                    client.sendall(_encode({"type": "error", "message": "房间已满"}))
                except OSError:
                    pass
                try:
                    client.close()
                except OSError:
                    pass
                continue
            try:
                client.settimeout(None)
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            self._sock = client
            self._start_reader()
            return

    # ---------------------------------------------------------------- client
    def connect_to(self, host: str, port: int, name: str) -> None:
        if self.role:
            raise NetworkError("会话已创建")
        host = str(host or "").strip()
        port = int(port)
        if not host:
            raise NetworkError("请输入服务器地址")
        if not (1 <= port <= 65535):
            raise NetworkError("端口范围应为 1–65535")
        self.role = "guest"
        self.name = _clean_name(name)
        self.address = format_address(host, port)
        self.port = port
        threading.Thread(
            target=self._connect_loop,
            args=(host, port),
            name="xiangqi-client",
            daemon=True,
        ).start()

    def _connect_loop(self, host: str, port: int) -> None:
        sock = None
        try:
            sock = socket.create_connection((host, port), timeout=6.0)
            sock.settimeout(None)
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
        except OSError as exc:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            if not self._closed:
                self._emit_error(f"无法连接服务器：{exc}")
            return
        if self._closed:
            try:
                sock.close()
            except OSError:
                pass
            return
        self._sock = sock
        if not self._send({"type": "hello", "name": self.name}):
            return
        self._start_reader()

    # ---------------------------------------------------------------- common
    def _start_reader(self) -> None:
        self._reader_thread = threading.Thread(
            target=self._reader_loop,
            name="xiangqi-peer",
            daemon=True,
        )
        self._reader_thread.start()

    def _reader_loop(self) -> None:
        sock = self._sock
        if sock is None:
            return
        file = None
        try:
            file = sock.makefile("rb")
            while not self._closed:
                line = file.readline(_MAX_LINE + 1)
                if not line:
                    break
                if len(line) > _MAX_LINE:
                    self._emit_error("收到超长消息，连接已关闭")
                    break
                try:
                    message = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if not isinstance(message, dict):
                    continue
                self._handle_message(message)
        except (OSError, ValueError):
            pass
        finally:
            if file is not None:
                try:
                    file.close()
                except OSError:
                    pass
            if not self._closed and not self._peer_left_emitted:
                self._peer_left_emitted = True
                opponent = self.opponent
                self.peer_left.emit(opponent)

    def _handle_message(self, message: Dict[str, Any]) -> None:
        if self._closed:
            return
        kind = str(message.get("type", ""))
        if self.role == "host":
            self._handle_host_message(kind, message)
        else:
            self._handle_guest_message(kind, message)

    def _handle_host_message(self, kind: str, message: Dict[str, Any]) -> None:
        if kind == "hello":
            if self._peer_joined:
                return
            self._peer_joined = True
            self.opponent = _clean_name(message.get("name"), "对手")
            self.peer_joined.emit(self.opponent)
            return
        if not self._peer_joined:
            return
        if kind == "move":
            self._on_move(message)
        elif kind == "resign":
            side = str(message.get("side", ""))
            if side in ("red", "black"):
                self.resigned.emit(side)
        elif kind == "leave":
            self._peer_lost_by_message()

    def _handle_guest_message(self, kind: str, message: Dict[str, Any]) -> None:
        if kind == "start":
            if self._started:
                return
            side = str(message.get("side", ""))
            if side not in ("red", "black"):
                self._emit_error("房主发来的执子信息无效")
                return
            self._started = True
            self.opponent = _clean_name(message.get("opponent"), "对手")
            info = {
                "side": _side_value(side),
                "opponent": self.opponent,
                "initial_fen": str(message.get("initial_fen") or START_FEN),
                "host_side": message.get("host_side", ""),
            }
            self.game_started.emit(info)
        elif kind == "move":
            self._on_move(message)
        elif kind == "resign":
            side = str(message.get("side", ""))
            if side in ("red", "black"):
                self.resigned.emit(side)
        elif kind == "reject":
            uci = str(message.get("uci", ""))
            reason = str(message.get("reason") or "对方未接受这步棋")
            self.move_rejected.emit(uci, reason)
        elif kind == "error":
            self._emit_error(str(message.get("message") or "对方报告了一个错误"))
        elif kind == "leave":
            self._peer_lost_by_message()

    def _on_move(self, message: Dict[str, Any]) -> None:
        uci = str(message.get("uci", ""))
        side = str(message.get("side", ""))
        if len(uci) != 4 or side not in ("red", "black"):
            return
        if not all(uci[i] in "abcdefghi" for i in (0, 2)):
            return
        if not all(uci[i] in "0123456789" for i in (1, 3)):
            return
        self.move_received.emit(uci, side)

    def _peer_lost_by_message(self) -> None:
        if not self._closed and not self._peer_left_emitted:
            self._peer_left_emitted = True
            self.peer_left.emit(self.opponent)

    # ----------------------------------------------------------------- send
    def _send(self, message: Dict[str, Any]) -> bool:
        sock = self._sock
        if sock is None or self._closed:
            return False
        data = _encode(message)
        try:
            with self._send_lock:
                sock.sendall(data)
            return True
        except OSError:
            if not self._closed:
                self._emit_error("发送失败，连接可能已断开")
            return False

    def start_game(self, host_side: Optional[int] = None) -> Dict[str, Any]:
        if self.role != "host":
            raise NetworkError("只有房主可以开始对局")
        if not self._peer_joined or self._started:
            raise NetworkError("对手尚未加入")
        if host_side is None:
            host_side = random.choice((RED, BLACK))
        host_side = RED if host_side == RED else BLACK
        guest_side = _enemy(host_side)
        message = {
            "type": "start",
            "side": _side_name(guest_side),
            "opponent": self.name,
            "host_side": _side_name(host_side),
            "initial_fen": START_FEN,
        }
        ok = self._send(message)
        if not ok:
            raise NetworkError("无法通知对手开始对局")
        self._started = True
        return {
            "side": host_side,
            "opponent": self.opponent,
            "initial_fen": START_FEN,
            "host_side": host_side,
            "guest_side": guest_side,
        }

    def send_move(self, uci: str, side: int) -> bool:
        return self._send({"type": "move", "uci": str(uci), "side": _side_name(side)})

    def send_resign(self, side: int) -> bool:
        return self._send({"type": "resign", "side": _side_name(side)})

    def send_reject(self, uci: str, reason: str) -> bool:
        return self._send({
            "type": "reject",
            "uci": str(uci),
            "reason": str(reason)[:120],
        })

    def send_error(self, message: str) -> bool:
        return self._send({"type": "error", "message": str(message)[:200]})

    def send_leave(self) -> bool:
        return self._send({"type": "leave"})

    # ---------------------------------------------------------------- close
    def close(self, notify: bool = True) -> None:
        if self._closed:
            return
        if notify and self._sock is not None:
            try:
                self.send_leave()
            except Exception:
                pass
        self._closed = True
        sock, server = self._sock, self._server
        self._sock = None
        self._server = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        if server is not None:
            try:
                server.close()
            except OSError:
                pass

    def _emit_error(self, message: str) -> None:
        if not self._closed:
            self.error.emit(str(message))
