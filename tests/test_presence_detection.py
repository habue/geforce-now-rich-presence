import os
import tempfile
import unittest

from src.gfn_log_monitor import GFNLogMonitor
from src.gfn_presence_engine import GFNPresenceEngine


class GFNLogMonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.log_path = os.path.join(self.temp_dir.name, "console.log")
        self.monitor = GFNLogMonitor(config_path=os.path.join(self.temp_dir.name, "missing.json"))
        self.monitor.log_path = self.log_path

    def tearDown(self):
        self.monitor.close()
        self.temp_dir.cleanup()

    def test_detects_game_already_running_when_app_starts(self):
        with open(self.log_path, "w", encoding="utf-8") as log_file:
            log_file.write("ApplicationClass Launch game Example Game [session]\n")

        game, is_playing = self.monitor.scan_new_lines()
        self.assertEqual(game, "Example Game")
        self.assertTrue(is_playing)

    def test_new_end_of_session_marker_returns_to_dashboard(self):
        with open(self.log_path, "w", encoding="utf-8") as log_file:
            log_file.write("ApplicationClass Launch game Example Game [session]\n")

        self.monitor.scan_new_lines()
        with open(self.log_path, "a", encoding="utf-8") as log_file:
            log_file.write('{"source":"EndOfSession"}\n')

        game, is_playing = self.monitor.scan_new_lines()
        self.assertEqual(game, "GeForce NOW Dashboard")
        self.assertFalse(is_playing)


class GFNGameNameTests(unittest.TestCase):
    def test_game_title_normalization_ignores_case_spacing_and_trademarks(self):
        engine = object.__new__(GFNPresenceEngine)
        engine.default_id = "fallback-id"
        engine.api_checked_games = set()
        import threading
        engine._game_mappings_lock = threading.RLock()
        engine.game_mappings = {
            "The Witcher™ 3": {
                "name": "The Witcher™ 3",
                "client_id": "known-client-id",
            }
        }

        self.assertEqual(
            engine._get_or_fetch_game_id("  THE   WITCHER 3  "),
            "known-client-id",
        )


if __name__ == "__main__":
    unittest.main()
