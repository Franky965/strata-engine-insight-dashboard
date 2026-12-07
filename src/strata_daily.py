#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
strata_daily.py — Strata 用量按日采集器（增量落库）

__version__: 1.0
__updated__: 2026-12-06
__license__: MIT


修订记录:
  2026-12-06        v1.0    首个公开发布版本：单日志增量 tail、SQLite(WAL) 落库、
                          单遍聚合、legacy 回填（开发期历史迭代未随首次发布公开）。
  2026-11-07 23:15  v1.5.2  agg_rows 行数据规范化成 tuple + 整数下标
                          (1)【性能】定位到真正的瓶颈：sqlite3.Row 用字符串下标
                              取值时对 description 做**线性扫描**（15 列/次），
                              一次聚合 28 万次取值 ≈ 100ms。改为先 tuple(row)
                              （C 层 ~0.3µs/行）再整数下标 O(1) 取值。
                          实测 14 375 行：agg 117ms → 约 30ms，含取数总计
                          约 218ms → 约 85ms。
                          (2)【兼容】dict 行仍支持（缺列补 None），语义等同
                              .get(k, None)。
                          (3)【验证】与 v1.3.0 基线 JSON 逐键比对，无差异。
  2026-11-07 23:05  v1.5.1  agg_rows 改单遍扫描（口径逐键不变）
                          (1)【性能】原实现每个指标各扫一遍全表、4 个上下文
                              分档再各扫一遍，1.4 万行下累计 12+ 次全表遍历。
                              改为一趟循环内同时累积所有列表与分档桶。
                          (2)【验证】与 v1.5.0 输出做 JSON 逐键比对，无差异
                              （/tmp/agg_baseline.json）。
                          (3)【保留】v1.5.0 的 as_dict=False（Row 直通）与
                              去掉 ORDER BY 均保留：dict 转换 100ms vs Row
                              取数 48ms，单遍扫描后 Row 直通才有净收益。
  2026-11-07 22:50  v1.5.0  聚合性能：解除 dict 转换瓶颈
                          (1)【性能】_fetch_rows 新增 as_dict 参数，聚合路径
                              （aggregate_all/aggregate_daily）直接消费
                              sqlite3.Row：1.4 万行 × 15 列的 dict 转换实测
                              占单次聚合 1/3 以上。
                          (2)【性能】aggregate_all 的 rows 查询不再 ORDER BY
                              day,id —— 聚合与按天分组都不依赖行序，省掉
                              1.4 万行排序。session/recent/top 查询保持原样。
                          (3)【兼容】新增 _row_get()，agg_rows 内部由 r.get()
                              改为 _row_get(r, ...)，dict 与 Row 都能跑
                              （外部脚本若仍传 dict 不受影响）。
  2026-11-04 00:05  v1.4.0  新增功能（对应 11-03 新功能清单 ②④⑥）：
                          (1) 【④ TTFT】agg_rows 新增 ttft_est：对有 prompt 总数且
                              engine 配对到 prefill_tps 的请求，按 prompt_tokens /
                              prefill_tps 估算首 token 等待秒数（mean/median/p90/
                              samples）。首 token 超时类故障可直接看趋势。
                          (2) 【② 来源】agg_rows 新增 prompt_src：{engine, server}
                              计数，区分 prompt 明细来自 engine 配对还是 server 行。
                          (3) 【⑥ 存储】新增 storage_status()：sqlite 主库+wal 体积、
                              日志目录内 strata 相关日志（含轮转 .gz 份数）体积。
                              dashboard health 直接引用，验证 logrotate 真在轮转。
  2026-11-03 22:25  v1.3.0  聚合全面转向 SQLite（解除日志轮转阻塞）：
                          (1) 【重构】抽出 agg_rows(rs)：对一组 requests 行做与
                              strata_stats.agg 同口径的聚合。aggregate_daily 改为
                              按天调用它；新增 aggregate_all(db)：全量（含 legacy）
                              毫秒级聚合 + recent/top 直接 SQL 取，dashboard 的
                              all/session 视图不再解析 14MB 日志。
                          (2) 【回填】seed_legacy()：把采集器启用前（10-27 之前）
                              server log 里的历史请求一次性回填进库，day='legacy'、
                              ts=0 —— 如实标注"无日期"，不编造。回填后日志解析
                              彻底退出统计链，日志可以安全轮转。
                              幂等：meta.legacy_seeded 存在即跳过。
                          (3) 【口径】aggregate_daily 排除 day='legacy'；
                              agg_rows 的 d 里新增 legacy_rows 计数。
  2026-10-27 10:50  v1.2.0  三项优化：
                          (1) 【正确性】半行保护：轮询瞬间引擎可能正在写一行，
                              读到 EOF 的半行会被 splitlines 丢弃而游标已越过 →
                              该请求永久丢失。改为末尾无换行时扣住不完整段、
                              偏移回退至最后一个换行符，下一轮拼接。
                          (2) 【并发/性能】SQLite 开 WAL（写不阻塞读）；
                              save_state 的 6 个 meta UPSERT 合并为单事务
                              （此前每轮 6 次 commit/fsync → 1 次）。
                          (3) 【口径说明】按日归属为「采集轮询时刻」，跨午夜时
                              午夜前后 ±20s 完成的请求可能归入相邻日，note 注明。
  2026-10-27 10:15  v1.1.0  修正 v1.0.0 两处缺陷：
                          (1) 增量偏移原按「解码后文本重新编码」计算，UTF-8 多字节
                              字符会导致偏移漂移 → 改为二进制读取、按原始字节数记账。
                          (2) answering 段原用第二趟循环采集，导致 answering 行永远
                              晚于 done 行处理、稳态值恒为空 → 改为单趟顺序扫描
                              （answering 先入段，done 结算该段），与 strata_stats
                              的段落语义一致。
  2026-10-27 10:05  v1.0.0  初版：增量 tail server log / engine log，为每个请求落
                          采集时刻到 SQLite；提供按日聚合查询。与 strata_stats.py
                          共用同一套正则，保证 daily 与 all/session 口径一致。


背景（为什么需要它）:
  Strata 的 server log 由 systemd `StandardOutput=append:` 直接落盘，`done:` /
  `answering:` 行**不带任何时间戳**（实测 13.4 万行中仅 22 行带绝对时间，且全部是
  引擎启动锚点）。因此历史调用**无法**按日回溯。

  本模块的解法是「增量采集」：常驻进程按字节偏移持续 tail 日志尾部，在**读到
  那一刻**给请求打上时间戳，落进 SQLite。这样按日聚合从采集器启用之日起准确，
  启用之前的历史数据不具备时间维度（如实标注，不编造日期）。

  日志本身不修改，纯只读。


数据源:
  server log  <按部署环境配置，见 strata_stats.DEFAULT_SERVER_LOG>
              done 行（completion/wall/tps/stop_reason/cancel/expert cache hit）
              answering 行（生成阶段速度，用于 answering 稳态）
              reading the prompt 行（prompt 总数）
  engine log  <按部署环境配置，见 strata_stats.DEFAULT_ENGINE_LOG>
              prompt 行（reused / prefill tok/s / drafts accepted）
              注意：位于 /tmp，**引擎重启即重写**，只覆盖当前会话。


存储:
  <按部署环境配置，见 DEFAULT_DB>
    requests 表  每请求一行（原始指标 + 采集时刻）
                 day='legacy' 且 ts=0 的行 = 采集器启用前的历史回填（无日期，如实标注）
    meta 表     采集游标（server/engine 的 byte offset、inode、engine 代次）
                + legacy_seeded（回填幂等标记）


用法:
  python3 strata_daily.py --init            # 初始化（建库），并把游标置于日志末尾
  python3 strata_daily.py --seed-legacy     # 一次性回填启用前的历史（day='legacy'）
  python3 strata_daily.py --collect-once    # 采集一轮，打印统计
  python3 strata_daily.py --daily           # 打印按日聚合 JSON
  python3 strata_daily.py --daily --from 2026-10-27 --to 2026-10-27
  python3 strata_daily.py --all             # 打印全量聚合 JSON（含 legacy，毫秒级）
  python3 strata_daily.py --loop            # 独立常驻采集（dashboard 内置线程亦可）

----------------------------------------------------------------------
English
----------------------------------------------------------------------

strata_daily.py — Strata daily usage collector (incremental SQLite ingestion)

__version__: 1.0
__updated__: 2026-12-06
__license__: MIT

Revision history:
  2026-12-06        v1.0    First public release: single-log incremental tail,
                          SQLite (WAL) storage, single-pass aggregation, legacy
                          backfill (earlier development-stage iterations were not
                          published with the first release).
  2026-11-07 23:15  v1.5.2  Normalized agg_rows row data into tuples + integer
                          indices.
                          (1) [Performance] Identified the real bottleneck:
                              sqlite3.Row does a LINEAR SCAN of its description
                              when fetching by string index (15 columns per
                              lookup); one aggregation performs ~280k lookups
                              ≈ 100ms. Switched to tuple(row) first (C level,
                              ~0.3µs/row), then O(1) integer-index fetches.
                          Measured on 14,375 rows: agg 117ms → ~30ms; total
                          including fetch ~218ms → ~85ms.
                          (2) [Compatibility] dict rows still supported (missing
                              columns filled with None), semantics equal
                              .get(k, None).
                          (3) [Validation] Key-by-key JSON comparison against the
                              v1.3.0 baseline: no differences.
  2026-11-07 23:05  v1.5.1  Switched agg_rows to a single-pass scan (metrics
                          unchanged key by key).
                          (1) [Performance] The old implementation scanned the
                              whole table once per metric, plus once per context
                              bucket (4 buckets) — over 12 full scans at 14k
                              rows. Replaced with a single loop that accumulates
                              all lists and bucket entries together.
                          (2) [Validation] Key-by-key JSON comparison against
                              v1.5.0 output: no differences.
                          (3) [Kept] v1.5.0's as_dict=False (Row passthrough)
                              and ORDER BY removal both kept: dict conversion
                              100ms vs Row fetch 48ms — Row passthrough only pays
                              off after the single-pass scan.
  2026-11-07 22:50  v1.5.0  Aggregation performance: removed the dict-conversion
                          bottleneck.
                          (1) [Performance] Added an as_dict parameter to
                              _fetch_rows; aggregation paths (aggregate_all /
                              aggregate_daily) now consume sqlite3.Row directly:
                              dict conversion of 14k rows × 15 columns accounted
                              for over 1/3 of a single aggregation.
                          (2) [Performance] The aggregate_all rows query no longer
                              sorts by day,id — neither aggregation nor per-day
                              grouping depends on row order, saving the sort of
                              14k rows. session/recent/top queries kept as is.
                          (3) [Compatibility] Added _row_get(); agg_rows now uses
                              _row_get(r, ...) instead of r.get(), works with both
                              dict and Row (external scripts passing dicts are
                              unaffected).
  2026-11-04 00:05  v1.4.0  New features (items ②④⑥ of the 11-03 feature list):
                          (1) [④ TTFT] Added ttft_est to agg_rows: for requests
                              with a prompt total and engine-paired prefill_tps,
                              estimates first-token wait in seconds as
                              prompt_tokens / prefill_tps (mean/median/p90/
                              samples). First-token timeout failures can be
                              tracked directly as a trend.
                          (2) [② Sources] Added prompt_src to agg_rows:
                              {engine, server} counts, distinguishing whether
                              prompt detail came from engine pairing or server
                              lines.
                          (3) [⑥ Storage] Added storage_status(): size of the
                              sqlite main DB + WAL, and strata-related logs in
                              the log directory (including rotated .gz counts).
                              The dashboard health bar references it directly to
                              verify logrotate is really rotating.
  2026-11-03 22:25  v1.3.0  Fully moved aggregation to SQLite (unblocked log
                          rotation):
                          (1) [Refactor] Extracted agg_rows(rs): aggregates a set
                              of request rows with the same metrics as
                              strata_stats.agg. aggregate_daily now calls it per
                              day; added aggregate_all(db): millisecond-level
                              full aggregation (including legacy) + recent/top
                              via direct SQL — the dashboard's all/session views
                              no longer parse a 14MB log.
                          (2) [Backfill] seed_legacy(): one-time backfill of
                              historical requests from the server log before the
                              collector was enabled (before 10-27) into the DB,
                              day='legacy', ts=0 — honestly labeled "no date",
                              nothing fabricated. After backfill, log parsing
                              exits the statistics chain entirely and logs can be
                              safely rotated. Idempotent: skipped if
                              meta.legacy_seeded exists.
                          (3) [Metrics] aggregate_daily excludes day='legacy';
                              agg_rows now reports a legacy_rows count in d.
  2026-10-27 10:50  v1.2.0  Three improvements:
                          (1) [Correctness] Half-line protection: at poll time
                              the engine may be mid-write on a line; a half line
                              read up to EOF would be dropped by splitlines while
                              the cursor had already moved past it → that request
                              is lost forever. Now, when the tail has no newline,
                              the incomplete segment is held back and the offset
                              rewound to the last newline, to be joined in the
                              next round.
                          (2) [Concurrency/Performance] SQLite opened in WAL
                              (writes don't block reads); the 6 meta UPSERTs in
                              save_state merged into a single transaction
                              (previously 6 commits/fsyncs per round → 1).
                          (3) [Metrics note] Daily attribution uses the
                              "collector poll time"; requests completing within
                              ±20s across midnight may land in the adjacent day,
                              noted in the note field.
  2026-10-27 10:15  v1.1.0  Fixed two defects in v1.0.0:
                          (1) The incremental offset was originally computed by
                              "re-encoding the decoded text"; UTF-8 multi-byte
                              characters caused offset drift → switched to binary
                              reads, accounting by raw byte counts.
                          (2) answering segments were originally collected in a
                              second pass, so answering lines were always
                              processed after done lines and the steady value was
                              always empty → switched to a single sequential scan
                              (answering enters the segment first, done settles
                              it), matching strata_stats' segment semantics.
  2026-10-27 10:05  v1.0.0  Initial version: incrementally tails server log /
                          engine log, stamps each request with the collection
                          time into SQLite; provides per-day aggregation queries.
                          Shares the same regexes as strata_stats.py to keep
                          daily and all/session metrics consistent.

Background (why this exists):
  Strata's server log is written directly to disk by systemd
  `StandardOutput=append:`; `done:` / `answering:` lines carry NO timestamps
  (measured: only 22 of 134k lines have absolute times, all engine-start
  anchors). Historical calls therefore CANNOT be back-traced by day.

  This module's solution is "incremental collection": a resident process keeps
  tailing the log end by byte offset and stamps each request with a timestamp
  at the moment it is READ, landing it in SQLite. Daily aggregation is thus
  accurate from the day the collector is enabled; history before that has no
  time dimension (labeled honestly, no fabricated dates).

  The logs themselves are never modified — purely read-only.

Data sources:
  server log  <configure per deployment; see strata_stats.DEFAULT_SERVER_LOG>
              done lines (completion/wall/tps/stop_reason/cancel/expert cache hit)
              answering lines (generation-phase speed, for the answering steady value)
              reading the prompt lines (prompt total)
  engine log  <configure per deployment; see strata_stats.DEFAULT_ENGINE_LOG>
              prompt lines (reused / prefill tok/s / drafts accepted)
              Note: lives in /tmp and is REWRITTEN on engine restart, covering
              only the current session.

Storage:
  <configure per deployment; see DEFAULT_DB>
    requests table  one row per request (raw metrics + collection time)
                    rows with day='legacy' and ts=0 = history backfilled before
                    the collector was enabled (undated, honestly labeled)
    meta table      collector cursors (server/engine byte offset, inode, engine
                    generation) + legacy_seeded (backfill idempotency flag)

Usage:
  python3 strata_daily.py --init            # Initialize (create DB), cursor at log end
  python3 strata_daily.py --seed-legacy     # One-time backfill of pre-enable history (day='legacy')
  python3 strata_daily.py --collect-once    # Collect one round, print stats
  python3 strata_daily.py --daily           # Print daily aggregation JSON
  python3 strata_daily.py --daily --from 2026-10-27 --to 2026-10-27
  python3 strata_daily.py --all             # Print full aggregation JSON (incl. legacy, millisecond-level)
  python3 strata_daily.py --loop            # Standalone resident collection (dashboard has a built-in thread too)
"""

import argparse
import json
import os
import re
import sqlite3
import statistics
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strata_stats as ss

__version__ = "1.0"

# 数据与日志路径：按实际部署环境配置，以下为占位示例
# Data/log paths: configure for your deployment; the values below are placeholders.
DEFAULT_DB = "/var/lib/strata/strata_daily.sqlite3"
DEFAULT_SERVER_LOG = ss.DEFAULT_SERVER_LOG
DEFAULT_ENGINE_LOG = ss.DEFAULT_ENGINE_LOG

BUCKETS = ss.BUCKETS

# 与 strata_stats.py 完全一致的解析正则（共用，避免两套口径漂移）
# Parsing regexes shared verbatim with strata_stats.py, so the two metric
# definitions can never drift apart.
RE_DONE = ss.RE_DONE
RE_ANSWERING = ss.RE_ANSWERING
RE_READING = ss.RE_READING
RE_PROMPT = ss.RE_PROMPT
RE_HITRATE = ss.RE_HITRATE


def _bucket_of(pt):
    for name, lo, hi in BUCKETS:
        if lo <= pt < hi:
            return name
    return BUCKETS[-1][0]


class DailyCollector:
    """增量采集器：把 server/engine log 的新增内容写入 SQLite。
    Incremental collector: writes new server/engine log content into SQLite."""

    def __init__(self, db_path=DEFAULT_DB, server_log=DEFAULT_SERVER_LOG,
                 engine_log=DEFAULT_ENGINE_LOG):
        self.db_path = db_path
        self.server_log = server_log
        self.engine_log = engine_log
        self._local = threading.local()
        # RLock 而非 Lock：save_state() 会在已持锁状态下再次加锁，Lock 不可重入会死锁
        # RLock, not Lock: save_state() re-locks while already holding the lock;
        # a non-reentrant Lock would deadlock here.
        self._lock = threading.RLock()

        # 内存态：跨轮次延续的解析上下文
        # In-memory state: parsing context carried across collection rounds.
        self.server_off = 0          # server log 已消费字节 / bytes of server log consumed
        self.server_ino = None
        self.engine_off = 0          # engine log 已消费字节 / bytes of engine log consumed
        self.engine_ino = None
        self.engine_gen = 0          # engine log 代次（每次重写 +1）/ engine-log generation (+1 per rewrite)
        self.last_prompt_total = None   # server: 最近一次 prompt 总数 / server: latest prompt total
        self.cur_seg = []               # server: 当前 answering 段 / server: current answering segment
        self.pending = []               # engine: 待配对的 prompt 条目（FIFO）/ engine: pending prompt entries (FIFO)

    # ---------- 连接管理（线程安全：每线程一个连接） ----------
    # ---------- Connection management (thread-safe: one connection per thread) ----------

    def conn(self):
        c = getattr(self._local, "conn", None)
        if c is None:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            c = sqlite3.connect(self.db_path, timeout=30)
            c.row_factory = sqlite3.Row
            self._local.conn = c
            self._init_db(c)
        return c

    def _init_db(self, c):
        # WAL：写入不阻塞读（dashboard 主线程查询与采集线程写入并发）
        # WAL: writes don't block reads (dashboard main-thread queries run
        # concurrently with collector-thread writes).
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS requests (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            ts                REAL    NOT NULL,
            day               TEXT    NOT NULL,
            completion_tokens INTEGER,
            wall_s            REAL,
            done_tps          REAL,
            stop_reason       TEXT,
            cancelled         INTEGER DEFAULT 0,
            expert_hit_pct    REAL,
            answering_steady  REAL,
            prompt_tokens     INTEGER,
            prefill_tps       REAL,
            reused            INTEGER,
            drafts_acc        INTEGER,
            drafts_tot        INTEGER,
            prompt_src        TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_req_day ON requests(day);
        CREATE TABLE IF NOT EXISTS meta (
            k TEXT PRIMARY KEY,
            v TEXT
        );
        """)

    def _meta_set(self, k, v):
        c = self.conn()
        c.execute(
            "INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
            (k, str(v)))
        # 必须提交，否则游标不落盘（曾导致下次从 0 重读全量历史）
        # Commit is mandatory, or the cursor won't persist (this once caused a
        # full re-read from offset 0 on the next run).
        c.commit()

    def save_state(self):
        """v1.2.0：6 个 UPSERT 合并为单事务（此前每个 _meta_set 各自 commit → 每轮 6 次 fsync）。
        v1.2.0: the 6 UPSERTs merged into a single transaction (previously each
        _meta_set committed on its own → 6 fsyncs per round)."""
        with self._lock:
            c = self.conn()
            for k, v in (
                    ("server_off", self.server_off),
                    ("engine_off", self.engine_off),
                    ("server_ino", self.server_ino),
                    ("engine_ino", self.engine_ino),
                    ("engine_gen", self.engine_gen),
                    ("last_prompt_total",
                     "" if self.last_prompt_total is None else self.last_prompt_total)):
                c.execute(
                    "INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                    (k, str(v)))
            c.commit()

    def _meta_get(self, k, default=None):
        row = self.conn().execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return row["v"] if row else default

    # ---------- 游标持久化 ----------
    # ---------- Cursor persistence ----------

    def load_state(self):
        with self._lock:
            self.server_off = int(self._meta_get("server_off", "0"))
            self.engine_off = int(self._meta_get("engine_off", "0"))
            self.server_ino = self._meta_get("server_ino")
            self.engine_ino = self._meta_get("engine_ino")
            # meta 里的值一律是字符串，必须转 int 再比较：
            # 否则 str != int 恒成立 → 每次采集都误判「文件被替换」→ 重读全量日志。
            # meta values are always strings; convert to int before comparing,
            # otherwise str != int is always true → every round falsely detects
            # a replaced file → full log re-read.
            if self.server_ino is not None:
                self.server_ino = int(self.server_ino)
            if self.engine_ino is not None:
                self.engine_ino = int(self.engine_ino)
            self.engine_gen = int(self._meta_get("engine_gen", "0"))
            lpt = self._meta_get("last_prompt_total")
            self.last_prompt_total = None if lpt in (None, "") else int(lpt)
            # 首次启用（库里没有 init_at 记录）：游标必须置于日志末尾。
            # 否则 offset=0 会把全部历史请求误标成「今天」，污染按日统计。
            # First-time enable (no init_at in DB): place the cursor at the log
            # end. Otherwise offset=0 would mislabel all history as "today",
            # polluting daily stats.
            if self._meta_get("init_at") is None:
                self.init_cursor_at_end()
            else:
                # v1.5.3 启动保护：采集器停过很久再启动时，server_off 停在旧位置，
                # 一次补齐会重读大量历史行；而 ts 用 now，历史请求会被误标成「今天」，
                # 污染按日统计与计费（2026-11-22 重启后实测误入 8983 条）。
                # 正常 20 秒增量只有几 KB，待读窗口超过 1 MiB 即判定为「补齐」，
                # 直接把游标移到末尾：宁可少算停机期间的历史，不伪造今天的数字。
                # v1.5.3 startup guard: after a long stop, server_off sits at a
                # stale position and one catch-up pass would re-read much history;
                # ts would be "now", mislabeling old requests as "today" and
                # polluting daily stats and billing (8,983 misdated rows measured
                # after the 2026-11-22 restart). A normal 20s increment is only a
                # few KB; a pending window over 1 MiB means "catch-up" — move the
                # cursor to the end: better to under-count downtime history than
                # to fabricate today's numbers.
                for _path, _attr in ((self.server_log, "server_off"),
                                     (self.engine_log, "engine_off")):
                    try:
                        _st = os.stat(_path)
                    except OSError:
                        continue
                    _gap = _st.st_size - getattr(self, _attr)
                    if _gap > 1024 * 1024:
                        setattr(self, _attr, _st.st_size)
                        print("[collector] startup gap %.1f MiB on %s: cursor moved "
                              "to the end, history not re-counted"
                              % (_gap / 1048576.0, _path), flush=True)
                        self.save_state()

    def init_cursor_at_end(self):
        """把游标置于日志末尾：只从此刻起采集，历史不编造日期。
        Place the cursor at the log end: collect only from now on; never fabricate
        dates for history."""
        with self._lock:
            for path, attr_off, attr_ino in (
                    (self.server_log, "server_off", "server_ino"),
                    (self.engine_log, "engine_off", "engine_ino")):
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                setattr(self, attr_off, st.st_size)
                setattr(self, attr_ino, st.st_ino)
            self._meta_set("init_at", datetime.now().isoformat(timespec="seconds"))
            self.save_state()

    # ---------- 增量读取（按原始字节记账，避免编码漂移） ----------
    # ---------- Incremental reads (accounted in raw bytes, avoiding encoding drift) ----------

    def _read_new(self, path, offset, ino_attr):
        """返回 (新增文本, 新偏移, 是否被截断/替换)。

        v1.2.0 半行保护：读到 EOF 时若最后一行尚未写完（无结尾换行），
        扣住这段不完整数据并把偏移回退到最后一个换行符处，下一轮再拼接读取。
        否则截断的半行会被 splitlines 丢弃、游标却已越过 → 该请求永久丢失。

        Returns (new text, new offset, whether truncated/replaced).
        v1.2.0 half-line protection: if the last line is still being written when
        read up to EOF (no trailing newline), hold the incomplete segment back and
        rewind the offset to the last newline, joining it in the next round.
        Otherwise a truncated half line would be dropped by splitlines while the
        cursor had already moved past it → that request is lost forever.
        """
        try:
            st = os.stat(path)
        except OSError:
            return "", offset, False
        old_ino = getattr(self, ino_attr)
        truncated = False
        if old_ino is not None and st.st_ino != old_ino:
            truncated = True          # 文件被替换（引擎重写 engine log）/ file replaced (engine rewrote its log)
            offset = 0
        if st.st_size < offset:
            truncated = True          # 文件被截断 / file truncated
            offset = 0
        if st.st_size == offset:
            setattr(self, ino_attr, st.st_ino)
            return "", offset, truncated
        with open(path, "rb") as f:
            f.seek(offset)
            raw = f.read()
        setattr(self, ino_attr, st.st_ino)
        new_off = offset + len(raw)
        if raw and not raw.endswith(b"\n"):
            nl = raw.rfind(b"\n")
            if nl == -1:
                # 整段都不完整（例如刚跨过上一轮扣住的半行）：本轮不消费
                # The whole segment is incomplete (e.g. just past the half line
                # held back last round): don't consume it now.
                return "", offset, truncated
            raw = raw[:nl + 1]
            new_off = offset + len(raw)
        return raw.decode("utf-8", "ignore"), new_off, truncated

    # ---------- 采集主流程 ----------
    # ---------- Main collection flow ----------

    def collect_once(self):
        """采集一轮。返回本次新增的请求数与统计摘要。
        Collect one round. Returns the new request count and a summary dict."""
        with self._lock:
            # 1) engine log：prompt 条目先进 FIFO 队列
            # 1) engine log: prompt entries go into the FIFO queue first.
            engine_txt, self.engine_off, eng_trunc = self._read_new(
                self.engine_log, self.engine_off, "engine_ino")
            if eng_trunc:
                # 引擎重启 → engine log 重写，旧队列作废
                # Engine restarted → engine log rewritten; old queue invalidated.
                self.pending = []
                self.engine_gen += 1
            for line in engine_txt.splitlines():
                m = RE_PROMPT.search(line)
                if m:
                    self.pending.append({
                        "prompt_tokens": int(m.group(1)),
                        "reused": int(m.group(2)),
                        "prefill_tps": float(m.group(6)),
                        "drafts_acc": int(m.group(10)) if m.group(10) else None,
                        "drafts_tot": int(m.group(11)) if m.group(11) else None,
                        "expert_hit_pct": None,
                    })
                    continue
                mh = RE_HITRATE.search(line)
                if mh and self.pending:
                    self.pending[-1]["expert_hit_pct"] = float(mh.group(1))

            # 2) server log：单趟顺序扫描（answering 先入段，done 结算该段）
            # 2) server log: single sequential scan (answering lines enter the
            # segment first, done lines settle it).
            srv_txt, self.server_off, _ = self._read_new(
                self.server_log, self.server_off, "server_ino")
            now = time.time()
            day = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
            rows = []
            for line in srv_txt.splitlines():
                m = RE_ANSWERING.search(line)
                if m:
                    self.cur_seg.append(float(m.group(1)))
                    continue
                m = RE_READING.search(line)
                if m:
                    self.last_prompt_total = int(m.group(2).replace(",", ""))
                    continue
                m = RE_DONE.search(line)
                if not m:
                    continue
                req = {
                    "ts": now,
                    "day": day,
                    "completion_tokens": int(m.group(1)),
                    "wall_s": float(m.group(2)),
                    "done_tps": float(m.group(3)),
                    "stop_reason": m.group(4),
                    "cancelled": 1 if m.group(5) == "True" else 0,
                    "expert_hit_pct": float(m.group(6)) if m.group(6) else None,
                    "answering_steady": self.cur_seg[-1] if self.cur_seg else None,
                    "prefill_tps": None,
                    "reused": None,
                    "drafts_acc": None,
                    "drafts_tot": None,
                }
                self.cur_seg = []
                if self.last_prompt_total is not None:
                    req["prompt_tokens"] = self.last_prompt_total
                    req["prompt_src"] = "server"
                    self.last_prompt_total = None
                else:
                    req["prompt_tokens"] = None
                    req["prompt_src"] = None
                # FIFO 配对 engine 明细
                # FIFO-pair engine detail entries.
                if self.pending:
                    e = self.pending.pop(0)
                    req["prefill_tps"] = e["prefill_tps"]
                    req["reused"] = e["reused"]
                    req["drafts_acc"] = e["drafts_acc"]
                    req["drafts_tot"] = e["drafts_tot"]
                    if req["expert_hit_pct"] is None:
                        req["expert_hit_pct"] = e.get("expert_hit_pct")
                    if e["prompt_tokens"]:
                        req["prompt_tokens"] = e["prompt_tokens"]
                        req["prompt_src"] = "engine"
                rows.append(req)

            if rows:
                c = self.conn()
                c.executemany(
                    "INSERT INTO requests(ts,day,completion_tokens,wall_s,done_tps,"
                    "stop_reason,cancelled,expert_hit_pct,answering_steady,prompt_tokens,"
                    "prefill_tps,reused,drafts_acc,drafts_tot,prompt_src) "
                    "VALUES(:ts,:day,:completion_tokens,:wall_s,:done_tps,:stop_reason,"
                    ":cancelled,:expert_hit_pct,:answering_steady,:prompt_tokens,"
                    ":prefill_tps,:reused,:drafts_acc,:drafts_tot,:prompt_src)", rows)
                c.commit()
            self.save_state()
            return {"new_requests": len(rows), "engine_gen": self.engine_gen,
                    "pending_engine": len(self.pending),
                    "server_off": self.server_off, "engine_off": self.engine_off}


# ---------------------------------------------------------------- 聚合查询
# ---------------------------------------------------------------- Aggregation queries

LEGACY_DAY = "legacy"


def _row_get(r, k, default=None):
    """兼容 dict 与 sqlite3.Row 的 .get()。

    v1.5.0：聚合路径不再把整表转成 dict（实测 1.4 万行转换 >130ms），
    直接消费 sqlite3.Row；Row 没有 .get()，缺列抛 IndexError。

    A .get() compatible with both dict and sqlite3.Row.
    v1.5.0: the aggregation path no longer converts the whole table to dict
    (measured: 14k-row conversion >130ms) and consumes sqlite3.Row directly;
    Row has no .get(), and missing columns raise IndexError.
    """
    if isinstance(r, dict):
        return r.get(k, default)
    try:
        return r[k]
    except (IndexError, KeyError):
        return default


_AGG_KEYS = ("ts", "day", "completion_tokens", "wall_s", "done_tps",
             "stop_reason", "cancelled", "expert_hit_pct", "answering_steady",
             "prompt_tokens", "prefill_tps", "reused", "drafts_acc",
             "drafts_tot", "prompt_src")


def agg_rows(rs):
    """v1.5.2：单遍扫描 + 行数据一次性规范化成 tuple，整数下标取值。

    为什么这么做（实测，14 375 行）：
      · 逐次 `row["col"]` 取值：sqlite3.Row 的字符串下标是**线性扫描** description，
        一次聚合 ~28 万次取值 × 15 列比较 ≈ 100ms，这才是主要成本；
      · 先 `tuple(row)`（C 层，~0.3µs/行）再用整数下标（O(1)）取值，同样的
        聚合降到 ~30ms。
    dict 行同样支持（缺列补 None，语义等同 .get(k, None)），外部脚本不受影响。
    口径与 v1.3.0 逐键一致，由 /tmp/agg_baseline.json 比对验证。

    v1.5.2: single-pass scan + row data normalized to tuples once, fetched by
    integer index.
    Why (measured, 14,375 rows):
      · Repeated `row["col"]` lookups: sqlite3.Row's string indexing does a
        LINEAR SCAN of its description; one aggregation performs ~280k lookups
        × 15-column comparisons ≈ 100ms — this is the real cost;
      · Converting with `tuple(row)` first (C level, ~0.3µs/row) and then
        fetching by integer index (O(1)) drops the same aggregation to ~30ms.
    dict rows are equally supported (missing columns filled with None, semantics
    equal .get(k, None)); external scripts are unaffected.
    Metrics are key-by-key identical to v1.3.0, verified against
    /tmp/agg_baseline.json.
    """
    if rs:
        first = rs[0]
        if isinstance(first, dict):
            keys = list(first.keys())
            data = [tuple(r.get(k) for k in keys) for r in rs]
        else:
            keys = list(first.keys())
            data = [tuple(r) for r in rs]
        pos = {k: i for i, k in enumerate(keys)}
        missing = [k for k in _AGG_KEYS if k not in pos]
        # 部分列缺失：补 None 列，语义等同 .get（missing columns padded with None, like .get）
        if missing:
            for k in missing:
                pos[k] = len(keys)
                keys.append(k)
            data = [r + (None,) * len(missing) for r in data]
    else:
        data = []
        pos = {}

    i_day = pos.get("day")
    i_ct = pos.get("completion_tokens")
    i_stop = pos.get("stop_reason")
    i_tps = pos.get("done_tps")
    i_cancel = pos.get("cancelled")
    i_hit = pos.get("expert_hit_pct")
    i_steady = pos.get("answering_steady")
    i_pt = pos.get("prompt_tokens")
    i_reused = pos.get("reused")
    i_acc = pos.get("drafts_acc")
    i_tot = pos.get("drafts_tot")
    i_ptps = pos.get("prefill_tps")
    i_src = pos.get("prompt_src")

    p_tokens = []
    c_tokens = []
    done_tps = []
    expert = []
    ans = []
    prefill = []
    ttft = []
    n_done = 0
    n_cancelled = 0
    reused_sum = 0
    d_acc = 0
    d_tot = 0
    engine_paired = 0
    legacy_rows = 0
    src_engine = 0
    src_server = 0
    bk = {}
    for bname, _, _ in BUCKETS:
        bk[bname] = {"calls": 0, "prompt_sum": 0, "prompts": [], "tps": [],
                     "expert": [], "prefill": [], "reused": 0}
    bucket_of = _bucket_of

    for row in data:
        src = row[i_src] if i_src is not None else None
        if src == "engine":
            src_engine += 1
        elif src == "server":
            src_server += 1
        if i_day is not None and row[i_day] == LEGACY_DAY:
            legacy_rows += 1

        c_tok = row[i_ct]
        if c_tok is None:
            continue
        n_done += 1
        c_tokens.append(c_tok)
        if row[i_cancel]:
            n_cancelled += 1
        tps = row[i_tps]
        stop_ok = (row[i_stop] == "stop" and bool(tps))
        if stop_ok:
            done_tps.append(tps)
        hit = row[i_hit]
        if hit is not None:
            expert.append(hit)
        steady = row[i_steady]
        if steady:
            ans.append(steady)

        pt = row[i_pt]
        if pt is None:
            continue
        p_tokens.append(pt)
        reused = row[i_reused] or 0
        reused_sum += reused
        acc = row[i_acc]
        if acc is not None:
            d_acc += acc
        tot = row[i_tot]
        if tot is not None:
            d_tot += tot
        if src == "engine":
            engine_paired += 1
        ptps = row[i_ptps]
        if ptps == 0:
            ttft.append(0.0)
        elif ptps:
            ttft.append(pt / ptps)
            if pt >= 3000:
                prefill.append(ptps)
        b = bk.get(bucket_of(pt))
        if b is not None:
            b["calls"] += 1
            b["prompt_sum"] += pt
            b["prompts"].append(pt)
            b["reused"] += reused
            if stop_ok:
                b["tps"].append(tps)
            if hit is not None:
                b["expert"].append(hit)
            if ptps:
                b["prefill"].append(ptps)

    prompt_sum = sum(p_tokens)
    ttft_sorted = sorted(ttft)
    d = {
        "calls_total": n_done,
        "calls_cancelled": n_cancelled,
        "cancel_rate_pct": round(n_cancelled * 100.0 / n_done, 1) if n_done else 0,
        "tokens": {
            "prompt_sum": prompt_sum,
            "prompt_avg": round(statistics.mean(p_tokens)) if p_tokens else 0,
            "prompt_max": max(p_tokens) if p_tokens else 0,
            "completion_sum": sum(c_tokens),
            "completion_avg": round(statistics.mean(c_tokens)) if c_tokens else 0,
            "total": prompt_sum + sum(c_tokens),
        },
        "speed_decode": {
            "done_tps_mean": round(statistics.mean(done_tps), 1) if done_tps else None,
            "done_tps_median": round(statistics.median(done_tps), 1) if done_tps else None,
            "answering_steady_median": round(statistics.median(ans), 1) if ans else None,
            "answering_samples": len(ans),
        },
        "speed_prefill": {
            "mean_tps": round(statistics.mean(prefill), 1) if prefill else None,
            "median_tps": round(statistics.median(prefill), 1) if prefill else None,
            "samples_ge_3k": len(prefill),
        },
        "cache": {
            "prompt_reuse_pct": round(reused_sum * 100.0 / prompt_sum, 1) if prompt_sum else None,
            "expert_hit_mean": round(statistics.mean(expert), 1) if expert else None,
            "expert_hit_median": round(statistics.median(expert), 1) if expert else None,
        },
        "spec_drafts": {
            "accepted": d_acc, "total": d_tot,
            "accept_rate_pct": round(d_acc * 100.0 / d_tot, 1) if d_tot else None,
        },
        "ttft_est": {
            "mean_s": round(statistics.mean(ttft), 1) if ttft else None,
            "median_s": round(statistics.median(ttft), 1) if ttft else None,
            "p90_s": round(ttft_sorted[int(len(ttft) * 0.9)], 1) if ttft else None,
            "samples": len(ttft),
        },
        "prompt_src": {"engine": src_engine, "server": src_server},
        "context_buckets": {},
        "engine_paired": engine_paired,
        "prompt_coverage": f"{len(p_tokens)}/{n_done}",
        "legacy_rows": legacy_rows,
    }
    for bname, _, _ in BUCKETS:
        b = bk[bname]
        if not b["calls"]:
            continue
        d["context_buckets"][bname] = {
            "calls": b["calls"],
            "prompt_avg": round(statistics.mean(b["prompts"])),
            "decode_tps_median": round(statistics.median(b["tps"]), 1) if b["tps"] else None,
            "expert_hit_median": round(statistics.median(b["expert"]), 1) if b["expert"] else None,
            "prefill_median": round(statistics.median(b["prefill"]), 1) if b["prefill"] else None,
            "reuse_pct": round(b["reused"] * 100.0 / b["prompt_sum"], 1) if b["prompt_sum"] else None,
        }
    return d


def _fetch_rows(c, date_from=None, date_to=None, include_legacy=False,
                as_dict=True, ordered=True):
    sql = "SELECT * FROM requests"
    args = []
    wh = []
    if date_from:
        wh.append("day >= ?")
        args.append(date_from)
    if date_to:
        wh.append("day <= ?")
        args.append(date_to)
    if not include_legacy:
        wh.append("day != ?")
        args.append(LEGACY_DAY)
    if wh:
        sql += " WHERE " + " AND ".join(wh)
    if ordered:
        sql += " ORDER BY day, id"
    cur = c.execute(sql, args)
    return [dict(r) for r in cur] if as_dict else list(cur)


def aggregate_daily(db_path=DEFAULT_DB, date_from=None, date_to=None):
    """按日聚合（v1.3.0：按天分组后交给 agg_rows；legacy 行无日期，不参与按日）。
    Per-day aggregation (v1.3.0: grouped by day then handed to agg_rows; legacy
    rows are undated and excluded from daily views)."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    try:
        c = sqlite3.connect(db_path, timeout=30)
        c.row_factory = sqlite3.Row
        rows = _fetch_rows(c, date_from, date_to, include_legacy=False,
                           as_dict=False, ordered=False)
        c.close()
    except sqlite3.Error:
        rows = []

    by_day = {}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)

    days = []
    for day in sorted(by_day):
        d = agg_rows(by_day[day])
        d["date"] = day
        days.append(d)

    return {
        "scope": "daily",
        "days": days,
        "init_at": _init_at(db_path),
        "note": ("按日数据自采集器启用之日起（引擎日志无时间戳，历史调用无法按日回溯，"
                 "未编造日期）。prefill/草稿/复用仅覆盖 engine log 当前会话段。"
                 "按日归属为采集轮询时刻，跨午夜 ±20s 内完成的请求可能归入相邻日。"),
    }


def aggregate_all(db_path=DEFAULT_DB, session_only=False, min_ts=0.0):
    """v1.3.0：全量聚合改走 SQLite（毫秒级），替代 14MB 日志全量重解析。

    - session_only=False：含 legacy 回填行（= 旧 scope=all 的覆盖面）；
    - session_only=True：只取 ts ≥ min_ts 的实时采集行（min_ts 由调用方按
      引擎 uptime 计算 = 当前会话窗口；min_ts=0 即采集器启用以来的全部行）；
    - recent / top 直接 SQL 取，不再遍历全表。

    v1.3.0: full aggregation moved to SQLite (millisecond-level), replacing the
    full re-parse of a 14MB log.
    - session_only=False: includes legacy backfill rows (= old scope=all coverage);
    - session_only=True: only real-time collected rows with ts >= min_ts (the
      caller computes min_ts from engine uptime = current session window;
      min_ts=0 means all rows since the collector was enabled);
    - recent / top fetched directly via SQL, no full-table iteration.
    """
    try:
        c = sqlite3.connect(db_path, timeout=30)
        c.row_factory = sqlite3.Row
        if session_only:
            # ts > 0 排除 legacy（ts=0）；ts >= min_ts 限定当前会话窗口
            # ts > 0 excludes legacy (ts=0); ts >= min_ts limits to the current session window.
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM requests WHERE ts > 0 AND ts >= ? ORDER BY day, id",
                (min_ts,))]
            recent = [dict(r) for r in c.execute(
                "SELECT prompt_tokens,completion_tokens,done_tps,expert_hit_pct,"
                "wall_s,cancelled FROM requests WHERE ts > 0 AND ts >= ? "
                "ORDER BY id DESC LIMIT 12", (min_ts,))]
        else:
            rows = _fetch_rows(c, include_legacy=True,
                               as_dict=False, ordered=False)
            recent = [dict(r) for r in c.execute(
                "SELECT prompt_tokens,completion_tokens,done_tps,expert_hit_pct,"
                "wall_s,cancelled FROM requests WHERE ts > 0 "
                "ORDER BY id DESC LIMIT 12")]
        top = [dict(r) for r in c.execute(
            "SELECT prompt_tokens,completion_tokens,done_tps,prefill_tps,"
            "expert_hit_pct,wall_s,cancelled FROM requests "
            "WHERE prompt_tokens IS NOT NULL "
            "ORDER BY prompt_tokens DESC LIMIT 5")]
        c.close()
    except sqlite3.Error:
        rows, recent, top = [], [], []

    stats = agg_rows(rows)
    stats["scope"] = "session" if session_only else "all"
    stats["source"] = "sqlite"
    stats["recent"] = list(reversed(recent))
    stats["top_requests"] = top
    return stats


def seed_legacy(db_path=DEFAULT_DB, server_log=DEFAULT_SERVER_LOG):
    """v1.3.0：把采集器启用前的 server log 历史一次性回填进库（day='legacy'）。

    回填后统计链完全走 SQLite，日志可安全轮转（轮转只影响未来增量，历史在库）。
    幂等：meta.legacy_seeded 存在即跳过。只回填 server log 视角（engine log
    在 /tmp 已被重启重写，历史明细本就不可得）。

    v1.3.0: one-time backfill of server-log history from before the collector was
    enabled (day='legacy').
    After backfill the statistics chain runs entirely on SQLite, so logs can be
    safely rotated (rotation only affects future increments; history lives in the
    DB). Idempotent: skipped if meta.legacy_seeded exists. Only the server-log
    view is backfilled (the engine log lives in /tmp and is rewritten on restart;
    its historical detail was never available anyway).
    """
    col = DailyCollector(db_path, server_log)
    c = col.conn()
    if col._meta_get("legacy_seeded") is not None:
        return {"ok": True, "skipped": True,
                "seeded_at": col._meta_get("legacy_seeded")}
    reqs, ans_seg = ss.parse_server_log(server_log, session_only=False)
    # 去重边界：采集器启用后每个 done 都已入库（ts>0）。server log 是全量的，
    # 若整段回填会把这段重复计一遍。按已采集行数裁掉日志尾部的对应请求。
    # Dedup boundary: every done line after the collector was enabled is already
    # in the DB (ts>0). The server log is complete, so backfilling it whole would
    # double-count that segment. Trim the matching tail requests by the collected
    # row count.
    n_collected = c.execute(
        "SELECT COUNT(*) FROM requests WHERE ts > 0").fetchone()[0]
    if n_collected:
        reqs = reqs[:-n_collected] if n_collected < len(reqs) else []
    # answering 稳态按「单趟顺序扫描」逐请求对齐（与 collector 语义一致）：
    # 不能直接用 ans_seg[i] —— 无 answering 行的请求会让段索引错位。
    # answering steady values are aligned per request via a single sequential
    # scan (matching collector semantics): ans_seg[i] cannot be used directly —
    # requests without answering lines would shift the segment indices.
    steady = []
    cur_seg = []
    with open(server_log, errors="ignore") as f:
        for line in f:
            m = ss.RE_ANSWERING.search(line)
            if m:
                cur_seg.append(float(m.group(1)))
                continue
            if ss.RE_DONE.search(line):
                steady.append(cur_seg[-1] if cur_seg else None)
                cur_seg = []
    rows = []
    for i, r in enumerate(reqs):
        if r.get("completion_tokens") is None:
            continue
        rows.append({
            "ts": 0.0,
            "day": LEGACY_DAY,
            "completion_tokens": r["completion_tokens"],
            "wall_s": r["wall_s"],
            "done_tps": r["done_tps"],
            "stop_reason": r["stop_reason"],
            "cancelled": 1 if r.get("cancelled") else 0,
            "expert_hit_pct": r.get("expert_hit_pct"),  # 可选字段，缺失为 None / optional field, None when missing
            "answering_steady": steady[i] if i < len(steady) else None,
            "prompt_tokens": r.get("prompt_tokens"),
            "prefill_tps": None,
            "reused": None,
            "drafts_acc": None,
            "drafts_tot": None,
            "prompt_src": r.get("prompt_src"),
        })
    c.executemany(
        "INSERT INTO requests(ts,day,completion_tokens,wall_s,done_tps,"
        "stop_reason,cancelled,expert_hit_pct,answering_steady,prompt_tokens,"
        "prefill_tps,reused,drafts_acc,drafts_tot,prompt_src) "
        "VALUES(:ts,:day,:completion_tokens,:wall_s,:done_tps,:stop_reason,"
        ":cancelled,:expert_hit_pct,:answering_steady,:prompt_tokens,"
        ":prefill_tps,:reused,:drafts_acc,:drafts_tot,:prompt_src)", rows)
    seeded_at = datetime.now().isoformat(timespec="seconds")
    c.execute("INSERT INTO meta(k,v) VALUES('legacy_seeded',?) "
              "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (seeded_at,))
    c.commit()
    return {"ok": True, "seeded": len(rows), "seeded_at": seeded_at}


def _init_at(db_path):
    try:
        c = sqlite3.connect(db_path, timeout=10)
        row = c.execute("SELECT v FROM meta WHERE k='init_at'").fetchone()
        c.close()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def collector_status(db_path=DEFAULT_DB):
    try:
        c = sqlite3.connect(db_path, timeout=10)
        n = c.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        d = c.execute("SELECT MIN(day), MAX(day) FROM requests").fetchone()
        c.close()
        return {"rows": n, "first_day": d[0], "last_day": d[1],
                "init_at": _init_at(db_path)}
    except sqlite3.Error:
        return {"rows": 0, "first_day": None, "last_day": None, "init_at": None}


def storage_status(db_path=DEFAULT_DB, log_dir=None):
    """v1.4.0（⑥）：存储面板数据。

    - sqlite：主库 + WAL 体积（bytes）；
    - logs：log_dir（默认取 server log 所在目录）内 strata/dashboard 相关日志，
      现役文件体积 + 轮转产物（.1/.2/….gz）份数与总体积 → 可直接验证
      logrotate 是否真的在轮转、库是否在长大。

    v1.4.0 (item ⑥): storage panel data.
    - sqlite: size of the main DB + WAL (bytes);
    - logs: strata/dashboard-related logs in log_dir (defaults to the server
      log's directory) — active file sizes + rotated artifacts (.1/.2/….gz)
      count and total size → directly verifies whether logrotate is really
      rotating and whether the DB is growing.
    """
    out = {"sqlite": None, "logs": None}
    try:
        p = Path(db_path)
        st = {"db_bytes": p.stat().st_size if p.exists() else 0}
        for suffix in ("-wal", "-shm"):
            q = Path(str(p) + suffix)
            if q.exists():
                st[suffix.lstrip("-") + "_bytes"] = q.stat().st_size
        out["sqlite"] = st
    except OSError:
        pass
    try:
        ld = Path(log_dir) if log_dir else Path(ss.DEFAULT_SERVER_LOG).parent
        active, rotated = {}, {"count": 0, "bytes": 0}
        if ld.is_dir():
            for f in ld.iterdir():
                if not (f.name.startswith("strata") or f.name.startswith("dashboard")):
                    continue
                try:
                    sz = f.stat().st_size
                except OSError:
                    continue
                if ".gz" in f.name or re.search(r"\.\d+$", f.name):
                    rotated["count"] += 1
                    rotated["bytes"] += sz
                else:
                    active[f.name] = sz
        out["logs"] = {"dir": str(ld), "active": active, "rotated": rotated}
    except OSError:
        pass
    return out


# ---------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(description="Strata 按日用量采集器")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--server-log", default=DEFAULT_SERVER_LOG)
    ap.add_argument("--engine-log", default=DEFAULT_ENGINE_LOG)
    ap.add_argument("--init", action="store_true", help="初始化并把游标置于日志末尾")
    ap.add_argument("--seed-legacy", action="store_true",
                    help="一次性回填启用前的 server log 历史（day='legacy'，幂等）")
    ap.add_argument("--collect-once", action="store_true")
    ap.add_argument("--daily", action="store_true")
    ap.add_argument("--all", action="store_true", help="全量聚合（SQLite，毫秒级）")
    ap.add_argument("--session", action="store_true", help="--all 只取采集器启用后的行")
    ap.add_argument("--loop", action="store_true", help="常驻采集")
    ap.add_argument("--from", dest="date_from")
    ap.add_argument("--to", dest="date_to")
    ap.add_argument("--version", action="version", version=f"strata-daily {__version__}")
    args = ap.parse_args()

    col = DailyCollector(args.db, args.server_log, args.engine_log)
    col.load_state()

    if args.init:
        col.init_cursor_at_end()
        print(json.dumps({"ok": True, "init_at": col._meta_get("init_at"),
                          "server_off": col.server_off, "engine_off": col.engine_off},
                         ensure_ascii=False))
        return

    if args.seed_legacy:
        print(json.dumps(seed_legacy(args.db, args.server_log), ensure_ascii=False))
        return

    if args.all:
        print(json.dumps(aggregate_all(args.db, session_only=args.session),
                         ensure_ascii=False, indent=2))
        return

    if args.daily:
        print(json.dumps(aggregate_daily(args.db, args.date_from, args.date_to),
                         ensure_ascii=False, indent=2))
        return

    if args.collect_once:
        print(json.dumps(col.collect_once(), ensure_ascii=False))
        return

    if args.loop:
        print("collector loop start", flush=True)
        while True:
            try:
                r = col.collect_once()
                if r["new_requests"]:
                    print(json.dumps(r), flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"collect error: {e}", file=sys.stderr, flush=True)
            time.sleep(20)
        return

    ap.print_help()


if __name__ == "__main__":
    main()
