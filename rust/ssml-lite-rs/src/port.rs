// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Ken (ruanhou23) <ruanhou23@users.noreply.github.com>

//! The Rust port of `backend/services/ssml_lite.py`.

#![forbid(unsafe_code)]

use serde_json::{Value, json};
use unicode_normalization::UnicodeNormalization;

const SLOW_SPEED: f64 = 0.85;
const FAST_SPEED: f64 = 1.15;
const EMPHASIS_SPEED: f64 = 0.92;
const ZWJ: char = '\u{200d}';

const MARK_RANGES: &[(u32, u32)] = &[
    (0x300, 0x36f),
    (0x483, 0x489),
    (0x591, 0x5bd),
    (0x5bf, 0x5bf),
    (0x5c1, 0x5c2),
    (0x5c4, 0x5c5),
    (0x5c7, 0x5c7),
    (0x610, 0x61a),
    (0x64b, 0x65f),
    (0x670, 0x670),
    (0x6d6, 0x6dc),
    (0x6df, 0x6e4),
    (0x6e7, 0x6e8),
    (0x6ea, 0x6ed),
    (0x711, 0x711),
    (0x730, 0x74a),
    (0x7a6, 0x7b0),
    (0x7eb, 0x7f3),
    (0x7fd, 0x7fd),
    (0x816, 0x819),
    (0x81b, 0x823),
    (0x825, 0x827),
    (0x829, 0x82d),
    (0x859, 0x85b),
    (0x898, 0x89f),
    (0x8ca, 0x8e1),
    (0x8e3, 0x903),
    (0x93a, 0x93c),
    (0x93e, 0x94f),
    (0x951, 0x957),
    (0x962, 0x963),
    (0x981, 0x983),
    (0x9bc, 0x9bc),
    (0x9be, 0x9c4),
    (0x9c7, 0x9c8),
    (0x9cb, 0x9cd),
    (0x9d7, 0x9d7),
    (0x9e2, 0x9e3),
    (0x9fe, 0x9fe),
    (0xa01, 0xa03),
    (0xa3c, 0xa3c),
    (0xa3e, 0xa42),
    (0xa47, 0xa48),
    (0xa4b, 0xa4d),
    (0xa51, 0xa51),
    (0xa70, 0xa71),
    (0xa75, 0xa75),
    (0xa81, 0xa83),
    (0xabc, 0xabc),
    (0xabe, 0xac5),
    (0xac7, 0xac9),
    (0xacb, 0xacd),
    (0xae2, 0xae3),
    (0xafa, 0xaff),
    (0xb01, 0xb03),
    (0xb3c, 0xb3c),
    (0xb3e, 0xb44),
    (0xb47, 0xb48),
    (0xb4b, 0xb4d),
    (0xb55, 0xb57),
    (0xb62, 0xb63),
    (0xb82, 0xb82),
    (0xbbe, 0xbc2),
    (0xbc6, 0xbc8),
    (0xbca, 0xbcd),
    (0xbd7, 0xbd7),
    (0xc00, 0xc04),
    (0xc3c, 0xc3c),
    (0xc3e, 0xc44),
    (0xc46, 0xc48),
    (0xc4a, 0xc4d),
    (0xc55, 0xc56),
    (0xc62, 0xc63),
    (0xc81, 0xc83),
    (0xcbc, 0xcbc),
    (0xcbe, 0xcc4),
    (0xcc6, 0xcc8),
    (0xcca, 0xccd),
    (0xcd5, 0xcd6),
    (0xce2, 0xce3),
    (0xd00, 0xd03),
    (0xd3b, 0xd3c),
    (0xd3e, 0xd44),
    (0xd46, 0xd48),
    (0xd4a, 0xd4d),
    (0xd57, 0xd57),
    (0xd62, 0xd63),
    (0xd81, 0xd83),
    (0xdca, 0xdca),
    (0xdcf, 0xdd4),
    (0xdd6, 0xdd6),
    (0xdd8, 0xddf),
    (0xdf2, 0xdf3),
    (0xe31, 0xe31),
    (0xe34, 0xe3a),
    (0xe47, 0xe4e),
    (0xeb1, 0xeb1),
    (0xeb4, 0xebc),
    (0xec8, 0xecd),
    (0xf18, 0xf19),
    (0xf35, 0xf35),
    (0xf37, 0xf37),
    (0xf39, 0xf39),
    (0xf3e, 0xf3f),
    (0xf71, 0xf84),
    (0xf86, 0xf87),
    (0xf8d, 0xf97),
    (0xf99, 0xfbc),
    (0xfc6, 0xfc6),
    (0x102b, 0x103e),
    (0x1056, 0x1059),
    (0x105e, 0x1060),
    (0x1062, 0x1064),
    (0x1067, 0x106d),
    (0x1071, 0x1074),
    (0x1082, 0x108d),
    (0x108f, 0x108f),
    (0x109a, 0x109d),
    (0x135d, 0x135f),
    (0x1712, 0x1715),
    (0x1732, 0x1734),
    (0x1752, 0x1753),
    (0x1772, 0x1773),
    (0x17b4, 0x17d3),
    (0x17dd, 0x17dd),
    (0x180b, 0x180d),
    (0x180f, 0x180f),
    (0x1885, 0x1886),
    (0x18a9, 0x18a9),
    (0x1920, 0x192b),
    (0x1930, 0x193b),
    (0x1a17, 0x1a1b),
    (0x1a55, 0x1a5e),
    (0x1a60, 0x1a7c),
    (0x1a7f, 0x1a7f),
    (0x1ab0, 0x1ace),
    (0x1b00, 0x1b04),
    (0x1b34, 0x1b44),
    (0x1b6b, 0x1b73),
    (0x1b80, 0x1b82),
    (0x1ba1, 0x1bad),
    (0x1be6, 0x1bf3),
    (0x1c24, 0x1c37),
    (0x1cd0, 0x1cd2),
    (0x1cd4, 0x1ce8),
    (0x1ced, 0x1ced),
    (0x1cf4, 0x1cf4),
    (0x1cf7, 0x1cf9),
    (0x1dc0, 0x1dff),
    (0x20d0, 0x20f0),
    (0x2cef, 0x2cf1),
    (0x2d7f, 0x2d7f),
    (0x2de0, 0x2dff),
    (0x302a, 0x302f),
    (0x3099, 0x309a),
    (0xa66f, 0xa672),
    (0xa674, 0xa67d),
    (0xa69e, 0xa69f),
    (0xa6f0, 0xa6f1),
    (0xa802, 0xa802),
    (0xa806, 0xa806),
    (0xa80b, 0xa80b),
    (0xa823, 0xa827),
    (0xa82c, 0xa82c),
    (0xa880, 0xa881),
    (0xa8b4, 0xa8c5),
    (0xa8e0, 0xa8f1),
    (0xa8ff, 0xa8ff),
    (0xa926, 0xa92d),
    (0xa947, 0xa953),
    (0xa980, 0xa983),
    (0xa9b3, 0xa9c0),
    (0xa9e5, 0xa9e5),
    (0xaa29, 0xaa36),
    (0xaa43, 0xaa43),
    (0xaa4c, 0xaa4d),
    (0xaa7b, 0xaa7d),
    (0xaab0, 0xaab0),
    (0xaab2, 0xaab4),
    (0xaab7, 0xaab8),
    (0xaabe, 0xaabf),
    (0xaac1, 0xaac1),
    (0xaaeb, 0xaaef),
    (0xaaf5, 0xaaf6),
    (0xabe3, 0xabea),
    (0xabec, 0xabed),
    (0xfb1e, 0xfb1e),
    (0xfe00, 0xfe0f),
    (0xfe20, 0xfe2f),
    (0x101fd, 0x101fd),
    (0x102e0, 0x102e0),
    (0x10376, 0x1037a),
    (0x10a01, 0x10a03),
    (0x10a05, 0x10a06),
    (0x10a0c, 0x10a0f),
    (0x10a38, 0x10a3a),
    (0x10a3f, 0x10a3f),
    (0x10ae5, 0x10ae6),
    (0x10d24, 0x10d27),
    (0x10eab, 0x10eac),
    (0x10f46, 0x10f50),
    (0x10f82, 0x10f85),
    (0x11000, 0x11002),
    (0x11038, 0x11046),
    (0x11070, 0x11070),
    (0x11073, 0x11074),
    (0x1107f, 0x11082),
    (0x110b0, 0x110ba),
    (0x110c2, 0x110c2),
    (0x11100, 0x11102),
    (0x11127, 0x11134),
    (0x11145, 0x11146),
    (0x11173, 0x11173),
    (0x11180, 0x11182),
    (0x111b3, 0x111c0),
    (0x111c9, 0x111cc),
    (0x111ce, 0x111cf),
    (0x1122c, 0x11237),
    (0x1123e, 0x1123e),
    (0x112df, 0x112ea),
    (0x11300, 0x11303),
    (0x1133b, 0x1133c),
    (0x1133e, 0x11344),
    (0x11347, 0x11348),
    (0x1134b, 0x1134d),
    (0x11357, 0x11357),
    (0x11362, 0x11363),
    (0x11366, 0x1136c),
    (0x11370, 0x11374),
    (0x11435, 0x11446),
    (0x1145e, 0x1145e),
    (0x114b0, 0x114c3),
    (0x115af, 0x115b5),
    (0x115b8, 0x115c0),
    (0x115dc, 0x115dd),
    (0x11630, 0x11640),
    (0x116ab, 0x116b7),
    (0x1171d, 0x1172b),
    (0x1182c, 0x1183a),
    (0x11930, 0x11935),
    (0x11937, 0x11938),
    (0x1193b, 0x1193e),
    (0x11940, 0x11940),
    (0x11942, 0x11943),
    (0x119d1, 0x119d7),
    (0x119da, 0x119e0),
    (0x119e4, 0x119e4),
    (0x11a01, 0x11a0a),
    (0x11a33, 0x11a39),
    (0x11a3b, 0x11a3e),
    (0x11a47, 0x11a47),
    (0x11a51, 0x11a5b),
    (0x11a8a, 0x11a99),
    (0x11c2f, 0x11c36),
    (0x11c38, 0x11c3f),
    (0x11c92, 0x11ca7),
    (0x11ca9, 0x11cb6),
    (0x11d31, 0x11d36),
    (0x11d3a, 0x11d3a),
    (0x11d3c, 0x11d3d),
    (0x11d3f, 0x11d45),
    (0x11d47, 0x11d47),
    (0x11d8a, 0x11d8e),
    (0x11d90, 0x11d91),
    (0x11d93, 0x11d97),
    (0x11ef3, 0x11ef6),
    (0x16af0, 0x16af4),
    (0x16b30, 0x16b36),
    (0x16f4f, 0x16f4f),
    (0x16f51, 0x16f87),
    (0x16f8f, 0x16f92),
    (0x16fe4, 0x16fe4),
    (0x16ff0, 0x16ff1),
    (0x1bc9d, 0x1bc9e),
    (0x1cf00, 0x1cf2d),
    (0x1cf30, 0x1cf46),
    (0x1d165, 0x1d169),
    (0x1d16d, 0x1d172),
    (0x1d17b, 0x1d182),
    (0x1d185, 0x1d18b),
    (0x1d1aa, 0x1d1ad),
    (0x1d242, 0x1d244),
    (0x1da00, 0x1da36),
    (0x1da3b, 0x1da6c),
    (0x1da75, 0x1da75),
    (0x1da84, 0x1da84),
    (0x1da9b, 0x1da9f),
    (0x1daa1, 0x1daaf),
    (0x1e000, 0x1e006),
    (0x1e008, 0x1e018),
    (0x1e01b, 0x1e021),
    (0x1e023, 0x1e024),
    (0x1e026, 0x1e02a),
    (0x1e130, 0x1e136),
    (0x1e2ae, 0x1e2ae),
    (0x1e2ec, 0x1e2ef),
    (0x1e8d0, 0x1e8d6),
    (0x1e944, 0x1e94a),
    (0xe0100, 0xe01ef),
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
fn is_mark(ch: char) -> bool {
    let cp = ch as u32;
    let idx = MARK_RANGES.partition_point(|&(lo, _)| lo <= cp);
    idx > 0 && MARK_RANGES.get(idx - 1).is_some_and(|&(_, hi)| cp <= hi)
}

#[inline]
fn is_regional_indicator(ch: char) -> bool {
    ('\u{1f1e6}'..='\u{1f1ff}').contains(&ch)
}

#[inline]
fn is_emoji_tag(ch: char) -> bool {
    ('\u{e0020}'..='\u{e007f}').contains(&ch)
}

#[inline]
fn is_skin_tone(ch: char) -> bool {
    ('\u{1f3fb}'..='\u{1f3ff}').contains(&ch)
}

#[inline]
fn is_pictographic(ch: char) -> bool {
    matches!(
        ch,
        '\u{00a9}'
            | '\u{00ae}'
            | '\u{203c}'
            | '\u{2049}'
            | '\u{2122}'
            | '\u{2139}'
            | '\u{2194}'..='\u{21aa}'
            | '\u{2300}'..='\u{23ff}'
            | '\u{25aa}'..='\u{25fe}'
            | '\u{2600}'..='\u{27bf}'
            | '\u{2934}'..='\u{2935}'
            | '\u{2b00}'..='\u{2bff}'
            | '\u{3030}'
            | '\u{303d}'
            | '\u{3297}'
            | '\u{3299}'
            | '\u{1f000}'..='\u{1f1e5}'
            | '\u{1f200}'..='\u{1f3fa}'
            | '\u{1f400}'..='\u{1faff}'
    )
}

fn extends_unit(unit: &[char], ch: char) -> bool {
    if is_mark(ch) || ch == ZWJ || is_emoji_tag(ch) {
        return true;
    }
    if unit.last().copied() == Some(ZWJ) {
        if !is_pictographic(ch) {
            return false;
        }
        let mut i = unit.len().saturating_sub(1);
        while i > 0 {
            i -= 1;
            let prev = unit.get(i).copied().unwrap_or('\0');
            if !(is_mark(prev) || is_skin_tone(prev) || is_emoji_tag(prev)) {
                return is_pictographic(prev);
            }
        }
        return false;
    }
    if is_skin_tone(ch) {
        return true;
    }
    is_regional_indicator(ch)
        && unit.len() == 1
        && unit.first().copied().is_some_and(is_regional_indicator)
}

fn match_re_char(actual: char, pat: u8) -> bool {
    match pat {
        b'i' => matches!(actual, 'i' | 'I' | '\u{0130}' | '\u{0131}'),
        b's' => matches!(actual, 's' | 'S' | '\u{017f}'),
        _ => actual.is_ascii() && actual.to_ascii_lowercase() == (pat as char),
    }
}

/// Matches `\[(/?)(slow|fast|emphasis|spell)\]` under Python `re.IGNORECASE`.
fn match_tag_at(s: &str) -> Option<(usize, bool, String)> {
    let rest = s.strip_prefix('[')?;
    let (is_close, after_slash) = match rest.strip_prefix('/') {
        Some(r) => (true, r),
        None => (false, rest),
    };
    for &pat in &[b"slow".as_slice(), b"fast", b"emphasis", b"spell"] {
        let mut chars = after_slash.chars();
        let mut matched_bytes = 0usize;
        let mut ok = true;
        for &b in pat {
            if let Some(c) = chars.next()
                && match_re_char(c, b)
            {
                matched_bytes += c.len_utf8();
            } else {
                ok = false;
                break;
            }
        }
        if ok && chars.next() == Some(']') {
            let raw_name = after_slash.get(..matched_bytes)?;
            let slash_len = if is_close { 1 } else { 0 };
            return Some((
                1 + slash_len + matched_bytes + 1,
                is_close,
                raw_name.to_lowercase(),
            ));
        }
    }
    None
}

#[derive(Clone, Copy, PartialEq)]
struct Prosody {
    speed: Option<f64>,
    spell: bool,
    emphasis: bool,
}

fn resolve_stack(stack: &[String]) -> Result<Prosody, String> {
    let mut speed = None;
    let mut spell = false;
    let mut emphasis = false;
    for name in stack {
        match name.as_str() {
            "slow" => speed = Some(SLOW_SPEED),
            "fast" => speed = Some(FAST_SPEED),
            "emphasis" => {
                speed = Some(EMPHASIS_SPEED);
                emphasis = true;
            }
            "spell" => spell = true,
            other => return Err(format!("KeyError: '{other}'")),
        }
    }
    Ok(Prosody {
        speed,
        spell,
        emphasis,
    })
}

fn segment_to_json(text: String, p: Prosody) -> Value {
    json!({
        "text": text,
        "speed": p.speed,
        "spell": p.spell,
        "emphasis": p.emphasis,
    })
}

/// Port of `parse_ssml_lite` (`backend/services/ssml_lite.py:88`).
pub fn parse_ssml_lite(text: Option<String>) -> Result<Vec<Value>, String> {
    let Some(text) = text else {
        return Ok(Vec::new());
    };
    if text.is_empty() {
        return Ok(Vec::new());
    }
    if !text.contains('[') {
        return Ok(vec![segment_to_json(
            text,
            Prosody {
                speed: None,
                spell: false,
                emphasis: false,
            },
        )]);
    }

    let mut segments: Vec<(String, Prosody)> = Vec::new();
    let mut stack: Vec<String> = Vec::new();
    let mut last = 0usize;
    let mut pos = 0usize;

    let emit = |chunk: &str,
                stack: &[String],
                segments: &mut Vec<(String, Prosody)>|
     -> Result<(), String> {
        if chunk.is_empty() {
            return Ok(());
        }
        let props = resolve_stack(stack)?;
        if let Some(prev) = segments.last_mut()
            && prev.1 == props
        {
            prev.0.push_str(chunk);
            return Ok(());
        }
        segments.push((chunk.to_string(), props));
        Ok(())
    };

    while let Some(rel) = text.get(pos..).and_then(|tail| tail.find('[')) {
        let m_start = pos + rel;
        if let Some((m_len, is_close, name)) = text.get(m_start..).and_then(match_tag_at) {
            emit(text.get(last..m_start).unwrap_or(""), &stack, &mut segments)?;
            last = m_start + m_len;
            pos = last;
            if is_close {
                if let Some(idx) = stack.iter().rposition(|n| n == &name) {
                    stack.remove(idx);
                }
            } else {
                stack.push(name);
            }
        } else {
            pos = m_start + 1;
        }
    }
    emit(text.get(last..).unwrap_or(""), &stack, &mut segments)?;

    Ok(segments
        .into_iter()
        .map(|(txt, props)| segment_to_json(txt, props))
        .collect())
}

/// Port of `spell_out` (`backend/services/ssml_lite.py:267`).
pub fn spell_out(word: Option<String>) -> Result<String, String> {
    let Some(word) = word else {
        return Ok(String::new());
    };
    if word.is_empty() {
        return Ok(String::new());
    }
    let mut out_units: Vec<String> = Vec::new();
    for token in word.split(is_py_space).filter(|t| !t.is_empty()) {
        let mut units: Vec<Vec<char>> = Vec::new();
        for ch in token.nfc() {
            let extend = units.last().is_some_and(|u| extends_unit(u, ch));
            if extend {
                if let Some(last_u) = units.last_mut() {
                    last_u.push(ch);
                }
            } else {
                units.push(vec![ch]);
            }
        }
        for u in units {
            out_units.push(u.into_iter().collect());
        }
    }
    Ok(out_units.join(" "))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_handles_nested_unclosed_and_none() {
        assert_eq!(parse_ssml_lite(None), Ok(vec![]));
        assert_eq!(parse_ssml_lite(Some(String::new())), Ok(vec![]));
        assert_eq!(
            parse_ssml_lite(Some("[slow][/slow]".to_string())),
            Ok(vec![])
        );
        let segs =
            parse_ssml_lite(Some("[slow]a[fast]b[/fast]c[/slow]".to_string())).unwrap_or_default();
        assert_eq!(segs.len(), 3);
        assert_eq!(segs[0]["speed"], json!(0.85));
        assert_eq!(segs[1]["speed"], json!(1.15));
        assert_eq!(segs[2]["speed"], json!(0.85));
    }

    #[test]
    fn spell_out_handles_nfc_combining_marks_and_emoji_clusters() {
        assert_eq!(
            spell_out(Some("go USA".to_string())),
            Ok("g o U S A".to_string())
        );
        assert_eq!(
            spell_out(Some("cafe\u{0301}".to_string())),
            Ok("c a f \u{00e9}".to_string())
        );
        assert_eq!(
            spell_out(Some("\u{1f1fa}\u{1f1f8}\u{1f1f0}\u{1f1f7}".to_string())),
            Ok("\u{1f1fa}\u{1f1f8} \u{1f1f0}\u{1f1f7}".to_string())
        );
        assert_eq!(
            spell_out(Some("a\u{1f469}\u{1f3fd}\u{200d}\u{1f4bb}".to_string())),
            Ok("a \u{1f469}\u{1f3fd}\u{200d}\u{1f4bb}".to_string())
        );
    }
}
