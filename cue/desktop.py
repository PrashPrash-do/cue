"""Real desktop capture and input control.

Heavy or display-dependent packages are imported only when a real task starts,
so the app and its demo work on a headless machine too.
"""

from __future__ import annotations

import base64
import io
import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from typing import Any

IS_MAC = sys.platform == "darwin"
IS_WINDOWS = os.name == "nt"
IS_LINUX = sys.platform.startswith("linux")
MOD_KEY = "command" if IS_MAC else "ctrl"


class DesktopError(RuntimeError):
    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


def _permission_hint() -> str:
    if IS_MAC:
        return (
            "Open System Settings → Privacy & Security and allow Screen Recording and Accessibility "
            "for the app that runs Cue (Terminal, iTerm, or Python). Then restart Cue."
        )
    if IS_LINUX and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return (
            "Cue is running without a desktop display. Start Cue from a terminal inside your desktop "
            "session. On Linux, X11 is supported; Wayland limits screen capture and input."
        )
    return (
        "Make sure Cue is running in your desktop session and has permission to see and control the screen. "
        "On Windows, you may need to allow screen capture in your privacy settings."
    )


def _load_automation():
    try:
        import pyautogui
        import pyperclip
    except Exception as exc:  # ImportError or display error
        hint = (
            "Install the desktop extras: pip install -r requirements-desktop.txt"
            if not IS_LINUX
            else "Install the desktop extras (pip install -r requirements-desktop.txt), and on Linux make sure an X11 session is running."
        )
        raise DesktopError("Desktop control is not available.", hint) from exc
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.12
    return pyautogui, pyperclip


def _safe_app_name(name: str) -> str:
    clean = re.sub(r"[\x00-\x1f]", "", str(name or "")).strip()
    if not clean or len(clean) > 80:
        raise DesktopError("That app name is not valid.")
    if IS_WINDOWS and not re.fullmatch(r"[\w .+\-()]+", clean):
        raise DesktopError("That app name has characters Cue cannot use.")
    return clean


class DesktopController:
    """Capture the primary screen and carry out validated actions."""

    # ---------- screen capture ----------
    def screenshot(self) -> tuple[str, int, int]:
        try:
            import mss
            from PIL import Image
        except Exception as exc:
            raise DesktopError(
                "Screen capture is not available.",
                "Install the desktop extras: pip install -r requirements-desktop.txt",
            ) from exc
        try:
            with mss.mss() as sct:
                monitors = sct.monitors
                if len(monitors) < 2:
                    raise DesktopError("Cue could not find a screen to capture.", _permission_hint())
                monitor = monitors[1]
                shot = sct.grab(monitor)
                image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        except DesktopError:
            raise
        except Exception as exc:
            raise DesktopError("Cue could not capture your screen.", _permission_hint()) from exc

        width, height = image.size
        if width < 10 or height < 10:
            raise DesktopError("The captured screen was empty.", _permission_hint())
        max_width = 1280
        if width > max_width:
            new_height = max(1, round(height * max_width / width))
            image = image.resize((max_width, new_height), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=72, optimize=True)
        return base64.b64encode(buffer.getvalue()).decode("ascii"), width, height

    # ---------- helpers ----------
    def _map_point(self, pyautogui, x: float, y: float) -> tuple[int, int]:
        width, height = pyautogui.size()
        if width < 10 or height < 10:
            raise DesktopError("Cue could not find the size of your screen.", _permission_hint())
        px = round(float(x) / 1000.0 * (width - 1))
        py = round(float(y) / 1000.0 * (height - 1))
        return max(0, min(width - 1, px)), max(0, min(height - 1, py))

    @staticmethod
    def _key_name(key: str) -> str:
        aliases = {
            "return": "enter",
            "escape": "esc",
            "control": "ctrl",
            "del": "delete",
            "pgup": "pageup",
            "pgdn": "pagedown",
            "command": "command" if IS_MAC else "win",
            "cmd": "command" if IS_MAC else "win",
            "super": "command" if IS_MAC else "win",
            "win": "win" if not IS_MAC else "command",
            "windows": "win" if not IS_MAC else "command",
            "meta": "command" if IS_MAC else "win",
            "option": "alt",
        }
        clean = str(key or "").strip().lower()
        return aliases.get(clean, clean)

    # ---------- execution ----------
    def execute(self, action: dict[str, Any]) -> str:
        name = action.get("action", "")
        pyautogui, pyperclip = _load_automation()
        try:
            if name == "wait":
                time.sleep(max(0.1, min(5.0, float(action.get("seconds", 1)))))
                return f"Waited {float(action.get('seconds', 1)):g} seconds"

            if name == "click":
                px, py = self._map_point(pyautogui, action["x"], action["y"])
                button = action.get("button") if action.get("button") in ("left", "right", "middle") else "left"
                pyautogui.click(px, py, button=button)
                return ""

            if name == "double_click":
                px, py = self._map_point(pyautogui, action["x"], action["y"])
                pyautogui.doubleClick(px, py, interval=0.12)
                return ""

            if name == "right_click":
                px, py = self._map_point(pyautogui, action["x"], action["y"])
                pyautogui.rightClick(px, py)
                return ""

            if name == "move":
                px, py = self._map_point(pyautogui, action["x"], action["y"])
                pyautogui.moveTo(px, py, duration=0.18)
                return ""

            if name == "drag":
                x1, y1 = self._map_point(pyautogui, action["from_x"], action["from_y"])
                x2, y2 = self._map_point(pyautogui, action["to_x"], action["to_y"])
                pyautogui.moveTo(x1, y1, duration=0.15)
                pyautogui.dragTo(x2, y2, duration=0.45, button="left")
                return ""

            if name == "type":
                text = str(action.get("text", ""))
                try:
                    pyperclip.copy(text)
                    time.sleep(0.08)
                    pyautogui.hotkey(MOD_KEY, "v")
                    time.sleep(0.12)
                except Exception:
                    # Clipboard can be unavailable on minimal Linux systems.
                    pyautogui.write(text, interval=0.015)
                return "Text entered"

            if name == "key":
                key = self._key_name(action.get("key", ""))
                if key not in pyautogui.KEYBOARD_KEYS:
                    raise DesktopError(f"Cue does not know the key “{action.get('key', '')}”.")
                pyautogui.press(key)
                return ""

            if name == "hotkey":
                mapped = []
                for raw in action.get("keys", []):
                    key = str(raw).strip().lower()
                    if key == "mod":
                        key = MOD_KEY
                    else:
                        key = self._key_name(key)
                    if key not in pyautogui.KEYBOARD_KEYS:
                        raise DesktopError(f"Cue does not know the key “{raw}”.")
                    mapped.append(key)
                if not mapped:
                    raise DesktopError("No keys were given for the shortcut.")
                pyautogui.hotkey(*mapped)
                return ""

            if name == "scroll":
                if "x" in action and "y" in action:
                    px, py = self._map_point(pyautogui, action["x"], action["y"])
                    pyautogui.moveTo(px, py, duration=0.12)
                amount = max(1, min(20, int(action.get("amount", 3))))
                clicks = amount * 120
                if action.get("direction") == "down":
                    clicks = -clicks
                pyautogui.scroll(clicks)
                return ""

            if name == "open_app":
                return self._open_app(pyautogui, _safe_app_name(action.get("name", "")))

            if name == "open_url":
                url = str(action.get("url", ""))
                if not (url.startswith("http://") or url.startswith("https://")):
                    raise DesktopError("Cue can open only http:// and https:// links.")
                opened = webbrowser.open(url, new=2)
                if not opened:
                    raise DesktopError("Cue could not open your web browser.", _permission_hint())
                time.sleep(0.8)
                return f"Opened {url}"

            raise DesktopError(f"Cue does not support the action “{name}”.")

        except DesktopError:
            raise
        except Exception as exc:
            if type(exc).__name__ == "FailSafeException" or "failsafe" in str(exc).lower():
                raise DesktopError(
                    "Cue stopped because the pointer went to a screen corner.",
                    "Move the pointer away from the corner, then try the task again.",
                ) from exc
            raise DesktopError(
                "That action did not work on your computer.",
                f"{type(exc).__name__}: {str(exc)[:160]}",
            ) from exc

    # ---------- opening apps ----------
    def _open_app(self, pyautogui, name: str) -> str:
        if IS_MAC:
            return self._open_app_mac(name)
        if IS_WINDOWS:
            return self._open_app_windows(name)
        return self._open_app_linux(name)

    def _open_app_mac(self, name: str) -> str:
        aliases = {
            "notes": "Notes",
            "calculator": "Calculator",
            "calc": "Calculator",
            "settings": "System Settings",
            "system settings": "System Settings",
            "preferences": "System Settings",
            "terminal": "Terminal",
            "browser": "Safari",
            "safari": "Safari",
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
            "finder": "Finder",
            "files": "Finder",
            "mail": "Mail",
            "calendar": "Calendar",
            "music": "Music",
            "messages": "Messages",
            "whatsapp": "WhatsApp",
            "slack": "Slack",
            "vscode": "Visual Studio Code",
            "visual studio code": "Visual Studio Code",
            "textedit": "TextEdit",
            "preview": "Preview",
        }
        app = aliases.get(name.lower(), name)
        proc = subprocess.run(
            ["open", "-a", app],
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
        )
        if proc.returncode != 0:
            raise DesktopError(
                f"Cue could not find an app called “{name}”.",
                "Open the app yourself, or ask Cue to use its web version in the browser.",
            )
        time.sleep(0.8)
        return f"Opened {app}"

    def _open_app_windows(self, name: str) -> str:
        aliases = {
            "notes": "notepad.exe",
            "notepad": "notepad.exe",
            "calculator": "calc.exe",
            "calc": "calc.exe",
            "settings": "ms-settings:",
            "system settings": "ms-settings:",
            "terminal": "wt.exe",
            "powershell": "powershell.exe",
            "command prompt": "cmd.exe",
            "cmd": "cmd.exe",
            "files": "explorer.exe",
            "file explorer": "explorer.exe",
            "explorer": "explorer.exe",
            "browser": "msedge.exe",
            "edge": "msedge.exe",
            "chrome": "chrome.exe",
            "google chrome": "chrome.exe",
            "paint": "mspaint.exe",
            "word": "winword.exe",
            "excel": "excel.exe",
            "powerpoint": "powerpnt.exe",
        }
        target = aliases.get(name.lower(), name)
        try:
            os.startfile(target)  # type: ignore[attr-defined]
            time.sleep(0.8)
            return f"Opened {name}"
        except OSError:
            pass
        try:
            proc = subprocess.run(
                ["cmd", "/c", "start", "", target],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode != 0:
                raise OSError(proc.stderr.strip() or "start failed")
        except (OSError, subprocess.SubprocessError) as exc:
            raise DesktopError(
                f"Cue could not find an app called “{name}”.",
                "Open the app yourself, or ask Cue to use its web version in the browser.",
            ) from exc
        time.sleep(0.8)
        return f"Opened {name}"

    def _open_app_linux(self, name: str) -> str:
        aliases = {
            "notes": ["gnome-text-editor", "gedit", "kate", "xed", "mousepad"],
            "calculator": ["gnome-calculator", "kcalc", "mate-calc", "galculator", "qalculate-gtk"],
            "settings": ["gnome-control-center", "systemsettings", "xfce4-settings-manager"],
            "files": ["nautilus", "dolphin", "thunar", "nemo", "pcmanfm"],
            "terminal": ["x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "xterm"],
            "browser": ["google-chrome", "chromium", "chromium-browser", "firefox"],
            "vscode": ["code"],
            "code": ["code"],
            "text editor": ["gnome-text-editor", "gedit", "kate", "xed"],
        }
        candidates = aliases.get(name.lower())
        command = None
        if candidates:
            for item in candidates:
                if shutil.which(item):
                    command = item
                    break
        else:
            command = shutil.which(name)
        if not command:
            raise DesktopError(
                f"Cue could not find an app called “{name}”.",
                "Install it, open it yourself, or ask Cue to use its web version in the browser.",
            )
        try:
            subprocess.Popen(
                [command],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            raise DesktopError(f"Cue could not open {name}.", str(exc)[:160]) from exc
        time.sleep(0.9)
        return f"Opened {name}"
