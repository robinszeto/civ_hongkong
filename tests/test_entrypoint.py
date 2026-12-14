"""main.py: the local preview picks a free loopback port instead of a fixed one."""

import socket
import unittest

import main


def _free_tcp_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FreeLocalPortTest(unittest.TestCase):
    def test_skips_a_busy_port(self):
        busy = _free_tcp_port()
        with socket.socket() as blocker:
            blocker.bind(("127.0.0.1", busy))
            blocker.listen()
            got = main._free_local_port(busy, busy + 20)
            self.assertNotEqual(got, busy)
            self.assertGreater(got, busy)
            # the chosen port is really bindable
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", got))

    def test_fails_when_the_whole_range_is_busy(self):
        busy = _free_tcp_port()
        with socket.socket() as blocker:
            blocker.bind(("127.0.0.1", busy))
            blocker.listen()
            with self.assertRaises(SystemExit):
                main._free_local_port(busy, busy)


if __name__ == "__main__":
    unittest.main()
