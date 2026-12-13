<#
設定 Cloudflare Tunnel，讓手機從外面用 https://你的網址 連到這台電腦。
需要：一個已經放在 Cloudflare 上的網域，以及 cloudflared（winget install --id Cloudflare.cloudflared）。

做的事：
  1. 還沒登入過就執行 cloudflared tunnel login（會開瀏覽器，由你自己登入 Cloudflare、選網域）
  2. 找名稱是 -TunnelName 的 tunnel，沒有就建立
  3. 把 -Hostname 指到這個 tunnel（cloudflared tunnel route dns）
  4. 在程式資料夾寫 tunnel.yml，並把網址寫進 config.json

用法：
  .\setup-tunnel.ps1 -Hostname clip.example.com
  不給 -Hostname 會用問的。-DataDir 要和 app.py 的 --data-dir 一樣（預設是這個資料夾）。
#>
param(
    [string]$Hostname,
    [string]$TunnelName = 'clip-bridge',
    [string]$DataDir = '',
    [string]$Cloudflared = '',
    [string]$CloudflaredDir = (Join-Path $env:USERPROFILE '.cloudflared')
)
$ErrorActionPreference = 'Stop'
if (-not $DataDir) { $DataDir = $PSScriptRoot }
$utf8 = New-Object System.Text.UTF8Encoding $false   # 不加 BOM，Python 才讀得懂

function Find-Cloudflared {
    if ($Cloudflared) { return $Cloudflared }
    $c = Get-Command cloudflared -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($p in @("${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe", "$env:ProgramFiles\cloudflared\cloudflared.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

function Get-Tunnel($cf, $name) {
    $json = & $cf tunnel list --output json
    if ($LASTEXITCODE) { throw '讀不到 tunnel 清單（cloudflared tunnel list 失敗）' }
    # Windows PowerShell 5.1 會把整個 JSON 陣列當成一個物件傳下來，用 ForEach-Object 展開
    $all = @((($json -join "`n") | ConvertFrom-Json) | ForEach-Object { $_ })
    return $all | Where-Object { $_.name -eq $name } | Select-Object -First 1
}

if (-not $Hostname) { $Hostname = Read-Host '手機要連的網址（例如 clip.example.com，網域要已經在 Cloudflare）' }
$Hostname = $Hostname.Trim().ToLower() -replace '^https?://', '' -replace '/.*$', ''
if ($Hostname -notmatch '^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$') { throw "網址格式不對：$Hostname" }

$cf = Find-Cloudflared
if (-not $cf) {
    Write-Host '找不到 cloudflared。請先在 PowerShell 執行：winget install --id Cloudflare.cloudflared'
    Write-Host '裝好後重新開一個視窗，再執行這個腳本。'
    exit 1
}

if (-not (Test-Path (Join-Path $CloudflaredDir 'cert.pem'))) {
    Write-Host '第一次使用：接下來會開瀏覽器，請登入 Cloudflare 並選擇網址所在的網域，完成後回到這裡。'
    & $cf tunnel login
    if ($LASTEXITCODE) { throw 'Cloudflare 登入沒有完成' }
}

$t = Get-Tunnel $cf $TunnelName
if (-not $t) {
    Write-Host "建立 tunnel：$TunnelName"
    & $cf tunnel create $TunnelName | Out-Host
    if ($LASTEXITCODE) { throw '建立 tunnel 失敗' }
    $t = Get-Tunnel $cf $TunnelName
    if (-not $t) { throw '建好了卻在清單裡找不到，請再執行一次' }
} else {
    Write-Host "沿用已經有的 tunnel：$TunnelName"
}
$id = $t.id
$cred = Join-Path $CloudflaredDir "$id.json"
if (-not (Test-Path $cred)) {
    throw "找不到這個 tunnel 的憑證（$cred）：它可能是在別台電腦建立的。請用 -TunnelName 換一個新名稱再執行。"
}

Write-Host "把 $Hostname 指到 tunnel …"
& $cf tunnel route dns $TunnelName $Hostname | Out-Host
if ($LASTEXITCODE) {
    Write-Host "注意：DNS 沒有設成功。如果 $Hostname 已經有別的 DNS 紀錄，請到 Cloudflare 後台刪掉或改用別的網址，再執行一次。"
}

# config.json：保留原本的設定，只改網址和 tunnel 名稱
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
$cfgPath = Join-Path $DataDir 'config.json'
$cfg = [ordered]@{}
if (Test-Path $cfgPath) {
    $old = [System.IO.File]::ReadAllText($cfgPath, $utf8) | ConvertFrom-Json
    foreach ($p in $old.PSObject.Properties) { $cfg[$p.Name] = $p.Value }
}
$cfg['hostname'] = $Hostname
$cfg['tunnel_name'] = $TunnelName
$port = 8790
if ($cfg.Contains('public_port') -and $cfg['public_port']) { $port = [int]$cfg['public_port'] }
[System.IO.File]::WriteAllText($cfgPath, (($cfg | ConvertTo-Json) + "`n"), $utf8)

$yml = @"
tunnel: $id
credentials-file: $cred
ingress:
  - hostname: $Hostname
    service: http://127.0.0.1:$port
  - service: http_status:404
"@
[System.IO.File]::WriteAllText((Join-Path $DataDir 'tunnel.yml'), ($yml + "`n"), $utf8)

Write-Host ''
Write-Host "完成：手機會連到 https://$Hostname"
Write-Host '如果程式已經在執行，請在系統匣圖示按右鍵「結束」再重新啟動（start.bat）。'
