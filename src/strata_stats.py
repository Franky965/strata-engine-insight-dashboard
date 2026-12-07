#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
strata_stats.py — 解析 Strata 引擎日志，输出模型调用统计 JSON（只读，不修改日志）

__version__: 1.0
__updated__: 2026-12-06
__license__: MIT

修订记录:
  2026-12-06        v1.0    首个公开发布版本：合并 server log 与 engine log，输出
                          调用数、token、速度、缓存命中、上下文分布统计（开发期
                          历史迭代未随首次发布公开）。
  2026-10-23 18:40  v1.0.2  prompt 行格式再兼容：prefill 后新增 "N generated in X ms
                            (Y tok/s)" 段（采集为 gen_tps，单请求纯 decode 口径），
                            drafts 段位移至其后；正则三段全可选化。
  2026-10-23 18:30  v1.0.1  prompt 行格式兼容：新版 "N reused + M read"（无 of 总数），
                            旧版 "N reused + M of T read"；of 段改可选。server log 的
                            reading-the-prompt 进度行补 prompt 总数（跨重启覆盖）。
  2026-10-23 18:00  v1.0.0  初版：合并 server log（done/answering/expert cache hit）
                            与 engine log（prompt/reused/prefill/drafts），
                            输出调用数、token、速度、缓存命中、上下文分布统计。

用法:
  python3 strata_stats.py [--server-log PATH] [--engine-log PATH]
                          [--session] [--format json|md] [--top N]

  --server-log  Strata server 日志（默认值见 DEFAULT_SERVER_LOG，按需配置）
  --engine-log  Strata engine 日志（默认值见 DEFAULT_ENGINE_LOG，按需配置）
  --session     只统计当前引擎会话（engine log 天然是当前会话；server log 按
                最后一个启动标记切分）
  --format      输出格式：json（默认，供上层渲染）或 md（人类摘要）
  --top         Top-N 大请求列表数量（默认 5，0=关闭）

设计说明:
  - server log 与 engine log 是同一批请求的两个视角（server: done/answering；
    engine: prompt/prefill/drafts）。engine log 位于 /tmp，引擎重启即重写，
    因此 engine 条目按尾部对齐与最近的 done 配对。
    - answering 行无法归属到具体请求（无 id），稳态速度按请求间的连续段分组，
      取每段最后一条（该请求的收敛值），再汇总中位数。

----------------------------------------------------------------------
English
----------------------------------------------------------------------

strata_stats.py — Parse Strata engine logs and output model-call statistics JSON
(read-only; never modifies the logs).

__version__: 1.0
__updated__: 2026-12-06
__license__: MIT

Revision history:
  2026-12-06        v1.0    First public release: merges server log and engine log;
                          outputs call counts, tokens, speeds, cache hit rates, and
                          context-bucket distribution statistics (earlier
                          development-stage iterations were not published with the
                          first release).
  2026-10-23 18:40  v1.0.2  Further prompt-line compatibility: a new "N generated in
                          X ms (Y tok/s)" segment appears after prefill (collected
                          as gen_tps, a pure per-request decode metric); the drafts
                          segment moved after it; all three regex segments made
                          optional.
  2026-10-23 18:30  v1.0.1  Prompt-line compatibility: new format "N reused + M read"
                          (no "of" total), old format "N reused + M of T read"; the
                          "of" segment made optional. Server-log reading-the-prompt
                          progress lines now carry the prompt total (overwritten
                          across restarts).
  2026-10-23 18:00  v1.0.0  Initial version: merges server log (done/answering/expert
                          cache hit) with engine log (prompt/reused/prefill/drafts);
                          outputs call counts, tokens, speeds, cache hit rates, and
                          context-bucket distribution statistics.

Usage:
  python3 strata_stats.py [--server-log PATH] [--engine-log PATH]
                          [--session] [--format json|md] [--top N]

  --server-log  Strata server log (default in DEFAULT_SERVER_LOG; configure as needed)
  --engine-log  Strata engine log (default in DEFAULT_ENGINE_LOG; configure as needed)
  --session     Count only the current engine session (the engine log is inherently
                the current session; the server log is split at the last start marker)
  --format      Output format: json (default, for upper-layer rendering) or md
                (human-readable summary)
  --top         Number of entries in the Top-N largest-request list (default 5,
                0 = off)

Design notes:
  - server log and engine log are two views of the same batch of requests (server:
    done/answering; engine: prompt/prefill/drafts). The engine log lives in /tmp and
    is rewritten on engine restart, so engine entries are tail-aligned with the most
    recent done lines.
  - answering lines cannot be attributed to a specific request (no id); steady-state
    speeds are grouped into contiguous segments between requests, the last value of
    each segment (that request's converged value) is taken, and the median is
    computed over them.
"""

import argparse
import json
import re
import statistics
import sys

__version__ = "1.0"

# 日志路径：按实际部署环境配置，以下为占位示例
# Log paths: configure for your deployment; the values below are placeholders.
DEFAULT_SERVER_LOG = "/var/log/strata/server.log"
DEFAULT_ENGINE_LOG = "/var/log/strata/engine.log"

BUCKETS = [
    ("<1K", 0, 1000),
    ("1-10K", 1000, 10000),
    ("10-50K", 10000, 50000),
    (">50K", 50000, float("inf")),
]

RE_DONE = re.compile(
    r"done: (\d+) tokens in ([\d.]+) s \(([\d.]+) tok/s\) \((\w+), cancel=(\w+)\)"
    r"(?:, expert cache ([\d.]+)% hit)?"
)
RE_ANSWERING = re.compile(r"answering: \d+ of max \d+ tokens, ([\d.]+) tok/s, (\d+) s")
RE_PROMPT = re.compile(
    r"prompt (\d+) tokens = (\d+) reused \+ (\d+)(?: of (\d+))? read in (\d+) ms \(([\d.]+) tok/s\)"
    r"(?:, (\d+) generated in (\d+) ms \(([\d.]+) tok/s\))?"
    r"(?:, drafts accepted (\d+) of (\d+))?"
)
RE_SESSION_START = re.compile(r"filling the GPU's expert cache|starting the engine")
# Qwen4: done 行不带 expert cache，engine log 的 decode 行带，供采集时补齐
# Qwen4: done lines carry no expert-cache figure; engine-log decode lines do,
# used to backfill it during collection.
RE_HITRATE = re.compile(r"decode expert cache hit rate: ([\d.]+)%")
RE_READING = re.compile(r"reading the prompt: ([\d,]+) of ([\d,]+) tokens")


def bucket_of(pt):
    for name, lo, hi in BUCKETS:
        if lo <= pt < hi:
            return name
    return BUCKETS[-1][0]


def parse_server_log(path, session_only):
    """返回 (requests, answering_segments)。requests: list[dict]
    Returns (requests, answering_segments). requests: list[dict]"""
    try:
        with open(path, errors="ignore") as f:
            lines = f.readlines()
    except OSError as e:
        print(f"warn: cannot read server log {path}: {e}", file=sys.stderr)
        return [], []

    if session_only:
        for i in range(len(lines) - 1, -1, -1):
            if RE_SESSION_START.search(lines[i]):
                lines = lines[i:]
                break

    requests, ans_seg, cur_seg = [], [], []
    last_prompt_total = None
    for line in lines:
        m = RE_READING.search(line)
        if m:
            last_prompt_total = int(m.group(2).replace(",", ""))
            continue
        m = RE_DONE.search(line)
        if m:
            req = {
                "completion_tokens": int(m.group(1)),
                "wall_s": float(m.group(2)),
                "done_tps": float(m.group(3)),
                "stop_reason": m.group(4),
                "cancelled": m.group(5) == "True",
                "expert_hit_pct": float(m.group(6)) if m.group(6) is not None else None,
            }
            if last_prompt_total is not None:
                req["prompt_tokens"] = last_prompt_total
                req["prompt_src"] = "server"
                last_prompt_total = None
            requests.append(req)
            if cur_seg:
                ans_seg.append(cur_seg)
                cur_seg = []
            continue
        m = RE_ANSWERING.search(line)
        if m:
            cur_seg.append(float(m.group(1)))
    if cur_seg:
        ans_seg.append(cur_seg)
    return requests, ans_seg


def parse_engine_log(path):
    """engine log: prompt 行（/tmp，天然当前会话）
    engine log: prompt lines (lives in /tmp, inherently the current session)."""
    try:
        with open(path, errors="ignore") as f:
            lines = f.readlines()
    except OSError as e:
        print(f"warn: cannot read engine log {path}: {e}", file=sys.stderr)
        return []
    out = []
    for line in lines:
        m = RE_PROMPT.search(line)
        if m:
            out.append({
                "prompt_tokens": int(m.group(1)),
                "reused": int(m.group(2)),
                "read": int(m.group(3)),
                "prefill_ms": int(m.group(5)),
                "prefill_tps": float(m.group(6)),
                "gen_tps": float(m.group(9)) if m.group(9) else None,
                "drafts_acc": int(m.group(10)) if m.group(10) else None,
                "drafts_tot": int(m.group(11)) if m.group(11) else None,
            })
    return out


def merge(requests, engine):
    """engine 按尾部对齐与 requests 配对（engine 覆盖时间范围通常更短）。
    engine 数据优先（含 reused/prefill/drafts），server 来源只补 prompt 总数。

    Engine entries are tail-aligned with requests (the engine log usually covers a
    shorter time range). Engine data wins (carries reused/prefill/drafts); the
    server source only fills in the prompt total."""
    if not engine:
        return requests
    n = min(len(requests), len(engine))
    for i in range(n):
        r = requests[len(requests) - n + i]
        r.update(engine[len(engine) - n + i])
        r["prompt_src"] = "engine"
    return requests


def agg(reqs, ans_seg):
    done = [r for r in reqs if r.get("completion_tokens") is not None]
    if not done:
        return {"calls_total": 0}

    with_prompt = [r for r in done if r.get("prompt_tokens") is not None]
    cancelled = [r for r in done if r["cancelled"]]
    p_tokens = [r["prompt_tokens"] for r in with_prompt]
    c_tokens = [r["completion_tokens"] for r in done]
    done_tps = [r["done_tps"] for r in done if r["stop_reason"] == "stop"]
    expert_hits = [r["expert_hit_pct"] for r in done if r["expert_hit_pct"] is not None]
    ans_conv = [seg[-1] for seg in ans_seg if seg]

    reused_sum = sum(r.get("reused", 0) for r in with_prompt)
    engine_paired = sum(1 for r in with_prompt if r.get("prompt_src") == "engine")
    prompt_sum = sum(p_tokens)
    prefill = [r for r in with_prompt
               if r["prompt_tokens"] >= 3000 and r.get("prefill_tps")]
    d_acc = sum(r["drafts_acc"] for r in with_prompt if r.get("drafts_acc") is not None)
    d_tot = sum(r["drafts_tot"] for r in with_prompt if r.get("drafts_tot") is not None)
    gen_tps = [r["gen_tps"] for r in with_prompt if r.get("gen_tps")]

    out = {
        "calls_total": len(done),
        "calls_cancelled": len(cancelled),
        "cancel_rate_pct": round(len(cancelled) * 100.0 / len(done), 1),
        "tokens": {
            "prompt_sum": prompt_sum,
            "prompt_avg": round(statistics.mean(p_tokens)) if p_tokens else 0,
            "prompt_max": max(p_tokens) if p_tokens else 0,
            "completion_sum": sum(c_tokens),
            "completion_avg": round(statistics.mean(c_tokens)),
            "total": prompt_sum + sum(c_tokens),
        },
        "speed_decode": {
            "done_tps_mean": round(statistics.mean(done_tps), 1) if done_tps else None,
            "done_tps_median": round(statistics.median(done_tps), 1) if done_tps else None,
            "gen_tps_median": round(statistics.median(gen_tps), 1) if gen_tps else None,
            "answering_steady_median": round(statistics.median(ans_conv), 1) if ans_conv else None,
            "answering_samples": len(ans_conv),
        },
        "speed_prefill": {
            "mean_tps": round(statistics.mean(
                [r["prefill_tps"] for r in prefill])) if prefill else None,
            "median_tps": round(statistics.median(
                [r["prefill_tps"] for r in prefill])) if prefill else None,
            "samples_ge_3k": len(prefill),
        },
        "cache": {
            "prompt_reuse_pct": round(reused_sum * 100.0 / prompt_sum, 1) if prompt_sum else None,
            "expert_hit_mean": round(statistics.mean(expert_hits), 1) if expert_hits else None,
            "expert_hit_median": round(statistics.median(expert_hits), 1) if expert_hits else None,
        },
        "spec_drafts": {
            "accepted": d_acc, "total": d_tot,
            "accept_rate_pct": round(d_acc * 100.0 / d_tot, 1) if d_tot else None,
        },
        "context_buckets": {},
        "engine_paired": engine_paired,
        "prompt_coverage": f"{len(with_prompt)}/{len(done)}",
    }
    for name, _, _ in BUCKETS:
        br = [r for r in with_prompt if bucket_of(r["prompt_tokens"]) == name]
        if not br:
            continue
        bd = [r["done_tps"] for r in br if r["stop_reason"] == "stop"]
        br_reused = sum(r.get("reused", 0) for r in br)
        br_prompt = sum(r["prompt_tokens"] for r in br)
        out["context_buckets"][name] = {
            "calls": len(br),
            "prompt_avg": round(statistics.mean([r["prompt_tokens"] for r in br])),
            "decode_tps_median": round(statistics.median(bd), 1) if bd else None,
            "expert_hit_median": round(statistics.median([r["expert_hit_pct"] for r in br if r["expert_hit_pct"] is not None]), 1)
                              if [r for r in br if r["expert_hit_pct"] is not None] else None,
            "prefill_median": round(statistics.median([r["prefill_tps"] for r in br if r.get("prefill_tps")]), 1)
                              if [r for r in br if r.get("prefill_tps")] else None,
            "reuse_pct": round(br_reused * 100.0 / br_prompt, 1) if br_prompt else None,
        }
    return out


def top_requests(reqs, n):
    if n <= 0:
        return []
    cand = [r for r in reqs if r.get("prompt_tokens")]
    cand.sort(key=lambda r: r["prompt_tokens"], reverse=True)
    return [{
        "prompt_tokens": r["prompt_tokens"],
        "completion_tokens": r["completion_tokens"],
        "done_tps": r["done_tps"],
        "prefill_tps": r.get("prefill_tps"),
        "expert_hit_pct": r["expert_hit_pct"],
        "wall_s": r["wall_s"],
        "cancelled": r["cancelled"],
    } for r in cand[:n]]


def render_md(s, top):
    L = []
    L.append(f"# Strata 调用统计（共 {s['calls_total']} 次请求）\n")
    if s["calls_total"] == 0:
        return "\n".join(L)
    t, sd, sp, ca, dr = (s["tokens"], s["speed_decode"], s["speed_prefill"],
                         s["cache"], s["spec_drafts"])
    L.append(f"- token：prompt 共 {t['prompt_sum']:,}（均 {t['prompt_avg']:,}，"
             f"峰值 {t['prompt_max']:,}）｜completion 共 {t['completion_sum']:,}"
             f"（均 {t['completion_avg']:,}）｜合计 {t['total']:,}")
    L.append(f"- decode：done 均 {sd['done_tps_mean']} / 中位 {sd['done_tps_median']} tok/s"
             f"｜answering 稳态中位 {sd['answering_steady_median']} tok/s"
             f"（{sd['answering_samples']} 样本）")
    L.append(f"- prefill（>3K，{sp['samples_ge_3k']} 样本）：均 {sp['mean_tps']} / "
             f"中位 {sp['median_tps']} tok/s")
    L.append(f"- 缓存：prompt 复用 {ca['prompt_reuse_pct']}%"
             f"（engine 明细覆盖 {s['engine_paired']} 次，prompt 总数覆盖 {s['prompt_coverage']}）"
             )
    if dr["total"]:
        L.append(f"- 草稿接受：{dr['accepted']}/{dr['total']} = {dr['accept_rate_pct']}%")
    L.append(f"- 取消率：{s['cancel_rate_pct']}%（{s['calls_cancelled']}/{s['calls_total']}）")
    L.append("\n## 上下文分档\n")
    L.append("| 档位 | 调用 | prompt 均 | decode 中位 | expert 命中 | prompt 复用 |")
    L.append("|---|---|---|---|---|---|")
    for name, b in s["context_buckets"].items():
        reuse = f"{b['reuse_pct']}%" if b["reuse_pct"] is not None else "-"
        L.append(f"| {name} | {b['calls']} | {b['prompt_avg']:,} | {b['decode_tps_median']} "
                 f"| {b['expert_hit_median']}% | {reuse} |")
    if top:
        L.append("\n## 最大请求 Top\n")
        L.append("| prompt | completion | decode | prefill | 墙钟 |")
        L.append("|---|---|---|---|---|---|")
        for r in top:
            L.append(f"| {r['prompt_tokens']:,} | {r['completion_tokens']} | "
                     f"{r['done_tps']} | {r.get('prefill_tps') or '-'} | "
                     f"{r['wall_s']}s |")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Strata 调用统计")
    ap.add_argument("--server-log", default=DEFAULT_SERVER_LOG)
    ap.add_argument("--engine-log", default=DEFAULT_ENGINE_LOG)
    ap.add_argument("--session", action="store_true", help="只统计当前引擎会话")
    ap.add_argument("--format", choices=["json", "md"], default="json")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--version", action="version", version=f"strata-stats {__version__}")
    args = ap.parse_args()

    reqs, ans_seg = parse_server_log(args.server_log, args.session)
    engine = parse_engine_log(args.engine_log)
    reqs = merge(reqs, engine)
    stats = agg(reqs, ans_seg)
    stats["scope"] = "session" if args.session else "all"
    stats["top_requests"] = top_requests(reqs, args.top)

    if args.format == "md":
        print(render_md(stats, stats["top_requests"]))
    else:
        print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
