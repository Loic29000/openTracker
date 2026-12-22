"""Asks the page shown in the WebEngine window what it displays (DevTools protocol)."""
import json, sys, urllib.request
try:
    from websockets.sync.client import connect
    pages = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=5))
    page = next(p for p in pages if p["type"] == "page")
    with connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
        ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression":
            "document.title+' | nav '+document.querySelectorAll('#nav button').length+' | '+document.body.innerText.slice(0,250).replace(/\\n+/g,' / ')"}}))
        while True:
            m = json.loads(ws.recv(timeout=8))
            if m.get("id") == 1:
                print("PAGE", ascii(m["result"]["result"].get("value"))); break
except Exception as e:
    print("PAGE unreachable:", type(e).__name__, e)
