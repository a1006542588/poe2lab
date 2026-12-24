#requires -Version 7.4
# Verify both the scheduler and a frontend-initiated IPC call without logging
# in, registering any trade session, or pointing the app at the live gateway.
param([Parameter(Mandatory)][string]$Package, [switch]$CheckWindow)
$ErrorActionPreference = 'Stop'
$dir = (Resolve-Path -LiteralPath $Package).Path
$exe = Join-Path $dir 'PoE2LabOverlay.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Missing release binary' }
if (Get-Process -Name PoE2LabOverlay -ErrorAction SilentlyContinue) {
    throw 'Close the existing overlay first.'
}
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../target')).Path
$qa = Join-Path $root ('startup-test-' + [guid]::NewGuid().ToString('N'))
$profilePath = Join-Path $qa 'PoE2LabOverlay'
$null = New-Item -ItemType Directory -Path $profilePath
$log = Join-Path $qa 'empty.txt'
[IO.File]::WriteAllText($log, '')
$listen = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
$listen.Start()
$proc = $null
try {
    $settings = @{
        server_url = "http://127.0.0.1:$($listen.LocalEndpoint.Port)"
        hotkeys_enabled = $false; onboarding_completed = $true; realm = 'cn'
        client_txt_path = $log; client_txt_path_cn = $log; client_txt_path_global = $log
        live_price_ticker = @{enabled = $false}
    }
    [IO.File]::WriteAllText((Join-Path $profilePath 'config.json'), ($settings | ConvertTo-Json -Depth 4))
    $envBlock = @{
        APPDATA = $qa; LOCALAPPDATA = $qa; WEBVIEW2_USER_DATA_FOLDER = (Join-Path $qa 'webview')
        NO_PROXY = 'localhost,127.0.0.1'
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
            $text = '{"ok":true,"version":"3.1.1"}'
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
