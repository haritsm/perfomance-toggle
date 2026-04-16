# Game Boost — Windows Gaming Performance Optimizer

A Python CLI tool that scans your Windows system, identifies things eating your CPU/RAM/disk, and lets you selectively disable them before gaming — then restores everything when you're done.

Built for **Stronghold Crusader Definitive Edition** on lower-end hardware, but works for any game.

---

## What it does

**Scans for:**
- Background apps (Discord, Spotify, OneDrive, Teams, Slack, etc.)
- Windows services that cause in-game stuttering (SysMain, Windows Search, Telemetry, Windows Update)
- Active power plan (recommends High Performance)
- Visual effects setting (recommends Best Performance)
- RAM usage overview + top memory consumers

**Then asks your confirmation before:**
- Killing selected background apps
- Stopping selected Windows services
- Switching to High Performance power plan
- Setting visual effects to Best Performance

**After gaming:**
- Restores services, power plan, and visual effects back to how they were

---

## Requirements

- Windows 10 / 11
- Python 3.10+
- Run as **Administrator** for full effect (services & power plan require it)

---

## Setup

```bash
pip install -r requirements.txt
```

Dependencies are also auto-installed on first run if missing.

---

## Usage

### Optimize (before gaming)

```bash
python game_boost.py
```

Right-click → **Run as administrator** for full access to services and power plans.

### Restore (after gaming)

```bash
python game_boost.py --restore
```

Restarts stopped services, reverts the power plan, and restores visual effects.

---

## What gets optimized

| Category | What | Why it helps |
|---|---|---|
| Background apps | Discord, Spotify, OneDrive, Teams, etc. | Frees RAM & CPU cycles |
| Services | SysMain, WSearch, DiagTrack, Windows Update | Stops background disk I/O & CPU spikes |
| Power plan | Switches to High Performance | Lets CPU run at full speed, not throttled |
| Visual effects | Best Performance mode | Reduces GPU overhead from animations |

---

## Notes

- Killing apps is **not reversible** by `--restore` (they stay closed). Restart them manually after gaming.
- Services, power plan, and visual effects are all fully restored by `--restore`.
- A backup file `.game_boost_backup.json` is saved in the same folder while optimizations are active.
