"""Work-in-progress interchange and provider isolation. No external requests."""
import json
import os
import shutil
from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    p = b.new_page(viewport={"width":390,"height":844})
    p.set_default_timeout(15000)
    failures = []
    p.on("pageerror", lambda e: failures.append(str(e)))
    p.goto(os.getenv("WORKBENCH_URL","http://127.0.0.1:3000"))
    expect(p.locator(".results")).to_contain_text("13.74")
    dialog = p.locator("dialog")

    def click(name):
        p.get_by_role("button",name=name,exact=True).click()

    def download(name):
        with p.expect_download() as event:
            click(name)
        return event.value.path().read_text()

    click("Exchange")
    original = download("Download project")
    assert json.loads(original)["format"] == "mechspc.project/1"
    dxf = download("Export DXF")
    assert dxf.count("CIRCLE") == 2
    if os.getenv("CAD_EXPORT"):
        with open(os.environ["CAD_EXPORT"],"w") as out:
            out.write(dxf)
    fmt = dialog.get_by_label("Import format")
    text = dialog.get_by_label("Exchange data")
    fmt.select_option("dxf")
    text.fill(dxf)
    click("Preview import")
    expect(dialog).to_contain_text("Changes · None")
    fmt.select_option("patch")
    text.fill('{"format":"mechspc.patch/1","changes":{"length_mm":10}}')
    click("Preview import")
    expect(dialog).to_contain_text("length_mm")
    expect(p.locator(".results")).to_contain_text("13.74")
    click("Apply to draft")
    expect(p.locator(".results")).to_contain_text("6.87")
    click("Exchange")
    dialog.locator('input[type=file]').set_input_files(
        dict(name="design.json",mimeType="application/json",buffer=original.encode()))
    click("Preview import")
    click("Apply to draft")
    expect(p.locator(".results")).to_contain_text("13.74")
    click("Exchange")
    restored = json.loads(download("Download project"))
    for key,value in json.loads(original)["design"].items():
        if key == "stocks":
            for i, stock in enumerate(value):
                assert all(restored["design"]["stocks"][i][k] == v for k,v in stock.items())
        else:
            assert restored["design"][key] == value
    fmt.select_option("csv")
    p.route("https://materials.example/**", lambda route: route.fulfill(
        headers={"Access-Control-Allow-Origin":"*"},content_type="text/csv",
        body="name,density_g_cm3,source\nTest metal,4,Trial"))
    dialog.get_by_label("Public material URL").fill("https://materials.example/data.csv")
    click("Fetch materials")
    click("Preview import")
    expect(dialog).to_contain_text("Test metal")
    text.fill("broken")
    expect(dialog.get_by_text("Apply to draft")).to_have_count(0)
    click("Preview import")
    expect(dialog.locator("[role=alert]")).to_contain_text("columns")
    dialog.get_by_text("AI assistance · BYOK").click()
    received = []

    response = "Advisory B"

    def mock(route):
        r = route.request
        if r.method == "POST":
            received.append((r.url,r.headers,r.post_data_json))
        route.fulfill(headers={"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"*"},
                      json={"choices":[{"message":{"content":"Advisory A"}}],"content":[{"text":response}]})

    p.route("https://api.openai.com/**",mock)
    p.route("https://api.anthropic.com/**",mock)
    for provider, answer in [("OpenAI","Advisory A"),("Anthropic","Advisory B")]:
        dialog.get_by_role("combobox",name="Provider",exact=True).select_option(provider)
        dialog.get_by_label("Model ID").fill("test-model")
        key = dialog.get_by_label("Provider API key")
        key.fill("dummy-provider-token")
        click("Send to "+provider)
        expect(dialog).to_contain_text(answer)
        expect(key).to_have_value("")
        assert "dummy-provider-token" not in p.evaluate("JSON.stringify(localStorage)")
        assert dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
    assert len(received) == 2
    assert received[0][1]["authorization"] == "Bearer dummy-provider-token"
    assert received[1][1]["x-api-key"] == "dummy-provider-token"
    for _,_,payload in received:
        assert "stocks" not in str(payload) and "dummy-provider-token" not in str(payload)
    assert json.loads(download("Download project")) == restored
    assert received[0][2]["messages"][0]["role"] == "system"
    assert "untrusted" in received[1][2]["system"]
    for kind, name in [("lab","Export lab JSON"),("lab_csv","Export lab CSV")]:
        fmt.select_option(kind)
        text.fill(download(name))
        click("Preview import")
        expect(dialog).to_contain_text("Changes · last_lab_import")
    fmt.select_option("lab")
    calls = []
    auth = None

    def peer(route):
        r = route.request
        headers = {"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"*"}
        if r.method != "POST":
            return route.fulfill(status=405,headers=headers)
        assert r.headers.get("authorization") == auth and "x-api-key" not in r.headers
        req = r.post_data_json
        calls.append(req)
        method = req["method"]
        if method.startswith("notifications/"):
            return route.fulfill(status=202,body="",headers=headers)
        result = {
            "initialize":dict(protocolVersion=req.get("params",{}).get("protocolVersion"),
                              capabilities={"tools":{}},serverInfo=dict(name="lab",version="1")),
            "tools/list":dict(tools=[dict(name=n,inputSchema={"type":"object"},annotations={"readOnlyHint":v})
                                       for n,v in [("measure",True),("write",False)]]),
            "tools/call":dict(content=[dict(type="text",text="density 3000 kg/m3")])
        }[method]
        route.fulfill(headers=headers,json=dict(jsonrpc="2.0",id=req["id"],result=result))

    p.route("https://lab.example/**",peer)
    dialog.get_by_text("External MCP tools",exact=True).click()
    dialog.get_by_label("Streamable HTTP URL").fill("https://lab.example/mcp")
    click("List tools")
    expect(dialog.get_by_label("MCP tool").locator("option")).to_have_text(["measure"])
    click("Call read-only tool")
    click("Replace exchange data with result")
    expect(text).to_have_value("density 3000 kg/m3")
    assert len(received) == 2
    assert calls[-1]["params"]["arguments"] == {}
    click("Disconnect MCP")
    token = dialog.get_by_label("MCP bearer token")
    url = dialog.get_by_label("Streamable HTTP URL")
    url.fill("http://127.0.0.1:1/mcp")
    token.fill("test-mcp-secret")
    click("List tools")
    expect(dialog).to_contain_text("Connection failed")
    expect(token).to_have_value("")
    url.fill("https://lab.example/mcp")
    auth = "Bearer test-mcp-secret"
    token.fill("test-mcp-secret")
    click("List tools")
    click("Call read-only tool")
    expect(token).to_have_value("")
    click("Replace exchange data with result")
    click("Disconnect MCP")
    dialog.get_by_role("combobox", name="Provider", exact=True).select_option("Anthropic")
    dialog.get_by_label("Model ID").fill("test-model")
    dialog.get_by_label("Map lab data").check()
    samples = [dict(quantity="density",value=3000,unit="kg/m3")]
    for bad in (True,False):
        response = json.dumps(dict(samples=samples,changes={"budget_usd":1}) if bad else dict(samples=samples))
        key.fill("dummy-provider-token")
        click("Send to Anthropic")
        click("Preview suggestion")
        if bad:
            expect(dialog).to_contain_text("Expected only a nonempty")
            expect(dialog.get_by_text("Apply to draft")).to_have_count(0)
    expect(dialog).to_contain_text("model · Anthropic test-model")
    assert "test-mcp-secret" not in str(received) + str(calls) + p.evaluate("JSON.stringify(localStorage)")
    assert "density 3000 kg/m3" in received[-1][2]["messages"][0]["content"]
    expect(p.locator(".results")).to_contain_text("13.74")
    click("Apply to draft")
    expect(p.locator(".results")).to_contain_text("15.27")
    assert not failures, failures
    b.close()
    print("Draft, DXF, external catalog and simulated provider checks passed")
