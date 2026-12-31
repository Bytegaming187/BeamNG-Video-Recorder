// Everything the installer does, without any window. C# 5, because csc.exe of Windows knows no more.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Microsoft.Win32;

enum State { Missing, Old, Damaged, Newer, Ok }

class SetupError : Exception { public SetupError(string text) : base(text) { } }

class Options
{
    public string Dir, Links, Packages;
    public bool Update, Silent, Uninstall, NoRegister;
    public int Wait;

    public Options(string[] args)
    {
        foreach (string arg in args)
        {
            int i = arg.IndexOf('=');
            string name = (i < 0 ? arg : arg.Substring(0, i)).ToLowerInvariant();
            string value = i < 0 ? "" : arg.Substring(i + 1).Trim('"');
            if (name == "/dir") Dir = value;
            else if (name == "/update") Update = true;
            else if (name == "/silent") Silent = true;
            else if (name == "/uninstall") Uninstall = true;
            else if (name == "/wait") int.TryParse(value, out Wait);
            else if (name == "/packages") Packages = value;         // e.g. ffmpeg,desktop,startmenu,updates
            else if (name == "/links") Links = value;               // for tests: folder for the shortcuts
            else if (name == "/noregister") NoRegister = true;      // for tests: no entry in Windows
        }
    }
}

class Selection { public bool Ffmpeg, Desktop, StartMenu, Updates; }

class Engine
{
    public const string AppName = "BeamNG Video Recorder";
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\BeamNGVideoRecorder";
    // written by the program itself, removed together with it
    static readonly string[] Settings = { "einstellungen.json", "warteschlange.json", "leistung.json", "updates.json", "fehler.txt" };

    public string Dir;
    public Action<string, double> Report = delegate { };
    public volatile bool Cancelled;
    readonly Options options;

    public Engine(Options options)
    {
        this.options = options;
        Dir = string.IsNullOrEmpty(options.Dir) ? InstalledDir() ?? DefaultDir() : Path.GetFullPath(options.Dir);
    }

    public static bool German { get { return CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "de"; } }
    public static string T(string de, string en) { return German ? de : en; }

    static string DefaultDir()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", AppName);
    }

    static string InstalledDir()
    {
        using (RegistryKey key = Registry.CurrentUser.OpenSubKey(UninstallKey))
        {
            string dir = key == null ? null : key.GetValue("InstallLocation") as string;
            return !string.IsNullOrEmpty(dir) && Directory.Exists(dir) ? dir : null;
        }
    }

    // A folder with other things in it gets a folder of our own inside.
    public static string OwnFolder(string dir)
    {
        dir = Path.GetFullPath(dir);
        bool foreign = Directory.Exists(dir) && Directory.EnumerateFileSystemEntries(dir).Any()
            && !File.Exists(Path.Combine(dir, "programm", "recorder.py"));
        return foreign || Path.GetPathRoot(dir) == dir ? Path.Combine(dir, AppName) : dir;
    }

    string At(string relative) { return Path.Combine(Dir, relative.Replace('/', '\\')); }

    // ---------------------------------------------------------------- checks

    public static string Hash(string path)
    {
        using (SHA256 sha = SHA256.Create())
        using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            return BitConverter.ToString(sha.ComputeHash(f)).Replace("-", "").ToLowerInvariant();
    }

    static Stream Resource(string name) { return Assembly.GetExecutingAssembly().GetManifestResourceStream(name); }

    static List<KeyValuePair<string, string>> ParseManifest(string text)
    {
        return text.Split('\n').Select(l => l.Trim('\r')).Where(l => l.Length > 66)
            .Select(l => new KeyValuePair<string, string>(l.Substring(66), l.Substring(0, 64))).ToList();
    }

    static List<KeyValuePair<string, string>> manifest;
    static List<KeyValuePair<string, string>> Manifest
    {
        get
        {
            if (manifest == null)
                using (StreamReader r = new StreamReader(Resource("manifest.txt"), Encoding.UTF8))
                    manifest = ParseManifest(r.ReadToEnd());
            return manifest;
        }
    }

    // The first file that is missing or different, null if everything is as it should be.
    string FirstWrong(string folder)
    {
        foreach (KeyValuePair<string, string> entry in Manifest)
        {
            string path = Path.Combine(folder, entry.Key.Replace('/', '\\'));
            if (!File.Exists(path) || Hash(path) != entry.Value) return entry.Key;
        }
        return null;
    }

    public string InstalledVersion
    {
        get { return File.Exists(At("version.txt")) ? File.ReadAllText(At("version.txt")).Trim() : null; }
    }

    // Same rules as parse_version in updater.py: 0.01-beta < 0.01 < 0.02 < 0.1 < 1.0. Unknown versions count as old.
    public static long Number(string version)
    {
        Match m = Regex.Match(version ?? "", @"^(\d{1,4})\.(\d{1,2})(?:\.(\d{1,4}))?(-beta)?$");
        if (!m.Success) return -1;
        long patch = m.Groups[3].Success ? long.Parse(m.Groups[3].Value) : 0;
        return ((long.Parse(m.Groups[1].Value) * 100 + int.Parse(m.Groups[2].Value.PadRight(2, '0'))) * 10000 + patch) * 2
            + (m.Groups[4].Success ? 0 : 1);
    }

    public State CheckProgram()
    {
        if (!File.Exists(At("programm/recorder.py"))) return State.Missing;
        int order = Number(InstalledVersion).CompareTo(Number(Build.Version));
        if (order != 0) return order < 0 ? State.Old : State.Newer;
        return FirstWrong(Dir) == null ? State.Ok : State.Damaged;
    }

    public State CheckFfmpeg()
    {
        if (!File.Exists(At("ffmpeg.exe"))) return State.Missing;
        return Hash(At("ffmpeg.exe")) == Build.FfmpegExeSha ? State.Ok : State.Old;
    }

    public string DesktopLink { get { return Link(Environment.SpecialFolder.DesktopDirectory, "desktop"); } }
    public string StartMenuLink { get { return Link(Environment.SpecialFolder.Programs, "startmenu"); } }

    string Link(Environment.SpecialFolder place, string name)
    {
        string folder = options.Links == null ? Environment.GetFolderPath(place) : Path.Combine(options.Links, name);
        return Path.Combine(folder, AppName + ".lnk");
    }

    public bool UpdatesWanted
    {
        get { return !File.Exists(At("updates.json")) || !File.ReadAllText(At("updates.json")).Replace(" ", "").Contains("\"check\":false"); }
    }

    // The newest folder with a beamng.log, the same way the program looks for it.
    public static string FindBeamNG()
    {
        List<string> roots = new List<string>();
        string local = Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? "";
        roots.Add(Path.Combine(local, "BeamNG", "BeamNG.drive"));
        roots.Add(Path.Combine(local, "BeamNG.drive"));
        using (RegistryKey key = Registry.CurrentUser.OpenSubKey(@"Software\BeamNG\BeamNG.drive"))
        {
            string own = key == null ? null : key.GetValue("userpath_override") as string;
            if (!string.IsNullOrEmpty(own)) roots.Insert(0, own);
        }
        try
        {
            return roots.Where(Directory.Exists).SelectMany(r => new[] { r }.Concat(Directory.GetDirectories(r)))
                .Where(d => File.Exists(Path.Combine(d, "beamng.log")))
                .OrderByDescending(d => File.GetLastWriteTimeUtc(Path.Combine(d, "beamng.log"))).FirstOrDefault();
        }
        catch (IOException) { return null; }
        catch (UnauthorizedAccessException) { return null; }
    }

    public static bool HasNvidiaEncoder()
    {
        return File.Exists(Path.Combine(Environment.SystemDirectory, "nvEncodeAPI64.dll"));
    }

    public long FreeSpace()
    {
        try { return new DriveInfo(Path.GetPathRoot(Path.GetFullPath(Dir))).AvailableFreeSpace; }
        catch (ArgumentException) { return -1; }    // a network folder
        catch (IOException) { return -1; }
    }

    public static bool ProgramRunning()
    {
        Mutex mutex;
        if (!Mutex.TryOpenExisting("BeamNGVideoRekorder", out mutex)) return false;
        mutex.Dispose();
        return true;
    }

    // ---------------------------------------------------------------- installation

    public void WaitForProgram()
    {
        if (options.Wait > 0)
            try { using (Process p = Process.GetProcessById(options.Wait)) p.WaitForExit(30000); }
            catch (ArgumentException) { }   // has already ended
            catch (InvalidOperationException) { }
        for (int i = 0; i < 20 && ProgramRunning(); i++) Thread.Sleep(500);
        if (ProgramRunning())
            throw new SetupError(T("Der Video Recorder läuft noch. Bitte das Programm schließen und noch einmal versuchen.",
                                   "The video recorder is still running. Please close it and try again."));
    }

    void CheckCancelled()
    {
        if (Cancelled) throw new OperationCanceledException();
    }

    public void Install(Selection wanted)
    {
        Report(T("Warte auf das Programm ...", "Waiting for the program ..."), 0);
        WaitForProgram();
        Directory.CreateDirectory(Dir);
        bool ffmpeg = wanted.Ffmpeg && CheckFfmpeg() != State.Ok;
        long needed = 150L << 20;
        if (ffmpeg) needed += Build.FfmpegZipSize + (150L << 20);
        long free = FreeSpace();
        if (free >= 0 && free < needed)
            throw new SetupError(string.Format(T("Zu wenig Platz: {0} MB werden gebraucht, {1} MB sind frei.",
                "Not enough space: {0} MB needed, {1} MB free."), needed >> 20, free >> 20));
        // the download first: if it fails, the installed version is still untouched
        if (ffmpeg) InstallFfmpeg();
        CheckCancelled();
        InstallProgram();
        Report(T("Verknüpfungen werden eingerichtet ...", "Creating shortcuts ..."), 0.92);
        SetLink(DesktopLink, wanted.Desktop);
        SetLink(StartMenuLink, wanted.StartMenu);
        if (wanted.Updates != UpdatesWanted || !File.Exists(At("updates.json")))
            File.WriteAllText(At("updates.json"), "{\"check\": " + (wanted.Updates ? "true" : "false") + ", \"skip\": \"\"}");
        if (!options.NoRegister) Register();
        Report(T("Installation wird geprüft ...", "Checking the installation ..."), 0.95);
        Verify(wanted);
        Report(T("Fertig", "Done"), 1);
    }

    void InstallProgram()
    {
        string fresh = At(".neu"), old = At(".alt");
        DeleteFolder(fresh);
        DeleteFolder(old);
        Report(T("Programm wird entpackt ...", "Extracting the program ..."), 0.8);
        using (ZipArchive zip = new ZipArchive(Resource("payload.zip")))
            zip.ExtractToDirectory(fresh);
        string wrong = FirstWrong(fresh);
        if (wrong != null)
            throw new SetupError(T("Der Installer ist beschädigt. Bitte neu herunterladen. Datei: ",
                                   "The installer is damaged. Please download it again. File: ") + wrong);
        CheckCancelled();
        // exchange everything, and take it back if one part fails
        Directory.CreateDirectory(old);
        List<string> moved = new List<string>(), placed = new List<string>();
        try
        {
            foreach (string source in Directory.GetFileSystemEntries(fresh))
            {
                string name = Path.GetFileName(source);
                if (Exists(At(name))) { Move(At(name), Path.Combine(old, name)); moved.Add(name); }
                Move(source, At(name));
                placed.Add(name);
            }
        }
        catch (Exception e)
        {
            foreach (string name in placed) Move(At(name), Path.Combine(fresh, name));
            foreach (string name in moved) Move(Path.Combine(old, name), At(name));
            throw new SetupError(T("Die Dateien ließen sich nicht austauschen, die alte Version ist noch da. ",
                                   "The files could not be replaced, the old version is still there. ") + e.Message);
        }
        DeleteFolder(fresh);
        DeleteFolder(old);
    }

    // File.Delete accepts a missing file, but not a missing folder.
    static void Remove(string path) { if (File.Exists(path)) File.Delete(path); }

    static bool Exists(string path) { return File.Exists(path) || Directory.Exists(path); }

    // Virus scanners keep new files open for a moment.
    static void Move(string from, string to)
    {
        for (int i = 0; ; i++)
            try
            {
                if (Directory.Exists(from)) Directory.Move(from, to); else File.Move(from, to);
                return;
            }
            catch (Exception e)
            {
                if (i >= 10 || !(e is IOException || e is UnauthorizedAccessException)) throw;
                Thread.Sleep(300);
            }
    }

    static void DeleteFolder(string path)
    {
        for (int i = 0; Directory.Exists(path); i++)
            try { Directory.Delete(path, true); }
            catch (Exception e)
            {
                if (i >= 10 || !(e is IOException || e is UnauthorizedAccessException)) throw;
                Thread.Sleep(300);
            }
    }

    void InstallFfmpeg()
    {
        string beside = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "ffmpeg.exe");
        string part = At("ffmpeg.part"), exe = At("ffmpeg.neu");
        try
        {
            // the right file next to the installer saves the download
            if (File.Exists(beside) && Hash(beside) == Build.FfmpegExeSha) File.Copy(beside, exe, true);
            else
            {
                Download(Build.FfmpegUrl, part, Build.FfmpegZipSize);
                Report(T("FFmpeg wird geprüft ...", "Checking FFmpeg ..."), 0.72);
                if (Hash(part) != Build.FfmpegZipSha)
                    throw new SetupError(T("Der Download von FFmpeg ist beschädigt. Bitte noch einmal versuchen.",
                                           "The download of FFmpeg is damaged. Please try again."));
                Report(T("FFmpeg wird entpackt ...", "Extracting FFmpeg ..."), 0.75);
                using (ZipArchive zip = ZipFile.OpenRead(part))
                {
                    zip.Entries.First(e => e.FullName.EndsWith("/bin/ffmpeg.exe")).ExtractToFile(exe, true);
                    ZipArchiveEntry licence = zip.Entries.FirstOrDefault(e => e.Name == "LICENSE");
                    if (licence != null) licence.ExtractToFile(At("ffmpeg-LICENSE.txt"), true);
                }
                if (Hash(exe) != Build.FfmpegExeSha)
                    throw new SetupError(T("FFmpeg ist nicht die erwartete Datei.", "FFmpeg is not the expected file."));
            }
            CheckCancelled();
            File.Delete(At("ffmpeg.exe"));
            Move(exe, At("ffmpeg.exe"));
        }
        finally
        {
            File.Delete(part);
            File.Delete(exe);
        }
    }

    void Download(string url, string target, long size)
    {
        ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072;    // TLS 1.2
        try
        {
            HttpWebRequest request = (HttpWebRequest)WebRequest.Create(url);
            request.UserAgent = "BeamNG-Video-Recorder-Setup";
            request.Timeout = request.ReadWriteTimeout = 30000;
            using (WebResponse response = request.GetResponse())
            using (Stream source = response.GetResponseStream())
            using (FileStream file = File.Create(target))
            {
                byte[] buffer = new byte[1 << 16];
                long done = 0, shown = -1;
                for (int n; (n = source.Read(buffer, 0, buffer.Length)) > 0;)
                {
                    CheckCancelled();
                    file.Write(buffer, 0, n);
                    done += n;
                    if (done > size) break;     // not our file, the checksum will say so
                    if (done >> 20 == shown) continue;
                    shown = done >> 20;
                    Report(string.Format(T("FFmpeg wird heruntergeladen: {0} von {1} MB", "Downloading FFmpeg: {0} of {1} MB"),
                                         shown, size >> 20), 0.7 * done / size);
                }
            }
        }
        catch (Exception e)
        {
            if (!(e is WebException || e is IOException)) throw;
            throw new SetupError(T("FFmpeg konnte nicht heruntergeladen werden. Besteht eine Internetverbindung? ",
                                   "FFmpeg could not be downloaded. Is there an internet connection? ") + e.Message);
        }
    }

    void SetLink(string path, bool wanted)
    {
        if (!wanted) { Remove(path); return; }
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link = shell.CreateShortcut(path);
        link.TargetPath = At("python/pythonw.exe");
        link.Arguments = "-I \"" + At("programm/start.pyw") + "\"";
        link.WorkingDirectory = Dir;
        link.IconLocation = At("app.ico");
        link.Description = T("Rendert BeamNG-Replays als Video", "Renders BeamNG replays as video");
        link.Save();
    }

    void Register()
    {
        using (RegistryKey key = Registry.CurrentUser.CreateSubKey(UninstallKey))
        {
            string exe = "\"" + At("Uninstall.exe") + "\" /uninstall";
            key.SetValue("DisplayName", AppName);
            key.SetValue("DisplayVersion", Build.Label);
            key.SetValue("DisplayIcon", At("app.ico"));
            key.SetValue("Publisher", "Bytegaming187");
            key.SetValue("URLInfoAbout", "https://github.com/Bytegaming187/BeamNG-Video-Recorder");
            key.SetValue("InstallLocation", Dir);
            key.SetValue("UninstallString", exe);
            key.SetValue("QuietUninstallString", exe + " /silent");
            key.SetValue("EstimatedSize", (int)(Size() >> 10), RegistryValueKind.DWord);
            key.SetValue("NoModify", 1, RegistryValueKind.DWord);
            key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
        }
    }

    long Size()
    {
        IEnumerable<string> files = Manifest.Select(m => At(m.Key)).Concat(new[] { At("ffmpeg.exe") });
        return files.Where(File.Exists).Sum(f => new FileInfo(f).Length);
    }

    // Compares all files again and starts both programs once.
    void Verify(Selection wanted)
    {
        string wrong = FirstWrong(Dir);
        if (wrong != null)
            throw new SetupError(T("Diese Datei stimmt nach der Installation nicht: ", "This file is wrong after the installation: ") + wrong);
        if (!Runs(At("python/python.exe"), "-I -B -c \"import sys, tkinter; sys.path.insert(0, sys.argv[1]); import videorekorder\" \"" + At("programm") + "\""))
            throw new SetupError(T("Das Programm startet nicht. Blockiert ein Virenscanner den Ordner?",
                                   "The program does not start. Does a virus scanner block the folder?"));
        if (wanted.Ffmpeg && (CheckFfmpeg() != State.Ok || !Runs(At("ffmpeg.exe"), "-version")))
            throw new SetupError(T("FFmpeg startet nicht. Blockiert ein Virenscanner den Ordner?",
                                   "FFmpeg does not start. Does a virus scanner block the folder?"));
    }

    static bool Runs(string exe, string arguments)
    {
        ProcessStartInfo info = new ProcessStartInfo(exe, arguments) { UseShellExecute = false, CreateNoWindow = true };
        try
        {
            using (Process p = Process.Start(info))
            {
                if (p.WaitForExit(60000)) return p.ExitCode == 0;
                p.Kill();
                return false;
            }
        }
        catch (System.ComponentModel.Win32Exception) { return false; }
    }

    public void StartProgram()
    {
        Process.Start(new ProcessStartInfo(At("python/pythonw.exe"), "-I \"" + At("programm/start.pyw") + "\"")
            { UseShellExecute = false, WorkingDirectory = Dir });
    }

    // ---------------------------------------------------------------- removal

    // Removes only what the installer and the program have written. Videos and reports stay.
    // Returns a hint for the user or null.
    public string Uninstall()
    {
        WaitForProgram();
        if (!File.Exists(At("programm/recorder.py")) || !File.Exists(At("manifest.txt")))
            throw new SetupError(T("In diesem Ordner ist der Video Recorder nicht installiert: ",
                                   "The video recorder is not installed in this folder: ") + Dir);
        string hint = null, user = FindBeamNG();
        if (user != null)
        {
            string mod = Path.Combine(user, "mods", "videoRekorder.zip");
            try
            {
                // the mod has to stay while it still must restore the graphics settings
                if (File.Exists(Path.Combine(user, "videoRekorder", "restore.txt")))
                    hint = T("Die Mod bleibt noch in BeamNG, weil sie beim nächsten Spielstart deine Grafikeinstellungen zurücksetzt. Danach kannst du diese Datei löschen: ",
                             "The mod stays in BeamNG for now, because it restores your graphics settings at the next start of the game. Afterwards you can delete this file: ") + mod;
                else Remove(mod);
            }
            catch (Exception e)
            {
                if (!(e is IOException || e is UnauthorizedAccessException)) throw;
                hint = T("BeamNG benutzt die Mod gerade. Bitte diese Datei später löschen: ",
                         "BeamNG is using the mod. Please delete this file later: ") + mod;
            }
        }
        Remove(DesktopLink);
        Remove(StartMenuLink);
        List<KeyValuePair<string, string>> installed = ParseManifest(File.ReadAllText(At("manifest.txt")));
        // these two folders belong to the program alone
        DeleteFolder(At("python"));
        DeleteFolder(At("programm"));
        foreach (string name in installed.Select(m => m.Key).Where(n => !n.Contains("/"))
                 .Concat(Settings).Concat(new[] { "ffmpeg.exe", "ffmpeg-LICENSE.txt", "manifest.txt" }))
            for (int i = 0; File.Exists(At(name)); i++)
                try { File.Delete(At(name)); }
                catch (UnauthorizedAccessException) { if (i >= 20) throw; Thread.Sleep(300); }   // Uninstall.exe just ended
        if (Directory.Exists(Dir) && !Directory.EnumerateFileSystemEntries(Dir).Any()) Directory.Delete(Dir);
        if (!options.NoRegister && InstalledDirIs(Dir)) Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
        return hint;
    }

    static bool InstalledDirIs(string dir)
    {
        using (RegistryKey key = Registry.CurrentUser.OpenSubKey(UninstallKey))
            return key != null && string.Equals(key.GetValue("InstallLocation") as string, dir, StringComparison.OrdinalIgnoreCase);
    }
}
