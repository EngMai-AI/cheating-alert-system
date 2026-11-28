"""Tkinter desktop application."""
import csv
import datetime as dt
import queue
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageTk

import config
from database import AlertDB
from firebase_sync import FirebaseSync
from notifier import os_notify, show_toast
from utils import ensure_icon, open_with_system, slugify


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Cheating Tracking & Alert System")
        self.geometry("1320x820")
        self.minsize(1100, 700)
        config.SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

        self.db = AlertDB(config.DB_PATH)
        self.firebase = (FirebaseSync(config.FIREBASE_CRED, config.FIREBASE_BUCKET, config.FIREBASE_COLLECTION)
                         if config.FIREBASE_ENABLED else None)
        self.sync_enabled = bool(self.firebase and self.firebase.enabled)

        self.detector = None
        self.stop_event = None
        self.pause_event = threading.Event()
        self.events_q = queue.Queue()
        self.frame_buf = deque(maxlen=1)
        self.live_paths = []
        self.alert_count = 0

        self._set_icon()
        self._build_ui()
        self.refresh_history()
        self.after(20, self._poll)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------ UI
    def _set_icon(self):
        try:
            png, ico = ensure_icon()
            self._icon_img = ImageTk.PhotoImage(Image.open(png))
            self.iconphoto(True, self._icon_img)
            try:
                self.iconbitmap(str(ico))
            except tk.TclError:
                pass
        except Exception as e:
            print("icon error:", e)

    def _build_ui(self):
        style = ttk.Style(self)
        style.configure("Big.TButton", padding=(12, 6), font=("Segoe UI", 10, "bold"))

        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Button(bar, text="📁 Upload Video", style="Big.TButton", command=self.upload_video).pack(side="left", padx=3)
        ttk.Button(bar, text="📷 Webcam", style="Big.TButton", command=lambda: self.start_processing(0)).pack(side="left", padx=3)
        self.pause_btn = ttk.Button(bar, text="⏸ Pause", style="Big.TButton", command=self.toggle_pause, state="disabled")
        self.pause_btn.pack(side="left", padx=3)
        self.stop_btn = ttk.Button(bar, text="⏹ Stop", style="Big.TButton", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=3)

        self.sync_var = tk.BooleanVar(value=self.sync_enabled)
        cb = ttk.Checkbutton(bar, text="Sync to Firebase", variable=self.sync_var, command=self._toggle_sync,
                             state="normal" if self.sync_enabled else "disabled")
        cb.pack(side="right", padx=8)
        self.status = tk.StringVar(value="Ready. Upload a video to start.")
        ttk.Label(bar, textvariable=self.status, foreground="#2563eb").pack(side="right", padx=12)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        live, hist = ttk.Frame(self.nb), ttk.Frame(self.nb)
        self.nb.add(live, text="  Live Monitoring  ")
        self.nb.add(hist, text="  Alert History  ")
        self._build_live(live)
        self._build_history(hist)

    def _build_live(self, parent):
        self.video_box = tk.Frame(parent, bg="black")
        self.video_box.pack(side="left", fill="both", expand=True, padx=(0, 6), pady=6)
        self.video_box.pack_propagate(False)
        self.video_label = tk.Label(self.video_box, bg="black", fg="#9ca3af",
                                    text="No video loaded", font=("Segoe UI", 14))
        self.video_label.pack(expand=True)

        side = ttk.Frame(parent, width=360)
        side.pack(side="right", fill="y", pady=6)
        side.pack_propagate(False)
        stats = ttk.LabelFrame(side, text="Statistics", padding=8)
        stats.pack(fill="x")
        self.lbl_students = ttk.Label(stats, text="Students tracked: 0")
        self.lbl_flagged = ttk.Label(stats, text="Currently flagged: 0")
        self.lbl_alerts = ttk.Label(stats, text="Alerts this session: 0")
        for l in (self.lbl_students, self.lbl_flagged, self.lbl_alerts):
            l.pack(anchor="w")
        lf = ttk.LabelFrame(side, text="Live Alerts (double-click = open screenshot)", padding=6)
        lf.pack(fill="both", expand=True, pady=(8, 0))
        self.live_list = tk.Listbox(lf, font=("Consolas", 9), activestyle="none")
        sb = ttk.Scrollbar(lf, command=self.live_list.yview)
        self.live_list.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.live_list.pack(fill="both", expand=True)
        self.live_list.bind("<Double-Button-1>", self._open_live_selected)

    def _build_history(self, parent):
        tb = ttk.Frame(parent, padding=6)
        tb.pack(fill="x")
        ttk.Button(tb, text="🖼 Open Screenshot", command=self.open_selected).pack(side="left", padx=3)
        ttk.Button(tb, text="🔄 Refresh", command=self.refresh_history).pack(side="left", padx=3)
        ttk.Button(tb, text="📤 Export CSV", command=self.export_csv).pack(side="left", padx=3)
        ttk.Button(tb, text="🗑 Delete", command=self.delete_selected).pack(side="left", padx=3)

        body = ttk.Frame(parent)
        body.pack(fill="both", expand=True)
        cols = ("id", "time", "video", "student", "behavior", "conf", "shot", "url")
        heads = ("ID", "Date / Time", "Video", "Student", "Behavior", "Confidence", "Screenshot path", "Firebase URL")
        widths = (45, 140, 120, 65, 170, 80, 260, 200)
        self.tree = ttk.Treeview(body, columns=cols, show="headings", selectmode="browse")
        for c, h, w in zip(cols, heads, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="w")
        vs = ttk.Scrollbar(body, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.preview = tk.Label(body, bg="#111827", fg="#9ca3af", text="Select an alert\nto preview", width=44)
        self.preview.pack(side="right", fill="y", padx=(6, 0))
        vs.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-Button-1>", lambda e: self.open_selected())

    # ------------------------------------------------------------ controls
    def _toggle_sync(self):
        self.sync_enabled = self.sync_var.get()

    def upload_video(self):
        path = filedialog.askopenfilename(title="Select exam video",
                                          filetypes=[("Video files", "*.mp4 *.avi *.mov *.mkv *.wmv"), ("All", "*.*")])
        if path:
            self.start_processing(path)

    def start_processing(self, source):
        self.stop()
        self.pause_event.clear()
        self.stop_event = threading.Event()
        self.pause_btn.configure(state="normal", text="⏸ Pause")
        self.stop_btn.configure(state="normal")
        self.live_list.delete(0, "end")
        self.live_paths.clear()
        self.alert_count = 0
        self.lbl_alerts.config(text="Alerts this session: 0")
        self.nb.select(0)
        threading.Thread(target=self._worker, args=(source, self.stop_event), daemon=True).start()

    def toggle_pause(self):
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.pause_btn.configure(text="⏸ Pause")
            self.status.set("Processing...")
        else:
            self.pause_event.set()
            self.pause_btn.configure(text="▶ Resume")
            self.status.set("Paused")

    def stop(self):
        if self.stop_event:
            self.stop_event.set()
        self.pause_event.clear()

    # ------------------------------------------------------------ worker thread
    def _worker(self, source, stop_event):
        cap = None
        try:
            if self.detector is None:
                self.events_q.put(("status", "Loading AI models (first time may download weights)..."))
                from detector import CheatingDetector
                self.detector = CheatingDetector()
            self.detector.reset()
            cap = cv2.VideoCapture(source)
            if not cap.isOpened():
                raise RuntimeError("Cannot open video source")
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            name = "webcam" if source == 0 else Path(str(source)).name
            self.events_q.put(("status", f"Processing: {name}"))
            idx = 0
            while not stop_event.is_set():
                while self.pause_event.is_set() and not stop_event.is_set():
                    time.sleep(0.1)
                ok, frame = cap.read()
                if not ok:
                    break
                idx += 1
                if config.FRAME_STRIDE > 1 and idx % config.FRAME_STRIDE:
                    continue
                t = idx / fps
                annotated, events, stats = self.detector.process(frame, t)
                stats["progress"] = (idx / total) if total else None
                self.frame_buf.append((annotated, stats))
                for ev in events:
                    self._handle_event(ev, name)
            self.events_q.put(("done", "Stopped" if stop_event.is_set() else "Finished processing video"))
        except Exception as e:
            self.events_q.put(("error", str(e)))
        finally:
            if cap:
                cap.release()

    def _handle_event(self, ev, video_name):
        now = dt.datetime.now()
        path = config.SCREENSHOT_DIR / f"alert_{now:%Y%m%d_%H%M%S_%f}_ID{ev.student_id}_{slugify(ev.behavior)}.jpg"
        cv2.imwrite(str(path), ev.frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        rec = {"created_at": now.strftime("%Y-%m-%d %H:%M:%S"), "video_name": video_name,
               "student_id": ev.student_id, "behavior": ev.behavior,
               "confidence": round(ev.confidence, 3), "video_time": round(ev.video_time, 2),
               "screenshot_path": str(path), "firebase_url": ""}
        rec["id"] = self.db.add_alert(rec)
        self.events_q.put(("alert", rec))
        if self.sync_enabled and self.firebase and self.firebase.enabled:
            threading.Thread(target=self._sync, args=(rec,), daemon=True).start()

    def _sync(self, rec):
        try:
            url = self.firebase.upload_alert(rec)
            self.db.set_firebase_url(rec["id"], url)
            self.events_q.put(("synced", rec["id"]))
        except Exception as e:
            self.events_q.put(("status", f"Firebase sync failed: {e}"))

    # ------------------------------------------------------------ UI polling
    def _poll(self):
        try:
            while True:
                kind, *data = self.events_q.get_nowait()
                if kind == "status":
                    self.status.set(data[0])
                elif kind == "alert":
                    self._on_alert(data[0])
                elif kind == "synced":
                    self.refresh_history()
                elif kind == "done":
                    self.status.set(data[0])
                    self.pause_btn.configure(state="disabled")
                    self.stop_btn.configure(state="disabled")
                elif kind == "error":
                    self.status.set("Error")
                    self.pause_btn.configure(state="disabled")
                    self.stop_btn.configure(state="disabled")
                    messagebox.showerror("Error", data[0])
        except queue.Empty:
            pass
        try:
            frame, stats = self.frame_buf.pop()
            self._show_frame(frame)
            self.lbl_students.config(text=f"Students tracked: {stats['students']}")
            self.lbl_flagged.config(text=f"Currently flagged: {stats['flagged']}")
            if stats.get("progress") is not None:
                self.status.set(f"Processing... {stats['progress'] * 100:.0f}%")
        except IndexError:
            pass
        self.after(20, self._poll)

    def _show_frame(self, frame):
        cw, ch = self.video_box.winfo_width(), self.video_box.winfo_height()
        if cw < 20 or ch < 20:
            cw, ch = 900, 600
        h, w = frame.shape[:2]
        s = min(cw / w, ch / h)
        img = cv2.cvtColor(cv2.resize(frame, (int(w * s), int(h * s))), cv2.COLOR_BGR2RGB)
        photo = ImageTk.PhotoImage(Image.fromarray(img))
        self.video_label.configure(image=photo, text="")
        self.video_label.image = photo

    def _on_alert(self, rec):
        self.alert_count += 1
        self.lbl_alerts.config(text=f"Alerts this session: {self.alert_count}")
        self.live_list.insert(0, f"{rec['created_at'][11:]}  ID{rec['student_id']}  {rec['behavior']} "
                                 f"({rec['confidence'] * 100:.0f}%)")
        self.live_list.itemconfig(0, fg="#dc2626")
        self.live_paths.insert(0, rec["screenshot_path"])
        clock = dt.datetime.now().strftime("%I:%M %p").lstrip("0")
        lines = [f"Behavior: {rec['behavior']}", f"Student ID: {rec['student_id']}",
                 f"Time: {clock}", "Screenshot saved successfully."]
        show_toast(self, "Cheating Alert Detected", lines)
        os_notify("Cheating Alert Detected", "\n".join(lines))
        self.refresh_history()

    # ------------------------------------------------------------ history
    def refresh_history(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for r in self.db.get_alerts():
            aid, created, video, sid, beh, conf, vt, shot, url = r
            self.tree.insert("", "end", iid=str(aid),
                             values=(aid, created, video, sid, beh, f"{(conf or 0) * 100:.0f}%", shot, url or ""))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])

    def _selected_path(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Info", "Select an alert first.")
            return None
        return self.tree.item(sel[0], "values")[6]

    def _on_select(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return
        path = self.tree.item(sel[0], "values")[6]
        try:
            img = Image.open(path)
            img.thumbnail((340, 340))
            ph = ImageTk.PhotoImage(img)
            self.preview.configure(image=ph, text="")
            self.preview.image = ph
        except Exception:
            self.preview.configure(image="", text="Screenshot not found")

    def open_selected(self):
        p = self._selected_path()
        if p:
            self.open_screenshot(p)

    def _open_live_selected(self, _e=None):
        sel = self.live_list.curselection()
        if sel:
            self.open_screenshot(self.live_paths[sel[0]])

    def open_screenshot(self, path):
        """Screenshot Viewer window."""
        if not Path(path).exists():
            messagebox.showerror("Not found", f"File not found:\n{path}")
            return
        win = tk.Toplevel(self)
        win.title(f"Screenshot - {Path(path).name}")
        img = Image.open(path)
        img.thumbnail((1100, 700))
        ph = ImageTk.PhotoImage(img)
        lbl = tk.Label(win, image=ph)
        lbl.image = ph
        lbl.pack()
        ttk.Button(win, text="Open in default viewer", command=lambda: open_with_system(path)).pack(pady=6)

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        if not messagebox.askyesno("Delete", "Delete this alert record?"):
            return
        if messagebox.askyesno("Delete", "Also delete the screenshot file from disk?"):
            try:
                Path(vals[6]).unlink(missing_ok=True)
            except Exception:
                pass
        self.db.delete(int(vals[0]))
        self.refresh_history()

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile="cheating_alerts.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["id", "date_time", "video", "student_id", "behavior", "confidence",
                        "video_time_sec", "screenshot_path", "firebase_url"])
            w.writerows(self.db.get_alerts())
        messagebox.showinfo("Export", f"Saved to {path}")

    def _on_close(self):
        self.stop()
        self.destroy()
