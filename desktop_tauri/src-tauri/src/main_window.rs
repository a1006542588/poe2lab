//! The main window is not a floating overlay. Never wait for overlay creation
//! or apply the overlays' click-through / skip-taskbar styles when waking it.
use tauri::{AppHandle, Manager, WebviewWindow};

pub const TRAY_ID: &str = "poe2lab-tray";

fn main_window(app: &AppHandle) -> Result<WebviewWindow, String> {
    app.get_webview_window("main")
        .ok_or_else(|| "主窗口已关闭".to_string())
}

pub fn show(app: &AppHandle, focus: bool) -> Result<(), String> {
    let window = main_window(app)?;
    // Visibility and minimization are independent on Windows. Show first:
    // restoring a hidden window while Tao still considers it hidden can hide
    // it again. Unminimize is a no-op for an already maximized window.
    window.show().map_err(|e| e.to_string())?;
    window.unminimize().map_err(|e| e.to_string())?;
    if focus {
        window.set_focus().map_err(|e| e.to_string())?;
        #[cfg(windows)]
        check_activation(window);
    }
    Ok(())
}

#[cfg(windows)]
fn check_activation(window: WebviewWindow) {
    use windows::Win32::UI::Input::KeyboardAndMouse::{
        GetLastInputInfo, IsWindowEnabled, LASTINPUTINFO,
    };
    use windows::Win32::UI::WindowsAndMessaging::{
        GetForegroundWindow, IsIconic, IsWindowVisible, SetForegroundWindow,
    };

    fn last_input_tick() -> Option<u32> {
        let mut info = LASTINPUTINFO {
            cbSize: std::mem::size_of::<LASTINPUTINFO>() as u32,
            ..Default::default()
        };
        unsafe { GetLastInputInfo(&mut info) }
            .as_bool()
            .then_some(info.dwTime)
    }

    // A pending hide animation/menu dismissal can take focus back after show.
    // Recheck once, never reshow a window or undo a subsequent user action.
    let Some(tick) = last_input_tick() else {
        return;
    };
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(std::time::Duration::from_millis(220)).await;
        let app = window.app_handle().clone();
        let _ = app.run_on_main_thread(move || {
            let Ok(hwnd) = window.hwnd() else { return };
            unsafe {
                if GetForegroundWindow() != hwnd
                    && IsWindowVisible(hwnd).as_bool()
                    && !IsIconic(hwnd).as_bool()
                    && IsWindowEnabled(hwnd).as_bool()
                    && last_input_tick() == Some(tick)
                {
                    let _ = SetForegroundWindow(hwnd);
                }
            }
        });
    });
}

pub fn wake(app: &AppHandle) {
    if let Err(error) = show(app, true) {
        eprintln!("唤回主窗口失败：{error}");
    }
}

pub fn hide(app: &AppHandle) -> Result<(), String> {
    let window = main_window(app)?;
    // If Windows couldn't create the tray icon, retain a taskbar entry.
    if app.tray_by_id(TRAY_ID).is_some() {
        window.hide()
    } else {
        window.minimize()
    }
    .map_err(|e| e.to_string())
}

fn should_hide(visible: bool, minimized: bool, foreground: bool) -> bool {
    visible && !minimized && foreground
}

pub fn toggle(app: &AppHandle) -> Result<bool, String> {
    let window = main_window(app)?;
    // The WebView may own keyboard focus while its top-level window is active.
    #[cfg(windows)]
    let foreground = window.hwnd().is_ok_and(|hwnd| {
        hwnd == unsafe { windows::Win32::UI::WindowsAndMessaging::GetForegroundWindow() }
    });
    #[cfg(not(windows))]
    let foreground = window.is_focused().unwrap_or(false);

    // A failed state query should err on the side of showing the window.
    if should_hide(
        window.is_visible().unwrap_or(false),
        window.is_minimized().unwrap_or(true),
        foreground,
    ) {
        hide(app)?;
        Ok(false)
    } else {
        show(app, true)?;
        Ok(true)
    }
}

// A second launch of the same local build/profile is another way to recover
// the main window. This event carries no arguments, paths or commands.
#[cfg(windows)]
pub mod relaunch {
    use std::hash::{DefaultHasher, Hash, Hasher};
    use std::os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle};
    use windows::core::HSTRING;
    use windows::Win32::Foundation::{GetLastError, ERROR_ALREADY_EXISTS, HANDLE, WAIT_OBJECT_0};
    use windows::Win32::System::Threading::{
        CreateEventW, SetEvent, WaitForSingleObject, INFINITE,
    };

    pub fn claim_or_wake() -> Result<Option<OwnedHandle>, Box<dyn std::error::Error>> {
        let mut key = DefaultHasher::new();
        std::env::current_exe()?.hash(&mut key);
        crate::config::get_data_dir().hash(&mut key);
        let name = HSTRING::from(format!(r"Local\PoE2Lab.Wake.{:016x}", key.finish()));
        // Auto-reset retains a signal received during startup until setup runs.
        let raw = unsafe { CreateEventW(None, false, false, &name)? };
        let existing = unsafe { GetLastError() } == ERROR_ALREADY_EXISTS;
        let event = unsafe { OwnedHandle::from_raw_handle(raw.0) };
        if existing {
            unsafe { SetEvent(raw)? };
            return Ok(None);
        }
        Ok(Some(event))
    }

    pub fn listen(app: tauri::AppHandle, event: OwnedHandle) -> std::io::Result<()> {
        std::thread::Builder::new()
            .name("poe2-window-wake".into())
            .spawn(move || {
                while unsafe { WaitForSingleObject(HANDLE(event.as_raw_handle()), INFINITE) }
                    == WAIT_OBJECT_0
                {
                    super::wake(&app);
                }
            })?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::should_hide;

    #[test]
    fn toggle_restores_minimized_even_if_windows_reports_visible_or_active() {
        assert!(!should_hide(true, true, false));
        assert!(!should_hide(true, true, true));
        assert!(!should_hide(false, true, false));
    }

    #[test]
    fn toggle_hides_only_the_active_main_window() {
        assert!(!should_hide(false, false, false));
        assert!(!should_hide(true, false, false));
        assert!(should_hide(true, false, true));
    }
}
