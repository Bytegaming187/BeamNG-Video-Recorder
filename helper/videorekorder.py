"""Window of the BeamNG video recorder. The work happens in recorder.py."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import asdict
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

import recorder
import report
import updater
from recorder import ENCODERS, GB, Job, Link, RecorderError, Settings

BASE = Path(__file__).resolve().parent.parent
CONFIG = BASE / "einstellungen.json"
QUEUE = BASE / "warteschlange.json"
UPDATES = BASE / "updates.json"
# an installed program lies in a hidden folder, videos should not
VIDEOS = Path.home() / "Videos/BeamNG Video Recorder" if (BASE / "Uninstall.exe").exists() else BASE / "videos"

SIZES = {"1280 x 720 (HD)": (1280, 720), "1920 x 1080 (Full HD)": (1920, 1080),
         "2560 x 1440 (WQHD)": (2560, 1440), "3840 x 2160 (4K)": (3840, 2160)}
QUALITIES = {"Fast verlustfrei (sehr groß)": 12, "Sehr hoch": 16, "Hoch (empfohlen)": 19,
             "Mittel": 23, "Klein (weniger scharf)": 28}
SPEEDS = {"Schnell": 0, "Ausgewogen": 1, "Beste Kompression": 2}
STARTS = {"Aktuelle Stelle im Spiel": "current", "Anfang des Replays": "0", "Bestimmte Zeit": "time"}
LENGTHS = {"Bis zum Ende oder Stopp": 0, "Bestimmte Dauer": 1}
KEEP = "Nicht ändern"
DETAILS = {"Wie im Spiel eingestellt": "normal", "Mehr Details in der Ferne": "high",
           "Maximum (sehr langsam)": "max"}
FORMATS = {"PNG (verlustfrei)": "png", "JPG (schneller, kl. Verluste)": "jpg"}
PARALLEL = {"Automatisch bis Max.": False, "Immer das Maximum": True}
MAXIMUM = {"Empfohlen": 0, **{str(n): n for n in range(1, recorder.MOST_PARALLEL + 1)}}
TEMPOS = {"Beste Qualität": False, "Schnell (Fenstergröße)": True}
GROUPS = {f"Automatisch ({recorder.GROUP} Bilder)": 0, **{f"{n} Bilder": n for n in (10, 25, 50, 120)}}
SOUNDS = {"Mit Ton": True, "Ohne Ton": False}
OPEN_REPLAY = "Im Spiel geöffnetes"
SUBSTEPS = {"1 (schnell)": 1, "2 (doppelte Zeit)": 2, "4 (vierfache Zeit)": 4}
STAGES = {"start": "Verbinde mit dem Spiel ...", "load": "Replay und Karte werden geladen ...",
          "prepare": "Grafik wird gesichert und eingestellt ...",
          "check": "Helligkeit wird geprüft ...", "render": "Aufnahme läuft",
          "verify": "Alle Bilder werden geprüft ...", "sound": "Ton wird aufgenommen",
          "done": "Aufnahme fertig", "error": "Aufnahme beendet",
          "finish": "Video wird fertiggestellt ..."}


def label_for(options, value):
    return next((label for label, v in options.items() if v == value), next(iter(options)))


def parse_time(text):
    """Accepts 90, 1:30 or 1:02:03.5 and returns seconds."""
    text = text.strip().replace(",", ".")
    if not re.fullmatch(r"(\d+:){0,2}\d+(\.\d+)?", text):
        raise RecorderError(f"Ungültige Zeit: „{text}“. Beispiele: 90 oder 1:30")
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def format_time(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


def best_preset(names):
    for word in ("ultra", "highest", "maximum", "high"):
        for name in names:
            if word in name.lower():
                return name
    return KEEP


class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("BeamNG Video Rekorder")
        self.resizable(False, False)
        if (BASE / "app.ico").exists():
            self.iconbitmap(default=str(BASE / "app.ico"))
        # the window is up to 890 high at normal size; on small screens with 150 % it must still fit
        scaling = float(self.tk.call("tk", "scaling"))
        fitting = 96 / 72 * (self.winfo_screenheight() - 100) / 890
        if scaling > fitting:
            self.tk.call("tk", "scaling", fitting)
            for name in font.names(self):
                f = font.nametofont(name)
                if f.actual("size") > 0:
                    f.configure(size=f.cget("size"))
        self.link = self.job = None
        self.encoders = None
        self.close_after_job = False
        self.running = False        # game process
        self.presets = []
        self.asked_recovery = False
        self.mod_current = True
        self.settings = recorder.load_settings(CONFIG)
        self.queue = self.load_queue()
        self.queue_running = False
        self.queue_report = []
        self.replay_files = []
        self.saved_preset = self.settings.preset if CONFIG.exists() else None
        self.build()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        threading.Thread(target=self.find_encoders, daemon=True).start()
        self.quit_checks = threading.Event()
        threading.Thread(target=self.watch_process, daemon=True).start()
        self.after(50, self.connect)
        self.after(300, self.tick)
        self.update_choice = updater.Choice(UPDATES)
        self.update_result = None       # filled by the background thread
        self.update_window = None
        self.update_asked = False       # the user pressed the button
        if self.update_choice.check and not (BASE / ".git").exists():
            self.search_update()

    # -- layout

    def build(self):
        ttk.Style(self).configure("Big.TButton", font=("Segoe UI", 12, "bold"), padding=8)
        outer = ttk.Frame(self, padding=12)
        outer.grid()
        self.game_text = tk.StringVar(value="Suche BeamNG ...")
        ttk.Label(outer, textvariable=self.game_text, font=("Segoe UI", 10, "bold"), wraplength=620,
                  justify="left").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.inputs = []
        s = self.settings

        what = self.group(outer, "Was aufnehmen", 1, 0)
        self.replay = self.choice(what, "Replay", {OPEN_REPLAY: ""}, OPEN_REPLAY)
        self.start = self.choice(what, "Start", STARTS,
                                 label_for(STARTS, s.start) if s.start in STARTS.values() else "Bestimmte Zeit")
        self.start_time = self.entry(what, "Startzeit (min:sek)",
                                     format_time(float(s.start)) if s.start not in ("current", "0") else "0:00")
        self.length = self.choice(what, "Videolänge", LENGTHS, label_for(LENGTHS, 1 if s.max_seconds else 0))
        self.length_time = self.entry(what, "Dauer (min:sek)", format_time(s.max_seconds or 10))

        video = self.group(outer, "Video", 1, 1)
        self.size = self.choice(video, "Auflösung", SIZES, label_for(SIZES, (s.width, s.height)))
        self.fps = self.choice(video, "Bilder pro Sekunde", {"30": 30, "60": 60, "120": 120}, str(s.fps))
        names = {v[0]: k for k, v in ENCODERS.items()}
        self.encoder = self.choice(video, "Encoder", names, label_for(names, s.encoder))
        self.quality = self.choice(video, "Videoqualität", QUALITIES, label_for(QUALITIES, s.quality))
        self.speed = self.choice(video, "Kompression", SPEEDS, label_for(SPEEDS, s.speed))
        self.sound = self.choice(video, "Ton", SOUNDS, label_for(SOUNDS, s.sound))
        self.grouping = self.choice(video, "Gemeinsam verarbeiten", GROUPS, label_for(GROUPS, s.group))

        game = self.group(outer, "Grafik in BeamNG (nur während der Aufnahme)", 2, 0)
        self.preset = self.choice(game, "Grafikstufe", {KEEP: ""}, KEEP)
        self.detail = self.choice(game, "Sichtweite", DETAILS, label_for(DETAILS, s.detail))
        self.substeps = self.choice(game, "Zwischenbilder", SUBSTEPS, label_for(SUBSTEPS, s.substeps))
        self.tempo = self.choice(game, "Tempo", TEMPOS, label_for(TEMPOS, s.upscale))
        self.format = self.choice(game, "Bilder", FORMATS, label_for(FORMATS, s.image_format))
        self.parallel = self.choice(game, "Gleichzeitig speichern", PARALLEL, label_for(PARALLEL, s.always_max))
        self.maximum = self.choice(game, "Maximum gleichzeitig", dict(MAXIMUM), label_for(MAXIMUM, s.max_parallel))
        self.advice = tk.StringVar()
        ttk.Label(game, textvariable=self.advice, foreground="#555", justify="left").grid(columnspan=2, sticky="w")
        self.next_advice = 0
        ttk.Label(game, text="„Schnell“ nimmt in der Größe des Spielfensters auf und\n"
                             "rechnet hoch. Danach gelten wieder deine Einstellungen.",
                  foreground="#555").grid(columnspan=2, sticky="w", pady=(4, 0))

        target = self.group(outer, "Speichern", 2, 1)
        self.output = tk.StringVar(value=s.output if s.output and Path(s.output).is_dir() else str(VIDEOS))
        ttk.Label(target, text="Ordner für das Video").grid(row=0, column=0, sticky="w")
        ttk.Entry(target, textvariable=self.output, width=42, state="readonly").grid(row=1, column=0, sticky="we")
        change = ttk.Button(target, text="Ändern ...", command=self.choose_folder)
        change.grid(row=2, column=0, sticky="w", pady=4)
        self.inputs.append((change, "normal"))
        self.space = tk.StringVar()
        ttk.Label(target, textvariable=self.space, foreground="#555", justify="left").grid(row=3, column=0, sticky="w")
        self.lossless = tk.BooleanVar(value=s.lossless)
        keep = ttk.Checkbutton(target, text="Zusätzlich verlustfreie Dateien (langsamer)", variable=self.lossless)
        keep.grid(row=6, column=0, sticky="w")
        self.inputs.append((keep, "normal"))
        ttk.Label(target, text=f"Version {updater.label()}", foreground="#555").grid(
            row=4, column=0, sticky="w", pady=(12, 0))
        self.update_button = ttk.Button(target, text="Nach Updates suchen", command=self.on_search_update)
        self.update_button.grid(row=5, column=0, sticky="w", pady=4)
        self.inputs.append((self.update_button, "normal"))

        waiting = self.group(outer, "Warteschlange (nacheinander aufnehmen)", 3, 0)
        waiting.grid(columnspan=2)
        waiting.columnconfigure(0, weight=1)
        self.list = tk.Listbox(waiting, height=4, activestyle="none")
        self.list.grid(row=0, column=0, rowspan=3, sticky="nswe", padx=(0, 8))
        for row, (text, command) in enumerate((("Hinzufügen", self.on_add), ("Entfernen", self.on_remove),
                                               ("Alle aufnehmen", self.on_queue))):
            button = ttk.Button(waiting, text=text, command=command, width=16)
            button.grid(row=row, column=1, pady=1)
            self.inputs.append((button, "normal"))
        self.queue_button = button
        self.shutdown_after = tk.BooleanVar(value=False)
        ttk.Checkbutton(waiting, text="PC danach herunterfahren (gilt auch für eine einzelne Aufnahme)",
                        variable=self.shutdown_after).grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.show_queue()

        bottom = ttk.Frame(outer)
        bottom.grid(row=4, column=0, columnspan=2, sticky="we", pady=(10, 0))
        bottom.columnconfigure(0, weight=1)
        self.bar = ttk.Progressbar(bottom, maximum=1000)
        self.bar.grid(row=0, column=0, columnspan=3, sticky="we")
        self.status = tk.StringVar(value="Bereit")
        ttk.Label(bottom, textvariable=self.status, wraplength=640, justify="left").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=6)
        self.start_button = ttk.Button(bottom, text="● Aufnahme starten", style="Big.TButton", command=self.on_start)
        self.start_button.grid(row=2, column=0, sticky="we")
        self.stop_button = ttk.Button(bottom, text="■ Stopp", style="Big.TButton", command=self.on_stop, state="disabled")
        self.stop_button.grid(row=2, column=1, padx=8)
        ttk.Button(bottom, text="Videos öffnen", command=self.open_folder).grid(row=2, column=2)
        self.crash_report = None
        self.report_button = ttk.Button(bottom, text="Absturzbericht öffnen (.log)", command=self.open_report)

    def group(self, parent, title, row, column):
        frame = ttk.LabelFrame(parent, text=title, padding=8)
        frame.grid(row=row, column=column, sticky="nswe", padx=4, pady=4)
        return frame

    def choice(self, parent, label, options, value):
        ttk.Label(parent, text=label).grid(sticky="w", pady=2)
        row = parent.grid_size()[1] - 1
        box = ttk.Combobox(parent, values=list(options), state="readonly", width=27)
        box.set(value if value in options else next(iter(options)))
        box.options = options
        box.grid(row=row, column=1, sticky="e", padx=(10, 0), pady=2)
        box.bind("<<ComboboxSelected>>", lambda _: self.update_hints())
        self.inputs.append((box, "readonly"))
        return box

    def entry(self, parent, label, value):
        ttk.Label(parent, text=label).grid(sticky="w", pady=2)
        row = parent.grid_size()[1] - 1
        box = ttk.Entry(parent, width=12)
        box.insert(0, value)
        box.grid(row=row, column=1, sticky="w", padx=(10, 0), pady=2)
        self.inputs.append((box, "normal"))
        return box

    @staticmethod
    def value(box):
        return box.options[box.get()]

    # -- background

    def find_encoders(self):
        self.encoders = recorder.FFmpeg(BASE / "ffmpeg.exe").available_encoders()

    def watch_process(self):
        while not self.quit_checks.is_set():
            try:
                self.running = recorder.game_running()
            except OSError:
                pass
            self.quit_checks.wait(3)

    # -- connection

    def connect(self):
        user = recorder.find_user_folder()
        if not user:
            chosen = filedialog.askdirectory(title="Wo liegt der BeamNG-Benutzerordner (darin liegt beamng.log)?")
            if not chosen:
                self.game_text.set("Der BeamNG-Benutzerordner wurde nicht gefunden. Bitte BeamNG einmal starten "
                                   "und dieses Programm danach neu öffnen.")
                return
            user = Path(chosen)
        try:
            self.link = Link(BASE, user)
            self.link.install()
        except (RecorderError, OSError) as e:
            self.game_text.set(str(e))
            self.mod_current = False

    def game_info(self):
        """Text about the game and whether a recording can start."""
        if not self.link or not self.mod_current:
            return None, False
        if not self.running:
            return "BeamNG läuft nicht. Bitte BeamNG starten.", False
        game = self.link.game()
        if not game:
            return ("Warte auf die Mod im Spiel. Dauert das länger als eine Minute, bitte in der Mod-Verwaltung "
                    "„videoRekorder“ einschalten oder BeamNG neu starten."), False
        if int(game.get("version", 0)) != recorder.MOD_VERSION:
            return "Im Spiel ist noch eine andere Version der Mod aktiv. Bitte BeamNG neu starten.", False
        if self.value(self.replay):
            return f"Bereit: {Path(self.value(self.replay)).stem} wird beim Start geöffnet.", True
        if game["state"] != "playback":
            return "Verbunden. Bitte im Spiel ein Replay öffnen oder links eines auswählen.", False
        name = Path(game["replay"]).stem
        return f"Bereit: {name}   {format_time(float(game['position']))} / {format_time(float(game['total']))}", True

    # -- actions

    def read_inputs(self):
        start = self.value(self.start)
        if start == "time":
            start = f"{parse_time(self.start_time.get()):g}"
        seconds = parse_time(self.length_time.get()) if self.value(self.length) else 0
        if self.value(self.length) and seconds <= 0:
            raise RecorderError("Die Dauer muss größer als 0 sein.")
        width, height = self.value(self.size)
        return Settings(width=width, height=height, fps=self.value(self.fps), start=start, max_seconds=seconds,
                        encoder=self.value(self.encoder), quality=self.value(self.quality),
                        speed=self.value(self.speed), preset=self.value(self.preset),
                        detail=self.value(self.detail), substeps=self.value(self.substeps), output=self.output.get(),
                        image_format=self.value(self.format), always_max=self.value(self.parallel),
                        max_parallel=self.value(self.maximum), upscale=self.value(self.tempo),
                        group=self.value(self.grouping), lossless=self.lossless.get(), sound=self.value(self.sound),
                        replay=self.value(self.replay))

    def on_start(self):
        try:
            self.settings = self.read_inputs()
        except RecorderError as e:
            messagebox.showwarning("Bitte prüfen", str(e))
            return
        self.save_config()
        self.run_job(Job(self.link, BASE / "ffmpeg.exe", self.settings))

    def save_config(self):
        CONFIG.write_text(json.dumps(asdict(self.settings), indent=1), encoding="utf-8")

    # -- updates

    def on_search_update(self):
        self.update_asked = True
        self.search_update()

    def search_update(self):
        self.update_button.configure(text="Suche ...")

        def work():
            try:
                self.update_result = (updater.find_update(), None)
            except updater.UpdateError as e:
                self.update_result = (None, str(e))
        threading.Thread(target=work, daemon=True).start()

    def show_update_result(self):
        """Called while no recording is running, so a question never disturbs one."""
        (release, error), self.update_result = self.update_result, None
        asked, self.update_asked = self.update_asked, False
        self.update_button.configure(text="Nach Updates suchen")
        if release and (asked or release.version != self.update_choice.skip):
            if not self.update_window:
                self.update_window = UpdateWindow(self, release)
        elif asked and error:
            messagebox.showwarning("Updates", error)
        elif asked:
            messagebox.showinfo("Updates", f"Du hast schon die neueste Version ({updater.label()}).")

    # -- queue

    @staticmethod
    def load_queue():
        try:
            entries = json.loads(QUEUE.read_text(encoding="utf-8"))
            known = Settings.__dataclass_fields__
            return [Settings(**{k: v for k, v in e.items() if k in known}) for e in entries]
        except (OSError, ValueError, TypeError, AttributeError):
            return []

    def show_queue(self):
        self.list.delete(0, "end")
        for s in self.queue:
            start = format_time(float(s.start))
            length = format_time(s.max_seconds) if s.max_seconds else "bis zum Ende"
            self.list.insert("end", f"{Path(s.replay).stem}   ab {start}, {length}   {s.height}p{s.fps}"
                             + (f"   Kamera {s.camera}" if s.camera else ""))
        QUEUE.write_text(json.dumps([asdict(s) for s in self.queue], indent=1), encoding="utf-8")

    def on_add(self):
        """Remembers replay, position and camera as they are now."""
        try:
            entry = self.read_inputs()
        except RecorderError as e:
            messagebox.showwarning("Bitte prüfen", str(e))
            return
        game = self.link.game() if self.link else {}
        is_open = game.get("state") == "playback" and (
            not entry.replay or game["replay"].strip("/").lower() == entry.replay.lower())
        if not entry.replay and not is_open:
            messagebox.showinfo("Warteschlange", "Bitte oben ein Replay auswählen oder eines im Spiel öffnen.")
            return
        if is_open:
            entry.replay = game["replay"].strip("/")
            entry.camera = game.get("camera", "")
        if entry.start == "current":
            entry.start = game["position"] if is_open else "0"
        self.queue.append(entry)
        self.show_queue()

    def on_remove(self):
        for index in reversed(self.list.curselection()):
            del self.queue[index]
        self.show_queue()

    def on_queue(self):
        if not self.queue:
            messagebox.showinfo("Warteschlange", "Die Warteschlange ist leer. Mit „Hinzufügen“ kommt die oben "
                                                 "eingestellte Aufnahme in die Liste.")
            return
        self.queue_running, self.queue_report = True, []
        self.next_in_queue()

    def next_in_queue(self):
        self.run_job(Job(self.link, BASE / "ffmpeg.exe", self.queue[0]))

    def show_report(self, path):
        """The button only exists while there is something to look at."""
        self.crash_report = path
        if path:
            self.report_button.grid(row=3, column=0, columnspan=3, sticky="we", pady=(6, 0))
        else:
            self.report_button.grid_remove()

    def open_report(self):
        subprocess.Popen(["notepad.exe", str(self.crash_report)])

    def run_job(self, job):
        self.job = job
        self.show_report(None)
        for widget, _ in self.inputs:
            widget.configure(state="disabled")
        self.start_button.configure(state="disabled")
        if not job.recover:
            self.stop_button.configure(state="normal")
        job.start()

    def on_stop(self):
        if self.job:
            self.job.stop()
            self.stop_button.configure(state="disabled")
            self.stop_button.in_stage = self.job.stage

    def job_finished(self):
        job, self.job = self.job, None
        for widget, state in self.inputs:
            widget.configure(state=state)
        self.stop_button.configure(state="disabled")
        self.bar.configure(value=0)
        if job.error:
            text = f"Fehler: {job.error}\nDie Aufnahme bleibt erhalten, Details liegen in {job.report}"
        elif job.result:
            size = job.result.stat().st_size / 1e6
            text = (f"Fertig: {job.result.name}  ({job.done} Bilder, {job.done / job.settings.fps:.1f} s, {size:.0f} MB)"
                    + (f"\n{job.message}" if job.message else ""))
        else:
            text = job.message
        self.status.set(text)
        self.show_report(job.crash_report)
        if self.close_after_job:
            self.shutdown()
            return
        if self.queue_running:
            self.queue_report.append(text.split("\n")[0])
            if job.result:
                self.queue.pop(0)  # what failed stays in the list
                self.show_queue()
            go_on = job.result and not job.stop_requested and self.queue and self.running
            if go_on:
                self.after(3000, self.next_in_queue)
                return
            self.queue_running = False
            self.status.set("Warteschlange beendet:\n" + "\n".join(self.queue_report[-4:]))
        self.bell()
        if self.shutdown_after.get() and not job.recover and not job.stop_requested:
            self.shutdown_after.set(False)
            self.power_off()

    def power_off(self):
        subprocess.run(["shutdown", "/s", "/t", "120", "/c", "BeamNG Video Rekorder ist fertig."],
                       creationflags=recorder.QUIET)
        if messagebox.askokcancel("PC herunterfahren", "Der PC wird in 2 Minuten heruntergefahren.\n\n"
                                  "Mit „Abbrechen“ bleibt er an."):
            return
        subprocess.run(["shutdown", "/a"], creationflags=recorder.QUIET)

    def offer_recovery(self):
        self.asked_recovery = True
        for folder in self.link.unfinished():
            size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) / GB
            answer = messagebox.askyesnocancel(
                "Unfertige Aufnahme",
                f"Die Aufnahme {folder.name[4:]} wurde unterbrochen ({size:.1f} GB).\n\n"
                "Ja: das Video daraus fertigstellen\nNein: die Aufnahme löschen\nAbbrechen: später entscheiden")
            if answer:
                self.run_job(Job(self.link, BASE / "ffmpeg.exe", recorder.load_settings(folder / "settings.json"), folder))
                self.asked_recovery = False  # there may be another one
                return
            if answer is False:
                shutil.rmtree(folder, ignore_errors=True)

    def choose_folder(self):
        folder = filedialog.askdirectory(initialdir=self.output.get(), title="Ordner für fertige Videos")
        if folder:
            self.output.set(str(Path(folder)))

    def open_folder(self):
        folder = Path(self.output.get())
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

    # -- regular update

    def update_hints(self):
        self.next_advice = 0
        self.update_space()

    def update_space(self):
        if not self.link:
            return
        width, height = self.value(self.size)
        # measured with a real 1440p recording: 1.7 MB per losslessly packed image
        size = 1.75e6 if self.lossless.get() else 0.3e6   # without them only the video itself needs room
        per_minute = size * width * height / (2560 * 1440) * self.value(self.fps) * 60 / GB
        free = shutil.disk_usage(self.link.root).free / GB
        self.space.set(f"Frei auf {self.link.root.drive} {free:.0f} GB\nVorübergehend nötig: ca. {per_minute:.1f} GB "
                       "pro Videominute.\nWird es knapp, werden Bilder früher gelöscht.")

    def update_advice(self):
        """Recommends how many images to save at once, from a measurement if there is one."""
        width, height = self.value(self.size)
        threads, free = os.cpu_count() or 4, recorder.LoadMeter.free_memory()
        number = recorder.load_measured(BASE / "leistung.json", width, height)
        if number:
            text = f"Empfehlung für diesen PC: {number}\n(bei einer früheren Aufnahme gemessen)"
        else:
            number = recorder.recommend_parallel(threads, free, width, height)
            text = (f"Empfehlung für diesen PC: {number}\n({threads} Prozessor-Threads, "
                    f"{free / GB:.1f} GB Arbeitsspeicher frei)")
            if not self.running:
                text = text[:-1] + ", ohne BeamNG)"
        self.advice.set(text)

    def update_lists(self):
        if time.monotonic() > self.next_advice:
            self.next_advice = time.monotonic() + 5
            self.update_advice()
        if self.encoders is not None:
            names = {ENCODERS[k][0]: k for k in self.encoders}
            if names and names != self.encoder.options:
                self.encoder.options = names
                self.encoder.configure(values=list(names))
                if self.encoder.get() not in names:
                    self.encoder.set(next(iter(names)))
        files = self.link.replays()
        if files != self.replay_files:
            self.replay_files = files
            self.replay.options = {OPEN_REPLAY: "", **{Path(f).stem: f for f in files}}
            self.replay.configure(values=list(self.replay.options))
            if self.replay.get() not in self.replay.options:
                self.replay.set(OPEN_REPLAY)
        presets = self.link.presets()
        if presets != self.presets:
            self.presets = presets
            self.preset.options = {KEEP: "", **{p: p for p in presets}}
            self.preset.configure(values=list(self.preset.options))
            if self.saved_preset is None:
                self.preset.set(best_preset(presets))
            elif self.saved_preset in presets:
                self.preset.set(self.saved_preset)

    def show_job(self):
        job = self.job
        text = STAGES.get(job.stage, job.stage)
        if job.stop_requested and job.stage not in ("finish", "verify", "sound"):
            text = "Aufnahme wird gestoppt ..."
        if job.stage == "render" and job.total:
            text += f": Bild {job.done} von {job.total}"
            if job.rate > 0:
                text += (f"   {job.rate:.1f} Bilder/s   Rest ca. "
                         f"{format_time((job.total - job.done) / job.rate)}")
            text += "\nIm Spiel bitte nichts drücken. Auch ein Kamerawechsel landet im Video."
        if job.stage == "verify" and job.holes:
            text += f" {len(job.holes)} werden neu aufgenommen."
        if job.stage == "sound":
            played = job.game_detail.partition("play ")[2]
            text += (f": {format_time(float(played or 0))} von {format_time(job.done / job.settings.fps)}"
                     "\nDas Replay läuft noch einmal in normalem Tempo. Bitte BeamNG im Vordergrund lassen."
                     "\n„Stopp“ überspringt den Ton.")
            if job.stop_requested and getattr(self.stop_button, "in_stage", "") != "sound":
                self.stop_button.configure(state="normal")
        if job.stage == "render" and job.method == "engine":
            level = job.governor.level
            text += (f"\nGleichzeitig: {level} von höchstens {job.max_parallel} ({job.governor.reason})   "
                     f"Prozessor {job.cpu:.0f} %")
        elif job.stage == "render" and job.method:
            text += ("\nGleichzeitig: 1 Bild. " + ("Für mehr reicht der Grafikspeicher nicht, „Tempo: Schnell“ hilft."
                                                   if job.tip else "Mehr ist mit dieser Auflösung nicht schneller."))
        if self.queue_running:
            text += f"\nNoch in der Warteschlange: {len(self.queue) - 1}"
        if job.done:
            text += f"\nGeprüft: {job.packed}   Im Video: {job.encoded}"
        self.status.set(text)
        if job.stage == "finish":
            self.bar.configure(value=1000 * job.encoded / max(1, job.done))
        else:
            self.bar.configure(value=1000 * job.done / max(1, job.total))

    def tick(self):
        try:
            if self.job and not self.job.is_alive():
                self.job_finished()
                if not self.winfo_exists():
                    return
            if self.job:
                self.show_job()
            elif self.link:
                self.update_lists()
                self.update_space()
                text, ready = self.game_info()
                if text:
                    self.game_text.set(text)
                self.start_button.configure(state="normal" if ready and not self.queue_running else "disabled")
                connected = self.running and bool(self.link.game())
                self.queue_button.configure(state="normal" if connected and not self.queue_running else "disabled")
                if not self.asked_recovery:
                    self.offer_recovery()
            if self.update_result and not self.job and not self.queue_running:
                self.show_update_result()
        except tk.TclError:
            return
        self.after(300, self.tick)

    def on_close(self):
        if self.job:
            if messagebox.askokcancel("Aufnahme läuft", "Die Aufnahme wird gestoppt und das Video noch "
                                      "fertiggestellt. Danach schließt sich das Fenster."):
                self.close_after_job = True
                self.on_stop()
            return
        self.shutdown()

    def shutdown(self):
        self.quit_checks.set()
        if self.link:
            self.link.close()
        self.destroy()

    def report_callback_exception(self, *error):
        path = report.write_program_report(BASE, error)
        messagebox.showerror("Unerwarteter Fehler", f"{error[1]}\n\nDer Bericht liegt hier:\n{path}")


class UpdateWindow(tk.Toplevel):
    """Asks about a new release, downloads it and hands over to the installer."""
    def __init__(self, parent, release):
        super().__init__(parent)
        self.parent, self.release = parent, release
        self.cancelled = False
        self.share, self.result = 0, None
        self.title("Update verfügbar")
        self.resizable(False, False)
        self.transient(parent)
        frame = ttk.Frame(self, padding=14)
        frame.grid()
        ttk.Label(frame, text=f"{updater.label(release.version)} ist da", font=("Segoe UI", 12, "bold")).grid(sticky="w")
        ttk.Label(frame, text=f"Du hast {updater.label()}. Download: {release.size / 1024 ** 2:.0f} MB. "
                              "Deine Videos und Einstellungen bleiben erhalten.").grid(sticky="w", pady=(2, 8))
        notes = tk.Text(frame, width=70, height=12, wrap="word", font=("Segoe UI", 9))
        notes.insert("1.0", release.notes.replace("\r", "").strip() or "Keine Beschreibung vorhanden.")
        notes.configure(state="disabled")
        notes.grid(sticky="we")
        self.bar = ttk.Progressbar(frame, maximum=1)
        self.bar.grid(sticky="we", pady=8)
        self.buttons = ttk.Frame(frame)
        self.buttons.grid(sticky="e")
        for column, (text, command) in enumerate((("Diese Version überspringen", self.on_skip),
                                                  ("Später", self.on_close),
                                                  ("Herunterladen und installieren", self.on_download))):
            ttk.Button(self.buttons, text=text, command=command).grid(row=0, column=column, padx=(6, 0))
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.grab_set()     # no recording may start while the question is open

    def on_close(self):
        self.cancelled = True
        self.parent.update_window = None
        self.destroy()

    def on_skip(self):
        self.parent.update_choice.skip = self.release.version
        self.parent.update_choice.save()
        self.on_close()

    def on_download(self):
        for button in self.buttons.winfo_children()[::2]:
            button.configure(state="disabled")
        self.buttons.winfo_children()[1].configure(text="Abbrechen")

        def progress(share):
            self.share = share

        def work():
            try:
                self.result = (updater.download(self.release, progress, lambda: self.cancelled), None)
            except (updater.UpdateError, OSError) as e:
                self.result = (None, str(e))
        threading.Thread(target=work, daemon=True).start()
        self.after(100, self.follow)

    def follow(self):
        self.bar.configure(value=self.share)
        if not self.result:
            self.after(100, self.follow)
            return
        path, error = self.result
        if error:
            messagebox.showwarning("Update", error, parent=self)
            self.on_close()
            return
        try:
            updater.start_installer(path, BASE)
        except OSError as e:
            messagebox.showwarning("Update", f"Der Installer ließ sich nicht starten: {e}", parent=self)
            self.on_close()
            return
        self.parent.shutdown()


def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Bytegaming187.BeamNGVideoRecorder")
        # only one window at a time: two would fight for the same files
        main.mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "BeamNGVideoRekorder")
        if ctypes.windll.kernel32.GetLastError() == 183:
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo("BeamNG Video Rekorder", "Das Programm läuft bereits.")
            return
    except (AttributeError, OSError):
        pass
    if not (BASE / "ffmpeg.exe").exists():
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("BeamNG Video Rekorder", f"ffmpeg.exe fehlt im Ordner {BASE}.\n\nBitte den "
                             "Installer noch einmal starten und das Paket FFmpeg auswählen.")
        return
    # errors outside of the window, for example in a background thread
    threading.excepthook = lambda args: report.write_program_report(BASE, (args.exc_type, args.exc_value, args.exc_traceback))
    try:
        Window().mainloop()
    except Exception:
        path = report.write_program_report(BASE, sys.exc_info())
        messagebox.showerror("BeamNG Video Rekorder", f"Das Programm musste beendet werden. Der Bericht liegt hier:\n{path}")
        raise


if __name__ == "__main__":
    sys.exit(main())
