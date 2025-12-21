#!/usr/bin/env python
import sys
import asyncio
import json
from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse
import uvicorn
import time

sys.path.append(".")
from scservo_sdk import *




# -------------------- 串口 / 舵机驱动 --------------------
portHandler = PortHandler('/dev/ttyUSB0')
servo_driver = hls(portHandler)   # ← 舵机型号只在这里体现

if not portHandler.openPort():
    print("Failed to open port")
    exit()

if not portHandler.setBaudRate(1000000):
    print("Failed to set baudrate")
    exit()

print("Servo system ready")

def scan_servo_ids(driver, id_min=1, id_max=20):
    found = []
    print("[Scan] Scanning servo IDs...")

    for sid in range(id_min, id_max + 1):
        model, comm_result, error = driver.ping(sid)
        if comm_result == COMM_SUCCESS and error == 0:
            print(f"[Scan] ID {sid} found, model={model}")
            found.append(sid)
        else:
            pass  # 不打印失败，避免刷屏

    print(f"[Scan] Online servos: {found}")
    return found

# -------------------- 舵机配置 --------------------
servo_ids = scan_servo_ids(servo_driver, 1, 20)

if not servo_ids:
    print("No servos found, exiting.")
    exit()

servo_auto = {
    sid: {
        "enabled": False,
        "velocity": 2500
    } for sid in servo_ids
}
app = FastAPI()
websockets = set()
# -------------------- WebSocket --------------------
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    websockets.add(websocket)
    # ← 新增：告知前端哪些舵机在线
    await websocket.send_text(json.dumps({
        "type": "online_ids",
        "ids": servo_ids
    }))
    try:
        while True:
            msg = await websocket.receive_text()
            data = json.loads(msg)

            servo_id = int(data.get("servo_id", servo_ids[0]))

            # 手动控制
            if data.get("type") == "control":
                pos = int(data.get("pos", 0))
                speed = int(data.get("speed", 2500))
                servo_driver.WritePosEx(
                    servo_id, pos, speed, 200, 500
                )

            # 自动运动开关
            elif data.get("type") == "auto_enable":
                servo_auto[servo_id]["enabled"] = bool(data.get("value", False))

            # 自动速度
            elif data.get("type") == "auto_velocity":
                servo_auto[servo_id]["velocity"] = int(data.get("value", 2500))

    except:
        websockets.discard(websocket)

# -------------------- 广播 --------------------
async def broadcast(data):
    for ws in list(websockets):
        try:
            await ws.send_text(json.dumps(data))
        except:
            websockets.discard(ws)

# -------------------- 读取舵机 --------------------
def read_servo_state(servo_id):
    pos, speed, _, _ = servo_driver.ReadPosSpeed(servo_id)
    cur, _, _ = servo_driver.ReadCurrent(servo_id)
    moving, _, _ = servo_driver.ReadMoving(servo_id)
    return pos, speed, cur, moving

# -------------------- 自动运动任务 --------------------
async def auto_motion_task(servo_id):
    while True:
        cfg = servo_auto[servo_id]
        if cfg["enabled"]:
            servo_driver.WritePosEx(
                servo_id, 4095, cfg["velocity"], 200, 500
            )
            while cfg["enabled"]:
                pos, spd, cur, moving = read_servo_state(servo_id)
                await broadcast({
                    "servo_id": servo_id,
                    "pos": pos,
                    "speed": spd,
                    "current": cur
                })
                if moving == 0:
                    break
                await asyncio.sleep(0.02)

            servo_driver.WritePosEx(
                servo_id, 0, cfg["velocity"], 200, 500
            )
            while cfg["enabled"]:
                pos, spd, cur, moving = read_servo_state(servo_id)
                await broadcast({
                    "servo_id": servo_id,
                    "pos": pos,
                    "speed": spd,
                    "current": cur
                })
                if moving == 0:
                    break
                await asyncio.sleep(0.02)
        else:
            await asyncio.sleep(0.1)

# -------------------- 实时读取任务 --------------------
async def monitor_task():
    last_time = time.time()
    read_count = 0

    while True:
        for sid in servo_ids:
            pos, spd, cur, _ = read_servo_state(sid)
            await broadcast({
                "servo_id": sid,
                "pos": pos,
                "speed": spd,
                "current": cur
            })
            read_count += 1   # ← 统计一次读取

        now = time.time()
        if now - last_time >= 1.0:
            hz = read_count / (now - last_time)
            print(f"[Monitor] Servo read rate: {hz:.1f} Hz")
            read_count = 0
            last_time = now

        await asyncio.sleep(0.05)

# -------------------- 启动 --------------------
@app.on_event("startup")
async def startup():
    asyncio.create_task(monitor_task())
    for sid in servo_ids:
        asyncio.create_task(auto_motion_task(sid))

@app.get("/")
async def get():
    with open("static/index.html") as f:
        return HTMLResponse(f.read())

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
