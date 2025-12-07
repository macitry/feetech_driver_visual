#!/usr/bin/env python
# 文件名: sms_sts/sdk_demo_thread.py
# 功能  : 1. 保留你原来的所有控制流程
#         2. 把实时数据塞进 queue，供 WebSocket 拿走

import sys, os, time, threading
sys.path.append(".")
from scservo_sdk import *

# 线程间通信：主线程里实例化后传进来
data_queue = None          # 会在 start_servo_thread() 里赋值

# -----------------------------------------------------------
# 下面的代码就是你原来的文件，只改了两处：
#   a) print 的信息同时 put 进队列
#   b) 最外层 while 1 前面加了个“线程入口函数”
# -----------------------------------------------------------
def servo_worker():
    # Initialize PortHandler / PacketHandler
    portHandler = PortHandler('/dev/ttyUSB0')
    packetHandler = sms_sts(portHandler)

    if not portHandler.openPort():
        print("Failed to open the port"); return
    if not portHandler.setBaudRate(1_000_000):
        print("Failed to set baudrate"); return

    print("Servo thread started – original control loop running ...")

    while 1:
        # >>> 你的原逻辑：跑到 4095
        packetHandler.WritePosEx(1, 4095, 2500, 200)
        read_until_done(packetHandler, 1)      # 下面封装的函数

        # >>> 你的原逻辑：跑回 0
        packetHandler.WritePosEx(1, 0, 2500, 200)
        read_until_done(packetHandler, 1)

# ---------- 把原来的 read() 稍微改名 + 加队列推送 ----------
def read_until_done(packetHandler, SCS_ID):
    while 1:
        pos, spd, res, err = packetHandler.ReadPosSpeed(1)
        cur, _, _          = packetHandler.ReadCurrent(1)
        moving, _, _       = packetHandler.ReadMoving(1)

        if res == COMM_SUCCESS and err == 0:
            # 同时推给网页
            if data_queue is not None:
                data_queue.put({
                    "t": time.time(),
                    "pos": pos,
                    "spd": spd,
                    "cur": cur
                })
            # 原来的打印也保留
            print(f"[ID:{SCS_ID:03d}] PresPos:{pos}  PresSpd:{spd}  PresCur:{cur}")
        if moving == 0:
            break

# -----------------------------------------------------------
# 供主线程调用的启动接口
# -----------------------------------------------------------
def start_servo_thread(q):
    global data_queue
    data_queue = q
    th = threading.Thread(target=servo_worker, daemon=True)
    th.start()