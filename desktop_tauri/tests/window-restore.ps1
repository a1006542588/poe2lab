# Run via release-startup.ps1 -CheckWindow on a Windows desktop. Only send
# commands to the test instance; no global mouse or keyboard input.
param(
    [Parameter(Mandatory)][Diagnostics.Process]$AppProcess,
    [Parameter(Mandatory)][hashtable]$TestEnvironment
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class WindowCheck {
    delegate bool Visitor(IntPtr hwnd, IntPtr data);
    [DllImport("user32")] static extern bool EnumWindows(Visitor callback, IntPtr data);
    [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int pid);
    [DllImport("user32", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr hwnd, StringBuilder text, int size);
    [DllImport("user32", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int size);
    [DllImport("user32")] public static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32")] public static extern bool IsZoomed(IntPtr hwnd);
    [DllImport("user32")] public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32")] public static extern bool IsWindowEnabled(IntPtr hwnd);
    [DllImport("user32")] public static extern IntPtr GetForegroundWindow();
    [StructLayout(LayoutKind.Sequential)] struct LastInput { public uint size, time; }
    [DllImport("user32")] static extern bool GetLastInputInfo(ref LastInput value);
    public static string Foreground(int pid) {
        var top = GetForegroundWindow();
        GetWindowThreadProcessId(top, out int owner);
        var input = new LastInput { size = 8 };
        GetLastInputInfo(ref input);
        return (top == IntPtr.Zero ? "none" : owner == pid ? "app" : "other") +
            " last input ms ago=" + unchecked((uint)Environment.TickCount - input.time);
    }
    [DllImport("user32")] static extern IntPtr SendMessageTimeout(IntPtr hwnd, int msg, IntPtr wp, IntPtr lp, uint flags, uint ms, out IntPtr result);
    [DllImport("user32")] static extern int GetMenuItemID(IntPtr menu, int index);
    public static int ShowCommand(int pid) {
        var hwnd = Find(pid, "#32768", "");
        if (hwnd == IntPtr.Zero || SendMessageTimeout(hwnd, 0x1e1, IntPtr.Zero, IntPtr.Zero, 2, 500, out var menu) == IntPtr.Zero)
            throw new InvalidOperationException("Tray menu unavailable");
        return GetMenuItemID(menu, 0);
    }
    [DllImport("user32")] static extern bool PostMessage(IntPtr hwnd, int msg, IntPtr wp, IntPtr lp);
    public static IntPtr Find(int pid, string cls, string title) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((hwnd, data) => {
            GetWindowThreadProcessId(hwnd, out int owner);
            if (owner != pid) return true;
            var text = new StringBuilder(256);
            GetClassName(hwnd, text, text.Capacity);
            if (cls != "" && text.ToString() != cls) return true;
            GetWindowText(hwnd, text, text.Capacity);
            if (title != "" && text.ToString() != title) return true;
            found = hwnd;
            return false;
        }, IntPtr.Zero);
        return found;
    }
    public static void Post(int pid, IntPtr hwnd, int msg, int wp, int lp) {
        GetWindowThreadProcessId(hwnd, out int owner);
        if (pid != owner || !PostMessage(hwnd, msg, (IntPtr)wp, (IntPtr)lp))
            throw new InvalidOperationException("Test window unavailable");
    }
}
'@
$main = [WindowCheck]::Find($AppProcess.Id, '', 'PoE2 Lab · 流放实验室 3.2.3')
$tray = [WindowCheck]::Find($AppProcess.Id, 'tray_icon_app', '')
if ($main -eq 0 -or $tray -eq 0) { throw "Missing main ($main) or tray ($tray) window" }

function Wait-State([string]$Step, [scriptblock]$Predicate) {
    $deadline = [datetime]::UtcNow.AddSeconds(4)
    do {
        Start-Sleep -Milliseconds 100
        if (& $Predicate) { Write-Output "PASS $Step"; return }
    } while (!$AppProcess.HasExited -and [datetime]::UtcNow -lt $deadline)
    throw "$Step failed: visible=$([WindowCheck]::IsWindowVisible($main)), minimized=$([WindowCheck]::IsIconic($main)), maximized=$([WindowCheck]::IsZoomed($main)), foreground=$([WindowCheck]::Foreground($AppProcess.Id)), menu=$([WindowCheck]::Find($AppProcess.Id,'#32768','') -ne 0)"
}

function Invoke-Button([string]$Name, [IntPtr]$Window = $main) {
    $root = [Windows.Automation.AutomationElement]::FromHandle($Window)
    $condition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty, $Name)
    $deadline = [datetime]::UtcNow.AddSeconds(5)
    do {
        $button = $root.FindFirst([Windows.Automation.TreeScope]::Descendants, $condition)
        if ($button) { break }
        Start-Sleep -Milliseconds 100
    } while ([datetime]::UtcNow -lt $deadline)
    if (!$button) { throw "WebView button missing: $Name" }
    $button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
}

$restored = {
    [WindowCheck]::IsWindowVisible($main) -and ![WindowCheck]::IsIconic($main) -and
        [WindowCheck]::IsWindowEnabled($main) -and [WindowCheck]::Find($AppProcess.Id, '#32768', '') -eq 0
}
$active = { (& $restored) -and [WindowCheck]::GetForegroundWindow() -eq $main }
Wait-State 'main ready' $restored
Invoke-Button '最小化'
Wait-State 'title bar minimizes to taskbar' {
    [WindowCheck]::IsWindowVisible($main) -and [WindowCheck]::IsIconic($main)
}
[WindowCheck]::Post($AppProcess.Id, $main, 0x112, 0xF120, 0) # SC_RESTORE
Wait-State 'system restore' $restored
Invoke-Button '最小化'
Wait-State 'minimize again' { [WindowCheck]::IsIconic($main) }
# tray-icon 0.27: WM_USER_TRAYICON = 6002, lParam = WM_LBUTTONUP.
[WindowCheck]::Post($AppProcess.Id, $tray, 6002, 0, 0x202)
Wait-State 'tray left click restores without opening a menu' $active
Invoke-Button '最小化'
Wait-State 'minimize before opening menu' { [WindowCheck]::IsIconic($main) }
Start-Sleep -Milliseconds 300
if (![WindowCheck]::IsIconic($main)) { throw 'Delayed activation reopened a minimized window' }
[WindowCheck]::Post($AppProcess.Id, $tray, 6002, 0, 0x205) # WM_RBUTTONUP
Wait-State 'right click opens the tray menu' { [WindowCheck]::Find($AppProcess.Id, '#32768', '') -ne 0 }
# Select the first command in this tray's menu, never the foreground app.
$cmd = [WindowCheck]::ShowCommand($AppProcess.Id)
if ($cmd -le 0) { throw "Invalid tray command: $cmd" }
Write-Output "Invoking tray command: $cmd"
[WindowCheck]::Post($AppProcess.Id, $tray, 0x1F, 0, 0) # WM_CANCELMODE
[WindowCheck]::Post($AppProcess.Id, $tray, 0x111, $cmd, 0) # WM_COMMAND
Wait-State 'tray menu restores on first selection' $active

$hideButton = '隐藏到系统托盘（左键点击托盘图标恢复）'
foreach ($i in 1..3) {
    Invoke-Button $hideButton
    Wait-State 'explicit hide removes taskbar entry' { ![WindowCheck]::IsWindowVisible($main) }
    [WindowCheck]::Post($AppProcess.Id, $tray, 6002, 0, 0x203) # WM_LBUTTONDBLCLK
    Wait-State 'tray double click restores' $active
    [WindowCheck]::Post($AppProcess.Id, $tray, 6002, 0, 0x202)
    Start-Sleep -Milliseconds 250
    Wait-State 'extra left click never hides the window' $active
}

Invoke-Button '最大化 / 还原'
Wait-State 'maximize' { [WindowCheck]::IsZoomed($main) }
Invoke-Button '最小化'
Wait-State 'minimize maximized window' { [WindowCheck]::IsIconic($main) }
[WindowCheck]::Post($AppProcess.Id, $tray, 6002, 0, 0x202)
Wait-State 'restore preserves maximized state' { (& $active) -and [WindowCheck]::IsZoomed($main) }
Invoke-Button '最大化 / 还原'
Wait-State 'restored WebView accepts button input' { (& $restored) -and ![WindowCheck]::IsZoomed($main) }

foreach ($buttonName in @('最小化', $hideButton)) {
    Invoke-Button $buttonName
    Wait-State "before relaunch: $buttonName" {
        if ($buttonName -eq '最小化') { return [WindowCheck]::IsIconic($main) }
        return ![WindowCheck]::IsWindowVisible($main)
    }
    $second = Start-Process -FilePath $AppProcess.Path -WorkingDirectory (Split-Path $AppProcess.Path -Parent) `
        -PassThru -WindowStyle Hidden -Environment $TestEnvironment
    try {
        if (!$second.WaitForExit(5000) -or $second.ExitCode -ne 0) { throw 'Second launch did not hand off' }
        Start-Sleep -Milliseconds 300
        Wait-State 'relaunch restores original window' $active
    } finally {
        if (!$second.HasExited) { $second.Kill(); $null = $second.WaitForExit(3000) }
    }
}

# The market overlay is a separate WebView. Exercise its main-window IPC and
# check that a hidden overlay doesn't keep a ghost tray alive on main close.
Invoke-Button '中文市集'
$marketTitle = 'PoE2 Lab · 游戏内中文市集 (Alt+S)'
Wait-State 'market window opens' {
    [WindowCheck]::IsWindowVisible([WindowCheck]::Find($AppProcess.Id, '', $marketTitle))
}
$market = [WindowCheck]::Find($AppProcess.Id, '', $marketTitle)
Invoke-Button '最小化'
Wait-State 'minimize with overlay open' { [WindowCheck]::IsIconic($main) }
Invoke-Button '主界面' $market
Wait-State 'market overlay restores main' $active
Invoke-Button '中文市集'
Wait-State 'market overlay hidden' { ![WindowCheck]::IsWindowVisible($market) }
Invoke-Button '退出程序'
if (!$AppProcess.WaitForExit(5000) -or $AppProcess.ExitCode -ne 0) { throw 'Main close left a background process or crashed' }
Write-Output 'PASS clean exit with hidden overlay'
