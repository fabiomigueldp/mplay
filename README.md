# mplay

`mplay` is a macOS-first music player built for SSH. You SSH into your Mac, type
`mplay`, and control a clean terminal UI while audio plays on the Mac itself.

It uses `mpv --no-video` for playback, `yt-dlp` for remote media metadata and
downloads, SQLite for local state, and a small local daemon named `mplayd` so
music keeps playing after the TUI exits.

## Why It Works Over SSH

The SSH terminal only runs the controller. Playback is owned by `mplayd` on the
Mac, and `mplayd` owns `mpv`. Closing the TUI with `q` detaches from the daemon;
closing with `Q` stops playback and exits.

No Chrome, Finder automation, AppleScript GUI automation, or active graphical
session is required by the app. Core playback is `mpv --no-video` with `yt-dlp`.

## Architecture

```mermaid
flowchart LR
  SSH["SSH terminal"] --> TUI["mplay Textual TUI / CLI"]
  TUI --> Client["daemon_client.py"]
  Client --> Sock["~/.local/state/mplay/mplayd.sock"]
  Sock --> Daemon["mplayd daemon"]
  Daemon --> MPV["mpv --no-video"]
  Daemon --> DB["SQLite mplay.db"]
  Daemon --> YTDLP["yt-dlp search/download"]
  MPV --> Audio["Mac audio output"]
```

## macOS Install

```bash
git clone <repo>
cd mplay
python3 install_macos.py
mplay
```

For non-interactive safe defaults:

```bash
python3 install_macos.py --yes
```

If Homebrew is missing, the installer prints the official command. To let it run
that official command:

```bash
python3 install_macos.py --install-homebrew
```

The installer creates or updates:

- `~/.local/share/mplay/venv`
- `~/.local/bin/mplay`
- `~/.local/bin/mplayd`
- `~/.config/mplay/config.toml`
- `~/.local/share/mplay/mplay.db`
- `~/Music/mplay/tracks`

It preserves your database, config, downloads, and music across updates.

## Update

```bash
git pull
python3 install_macos.py
```

Targeted system dependency upgrades are optional:

```bash
python3 install_macos.py --upgrade-system-deps
```

Restart the daemon after updating:

```bash
python3 install_macos.py --restart-daemon
```

## Basic Usage

```bash
mplay
mplay play 'https://www.youtube.com/watch?v=dS18Ulm7MmM&list=RDdS18Ulm7MmM&start_radio=1'
mplay pause
mplay resume
mplay status
mplay queue
mplay search boards of canada
mplay download 'https://www.youtube.com/watch?v=dS18Ulm7MmM&list=RDdS18Ulm7MmM&start_radio=1'
```

Daemon management:

```bash
mplay daemon start
mplay daemon status
mplay daemon restart
mplay daemon stop
```

## SSH From Windows

```bash
ssh mac
mplay
```

The TUI appears in your SSH terminal. Audio plays from the Mac. If `mpv` and the
Mac audio system work headlessly, no GUI login is needed.

## TUI Keys

- `space`: play/pause
- `enter`: play selected item
- `/`: focus search
- `u`: paste/add URL or local path
- `a`: add selected search result to queue
- `p` / `n`: previous / next
- `left` / `right`: seek 5 seconds
- `shift+left` / `shift+right`: seek 30 seconds
- `+` / `-`: volume up/down
- `m`: mute
- `l`: like current track
- `d`: download current or selected item
- `r`: refresh
- `?`: help
- `q`: quit TUI, keep audio playing
- `Q`: stop playback and quit
- `ctrl+c`: quit TUI safely, keep audio playing

## Data Locations

- Config: `~/.config/mplay/config.toml`
- Database: `~/.local/share/mplay/mplay.db`
- Daemon socket: `~/.local/state/mplay/mplayd.sock`
- Daemon pid: `~/.local/state/mplay/mplayd.pid`
- Logs: `~/.local/state/mplay/logs`
- Downloads: `~/Music/mplay/tracks`
- Cache: `~/Music/mplay/cache`

## Troubleshooting

Run:

```bash
mplay doctor
```

Common issues:

- `mplay: command not found`: run `source ~/.zprofile` or open a new shell.
- Homebrew missing: install from [brew.sh](https://brew.sh/) or run `python3 install_macos.py --install-homebrew`.
- `mpv` missing: run `python3 install_macos.py`.
- `yt-dlp` broken or outdated: run `brew upgrade yt-dlp`.
- No audio: try `afplay /System/Library/Sounds/Glass.aiff` on the Mac.
- Stale daemon/socket: run `mplay daemon restart`.
- Output switching unavailable: install optional support with `brew install switchaudio-osx`.

## Uninstall

Remove shims and the virtual environment while keeping music, config, and the database:

```bash
python3 install_macos.py --uninstall
```

Remove user data too:

```bash
python3 install_macos.py --uninstall --purge-data
```

The purge path requires an explicit confirmation phrase.

## Development

On Windows, you can edit and test the Python-only pieces:

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python -m pytest
```

On macOS:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .[dev]
pytest
python3 install_macos.py
```

## Limitations

- Playlist import is intentionally conservative: playback and downloads default
  to one item instead of auto-importing an infinite radio playlist.
- Search and downloads use the `yt-dlp` binary, not the Python API.
- Output device switching is optional and depends on `switchaudio-osx`.
- `mplayd` is a user daemon, not a LaunchAgent. It starts on demand when a
  command needs it.

