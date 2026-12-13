"""The state file of the Windows build.

Same shape as the Linux one, so a state.json can be copied between the two:
"rgb" with the colour, the brightness and the effect, "fans" with the curve and
the per-fan mode, "power" with the firmware mode and the graphics clock cap,
and "lang".  On Windows it lives in %APPDATA%\\HaseeTX9CC.
"""
import json
import os

DEFAULT_COLOR = "#7C4DFF"
DEFAULT_CURVE = [[35, 0], [45, 25], [55, 35], [65, 50], [75, 65], [85, 82], [95, 100]]


def state_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "HaseeTX9CC")


def legacy_state_dir():
    """where the build with the old spelling kept its state"""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "HasseTX9CC")


def state_path():
    return os.path.join(state_dir(), "state.json")


def legacy_state_path():
    return os.path.join(legacy_state_dir(), "state.json")


def default_state():
    return {
        "rgb": {"on": True, "brightness": 80, "color": DEFAULT_COLOR, "mode": "static"},
        "fans": {"enabled": True, "curve": [list(p) for p in DEFAULT_CURVE],
                 "fans": [{"auto": True, "speed": 45} for _ in range(3)]},
        # firmware power profile and the NVIDIA clock cap (0 = no cap)
        "power": {"profile": 3, "gpu_max": 0, "chosen": False},
        "lang": "",
    }


def _merge(base, extra):
    out = json.loads(json.dumps(base))
    if isinstance(extra, dict):
        for key, value in extra.items():
            if key in out and isinstance(out[key], dict) and isinstance(value, dict):
                out[key] = _merge(out[key], value)
            else:
                out[key] = value
    return out


def _clean_power(state):
    """keep the two power knobs inside what the UI and the helper understand"""
    config = state.get("power")
    if not isinstance(config, dict):
        config = {}
        state["power"] = config
    try:
        config["profile"] = int(config.get("profile", 3))
    except Exception:
        config["profile"] = 3
    if config["profile"] not in (0, 1, 2, 3):
        config["profile"] = 3
    try:
        config["gpu_max"] = int(config.get("gpu_max", 0))
    except Exception:
        config["gpu_max"] = 0
    if config["gpu_max"] not in (0, 900, 1200, 1500, 1800):
        config["gpu_max"] = 0
    config["chosen"] = config.get("chosen") is True
    return state


def load_state():
    try:
        with open(state_path()) as f:
            return _clean_power(_merge(default_state(), json.load(f)))
    except Exception:
        pass
    try:                                # settings of the build with the old spelling
        with open(legacy_state_path()) as f:
            state = _clean_power(_merge(default_state(), json.load(f)))
        save_state(state)
        return state
    except Exception:
        return _clean_power(default_state())


def save_state(state):
    try:
        os.makedirs(state_dir(), exist_ok=True)
        tmp = state_path() + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, state_path())
    except Exception:
        pass
