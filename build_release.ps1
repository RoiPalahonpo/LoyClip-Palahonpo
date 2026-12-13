<#
一鍵打包 Windows 綠色懶人包（clip-bridge-portable-win64.zip）與一鍵安裝程式（clip-bridge-Setup.exe）。
使用獨立的 .build-venv，不會影響系統 Python 或本機其他專案。

用法：
  .\build_release.ps1
  .\build_release.ps1 -Version 1.0.0 -DownloadFreshCloudflared
#>
param(
    [string]$Version = "1.0.0",
    [switch]$DownloadFreshCloudflared
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root

$utf8NoBom = New-Object System.Text.UTF8Encoding $false
$venv = Join-Path $root ".build-venv"
$vpy = Join-Path $venv "Scripts\python.exe"

function Find-Python {
    foreach ($c in @(@('py', '-3'), @('python'))) {
        $exe = Get-Command $c[0] -ErrorAction SilentlyContinue
        if (-not $exe) { continue }
        $args2 = @($c | Select-Object -Skip 1) + @('-c', 'import sys; print(sys.version_info >= (3, 10))')
        $ok = & $exe.Source @args2 2>$null
        if ($ok -eq 'True') { return @($exe.Source) + @($c | Select-Object -Skip 1) }
    }
    throw "找不到 Python 3.10 以上版本"
}

if (-not (Test-Path $vpy)) {
    $py = Find-Python
    Write-Host "建立獨立打包環境 .build-venv …"
    $pyArgs = @($py | Select-Object -Skip 1) + @('-m', 'venv', $venv)
    & $py[0] @pyArgs
    if ($LASTEXITCODE) { throw "建立 .build-venv 失敗" }
}

Write-Host "安裝專案依賴與 PyInstaller …"
& $vpy -m pip install --disable-pip-version-check -q -r (Join-Path $root "requirements.txt") "pyinstaller>=6.10"
if ($LASTEXITCODE) { throw "安裝打包套件失敗" }

Write-Host "產生應用程式圖示 clip-bridge.ico …"
& $vpy -X utf8 -c "import appicon; img = appicon.draw(256); img.save('clip-bridge.ico', format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
if ($LASTEXITCODE) { throw "產生圖示失敗" }

# 準備官方原版 cloudflared.exe
$cfTarget = Join-Path $root "cloudflared.exe"
if ($DownloadFreshCloudflared -or -not (Test-Path $cfTarget)) {
    $localCf = $null
    if (-not $DownloadFreshCloudflared) {
        foreach ($p in @("${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe", "$env:ProgramFiles\cloudflared\cloudflared.exe")) {
            if (Test-Path $p) { $localCf = $p; break }
        }
    }
    if ($localCf) {
        Write-Host "複製本機官方 cloudflared.exe：$localCf"
        Copy-Item $localCf $cfTarget -Force
    } else {
        Write-Host "從 Cloudflare 官方 GitHub Releases 下載 cloudflared.exe …"
        $dlUrl = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
        Invoke-WebRequest -UseBasicParsing -Uri $dlUrl -OutFile $cfTarget
    }
}

Write-Host "執行自動化測試 …"
& $vpy -X utf8 (Join-Path $root "tests\test_sync.py")
if ($LASTEXITCODE) { throw "test_sync.py 失敗" }
& $vpy -X utf8 (Join-Path $root "tests\test_album.py")
if ($LASTEXITCODE) { throw "test_album.py 失敗" }
$testModes = Join-Path $root "tests\test_modes.py"
if (Test-Path $testModes) {
    & $vpy -X utf8 $testModes
    if ($LASTEXITCODE) { throw "test_modes.py 失敗" }
}

$appDisplayName = "洛伊剪貼簿 啪啦本舖"
Write-Host "使用 PyInstaller 打包 $appDisplayName.exe（--onedir）…"
if (Test-Path (Join-Path $root "build")) { Remove-Item (Join-Path $root "build") -Recurse -Force }
if (Test-Path (Join-Path $root "dist")) { Remove-Item (Join-Path $root "dist") -Recurse -Force }

& $vpy -m PyInstaller --noconfirm --clean --onedir --noconsole `
    --name $appDisplayName `
    --icon (Join-Path $root "clip-bridge.ico") `
    --contents-directory "_internal" `
    --collect-all pystray `
    --collect-all pillow_heif `
    (Join-Path $root "app.py")
if ($LASTEXITCODE) { throw "PyInstaller 打包失敗" }

$bundleDir = Join-Path $root "dist\$appDisplayName"
Copy-Item $cfTarget (Join-Path $bundleDir "cloudflared.exe") -Force
Copy-Item (Join-Path $root "LICENSE") (Join-Path $bundleDir "LICENSE.txt") -Force
Copy-Item (Join-Path $root "THIRD_PARTY_NOTICES.md") (Join-Path $bundleDir "THIRD_PARTY_NOTICES.md") -Force
Copy-Item (Join-Path $root "SECURITY.md") (Join-Path $bundleDir "SECURITY.md") -Force

$quickStart = @"
==========================================
  洛伊剪貼簿 啪啦本舖（快速開始）
  作者：啪啦本舖洛伊 · https://palahonpo.com/clip/
==========================================

【免費防盜賣聲明】
本工具由 啪啦本舖洛伊（Palahonpo.com）完全免費開源製作，嚴禁商業轉賣或收費！
如果您是花錢買來的代表遇到盜賣商，請立即要求退款並認明官網 palahonpo.com。

【三步馬上開始用】
1. 點兩下「洛伊剪貼簿 啪啦本舖.exe」啟動程式。
   （若 Windows 跳出藍色視窗「Windows 已保護您的電腦」，點「其他資訊」→「仍要執行」即可）
2. 瀏覽器會自動打開設定頁，等約 5～10 秒亮綠燈出現 QR 條碼。
3. 用手機相機掃條碼，選「這支手機改用網頁版」（最簡單），或照步驟 1～4 裝好 iPhone 捷徑就能互傳文字和圖片！

【三種模式怎麼選？】
- 免費臨時連線（預設）：免買網址、免註冊，4G/5G 也能連，最適合新手與網頁版。
- 家裡同 Wi-Fi 模式：免費且重開電腦網址不換，最適合綁定 iPhone 動作按鈕／背面輕點。
- 綁定自己的網址：有自己 Cloudflare 網域的進階玩家，設定頁輸入網址一鍵綁定。

【貼心小提醒】
- 關掉網頁後程式會在右下角系統匣繼續運作；想再叫出條碼，直接再點兩下 洛伊剪貼簿 啪啦本舖.exe 就行！
- 設定頁跟右下角圖示右鍵都能直接勾選「開機自動啟動」。
- 隱私與防毒驗證請看同資料夾的 SECURITY.md。
"@
[System.IO.File]::WriteAllText((Join-Path $bundleDir "快速開始.txt"), $quickStart, $utf8NoBom)

$zipPath = Join-Path $root "dist\LoyClip-Palahonpo-Portable.zip"
Write-Host "壓縮綠色免安裝懶人包：$zipPath …"
Compress-Archive -Path $bundleDir -DestinationPath $zipPath -Force

# 尋找 Inno Setup 編譯一鍵安裝檔
$iscc = $null
$cmd = Get-Command iscc -ErrorAction SilentlyContinue
if ($cmd) { $iscc = $cmd.Source }
if (-not $iscc) {
    foreach ($p in @(
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )) {
        if (Test-Path $p) { $iscc = $p; break }
    }
}

$setupPath = Join-Path $root "dist\LoyClip-Palahonpo-Setup.exe"
if ($iscc) {
    Write-Host "使用 Inno Setup 編譯一鍵安裝檔：$setupPath …"
    & $iscc "/DMyAppVersion=$Version" (Join-Path $root "installer.iss")
    if ($LASTEXITCODE) { throw "Inno Setup 編譯失敗" }
} else {
    Write-Host "提醒：本機未安裝 Inno Setup 6，已略過 LoyClip-Palahonpo-Setup.exe（綠色懶人包已產出）。"
}

# 產出 SHA256SUMS.txt（供網友核對檔案完整性）
$hashes = @()
foreach ($f in @($setupPath, $zipPath, (Join-Path $bundleDir "cloudflared.exe"))) {
    if (Test-Path $f) {
        $h = (Get-FileHash $f -Algorithm SHA256).Hash.ToLower()
        $name = Split-Path $f -Leaf
        $hashes += "$h  $name"
    }
}
$sumPath = Join-Path $root "dist\SHA256SUMS.txt"
[System.IO.File]::WriteAllText($sumPath, (($hashes -join "`n") + "`n"), $utf8NoBom)

Write-Host ""
Write-Host "=== 打包完成 ==="
Get-ChildItem (Join-Path $root "dist") -File | Select-Object Name, @{N='MB';E={[math]::Round($_.Length/1MB,2)}} | Format-Table -AutoSize
Write-Host "SHA-256 指紋（dist\SHA256SUMS.txt）："
$hashes | ForEach-Object { Write-Host "  $_" }
