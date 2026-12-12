"""Autostart for the Windows build: one value under HKCU\\...\\Run.

The command starts the app with ``--minimized``, so a boot puts a tray icon
there and never touches the hardware: the window stays closed until the user
asks for it.
"""
import os
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "HaseeTX9ControlCenter"
LEGACY_VALUE_NAME = "HasseTX9ControlCenter"   # the build with the old spelling


def _delete(key, name):
    try:
        import winreg
        winreg.DeleteValue(key, name)
    except OSError:
        pass


def migrate_legacy():
    """Keep the autostart of the old build: rewrite it to this exe, drop the old value."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            try:
                old, _ = winreg.QueryValueEx(key, LEGACY_VALUE_NAME)
            except OSError:
                return
            try:
                winreg.QueryValueEx(key, VALUE_NAME)
            except OSError:
                if old:
                    winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command())
            _delete(key, LEGACY_VALUE_NAME)
    except OSError:
        pass


def command():
    """The command Windows should run at logon."""
    if getattr(sys, "frozen", False):
        return '"%s" --minimized' % sys.executable
    script = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "run.py")
    python = sys.executable
    pythonw = os.path.join(os.path.dirname(python), "pythonw.exe")
    if os.path.exists(pythonw):
        python = pythonw
    return '"%s" "%s" --minimized' % (python, script)


def enabled():
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
    except OSError:
        return False


def set_enabled(on):
    """Add or remove the Run value; returns True when the registry was changed."""
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if on:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command())
            else:
                for name in (VALUE_NAME, LEGACY_VALUE_NAME):
                    try:
                        winreg.DeleteValue(key, name)
                    except OSError:
                        pass
        return True
    except OSError:
        return False
