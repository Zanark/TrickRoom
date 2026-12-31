param(
    [string]$Python = "",
    [ValidateRange(1, 86400)][int]$Seconds = 300,
    [ValidateRange(1, 65535)][int]$Port = 39570,
    [switch]$LaunchPlayer
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
if (-not $Python) { $Python = Join-Path $root ".venv\Scripts\python.exe" }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Python environment missing. Pass -Python with an existing isolated Python 3.12 executable."
}
$player = $null
$previousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = Join-Path $root "src"
    if ($LaunchPlayer) {
        $executable = Join-Path $root ".local\unity-native\player\TrickRoomStudio.exe"
        if (-not (Test-Path -LiteralPath $executable -PathType Leaf)) {
            throw "Build the Unity player first, or omit -LaunchPlayer and use the Editor's Play button."
        }
        $logs = Join-Path $root ".local\unity-demo"
        New-Item -ItemType Directory -Path $logs -Force | Out-Null
        $log = Join-Path $logs ("player-" + [Guid]::NewGuid().ToString("N") + ".log")
        $arguments = @("--trickroom-pose-port", $Port, "-logFile", ('"' + $log + '"'))
        $player = Start-Process -FilePath $executable -ArgumentList $arguments -PassThru
    }
    Write-Host "SYNTHETIC DEMO ONLY. No camera, models or MediaPipe are opened."
    & $Python -m trickroom --unity-bridge --demo --unity-port $Port --seconds $Seconds
    if ($LASTEXITCODE -ne 0) { throw "Synthetic producer exited with code $LASTEXITCODE." }
}
finally {
    if ($null -ne $player -and -not $player.HasExited) {
        $player.CloseMainWindow() | Out-Null
        if (-not $player.WaitForExit(2000)) { Stop-Process -Id $player.Id -ErrorAction SilentlyContinue }
    }
    $env:PYTHONPATH = $previousPath
}
