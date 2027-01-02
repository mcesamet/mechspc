"""Exercise the opt-in tool over isolated stdio without starting any services."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def verify(path):
    params = StdioServerParameters(command=sys.executable, args=["-I", str(Path(__file__).with_name("bridge.py"))],
        env={"MECHSPC_MCP_GRANT": str(path),
             "MECHSPC_MCP_GRANT_SHA256": hashlib.sha256(path.read_bytes()).hexdigest()})
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
        await client.initialize()
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert tools["instrument_summary"].annotations.readOnlyHint
        assert "search_materials" not in tools
        assert (await client.call_tool("instrument_summary", {"path": "private"})).isError
        result = await client.call_tool("instrument_summary", {})
        assert not result.isError and result.structuredContent == json.loads(path.read_bytes())["summary"]
        path.unlink()
        revoked = await client.call_tool("instrument_summary", {})
        assert revoked.isError and revoked.structuredContent is None
        assert str(path) not in revoked.content[0].text


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "consent.json"
        now = int(time.time())
        summary = dict(format="mechspc.channel-summary/1", origin="simulated", unit="K",
                       accepted=4, sequence_gaps=0, late=0, unknown_utc=0, missing_u=0)
        file.write_bytes(json.dumps(dict(format="mechspc.channel-grant/1", issued_s=now,
                                         expires_s=now+900, summary=summary)).encode())
        asyncio.run(verify(file))
        print("MCP grant, scoped read and revocation passed")
