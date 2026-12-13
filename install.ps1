# 建立 .venv 並安裝 requirements.txt 裡的套件（都在這個資料夾內，不動系統的 Python）
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$venv = Join-Path $dir '.venv'

function Find-Python {
    foreach ($c in @(@('py', '-3'), @('python'))) {
        $exe = Get-Command $c[0] -ErrorAction SilentlyContinue
        if (-not $exe) { continue }
        $args2 = @($c | Select-Object -Skip 1) + @('-c', 'import sys; print(sys.version_info >= (3, 10))')
        $ok = & $exe.Source @args2 2>$null
        if ($ok -eq 'True') { return @($exe.Source) + @($c | Select-Object -Skip 1) }
    }
    return $null
}

$py = Find-Python
if (-not $py) {
    Write-Host '找不到 Python 3.10 以上的版本。請先到 https://www.python.org/downloads/ 安裝，安裝時勾選「Add python.exe to PATH」，再執行一次 install.bat。'
    exit 1
}

if (-not (Test-Path (Join-Path $venv 'Scripts\python.exe'))) {
    Write-Host '建立 .venv …'
    $pyArgs = @($py | Select-Object -Skip 1) + @('-m', 'venv', $venv)
    & $py[0] @pyArgs
    if ($LASTEXITCODE) { throw '建立 .venv 失敗' }
}

$vpy = Join-Path $venv 'Scripts\python.exe'
Write-Host '安裝套件 …'
& $vpy -m pip install --disable-pip-version-check -q -r (Join-Path $dir 'requirements.txt')
if ($LASTEXITCODE) { throw '安裝套件失敗' }

Write-Host ''
Write-Host '安裝好了。接下來：'
Write-Host '  1. 點兩下 setup-tunnel.bat，設定手機要連的網址（需要一個在 Cloudflare 上的網域）'
Write-Host '  2. 點兩下 start.bat 啟動；要開機自動啟動就點 autostart-on.bat'
