import unittest
from unittest.mock import patch

from start import detect_lan_ip, private_ipv4


class LANDetectionTests(unittest.TestCase):
    def test_private_ranges(self):
        for address in ("192.168.4.49", "10.0.0.3", "172.16.0.2", "172.31.255.1"):
            self.assertEqual(private_ipv4(address), address)

    def test_non_private_addresses_rejected(self):
        for address in ("127.0.0.1", "0.0.0.0", "8.8.8.8", "169.254.1.2",
                        "172.32.0.1", "::1", "not-an-ip"):
            with self.subTest(address=address):
                with self.assertRaises(ValueError):
                    private_ipv4(address)

    @patch("start.socket.socket")
    def test_detects_current_route(self, socket_factory):
        probe = socket_factory.return_value.__enter__.return_value
        probe.getsockname.return_value = ("192.168.4.90", 12345)
        self.assertEqual(detect_lan_ip(), "192.168.4.90")
        probe.connect.assert_called_once_with(("192.0.2.1", 9))
        probe.send.assert_not_called()
        probe.sendto.assert_not_called()

    @patch("start.socket.socket")
    def test_missing_route(self, socket_factory):
        probe = socket_factory.return_value.__enter__.return_value
        probe.connect.side_effect = OSError("Network unreachable")
        with self.assertRaisesRegex(ValueError, "No active IPv4 route"):
            detect_lan_ip()

    @patch("start.socket.socket")
    def test_public_route_not_used(self, socket_factory):
        probe = socket_factory.return_value.__enter__.return_value
        probe.getsockname.return_value = ("203.0.113.2", 12345)
        with self.assertRaisesRegex(ValueError, "private LAN address"):
            detect_lan_ip()


if __name__ == "__main__":
    unittest.main()
