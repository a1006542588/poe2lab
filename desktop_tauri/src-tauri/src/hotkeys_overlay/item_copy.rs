//! The optional CN copy shortcut uses the game's own copy, never a second
//! simulated chord. Observe only the sequence number until the user opts in
//! and the foreground game owns the newly written clipboard.
use super::{foreground, win32};
use std::{
    sync::atomic::{AtomicU32, Ordering},
    thread::sleep,
    time::Duration,
};
use windows::Win32::System::DataExchange::{GetClipboardOwner, GetClipboardSequenceNumber};

pub(super) fn sequence() -> u32 {
    unsafe { GetClipboardSequenceNumber() }
}

#[derive(Default)]
pub(super) struct Observer {
    last: Option<(usize, u32)>,
}

impl Observer {
    pub(super) fn observe(&mut self, game: Option<usize>, seq: u32) -> Option<u32> {
        let previous = self.last;
        self.last = game.map(|hwnd| (hwnd, seq));
        let (window, old) = previous?;
        (Some(window) == game && old != 0 && seq != 0 && old != seq).then_some(seq)
    }
}

fn valid_item(text: &str) -> bool {
    if text.len() > 64 * 1024 || !text.contains([':', '：']) {
        return false;
    }
    // Use the same patch-markup, invisible-character and separator cleanup
    // as the actual price parser. Unlike manual paste, reject chat prefixes.
    let item = crate::market_client::parse_item_clipboard(text);
    if !item.ok {
        return false;
    }
    let mut lines = item
        .raw_cleaned
        .lines()
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let (mut class, mut rarity, mut names) = (false, false, 0);
    while let Some(line) = lines.next() {
        if line == "--------" {
            return names > 0 && lines.any(|s| s != "--------");
        }
        if let Some((key, value)) = line.split_once([':', '：']) {
            if names != 0 || value.trim().is_empty() {
                return false;
            }
            let key = key
                .split_whitespace()
                .collect::<String>()
                .to_ascii_lowercase();
            match key.as_str() {
                "itemclass" | "物品类别" | "物品類別" | "物品分类" | "物品分類" | "物品种类"
                | "物品種類" | "物品类型" | "物品類型"
                    if !class =>
                {
                    class = true
                }
                "rarity" | "稀有度" if !rarity => rarity = true,
                _ => return false,
            }
        } else {
            if !(class || rarity)
                || names == 2
                || line.starts_with('@')
                || !line.chars().any(char::is_alphabetic)
            {
                return false;
            }
            names += 1;
        }
    }
    // Some items (e.g. uncut gems) have no properties section. Require a
    // complete class, known rarity and name rather than accepting a fragment.
    class && rarity && names > 0 && !item.rarity.is_empty()
}

fn game_owns(hwnd: usize, allow_ownerless: bool) -> bool {
    match unsafe { GetClipboardOwner() } {
        Ok(owner) => foreground::same_process(owner.0 as usize, hwnd),
        Err(_) => allow_ownerless,
    }
}

// Some clients call OpenClipboard(NULL). Only accept that case in the short
// window after an explicit, successful Ctrl+C request, never when observing.
fn read_game_item(hwnd: usize, seq: u32, requested: bool) -> Option<String> {
    if seq == 0
        || sequence() != seq
        || !game_owns(hwnd, requested)
        || foreground::game_window() != Some(hwnd)
    {
        return None;
    }
    let text = arboard::Clipboard::new().ok()?.get_text().ok()?;
    if sequence() != seq
        || !game_owns(hwnd, requested)
        || !valid_item(&text)
        || foreground::game_window() != Some(hwnd)
    {
        return None;
    }
    Some(text)
}

pub(super) fn copied(hwnd: usize, seq: u32, last_auto: &AtomicU32) -> Option<String> {
    if last_auto.load(Ordering::Acquire) == seq {
        return None;
    }
    for _ in 0..5 {
        if sequence() != seq || foreground::game_window() != Some(hwnd) {
            break;
        }
        if let Some(text) = read_game_item(hwnd, seq, false) {
            return Some(text);
        }
        sleep(Duration::from_millis(18));
    }
    None
}

pub(super) fn wait_released(hwnd: usize, allow_ctrl: bool) -> Result<(), String> {
    for _ in 0..45 {
        if foreground::game_window() != Some(hwnd) {
            return Err("已切离游戏，操作已取消。".into());
        }
        if ![0x10, 0x12, 0x5b, 0x5c].into_iter().any(win32::held)
            && (allow_ctrl || !win32::held(0x11))
        {
            return Ok(());
        }
        sleep(Duration::from_millis(10));
    }
    Err("请松开修饰键后再试。".into())
}

pub(super) fn capture(hwnd: usize, last_auto: &AtomicU32) -> Result<String, String> {
    if foreground::higher_integrity(hwnd) == Some(true) {
        return Err(
            "游戏权限高于工具。请在游戏中按 Ctrl+C 复制物品后粘贴，或开启国服复制联动。".into(),
        );
    }
    wait_released(hwnd, true)?;
    let before = sequence();
    if win32::held(0x11) {
        win32::send_keys(hwnd, &[(0x43, false), (0x43, true)])?;
    } else {
        win32::send_keys(
            hwnd,
            &[(0xa2, false), (0x43, false), (0x43, true), (0xa2, true)],
        )?;
    }
    for _ in 0..24 {
        sleep(Duration::from_millis(20));
        if foreground::game_window() != Some(hwnd) {
            return Err("已切离游戏，复制已取消。".into());
        }
        let seq = sequence();
        if seq != before && seq != 0 {
            if let Some(text) = read_game_item(hwnd, seq, true) {
                last_auto.store(seq, Ordering::Release);
                return Ok(text);
            }
        }
    }
    Err("未收到新的游戏物品。请确认已悬停，或在游戏中按 Ctrl+C 复制后粘贴。".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn copy_never_replays_a_previous_window_or_old_text() {
        let mut watcher = Observer::default();
        assert_eq!(watcher.observe(Some(42), 100), None);
        assert_eq!(watcher.observe(Some(42), 101), Some(101));
        assert_eq!(watcher.observe(Some(42), 101), None);
        assert_eq!(watcher.observe(None, 102), None);
        assert_eq!(watcher.observe(Some(42), 103), None);
        assert_eq!(watcher.observe(Some(90), 104), None);
        assert_eq!(watcher.observe(Some(90), 0), None);
        assert_eq!(watcher.observe(Some(90), 105), None);
    }

    #[test]
    fn only_real_item_shapes_are_accepted() {
        assert!(valid_item(
            "物品类别: 通货\r\n稀有度: 通货\r\n神圣石\r\n--------\r\n堆叠数量: 1/10"
        ));
        assert!(valid_item(
            "Item Class: Currency\nRarity: Currency\nExalted Orb\n--------\nStack Size: 3/20"
        ));
        for text in [
            "",
            "神圣石",
            "@From Foo: Rarity: Currency\n--------\nOrb",
            "Rarity: Currency\n--------\n",
        ] {
            assert!(!valid_item(text));
        }
    }

    #[test]
    fn accepts_complete_short_items_and_patched_spaced_headers() {
        for text in [
            "物品类别：可堆叠通货\n稀有度：通货\n未切割的精魂宝石（等级 20）",
            "Item Class: Currency\nRarity: Currency\nExalted Orb",
            "\u{feff}\u{e000}<white>{物 品 分 類}：通貨\r\n稀　有 度：通貨\r\n神聖石",
            "稀 有 度：通货\n神圣石\n--------\n堆叠数量: 1/10",
            "[2D] Item  Class: Currency\nRarity: Currency\nExalted Orb\n────────\nStack Size: 1/20",
        ] {
            assert!(valid_item(text), "{text}");
        }
    }

    #[test]
    fn rejects_truncated_headers_chat_and_properties_in_place_of_names() {
        for text in [
            "物品类别：通货\n稀 有 度：通货",
            "稀有度: 通货\n神圣石",
            "物品类型: 通货\n神圣石",
            "物品类别: 通货\n稀有度: \n神圣石\n--------\n堆叠数量: 1/10",
            "物品类别: 通货\n稀有度: 通货\n堆叠数量: 1/10",
            "物品类别: 通货\n稀有度: 通货\n神圣石\n--------\n--------",
            "物品类别: 通货\n稀有度: 通货\n--------\n堆叠数量: 1/10",
            "Item Class: Currency\nRarity: Currency\n@From Sample: hello",
            "Message\nItem Class: Currency\nRarity: Currency\nExalted Orb",
            "Rarity: Currency\nRarity: Currency\nExalted Orb\n--------\nStack Size: 1/20",
        ] {
            assert!(!valid_item(text), "{text}");
        }
    }
}
