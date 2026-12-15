@echo off
chcp 65001 >nul
title MiniOS Lite - Upgrade
set "MINIOS_SELF=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=[IO.File]::ReadAllText($env:MINIOS_SELF,[Text.Encoding]::UTF8);$m='#PS'+'-BEGIN';Invoke-Expression $s.Substring($s.IndexOf($m)+$m.Length)"
echo.
pause
exit /b 0
#PS-BEGIN
# 只用 .NET 基础类实现，兼容老版本 Windows PowerShell（2.0/3.0 也行），不需要装 Python。
$ErrorActionPreference = 'Stop'
try { [Net.ServicePointManager]::SecurityProtocol = 3072 } catch { }

$self = $env:MINIOS_SELF
$root = Split-Path -Parent $self
if (-not (Test-Path (Join-Path $root 'main_os.py'))) {
    $exe = Get-ChildItem -Path $root -Filter 'MiniOSLite.exe' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($exe) {
        Write-Host '这是 EXE 精简版，没有 main_os.py，源码补丁不适用。' -ForegroundColor Yellow
        Write-Host '请到仓库的 exe-lite 分支下载新版 MiniOSLite.exe 覆盖 dist 目录。'
    } else {
        Write-Host "这个目录里没有 main_os.py：$root" -ForegroundColor Red
        Write-Host '请把本脚本放到 MiniOS 源码目录下再双击。'
    }
    return
}

$channels = @(
    'https://cdn.jsdelivr.net/gh/pandajunjie/MiniOSLite@main/{0}',
    'https://ghfast.top/https://raw.githubusercontent.com/pandajunjie/MiniOSLite/main/{0}',
    'https://raw.githubusercontent.com/pandajunjie/MiniOSLite/main/{0}'
)
$override = $env:MINIOS_UPDATE_BASE
$maxBytes = 8 * 1024 * 1024

function Get-LocalVersion {
    foreach ($line in [IO.File]::ReadAllLines((Join-Path $root 'main_os.py'))) {
        if ($line.StartsWith('SYS_NAME')) {
            $t = $line.Split('=')[-1].Trim().Trim('"').Trim("'")
            return ($t -split '\s+')[-1].TrimStart('v', 'V')
        }
    }
    return '0.0'
}

function Get-VerNum([string]$text) {
    $parts = ($text.Trim().TrimStart('v', 'V')) -split '\.'
    $n = 0
    for ($i = 0; $i -lt 3; $i++) {
        $d = 0
        if ($i -lt $parts.Count) {
            $digits = ($parts[$i] -replace '\D', '')
            if ($digits) { $d = [int]$digits }
        }
        $n = $n * 1000 + $d
    }
    return $n
}

function Get-Sha256([string]$path) {
    $sha = [Security.Cryptography.SHA256]::Create()
    $fs = [IO.File]::OpenRead($path)
    try { $h = $sha.ComputeHash($fs) } finally { $fs.Close(); $sha.Dispose() }
    return ([BitConverter]::ToString($h)).Replace('-', '').ToLower()
}

function Read-Json([string]$path) {
    Add-Type -AssemblyName System.Web.Extensions
    $ser = New-Object Web.Script.Serialization.JavaScriptSerializer
    $ser.MaxJsonLength = 2097152
    return $ser.DeserializeObject([IO.File]::ReadAllText($path, [Text.Encoding]::UTF8))
}

function Get-RemoteFile([string]$name, [string]$dest) {
    $urls = @()
    if ($override) {
        if ($override -like '*{name}*') { $urls += $override.Replace('{name}', $name) } else { $urls += ($override + $name) }
    } else {
        foreach ($c in $channels) { $urls += ($c -f $name) }
    }
    $last = ''
    foreach ($u in $urls) {
        for ($try = 0; $try -lt 3; $try++) {
            try {
                $wc = New-Object Net.WebClient
                $wc.Headers.Add('User-Agent', 'MiniOS-Upgrade/1.0')
                $wc.DownloadFile($u, $dest)
                $wc.Dispose()
                if ((Get-Item $dest).Length -gt $maxBytes) { throw 'file too large' }
                return $true
            } catch {
                $last = $_.Exception.Message
                Start-Sleep -Milliseconds (600 * ($try + 1))
            }
        }
    }
    throw "download failed: $name ($last)"
}

$local = Get-LocalVersion
Write-Host "● 目录：$root"
Write-Host "● 本地版本：v$local"
Write-Host '● 正在读取远程清单…'

$tmpRoot = Join-Path $root 'updates\tmp'
New-Item -ItemType Directory -Force -Path $tmpRoot | Out-Null
$manifestPath = Join-Path $tmpRoot 'update.json'
try {
    Get-RemoteFile 'update.json' $manifestPath | Out-Null
    $manifest = Read-Json $manifestPath
} catch {
    Write-Host "✗ 读取 update.json 失败：$($_.Exception.Message)" -ForegroundColor Red
    return
}

$remote = [string]$manifest['version']
$filesDict = $manifest['files']
$files = New-Object System.Collections.ArrayList
foreach ($k in $filesDict.Keys) {
    $sha = ''
    $meta = $filesDict[$k]
    if ($meta -and $meta.ContainsKey('sha256')) { $sha = [string]$meta['sha256'] }
    [void]$files.Add(@{ Name = [string]$k; Sha = $sha })
}
Write-Host "● 远程版本：v$remote（$($files.Count) 个文件）"
$notes = $manifest['notes']
if ($notes) { foreach ($n in $notes) { Write-Host "   · $n" } }

if ((Get-VerNum $remote) -le (Get-VerNum $local)) {
    Write-Host "= 已是最新（v$local）" -ForegroundColor Green
    return
}

$ans = Read-Host '是否开始升级？(Y/N)'
if ($ans -notmatch '^[Yy]') { Write-Host '已取消。'; return }

# 1) 全部下到 tmp，任何一个失败就整体中止，不动现有代码
$downloaded = New-Object System.Collections.ArrayList
$idx = 0
foreach ($f in $files) {
    $idx++
    $name = $f.Name
    if ($name -ne 'CHANGELOG.md' -and ($name -notlike '*.py' -or $name.StartsWith('_') -or (Split-Path $name -Leaf) -ne $name)) {
        Write-Host "✗ 清单里的文件名不合法：$name" -ForegroundColor Red
        return
    }
    $part = Join-Path $tmpRoot ($name + '.part')
    try {
        Get-RemoteFile $name $part | Out-Null
    } catch {
        Write-Host "✗ $($_.Exception.Message)" -ForegroundColor Red
        Write-Host '✗ 已中止，现有代码没有被改动。' -ForegroundColor Red
        return
    }
    if ($f.Sha) {
        if ((Get-Sha256 $part) -ne $f.Sha.ToLower()) {
            Remove-Item $part -Force
            Write-Host "✗ $name 校验失败：哈希不匹配" -ForegroundColor Red
            Write-Host '✗ 已中止，现有代码没有被改动。' -ForegroundColor Red
            return
        }
    }
    [void]$downloaded.Add(@{ Name = $name; Part = $part })
    Write-Host ("   ↓ {0,-22} {1,8:N1} KB  ({2}/{3})" -f $name, ((Get-Item $part).Length / 1KB), $idx, $files.Count)
}

# 2) 备份旧文件
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$bdir = Join-Path $root "updates\backup\$stamp"
New-Item -ItemType Directory -Force -Path $bdir | Out-Null
$saved = New-Object System.Collections.ArrayList
foreach ($d in $downloaded) {
    $target = Join-Path $root $d.Name
    if (Test-Path $target) {
        Copy-Item $target (Join-Path $bdir $d.Name) -Force
        [void]$saved.Add($d.Name)
    }
}
Write-Host "● 已备份 $($saved.Count) 个旧文件到 updates\backup\$stamp"

# 3) 替换
foreach ($d in $downloaded) { Move-Item $d.Part (Join-Path $root $d.Name) -Force }
Write-Host "● 已替换 $($downloaded.Count) 个文件"

# 4) 体检：核对版本号；系统里有 Python 就顺带做语法检查
$ok = $true
$problems = New-Object System.Collections.ArrayList
$now = Get-LocalVersion
if ($now -ne $remote) { $ok = $false; [void]$problems.Add("版本号不一致：程序里是 $now，清单写的是 $remote") }
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    Push-Location $root
    $names = @()
    foreach ($d in $downloaded) { if ($d.Name -like '*.py') { $names += $d.Name } }
    & python -m py_compile @names
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { $ok = $false; [void]$problems.Add('Python 语法体检没通过') }
} else {
    Write-Host '（没检测到 Python，跳过语法体检，只核对了版本号）' -ForegroundColor DarkGray
}

if (-not $ok) {
    Write-Host '✗ 体检没通过，正在自动回滚…' -ForegroundColor Red
    foreach ($p in $problems) { Write-Host "   · $p" }
    foreach ($n in $saved) { Copy-Item (Join-Path $bdir $n) (Join-Path $root $n) -Force }
    Write-Host '✗ 已回滚到升级前的状态。' -ForegroundColor Red
    return
}

# 5) 记一笔，新版启动时会提示
try {
    $names = @()
    foreach ($d in $downloaded) { $names += ('"' + $d.Name + '"') }
    $json = '{"pending_restart": true, "installed_version": "' + $remote + '", ' +
            '"installed_at": "' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '", ' +
            '"backup_dir": "updates\\backup\\' + $stamp + '", ' +
            '"files": [' + ($names -join ', ') + ']}'
    [IO.File]::WriteAllText((Join-Path $root 'updates\state.json'), $json, (New-Object Text.UTF8Encoding($false)))
} catch { }

Write-Host "✓ 已升级到 v$remote，体检通过" -ForegroundColor Green
Write-Host "  备份：updates\backup\$stamp（出问题可用系统更新里的「回滚上一版」）"
Write-Host '  重启 MiniOS 后生效。'
