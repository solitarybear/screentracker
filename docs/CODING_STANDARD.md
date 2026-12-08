# Coding standard

- Python 3.12, type hints, `from __future__ import annotations`.
- `ruff check` must pass. Line length 110.
- Timestamps are epoch floats. Convert to local time only for display or day boundaries (`common/timeutil.py`).
- The tracker must never crash on a bad sample: exceptions in `tick()` are logged and the loop continues.
- New tracker behaviour needs a test using `FakeProbe` and `FakeClock` (`tests/conftest.py`).
