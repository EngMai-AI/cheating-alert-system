"""Instant desktop notification: in-app toast + sound + (optional) OS notification."""
import sys
import tkinter as tk

_active = []


def _beep(root):
    try:
        if sys.platform.startswith("win"):
            import winsound
            winsound.MessageBeep(winsound.MB_ICONHAND)
        else:
            root.bell()
    except Exception:
        pass


def os_notify(title, message):
    try:
        from plyer import notification
        notification.notify(title=title, message=message, app_name="Cheating Alert", timeout=6)
    except Exception:
        pass


def show_toast(root, title, lines, duration_ms=6000):
    top = tk.Toplevel(root)
    top.overrideredirect(True)
    top.attributes("-topmost", True)
    try:
        top.attributes("-alpha", 0.96)
    except tk.TclError:
        pass
    box = tk.Frame(top, bg="#7f1d1d", padx=16, pady=12, highlightthickness=2, highlightbackground="#ef4444")
    box.pack()
    tk.Label(box, text="🚨 " + title, bg="#7f1d1d", fg="white", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    for ln in lines:
        tk.Label(box, text=ln, bg="#7f1d1d", fg="#fecaca", font=("Segoe UI", 10)).pack(anchor="w")
    top.update_idletasks()
    w, h = top.winfo_reqwidth(), top.winfo_reqheight()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    offset = sum(t.winfo_reqheight() + 10 for t in _active if t.winfo_exists())
    top.geometry(f"+{sw - w - 20}+{max(20, sh - h - 70 - offset)}")
    _active.append(top)

    def close(_e=None):
        if top in _active:
            _active.remove(top)
        if top.winfo_exists():
            top.destroy()

    top.bind("<Button-1>", close)
    top.after(duration_ms, close)
    _beep(root)
