param([ValidateSet('install', 'uninstall', 'start')][string]$Action = 'start')
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$pyw = Join-Path $dir '.venv\Scripts\pythonw.exe'
$app = Join-Path $dir 'app.py'
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) '手機剪貼簿同步.lnk'

if (-not (Test-Path $pyw)) {
    Write-Host '還沒安裝：先點兩下 install.bat'
    exit 1
}

function Test-Running {
    $p = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine.Contains($app) }
    return [bool]$p
}

function Start-Bridge {
    if (Test-Running) { Write-Host '剪貼簿同步已經在執行（看右下角系統匣）'; return }
    Start-Process -FilePath $pyw -ArgumentList ('"' + $app + '"') -WorkingDirectory $dir
    Write-Host '已啟動，右下角系統匣會出現咖啡色的圖示'
}

switch ($Action) {
    'install' {
        $ws = New-Object -ComObject WScript.Shell
        $s = $ws.CreateShortcut($lnk)
        $s.TargetPath = $pyw
        $s.Arguments = '"' + $app + '"'
        $s.WorkingDirectory = $dir
        $s.Description = '手機剪貼簿同步'
        $s.Save()
        Write-Host "已設定開機自動啟動：$lnk"
        Start-Bridge
    }
    'uninstall' {
        if (Test-Path $lnk) { Remove-Item $lnk; Write-Host '已取消開機自動啟動（程式本身沒關，要關請在系統匣圖示按右鍵 → 結束）' }
        else { Write-Host '本來就沒有設定開機自動啟動' }
    }
    'start' { Start-Bridge }
}
