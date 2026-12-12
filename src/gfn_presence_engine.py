import os
import json
import re
import subprocess
import time
import urllib.request
import threading

from pypresence import Presence
from src.gfn_log_monitor import GFNLogMonitor


class GFNPresenceEngine:
    def __init__(
        self,
        config_path="games_config_merged.json",
        default_id="YOUR_DEFAULT_APP_CLIENT_ID",
    ):
        self.config_path = config_path
        self.default_id = default_id
        self.active_status = None
        self.start_time = None
        self.rpc = None
        self.api_checked_games = set()
        self._game_mappings_lock = threading.RLock()

        self.monitor = GFNLogMonitor()

        self.game_mappings = {}
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                loaded_mappings = json.load(f)
            if isinstance(loaded_mappings, dict):
                self.game_mappings = loaded_mappings

        # Refresh the public Discord game catalogue in the background.
        threading.Thread(
            target=self._update_config_from_api,
            daemon=True,
            name="DiscordDetectableAppsRefresh",
        ).start()

    def compute_state(self):
        """Evaluate GeForce NOW state and return (game_name, menu_status)."""
        current_game, _is_playing = self.monitor.scan_new_lines()

        try:
            check_launcher = subprocess.run(
                ["pgrep", "-x", "GeForceNOW"],
                capture_output=True,
                text=True,
            )
            check_streamer = subprocess.run(
                ["pgrep", "-x", "GeForceNOWStreamer"],
                capture_output=True,
                text=True,
            )

            if not check_launcher.stdout.strip() and not check_streamer.stdout.strip():
                if self.active_status is not None:
                    print(
                        "[Engine Update]: GeForce NOW processes completely "
                        "closed. Disconnecting."
                    )
                    self.disconnect()
                return None, "Status: App Closed"

        except (OSError, subprocess.SubprocessError) as e:
            print(f"Process check fallback exception: {e}")

        if current_game != self.active_status:
            self.active_status = current_game
            self.start_time = int(time.time())

            print(
                f"[Engine Update]: Detected status change to "
                f"'{self.active_status}'. Updating presence..."
            )

            if self.rpc:
                try:
                    self.rpc.clear()
                    self.rpc.close()
                except Exception:
                    pass
                finally:
                    self.rpc = None

            target_id = self._get_or_fetch_game_id(self.active_status)

            try:
                self.rpc = Presence(target_id)
                self.rpc.connect()

                if self.active_status == "GeForce NOW Dashboard":
                    self.rpc.update(
                        details="Browsing Games",
                        state="In Launcher",
                        start=self.start_time,
                    )
                else:
                    self.rpc.update(
                        details=self.active_status[:128],
                        state="Streaming on GeForce NOW",
                        start=self.start_time,
                    )

            except Exception as e:
                print(f"Discord IPC bind error: {e}")
                self.rpc = None

        if self.active_status == "GeForce NOW Dashboard":
            return self.active_status, "Status: Browsing Launcher"
        return self.active_status, f"Playing: {self.active_status}"

    def disconnect(self):
        """Clear the Discord activity and reset the current session state."""
        if self.rpc:
            try:
                self.rpc.clear()
            except Exception:
                pass

            try:
                self.rpc.close()
            except Exception:
                pass
            finally:
                self.rpc = None

        self.active_status = None

        try:
            self.monitor.reset()
        except Exception as e:
            print(f"Error resetting log monitor: {e}")

    def re_enable(self):
        """Reset state so presence reconnects on the next timer tick."""
        self.disconnect()

    @staticmethod
    def _normalize_game_name(game_name):
        """Normalize game titles to match mapping entries and trademark marks."""
        if not isinstance(game_name, str):
            return ""
        clean_name = game_name.replace("®", "").replace("™", "")
        return re.sub(r"\s+", " ", clean_name).strip().casefold()

    def _save_game_mappings(self):
        # Take a consistent snapshot while the background catalogue updater
        # and the game lookup path may both update the mapping.
        with self._game_mappings_lock:
            snapshot = dict(self.game_mappings)

        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=4)
        except OSError as e:
            print(f"[Engine API]: Failed to save updated config: {e}")

    def _get_or_fetch_game_id(self, game_name):
        """Find a Discord application ID locally, then in Discord's public catalogue."""
        normalized_game_name = self._normalize_game_name(game_name)

        with self._game_mappings_lock:
            direct_match = self.game_mappings.get(game_name)
            if isinstance(direct_match, dict):
                return direct_match.get("client_id", self.default_id)

            # Snapshot under the same lock used by the background updater.
            mappings_snapshot = tuple(self.game_mappings.items())

            if game_name in self.api_checked_games:
                return self.default_id
            self.api_checked_games.add(game_name)

        for mapped_name, game_data in mappings_snapshot:
            if not isinstance(game_data, dict):
                continue

            candidates = (
                mapped_name,
                game_data.get("name", ""),
                game_data.get("title", ""),
            )
            if any(
                self._normalize_game_name(candidate) == normalized_game_name
                for candidate in candidates
                if isinstance(candidate, str)
            ):
                client_id = game_data.get("client_id")
                if client_id:
                    return client_id

        print(
            f"[Engine API]: Game '{game_name}' not found locally. "
            "Fetching Discord Detectable API..."
        )
        try:
            req = urllib.request.Request(
                "https://discord.com/api/v8/applications/detectable",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))

            for app in data:
                if not isinstance(app, dict):
                    continue
                app_name = app.get("name", "")
                aliases = app.get("aliases", [])
                if not isinstance(app_name, str):
                    continue
                if not isinstance(aliases, list):
                    aliases = []

                matches_name = app_name.casefold() == str(game_name).casefold()
                matches_alias = any(
                    isinstance(alias, str)
                    and alias.casefold() == str(game_name).casefold()
                    for alias in aliases
                )
                if matches_name or matches_alias:
                    client_id = app.get("id")
                    if client_id:
                        with self._game_mappings_lock:
                            self.game_mappings[game_name] = {
                                "name": app_name,
                                "client_id": client_id,
                            }
                        self._save_game_mappings()
                        print(
                            f"[Engine API]: Found '{game_name}'! "
                            f"ID: {client_id}. Saving to local config."
                        )
                        return client_id

            print(
                f"[Engine API]: Game '{game_name}' not found in Discord "
                "Detectable API either."
            )
        except Exception as e:
            print(f"[Engine API]: Failed to fetch from Discord API: {e}")

        return self.default_id

    def _update_config_from_api(self):
        """Refresh the local mapping from Discord's public detectable-app catalogue."""
        print("[Engine API]: Starting background update of games config from Discord API...")
        try:
            req = urllib.request.Request(
                "https://discord.com/api/v8/applications/detectable",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))

            updated = False
            with self._game_mappings_lock:
                for app in data:
                    if not isinstance(app, dict):
                        continue
                    app_name = app.get("name")
                    client_id = app.get("id")
                    if not isinstance(app_name, str) or not client_id:
                        continue

                    if app_name not in self.game_mappings:
                        self.game_mappings[app_name] = {
                            "name": app_name,
                            "client_id": client_id,
                        }
                        updated = True

                    aliases = app.get("aliases", [])
                    if not isinstance(aliases, list):
                        continue
                    for alias in aliases:
                        if isinstance(alias, str) and alias not in self.game_mappings:
                            self.game_mappings[alias] = {
                                "name": app_name,
                                "client_id": client_id,
                            }
                            updated = True

            if updated:
                print(
                    "[Engine API]: New games found in Discord API. "
                    "Updating local games_config_merged.json..."
                )
                self._save_game_mappings()
                print("[Engine API]: Local games config updated successfully.")
            else:
                print("[Engine API]: Local games config is already up to date.")
        except Exception as e:
            print(f"[Engine API]: Background config update failed: {e}")
