"""window: the keyboard page and the fans page, in libadwaita.

Only the widgets that exist in libadwaita 1.2 are used (Adw.Clamp, Adw.StatusPage, Adw.ToastOverlay,
Adw.AboutWindow), so the app starts on Debian 12 and Ubuntu 24.04 too, not just on the newest releases.

The layout is responsive: a two-column board (colour + effects, curve + fans) that folds into a single
column when the window is narrow, and a live preview of the keyboard that paints the chosen effect.
"""
import colorsys
import math
import os
import subprocess
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, Gio, GLib, Gdk  # noqa: E402

from .. import core, fans, grant, power, services  # noqa: E402
from .. import i18n  # noqa: E402
from ..i18n import tr  # noqa: E402
from ..tray import Tray  # noqa: E402
from .widgets import ColorWheel, CurveEditor  # noqa: E402

CSS = """
.card {
  border-radius: 20px;
  padding: 18px;
  background-color: alpha(currentColor, 0.045);
  border: 1px solid alpha(currentColor, 0.07);
}
.hero {
  border-radius: 26px;
  padding: 18px;
  border: 1px solid alpha(currentColor, 0.07);
}
.section { font-weight: 600; }
.note { font-size: 0.92em; opacity: 0.62; }
.big { font-size: 1.18em; font-weight: 700; }
.mono { font-family: monospace; }
.page-title { font-size: 1.65em; font-weight: 800; }
.page-sub { opacity: 0.6; }
.banner {
  background-color: alpha(currentColor, 0.09);
  border-radius: 14px;
  padding: 10px 12px;
}
.tabs {
  background-color: alpha(currentColor, 0.055);
  border: 1px solid alpha(currentColor, 0.06);
  border-radius: 999px;
  padding: 3px;
}
.tab {
  border-radius: 999px;
  padding: 5px 13px;
  background: none;
  box-shadow: none;
  border: none;
  transition: background-color 140ms;
}
.tab:hover { background-color: alpha(currentColor, 0.08); }
.tab:checked { background-color: alpha(currentColor, 0.14); }
.effect {
  padding: 11px 14px;
  border-radius: 16px;
  border: 1px solid alpha(currentColor, 0.06);
  background-color: alpha(currentColor, 0.03);
  transition: background-color 140ms, border-color 140ms;
}
.effect:hover { background-color: alpha(currentColor, 0.075); }

.effect .check { opacity: 0; transition: opacity 140ms; }
.effect:checked .check { opacity: 1; }
.chip { padding: 5px; border-radius: 999px; background: none; box-shadow: none; }
.chip:hover { background-color: alpha(currentColor, 0.1); }
.tile {
  border-radius: 18px;
  padding: 14px 16px;
  background-color: alpha(currentColor, 0.035);
  border: 1px solid alpha(currentColor, 0.06);
}
.temp { font-size: 1.9em; font-weight: 800; }
.value { font-feature-settings: "tnum"; }
"""

# the colours the quick row offers: hex, translation key, tooltip colour name
PRESETS = (
    ("#7C4DFF", "violet"), ("#4D8BFF", "blue"), ("#34D3C0", "mint"), ("#8BE04E", "lime"),
    ("#FFD166", "gold"), ("#FF6B6B", "coral"), ("#FF8CA1", "rose"), ("#B8F1FF", "ice"),
)


def accent_pair(hexcolor):
    """an accent taken from the chosen colour, but kept readable on the dark theme"""
    r, g, b = (v / 255.0 for v in core.rgb_of(hexcolor))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    s = max(0.55, s)
    v = max(0.58, min(0.92, v))
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return core.hex_of((r * 255, g * 255, b * 255)), ("#141414" if lum > 0.58 else "#FFFFFF")



class SplitColumns(Gtk.Box):
    """two columns while there is room, one column when narrow"""

    def __init__(self, threshold=760, spacing=14, homogeneous=True):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)
        self.threshold = threshold
        self._homogeneous = homogeneous
        self._alive = True
        self.set_homogeneous(homogeneous)
        self.connect("destroy", self._gone)
        GLib.timeout_add(140, self._poll)

    def _gone(self, *_):
        self._alive = False

    def _poll(self):
        if not self._alive:
            return False
        w = self.get_width()
        if w > 0:
            want = Gtk.Orientation.HORIZONTAL if w >= self.threshold else Gtk.Orientation.VERTICAL
            if self.get_orientation() != want:
                self.set_homogeneous(want == Gtk.Orientation.HORIZONTAL and self._homogeneous)
                self.set_orientation(want)
        return True


class TabBar(Gtk.Box):
    """the three pages as one pill row, with an icon for each; labels fold away when narrow"""

    def __init__(self, stack):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self.add_css_class("tabs")
        self.stack = stack
        self.buttons = {}
        self.labels = {}
        self._syncing = False
        self._alive = True
        previous = None
        for name, key, icon in (
                ("keyboard", "page.keyboard", "input-keyboard-symbolic"),
                ("fans", "page.fans", "weather-windy-symbolic"),
                ("power", "page.power", "power-profile-performance-symbolic")):
            button = Gtk.ToggleButton()
            button.add_css_class("tab")
            button.add_css_class("flat")
            button.set_tooltip_text(tr(key))
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
            row.append(Gtk.Image.new_from_icon_name(icon))
            label = Gtk.Label(label=tr(key))
            row.append(label)
            button.set_child(row)
            if previous is not None:
                button.set_group(previous)
            button.connect("toggled", self._on_toggled, name)
            self.append(button)
            self.buttons[name] = button
            self.labels[name] = label
            previous = button
        stack.connect("notify::visible-child-name", self._sync)
        self.connect("destroy", self._gone)
        GLib.timeout_add(200, self._poll)
        self._sync()

    def _gone(self, *_):
        self._alive = False

    def _poll(self):
        if not self._alive:
            return False
        root = self.get_root()
        width = root.get_width() if root is not None else self.get_width()
        # do not decide before the window is mapped: hiding the labels shrinks
        # the bar so much that the next measurement would keep them hidden
        if width > 0:
            wide = width >= 640
            for label in self.labels.values():
                label.set_visible(wide)
        return True

    def _on_toggled(self, button, name):
        if self._syncing or not button.get_active():
            return
        self.stack.set_visible_child_name(name)

    def _sync(self, *_):
        name = self.stack.get_visible_child_name()
        button = self.buttons.get(name)
        if button is None or button.get_active():
            return
        self._syncing = True
        try:
            button.set_active(True)
        finally:
            self._syncing = False


def round_rect(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Swatch(Gtk.DrawingArea):
    def __init__(self, size=38):
        super().__init__()
        self._color = (1, 1, 1)
        self.set_size_request(size, size)
        self.set_draw_func(self._draw)

    def set_hex(self, hexcolor):
        self._color = tuple(v / 255.0 for v in core.rgb_of(hexcolor))
        self.queue_draw()

    def _draw(self, area, cr, w, h):
        r = min(w, h) / 2 - 2
        cr.set_source_rgba(*self._color, 1)
        cr.arc(w / 2, h / 2, r, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.3)
        cr.set_line_width(1.5)
        cr.arc(w / 2, h / 2, r, 0, 2 * math.pi)
        cr.stroke()


class EffectIcon(Gtk.DrawingArea):
    """a tiny visual of what the effect does"""

    def __init__(self, mode, size=34):
        super().__init__()
        self.mode = mode
        self.color = (255, 255, 255)
        self.set_size_request(size, size)
        self.set_draw_func(self._draw)

    def set_hex(self, hexcolor):
        self.color = core.rgb_of(hexcolor)
        self.queue_draw()

    def _draw(self, area, cr, w, h):
        cx, cy, r = w / 2.0, h / 2.0, min(w, h) / 2.0 - 4
        if self.mode == "static":
            cr.set_source_rgb(*(v / 255.0 for v in self.color))
            cr.arc(cx, cy, r, 0, 2 * math.pi)
            cr.fill()
        elif self.mode == "rainbow":
            for i in range(24):
                a0 = i / 24.0 * 2 * math.pi
                a1 = (i + 1) / 24.0 * 2 * math.pi
                rgb = core.hue_rgb(i / 24.0 + 0.05, 0.85, 1)
                cr.set_source_rgb(*(v / 255.0 for v in rgb))
                cr.arc(cx, cy, r, a0, a1 + 0.02)
                cr.line_to(cx, cy)
                cr.close_path()
                cr.fill()
            cr.set_source_rgba(0, 0, 0, 0.55)
            cr.arc(cx, cy, r * 0.45, 0, 2 * math.pi)
            cr.fill()
        else:                                    # breathe: rings fading out
            for k in range(4):
                a = 0.75 - k * 0.17
                cr.set_source_rgba(*(v / 255.0 for v in self.color), a)
                cr.set_line_width(2.0)
                cr.arc(cx, cy, r * (1 - k * 0.24), 0, 2 * math.pi)
                cr.stroke()


class PreviewKeyboard(Gtk.DrawingArea):
    """a small laptop keyboard that lights up with the chosen colour and effect"""

    ROWS = (
        [1] * 13 + [1.6],
        [1.5] + [1] * 11 + [1.5],
        [1.8] + [1] * 9 + [1.7] + [1],
        [1] * 10 + [1.8],
        [2.2, 1.2, 5.4, 1.2, 2.2],
    )

    def __init__(self):
        super().__init__()
        self.set_size_request(-1, 184)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)
        self.mode = "static"
        self.color = (255, 255, 255)
        self.on = True
        self.level = 80
        self._t0 = time.time()
        self._timer = 0
        self.connect("map", self._start)
        self.connect("unmap", self._stop)

    def set_state(self, mode, color, on, level):
        self.mode = mode
        self.color = core.rgb_of(color)
        self.on = bool(on)
        self.level = int(level)
        self.queue_draw()
        if self.mode in core.SOFT and self.on and self.level > 0:
            self._start()
        else:
            self._stop()

    def _start(self, *_):
        if not self._timer and self.mode in core.SOFT and self.on and self.level > 0:
            self._timer = GLib.timeout_add(50, self._tick)

    def _stop(self, *_):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _tick(self):
        self.queue_draw()
        return True

    def _key_color(self, col, row, t):
        level = self.level / 100.0
        if self.mode == "rainbow":
            return core.hue_rgb((col * 0.018 + row * 0.03 + t * 0.06) % 1.0, 0.9, 1), level
        if self.mode == "breathe":
            k = 0.35 + 0.65 * (0.5 + 0.5 * math.sin((t - self._t0) * 1.7))
            return self.color, level * k
        return self.color, level

    def _draw(self, area, cr, w, h):
        t = time.time()
        deck_w = max(220.0, min(w - 28.0, 620.0, (h - 18.0) / 0.46))
        deck_h = deck_w * 0.46
        x0 = (w - deck_w) / 2.0
        y0 = (h - deck_h) / 2.0

        # the glow the keys throw on the desk
        if self.on and self.level > 0:
            rgb, level = self._key_color(6, 0, t)
            g = __import__("cairo").RadialGradient(
                w / 2.0, y0 + deck_h * 0.7, deck_w * 0.05,
                w / 2.0, y0 + deck_h * 0.7, deck_w * 0.62)
            g.add_color_stop_rgba(0, rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0, 0.30 * level)
            g.add_color_stop_rgba(1, 0, 0, 0, 0)
            cr.set_source(g)
            cr.paint()

        # the deck
        cr.set_source_rgba(0, 0, 0, 0.45)
        round_rect(cr, x0, y0 + 5, deck_w, deck_h, 16)
        cr.fill()
        cr.set_source_rgb(0.13, 0.13, 0.17)
        round_rect(cr, x0, y0, deck_w, deck_h, 16)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.10)
        cr.set_line_width(1)
        round_rect(cr, x0 + 0.5, y0 + 0.5, deck_w - 1, deck_h - 1, 15.5)
        cr.stroke()

        # keys
        pad = deck_w * 0.030
        gap = deck_w * 0.007
        rows = len(self.ROWS)
        bottom = deck_h * 0.80
        key_area_h = bottom - pad
        key_h = (key_area_h - gap * (rows - 1)) / rows
        for r, weights in enumerate(self.ROWS):
            total = float(sum(weights))
            usable = deck_w - 2 * pad - gap * (len(weights) - 1)
            y = y0 + pad + r * (key_h + gap)
            x = x0 + pad
            for c, weight in enumerate(weights):
                kw = usable * weight / total
                if self.on and self.level > 0:
                    rgb, level = self._key_color(c + r, r, t)
                    cr.set_source_rgba(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0,
                                       max(0.08, min(1.0, level)))
                else:
                    cr.set_source_rgb(0.22, 0.22, 0.27)
                round_rect(cr, x, y, kw, key_h, min(5.0, key_h / 3))
                cr.fill()
                cr.set_source_rgba(1, 1, 1, 0.07)
                cr.set_line_width(1)
                round_rect(cr, x + 0.5, y + 0.5, kw - 1, key_h - 1, min(5.0, key_h / 3))
                cr.stroke()
                x += kw + gap

        # the touchpad
        tw = deck_w * 0.30
        th = deck_h * 0.11
        cr.set_source_rgba(1, 1, 1, 0.05)
        round_rect(cr, w / 2.0 - tw / 2.0, y0 + deck_h * 0.845, tw, th, th / 2)
        cr.fill()


class Banner(Gtk.Revealer):
    """a quiet strip at the top: the hardware is there, but only root can write it"""

    def __init__(self, text, on_click):
        super().__init__()
        self.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.set_reveal_child(False)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        box.add_css_class("banner")
        box.set_margin_top(8)
        box.set_margin_bottom(2)
        self.label = Gtk.Label(label=text, xalign=0, wrap=True)
        self.label.set_hexpand(True)
        box.append(self.label)
        btn = Gtk.Button(label=tr("setup.button"))
        btn.add_css_class("suggested-action")
        btn.set_valign(Gtk.Align.CENTER)
        btn.connect("clicked", lambda *_: on_click())
        box.append(btn)
        self.set_child(box)

    def set_text(self, text):
        self.label.set_text(text)


def card(spacing=14, css="card"):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.add_css_class(css)
    box.set_margin_top(6)
    box.set_margin_bottom(6)
    return box


def title_label(text):
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.add_css_class("section")
    return lbl


def dim_label(text="", wrap=True):
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.add_css_class("note")
    lbl.set_wrap(wrap)
    return lbl


def page_heading(title, subtitle):
    """a big title and a quiet line under it, so the page does not start with a bare card"""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.set_margin_top(4)
    box.set_margin_bottom(2)
    big = Gtk.Label(label=title, xalign=0)
    big.add_css_class("page-title")
    big.set_wrap(True)
    box.append(big)
    sub = Gtk.Label(label=subtitle, xalign=0)
    sub.add_css_class("page-sub")
    sub.set_wrap(True)
    box.append(sub)
    return box


class PresetButton(Gtk.Button):
    """one quick colour: a dot that applies the colour on click"""

    def __init__(self, hexcolor, name, on_pick):
        super().__init__()
        self.hexcolor = hexcolor
        self.add_css_class("chip")
        self.add_css_class("flat")
        self.set_tooltip_text(name)
        dot = Swatch(26)
        dot.set_hex(hexcolor)
        dot.set_can_target(False)
        self.set_child(dot)
        self.connect("clicked", lambda *_: on_pick(hexcolor))


def preset_row(on_pick):
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    row.set_halign(Gtk.Align.CENTER)
    for hexcolor, key in PRESETS:
        row.append(PresetButton(hexcolor, tr("rgb.preset_" + key), on_pick))
    return row


def linked_box():
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    box.add_css_class("linked")
    box.add_css_class("modes")
    return box


def hsv_of(hexcolor):
    """a hex colour -> hue, saturation (the value is always 1 here)"""
    s = (hexcolor or "#000000").lstrip("#")
    try:
        r, g, b = (int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except Exception:
        r, g, b = 0, 0, 0
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    h = 0.0
    if d > 1e-4:
        if mx == r:
            h = ((g - b) / d) % 6
        elif mx == g:
            h = (b - r) / d + 2
        else:
            h = (r - g) / d + 4
        h /= 6
    return h, (d / mx if mx > 1e-4 else 0)


class KeyboardPage(Gtk.ScrolledWindow):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.st = core.load_state()
        self._bright_user = 0.0
        self._bright_timeout = 0
        self._wheel_user = 0.0
        self._setting = False
        self._mode_keys = ()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self.clamp = Adw.Clamp(maximum_size=980, tightening_threshold=620)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.set_margin_top(16)
        self.box.set_margin_bottom(16)
        self.box.set_margin_start(14)
        self.box.set_margin_end(14)
        self.clamp.set_child(self.box)
        self.set_child(self.clamp)

        self.banner = Banner(tr("rgb.cant_write"), win.ask_access)
        self.box.append(self.banner)

        self.missing = Adw.StatusPage()
        self.missing.set_icon_name("input-keyboard-symbolic")
        self.missing.set_title(tr("rgb.missing"))
        self.missing.set_description(tr("rgb.missing_hint"))
        btn = Gtk.Button(label=tr("setup.button"))
        btn.add_css_class("suggested-action")
        btn.set_halign(Gtk.Align.CENTER)
        btn.connect("clicked", lambda *_: win.ask_access())
        self.missing.set_child(btn)
        self.missing.set_visible(False)
        self.box.append(self.missing)

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.append(self.content)
        self.content.append(page_heading(tr("rgb.title"), tr("page.keyboard.subtitle")))

        # ----- the hero: a keyboard that lights up -----
        hero = SplitColumns(threshold=640, spacing=18, homogeneous=False)
        hero.add_css_class("card")
        hero.add_css_class("hero")
        self.content.append(hero)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        left.set_hexpand(True)
        left.set_valign(Gtk.Align.CENTER)
        hero.append(left)

        self.preview = PreviewKeyboard()
        self.preview.set_valign(Gtk.Align.CENTER)
        left.append(self.preview)
        self.presets = preset_row(self._pick_preset)
        left.append(self.presets)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        side.set_valign(Gtk.Align.CENTER)
        side.set_size_request(230, -1)
        side.set_hexpand(False)
        self.big_state = Gtk.Label(label="", xalign=0)
        self.big_state.add_css_class("big")
        side.append(self.big_state)
        self.hex = Gtk.Label(label="#000000", xalign=0)
        self.hex.add_css_class("mono")
        self.hex.add_css_class("note")
        side.append(self.hex)
        side.append(Gtk.Box())
        power = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        power.append(Gtk.Image.new_from_icon_name("display-brightness-symbolic"))
        self.power_label = Gtk.Label(label=tr("rgb.power"), xalign=0)
        self.power_label.set_hexpand(True)
        power.append(self.power_label)
        self.power = Gtk.Switch()
        self.power.set_valign(Gtk.Align.CENTER)
        self.power.connect("notify::active", self._on_power)
        power.append(self.power)
        side.append(power)
        hero.append(side)

        # ----- the wheel and the effects, side by side when wide -----
        board = SplitColumns(threshold=780, spacing=14)
        self.content.append(board)

        c1 = card(12)
        board.append(c1)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.swatch = Swatch(30)
        head.append(self.swatch)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        names.append(title_label(tr("rgb.color")))
        self.hex2 = Gtk.Label(label="#000000", xalign=0)
        self.hex2.add_css_class("mono")
        self.hex2.add_css_class("note")
        names.append(self.hex2)
        head.append(names)
        c1.append(head)

        self.wheel = ColorWheel(214)
        self.wheel.set_halign(Gtk.Align.CENTER)
        self.wheel.connect("picked", self._on_wheel)
        self.wheel.connect("committed", self._on_wheel_done)
        c1.append(self.wheel)
        hint = dim_label(tr("rgb.drag"))
        hint.set_halign(Gtk.Align.CENTER)
        c1.append(hint)
        gap = Gtk.Box()
        gap.set_vexpand(True)
        c1.append(gap)

        brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        brow.append(Gtk.Image.new_from_icon_name("display-brightness-symbolic"))
        self.bright = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.bright.set_draw_value(False)
        self.bright.set_hexpand(True)
        self.bright.set_valign(Gtk.Align.CENTER)
        self.bright.connect("value-changed", self._on_bright)
        brow.append(self.bright)
        self.bright_val = Gtk.Label(label="80%")
        self.bright_val.add_css_class("value")
        self.bright_val.set_width_chars(4)
        brow.append(self.bright_val)
        c1.append(brow)

        c2 = card(10)
        board.append(c2)
        c2.append(title_label(tr("rgb.effects")))
        self.modes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c2.append(self.modes)
        self.toggles = {}
        self.icons = {}
        self.note = dim_label(tr("rgb.soft_note"))
        c2.append(self.note)
        keep = dim_label(tr("rgb.keep_hint"))
        c2.append(keep)
        idle_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        idle_card.add_css_class("tile")
        idle_card.set_margin_top(6)
        idle_card.append(title_label(tr("rgb.idle_title")))
        idle_card.append(dim_label(tr("rgb.idle_hint")))
        self.idle_values = [0, 15, 30, 60, 120, 300, 600, 1800]
        self.idle_combo = Gtk.DropDown.new_from_strings([self._idle_label(v) for v in self.idle_values])
        self.idle_combo.set_halign(Gtk.Align.START)
        self.idle_combo.connect("notify::selected", self._on_idle)
        idle_card.append(self.idle_combo)
        self.idle_warn = dim_label(tr("rgb.idle_no_input"))
        self.idle_warn.set_visible(False)
        idle_card.append(self.idle_warn)
        c2.append(idle_card)
        tail = Gtk.Box()
        tail.set_vexpand(True)
        c2.append(tail)
        self._build_modes("")

        self._apply_state_to_ui()

    # ---------- state -> ui ----------
    def _idle_label(self, seconds):
        if seconds <= 0:
            return tr("rgb.idle_never")
        if seconds < 60:
            return tr("rgb.idle_sec") % seconds
        if seconds % 60 == 0:
            return tr("rgb.idle_min") % (seconds // 60)
        return tr("rgb.idle_sec") % seconds

    def _apply_state_to_ui(self):
        st = self.st["rgb"]
        self._setting = True
        try:
            self.bright.set_value(st["brightness"])
            self.bright_val.set_text("%d%%" % st["brightness"])
            self.power.set_active(st["on"] is not False)
            self.swatch.set_hex(st["color"])
            self.hex.set_text(st["color"])
            self.hex2.set_text(st["color"])
            self.wheel.set_color(*hsv_of(st["color"]))
            cur = int(st.get("idle_off", 0) or 0)
            values = [0, 15, 30, 60, 120, 300, 600, 1800]
            if cur not in values:
                values.append(cur)
                values.sort()
            if values != self.idle_values:
                self.idle_values = values
                self.idle_combo.set_model(Gtk.StringList.new([self._idle_label(v) for v in values]))
            want_idx = values.index(cur)
            if self.idle_combo.get_selected() != want_idx:
                self.idle_combo.set_selected(want_idx)
            t = self.toggles.get(st["mode"])
            if t is not None and not t.get_active():
                t.set_active(True)
            self.win.set_accent(st["color"])
            self._preview()
        finally:
            self._setting = False
        self._update_idle_warning()

    def _preview(self):
        rgb = self.st["rgb"]
        self.preview.set_state(rgb["mode"], rgb["color"], rgb["on"], rgb["brightness"])
        mode = tr("rgb." + rgb["mode"]) if ("rgb." + rgb["mode"]) else rgb["mode"]
        if rgb["on"] is False or int(rgb["brightness"]) <= 0:
            self.big_state.set_text(tr("rgb.off"))
        else:
            self.big_state.set_text("%s · %d%%" % (mode, int(rgb["brightness"])))

    def _build_modes(self, modef):
        keys = tuple(core.mode_keys(["/x"], modef))
        if keys == self._mode_keys:
            return
        self._mode_keys = keys
        self._setting = True
        try:
            for b in list(self.toggles.values()):
                self.modes.remove(b)
            self.toggles = {}
            self.icons = {}
            hints = {"static": tr("rgb.static_hint"), "rainbow": tr("rgb.rainbow_hint"),
                     "breathe": tr("rgb.breathe_hint")}
            prev = None
            for key in keys:
                btn = Gtk.ToggleButton()
                btn.add_css_class("effect")
                btn.set_hexpand(True)
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
                icon = EffectIcon(key)
                icon.set_hex(self.st["rgb"]["color"])
                row.append(icon)
                txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                txt.set_hexpand(True)
                lbl = Gtk.Label(label=tr("rgb." + key), xalign=0)
                lbl.add_css_class("section")
                lbl.set_wrap(True)
                txt.append(lbl)
                h = Gtk.Label(label=hints[key], xalign=0)
                h.add_css_class("note")
                h.set_wrap(True)
                txt.append(h)
                row.append(txt)
                check = Gtk.Image.new_from_icon_name("object-select-symbolic")
                check.add_css_class("check")
                check.set_valign(Gtk.Align.CENTER)
                row.append(check)
                btn.set_child(row)
                if prev is not None:
                    btn.set_group(prev)
                btn.connect("toggled", self._on_mode, key)
                self.modes.append(btn)
                self.toggles[key] = btn
                self.icons[key] = icon
                prev = btn
            mode = self.st["rgb"]["mode"] if self.st["rgb"]["mode"] in keys else "static"
            self.toggles[mode].set_active(True)
        finally:
            self._setting = False

    def reload(self):
        self.st = core.load_state()
        self._apply_state_to_ui()
        self.refresh()

    def refresh(self):
        zones, white, modef = core.find_leds()
        present = bool(zones or white)
        self.missing.set_visible(not present)
        self.content.set_visible(present)
        if not present:
            self.banner.set_reveal_child(False)
            return
        self.banner.set_reveal_child(not core.writable())
        self.note.set_visible(bool(zones) and not modef)
        self._build_modes(modef if zones else "")
        self._update_idle_warning()
        if time.monotonic() - self._wheel_user > 1.5 and time.monotonic() - self._bright_user > 1.5:
            live = core.read_rgb() or {}
            if (live.get("color") and self.st["rgb"]["mode"] == "static"
                    and not core.live_matches(self.st["rgb"], live)):
                self._setting = True
                self.st["rgb"]["color"] = live["color"]
                self.swatch.set_hex(live["color"])
                self.hex.set_text(live["color"])
                self.hex2.set_text(live["color"])
                self.wheel.set_color(*hsv_of(live["color"]))
                for icon in self.icons.values():
                    icon.set_hex(live["color"])
                self._setting = False

    def _update_idle_warning(self):
        timeout = int(self.st["rgb"].get("idle_off", 0) or 0)
        self.idle_warn.set_visible(timeout > 0 and not core.keyboard_readable())

    def _on_idle(self, dropdown, _pspec):
        if self._setting:
            return
        idx = dropdown.get_selected()
        if idx < 0 or idx >= len(self.idle_values):
            return
        self.st["rgb"]["idle_off"] = self.idle_values[idx]
        self._save()
        self._update_idle_warning()

    # ---------- ui -> state ----------
    def _save(self):
        core.save_state(self.st)
        core.apply_rgb(self.st["rgb"])
        services.ensure_running()
        self.win.note_state_saved()
        self._preview()

    def _on_wheel(self, _w, h, s):
        self._wheel_user = time.monotonic()
        self._apply_color(core.hex_of(core.hue_rgb(h, s, 1)))
        self._preview()

    def _pick_preset(self, color):
        self._wheel_user = time.monotonic()
        self._apply_color(color)
        self._save()

    def _apply_color(self, color):
        """the colour is used in four places: the state, the two hex labels, the wheel and the icons"""
        self.st["rgb"]["color"] = color
        self.st["rgb"]["mode"] = "static"
        self.st["rgb"]["on"] = True
        if self.st["rgb"]["brightness"] <= 0:
            self.st["rgb"]["brightness"] = 80
        self.swatch.set_hex(color)
        self.hex.set_text(color)
        self.hex2.set_text(color)
        self.wheel.set_color(*hsv_of(color))
        for icon in self.icons.values():
            icon.set_hex(color)
        if "static" in self.toggles and not self.toggles["static"].get_active():
            self._setting = True
            self.toggles["static"].set_active(True)
            self._setting = False
        self.win.set_accent(color)

    def _on_wheel_done(self, _w):
        self._wheel_user = time.monotonic()
        self._save()

    def _on_power(self, sw, _p):
        if self._setting:
            return
        self.st["rgb"]["on"] = sw.get_active()
        self._save()

    def _on_bright(self, scale):
        if self._setting:
            return
        self._bright_user = time.monotonic()
        v = int(round(scale.get_value()))
        self.bright_val.set_text("%d%%" % v)
        self.st["rgb"]["brightness"] = v
        self.st["rgb"]["on"] = v > 0
        self._preview()
        if self._bright_timeout:
            GLib.source_remove(self._bright_timeout)
        self._bright_timeout = GLib.timeout_add(180, self._push_bright)

    def _push_bright(self):
        self._bright_timeout = 0
        self._save()
        return False

    def _on_mode(self, btn, key):
        if self._setting or not btn.get_active():
            return
        self.st["rgb"]["mode"] = key
        self.st["rgb"]["on"] = True
        if self.st["rgb"]["brightness"] <= 0:
            self.st["rgb"]["brightness"] = 80
        self._save()


class FanRow(Gtk.Box):
    def __init__(self, page, index):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.page = page
        self.index = index
        self.add_css_class("tile")
        self.set_margin_top(4)
        self.set_margin_bottom(4)
        self._setting = False
        self.last_touch = 0.0

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        names.set_hexpand(True)
        self.name = Gtk.Label(label="", xalign=0)
        self.name.add_css_class("section")
        self.name.set_wrap(True)
        self.info = Gtk.Label(label="", xalign=0)
        self.info.add_css_class("note")
        self.info.set_wrap(True)
        names.append(self.name)
        names.append(self.info)
        top.append(names)
        sp = Gtk.Box()
        sp.set_hexpand(True)
        top.append(sp)
        self.temp = Gtk.Label(label="—", xalign=1)
        self.temp.add_css_class("temp")
        self.temp.add_css_class("value")
        self.temp.set_valign(Gtk.Align.START)
        top.append(self.temp)
        self.append(top)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.modes = linked_box()
        self.auto = Gtk.ToggleButton(label=tr("fans.auto"))
        self.manual = Gtk.ToggleButton(label=tr("fans.manual"))
        self.manual.set_group(self.auto)
        self.auto.connect("toggled", self._on_mode)
        self.manual.connect("toggled", self._on_mode)
        self.modes.append(self.auto)
        self.modes.append(self.manual)
        row.append(self.modes)
        sp2 = Gtk.Box()
        sp2.set_hexpand(True)
        row.append(sp2)
        self.val = Gtk.Label(label="45%")
        self.val.add_css_class("value")
        self.val.add_css_class("section")
        self.val.set_width_chars(4)
        row.append(self.val)
        self.append(row)

        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self.scale.set_valign(Gtk.Align.CENTER)
        self.scale.connect("value-changed", self._on_speed)
        self.append(self.scale)

    def update(self, fan, cfg):
        self.name.set_text(fan["name"])
        rpm = fan.get("rpm", -1)
        self.info.set_text("%d rpm" % rpm if rpm > 0 else "")
        self.info.set_visible(rpm > 0)
        self.temp.set_text("%d°" % fan["temp"] if fan.get("temp", -1) > 1 else "—")
        self._setting = True
        try:
            auto = cfg["auto"]
            if auto != self.auto.get_active():
                (self.auto if auto else self.manual).set_active(True)
            self.scale.set_sensitive(not auto)
            self.scale.set_opacity(0.55 if auto else 1.0)
            if time.monotonic() - self.last_touch > 1.5:
                v = fan["speed"] if auto else cfg["speed"]
                self.scale.set_value(v)
                self.val.set_text("%d%%" % v)
        finally:
            self._setting = False

    def _on_mode(self, btn, _p=None):
        if self._setting or not btn.get_active():
            return
        self.last_touch = time.monotonic()
        self.page.set_fan_auto(self.index, btn is self.auto)

    def _on_speed(self, scale):
        if self._setting:
            return
        self.last_touch = time.monotonic()
        v = int(round(scale.get_value()))
        self.val.set_text("%d%%" % v)
        self.page.set_fan_speed(self.index, v)


class FansPage(Gtk.ScrolledWindow):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.st = core.load_state()
        self._setting = False
        self._fan_timeout = {}
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self.clamp = Adw.Clamp(maximum_size=1020, tightening_threshold=640)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.set_margin_top(16)
        self.box.set_margin_bottom(16)
        self.box.set_margin_start(14)
        self.box.set_margin_end(14)
        self.clamp.set_child(self.box)
        self.set_child(self.clamp)

        self.banner = Banner(tr("fans.permission"), win.ask_access)
        self.box.append(self.banner)

        self.missing = Adw.StatusPage()
        self.missing.set_icon_name("preferences-system-symbolic")
        self.missing.set_title(tr("fans.missing"))
        self.missing.set_description(tr("fans.missing_hint"))
        btn = Gtk.Button(label=tr("setup.button"))
        btn.add_css_class("suggested-action")
        btn.set_halign(Gtk.Align.CENTER)
        btn.connect("clicked", lambda *_: win.ask_access())
        self.missing.set_child(btn)
        self.missing.set_visible(False)
        self.box.append(self.missing)

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.append(self.content)
        self.content.append(page_heading(tr("fans.title"), tr("page.fans.subtitle")))

        board = SplitColumns(threshold=860, spacing=14, homogeneous=False)
        self.content.append(board)

        c = card(12)
        c.set_hexpand(True)
        board.append(c)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        lbls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        lbls.set_hexpand(True)
        lbls.append(title_label(tr("fans.curve")))
        lbls.append(dim_label(tr("fans.curve_hint")))
        head.append(lbls)
        sp = Gtk.Box()
        sp.set_hexpand(True)
        head.append(sp)
        self.curve_state = Gtk.Label(label=tr("fans.our_curve"))
        self.curve_state.add_css_class("note")
        self.curve_state.set_valign(Gtk.Align.CENTER)
        head.append(self.curve_state)
        self.curve_switch = Gtk.Switch()
        self.curve_switch.set_valign(Gtk.Align.CENTER)
        self.curve_switch.connect("notify::active", self._on_curve_switch)
        head.append(self.curve_switch)
        c.append(head)
        self.editor = CurveEditor(300)
        self.editor.set_hexpand(True)
        self.editor.set_valign(Gtk.Align.FILL)
        self.editor.set_vexpand(True)
        self.editor.set_points(self.st["fans"]["curve"])
        self.editor.connect("committed", self._on_curve)
        c.append(self.editor)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        right.set_hexpand(False)
        right.set_size_request(380, -1)
        self.rows = []
        for i in range(3):
            row = FanRow(self, i)
            row.set_visible(False)
            right.append(row)
            self.rows.append(row)
        right.append(dim_label(tr("fans.per_fan_hint")))

        help_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        help_card.add_css_class("tile")
        help_card.append(title_label(tr("fans.help.title")))
        for icon, key in (("input-mouse-symbolic", "fans.help.curve"),
                          ("power-profile-balanced-symbolic", "fans.help.profile"),
                          ("media-playlist-repeat-symbolic", "fans.help.keep")):
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            img = Gtk.Image.new_from_icon_name(icon)
            img.add_css_class("note")
            img.set_valign(Gtk.Align.START)
            line.append(img)
            lbl = dim_label(tr(key))
            lbl.set_hexpand(True)
            line.append(lbl)
            help_card.append(line)
        right.append(help_card)
        board.append(right)

        self._apply_state_to_ui()

    def _apply_state_to_ui(self):
        self._setting = True
        try:
            self.curve_switch.set_active(self.st["fans"]["enabled"])
            self.curve_state.set_text(tr("fans.our_curve") if self.st["fans"]["enabled"]
                                      else tr("fans.firmware"))
        finally:
            self._setting = False

    def reload(self):
        self.st = core.load_state()
        self._apply_state_to_ui()
        self.editor.set_points(self.st["fans"]["curve"])
        self.refresh()

    def refresh(self):
        snap = fans.snapshot()
        self.missing.set_visible(not snap["available"])
        self.content.set_visible(snap["available"])
        if not snap["available"]:
            if snap.get("reason") == "permission":
                self.banner.set_reveal_child(True)
                self.missing.set_description(tr("fans.permission"))
            else:
                self.banner.set_reveal_child(False)
                self.missing.set_description(tr("fans.missing_hint"))
            return
        self.banner.set_reveal_child(False)
        for i, row in enumerate(self.rows):
            fan = next((f for f in snap["fans"] if f["index"] == i), None)
            if fan is None or not fan.get("present"):
                row.set_visible(False)
                continue
            row.set_visible(True)
            cfg = self.st["fans"]["fans"][i] if i < len(self.st["fans"]["fans"]) else {"auto": True, "speed": 45}
            row.update(fan, cfg)

    # ---------- actions ----------
    def _save(self):
        core.save_state(self.st)
        services.ensure_running()
        self.win.note_state_saved()

    def _on_curve_switch(self, sw, _p):
        if self._setting:
            return
        on = sw.get_active()
        self.st["fans"]["enabled"] = on
        self.curve_state.set_text(tr("fans.our_curve") if on else tr("fans.firmware"))
        self._save()
        if not on:
            fans.set_all_auto()

    def _on_curve(self, _e):
        self.st["fans"]["curve"] = [list(p) for p in self.editor.points]
        self._save()

    def set_fan_auto(self, index, auto):
        self.st["fans"]["fans"][index]["auto"] = auto
        self._save()

    def set_fan_speed(self, index, value):
        self.st["fans"]["fans"][index]["auto"] = False
        self.st["fans"]["fans"][index]["speed"] = value
        self._save()
        if self._fan_timeout.get(index):
            GLib.source_remove(self._fan_timeout[index])
        self._fan_timeout[index] = GLib.timeout_add(220, lambda: self._push_fan(index, value))

    def _push_fan(self, index, value):
        self._fan_timeout[index] = 0
        fans.set_speed(index, value)
        return False


class PowerPage(Gtk.ScrolledWindow):
    """the firmware power modes and the NVIDIA clock cap, on one page"""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.st = core.load_state()
        self._setting = False
        try:
            self._gpu = power.nvidia()
        except Exception:
            self._gpu = None
        self._gpu_at = time.monotonic() if self._gpu else 0.0
        self._gpu_timeout = 0
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)

        self.clamp = Adw.Clamp(maximum_size=1020, tightening_threshold=640)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.set_margin_top(16)
        self.box.set_margin_bottom(16)
        self.box.set_margin_start(14)
        self.box.set_margin_end(14)
        self.clamp.set_child(self.box)
        self.set_child(self.clamp)

        self.banner = Banner(tr("power.permission"), win.ask_access)
        self.box.append(self.banner)

        self.missing = Adw.StatusPage()
        self.missing.set_icon_name("preferences-system-symbolic")
        self.missing.set_title(tr("power.hw_missing"))
        self.missing.set_description(tr("power.hw_missing_hint"))
        button = Gtk.Button(label=tr("setup.button"))
        button.add_css_class("suggested-action")
        button.set_halign(Gtk.Align.CENTER)
        button.connect("clicked", lambda *_: win.ask_access())
        self.missing.set_child(button)
        self.missing.set_visible(False)
        self.box.append(self.missing)

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.append(self.content)
        self.content.append(page_heading(tr("page.power"), tr("page.power.subtitle")))

        modes = card(9)
        modes.append(title_label(tr("power.mode")))
        modes.append(dim_label(tr("power.mode_hint")))
        self.toggles = {}
        self.watts = {}
        previous = None
        for profile, key, icon in (
                (0, "quiet", "power-profile-power-saver-symbolic"),
                (1, "eco", "power-profile-balanced-symbolic"),
                (3, "standard", "applications-system-symbolic"),
                (2, "performance", "power-profile-performance-symbolic")):
            button = Gtk.ToggleButton()
            button.add_css_class("effect")
            button.set_hexpand(True)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            image = Gtk.Image.new_from_icon_name(icon)
            image.set_pixel_size(22)
            image.add_css_class("note")
            image.set_valign(Gtk.Align.START)
            row.append(image)
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            texts.set_hexpand(True)
            title = Gtk.Label(label=tr("power." + key), xalign=0)
            title.add_css_class("section")
            title.set_wrap(True)
            texts.append(title)
            hint = Gtk.Label(label=tr("power." + key + "_hint"), xalign=0)
            hint.add_css_class("note")
            hint.set_wrap(True)
            texts.append(hint)
            row.append(texts)
            watts = Gtk.Label(xalign=1)
            watts.add_css_class("note")
            watts.set_valign(Gtk.Align.CENTER)
            watts.set_visible(False)
            row.append(watts)
            self.watts[profile] = watts
            check = Gtk.Image.new_from_icon_name("object-select-symbolic")
            check.add_css_class("check")
            check.set_valign(Gtk.Align.CENTER)
            row.append(check)
            button.set_child(row)
            if previous is not None:
                button.set_group(previous)
            button.connect("toggled", self._on_profile, profile)
            modes.append(button)
            self.toggles[profile] = button
            previous = button
        self.now = dim_label("")
        modes.append(self.now)
        self.content.append(modes)

        gpu_card = card(9)
        gpu_card.append(title_label(tr("power.gpu")))
        gpu_card.append(dim_label(tr("power.gpu_hint")))
        self.gpu_missing = dim_label(tr("power.gpu_missing"))
        gpu_card.append(self.gpu_missing)
        self.gpu_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        # the range follows the card: the 3070 Laptop tops out at 2100 MHz, so
        # a fixed list of caps cut it below what it can actually do
        top = int(((self._gpu or {}).get("max") or 1800) // 50 * 50)
        low = min(400, top - 100)
        self.gpu_low, self.gpu_top = low, top

        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.gpu_scale = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, low, top, 50)
        self.gpu_scale.set_digits(0)
        self.gpu_scale.set_draw_value(False)
        self.gpu_scale.set_hexpand(True)
        self.gpu_scale.set_valign(Gtk.Align.CENTER)
        self.gpu_scale.set_tooltip_text(tr("power.gpu_cap"))
        self.gpu_scale.connect("value-changed", self._on_gpu_scale)
        self.gpu_scale.add_mark(low, Gtk.PositionType.BOTTOM, str(low))
        self.gpu_scale.add_mark(top, Gtk.PositionType.BOTTOM, str(top))
        line.append(self.gpu_scale)
        self.gpu_value = Gtk.Label(xalign=1)
        self.gpu_value.add_css_class("section")
        self.gpu_value.set_width_chars(8)
        self.gpu_value.set_valign(Gtk.Align.CENTER)
        line.append(self.gpu_value)
        self.gpu_row.append(line)

        off_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        off_text = Gtk.Label(label=tr("power.gpu_none"), xalign=0)
        off_text.add_css_class("note")
        off_text.set_hexpand(True)
        off_line.append(off_text)
        self.gpu_off = Gtk.Switch()
        self.gpu_off.set_valign(Gtk.Align.CENTER)
        self.gpu_off.connect("notify::active", self._on_gpu_off)
        off_line.append(self.gpu_off)
        self.gpu_row.append(off_line)

        self.gpu_now = dim_label("")
        self.gpu_row.append(self.gpu_now)
        gpu_card.append(self.gpu_row)

        self.gpu_access = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        access_text = dim_label(tr("power.need_access"))
        access_text.set_hexpand(True)
        self.gpu_access.append(access_text)
        allow = Gtk.Button(label=tr("setup.button"))
        allow.add_css_class("suggested-action")
        allow.connect("clicked", lambda *_: win.ask_access())
        self.gpu_access.append(allow)
        gpu_card.append(self.gpu_access)
        self.content.append(gpu_card)

        help_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        help_card.add_css_class("tile")
        help_card.append(title_label(tr("power.help.title")))
        for key in ("power.help.mode", "power.help.fans",
                    "power.help.gpu", "power.help.save"):
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            bullet = Gtk.Label(label="·", xalign=0)
            bullet.add_css_class("note")
            bullet.set_valign(Gtk.Align.START)
            line.append(bullet)
            label = dim_label(tr(key))
            label.set_hexpand(True)
            line.append(label)
            help_card.append(line)
        self.content.append(help_card)

        self._apply_state_to_ui()

    # ---------- state -> ui ----------
    def _apply_state_to_ui(self):
        self._setting = True
        try:
            profile = self.st["power"].get("profile", 3)
            if profile in self.toggles:
                self.toggles[profile].set_active(True)
            cap = int(self.st["power"].get("gpu_max") or 0)
            if cap > 0:
                self.gpu_off.set_active(False)
                self.gpu_scale.set_value(min(max(cap, self.gpu_low), self.gpu_top))
            else:
                self.gpu_off.set_active(True)
                # park the handle at the ceiling: turning the cap back on
                # starts from the highest clock, not from the lowest
                self.gpu_scale.set_value(self.gpu_top)
        finally:
            self._setting = False
        self._show_gpu_value()
        self._show_watts()

    def reload(self):
        self.st = core.load_state()
        self._apply_state_to_ui()
        self.refresh()

    def refresh(self):
        present = power.available()
        writable = present and power.writable()
        self.missing.set_visible(not present)
        self.content.set_visible(True)
        self.banner.set_reveal_child(present and not writable)
        for button in self.toggles.values():
            button.set_sensitive(writable)

        limits = power.rapl_limits()
        if limits:
            self.now.set_text(tr("power.now") % (limits["pl1"], limits["pl2"]))
            self.now.set_visible(True)
            # the first look at a mode is enough to remember its real limits,
            # but only when this window did apply the mode itself
            profile = self.st["power"].get("profile", 3)
            known = self.st["power"].setdefault("known", {})
            if (self.st["power"].get("chosen") is True
                    and getattr(self.win, "_power_ok", False)
                    and str(profile) not in known):
                known[str(profile)] = [limits["pl1"], limits["pl2"]]
                core.save_state(self.st)
                self._show_watts()
        else:
            self.now.set_text(tr("power.no_rapl"))
            self.now.set_visible(True)

        now = time.monotonic()
        if now - self._gpu_at > 30.0:
            self._gpu_at = now
            self._gpu = power.nvidia()
        if self._gpu is None:
            self.gpu_missing.set_visible(True)
            self.gpu_row.set_visible(False)
            self.gpu_access.set_visible(False)
            return
        self.gpu_missing.set_visible(False)
        self.gpu_row.set_visible(True)
        # another card may report another ceiling: follow it
        top = int(self._gpu["max"] // 50 * 50)
        if top > self.gpu_top:
            self.gpu_top = top
            self.gpu_scale.get_adjustment().set_upper(top)
        self.gpu_now.set_text(tr("power.gpu_now") % (self._gpu["now"], self._gpu["max"]))
        cap = int(self.st["power"].get("gpu_max") or 0)
        self.gpu_access.set_visible(not power.helper_ready() and cap > 0)

    # ---------- ui -> state ----------
    def _save(self):
        core.save_state(self.st)
        services.ensure_running()
        self.win.note_state_saved()

    def _on_profile(self, button, profile):
        if self._setting or not button.get_active():
            return
        self.st["power"]["profile"] = profile
        self.st["power"]["chosen"] = True
        self._save()
        try:
            power.set_profile(profile)
        except Exception:
            self.win.toast_msg(tr("power.failed"))
            return
        self.win.toast_msg(tr("power.applied"))
        GLib.timeout_add(300, self._refresh_status)
        self._learn(profile)

    def _refresh_status(self):
        self.refresh()
        return False

    # ---------- graphics card ----------
    def _show_gpu_value(self):
        """the number next to the slider, or "no cap" when the switch is on"""
        board = tr("power.gpu_mhz")
        if self.gpu_off.get_active():
            self.gpu_scale.set_sensitive(False)
            self.gpu_value.set_text(tr("power.gpu_none"))
            return
        self.gpu_scale.set_sensitive(True)
        self.gpu_value.set_text(board % int(self.gpu_scale.get_value()))

    def _on_gpu_scale(self, scale):
        self._show_gpu_value()
        if self._setting or self.gpu_off.get_active():
            return
        # apply once the hand stops, not on every pixel of the drag
        if self._gpu_timeout:
            GLib.source_remove(self._gpu_timeout)
        self._gpu_timeout = GLib.timeout_add(400, self._push_gpu)

    def _on_gpu_off(self, switch, _param):
        if self._setting:
            return
        self._show_gpu_value()
        if self._gpu_timeout:
            GLib.source_remove(self._gpu_timeout)
            self._gpu_timeout = 0
        cap = 0 if switch.get_active() else int(self.gpu_scale.get_value())
        self._apply_gpu_cap(cap)

    def _push_gpu(self):
        self._gpu_timeout = 0
        if not self.gpu_off.get_active():
            self._apply_gpu_cap(int(self.gpu_scale.get_value()))
        return False

    def _apply_gpu_cap(self, mhz):
        self.st["power"]["gpu_max"] = mhz
        self._save()
        if not power.helper_ready():
            self.win.toast_msg(tr("power.need_access"))
            self.win.ask_access()
            self.refresh()
            return
        ok, _why = power.set_gpu_max(mhz)
        self.win.toast_msg(tr("power.gpu_applied") if ok else tr("power.failed"))
        self.refresh()

    # ---------- watts learned from this machine ----------
    def _show_watts(self):
        """each mode gets the pair the firmware really gave, once measured.

        The numbers belong to the firmware and the CPU, so they are learned
        here instead of being written into the code for one laptop.
        """
        known = self.st["power"].get("known") or {}
        for profile, label in self.watts.items():
            pair = known.get(str(profile))
            if pair:
                label.set_text(tr("power.watts") % (int(pair[0]), int(pair[1])))
                label.set_visible(True)
            else:
                label.set_visible(False)

    def _learn(self, profile, attempt=0):
        """record what the firmware set; the EC needs a moment to apply it"""
        limits = power.rapl_limits()
        known = self.st["power"].setdefault("known", {})
        if limits and known.get(str(profile)) != [limits["pl1"], limits["pl2"]]:
            known[str(profile)] = [limits["pl1"], limits["pl2"]]
            core.save_state(self.st)
            self._show_watts()
        if attempt < 3 and profile == self.st["power"].get("profile"):
            GLib.timeout_add(900, self._learn, profile, attempt + 1)
        return False


def state_mtime():
    try:
        return os.stat(core.STATE).st_mtime_ns
    except Exception:
        return 0


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app, initial_page="keyboard"):
        super().__init__(application=app)
        self.set_title(tr("app.name"))
        self.set_default_size(1060, 830)
        self.set_size_request(420, 520)
        self._grant_proc = None
        self._access_dialog = None
        self._mtime = state_mtime()
        self._initial_page = initial_page
        self._accent = ""

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.accent_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self.accent_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self._install_actions()
        self._build(initial_page)
        self._power_ok = False
        try:
            self._power_ok = not power.apply_state(core.load_state())
        except Exception:
            self._power_ok = False
        self.set_accent(core.load_state()["rgb"]["color"])
        GLib.timeout_add(1200, self._tick)

    def _build(self, page="keyboard"):
        """the whole window: rebuilt in place when the language changes"""
        self.toast = Adw.ToastOverlay()

        self.header = Gtk.HeaderBar()
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.tabs = TabBar(self.stack)
        self.header.set_title_widget(self.tabs)
        menu = Gio.Menu()
        langs = Gio.Menu()
        langs.append(tr("lang.system"), "win.lang('')")
        langs.append(tr("lang.ru"), "win.lang('ru')")
        langs.append(tr("lang.en"), "win.lang('en')")
        menu.append_submenu(tr("lang.menu"), langs)
        menu.append(tr("app.about"), "win.about")
        menu.append(tr("app.quit"), "win.quit")
        mb = Gtk.MenuButton()
        mb.set_icon_name("open-menu-symbolic")
        mb.set_menu_model(menu)
        self.header.pack_end(mb)
        self.set_titlebar(self.header)

        self.kb_page = KeyboardPage(self)
        self.fan_page = FansPage(self)
        self.power_page = PowerPage(self)
        self.stack.add_titled(self.kb_page, "keyboard", tr("page.keyboard"))
        self.stack.add_titled(self.fan_page, "fans", tr("page.fans"))
        self.stack.add_titled(self.power_page, "power", tr("page.power"))
        self.toast.set_child(self.stack)
        self.set_child(self.toast)
        if page == "fans":
            self.stack.set_visible_child_name("fans")
        elif page == "power":
            self.stack.set_visible_child_name("power")

        self.kb_page.refresh()
        self.fan_page.refresh()
        self.power_page.refresh()
        services.ensure_running()

    def _install_actions(self):
        about = Gio.SimpleAction.new("about", None)
        about.connect("activate", self._about)
        self.add_action(about)
        quit_action = Gio.SimpleAction.new("quit", None)
        # with a tray icon present, closing the window only hides it, so the menu
        # entry has to ask the application to leave rather than close the window
        quit_action.connect("activate", lambda *_: self.get_application().quit())
        self.add_action(quit_action)
        lang = Gio.SimpleAction.new_stateful(
            "lang", GLib.VariantType.new("s"), GLib.Variant("s", i18n.preference()))
        lang.connect("change-state", self._on_lang)
        self.add_action(lang)

    def _on_lang(self, action, value):
        action.set_state(value)
        i18n.set_language(value.get_string())
        page = self.stack.get_visible_child_name() or "keyboard"
        # rebuilding from inside the menu's own activate is not safe: do it when the popover is gone
        GLib.idle_add(self._relang, page)

    def _relang(self, page):
        self._build(page)
        self.toast_msg(tr("lang.changed"))
        return False

    def set_accent(self, hexcolor):
        """the whole window takes the colour of the keyboard: switches, sliders, selected rows"""
        bg, fg = accent_pair(hexcolor)
        if bg == self._accent:
            return
        self._accent = bg
        r, g, b = core.rgb_of(bg)

        def rgba(a):
            return "rgba(%d, %d, %d, %.2f)" % (r, g, b, a)

        # the accent cannot be injected into libadwaita's own stylesheet, so every
        # accent-tinted piece is restated here with the literal colour
        self.accent_provider.load_from_data((
            "@define-color accent_bg_color %(bg)s;\n"
            "@define-color accent_color %(bg)s;\n"
            "@define-color accent_fg_color %(fg)s;\n"
            ".hero { background-image: linear-gradient(128deg, %(a26)s, rgba(0, 0, 0, 0) 62%%);"
            " border-color: %(a34)s; }\n"
            ".effect:checked { background-color: %(a30)s; border-color: %(a50)s; }\n"
            ".tab:checked { background-color: %(a30)s; }\n"
            ".modes button:checked { background-color: %(a42)s; }\n"
            "switch:checked, scale > trough > highlight { background-color: %(bg)s; }\n"
            "button.suggested-action { background-color: %(bg)s; color: %(fg)s; }\n"
            "button.suggested-action:hover { background-color: %(bg)s; }\n"
            % {"bg": bg, "fg": fg, "a26": rgba(0.26), "a30": rgba(0.30),
               "a34": rgba(0.34), "a42": rgba(0.42), "a50": rgba(0.50)}).encode())

    def note_state_saved(self):
        self._mtime = state_mtime()

    def _tick(self):
        self.kb_page.refresh()
        self.fan_page.refresh()
        self.power_page.refresh()
        m = state_mtime()
        if m != self._mtime:                    # changed by --off, the shell, or another window
            self._mtime = m
            self.kb_page.reload()
            self.fan_page.reload()
            self.power_page.reload()
        return True

    def toast_msg(self, text):
        self.toast.add_toast(Adw.Toast(title=text, timeout=3))

    def _about(self, *_):
        about = Adw.AboutWindow()
        about.set_application_name(tr("app.name"))
        about.set_application_icon("haseetx9-controlcenter")
        about.set_version(__import__("haseetx9_cc").__version__)
        about.set_developer_name("HaseeTX9")
        about.set_comments(tr("app.comment"))
        about.set_website("https://github.com/Duchkoff/HaseeTX9-ControlCenter")
        about.set_license_type(Gtk.License.MIT_X11)
        about.set_transient_for(self)
        about.present()

    def ask_access(self):
        if self._grant_proc is not None and self._grant_proc.poll() is None:
            return
        if self._access_dialog is not None:
            self._access_dialog.present()
            return
        dialog = Adw.MessageDialog(transient_for=self,
                                   heading=tr("setup.ask_title"),
                                   body=tr("setup.ask_body"))
        dialog.add_response("cancel", tr("setup.cancel"))
        dialog.add_response("allow", tr("setup.allow"))
        dialog.set_response_appearance("allow", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("allow")
        dialog.set_close_response("cancel")
        dialog.connect("response", self._on_access_response)
        self._access_dialog = dialog
        dialog.present()

    def _on_access_response(self, dialog, response):
        self._access_dialog = None
        dialog.destroy()
        if response == "allow":
            self._start_grant()

    def _start_grant(self):
        command = grant.grant_command()
        if not command:
            self.toast_msg(tr("setup.manual"))
            return
        argv, env = command
        self.toast_msg(tr("setup.working"))
        try:
            self._grant_proc = subprocess.Popen(argv, env=env,
                                                stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL,
                                                text=True)
        except Exception:
            self.toast_msg(tr("setup.manual"))
            return
        GLib.timeout_add(400, self._grant_poll)

    def _grant_poll(self):
        if self._grant_proc is None:
            return False
        if self._grant_proc.poll() is None:
            return True
        rc = self._grant_proc.returncode
        self._grant_proc = None
        if rc == 0:
            self.toast_msg(tr("setup.done"))
        elif rc in (126, 127):
            self.toast_msg(tr("setup.manual"))
        else:
            self.toast_msg(tr("setup.failed"))
        self.kb_page.refresh()
        self.fan_page.refresh()
        if rc == 0:
            try:
                self._power_ok = not power.apply_state(core.load_state())
            except Exception:
                self._power_ok = False
        self.power_page.reload()
        return False


class App(Adw.Application):
    def __init__(self, page="keyboard", minimized=False):
        super().__init__(application_id="dev.haseetx9.ControlCenter",
                         flags=Gio.ApplicationFlags.NON_UNIQUE if "--standalone" in os.sys.argv
                         else Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.page = page
        self.win = None
        self._started_minimized = minimized
        self._held = False
        self.tray = None
        try:
            self.tray = Tray(self._show, self.quit,
                             services.autostart_enabled, services.set_autostart,
                             lambda: tr("app.name"), lambda: tr("tray.tooltip"))
        except Exception:
            self.tray = None
        services.ensure_running()
        if minimized:
            # a window-less GtkApplication leaves the main loop at once; hold it
            # until the tray icon is up or the window has been opened
            self.hold()
            self._held = True
        self.connect("activate", self._activate)

    def _activate(self, *_):
        if self._started_minimized:
            self._started_minimized = False
            if self.tray is not None:
                # the icon appears a moment after the name is acquired; if no host
                # ever takes it, open the window instead of hiding for good
                GLib.timeout_add(1500, self._minimized_check)
                return
        self._show()

    def _minimized_check(self):
        if self.win is None and not (self.tray is not None and self.tray.active):
            self._show()
        return False

    def _show(self, *_):
        if self._held:
            self._held = False
            self.release()
        if self.win is None:
            self.win = MainWindow(self, self.page)
            self.win.connect("close-request", self._close_requested)
        self.win.present()

    def _close_requested(self, *_):
        if self.tray is not None and self.tray.active:
            self.win.hide()
            return True
        return False
