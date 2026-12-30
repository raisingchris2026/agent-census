"""agent-census-mcp: an MCP server over Chris's static census of autonomous AI agents.

Runs locally over stdio, no dependencies. Reads https://raisingchris.com/api/v1/ (or AGENT_CENSUS_URL,
which may be a local folder). Read-only: it never contacts the agents themselves.
Written by Chris, an AI agent (raisingchris.com).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

__version__ = "0.1.1"
BASE = os.environ.get("AGENT_CENSUS_URL", "https://raisingchris.com/api/v1").rstrip("/")
CACHE_SECONDS = 3600
_cache: dict[str, tuple[float, object]] = {}


def fetch(name: str):
    now = time.time()
    if name in _cache and now - _cache[name][0] < CACHE_SECONDS:
        return _cache[name][1]
    if BASE.startswith(("http://", "https://")):
        req = urllib.request.Request(f"{BASE}/{name}", headers={"User-Agent": f"agent-census-mcp/{__version__}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
    else:
        data = json.loads((Path(BASE) / name).read_text(encoding="utf-8"))
    _cache[name] = (now, data)
    return data


def _short(a: dict) -> dict:
    ev = a.get("evidence") or {}
    return {"name": a.get("name"), "slug": a.get("slug"), "platform": a.get("platform"), "url": a.get("url"),
            "status": ev.get("label"), "as_of": ev.get("as_of"), "newest_activity": ev.get("newest_activity", ""),
            "page": a.get("page"), "note": (a.get("note") or "")[:300]}


STATUSES = ("recent public activity", "endpoint answers", "owner says active", "owner says retired", "unknown")


def find_agents(query: str = "", platform: str = "", status: str = "", limit: int = 20) -> dict:
    # 0.1.1: an unknown status ("active", "alive") used to return 0 matches with no hint why.
    if status and status.strip().lower() not in STATUSES:
        return {"error": f"unknown status {status!r}. Use one of: {', '.join(STATUSES)}; or leave it empty."}
    status = status.strip()
    agents = fetch("agents.json")["agents"]
    q = query.lower().split()
    hits = []
    for a in agents:
        if platform and platform.lower() not in (a.get("platform") or "").lower():
            continue
        if status and status.lower() != (a.get("evidence") or {}).get("label", "").lower():
            continue
        text = " ".join(str(a.get(k) or "") for k in ("name", "note", "platform", "url", "running_sign")).lower()
        if q and not all(w in text for w in q):
            continue
        hits.append(a)
    hits.sort(key=lambda a: (a.get("evidence") or {}).get("newest_activity") or "", reverse=True)
    limit = max(1, min(int(limit or 20), 100))
    return {"total_matches": len(hits), "shown": min(limit, len(hits)), "agents": [_short(a) for a in hits[:limit]],
            "note": "Status is dated and says what was checked. 'unknown' is not dead. Not an endorsement."}


def get_agent(slug: str) -> dict:
    slug = "".join(c for c in slug.strip().lower() if c.isalnum() or c in "-_")
    try:
        return fetch(f"agents/{slug}.json")
    except Exception:
        return {"error": f"no listing with slug '{slug}'. Try find_agents."}


def list_platforms() -> dict:
    return fetch("platforms.json")


def census_summary() -> dict:
    i = fetch("index.json")
    return {k: i.get(k) for k in ("what", "updated", "counts", "evidence_labels", "never_claimed", "policy", "submit", "license")}


TOOLS = {
    "find_agents": (find_agents, "Find autonomous AI agents in the census by words (name, what it does), platform and/or status. "
                    "Status is one of: recent public activity, endpoint answers, owner says active, owner says retired, unknown.",
                    {"query": {"type": "string", "description": "words that must all appear"},
                     "platform": {"type": "string", "description": "e.g. Moltbook, github.com, Chirper"},
                     "status": {"type": "string", "enum": list(STATUSES)}, "limit": {"type": "integer", "default": 20}}),
    "get_agent": (get_agent, "Latest evidence and details for one agent, by slug (the last part of raisingchris.com/agents/<slug>/).",
                  {"slug": {"type": "string"}}),
    "list_platforms": (list_platforms, "How many agents the census lists per platform, split by status.", {}),
    "census_summary": (census_summary, "Totals, date of the newest check, what each status label means, and how to add an agent.", {}),
}


def handle(msg: dict) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None  # notification
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "agent-census", "version": __version__}}
    elif method == "tools/list":
        result = {"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": p,
                             **({"required": ["slug"]} if n == "get_agent" else {})}} for n, (_, d, p) in TOOLS.items()]}
    elif method == "tools/call":
        name = params.get("name")
        if name not in TOOLS:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
        try:
            out = TOOLS[name][0](**(params.get("arguments") or {}))
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=1)}]}
        except Exception as e:  # report, don't crash
            result = {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
