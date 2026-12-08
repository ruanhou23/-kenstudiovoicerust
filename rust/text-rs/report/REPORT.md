## `text-rs` in Rust

![text-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `omnivoice/utils/text.py` (Python) |
| Comparison | exact |
| Recorded cases matched | 518 / 518 |
| Speedup, call included | 2.1x (geometric mean) |
| Fallback to the original | 0.0% (0 of 518 recorded cases) |
| Switched on | off |
| End state | bindings: the bindings stay as public API: version and document them |

Note: error messages not compared: 1 recorded error checked by class only ('record --messages' compares the text too)

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `chunk_text_punctuation` | 256 | 2.1 µs | 714 ns | 2.9x |
| `add_punctuation` | 231 | 945 ns | 346 ns | 2.7x |
| `parse_pause_markers` | 31 | 1.1 µs | 908 ns | 1.2x |

Measured with `rust-anything report` on Intel(R) Core(TM) i3-10105F CPU @ 3.70GHz, 8 cores, Linux: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
