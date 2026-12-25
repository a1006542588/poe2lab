//! AO v3: locate cosmetic sections, never reserialize the surrounding animation.
use super::AoTrimConfig;
use serde_json::Value;
use std::ops::Range;

fn has_warning(lower: &str) -> bool {
    [
        "telegraph",
        "warning",
        "hazard",
        "danger",
        "countdown",
        "hostile",
        "enemy",
        "预警",
        "危险",
    ]
    .iter()
    .any(|word| lower.contains(word))
}

fn protected_text(text: &str) -> bool {
    let lower = text.to_ascii_lowercase();
    has_warning(&lower) || (lower.contains(['/', '\\', '.']) && super::protected_vfx_path(&lower))
}

// Embedded animation JSON can contain escaped paths, so inspect decoded strings too.
fn protected_json(value: &Value) -> bool {
    match value {
        Value::String(s) => protected_text(s),
        Value::Array(a) => a.iter().any(protected_json),
        Value::Object(o) => o.values().any(protected_json),
        _ => false,
    }
}

fn cosmetic_events(value: &Value, expected: &str) -> bool {
    value.as_array().is_some_and(|animations| {
        animations.iter().all(|animation| {
            animation.as_object().is_some_and(|o| o.len() == 2)
                && animation["name"].is_string()
                && animation["events"].as_array().is_some_and(|events| {
                    events.iter().all(|event| {
                        event["type"] == expected
                            && event.as_object().is_some_and(|o| {
                                o.iter().all(|(key, value)| match value {
                                    Value::Object(_) | Value::Null => false,
                                    Value::Array(size) => {
                                        key == "size" && size.iter().all(Value::is_number)
                                    }
                                    _ => true,
                                })
                            })
                    })
                })
        })
    })
}

struct Parser<'a> {
    text: &'a str,
    pos: usize,
    cuts: Vec<Range<usize>>,
}

impl<'a> Parser<'a> {
    fn peek(&mut self) -> Option<u8> {
        let bytes = self.text.as_bytes();
        while bytes.get(self.pos).is_some_and(u8::is_ascii_whitespace) {
            self.pos += 1;
        }
        bytes.get(self.pos).copied()
    }

    fn word(&mut self) -> Option<&'a str> {
        self.peek()?;
        let start = self.pos;
        while self
            .text
            .as_bytes()
            .get(self.pos)
            .is_some_and(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-' | b'+'))
        {
            self.pos += 1;
        }
        (self.pos > start).then_some(&self.text[start..self.pos])
    }

    fn quoted(&mut self) -> Option<&'a str> {
        let delimiter = self.peek()?;
        if !matches!(delimiter, b'\'' | b'"') {
            return None;
        }
        self.pos += 1;
        let start = self.pos;
        let mut escaped = false;
        for &byte in &self.text.as_bytes()[start..] {
            self.pos += 1;
            if !escaped && byte == delimiter {
                return Some(&self.text[start..self.pos - 1]);
            }
            if delimiter == b'"' && matches!(byte, b'\r' | b'\n') {
                return None;
            }
            escaped = !escaped && byte == b'\\';
        }
        None
    }

    // Scripts are opaque. Never interpret names in script bodies as AO sections.
    fn script(&mut self) -> Option<()> {
        let mut stack = Vec::new();
        loop {
            match self.peek()? {
                b'"' => {
                    if protected_text(self.quoted()?) {
                        return None;
                    }
                    continue;
                }
                b'{' => stack.push(b'}'),
                b'(' => stack.push(b')'),
                b'[' => stack.push(b']'),
                end @ (b'}' | b')' | b']') => (stack.pop()? == end).then_some(())?,
                b'\'' | b'#' | 128..=255 => return None,
                b'/' if matches!(self.text.as_bytes().get(self.pos + 1), Some(b'/' | b'*')) => {
                    return None
                }
                _ => {}
            }
            self.pos += 1;
            if stack.is_empty() {
                return Some(());
            }
        }
    }

    fn assignment(&mut self, key: &str, target: Option<&str>) -> Option<()> {
        if let Some(kind) = target {
            let known = match kind {
                "ScreenShakeEventType" => {
                    matches!(key, "amplitude" | "duration" | "frequency" | "intensity")
                }
                "WindEventType" => matches!(key, "strength" | "duration" | "speed"),
                "TrailsEffectEventType" => key == "continuous_effect",
                "LightStateEventType" => matches!(
                    key,
                    "light"
                        | "usage_frequency"
                        | "state"
                        | "colour"
                        | "position"
                        | "radius"
                        | "penumbra_dist"
                        | "penumbra_radius"
                        | "default_state"
                ),
                _ => false,
            };
            if key == "animations" {
                (self.peek()? == b'\'').then_some(())?;
            } else if !known {
                return None;
            }
        }
        match self.peek()? {
            b'\'' => {
                let json: Value = serde_json::from_str(self.quoted()?).ok()?;
                if protected_json(&json)
                    || target
                        .is_some_and(|kind| key != "animations" || !cosmetic_events(&json, kind))
                {
                    return None;
                }
            }
            b'"' => (!protected_text(self.quoted()?)).then_some(())?,
            b'{' if target.is_none() => self.script()?,
            _ => {
                let v = self.word()?;
                (matches!(v, "true" | "false") || v.parse::<f64>().is_ok_and(f64::is_finite))
                    .then_some(())?;
            }
        }
        Some(())
    }

    // `scope` is true only at file level and directly inside the root client block.
    fn sections(
        &mut self,
        cfg: &AoTrimConfig,
        depth: u8,
        scope: bool,
        target: Option<&str>,
    ) -> Option<()> {
        if depth > 32 {
            return None;
        }
        loop {
            match self.peek() {
                None => return (depth == 0).then_some(()),
                Some(b'}') => return (depth > 0).then_some(()),
                _ => {}
            }
            let name = self.word()?;
            match self.peek()? {
                b'=' if !scope => {
                    self.pos += 1;
                    self.assignment(name, target)?;
                }
                b'{' if target.is_none() => {
                    self.pos += 1;
                    let start = self.pos;
                    let kind = match name {
                        "ScreenShake" if scope && cfg.clear_screen_shake => {
                            Some("ScreenShakeEventType")
                        }
                        "WindEvents" if scope && cfg.clear_wind_events => Some("WindEventType"),
                        "Lights" if scope && cfg.clear_lights => Some("LightStateEventType"),
                        "TrailsEffects" if scope && cfg.clear_trails => {
                            Some("TrailsEffectEventType")
                        }
                        _ => None,
                    };
                    self.sections(cfg, depth + 1, depth == 0 && name == "client", kind)?;
                    let body = &self.text[start..self.pos];
                    if kind.is_some() && !body.trim().is_empty() {
                        // Keep the closing brace's own line, indentation and original line ending.
                        let len = if body.contains(['\r', '\n']) {
                            body.trim_end().len()
                        } else {
                            body.len()
                        };
                        self.cuts.push(start..start + len);
                    }
                    self.pos += 1;
                }
                _ => return None,
            }
        }
    }

    fn parse(&mut self, cfg: &AoTrimConfig) -> Option<()> {
        if self.word()? != "version" || self.word()? != "3" {
            return None;
        }
        let before = self.pos;
        if self.word()? == "extends" {
            if self.peek()? != b'"' || protected_text(self.quoted()?) {
                return None;
            }
        } else {
            self.pos = before;
        }
        self.sections(cfg, 0, true, None)
    }
}

/// Only edit after the *entire* file validates. Unsupported variants are a no-op.
pub fn trim_ao_v3(
    vpath: &str,
    raw_text: &str,
    cfg: &AoTrimConfig,
) -> Result<(String, usize), String> {
    let path = vpath.replace('\\', "/").to_ascii_lowercase();
    let mut parser = Parser {
        text: raw_text,
        pos: if raw_text.starts_with('\u{feff}') {
            3
        } else {
            0
        },
        cuts: Vec::new(),
    };
    if !path.starts_with("metadata/effects/spells/")
        || !path.ends_with(".ao")
        || path
            .split('/')
            .any(|p| matches!(p, "" | "." | ".." | "monsters_effects"))
        || super::protected_vfx_path(&path)
        || raw_text.contains(['\0', '\u{fffd}'])
        || has_warning(&raw_text.to_ascii_lowercase())
        || parser.parse(cfg).is_none()
    {
        return Ok((raw_text.to_owned(), 0));
    }
    let mut result = String::with_capacity(raw_text.len());
    let mut start = 0;
    for cut in &parser.cuts {
        result.push_str(&raw_text[start..cut.start]);
        start = cut.end;
    }
    result.push_str(&raw_text[start..]);
    Ok((result, parser.cuts.len()))
}

#[cfg(test)]
mod tests {
    use super::*;

    const PATH: &str = "Metadata/Effects/Spells/monk_bell/fx/decoration.ao";
    const SHAKE: &str = "ScreenShake { animations = '[{\"name\":\"cast\",\"events\":[{\"type\":\"ScreenShakeEventType\"}]}]' }";

    fn config() -> AoTrimConfig {
        AoTrimConfig {
            clear_particles: true,
            clear_trails: true,
            clear_lights: true,
            clear_wind_events: true,
            clear_screen_shake: true,
            clear_effect_skin_mesh: true,
        }
    }

    #[test]
    fn edits_only_selected_direct_sections_without_reformatting() {
        let head = "\u{feff}version 3\r\nextends \"Metadata/Parent\"\nAnimationController { on_end = { Delay(0, { Say(\"}\"); }); } }\nclient\r\n{\n\tClientAnimationController { Lights { radius = 4 } }\r\n\tParticleEffects { effect = \"fx/pretty.pet\" }\n\tSkinMesh { skin = \"art/pretty.sm\" }\r\n\t";
        let tail =
            "\n\tSoundEvents { note = \"quoted \\\"}\\\"\" }\r\n\tlights { radius = 8 }\n}\n";
        let input = format!("{head}{SHAKE}\r\n\tLights\r\n\t{{\r\n\t\tradius = 8\r\n\t}}{tail}WindEvents {{ strength = 1 }}");
        let expected =
            format!("{head}ScreenShake {{}}\r\n\tLights\r\n\t{{\r\n\t}}{tail}WindEvents {{}}");
        let (out, count) = trim_ao_v3(PATH, &input, &config()).unwrap();
        assert_eq!((out.as_str(), count), (expected.as_str(), 3));
        assert_eq!(trim_ao_v3(PATH, &out, &config()).unwrap(), (out, 0));
    }

    #[test]
    fn preserves_disabled_sections_and_empty_blocks() {
        let mut cfg = config();
        cfg.clear_screen_shake = false;
        let input = format!("version 3\n{SHAKE}\nWindEvents {{\n}}\nTrailsEffects {{ continuous_effect = \"trail fx/glint.trl\" }}");
        let expected = format!("version 3\n{SHAKE}\nWindEvents {{\n}}\nTrailsEffects {{}}");
        assert_eq!(trim_ao_v3(PATH, &input, &cfg).unwrap(), (expected, 1));
    }

    #[test]
    fn damaged_or_protected_input_discards_even_prior_cuts() {
        for suffix in [
            "client { Lights { radius = 1 }",
            "client { ParticleEffects { note = \"unterminated } }",
            "Lights { radius = 7 } }",
            "Lights { unfamiliar = true }",
            "WindEvents { animations = '[}' }",
            "ScreenShake { animations = '[{\"name\":\"cast\",\"events\":[{\"type\":\"SoundEventType\"}]}]' }",
            "BaseAnimationEvents { on_cast = { Play(\"warning\"); } }",
            "BaseAnimationEvents { on_telegraph = { Play(); } }",
            "ParticleEffects { animations = '[{\"filename\":\"fx/telegraph.pet\"}]' }",
            "SoundEvents { name = \"Danger\" }",
        ] {
            let text = format!("version 3\n{SHAKE}\n{suffix}");
            assert_eq!(trim_ao_v3(PATH, &text, &config()).unwrap(), (text, 0));
        }
        for path in [
            "metadata/monsters/test.ao",
            "metadata/effects/spells/monsters_effects/test.ao",
            "metadata/effects/spells/../test.ao",
        ] {
            let text = format!("version 3\n{SHAKE}");
            assert_eq!(trim_ao_v3(path, &text, &config()).unwrap(), (text, 0));
        }
        let text = format!("version 4\n{SHAKE}");
        assert_eq!(trim_ao_v3(PATH, &text, &config()).unwrap(), (text, 0));
    }
}
