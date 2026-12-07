# FocusTime: camera me person dikhe tabhi active time count hota hai.
# Neeche # comments batate hain ki important code kya karta hai aur kyun.
import csv
import calendar
import json
import os
import sys
import time
import tkinter as tk
import threading
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import winsound

import cv2
from PIL import Image, ImageTk
from ultralytics import YOLO

APP_VERSION = "1.2.0"
SOUND_CHOICES = {
    "Gotham chime": "SystemAsterisk",
    "Soft reminder": "SystemQuestion",
    "Bright alert": "SystemExclamation",
    "Classic bell": "SystemWelcome",
}
THEMES = {
    "Gotham": ("#c9a64c", "#f0d27a"),
    "Crimson": ("#ff4053", "#ff8765"),
    "Nightfall": ("#38bfd1", "#8be3ee"),
    "Emerald": ("#54c995", "#e5c674"),
}

try:
    # PyGrabber Windows DirectShow se cameras ke asli naam dhoondhta hai.
    from pygrabber.dshow_graph import FilterGraph
except ImportError:
    FilterGraph = None


def person_model_path():
    """Installer ke saath bundled YOLO weights dhoondhta hai; source run me local file dekhta hai."""
    if getattr(sys, "frozen", False):
        # PyInstaller onedir model ko bundle directory ke andar rakhta hai.
        bundled = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "yolo11n.pt"
        if bundled.is_file():
            return str(bundled)
    # Developer source tree me weights file ho toh use karein; warna Ultralytics auto-download karega.
    local_model = Path(__file__).with_name("yolo11n.pt")
    return str(local_model) if local_model.is_file() else "yolo11n.pt"


class PresenceStopwatch:
    def __init__(self, root):
        # Main window aur colors ko yahan set karte hain, taaki poore interface ka look consistent rahe.
        self.root = root
        root.title("FocusTime | Presence Stopwatch")
        root.geometry("1160x820")
        root.minsize(900, 700)
        # Packaged icon website ke red-black logo ko title bar aur taskbar par dikhata hai.
        app_icon = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "FocusTime.ico"
        if app_icon.is_file():
            try:
                root.iconbitmap(default=str(app_icon))
            except tk.TclError:
                pass
        # Website ki red-black identity ko desktop app ke panels aur controls me bhi use karte hain.
        root.configure(bg="#0b0a0d")
        self.bg = "#0b0a0d"
        self.card = "#17141a"
        self.muted = "#b0a7ae"
        self.accent = "#ff4053"
        self.orange = "#ff8765"
        # Camera/model pehli baar Start dabane par load honge; app khulte hi system slow nahi hoga.
        self.model = None
        self.camera = None
        # Ye state batati hai ki camera chal raha hai aur person abhi view me hai ya nahi.
        self.running = False
        # Pehli baar Start par Windows camera privacy settings samjhane ke liye state.
        self.camera_notice_shown = False
        # Detector ko background me load karte waqt UI thread responsive rehti hai.
        self.starting = False
        self.start_generation = 0
        self.present = False
        self.last_seen = 0.0
        self.elapsed = 0.0
        self.segment_start = None
        self.image_ref = None
        # Background camera thread aur UI timer same values use karte hain; Lock unhe safely share karata hai.
        self.state_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.camera_thread = None
        self.latest_frame = None
        self.frame_count = 0
        self.manual_paused = False
        self.goal_hours = 2.0
        self.absence_seconds = 2.0
        self.break_minutes = 60
        self.beep_enabled = True
        self.hourly_sound = "SystemAsterisk"
        self.session_label = "Focus"
        self.theme_name = "Gotham"
        self.goal_celebrated_date = ""
        self.break_notified = False
        self.last_beep_hour = 0
        self.continuous_elapsed = 0.0
        self.session_wall_start = None
        self.active_session_label = self.session_label
        self.all_sessions = []
        self.day_key = date.today().isoformat()
        self.last_save = 0.0
        self.mini_window = None
        self.camera_sources = []
        self.data_dir = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "FocusTime"
        self.data_file = self.data_dir / "focustime_data.json"
        self.load_state()

        # Header: app ka naam, pehchan aur creator credit.
        header = tk.Frame(root, bg=self.bg)
        header.pack(fill="x", padx=32, pady=(22, 14))
        brand = tk.Frame(header, bg=self.bg)
        brand.pack(side="left")
        logo = tk.Canvas(brand, width=52, height=52, bg=self.bg, highlightthickness=0)
        logo.pack(side="left", padx=(0, 12))
        # Gotham-style mark: concentric signal rings and a sharp F, mirrored by the website logo.
        logo.create_oval(3, 3, 49, 49, fill="#17141a", outline="#56303a", width=2)
        logo.create_oval(8, 8, 44, 44, fill="#251218", outline=self.accent, width=2)
        self.logo_canvas = logo
        self.logo_mark = logo.create_polygon(17, 15, 36, 15, 36, 20, 23, 20, 23, 25, 33, 25,
                                              33, 30, 23, 30, 23, 38, 17, 38,
                                              fill=self.orange, outline="")
        title_box = tk.Frame(brand, bg=self.bg)
        title_box.pack(side="left")
        tk.Label(title_box, text="FOCUSTIME  /  FOCUS TRACKER", bg=self.bg, fg=self.accent,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.brand_title = tk.Label(title_box, text="Presence Stopwatch", bg=self.bg, fg="#f7f7fb",
                                    font=("Segoe UI", 23, "bold"))
        self.brand_title.pack(anchor="w", pady=(2, 0))
        tk.Label(header, text="MADE BY AADITYA SHRIWASH", bg="#251218", fg="#ffb1b6",
                 font=("Segoe UI", 9, "bold"), padx=14, pady=9).pack(side="right", pady=8)
        # App open hote hi heading par ek chhota red glow pulse brand ko zinda feel deta hai.
        self.animate_brand_text()

        # Timer card ke peeche dark frame dene se halka 3D/shadow effect milta hai.
        timer_shadow = tk.Frame(root, bg="#050407")
        timer_shadow.pack(fill="x", padx=32, pady=(0, 16))
        timer_card = tk.Frame(timer_shadow, bg=self.card, padx=24, pady=15,
                              highlightbackground="#3a242c", highlightthickness=1)
        timer_card.pack(fill="x", padx=(0, 3), pady=(0, 3))
        accent_line = tk.Frame(timer_card, bg=self.orange, height=3)
        accent_line.pack(fill="x", pady=(0, 13))
        info = tk.Frame(timer_card, bg=self.card)
        info.pack(fill="x")
        left_info = tk.Frame(info, bg=self.card)
        left_info.pack(side="left")
        tk.Label(left_info, text="TODAY’S ACTIVE TIME", bg=self.card, fg=self.muted,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.clock = tk.Label(left_info, text="00:00:00", bg=self.card, fg="#f5f7ff",
                              font=("Segoe UI Semibold", 40))
        self.clock.pack(anchor="w", pady=(0, 1))
        self.status = tk.Label(left_info, text="●  CAMERA OFF · TIMER PAUSED", bg=self.card, fg=self.muted,
                               font=("Segoe UI", 10, "bold"))
        self.status.pack(anchor="w")
        right_info = tk.Frame(info, bg="#25171e", padx=16, pady=12,
                              highlightbackground="#56303a", highlightthickness=1)
        right_info.pack(side="right", padx=8)
        tk.Label(right_info, text="PRESENCE TRACKING", bg="#25171e", fg=self.orange,
                 font=("Segoe UI", 9, "bold")).pack(anchor="e")
        tk.Label(right_info, text="Camera-based timer", bg="#25171e", fg="#f7f1f4",
                 font=("Segoe UI", 11, "bold")).pack(anchor="e", pady=(5, 0))
        self.goal_label = tk.Label(right_info, text="Daily goal: 0%", bg="#25171e", fg=self.accent,
                                   font=("Segoe UI", 9, "bold"))
        self.goal_label.pack(anchor="e", pady=(10, 2))
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Focus.Horizontal.TProgressbar", troughcolor="#3a252d",
                        background=self.accent, bordercolor="#3a252d", lightcolor=self.accent,
                        darkcolor=self.accent)
        self.goal_progress = ttk.Progressbar(right_info, style="Focus.Horizontal.TProgressbar",
                                             length=190, maximum=100, mode="determinate")
        self.goal_progress.pack(anchor="e")

        # Camera preview ko alag card me rakhte hain, taaki live feed interface ka main focus rahe.
        preview_shadow = tk.Frame(root, bg="#050407")
        preview_shadow.pack(fill="both", expand=True, padx=32, pady=(0, 15))
        preview_card = tk.Frame(preview_shadow, bg=self.card, padx=11, pady=11,
                                highlightbackground="#3a242c", highlightthickness=1)
        preview_card.pack(fill="both", expand=True, padx=(0, 3), pady=(0, 3))
        top = tk.Frame(preview_card, bg=self.card)
        top.pack(fill="x", padx=8, pady=(2, 10))
        tk.Label(top, text="◉  LIVE CAMERA", bg=self.card, fg="#f7f1f4",
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Label(top, text="●  PRIVATE ON-DEVICE PROCESSING", bg=self.card, fg=self.accent,
                 font=("Segoe UI", 8, "bold")).pack(side="right")
        preview_shell = tk.Frame(preview_card, bg="#63303b", padx=2, pady=2)
        preview_shell.pack(fill="both", expand=True)
        self.preview = tk.Label(preview_shell, text="\n\n✦\n\nCamera preview will appear here\n\nPress Start camera when you’re ready",
                                bg="#100d12", fg=self.muted, font=("Segoe UI", 13),
                                justify="center", height=8)
        self.preview.pack(fill="both", expand=True)

        # Camera selector me asli naam aate hain; agar device listing library na ho toh numeric fallback milta hai.
        controls = tk.Frame(root, bg=self.bg)
        controls.pack(fill="x", padx=32, pady=(0, 7))
        tk.Label(controls, text="CAMERA", bg=self.bg, fg=self.muted,
                 font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 7))
        self.scan_cameras()
        self.camera_var = tk.StringVar(value=self.camera_sources[0][0])
        self.camera_menu = tk.OptionMenu(controls, self.camera_var, *[name for name, _ in self.camera_sources])
        self.camera_menu.config(bg="#25171e", fg="#f7f1f4", activebackground="#63303b",
                                activeforeground="#ffffff", relief="flat", bd=0,
                                highlightthickness=1, highlightbackground="#56303a",
                                font=("Segoe UI", 9, "bold"), width=25, padx=5, pady=7, cursor="hand2")
        self.camera_menu["menu"].config(bg="#25171e", fg="#f7f1f4", activebackground="#63303b")
        self.camera_menu.pack(side="left", padx=(0, 10))
        self.make_button(controls, "↻", self.scan_cameras, "#281a20", "#f7f1f4").pack(side="left", padx=(0, 8))
        self.start_button = self.make_button(controls, "▶  START", self.start, self.accent, "#21090e")
        self.start_button.pack(side="left", padx=(0, 7))
        self.pause_button = self.make_button(controls, "Ⅱ  PAUSE", self.toggle_pause, "#281a20", "#f7f1f4")
        self.pause_button.pack(side="left", padx=7)
        self.make_button(controls, "■  STOP", self.stop, "#281a20", "#f7f1f4").pack(side="left", padx=7)
        self.make_button(controls, "↻  RESET", self.reset, "#352019", "#ffb18d").pack(side="left", padx=7)

        self.tools_row = tk.Frame(root, bg=self.bg)
        self.tools_row.pack(fill="x", padx=32, pady=(0, 5))
        self.make_button(self.tools_row, "▣  MINI TIMER", self.toggle_mini, "#25171e", "#ff9aa3").pack(side="left", padx=(0, 8))
        self.make_button(self.tools_row, "▦  PROGRESS", self.show_progress, "#25171e", "#ff9aa3").pack(side="left", padx=8)
        self.make_button(self.tools_row, "▤  HISTORY", self.show_history, "#25171e", "#ff9aa3").pack(side="left", padx=8)
        self.make_button(self.tools_row, "⇩  EXPORT CSV", self.export_csv, "#25171e", "#ff9aa3").pack(side="left", padx=8)
        self.make_button(self.tools_row, "⚙  SETTINGS", self.open_settings, "#352019", "#ffb18d").pack(side="right")
        tk.Label(root, text="F6 pause/resume  ·  F7 stop  ·  F8 reset  ·  F9 mini timer  ·  Beep every active hour",
                 bg=self.bg, fg=self.muted, font=("Segoe UI", 9)).pack(anchor="w", padx=36, pady=(0, 10))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind_all("<F6>", lambda _event: self.toggle_pause())
        self.root.bind_all("<F7>", lambda _event: self.stop())
        self.root.bind_all("<F8>", lambda _event: self.reset())
        self.root.bind_all("<F9>", lambda _event: self.toggle_mini())
        self.apply_theme(self.theme_name)
        self.tick_clock()
        self.root.after(1800, self.check_for_update)

    def animate_brand_text(self):
        # Sirf app ke opening par ek short pulse chalta hai; ongoing animation CPU nahi leti.
        colors = ("#ff4053", "#ff7180", "#ffc0c5", "#f7f7fb")

        def pulse(step=0):
            if step >= len(colors) * 2:
                self.brand_title.config(fg="#f7f7fb")
                return
            self.brand_title.config(fg=colors[step % len(colors)])
            self.root.after(150, lambda: pulse(step + 1))

        self.root.after(180, pulse)

    def check_for_update(self):
        """Quietly check GitHub in the background; network errors never block app startup."""
        def fetch():
            try:
                request = urllib.request.Request(
                    "https://api.github.com/repos/Aaditya-quantum/focustime-download/releases/latest",
                    headers={"User-Agent": "FocusTime"},
                )
                with urllib.request.urlopen(request, timeout=4) as response:
                    latest = json.loads(response.read().decode("utf-8")).get("tag_name", "").lstrip("v")
                if latest and tuple(map(int, latest.split("."))) > tuple(map(int, APP_VERSION.split("."))):
                    self.root.after(0, lambda: self.show_update_button(latest))
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                pass
        threading.Thread(target=fetch, daemon=True).start()

    def show_update_button(self, version):
        if not hasattr(self, "update_button"):
            self.update_button = self.make_button(
                self.tools_row, "⬆  UPDATE AVAILABLE", self.open_latest_release,
                "#302414", "#f0d27a",
            )
        self.update_button.config(text=f"⬆  UPDATE v{version}")
        if not self.update_button.winfo_ismapped():
            self.update_button.pack(side="right", padx=8)

    @staticmethod
    def open_latest_release():
        webbrowser.open("https://aaditya-quantum.github.io/focustime-download/")

    def play_hourly_sound(self):
        try:
            winsound.PlaySound(self.hourly_sound, winsound.SND_ALIAS | winsound.SND_ASYNC)
        except (RuntimeError, TypeError):
            winsound.MessageBeep(winsound.MB_ICONASTERISK)

    def preview_hourly_sound(self, sound_name):
        sound = SOUND_CHOICES.get(sound_name, "SystemAsterisk")
        try:
            winsound.PlaySound(sound, winsound.SND_ALIAS | winsound.SND_ASYNC)
        except (RuntimeError, TypeError):
            winsound.MessageBeep(winsound.MB_ICONASTERISK)

    def apply_theme(self, theme_name):
        """Apply a restrained accent preset while keeping the Gotham-dark surfaces."""
        self.theme_name = theme_name if theme_name in THEMES else "Gotham"
        self.accent, self.orange = THEMES[self.theme_name]
        if hasattr(self, "logo_canvas"):
            self.logo_canvas.itemconfig(self.logo_mark, fill=self.orange)
        def mix(base, tint, amount):
            channels = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
            accents = [int(tint[i:i + 2], 16) for i in (1, 3, 5)]
            return "#" + "".join(f"{round(a * (1 - amount) + b * amount):02x}"
                                  for a, b in zip(channels, accents))

        surface = mix("#17141a", self.accent, .18)
        raised = mix("#211b20", self.accent, .25)
        border = mix("#49333b", self.accent, .36)
        color_map = {
            "#17141a": "#17141a", "#251218": surface, "#25171e": raised,
            "#281a20": raised, "#352019": mix("#23191a", self.accent, .25),
            "#56303a": border, "#63303b": border, "#3a242c": border,
            "#3a252d": border, "#100d12": "#100d12", "#050407": "#050407",
            "#0b0a0d": "#0b0a0d", "#ff4053": self.accent, "#ff7180": self.accent,
            "#ff9aa3": self.accent, "#ffb1b6": self.orange, "#ff8765": self.orange,
            "#ffb18d": self.orange,
        }

        def recolor(widget):
            options = ("bg", "fg", "activebackground", "activeforeground", "highlightbackground", "selectcolor")
            if not hasattr(widget, "_focustime_original_colors"):
                originals = {}
                for option in options:
                    try:
                        originals[option] = widget.cget(option)
                    except tk.TclError:
                        pass
                widget._focustime_original_colors = originals
            for option, original in widget._focustime_original_colors.items():
                if isinstance(original, str) and original.lower() in color_map:
                    try:
                        widget.configure(**{option: color_map[original.lower()]})
                    except tk.TclError:
                        pass
            for child in widget.winfo_children():
                recolor(child)

        self.root.configure(bg=self.bg)
        recolor(self.root)
        self.goal_progress.configure(style="Focus.Horizontal.TProgressbar")
        style = ttk.Style(self.root)
        style.configure("Focus.Horizontal.TProgressbar", troughcolor="#3a252d",
                        background=self.accent, bordercolor="#3a252d",
                        lightcolor=self.accent, darkcolor=self.accent)

    def load_state(self):
        """Pichhle runs ka timer/goal locally restore karta hai, taaki restart par progress na mite."""
        try:
            saved = json.loads(self.data_file.read_text(encoding="utf-8"))
            self.all_sessions = saved.get("sessions", [])
            self.goal_hours = float(saved.get("goal_hours", self.goal_hours))
            self.absence_seconds = float(saved.get("absence_seconds", self.absence_seconds))
            self.break_minutes = int(saved.get("break_minutes", self.break_minutes))
            self.beep_enabled = bool(saved.get("beep_enabled", self.beep_enabled))
            self.hourly_sound = saved.get("hourly_sound", self.hourly_sound)
            self.session_label = saved.get("session_label", self.session_label)
            self.theme_name = saved.get("theme_name", self.theme_name)
            self.goal_celebrated_date = saved.get("goal_celebrated_date", "")
            if saved.get("day") == self.day_key:
                self.elapsed = float(saved.get("elapsed", 0.0))
                self.last_beep_hour = int(saved.get("last_beep_hour", 0))
                self.continuous_elapsed = float(saved.get("continuous_elapsed", 0.0))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            self.all_sessions = []

    def save_state(self):
        """Timer aur session history ko AppData me atomic JSON save karta hai."""
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            with self.state_lock:
                elapsed = self.elapsed
                continuous = self.continuous_elapsed
                if self.present and self.segment_start is not None:
                    elapsed += time.monotonic() - self.segment_start
                    continuous += time.monotonic() - self.segment_start
                data = {
                    "day": self.day_key,
                    "elapsed": elapsed,
                    "goal_hours": self.goal_hours,
                    "absence_seconds": self.absence_seconds,
                    "break_minutes": self.break_minutes,
                    "beep_enabled": self.beep_enabled,
                    "hourly_sound": self.hourly_sound,
                    "session_label": self.session_label,
                    "theme_name": self.theme_name,
                    "goal_celebrated_date": self.goal_celebrated_date,
                    "last_beep_hour": self.last_beep_hour,
                    "continuous_elapsed": continuous,
                    "sessions": self.all_sessions[-5000:],
                }
            temporary = self.data_file.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
            temporary.replace(self.data_file)
        except OSError:
            # Storage error se timer chalta rahe; status me user ko bataya jayega.
            self.status.config(text="●  SAVE ISSUE · CHECK APPDATA STORAGE", fg=self.orange)

    def scan_cameras(self):
        """DirectShow se camera friendly names laata hai, warna camera indices ka fallback dikhata hai."""
        try:
            names = FilterGraph().get_input_devices() if FilterGraph else []
            self.camera_sources = [(str(name), index) for index, name in enumerate(names)]
        except Exception:
            self.camera_sources = []
        if not self.camera_sources:
            self.camera_sources = [(f"Camera {index} (index {index})", index) for index in range(5)]
        if hasattr(self, "camera_menu"):
            menu = self.camera_menu["menu"]
            menu.delete(0, "end")
            for name, _index in self.camera_sources:
                menu.add_radiobutton(label=name, variable=self.camera_var, value=name)
            if self.camera_var.get() not in [name for name, _ in self.camera_sources]:
                self.camera_var.set(self.camera_sources[0][0])

    def selected_camera_index(self):
        selected = self.camera_var.get()
        return next((index for name, index in self.camera_sources if name == selected), 0)

    def add_session_record(self, start_time, end_time, duration):
        """Completed presence streak ko date, start/end aur seconds ke saath history me rakhta hai."""
        if start_time is None or duration <= 0:
            return
        self.all_sessions.append({
            "date": start_time.date().isoformat(),
            "start": start_time.strftime("%H:%M:%S"),
            "end": end_time.strftime("%H:%M:%S"),
            "seconds": round(duration),
            "label": self.active_session_label,
        })
        self.session_wall_start = None
        self.active_session_label = self.session_label

    def make_button(self, parent, text, command, background, foreground):
        # Reusable button style: sabhi controls ka size, rang aur hover response ek jaisa rahe.
        button = tk.Button(parent, text=text, command=command, bg=background, fg=foreground,
                         activebackground=background, activeforeground=foreground,
                         relief="raised", bd=1, padx=18, pady=12,
                         font=("Segoe UI", 9, "bold"), cursor="hand2",
                         highlightthickness=1, highlightbackground="#56303a")
        button.bind("<Enter>", lambda _event: button.config(relief="raised", bd=2))
        button.bind("<Leave>", lambda _event: button.config(relief="raised", bd=1))
        return button

    def start(self):
        # Loading ke dauran dobara click se ek se zyada model/camera thread na bane.
        if self.running or self.starting:
            return
        # Windows classic desktop apps ko browser jaisa system permission popup nahi milta.
        # Isliye pehli baar camera chalane se pehle settings ka seedha rasta dikhate hain.
        if not self.camera_notice_shown:
            self.show_camera_setup()
            return
        self.begin_start()

    def show_camera_setup(self):
        """Pehli baar camera ki Windows privacy settings ko user ko saaf batata hai."""
        window = tk.Toplevel(self.root)
        window.title("Camera access for FocusTime")
        window.configure(bg=self.card)
        window.resizable(False, False)
        window.transient(self.root)
        window.grab_set()
        tk.Label(window, text="Allow camera access", bg=self.card, fg="#f5f7ff",
                 font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=22, pady=(20, 8))
        tk.Label(
            window,
            text=("Windows may not show a permission popup for desktop apps. In Camera settings, turn on:\n\n"
                  "• Camera access\n• Let apps access your camera\n• Let desktop apps access your camera\n\n"
                  "Choose your camera from the list below the preview, then press Continue to test it. "
                  "If the preview stays blank, close Meet, OBS, or Camera and try again."),
            bg=self.card, fg=self.muted, justify="left", wraplength=420,
            font=("Segoe UI", 10),
        ).pack(anchor="w", padx=22, pady=(0, 16))
        buttons = tk.Frame(window, bg=self.card)
        buttons.pack(fill="x", padx=18, pady=(0, 18))

        def open_camera_settings():
            # Windows Settings page for webcam privacy switches.
            try:
                os.startfile("ms-settings:privacy-webcam")
            except OSError as exc:
                messagebox.showerror("Could not open Settings", str(exc), parent=window)

        self.make_button(buttons, "Open Camera Settings", open_camera_settings,
                         "#281a20", "#f7f1f4").pack(side="left", padx=4)

        def continue_starting():
            self.camera_notice_shown = True
            window.destroy()
            self.begin_start()

        self.make_button(buttons, "Continue", continue_starting,
                         self.accent, "#21090e").pack(side="right", padx=4)

    def begin_start(self):
        """Model aur webcam ko worker thread me kholta hai, taaki window hang na ho."""
        if self.running or self.starting:
            return
        self.starting = True
        self.start_generation += 1
        generation = self.start_generation
        device_index = self.selected_camera_index()
        self.start_button.config(state="disabled")
        self.status.config(text="●  LOADING PERSON DETECTOR… THE WINDOW WILL STAY RESPONSIVE", fg=self.orange)
        self.preview.config(text="Starting the included person detector.")
        self.stop_event.clear()
        # YOLO ka first-run download/load heavy hota hai; ise Tkinter UI thread par nahi chalate.
        threading.Thread(target=self.prepare_camera, args=(device_index, generation), daemon=True).start()

    def prepare_camera(self, device_index, generation):
        """Background worker me detector aur webcam taiyar karke result UI thread ko bhejta hai."""
        camera = None
        try:
            model = self.model if self.model is not None else YOLO(person_model_path())
            # Windows par alag camera drivers alag backends maang sakte hain; pehle DirectShow, phir MSMF try hota hai.
            camera = cv2.VideoCapture(device_index, cv2.CAP_DSHOW)
            if not camera.isOpened():
                camera.release()
                camera = cv2.VideoCapture(device_index, cv2.CAP_MSMF)
            if not camera.isOpened():
                raise RuntimeError(
                    "Could not open webcam. In Windows Settings > Privacy & security > Camera, "
                    "turn on Camera access and Let desktop apps access your camera. "
                    "Also close other camera apps such as Meet, OBS, or Camera."
                )
            # Chhota camera buffer purane frames ki queue rokta hai, isse preview zyada live lagta hai.
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.root.after(0, lambda loaded_model=model, opened_camera=camera:
                            self.finish_start(loaded_model, opened_camera, generation))
        except Exception as exc:
            if camera is not None:
                camera.release()
            try:
                self.root.after(0, lambda error=str(exc): self.fail_start(error, generation))
            except tk.TclError:
                # Window band ho chuki ho toh worker bas cleanly exit karta hai.
                pass

    def finish_start(self, model, camera, generation):
        """Taiyar detector/camera ko UI thread par app ke live state me lagata hai."""
        if generation != self.start_generation or not self.starting:
            camera.release()
            return
        self.model = model
        self.camera = camera
        self.starting = False
        self.start_button.config(state="normal")
        self.running = True
        self.manual_paused = False
        self.status.config(text="●  CAMERA ON · LOOKING FOR YOU", fg=self.accent)
        # Camera frames aur AI inference background thread me chalte hain.
        self.camera_thread = threading.Thread(target=self.camera_loop, daemon=True)
        self.camera_thread.start()
        self.update_frame()

    def fail_start(self, error, generation):
        """Worker error ko window hang kiye bina UI par dikhata aur controls restore karta hai."""
        if generation != self.start_generation:
            return
        self.starting = False
        self.start_button.config(state="normal")
        self.status.config(text="●  CAMERA OFF · TIMER PAUSED", fg=self.muted)
        self.preview.config(image="", text="Press Start camera to begin")
        messagebox.showerror("Camera / detector error", error)

    def camera_loop(self):
        """Read camera continuously and run the heavier person model in the background."""
        # Ye loop camera se latest image leta hai; window thread sirf us image ko dikhata hai.
        while self.running and not self.stop_event.is_set():
            camera = self.camera
            if camera is None:
                break
            ok, frame = camera.read()
            if not ok:
                time.sleep(0.03)
                continue
            self.frame_count += 1
            # Har frame par YOLO chalana mehnga hai; har chauthe frame par chala kar CPU load kam hota hai.
            if self.frame_count % 4 == 0:
                try:
                    # Chhoti image aur 320 inference size detection ko tez banate hain; person detection ke liye kaafi hain.
                    small = cv2.resize(frame, (416, 312), interpolation=cv2.INTER_AREA)
                    result = self.model.predict(
                        small, imgsz=320, classes=[0], conf=0.4, verbose=False
                    )[0]
                    detected = result.boxes is not None and len(result.boxes) > 0
                    now = time.monotonic()
                    # Person mila toh session start/continue; 2 seconds tak na mile toh us session ko pause karte hain.
                    with self.state_lock:
                        if detected:
                            self.last_seen = now
                            if not self.present and not self.manual_paused:
                                self.segment_start = now
                                self.session_wall_start = datetime.now()
                                self.active_session_label = self.session_label
                                self.break_notified = False
                            if not self.manual_paused:
                                self.present = True
                        elif self.present and now - self.last_seen >= self.absence_seconds:
                            if self.segment_start is not None:
                                duration = now - self.segment_start
                                self.elapsed += duration
                                self.continuous_elapsed += duration
                                self.add_session_record(
                                    self.session_wall_start, datetime.now(), duration
                                )
                            self.segment_start = None
                            self.present = False
                            self.continuous_elapsed = 0.0
                            self.break_notified = False
                except Exception as exc:
                    self.root.after(0, lambda error=str(exc): self.status.config(
                        text=f"●  DETECTOR ISSUE · {error[:55]}", fg=self.orange
                    ))
            # UI ko latest camera image dete hain; lock se frame half-written state me nahi milta.
            with self.state_lock:
                self.latest_frame = frame

    def update_frame(self):
        # UI loop camera se alag hai; latest frame display karta hai aur status label update karta hai.
        if not self.running:
            return
        with self.state_lock:
            frame = None if self.latest_frame is None else self.latest_frame.copy()
            detected_now = self.present
        if frame is not None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(rgb)
            image.thumbnail((1000, 560), Image.Resampling.BILINEAR)
            self.image_ref = ImageTk.PhotoImage(image)
            self.preview.config(image=self.image_ref, text="")
        if self.manual_paused:
            self.status.config(text="●  MANUALLY PAUSED · CAMERA STILL ON", fg=self.orange)
        else:
            self.status.config(
                text="●  YOU’RE IN VIEW · TIMER RUNNING" if detected_now else "●  YOU’RE OUT OF VIEW · TIMER PAUSED",
                fg=self.accent if detected_now else self.orange,
            )
        self.root.after(16, self.update_frame)

    def tick_clock(self):
        # Stopwatch ko wall clock se nahi, monotonic time se chalate hain; system clock change se timer nahi bigadta.
        with self.state_lock:
            total = self.elapsed
            if self.present and self.segment_start is not None:
                total += time.monotonic() - self.segment_start
            detected_now = self.present
        seconds = int(total)
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        self.clock.config(text=f"{h:02d}:{m:02d}:{s:02d}")
        goal_seconds = max(1.0, self.goal_hours * 3600)
        percent = min(100, int(total / goal_seconds * 100))
        self.goal_progress["value"] = percent
        self.goal_label.config(text=f"Daily goal: {percent}%  ({self.goal_hours:g}h)")
        if self.mini_window is not None and self.mini_window.winfo_exists():
            self.mini_clock.config(text=f"{h:02d}:{m:02d}:{s:02d}")
            self.mini_status.config(text="●  FOCUSING" if detected_now else "●  PAUSED")

        # Active time ka har naya poora ghanta ek baar beep karta hai, restart ke baad bhi duplicate nahi.
        completed_hours = int(total // 3600)
        if completed_hours > self.last_beep_hour:
            self.last_beep_hour = completed_hours
            if self.beep_enabled:
                self.play_hourly_sound()

        if total >= self.goal_hours * 3600 and self.goal_celebrated_date != self.day_key:
            self.goal_celebrated_date = self.day_key
            self.save_state()
            self.root.after(0, self.show_goal_celebration)

        # Nirdharit lagataar focus time ke baad ek break reminder dikhata hai.
        with self.state_lock:
            continuous = self.continuous_elapsed
            if self.present and self.segment_start is not None:
                continuous += time.monotonic() - self.segment_start
        if self.running and not self.manual_paused and continuous >= self.break_minutes * 60 and not self.break_notified:
            self.break_notified = True
            self.root.after(0, lambda: messagebox.showinfo("FocusTime break", "You've been focused for a while. Take a short break."))

        if time.monotonic() - self.last_save >= 5:
            self.save_state()
            self.last_save = time.monotonic()
        self.root.after(250, self.tick_clock)

    def show_goal_celebration(self):
        """Small non-modal toast celebrates the daily target without interrupting work."""
        toast = tk.Toplevel(self.root)
        toast.title("Daily goal complete")
        toast.configure(bg="#17141a")
        toast.resizable(False, False)
        toast.attributes("-topmost", True)
        tk.Label(toast, text="✦  GOAL COMPLETE", bg="#17141a", fg=self.orange,
                 font=("Segoe UI", 13, "bold")).pack(padx=24, pady=(18, 5))
        tk.Label(toast, text="Great focus today. Keep your streak going!", bg="#17141a",
                 fg="#f7f1f4", font=("Segoe UI", 10)).pack(padx=24, pady=(0, 18))
        toast.update_idletasks()
        x = self.root.winfo_rootx() + self.root.winfo_width() - toast.winfo_width() - 24
        y = self.root.winfo_rooty() + 24
        toast.geometry(f"+{x}+{y}")
        toast.after(5000, toast.destroy)

    def stop(self):
        # Thread ko rukne ka signal dekar camera resource release karte hain.
        if self.starting:
            self.starting = False
            self.start_generation += 1
            self.start_button.config(state="normal")
            self.status.config(text="●  CAMERA OFF · TIMER PAUSED", fg=self.muted)
            self.preview.config(image="", text="Press Start camera to begin")
            self.save_state()
            return
        self.running = False
        self.stop_event.set()
        worker = self.camera_thread
        if worker is not None and worker.is_alive():
            worker.join(timeout=0.6)
        if self.camera is not None:
            self.camera.release()
            self.camera = None
        self.camera_thread = None
        with self.state_lock:
            if self.present and self.segment_start is not None:
                duration = time.monotonic() - self.segment_start
                self.elapsed += duration
                self.continuous_elapsed += duration
                self.add_session_record(self.session_wall_start, datetime.now(), duration)
            self.present = False
            self.segment_start = None
            self.latest_frame = None
            self.continuous_elapsed = 0.0
            self.break_notified = False
            self.manual_paused = False
        self.status.config(text="●  CAMERA OFF · TIMER PAUSED", fg=self.muted)
        self.preview.config(image="", text="Press Start camera to begin")
        self.image_ref = None
        self.pause_button.config(text="Ⅱ  PAUSE")
        self.save_state()

    def toggle_pause(self):
        """Camera ko chalu rakhkar timer ko manual pause/resume karta hai."""
        if not self.running:
            return
        if not self.manual_paused:
            with self.state_lock:
                if self.present and self.segment_start is not None:
                    duration = time.monotonic() - self.segment_start
                    self.elapsed += duration
                    self.continuous_elapsed += duration
                    self.add_session_record(self.session_wall_start, datetime.now(), duration)
                self.present = False
                self.segment_start = None
                self.manual_paused = True
            self.pause_button.config(text="▶  RESUME")
            self.status.config(text="●  MANUALLY PAUSED · CAMERA STILL ON", fg=self.orange)
        else:
            with self.state_lock:
                self.manual_paused = False
                self.continuous_elapsed = 0.0
                self.break_notified = False
            self.pause_button.config(text="Ⅱ  PAUSE")
            self.status.config(text="●  RESUMED · LOOKING FOR YOU", fg=self.accent)
        self.save_state()

    def toggle_mini(self):
        """Top-most mini window me timer dikhata hai aur main dashboard ko hide karta hai."""
        if self.mini_window is not None and self.mini_window.winfo_exists():
            self.show_main_window()
            return
        mini = tk.Toplevel(self.root)
        self.mini_window = mini
        mini.title("FocusTime Mini")
        mini.geometry("340x190")
        mini.configure(bg=self.bg)
        mini.attributes("-topmost", True)
        mini.protocol("WM_DELETE_WINDOW", self.show_main_window)
        tk.Label(mini, text="FOCUSTIME  ·  MINI", bg=self.bg, fg=self.accent,
                 font=("Segoe UI", 9, "bold")).pack(pady=(14, 2))
        self.mini_clock = tk.Label(mini, text="00:00:00", bg=self.bg, fg="#f5f7ff",
                                   font=("Segoe UI Semibold", 31))
        self.mini_clock.pack()
        self.mini_status = tk.Label(mini, text="●  CAMERA OFF", bg=self.bg, fg=self.muted,
                                    font=("Segoe UI", 9, "bold"))
        self.mini_status.pack(pady=2)
        row = tk.Frame(mini, bg=self.bg)
        row.pack(pady=8)
        self.make_button(row, "PAUSE / RESUME", self.toggle_pause, "#281a20", "#f7f1f4").pack(side="left", padx=4)
        self.make_button(row, "FULL APP", self.show_main_window, self.accent, "#21090e").pack(side="left", padx=4)
        self.root.withdraw()

    def show_main_window(self):
        if self.mini_window is not None and self.mini_window.winfo_exists():
            self.mini_window.destroy()
        self.mini_window = None
        self.root.deiconify()
        self.root.lift()

    def session_rows(self):
        rows = list(self.all_sessions)
        with self.state_lock:
            if self.present and self.segment_start is not None and self.session_wall_start is not None:
                rows.append({
                    "date": self.session_wall_start.date().isoformat(),
                    "start": self.session_wall_start.strftime("%H:%M:%S"),
                    "end": "Active",
                    "seconds": round(time.monotonic() - self.segment_start),
                })
        return rows

    def show_progress(self):
        """Show a simple weekly bar chart and a monthly calendar of goal-complete days."""
        window = tk.Toplevel(self.root)
        window.title("FocusTime Progress")
        window.geometry("620x610")
        window.configure(bg=self.bg)
        tk.Label(window, text="YOUR FOCUS PROGRESS", bg=self.bg, fg=self.accent,
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=22, pady=(18, 4))
        tk.Label(window, text="Past 7 days · green dates mean you reached your daily goal",
                 bg=self.bg, fg=self.muted, font=("Segoe UI", 9)).pack(anchor="w", padx=22, pady=(0, 10))

        totals = {}
        for session in self.session_rows():
            try:
                day = date.fromisoformat(session.get("date", ""))
                totals[day] = totals.get(day, 0) + max(0, int(session.get("seconds", 0)))
            except (ValueError, TypeError):
                continue
        week = tk.Canvas(window, height=155, bg=self.card, highlightthickness=1,
                         highlightbackground="#3a242c")
        week.pack(fill="x", padx=20, pady=(0, 14))
        week_days = [date.today() - timedelta(days=offset) for offset in range(6, -1, -1)]
        max_hours = max(self.goal_hours, max((totals.get(day, 0) / 3600 for day in week_days), default=0), 1)
        week.bind("<Configure>", lambda _event: self.draw_week_chart(week, week_days, totals, max_hours))
        self.draw_week_chart(week, week_days, totals, max_hours)

        today = date.today()
        month_title = tk.Label(window, text=today.strftime("%B %Y"), bg=self.card, fg="#f7f1f4",
                               font=("Segoe UI", 12, "bold"))
        month_title.pack(fill="x", padx=20, pady=(0, 0))
        grid = tk.Frame(window, bg=self.card, padx=12, pady=10)
        grid.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        goal_days = {day for day, seconds in totals.items() if seconds >= self.goal_hours * 3600}
        for col, name in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
            tk.Label(grid, text=name, bg=self.card, fg=self.muted,
                     font=("Segoe UI", 8, "bold")).grid(row=0, column=col, padx=8, pady=4)
        weeks = calendar.monthcalendar(today.year, today.month)
        for row, days in enumerate(weeks, start=1):
            for col, day_num in enumerate(days):
                if not day_num:
                    continue
                current = date(today.year, today.month, day_num)
                reached = current in goal_days
                color = "#183a2b" if reached else "#211e22"
                fg = "#75e2a9" if reached else (self.orange if current == today else "#e8e2e6")
                tk.Label(grid, text=f"{day_num:02}\n✓" if reached else f"{day_num:02}",
                         width=6, height=2, bg=color, fg=fg,
                         font=("Segoe UI", 9, "bold" if reached or current == today else "normal"),
                         relief="flat").grid(row=row, column=col, padx=4, pady=3)

    def draw_week_chart(self, canvas, days, totals, max_hours):
        canvas.delete("all")
        width = max(300, canvas.winfo_width())
        height = max(120, canvas.winfo_height())
        gap, bar_w = 15, 36
        available = width - 36
        bar_w = min(bar_w, max(18, (available - gap * 6) // 7))
        start_x = (width - (bar_w * 7 + gap * 6)) / 2
        baseline = height - 28
        max_h = height - 56
        for index, day in enumerate(days):
            hours = totals.get(day, 0) / 3600
            bar_h = max(3, int(max_h * min(1, hours / max_hours)))
            x = start_x + index * (bar_w + gap)
            canvas.create_rectangle(x, baseline - bar_h, x + bar_w, baseline,
                                    fill=self.accent if hours < self.goal_hours else "#48c98d", outline="")
            canvas.create_text(x + bar_w / 2, baseline + 13, text=day.strftime("%a"),
                               fill=self.muted, font=("Segoe UI", 8))
            canvas.create_text(x + bar_w / 2, baseline - bar_h - 8, text=f"{hours:.1f}h",
                               fill="#f7f1f4", font=("Segoe UI", 8))

    def show_history(self):
        """Focus sessions ki date, start/end time aur duration table me dikhata hai."""
        window = tk.Toplevel(self.root)
        window.title("FocusTime Session History")
        window.geometry("620x440")
        window.configure(bg=self.bg)
        tk.Label(window, text="SESSION HISTORY", bg=self.bg, fg=self.accent,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(16, 8))
        columns = ("date", "label", "start", "end", "duration")
        table = ttk.Treeview(window, columns=columns, show="headings", height=15)
        for key, label, width in (("date", "Date", 110), ("label", "Session", 130),
                                  ("start", "Start", 90), ("end", "End", 90),
                                  ("duration", "Focus time", 130)):
            table.heading(key, text=label)
            table.column(key, width=width, anchor="center")
        table.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        for session in reversed(self.session_rows()[-1000:]):
            seconds = int(session.get("seconds", 0))
            duration = f"{seconds // 3600:02}:{(seconds % 3600) // 60:02}:{seconds % 60:02}"
            table.insert("", "end", values=(session.get("date"), session.get("label", "Focus"),
                                             session.get("start"), session.get("end"), duration))

    def export_csv(self):
        """Session history ko CSV me save karta hai, jise Excel ya Sheets me khol sakte hain."""
        path = filedialog.asksaveasfilename(
            title="Export FocusTime history", defaultextension=".csv",
            filetypes=[("CSV file", "*.csv")], initialfile="focustime_sessions.csv",
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.DictWriter(file, fieldnames=("date", "label", "start", "end", "seconds"))
                writer.writeheader()
                writer.writerows(self.session_rows())
            messagebox.showinfo("Export complete", f"Session history exported to:\n{path}")
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc))

    def open_settings(self):
        """Goal, chime preview, session label, appearance, and data backup controls."""
        window = tk.Toplevel(self.root)
        window.title("FocusTime Settings")
        window.geometry("540x650")
        window.configure(bg=self.bg)
        window.resizable(False, False)
        tk.Label(window, text="FOCUS SETTINGS", bg=self.bg, fg=self.accent,
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=22, pady=(20, 12))
        form = tk.Frame(window, bg=self.card, padx=18, pady=15)
        form.pack(fill="x", padx=18)
        goal_hours_var = tk.StringVar(value=str(int(self.goal_hours)))
        goal_minutes_var = tk.StringVar(value=str(round((self.goal_hours % 1) * 60)))
        delay_var = tk.StringVar(value=str(self.absence_seconds))
        break_var = tk.StringVar(value=str(self.break_minutes))
        tk.Label(form, text="Daily goal", bg=self.card, fg="#f7f1f4",
                 font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w", pady=8)
        goal_controls = tk.Frame(form, bg=self.card)
        goal_controls.grid(row=0, column=1, sticky="e", padx=(16, 0))
        tk.Spinbox(goal_controls, from_=0, to=24, textvariable=goal_hours_var,
                   width=4, bg="#25171e", fg="#ffffff", buttonbackground="#63303b",
                   relief="flat", font=("Segoe UI", 10)).pack(side="left")
        tk.Label(goal_controls, text="hr", bg=self.card, fg=self.muted).pack(side="left", padx=(3, 8))
        tk.Spinbox(goal_controls, from_=0, to=59, textvariable=goal_minutes_var,
                   width=4, bg="#25171e", fg="#ffffff", buttonbackground="#63303b",
                   relief="flat", font=("Segoe UI", 10)).pack(side="left")
        tk.Label(goal_controls, text="min", bg=self.card, fg=self.muted).pack(side="left", padx=(3, 0))
        fields = (
            ("Pause after no detection (seconds)", delay_var, 1, 15, 1),
            ("Break reminder (minutes)", break_var, 15, 240, 15),
        )
        for row, (label, variable, low, high, increment) in enumerate(fields, start=1):
            tk.Label(form, text=label, bg=self.card, fg="#f7f1f4",
                     font=("Segoe UI", 9)).grid(row=row, column=0, sticky="w", pady=8)
            tk.Spinbox(form, from_=low, to=high, increment=increment, textvariable=variable,
                       width=8, bg="#25171e", fg="#ffffff", buttonbackground="#63303b",
                       relief="flat", font=("Segoe UI", 10)).grid(row=row, column=1, sticky="e", padx=(16, 0))
        beep_var = tk.BooleanVar(value=self.beep_enabled)
        tk.Checkbutton(form, text="Beep every active hour", variable=beep_var, bg=self.card,
                       fg="#f7f1f4", selectcolor="#25171e", activebackground=self.card,
                       activeforeground="#ffffff").grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 4))
        sound_var = tk.StringVar(value=next((name for name, sound in SOUND_CHOICES.items()
                                             if sound == self.hourly_sound), "Gotham chime"))
        tk.Label(form, text="Hourly sound", bg=self.card, fg="#f7f1f4",
                 font=("Segoe UI", 9)).grid(row=4, column=0, sticky="w", pady=7)
        sound_controls = tk.Frame(form, bg=self.card)
        sound_controls.grid(row=4, column=1, sticky="e", padx=(10, 0))
        sound_menu = ttk.Combobox(sound_controls, textvariable=sound_var,
                                  values=tuple(SOUND_CHOICES), state="readonly", width=18)
        sound_menu.pack(side="left", padx=(0, 6))
        self.make_button(sound_controls, "▶ TEST", lambda: self.preview_hourly_sound(sound_var.get()),
                         "#281a20", "#f7f1f4").pack(side="left")
        theme_var = tk.StringVar(value=self.theme_name)
        tk.Label(form, text="Appearance", bg=self.card, fg="#f7f1f4",
                 font=("Segoe UI", 9)).grid(row=5, column=0, sticky="w", pady=7)
        theme_menu = ttk.Combobox(form, textvariable=theme_var, values=tuple(THEMES),
                                  state="readonly", width=19)
        theme_menu.grid(row=5, column=1, sticky="e", padx=(10, 0))
        tk.Label(form, text="Focus session label", bg=self.card, fg="#f7f1f4",
                 font=("Segoe UI", 9)).grid(row=6, column=0, sticky="w", pady=7)
        session_label_var = tk.StringVar(value=self.session_label)
        tk.Entry(form, textvariable=session_label_var, bg="#25171e", fg="#ffffff",
                 insertbackground="#ffffff", relief="flat", width=23).grid(row=6, column=1,
                                                                            sticky="e", padx=(10, 0))

        tk.Label(window, text="LOCAL DATA BACKUP", bg=self.bg, fg=self.orange,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=22, pady=(13, 5))
        backup_row = tk.Frame(window, bg=self.bg)
        backup_row.pack(fill="x", padx=18)
        self.make_button(backup_row, "⇩  BACK UP DATA", self.backup_data,
                         "#25171e", "#ff9aa3").pack(side="left", padx=4)
        self.make_button(backup_row, "⇧  RESTORE DATA", self.restore_data,
                         "#25171e", "#ff9aa3").pack(side="left", padx=4)

        def apply_settings():
            try:
                goal_hours = int(goal_hours_var.get())
                goal_minutes = int(goal_minutes_var.get())
                total_goal_minutes = goal_hours * 60 + goal_minutes
                if not (0 <= goal_hours <= 24 and 0 <= goal_minutes <= 59
                        and 1 <= total_goal_minutes <= 24 * 60):
                    raise ValueError
                self.goal_hours = total_goal_minutes / 60
                self.absence_seconds = min(15.0, max(1.0, float(delay_var.get())))
                self.break_minutes = min(240, max(15, int(break_var.get())))
                self.beep_enabled = beep_var.get()
                self.hourly_sound = SOUND_CHOICES.get(sound_var.get(), "SystemAsterisk")
                self.session_label = session_label_var.get().strip()[:32] or "Focus"
                self.apply_theme(theme_var.get())
            except ValueError:
                messagebox.showerror("Invalid setting", "Enter valid numbers for all settings.", parent=window)
                return
            self.save_state()
            window.destroy()

        self.make_button(window, "SAVE SETTINGS", apply_settings, self.accent, "#21090e").pack(pady=18)

    def backup_data(self):
        self.save_state()
        path = filedialog.asksaveasfilename(title="Back up FocusTime data",
                                            defaultextension=".json",
                                            filetypes=[("FocusTime backup", "*.json")],
                                            initialfile="focustime-backup.json")
        if not path:
            return
        try:
            Path(path).write_bytes(self.data_file.read_bytes())
            messagebox.showinfo("Backup saved", "Your settings and focus history were backed up.")
        except OSError as exc:
            messagebox.showerror("Backup failed", str(exc))

    def restore_data(self):
        path = filedialog.askopenfilename(title="Restore FocusTime data",
                                          filetypes=[("FocusTime backup", "*.json")])
        if not path:
            return
        if not messagebox.askyesno("Restore backup", "Replace current settings and history with this backup?"):
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("sessions", []), list):
                raise ValueError("This file is not a valid FocusTime backup.")
            self.data_dir.mkdir(parents=True, exist_ok=True)
            self.data_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
            messagebox.showinfo("Backup restored", "Restart FocusTime to load the restored progress.")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            messagebox.showerror("Restore failed", str(exc))

    def reset(self):
        # Reset se aaj ka timer aur aaj ki sessions history clear hoti hai; pehle user se confirm karte hain.
        if not messagebox.askyesno("Reset today's timer", "Reset today's total and clear today's session history?"):
            return
        with self.state_lock:
            if self.present and self.segment_start is not None:
                self.segment_start = time.monotonic()
                self.session_wall_start = datetime.now()
            self.elapsed = 0.0
            self.last_beep_hour = 0
            self.goal_celebrated_date = ""
            self.continuous_elapsed = 0.0
            self.break_notified = False
            self.all_sessions = [session for session in self.all_sessions if session.get("date") != self.day_key]
        self.save_state()

    def close(self):
        # Window band karne se pehle camera zaroor release karna chahiye.
        self.stop()
        if self.mini_window is not None and self.mini_window.winfo_exists():
            self.mini_window.destroy()
        self.root.destroy()


if __name__ == "__main__":
    app = tk.Tk()
    PresenceStopwatch(app)
    app.mainloop()
