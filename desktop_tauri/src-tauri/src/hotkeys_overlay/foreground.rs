//! Shared foreground checks for the desktop dispatcher and overlay visibility.
//! Only inspect the current foreground window. Cache process evidence, never
//! the decision that a window is still in front.

#[cfg(any(windows, test))]
mod evidence {
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub(super) enum Image {
        Unknown,
        Other,
        Client { poe2_dir: bool },
    }

    pub(super) fn image(path: &str) -> Image {
        if path.is_empty() {
            return Image::Unknown;
        }
        let path = path.to_ascii_lowercase().replace('/', "\\");
        let Some((dir, exe)) = path.rsplit_once('\\') else {
            return Image::Other;
        };
        // The CN and standalone installations can both use PathOfExile_x64.exe.
        // Neither a launcher, a game assistant nor a prefix match is a client.
        if !matches!(
            exe,
            "pathofexile.exe"
                | "pathofexile_x64.exe"
                | "pathofexile_x64_kg.exe"
                | "pathofexilesteam.exe"
                | "pathofexile_x64steam.exe"
                | "pathofexileegs.exe"
                | "pathofexile_x64egs.exe"
                | "pathofexileepic.exe"
                | "pathofexile_x64epic.exe"
                | "poe2client.exe"
                | "poe2.exe"
        ) || dir.contains("(511)")
            || dir
                .split('\\')
                .any(|d| matches!(d, "path of exile" | "pathofexile" | "流放之路" | "poe1"))
        {
            return Image::Other;
        }
        let poe2_dir = dir.split('\\').any(|d| {
            matches!(
                d,
                "path of exile 2" | "pathofexile2" | "poe2" | "流放之路2" | "流放之路 2"
            ) || d.contains("降临")
                || d.contains("降臨")
        });
        Image::Client { poe2_dir }
    }

    pub(super) fn candidate(class: &str, title: &str) -> bool {
        let class = class.to_ascii_lowercase();
        if class.is_empty()
            || ["chrome", "mozilla", "webview", "wegame", "assistant", "cef"]
                .iter()
                .any(|&word| class.contains(word))
            || matches!(
                class.as_str(),
                "#32770"
                    | "cabinetwclass"
                    | "explorewclass"
                    | "applicationframewindow"
                    | "notepad"
                    | "consolewindowclass"
                    | "windows.ui.core.corewindow"
            )
        {
            return false;
        }
        if title.is_empty() {
            return class == "poewindowclass";
        }
        // Only a whole game title (optionally a renderer suffix), not a tab,
        // search result, launcher, AI assistant or trade UI mentioning the game.
        let title = title.to_ascii_lowercase().replace('：', ":");
        let title = title.trim();
        let game = [
            " (directx 12)",
            " (directx 11)",
            " (directx12)",
            " (directx11)",
            " (vulkan)",
            " (dx12)",
            " (dx11)",
        ]
        .iter()
        .find_map(|&suffix| title.strip_suffix(suffix))
        .unwrap_or(title);
        matches!(
            game,
            "path of exile 2"
                | "poe2"
                | "流放之路:降临"
                | "流放之路降临"
                | "流放之路:降臨"
                | "流放之路降臨"
                | "流放之路2"
                | "流放之路 2"
        )
    }

    pub(super) fn confirms(class: &str, title: &str, image: Image) -> bool {
        let native = class.eq_ignore_ascii_case("POEWindowClass");
        match image {
            Image::Other => false,
            Image::Unknown => native && !title.is_empty(),
            Image::Client { poe2_dir } => !title.is_empty() || (native && poe2_dir),
        }
    }
}

#[cfg(windows)]
mod platform {
    use super::evidence::{candidate, confirms, image, Image};
    use std::{
        sync::Mutex,
        time::{Duration, Instant},
    };
    use windows::{
        core::Owned,
        Win32::{
            Foundation::{HANDLE, HWND},
            Security::{
                GetSidSubAuthority, GetSidSubAuthorityCount, GetTokenInformation, IsValidSid,
                TokenIntegrityLevel, SECURITY_MAX_SID_SIZE, TOKEN_MANDATORY_LABEL, TOKEN_QUERY,
            },
            System::Threading::{
                GetCurrentProcess, OpenProcess, OpenProcessToken, PROCESS_QUERY_LIMITED_INFORMATION,
            },
            UI::WindowsAndMessaging::{
                GetAncestor, GetClassNameW, GetForegroundWindow, GetWindowTextW,
                GetWindowThreadProcessId, GA_ROOT,
            },
        },
    };

    fn pid(hwnd: usize) -> Option<u32> {
        if hwnd == 0 {
            return None;
        }
        let mut id = 0;
        let thread = unsafe { GetWindowThreadProcessId(HWND(hwnd as *mut _), Some(&mut id)) };
        (thread != 0 && id != 0).then_some(id)
    }

    pub(crate) fn same_process(a: usize, b: usize) -> bool {
        pid(a).is_some_and(|owner| pid(b) == Some(owner))
    }

    // One foreground client at a time. Store no titles, paths, handles or tokens.
    type Cache<T> = Mutex<Option<(usize, u32, Instant, T)>>;
    fn cached<T: Copy>(cache: &Cache<T>, hwnd: usize, pid: u32, query: impl FnOnce() -> T) -> T {
        let mut slot = cache.lock().unwrap_or_else(|e| e.into_inner());
        if let Some((window, owner, time, value)) = *slot {
            if window == hwnd && owner == pid && time.elapsed() < Duration::from_secs(10) {
                return value;
            }
        }
        let value = query();
        *slot = Some((hwnd, pid, Instant::now(), value));
        value
    }

    pub(crate) fn game_window() -> Option<usize> {
        static CACHE: Cache<Image> = Mutex::new(None);
        let fg = unsafe { GetForegroundWindow() };
        let raw = fg.0 as usize;
        let owner = pid(raw)?;
        if owner == std::process::id() {
            return None;
        }
        let root = unsafe { GetAncestor(fg, GA_ROOT) };
        if root != fg && pid(root.0 as usize) != Some(owner) {
            return None;
        }
        let mut class = [0u16; 128];
        let mut title = [0u16; 256];
        let cl = unsafe { GetClassNameW(root, &mut class) };
        if cl <= 0 {
            return None;
        }
        let tl = unsafe { GetWindowTextW(root, &mut title) };
        let class = String::from_utf16_lossy(&class[..cl as usize]);
        let title = String::from_utf16_lossy(&title[..tl.max(0) as usize]);
        let title = title.trim();
        if !candidate(&class, title) {
            return None;
        }
        let identity =
            cached(
                &CACHE,
                raw,
                owner,
                || match crate::game_detect::query_process_alive_and_path(owner) {
                    Some((true, path)) => image(&path),
                    Some((false, _)) => Image::Other,
                    None => Image::Unknown,
                },
            );
        (confirms(&class, title, identity)
            && unsafe { GetForegroundWindow() } == fg
            && pid(raw) == Some(owner))
        .then_some(raw)
    }

    // The ordinary hotkeys follow the game. The opt-in automatic copy action
    // must not submit an international client's clipboard to the CN market.
    pub(crate) fn cn_copy_window(hwnd: usize) -> bool {
        static CACHE: Cache<bool> = Mutex::new(None);
        let Some(owner) = pid(hwnd) else { return false };
        cached(&CACHE, hwnd, owner, || {
            if let Some((true, path)) = crate::game_detect::query_process_alive_and_path(owner) {
                if let Some(dir) = std::path::Path::new(&path)
                    .parent()
                    .and_then(|p| p.to_str())
                {
                    match crate::game_detect::classify_poe2_dir_realm(dir) {
                        "cn" => return true,
                        "global" => return false,
                        _ => {}
                    }
                }
            }
            // A higher-integrity process may not expose its executable path.
            // This is called only for a previously verified game window.
            let mut title = [0u16; 256];
            let n = unsafe { GetWindowTextW(HWND(hwnd as *mut _), &mut title) };
            let text = String::from_utf16_lossy(&title[..n.max(0) as usize]);
            text.contains("降临") || text.contains("降臨")
        })
    }

    fn integrity(process: HANDLE) -> Option<u32> {
        // TokenIntegrityLevel returns a label and its variable-length SID in the
        // same buffer. Keep the label aligned and the SID alive through the read.
        #[repr(C)]
        struct Buffer {
            label: TOKEN_MANDATORY_LABEL,
            sid: [u8; SECURITY_MAX_SID_SIZE as usize],
        }
        let mut info = Buffer {
            label: TOKEN_MANDATORY_LABEL::default(),
            sid: [0; SECURITY_MAX_SID_SIZE as usize],
        };
        let mut token = HANDLE::default();
        let mut returned = 0;
        unsafe {
            OpenProcessToken(process, TOKEN_QUERY, &mut token).ok()?;
            let token = Owned::new(token);
            GetTokenInformation(
                *token,
                TokenIntegrityLevel,
                Some(std::ptr::addr_of_mut!(info).cast()),
                std::mem::size_of::<Buffer>() as u32,
                &mut returned,
            )
            .ok()?;
            let sid = info.label.Label.Sid;
            if sid.0.is_null() || !IsValidSid(sid).as_bool() {
                return None;
            }
            let count = *GetSidSubAuthorityCount(sid).as_ref()?;
            GetSidSubAuthority(sid, count.checked_sub(1)? as u32)
                .as_ref()
                .copied()
        }
    }

    pub(crate) fn higher_integrity(hwnd: usize) -> Option<bool> {
        static CACHE: Cache<Option<bool>> = Mutex::new(None);
        let owner = pid(hwnd)?;
        let higher = cached(&CACHE, hwnd, owner, || unsafe {
            let process =
                Owned::new(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, owner).ok()?);
            Some(integrity(*process)? > integrity(GetCurrentProcess())?)
        });
        higher.filter(|_| pid(hwnd) == Some(owner))
    }
}

#[cfg(windows)]
pub(super) use platform::{cn_copy_window, game_window, higher_integrity, same_process};

#[cfg(not(windows))]
pub(super) fn game_window() -> Option<usize> {
    None
}

#[cfg(not(windows))]
pub(super) fn higher_integrity(_: usize) -> Option<bool> {
    None
}

#[cfg(not(windows))]
pub(super) fn same_process(_: usize, _: usize) -> bool {
    false
}

#[cfg(test)]
mod tests {
    use super::evidence::{candidate, confirms, image};

    const NATIVE: &str = "POEWindowClass";
    const CN: &str = r"D:\WeGameApps\rail_apps\流放之路：降临\PathOfExile_x64.exe";

    fn accepts(class: &str, title: &str, path: &str) -> bool {
        candidate(class, title) && confirms(class, title, image(path))
    }

    #[test]
    fn native_and_alternate_clients_require_two_matching_signals() {
        assert!(accepts(NATIVE, "流放之路：降临", CN));
        assert!(accepts("Renderer", "流放之路:降临", CN));
        assert!(accepts(NATIVE, "流放之路 2", ""));
        assert!(!accepts("Renderer", "流放之路：降临", ""));
        assert!(accepts(NATIVE, "", CN));
        assert!(!accepts(NATIVE, "", r"D:\Games\PathOfExile_x64.exe"));
        assert!(!accepts(NATIVE, "", ""));
        for exe in [
            "PathOfExile.exe",
            "PathOfExile_x64.exe",
            "PathOfExileSteam.exe",
            "PathOfExile_x64Steam.exe",
            "PathOfExileEGS.exe",
            "PathOfExile_x64Epic.exe",
        ] {
            assert!(accepts(
                "Renderer",
                "Path of Exile 2 (Vulkan)",
                &format!("D:/Games/{exe}")
            ));
        }
    }

    #[test]
    fn rejects_old_game_browsers_launcher_market_and_assistants() {
        for path in [
            r"D:\Path of Exile\PathOfExile_x64.exe",
            r"D:\WeGameApps\rail_apps\流放之路(511)\PathOfExile_x64.exe",
            r"D:\WeGame\WeGame.exe",
            r"D:\Games\PathOfExileLauncher.exe",
            r"D:\Games\PoE2Assistant.exe",
            r"D:\Games\chrome.exe",
            r"D:\Games\PoE2LabOverlay.exe",
        ] {
            assert!(!accepts(NATIVE, "流放之路：降临", path));
        }
        for title in [
            "Path of Exile",
            "流放之路",
            "流放之路：降临 AI 助手",
            "交易 - 流放之路2",
            "Path of Exile 2 - Google Chrome",
            "流放之路2 市集",
        ] {
            assert!(!accepts(NATIVE, title, CN));
        }
        for class in [
            "Chrome_WidgetWin_1",
            "MozillaWindowClass",
            "WeGame",
            "AIAssistant",
            "#32770",
        ] {
            assert!(!accepts(class, "流放之路：降临", CN));
        }
    }
}
