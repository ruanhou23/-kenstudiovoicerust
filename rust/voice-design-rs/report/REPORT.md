## `voice-design-rs` in Rust

![voice-design-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `omnivoice/utils/voice_design.py` (Python) |
| Comparison | exact |
| Recorded cases matched | 458 / 458 |
| Speedup, call included | 3.7x (geometric mean) |
| Fallback to the original | 0.0% (0 of 458 recorded cases) |
| Switched on | off |
| End state | bindings: the bindings stay as public API: version and document them |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `sanitize_instruct` | 39 | 6.9 µs | 1.5 µs | 4.6x |
| `instruct_from_vd_states` | 183 | 2.2 µs | 686 ns | 3.2x |
| `heal_design_instruct` | 236 | 2.4 µs | 710 ns | 3.4x |

Measured with `rust-anything report` on Intel(R) Core(TM) i3-10105F CPU @ 3.70GHz, 8 cores, Linux: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
