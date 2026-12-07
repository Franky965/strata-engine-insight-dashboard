#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
strata_dashboard.py — Strata 引擎用量仪表盘（零依赖 HTTP 服务）

__version__: 1.0
__updated__: 2026-12-06
__license__: MIT


修订记录:
  2026-12-06        v1.0    首个公开发布版本：整合统计、按日采集、可视化面板、
                          预估费用与健康监控，新增中英文界面切换（中文默认）。
                          （内部迭代开发阶段的历史版本记录未随首次发布公开，
                          开发过程见 git 历史。）
  2026-11-18 01:05  v2.6.0  新增「预估费用」面板（页面最底部，全视图常驻）：
                          (1)【计费口径】按可配置单价（PRICING 常量）折算：
                              输入缓存命中、输入未命中、输出各按 ¥/M 计。
                              全部请求一律按同一口径，不区分真实时段（用户指定口径）。
                          (2)【映射】prompt_tokens→输入；reused(KV 复用)→缓存命中输入；
                              prompt-reused→未命中输入；completion_tokens→输出。
                              reused 为 NULL 时按 0 计（legacy 回填行全部按未命中价，
                              属**保守上界**）；prompt_tokens 缺失的行只计输出费并计入
                              no_prompt 计数，界面上显式标注。
                          (3)【实现】后端 build_billing() 逐条折算 + 按日聚合，走 _cached
                              （与 stats 同一套版本缓存）；新增 GET /api/billing。
                              前端面板含总额/日均/最高日 KPI、每日费用柱状+累计折线、
                              按日明细表（含累计列），随 30s 轮询刷新。
                          (4)【边界】单价常量集中在 PRICING，改价只改一处；legacy 行
                              单独成行放表尾，不与按日数据混算；面板注明「本地自算
                              预估，非任何官方账单」。
  2026-11-07 22:50  v2.5.0  六项优化（用户指定：除「鉴权收口」外全做）：
                          (1)【③ 持久化】scope / 日期区间写入 localStorage，
                              刷新、切主题、重开页面都不再回落到「全部历史」。
                          (2)【⑥ 主题】父页面切主题改为 postMessage 通知
                              （type=strata-theme），不再重载 iframe —— 消除
                              白屏与筛选项丢失；图表刻度/网格色改由 JS 按
                              body[data-theme] 现算并原地 update('none')，
                              服务端不再做字面量替换。
                          (3)【④ 性能债】agg_rows 直接消费 sqlite3.Row（新增
                              _row_get 兼容 dict），聚合路径去掉 dict 转换；
                              聚合不需要顺序，去掉 ORDER BY 排序。实测见
                              strata_daily v1.5.0。
                          (4)【⑤ 缓存】build_stats/build_daily 加结果缓存，
                              键 = 库内容版本(COUNT+MAX(id)) + 参数，TTL 60s
                              兜底。库不变即结果一致，可安全复用；多标签页/
                              手机+PC 同时轮询只算一次。响应新增 cache_state=hit|miss（不能叫 cache，与统计块重名）。
                          (5)【health】健康条不变；/api/health 未加缓存（实测
                              36ms，nvidia-smi 是大头，缓存会掩盖实时温度）。
  2026-11-07 22:05  v2.4.1  修正嵌入模式两处问题：① header 整块被隐藏导致
                          「全部历史/当前会话/按日查看」切换条消失（改为只隐藏 h1）；
                          ② iframe 隐藏时 document.hidden 仍为 false，看板照常每
                          30s 打 /api/stats（scope=all 实测 0.55s）→ 新增 postMessage
                          暂停协议（type=strata-usage，paused=true/false）。
  2026-11-07 21:55  v2.4.0  方案B：新增 ?embed=1 嵌入模式（隐藏页头、收紧内边距）
                          与 ?theme=light|dark 调色板切换（浅色下替换图表
                          刻度/网格硬编码色），供官方 Web app 的 Usage 标签
                          以 iframe 引用；纯增量，原有 / 与 /api/* 行为不变。
  2026-11-04 00:10  v2.3.0  四项新功能（对应 11-03 新功能清单 ②④⑤⑥；①GPU 面板
                          与③IM 告警经用户决定不做）：
                          (1) 【⑤ 视觉侧车】health 新增 vision_sidecar：
                              strata-vision 独立进程存活检查（pgrep 主进程 cmdline
                              含 --mmproj 的 0.1.44 视觉侧车）。侧车挂了图像输入
                              静默 404，此前 health 只查主引擎完全不可见。
                          (2) 【④ TTFT】默认视图新增「首 Token 等待（估算）」
                              KPI + 按日列（prompt/prefill 估算，数据来自
                              strata_daily v1.4.0 agg_rows.ttft_est）。
                          (3) 【② 来源分布】Token 面板比率区新增 prompt 明细来源
                              分布（engine 配对 vs server 行），反映 engine FIFO
                              配对质量。
                          (4) 【⑥ 存储面板】health 新增 storage（sqlite 体积 +
                              日志现役/轮转份数，来自 sd.storage_status），
                              健康条展示 → 直接验证 logrotate 在轮转。
  2026-11-03 22:30  v2.2.0  四项优化（对应 11-03 审计 O1–O4）：
                          (1) 【O1 架构】scope=all 改走 SQLite（sd.aggregate_all，
                              毫秒级）：此前日志每有新行就全量重解析 14MB/19.8万行
                              （实测 290ms，随日志增长线性变慢）。历史先经
                              seed_legacy 一次性回填进库（day='legacy'，不编造日期），
                              统计链与日志解耦 → **日志可安全轮转**（待办 #8 解除）。
                              scope=session 保留日志解析：轮转后当前文件天然只含
                              当前会话，语义反而更准。启动时自动回填（幂等）。
                          (2) 【O2 盲区】health 新增 host: {ram_used_gib, ram_total_gib,
                              swap_used_gib, swap_total_gib}（读 /proc/meminfo），
                              健康条展示；swap 占用 >6 GiB 标红。
                          (3) 【O3 韧性】采集线程新鲜度看门狗：health 计算
                              collector.stale_secs（距上次成功轮询），>90s 时
                              collector.stale=true，健康条标"采集停摆"。
                          (4) 【O4 杂项】启动打印版本串改用 __version__（此前写死
                              v2.0.0 与实际不符）；配套 unit 加 MemoryMax=512M
                              （drop-in，见部署记录）。
  2026-10-27 10:52  v2.1.0  全面优化（性能/边界/可维护性）：
                          (1) 【边界】daily 的 from/to 日期参数校验：非法格式或
                              from>to 显式 400（此前非法值进 SQL 字符串比较只会
                              静默返回空结果）。
                          (2) 【性能】解析缓存改为每个 scope 各留最新一份：
                              此前 clear() 只留一份，all/session 来回切每次都要
                              重新解析 13.4 万行（~190ms）→ 现二次请求 ~1ms。
                          (3) 【前端】图表原地更新：轮询时不再销毁重建（GC 抖动 +
                              视觉闪烁），有实例时只换 data + update('none')。
                          (4) 【降级】Chart.js 加载失败（本地+CDN 均挂）时跳过图表
                              渲染，KPI 与明细表照常——此前 new Chart 抛异常导致
                              整个渲染链中途崩、表格也没了。
                          (5) 【可维护】引擎状态地址提成 --engine-url 参数，
                              引擎换端口不必改代码。
                          配套 strata_daily v1.2.0：半行保护 / WAL / 游标单事务。
  2026-10-27 10:20  v2.0.1  修复按日视图日期筛选无反应：起始/结束 date 输入框
                              缺少 change 事件绑定，改日期后不会重新请求 /api/stats。
                              为两个输入框加 onchange="onDailyRange()"，新增
                              onDailyRange()，仅 daily 视图触发立即重载。
  2026-10-27 10:40  v2.0.0  修复实测发现的缺陷，并新增按日视图与引擎健康条：
                          (1) 【严重】scope 参数无校验：传 scope=daily 等未知值会静默
                              降级为 all，返回的 JSON 里 scope 字段被改写成请求值，
                              数据却是全量 → 静默给错数据。改为白名单校验，
                              未知 scope 返回 400 并说明可用值。
                          (2) 【口径误导】Token 构成面板把绝对量（prompt_sum，
                              单位百万）与百分比混在同一个进度条里，prompt 总量条
                              恒为 100% 宽，读者会误读成「占比 100%」。改为
                              「总量（数值）」与「比率（进度条）」两个分区。
                          (3) 【口径缺失】草稿接受率 / prompt 复用率只覆盖 engine
                              log 当前会话段（实测 engine_paired 2004 / 7322 = 27%），
                              面板却与全量指标并列展示。改为在指标旁显式标注覆盖度。
                          (4) 【可用性】Chart.js 依赖公网 CDN（实测 远程首访
                              6.3s），内网断网即图表全挂。改为本地 /static 优先、
                              CDN 兜底。
                          (5) 【性能】每次 /api/stats 都全量重解析 9.3MB / 13.4 万行
                              日志（all 实测 190ms）。加「日志 mtime+size」为键的
                              解析缓存，多标签页并发时只解析一次。
                          (6) 【可观测】新增 /api/health：引擎版本、模型、运行时长、
                              并发、GPU 温度/显存、采集器状态。面板顶部新增健康条，
                              并支持引擎版本随产线升级自动显示。
                          (7) 【健壮性】轮询失败不再只写一行文字：保留上次成功数据
                              并叠加过期横幅与连续失败计数；页面隐藏时暂停轮询。
                          (8) 【新增】按日视图：数据来自新增的 strata_daily.py
                              增量采集器（SQLite）。因引擎日志本身不带时间戳，
                              历史调用无法按日回溯，故按日数据自采集器启用之日起
                              累积，界面明确标注起点，不编造历史日期。
  2026-10-23 22:00  v1.0.0  初版：http.server 常驻服务，/ 提供内嵌深色仪表盘，
                            /api/stats 复用 strata_stats 解析输出 JSON。


用法:
  python3 strata_dashboard.py [--host 0.0.0.0] [--port 3790]
                               [--no-collector] [--db PATH]

后台: setsid nohup python3 strata_dashboard.py --port 3790 \
        > dashboard.log 2>&1 &

依赖: 同目录的 strata_stats.py（解析逻辑复用）、strata_daily.py（按日采集）。
数据口径与已知限制见 strata_stats.py 顶部说明；前端页面底部有同样提示。


------ English ------

strata_dashboard.py - Strata engine usage dashboard (zero-dependency HTTP server)

__version__: 1.0
__updated__: 2026-12-06
__license__: MIT


Revision history:
  2026-12-06        v1.0    First public release: consolidates statistics, daily
                          collection, visualization panels, estimated cost and
                          health monitoring; adds zh/en UI switching (Chinese default).
                          (Records from the internal iteration phase are not
                          published with the first release; see git history.)
  2026-11-18 01:05  v2.6.0  Added "Estimated Cost" panel (bottom of page, always
                          visible in all views):
                          (1) [pricing model] Converted at configurable unit
                              prices (PRICING constant): input cache hit, input
                              cache miss and output are each billed per M tokens
                              (yuan). All requests use the same flat model, no
                              real time-of-day distinction (user-specified).
                          (2) [mapping] prompt_tokens -> input; reused (KV reuse)
                              -> cache-hit input; prompt-reused -> miss input;
                              completion_tokens -> output. NULL reused counts as
                              0 (all legacy backfill rows are priced as misses -
                              a conservative upper bound); rows missing
                              prompt_tokens are charged output cost only and
                              counted in no_prompt, labeled explicitly in the UI.
                          (3) [implementation] Backend build_billing() computes
                              per row and aggregates by day, routed through
                              _cached (same version cache as stats); added
                              GET /api/billing. Frontend panel shows total /
                              daily avg / peak day KPIs, daily cost bars +
                              cumulative line, per-day detail table (with
                              cumulative column), refreshed with the 30s poll.
                          (4) [edge cases] Unit prices centralized in PRICING -
                              change prices in one place only; legacy rows are
                              listed as a separate row at the end of the table,
                              never mixed into daily data; panel notes "locally
                              computed estimate, not any official bill".
  2026-11-07 22:50  v2.5.0  Six optimizations (user-specified: all but "auth
                          lockdown"):
                          (1) [3 persistence] scope / date range written to
                              localStorage; refresh, theme switch and reopening
                              the page no longer fall back to "All History".
                          (2) [6 theme] Parent page theme switch is now a
                              postMessage notification (type=strata-theme)
                              instead of an iframe reload - removes white flash
                              and lost filters; chart tick/grid colors are
                              recomputed by JS from body[data-theme] and updated
                              in place via update('none'); the server no longer
                              does literal replacement.
                          (3) [4 perf debt] agg_rows consumes sqlite3.Row
                              directly (added _row_get for dict compatibility);
                              dict conversion removed from the aggregation path;
                              aggregation needs no order, ORDER BY removed.
                              Measured in strata_daily v1.5.0.
                          (4) [5 cache] build_stats/build_daily results cached;
                              key = DB content version (COUNT+MAX(id)) + params,
                              TTL 60s as backstop. Unchanged DB => identical
                              results, safe to reuse; concurrent tabs /
                              phone+PC polling compute only once. Response adds
                              cache_state=hit|miss (cannot be named "cache" -
                              collides with the stats block).
                          (5) [health] Health bar unchanged; /api/health not
                              cached (measured 36ms, nvidia-smi dominates;
                              caching would mask real-time temperature).
  2026-11-07 22:05  v2.4.1  Fixed two embed-mode issues: (1) the whole header
                          was hidden, which also removed the "All History /
                          Current Session / Daily" switcher (now only h1 is
                          hidden); (2) when the iframe is hidden document.hidden
                          stays false and the dashboard kept polling
                          /api/stats every 30s (scope=all measured 0.55s) ->
                          added postMessage pause protocol (type=strata-usage,
                          paused=true/false).
  2026-11-07 21:55  v2.4.0  Plan B: added ?embed=1 embed mode (hide page head,
                          tighter padding) and ?theme=light|dark palette switch
                          (light theme replaces hardcoded chart tick/grid
                          colors), for the official web app's Usage tab to
                          embed via iframe; purely additive - existing / and
                          /api/* behavior unchanged.
  2026-11-04 00:10  v2.3.0  Four new features (items 2/4/5/6 of the 11-03
                          feature list; 1 GPU panel and 3 IM alerts declined by
                          the user):
                          (1) [5 vision sidecar] health adds vision_sidecar:
                              liveness check of the standalone strata-vision
                              process (pgrep on main process whose cmdline
                              contains --mmproj, the 0.1.44 vision sidecar). If
                              the sidecar dies, image input silently 404s;
                              previously health only checked the main engine,
                              completely blind to this.
                          (2) [4 TTFT] Default view adds "Time to First Token
                              (estimated)" KPI + per-day column (prompt/prefill
                              estimate, from strata_daily v1.4.0
                              agg_rows.ttft_est).
                          (3) [2 source mix] Token panel ratio section adds
                              prompt-detail source distribution (engine paired
                              vs server rows), reflecting engine FIFO pairing
                              quality.
                          (4) [6 storage panel] health adds storage (sqlite size
                              + active/rotated log copies, from sd.storage_status),
                              shown in the health bar -> directly verifies
                              logrotate is rotating.
  2026-11-03 22:30  v2.2.0  Four optimizations (items O1-O4 of the 11-03 audit):
                          (1) [O1 architecture] scope=all now goes through
                              SQLite (sd.aggregate_all, millisecond-level):
                              previously every new log line triggered a full
                              re-parse of 14MB / 198k lines (measured 290ms,
                              degrading linearly as the log grows). History is
                              backfilled once into the DB via seed_legacy
                              (day='legacy', dates not fabricated); the stats
                              chain is decoupled from the log -> logs can now be
                              rotated safely (todo #8 cleared). scope=session
                              keeps log parsing: after rotation the current file
                              naturally contains only the current session - the
                              semantics are actually more accurate. Auto-backfill
                              at startup (idempotent).
                          (2) [O2 blind spot] health adds host:
                              {ram_used_gib, ram_total_gib, swap_used_gib,
                              swap_total_gib} (from /proc/meminfo), shown in the
                              health bar; swap usage >6 GiB highlighted red.
                          (3) [O3 resilience] Collector freshness watchdog:
                              health computes collector.stale_secs (time since
                              last successful poll); >90s sets
                              collector.stale=true and the bar shows "collector
                              stale".
                          (4) [O4 misc] Startup version string now uses
                              __version__ (previously hardcoded v2.0.0, out of
                              sync); matching unit adds MemoryMax=512M (drop-in,
                              see deployment record).
  2026-10-27 10:52  v2.1.0  Full optimization pass (performance / edge cases /
                          maintainability):
                          (1) [edge] daily from/to date parameter validation:
                              malformed format or from>to now returns explicit
                              400 (previously illegal values fed into SQL string
                              comparison silently returned empty results).
                          (2) [performance] Parse cache now keeps the latest
                              entry per scope: previously clear() kept only one,
                              so switching all/session back and forth re-parsed
                              134k rows (~190ms) every time -> second request
                              now ~1ms.
                          (3) [frontend] Charts updated in place: polling no
                              longer destroys/recreates (GC churn + visual
                              flicker); existing instances just swap data +
                              update('none').
                          (4) [degradation] If Chart.js fails to load (both
                              local + CDN down), chart rendering is skipped and
                              KPIs + tables still render - previously new Chart
                              threw and crashed the whole render chain mid-way,
                              taking the tables down too.
                          (5) [maintainability] Engine status address extracted
                              to --engine-url parameter; engine port changes no
                              longer require code edits.
                          Matching strata_daily v1.2.0: half-line protection /
                          WAL / cursor in single transaction.
  2026-10-27 10:20  v2.0.1  Fixed daily-view date filter being unresponsive:
                          the start/end date inputs lacked change-event
                          bindings, so changing the date never re-requested
                          /api/stats. Added onchange="onDailyRange()" to both
                          inputs and onDailyRange(), which reloads immediately
                          only in the daily view.
  2026-10-27 10:40  v2.0.0  Fixed defects found in field testing; added daily
                          view and engine health bar:
                          (1) [critical] No scope parameter validation: unknown
                              values like scope=daily silently degraded to all,
                              and the JSON scope field was rewritten to the
                              requested value while the data was full history -
                              silently wrong data. Now whitelisted; unknown
                              scope returns 400 listing allowed values.
                          (2) [misleading metric] Token composition panel mixed
                              absolute amounts (prompt_sum, in millions) with
                              percentages in the same progress bars; the prompt
                              total bar was always 100% wide and could be
                              misread as "100% share". Split into "Totals
                              (numbers)" and "Ratios (progress bars)" sections.
                          (3) [missing metric] Draft acceptance / prompt reuse
                              rates only cover the engine log current session
                              segment (measured engine_paired 2004 / 7322 =
                              27%), yet the panel displayed them side by side
                              with full-scope metrics. Now coverage is labeled
                              explicitly next to the metric.
                          (4) [usability] Chart.js depended on public CDN
                              (measured first visit 6.3s); charts broke entirely
                              on intranet outage. Now local /static first, CDN
                              fallback.
                          (5) [performance] Every /api/stats re-parsed the
                              9.3MB / 134k-line log in full (all measured 190ms).
                              Added parse cache keyed on log mtime+size;
                              concurrent tabs parse only once.
                          (6) [observability] Added /api/health: engine version,
                              model, uptime, concurrency, GPU temp/VRAM,
                              collector state. Health bar added at the top of
                              the panel, with engine version shown
                              automatically as production upgrades.
                          (7) [robustness] Poll failures no longer just write a
                              text line: last successful data is kept with a
                              stale banner and consecutive failure counter;
                              polling pauses when the page is hidden.
                          (8) [new] Daily view: data from the new
                              strata_daily.py incremental collector (SQLite).
                              Engine logs carry no timestamps, so historical
                              calls cannot be back-traced by day; daily data
                              accumulates from the day the collector was
                              enabled, origin labeled in the UI, no fabricated
                              historical dates.
  2026-10-23 22:00  v1.0.0  Initial version: persistent http.server service;
                            / serves the embedded dark dashboard; /api/stats
                            reuses strata_stats parsing and outputs JSON.


Usage:
  python3 strata_dashboard.py [--host 0.0.0.0] [--port 3790]
                               [--no-collector] [--db PATH]

Background: setsid nohup python3 strata_dashboard.py --port 3790 \
        > dashboard.log 2>&1 &

Dependencies: strata_stats.py in the same directory (parsing logic reuse),
strata_daily.py (daily collection). See the top of strata_stats.py for data
semantics and known limitations; the frontend page footer carries the same note.
"""

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

__version__ = "1.0"   # v1.0: 开源首发版本，三模块统一版本号 / open-source first release, unified version across all three modules

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strata_stats as ss
import strata_daily as sd

HERE = Path(__file__).resolve().parent
# static/ 在仓库根目录（与 src/ 同级），不在 src/ 下
# static/ lives at the repo root (sibling of src/), not under src/
STATIC_DIR = (HERE.parent / "static") if (HERE.parent / "static").is_dir() else (HERE / "static")
DB_PATH = sd.DEFAULT_DB

# 允许的 scope 白名单。未知值必须 400，不能静默降级。
# Allowed scope whitelist. Unknown values must return 400, never degrade silently.
SCOPES = ("all", "session", "daily")

# daily 日期参数格式（YYYY-MM-DD）/ daily date parameter format (YYYY-MM-DD)
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

# 引擎状态地址（CLI 可覆盖，引擎换端口不必改代码）
# Engine status URL (CLI-overridable; engine port changes need no code edits)
ENGINE_URL = "http://127.0.0.1:8080/v1/status"  # 按实际引擎地址配置 / configure to your actual engine address

# v2.2.0：统计链全走 SQLite，日志解析缓存（_parse_cache/_log_key）已移除。
# 日志只由采集线程增量 tail，dashboard 请求路径不再读日志。
# v2.2.0: the stats chain goes fully through SQLite; the log parse cache
# (_parse_cache/_log_key) was removed. Logs are only incrementally tailed by
# the collector thread; the dashboard request path no longer reads logs.

# 健康信息缓存（5s），避免每次页面刷新都打 nvidia-smi
# Health-info cache (5s) so every page refresh does not hit nvidia-smi
_health_cache = {"ts": 0, "data": None}
_health_lock = threading.Lock()

# 采集线程状态 / Collector thread state
_collector = None
_collector_state = {"running": False, "last_run": None, "last_error": None, "runs": 0}


# ---------------------------------------------------------------- 引擎健康 / Engine health

def _fetch_engine_status():
    """取 Strata 引擎 /v1/status（本地环回，短超时）。

    Fetch Strata engine /v1/status (local loopback, short timeout).
    """
    import urllib.request
    url = ENGINE_URL
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


def _fetch_gpu():
    """取 GPU 温度/显存（nvidia-smi，缺失时返回 None）。

    Fetch GPU temperature/VRAM via nvidia-smi (returns None if unavailable).
    """
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,temperature.gpu,memory.used,memory.total,"
             "utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5)
        if out.returncode != 0 or not out.stdout.strip():
            return None
        p = [x.strip() for x in out.stdout.strip().splitlines()[0].split(",")]
        return {
            "name": p[0],
            "temp_c": int(p[1]) if p[1].isdigit() else None,
            "mem_used_mib": int(p[2]) if p[2].isdigit() else None,
            "mem_total_mib": int(p[3]) if p[3].isdigit() else None,
            "util_pct": int(p[4]) if p[4].isdigit() else None,
        }
    except Exception:  # noqa: BLE001
        return None




def _today_stats():
    """今日用量：请求数 / 输出 token / 忙时（分钟）/ 零复用率（请求数口径）。
    数据源 strata_daily.sqlite3 的 requests 表（day = 今天）。

    Today's usage: request count / output tokens / busy minutes / zero-reuse
    rate (request-count basis). Source: requests table of
    strata_daily.sqlite3 (day = today).
    """
    try:
        import sqlite3  # noqa: PLC0415
        day = time.strftime("%Y-%m-%d")
        c = sqlite3.connect(DB_PATH, timeout=10)
        c.row_factory = sqlite3.Row
        rs = [dict(r) for r in c.execute(
            "SELECT prompt_tokens, completion_tokens, wall_s, reused, cancelled "
            "FROM requests WHERE day = ?", (day,))]
        c.close()
    except Exception:  # noqa: BLE001
        return None
    n = len(rs)
    out = sum(r["completion_tokens"] or 0 for r in rs)
    busy = sum(r["wall_s"] or 0 for r in rs)
    wp = [r for r in rs if (r["prompt_tokens"] or 0) > 0]
    zero = sum(1 for r in wp if (r["reused"] or 0) == 0)
    return {
        "date": day,
        "requests": n,
        "out_tokens": out,
        "busy_min": round(busy / 60.0, 1),
        "zero_reuse_pct": round(zero * 100.0 / len(wp), 1) if wp else None,
    }


def _fetch_mem():
    """v2.2.0（O2）：读 /proc/meminfo，返回主机 RAM/swap 占用（GiB）。

    v2.2.0 (O2): read /proc/meminfo, return host RAM/swap usage in GiB.
    """
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, _, v = line.partition(":")
                info[k.strip()] = int(v.strip().split()[0])  # kB
        gib = lambda kb: round(kb / 1048576.0, 1)
        mt, mu = info.get("MemTotal", 0), info.get("MemAvailable", 0)
        st, sf = info.get("SwapTotal", 0), info.get("SwapFree", 0)
        return {
            "ram_used_gib": gib(mt - mu), "ram_total_gib": gib(mt),
            "swap_used_gib": gib(st - sf), "swap_total_gib": gib(st),
        }
    except OSError:
        return None


def _collector_freshness():
    """v2.2.0（O3）：采集线程看门狗。last_run 距今 >90s 视为停摆。

    v2.2.0 (O3): collector thread watchdog. last_run older than 90s counts as
    stalled.
    """
    lr = _collector_state["last_run"]
    if lr is None:
        return {"stale": not _collector_state["running"], "stale_secs": None}
    secs = round(time.time() - lr)
    return {"stale": secs > 90, "stale_secs": secs}


def _vision_sidecar():
    """v2.3.0（⑤）：视觉侧车存活检查。

    视觉是独立的 strata-vision 进程（0.1.44，cmdline 带 --mmproj），主引擎
    /v1/status 的 vision.available 只在主进程视角；侧车进程整个消失时图像输入
    会静默 404。用 /proc 扫描 cmdline 判定存活（零依赖，不跑 pgrep 子进程）。

    v2.3.0 (5): vision sidecar liveness check.

    Vision is a standalone strata-vision process (0.1.44, cmdline with
    --mmproj); the main engine's /v1/status vision.available only reflects the
    main process's view. When the sidecar process disappears entirely, image
    input silently 404s. Liveness is determined by scanning /proc cmdlines
    (zero-dependency, no pgrep subprocess).
    """
    target = None
    try:
        for pid_dir in os.listdir("/proc"):
            if not pid_dir.isdigit():
                continue
            try:
                with open(f"/proc/{pid_dir}/cmdline", "rb") as f:
                    cmd = f.read().decode("utf-8", "ignore")
            except OSError:
                continue
            if "strata-vision" in cmd and "--mmproj" in cmd:
                target = int(pid_dir)
                break
    except OSError:
        return {"checked": False}
    if target is None:
        return {"checked": True, "alive": False}
    rss = None
    try:
        with open(f"/proc/{target}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    rss = int(line.split()[1]) // 1024  # MiB
                    break
    except OSError:
        pass
    return {"checked": True, "alive": True, "pid": target, "rss_mib": rss}


def build_health():
    now = time.time()
    with _health_lock:
        if _health_cache["data"] and now - _health_cache["ts"] < 5:
            return _health_cache["data"]

    st = _fetch_engine_status()
    gpu = _fetch_gpu()
    act = st.get("activity") or {}
    data = {
        "engine": st.get("engine"),
        "model": st.get("model"),
        "loaded": st.get("loaded"),
        "uptime_s": st.get("uptime_s"),
        "in_flight": act.get("in_flight"),
        "requests": act.get("requests"),
        "vision_available": (st.get("vision") or {}).get("available"),
        "vision_sidecar": _vision_sidecar(),
        "gpu": gpu,
        "host": _fetch_mem(),
        "today": _today_stats(),
        "collector": {
            "running": _collector_state["running"],
            "runs": _collector_state["runs"],
            "last_run": _collector_state["last_run"],
            "last_error": _collector_state["last_error"],
            **_collector_freshness(),
            **sd.collector_status(DB_PATH),
        },
        "logs": {
            "server_log_bytes": _safe_size(ss.DEFAULT_SERVER_LOG),
            "engine_log_bytes": _safe_size(ss.DEFAULT_ENGINE_LOG),
        },
        "storage": sd.storage_status(DB_PATH),
        "ts": now,
    }
    with _health_lock:
        _health_cache["ts"] = now
        _health_cache["data"] = data
    return data


def _safe_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return None


# ---------------------------------------------------------------- 统计（v2.2.0：全走 SQLite）/ Stats (v2.2.0: fully via SQLite)

def _engine_uptime():
    st = _fetch_engine_status()
    up = st.get("uptime_s")
    return float(up) if isinstance(up, (int, float)) else None


# ---------------------------------------------------------------- 结果缓存 / Result cache
# v2.5.0（④⑤）：/api/stats 每次都要全表取行 + Python 聚合（实测 211ms@14.4k 行）。
# 缓存键 = 库内容版本（COUNT(*)+MAX(id)）+ 请求参数：写库只有 INSERT、没有 UPDATE
# （见 strata_daily 的写路径），版本不变 ⇒ 结果逐字节一致，可安全复用。
# TTL 只是兜底（防止外部进程绕过本应用直接改库）。
# v2.5.0 (4/5): /api/stats does a full-table fetch + Python aggregation every
# time (measured 211ms @ 14.4k rows). Cache key = DB content version
# (COUNT(*)+MAX(id)) + request params: DB writes are INSERT-only, no UPDATE
# (see strata_daily's write path), so unchanged version => byte-identical
# results, safe to reuse. TTL is only a backstop (against external processes
# modifying the DB behind this app's back).
CACHE_TTL_S = 60.0
_CACHE = {}
_CACHE_LOCK = threading.Lock()
_CACHE_STAT = {"hit": 0, "miss": 0}


def _db_version():
    try:
        c = sqlite3.connect(DB_PATH, timeout=5)
        try:
            return c.execute(
                "SELECT COUNT(*), IFNULL(MAX(id),0) FROM requests").fetchone()
        finally:
            c.close()
    except sqlite3.Error:
        return None


def _cached(key, builder):
    ver = _db_version()
    now = time.time()
    if ver is not None:
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
        if hit is not None and hit[0] == ver and (now - hit[1]) < CACHE_TTL_S:
            with _CACHE_LOCK:
                _CACHE_STAT["hit"] += 1
            out = dict(hit[2])
            # 注意：agg_rows 的 "cache" 是复用率/专家命中块，不能用同名键
            # Note: "cache" in agg_rows is the reuse/expert-hit block, so a
            # same-named key cannot be used here
            out["cache_state"] = "hit"
            return out
    payload = builder()
    if ver is not None:
        with _CACHE_LOCK:
            _CACHE[key] = (ver, now, payload)
            _CACHE_STAT["miss"] += 1
            if len(_CACHE) > 24:
                _CACHE.pop(next(iter(_CACHE)))
    out = dict(payload)
    out["cache_state"] = "miss"
    return out


def build_stats(scope):
    """v2.2.0：
    - all  → SQLite 全量聚合（含 legacy 回填行），毫秒级，不再解析日志；
    - session → SQLite 取引擎本次会话窗口（ts ≥ now-uptime）。此前靠解析
      server log 找会话起点，日志一旦轮转就断；改走库后轮转安全。
      引擎状态不可达时退化为「采集器启用以来的全部行」（ts>0）。
    返回单个 dict（含 recent / top_requests）。

    v2.2.0:
    - all  -> full SQLite aggregation (incl. legacy backfill rows),
      millisecond-level, no more log parsing;
    - session -> SQLite query for the engine's current session window
      (ts >= now-uptime). Previously the session start was found by parsing
      the server log, which broke once the log rotated; going through the DB
      makes rotation safe. When the engine status is unreachable it degrades
      to "all rows since the collector was enabled" (ts>0).
    Returns a single dict (incl. recent / top_requests).
    """
    if scope == "all":
        return _cached(("stats", "all"),
                       lambda: sd.aggregate_all(DB_PATH, session_only=False))
    # session：会话窗口由引擎 uptime 推出；uptime 与墙钟同步推进，min_ts 基本恒定。
    # 缓存键带上「引擎本次启动时刻」（30s 粒度）—— 引擎重启后立即失效，
    # 不会把上一会话的数据当成当前会话返回。
    # session: the session window is derived from engine uptime; uptime
    # advances with the wall clock, so min_ts is essentially constant.
    # The cache key includes the "engine boot instant" (30s granularity) -
    # it invalidates immediately after an engine restart, so data from the
    # previous session is never returned as the current session.
    up = _engine_uptime()
    boot = int((time.time() - up) // 30) * 30 if up else 0
    min_ts = (time.time() - up - 60) if up else 0.0
    return _cached(("stats", "session", boot),
                   lambda: sd.aggregate_all(DB_PATH, session_only=True,
                                            min_ts=min_ts))


def build_daily(date_from, date_to):
    return _cached(("daily", date_from, date_to),
                   lambda: sd.aggregate_daily(DB_PATH, date_from, date_to))


# ---------------------------------------------------------------- 预估费用（v2.6.0）/ Estimated cost (v2.6.0)
# 口径：按可配置单价（下方 PRICING 常量）折算本地用量 → 得到「如果这些用量
# 发生在该定价下，要花多少钱」的预估。不是任何官方账单，只是对标参照。
# 映射：prompt→输入；reused(KV 复用)→缓存命中输入；prompt-reused→未命中输入；
#       completion→输出。reused NULL 按 0（= 全部未命中，保守上界）。
# Model: local usage converted at configurable unit prices (PRICING constant
# below) -> an estimate of "what this usage would cost under that pricing".
# Not any official bill, just a reference benchmark.
# Mapping: prompt->input; reused (KV reuse)->cache-hit input;
# prompt-reused->miss input; completion->output. NULL reused counts as 0
# (= all misses, conservative upper bound).
PRICING = {
    "model": "Your Model",
    "tier": "example",
    "input_hit_per_m": 0.02,     # 输入·缓存命中 ¥/M / input cache hit CNY/M
    "input_miss_per_m": 1.00,    # 输入·缓存未命中 ¥/M / input cache miss CNY/M
    "output_per_m": 4.00,        # 输出 ¥/M / output CNY/M
    "source": "edit-me: your pricing source",
    "effective": "2026-01-01",
}


def _billing_of_row(prompt, reused, completion):
    """单条请求的空闲时段费用（元）。prompt 缺失时只计输出费。

    Idle-time cost of a single request (CNY). When prompt is missing, only
    output cost is charged.
    """
    p = prompt or 0
    hit = min(reused or 0, p)
    miss = p - hit
    return (hit * PRICING["input_hit_per_m"]
            + miss * PRICING["input_miss_per_m"]
            + (completion or 0) * PRICING["output_per_m"]) / 1e6


def build_billing():
    """全量按日费用：逐条折算后按 day 汇总。legacy（无日期回填行）单独成行。

    Full per-day cost: converted row by row, then aggregated by day. legacy
    (backfilled rows without dates) is listed as a separate row.
    """
    try:
        c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
        rows = c.execute(
            "SELECT day, prompt_tokens, reused, completion_tokens FROM requests"
        ).fetchall()
        c.close()
    except sqlite3.Error as e:
        return {"error": str(e)}
    days = {}
    for day, prompt, reused, completion in rows:
        d = days.setdefault(day or "legacy", {
            "calls": 0, "no_prompt": 0,
            "prompt_sum": 0, "reused_sum": 0, "completion_sum": 0,
            "cost_hit": 0.0, "cost_miss": 0.0, "cost_out": 0.0,
        })
        d["calls"] += 1
        if not prompt:
            d["no_prompt"] += 1
        p = prompt or 0
        hit = min(reused or 0, p)
        d["prompt_sum"] += p
        d["reused_sum"] += hit
        d["completion_sum"] += completion or 0
        d["cost_hit"] += hit * PRICING["input_hit_per_m"] / 1e6
        d["cost_miss"] += (p - hit) * PRICING["input_miss_per_m"] / 1e6
        d["cost_out"] += (completion or 0) * PRICING["output_per_m"] / 1e6
    out_days = []
    for name in sorted(days):
        d = days[name]
        d["cost"] = round(d["cost_hit"] + d["cost_miss"] + d["cost_out"], 4)
        out_days.append({"date": name, **d})
    total = round(sum(d["cost"] for d in out_days), 2)
    dated = [d for d in out_days if d["date"] != "legacy"]
    return {
        "pricing": PRICING,
        "days": out_days,
        "total_cost": total,
        "days_count": len(dated),
        "avg_daily_cost": round(total / len(dated), 2) if dated else None,
        "max_day": max(dated, key=lambda d: d["cost"])["date"] if dated else None,
        "max_day_cost": max((d["cost"] for d in dated), default=None),
        "ts": time.time(),
    }


# ---------------------------------------------------------------- 采集线程 / Collector thread

def _collector_loop(interval=20):
    """后台增量采集：把日志新增内容写入 SQLite，供按日视图使用。

    Background incremental collection: writes new log content into SQLite for
    the daily view.
    """
    col = sd.DailyCollector(DB_PATH)
    col.load_state()          # 首次会自动把游标置于日志末尾（不编造历史日期）/ first run positions the cursor at the log tail (no fabricated historical dates)
    _collector_state["running"] = True
    while True:
        try:
            r = col.collect_once()
            _collector_state["runs"] += 1
            _collector_state["last_run"] = time.time()
            _collector_state["last_error"] = None
            if r.get("new_requests"):
                print(f"[collector] +{r['new_requests']} requests", flush=True)
        except Exception as e:  # noqa: BLE001
            _collector_state["last_error"] = str(e)
            print(f"[collector] error: {e}", flush=True)
        time.sleep(interval)


def start_collector():
    global _collector
    if _collector is not None:
        return
    t = threading.Thread(target=_collector_loop, name="strata-daily-collector", daemon=True)
    t.start()
    _collector = t


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Strata Engine Insight</title>
<script src="/static/chart.umd.js" onerror="this.remove();var s=document.createElement('script');s.src='https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js';document.head.appendChild(s);"></script>
<style>
  :root{
    --bg:#0f1115; --card:#171a21; --card2:#1e222b; --line:#2a2f3a;
    --tx:#e8eaf0; --tx2:#9aa3b2; --tx3:#5c6575;
    --blue:#378ADD; --amber:#EF9F27; --teal:#1D9E75; --purple:#7F77DD; --coral:#D85A30;
  }
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:var(--bg);color:var(--tx);font:14px/1.6 -apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;padding:20px}
  .wrap{max-width:1400px;margin:0 auto}
  header{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px}
  h1{font-size:18px;font-weight:600}
  h1 small{font-size:12px;color:var(--tx3);font-weight:400;margin-left:8px}
  .tabs{display:flex;gap:6px;flex-wrap:wrap}
  .tab{background:var(--card);border:1px solid var(--line);color:var(--tx2);border-radius:8px;padding:6px 14px;font-size:13px;cursor:pointer}
  .tab.on{background:var(--blue);border-color:var(--blue);color:#fff}
  .tab:hover{border-color:var(--tx3)}
  .health{display:flex;align-items:center;gap:14px;flex-wrap:wrap;background:var(--card);
          border:1px solid var(--line);border-radius:10px;padding:8px 14px;margin-bottom:14px;font-size:12px;color:var(--tx2)}
  .health b{color:var(--tx);font-weight:600}
  .health .sep{width:1px;height:14px;background:var(--line)}
  .pill{display:inline-block;padding:1px 7px;border-radius:5px;font-size:11px;border:1px solid var(--line)}
  .pill.ok{color:var(--teal);border-color:#1D9E7555}
  .pill.bad{color:var(--coral);border-color:#D85A3055}
  .banner{display:none;background:#2a1f18;border:1px solid #D85A3055;color:#f0b9a8;
          border-radius:8px;padding:8px 12px;margin-bottom:12px;font-size:12px}
  .banner.show{display:block}
  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:16px}
  .kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
  .kpi .lab{font-size:12px;color:var(--tx2)}
  .kpi .val{font-size:24px;font-weight:600;margin-top:2px}
  .kpi .sub{font-size:11px;color:var(--tx3);margin-top:2px}
  .kpi .sub .cov{color:var(--amber)}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px}
  @media(max-width:900px){.grid2{grid-template-columns:1fr}}
  .panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
  .panel h2{font-size:14px;font-weight:600;margin-bottom:12px;color:var(--tx)}
  .panel h2 small{font-weight:400;color:var(--tx3);font-size:11px;margin-left:6px}
  .sect{font-size:11px;color:var(--tx3);margin:14px 0 8px;padding-bottom:4px;border-bottom:1px dashed var(--line)}
  .sect:first-of-type{margin-top:0}
  .chartbox{position:relative;height:280px}
  .bar-row{display:flex;align-items:center;gap:10px;margin-bottom:8px;font-size:12px}
  .bar-row .name{width:112px;color:var(--tx2);text-align:right;flex:none}
  .bar-row .track{flex:1;background:var(--card2);border-radius:4px;height:18px;position:relative;overflow:hidden}
  .bar-row .fill{height:100%;border-radius:4px}
  .bar-row .num{width:150px;color:var(--tx2);flex:none;text-align:right}
  .stat-row{display:flex;align-items:baseline;justify-content:space-between;font-size:12px;
            padding:5px 0;border-bottom:1px dashed var(--line)}
  .stat-row:last-child{border-bottom:none}
  .stat-row .k{color:var(--tx2)}
  .stat-row .v{color:var(--tx);font-weight:600;font-variant-numeric:tabular-nums}
  table{width:100%;border-collapse:collapse;font-size:12px}
  th{color:var(--tx3);font-weight:500;text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--card)}
  td{color:var(--tx2);padding:6px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
  tr:hover td{background:var(--card2)}
  .ok{color:var(--teal)} .warn{color:var(--amber)}
  footer{margin-top:16px;font-size:11px;color:var(--tx3);line-height:1.7}
  .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--teal);margin-right:6px;animation:pulse 2s infinite}
  .dot.bad{background:var(--coral);animation:none}
  @keyframes pulse{50%{opacity:.3}}
  .daily-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px}
  @media(max-width:1100px){.daily-grid{grid-template-columns:1fr}}
  .date-range{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
  .date-range input{background:var(--card);border:1px solid var(--line);color:var(--tx);border-radius:6px;padding:4px 10px;font-size:12px;color-scheme:dark}
  .note{font-size:11px;color:var(--tx3);margin-top:10px;line-height:1.6}
  .scroll{overflow:auto}
  .scroll::-webkit-scrollbar{width:8px;height:8px}
  .scroll::-webkit-scrollbar-thumb{background:var(--line);border-radius:4px}
  /* v2.4.0 嵌入模式：供官方 Web app 的 Usage 标签以 iframe 引用（?embed=1[&theme=light|dark]） */
  /* v2.4.0 embed mode: for the official web app's Usage tab to embed via iframe (?embed=1[&theme=light|dark]) */
  body.embed{padding:12px 14px}
  body.embed header{margin-bottom:8px}
  body.embed header h1{display:none}
  body[data-theme="light"]{--bg:#f7f8fa;--card:#ffffff;--card2:#f1f3f7;--line:#e3e6ec;
    --tx:#1b1f27;--tx2:#4d5563;--tx3:#78808e;--blue:#2563c9;--amber:#b06a10;
    --teal:#0f7a5a;--purple:#5a51c2;--coral:#b84522;color-scheme:light}
  body[data-theme="light"] .date-range input{color-scheme:light}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1><span id="h1Text"></span> <small id="stamp"></small></h1>
    <div class="tabs">
      <button class="tab on" data-scope="all" onclick="setScope(this)" data-i18n="scopeAll">全部历史</button>
      <button class="tab" data-scope="session" onclick="setScope(this)" data-i18n="scopeSession">当前会话</button>
      <button class="tab" data-scope="daily" onclick="setScope(this)" data-i18n="scopeDaily">按日查看</button>
    </div>
    <div class="tabs" style="margin-left:auto">
      <button class="tab" id="langBtn" onclick="toggleLang()">EN</button>
    </div>
  </header>

  <div class="health" id="health"><span class="dot" id="hdot"></span><span data-i18n="loadingEngine">加载引擎状态…</span></div>
  <div class="banner" id="banner"></div>

  <div class="kpis" id="kpis"></div>

  <!-- 全部历史 / 当前会话 / All history / current session -->
  <div id="viewDefault">
    <div class="grid2">
      <div class="panel"><h2 data-i18n="pBuckets">上下文分档</h2><div class="chartbox"><canvas id="c1"></canvas></div></div>
      <div class="panel"><h2 data-i18n="pTokens">Token 构成与比率</h2>
        <div class="sect" data-i18n="sectTotals">总量（绝对值）</div>
        <div id="tokenTotals"></div>
        <div class="sect" data-i18n="sectRatios">比率（百分比）</div>
        <div id="tokenRatios"></div>
        <div class="note" id="coverageNote"></div>
      </div>
    </div>
    <div class="grid2">
      <div class="panel"><h2 data-i18n="pSpeed">速度对照</h2><div class="chartbox"><canvas id="c2"></canvas></div></div>
      <div class="panel"><h2 data-i18n="pTop">Top 请求</h2><div class="scroll" style="max-height:280px"><table id="toptbl"></table></div></div>
    </div>
    <div class="panel" style="margin-bottom:16px"><h2 data-i18n="pRecent">最近请求</h2><div class="scroll" style="max-height:260px"><table id="recenttbl"></table></div></div>
  </div>

  <!-- 按日查看 / Daily view -->
  <div id="viewDaily" style="display:none">
    <div class="panel" style="margin-bottom:12px">
      <h2 data-i18n="scopeDaily">按日查看</h2>
      <div class="date-range">
        <label><span data-i18n="lblFrom">起始</span> <input type="date" id="dailyStart" onchange="onDailyRange()"></label>
        <label><span data-i18n="lblTo">结束</span> <input type="date" id="dailyEnd" onchange="onDailyRange()"></label>
        <button class="tab" onclick="resetDailyRange()" data-i18n="btnReset">重置</button>
        <span style="font-size:11px;color:var(--tx3)" id="dailyOrigin"></span>
      </div>
      <div class="note" data-i18n="dailyNote">按日数据由后台增量采集器实时落库。因引擎日志本身不带时间戳，历史调用无法按日回溯，故按日数据自采集器启用之日起累积（见上方起点），未对历史编造日期。</div>
    </div>
    <div class="daily-grid">
      <div class="panel"><h2 data-i18n="pDailyCalls">每日调用量 &amp; Token 总量</h2><div class="chartbox"><canvas id="d1"></canvas></div></div>
      <div class="panel"><h2 data-i18n="pDailySpeeds">每日 Decode 速度 &amp; Prefill 速度</h2><div class="chartbox"><canvas id="d2"></canvas></div></div>
    </div>
    <div class="daily-grid">
      <div class="panel"><h2 data-i18n="pDailyCancel">每日 Prefill 速度 &amp; 取消率</h2><div class="chartbox"><canvas id="d3"></canvas></div></div>
      <div class="panel"><h2 data-i18n="pDailyRates">每日草稿接受率 &amp; KV 复用率</h2><div class="chartbox"><canvas id="d4"></canvas></div></div>
    </div>
    <div class="panel"><h2 data-i18n="pDailyTable">每日明细表</h2><div class="scroll" style="max-height:340px"><table id="dailytbl"></table></div></div>
  </div>

  <!-- 预估费用（v2.6.0：全视图常驻，页面最底部） / Estimated cost (v2.6.0: always visible in all views, page bottom) -->
  <div class="panel" id="billingPanel" style="margin-bottom:16px">
    <h2 data-i18n="pBilling">预估费用</h2>
    <div class="kpis" id="billingKpis" style="margin:0 0 12px"></div>
    <div class="chartbox" style="height:260px"><canvas id="cBill"></canvas></div>
    <div class="scroll" style="max-height:340px;margin-top:12px"><table id="billtbl"></table></div>
    <div class="note" id="billNote"></div>
  </div>

  <footer>
    <span class="dot" id="statusdot"></span><span id="status" data-i18n="loading">加载中…</span><br>
    <span data-i18n="footNote">口径：decode 稳态取 answering 收敛值；prefill 仅 &gt;3K 请求；prompt 复用率与草稿接受率仅覆盖 engine log 当前会话段（引擎重启后该段清空），界面上以橙色标注覆盖度。基线：0.1.44/cuda11 = done 39.5 中位 / 38.2 稳态。</span>
  </footer>
</div>
<script>
var SCOPE = 'all', PAUSED = false, C1 = null, C2 = null, D1=null,D2=null,D3=null,D4=null,CBILL=null;
var TIMER = null, LAST_OK = null, FAIL_N = 0, INFLIGHT = false;

/* ---------- v2.7.0：i18n 中英文 / i18n Chinese & English ---------- */
var LANG_KEY = 'strata.dash.lang';
var LANG = (function(){
  var forced = (typeof STRATA_LANG_FORCE !== 'undefined') ? STRATA_LANG_FORCE : null;
  if(forced === 'zh' || forced === 'en') return forced;   // ?lang= 预置优先 / ?lang= preset takes priority
  try{ var v = localStorage.getItem(LANG_KEY); if(v === 'en' || v === 'zh') return v; }catch(e){}
  return (navigator.language || 'zh').toLowerCase().indexOf('zh') === 0 ? 'zh' : 'en';
})();

var I18N = {
  zh: {
    title: 'Strata 引擎洞察',
    scopeAll: '全部历史', scopeSession: '当前会话', scopeDaily: '按日查看',
    langBtn: '中文',
    loading: '加载中…', loadingEngine: '加载引擎状态…',
    updated: '更新于',
    engine: '引擎', model: '模型', loaded: '已加载', notLoaded: '未加载',
    uptime: '运行时长', inFlight: '在途', totalRequests: '累计请求',
    vram: '显存', memory: '内存', visionSidecar: '视觉侧车',
    alive: '存活', processMissing: '进程缺失',
    db: '库', logs: '日志', rotated: '轮转', copies: '份',
    dailyCollect: '按日采集', rows: '条', to: '至', collectError: '采集异常', collectStale: '采集停摆',
    engineUnreachable: '引擎状态不可达',
    pBuckets: '上下文分档', pBucketsSub: '调用数 / decode 速度 / prefill 速度',
    pTokens: 'Token 构成与比率', pTokensSub: '总量看数值，比率看进度条',
    sectTotals: '总量（绝对值）', sectRatios: '比率（百分比）',
    pSpeed: '速度对照', pSpeedSub: '当前 vs 0.1.44 历史基线',
    pTop: 'Top 请求', pTopSub: '按 prompt 大小',
    pRecent: '最近请求', pRecentSub: '按完成顺序',
    lblFrom: '起始', lblTo: '结束', btnReset: '重置',
    dailyNote: '按日数据由后台增量采集器实时落库。因引擎日志本身不带时间戳，历史调用无法按日回溯，故按日数据自采集器启用之日起累积（见上方起点），未对历史编造日期。prefill / 草稿接受 / KV 复用仅覆盖 engine log 当前会话段（引擎重启即清空）。',
    pDailyCalls: '每日调用量 & Token 总量', pDailySpeeds: '每日 Decode 速度 & Prefill 速度',
    pDailyCancel: '每日 Prefill 速度 & 取消率', pDailyRates: '每日草稿接受率 & KV 复用率',
    pDailyTable: '每日明细表',
    pBilling: '预估费用', pBillingSub: '按可配置单价折算 · 全部历史（含 legacy）',
    footNote: '口径：decode 稳态取 answering 收敛值；prefill 仅 >3K 请求；prompt 复用率与草稿接受率仅覆盖 engine log 当前会话段（引擎重启后该段清空），界面上以橙色标注覆盖度。基线：0.1.44/cuda11 = done 39.5 中位 / 38.2 稳态。',
    normalStatus: '正常', autoRefresh: '每 30s 自动刷新',
    refreshFail: '刷新失败', consecutiveFail: '次连续失败',
    bannerFail: '数据刷新失败（第 {a} 次）：{b}',
    bannerAge: '。当前展示的是 {a} 秒前的旧数据。', bannerNoData: '。尚无成功数据。',
    noData: '无数据', noDataSub: '当前范围没有请求记录',
    noDataDaily: '采集器启用后暂无新请求，或所选范围无记录',
    callsTotal: '调用总数', cancelled: '取消', tokenTotal: 'Token 合计',
    prompt: 'prompt', output: '输出',
    decodeSteady: 'Decode 稳态', doneMedian: 'done 中位', samples: '样本',
    prefillGt3k: 'Prefill（>3K）', ttft: '首 Token 等待（估算）',
    prefillAvg: 'Prefill 均值', median: '中位',
    noEngineData: 'engine 段无数据',
    promptTotal: 'prompt 总量', promptAvg: 'prompt 均值', promptMax: 'prompt 峰值',
    completionTotal: 'completion 总量', completionAvg: 'completion 均值',
    total: '合计', ttftVal: '中位 {a}s · p90 {b}s',
    reuseKV: 'prompt 复用（KV）', draftAccept: '草稿接受率',
    prefillMedian400: 'Prefill 中位/400基线', enginePair: 'prompt 明细 engine 配对',
    coverageNote: 'prompt 总数覆盖 {a}（有 prompt 总数的调用 / 总调用）；engine 明细配对 {b} 次，仅覆盖 engine log 当前会话段。',
    onlyEngineSeg: '仅覆盖 engine 段 {a} 次',
    chartCalls: '调用数', chartDecode: 'decode tok/s', chartPrefill: 'prefill tok/s',
    chartTokenM: 'Token (M)', chartDecodeSteady: 'Decode 稳态',
    chartPrefillMedian: 'Prefill 中位', chartCancelRate: '取消率 %',
    chartDraftRate: '草稿接受率 %', chartKvRate: 'KV 复用率 %',
    lblDoneMedian: 'done 中位', lblDecodeSteady: 'decode 稳态',
    lblPrefillMedian: 'prefill 中位', lblBaseline: '0.1.44 基线',
    thIdx: '#', thPrompt: 'prompt', thOutput: '输出', thDecode: 'decode',
    thPrefill: 'prefill', thWall: '墙钟', thStatus: '状态',
    statusCancelled: '取消', statusDone: '完成',
    days: '天', hours: '时', mins: '分',
    dailyDays: '区间天数', avgDecode: '平均 Decode 稳态', avgPrefill: '平均 Prefill',
    avgCancelRate: '平均取消率', daysWithSamples: '仅计有样本的天',
    collectOrigin: '采集起点：', collectorNotInit: '采集器尚未初始化',
    thDate: '日期', thCalls: '调用数', thCancel: '取消', thCancelRate: '取消率',
    thCompletion: 'Completion', thTotalToken: '总 Token',
    thDecodeSteady: 'Decode 稳态', thTtft: 'TTFT 估算', thDraft: '草稿', thKvReuse: 'KV 复用',
    billTotal: '预估费用合计', billAllHistory: '全部历史 {a} 天（另含 legacy 回填）',
    billAvg: '日均', billAvgSub: '按有记录的天平均',
    billMax: '最高单日', billInHit: '输入·命中', billInMiss: '输入·未命中', billOut: '输出',
    chartDayCost: '当日费用 ¥', chartCumCost: '累计 ¥',
    thDay: '日期', thCall: '调用', thKvReuse: 'KV 复用',
    thInHitCost: '输入命中费', thInMissCost: '输入未命中费', thOutCost: '输出费',
    thDayTotal: '当日合计', thCum: '累计',
    legacyRow: 'legacy（历史回填，无日期）',
    billNote: '口径：{a} {b} 单价（输入命中 ¥{c}/M、输入未命中 ¥{d}/M、输出 ¥{e}/M，{f} 生效，来源 {g}）。映射：prompt→输入，KV 复用→命中输入，prompt−复用→未命中输入，输出→输出。全部请求一律按空闲价，不按真实时段区分。reused 缺失按未命中计（保守上界）；legacy 行为采集器启用前的日志回填，无法按日回溯，单独列在表尾。{h}本表为本地自算预估，仅对标参照，非任何官方账单。',
    billNoPrompt: '另有 {a} 条缺 prompt 总数的请求只计了输出费。',
    billFail: '计费数据加载失败：', billUnavailable: '计费不可用：'
  },
  en: {
    title: 'Strata Engine Insight',
    scopeAll: 'All History', scopeSession: 'Current Session', scopeDaily: 'Daily',
    langBtn: 'EN',
    loading: 'Loading…', loadingEngine: 'Loading engine status…',
    updated: 'Updated',
    engine: 'Engine', model: 'Model', loaded: 'Loaded', notLoaded: 'Not loaded',
    uptime: 'Uptime', inFlight: 'In flight', totalRequests: 'Total requests',
    vram: 'VRAM', memory: 'Memory', visionSidecar: 'Vision sidecar',
    alive: 'Alive', processMissing: 'Process missing',
    db: 'DB', logs: 'Logs', rotated: 'Rotated', copies: 'files',
    dailyCollect: 'Daily collector', rows: 'rows', to: 'to', collectError: 'Collect error', collectStale: 'Collector stale',
    engineUnreachable: 'Engine status unreachable',
    pBuckets: 'Context Buckets', pBucketsSub: 'Calls / decode speed / prefill speed',
    pTokens: 'Token Mix & Ratios', pTokensSub: 'Totals as numbers, ratios as bars',
    sectTotals: 'Totals (absolute)', sectRatios: 'Ratios (%)',
    pSpeed: 'Speed Comparison', pSpeedSub: 'Current vs 0.1.44 historical baseline',
    pTop: 'Top Requests', pTopSub: 'By prompt size',
    pRecent: 'Recent Requests', pRecentSub: 'By completion order',
    lblFrom: 'From', lblTo: 'To', btnReset: 'Reset',
    dailyNote: 'Daily data is collected incrementally into SQLite by a background collector. Engine logs carry no timestamps, so historical calls cannot be back-traced by day; daily data accumulates from the day the collector was enabled (see origin above). Prefill / draft acceptance / KV reuse only cover the current session segment of the engine log (cleared on engine restart).',
    pDailyCalls: 'Daily Calls & Token Volume', pDailySpeeds: 'Daily Decode & Prefill Speed',
    pDailyCancel: 'Daily Prefill Speed & Cancel Rate', pDailyRates: 'Daily Draft Acceptance & KV Reuse',
    pDailyTable: 'Daily Detail Table',
    pBilling: 'Estimated Cost', pBillingSub: 'Configurable pricing · all history (incl. legacy)',
    footNote: 'Notes: decode steady value taken from converged answering; prefill counts requests >3K tokens only; prompt reuse rate and draft acceptance only cover the current session segment of the engine log (cleared on restart), coverage marked in orange. Baseline: 0.1.44/cuda11 = done 39.5 median / 38.2 steady.',
    normalStatus: 'OK', autoRefresh: 'auto refresh every 30s',
    refreshFail: 'Refresh failed', consecutiveFail: 'consecutive failures',
    bannerFail: 'Data refresh failed (attempt {a}): {b}',
    bannerAge: '. Showing data from {a} seconds ago.', bannerNoData: '. No successful data yet.',
    noData: 'No data', noDataSub: 'No requests in current scope',
    noDataDaily: 'No new requests since collector started, or no records in selected range',
    callsTotal: 'Total Calls', cancelled: 'Cancelled', tokenTotal: 'Token Total',
    prompt: 'prompt', output: 'output',
    decodeSteady: 'Decode Steady', doneMedian: 'done median', samples: 'samples',
    prefillGt3k: 'Prefill (>3K)', ttft: 'TTFT (est.)',
    prefillAvg: 'Prefill Avg', median: 'median',
    noEngineData: 'No engine-segment data',
    promptTotal: 'Prompt total', promptAvg: 'Prompt avg', promptMax: 'Prompt max',
    completionTotal: 'Completion total', completionAvg: 'Completion avg',
    total: 'Total', ttftVal: 'median {a}s · p90 {b}s',
    reuseKV: 'Prompt reuse (KV)', draftAccept: 'Draft acceptance',
    prefillMedian400: 'Prefill median /400 base', enginePair: 'Prompt detail engine-paired',
    coverageNote: 'Prompt total covers {a} (calls with prompt total / all calls); engine detail paired {b} times, covering only the current session segment of the engine log.',
    onlyEngineSeg: 'Engine segment only, {a} calls',
    chartCalls: 'Calls', chartDecode: 'decode tok/s', chartPrefill: 'prefill tok/s',
    chartTokenM: 'Token (M)', chartDecodeSteady: 'Decode Steady',
    chartPrefillMedian: 'Prefill Median', chartCancelRate: 'Cancel rate %',
    chartDraftRate: 'Draft accept %', chartKvRate: 'KV reuse %',
    lblDoneMedian: 'done median', lblDecodeSteady: 'decode steady',
    lblPrefillMedian: 'prefill median', lblBaseline: '0.1.44 baseline',
    thIdx: '#', thPrompt: 'prompt', thOutput: 'output', thDecode: 'decode',
    thPrefill: 'prefill', thWall: 'wall', thStatus: 'Status',
    statusCancelled: 'cancelled', statusDone: 'done',
    days: 'd', hours: 'h', mins: 'm',
    dailyDays: 'Days in range', avgDecode: 'Avg Decode Steady', avgPrefill: 'Avg Prefill',
    avgCancelRate: 'Avg Cancel Rate', daysWithSamples: 'Days with samples only',
    collectOrigin: 'Collector origin: ', collectorNotInit: 'Collector not initialized',
    thDate: 'Date', thCalls: 'Calls', thCancel: 'Cancel', thCancelRate: 'Cancel rate',
    thCompletion: 'Completion', thTotalToken: 'Total tokens',
    thDecodeSteady: 'Decode steady', thTtft: 'TTFT est.', thDraft: 'Draft', thKvReuse: 'KV reuse',
    billTotal: 'Estimated Total', billAllHistory: '{a} days of history (plus legacy backfill)',
    billAvg: 'Daily Avg', billAvgSub: 'Averaged over recorded days',
    billMax: 'Peak Day', billInHit: 'Input·hit', billInMiss: 'Input·miss', billOut: 'Output',
    chartDayCost: 'Daily cost ¥', chartCumCost: 'Cumulative ¥',
    thDay: 'Date', thCall: 'Calls', thKvReuse: 'KV reuse',
    thInHitCost: 'Input hit cost', thInMissCost: 'Input miss cost', thOutCost: 'Output cost',
    thDayTotal: 'Day total', thCum: 'Cumulative',
    legacyRow: 'legacy (backfilled, no date)',
    billNote: 'Pricing: {a} {b} (input hit ¥{c}/M, input miss ¥{d}/M, output ¥{e}/M, effective {f}, source {g}). Mapping: prompt→input, KV reuse→hit input, prompt−reuse→miss input, completion→output. All requests priced at the flat rate, no time-of-day distinction. Missing reused counts as miss (conservative upper bound); legacy rows are log backfill from before the collector was enabled and cannot be dated, listed separately at the end. {h}This is a locally computed estimate for reference only, not any official bill.',
    billNoPrompt: '{a} requests without prompt total were charged output cost only.',
    billFail: 'Billing load failed: ', billUnavailable: 'Billing unavailable: '
  }
};

function T(key, args){
  var s = (I18N[LANG] && I18N[LANG][key]) || (I18N.zh[key]) || key;
  if(args) s = s.replace(/\{(\w)\}/g, function(_, k){ return args[k] != null ? args[k] : ''; });
  return s;
}
function applyLang(){
  document.documentElement.lang = (LANG === 'zh') ? 'zh-CN' : 'en';
  document.title = T('title');
  document.getElementById('h1Text').textContent = T('title');
  document.getElementById('langBtn').textContent = T('langBtn');
  document.querySelectorAll('[data-i18n]').forEach(function(el){
    var k = el.getAttribute('data-i18n');
    if(I18N[LANG][k] != null) el.textContent = I18N[LANG][k];
  });
  try{ localStorage.setItem(LANG_KEY, LANG); }catch(e){}
}
var LAST = { stats: null, health: null, billing: null };  // 语言切换时免网络重渲染 / re-render without network on language switch
function toggleLang(){
  LANG = (LANG === 'zh') ? 'en' : 'zh';
  applyLang();
  if(LAST.stats){ if(SCOPE === 'daily') renderDaily(LAST.stats); else renderDefault(LAST.stats); }
  if(LAST.health) renderHealth(LAST.health);
  if(LAST.billing) renderBilling(LAST.billing);
  stamp();
}

/* v2.5.0（③）：scope 与日期区间持久化。此前 SCOPE 只是内存变量，刷新、
   主题切换重载、重开页面都会回落到「全部历史」，筛选条件白设一遍。 */
/* v2.5.0 (3): persist scope and date range. Previously SCOPE was only an
   in-memory variable; refresh, theme-switch reload and reopening the page
   all fell back to "All History", so the filter setup was wasted. */
var UI_KEY = 'strata.dash.ui.v1';
function saveUI(){
  try{
    localStorage.setItem(UI_KEY, JSON.stringify({
      scope: SCOPE,
      from: document.getElementById('dailyStart').value || '',
      to:   document.getElementById('dailyEnd').value || ''
    }));
  }catch(e){}
}
function restoreUI(){
  var o = {};
  try{ o = JSON.parse(localStorage.getItem(UI_KEY) || '{}') || {}; }catch(e){ o = {}; }
  if(o.from){ document.getElementById('dailyStart').value = o.from; }
  if(o.to){ document.getElementById('dailyEnd').value = o.to; }
  if(o.scope && ['all','session','daily'].indexOf(o.scope) >= 0){ SCOPE = o.scope; }
  document.querySelectorAll('.tab').forEach(function(b){
    b.classList.toggle('on', b.dataset.scope === SCOPE);
  });
  var daily = (SCOPE === 'daily');
  document.getElementById('viewDefault').style.display = daily ? 'none' : 'block';
  document.getElementById('viewDaily').style.display   = daily ? 'block' : 'none';
}

/* v2.5.0（⑥）：图表取色。父页面（官方 Web app）切主题时通过 postMessage
   通知，不重载 iframe；已有图表靠 update('none') 原地换色，不重新拉数据。 */
/* v2.5.0 (6): chart colors. The parent page (official web app) notifies a
   theme switch via postMessage without reloading the iframe; existing charts
   recolor in place via update('none') without refetching data. */
function isLight(){ return document.body.getAttribute('data-theme') === 'light'; }
function TK(){ return isLight() ? '#4d5563' : '#9aa3b2'; }
function GD(){ return isLight() ? '#e2e5ec' : '#2a2f3a'; }
function repaintCharts(){
  [C1,C2,D1,D2,D3,D4,CBILL].forEach(function(c){
    if(!c) return;
    var o = c.options || {};
    if(o.plugins && o.plugins.legend && o.plugins.legend.labels) o.plugins.legend.labels.color = TK();
    var sc = o.scales || {};
    Object.keys(sc).forEach(function(k){
      var s = sc[k];
      if(s.ticks) s.ticks.color = TK();
      if(s.title && s.title.display &&
         (s.title.color === '#9aa3b2' || s.title.color === '#4d5563')) s.title.color = TK();
      if(s.grid && s.grid.display !== false) s.grid.color = GD();
    });
    c.update('none');
  });
}
function applyTheme(t){
  if(t !== 'light' && t !== 'dark') return;
  document.body.setAttribute('data-theme', t);
  repaintCharts();
}

function fmt(n){ return n == null ? '-' : Number(n).toLocaleString('en-US'); }
function fmt1(n){ return n == null ? '-' : Number(n).toFixed(1); }
function esc(s){ return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

function setScope(btn){
  document.querySelectorAll('.tab').forEach(function(b){ b.classList.remove('on'); });
  btn.classList.add('on');
  SCOPE = btn.dataset.scope;
  var daily = (SCOPE === 'daily');
  document.getElementById('viewDefault').style.display = daily ? 'none' : 'block';
  document.getElementById('viewDaily').style.display   = daily ? 'block' : 'none';
  saveUI();
  load();
}

/* 日期筛选：改完起止日期立即重新拉取（仅按日视图生效） */
/* Date filter: refetch immediately after changing start/end dates (daily view only) */
function onDailyRange(){
  saveUI();
  if(SCOPE === 'daily') load();
}

/* ---------- 状态与失败处理 / Status & failure handling ---------- */
function setStatus(text, bad){
  document.getElementById('status').textContent = text;
  var d = document.getElementById('statusdot');
  d.className = 'dot' + (bad ? ' bad' : '');
}
function showBanner(msg){
  var b = document.getElementById('banner');
  if(!msg){ b.className='banner'; b.innerHTML=''; return; }
  b.className='banner show'; b.innerHTML = msg;
}
function stamp(){
  document.getElementById('stamp').textContent =
    T('updated') + ' ' + new Date().toLocaleTimeString(LANG === 'zh' ? 'zh-CN' : 'en-US');
}

/* ---------- 健康条 / Health bar ---------- */
function renderHealth(h){
  var el = document.getElementById('health');
  if(!h || h.error){ el.innerHTML = '<span class="dot bad"></span>' + T('engineUnreachable'); return; }
  var parts = [];
  var loaded = h.loaded;
  parts.push('<span class="dot' + (loaded?'':' bad') + '"></span>');
  parts.push(T('engine') + ' <b>' + esc(h.engine || '?') + '</b>');
  parts.push('<span class="pill ' + (loaded?'ok':'bad') + '">' + (loaded?T('loaded'):T('notLoaded')) + '</span>');
  parts.push('<span class="sep"></span>');
  parts.push(T('model') + ' <b>' + esc(h.model || '?') + '</b>');
  parts.push('<span class="sep"></span>');
  parts.push(T('uptime') + ' <b>' + fmtDur(h.uptime_s) + '</b>');
  parts.push('<span class="sep"></span>');
  parts.push(T('inFlight') + ' <b>' + (h.in_flight==null?'-':h.in_flight) + '</b>');
  parts.push('<span class="sep"></span>');
  parts.push(T('totalRequests') + ' <b>' + fmt(h.requests) + '</b>');
  if(h.gpu){
    parts.push('<span class="sep"></span>');
    parts.push(esc(h.gpu.name) + ' <b>' + h.gpu.temp_c + '°C</b> · ' + T('vram') + ' <b>' +
      fmt(h.gpu.mem_used_mib) + '/' + fmt(h.gpu.mem_total_mib) + ' MiB</b>');
  }
  if(h.host){
    var hs = h.host;
    // swap >6 GiB 标红（conversation cache 的内存代价监控点）
    // flag swap >6 GiB red (monitoring point for conversation-cache memory cost)
    var swapBad = hs.swap_used_gib != null && hs.swap_used_gib > 6;
    parts.push('<span class="sep"></span>');
    parts.push(T('memory') + ' <b>' + hs.ram_used_gib + '/' + hs.ram_total_gib + ' GiB</b>' +
      ' · swap <b class="' + (swapBad?'warn':'') + '">' + hs.swap_used_gib + '/' + hs.swap_total_gib + ' GiB</b>');
  }
  // v2.3.0（⑤）：视觉侧车进程存活（独立于主引擎的 strata-vision，挂了图像输入静默 404）
  // v2.3.0 (5): vision sidecar process liveness (standalone strata-vision; if it dies, image input silently 404s)
  if(h.vision_sidecar && h.vision_sidecar.checked){
    parts.push('<span class="sep"></span>');
    parts.push(T('visionSidecar') + ' <span class="pill ' + (h.vision_sidecar.alive?'ok':'bad') + '">' +
      (h.vision_sidecar.alive ? (T('alive') + (h.vision_sidecar.rss_mib ? ' ' + fmt(h.vision_sidecar.rss_mib) + 'MiB' : '')) : T('processMissing')) + '</span>');
  }
  // v2.3.0（⑥）：存储面板——sqlite 体积 + 日志轮转份数（验证 logrotate 真在轮转）
  // v2.3.0 (6): storage panel - sqlite size + rotated log copies (verifies logrotate is really rotating)
  if(h.storage){
    var sb = h.storage, parts2 = [];
    if(sb.sqlite) parts2.push(T('db') + ' <b>' + (sb.sqlite.db_bytes/1048576).toFixed(1) + 'MB</b>');
    if(sb.logs){
      var act = sb.logs.active || {}, keys = Object.keys(act), actSum = 0;
      keys.forEach(function(k){ actSum += act[k]; });
      parts2.push(T('logs') + ' <b>' + (actSum/1048576).toFixed(1) + 'MB</b>' +
        ' · ' + T('rotated') + ' <b>' + (sb.logs.rotated ? sb.logs.rotated.count : 0) + '</b> ' + T('copies'));
    }
    if(parts2.length){
      parts.push('<span class="sep"></span>');
      parts.push(parts2.join(' · '));
    }
  }
  if(h.collector){
    var c = h.collector;
    parts.push('<span class="sep"></span>');
    parts.push(T('dailyCollect') + ' <b>' + fmt(c.rows) + '</b> ' + T('rows') +
      (c.last_day ? '(' + T('to') + ' ' + esc(c.last_day) + ')' : '') +
      (c.last_error ? ' <span class="pill bad">' + T('collectError') + '</span>' : '') +
      (c.stale ? ' <span class="pill bad">' + T('collectStale') + ' ' + (c.stale_secs==null?'':fmt(c.stale_secs)+'s') + '</span>' : ''));
  }
  el.innerHTML = parts.join(' ');
}
function fmtDur(s){
  if(s==null) return '-';
  s = Math.floor(s);
  var d = Math.floor(s/86400), h = Math.floor(s%86400/3600), m = Math.floor(s%3600/60);
  if(LANG === 'zh'){
    if(d) return d + '天 ' + h + '时';
    if(h) return h + '时 ' + m + '分';
    return m + '分';
  }
  if(d) return d + T('days') + ' ' + h + T('hours');
  if(h) return h + T('hours') + ' ' + m + T('mins');
  return m + T('mins');
}

/* ---------- 主加载 / Main load ---------- */
function load(){
  if(INFLIGHT) return;
  INFLIGHT = true;
  var url;
  if(SCOPE === 'daily'){
    url = '/api/stats?scope=daily';
    var s = document.getElementById('dailyStart').value;
    var e = document.getElementById('dailyEnd').value;
    if(s) url += '&from=' + s;
    if(e) url += '&to=' + e;
  } else {
    url = '/api/stats?scope=' + SCOPE;
  }
  fetch(url).then(function(r){
    if(!r.ok) return r.text().then(function(t){ throw new Error('HTTP '+r.status+' '+(t||'')); });
    return r.json();
  }).then(function(d){
    FAIL_N = 0; showBanner(null);
    LAST.stats = d;
    if(SCOPE === 'daily') renderDaily(d); else renderDefault(d);
    stamp();
    setStatus(T('normalStatus') + ' · ' + SCOPE + ' · ' + T('autoRefresh'), false);
    LAST_OK = new Date();
  }).catch(function(e){
    FAIL_N++;
    var age = LAST_OK ? Math.round((Date.now()-LAST_OK.getTime())/1000) : null;
    showBanner(esc(T('bannerFail', {a: FAIL_N, b: e.message})) +
      (age !== null ? esc(T('bannerAge', {a: age})) : esc(T('bannerNoData'))));
    setStatus(T('refreshFail') + ' · ' + FAIL_N + ' ' + T('consecutiveFail'), true);
  }).then(function(){ INFLIGHT = false; });
}

function loadHealth(){
  fetch('/api/health').then(function(r){ return r.json(); })
    .then(function(h){ LAST.health = h; renderHealth(h); })
    .catch(function(){ renderHealth(null); });
}

/* ---------- 预估费用（v2.6.0，全视图常驻） / Estimated cost (v2.6.0, always visible in all views) ---------- */
function loadBilling(){
  fetch('/api/billing').then(function(r){
    if(!r.ok) return r.json().then(function(j){ throw new Error(j.error||('HTTP '+r.status)); });
    return r.json();
  }).then(function(b){ LAST.billing = b; renderBilling(b); }).catch(function(e){
    var np = document.getElementById('billNote');
    if(np) np.innerHTML = '<span class="warn">' + T('billFail') + esc(e.message) + '</span>';
  });
}
function yuan(v){ return v == null ? '-' : ('¥' + Number(v).toFixed(2)); }
function renderBilling(b){
  if(!b || b.error){
    var np = document.getElementById('billNote');
    if(np) np.innerHTML = '<span class="warn">' + T('billUnavailable') + esc(b && b.error) + '</span>';
    return;
  }
  var days = (b.days || []).filter(function(d){ return d.date !== 'legacy'; });
  var legacy = (b.days || []).filter(function(d){ return d.date === 'legacy'; });
  var P = b.pricing || {};

    document.getElementById('billingKpis').innerHTML =
    kpi(T('billTotal'), yuan(b.total_cost), T('billAllHistory', {a: fmt(b.days_count)})) +
    kpi(T('billAvg'), yuan(b.avg_daily_cost), T('billAvgSub')) +
    kpi(T('billMax'), yuan(b.max_day_cost), b.max_day || '') +
    kpi(T('billInHit'), yuan(days.concat(legacy).reduce(function(a,d){return a+d.cost_hit;},0)),
        '@' + P.input_hit_per_m + '/M') +
    kpi(T('billInMiss'), yuan(days.concat(legacy).reduce(function(a,d){return a+d.cost_miss;},0)),
        '@' + P.input_miss_per_m + '/M') +
    kpi(T('billOut'), yuan(days.concat(legacy).reduce(function(a,d){return a+d.cost_out;},0)),
        '@' + P.output_per_m + '/M');

  // 图表：每日费用柱状 + 累计折线（legacy 不计入按日曲线，只进总额与表尾）
  // Chart: daily cost bars + cumulative line (legacy excluded from the daily curve, only in totals and the table tail)
  var labels = days.map(function(d){ return d.date; });
  var costs  = days.map(function(d){ return d.cost; });
  var cum = []; var s = 0;
  costs.forEach(function(v){ s += v; cum.push(Math.round(s*100)/100); });
  if(typeof Chart !== 'undefined'){
    var cfg = { data:{ labels:labels, datasets:[
      {type:'bar', label:T('chartDayCost'), data:costs, backgroundColor:'#1D9E75', borderRadius:4, yAxisID:'y'},
      {type:'line', label:T('chartCumCost'), data:cum, borderColor:'#EF9F27', backgroundColor:'#EF9F27', tension:.3, pointRadius:3, yAxisID:'y1'}]},
      options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{labels:{color:TK()}}},
        scales:{ x:{ticks:{color:TK()},grid:{color:GD()}},
          y:{ticks:{color:'#1D9E75'},grid:{color:GD()},title:{display:true,text:T('chartDayCost'),color:'#1D9E75'}},
          y1:{position:'right',ticks:{color:'#EF9F27'},grid:{display:false},title:{display:true,text:T('chartCumCost'),color:'#EF9F27'}} } } };
    if(CBILL){ CBILL.data = cfg.data; CBILL.update('none'); }
    else CBILL = new Chart(document.getElementById('cBill'), cfg);
  }

  var h = '<tr><th>'+T('thDate')+'</th><th>'+T('thCall')+'</th><th>'+T('thPrompt')+'</th><th>'+T('thKvReuse')+'</th><th>'+T('thOutput')+'</th>' +
          '<th>'+T('thInHitCost')+'</th><th>'+T('thInMissCost')+'</th><th>'+T('thOutCost')+'</th><th>'+T('thDayTotal')+'</th><th>'+T('thCum')+'</th></tr>';
  var acc = 0;
  days.forEach(function(d){
    acc += d.cost;
    h += '<tr><td>'+d.date+'</td><td>'+fmt(d.calls)+'</td><td>'+fmt(d.prompt_sum)+'</td><td>'+fmt(d.reused_sum)+
         '</td><td>'+fmt(d.completion_sum)+'</td><td>'+yuan(d.cost_hit)+'</td><td>'+yuan(d.cost_miss)+
         '</td><td>'+yuan(d.cost_out)+'</td><td><b>'+yuan(d.cost)+'</b></td><td>'+yuan(acc)+'</td></tr>';
  });
  legacy.forEach(function(d){
    h += '<tr><td>'+T('legacyRow')+'</td><td>'+fmt(d.calls)+'</td><td>'+fmt(d.prompt_sum)+
         '</td><td>0</td><td>'+fmt(d.completion_sum)+'</td><td>'+yuan(d.cost_hit)+'</td><td>'+yuan(d.cost_miss)+
         '</td><td>'+yuan(d.cost_out)+'</td><td><b>'+yuan(d.cost)+'</b></td><td>'+yuan(acc+d.cost)+'</td></tr>';
  });
  document.getElementById('billtbl').innerHTML = h;

  var noPrompt = days.concat(legacy).reduce(function(a,d){return a+d.no_prompt;},0);
  document.getElementById('billNote').innerHTML =
    T('billNote', {a: esc(P.model), b: esc(P.tier), c: P.input_hit_per_m, d: P.input_miss_per_m,
                   e: P.output_per_m, f: esc(P.effective), g: esc(P.source),
                   h: noPrompt ? esc(T('billNoPrompt', {a: fmt(noPrompt)}) + ' ') : ''});
}

/* ---------- 默认视图 / Default view ---------- */
function kpi(lab, val, sub){
  return '<div class="kpi"><div class="lab">' + lab + '</div><div class="val">' + val +
         '</div><div class="sub">' + (sub||'') + '</div></div>';
}
function renderDefault(d){
  if(!d.calls_total){
    document.getElementById('kpis').innerHTML = kpi(T('noData'),'0',T('noDataSub'));
    return;
  }
  var t=d.tokens, sd=d.speed_decode, sp=d.speed_prefill, ca=d.cache, dr=d.spec_drafts, tf=d.ttft_est || {};
  var cov = d.engine_paired || 0;
  var covNote = cov ? ('<span class="cov">' + T('onlyEngineSeg', {a: fmt(cov)}) + '</span>') : '';
  document.getElementById('kpis').innerHTML =
    kpi(T('callsTotal'), fmt(d.calls_total), T('cancelled') + ' ' + fmt(d.calls_cancelled) + ' (' + d.cancel_rate_pct + '%)') +
    kpi(T('tokenTotal'), (t.total/1e6).toFixed(1) + 'M', T('prompt') + ' ' + (t.prompt_sum/1e6).toFixed(1) +
        'M / ' + T('output') + ' ' + (t.completion_sum/1e6).toFixed(2) + 'M') +
    kpi(T('decodeSteady'), (sd.answering_steady_median || '-') + ' tok/s',
        T('doneMedian') + ' ' + sd.done_tps_median + ' · ' + fmt(sd.answering_samples) + ' ' + T('samples')) +
    kpi(T('prefillGt3k'), (sp.median_tps || '-') + ' tok/s',
        fmt(sp.samples_ge_3k) + ' ' + T('samples') + covNote) +
    kpi(T('ttft'), tf.median_s == null ? '-' : tf.median_s + ' s',
        tf.samples ? ('p90 ' + tf.p90_s + 's · ' + fmt(tf.samples) + ' ' + T('samples') + covNote) : T('noEngineData')) +
    kpi(T('prefillAvg'), (sp.mean_tps || '-') + ' tok/s', T('median') + ' ' + (sp.median_tps || '-') + ' · ' + fmt(sp.samples_ge_3k) + ' ' + T('samples') + covNote);

  drawBuckets(d.context_buckets);
  drawTokenPanels(t, ca, dr, d);
  drawSpeed(sd, sp);
  drawTop(d.top_requests || []);
  drawRecent(d.recent || []);
}

/* Token 面板拆成「总量（数值）」与「比率（进度条）」，避免绝对量被误读成百分比 */
/* Token panel split into "Totals (numbers)" and "Ratios (bars)" so absolute amounts are not misread as percentages */
function drawTokenPanels(t, ca, dr, d){
  var totals = [
    [T('promptTotal'), fmt(t.prompt_sum)],
    [T('promptAvg'), fmt(t.prompt_avg) + ' tok'],
    [T('promptMax'), fmt(t.prompt_max) + ' tok'],
    [T('completionTotal'), fmt(t.completion_sum)],
    [T('completionAvg'), fmt(t.completion_avg) + ' tok'],
    [T('total'), fmt(t.total)],
    [T('ttft'), d.ttft_est && d.ttft_est.median_s != null ?
        (T('ttftVal', {a: d.ttft_est.median_s, b: d.ttft_est.p90_s})) : '-']
  ];
  var th = '';
  totals.forEach(function(r){
    th += '<div class="stat-row"><span class="k">' + r[0] + '</span><span class="v">' + r[1] + '</span></div>';
  });
  document.getElementById('tokenTotals').innerHTML = th;

  // v2.3.0（②）：prompt 明细来源分布——engine FIFO 配对 vs server 行兜底
  // v2.3.0 (2): prompt-detail source mix - engine FIFO pairing vs server-row fallback
  var ps = d.prompt_src || {};
  var psTotal = (ps.engine || 0) + (ps.server || 0);
  var psPct = psTotal ? ((ps.engine || 0) * 100.0 / psTotal) : null;
  var ratios = [
    [T('reuseKV'), ca.prompt_reuse_pct, '#1D9E75'],
    [T('draftAccept'),      dr.accept_rate_pct, '#EF9F27'],
    [T('prefillMedian400'), (d.speed_prefill && d.speed_prefill.median_tps != null) ? Math.min(100, d.speed_prefill.median_tps / 4) : null, '#D85A30'],
    [T('enginePair'), psPct, '#7F77DD']
  ];
  var rh = '';
  ratios.forEach(function(r){
    var v = (r[1] == null) ? 0 : r[1];
    var w = Math.max(0, Math.min(100, v));
    var txt = (r[1] == null) ? '-' : (r[1].toFixed(1) + '%');
    rh += '<div class="bar-row"><div class="name">' + r[0] + '</div>' +
          '<div class="track"><div class="fill" style="width:' + w + '%;background:' + r[2] + '"></div></div>' +
          '<div class="num">' + txt + '</div></div>';
  });
  document.getElementById('tokenRatios').innerHTML = rh;

  var note = T('coverageNote', {a: (d.prompt_coverage || '-'), b: fmt(d.engine_paired)});
  document.getElementById('coverageNote').innerHTML = note;
}

function drawBuckets(bk){
  var labels = Object.keys(bk), calls=[], dec=[], pre=[];
  labels.forEach(function(k){ calls.push(bk[k].calls); dec.push(bk[k].decode_tps_median); pre.push(bk[k].prefill_median); });
  var cfg = { data:{ labels:labels, datasets:[
      { type:'bar', label:T('chartCalls'), data:calls, backgroundColor:'#378ADD', borderRadius:4, yAxisID:'y' },
      { type:'line', label:T('chartDecode'), data:dec, borderColor:'#EF9F27', backgroundColor:'#EF9F27', tension:.3, pointRadius:4, yAxisID:'y1' },
      { type:'line', label:T('chartPrefill'), data:pre, borderColor:'#1D9E75', backgroundColor:'#1D9E75', tension:.3, pointRadius:4, yAxisID:'y2' }
    ]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}},
      scales:{ x:{ticks:{color:TK()},grid:{color:GD()}},
        y:{ticks:{color:TK()},grid:{color:GD()},title:{display:true,text:T('chartCalls'),color:TK()}},
        y1:{position:'right',min:0,max:60,ticks:{color:'#EF9F27'},grid:{display:false},title:{display:true,text:'tok/s',color:'#EF9F27'}},
        y2:{min:0,display:false} } } };
  if(typeof Chart === 'undefined'){ return; }
  if(C1){ C1.data = cfg.data; C1.update('none'); return; }
  C1 = new Chart(document.getElementById('c1'), cfg);
}

function drawSpeed(sd, sp){
  var cfg = { type:'bar', data:{ labels:[T('lblDoneMedian'),T('lblDecodeSteady'),T('lblPrefillMedian'),T('lblBaseline')],
    datasets:[{ label:'tok/s', data:[sd.done_tps_median, sd.answering_steady_median, sp.median_tps, 39.5],
      backgroundColor:['#378ADD','#EF9F27','#1D9E75','#5c6575'], borderRadius:4 }]},
    options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}},
      scales:{ x:{ticks:{color:TK()},grid:{color:GD()}}, y:{ticks:{color:TK()},grid:{color:GD()}} } } };
  if(typeof Chart === 'undefined'){ return; }
  if(C2){ C2.data = cfg.data; C2.update('none'); return; }
  C2 = new Chart(document.getElementById('c2'), cfg);
}

function drawTop(top){
  var h = '<tr><th>'+T('thIdx')+'</th><th>'+T('thPrompt')+'</th><th>'+T('thOutput')+'</th><th>'+T('thDecode')+'</th><th>'+T('thPrefill')+'</th><th>'+T('thWall')+'</th></tr>';
  top.forEach(function(r,i){
    h += '<tr><td>'+(i+1)+'</td><td>'+fmt(r.prompt_tokens)+'</td><td>'+r.completion_tokens+
         '</td><td>'+r.done_tps+'</td><td>'+(r.prefill_tps||'-')+'</td><td>'+r.wall_s+'s</td></tr>';
  });
  document.getElementById('toptbl').innerHTML = h;
}

function drawRecent(rc){
  var h = '<tr><th>'+T('thPrompt')+'</th><th>'+T('thOutput')+'</th><th>'+T('thDecode')+'</th><th>'+T('thPrefill')+'</th><th>'+T('thWall')+'</th><th>'+T('thStatus')+'</th></tr>';
  rc.forEach(function(r){
    h += '<tr><td>'+fmt(r.prompt_tokens)+'</td><td>'+r.completion_tokens+'</td><td>'+r.done_tps+
         '</td><td>'+(r.prefill_tps||'-')+'</td><td>'+r.wall_s+'s</td><td class="'+
         (r.cancelled?'warn':'ok')+'">'+(r.cancelled?T('statusCancelled'):T('statusDone'))+'</td></tr>';
  });
  document.getElementById('recenttbl').innerHTML = h;
}

/* ---------- 按日视图 / Daily view ---------- */
function toISODate(d){
  return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
}
function resetDailyRange(){
  document.getElementById('dailyStart').value='';
  document.getElementById('dailyEnd').value='';
  saveUI();
  load();
}
function renderDaily(d){
  var days = d.days || [];
  var org = document.getElementById('dailyOrigin');
  org.textContent = d.init_at ? (T('collectOrigin') + d.init_at.replace('T',' ')) : T('collectorNotInit');
  if(!days.length){
    document.getElementById('kpis').innerHTML = kpi(T('noData'),'0',T('noDataDaily'));
    [D1,D2,D3,D4].forEach(function(c){ if(c) c.destroy(); });
    D1=D2=D3=D4=null;
    document.getElementById('dailytbl').innerHTML='';
    return;
  }
  var totalCalls=0, totalTokens=0, totalCancelled=0;
  var decVals=[], hitVals=[];
  days.forEach(function(day){
    totalCalls += day.calls_total;
    totalTokens += day.tokens.total;
    totalCancelled += day.calls_cancelled;
    if(day.speed_decode.answering_steady_median != null) decVals.push(day.speed_decode.answering_steady_median);
    if(day.speed_prefill.median_tps != null) hitVals.push(day.speed_prefill.median_tps);
  });
  var cancelRate = totalCalls ? (totalCancelled/totalCalls*100).toFixed(1) : '0.0';
  var avgDec = decVals.length ? (decVals.reduce(function(a,b){return a+b;},0)/decVals.length).toFixed(1) : '-';
  var avgPre = hitVals.length ? (hitVals.reduce(function(a,b){return a+b;},0)/hitVals.length).toFixed(1) : '-';

  document.getElementById('kpis').innerHTML =
    kpi(T('dailyDays'), days.length, days[0].date + ' ~ ' + days[days.length-1].date) +
    kpi(T('callsTotal'), fmt(totalCalls), T('cancelled') + ' ' + fmt(totalCancelled) + ' (' + cancelRate + '%)') +
    kpi(T('tokenTotal'), (totalTokens/1e6).toFixed(1)+'M', '') +
    kpi(T('avgDecode'), avgDec + ' tok/s', T('daysWithSamples')) +
    kpi(T('avgPrefill'), avgPre + ' tok/s', T('daysWithSamples')) +
    kpi(T('avgCancelRate'), cancelRate + '%', '');

  var labels = days.map(function(x){ return x.date; });
  var calls = days.map(function(x){ return x.calls_total; });
  var toks  = days.map(function(x){ return x.tokens.total/1e6; });
  var dec   = days.map(function(x){ return x.speed_decode.answering_steady_median; });
  var hit   = days.map(function(x){ return x.speed_prefill.median_tps; });
  var pre   = days.map(function(x){ return x.speed_prefill.median_tps; });
  var can   = days.map(function(x){ return x.calls_total ? (x.calls_cancelled/x.calls_total*100) : 0; });
  var dft   = days.map(function(x){ return x.spec_drafts.accept_rate_pct; });
  var reuse = days.map(function(x){ return x.cache.prompt_reuse_pct; });

  mkChart2('d1', D1, {labels:labels, datasets:[
    {type:'bar', label:T('chartCalls'), data:calls, backgroundColor:'#378ADD', borderRadius:4, yAxisID:'y'},
    {type:'line', label:T('chartTokenM'), data:toks, borderColor:'#7F77DD', backgroundColor:'#7F77DD', tension:.3, pointRadius:3, yAxisID:'y1'}]},
    {y:{title:T('chartCalls'),color:TK()}, y1:{position:'right',title:T('chartTokenM'),color:'#7F77DD'}});

  mkChart2('d2', D2, {labels:labels, datasets:[
    {type:'line', label:T('chartDecodeSteady'), data:dec, borderColor:'#EF9F27', backgroundColor:'#EF9F27', tension:.3, pointRadius:3, yAxisID:'y'},
    {type:'line', label:T('chartPrefillMedian'), data:hit, borderColor:'#1D9E75', backgroundColor:'#1D9E75', tension:.3, pointRadius:3, yAxisID:'y1'}]},
    {y:{title:'tok/s',color:'#EF9F27'}, y1:{position:'right',title:'tok/s',color:'#1D9E75'}});

  mkChart2('d3', D3, {labels:labels, datasets:[
    {type:'line', label:T('chartPrefillMedian'), data:pre, borderColor:'#378ADD', backgroundColor:'#378ADD', tension:.3, pointRadius:3, yAxisID:'y'},
    {type:'bar', label:T('chartCancelRate'), data:can, backgroundColor:'#D85A30', borderRadius:4, yAxisID:'y1'}]},
    {y:{title:'tok/s',color:'#378ADD'}, y1:{position:'right',min:0,title:T('chartCancelRate'),color:'#D85A30'}});

  mkChart2('d4', D4, {labels:labels, datasets:[
    {type:'line', label:T('chartDraftRate'), data:dft, borderColor:'#EF9F27', backgroundColor:'#EF9F27', tension:.3, pointRadius:3, yAxisID:'y'},
    {type:'line', label:T('chartKvRate'), data:reuse, borderColor:'#1D9E75', backgroundColor:'#1D9E75', tension:.3, pointRadius:3, yAxisID:'y'}]},
    {y:{min:0,max:100,title:'%',color:TK()}});

  var h = '<tr><th>'+T('thDate')+'</th><th>'+T('thCalls')+'</th><th>'+T('thCancel')+'</th><th>'+T('thCancelRate')+'</th><th>'+T('thPrompt')+'</th><th>'+T('thCompletion')+'</th>'+
          '<th>'+T('thTotalToken')+'</th><th>'+T('thDecodeSteady')+'</th><th>'+T('thPrefill')+'</th><th>'+T('thTtft')+'</th><th>'+T('thDraft')+'</th><th>'+T('thKvReuse')+'</th></tr>';
  days.forEach(function(day){
    var tf = day.ttft_est || {};
    h += '<tr><td>'+day.date+'</td><td>'+fmt(day.calls_total)+'</td><td>'+fmt(day.calls_cancelled)+
         '</td><td>'+(day.calls_total?(day.calls_cancelled/day.calls_total*100).toFixed(1)+'%':'-')+
         '</td><td>'+fmt(day.tokens.prompt_sum)+'</td><td>'+fmt(day.tokens.completion_sum)+
         '</td><td>'+fmt(day.tokens.total)+'</td><td>'+fmt1(day.speed_decode.answering_steady_median)+
         '</td><td>'+fmt1(day.speed_prefill.median_tps)+'</td><td>'+
         (tf.median_s==null?'-':fmt1(tf.median_s)+'s'+(tf.p90_s!=null?' / p90 '+fmt1(tf.p90_s)+'s':''))+
         '</td><td>'+(day.spec_drafts.accept_rate_pct==null?'-':fmt1(day.spec_drafts.accept_rate_pct)+'%')+
         '</td><td>'+(day.cache.prompt_reuse_pct==null?'-':fmt1(day.cache.prompt_reuse_pct)+'%')+'</td></tr>';
  });
  document.getElementById('dailytbl').innerHTML = h;
}

function mkChart2(id, holder, data, axes){
  if(typeof Chart === 'undefined'){ return; }   // Chart.js 加载失败：跳过图表，KPI/表格照常 / Chart.js failed to load: skip charts, KPIs/tables as usual
  // 原地更新：已有实例只换 data，避免每 30s 轮询销毁重建（GC 抖动 + 视觉闪烁）
  // In-place update: existing instances only swap data, avoiding destroy/rebuild on every 30s poll (GC churn + visual flicker)
  if(holder){
    holder.data = data;
    holder.options.scales.y.title.text  = (axes.y&&axes.y.title)||'';
    holder.options.scales.y1.title.text = (axes.y1&&axes.y1.title)||'';
    holder.update('none');
    return;
  }
  var cfg = { data:data, options:{ responsive:true, maintainAspectRatio:false,
    plugins:{legend:{labels:{color:TK()}}},
    scales:{ x:{ticks:{color:TK()},grid:{color:GD()}},
      y:{ticks:{color:(axes.y&&axes.y.color)||TK()},grid:{color:GD()},title:{display:true,text:(axes.y&&axes.y.title)||'',color:(axes.y&&axes.y.color)||TK()}},
      y1:{position:'right',min:(axes.y1&&axes.y1.min),max:(axes.y1&&axes.y1.max),ticks:{color:(axes.y1&&axes.y1.color)||TK()},grid:{display:false},title:{display:true,text:(axes.y1&&axes.y1.title)||'',color:(axes.y1&&axes.y1.color)||TK()}} } } };
  var c = new Chart(document.getElementById(id), cfg);
  if(id==='d2') D2=c; else if(id==='d3') D3=c; else if(id==='d4') D4=c; else D1=c;
}

/* ---------- 启动 / Startup ---------- */
applyLang();
restoreUI();
load();
loadHealth();
loadBilling();
TIMER = setInterval(function(){
  if(document.hidden || PAUSED) return;   // 页面不可见或父页面已切走 Usage 时暂停轮询 / pause polling when page hidden or parent switched away from Usage
  load(); loadHealth(); loadBilling();
}, 30000);
document.addEventListener('visibilitychange', function(){
  if(!document.hidden && !PAUSED){ load(); loadHealth(); loadBilling(); }
});
/* 嵌入模式：父页面（官方 Web app）切走 Usage 标签时冻结轮询，回来时立即补一次。
   跨源 iframe 无法自行感知“被 display:none 隐藏”，只能靠 postMessage 通知。 */
/* Embed mode: freeze polling when the parent page (official web app) switches away from the Usage tab, and refresh immediately when it returns.
   A cross-origin iframe cannot sense "hidden via display:none" by itself, so it relies on postMessage notifications. */
window.addEventListener('message', function(ev){
  var d = ev.data;
  if(!d) return;
  if(d.type === 'strata-theme'){ applyTheme(d.theme); return; }   // v2.5.0 主题联动 / theme linkage
  if(d.type !== 'strata-usage') return;
  PAUSED = !!d.paused;
  if(!PAUSED){ load(); loadHealth(); loadBilling(); }
});
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200, extra=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, body, "application/json; charset=utf-8", extra)

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        try:
            if path == "/api/stats":
                qs = parse_qs(u.query)
                scope = qs.get("scope", ["all"])[0]
                if scope not in SCOPES:
                    # 未知 scope 必须显式报错，不能静默降级为 all（会返回错误数据）
                    # Unknown scope must return an explicit error, never degrade silently to all (would return wrong data)
                    self._json({
                        "error": "unknown scope",
                        "scope": scope,
                        "allowed": list(SCOPES),
                    }, code=400)
                    return
                if scope == "daily":
                    d_from = qs.get("from", [None])[0]
                    d_to = qs.get("to", [None])[0]
                    # 日期必须显式校验：非法值进 SQL 字符串比较只会静默返回空结果，
                    # 与「未知 scope 必须 400」的原则一致，不给静默错数据留口子。
                    # Dates must be validated explicitly: illegal values fed into SQL string comparison silently return empty results.
                    # Consistent with the "unknown scope must return 400" principle - no room for silently wrong data.
                    for name, val in (("from", d_from), ("to", d_to)):
                        if val is not None and not DATE_RE.fullmatch(val):
                            self._json({"error": f"invalid {name} date", name: val,
                                        "expect": "YYYY-MM-DD"}, code=400)
                            return
                        if val is not None:
                            try:
                                datetime.strptime(val, "%Y-%m-%d")
                            except ValueError:
                                self._json({"error": f"invalid {name} date", name: val,
                                            "expect": "YYYY-MM-DD"}, code=400)
                                return
                    if d_from and d_to and d_from > d_to:
                        self._json({"error": "from > to", "from": d_from, "to": d_to},
                                   code=400)
                        return
                    self._json(build_daily(d_from, d_to))
                    return
                self._json(build_stats(scope))
            elif path == "/api/health":
                self._json(build_health())
            elif path == "/api/billing":
                self._json(_cached(("billing",), build_billing))
            elif path.startswith("/static/"):
                name = os.path.basename(path)
                fp = STATIC_DIR / name
                if not fp.is_file():
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                data = fp.read_bytes()
                ctype = ("application/javascript; charset=utf-8" if name.endswith(".js")
                         else "application/octet-stream")
                self._send(200, data, ctype,
                           {"Cache-Control": "public, max-age=86400"})
            elif path in ("/", "/index.html"):
                # v2.4.0：?embed=1 隐藏自身页头（供官方 Web app 的 Usage 标签 iframe 引用）；
                # ?theme=light|dark 设定初始调色板。v2.5.0：图表刻度/网格色不再由
                # 服务端替换字面量，改由前端 TK()/GD() 按 body[data-theme] 现算，
                # 这样父页面切换主题可用 postMessage 原地换色，无需重载 iframe。
                # v2.4.0: ?embed=1 hides its own page head (for the official web app's Usage tab to embed via iframe);
                # ?theme=light|dark sets the initial palette. v2.5.0: chart tick/grid colors are no longer literal-replaced
                # by the server; the frontend TK()/GD() compute them from body[data-theme] instead,
                # so a parent theme switch can recolor in place via postMessage without reloading the iframe.
                qs = parse_qs(u.query)
                embed = qs.get("embed", ["0"])[0].lower() in ("1", "true", "yes", "on")
                theme = (qs.get("theme", [""])[0] or "").lower()
                lang = (qs.get("lang", [""])[0] or "").lower()
                html = HTML
                if embed:
                    attr = f' data-theme="{theme}"' if theme in ("light", "dark") else ""
                    html = html.replace("<body>", f'<body class="embed"{attr}>', 1)
                if lang in ("zh", "en"):
                    # 预置语言：注入全局变量，LANG 初始化时优先于 localStorage/浏览器探测。
                    # 用 HTML 首个 script 标签（chart.umd.js）作为锚点，避免误中内嵌 <script>。
                    # Preset language: inject a global variable; LANG init prefers it over localStorage / browser detection.
                    # Anchor on the first <script> tag in the HTML (chart.umd.js) to avoid hitting the embedded <script>.
                    html = html.replace(
                        '<script src="/static/chart.umd.js"',
                        f"<script>var STRATA_LANG_FORCE = '{lang}';</script>\n"
                        '<script src="/static/chart.umd.js"',
                        1)
                body = html.encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8",
                           {"Cache-Control": "no-cache"})
            else:
                self._send(404, b"not found", "text/plain; charset=utf-8")
        except Exception as e:  # noqa: BLE001
            self._json({"error": str(e)}, code=500)


def main():
    global DB_PATH, ENGINE_URL

    ap = argparse.ArgumentParser(description="Strata 用量仪表盘")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=3790)
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--engine-url", default=ENGINE_URL,
                    help="引擎 /v1/status 地址（引擎换端口时改这里，不必改代码）")
    ap.add_argument("--no-collector", action="store_true", help="不启动后台按日采集线程")
    ap.add_argument("--version", action="version", version=f"strata-dashboard {__version__}")
    args = ap.parse_args()

    DB_PATH = args.db
    ENGINE_URL = args.engine_url

    # v2.2.0：启动时确保启用前的历史已回填进库（幂等，已回填则秒级跳过）。
    # 回填后 all 视图覆盖面 = 旧日志解析口径；失败不致命，降级继续跑。
    # v2.2.0: at startup, ensure pre-enablement history is backfilled into the DB (idempotent; already-backfilled skips in seconds).
    # After backfill, the all-view coverage equals the old log-parsing scope; failure is non-fatal - degrade and keep running.
    try:
        seed = sd.seed_legacy(DB_PATH, ss.DEFAULT_SERVER_LOG)
        if not seed.get("skipped"):
            print(f"[seed_legacy] {seed}", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[seed_legacy] error: {e}", flush=True)

    if not args.no_collector:
        start_collector()

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"strata dashboard on http://{args.host}:{args.port} (v{__version__})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
