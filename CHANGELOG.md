# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0] - 2026-12-06

首个公开发布版本。整合了开发期迭代的全部功能，首次以统一版本号 1.0 对外发布。
First public release. Consolidates all features from the development-phase iterations, released publicly under the unified version 1.0 for the first time.

### Added
- Zero-dependency Python HTTP service serving an embedded dashboard
  (dark/light themes, bilingual zh/en UI with header language toggle).
- Log parsing engine (`strata_stats.py`): merges server log and engine log,
  outputs call counts, token stats, decode/prefill speeds, cache hit rates,
  and context-bucket distribution.
- Incremental daily collector (`strata_daily.py`): tail-based log ingestion
  into SQLite (WAL mode), with legacy backfill (no fabricated timestamps).
- `/api/stats` endpoint with cached aggregation; `/api/health` endpoint
  (engine version, model, uptime, collector status).
- `/api/billing` endpoint: cost estimation based on configurable `PRICING`.
- Embed mode (`?embed=1&theme=dark|light&lang=zh|en`) for iframe integration,
  with `postMessage` theme linkage.
- Bilingual UI (Chinese default / English): all static labels in an `I18N`
  dictionary (`zh`/`en`, 71 keys each); dynamic renders use `T(key, args)`
  with `{a}/{b}` placeholders; choice persists in `localStorage`;
  `document.documentElement.lang` kept in sync.
- Top-N large-request listing and daily detail table.
- Health bar: engine load state, GPU memory/temperature, RAM/swap, vision
  sidecar process, storage rotation, collector watchdog status.
- Deployment artifacts: systemd unit, install docs, smoke tests.

### Notes
- All modules share the unified version `1.0`. Internal development-stage
  version numbers (dashboard 2.x / collector 1.5.x) are not part of the
  public release; the development history lives in the git history.
- No third-party runtime dependencies (Chart.js is vendored, MIT).