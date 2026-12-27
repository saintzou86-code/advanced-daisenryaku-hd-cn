# Package the HD version for players: build\release\<name>\ and <name>.zip, without a ROM.
#   powershell -ExecutionPolicy Bypass -File tools\package.ps1 [-Name ...] [-Extra FOLDER] [-NoTest]
# -Extra: another edition of the music: its music.bin, guide.txt (a sentence for the player's guide) and notice.txt (added to the notices).
# Everything in it is made here: run tools\build.ps1 and tools\build.ps1 -Only program -Release first. The launcher
# patches the player's own Japanese ROM. The player's guide is release\windows\zh, the licence texts come from this
# repository and from the framework. An existing folder and zip of the same name are replaced. After the audit (no ROM, save,
# log or personal path) the finished zip is unpacked and started once without a window; its content is listed in
# build\release\<name>.txt with sizes and SHA-256.
param(
    [string]$Name = "",              # default: AD-HD-CN-v<version of recomp\CMakeLists.txt>-windows-x64
    [string]$Rom = "$PSScriptRoot\..\..\AD-jp-native\ad-jp.md",
    [string]$Recompiler = "$PSScriptRoot\..\..\segagenesisrecomp",
    [string]$Python = "",
    [string]$Extra = "",
    [switch]$NoTest
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
$Rom = (Resolve-Path $Rom).Path
$Recompiler = (Resolve-Path $Recompiler).Path
if (-not $Python) { $Python = "$env:LOCALAPPDATA\ad-hd-venv\Scripts\python.exe"; if (-not (Test-Path $Python)) { $Python = 'python' } }
$env:PYTHONIOENCODING = 'utf-8'
$product = 'Advanced Daisenryaku HD CN'
if ([IO.File]::ReadAllText("$root\recomp\CMakeLists.txt") -notmatch '(?m)^project\(.* VERSION ([0-9.]+)') { throw 'no version in recomp\CMakeLists.txt' }
$version = $Matches[1]
if (-not $Name) { $Name = "AD-HD-CN-v$version-windows-x64" }
$stage = "$root\build\release-tr"
$music = "$root\build\hd\music.bin"
$about = "$root\release\common\music-guide.txt"; $more = ''
if ($Extra) {
    $Extra = (Resolve-Path $Extra).Path; $music = "$Extra\music.bin"
    $about = "$Extra\guide.txt"; $more = "`r`n" + [IO.File]::ReadAllText("$Extra\notice.txt")
}
$about = [IO.File]::ReadAllText($about).Trim()
$tr = "$root\build\rom\ad-tr.md"
$dir = "$root\build\release\$Name"
$zip = "$dir.zip"
foreach ($f in "$stage\ADRecomp.exe", $tr, "$root\build\hd\pack.bin", "$root\build\hd\art.bin", $music) { if (-not (Test-Path $f)) { throw "missing: $f" } }
if ((Get-FileHash $tr).Hash -ne (Get-FileHash "$root\recomp\game\ad-tr.bin").Hash) { throw 'the program was built for another ROM: tools\build.ps1 -Only program -Release' }

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$tmp = [IO.Path]::GetTempFileName() + '.bat'
[IO.File]::WriteAllText($tmp, "@echo off`r`ncall `"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul || exit /b 1`r`nninja -C `"$stage`" ADRecomp ADLauncher || exit /b 1`r`n", [Text.Encoding]::Default)
try { & $env:ComSpec /c $tmp; if ($LASTEXITCODE) { throw 'launcher build failed' } } finally { Remove-Item $tmp }

if (Test-Path $dir) {                # only a folder of this script is replaced
    if (-not (Test-Path "$dir\translation.bps")) { throw "not a release folder, not replacing: $dir" }
    Remove-Item -Recurse -Force $dir
}
if (Test-Path $zip) { Remove-Item $zip }
New-Item -ItemType Directory -Force "$dir\licenses" | Out-Null
& $Python "$root\tools\bps.py" create $Rom $tr "$dir\translation.bps"
if ($LASTEXITCODE) { throw 'patch failed' }
Copy-Item "$stage\ADRecomp.exe", "$stage\SDL2.dll", "$root\recomp\game\settings.ini", "$root\build\hd\pack.bin", "$root\build\hd\art.bin", $music $dir
Copy-Item "$stage\ADLauncher.exe" "$dir\$product.exe"

# Texts: UTF-8 with a mark and CRLF, so that every Notepad shows them right.
function Text([string]$from, [string]$to, [hashtable]$words = @{}) {
    $t = [IO.File]::ReadAllText($from).Replace("`r`n", "`n").Replace("`n", "`r`n")
    foreach ($k in $words.Keys) { $t = $t.Replace($k, $words[$k]) }
    [IO.File]::WriteAllText($to, $t, (New-Object Text.UTF8Encoding $true))
}
$build = git -C $root describe --always --dirty --exclude '*'
foreach ($f in Get-ChildItem "$root\release\windows\zh\*.txt") { Text $f.FullName "$dir\$($f.Name)" @{ '@VERSION@' = $version; '@BUILD@' = $build; '@MUSIC@' = $about } }
Text "$root\LICENSE" "$dir\LICENSE.txt"
Text "$root\NOTICE.md" "$dir\NOTICE.txt"
if ($more) { [IO.File]::AppendAllText("$dir\NOTICE.txt", $more.Replace("`r`n", "`n").Replace("`n", "`r`n"), (New-Object Text.UTF8Encoding $false)) }
$external = "$Recompiler\runner\external"
$licenses = [ordered]@{
    'segagenesisrecomp-LICENSE.txt'     = "$Recompiler\LICENSE.md"
    'segagenesisrecomp-PERMISSIONS.txt' = "$Recompiler\PERMISSIONS.md"
    'THIRD-PARTY-LICENSES.md'           = "$Recompiler\THIRD-PARTY-LICENSES.md"
    'ymfm.txt'                          = "$external\ymfm\LICENSE"
    'superzazu-z80.txt'                 = "$external\superzazu\LICENSE"
    'clowncommon.txt'                   = "$external\clowncommon\LICENCE.txt"
    'minicoro.txt'                      = "$external\minicoro\LICENSE"
    'LuaCoco.txt'                       = "$root\release\common\licenses\LuaCoco.txt"
    'xxHash.txt'                        = "$external\xxhash\LICENSE.txt"
    'rbengine.txt'                      = "$Recompiler\external\rbengine\LICENSE"
    'gba-recomp.txt'                    = "$root\release\common\licenses\gba-recomp.txt"
    'SDL2.txt'                          = (Get-ChildItem "$external\SDL2\SDL2-*\COPYING.txt" | Select-Object -First 1).FullName
    'stb_vorbis.txt'                    = "$root\release\common\licenses\stb_vorbis.txt"
    'VSCO2-CE.txt'                      = "$root\release\common\licenses\VSCO2-CE.txt"
    'MuseScore_General.txt'             = "$root\release\common\licenses\MuseScore_General.txt"
    'NunitoSans-OFL.txt'                = "$root\tools\hd\fonts\OFL.txt"
    'NotoSansSC-OFL.txt'                = "$root\art\hd\OFL-NotoSansSC.txt"
}
foreach ($k in $licenses.Keys) { Text $licenses[$k] "$dir\licenses\$k" }

& $Python "$root\tools\audit_release.py" $dir --rom $Rom
if ($LASTEXITCODE) { throw 'the package must not go out' }
& $Python -m zipfile -c $zip $dir
if ($LASTEXITCODE) { throw 'zip failed' }
if (-not $NoTest) {
    & $Python "$root\tools\audit_release.py" $zip --rom $Rom --run --target $tr
    if ($LASTEXITCODE) { throw 'the zip failed its test' }
}
& $Python "$root\tools\audit_release.py" $zip --list | Tee-Object -Variable list
[IO.File]::WriteAllLines("$root\build\release\$Name.txt", [string[]]$list)
"OK: $zip ({0:N1} MB, version $version, build $build)" -f ((Get-Item $zip).Length / 1MB)
