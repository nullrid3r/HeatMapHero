import unittest
from unittest.mock import patch

from wifianalizer.wifi_analyzer import WiFiAnalyzer


class LinuxWifiTests(unittest.TestCase):
    def read_link(self, output):
        analyzer = WiFiAnalyzer(interface="wlan0")
        with patch("wifianalizer.wifi_analyzer.subprocess.run") as run:
            run.return_value.stdout = output
            return analyzer._get_linux_wifi_info()

    def test_disconnected_has_no_signal_or_bssid(self):
        info = self.read_link("Not connected.\n")
        self.assertEqual(info["rssi"], "N/A")
        self.assertEqual(info["bssid"], "N/A")

    def test_connected_reads_address_and_signal(self):
        info = self.read_link(
            "Connected to 02:00:00:00:00:01 (on wlan0)\n"
            "\tSSID: Test network\n"
            "\tfreq: 5180\n"
            "\tsignal: -63 dBm\n"
        )
        self.assertEqual(info["bssid"], "02:00:00:00:00:01")
        self.assertEqual(info["rssi"], -63)
        self.assertEqual(info["ssid"], "Test network")

    def test_missing_or_invalid_signal_preserves_connection(self):
        connected = "Connected to 02:00:00:00:00:01 (on wlan0)\n"
        for signal in ("", "signal: unknown\n"):
            with self.subTest(signal=signal):
                info = self.read_link(connected + signal)
                self.assertEqual(info["rssi"], "N/A")
                self.assertEqual(info["bssid"], "02:00:00:00:00:01")

    def test_explicit_zero_is_a_measurement(self):
        info = self.read_link("signal: 0 dBm\n")
        self.assertEqual(info["rssi"], 0)
