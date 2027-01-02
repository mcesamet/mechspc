"""Boundary and transport tests with no dependency on user data."""

import asyncio
from math import inf, nan, nextafter

import httpx
import pytest

import bridge as b


def call(name, params):
    return asyncio.run(b.call_tool(name, params))


def error(name, params):
    r = call(name, params)
    assert r.isError and r.structuredContent is None
    return r.content[0].text


def test_instrument_summary_is_scoped_rechecked_and_revocable(monkeypatch, tmp_path):
    import hashlib
    import json
    import instrument_grant as g

    monkeypatch.setattr(g.time, "time", lambda: 1000)
    monkeypatch.setitem(b.TOOLS, "instrument_summary", (b.Record, None, "Summary"))
    path = tmp_path / "approved.json"
    monkeypatch.setenv("MECHSPC_MCP_GRANT", str(path))
    summary = dict(format="mechspc.channel-summary/1", accepted=4, sequence_gaps=0,
                   missing_u=1, unknown_utc=2, late=0, unit="K", origin="simulated")
    grant = dict(format="mechspc.channel-grant/1", issued_s=900, expires_s=1800, summary=summary)

    def approve(raw):
        path.write_bytes(raw)
        monkeypatch.setenv("MECHSPC_MCP_GRANT_SHA256", hashlib.sha256(raw).hexdigest())

    approve(json.dumps(grant).encode())
    assert call("instrument_summary", {}).structuredContent == summary
    assert "Invalid" in error("instrument_summary", {"path": "private"})
    path.write_bytes(b"changed")
    assert "unavailable" in error("instrument_summary", {})
    for patch in [dict(issued_s=1001), dict(expires_s=1000), dict(expires_s=1801),
                  dict(summary=dict(summary, raw="private")), dict(summary=dict(summary, missing_u=5)),
                  dict(summary=dict(summary, unit="secret")), dict(summary=dict(summary, accepted=True)),
                  dict(summary=dict(summary, late=4999))]:
        approve(json.dumps(dict(grant, **patch)).encode())
        assert error("instrument_summary", {}) == "Instrument grant unavailable or expired."
    for raw in [b'{"x":0,"x":1}', b" " * 4097, b"\xff", b"{}"]:
        approve(raw)
        assert "unavailable" in error("instrument_summary", {})
    path.unlink()
    assert "unavailable" in error("instrument_summary", {})
    monkeypatch.setenv("MECHSPC_MCP_GRANT", "relative")
    assert "unavailable" in error("instrument_summary", {})


def test_tools_and_guides(monkeypatch):
    monkeypatch.delenv("MECHSPC_PORT", raising=False)
    assert b.origin() == "http://127.0.0.1:3000/api/"
    for bad in ("0", "65536", "http://example.org"):
        monkeypatch.setenv("MECHSPC_PORT", bad)
        with pytest.raises(ValueError):
            b.origin()
    tools = asyncio.run(b.list_tools())
    assert all(t.inputSchema["additionalProperties"] is False for t in tools)
    for resource in asyncio.run(b.list_resources()):
        assert (
            asyncio.run(b.read_resource(resource.uri))[0].mime_type == resource.mimeType
        )
    with pytest.raises(b.Failure):
        asyncio.run(b.read_resource("file:///tmp/example"))
    assert "Unknown" in error("save_revision", {})
    assert "private" not in error("workbench_health", {"private": 1})
    assert "256 KiB" in error("preview_materials", {"text": "x" * b.MAX_INPUT})
    monkeypatch.setattr(b, "MAX_OUTPUT", 1)
    assert "512 KiB" in error("example_inputs", {"case": "spacer"})


@pytest.mark.parametrize("field", b.Radio.model_fields)
def test_radio_bounds(field):
    payload = b.EXAMPLES["radio"][1]
    limits = b.Radio.model_json_schema()["properties"][field]
    limits = limits["anyOf"][0] if "anyOf" in limits else limits
    lo, hi = limits["minimum"], limits["maximum"]
    for v in (lo, hi):
        b.Radio.model_validate(dict(payload, **{field: v}))
    for v in (nextafter(lo, -inf), nextafter(hi, inf), True, "100", nan, inf, -inf):
        with pytest.raises(ValueError):
            b.Radio.model_validate(dict(payload, **{field: v}))


@pytest.fixture
def backend(monkeypatch):
    real = httpx.AsyncClient
    seen = []
    responses = []

    def handle(req):
        assert req.url.host == "127.0.0.1"
        assert req.url.port == 3388
        assert req.method in {"GET", "POST"}
        seen.append(req)
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def client(**kwargs):
        assert not kwargs["follow_redirects"] and not kwargs["trust_env"]
        return real(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setenv("MECHSPC_PORT", "3388")
    monkeypatch.setattr(b.httpx, "AsyncClient", client)
    return responses, seen


def test_fail_closed(backend):
    replies, seen = backend
    for response, part in [
        (httpx.Response(302, headers={"Location": "https://example.org"}), "302"),
        (httpx.Response(500, text="private"), "500"),
        (httpx.Response(200, text="x" * (b.MAX_OUTPUT + 1)), "too large"),
        (
            httpx.Response(200, headers={"content-encoding": "other"}, text="private"),
            "encoding",
        ),
        (httpx.Response(200, text="private"), "incompatible"),
        (httpx.Response(200, json={}), "incompatible"),
        (httpx.Response(200, json={"ready": False}), "not ready"),
        (httpx.ReadTimeout("private"), "timed out"),
        (httpx.ConnectError("private"), "unavailable"),
    ]:
        replies.append(response)
        message = error("workbench_health", {})
        assert part in message and "private" not in message
    assert len(seen) == 9
    replies.extend(
        [
            httpx.Response(200, json={"ready": True, "engine": "rust"}),
            httpx.Response(200, text="ready"),
        ]
    )
    assert call("workbench_health", {}).structuredContent["radio_ready"]
    assert [r.url.path for r in seen[-2:]] == ["/api/health", "/api/radio/health"]


def test_library_query(backend, monkeypatch):
    monkeypatch.setitem(b.TOOLS, "search_materials", (b.Search, "materials", "Search"))
    replies, seen = backend
    for args in (
        {"q": ""},
        {"q": "x", "limit": 11},
        {"q": "x", "offset": -1},
        {"q": "x", "status": "invalid"},
        {"q": "x", "max_price": -1},
        {"q": "x", "priced": "yes"},
    ):
        error("search_materials", args)
    assert not seen
    replies.append(
        httpx.Response(
            200, json={"items": [{"stock": b.SPACER["stocks"][0]}], "more": False}
        )
    )
    args = {
        "q": "A&B",
        "limit": 1,
        "offset": 2,
        "priced": True,
        "max_price": 12,
        "status": "accepted",
    }
    assert call("search_materials", args).structuredContent["more"] is False
    assert seen[0].method == "GET" and seen[0].url.path == "/api/materials"
    assert dict(seen[0].url.params) == {
        "q": "A&B",
        "limit": "1",
        "offset": "2",
        "priced": "true",
        "max_price": "12.0",
        "status": "accepted",
    }


def test_cases_and_response_integrity(backend):
    replies, _ = backend
    for case, (name, payload) in b.EXAMPLES.items():
        result = call("example_inputs", {"case": case}).structuredContent
        assert result["illustrative"] and result["tool"] == name
        b.TOOLS[name][0].model_validate(result["arguments"])

    def respond(name, args, data, ok=False):
        replies.append(httpx.Response(200, json=data))
        r = call(name, args)
        assert r.isError != ok, r.content
        return r.structuredContent

    respond("glass_catalog", {}, {})
    respond("glass_catalog", {}, [b.SPACER["stocks"][0]], True)
    name, payload = b.EXAMPLES["csv"]
    respond(name, payload, {"items": [], "errors": None})
    respond(name, payload, {"items": [], "errors": ["bad data"]}, True)
    name, payload = b.EXAMPLES["composition"]
    respond(name, payload, [])
    respond(name, payload, b.Specification(**payload).bounds(), True)
    name, payload = b.EXAMPLES["spacer"]
    respond(name, payload, {})
    respond(name, payload, {"result": {"solver": ""}})
    data = {"design": payload, "result": {"solver": "test", "rows": []}}
    respond(name, payload, data)
    from studies import inspect_design, run_study

    design = b.Design(**payload)
    result = inspect_design(design)["result"]
    out = respond(name, payload, {"design": payload, "result": result}, True)
    assert out["result"]["rows"][0]["name"] == "Alloy"
    name, payload = b.EXAMPLES["sweep"]
    data = run_study(b.Sweep(**payload))
    respond(name, payload, data, True)
    data["points"][0]["missing"] = None
    respond(name, payload, data)
    data["points"].pop()
    respond(name, payload, data)
    name, payload = b.EXAMPLES["radio"]
    data = {"solver": "test", "scenario": payload, "curve": [], "budget": {}}
    respond(name, payload, data)
    data["curve"] = [{}] * 61
    data["budget"] = {"margin_db": None}
    respond(name, payload, data)
    data["budget"] = {
        "margin_db": 1,
        "energy_wh": 1,
        "wavelength_m": 1,
        "far_field_m": 1,
        "bandwidth_ok": None,
    }
    respond(name, payload, data)
    data["budget"]["bandwidth_ok"] = True
    respond(name, payload, data, True)


def test_startup_on_closed_pipe(monkeypatch):
    """A host can close stdin during startup. Shut down without opening any listener."""
    import io
    import runpy
    import sys

    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO()))
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO()))
    monkeypatch.setenv("MECHSPC_MCP_LIBRARY", "1")
    monkeypatch.setenv("MECHSPC_MCP_MISSION_ID", "12345678-0000-0000-0000-000000000000")
    monkeypatch.setenv("MECHSPC_MCP_MISSION_TOKEN", "example" * 6)
    monkeypatch.setenv("MECHSPC_PORT", "3000")
    monkeypatch.setenv("MECHSPC_MCP_GRANT", "fixture")
    monkeypatch.setenv("MECHSPC_MCP_GRANT_SHA256", "f"*64)
    launched = runpy.run_path(b.__file__, run_name="__main__")
    assert launched["TOOLS"]["instrument_summary"][1] is None
    assert launched["TOOLS"]["search_materials"][1] == "materials"
    assert launched["TOOLS"]["mission_summary"][1] == "mission-summary"


def test_live_tools(backend):
    replies, seen = backend
    for args in [
        dict(kind="other"),
        dict(kind="chemical", limit=26),
        dict(kind="chemical", offset=-1),
        dict(kind="chemical", q="a" * 101),
    ]:
        error("search_references", args)
    assert not seen
    for kind in ("polymer", "chemical"):
        replies.append(httpx.Response(200, json={"items": [{"kind": kind}]}))
        assert call("search_references", dict(kind="chemical")).isError == (
            kind == "polymer"
        )
    assert seen[-1].method == "GET"
    data = dict(
        checks=[dict(quantity=k, agrees=True) for k in ("mass_g", "volume_mm3")],
        stock="Alloy",
        skipped=["movement_um"],
        status="partial",
    )
    for status, invalid in [("partial", False), ("agree", True)]:
        replies.append(httpx.Response(200, json=dict(data, status=status)))
        assert call("verify_design", b.SPACER).isError == invalid


def test_local_exchange():
    data = dict(base=b.SPACER, format="patch",
                text='{"format":"mechspc.patch/1","changes":{"outer_mm":36}}')
    assert call("preview_exchange", data).structuredContent["changed"] == ["outer_mm"]
    assert "Invalid exchange" in error("preview_exchange", dict(data, text="private"))


def test_mission_preview():
    data = b.json.loads((b.Path(__file__).resolve().parents[2]/"docs/examples/mission.json").read_text())
    assert call("preview_mission", data).structuredContent["link"]["bus_w"] == 6
    assert "Invalid" in error("preview_mission", dict(data, schedule=[]))


def test_summary_scope(monkeypatch,backend):
    replies,seen=backend
    key="12345678-0000-0000-0000-000000000000"
    monkeypatch.setenv("MECHSPC_MCP_MISSION_ID",key)
    monkeypatch.setenv("MECHSPC_MCP_MISSION_TOKEN","example"*6)
    monkeypatch.setitem(b.TOOLS,"mission_summary",(b.Record,"mission-summary","Summary"))
    data=dict(identifier=key,adjusted_margin_db=1,reserve_margin_wh=2,visibility_min=3,issue_count=0)
    assert "Invalid" in error("mission_summary",{"identifier":key})
    assert not seen
    replies.append(httpx.Response(200,json=data))
    assert call("mission_summary",{}).structuredContent==data
    assert seen[0].headers["Authorization"]=="Bearer "+"example"*6
    assert b.json.loads(seen[0].content)=={"identifier":key}
    replies.append(httpx.Response(200,json=dict(data,design="private")))
    assert "private" not in error("mission_summary",{})
    replies.append(httpx.Response(200,json=dict(data,identifier="0"+key[1:])))
    assert "revision" in error("mission_summary",{})
