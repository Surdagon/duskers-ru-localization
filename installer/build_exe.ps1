# Build DuskersRU-Patcher.exe (one-file GUI patcher) from patch/ sources.
# Requires: .NET SDK 6 (dnstr self-contained), uv (PyInstaller + UnityPy + TypeTreeGeneratorAPI).
# Run from repo root:  powershell -ExecutionPolicy Bypass -File installer\build_exe.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$stage = "G:\Temp\opencode\duskers-build\stage"
$dist  = "G:\Temp\opencode\duskers-build\dist"
$work  = "G:\Temp\opencode\duskers-build\work"

# 1) dnstr self-contained (no .NET runtime needed on user machines)
dotnet publish "lab\dnlib-probe" -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -o "lab\build\dnstr-sc"
if ($LASTEXITCODE -ne 0) { throw "dnstr publish failed" }

# 2) stage kit
New-Item -ItemType Directory -Force "$stage\tools" | Out-Null
Copy-Item "patch\dict" "$stage\dict" -Recurse -Force
Copy-Item "patch\fonts" "$stage\fonts" -Recurse -Force
Copy-Item "lab\build\dnstr-sc\dnprobe.exe" "$stage\tools\dnstr.exe" -Force
Copy-Item "patch\apply_patch.py","patch\gui_app.py" "$stage" -Force

# 3) PyInstaller onefile (windowed GUI; --cli mode attaches to parent console)
uv run --with pyinstaller --with UnityPy --with TypeTreeGeneratorAPI python -m PyInstaller `
  --noconfirm --onefile --windowed --name DuskersRU-Patcher `
  --distpath $dist --workpath $work --specpath "G:\Temp\opencode\duskers-build" `
  --add-data "$stage\dict;dict" --add-data "$stage\fonts;fonts" --add-data "$stage\tools;tools" `
  --collect-all UnityPy --collect-all TypeTreeGeneratorAPI --collect-all tkinter `
  --hidden-import apply_patch "patch\gui_app.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Copy-Item "$dist\DuskersRU-Patcher.exe" "release\DuskersRU-Patcher.exe" -Force
Write-Output "OK: release\DuskersRU-Patcher.exe"
