
# Strata 引擎洞察面板

> [English](README.md) | **中文**



**Strata 引擎洞察面板**——面向 Strata 推理引擎的零依赖用量洞察看板。纯 Python 标准库实现，无需 `pip install`，开箱即用。

[![许可证: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![零依赖](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#功能特性)
[![双语界面](https://img.shields.io/badge/UI-zh%2Fen-orange.svg)](#功能特性)
[![代码规范](https://img.shields.io/badge/code%20style-PEP8-lightgrey.svg)](#)

![Strata 引擎洞察面板 — 监控视图](docs/images/monitor.jpg)

## 功能特性

- **用量统计**：调用次数、prompt/completion token 量、吞吐速率（tok/s）、上下文长度分布、Top-N 大请求排行
- **缓存命中**：expert cache 命中率、KV 复用统计
- **费用预估**：按可配置单价（`PRICING` 常量，可改为你所用模型/服务商的价格）估算费用
- **健康监控**：引擎状态、vision 协程、GPU 温度、内存/swap、数据库与日志存储占用
- **按日聚合**：增量采集日志到 SQLite（WAL 模式），支持按日汇总与历史回填
- **Web 界面**：内置 HTTP 服务 + Chart.js 图表，深色/浅色主题，支持 iframe 嵌入模式
- **双语界面**：中文（默认）与英文，页头一键切换；选择持久化，`?lang=zh|en` 可预置嵌入页语言

![Strata 引擎洞察面板 — 用量视图](docs/images/usage.jpg)

## 架构

```
Strata 引擎日志
    ↓
strata_stats.py（日志解析器，只读）
    ↓
strata_daily.py（增量采集器 → SQLite）
    ↓
strata_dashboard.py（零依赖 HTTP 服务，默认端口 3790）
    ↓
Web 界面（Chart.js 图表）
```

## 安装

### 环境要求

- Python 3.7+（仅标准库，无第三方包）
- 可访问的 Strata 引擎 server 日志与 engine 日志
- 可选：systemd（服务托管）

### 快速开始

1. 克隆仓库：
```bash
git clone https://github.com/Franky965/strata-engine-insight-dashboard.git
cd strata-engine-insight-dashboard
```

2. 在 `src/strata_stats.py` 中配置日志路径：
```python
DEFAULT_SERVER_LOG = "/path/to/your/server.log"
DEFAULT_ENGINE_LOG = "/path/to/your/engine.log"
```

3. 在 `src/strata_daily.py` 中配置数据库路径：
```python
DEFAULT_DB = "/path/to/your/data.sqlite3"
```

4. 启动面板：
```bash
python3 src/strata_dashboard.py --port 3790 --engine-url http://127.0.0.1:8080/v1/status
```

5. 浏览器访问 `http://localhost:3790/`

### systemd 服务（可选）

1. 编辑 `config/strata-dashboard.service`，改为你的实际路径：
```ini
ExecStart=/usr/bin/python3 /opt/strata-dashboard/src/strata_dashboard.py --port 3790 --engine-url http://127.0.0.1:8080/v1/status
StandardOutput=append:/var/log/strata/dashboard.log
```

2. 安装并启动：
```bash
sudo cp config/strata-dashboard.service /etc/systemd/system/
sudo systemctl start strata-dashboard
sudo systemctl enable strata-dashboard
```

## 配置

### 命令行参数

```bash
python3 strata_dashboard.py [OPTIONS]

选项：
  --host HOST          绑定地址（默认 0.0.0.0）
  --port PORT          监听端口（默认 3790）
  --db PATH            SQLite 数据库路径
  --engine-url URL     引擎状态接口（默认 http://127.0.0.1:8080/v1/status）
  --no-collector       禁用后台采集线程
  --version            打印版本并退出
```

`strata_stats.py` 与 `strata_daily.py` 同样支持 `--version`。

### 单价配置

编辑 `src/strata_dashboard.py` 中的 `PRICING` 常量调整费用估算，字段名需完全一致：

```python
PRICING = {
    "model": "你的模型名",
    "tier": "价格档位标签",               # 自由文本，展示在界面
    "input_hit_per_m": 0.02,             # 输入单价（元/百万 token，缓存命中）
    "input_miss_per_m": 1.00,            # 输入单价（元/百万 token，缓存未命中）
    "output_per_m": 4.00,                # 输出单价（元/百万 token）
    "source": "价格来源 URL",             # 价格出处
    "effective": "YYYY-MM-DD",           # 价格生效日期
}
```

费用 = `命中量 × 命中单价 + 未命中量 × 未命中单价 + 输出量 × 输出单价`，再除以 1e6。货币单位由 `per_m` 取值决定（内置示例为人民币 ¥）。

## API 接口

- `GET /` — Web 看板（内嵌 Chart.js 的 HTML）
- `GET /api/stats?scope=all|session|daily` — 统计 JSON
- `GET /api/billing` — 费用预估 JSON
- `GET /api/health` — 健康状态 JSON

## 嵌入模式

支持 iframe 嵌入：
```html
<iframe src="http://localhost:3790/?embed=1&theme=dark" width="100%" height="600"></iframe>
```

参数：
- `embed=1` — 隐藏页头，紧凑布局
- `theme=light|dark` — 配色方案
- `lang=zh|en` — 预置界面语言（覆盖浏览器检测与已保存偏好）

## 项目结构

```
strata-engine-insight-dashboard/
├── src/
│   ├── strata_stats.py       # 日志解析器（只读）
│   ├── strata_daily.py       # 增量采集器 → SQLite
│   └── strata_dashboard.py   # HTTP 服务 + Web 界面
├── static/
│   └── chart.umd.js          # Chart.js v4.4.1（MIT）
├── config/
│   └── strata-dashboard.service  # systemd 单元模板
├── examples/
│   ├── sample_server.log     # 合成样例日志（解析器验证用）
│   └── sample_engine.log     # 合成样例日志（解析器验证用）
├── tests/
│   └── test_smoke.py         # 基础冒烟测试
├── LICENSE                   # MIT 协议
└── README.md                 # 本文件
```

## 无日志试用

仓库内置合成样例日志，可先验证解析器是否正常工作，再指向真实引擎日志：

```bash
python3 src/strata_stats.py \
  --server-log examples/sample_server.log \
  --engine-log examples/sample_engine.log \
  --format md
```

这些文件为纯合成数据，仅用于格式验证——不含任何真实流量、主机名或路径。

## 依赖

- **Python**：仅标准库（`sqlite3`、`json`、`re`、`http.server`、`threading` 等）
- **Chart.js**：v4.4.1（MIT 协议，已内置于 `static/chart.umd.js`）

## 许可

本项目基于 MIT 协议开源——详见 [LICENSE](LICENSE) 文件。

Chart.js 遵循其自身的 MIT 协议（版权归 Chart.js Contributors 所有）。

## 贡献

欢迎贡献！随时可以提交 Pull Request。

## 已知限制

- 需要可访问的引擎日志（server 日志 + engine 日志）
- 采集器启动之前的历史数据会标记为 `legacy`（无时间戳）
- GPU 温度需要 `nvidia-smi`（可选，缺失时优雅降级）
- 费用估算仅为本地计算，非官方账单

## 故障排查

### 面板无法启动
- 检查 Python 版本：`python3 --version`（需要 3.7+）
- 核对 `src/strata_stats.py` 中的日志路径
- 检查端口占用：`lsof -i :3790`

### 没有数据显示
- 确认日志文件存在且可读
- 查看采集器状态：`curl http://localhost:3790/api/health`
- 查看面板日志排错

### 图表不渲染
- 确认 `static/chart.umd.js` 存在
- 检查浏览器控制台的 JavaScript 错误
- 验证 Chart.js 已加载：网络标签页中 chart.umd.js 应返回 200

## 致谢

- Chart.js 可视化库
