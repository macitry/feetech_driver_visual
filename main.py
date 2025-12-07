#!/usr/bin/env python
import sys
import asyncio
import json
from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse
import uvicorn

sys.path.append(".")
from scservo_sdk import *

app = FastAPI()
websockets = set()

# -------------------- 舵机初始化 --------------------
portHandler = PortHandler('/dev/ttyUSB1')
packetHandler = sms_sts(portHandler)

if not portHandler.openPort():
    print("Failed to open port")
    exit()

if not portHandler.setBaudRate(1000000):
    print("Failed to set baudrate")
    exit()

print("Servo Ready!")

# -------------------- 状态 --------------------
auto_move = False   # 自动摇摆开关
auto_speed = 2500   # 自动摇摆速度

# -------------------- WebSocket --------------------
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    websockets.add(websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            data = json.loads(msg)
            
            # 控制舵机位置/速度
            if data.get("type") == "control":
                pos = int(data.get("pos", 0))
                speed = int(data.get("speed", 2500))
                packetHandler.WritePosEx(1, pos, speed, 200)

            # 控制自动摇摆开关
            elif data.get("type") == "auto_move":
                global auto_move
                auto_move = bool(data.get("value", False))

            # 设置自动摇摆速度
            elif data.get("type") == "auto_speed":
                global auto_speed
                auto_speed = int(data.get("value", 2500))

    except:
        websockets.remove(websocket)

# -------------------- 广播数据 --------------------
async def broadcast(data):
    dead = []
    for ws in websockets:
        try:
            await ws.send_text(json.dumps(data))
        except:
            dead.append(ws)
    for ws in dead:
        websockets.remove(ws)

# -------------------- 舵机读取函数 --------------------
def read_servo(SCS_ID):
    pos, speed, comm_result, err = packetHandler.ReadPosSpeed(SCS_ID)
    cur, _, _ = packetHandler.ReadCurrent(SCS_ID)
    moving, _, _ = packetHandler.ReadMoving(SCS_ID)
    return pos, speed, cur, moving

# -------------------- 自动摇摆循环 --------------------
async def auto_move_loop():
    global auto_move, auto_speed
    while True:
        if auto_move:
            # 向 4095 移动
            packetHandler.WritePosEx(1, 4095, auto_speed, 200)
            while True:
                pos, spd, cur, moving = read_servo(1)
                await broadcast({"pos": pos, "speed": spd, "current": cur})
                if moving == 0 or not auto_move:
                    break
                await asyncio.sleep(0.02)

            # 向 0 移动
            packetHandler.WritePosEx(1, 0, auto_speed, 200)
            while True:
                pos, spd, cur, moving = read_servo(1)
                await broadcast({"pos": pos, "speed": spd, "current": cur})
                if moving == 0 or not auto_move:
                    break
                await asyncio.sleep(0.02)
        else:
            await asyncio.sleep(0.1)

# -------------------- 实时读取 --------------------
async def read_loop():
    while True:
        pos, spd, cur, _ = read_servo(1)
        await broadcast({"pos": pos, "speed": spd, "current": cur})
        await asyncio.sleep(0.05)

# -------------------- 启动后台任务 --------------------
@app.on_event("startup")
async def startup_event():
    asyncio.create_task(read_loop())
    asyncio.create_task(auto_move_loop())

# -------------------- 读取前端 HTML --------------------
@app.get("/")
async def get():
    with open("static/index.html") as f:
        return HTMLResponse(f.read())

# -------------------- 启动 --------------------
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
