# Builds dist\Waraqa and the one-file installer "Waraqa Setup.exe".
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$work = Join-Path $env:TEMP "sonic-build"
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& "$root\.venv\Scripts\python.exe" "$PSScriptRoot\make_icon.py"
& "$root\.venv\Scripts\pyinstaller.exe" -y --log-level WARN --distpath "$root\dist" --workpath "$work\pyi" "$PSScriptRoot\sonic.spec"
if ($LASTEXITCODE) { throw "build failed" }
$refs = "/r:System.dll", "/r:System.Core.dll", "/r:Microsoft.CSharp.dll", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll", "/r:System.IO.Compression.dll"
$common = @("/nologo", "/target:winexe", "/optimize+", "/codepage:65001", "/win32icon:$PSScriptRoot\sonic.ico", "/win32manifest:$PSScriptRoot\setup.manifest", "/res:$PSScriptRoot\logo.png,logo.png") + $refs
& $csc @common "/out:$root\dist\Waraqa\Uninstall.exe" "$PSScriptRoot\Setup.cs"
if ($LASTEXITCODE) { throw "uninstaller failed" }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = Join-Path $work "payload.zip"
if (Test-Path $zip) { Remove-Item $zip }
[IO.Compression.ZipFile]::CreateFromDirectory("$root\dist\Waraqa", $zip, "Optimal", $false)
& $csc @common "/res:$zip,payload.zip" "/out:$root\Waraqa Setup.exe" "$PSScriptRoot\Setup.cs"
if ($LASTEXITCODE) { throw "installer failed" }
Get-Item "$root\Waraqa Setup.exe" | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } }
