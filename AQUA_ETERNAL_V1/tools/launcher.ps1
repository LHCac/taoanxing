# AQUA ETERNAL 永恆之藍 ── Windows 一鍵啟動（由 AQUA_ETERNAL_WINDOWS.bat 呼叫，相容內建的 PowerShell 5.1）
param([string]$Action = "")
$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$Root   = Split-Path -Parent $PSScriptRoot
$PyFile = Join-Path $Root "aqua_eternal.py"
$Blend  = Join-Path $Root "AQUA_ETERNAL_V1.blend"
$Output = Join-Path $Root "output"
$Memo   = Join-Path $Root "blender_path.txt"
$Oldest = [version]"4.5.0"

function Get-BlenderVersion([string]$Exe) {
    # 先看檔案內建版本，看不到（例如商店版捷徑）就直接詢問 Blender
    try {
        $v = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($Exe)
        if ($v.FileMajorPart -gt 0) { return [version]("{0}.{1}.{2}" -f $v.FileMajorPart, $v.FileMinorPart, $v.FileBuildPart) }
    } catch { }
    try {
        $line = "$(& $Exe --version | Select-Object -First 1)"
        if ($line -match "Blender (\d+)\.(\d+)\.(\d+)") { return [version]("{0}.{1}.{2}" -f $Matches[1], $Matches[2], $Matches[3]) }
    } catch { }
    return [version]"0.0.0"
}

function Find-Blender {
    # 順序：自己指定的路徑 → 已安裝的最新版本
    $chosen = @()
    if (Test-Path -LiteralPath $Memo) { $chosen += "$(Get-Content -LiteralPath $Memo -TotalCount 1 -Encoding UTF8)".Trim().Trim('"') }
    if ($env:BLENDER) { $chosen += $env:BLENDER }
    foreach ($p in $chosen) { if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) { return $p } }

    $found = @()
    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, "$env:LOCALAPPDATA\Programs", "D:\Program Files", "D:")) {
        if (-not $base) { continue }
        foreach ($sub in @("Blender Foundation\Blender*\blender.exe", "Steam\steamapps\common\Blender\blender.exe", "SteamLibrary\steamapps\common\Blender\blender.exe")) {
            $found += @(Get-Item -Path "$base\$sub" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
        }
    }
    $found += @(Get-Command "blender" -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $best = ""; $bestVersion = [version]"0.0.0"
    foreach ($p in ($found | Select-Object -Unique)) {
        $v = Get-BlenderVersion $p
        if ($v -gt $bestVersion) { $best = $p; $bestVersion = $v }
    }
    return $best
}

function Request-Blender {
    Write-Host ""
    Write-Host "  找不到 Blender。請到 https://www.blender.org/download/ 安裝（免費），再重新執行。" -ForegroundColor Yellow
    Write-Host "  若已安裝在其他位置：把 blender.exe 拖進這個視窗，按 Enter。" -ForegroundColor Yellow
    $p = "$(Read-Host '  直接按 Enter 則開啟下載網頁')".Trim().Trim('"')
    if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) {
        Set-Content -LiteralPath $Memo -Value $p -Encoding UTF8
        return $p
    }
    Start-Process "https://www.blender.org/download/"
    return ""
}

function Invoke-Aqua([string[]]$Arguments) {
    & $Blender -b --factory-startup --python-exit-code 1 -P $PyFile -- @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Blender 回報錯誤（代碼 $LASTEXITCODE），原因請看上方訊息。" }
}

function Start-Task([string]$Name) {
    switch ($Name) {
        "open" {
            if (-not (Test-Path -LiteralPath $Blend)) { Invoke-Aqua @("build") }
            Start-Process -FilePath $Blender -ArgumentList ('"{0}" -P "{1}" -- open' -f $Blend, $PyFile)
            Write-Host "  Blender 開啟中：右側 AQUA ETERNAL 面板可切換鏡位。" -ForegroundColor Cyan
        }
        "preview" { Invoke-Aqua @("still", "--quality", "preview"); Invoke-Item -LiteralPath (Join-Path $Output "preview") }
        "final"   { Invoke-Aqua @("still", "--quality", "final"); Invoke-Item -LiteralPath (Join-Path $Output "final") }
        "360"     { Invoke-Aqua @("turntable"); Invoke-Item -LiteralPath (Join-Path $Output "360\view360.html") }
        "rebuild" { Invoke-Aqua @("build", "--rebuild") }
        default   { throw "沒有這個選項：$Name（可用 open / preview / final / 360 / rebuild）" }
    }
}

$Blender = Find-Blender
if (-not $Blender) { $Blender = Request-Blender }
if (-not $Blender) { exit 1 }
$Version = Get-BlenderVersion $Blender
if ($Version -lt $Oldest) {
    Write-Host "  目前的 Blender 是 $Version，本專案需要 4.5 以上（建議 5.2 LTS 或更新）：https://www.blender.org/download/" -ForegroundColor Yellow
    exit 1
}
try {
    # 長時間渲染時不讓電腦自動睡眠（關閉視窗後自動恢復）
    $power = Add-Type -Name Power -Namespace Aqua -PassThru -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
    [void]$power::SetThreadExecutionState([uint32]2147483649)
} catch { }

if ($Action) {
    try { Start-Task $Action } catch { Write-Host "  $($_.Exception.Message)" -ForegroundColor Red; exit 1 }
    exit 0
}

$menu = @{ "1" = "open"; "2" = "preview"; "3" = "final"; "4" = "360"; "5" = "rebuild"; "" = "final" }
while ($true) {
    Write-Host ""
    Write-Host "  AQUA ETERNAL 永恆之藍" -ForegroundColor Cyan -NoNewline
    Write-Host "    Blender $Version"
    Write-Host "  ────────────────────────────────────────"
    Write-Host "   1  開啟 3D 場景（切換鏡位、360° 觀看、編輯）"
    Write-Host "   2  快速預覽　五個鏡位 1280×720"
    Write-Host "   3  正式渲染　五個鏡位 4K"
    Write-Host "   4  360° 環繞　120 張＋網頁檢視器（可中斷後接續）"
    Write-Host "   5  重建場景　套用新參數，原檔自動備份"
    Write-Host "   0  離開"
    $pick = "$(Read-Host '  輸入數字後按 Enter（直接按 Enter = 3 正式渲染）')".Trim()
    if ($pick -eq "0") { exit 0 }
    if (-not $menu.ContainsKey($pick)) { continue }
    try { Start-Task $menu[$pick] } catch { Write-Host "  $($_.Exception.Message)" -ForegroundColor Red }
}
