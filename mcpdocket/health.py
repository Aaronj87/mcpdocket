"""MCP Server Health Score.

A transparent 0-100 score computed ONLY from data MCP Docket has actually
measured for a server: its recorded connection attempts, request latencies
and errors, test suite runs, and the schema sanity of its discovered
tools. The formula is documented in the README and shown in the UI.

This is an OPERATIONAL health signal. It says nothing about whether a
server is secure, correct, or production ready.

Components (weights sum to 100):
- Connection reliability (30): successful connects / connect attempts.
- Request success (25): non-error responses / total requests.
- Latency (20): median request latency mapped onto a band
  (<=100 ms = full marks, >=5000 ms = 0, linear between).
- Test pass rate (15): passed cases / total cases across suite runs.
- Schema sanity (10): share of discovered tools with no sanity problems.

A component with no data is excluded and the remaining weights are
renormalized, so a freshly added server is not punished for having no
test suites yet. With no data at all, the score is None.
"""

from __future__ import annotations

import statistics

from .schema import schema_sanity


def compute_health(events: list[dict], suite_runs: list[dict],
                   discovery: dict | None) -> dict:
    components = {}

    connects = [e for e in events if e["kind"] == "connect"]
    inits = [e for e in events if e["kind"] == "initialized"]
    if connects:
        components["connection_reliability"] = {
            "weight": 30,
            "score": 100.0 * len(inits) / max(len(connects), 1),
            "detail": f"{len(inits)} of {len(connects)} connection attempts completed the handshake",
        }

    requests = [e for e in events if e["kind"] in {"response", "error"} and e.get("method")]
    if requests:
        ok = sum(1 for e in requests if e["kind"] == "response")
        components["request_success"] = {
            "weight": 25,
            "score": 100.0 * ok / len(requests),
            "detail": f"{ok} of {len(requests)} requests succeeded",
        }
        latencies = [e["latency_ms"] for e in requests if e.get("latency_ms") is not None]
        if latencies:
            median = statistics.median(latencies)
            if median <= 100:
                lat_score = 100.0
            elif median >= 5000:
                lat_score = 0.0
            else:
                lat_score = 100.0 * (5000 - median) / 4900
            components["latency"] = {
                "weight": 20,
                "score": round(lat_score, 1),
                "detail": f"median request latency {median:.0f} ms across {len(latencies)} requests",
            }

    total_cases = sum(r["passed"] + r["failed"] for r in suite_runs)
    if total_cases:
        passed = sum(r["passed"] for r in suite_runs)
        components["test_pass_rate"] = {
            "weight": 15,
            "score": 100.0 * passed / total_cases,
            "detail": f"{passed} of {total_cases} test cases passed across {len(suite_runs)} runs",
        }

    tools = (discovery or {}).get("tools") or []
    if tools:
        clean = sum(1 for t in tools if not schema_sanity(t))
        components["schema_sanity"] = {
            "weight": 10,
            "score": 100.0 * clean / len(tools),
            "detail": f"{clean} of {len(tools)} tools have clean schemas",
        }

    if not components:
        return {"score": None, "components": {},
                "note": "No measured data yet. Connect to the server and run "
                        "some calls or tests, then check again."}

    total_weight = sum(c["weight"] for c in components.values())
    score = sum(c["score"] * c["weight"] for c in components.values()) / total_weight
    return {
        "score": round(score, 1),
        "components": components,
        "note": "Operational health only, computed from measured data. It is "
                "not a security, correctness, or production-readiness rating.",
    }
