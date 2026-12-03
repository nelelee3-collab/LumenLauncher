param([int]$LauncherProcess,[string]$Staged,[string]$Target)
$ErrorActionPreference = 'Stop'
Wait-Process -Id $LauncherProcess -ErrorAction SilentlyContinue
$previous = "$Target.previous"
for ($attempt=0; $attempt -lt 100; $attempt++) {
    try {
        [IO.File]::Replace($Staged,$Target,$previous)
        Start-Process -FilePath $Target -WorkingDirectory (Split-Path -LiteralPath $Target)
        exit 0
    } catch [IO.IOException] {
        Start-Sleep -Milliseconds 300
    }
}
throw 'Could not replace the launcher. The existing executable is available.'

