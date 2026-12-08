## `ssml-lite-rs` in Rust

![ssml-lite-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `backend/services/ssml_lite.py` (Python) |
| Comparison | exact |
| Recorded cases matched | 491 / 491 |
| Speedup, call included | 8.0x (geometric mean) |
| Fallback to the original | 0.0% (0 of 491 recorded cases) |
| Switched on | off |
| End state | bindings: the bindings stay as public API: version and document them |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `parse_ssml_lite` | 240 | 10.7 µs | 2.1 µs | 5.0x |
| `spell_out` | 251 | 959.0 µs | 75.9 µs | 13x |

Measured with `rust-anything report` on Intel(R) Core(TM) i3-10105F CPU @ 3.70GHz, 8 cores, Linux: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
