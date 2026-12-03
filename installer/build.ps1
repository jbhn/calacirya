param(
    [Parameter(Mandatory)]
    [ValidatePattern('^(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})$')]
    [string] $Version,
    [string] $Python = 'python',
    [string] $Iscc
)

$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (-not $Iscc) {
        $Iscc = @(
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
            "$env:ProgramFiles\Inno Setup 7\ISCC.exe"
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
            "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe"
        ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
    if (-not $Iscc) {
        throw 'Nie znaleziono ISCC.exe. Podaj ścieżkę w -Iscc.'
    }

    & $Python -B -c "import struct, sys; assert sys.platform == 'win32' and struct.calcsize('P') == 8 and sys.version_info[:2] == (3, 14)"
    if ($LASTEXITCODE -ne 0) { throw 'Do zbudowania pakietu użyj Pythona 3.14 x64.' }

    New-Item -ItemType Directory -Force -Path build, dist/release | Out-Null
    $argyllZip = 'build/Argyll_V3.5.0_win64_exe.zip'
    $argyllHash = 'C80F78BA30E715079A00A14C2E7C9F533C58E6C8FDBC27F2D32B3D7813F9D132'
    if (-not (Test-Path -LiteralPath $argyllZip) -or
        (Get-FileHash -LiteralPath $argyllZip).Hash -ne $argyllHash) {
        curl.exe -fLsS --retry 2 --max-time 180 "https://www.argyllcms.com/Argyll_V3.5.0_win64_exe.zip" -o $argyllZip
        if ($LASTEXITCODE -ne 0) { throw 'Pobranie ArgyllCMS nie powiodło się.' }
    }
    if ((Get-FileHash -LiteralPath $argyllZip).Hash -ne $argyllHash) {
        throw 'Nieprawidłowa suma SHA-256 paczki ArgyllCMS.'
    }
    Expand-Archive -LiteralPath $argyllZip -DestinationPath build -Force
    Set-Content -LiteralPath build/release-version.txt -Value $Version -Encoding ascii
    $argyll = 'build/Argyll_V3.5.0'
    @(
        'Calacirya - GNU Affero General Public License, wersja 3'
        (Get-Content -Raw -LiteralPath LICENSE)
        'ArgyllCMS 3.5.0 - licencja dystrybucji i informacje o sterownikach'
        (Get-Content -Raw -LiteralPath "$argyll/License.txt")
        (Get-Content -Raw -Encoding UTF8 -LiteralPath installer/third-party.txt)
    ) | Set-Content -LiteralPath build/installer-licenses.txt -Encoding UTF8

    $root = (Get-Location).Path
    & $Python -B -m PyInstaller --noconfirm --clean --onedir --windowed --name Calacirya `
        --icon "$root/images/calacirya.ico" --add-data "$root/images/calacirya.ico:images" `
        --add-data "$root/images/calacirya-ikona-32.png:images" `
        --add-data "$root/cie/CIE_xyz_1931_2deg.csv:cie" --add-data "$root/cie/CIE_xyz_1964_10deg.csv:cie" `
        --add-data "$root/build/release-version.txt:." --copy-metadata colour-science --copy-metadata numpy `
        --specpath build app.py
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller zakończył się błędem.' }
    if (-not (Test-Path -LiteralPath dist/Calacirya/_internal/_tk_data/tk.tcl)) {
        throw 'PyInstaller nie dołączył Tcl/Tk. Sprawdź tkinter używanego Pythona.'
    }
    Copy-Item -LiteralPath $argyll -Destination dist/Calacirya/argyll -Recurse
    Copy-Item -LiteralPath LICENSE, installer/third-party.txt -Destination dist/Calacirya
    $pythonLicense = & $Python -B -c "import sys; from pathlib import Path; print(Path(sys.base_prefix, 'LICENSE.txt'))"
    Copy-Item -LiteralPath $pythonLicense -Destination dist/Calacirya/Python-LICENSE.txt

    $app = (Resolve-Path -LiteralPath dist/Calacirya/Calacirya.exe).Path
    $process = Start-Process -FilePath $app -ArgumentList '--smoke-test' -PassThru -WindowStyle Hidden
    if (-not $process.WaitForExit(60 * 1000)) {
        $process.Kill()
        throw 'Przekroczono czas testu spakowanej aplikacji.'
    }
    if ($process.ExitCode -ne 0) { throw "Test pakietu zakończony kodem $($process.ExitCode)." }

    & $Iscc "/DReleaseVersion=$Version" installer/calacirya.iss
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup zakończył się błędem.' }
    Compress-Archive -LiteralPath dist/Calacirya `
        -DestinationPath "dist/release/Calacirya-$Version-Windows-x64-Portable.zip" -Force
} finally {
    Pop-Location
}
