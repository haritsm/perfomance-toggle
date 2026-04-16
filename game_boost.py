#!/usr/bin/env python3
"""
Game Boost - Windows Gaming Performance Optimizer

Scans your system and maximizes gaming performance on demand.

Usage:
  python game_boost.py             # Scan & optimize
  python game_boost.py --restore   # Restore previous settings
  python game_boost.py --monitor   # Live RAM monitor with recommendations
"""

import os
import sys
import json
import time
import ctypes
import winreg
import subprocess
from pathlib import Path
from datetime import datetime

# ─── Auto-install dependencies ────────────────────────────────────────────────

def _ensure(pkg, import_name=None):
    name = import_name or pkg
    try:
        __import__(name)
    except ImportError:
        print(f"  Installing {pkg}...")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", pkg],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

_ensure("psutil")
_ensure("colorama")

import psutil
from colorama import init, Fore, Style
init(autoreset=True)

# ─── Constants ────────────────────────────────────────────────────────────────

BACKUP_FILE = Path(__file__).parent / ".game_boost_backup.json"
CONFIG_FILE = Path(__file__).parent / ".game_boost_config.json"


def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except Exception:
            pass
    return {}


def save_config(cfg: dict):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))

# High Performance power plan GUID (built-in Windows)
HIGH_PERF_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

# ─── Background apps to close ─────────────────────────────────────────────────
# Safe to kill — these are non-essential background apps that eat CPU/RAM.

BACKGROUND_APPS = [
    # ── Communication & productivity ──
    {"name": "Discord",               "exe": "Discord.exe",               "reason": "Chat overlay — CPU, GPU & RAM usage"},
    {"name": "Spotify",               "exe": "Spotify.exe",               "reason": "Music streaming — CPU & RAM usage"},
    {"name": "OneDrive",              "exe": "OneDrive.exe",              "reason": "Cloud sync — spikes disk I/O"},
    {"name": "Microsoft Teams",       "exe": "Teams.exe",                 "reason": "Very heavy RAM & CPU usage"},
    {"name": "Slack",                 "exe": "slack.exe",                 "reason": "Electron app — high RAM usage"},
    {"name": "Zoom",                  "exe": "Zoom.exe",                  "reason": "Video call app — uses CPU"},
    {"name": "Skype",                 "exe": "Skype.exe",                 "reason": "Video call app"},
    {"name": "Your Phone",            "exe": "YourPhone.exe",             "reason": "Phone sync service"},
    {"name": "Windows Mail",          "exe": "HxOutlook.exe",             "reason": "Email client"},

    # ── Browsers ──
    {"name": "Google Chrome",         "exe": "chrome.exe",                "reason": "Browser — each tab uses 50–200 MB"},
    {"name": "Microsoft Edge",        "exe": "msedge.exe",                "reason": "Browser — heavy RAM usage"},
    {"name": "Firefox",               "exe": "firefox.exe",               "reason": "Browser — RAM usage scales with tabs"},
    {"name": "Brave",                 "exe": "brave.exe",                 "reason": "Browser — Chromium-based, RAM heavy"},
    {"name": "Opera",                 "exe": "opera.exe",                 "reason": "Browser — RAM usage"},

    # ── Dev tools (biggest hitters on your system) ──
    {"name": "VS Code",               "exe": "Code.exe",                  "reason": "Editor + extensions — can use 1–2 GB total"},

    # ── Game launchers ──
    {"name": "Epic Games Launcher",   "exe": "EpicGamesLauncher.exe",     "reason": "Background game launcher"},
    {"name": "GOG Galaxy",            "exe": "GalaxyClient.exe",          "reason": "Background game launcher"},
    {"name": "EA App",                "exe": "EADesktop.exe",             "reason": "Background game launcher"},
    {"name": "Ubisoft Connect",       "exe": "upc.exe",                   "reason": "Background game launcher"},

    # ── Cloud sync & storage ──
    {"name": "Dropbox",               "exe": "Dropbox.exe",               "reason": "Cloud sync — disk I/O"},
    {"name": "Google Drive",          "exe": "GoogleDriveFS.exe",         "reason": "Cloud sync — disk I/O"},
    {"name": "Adobe Creative Cloud",  "exe": "Creative Cloud.exe",        "reason": "Adobe background services"},

    # ── Steam background processes ──
    {"name": "Steam Web Helper",      "exe": "steamwebhelper.exe",        "reason": "Steam store browser — ~400 MB, game still runs without it"},

    # ── Docker / containers ──
    {"name": "Docker Desktop",        "exe": "Docker Desktop.exe",        "reason": "Docker VM — uses 1–2 GB via WSL2"},
    {"name": "Docker Backend",        "exe": "com.docker.backend.exe",    "reason": "Docker backend process"},

    # ── Social / media ──
    {"name": "WhatsApp",              "exe": "WhatsApp.exe",              "reason": "Electron app — RAM heavy"},
    {"name": "Rave",                  "exe": "Rave.exe",                  "reason": "Background desktop app"},

    # ── Antivirus bloatware (Windows Defender is sufficient) ──
    {"name": "McAfee WebAdvisor",     "exe": "McAfeeWAHost.exe",          "reason": "McAfee browser plugin — redundant with Defender"},
    {"name": "McAfee Scanner",        "exe": "mcshield.exe",              "reason": "McAfee real-time scanner — duplicates Defender"},
    {"name": "McAfee UI",             "exe": "mcuicnt.exe",               "reason": "McAfee user interface"},
    {"name": "McAfee Module Core",    "exe": "ModuleCoreService.exe",     "reason": "McAfee background module — CPU & RAM"},
    {"name": "McAfee Mgmt Service",   "exe": "mfemms.exe",               "reason": "McAfee management — background overhead"},
    {"name": "McAfee Firewall",       "exe": "mfefire.exe",               "reason": "McAfee firewall — Windows Firewall is sufficient"},
    {"name": "McAfee Trust Protection","exe": "mfevtps.exe",              "reason": "McAfee validation service — background overhead"},
    {"name": "Norton Security",       "exe": "NortonSecurity.exe",        "reason": "Norton AV — redundant with Defender"},
    {"name": "Avast",                 "exe": "AvastSvc.exe",              "reason": "Avast AV — redundant with Defender"},
    {"name": "AVG",                   "exe": "avgcsrva.exe",              "reason": "AVG AV — redundant with Defender"},

    # ── Windows extras ──
    {"name": "Xbox Game Bar",         "exe": "GameBarPresenceWriter.exe", "reason": "Xbox overlay — wastes resources"},
    {"name": "Edge WebView2",         "exe": "msedgewebview2.exe",        "reason": "Background web renderer"},
    {"name": "Cortana / Search",      "exe": "SearchApp.exe",             "reason": "Search UI — background RAM usage"},
    {"name": "People",                "exe": "PeopleApp.exe",             "reason": "Windows contacts app"},
]

# ─── Windows services to stop temporarily ────────────────────────────────────
# These are safe to stop before gaming and restart after.

SERVICES = [
    {"id": "SysMain",            "label": "SysMain (Superfetch)",       "reason": "Preloads apps into RAM — causes stuttering mid-game"},
    {"id": "WSearch",            "label": "Windows Search",             "reason": "File indexing — spikes disk & CPU in background"},
    {"id": "DiagTrack",          "label": "Telemetry (DiagTrack)",      "reason": "Sends diagnostic data to Microsoft — uses bandwidth"},
    {"id": "wuauserv",           "label": "Windows Update",             "reason": "Background downloads — bandwidth & CPU spikes"},
    {"id": "Spooler",            "label": "Print Spooler",              "reason": "Printer service — not needed while gaming"},
    {"id": "BITS",               "label": "BITS (Background Transfer)", "reason": "Background file downloads — uses bandwidth"},
    {"id": "WbioSrvc",           "label": "Windows Biometric",          "reason": "Fingerprint/face auth — idle overhead"},
    {"id": "lfsvc",              "label": "Geolocation Service",        "reason": "Location tracking — idle RAM & CPU overhead"},
    {"id": "PhoneSvc",           "label": "Phone Service",              "reason": "Phone link service — not needed while gaming"},
    {"id": "stisvc",             "label": "Image Acquisition (WIA)",    "reason": "Scanner/camera service — not needed while gaming"},
    {"id": "TabletInputService", "label": "Tablet Input Service",       "reason": "Touch/pen input — frees RAM if not using touchscreen"},
    # ── Third-party antivirus (redundant with Windows Defender) ──
    {"id": "McAfee WebAdvisor",  "label": "McAfee WebAdvisor",          "reason": "McAfee browser safety — redundant, CPU & RAM overhead"},
    {"id": "McpManagementService","label": "McAfee Management",          "reason": "McAfee management service — background overhead"},
    {"id": "mcshield",           "label": "McAfee Shield (Scanner)",     "reason": "McAfee real-time scanner — duplicates Defender"},
    {"id": "mfemms",             "label": "McAfee Mgmt Service",         "reason": "McAfee management — idle overhead"},
    {"id": "mfevtp",             "label": "McAfee Trust Protection",     "reason": "McAfee validation — idle overhead"},
    {"id": "HomeNetSvc",         "label": "McAfee Home Network",         "reason": "McAfee network monitor — not needed while gaming"},
    {"id": "ModuleCoreService",  "label": "McAfee Module Core",          "reason": "McAfee background module core"},
]

# ─── Helpers ──────────────────────────────────────────────────────────────────

def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def reg_set(hive: int, subkey: str, value_name: str, value: int) -> bool:
    """
    Write a DWORD registry value.  Tries winreg first; if access is denied
    (e.g. key doesn't exist yet) falls back to PowerShell New-Item / Set-ItemProperty
    which creates the path automatically.  Returns True on success.
    """
    try:
        key = winreg.CreateKeyEx(hive, subkey, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, value_name, 0, winreg.REG_DWORD, value)
        winreg.CloseKey(key)
        return True
    except OSError:
        pass  # fall through to PowerShell

    # Map hive constant → PS drive prefix
    hive_map = {
        winreg.HKEY_CURRENT_USER:   "HKCU",
        winreg.HKEY_LOCAL_MACHINE:  "HKLM",
        winreg.HKEY_CLASSES_ROOT:   "HKCR",
        winreg.HKEY_USERS:          "HKU",
    }
    drive = hive_map.get(hive, "HKCU")
    ps_path = f"{drive}:\\{subkey}"
    ps_cmd = (
        f"If (!(Test-Path '{ps_path}')) "
        f"{{ New-Item -Path '{ps_path}' -Force | Out-Null }} ; "
        f"Set-ItemProperty -Path '{ps_path}' -Name '{value_name}' -Value {value} -Type DWord"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
        capture_output=True
    )
    return result.returncode == 0


def reg_delete_value(hive: int, subkey: str, value_name: str):
    """Delete a registry value if it exists; silently ignore errors."""
    try:
        key = winreg.OpenKey(hive, subkey, 0, winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, value_name)
        winreg.CloseKey(key)
    except Exception:
        pass


def run_ps(cmd: str) -> str:
    """Run a PowerShell command silently and return stdout."""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
        capture_output=True, text=True
    )
    return result.stdout.strip()


def section(title: str):
    print(f"\n{Style.BRIGHT}{Fore.YELLOW}▸ {title}{Style.RESET_ALL}")
    print(f"  {'─' * 52}")


def ask(prompt: str, default: str = "y") -> bool:
    hint = f"{Fore.GREEN}Y{Style.RESET_ALL}/n" if default == "y" else f"y/{Fore.GREEN}N{Style.RESET_ALL}"
    val = input(f"  {prompt} [{hint}]: ").strip().lower()
    if not val:
        return default == "y"
    return val.startswith("y")


def ok(msg):  print(f"  {Fore.GREEN}✓{Style.RESET_ALL} {msg}")
def warn(msg): print(f"  {Fore.YELLOW}⚠{Style.RESET_ALL} {msg}")
def err(msg):  print(f"  {Fore.RED}✗{Style.RESET_ALL} {msg}")
def info(msg): print(f"  {Fore.CYAN}·{Style.RESET_ALL} {msg}")

# ─── Scanning ─────────────────────────────────────────────────────────────────

def scan_processes() -> list:
    """Return background apps that are currently running."""
    running_exes = {p.name().lower() for p in psutil.process_iter(["name"])}
    return [app for app in BACKGROUND_APPS if app["exe"].lower() in running_exes]


def scan_services() -> list:
    """Return stoppable services that are currently running."""
    found = []
    for svc in SERVICES:
        status = run_ps(
            f"(Get-Service -Name '{svc['id']}' -ErrorAction SilentlyContinue).Status"
        )
        if status.lower() == "running":
            found.append(svc)
    return found


def get_active_power_plan() -> tuple[str, str]:
    """Return (guid, name) of the currently active power plan."""
    out = run_ps("powercfg /getactivescheme")
    # Format: "Power Scheme GUID: <guid>  (<name>)"
    guid, name = "", "Unknown"
    if "GUID:" in out:
        parts = out.split()
        guid = parts[3] if len(parts) > 3 else ""
    if "(" in out and ")" in out:
        name = out[out.index("(") + 1 : out.index(")")]
    return guid, name


def get_visual_effects() -> int | None:
    """Read VisualFXSetting from registry. 2 = Best Performance."""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
        )
        val, _ = winreg.QueryValueEx(key, "VisualFXSetting")
        winreg.CloseKey(key)
        return val
    except Exception:
        return None


def scan_ram() -> dict:
    mem = psutil.virtual_memory()
    return {
        "total_gb":     round(mem.total / 1e9, 1),
        "used_gb":      round(mem.used / 1e9, 1),
        "available_gb": round(mem.available / 1e9, 1),
        "percent":      mem.percent,
    }


def get_top_ram_procs(n: int = 5) -> list:
    """Return top N processes by RAM usage."""
    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            procs.append((p.info["name"], p.info["memory_info"].rss))
        except Exception:
            pass
    procs.sort(key=lambda x: x[1], reverse=True)
    return procs[:n]


# ─── Optimizations ────────────────────────────────────────────────────────────

def kill_processes(apps: list) -> list:
    killed = []
    running_exes = {}
    for p in psutil.process_iter(["name", "pid"]):
        running_exes.setdefault(p.info["name"].lower(), []).append(p)

    for app in apps:
        procs = running_exes.get(app["exe"].lower(), [])
        success = False
        for proc in procs:
            try:
                proc.kill()
                success = True
            except Exception as e:
                err(f"Could not kill {app['name']}: {e}")
        if success:
            ok(f"Killed: {app['name']}")
            killed.append(app["name"])
    return killed


def stop_services(services: list, backup: dict) -> list:
    stopped = []
    for svc in services:
        result = subprocess.run(
            ["sc", "stop", svc["id"]], capture_output=True, text=True
        )
        if result.returncode == 0 or "STOP_PENDING" in result.stdout:
            ok(f"Stopped: {svc['label']}")
            stopped.append(svc["id"])
        else:
            err(f"Could not stop {svc['label']} — try running as Administrator")
    backup["stopped_services"] = stopped
    return stopped


def set_high_performance(backup: dict):
    current_guid, _ = get_active_power_plan()
    backup["power_plan_guid"] = current_guid

    result = subprocess.run(
        ["powercfg", "/setactive", HIGH_PERF_GUID], capture_output=True
    )
    if result.returncode != 0:
        # Plan may not exist — try duplicating it first
        subprocess.run(
            ["powercfg", "-duplicatescheme", HIGH_PERF_GUID], capture_output=True
        )
        result = subprocess.run(
            ["powercfg", "/setactive", HIGH_PERF_GUID], capture_output=True
        )

    if result.returncode == 0:
        ok("Power plan set to High Performance")
    else:
        err("Failed to set power plan — try running as Administrator")


def set_visual_effects_performance(backup: dict):
    """Set VisualFXSetting to 2 (Best Performance) in the registry."""
    backup["visual_effects"] = get_visual_effects()
    if reg_set(winreg.HKEY_CURRENT_USER,
               r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
               "VisualFXSetting", 2):
        ok("Visual effects set to Best Performance (takes effect after re-login/restart)")
    else:
        err("Could not set visual effects")


# Registry entries that control all Windows content feeds, suggestions & news.
# Each entry: (hive, subkey, value_name, disable_value, label)
_CONTENT_FEEDS = [
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "RotatingLockScreenEnabled",        0, "Windows Spotlight (lock screen)"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "RotatingLockScreenOverlayEnabled", 0, "Lock screen tips overlay"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SoftLandingEnabled",               0, "Windows tips & tricks notifications"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SystemPaneSuggestionsEnabled",     0, "Start menu app suggestions"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SubscribedContent-338387Enabled",  0, "Lock screen tips (SubscribedContent)"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SubscribedContent-338388Enabled",  0, "Start menu suggested content"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SubscribedContent-338389Enabled",  0, "Windows welcome experience tips"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
     "SubscribedContent-353698Enabled",  0, "Timeline / activity suggestions"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo",
     "Enabled",                          0, "Advertising / personalised content ID"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\Search",
     "BingSearchEnabled",                0, "Bing web results in taskbar search"),
    (winreg.HKEY_CURRENT_USER,
     r"Software\Microsoft\Windows\CurrentVersion\Search",
     "CortanaConsent",                   0, "Cortana web & cloud integration"),
]


def scan_content_feeds() -> dict:
    """Return {label: current_value} for all content feed entries."""
    result = {}
    for hive, subkey, value_name, _, label in _CONTENT_FEEDS:
        try:
            key = winreg.OpenKey(hive, subkey)
            val, _ = winreg.QueryValueEx(key, value_name)
            winreg.CloseKey(key)
        except Exception:
            val = None  # key/value absent → default (enabled)
        result[label] = val
    return result


def disable_content_feeds(backup: dict):
    """Disable all Windows content feeds, news, suggestions & ads. HKCU only — no admin needed."""
    saved = {}
    disabled = 0
    already  = 0
    failed   = 0
    for hive, subkey, value_name, off_val, label in _CONTENT_FEEDS:
        # Read current value for backup
        try:
            rkey = winreg.OpenKey(hive, subkey)
            cur, _ = winreg.QueryValueEx(rkey, value_name)
            winreg.CloseKey(rkey)
        except Exception:
            cur = None

        saved[f"{subkey}|{value_name}"] = cur

        if cur == off_val:
            already += 1
            continue

        if reg_set(hive, subkey, value_name, off_val):
            disabled += 1
        else:
            err(f"Could not disable '{label}'")
            failed += 1

    backup["content_feeds"] = saved
    ok(f"Content feeds: {disabled} disabled, {already} already off" +
       (f", {failed} failed" if failed else ""))


def scan_news_widget() -> int | None:
    """Return current ShellFeedsTaskbarViewMode value (2 = hidden). None if key missing."""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Feeds",
        )
        val, _ = winreg.QueryValueEx(key, "ShellFeedsTaskbarViewMode")
        winreg.CloseKey(key)
        return val
    except Exception:
        return None


def disable_news_widget(backup: dict):
    """Hide the News & Interests widget from the taskbar (HKCU registry)."""
    backup["news_widget"] = scan_news_widget()
    if reg_set(winreg.HKEY_CURRENT_USER,
               r"Software\Microsoft\Windows\CurrentVersion\Feeds",
               "ShellFeedsTaskbarViewMode", 2):
        ok("News & Interests widget hidden from taskbar")
    else:
        err("Could not hide news widget")


def scan_face_signin() -> int | None:
    """Return DevicePasswordLessBuildVersion (0 = disabled). None if key missing."""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device",
        )
        val, _ = winreg.QueryValueEx(key, "DevicePasswordLessBuildVersion")
        winreg.CloseKey(key)
        return val
    except Exception:
        return None


def disable_face_signin(backup: dict):
    """Disable Windows Hello face sign-in via registry (HKLM, requires admin)."""
    backup["face_signin"] = scan_face_signin()
    if reg_set(winreg.HKEY_LOCAL_MACHINE,
               r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device",
               "DevicePasswordLessBuildVersion", 0):
        ok("Windows Hello face sign-in disabled")
    else:
        err("Could not disable face sign-in — requires Administrator")


# ─── GameDVR / Fullscreen / GPU / Pagefile ────────────────────────────────────

_GAMEDVR_KEYS = [
    (r"System\GameConfigStore",                                 "GameDVR_Enabled",      0, "Game DVR recording"),
    (r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR",      "AppCaptureEnabled",    0, "Game capture / screenshots"),
    (r"System\GameConfigStore",                                 "GameDVR_FSEBehaviorMode", 2, "Fullscreen optimizations"),
    (r"System\GameConfigStore",                                 "GameDVR_DXGIHonorFSEWindowsCompatible", 1, "DXGI fullscreen compat"),
]


def scan_gamedvr() -> dict:
    """Return {value_name: current_value} for Game DVR registry keys."""
    result = {}
    for subkey, vname, _, label in _GAMEDVR_KEYS:
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey)
            val, _ = winreg.QueryValueEx(k, vname)
            winreg.CloseKey(k)
        except Exception:
            val = None
        result[vname] = val
    return result


def disable_gamedvr(backup: dict):
    """Disable Game DVR + fullscreen optimizations for better FPS on older games."""
    saved = {}
    disabled = 0
    for subkey, vname, off_val, label in _GAMEDVR_KEYS:
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey)
            cur, _ = winreg.QueryValueEx(k, vname)
            winreg.CloseKey(k)
        except Exception:
            cur = None
        saved[f"{subkey}|{vname}"] = cur

        if cur == off_val:
            continue
        if reg_set(winreg.HKEY_CURRENT_USER, subkey, vname, off_val):
            disabled += 1
        else:
            err(f"Could not disable {label}")

    backup["gamedvr"] = saved
    ok(f"Game DVR & fullscreen optimizations disabled ({disabled} changed)")


def scan_pagefile() -> dict:
    """Return pagefile configuration info."""
    out = run_ps(
        "Get-CimInstance Win32_PageFileSetting | Select-Object Name,InitialSize,MaximumSize | ConvertTo-Json"
    )
    usage_out = run_ps(
        "Get-CimInstance Win32_PageFileUsage | Select-Object Name,CurrentUsage,AllocatedBaseSize,PeakUsage | ConvertTo-Json"
    )
    import json as _json
    config = {}
    try:
        cfg = _json.loads(out) if out else {}
        config["initial"] = cfg.get("InitialSize", 0)
        config["maximum"] = cfg.get("MaximumSize", 0)
        config["managed"] = config["initial"] == 0 and config["maximum"] == 0
    except Exception:
        config["managed"] = True
        config["initial"] = 0
        config["maximum"] = 0

    try:
        usg = _json.loads(usage_out) if usage_out else {}
        config["current_mb"]   = usg.get("CurrentUsage", 0)
        config["allocated_mb"] = usg.get("AllocatedBaseSize", 0)
        config["peak_mb"]      = usg.get("PeakUsage", 0)
    except Exception:
        config["current_mb"] = config["allocated_mb"] = config["peak_mb"] = 0

    return config


def set_fixed_pagefile(backup: dict, initial_mb: int = 12288, max_mb: int = 12288):
    """
    Set a fixed-size pagefile on C:\\ to prevent dynamic resize stutter.
    For 8 GB RAM, 12 GB fixed pagefile is optimal (1.5x RAM).
    Requires Administrator. Takes effect after reboot.
    """
    pf = scan_pagefile()
    backup["pagefile"] = {"initial": pf["initial"], "maximum": pf["maximum"]}

    cmd = (
        f"$pf = Get-CimInstance Win32_PageFileSetting -Filter \"Name='c:\\\\pagefile.sys'\"; "
        f"if ($pf) {{ "
        f"  Set-CimInstance $pf -Property @{{InitialSize={initial_mb}; MaximumSize={max_mb}}} "
        f"}} else {{ "
        f"  New-CimInstance -ClassName Win32_PageFileSetting -Property @{{"
        f"    Name='c:\\pagefile.sys'; InitialSize={initial_mb}; MaximumSize={max_mb}"
        f"  }} "
        f"}}"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        ok(f"Pagefile set to fixed {initial_mb} MB on C:\\ (takes effect after reboot)")
    else:
        err(f"Could not set pagefile — requires Administrator")


def force_nvidia_gpu(game_exe_path: str, backup: dict):
    """
    Register the game .exe to prefer the NVIDIA GPU (GpuPreference=2) in
    Windows graphics settings. Prevents the game from falling back to the
    slower Intel iGPU which also eats shared system RAM.
    """
    reg_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path)
        old, _ = winreg.QueryValueEx(k, game_exe_path)
        winreg.CloseKey(k)
    except Exception:
        old = None

    backup["gpu_pref"] = {"exe": game_exe_path, "old": old}

    if reg_set(winreg.HKEY_CURRENT_USER, reg_path, game_exe_path, 0):
        # GpuPreference is stored as string, not DWORD — use PowerShell
        pass

    # Use PowerShell to set the string value correctly
    ps_cmd = (
        f"$path = 'HKCU:\\{reg_path}'; "
        f"If (!(Test-Path $path)) {{ New-Item -Path $path -Force | Out-Null }}; "
        f"Set-ItemProperty -Path $path -Name '{game_exe_path}' -Value 'GpuPreference=2' -Type String"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        ok(f"GPU preference set to NVIDIA (High Performance) for game")
    else:
        err("Could not set GPU preference")


def scan_disk_junk() -> dict:
    """Scan temp/cache locations and return sizes in MB."""
    import tempfile
    locations = {
        "User Temp (%TEMP%)":           Path(tempfile.gettempdir()),
        "Windows Temp":                  Path(r"C:\Windows\Temp"),
        "Windows Prefetch":              Path(r"C:\Windows\Prefetch"),
        "Thumbnail Cache":               Path(os.environ.get("LOCALAPPDATA", ""), r"Microsoft\Windows\Explorer"),
        "Windows Update Cache":          Path(r"C:\Windows\SoftwareDistribution\Download"),
    }
    result = {}
    for label, path in locations.items():
        if not path.exists():
            continue
        total = 0
        count = 0
        try:
            for f in path.rglob("*"):
                if f.is_file():
                    try:
                        total += f.stat().st_size
                        count += 1
                    except Exception:
                        pass
        except Exception:
            pass
        if count > 0:
            result[label] = {"path": path, "mb": round(total / 1e6, 1), "files": count}
    return result


def clean_junk(locations: dict) -> float:
    """Delete files in the given junk locations. Returns total MB freed."""
    freed = 0.0
    for label, info in locations.items():
        path: Path = info["path"]
        deleted = 0
        for f in path.rglob("*"):
            if f.is_file():
                try:
                    size = f.stat().st_size
                    f.unlink()
                    freed += size
                    deleted += 1
                except Exception:
                    pass
            elif f.is_dir():
                try:
                    f.rmdir()  # only removes if empty
                except Exception:
                    pass
        ok(f"Cleaned {label}: {deleted} files removed")
    return freed / 1e6


def trim_process_working_sets() -> tuple[int, int]:
    """
    Force every running process to release its working set pages back to the
    standby list without killing the process. Windows can then reclaim those
    pages for the game. Call flush_standby_memory() right after for maximum effect.
    Returns (trimmed_count, skipped_count).
    """
    PROCESS_SET_QUOTA          = 0x0100
    PROCESS_QUERY_INFORMATION  = 0x0400
    SIZE_T_MAX = ctypes.c_size_t(-1).value  # passing -1 tells Windows "release all"

    kernel32   = ctypes.windll.kernel32
    trimmed    = 0
    skipped    = 0

    for proc in psutil.process_iter(["pid", "name"]):
        try:
            pid = proc.info["pid"]
            if pid <= 4:            # skip System & Idle
                skipped += 1
                continue
            handle = kernel32.OpenProcess(
                PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, pid
            )
            if handle:
                kernel32.SetProcessWorkingSetSize(handle, SIZE_T_MAX, SIZE_T_MAX)
                kernel32.CloseHandle(handle)
                trimmed += 1
            else:
                skipped += 1
        except Exception:
            skipped += 1

    return trimmed, skipped


def add_defender_exclusion(path: str) -> bool:
    """
    Add a folder to Windows Defender's real-time scan exclusion list.
    Prevents Defender from scanning game files mid-match (spikes CPU & RAM).
    Requires Administrator.
    """
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command",
         f"Add-MpPreference -ExclusionPath '{path}'"],
        capture_output=True, text=True
    )
    return result.returncode == 0


def remove_defender_exclusion(path: str):
    """Remove a previously added Defender exclusion."""
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command",
         f"Remove-MpPreference -ExclusionPath '{path}'"],
        capture_output=True
    )


def flush_standby_memory() -> int:
    """
    Flush Windows standby memory list via NtSetSystemInformation.
    Standby memory = RAM that was freed by closed apps but not yet returned
    to the available pool. Flushing it can recover several hundred MB to 1+ GB.
    Requires Administrator.
    Returns MB freed (approximate), or -1 on failure.
    """
    SYSTEM_MEMORY_LIST_COMMAND = 3  # MemoryPurgeStandbyList
    ntdll = ctypes.windll.ntdll

    # Elevate privilege: SeProfileSingleProcessPrivilege
    try:
        token = ctypes.wintypes.HANDLE()
        ctypes.windll.advapi32.OpenProcessToken(
            ctypes.windll.kernel32.GetCurrentProcess(),
            0x0020,  # TOKEN_ADJUST_PRIVILEGES
            ctypes.byref(token)
        )
        luid = ctypes.wintypes.LARGE_INTEGER()
        ctypes.windll.advapi32.LookupPrivilegeValueW(None, "SeProfileSingleProcessPrivilege", ctypes.byref(luid))

        class TOKEN_PRIVILEGES(ctypes.Structure):
            _fields_ = [("PrivilegeCount", ctypes.wintypes.DWORD),
                        ("Luid", ctypes.wintypes.LARGE_INTEGER),
                        ("Attributes", ctypes.wintypes.DWORD)]

        tp = TOKEN_PRIVILEGES(1, luid, 0x00000002)  # SE_PRIVILEGE_ENABLED
        ctypes.windll.advapi32.AdjustTokenPrivileges(token, False, ctypes.byref(tp), 0, None, None)
        ctypes.windll.kernel32.CloseHandle(token)
    except Exception:
        pass  # Best-effort privilege elevation

    before = psutil.virtual_memory().available
    cmd = ctypes.c_int(SYSTEM_MEMORY_LIST_COMMAND)
    result = ntdll.NtSetSystemInformation(80, ctypes.byref(cmd), ctypes.sizeof(cmd))
    after = psutil.virtual_memory().available

    if result == 0:
        freed_mb = int((after - before) / 1e6)
        return max(freed_mb, 0)
    return -1


# ─── Restore ──────────────────────────────────────────────────────────────────

def restore():
    if not BACKUP_FILE.exists():
        print(f"\n{Fore.RED}No backup found. Run game_boost.py first.{Style.RESET_ALL}")
        return

    with open(BACKUP_FILE) as f:
        backup = json.load(f)

    ts = backup.get("timestamp", "unknown time")
    print(f"\n{Style.BRIGHT}{Fore.CYAN}Restoring settings from {ts}...{Style.RESET_ALL}\n")

    # Restart services
    for svc_id in backup.get("stopped_services", []):
        result = subprocess.run(["sc", "start", svc_id], capture_output=True, text=True)
        if result.returncode == 0 or "START_PENDING" in result.stdout:
            ok(f"Restarted service: {svc_id}")
        else:
            warn(f"Could not restart {svc_id} (may already be running)")

    # Restore power plan
    prev_guid = backup.get("power_plan_guid")
    if prev_guid:
        subprocess.run(["powercfg", "/setactive", prev_guid], capture_output=True)
        ok("Power plan restored")

    # Restore visual effects
    prev_vfx = backup.get("visual_effects")
    if prev_vfx is not None:
        if reg_set(winreg.HKEY_CURRENT_USER,
                   r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
                   "VisualFXSetting", prev_vfx):
            ok("Visual effects restored")
        else:
            err("Could not restore visual effects")

    # Restore news widget
    prev_news = backup.get("news_widget")
    if prev_news is not None:
        if reg_set(winreg.HKEY_CURRENT_USER,
                   r"Software\Microsoft\Windows\CurrentVersion\Feeds",
                   "ShellFeedsTaskbarViewMode", prev_news):
            ok("News & Interests widget restored")
        else:
            err("Could not restore news widget")

    # Restore face sign-in
    prev_face = backup.get("face_signin")
    if prev_face is not None:
        if reg_set(winreg.HKEY_LOCAL_MACHINE,
                   r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device",
                   "DevicePasswordLessBuildVersion", prev_face):
            ok("Windows Hello face sign-in restored")
        else:
            err("Could not restore face sign-in")

    # Restore content feeds
    feeds_backup = backup.get("content_feeds", {})
    if feeds_backup:
        restored = 0
        for entry_key, old_val in feeds_backup.items():
            subkey, value_name = entry_key.rsplit("|", 1)
            if old_val is None:
                reg_delete_value(winreg.HKEY_CURRENT_USER, subkey, value_name)
            else:
                reg_set(winreg.HKEY_CURRENT_USER, subkey, value_name, old_val)
            restored += 1
        ok(f"Content feeds restored ({restored} entries)")

    # Restore Game DVR settings
    gamedvr_backup = backup.get("gamedvr", {})
    if gamedvr_backup:
        restored = 0
        for entry_key, old_val in gamedvr_backup.items():
            subkey, value_name = entry_key.rsplit("|", 1)
            if old_val is None:
                reg_delete_value(winreg.HKEY_CURRENT_USER, subkey, value_name)
            else:
                reg_set(winreg.HKEY_CURRENT_USER, subkey, value_name, old_val)
            restored += 1
        ok(f"Game DVR settings restored ({restored} entries)")

    # Restore pagefile to system managed
    pf_backup = backup.get("pagefile")
    if pf_backup:
        init_sz = pf_backup.get("initial", 0)
        max_sz  = pf_backup.get("maximum", 0)
        ps_cmd = (
            f"$pf = Get-CimInstance Win32_PageFileSetting -Filter \"Name='c:\\\\pagefile.sys'\"; "
            f"if ($pf) {{ Set-CimInstance $pf -Property @{{InitialSize={init_sz}; MaximumSize={max_sz}}} }}"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True
        )
        if result.returncode == 0:
            ok("Pagefile restored to previous setting (reboot to take effect)")
        else:
            warn("Could not restore pagefile — check manually in System Properties")

    # Restore GPU preference
    gpu_backup = backup.get("gpu_pref")
    if gpu_backup:
        exe_path = gpu_backup.get("exe", "")
        old_val  = gpu_backup.get("old")
        reg_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
        if old_val is None:
            reg_delete_value(winreg.HKEY_CURRENT_USER, reg_path, exe_path)
        else:
            ps_cmd = (
                f"Set-ItemProperty -Path 'HKCU:\\{reg_path}' "
                f"-Name '{exe_path}' -Value '{old_val}' -Type String"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                capture_output=True
            )
        ok("GPU preference restored")

    # Remove Defender exclusions
    for excl_path in backup.get("defender_exclusions", []):
        remove_defender_exclusion(excl_path)
        ok(f"Defender exclusion removed: {excl_path}")

    BACKUP_FILE.unlink(missing_ok=True)
    print(f"\n{Fore.GREEN}{Style.BRIGHT}All settings restored.{Style.RESET_ALL}\n")


# ─── Main ─────────────────────────────────────────────────────────────────────

def banner():
    print(f"\n{Style.BRIGHT}{Fore.CYAN}{'═' * 60}")
    print(f"   GAME BOOST  —  Windows Gaming Performance Optimizer")
    print(f"   Optimized for: Stronghold Crusader Definitive Edition")
    print(f"{'═' * 60}{Style.RESET_ALL}")


VFX_NAMES = {
    0: "Let Windows decide",
    1: "Best appearance",
    2: "Best performance",
    3: "Custom",
}


def main():
    banner()
    cfg = load_config()

    if "--restore" in sys.argv:
        restore()
        return

    if "--monitor" in sys.argv:
        monitor()
        return

    # Admin check
    if is_admin():
        ok("Running as Administrator — full optimization available.\n")
    else:
        warn("Not running as Administrator.")
        info("Service & power plan changes may fail.")
        info("Right-click → 'Run as administrator' for full effect.\n")

    # ── SCAN ──────────────────────────────────────────────────────────────────

    print(f"{Style.BRIGHT}Scanning your system...{Style.RESET_ALL}")

    ram           = scan_ram()
    running_apps  = scan_processes()
    running_svcs  = scan_services()
    cur_plan_guid, cur_plan_name = get_active_power_plan()
    is_high_perf  = cur_plan_guid.lower() == HIGH_PERF_GUID.lower()
    vfx           = get_visual_effects()
    top_procs     = get_top_ram_procs(5)
    junk          = scan_disk_junk()
    news_mode     = scan_news_widget()
    face_mode     = scan_face_signin()
    feeds         = scan_content_feeds()
    gamedvr       = scan_gamedvr()
    pagefile      = scan_pagefile()

    # ── REPORT ────────────────────────────────────────────────────────────────

    section("RAM Usage")
    bar_fill  = int(ram["percent"] / 5)
    bar       = "█" * bar_fill + "░" * (20 - bar_fill)
    ram_color = Fore.RED if ram["percent"] > 80 else Fore.YELLOW if ram["percent"] > 60 else Fore.GREEN
    print(f"  {ram_color}[{bar}] {ram['percent']:.0f}%{Style.RESET_ALL}  "
          f"{ram['used_gb']} GB used / {ram['total_gb']} GB total  "
          f"({ram['available_gb']} GB free)")
    print(f"\n  Top RAM consumers:")
    for name, rss in top_procs:
        mb = rss / 1e6
        print(f"    {Fore.WHITE}{name:<30}{Style.RESET_ALL} {mb:>7.0f} MB")

    section(f"Background Apps  ({len(running_apps)} running)")
    if running_apps:
        for app in running_apps:
            print(f"  {Fore.CYAN}•{Style.RESET_ALL} {app['name']:<28}  {Fore.WHITE}{app['reason']}{Style.RESET_ALL}")
    else:
        ok("None found — looking clean!")

    section(f"Stoppable Services  ({len(running_svcs)} running)")
    if running_svcs:
        for svc in running_svcs:
            print(f"  {Fore.CYAN}•{Style.RESET_ALL} {svc['label']:<30}  {Fore.WHITE}{svc['reason']}{Style.RESET_ALL}")
    else:
        ok("All clear.")

    section("Power Plan")
    if is_high_perf:
        ok("Already on High Performance.")
    else:
        warn(f"Current: {cur_plan_name}")
        info("High Performance gives the CPU full speed — reduces stutters.")

    section("Visual Effects")
    vfx_label = VFX_NAMES.get(vfx, "Unknown")
    if vfx == 2:
        ok("Already set to Best Performance.")
    else:
        warn(f"Current: {vfx_label}")
        info("Disabling animations & transparency frees up GPU overhead.")

    section("Windows UI Extras")
    if news_mode == 2:
        ok("News & Interests widget already hidden.")
    else:
        warn("News & Interests widget is visible on taskbar")
        info("Hides the live news feed icon — reduces background network calls.")
    if face_mode == 0:
        ok("Windows Hello face sign-in already disabled.")
    else:
        warn("Windows Hello face sign-in is enabled")
        info("Disabling stops the camera & biometric service polling in background.")

    section("Content Feeds, News & Suggestions")
    active_feeds = [label for label, val in feeds.items() if val != 0]
    if not active_feeds:
        ok("All content feeds already disabled.")
    else:
        for label in active_feeds:
            print(f"  {Fore.CYAN}•{Style.RESET_ALL} {label}")
        info(f"{len(active_feeds)} feed(s) active — sending data / fetching content in background.")

    section("Game DVR & Fullscreen")
    gamedvr_on = gamedvr.get("GameDVR_Enabled") != 0 or gamedvr.get("AppCaptureEnabled") != 0
    fse_on     = gamedvr.get("GameDVR_FSEBehaviorMode") != 2
    if gamedvr_on:
        warn("Game DVR / capture is ON — recording gameplay in background, wasting CPU & GPU")
    else:
        ok("Game DVR already disabled.")
    if fse_on:
        warn("Fullscreen optimizations are ON — causes input lag on older games like Stronghold")
    else:
        ok("Fullscreen optimizations already disabled.")

    section("Pagefile (Virtual Memory)")
    if pagefile["managed"]:
        warn(f"System managed — Windows dynamically resizes ({pagefile['allocated_mb']} MB allocated, peak {pagefile['peak_mb']} MB)")
        info("Dynamic resizing causes stutter spikes mid-game. Fixed 12 GB is optimal for 8 GB RAM.")
    else:
        ok(f"Fixed size: {pagefile['initial']} MB – {pagefile['maximum']} MB")

    section("GPU Assignment")
    info("NVIDIA GeForce MX450 (2 GB dedicated) + Intel Iris Xe (shared system RAM)")
    info("If the game runs on Intel iGPU, it eats up to 1 GB from your 8 GB RAM pool.")
    info("Forcing NVIDIA ensures dedicated VRAM is used instead.")

    section("Deep RAM Recovery")
    info("Working set trim  — squeezes cached pages from unkillable processes (Defender, explorer, dwm)")
    info("Standby flush     — reclaims pages Windows is holding after apps close")
    info("Combined effect can free 500 MB – 1 GB without killing anything.")

    section(f"Disk Junk  ({len(junk)} location(s) found)")
    if junk:
        total_junk_mb = sum(v["mb"] for v in junk.values())
        for label, info_ in junk.items():
            color = Fore.RED if info_["mb"] > 500 else Fore.YELLOW if info_["mb"] > 100 else Fore.WHITE
            print(f"  {Fore.CYAN}•{Style.RESET_ALL} {label:<35}  {color}{info_['mb']:>7.0f} MB{Style.RESET_ALL}  ({info_['files']} files)")
        print(f"\n  {Style.BRIGHT}Total junk: {total_junk_mb:.0f} MB{Style.RESET_ALL}")
        info("Clearing frees disk space → more room for pagefile → fewer swap stutters.")
    else:
        ok("No significant junk found.")

    # ── CONFIRM ───────────────────────────────────────────────────────────────

    print(f"\n{Style.BRIGHT}{'═' * 60}")
    print(f"  What would you like to apply?{Style.RESET_ALL}\n")

    to_do: dict[str, bool] = {}

    if running_apps:
        to_do["kill_apps"] = ask(f"Close {len(running_apps)} background app(s)?")

    if running_svcs:
        to_do["stop_services"] = ask(f"Stop {len(running_svcs)} background service(s)?")

    if not is_high_perf:
        to_do["power_plan"] = ask("Switch to High Performance power plan?")

    if vfx != 2:
        to_do["visual_effects"] = ask("Set visual effects to Best Performance?")

    if news_mode != 2:
        to_do["news_widget"] = ask("Hide News & Interests widget from taskbar?")
    if face_mode != 0:
        to_do["face_signin"] = ask("Disable Windows Hello face sign-in?")
    if active_feeds:
        to_do["content_feeds"] = ask(f"Disable {len(active_feeds)} content feed(s)? (Spotlight, tips, ads, Bing search)")

    if gamedvr_on or fse_on:
        to_do["gamedvr"] = ask("Disable Game DVR + fullscreen optimizations? (big FPS win for older games)")

    if pagefile["managed"]:
        to_do["pagefile"] = ask("Set fixed 12 GB pagefile? (prevents dynamic resize stutters, needs reboot)")

    to_do["trim_working_sets"] = ask("Trim process working sets? (squeezes RAM from unkillable processes, e.g. Defender)")
    to_do["flush_ram"] = ask("Flush standby memory? (frees RAM Windows is holding onto)")

    # ── Game path (used for Defender exclusion + GPU forcing) ─────────────
    game_path = ""
    game_exe  = ""
    saved_path = cfg.get("game_path", "")
    if saved_path and Path(saved_path).exists():
        print(f"  Saved game path: {Fore.CYAN}{saved_path}{Style.RESET_ALL}")
        if ask("Use this path for Defender exclusion & GPU assignment?"):
            game_path = saved_path
    if not game_path:
        raw = input("  Game folder path (for Defender exclusion + GPU, or blank to skip): ").strip().strip('"')
        if raw and Path(raw).exists():
            game_path = raw
            cfg["game_path"] = game_path
            save_config(cfg)
            ok("Game path saved for next time.")
        elif raw:
            warn("Path not found — skipped.")

    if game_path:
        # Find the game .exe automatically
        game_dir = Path(game_path)
        exes = list(game_dir.glob("*.exe"))
        if not exes:
            exes = list(game_dir.rglob("*.exe"))
        # Prefer the biggest .exe (usually the main game binary)
        if exes:
            game_exe = str(max(exes, key=lambda f: f.stat().st_size))
            info(f"Game exe detected: {Path(game_exe).name}")

        if is_admin():
            to_do["defender_exclusion"] = ask("Add game folder to Defender scan exclusion?")
        if game_exe:
            to_do["gpu_nvidia"] = ask("Force NVIDIA GPU for the game? (prevents Intel iGPU using shared RAM)")

    if junk:
        total_junk_mb = sum(v["mb"] for v in junk.values())
        to_do["clean_junk"] = ask(f"Clean {total_junk_mb:.0f} MB of temp/cache files from disk?")

    if not any(to_do.values()):
        print(f"\n{Fore.YELLOW}Nothing selected. Exiting without changes.{Style.RESET_ALL}\n")
        return

    # ── APPLY ─────────────────────────────────────────────────────────────────

    backup: dict = {}
    print(f"\n{Style.BRIGHT}Applying optimizations...{Style.RESET_ALL}\n")

    if to_do.get("kill_apps"):
        kill_processes(running_apps)

    if to_do.get("stop_services"):
        stop_services(running_svcs, backup)

    if to_do.get("power_plan"):
        set_high_performance(backup)

    if to_do.get("visual_effects"):
        set_visual_effects_performance(backup)

    if to_do.get("news_widget"):
        disable_news_widget(backup)

    if to_do.get("face_signin"):
        disable_face_signin(backup)

    if to_do.get("content_feeds"):
        disable_content_feeds(backup)

    if to_do.get("gamedvr"):
        disable_gamedvr(backup)

    if to_do.get("pagefile"):
        set_fixed_pagefile(backup)

    if to_do.get("gpu_nvidia") and game_exe:
        force_nvidia_gpu(game_exe, backup)

    if to_do.get("trim_working_sets"):
        before = psutil.virtual_memory().available
        trimmed, skipped = trim_process_working_sets()
        after = psutil.virtual_memory().available
        freed_mb = int((after - before) / 1e6)
        ok(f"Working sets trimmed — {trimmed} processes, ~{max(freed_mb, 0)} MB released to standby")
        info("Run 'Flush standby memory' now to reclaim it fully.")

    if to_do.get("flush_ram"):
        if is_admin():
            freed = flush_standby_memory()
            if freed >= 0:
                ok(f"Standby memory flushed — ~{freed} MB recovered")
            else:
                err("Standby flush failed (NtSetSystemInformation returned error)")
        else:
            warn("Standby flush skipped — requires Administrator")

    if to_do.get("defender_exclusion") and game_path:
        if add_defender_exclusion(game_path):
            ok(f"Defender exclusion added: {game_path}")
            backup.setdefault("defender_exclusions", []).append(game_path)
        else:
            err("Failed to add Defender exclusion")

    if to_do.get("clean_junk"):
        freed_mb = clean_junk(junk)
        ok(f"Total disk space freed: {freed_mb:.0f} MB")

    # Save backup for restore
    backup["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    backup["applied"]   = to_do
    with open(BACKUP_FILE, "w") as f:
        json.dump(backup, f, indent=2)

    # ── DONE ──────────────────────────────────────────────────────────────────

    print(f"\n{Fore.GREEN}{Style.BRIGHT}{'═' * 60}")
    print(f"  System optimized!  Launch Stronghold Crusader now.")
    print(f"{'═' * 60}{Style.RESET_ALL}")
    print(f"\n  Monitor RAM while gaming:")
    print(f"  {Fore.CYAN}python game_boost.py --monitor{Style.RESET_ALL}")
    print(f"\n  Restore everything when done:")
    print(f"  {Fore.CYAN}python game_boost.py --restore{Style.RESET_ALL}\n")


# ─── Live Monitor ─────────────────────────────────────────────────────────────

# Processes we watch specifically during gaming (anything that might appear or grow)
WATCH_PROCS = {exe.lower(): name for name, exe in
               [(a["name"], a["exe"]) for a in BACKGROUND_APPS]}

# RAM thresholds
_T_WARN     = 70   # % — start showing recommendations
_T_HIGH     = 82   # % — stronger warnings
_T_CRITICAL = 90   # % — critical alert

def _ram_color(pct: float) -> str:
    if pct >= _T_CRITICAL: return Fore.RED
    if pct >= _T_HIGH:     return Fore.YELLOW
    if pct >= _T_WARN:     return Fore.CYAN
    return Fore.GREEN

def _build_recommendations(pct: float, top_procs: list) -> list[str]:
    """Return actionable one-line recommendations based on current state."""
    tips = []
    top_names = {name.lower() for name, _ in top_procs}

    if pct >= _T_WARN:
        # Flag any known killable apps that are still running
        for exe_lower, friendly in WATCH_PROCS.items():
            if exe_lower in top_names or any(exe_lower in n.lower() for n, _ in top_procs):
                tips.append(f"Close {friendly}  →  python game_boost.py  (re-run optimizer)")

        tips.append("Flush standby RAM  →  python game_boost.py --monitor  then press F")

    if pct >= _T_HIGH:
        tips.append("Lower in-game resolution or texture quality to reduce VRAM pressure")
        tips.append("Restart the game — memory can fragment after long sessions")

    if pct >= _T_CRITICAL:
        tips.append(f"{Fore.RED}CRITICAL:{Style.RESET_ALL} Save your game and close other apps immediately")

    if not tips:
        tips.append("All good — RAM is healthy for gaming")

    return tips


def monitor(interval: int = 2):
    """Live RAM monitor — refreshes every `interval` seconds. Ctrl+C to exit."""
    import msvcrt  # Windows keyboard input (non-blocking)

    print(f"\n{Style.BRIGHT}{Fore.CYAN}RAM Monitor started. Refreshes every {interval}s.  "
          f"Press {Fore.YELLOW}F{Fore.CYAN} to flush standby RAM.  "
          f"Press {Fore.YELLOW}Ctrl+C{Fore.CYAN} to exit.{Style.RESET_ALL}\n")
    time.sleep(1)

    history: list[float] = []   # last N percent readings for trend arrow

    try:
        while True:
            # ── Non-blocking keypress check ───────────────────────────────
            if msvcrt.kbhit():
                ch = msvcrt.getwch().lower()
                if ch == 'f':
                    if is_admin():
                        freed = flush_standby_memory()
                        msg = f"~{freed} MB recovered" if freed >= 0 else "flush failed"
                        print(f"\r  {Fore.GREEN}[F]{Style.RESET_ALL} Standby flush: {msg}          ")
                    else:
                        print(f"\r  {Fore.YELLOW}[F]{Style.RESET_ALL} Requires Administrator to flush standby RAM.  ")
                    time.sleep(1.5)
                elif ch == 'k':
                    # Kill all currently running flagged (killable) processes
                    running_exes: dict[str, list] = {}
                    for p in psutil.process_iter(["name", "pid"]):
                        try:
                            running_exes.setdefault(p.info["name"].lower(), []).append(p)
                        except Exception:
                            pass
                    killed_any = False
                    for exe_lower, friendly in WATCH_PROCS.items():
                        procs = running_exes.get(exe_lower, [])
                        for proc in procs:
                            try:
                                proc.kill()
                                print(f"\r  {Fore.GREEN}[K]{Style.RESET_ALL} Killed: {friendly:<25}          ")
                                killed_any = True
                            except Exception:
                                pass
                    if not killed_any:
                        print(f"\r  {Fore.CYAN}[K]{Style.RESET_ALL} No killable processes found running.          ")
                    time.sleep(1.5)

            # ── Collect data ──────────────────────────────────────────────
            mem       = psutil.virtual_memory()
            pct       = mem.percent
            used_gb   = mem.used   / 1e9
            total_gb  = mem.total  / 1e9
            avail_gb  = mem.available / 1e9
            top_procs = get_top_ram_procs(8)

            history.append(pct)
            if len(history) > 10:
                history.pop(0)
            trend = (" ▲" if history[-1] > history[0] + 1
                     else " ▼" if history[-1] < history[0] - 1
                     else " ─")

            # ── Draw frame ────────────────────────────────────────────────
            os.system("cls")
            now = datetime.now().strftime("%H:%M:%S")
            rc  = _ram_color(pct)

            print(f"{Style.BRIGHT}{Fore.CYAN}{'═' * 60}")
            print(f"   GAME BOOST  —  Live RAM Monitor        {Fore.WHITE}{now}")
            print(f"{'═' * 60}{Style.RESET_ALL}")

            # RAM bar
            bar_fill = int(pct / 5)
            bar      = "█" * bar_fill + "░" * (20 - bar_fill)
            print(f"\n  {rc}{Style.BRIGHT}[{bar}] {pct:.1f}%{trend}{Style.RESET_ALL}")
            print(f"  {used_gb:.2f} GB used  /  {total_gb:.1f} GB total  "
                  f"({Fore.GREEN}{avail_gb:.2f} GB free{Style.RESET_ALL})\n")

            # Top processes
            print(f"  {Style.BRIGHT}{'PROCESS':<30} {'MB':>7}{Style.RESET_ALL}")
            print(f"  {'─' * 40}")
            for name, rss in top_procs:
                mb       = rss / 1e6
                p_color  = Fore.RED if mb > 300 else Fore.YELLOW if mb > 150 else Fore.WHITE
                flagged  = " ◄ killable" if name.lower() in WATCH_PROCS else ""
                flag_clr = Fore.CYAN if flagged else ""
                print(f"  {p_color}{name:<30}{Style.RESET_ALL} {mb:>7.0f} MB{flag_clr}{flagged}{Style.RESET_ALL}")

            # Recommendations
            tips = _build_recommendations(pct, top_procs)
            print(f"\n  {Style.BRIGHT}{'─' * 58}")
            print(f"  Recommendations:{Style.RESET_ALL}")
            for tip in tips:
                bullet_color = Fore.RED if "CRITICAL" in tip else Fore.YELLOW if pct >= _T_HIGH else Fore.GREEN
                print(f"  {bullet_color}▸{Style.RESET_ALL} {tip}")

            print(f"\n  {Fore.WHITE}[F] Flush standby RAM   [K] Kill flagged processes   [Ctrl+C] Exit{Style.RESET_ALL}")

            time.sleep(interval)

    except KeyboardInterrupt:
        print(f"\n\n{Fore.CYAN}Monitor stopped.{Style.RESET_ALL}\n")


# ─── Entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    main()
