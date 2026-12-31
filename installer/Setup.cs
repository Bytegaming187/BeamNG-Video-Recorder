// Window of the installer and the entry point.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        Options options = new Options(args);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        try
        {
            if (options.Uninstall) return Uninstall(options);
#if SETUP
            if (options.Silent) return Silent(options);
            Application.Run(new SetupForm(options));
#endif
            return 0;
        }
        catch (Exception e)
        {
            if (options.Silent) { Log(options, e.ToString()); return 1; }
            MessageBox.Show(e.Message, Engine.AppName, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static void Log(Options options, string text)
    {
        File.WriteAllText(Path.Combine(Path.GetTempPath(), "BeamNG-Video-Recorder-Setup.log"), text);
    }

#if SETUP
    static int Silent(Options options)
    {
        Engine engine = new Engine(options);
        engine.Dir = Engine.OwnFolder(engine.Dir);
        string[] names = (options.Packages ?? "ffmpeg,startmenu,updates").Split(',');
        engine.Install(new Selection { Ffmpeg = names.Contains("ffmpeg"), Desktop = names.Contains("desktop"),
            StartMenu = names.Contains("startmenu"), Updates = names.Contains("updates") });
        return 0;
    }
#endif

    static int Uninstall(Options options)
    {
        string own = Assembly.GetExecutingAssembly().Location;
        string here = Path.GetDirectoryName(own);
        if (string.IsNullOrEmpty(options.Dir))
        {
            if (!options.Silent && MessageBox.Show(Engine.T(
                    "BeamNG Video Recorder entfernen?\n\nProgramm, Mod, FFmpeg und Einstellungen werden gelöscht.\nDeine Videos und die Ordner „videos“ und „ergebnisse“ bleiben erhalten.",
                    "Remove BeamNG Video Recorder?\n\nProgram, mod, FFmpeg and settings will be deleted.\nYour videos and the folders \"videos\" and \"ergebnisse\" stay."),
                    Engine.AppName, MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
                return 2;
            // a running program cannot delete itself, a copy in the temp folder does it
            string folder = Path.Combine(Path.GetTempPath(), "BeamNG-Video-Recorder-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(folder);
            string copy = Path.Combine(folder, "Uninstall.exe");
            File.Copy(own, copy);
            string more = (options.Silent ? " /silent" : "") + (options.NoRegister ? " /noregister" : "")
                + (options.Links != null ? " \"/links=" + options.Links + "\"" : "");
            Process.Start(new ProcessStartInfo(copy, "/uninstall \"/dir=" + here + "\" /wait=" + Process.GetCurrentProcess().Id + more)
                { UseShellExecute = false, WorkingDirectory = folder });
            return 0;
        }
        string hint = new Engine(options).Uninstall();
        if (!options.Silent)
            MessageBox.Show(Engine.T("BeamNG Video Recorder wurde entfernt.", "BeamNG Video Recorder has been removed.")
                + (hint == null ? "" : "\n\n" + hint), Engine.AppName, MessageBoxButtons.OK, MessageBoxIcon.Information);
        return 0;
    }
}

#if SETUP
class Row
{
    public CheckBox Box;
    public Label Title, Text, Status;
}

class ProgressLine : Control
{
    double share;
    public double Share { set { share = value; Invalidate(); } }
    public ProgressLine() { DoubleBuffered = true; }
    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(Color.FromArgb(38, 45, 54));
        using (Brush b = new SolidBrush(SetupForm.Orange))
            e.Graphics.FillRectangle(b, 0, 0, (int)(Width * Math.Min(1, share)), Height);
    }
}

class SetupForm : Form
{
    public static readonly Color Orange = Color.FromArgb(255, 122, 26);
    static readonly Color Back = Color.FromArgb(13, 17, 23), Field = Color.FromArgb(22, 27, 34),
        Grey = Color.FromArgb(155, 165, 176), Green = Color.FromArgb(86, 211, 100), Yellow = Color.FromArgb(227, 179, 65);
    const int W = 700;

    readonly Options options;
    readonly Engine engine;
    readonly float scale;
    readonly Panel choose = new Panel(), work = new Panel();
    readonly Row program, ffmpeg, desktop, startMenu, updates;
    readonly Label system, message, step, result;
    readonly TextBox folder;
    readonly Button change, check, go, close;
    readonly ProgressLine bar = new ProgressLine();
    State programState, ffmpegState;
    bool busy, finished, checkedOnce;

    static string T(string de, string en) { return Engine.T(de, en); }
    int S(int value) { return (int)Math.Round(value * scale); }

    public SetupForm(Options options)
    {
        this.options = options;
        engine = new Engine(options);
        using (Graphics g = CreateGraphics()) scale = g.DpiX / 96f;
        // must also fit on a small screen with large text
        scale = Math.Min(scale, (Screen.PrimaryScreen.WorkingArea.Height - 45) / 630f);
        AutoScaleMode = AutoScaleMode.None;
        Text = Engine.AppName + " " + Build.Label + " – " + T("Installation", "Setup");
        Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location);
        BackColor = Back;
        ForeColor = Color.White;
        Font = MakeFont(9.5f, FontStyle.Regular);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(S(W), S(626));

        PictureBox banner = new PictureBox { Bounds = Box(0, 0, W, 228), SizeMode = PictureBoxSizeMode.Zoom,
            Image = Image.FromStream(Assembly.GetExecutingAssembly().GetManifestResourceStream("banner.png")) };
        Controls.Add(banner);
        choose.Bounds = work.Bounds = Box(0, 232, W, 342);
        work.Visible = false;
        Controls.Add(choose);
        Controls.Add(work);

        MakeLabel(choose, T("Was möchtest du installieren?", "What would you like to install?"), 20, 0, 400, 24, 12, FontStyle.Bold, Color.White);
        program = MakeRow(28, Engine.AppName + " " + Build.Label, T("Programm, Mod für BeamNG und eigenes Python. Wird immer gebraucht.",
            "Program, mod for BeamNG and its own Python. Always needed."));
        program.Box.Checked = true;
        program.Box.Enabled = false;
        ffmpeg = MakeRow(70, "FFmpeg " + Build.FfmpegVersion, string.Format(T("Erzeugt das Video. Kommt von gyan.dev auf GitHub ({0} MB, Lizenz GPL v3).",
            "Creates the video. Comes from gyan.dev on GitHub ({0} MB, GPL v3 license)."), Build.FfmpegZipSize >> 20));
        startMenu = MakeRow(112, T("Eintrag im Startmenü", "Start menu entry"), T("Zum Starten über die Windows-Suche.", "To start it from the Windows search."));
        desktop = MakeRow(154, T("Verknüpfung auf dem Desktop", "Desktop shortcut"), T("Zum Starten per Doppelklick.", "To start it with a double click."));
        updates = MakeRow(196, T("Nach Updates suchen", "Look for updates"), T("Fragt beim Start bei GitHub nach. Installiert wird nur, wenn du zustimmst.",
            "Asks GitHub when the program starts. Nothing is installed without your consent."));

        MakeLabel(choose, T("Ordner", "Folder"), 20, 247, 60, 20, 9.5f, FontStyle.Regular, Grey);
        folder = new TextBox { Bounds = Box(82, 244, 500, 24), Text = engine.Dir, ReadOnly = true, BackColor = Field,
            ForeColor = Color.White, BorderStyle = BorderStyle.FixedSingle, TabStop = false };
        choose.Controls.Add(folder);
        change = MakeButton(choose, T("Ändern", "Change"), 590, 242, 90, 27, false, OnChange);
        system = MakeLabel(choose, "", 20, 276, 660, 20, 9, FontStyle.Regular, Grey);
        message = MakeLabel(choose, "", 20, 298, 660, 40, 9.5f, FontStyle.Regular, Yellow);

        step = MakeLabel(work, "", 20, 40, 660, 26, 12, FontStyle.Bold, Color.White);
        bar.Bounds = Box(20, 76, 660, 14);
        work.Controls.Add(bar);
        result = MakeLabel(work, "", 20, 104, 660, 230, 10, FontStyle.Regular, Grey);

        check = MakeButton(this, T("Erneut prüfen", "Check again"), 20, 580, 130, 34, false, delegate { StartCheck(); });
        close = MakeButton(this, T("Abbrechen", "Cancel"), 390, 580, 110, 34, false, delegate { Close(); });
        go = MakeButton(this, T("Installieren", "Install"), 510, 580, 170, 34, true, OnGo);
        AcceptButton = go;
        ffmpeg.Box.CheckedChanged += delegate { ShowMessage(); };
        Shown += delegate { StartCheck(); };
        FormClosing += OnClosing;
    }

    // ---------------------------------------------------------------- building blocks

    Rectangle Box(int x, int y, int w, int h) { return new Rectangle(S(x), S(y), S(w), S(h)); }

    Font MakeFont(float points, FontStyle style)
    {
        return new Font("Segoe UI", points * 96f / 72f * scale, style, GraphicsUnit.Pixel);
    }

    Label MakeLabel(Control parent, string text, int x, int y, int w, int h, float size, FontStyle style, Color color)
    {
        Label label = new Label { Text = text, Bounds = Box(x, y, w, h), Font = MakeFont(size, style), ForeColor = color, UseMnemonic = false };
        parent.Controls.Add(label);
        return label;
    }

    Button MakeButton(Control parent, string text, int x, int y, int w, int h, bool main, EventHandler click)
    {
        Button button = new Button { Text = text, Bounds = Box(x, y, w, h), FlatStyle = FlatStyle.Flat, ForeColor = main ? Color.Black : Color.White,
            BackColor = main ? Orange : Field, Font = MakeFont(main ? 10.5f : 9.5f, main ? FontStyle.Bold : FontStyle.Regular) };
        button.FlatAppearance.BorderColor = main ? Orange : Color.FromArgb(70, 80, 92);
        button.Click += click;
        parent.Controls.Add(button);
        return button;
    }

    Row MakeRow(int y, string title, string text)
    {
        Row row = new Row();
        row.Box = new CheckBox { Bounds = Box(22, y + 9, 18, 18), AccessibleName = title, UseVisualStyleBackColor = false };
        choose.Controls.Add(row.Box);
        row.Title = MakeLabel(choose, title, 46, y, 460, 20, 10, FontStyle.Bold, Color.White);
        row.Text = MakeLabel(choose, text, 46, y + 20, 470, 18, 8.75f, FontStyle.Regular, Grey);
        row.Status = MakeLabel(choose, "", 516, y + 8, 164, 20, 9, FontStyle.Bold, Grey);
        row.Status.TextAlign = ContentAlignment.MiddleRight;
        EventHandler toggle = delegate { if (row.Box.Enabled) row.Box.Checked = !row.Box.Checked; };
        row.Title.Click += toggle;
        row.Text.Click += toggle;
        return row;
    }

    // Runs work in the background and shows its result afterwards.
    void InBackground(Action action, Action<Exception> then)
    {
        busy = true;
        Thread thread = new Thread(delegate()
        {
            Exception error = null;
            try { action(); }
            catch (Exception e) { error = e; }
            BeginInvoke((Action)delegate { busy = false; then(error); });
        });
        thread.IsBackground = true;
        thread.Start();
    }

    // ---------------------------------------------------------------- first page

    void Enable(bool on)
    {
        go.Enabled = check.Enabled = change.Enabled = on;
        foreach (Row row in new[] { ffmpeg, desktop, startMenu, updates }) row.Box.Enabled = on;
    }

    void StartCheck()
    {
        Enable(false);
        foreach (Row row in new[] { program, ffmpeg }) SetStatus(row, T("wird geprüft ...", "checking ..."), Grey);
        string beamng = null;
        long free = 0;
        InBackground(delegate
        {
            programState = engine.CheckProgram();
            ffmpegState = engine.CheckFfmpeg();
            beamng = Engine.FindBeamNG();
            free = engine.FreeSpace();
        }, delegate(Exception error)
        {
            Enable(true);
            if (error != null) { message.Text = error.Message; return; }
            ShowState(beamng, free);
            if (options.Update) OnGo(null, null);
        });
    }

    static void SetStatus(Row row, string text, Color color) { row.Status.Text = text; row.Status.ForeColor = color; }

    void ShowState(string beamng, long free)
    {
        string old = (engine.InstalledVersion ?? T("alt", "old")).Replace("-beta", " BETA");
        if (programState == State.Missing) SetStatus(program, T("neu", "new"), Yellow);
        else if (programState == State.Old) SetStatus(program, T("Update von ", "update from ") + old, Yellow);
        else if (programState == State.Newer) SetStatus(program, old + T(" installiert", " installed"), Yellow);
        else if (programState == State.Damaged) SetStatus(program, T("beschädigt", "damaged"), Yellow);
        else SetStatus(program, "✓ " + T("geprüft", "checked"), Green);
        if (ffmpegState == State.Missing) SetStatus(ffmpeg, T("fehlt", "missing"), Yellow);
        else if (ffmpegState == State.Old) SetStatus(ffmpeg, T("andere Version", "other version"), Yellow);
        else SetStatus(ffmpeg, "✓ " + T("geprüft", "checked"), Green);
        bool hasDesktop = File.Exists(engine.DesktopLink), hasStart = File.Exists(engine.StartMenuLink);
        SetStatus(desktop, hasDesktop ? "✓ " + T("vorhanden", "present") : "", Green);
        SetStatus(startMenu, hasStart ? "✓ " + T("vorhanden", "present") : "", Green);
        if (!checkedOnce)
        {
            // suggestion: what is missing for a new installation, what is there for an existing one
            bool fresh = programState == State.Missing;
            ffmpeg.Box.Checked = true;
            desktop.Box.Checked = fresh || hasDesktop;
            startMenu.Box.Checked = fresh || hasStart;
            updates.Box.Checked = fresh || engine.UpdatesWanted;
            checkedOnce = true;
        }
        go.Text = programState == State.Missing ? T("Installieren", "Install") : programState == State.Old ? T("Aktualisieren", "Update")
            : T("Reparieren", "Repair");
        system.Text = string.Join("     ", new[] {
            beamng != null ? "✓ " + T("BeamNG.drive gefunden", "BeamNG.drive found") : "✗ " + T("BeamNG.drive nicht gefunden", "BeamNG.drive not found"),
            Engine.HasNvidiaEncoder() ? "✓ " + T("NVIDIA-Encoder vorhanden", "NVIDIA encoder available") : "– " + T("kein NVIDIA-Encoder, Prozessor wird genutzt", "no NVIDIA encoder, processor is used"),
            free < 0 ? "" : string.Format(T("{0} GB frei", "{0} GB free"), free >> 30) });
        noGame = beamng == null;
        ShowMessage();
    }

    bool noGame;

    void ShowMessage()
    {
        if (!checkedOnce) return;
        if (!ffmpeg.Box.Checked && ffmpegState == State.Missing)
            message.Text = T("Ohne FFmpeg kann das Programm keine Videos erzeugen.", "Without FFmpeg the program cannot create videos.");
        else if (noGame)
            message.Text = T("Du kannst trotzdem installieren. Starte BeamNG einmal, bevor du das Programm benutzt.",
                             "You can install anyway. Start BeamNG once before you use the program.");
        else message.Text = "";
    }

    void OnChange(object sender, EventArgs e)
    {
        using (FolderBrowserDialog dialog = new FolderBrowserDialog { SelectedPath = engine.Dir,
            Description = T("Wohin soll der Video Recorder installiert werden?", "Where should the video recorder be installed?") })
        {
            if (dialog.ShowDialog(this) != DialogResult.OK) return;
            try { engine.Dir = Engine.OwnFolder(dialog.SelectedPath); }
            catch (Exception error) { message.Text = error.Message; return; }
        }
        folder.Text = engine.Dir;
        checkedOnce = false;
        StartCheck();
    }

    // ---------------------------------------------------------------- second page

    void OnGo(object sender, EventArgs e)
    {
        if (busy) return;
        if (finished) { engine.StartProgram(); Close(); return; }
        if (programState == State.Newer && MessageBox.Show(this, T("Es ist schon eine neuere Version installiert. Wirklich die ältere installieren?",
                "A newer version is already installed. Really install the older one?"), Text, MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes)
            return;
        Selection wanted = new Selection { Ffmpeg = ffmpeg.Box.Checked, Desktop = desktop.Box.Checked,
            StartMenu = startMenu.Box.Checked, Updates = updates.Box.Checked };
        choose.Visible = check.Visible = false;
        work.Visible = true;
        go.Enabled = false;
        result.Text = "";
        engine.Cancelled = false;
        engine.Report = delegate(string text, double share)
        {
            BeginInvoke((Action)delegate { step.Text = text; bar.Share = share; });
        };
        InBackground(delegate { engine.Install(wanted); }, delegate(Exception error)
        {
            go.Enabled = true;
            close.Enabled = true;
            if (error != null)
            {
                step.Text = error is OperationCanceledException ? T("Abgebrochen", "Cancelled") : T("Das hat nicht geklappt", "That did not work");
                result.Text = error is OperationCanceledException ? T("Es wurde nichts verändert.", "Nothing has been changed.") : error.Message;
                go.Text = T("Noch einmal", "Try again");
                options.Update = false;
                choose.Visible = false;
                return;
            }
            finished = true;
            if (options.Update) { engine.StartProgram(); Close(); return; }
            step.Text = T("Fertig, alles geprüft", "Done, everything checked");
            result.Text = "✓ " + Engine.AppName + " " + Build.Label + "\n"
                + (wanted.Ffmpeg ? "✓ FFmpeg " + Build.FfmpegVersion : "✗ " + T("FFmpeg fehlt, Aufnahmen gehen noch nicht", "FFmpeg is missing, recordings do not work yet")) + "\n\n"
                + T("So geht es weiter:\n1. Das Programm starten, danach BeamNG. Die Mod installiert sich von selbst.\n2. Im Spiel ein Replay öffnen und die Kamera wählen.\n3. „Aufnahme starten“ drücken.",
                    "Next steps:\n1. Start the program, then BeamNG. The mod installs itself.\n2. Open a replay in the game and choose the camera.\n3. Press \"Aufnahme starten\" (start recording).");
            go.Text = T("Programm starten", "Start program");
            close.Text = T("Schließen", "Close");
        });
    }

    void OnClosing(object sender, FormClosingEventArgs e)
    {
        if (!busy || !work.Visible) return;
        e.Cancel = true;        // the running step ends first, then nothing is left half done
        engine.Cancelled = true;
        close.Enabled = false;
    }
}
#endif
