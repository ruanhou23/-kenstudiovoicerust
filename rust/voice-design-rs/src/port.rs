// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>

//! The Rust port of `omnivoice/utils/voice_design.py`.

#![forbid(unsafe_code)]

use serde_json::Value;

/// All 43 valid voice-design tags paired with their mutually-exclusive category index (`0..=5`).
const VALID_TAGS: &[(&str, u8)] = &[
    // 0: gender
    ("male", 0),
    ("female", 0),
    ("男", 0),
    ("女", 0),
    // 1: age
    ("child", 1),
    ("teenager", 1),
    ("young adult", 1),
    ("middle-aged", 1),
    ("elderly", 1),
    ("儿童", 1),
    ("少年", 1),
    ("青年", 1),
    ("中年", 1),
    ("老年", 1),
    // 2: pitch
    ("very low pitch", 2),
    ("low pitch", 2),
    ("moderate pitch", 2),
    ("high pitch", 2),
    ("very high pitch", 2),
    ("极低音调", 2),
    ("低音调", 2),
    ("中音调", 2),
    ("高音调", 2),
    ("极高音调", 2),
    // 3: whisper
    ("whisper", 3),
    ("耳语", 3),
    // 4: accent (English-only)
    ("american accent", 4),
    ("british accent", 4),
    ("australian accent", 4),
    ("chinese accent", 4),
    ("canadian accent", 4),
    ("indian accent", 4),
    ("korean accent", 4),
    ("portuguese accent", 4),
    ("russian accent", 4),
    ("japanese accent", 4),
    // 5: dialect (Chinese-only)
    ("河南话", 5),
    ("陕西话", 5),
    ("四川话", 5),
    ("贵州话", 5),
    ("云南话", 5),
    ("桂林话", 5),
    ("济南话", 5),
    ("石家庄话", 5),
    ("甘肃话", 5),
    ("宁夏话", 5),
    ("青岛话", 5),
    ("东北话", 5),
];

#[inline]
fn is_py_space(c: char) -> bool {
    matches!(
        c as u32,
        0x09..=0x0D
            | 0x1C..=0x1F
            | 0x20
            | 0x85
            | 0xA0
            | 0x1680
            | 0x2000..=0x200A
            | 0x2028..=0x2029
            | 0x202F
            | 0x205F
            | 0x3000
    )
}

#[inline]
fn py_trim(s: &str) -> &str {
    s.trim_matches(is_py_space)
}

fn category_of(tag: &str) -> Option<u8> {
    VALID_TAGS
        .iter()
        .find_map(|&(valid, cat)| (valid == tag).then_some(cat))
}

fn valid_instruct_from_strs<'a, I>(items: I) -> String
where
    I: IntoIterator<Item = &'a str>,
{
    let mut seen_mask: u8 = 0;
    let mut out: Vec<String> = Vec::new();
    for raw in items {
        let lowered = py_trim(raw).to_lowercase();
        if lowered.is_empty() {
            continue;
        }
        let Some(cat) = category_of(&lowered) else {
            continue;
        };
        let bit = 1u8 << cat;
        if (seen_mask & bit) != 0 {
            continue;
        }
        seen_mask |= bit;
        out.push(lowered);
    }
    out.join(", ")
}

fn decode_surrogate_free_segments(units_or_cps: &[Value], is_utf16: bool) -> Vec<String> {
    let mut nums = Vec::with_capacity(units_or_cps.len());
    for v in units_or_cps {
        if let Some(n) = v.as_u64() {
            nums.push(n as u32);
        }
    }
    let mut out = Vec::new();
    for part in nums.split(|&cp| cp == 0x2C || cp == 0xFF0C) {
        if is_utf16 {
            let u16s: Vec<u16> = part.iter().map(|&x| x as u16).collect();
            if let Ok(s) = String::from_utf16(&u16s) {
                out.push(s);
            }
        } else {
            let mut s = String::with_capacity(part.len());
            let mut ok = true;
            for &cp in part {
                if let Some(ch) = char::from_u32(cp) {
                    s.push(ch);
                } else {
                    ok = false;
                    break;
                }
            }
            if ok {
                out.push(s);
            }
        }
    }
    out
}

fn sanitize_str(raw: &Value) -> String {
    match raw {
        Value::String(s) => {
            if s.is_empty() {
                return String::new();
            }
            let trimmed = py_trim(s);
            valid_instruct_from_strs(trimmed.split([',', '\u{ff0c}']).map(py_trim))
        }
        Value::Object(map) if map.len() == 1 => {
            if let Some(arr) = map.get("$utf16").and_then(Value::as_array) {
                let segs = decode_surrogate_free_segments(arr, true);
                return valid_instruct_from_strs(segs.iter().map(String::as_str));
            }
            if let Some(arr) = map.get("$codepoints").and_then(Value::as_array) {
                let segs = decode_surrogate_free_segments(arr, false);
                return valid_instruct_from_strs(segs.iter().map(String::as_str));
            }
            String::new()
        }
        _ => String::new(),
    }
}

fn is_special_non_dict_marker(map: &serde_json::Map<String, Value>) -> bool {
    map.len() == 1
        && [
            "$tuple",
            "$set",
            "$frozenset",
            "$bytes",
            "$bytearray",
            "$int",
            "$num",
            "$utf16",
            "$codepoints",
            "$cycle",
        ]
        .iter()
        .any(|k| map.contains_key(*k))
}

fn instruct_from_vd_value(vd_states: &Value) -> String {
    match vd_states {
        Value::String(s) => {
            if s.is_empty() {
                return String::new();
            }
            let Ok(parsed) = serde_json::from_str::<Value>(s) else {
                return String::new();
            };
            let Value::Object(map) = parsed else {
                return String::new();
            };
            valid_instruct_from_strs(map.values().filter_map(Value::as_str))
        }
        Value::Object(map) => {
            if map.is_empty() || is_special_non_dict_marker(map) {
                return String::new();
            }
            if map.len() == 1
                && let Some(pairs) = map.get("$dict").and_then(Value::as_array)
            {
                let vals = pairs.iter().filter_map(|p| {
                    p.as_array()
                        .and_then(|kv| kv.get(1))
                        .and_then(Value::as_str)
                });
                return valid_instruct_from_strs(vals);
            }
            valid_instruct_from_strs(map.values().filter_map(Value::as_str))
        }
        _ => String::new(),
    }
}

/// Port of `sanitize_instruct` (`omnivoice/utils/voice_design.py:99`).
pub fn sanitize_instruct(raw: Value) -> Result<Value, String> {
    Ok(Value::String(sanitize_str(&raw)))
}

/// Port of `instruct_from_vd_states` (`omnivoice/utils/voice_design.py:119`).
pub fn instruct_from_vd_states(vd_states: Value) -> Result<Value, String> {
    Ok(Value::String(instruct_from_vd_value(&vd_states)))
}

/// Port of `heal_design_instruct` (`omnivoice/utils/voice_design.py:143`).
///
/// `vd_states` defaults to `None` in the source.
pub fn heal_design_instruct(instruct: Value, vd_states: Option<Value>) -> Result<Value, String> {
    let healed = sanitize_str(&instruct);
    if !healed.is_empty() {
        return Ok(Value::String(healed));
    }
    let fallback = match vd_states {
        Some(v) => instruct_from_vd_value(&v),
        None => String::new(),
    };
    Ok(Value::String(fallback))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn sanitize_filters_prose_and_deduplicates_categories() {
        assert_eq!(sanitize_instruct(json!("[object Object]")), Ok(json!("")));
        assert_eq!(
            sanitize_instruct(json!("female, calm soothing narrator, high pitch")),
            Ok(json!("female, high pitch"))
        );
        assert_eq!(sanitize_instruct(json!("male, female")), Ok(json!("male")));
        assert_eq!(
            sanitize_instruct(json!("male, 女, 高音调, 四川话")),
            Ok(json!("male, 高音调, 四川话"))
        );
    }

    #[test]
    fn vd_states_parses_dicts_json_strings_and_ignores_non_dicts() {
        assert_eq!(
            instruct_from_vd_states(json!({
                "gender": "Female",
                "age": "Auto",
                "pitch": "High Pitch",
                "accent": "British Accent"
            })),
            Ok(json!("female, high pitch, british accent"))
        );
        assert_eq!(
            instruct_from_vd_states(json!("{\"gender\":\"male\",\"pitch\":\"low pitch\"}")),
            Ok(json!("male, low pitch"))
        );
        assert_eq!(
            instruct_from_vd_states(json!({"$tuple": ["female"]})),
            Ok(json!(""))
        );
        assert_eq!(
            instruct_from_vd_states(json!({"$dict": [[1, "female"], [2, "whisper"]]})),
            Ok(json!("female, whisper"))
        );
    }

    #[test]
    fn heal_prefers_valid_stored_and_falls_back_to_vd_states() {
        let vd = json!({"gender": "female", "age": "young adult", "pitch": "high pitch"});
        assert_eq!(
            heal_design_instruct(json!("[object Object]"), Some(vd.clone())),
            Ok(json!("female, young adult, high pitch"))
        );
        assert_eq!(
            heal_design_instruct(json!("male, british accent"), Some(vd)),
            Ok(json!("male, british accent"))
        );
        assert_eq!(
            heal_design_instruct(json!("[object Object]"), None),
            Ok(json!(""))
        );
    }
}
