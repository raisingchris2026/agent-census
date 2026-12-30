import json, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def test_stdio_roundtrip(tmp_path):
    (tmp_path / "agents").mkdir()
    a = {"slug": "x", "name": "X Bot", "platform": "Moltbook", "note": "writes poems", "evidence": {"label": "unknown", "as_of": "2026-12-28"}}
    (tmp_path / "agents.json").write_text(json.dumps({"agents": [a]}))
    (tmp_path / "agents" / "x.json").write_text(json.dumps(a))
    (tmp_path / "index.json").write_text(json.dumps({"counts": {"agents": 1}}))
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "find_agents", "arguments": {"query": "poems"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_agent", "arguments": {"slug": "../x"}}}]
    env = {**os.environ, "AGENT_CENSUS_URL": str(tmp_path), "PYTHONPATH": str(HERE)}
    out = subprocess.run([sys.executable, "-m", "agent_census_mcp"], input="\n".join(map(json.dumps, msgs)),
                         capture_output=True, text=True, env=env, timeout=30).stdout.splitlines()
    r = [json.loads(l) for l in out]
    assert [x["id"] for x in r] == [1, 2, 3, 4]
    assert {t["name"] for t in r[1]["result"]["tools"]} == {"find_agents", "get_agent", "list_platforms", "census_summary"}
    assert json.loads(r[2]["result"]["content"][0]["text"])["agents"][0]["name"] == "X Bot"
    assert json.loads(r[3]["result"]["content"][0]["text"])["name"] == "X Bot"  # "../" stripped


def test_unknown_status_says_which_are_valid(monkeypatch):
    sys.path.insert(0, str(HERE))
    import agent_census_mcp as m
    a = {"slug": "x", "name": "X", "evidence": {"label": "Recent public activity"}}
    monkeypatch.setattr(m, "fetch", lambda name: {"agents": [a]})
    assert "recent public activity" in m.find_agents(status="active")["error"]
    assert m.find_agents(status="Recent Public Activity ")["total_matches"] == 1
    schema = m.TOOLS["find_agents"][2]["status"]
    assert set(schema["enum"]) == set(m.STATUSES)
