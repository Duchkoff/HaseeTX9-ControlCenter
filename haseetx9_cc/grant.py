"""grant: the one-time root setup that hands the hardware to the user's group.

Run as `haseetx9-controlcenter --grant` through pkexec (the window does that). It writes one udev rule, the
modules-load lines and a oneshot service that chmods the sysfs attributes at boot (udev cannot change
permissions inside /sys from its sandbox), then fixes the devices that exist right now.  It also installs a
small root helper for the NVIDIA clock cap and one sudoers line, so the power modes work without a password.
"""
import grp
import json
import os
import pwd
import shlex
import shutil
import subprocess

from . import core

RULE = "/etc/udev/rules.d/99-haseetx9-cc.rules"
MODLOAD = "/etc/modules-load.d/haseetx9-cc.conf"
PERMS_SH = "/usr/local/lib/haseetx9-cc/perms.sh"
PERMS_UNIT = "/etc/systemd/system/haseetx9-cc-perms.service"
POWER_HELPER = "/usr/local/lib/haseetx9-cc/power"
SUDOERS = "/etc/sudoers.d/haseetx9-cc"
# paths of the build with the old spelling: removed on the next grant/install
LEGACY_RULE = "/etc/udev/rules.d/99-hassetx9-cc.rules"
LEGACY_MODLOAD = "/etc/modules-load.d/hassetx9-cc.conf"
LEGACY_PERMS_SH = "/usr/local/lib/hassetx9-cc/perms.sh"
LEGACY_PERMS_UNIT = "/etc/systemd/system/hassetx9-cc-perms.service"
MODE_FILE = "/sys/devices/platform/tuxedo_keyboard/kbd_backlight_mode"


def _wr(path, text, mode=None):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        if mode is not None:
            os.chmod(path, mode)
        return True
    except Exception:
        return False


def _run(argv):
    try:
        subprocess.run(argv, capture_output=True, timeout=30)
    except Exception:
        pass


def _caller():
    """the user who asked, not root (pkexec keeps the id)"""
    uid = os.environ.get("PKEXEC_UID") or os.environ.get("SUDO_UID") or str(os.getuid())
    try:
        pw = pwd.getpwuid(int(uid))
        grp.getgrgid(pw.pw_gid)
        return pw.pw_name, grp.getgrgid(pw.pw_gid).gr_name
    except Exception:
        return os.environ.get("USER", "root"), "root"


def fix_now(group):
    import glob
    for p in glob.glob("/sys/class/leds/*kbd_backlight*"):
        for root, _dirs, files in os.walk(p):
            for name in files:
                f = os.path.join(root, name)
                try:
                    shutil.chown(f, group=group)
                    os.chmod(f, 0o660)
                except Exception:
                    pass
    for f in (MODE_FILE, "/dev/tuxedo_io"):
        try:
            if os.path.exists(f):
                shutil.chown(f, group=group)
                os.chmod(f, 0o660)
        except Exception:
            pass


def _cleanup_legacy():
    """drop the files of the build with the old spelling (Hasse -> Hasee)"""
    for path in (LEGACY_RULE, LEGACY_MODLOAD, LEGACY_PERMS_SH, LEGACY_PERMS_UNIT):
        try:
            os.remove(path)
        except Exception:
            pass
    try:
        os.rmdir("/usr/local/lib/hassetx9-cc")
    except Exception:
        pass
    _run(["systemctl", "disable", "--now", "hassetx9-cc-perms.service"])
    _run(["systemctl", "daemon-reload"])
    _run(["udevadm", "control", "--reload-rules"])


def _install_power_helper(user):
    """Give the user exactly one root-only knob: the NVIDIA clock cap.

    nvidia-smi refuses to change clocks from a normal account, so a tiny
    root-owned script does it instead and one sudoers line lets this user run
    that script without a password.  The script understands only `gpu <mhz|0>`
    with a number in a fixed range; it cannot run anything else.
    """
    if shutil.which("sudo") is None:
        return {"ok": False, "error": "sudo is not installed"}
    helper = (
        "#!/bin/sh\n"
        "# Hasee TX9 Control Center: cap the NVIDIA graphics clock.\n"
        "# Installed by --grant.  Only `gpu <mhz|0>` is understood.\n"
        "case \"${1:-}\" in gpu) ;; *) exit 2 ;; esac\n"
        "[ $# -eq 2 ] || exit 2\n"
        "case \"$2\" in ''|*[!0-9]*) exit 2 ;; esac\n"
        "smi=/usr/bin/nvidia-smi\n"
        "if [ ! -x \"$smi\" ]; then smi=$(command -v nvidia-smi 2>/dev/null) || exit 3; fi\n"
        "[ -n \"$smi\" ] || exit 3\n"
        "if [ \"$2\" -eq 0 ]; then exec \"$smi\" -rgc; fi\n"
        "[ \"$2\" -ge 400 ] && [ \"$2\" -le 3000 ] || exit 2\n"
        "exec \"$smi\" -lgc \"210,$2\"\n"
    )
    if not _wr(POWER_HELPER, helper, 0o755):
        return {"ok": False, "error": "cannot write " + POWER_HELPER}
    if user == "root":
        return {"ok": True, "sudoers": False}
    visudo = shutil.which("visudo") or "/usr/sbin/visudo"
    if not os.path.exists(visudo):
        return {"ok": True, "sudoers": False, "error": "visudo is missing"}
    tmp = SUDOERS + ".tmp"
    line = ("# Hasee TX9 Control Center: the GPU clock helper, numbers only\n"
            "%s ALL=(root) NOPASSWD: %s\n" % (user, POWER_HELPER))
    if not _wr(tmp, line, 0o440):
        return {"ok": True, "sudoers": False, "error": "cannot write " + tmp}
    try:
        checked = subprocess.run([visudo, "-cf", tmp], capture_output=True,
                                 timeout=20).returncode == 0
    except Exception:
        checked = False
    if not checked:
        try:
            os.remove(tmp)
        except Exception:
            pass
        return {"ok": True, "sudoers": False, "error": "the sudoers check failed"}
    try:
        os.replace(tmp, SUDOERS)
        os.chmod(SUDOERS, 0o440)
    except Exception as exc:
        return {"ok": True, "sudoers": False, "error": str(exc)}
    return {"ok": True, "sudoers": True}


def root_setup():
    user, group = _caller()
    if os.geteuid() != 0:
        print(json.dumps({"ok": False, "error": "not root"}))
        return 1

    _cleanup_legacy()
    rule = (
        "# Hasee TX9 Control Center: keyboard backlight and fans\n"
        'SUBSYSTEM=="leds", KERNEL=="*kbd_backlight*", GROUP="%s", MODE="0660"\n'
        'KERNEL=="tuxedo_io", GROUP="%s", MODE="0660"\n' % (group, group)
    )
    if not _wr(RULE, rule):
        print(json.dumps({"ok": False, "error": "cannot write " + RULE}))
        return 1

    _wr(MODLOAD, "clevo_acpi\nclevo_wmi\ntuxedo_keyboard\ntuxedo_io\n")

    perms = (
        "#!/bin/sh\n"
        "# Hasee TX9 Control Center: hand the keyboard backlight, the fans and the fan ioctl to the user's group.\n"
        "# udev's RUN sandbox mounts /sys read-only, so this runs from a oneshot service instead.\n"
        "for i in 1 2 3 4 5 6 7 8 9 10 11 12; do\n"
        "  [ -e /sys/class/leds/rgb:kbd_backlight ] && break\n"
        "  sleep 0.5\n"
        "done\n"
        "for d in /sys/class/leds/*kbd_backlight*; do\n"
        '  [ -e "$d" ] || continue\n'
        '  chgrp -R %s "$d" 2>/dev/null\n'
        '  chmod -R g+rw "$d" 2>/dev/null\n'
        "done\n"
        "f=/sys/devices/platform/tuxedo_keyboard/kbd_backlight_mode\n"
        'if [ -e "$f" ]; then chgrp %s "$f" 2>/dev/null; chmod 0660 "$f" 2>/dev/null; fi\n'
        "if [ -e /dev/tuxedo_io ]; then chgrp %s /dev/tuxedo_io 2>/dev/null; chmod 0660 /dev/tuxedo_io 2>/dev/null; fi\n"
        "exit 0\n" % (group, group, group)
    )
    if not _wr(PERMS_SH, perms, 0o755):
        print(json.dumps({"ok": False, "error": "cannot write " + PERMS_SH}))
        return 1

    unit = (
        "[Unit]\n"
        "Description=Hasee TX9 Control Center: access to the keyboard backlight and the fans\n"
        "After=systemd-modules-load.service systemd-udevd.service\n"
        "Wants=systemd-modules-load.service\n"
        "\n[Service]\n"
        "Type=oneshot\n"
        "ExecStart=%s\n"
        "RemainAfterExit=yes\n"
        "\n[Install]\n"
        "WantedBy=multi-user.target\n" % PERMS_SH
    )
    if not _wr(PERMS_UNIT, unit):
        print(json.dumps({"ok": False, "error": "cannot write " + PERMS_UNIT}))
        return 1

    _run(["udevadm", "control", "--reload-rules"])
    _run(["systemctl", "daemon-reload"])

    # no modules at all? build the ones that travel with the app
    drv = None
    from . import driver
    if not driver.have_hardware():
        done, msg = driver.install()
        drv = {"ok": done, "message": msg}
        _run(["udevadm", "trigger", "--subsystem-match=leds"])
        _run(["udevadm", "trigger", "--subsystem-match=usb"])

    _run(["systemctl", "enable", "--now", "haseetx9-cc-perms.service"])
    if drv and drv["ok"]:
        _run(["systemctl", "restart", "haseetx9-cc-perms.service"])
    fix_now(group)
    power = _install_power_helper(user)

    ok = core.writable()
    print(json.dumps({"ok": True, "user": user, "group": group, "writable": ok,
                      "driver": drv, "power": power}))
    return 0


def _askpass_script(app):
    """a tiny SUDO_ASKPASS wrapper: sudo runs it, it runs our password dialog"""
    folder = os.path.join(core.HOME, ".cache", "haseetx9-cc")
    path = os.path.join(folder, "askpass.sh")
    body = '#!/bin/sh\nexec %s --askpass "$@"\n' % shlex.quote(app)
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        if not os.path.exists(path) or open(path).read() != body:
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o700)
        return path
    except Exception:
        return None


def grant_command():
    """(argument list, environment) for the one-time root setup, or None.

    sudo with our own askpass is tried first: it works in sessions that have no
    polkit agent (pkexec then fails before showing any password prompt).  pkexec
    stays as the fallback when sudo is not installed.
    """
    app = os.environ.get("HASEETX9_CC_APP") or shutil.which("haseetx9-controlcenter")
    if not app:
        return None
    sudo = shutil.which("sudo")
    if sudo:
        script = _askpass_script(app)
        if script:
            env = dict(os.environ)
            env["SUDO_ASKPASS"] = script
            return [sudo, "-A", app, "--grant"], env
    pkexec = shutil.which("pkexec")
    if pkexec:
        return [pkexec, app, "--grant"], None
    return None
