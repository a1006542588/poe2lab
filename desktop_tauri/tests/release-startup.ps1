#requires -Version 7.4
# Verify both the scheduler and a frontend-initiated IPC call without logging
# in, registering any trade session, or pointing the app at the live gateway.
param([Parameter(Mandatory)][string]$Package, [switch]$CheckWindow, [switch]$CnSystemHotkeys)
$ErrorActionPreference = 'Stop'
$dir = (Resolve-Path -LiteralPath $Package).Path
$exe = Join-Path $dir 'PoE2LabOverlay.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Missing release binary' }
if (Get-Process -Name PoE2LabOverlay -ErrorAction SilentlyContinue) {
    throw 'Close the existing overlay first.'
}
if ($CnSystemHotkeys) {
    if (Get-Process -Name 'PathOfExile*','PoE2','PoE2Client' -ErrorAction SilentlyContinue) {
        throw 'Close the game before running the isolated hotkey test.'
    }
    # Inspect thread names of this test launch only. No key simulation, actual
    # game, clipboard observation, debugger or WebView debugging port needed.
    if (-not ('PreviewThreadName' -as [type])) {
        Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class PreviewThreadName {
    [DllImport("kernel32.dll")] static extern IntPtr OpenThread(uint rights, bool inherit, int tid);
    [DllImport("kernel32.dll")] static extern int GetThreadDescription(IntPtr h, out IntPtr ptr);
    [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr ptr);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    public static string Read(int tid) {
        IntPtr h = OpenThread(0x0800, false, tid); // THREAD_QUERY_LIMITED_INFORMATION
        if (h == IntPtr.Zero) return null;
        try {
            IntPtr name;
            if (GetThreadDescription(h, out name) < 0 || name == IntPtr.Zero) return null;
            try { return Marshal.PtrToStringUni(name); }
            finally { LocalFree(name); }
        } finally { CloseHandle(h); }
    }
}
'@
    }
}
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../target')).Path
$qa = Join-Path $root ('startup-test-' + [guid]::NewGuid().ToString('N'))
$profilePath = Join-Path $qa 'PoE2LabOverlay'
$null = New-Item -ItemType Directory -Path $profilePath
# Use valid realm-specific log names. A generic empty.txt triggers auto-detection
# and can unintentionally read the developer's installed game during this test.
$log = Join-Path $qa 'WeGame/PoE2/logs/Client_CN.txt'
$globalLog = Join-Path $qa 'steamapps/common/Path of Exile 2/logs/Client.txt'
$null = New-Item -ItemType Directory -Path (Split-Path $log), (Split-Path $globalLog) -Force
[IO.File]::WriteAllText($log, '')
[IO.File]::WriteAllText($globalLog, '')
$listen = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
$listen.Start()
$proc = $null
try {
    $settings = @{
        server_url = "http://127.0.0.1:$($listen.LocalEndpoint.Port)"
        hotkeys_enabled = $CnSystemHotkeys.IsPresent; onboarding_completed = $true; realm = 'cn'
        hotkeys_game_only = $true; cn_system_hotkeys = $true; cn_copy_action = 'off'
        client_txt_path = $log; client_txt_path_cn = $log; client_txt_path_global = $globalLog
        live_price_ticker = @{enabled = $false}
    }
    [IO.File]::WriteAllText((Join-Path $profilePath 'config.json'), ($settings | ConvertTo-Json -Depth 4))
    $envBlock = @{
        APPDATA = $qa; LOCALAPPDATA = $qa; WEBVIEW2_USER_DATA_FOLDER = (Join-Path $qa 'webview')
        NO_PROXY = 'localhost,127.0.0.1'; TEMP = $qa; TMP = $qa
    }
    $rates = @{divine_to_exalted = 100; divine_to_chaos = 20}
    $mock = @{
        ok = $true; source = 'poe.ninja'; league = 'TEST'; rates = $rates
        items = @(@{name_en = 'Fixture'; exalted = 10})
        cn_live = @{
            available = $true; provider = 'cn_live_api'; league = 'TEST_CN'; rates = $rates
            items = @(@{name_en = 'Fixture'; exalted = 23})
        }
        tablet_market = @{
            cn = @{realm = 'cn'; league = 'TEST_CN'; rates = $rates; affix_prices = @{}}
            global = @{realm = 'global'; league = 'TEST'; rates = $rates; affix_prices = @{}}
        }
    } | ConvertTo-Json -Depth 6 -Compress
    $proc = Start-Process -FilePath $exe -WindowStyle Hidden -WorkingDirectory $dir -PassThru -Environment $envBlock
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $frontend = $false
    $scheduler = $false
    while (!$proc.HasExited -and $clock.Elapsed.TotalSeconds -lt 30) {
        if (!$listen.Pending()) {
            if ($frontend -and $scheduler -and $clock.Elapsed.TotalSeconds -gt 6) { break }
            Start-Sleep -Milliseconds 100
            continue
        }
        $client = $listen.AcceptTcpClient()
        try {
            $stream = $client.GetStream()
            $stream.ReadTimeout = 2000
            $reader = [IO.StreamReader]::new($stream)
            $line = $reader.ReadLine()
            while ($reader.ReadLine()) {}
            $text = '{"ok":true,"version":"3.2.3"}'
            if ($line -match '^GET /api/market/prices') {
                $scheduler = $true
                $text = $mock
            }
            if ($line -match '^GET /api/workshop/desktop_manifest') { $frontend = $true }
            $body = [Text.Encoding]::UTF8.GetBytes($text)
            $headers = "HTTP/1.1 200 OK`r`nContent-Length: $($body.Length)`r`nContent-Type: application/json`r`nConnection: close`r`n`r`n"
            $stream.Write([Text.Encoding]::ASCII.GetBytes($headers))
            $stream.Write($body)
            $stream.Flush()
        } finally { $client.Dispose() }
    }
    $cache = Join-Path $profilePath 'market_cache.json'
    $saved = $false
    if (Test-Path -LiteralPath $cache) {
        $value = Get-Content -LiteralPath $cache -Raw -Encoding utf8 | ConvertFrom-Json -AsHashtable
        $saved = $value['items'][0]['exalted'] -eq 10 -and $value['cn_live']['items'][0]['exalted'] -eq 23
    }
    $alive = !$proc.HasExited
    Write-Output "Running=$alive; frontend IPC=$frontend; market sync=$scheduler; separate prices cached=$saved"
    if (!($alive -and $frontend -and $scheduler -and $saved)) { throw 'Incomplete release startup' }
    if ($CnSystemHotkeys) {
        $proc.Refresh()
        $names = @($proc.Threads | ForEach-Object { [PreviewThreadName]::Read($_.Id) })
        $owner = $names -contains 'poe2-hotkey-owner'
        $worker = $names -contains 'poe2-hotkey-action'
        $legacy = $names -contains 'poe2hk_ll'
        Write-Output "CN hotkey owner=$owner; action worker=$worker; legacy hook worker=$legacy"
        if (!$owner -or !$worker -or $legacy) { throw 'Unexpected CN hotkey backends' }
    }
    if ($CheckWindow) {
        & "$PSScriptRoot/window-restore.ps1" -AppProcess $proc -TestEnvironment $envBlock
    }
} finally {
    $listen.Stop()
    if ($null -ne $proc -and !$proc.HasExited) {
        $proc.Kill()
        $null = $proc.WaitForExit(3000)
    }
    # Only remove this run's temporary WebView profile under the local target.
    $actual = (Resolve-Path -LiteralPath $qa).Path
    if ($actual -eq $qa -and (Split-Path $actual -Parent) -eq $root -and
        (Split-Path $actual -Leaf) -match '^startup-test-[0-9a-f]{32}$' -and
        !(Get-Item -LiteralPath $actual).LinkType) {
        Start-Sleep -Milliseconds 800
        Remove-Item -LiteralPath $actual -Recurse -Force -ErrorAction SilentlyContinue
    }
}
