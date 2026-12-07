# Strata Engine Insight Dashboard（Strata 引擎洞察面板）

> **English** | [中文](README.zh-CN.md)


A zero-dependency engine usage insight dashboard for Strata inference engines. Pure Python standard library — no pip install required.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#installation)
[![Bilingual](https://img.shields.io/badge/UI-zh%2Fen-orange.svg)](#features)
[![Code Style](https://img.shields.io/badge/code%20style-PEP8-lightgrey.svg)](#)

![Strata Engine Insight Dashboard — Monitor view](docs/images/monitor.jpg)

## Features

- **Usage Statistics**: Call count, prompt/completion tokens, throughput (tok/s), context distribution, Top-N large requests
- **Cache Hit Rate**: Expert cache hit rate, KV reuse statistics
- **Estimated Cost**: Calculate costs based on configurable pricing (`PRICING` constant, edit to match your model/provider)
- **Health Monitor**: Engine status, vision sidecar, GPU temperature, RAM/swap, database & log storage size
- **Daily Aggregation**: Incremental log collection to SQLite with daily rollups
- **Web Interface**: Built-in HTTP server with Chart.js visualizations, dark/light theme support, embed mode
- **Bilingual UI**: Chinese (default) and English, switchable from the header; choice persists across reloads, and `?lang=zh|en` presets it for embedded use

![Strata Engine Insight Dashboard — Usage view](docs/images/usage.jpg)

## Architecture

```
Strata Engine Logs
    ↓
strata_stats.py (log parser, read-only)
    ↓
strata_daily.py (incremental collector → SQLite)
    ↓
strata_dashboard.py (zero-dependency HTTP server, port 3790)
    ↓
Web UI with Chart.js charts
```

## Installation

### Requirements

- Python 3.7+ (standard library only, no third-party packages)
- Strata engine with accessible server/engine logs
- Optional: systemd for service management

### Quick Start

1. Clone this repository:
```bash
git clone https://github.com/Franky965/strata-engine-insight-dashboard.git
cd strata-engine-insight-dashboard
```

2. Configure log paths in `src/strata_stats.py`:
```python
DEFAULT_SERVER_LOG = "/path/to/your/server.log"
DEFAULT_ENGINE_LOG = "/path/to/your/engine.log"
```

3. Configure database path in `src/strata_daily.py`:
```python
DEFAULT_DB = "/path/to/your/data.sqlite3"
```

4. Start the dashboard:
```bash
python3 src/strata_dashboard.py --port 3790 --engine-url http://127.0.0.1:8080/v1/status
```

5. Access the web interface at `http://localhost:3790/`

### systemd Service (Optional)

1. Edit `config/strata-dashboard.service` to match your paths:
```ini
ExecStart=/usr/bin/python3 /opt/strata-dashboard/src/strata_dashboard.py --port 3790 --engine-url http://127.0.0.1:8080/v1/status
StandardOutput=append:/var/log/strata/dashboard.log
```

2. Install and start:
```bash
sudo cp config/strata-dashboard.service /etc/systemd/system/
sudo systemctl start strata-dashboard
sudo systemctl enable strata-dashboard
```

## Configuration

### Command Line Arguments

```bash
python3 strata_dashboard.py [OPTIONS]

Options:
  --host HOST          Bind address (default: 0.0.0.0)
  --port PORT          Listen port (default: 3790)
  --db PATH            SQLite database path
  --engine-url URL     Engine status endpoint (default: http://127.0.0.1:8080/v1/status)
  --no-collector       Disable background collector thread
  --version            Print version and exit
```

The same `--version` flag is available on `strata_stats.py` and `strata_daily.py`.

### Pricing Configuration

Edit the `PRICING` constant in `src/strata_dashboard.py` to adjust cost calculations. The field names must match exactly:

```python
PRICING = {
    "model": "Your Model Name",
    "tier": "pricing tier label",        # free-form, shown in the UI
    "input_hit_per_m": 0.02,             # input price per million tokens, cache HIT
    "input_miss_per_m": 1.00,            # input price per million tokens, cache MISS
    "output_per_m": 4.00,                # output price per million tokens
    "source": "pricing source URL",      # where the price came from
    "effective": "YYYY-MM-DD",           # price effective date
}
```

Cost = `hit * input_hit_per_m + miss * input_miss_per_m + completion * output_per_m`, divided by 1e6. Currency unit is whatever your `per_m` values imply (the bundled example uses CNY ¥).

## API Endpoints

- `GET /` — Web dashboard (HTML with embedded Chart.js)
- `GET /api/stats?scope=all|session|daily` — Statistics JSON
- `GET /api/billing` — Cost estimation JSON
- `GET /api/health` — Health status JSON

## Embed Mode

The dashboard supports iframe embedding:
```html
<iframe src="http://localhost:3790/?embed=1&theme=dark" width="100%" height="600"></iframe>
```

Parameters:
- `embed=1` — Hide header, compact layout
- `theme=light|dark` — Color scheme
- `lang=zh|en` — Preset interface language (overrides browser detection and saved preference)

## Project Structure

```
strata-engine-insight-dashboard/
├── src/
│   ├── strata_stats.py       # Log parser (read-only)
│   ├── strata_daily.py       # Incremental collector → SQLite
│   └── strata_dashboard.py   # HTTP server + web UI
├── static/
│   └── chart.umd.js          # Chart.js v4.4.1 (MIT)
├── config/
│   └── strata-dashboard.service  # systemd unit template
├── examples/
│   ├── sample_server.log     # Synthetic sample (parser verification)
│   └── sample_engine.log     # Synthetic sample (parser verification)
├── tests/
│   └── test_smoke.py         # Basic smoke tests
├── LICENSE                   # MIT License
└── README.md                 # This file
```

## Try It Without Your Logs

Synthetic sample logs are bundled so you can verify the parser works before
pointing it at real engine logs:

```bash
python3 src/strata_stats.py \
  --server-log examples/sample_server.log \
  --engine-log examples/sample_engine.log \
  --format md
```

These files are fabricated for format verification only — they contain no real
traffic, hostnames, or paths.

## Dependencies

- **Python**: Standard library only (`sqlite3`, `json`, `re`, `http.server`, `threading`, etc.)
- **Chart.js**: v4.4.1 (MIT License, bundled in `static/chart.umd.js`)

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

Chart.js is included under its own MIT License (Copyright Chart.js Contributors).

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Known Limitations

- Engine logs must be accessible (server log + engine log)
- Historical data before collector startup is marked as `legacy` (no timestamps)
- GPU temperature requires `nvidia-smi` (optional, graceful degradation)
- Cost estimation is local calculation only, not official billing

## Troubleshooting

### Dashboard won't start
- Check Python version: `python3 --version` (needs 3.7+)
- Verify log paths in `src/strata_stats.py`
- Check port availability: `lsof -i :3790`

### No data showing
- Verify log files exist and are readable
- Check collector status: `curl http://localhost:3790/api/health`
- Review dashboard logs for errors

### Charts not rendering
- Ensure `static/chart.umd.js` exists
- Check browser console for JavaScript errors
- Verify Chart.js loaded: network tab should show 200 for chart.umd.js

## Acknowledgments

- Chart.js for the visualization library
- Strata engine team for the logging format specification
