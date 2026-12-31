"""daemon: keeps the keyboard effect and the fan curve applied without a window open.

It reads ~/.config/haseetx9-cc/state.json every tick, so pressing a button in the window is enough: the
file is rewritten and the next tick picks it up. Started by haseetx9-controlcenter.service (a systemd user unit
installed by install.sh), or by the window directly when systemd is not there.
"""
import math
import os
import signal
import struct
import time

from . import core, fans, power


def _write_pid():
    try:
        os.makedirs(core.CACHE, exist_ok=True)
        with open(os.path.join(core.CACHE, "daemon.pid"), "w") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass


def _drop_pid():
    try:
        os.remove(os.path.join(core.CACHE, "daemon.pid"))
    except Exception:
        pass


class Painter:
    """the software effects of a one-zone keyboard: rainbow and breathe"""

    def __init__(self):
        self.t0 = time.time()
        self.zones = []
        self.modef = ""
        self.zones_at = 0.0
        self.quirk = False
        self.orders = {}
        self.last_key = None

    def _refresh_zones(self):
        now = time.time()
        if not self.zones or now - self.zones_at > 3.0:
            self.zones, _, self.modef = core.find_leds()
            self.zones_at = now
            self.quirk = core.led_quirk(self.zones, self.modef)
            self.orders = {z: core.led_channels(z) for z in self.zones}
            self.last_key = None
        return self.zones

    def frame(self, rgb, force=False):
        zones = self._refresh_zones()
        if not zones or self.modef:
            return                      # a three-zone firmware runs its own effects
        mode = rgb["mode"]
        if not rgb.get("on", True) or int(rgb.get("brightness", 0)) <= 0:
            self.last_key = None
            return
        if mode == "rainbow":
            color = core.hsv_rgb((time.time() - self.t0) * 0.055)
        elif mode == "breathe":
            k = 0.3 + 0.7 * (0.5 + 0.5 * math.sin((time.time() - self.t0) * 1.7))
            color = tuple(int(round(v * k)) for v in core.rgb_of(rgb["color"]))
        else:
            self.last_key = None
            return
        # The Clevo one-zone driver lowers red and blue in firmware; compensate
        # every frame, otherwise the animation is dark and the wrong hue.
        wires = tuple(
            (z, core.led_wire(color, self.quirk,
                              self.orders.get(z, ("red", "green", "blue"))))
            for z in zones)
        key = (mode, tuple(wire for _, wire in wires))
        # the same frame twice is a wasted ACPI call
        if not force and key == self.last_key:
            return
        self.last_key = key
        for z, wire in wires:
            core.wr(z + "/multi_intensity", "%d %d %d" % wire)


class IdleWatcher:
    """reads key presses from /dev/input/event* without any extra dependency"""

    EVENT = struct.Struct("@llHHi")     # struct input_event: timeval, type, code, value
    EV_KEY = 1

    def __init__(self):
        self.fds = {}
        self.buffers = {}
        self.available = False
        self.next_scan = 0.0

    def _drop(self, path):
        fd = self.fds.pop(path, None)
        self.buffers.pop(path, None)
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass

    def _scan(self, now):
        paths = set(core.keyboard_devices())
        for path in list(self.fds):
            if path not in paths:
                self._drop(path)
        for path in sorted(paths):
            if path in self.fds:
                continue
            try:
                flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
                self.fds[path] = os.open(path, flags)
            except OSError:
                pass
        self.available = bool(self.fds)
        self.next_scan = now + 5.0

    def poll(self, now):
        """True when a key was pressed since the previous call"""
        if now >= self.next_scan:
            self._scan(now)
        active = False
        size = self.EVENT.size
        for path, fd in list(self.fds.items()):
            try:
                for _ in range(32):
                    chunk = os.read(fd, size * 64)
                    if not chunk:
                        break
                    buf = self.buffers.get(path, b"") + chunk
                    count = len(buf) // size
                    data, self.buffers[path] = buf[:count * size], buf[count * size:]
                    for off in range(0, len(data), size):
                        _sec, _usec, kind, _code, value = self.EVENT.unpack_from(data, off)
                        if kind == self.EV_KEY and value in (1, 2):
                            active = True
                    if len(chunk) < size * 64:
                        break
            except BlockingIOError:
                pass
            except OSError:
                self._drop(path)
        self.available = bool(self.fds)
        return active

    def close(self):
        for path in list(self.fds):
            self._drop(path)


class FanKeeper:
    """keeps the fan curve applied; writes only when a speed actually changes"""

    REFRESH = 5.0

    def __init__(self):
        self.last = 0.0
        self.last_speed = {}
        self.last_temp = {}
        self.last_written = None
        self.last_write = 0.0
        self.was_enabled = None
        self.auto_done = False
        self.backend = None

    def _open(self):
        if self.backend is None:
            bk, _ = fans.detect()
            self.backend = bk
        return self.backend

    def _release(self, restore=False):
        bk = self.backend
        self.backend = None
        if bk is not None:
            if restore:
                try:
                    bk.auto()
                except Exception:
                    pass
            try:
                bk.close()
            except Exception:
                pass
        self.last_speed = {}
        self.last_temp = {}
        self.last_written = None
        self.last_write = 0.0
        self.auto_done = False

    def close(self):
        # Never leave the fans stuck at the last manual value when the daemon
        # stops (logout, shutdown, service restart): hand them back to firmware.
        if self.backend is not None and self.was_enabled:
            try:
                self.backend.auto()
            except Exception:
                pass
        self._release(False)

    def tick(self, st):
        now = time.monotonic()
        if now - self.last < 1.0:
            return
        self.last = now
        cfg = st["fans"]
        bk = self._open()
        if bk is None:
            return
        try:
            live = bk.fans()
        except Exception:
            self._release(False)
            return
        if not cfg.get("enabled", True):
            if not self.auto_done:
                try:
                    bk.auto()
                    self.auto_done = True
                    self.last_written = None
                    self.last_speed = {}
                    self.last_temp = {}
                except Exception:
                    self._release(False)
                self.was_enabled = False
            return
        self.auto_done = False
        self.was_enabled = True
        speeds = []
        for i, f in enumerate(live):
            choice = cfg["fans"][i] if i < len(cfg["fans"]) else {"auto": True, "speed": 45}
            if not f.get("present"):
                speed = core.snap(f.get("speed", 0))
                self.last_speed[i] = speed
                speeds.append(speed)
                continue
            cur = self.last_speed.get(i, f.get("speed", 0))
            if choice.get("auto", True):
                temp = f.get("temp", -1)
                if temp and temp > 1:
                    self.last_temp[i] = temp
                else:
                    # a sensor that drops out for a moment must not stop the fan
                    temp = self.last_temp.get(i, 55)
                target = core.snap(core.curve_at(cfg["curve"], temp))
            else:
                target = core.snap(int(choice.get("speed", 45)))
            nxt = core.snap(core.step(cur, target))
            self.last_speed[i] = nxt
            speeds.append(nxt)
        # Writing the same speed every second is pointless; a slow refresh
        # still recovers if the firmware or another tool reset the fans.
        if speeds == self.last_written and now - self.last_write < self.REFRESH:
            return
        try:
            bk.set_speeds(speeds)
        except Exception:
            self._release(False)
            return
        self.last_written = list(speeds)
        self.last_write = now


def run():
    if core.daemon_pid() not in (0, os.getpid()):
        return 1                      # one daemon per user is enough
    _write_pid()

    stop = {"v": False}

    def bye(*_):
        stop["v"] = True

    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        try:
            signal.signal(s, bye)
        except Exception:
            pass

    painter = Painter()
    keeper = FanKeeper()
    power_keeper = power.PowerKeeper()
    watcher = IdleWatcher()
    next_frame = 0.0
    last_activity = time.monotonic()
    last_state_mtime = None
    last_rgb_key = None
    idle_applied = False
    was_idle = False
    try:
        while not stop["v"]:
            st = core.load_state()
            rgb = st["rgb"]
            now = time.monotonic()

            # A key press, or any action in the window/CLI that saved state,
            # counts as use and resets the backlight idle timer.
            if watcher.poll(now):
                last_activity = now
            try:
                mtime = os.stat(core.STATE).st_mtime_ns
            except OSError:
                mtime = 0
            if last_state_mtime is None:
                last_state_mtime = mtime
            elif mtime != last_state_mtime:
                last_state_mtime = mtime
                last_activity = now

            rgb_key = (rgb.get("on") is not False, int(rgb.get("brightness", 0)),
                       rgb.get("color"), rgb.get("mode"))
            initial_rgb = last_rgb_key is None
            rgb_changed = rgb_key != last_rgb_key
            if rgb_changed:
                last_rgb_key = rgb_key

            want_on = rgb.get("on") is not False and int(rgb.get("brightness", 0)) > 0
            idle_off = int(rgb.get("idle_off", 0) or 0)
            idle_now = (idle_off > 0 and watcher.available and want_on
                        and now - last_activity >= idle_off)
            if idle_now:
                if not idle_applied:
                    try:
                        core.set_led_level(0)
                    except Exception:
                        pass
                    idle_applied = True
                    painter.last_key = None
            else:
                if was_idle or rgb_changed:
                    # first run after boot, a state change or the user is back:
                    # restore brightness, colour and the current effect.  When
                    # the app starts with lighting switched off it leaves the
                    # hardware alone (another tool may own it); an explicit
                    # switch-off while running still reaches the keyboard.
                    if want_on or not initial_rgb:
                        try:
                            core.apply_rgb(rgb)
                        except Exception:
                            pass
                    painter.last_key = None
                    if want_on and rgb.get("mode") in core.SOFT:
                        try:
                            painter.frame(rgb, force=True)
                        except Exception:
                            pass
                    next_frame = now + 0.09
                idle_applied = False
                if now >= next_frame:
                    try:
                        painter.frame(rgb)
                    except Exception:
                        pass
                    next_frame = now + 0.09
            was_idle = idle_now

            try:
                keeper.tick(st)
            except Exception:
                pass
            try:
                power_keeper.tick(st)
            except Exception:
                pass
            time.sleep(0.05)
    finally:
        keeper.close()
        watcher.close()
        _drop_pid()
    return 0
