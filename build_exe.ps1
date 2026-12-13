# MiniOS Lite EXE 构建脚本
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Py = "C:\Users\Admin\AppData\Local\Programs\Python\Python314\python.exe"
if (-not (Test-Path -LiteralPath $Py)) {
    $Py = "python"
}

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host "使用解释器: $Py"
& $Py -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name "MiniOSLite" `
    --icon "$Root\assets\minios.ico" `
    --add-data "$Root\assets\minios.ico;assets" `
    --version-file "$Root\version_info.txt" `
    --distpath "$Root\dist" `
    --workpath "$Root\build\work" `
    --specpath "$Root\build" `
    "$Root\src\exe_main.py"

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 构建失败，退出码 $LASTEXITCODE"
}

$Exe = Join-Path $Root "dist\MiniOSLite.exe"
if (-not (Test-Path -LiteralPath $Exe)) {
    throw "没有找到构建产物: $Exe"
}

$Info = Get-Item -LiteralPath $Exe
$Hash = (Get-FileHash -LiteralPath $Exe -Algorithm SHA256).Hash
Write-Host ""
Write-Host "构建完成: $Exe"
Write-Host ("大小: {0:N2} MB" -f ($Info.Length / 1MB))
Write-Host "SHA256: $Hash"
