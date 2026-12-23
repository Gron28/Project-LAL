<#
Sky on this Windows computer, thinking on the Linux one.
  .\sky.ps1 -Server gron@main-pc      the first time; remembered afterwards
  .\sky.ps1 "Open Notepad and write a shopping list"
  .\sky.ps1                           opens the small panel: one click on the microphone, then just talk
  .\sky.ps1 -Shortcut                 once: puts a Sky shortcut on the desktop
  .\sky.ps1 -Text                     asks for tasks in this window instead; type v to speak one
  .\sky.ps1 -Check                    tests this computer without the Linux one
Escape or Ctrl+C stops Sky. Files are shared only through the folder LAL-Sky in your user folder.
#>
param([Parameter(Position = 0)][string]$Task = "", [string]$Server = "", [string]$Sky = "Desktop/LAL-v2/lal2", [switch]$Online,
      [ValidateSet("en", "es")][string]$Language = "en", [switch]$Check, [switch]$Text, [switch]$Shortcut)
$ErrorActionPreference = "Stop"
if ($PSVersionTable.PSVersion.Major -ge 6) { throw "Start sky.cmd instead: it uses the PowerShell that comes with Windows." }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$settings = Join-Path $env:LOCALAPPDATA "LAL-Sky\server.txt"
if ($Server) { New-Item -ItemType Directory -Force (Split-Path $settings) | Out-Null; Set-Content $settings $Server }
elseif (Test-Path $settings) { $Server = (Get-Content $settings -First 1).Trim() }
elseif (-not $Check) { throw "Say once which computer does the thinking: .\sky.ps1 -Server NAME@COMPUTER" }
if ($Server -and $Server -notmatch '^[\w.-]+@[\w.-]+$') { throw "The server must look like name@computer" }

$name = $env:COMPUTERNAME -replace '[^\w-]', '-'
if ($Shortcut) {
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Sky.lnk"))
    $link.TargetPath = Join-Path $here "sky.cmd"; $link.WorkingDirectory = $here
    $link.Description = "Speak or type a task for Sky"; $link.Save()
    "Done. Open Sky with the new shortcut on your desktop."
    exit
}

Add-Type -Path (Join-Path $here "sky.cs"), (Join-Path $here "desk.cs"), (Join-Path $here "ear.cs"), (Join-Path $here "widget.cs") -ReferencedAssemblies System.Drawing, System.Windows.Forms, UIAutomationClient, UIAutomationTypes, WindowsBase -IgnoreWarnings
$shared = New-Object LalSky.Shared (Join-Path $env:USERPROFILE "LAL-Sky")
$programs = (Get-StartApps | ForEach-Object { "$($_.Name)`t$($_.AppID)" }) -join "`n"
$programs += "`n" + [LalSky.Elsewhere]::List($programs)
$desk = New-Object LalSky.Desk $shared, $programs

if ($Check) {
    $empty = New-Object LalSky.Map
    "Programs found: $($desk.Do('apps', $empty)['apps'].Count)"
    "Opening Notepad; do not touch the mouse or keyboard."
    Start-Process notepad; Start-Sleep 3
    $seen = $desk.Do("observe", $empty)
    "Front window: $(($seen['windows'] | Where-Object { $_['id'] -eq $seen['active'] })['title'])"
    "Controls seen: $($seen['elements'].Count)   Picture: $([int]($seen['image'].Length / 1365)) KB"
    $words = New-Object LalSky.Map; $words["text"] = "Sky: a" + [char]0xF1 + "o " + [char]0xBF + "?"
    [void]$desk.Do("type", $words); Start-Sleep 1
    $after = $desk.Do("observe", $empty)
    $hit = $after["elements"] | Where-Object { "$($_['value']) $($_['name'])".Contains($words["text"]) }
    if ($hit) { "Typing: correct" } else { "Typing: NOT found on the screen" }
    $page = $after["elements"] | Where-Object { $_["role"] -in "document text", "entry" } | Select-Object -First 1
    if (-not $page) { "Notepad's text area was not found, so clicking was not tested."; exit }
    $spot = New-Object LalSky.Map; $spot["x"] = $page["box"][0] + $page["box"][2] / 2; $spot["y"] = $page["box"][1] + $page["box"][3] / 2; $spot["direction"] = "down"; $spot["amount"] = 1
    $mouse = [Windows.Forms.Cursor]::Position
    [void]$desk.Do("scroll", $spot); $spot["count"] = 1; $spot["button"] = 1; [void]$desk.Do("click", $spot)
    if ([Windows.Forms.Cursor]::Position -eq $mouse) { "Your own mouse: stayed where it was" } else { "Your own mouse: MOVED (unless you moved it)" }
    "Sky's blue pointer should be on the screen now."; Start-Sleep 3; $desk.Mood("rest")
    "Close Notepad without saving. The check is finished."
    exit
}

$remote = "$Sky sky --laptop $name" + $(if ($Online) { " --online" })
$start = New-Object Diagnostics.ProcessStartInfo "ssh", "-T -o ServerAliveInterval=15 -o ServerAliveCountMax=4 $Server `"$remote`""
$start.UseShellExecute = $false; $start.RedirectStandardInput = $true; $start.RedirectStandardOutput = $true
$ssh = [Diagnostics.Process]::Start($start)
$client = New-Object LalSky.Client $desk, $shared, $ssh.StandardInput.BaseStream, $ssh.StandardOutput.BaseStream
$desk.Escape = [Action][Delegate]::CreateDelegate([Action], $client, "Stop")
$listen = New-Object Threading.Thread ([Threading.ThreadStart][Delegate]::CreateDelegate([Threading.ThreadStart], $client, "Listen"))
$listen.IsBackground = $true; $listen.Start()

function Invoke-Sky([string]$text) {
    $client.Task($text)
    while (-not $client.Finished.WaitOne(200)) { }
}
try {
    [Console]::TreatControlCAsInput = $false
    if (-not $Task -and -not $Text) {
        [Windows.Forms.Application]::EnableVisualStyles()
        [Windows.Forms.Application]::Run((New-Object LalSky.Widget $client, $desk, $Language, $Server))
        return
    }
    while (-not $client.Ready.WaitOne(200)) { }
    if ($client.Closed) { throw "The connection to $Server ended before Sky was ready." }
    if ($Task) { Invoke-Sky $Task; if ($client.Outcome -ne "completed") { $code = 3 } }
    else {
        "Sky is ready. Type a task, v to speak, or an empty line to leave."
        while (-not $client.Closed) {
            $typed = (Read-Host "Sky").Trim()
            if (-not $typed) { break }
            if ($typed -eq "v") {
                try { [LalSky.Desk]::Record(); [void](Read-Host "Speak now, then press Enter"); $sound = [LalSky.Desk]::Recorded() } catch { $_.Exception.Message; continue }
                $message = New-Object LalSky.Map; $message["cmd"] = "hear"; $message["lang"] = $Language; $message["pcm"] = $sound
                [void]$client.Heard.Reset(); $client.Send($message); [void]$client.Heard.WaitOne(30000)
                if (-not $client.Words) { "No words understood. $($client.Problem)"; continue }
                "Heard: $($client.Words)"
                $change = (Read-Host "Enter to start, or type it correctly (n to cancel)").Trim()
                if ($change -eq "n") { continue }
                $typed = if ($change) { $change } else { $client.Words }
            }
            Invoke-Sky $typed
        }
    }
}
finally {
    # Ctrl+C ends here too; closing the connection stops Sky on the other side.
    $client.Stop()
    try { $ssh.StandardInput.Close() } catch { }
    if (-not $ssh.WaitForExit(4000)) { $ssh.Kill() }
}
exit [int]$code
