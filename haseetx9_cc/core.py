"""core: the keyboard backlight and the state file of Hasee TX9 Control Center.

The keyboard is a Clevo/TUXEDO one, driven by the tuxedo-drivers kernel modules: the LEDs show up as
/sys/class/leds/*kbd_backlight* with multi_intensity (red green blue). A one-zone keyboard (most of them)
has no effect engine, so rainbow and breathe are painted here. A three-zone one also has
/sys/devices/platform/tuxedo_keyboard/kbd_backlight_mode, and the firmware does the effects.

Everything the window changes goes to ~/.config/haseetx9-cc/state.json; the small daemon reads that file,
so the keyboard keeps its effect and the fans keep the curve even when the window is closed.
"""
import glob
import json
import math
import os
import re
import shutil
import time

HOME = os.path.expanduser("~")
CONF_DIR = os.path.join(HOME, ".config", "haseetx9-cc")
STATE = os.path.join(CONF_DIR, "state.json")
CACHE = os.path.join(HOME, ".cache", "haseetx9-cc")
# the folder used before the spelling fix (Hasse -> Hasee)
LEGACY_CONF_DIR = os.path.join(HOME, ".config", "hassetx9-cc")
LEGACY_CACHE = os.path.join(HOME, ".cache", "hassetx9-cc")


def _migrate_dirs():
    """keep the settings of an older build: copy the state over once"""
    if os.path.isdir(LEGACY_CONF_DIR) and not os.path.exists(STATE):
        try:
            os.makedirs(CONF_DIR, exist_ok=True)
            shutil.copytree(LEGACY_CONF_DIR, CONF_DIR, dirs_exist_ok=True)
        except Exception:
            pass
    if os.path.isdir(LEGACY_CACHE) and not os.path.isdir(CACHE):
        try:
            shutil.copytree(LEGACY_CACHE, CACHE, dirs_exist_ok=True)
            # the pid of the old daemon is not ours
            os.remove(os.path.join(CACHE, "daemon.pid"))
        except Exception:
            pass


_migrate_dirs()
MODE_FILE = "/sys/devices/platform/tuxedo_keyboard/kbd_backlight_mode"

# what the window offers: key, English label. The Russian labels live in the UI.
MODES = [
    ("static", "Static"),
    ("rainbow", "Rainbow"),
    ("breathe", "Breathe"),
]
# effects painted by this program on a one-zone keyboard
SOFT = ("rainbow", "breathe")
# the index a three-zone firmware uses for each effect
CLEVO = {"static": 0, "breathe": 1, "rainbow": 2}
ALIAS = {"cycle": "rainbow", "breathing": "breathe", "solid": "static"}
DEFAULT_COLOR = "#7C4DFF"
DEFAULT_CURVE = [[35, 0], [45, 25], [55, 35], [65, 50], [75, 65], [85, 82], [95, 100]]


def default_state():
    return {
        "rgb": {"on": True, "brightness": 80, "color": DEFAULT_COLOR, "mode": "static",
                "idle_off": 0},
        "fans": {"enabled": True, "curve": [list(p) for p in DEFAULT_CURVE],
                 "fans": [{"auto": True, "speed": 45} for _ in range(3)]},
        # the firmware power profile and the NVIDIA clock cap (0 = no cap);
        # "chosen" means the user picked a mode, so start-up may apply it
        "power": {"profile": 3, "gpu_max": 0, "chosen": False},
    }


def _merge(base, extra):
    out = json.loads(json.dumps(base))
    if isinstance(extra, dict):
        for k, v in extra.items():
            if k in out and isinstance(out[k], dict) and isinstance(v, dict):
                out[k] = _merge(out[k], v)
            else:
                out[k] = v
    return out


def _legacy_state():
    """the first run: take the settings from the older configs, if they are there"""
    out = {}
    rice = os.path.join(HOME, ".config", "rice")
    try:                                    # the first version of this app
        with open(os.path.join(HOME, ".config", "darkshadow-hw", "state.json")) as f:
            out = json.load(f)
    except Exception:
        out = {}
    if "rgb" not in out:
        try:                                # the game bar of the shell this grew out of
            with open(os.path.join(rice, "rgb.json")) as f:
                old = json.load(f)
            out["rgb"] = {"on": old.get("on") is not False,
                          "brightness": old.get("brightness", 80),
                          "color": old.get("color", DEFAULT_COLOR),
                          "mode": old.get("mode", "static")}
        except Exception:
            pass
    if "fans" not in out:
        try:
            with open(os.path.join(rice, "fans.json")) as f:
                old = json.load(f)
            out["fans"] = {"enabled": old.get("enabled") is not False,
                           "curve": old.get("curve", [list(p) for p in DEFAULT_CURVE]),
                           "fans": old.get("fans", [])}
        except Exception:
            pass
    return out


def load_state():
    st = default_state()
    try:
        with open(STATE) as f:
            st = _merge(st, json.load(f))
    except Exception:
        st = _merge(st, _legacy_state())
    rgb = st["rgb"]
    rgb["color"] = parse_color(rgb.get("color", "")) or DEFAULT_COLOR
    rgb["mode"] = norm_mode(rgb.get("mode", "")) or "static"
    try:
        rgb["brightness"] = max(0, min(100, int(round(float(rgb.get("brightness", 80))))))
    except Exception:
        rgb["brightness"] = 80
    rgb["on"] = rgb.get("on") is not False
    try:
        rgb["idle_off"] = max(0, min(86400, int(rgb.get("idle_off", 0) or 0)))
    except Exception:
        rgb["idle_off"] = 0
    fans = st["fans"]
    fans["enabled"] = fans.get("enabled") is not False
    fans["curve"] = clean_curve(fans.get("curve"))
    out = []
    for i in range(3):
        f = fans["fans"][i] if i < len(fans.get("fans", [])) else {}
        try:
            sp = max(0, min(100, int(round(float(f.get("speed", 45))))))
        except Exception:
            sp = 45
        out.append({"auto": f.get("auto") is not False, "speed": sp})
    fans["fans"] = out
    pw = st.get("power")
    if not isinstance(pw, dict):
        pw = {}
        st["power"] = pw
    try:
        pw["profile"] = int(pw.get("profile", 3))
    except Exception:
        pw["profile"] = 3
    if pw["profile"] not in (0, 1, 2, 3):
        pw["profile"] = 3
    try:
        pw["gpu_max"] = int(pw.get("gpu_max", 0))
    except Exception:
        pw["gpu_max"] = 0
    if pw["gpu_max"] not in (0, 900, 1200, 1500, 1800):
        pw["gpu_max"] = 0
    pw["chosen"] = pw.get("chosen") is True
    return st


def save_state(st):
    try:
        os.makedirs(CONF_DIR, exist_ok=True)
        tmp = STATE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f)
        os.replace(tmp, STATE)
    except Exception:
        pass


def parse_color(s):
    s = (s or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) == 8:                     # QML writes alpha first
        s = s[2:]
    if not re.match(r"^[0-9a-fA-F]{6}$", s):
        return ""
    return "#" + s.upper()


def rgb_of(s):
    s = parse_color(s) or DEFAULT_COLOR
    return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))


def hex_of(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in rgb[:3])


def norm_mode(s):
    s = (s or "").strip().lower()
    s = ALIAS.get(s, s)
    return s if s in CLEVO else ""


def hsv_rgb(h):
    """a fully saturated, fully bright colour from a hue 0..1"""
    h = (h % 1.0) * 6.0
    i = int(h) % 6
    f = h - int(h)
    p, q, t = 0, int(round(255 * (1 - f))), int(round(255 * f))
    return [(255, t, p), (q, 255, p), (p, 255, t), (p, q, 255), (t, p, 255), (255, p, q)][i]


def hue_rgb(h, s, v):
    """a colour from hue, saturation, value"""
    h = (h % 1.0) * 6.0
    i = int(h)
    f = h - i
    i %= 6
    p = v * (1 - s)
    q = v * (1 - f * s)
    t = v * (1 - (1 - f) * s)
    r, g, b = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i]
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


# ---------- the LEDs ----------
def find_leds():
    """(RGB zone dirs, white-only dirs, kbd_backlight_mode file)"""
    zones, white, seen = [], [], set()
    for p in glob.glob("/sys/class/leds/*") + glob.glob("/sys/devices/platform/*/leds/*"):
        if "kbd_backlight" not in os.path.basename(p):
            continue
        real = os.path.realpath(p)
        if real in seen or not os.path.isdir(real):
            continue
        seen.add(real)
        if os.path.exists(real + "/multi_intensity"):
            zones.append(real)
        elif os.path.exists(real + "/brightness"):
            white.append(real)
    zones.sort()
    white.sort()
    mode = ""
    for z in zones + white:
        base = os.path.dirname(os.path.dirname(z))
        f = base + "/kbd_backlight_mode"
        if os.path.exists(f):
            mode = f
            break
    if not mode and os.path.exists(MODE_FILE):
        mode = MODE_FILE
    return zones, white, mode


def rd(path, dflt=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return dflt


def wr(path, value):
    try:
        with open(path, "w") as f:
            f.write(str(value) + "\n")
        return True
    except Exception:
        return False


def available_modes(zones, modef):
    if not zones:
        return [("static", "Static")]
    labels = dict(MODES)
    return [(k, labels[k]) for k, _ in MODES if k == "static" or k in SOFT]


def mode_keys(zones, modef):
    return [k for k, _ in available_modes(zones, modef)]


def is_soft(modef):
    return not modef


def writable():
    zones, white, _ = find_leds()
    return any(os.access(z + "/brightness", os.W_OK) for z in zones + white)


def access_ok():
    """is the hardware already handed to this user?"""
    zones, white, _ = find_leds()
    if (zones or white) and not writable():
        return False
    if os.path.exists("/dev/tuxedo_io") and not os.access("/dev/tuxedo_io", os.R_OK | os.W_OK):
        return False
    return True


def led_quirk(zones, modef):
    """True for the Clevo single-zone RGB keyboard whose driver lowers red and blue.

    clevo_leds.h multiplies red by 180/255 and blue by 200/255 for
    CLEVO_KB_BACKLIGHT_TYPE_1_ZONE_RGB before sending the colour to the EC.
    A single-zone Clevo RGB keyboard is the only one with brightness 0..255 and
    no firmware effect file; the Uniwill one-zone keyboard uses 0..4 instead.
    """
    if len(zones) != 1 or modef:
        return False
    try:
        top = int(rd(zones[0] + "/max_brightness", "255") or 255)
    except Exception:
        top = 255
    return top >= 128


def _clamp_byte(v):
    return max(0, min(255, int(v)))


def led_gain(color, quirk):
    """the colour to write into multi_intensity so the firmware shows color"""
    r, g, b = (_clamp_byte(v) for v in tuple(color)[:3])
    if not quirk:
        return r, g, b
    r = min(255, (r * 255 + 90) // 180)
    b = min(255, (b * 255 + 100) // 200)
    return r, g, b


def led_ungain(color, quirk):
    """reverse led_gain for read_rgb()"""
    r, g, b = (_clamp_byte(v) for v in tuple(color)[:3])
    if not quirk:
        return r, g, b
    return min(255, (r * 180 + 127) // 255), g, min(255, (b * 200 + 127) // 255)


def led_channels(zone):
    """the order of the three values in a zone's multi_intensity file"""
    names = rd(zone + "/multi_index", "red green blue").lower().split()
    if sorted(names) == ["blue", "green", "red"]:
        return tuple(names)
    return ("red", "green", "blue")


def led_wire(color, quirk, order=("red", "green", "blue")):
    """multi_intensity values in the file's own channel order, gain-compensated"""
    gain = led_gain(color, quirk)
    by_name = {"red": gain[0], "green": gain[1], "blue": gain[2]}
    return tuple(by_name.get(name, 0) for name in order)


def live_matches(rgb, live):
    """does the hardware still show what the saved state asks for?

    A fully saturated blue cannot be represented on the Clevo one-zone
    keyboard because the driver clamps the compensated value at 255.  Comparing
    the raw sysfs values with the compensated state keeps the UI from replacing
    the user's chosen colour with the clamped approximation on every refresh.
    """
    if not live or not live.get("color") or not live.get("intensity"):
        return False
    color = rgb_of(rgb.get("color", ""))
    return tuple(live["intensity"][:3]) == led_gain(color, bool(live.get("quirk")))


def rgb_level(rgb):
    """0..100: 0 is off, otherwise at least 1% so "on" is visible"""
    return 0 if rgb.get("on") is False else max(1, min(100, int(rgb.get("brightness", 80) or 0)))


def set_led_level(level):
    """write only the brightness of the keyboard LEDs, 0..100"""
    zones, white, _ = find_leds()
    level = max(0, min(100, int(level)))
    ok = False
    for z in zones[:1] + white[:1]:
        top = 255
        try:
            top = int(rd(z + "/max_brightness", "255") or 255)
        except Exception:
            pass
        if wr(z + "/brightness", int(round(level / 100.0 * top))):
            ok = True
    return ok


def apply_rgb(rgb):
    """write colour and brightness; for a firmware mode, ask the driver for it"""
    zones, white, modef = find_leds()
    if not zones and not white:
        return False, "missing"
    mode = norm_mode(rgb.get("mode", "")) or "static"
    if mode not in mode_keys(zones, modef):
        mode = "static"
    level = rgb_level(rgb)
    color = rgb_of(rgb.get("color", ""))
    quirk = led_quirk(zones, modef)
    if modef and mode in CLEVO:
        wr(modef, CLEVO[mode])
    for z in zones:
        top = 255
        try:
            top = int(rd(z + "/max_brightness", "255") or 255)
        except Exception:
            pass
        if not wr(z + "/brightness", int(round(level / 100.0 * top))):
            return False, "permission"
        wire = led_wire(color, quirk, led_channels(z))
        if not wr(z + "/multi_intensity", "%d %d %d" % wire):
            return False, "permission"
        break
    for z in white:
        top = 255
        try:
            top = int(rd(z + "/max_brightness", "255") or 255)
        except Exception:
            pass
        if not wr(z + "/brightness", int(round(level / 100.0 * top))):
            return False, "permission"
        break
    return True, "ok"


def read_rgb():
    """live colour and brightness, so the window shows what the keyboard does"""
    zones, white, modef = find_leds()
    if not zones and not white:
        return None
    out = {"zones": len(zones) if zones else 1, "soft": bool(zones) and not modef,
           "hardware_modes": bool(zones) and bool(modef), "writable": writable()}
    z = zones[0] if zones else white[0]
    top = 255
    try:
        top = int(rd(z + "/max_brightness", "255") or 255)
    except Exception:
        pass
    try:
        out["brightness"] = max(0, min(100, int(round(int(rd(z + "/brightness", "0") or 0) * 100.0 / top))))
    except Exception:
        out["brightness"] = 0
    if zones:
        parts = rd(z + "/multi_intensity", "").split()
        if len(parts) >= 3:
            try:
                order = led_channels(z)
                by_name = {"red": 0, "green": 0, "blue": 0}
                for name, value in zip(order, parts[:3]):
                    by_name[name] = _clamp_byte(int(value))
                raw = (by_name["red"], by_name["green"], by_name["blue"])
                quirk = led_quirk(zones, modef)
                out["quirk"] = quirk
                out["intensity"] = raw
                out["raw_color"] = hex_of(raw)
                out["color"] = hex_of(led_ungain(raw, quirk) if quirk else raw)
            except Exception:
                pass
    if modef:
        idx = rd(modef, "")
        if idx.isdigit():
            for k, v in CLEVO.items():
                if v == int(idx):
                    out["mode"] = k
    return out


def keyboard_devices():
    """event devices of the built-in and external keyboards, for the idle timer"""
    paths = []
    try:
        with open("/proc/bus/input/devices") as f:
            blocks = f.read().split("\n\n")
    except Exception:
        return paths
    for block in blocks:
        handlers = ""
        for line in block.splitlines():
            if line.startswith("H:"):
                handlers = line.split("=", 1)[1] if "=" in line else line[2:]
                break
        words = handlers.split()
        if "kbd" not in words:
            continue
        for word in words:
            if re.fullmatch(r"event\d+", word):
                paths.append("/dev/input/" + word)
    return sorted(set(paths))


def keyboard_readable():
    """can the daemon read key presses to notice that the user is back?"""
    return any(os.access(path, os.R_OK) for path in keyboard_devices())


# ---------- the curve ----------
def clean_curve(points):
    out = []
    try:
        for p in points or []:
            t, s = float(p[0]), float(p[1])
            out.append([max(20, min(110, int(round(t)))), max(0, min(100, int(round(s))))])
    except Exception:
        pass
    if len(out) < 2:
        out = [list(p) for p in DEFAULT_CURVE]
    out.sort(key=lambda p: p[0])
    dedup = []
    for p in out:
        if dedup and p[0] == dedup[-1][0]:
            dedup[-1][1] = max(dedup[-1][1], p[1])
        else:
            dedup.append(p)
    return dedup


def curve_at(points, temp):
    pts = clean_curve(points)
    if temp is None or temp <= 0:
        return 0
    if temp <= pts[0][0]:
        return pts[0][1]
    for i in range(1, len(pts)):
        t0, s0 = pts[i - 1]
        t1, s1 = pts[i]
        if temp <= t1:
            if t1 == t0:
                return s1
            return int(round(s0 + (s1 - s0) * (temp - t0) / float(t1 - t0)))
    return pts[-1][1]


def snap(v):
    """the firmware moves in steps of about 5%, and 0 means off"""
    v = max(0, min(100, int(v)))
    if v <= 0:
        return 0
    if v < 25:
        return 25
    return int((v + 2) / 5) * 5


def step(cur, target):
    """one second of fan ramping.

    A fan never jumps to a high speed from a stop and never stops just because
    the curve briefly asks for 0%: it starts at the minimum speed the firmware
    understands (25%) and climbs or falls in small steps.  The firmware itself
    rejects 1..24% and treats them as 25%, so a value below 25 is either 0
    (off) or 25.
    """
    cur, target = max(0, min(100, int(cur))), max(0, min(100, int(target)))
    if target <= 0:
        if cur <= 25:
            return 0
        return max(25, cur - 6)
    if target < 25:
        target = 25
    if cur <= 0:
        return min(target, 25)
    if target > cur:
        return min(target, cur + 8)
    return max(target, cur - 6)


def daemon_pid():
    try:
        with open(os.path.join(CACHE, "daemon.pid")) as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        return pid
    except Exception:
        return 0
