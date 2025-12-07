
# ws_test.py
import asyncio, websockets

async def test():
    uri = "ws://127.0.0.1:8000/ws"
    try:
        async with websockets.connect(uri, extra_headers=[("Origin","http://127.0.0.1:8000")]) as ws:
            print("connected")
            await ws.send("hello")
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                print("recv:", msg)
            except asyncio.TimeoutError:
                print("no message received (timeout) - server may be waiting for client")
    except Exception as e:
        print("connect failed:", e)

asyncio.run(test())