## `dub-qc-rs` in Rust

![dub-qc-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `backend/services/dub_qc.py` (Python) |
| Comparison | exact |
| Recorded cases matched | 285 / 285 |
| Speedup, call included | 2.7x (geometric mean) |
| Fallback to the original | 0.0% (0 of 285 recorded cases) |
| Switched on | off |
| End state | bindings: the bindings stay as public API: version and document them |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `word_error_rate` | 285 | 3.4 µs | 1.3 µs | 2.7x |

### Kept in Python

| Export | Where | Reason |
| --- | --- | --- |
| `score_dub` | `backend/services/dub_qc.py:120` | returns Python SegmentQC dataclass instances; calls Rust word_error_rate |
| `SegmentQC` | `backend/services/dub_qc.py:106` | class: decorated with '@dataclass', public class attribute 'drift', public class attribute 'flagged', public class attribute 'new_end', public class attribute 'new_start', public class attribute 'recognized_text', public class attribute 'seg_id', public class attribute 'target_text' |

Measured with `rust-anything report` on Intel(R) Core(TM) i3-10105F CPU @ 3.70GHz, 8 cores, Linux: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
