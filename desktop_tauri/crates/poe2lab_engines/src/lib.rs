//! PoE2 Lab 1.0 Pure Rust Domain Engines.
//!
//! 100% clean-room, self-contained Rust engines powering:
//! - [`filter_engine`]: PoE2 1.0 Loot Filter Studio (8 presets × 6 themes, 12 shapes, 70-class linter, simulator, external importer).
//! - [`font_vfx_engine`]: Custom Font SFNT parser, dynamic `cmap` T→S remapper, UTF-16LE XML patcher, real 1.0 INI perf & VFX simplifier.
//! - [`patch_engine`]: Client patch orchestrator, 5-tier HEX price engine, 8-tablet `.it`/`.csd` isolator, 9-pack `.datc64` QOL, DDS icon stamper.
//! - [`expedition_advisor`]: Expedition remnant detonation optimizer, 33-rune synergy advisor, Win32 capture & vision payload builder.
//! - [`affix_encyclopedia`]: Sub-millisecond 5-axis PoE2 1.0 offline affix & weight encyclopedia (`Ctrl+K`).

pub mod affix_encyclopedia;
pub mod expedition_advisor;
pub mod filter_engine;
pub mod font_vfx_engine;
pub mod local_patches;
pub mod patch_engine;
