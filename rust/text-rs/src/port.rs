// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>

//! The Rust port of `omnivoice/utils/text.py`.

#![forbid(unsafe_code)]

use serde_json::{Value, json};

const PAUSE_DEFAULT_MS: i64 = 350;
const PAUSE_MAX_MS: i64 = 10_000;

const ABBREVIATIONS: &[&str] = &[
    "Apr.", "Aug.", "Ave.", "Blvd.", "Capt.", "Cmdr.", "Co.", "Col.", "Corp.", "Cpl.", "Dec.",
    "Dept.", "Dr.", "Est.", "Etc.", "Feb.", "Fr.", "Ft.", "Gen.", "Gov.", "Hon.", "Inc.", "Jan.",
    "Jr.", "Lt.", "Ltd.", "Maj.", "Mar.", "Mr.", "Mrs.", "Ms.", "Mt.", "No.", "Nov.", "Oct.",
    "Pres.", "Prof.", "Rd.", "Rep.", "Rev.", "Sen.", "Sep.", "Sept.", "Sgt.", "Sr.", "St.", "Vs.",
    "approx.", "def.", "e.g.", "fig.", "i.e.", "vs.",
];

/// Unicode General Category `Nd` 10-digit block bases (Python 3.11 `re` `\d`).
const ND_BASES: [u32; 66] = [
    0x30, 0x660, 0x6f0, 0x7c0, 0x966, 0x9e6, 0xa66, 0xae6, 0xb66, 0xbe6, 0xc66, 0xce6, 0xd66,
    0xde6, 0xe50, 0xed0, 0xf20, 0x1040, 0x1090, 0x17e0, 0x1810, 0x1946, 0x19d0, 0x1a80, 0x1a90,
    0x1b50, 0x1bb0, 0x1c40, 0x1c50, 0xa620, 0xa8d0, 0xa900, 0xa9d0, 0xa9f0, 0xaa50, 0xabf0, 0xff10,
    0x104a0, 0x10d30, 0x11066, 0x110f0, 0x11136, 0x111d0, 0x112f0, 0x11450, 0x114d0, 0x11650,
    0x116c0, 0x11730, 0x118e0, 0x11950, 0x11c50, 0x11d50, 0x11da0, 0x16a60, 0x16ac0, 0x16b50,
    0x1d7ce, 0x1d7d8, 0x1d7e2, 0x1d7ec, 0x1d7f6, 0x1e140, 0x1e2f0, 0x1e950, 0x1fbf0,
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

#[inline]
fn is_split_punct(c: char) -> bool {
    matches!(
        c,
        '!' | ','
            | '.'
            | ':'
            | ';'
            | '?'
            | '\u{3002}'
            | '\u{ff01}'
            | '\u{ff0c}'
            | '\u{ff1a}'
            | '\u{ff1b}'
            | '\u{ff1f}'
    )
}

#[inline]
fn is_closing_mark(c: char) -> bool {
    matches!(
        c,
        '"' | '\'' | '>' | ']' | '\u{300b}' | '\u{300d}' | '\u{3011}' | '\u{ff09}'
    )
}

#[inline]
fn is_end_punct(c: char) -> bool {
    matches!(
        c,
        '!' | '"' | '\'' | ')' | ',' | '.' | ':' | ';' | '?' | ']' | '}' | '\u{2026}'
    )
}

#[inline]
fn nd_digit_ascii(c: char) -> Option<u8> {
    let cp = c as u32;
    if (0x30..=0x39).contains(&cp) {
        return Some(cp as u8);
    }
    let idx = ND_BASES.partition_point(|&base| base <= cp);
    if idx == 0 {
        return None;
    }
    let base = ND_BASES.get(idx - 1).copied()?;
    if cp < base + 10 {
        Some(b'0' + (cp - base) as u8)
    } else {
        None
    }
}

/// Port of `chunk_text_punctuation` (`omnivoice/utils/text.py:120`).
pub fn chunk_text_punctuation(
    text: String,
    chunk_len: i64,
    min_chunk_len: Option<i64>,
) -> Result<Vec<String>, String> {
    let tokens: Vec<char> = text.chars().collect();
    let mut sentences: Vec<Vec<char>> = Vec::new();
    let mut current_sentence: Vec<char> = Vec::new();

    for (index, &token) in tokens.iter().enumerate() {
        if current_sentence.is_empty()
            && !sentences.is_empty()
            && (is_split_punct(token) || is_closing_mark(token))
        {
            if let Some(last_sent) = sentences.last_mut() {
                last_sent.push(token);
            }
        } else {
            current_sentence.push(token);
            let ends_token = if !token.is_ascii() || index + 1 == tokens.len() {
                true
            } else if let Some(&nxt) = tokens.get(index + 1) {
                if is_split_punct(nxt) {
                    false
                } else {
                    is_py_space(nxt) || is_closing_mark(nxt) || !nxt.is_ascii()
                }
            } else {
                true
            };

            if is_split_punct(token) && ends_token {
                let mut is_abbreviation = false;
                if token == '.' {
                    let temp_raw: String = current_sentence.iter().collect();
                    let temp = py_trim(&temp_raw);
                    if !temp.is_empty() {
                        let last_word = temp
                            .rsplit(is_py_space)
                            .find(|part| !part.is_empty())
                            .unwrap_or(temp);
                        if ABBREVIATIONS.binary_search(&last_word).is_ok() {
                            is_abbreviation = true;
                        }
                    }
                }
                if !is_abbreviation {
                    sentences.push(std::mem::take(&mut current_sentence));
                }
            }
        }
    }
    if !current_sentence.is_empty() {
        sentences.push(current_sentence);
    }

    let mut merged_chunks: Vec<Vec<char>> = Vec::new();
    let mut current_chunk: Vec<char> = Vec::new();
    for sentence in sentences {
        let combined = (current_chunk.len() as i128) + (sentence.len() as i128);
        if combined <= (chunk_len as i128) {
            current_chunk.extend(sentence);
        } else {
            if !current_chunk.is_empty() {
                merged_chunks.push(current_chunk);
            }
            current_chunk = sentence;
        }
    }
    if !current_chunk.is_empty() {
        merged_chunks.push(current_chunk);
    }

    let final_chunks = if let Some(min_len) = min_chunk_len {
        let first_short = merged_chunks
            .first()
            .is_some_and(|first| (first.len() as i128) < (min_len as i128));
        let mut out: Vec<Vec<char>> = Vec::new();
        for (i, chunk) in merged_chunks.into_iter().enumerate() {
            if i == 1 && first_short {
                if let Some(last) = out.last_mut() {
                    last.extend(chunk);
                }
            } else if (chunk.len() as i128) >= (min_len as i128) || out.is_empty() {
                out.push(chunk);
            } else if let Some(last) = out.last_mut() {
                last.extend(chunk);
            }
        }
        out
    } else {
        merged_chunks
    };

    let mut chunk_strings = Vec::with_capacity(final_chunks.len());
    for chunk in final_chunks {
        let raw: String = chunk.into_iter().collect();
        let trimmed = py_trim(&raw);
        if !trimmed.is_empty() {
            chunk_strings.push(trimmed.to_string());
        }
    }
    Ok(chunk_strings)
}

/// Port of `add_punctuation` (`omnivoice/utils/text.py:225`).
pub fn add_punctuation(text: String) -> Result<Value, String> {
    let trimmed = py_trim(&text);
    if trimmed.is_empty() {
        return Ok(Value::String(String::new()));
    }
    let mut out = trimmed.to_string();
    if let Some(last) = out.chars().next_back()
        && !is_end_punct(last)
    {
        let is_chinese = out.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c));
        out.push(if is_chinese { '\u{3002}' } else { '.' });
    }
    Ok(Value::String(out))
}

#[inline]
fn is_re_s(c: char) -> bool {
    matches!(c, 's' | 'S' | '\u{017f}')
}

fn match_pause_at(s: &str) -> Option<(usize, Option<String>, Option<char>)> {
    let rest = s.strip_prefix('[')?;
    let mut idx = 0usize;
    let skip_spaces = |from: usize| -> usize {
        let mut p = from;
        for ch in rest.get(from..).unwrap_or("").chars() {
            if is_py_space(ch) {
                p += ch.len_utf8();
            } else {
                break;
            }
        }
        p
    };
    idx = skip_spaces(idx);
    let mut kw = rest.get(idx..)?.chars();
    if !matches!(kw.next(), Some('p' | 'P'))
        || !matches!(kw.next(), Some('a' | 'A'))
        || !matches!(kw.next(), Some('u' | 'U'))
        || !kw.next().is_some_and(is_re_s)
        || !matches!(kw.next(), Some('e' | 'E'))
    {
        return None;
    }
    let after_kw = rest.len() - kw.as_str().len();
    let sp_end = skip_spaces(after_kw);
    let mut num_ascii: Option<String> = None;
    let mut unit_sec: Option<char> = None;

    if sp_end > after_kw
        && let Some(first_ch) = rest.get(sp_end..).and_then(|t| t.chars().next())
        && nd_digit_ascii(first_ch).is_some()
    {
        // Atomic group `(?>\s+(\d+(?:\.\d+)?)\s*(ms|s)?)` commits once `\d+` matches.
        let mut buf = Vec::new();
        let mut p = sp_end;
        for ch in rest.get(p..).unwrap_or("").chars() {
            if let Some(d) = nd_digit_ascii(ch) {
                buf.push(d);
                p += ch.len_utf8();
            } else {
                break;
            }
        }
        if let Some(after_dot) = rest.get(p..).and_then(|t| t.strip_prefix('.'))
            && after_dot.chars().next().and_then(nd_digit_ascii).is_some()
        {
            buf.push(b'.');
            p += 1;
            for ch in rest.get(p..).unwrap_or("").chars() {
                if let Some(d) = nd_digit_ascii(ch) {
                    buf.push(d);
                    p += ch.len_utf8();
                } else {
                    break;
                }
            }
        }
        p = skip_spaces(p);
        let mut uchars = rest.get(p..).unwrap_or("").chars();
        match (uchars.next(), uchars.next()) {
            (Some(m @ ('m' | 'M')), Some(sc)) if is_re_s(sc) => {
                p += m.len_utf8() + sc.len_utf8();
                unit_sec = Some('m');
            }
            (Some(sc), _) if is_re_s(sc) => {
                p += sc.len_utf8();
                unit_sec = Some(sc);
            }
            _ => {}
        }
        num_ascii = String::from_utf8(buf).ok();
        idx = p;
    } else {
        idx = after_kw;
    }

    idx = skip_spaces(idx);
    if !rest.get(idx..).is_some_and(|t| t.starts_with(']')) {
        return None;
    }
    Some((1 + idx + 1, num_ascii, unit_sec))
}

fn pause_ms(num: Option<&str>, unit: Option<char>) -> Result<i64, String> {
    let Some(raw) = num else {
        return Ok(PAUSE_DEFAULT_MS);
    };
    let Ok(val) = raw.parse::<f64>() else {
        return Ok(PAUSE_DEFAULT_MS);
    };
    // Python's `unit.lower() == "s"` is true for 's'/'S', false for '\u{017f}' ('ſ').
    let ms = if matches!(unit, Some('s' | 'S')) {
        val * 1000.0
    } else {
        val
    };
    if ms.is_infinite() {
        return Err("OverflowError: cannot convert float infinity to integer".to_string());
    }
    let clamped = ms.clamp(0.0, PAUSE_MAX_MS as f64).round_ties_even() as i64;
    Ok(clamped)
}

fn parse_pause_str(s: &str) -> Result<Value, String> {
    if s.is_empty() || !s.contains('[') {
        return Ok(json!([{"$tuple": [s, 0]}]));
    }
    let mut segments: Vec<(String, i64)> = Vec::new();
    let mut last = 0usize;
    let mut pending = String::new();
    let mut pos = 0usize;
    while let Some(rel) = s.get(pos..).and_then(|tail| tail.find('[')) {
        let m_start = pos + rel;
        if let Some((m_len, num, unit)) = s.get(m_start..).and_then(match_pause_at) {
            pending.push_str(s.get(last..m_start).unwrap_or(""));
            last = m_start + m_len;
            pos = last;
            let pause = pause_ms(num.as_deref(), unit)?;
            if pending.is_empty()
                && let Some(prev) = segments.last_mut()
            {
                prev.1 = (prev.1 + pause).min(PAUSE_MAX_MS);
            } else {
                segments.push((std::mem::take(&mut pending), pause));
            }
        } else {
            pos = m_start + 1;
        }
    }
    pending.push_str(s.get(last..).unwrap_or(""));
    if !pending.is_empty() || segments.is_empty() {
        segments.push((pending, 0));
    }
    Ok(Value::Array(
        segments
            .into_iter()
            .map(|(txt, ms)| json!({"$tuple": [txt, ms]}))
            .collect(),
    ))
}

/// Port of `parse_pause_markers` (`omnivoice/utils/text.py:270`).
pub fn parse_pause_markers(text: Value) -> Result<Value, String> {
    let wrap_zero = |v: Value| Ok(json!([{"$tuple": [v, 0]}]));
    match text {
        Value::String(s) => parse_pause_str(&s),
        Value::Null => wrap_zero(Value::Null),
        Value::Bool(false) => wrap_zero(Value::Bool(false)),
        Value::Bool(true) => Err("TypeError: argument of type 'bool' is not iterable".to_string()),
        Value::Number(n) => {
            if n.as_f64() == Some(0.0) {
                wrap_zero(Value::Number(n))
            } else if n.is_i64() || n.is_u64() {
                Err("TypeError: argument of type 'int' is not iterable".to_string())
            } else {
                Err("TypeError: argument of type 'float' is not iterable".to_string())
            }
        }
        Value::Array(arr) => {
            if arr.iter().any(|x| x.as_str() == Some("[")) {
                Err("TypeError: expected string or bytes-like object, got 'list'".to_string())
            } else {
                wrap_zero(Value::Array(arr))
            }
        }
        Value::Object(map) => {
            if map.len() == 1 {
                if let Some(num) = map.get("$num").and_then(Value::as_str) {
                    return if num == "-0" {
                        wrap_zero(Value::Object(map))
                    } else {
                        Err("TypeError: argument of type 'float' is not iterable".to_string())
                    };
                }
                if map.contains_key("$int") {
                    return Err("TypeError: argument of type 'int' is not iterable".to_string());
                }
                for (key, py_ty) in [
                    ("$tuple", "tuple"),
                    ("$set", "set"),
                    ("$frozenset", "frozenset"),
                ] {
                    if let Some(items) = map.get(key).and_then(Value::as_array) {
                        return if items.iter().any(|x| x.as_str() == Some("[")) {
                            Err(format!(
                                "TypeError: expected string or bytes-like object, got '{py_ty}'"
                            ))
                        } else {
                            wrap_zero(Value::Object(map))
                        };
                    }
                }
                if let Some(bytes) = map
                    .get("$bytes")
                    .or_else(|| map.get("$bytearray"))
                    .and_then(Value::as_array)
                {
                    return if bytes.is_empty() {
                        wrap_zero(Value::Object(map))
                    } else {
                        Err("TypeError: a bytes-like object is required, not 'str'".to_string())
                    };
                }
                if let Some(pairs) = map.get("$dict").and_then(Value::as_array) {
                    let has_bracket = pairs.iter().any(|p| {
                        p.as_array()
                            .and_then(|kv| kv.first())
                            .and_then(Value::as_str)
                            == Some("[")
                    });
                    return if has_bracket {
                        Err(
                            "TypeError: expected string or bytes-like object, got 'dict'"
                                .to_string(),
                        )
                    } else {
                        wrap_zero(Value::Object(map))
                    };
                }
                if map.contains_key("$utf16") || map.contains_key("$codepoints") {
                    return wrap_zero(Value::Object(map));
                }
            }
            if map.contains_key("[") {
                Err("TypeError: expected string or bytes-like object, got 'dict'".to_string())
            } else {
                wrap_zero(Value::Object(map))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chunk_preserves_decimal_and_domain_tokens() {
        let chunks =
            chunk_text_punctuation("One two, three four. Five six!".to_string(), 10, Some(3));
        assert_eq!(
            chunks,
            Ok(vec![
                "One two,".to_string(),
                "three four.".to_string(),
                "Five six!".to_string(),
            ])
        );
        let decimal =
            chunk_text_punctuation("Alpha 3,5 beta site.com gamma.".to_string(), 14, Some(3))
                .unwrap_or_default();
        let joined = decimal.join(" ");
        assert!(joined.contains("3,5"));
        assert!(joined.contains("site.com"));
    }

    #[test]
    fn chunk_respects_abbreviations_and_cjk() {
        let abbr =
            chunk_text_punctuation("Dr. Smith met Mr. Jones today.".to_string(), 15, Some(4));
        assert_eq!(abbr, Ok(vec!["Dr. Smith met Mr. Jones today.".to_string()]));

        let cjk = chunk_text_punctuation("你好吗?我很好!谢谢你。".to_string(), 5, None)
            .unwrap_or_default();
        assert_eq!(cjk, vec!["你好吗?", "我很好!", "谢谢你。"]);
    }

    #[test]
    fn add_punctuation_handles_english_cjk_and_existing_marks() {
        assert_eq!(
            add_punctuation("Hello world".to_string()),
            Ok(Value::String("Hello world.".to_string()))
        );
        assert_eq!(
            add_punctuation("你好世界".to_string()),
            Ok(Value::String("你好世界。".to_string()))
        );
        assert_eq!(
            add_punctuation("   ".to_string()),
            Ok(Value::String(String::new()))
        );
    }

    #[test]
    fn pause_markers_cover_units_ties_even_and_non_strings() {
        assert_eq!(
            parse_pause_markers(json!("a[pause]b")),
            Ok(json!([{"$tuple": ["a", 350]}, {"$tuple": ["b", 0]}]))
        );
        assert_eq!(
            parse_pause_markers(json!("a[pause][pause 2s]b")),
            Ok(json!([{"$tuple": ["a", 2350]}, {"$tuple": ["b", 0]}]))
        );
        assert_eq!(
            parse_pause_markers(json!("[pause 0.5ms]a[pause 1.5ms]b[pause 2.5ms]")),
            Ok(json!([
                {"$tuple": ["", 0]},
                {"$tuple": ["a", 2]},
                {"$tuple": ["b", 2]}
            ]))
        );
        assert_eq!(
            parse_pause_markers(json!(null)),
            Ok(json!([{"$tuple": [null, 0]}]))
        );
        assert!(parse_pause_markers(json!(true)).is_err());
    }
}
