# Security notes

## Reviewed application behaviour

This project is a macOS menu-bar application for publishing the currently active GeForce NOW game as Discord Rich Presence.

The runtime source and the Intel application bundle were reviewed, including the game-detection changes imported from upstream PR #4. The review focused on network requests, local file access, subprocess execution, credentials, and bundled Python dependencies.

### Runtime network destinations

The application source contains one explicit outbound HTTP destination:

- `https://discord.com/api/v8/applications/detectable`

It is used to retrieve Discord's public detectable-application catalogue and update the local game-name-to-application-ID mapping. The request is a GET with a User-Agent header; the application does not attach a Discord user token, cookies, credentials, or the detected game name to this request. The request now has a finite timeout. As with any HTTP request, Discord can observe the network source IP and User-Agent.

The app also connects to Discord's local IPC socket (`discord-ipc-*`) through a Unix domain socket. It sends the public application Client ID and Rich Presence activity fields (process ID, current game name, and timestamp). This is the intended Discord Rich Presence operation; Discord handles any subsequent synchronization and visibility according to the user's Discord settings.

The imported upstream PR #4 changes only log parsing and presence text. It adds no network destinations, token handling, credential access, or new subprocesses.

No other application-level external host was found in the reviewed Python source or game catalogue.

### Local access

The application:
- Reads GeForce NOW's `~/Library/Application Support/NVIDIA/GeForceNOW/console.log`.
- Reads and may update `games_config_merged.json`, a JSON mapping of game names and public Discord application IDs.
- Reads existing entries in the NVIDIA log at startup to detect a game session that was started before this app launched.
- Writes diagnostic output to `~/Library/Logs/GFN_Presence/gfn_presence_debug.log` and rotates one backup file (5 MB per file).
- Checks for two process names using fixed `pgrep -x` arguments: `GeForceNOW` and `GeForceNOWStreamer`.

It does not read macOS Keychain, browser profiles/cookies, Discord storage databases, password stores, SSH keys, or environment variables containing access tokens. The game name parsed from the NVIDIA log is not used as a shell command or URL.

### Dependency note

The bundled `pypresence` library is a general-purpose Discord RPC library and includes optional APIs for token-based RPC operations (for example, an `authenticate(token)` helper in its separate `Client` class). This application does not instantiate that class, call that helper, obtain a token, or pass a token to the library. It uses only `Presence.connect()`, `Presence.update()`, `Presence.clear()`, and `Presence.close()`.

### Build supply chain

- Python build dependencies are pinned in `requirements-build.txt`.
- GitHub Actions are pinned to full commit SHAs.
- Workflow token permissions are read-only (`contents: read`), and checkout does not persist credentials in the worktree.
- Local builds use a dedicated `.venv-build` environment rather than modifying the system Python environment.

Version pinning reduces unexpected dependency changes; this file is not a hash-locked, offline-reproducible build. Package downloads still rely on PyPI and TLS.

## Scope and limitations

This is a static source and packaged-file review, plus a review of the GitHub Actions build configuration. It is not a formal security certification or a dynamic network-monitoring test on a physical Mac. The app is unsigned, so macOS Gatekeeper may show an unidentified-developer warning. Review conclusions apply to the source revision and build inputs checked here; future changes require another review.
