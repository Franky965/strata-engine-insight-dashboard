# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.7.0]

### Added
- Bilingual UI (Chinese default / English) with a header language toggle.
  - All static labels moved into an `I18N` dictionary (`zh`/`en`, 71 keys each);
    dynamic render functions use `T(key, args)` with `{a}/{b}` placeholders.
  - Language choice persists in `localStorage`; `document.documentElement.lang`
    is kept in sync (affects browser translation prompts).
  - `?lang=zh|en` query parameter presets the language for embed mode.
  - Language switch re-renders from cached data (no extra network requests).
- Page title changed from `Qwen4 引擎洞察` to the neutral `Strata Engine Insight`
  (rendered title still follows the selected language).

### Changed
- Panel subtitles (`<small>` hints) removed from static HTML; their content is
  preserved in the i18n dictionary for future use.

## [2.6.0]

### Added
- `GET /api/health` endpoint: engine version, model, uptime, and collector status.
- `GET /api/billing` endpoint: cost estimation based on configurable `PRICING`.
- Daily aggregation via incremental log collection into SQLite (`strata_daily.py`).
- Embed mode (`?embed=1&theme=dark|light`) for iframe integration.
- Dark/light theme support with `postMessage` linkage for embedded use.
- Top-N large-request listing.

### Changed
- `/api/stats` response cached and versioned to avoid full re-parsing on every request.
- Collector runs in a background thread; can be disabled with `--no-collector`.
- Pricing constants consolidated into a single `PRICING` dict (edit in one place).

### Fixed
- Date change in the UI now triggers a fresh `/api/stats` request.
- Graceful degradation when `nvidia-smi` is unavailable (GPU temperature).
- Historical rows collected before the collector was enabled are marked `legacy`
  (no fabricated timestamps).

## [2.5.x] and earlier

Initial development versions. See git history for details.