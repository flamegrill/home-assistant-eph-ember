# Contributing

Use Python 3.14, install requirements-test.txt in a virtual environment, then run:

```sh
python -m pytest -q
ruff check .
ruff format --check .
```

Tests must use simulated transport and must not send real heating commands.
For a new controller mapping, include a minimal anonymised fixture and compare
before/after readings against the native app. A successful send or provisional
library cache is not proof of hardware execution. Document which model, device
type, firmware and mode were checked, and restore all modes after live tests.

Diagnostics omit credentials and gateway/account identifiers, but review names
and schedule information before sharing. Never attach secrets.yaml, .storage,
raw login responses, credentials or private Home Assistant addresses to an issue.

Keep changes scoped to the custom integration and retain the Apache-2.0 notices.
The original icon in brand/ is project artwork, not an official EPH logo.
