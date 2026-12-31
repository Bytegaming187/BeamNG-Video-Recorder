# Runs on the test PC next to BeamNG. ASCII only: Windows PowerShell 5.1 misreads UTF-8 without BOM.
# Installs the diagnostic mod, follows its report and collects the results.
param(
    [string]$UserFolder,
    [string]$ProcessName = 'BeamNG.drive*',
    [int]$HintSeconds = 40,
    [int]$TimeoutMinutes = 45
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

function Find-UserFolder {
    $roots = @("$env:LOCALAPPDATA\BeamNG\BeamNG.drive", "$env:LOCALAPPDATA\BeamNG.drive")
    $reg = Get-ItemProperty 'HKCU:\Software\BeamNG\BeamNG.drive' -ErrorAction SilentlyContinue
    if ($reg -and $reg.PSObject.Properties['userpath_override'] -and $reg.userpath_override) {
        $roots = @($reg.userpath_override) + $roots
    }
    $found = foreach ($root in $roots) {
        if (Test-Path -LiteralPath $root) {
            foreach ($dir in @(Get-Item -LiteralPath $root) + @(Get-ChildItem -LiteralPath $root -Directory)) {
                $logFile = Join-Path $dir.FullName 'beamng.log'
                if (Test-Path -LiteralPath $logFile) {
                    [pscustomobject]@{ Path = $dir.FullName; Time = (Get-Item -LiteralPath $logFile).LastWriteTime }
                }
            }
        }
    }
    $best = $found | Sort-Object Time -Descending | Select-Object -First 1
    if ($best) { return $best.Path }
}

function Get-Game { @(Get-Process -Name $ProcessName -ErrorAction SilentlyContinue) }

# The game may still hold these files open, so allow shared access.
function Read-Shared([string]$Path) {
    try {
        $stream = [IO.File]::Open($Path, 'Open', 'Read', 'ReadWrite, Delete')
        try { return (New-Object IO.StreamReader($stream)).ReadToEnd() } finally { $stream.Dispose() }
    }
    catch { return '' }
}

function Install-Mod([string]$Folder) {
    $source = Join-Path $here 'videoRekorderDiag.zip'
    $mods = Join-Path $Folder 'mods'
    $target = Join-Path $mods 'videoRekorderDiag.zip'
    New-Item -ItemType Directory -Force -Path $mods | Out-Null
    if ((Test-Path -LiteralPath $target) -and
        (Get-FileHash -LiteralPath $target).Hash -eq (Get-FileHash -LiteralPath $source).Hash) { return }
    try { Copy-Item -LiteralPath $source -Destination $target -Force }
    catch { throw 'Eine aeltere Diagnose-Mod ist gerade geladen. Bitte BeamNG beenden und dieses Programm neu starten.' }
}

function Save-Results([string]$Folder) {
    $target = Join-Path $here ('ergebnisse\' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    $info = @("UserFolder: $Folder")
    $info += Get-CimInstance Win32_VideoController | ForEach-Object { "GPU: $($_.Name) driver $($_.DriverVersion)" }
    $info += "CPU: $((Get-CimInstance Win32_Processor | Select-Object -First 1).Name)"
    $info += "RAM GB: $([math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB))"
    $info += "OS: $((Get-CimInstance Win32_OperatingSystem).Caption)"
    $info += Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Free } | ForEach-Object { "Free $($_.Name): $([math]::Round($_.Free / 1GB)) GB" }
    $info | Out-File -LiteralPath (Join-Path $target 'pc.txt') -Encoding utf8
    foreach ($file in Get-ChildItem -LiteralPath $Folder -Filter 'beamng*.log' -File) {
        Read-Shared $file.FullName | Out-File -LiteralPath (Join-Path $target $file.Name) -Encoding utf8
    }
    $source = Join-Path $Folder 'videoRekorderDiag'
    if (Test-Path -LiteralPath $source) { Copy-Item -LiteralPath $source -Destination $target -Recurse }
    return $target
}

try {
    Write-Host '=== BeamNG Video Rekorder - Diagnose ===' -ForegroundColor Cyan
    $begin = Get-Date
    if (-not (Get-Game)) { Write-Host 'BeamNG laeuft noch nicht. Bitte BeamNG starten, ich warte ...' }
    while (-not (Get-Game)) {
        if (((Get-Date) - $begin).TotalMinutes -gt $TimeoutMinutes) { throw 'BeamNG wurde nicht gestartet.' }
        Start-Sleep -Milliseconds 500
    }
    # Only reports written by the current game session count.
    $since = (Get-Game | ForEach-Object { try { $_.StartTime } catch { $begin } } | Sort-Object | Select-Object -First 1)

    if (-not $UserFolder) { $UserFolder = Find-UserFolder }
    if (-not $UserFolder) {
        Write-Host 'Der BeamNG-Benutzerordner wurde nicht gefunden.'
        Write-Host 'Du findest ihn im BeamNG-Launcher unter "Manage User Folder".'
        $UserFolder = (Read-Host 'Pfad hier einfuegen').Trim('"', ' ')
    }
    if (-not (Test-Path -LiteralPath $UserFolder)) { throw "Ordner nicht gefunden: $UserFolder" }
    Write-Host "BeamNG-Benutzerordner: $UserFolder"
    Install-Mod $UserFolder
    Write-Host 'Mod installiert. Warte, bis BeamNG sie laedt ...'

    $installed = Get-Date
    $stage = 'load'
    $hinted = $false
    $outcome = 'timeout'
    while (((Get-Date) - $begin).TotalMinutes -le $TimeoutMinutes) {
        # Check the process before the report, so a last report line is never missed.
        $running = [bool](Get-Game)
        $report = Get-ChildItem -Path (Join-Path $UserFolder 'videoRekorderDiag\*\report.txt') -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -ge $since } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        $text = if ($report) { Read-Shared $report.FullName } else { '' }

        if ($text -match 'TEST FINISHED') { $outcome = 'finished'; break }
        if ($text -match 'TEST FAILED: (.*)') { $outcome = "failed: $($Matches[1].Trim())"; break }
        if ($text -match 'REPLAY state') {
            if ($stage -ne 'test') { Write-Host 'Test laeuft. Bitte Maus und Tastatur in Ruhe lassen.' -ForegroundColor Yellow }
            $stage = 'test'
            if (-not $running) { $outcome = 'crashed'; break }
        }
        elseif ($text -match 'DIAG version' -and $stage -eq 'load') {
            Write-Host 'Mod ist aktiv. Jetzt im Spiel ein Replay (ca. 20 Sekunden) abspielen.' -ForegroundColor Green
            $stage = 'ready'
        }
        elseif ($stage -eq 'load' -and -not $hinted -and ((Get-Date) - $installed).TotalSeconds -ge $HintSeconds) {
            Write-Host 'BeamNG hat die Mod noch nicht geladen.' -ForegroundColor Yellow
            Write-Host 'Bitte in der Mod-Verwaltung "videoRekorderDiag" aktivieren oder BeamNG einmal neu starten.'
            Write-Host 'Dieses Fenster offen lassen, ich warte weiter.'
            $hinted = $true
        }
        Start-Sleep -Milliseconds 500
    }

    if ($outcome -eq 'finished') { Start-Sleep -Seconds 1 }
    $target = Save-Results $UserFolder
    switch -Wildcard ($outcome) {
        'finished' { Write-Host 'FERTIG. Der Test ist komplett durchgelaufen.' -ForegroundColor Green }
        'failed*' { Write-Host "Der Test wurde abgebrochen ($outcome)." -ForegroundColor Yellow }
        'crashed' { Write-Host 'BeamNG wurde waehrend des Tests beendet. Bitte alles noch einmal starten, die Problemstelle wird dann uebersprungen.' -ForegroundColor Yellow }
        'timeout' { Write-Host 'Zeit abgelaufen. Der Test wurde nicht fertig.' -ForegroundColor Yellow }
    }
    Write-Host "Ergebnisse: $target"
}
catch {
    Write-Host "FEHLER: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
