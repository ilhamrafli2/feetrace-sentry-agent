#!/usr/bin/env python3
"""FeeTrace: marketplace fee reconciliation agent with Sentry Agent Tracing.

Local deterministic planner (no paid model). If SENTRY_DSN is set and
sentry-sdk is installed, emits gen_ai spans to Sentry; always mirrors spans
to traces.jsonl so judges can inspect the exact span tree offline.
"""
import json, os, time, uuid
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).parent
CATALOG = json.loads((HERE / "catalog.json").read_text())

_SENTRY = None
_SENTRY_TRIED = False

def _sentry():
    global _SENTRY, _SENTRY_TRIED
    if _SENTRY_TRIED:
        return _SENTRY
    _SENTRY_TRIED = True
    dsn = os.environ.get("SENTRY_DSN", "")
    if dsn:
        try:
            import sentry_sdk
            sentry_sdk.init(dsn=dsn, traces_sample_rate=1.0)
            _SENTRY = sentry_sdk
        except Exception as e:  # never fake a Sentry send
            print(f"sentry disabled: {type(e).__name__}")
    return _SENTRY

class Tracer:
    def __init__(self, run_id):
        self.run_id, self.spans = run_id, []
        self.sentry = _sentry()
    def span(self, name, op, attrs, fn):
        t0 = time.perf_counter(); status = "ok"; out = None
        ctx = None
        if self.sentry:
            # SDK signatures differ across versions: some reject
            # attributes=, others reject op= (Sentry issue 7916890426).
            # Try each known form, then name-only; tracing must never
            # crash the reconciliation itself.
            for kwargs in (
                {"name": name, "attributes": {"op": op, "sentry.op": op,
                                              "gen_ai.operation.name": op, **attrs}},
                {"op": op, "name": name},
                {"name": name},
            ):
                try:
                    ctx = self.sentry.start_span(**kwargs)
                    break
                except TypeError:
                    ctx = None
            if ctx is not None:
                try:
                    ctx.__enter__()
                except Exception:
                    ctx = None
            for k, v in attrs.items():
                if hasattr(ctx, "set_attribute"):
                    ctx.set_attribute(k, v)
                elif hasattr(ctx, "set_data"):
                    ctx.set_data(k, v)
        try:
            out = fn(); return out
        except Exception as e:
            status = f"error:{type(e).__name__}"; raise
        finally:
            ms = round((time.perf_counter() - t0) * 1000, 3)
            self.spans.append({"run_id": self.run_id, "name": name, "op": op,
                               "ms": ms, "status": status, "attrs": attrs})
            if ctx:
                try:
                    if hasattr(ctx, "set_status"):
                        ctx.set_status("ok" if status == "ok" else "internal_error")
                    ctx.__exit__(None, None, None)
                except Exception:
                    pass  # a tracing failure must not mask the result

def est_tokens(text): return max(1, round(len(text) / 4))

def tool_lookup(platform, version):
    rows = [r for r in CATALOG if r["platform"] == platform]
    if version == "v1":  # bug: stale first row wins, error swallowed upstream
        return rows[0]
    return max(rows, key=lambda r: r["effective_from"])

def run_case(case, version):
    tr = Tracer(uuid.uuid4().hex[:12])
    def agent():
        # model call 1: planner (deterministic local planner, labeled as such)
        prompt = json.dumps(case) + (json.dumps(CATALOG) if version == "v1"
                                     else "catalog:cached-summary")
        plan = tr.span("chat planner", "gen_ai.chat",
                       {"gen_ai.request.model": "local-deterministic-planner",
                        "gen_ai.usage.input_tokens": est_tokens(prompt),
                        "gen_ai.usage.output_tokens": 24},
                       lambda: {"tool": "lookup_fee", "platform": case["platform"]})
        fee = tr.span("execute_tool lookup_fee", "gen_ai.execute_tool",
                      {"gen_ai.tool.name": "lookup_fee"},
                      lambda: tool_lookup(plan["platform"], version))
        if version == "v1":  # redundant re-lookup + float math
            tr.span("execute_tool lookup_fee", "gen_ai.execute_tool",
                    {"gen_ai.tool.name": "lookup_fee"},
                    lambda: tool_lookup(plan["platform"], version))
            net = round(case["gross"] * (1 - fee["rate"]) - fee["fixed"], 2)
        else:
            net = float((Decimal(str(case["gross"])) *
                         (1 - Decimal(str(fee["rate"]))) -
                         Decimal(str(fee["fixed"]))).quantize(
                             Decimal("0.01"), rounding=ROUND_HALF_UP))
        tr.span("chat answer", "gen_ai.chat",
                {"gen_ai.request.model": "local-deterministic-planner",
                 "gen_ai.usage.input_tokens": 80,
                 "gen_ai.usage.output_tokens": 32},
                lambda: net)
        return net
    t0 = time.perf_counter()
    net = tr.span("invoke_agent feetrace", "gen_ai.invoke_agent",
                  {"gen_ai.agent.name": "feetrace", "version": version}, agent)
    return {"case": case["id"], "version": version, "net": net,
            "expected": case["expected"], "correct": net == case["expected"],
            "ms": round((time.perf_counter() - t0) * 1000, 3),
            "spans": tr.spans,
            "input_tokens_est": sum(s["attrs"].get("gen_ai.usage.input_tokens", 0)
                                    for s in tr.spans)}

if __name__ == "__main__":
    cases = json.loads((HERE / "cases.json").read_text())
    results = [run_case(c, v) for v in ("v1", "v2") for c in cases]
    sdk = _sentry()
    if sdk:
        sdk.flush(timeout=10)
    (HERE / "results.json").write_text(json.dumps(results, indent=2))
    with open(HERE / "traces.jsonl", "w") as f:
        for r in results:
            for s in r["spans"]:
                f.write(json.dumps(s) + "\n")
    for v in ("v1", "v2"):
        rs = [r for r in results if r["version"] == v]
        print(v, f"correct {sum(r['correct'] for r in rs)}/{len(rs)}",
              f"input_tokens_est {sum(r['input_tokens_est'] for r in rs)}",
              f"spans {sum(len(r['spans']) for r in rs)}",
              f"total_ms {round(sum(r['ms'] for r in rs),1)}")
