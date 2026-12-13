"""askpass: the one-time root setup asks for the password in its own window.

`pkexec` needs a running polkit agent; a bare Hyprland session, for example,
often has none, and then pkexec fails without ever showing a prompt.  sudo can
use an askpass program instead, so the app ships this small GTK dialog: sudo
runs it, the dialog prints the password on stdout, sudo reads it and starts
`--grant`.  No polkit agent and no zenity are required.
"""
import os
import shutil
import subprocess
import sys

TITLE = "Hasee TX9 Control Center"


def _fallback(prompt):
    """a plain zenity/kdialog prompt, in case GTK cannot start at all"""
    if shutil.which("zenity"):
        argv = ["zenity", "--password", "--title=" + TITLE]
        if prompt:
            argv.append("--text=" + prompt)
    elif shutil.which("kdialog"):
        argv = ["kdialog", "--password", prompt or TITLE, "--title", TITLE]
    else:
        return None
    try:
        res = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    except Exception:
        return None
    return res.stdout if res.returncode == 0 else ""


def ask(prompt):
    """show the password dialog; print the password and return 0, or return 1"""
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        return 1
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk, Gdk, GLib
    except Exception:
        out = _fallback(prompt)
        if out is None:
            return 1
        if out:
            sys.stdout.write(out)
            sys.stdout.flush()
            return 0
        return 1

    # GTK4 still has Gtk.init(), but it is only needed when there is no
    # Gtk.Application; this dialog deliberately avoids registering one so it
    # cannot clash with the running app's id.
    Gtk.init()

    from .i18n import tr

    win = Gtk.Window(title=TITLE)
    win.set_default_size(430, -1)
    win.set_resizable(False)
    win.set_modal(True)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.set_margin_top(22)
    box.set_margin_bottom(22)
    box.set_margin_start(22)
    box.set_margin_end(22)

    icon = Gtk.Image.new_from_icon_name("dialog-password-symbolic")
    icon.set_pixel_size(40)
    icon.set_halign(Gtk.Align.START)
    box.append(icon)

    title = Gtk.Label(label=tr("askpass.title"), xalign=0)
    title.add_css_class("title-3")
    title.set_wrap(True)
    box.append(title)

    body = Gtk.Label(label=tr("askpass.body"), xalign=0)
    body.add_css_class("dim-label")
    body.set_wrap(True)
    box.append(body)

    if prompt:
        hint = Gtk.Label(label=prompt.strip(), xalign=0)
        hint.add_css_class("dim-label")
        hint.set_wrap(True)
        box.append(hint)

    entry = Gtk.PasswordEntry(show_peek_icon=True)
    entry.set_hexpand(True)
    box.append(entry)

    actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    actions.set_halign(Gtk.Align.END)
    cancel = Gtk.Button(label=tr("askpass.cancel"))
    allow = Gtk.Button(label=tr("askpass.ok"))
    allow.add_css_class("suggested-action")
    actions.append(cancel)
    actions.append(allow)
    box.append(actions)

    win.set_child(box)
    state = {"ok": False, "password": "", "done": False}
    loop = GLib.MainLoop()

    def finish(ok):
        if state["done"]:
            return
        state["done"] = True
        state["ok"] = bool(ok)
        state["password"] = entry.get_text()
        loop.quit()

    entry.connect("activate", lambda *_: finish(True))
    allow.connect("clicked", lambda *_: finish(True))
    cancel.connect("clicked", lambda *_: finish(False))
    win.connect("close-request", lambda *_: (finish(False), True)[1])

    key = Gtk.EventControllerKey()
    key.connect("key-pressed",
                lambda _c, keyval, _code, _state: (finish(False), True)[1]
                if keyval == Gdk.KEY_Escape else False)
    win.add_controller(key)

    win.present()
    GLib.idle_add(lambda: (entry.grab_focus(), False)[1])
    loop.run()
    win.destroy()

    if state["ok"] and state["password"]:
        sys.stdout.write(state["password"] + "\n")
        sys.stdout.flush()
        return 0
    return 1
