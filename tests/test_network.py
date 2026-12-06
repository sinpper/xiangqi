"""局域网联机协议测试：同一进程内启动房主与客户端。"""
import socket
import time
import unittest

from PyQt5.QtCore import QCoreApplication

from xiangqi.constants import BLACK, RED
from xiangqi.network import NetworkSession, parse_address


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _wait(app, predicate, timeout=4.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate())


class NetworkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_parse_address(self):
        self.assertEqual(parse_address("192.168.1.5:9000"), ("192.168.1.5", 9000))
        self.assertEqual(parse_address("192.168.1.5"), ("192.168.1.5", 8765))
        self.assertEqual(parse_address("  10.0.0.2:8766 "), ("10.0.0.2", 8766))
        with self.assertRaises(Exception):
            parse_address("")
        with self.assertRaises(Exception):
            parse_address("host:notaport")

    def test_host_guest_start_and_exchange_moves(self):
        app = self.app
        host = NetworkSession()
        guest = NetworkSession()
        port = _free_port()
        state = {"joined": None, "started": None, "host_payload": None,
                 "guest_moves": [], "host_moves": [], "errors": []}

        host.peer_joined.connect(lambda name: state.update(joined=name))
        guest.game_started.connect(lambda payload: state.update(started=payload))
        guest.move_received.connect(lambda uci, side: state["guest_moves"].append((uci, side)))
        host.move_received.connect(lambda uci, side: state["host_moves"].append((uci, side)))
        host.error.connect(state["errors"].append)
        guest.error.connect(state["errors"].append)

        try:
            address = host.start_host("房主", port)
            self.assertIn(str(port), address)
            guest.connect_to("127.0.0.1", port, "客人")
            self.assertTrue(_wait(app, lambda: state["joined"] == "客人"), state["errors"])

            state["host_payload"] = host.start_game(None)
            self.assertTrue(_wait(app, lambda: state["started"] is not None), state["errors"])

            host_payload = state["host_payload"]
            guest_payload = state["started"]
            self.assertIn(guest_payload["side"], (RED, BLACK))
            self.assertEqual(host_payload["side"], BLACK if guest_payload["side"] == RED else RED)
            self.assertEqual(guest_payload["opponent"], "房主")
            self.assertEqual(host_payload["opponent"], "客人")

            host_side = host_payload["side"]
            host_uci = "b2e2" if host_side == RED else "b7e7"
            self.assertTrue(host.send_move(host_uci, host_side))
            self.assertTrue(_wait(app, lambda: bool(state["guest_moves"])))
            self.assertEqual(state["guest_moves"][0][0], host_uci)
            self.assertEqual(state["guest_moves"][0][1], "red" if host_side == RED else "black")

            guest_side = BLACK if host_side == RED else RED
            guest_uci = "h7e7" if guest_side == BLACK else "h2e2"
            self.assertTrue(guest.send_move(guest_uci, guest_side))
            self.assertTrue(_wait(app, lambda: bool(state["host_moves"])))
            self.assertEqual(state["host_moves"][0][0], guest_uci)

            rejected = []
            guest.move_rejected.connect(lambda uci, reason: rejected.append((uci, reason)))
            self.assertTrue(host.send_reject(guest_uci, "还没轮到你走棋"))
            self.assertTrue(_wait(app, lambda: bool(rejected)))
            self.assertEqual(rejected[0], (guest_uci, "还没轮到你走棋"))
        finally:
            host.close(notify=False)
            guest.close(notify=False)


if __name__ == "__main__":
    unittest.main()
