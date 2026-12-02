<#
Regression test for #81: the tray app must not inherit file handles from the
process that starts it. Rhino holds the open .3dm; a tray that inherits that
handle keeps the file locked after Rhino lets go of it.

Usage: pwsh plugin/tests/tray-handle-leak.ps1 -Plugin plugin/bin/Release/net8.0/rhinomcp.rhp
#>
param([Parameter(Mandatory)][string]$Plugin)

$ErrorActionPreference = 'Stop'

function Test-ExclusiveOpen([string]$Path) {
    try {
        [IO.File]::Open($Path, 'Open', 'ReadWrite', 'None').Dispose()
        return $true
    } catch [IO.IOException] {
        return $false
    }
}

Get-Process RhinoMCPTray -ErrorAction SilentlyContinue | Stop-Process -Force

$document = Join-Path ([IO.Path]::GetTempPath()) "rhinomcp-open-document-$PID.3dm"
$held = [IO.FileStream]::new($document, 'Create', 'ReadWrite', [IO.FileShare]'Inheritable')

try {
    $launch = [Reflection.Assembly]::LoadFrom((Resolve-Path $Plugin)).
        GetType('RhinoMCPPlugin.StatusTray', $true).GetMethod('Launch')
    if (-not $launch.Invoke($null, @($false))) { throw 'StatusTray.Launch returned false.' }

    $tray = $null
    foreach ($attempt in 1..50) {
        $tray = Get-Process RhinoMCPTray -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($tray) { break }
        Start-Sleep -Milliseconds 200
    }
    if (-not $tray) { throw 'RhinoMCPTray.exe did not start.' }

    $held.Dispose()
    $free = Test-ExclusiveOpen $document
    if ($tray.HasExited) { throw 'RhinoMCPTray.exe exited before the check.' }

    if ($free) {
        Write-Host "PASS: tray (pid $($tray.Id)) is running and $document is not locked."
        exit 0
    }

    $tray | Stop-Process -Force
    $tray.WaitForExit()
    $freeAfterKill = Test-ExclusiveOpen $document
    Write-Host "FAIL: $document stays locked after its owner closed it."
    Write-Host "      Lock released once tray (pid $($tray.Id)) was killed: $freeAfterKill"
    exit 1
} finally {
    $held.Dispose()
    Get-Process RhinoMCPTray -ErrorAction SilentlyContinue | Stop-Process -Force
    Remove-Item $document -ErrorAction SilentlyContinue
}
