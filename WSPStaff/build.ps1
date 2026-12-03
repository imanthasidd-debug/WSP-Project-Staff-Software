# Builds "WSP Project Staff.exe" and (if Inno Setup 6 is installed) the Windows installer
# "Output\WSP Project Staff Setup <version>.exe".
# Usage:  powershell -ExecutionPolicy Bypass -File build.ps1
#
# Optional code signing (removes the "Windows protected your PC" warning on other PCs):
#   $env:WSPSTAFF_SIGN_PFX  = "C:\certs\nwsdb-codesign.pfx"   # certificate from a CA or NWSDB IT
#   $env:WSPSTAFF_SIGN_PASS = "<pfx password>"
# signtool.exe comes with the Windows SDK. Never commit the certificate or its password.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# The one place the version number is kept: VERSION in wspstaff\theme.py
$version = (Select-String -Path wspstaff\theme.py -Pattern '^VERSION = "(\d+\.\d+\.\d+)"').Matches[0].Groups[1].Value
if (-not $version) { throw "VERSION not found in wspstaff\theme.py" }
Write-Host "WSP Project Staff $version" -ForegroundColor Cyan

Write-Host "Installing build requirements..." -ForegroundColor Cyan
python -m pip install --quiet -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Write-Host "Generating icons..." -ForegroundColor Cyan
python tools\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "icon generation failed" }

if (Test-Path dist) { Remove-Item -Recurse -Force dist }
Write-Host "Building WSP Project Staff.exe..." -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean WSPStaff.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

function Sign-File($path) {
    if (-not $env:WSPSTAFF_SIGN_PFX) { return }
    $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
                Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $signtool) { Write-Host "signtool.exe not found (install the Windows SDK) - skipping signing" -ForegroundColor Yellow; return }
    & $signtool.FullName sign /f $env:WSPSTAFF_SIGN_PFX /p $env:WSPSTAFF_SIGN_PASS /fd SHA256 `
        /tr http://timestamp.digicert.com /td SHA256 /d "WSP Project Staff Management System" $path
    if ($LASTEXITCODE -ne 0) { throw "signing failed: $path" }
    Write-Host "Signed $path" -ForegroundColor Green
}

# Runs "<exe> --selftest <report>" (database, import, extension workflow, letters, reports and every window,
# off-screen) and stops the build if it fails or does not finish in 10 minutes.
function Test-Program($exe, $report) {
    Remove-Item $report -ErrorAction SilentlyContinue
    $p = Start-Process -FilePath $exe -ArgumentList @("--selftest", "`"$report`"") -PassThru
    $null = $p.Handle   # keeps the exit code readable after the process ends
    if (-not $p.WaitForExit(600000)) { $p.Kill(); throw "Self-test did not finish: $exe" }
    if (Test-Path $report) { Get-Content $report | Write-Host }
    if ($p.ExitCode -ne 0) { throw "Self-test failed (exit code $($p.ExitCode)): $exe" }
    Write-Host "Self-test passed" -ForegroundColor Green
}

Write-Host "Self-testing the built program..." -ForegroundColor Cyan
Test-Program (Resolve-Path "dist\WSP Project Staff\WSP Project Staff.exe").Path (Join-Path $PWD "dist\selftest.txt")
Sign-File "dist\WSP Project Staff\WSP Project Staff.exe"

$iscc = @("$env:LOCALAPPDATA\Programs", ${env:ProgramFiles(x86)}, $env:ProgramFiles) |
        Where-Object { $_ } |
        ForEach-Object { Get-ChildItem "$_\Inno Setup *\ISCC.exe" -ErrorAction SilentlyContinue } |
        Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
if ($iscc) {
    Write-Host "Building installer..." -ForegroundColor Cyan
    & $iscc /Q "/DAppVersion=$version" installer\WSPStaff.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
    $setup = Get-Item "Output\WSP Project Staff Setup $version.exe"
    Sign-File $setup.FullName
    $hash = (Get-FileHash $setup.FullName -Algorithm SHA256).Hash
    "$hash  $($setup.Name)" | Out-File -Encoding ascii "$($setup.FullName).sha256"
    Write-Host "Installer ready: $($setup.FullName)" -ForegroundColor Green
    Write-Host "SHA-256: $hash"
} else {
    Write-Host "Inno Setup (6.3 or later) not found - skipped installer. The app is in 'dist\WSP Project Staff'" -ForegroundColor Yellow
}
