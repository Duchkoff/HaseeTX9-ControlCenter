"""power: the firmware performance modes and the NVIDIA clock cap.

The Clevo firmware owns a performance-profile command (0x79 with
0x19000000|profile).  On this laptop it sets the package power limits in the
EC; measured on the TX9:

    profile 0 -> 20 / 40 W      quiet
    profile 1 -> 65 / 65 W      economy
    profile 2 -> 80 / 150 W     performance
    profile 3 -> 65 / 120 W     the BIOS default

The very same command goes through the ACPI bridge on Windows, so a mode means
the same thing on both systems.

The graphics clock is capped with nvidia-smi, which only root can do.  The
one-time `--grant` installs a tiny root helper and one sudoers line for it, so
the window and the daemon apply the cap without a password.  The helper accepts
nothing but the numbers below; there is no way to run another program through
it.
"""
import array
import fcntl
import glob
import os
import shutil
import subprocess
import time

DEV = "/dev/tuxedo_io"
HELPER = "/usr/local/lib/haseetx9-cc/power"

PROFILES = (0, 1, 2, 3)
DEFAULT_PROFILE = 3
# 0 means "no cap"; the rest are the presets the window offers
GPU_CLOCKS = (0, 900, 1200, 1500, 1800)
MIN_GPU_CLOCK = 400
MAX_GPU_CLOCK = 3000


def _ioc(direction, kind, nr, size=8):
    return ((direction << 30) | ((size & 0x3fff) << 16)
            | ((kind & 0xff) << 8) | (nr & 0xff))


# W_CL_PERF_PROFILE from driver/tuxedo_io/tuxedo_io_ioctl.h
W_PERF_PROFILE = _ioc(1, 0xEE, 0x15)


def available():
    """the fan/backlight ioctl is there, so the firmware profile can be set"""
    return os.path.exists(DEV)


def writable():
    return os.access(DEV, os.W_OK)


def set_profile(profile):
    """one firmware profile write; raises OSError when the device is not ours"""
    value = int(profile) & 0xFF
    fd = os.open(DEV, os.O_RDWR)
    try:
        fcntl.ioctl(fd, W_PERF_PROFILE, array.array("i", [value]))
    finally:
        os.close(fd)


def _rapl_dir():
    for directory in sorted(glob.glob("/sys/class/powercap/intel-rapl:*")):
        try:
            with open(os.path.join(directory, "name")) as f:
                if f.read().strip() == "package-0":
                    return directory
        except Exception:
            pass
    return None


def rapl_limits():
    """the live package limits in watts, read-only, or None"""
    directory = _rapl_dir()
    if not directory:
        return None
    try:
        with open(os.path.join(directory, "constraint_0_power_limit_uw")) as f:
            long_term = int(f.read()) // 1000000
        with open(os.path.join(directory, "constraint_1_power_limit_uw")) as f:
            short_term = int(f.read()) // 1000000
        return {"pl1": long_term, "pl2": short_term}
    except Exception:
        return None


def _run(argv, timeout=15):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None


def nvidia():
    """name, the current and the highest graphics clock, or None"""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    process = _run([exe, "--query-gpu=name,clocks.gr,clocks.max.graphics",
                    "--format=csv,noheader,nounits"], timeout=8)
    if not process or process.returncode != 0 or not process.stdout.strip():
        return None
    line = process.stdout.strip().splitlines()[0]
    try:
        name, current, maximum = line.rsplit(",", 2)
        return {"name": name.strip(), "now": int(current.strip()),
                "max": int(maximum.strip())}
    except Exception:
        return None


def helper_ready():
    """the root helper from --grant is in place (`sudo -n` is checked on use)"""
    return os.path.isfile(HELPER) and os.access(HELPER, os.X_OK)


def set_gpu_max(mhz):
    """cap the graphics clock; 0 removes the cap. Returns (ok, message)."""
    if not helper_ready():
        return False, "no helper"
    if shutil.which("sudo") is None:
        return False, "sudo is not installed"
    process = _run(["sudo", "-n", HELPER, "gpu", str(int(mhz))], timeout=25)
    if process is None:
        return False, "timeout"
    if process.returncode != 0:
        lines = (process.stderr or process.stdout).strip().splitlines()
        return False, (lines[-1] if lines else "exit %d" % process.returncode)
    return True, ""


def apply_state(state):
    """apply the saved mode and cap right now; returns a list of problems"""
    problems = []
    config = state.get("power") or {}
    profile = config.get("profile")
    if config.get("chosen") is True and profile in PROFILES:
        try:
            set_profile(profile)
        except Exception as exc:                # noqa: BLE001
            problems.append(str(exc))
    cap = int(config.get("gpu_max") or 0)
    if cap and nvidia():
        ok, why = set_gpu_max(cap)
        if not ok:
            problems.append(why)
    return problems


class PowerKeeper:
    """the daemon side: re-apply the mode and the cap after a login or a resume"""

    def __init__(self):
        self.profile = None
        self.gpu = 0                 # 0 = no cap: do not reset somebody else's
        self.ac = None               # the last AC reading
        self.ac_applied = None       # the AC state when the profile was written
        self.ac_at = 0.0
        self.gpu_at = 0.0
        self.gpu_delay = 15.0

    @staticmethod
    def ac_online():
        for path in glob.glob("/sys/class/power_supply/A*/online"):
            try:
                with open(path) as f:
                    return f.read().strip() == "1"
            except Exception:
                pass
        return None

    def tick(self, state):
        config = state.get("power") or {}
        profile = config.get("profile")
        chosen = config.get("chosen") is True
        now = time.monotonic()
        if now - self.ac_at >= 5.0:
            self.ac_at = now
            self.ac = self.ac_online()
        # the EC may reset its limits when the charger is plugged or pulled
        if (chosen and profile in PROFILES
                and (profile != self.profile or self.ac != self.ac_applied)):
            try:
                set_profile(profile)
                self.profile = profile
                self.ac_applied = self.ac
            except Exception:
                pass
        cap = int(config.get("gpu_max") or 0)
        if cap != self.gpu:
            if now - self.gpu_at >= self.gpu_delay:
                self.gpu_at = now
                ok, _why = set_gpu_max(cap)
                if ok:
                    self.gpu = cap
                    self.gpu_delay = 15.0
                else:
                    # $DISPLAY may not be ready yet, or the helper may not be
                    # installed: back off instead of calling sudo every second
                    self.gpu_delay = min(300.0, self.gpu_delay * 2)
