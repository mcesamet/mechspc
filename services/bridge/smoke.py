"""Real MCP client against a running stack. Never writes to the workbench."""

import asyncio
import json
import math
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError


async def verify(library=False):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", str(Path(__file__).with_name("bridge.py"))],
        env={
            "MECHSPC_PORT": os.getenv("MECHSPC_PORT", "3000"),
            "MECHSPC_MCP_LIBRARY": "1" if library else "0",
            "HTTP_PROXY": "http://127.0.0.1:1",
        },
    )
    async with (
        stdio_client(params) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        assert (await session.initialize()).serverInfo.name == "mechspc"
        tools = (await session.list_tools()).tools
        assert all(
            t.annotations.readOnlyHint and not t.annotations.destructiveHint
            for t in tools
        )
        names = {t.name for t in tools}
        assert len(names) == 12 + library and ("search_materials" in names) == library

        async def call(name, args):
            r = await session.call_tool(name, args)
            assert not r.isError, r.content
            assert json.loads(r.content[0].text) == r.structuredContent
            return r.structuredContent

        if library:
            items = await call(
                "search_materials", {"q": "mechspc-integration-test-9d1a", "limit": 1}
            )
            assert len(items["items"]) <= 1
            return
        resources = (await session.list_resources()).resources
        assert len(resources) == 7
        expected = json.loads((Path(__file__).resolve().parents[1] / "api/equations.json").read_bytes())
        registers = []
        for resource in resources:
            guide = await session.read_resource(resource.uri)
            if resource.mimeType == "application/json":
                assert str(resource.uri) == "mechspc://guides/equations"
                registers.append(json.loads(guide.contents[0].text))
                continue
            assert guide.contents[0].text.startswith("#")
        # Check the full, independently validated register, including each
        # equation's units, applicability and proof links. A count misses stale copies.
        assert registers == [expected]
        try:
            await session.read_resource("mechspc://guides/unknown")
        except McpError:
            pass
        else:
            raise AssertionError("Unknown resource was accepted")
        for name, args in [
            ("search_materials", {"q": "secret"}),
            ("save_material", {}),
            ("workbench_health", {"url": "https://example.org"}),
            ("radio_budget", {"frequency_mhz": -1}),
        ]:
            assert (await session.call_tool(name, args)).isError
        health = await call("workbench_health", {})
        assert (
            health["radio_ready"] and health["ready"] and not health["library_enabled"]
        )
        assert health["engine"] == "rust"
        refs = await call("search_references", {"kind": "polymer", "q": "PEEK"})
        assert refs["items"][0]["formula"] == "C19H12O3"
        results = {}
        for case in ("spacer", "sweep", "composition", "csv", "radio"):
            sample = await call("example_inputs", {"case": case})
            results[case] = await call(sample["tool"], sample["arguments"])
        audit = await call("verify_design", results["spacer"]["design"])
        assert audit["status"] == "partial" and audit["checks"][2]["exact"] == "92/5"
        a, b, c = results["spacer"]["result"]["rows"]
        assert math.isclose(a["mass_g"], 13.74132627, abs_tol=1e-7)
        assert a["movement_um"] == 18.4 and a["cost_usd"] == 36 and not a["missing"]
        assert b["exceeded"] == ["Drift"] and c["exceeded"] == ["Mass"]
        assert [p["exceeded"] for p in results["sweep"]["points"]] == [
            [],
            [],
            ["Drift"],
        ]
        assert results["composition"]["bounds"][-1] == {
            "name": "Al",
            "low": 98,
            "high": 99,
        }
        assert (
            results["csv"]["items"][0]["density_g_cm3"] == 2.7
            and not results["csv"]["errors"]
        )
        assert results["radio"]["equation_register"]["revision"] == expected["revision"]
        assert results["spacer"]["result"]["equation_register"]["revision"] == expected["revision"]
        budget = results["radio"]["budget"]
        assert math.isclose(budget["energy_wh"], 0.8) and budget["doppler_hz"] < 0
        mission = json.loads((Path(__file__).resolve().parents[2]/"docs/examples/mission.json").read_bytes())
        study = await call("preview_mission", mission)
        for k in ("bus_w", "margin_db", "field_v_m", "screen_m"):
            assert math.isclose(study["link"][k], budget[k], rel_tol=1e-11)
        stocks = (await call("glass_catalog", {}))["stocks"]
        catalog = json.loads((Path(__file__).resolve().parents[1] / "api/glasses.json").read_bytes())
        assert len(stocks) == len(catalog) == 12
        assert [(s["name"], s["source"]) for s in stocks] == [(s["name"], s["source"]) for s in catalog]
        design = results["spacer"]["design"]
        reading = dict(quantity="density", value=2700, unit="kg/m3", source="Example",
                       revision="R1", license="Internal", method="Gauge", conditions="20 C", uncertainty=2)
        doc = dict(format="mechspc.evidence/1", stock=design["stocks"][0]["name"],
                   readings=[reading, dict(reading,revision="R2",value=2800)])
        result = await call("preview_exchange",dict(base=design,format="evidence",text=json.dumps(doc)))
        item = (await call("inspect_design",result["design"]))["result"]["rows"][0]
        assert "Review density sources" in item["missing"] and item["source_comparison"][0]["flags"]
        link = dict(kind="polymer", key="PEEK", formula=refs["items"][0]["formula"])
        resin = dict(design, humidity_pct=50, stocks=[dict(design["stocks"][0], identity=link)])
        evidence = dict(family="PEEK", grade="Test", basis="measurement", reference="Trial", method="DSC",
                        conditions="Test", lower_c=0, upper_c=100, min_rh_pct=0, max_rh_pct=60,
                        tg_c=63, tg_uncertainty_k=3)
        doc = dict(format="mechspc.polymer/1",stock=resin["stocks"][0]["name"],evidence=evidence)
        proposal = await call("preview_exchange", dict(base=resin,format="polymer",text=json.dumps(doc)))
        polymer = (await call("inspect_design", proposal["design"]))["result"]["rows"][0]
        assert polymer["identity_report"]["tg_margin_k"] == 0 and polymer["missing"]
        pack = dict(bar_length_mm=100, bar_outer_mm=32, bar_inner_mm=0, trim_mm=4,
                    kerf_mm=1, minimum_packs=3, shipping_usd=5, setup_usd=6, machining_usd=2)
        batch = dict(design, quantity=7, stocks=[dict(design["stocks"][0], pack=pack)])
        order = (await call("inspect_design", batch))["result"]["rows"][0]
        assert order["cost_usd"] == 85 and order["procurement"]["cut_loss_mm"] == 15
        preview = await call("preview_exchange", dict(base=design, format="patch",
            text=json.dumps({"format":"mechspc.patch/1","changes":{"length_mm":7}})))
        assert preview["changed"] == ["length_mm"]
        design.update(
            stocks=[next(s for s in stocks if s["name"] == "N-BK7")],
            shape="window",
            inner_mm=0,
            length_mm=2,
            camera=dict(f_number=4,tolerance_mm=.01,
                        additional=[dict(glass="N-BK7",thickness_mm=2,tolerance_mm=.02)]),
        )
        row = (await call("inspect_design", design))["result"]["rows"][0]
        assert math.isclose(row["stack"]["spread_um"], 2*row["optical"]["spread_um"])
        assert (
            row["missing"] == ["Cost"] and round(row["optical"]["spread_um"], 2) == 6.99
        )


if __name__ == "__main__":
    asyncio.run(verify())
    if "--test-library" in sys.argv:
        asyncio.run(verify(True))
    print(
        "MCP stdio, guides, read-only policy, engineering cases and solver responses passed."
    )
