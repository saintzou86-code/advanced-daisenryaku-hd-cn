# Build everything on Windows from the Japanese ROM: translated ROM, HD text, HD art, program.
#   powershell -ExecutionPolicy Bypass -File tools\build.ps1 [-Rom JP.md] [-Release] [-Only rom|pack|art|text|program]
# Needs the Visual C++ build tools, git, and Python 3.11+ with Pillow and NumPy (-Python, else %LOCALAPPDATA%\ad-hd-venv,
# else python on PATH). The framework segagenesisrecomp stands beside this folder (-Recompiler); when it is missing it is
# fetched from GitHub at the commit of recomp\RECOMPILER_COMMIT and gets the patches of recomp\patches. Results:
#   build\rom\ad-tr.md   the ROM with every language (tools\translate_rom.py)
#   build\hd\pack.bin    its 16x16 text and the 8x8 font at 4x (tools\hdpack.py)
#   build\hd\art.bin     pictures, Chinese names, the title card (tools\hd\build_art.py; about 8 minutes, only when a source is newer)
#   build\recomp-tr      the program; with -Release build\release-tr, without the debug server
param(
    [string]$Rom = "$PSScriptRoot\..\..\AD-jp-native\ad-jp.md",
    [string]$Recompiler = "$PSScriptRoot\..\..\segagenesisrecomp",
    [string]$Python = "",
    [string]$Out = "",               # another folder, e.g. build\recomp-test while the game is running
    [ValidateSet('', 'rom', 'pack', 'art', 'text', 'program')][string]$Only = "",
    [switch]$Release
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
if (-not $Python) { $Python = "$env:LOCALAPPDATA\ad-hd-venv\Scripts\python.exe"; if (-not (Test-Path $Python)) { $Python = 'python' } }
$env:PYTHONIOENCODING = 'utf-8'
$tr = "$root\build\rom\ad-tr.md"
$art = "$root\build\hd\art.bin"
New-Item -ItemType Directory -Force "$root\build\rom", "$root\build\hd" | Out-Null
function Run { & $Python @args; if ($LASTEXITCODE) { throw "failed: $args" } }
function Newer([string]$file, [string[]]$sources) {
    if (-not (Test-Path $file)) { return $true }
    $t = (Get-Item $file).LastWriteTime
    [bool](Get-ChildItem $sources -Recurse -File | Where-Object { $_.LastWriteTime -gt $t -and $_.Name -notmatch '\.(pyc|txt)$' })
}
if ($Only -in '', 'rom') { Run "$root\tools\translate_rom.py" (Resolve-Path $Rom).Path $tr }
if ($Only -in '', 'pack') {
    $log = & $Python "$root\tools\hdpack.py" build --rom (Resolve-Path $Rom).Path
    if ($LASTEXITCODE) { $log; throw 'HD text failed' }
    $log[-1]
}
if ($Only -in '', 'art', 'text') {
    $lettering = 'hantext.py', 'typeface.py', 'titlecard.py', 'fonts', 'try_style.py'
    $pictures = @("$root\art\hd") + (Get-ChildItem "$root\tools\hd" | Where-Object { $_.Name -notin $lettering -and $_.Name -ne '__pycache__' }).FullName
    if ($Only -ne 'text' -and (Newer $art $pictures)) { 'HD art: about 8 minutes ...'; Run "$root\tools\hd\build_art.py" --out $art }
    else { Run "$root\tools\hd\build_art.py" --text --out $art }
}
if ($Only -notin '', 'program') { return }

function GitRun { & git.exe -c core.autocrlf=false -c core.longpaths=true @args; if ($LASTEXITCODE) { throw "git failed: $args" } }
if (-not (Test-Path $Recompiler)) {
    "segagenesisrecomp: fetching to $Recompiler"
    $pin = (Get-Content "$root\recomp\RECOMPILER_COMMIT" -TotalCount 1).Trim()
    GitRun clone --no-checkout https://github.com/mstan/segagenesisrecomp.git $Recompiler
    GitRun -C $Recompiler config core.autocrlf false
    GitRun -C $Recompiler checkout --detach $pin
    GitRun -C $Recompiler submodule update --init external/m68k-recomp-core external/rbengine external/recomp-net external/z80-recomp-core
    foreach ($p in Get-ChildItem "$root\recomp\patches\*.patch" | Sort-Object Name) { GitRun -C $Recompiler apply $p.FullName }
}
$Recompiler = (Resolve-Path $Recompiler).Path
if (-not (Select-String -Quiet 'main_cpu_divisor' "$Recompiler\runner\game_spec.h")) {
    throw "$Recompiler lacks the patches of recomp\patches (tools\win recompiler_update sync, or move it away and run this again)"
}
$crc = (& $Python -c "import sys,zlib;print('0x%08X'%zlib.crc32(open(sys.argv[1],'rb').read()))" $tr).Trim()
$size = '0x{0:X}' -f (Get-Item $tr).Length
Copy-Item $tr "$root\recomp\game\ad-tr.bin" -Force
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw 'No Visual C++ build tools found' }
$dir = if ($Out) { [IO.Path]::GetFullPath("$root\$Out") } elseif ($Release) { "$root\build\release-tr" } else { "$root\build\recomp-tr" }
$trace = if ($Release) { 'OFF' } else { 'ON' }
$bat = @"
@echo off
call "$vs\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
cmake -S "$root\recomp" -B "$dir" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl "-DGENESIS_RECOMP_ROOT=$($Recompiler -replace '\\','/')" -DAD_ROM_VARIANT=tr -DAD_ROM_CRC32=$crc -DAD_ROM_SIZE=$size -DGEN_ENABLE_TRACE=$trace -DSONIC_REVERSE_DEBUG=$trace || exit /b 1
ninja -C "$dir" ADRecomp || exit /b 1
"@
$tmp = [IO.Path]::GetTempFileName() + '.bat'
[IO.File]::WriteAllText($tmp, $bat, [Text.Encoding]::Default)
try { & $env:ComSpec /c $tmp; $code = $LASTEXITCODE } finally { Remove-Item $tmp }
if ($code) { throw "build failed ($code)" }
if (-not (Test-Path "$dir\settings.ini")) { Copy-Item "$root\recomp\game\settings.ini" $dir }
"OK: $dir\ADRecomp.exe (ROM $crc)"
