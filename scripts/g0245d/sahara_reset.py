#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
G0245D Sahara RESET：验证能否软件复位 900E -> 走正常 boot
流程: HELLO_RESP -> (END_TX) -> DONE -> DONE_RESP -> RESET -> RESET_RESP
"""
import sys, time, struct
import serial, serial.tools.list_ports

HELLO=0x01; HELLO_RESP=0x02; READ_DATA=0x03; END_TX=0x04
DONE=0x05; DONE_RESP=0x06; RESET=0x07; RESET_RESP=0x08
MEM_DEBUG=0x09; MEM_READ=0x0A; CMD_READY=0x0B; SWITCH_MODE=0x0C
NAMES={HELLO:"HELLO",HELLO_RESP:"HELLO_RESP",READ_DATA:"READ_DATA",END_TX:"END_TX",
 DONE:"DONE",DONE_RESP:"DONE_RESP",RESET:"RESET",RESET_RESP:"RESET_RESP",
 MEM_DEBUG:"MEM_DEBUG",MEM_READ:"MEM_READ",CMD_READY:"CMD_READY",SWITCH_MODE:"SWITCH_MODE"}

PORT=None
for p in serial.tools.list_ports.comports():
    if "900E" in (p.description or "") or p.device=="COM3":
        PORT=p.device; break
if not PORT: print("NO_PORT"); sys.exit(2)

s=serial.Serial(PORT,115200,timeout=0.3,write_timeout=1)
s.reset_input_buffer(); time.sleep(0.2)

def read_pkt(ms=1500):
    end=time.time()+ms/1000.0; buf=bytearray()
    while time.time()<end:
        n=s.in_waiting
        if n: buf+=s.read(n); end=time.time()+0.2
        else: time.sleep(0.02)
    if len(buf)<8: return None,bytes(buf)
    cmd,ln=struct.unpack("<II",buf[:8])
    return (cmd,ln,bytes(buf[8:max(ln,len(buf))])),bytes(buf)

def send(cmd,body=b"",total_len=None):
    ln=total_len if total_len else 8+len(body)
    pkt=struct.pack("<II",cmd,ln)+body
    if total_len and total_len>len(pkt): pkt+=b"\x00"*(total_len-len(pkt))
    print("  TX %-11s %s"%(NAMES.get(cmd,hex(cmd)),pkt.hex()))
    s.write(pkt); s.flush()

print("PORT=%s"%PORT)

# --- 握手 ---
print("\n[1] HELLO_RESP (mode=2 image_tx)")
send(HELLO_RESP,struct.pack("<IIIII",2,1,1024,2,0),total_len=0x30)
r,_=read_pkt(1200)
if r: print("  RX %-11s body=%s"%(NAMES.get(r[0],hex(r[0])),r[2][:32].hex()))
else: print("  RX (none)")

# --- DONE ---
print("\n[2] DONE")
send(DONE,b"",total_len=8)
r,_=read_pkt(1200)
if r: print("  RX %-11s body=%s"%(NAMES.get(r[0],hex(r[0])),r[2][:32].hex()))
else: print("  RX (none)")

# --- RESET ---
print("\n[3] RESET  <-- 关键")
send(RESET,b"",total_len=8)
r,_=read_pkt(2000)
if r: print("  RX %-11s body=%s"%(NAMES.get(r[0],hex(r[0])),r[2][:32].hex()))
else: print("  RX (none)")

time.sleep(1.0)
s.close()
print("\n串口已关闭，等待 USB 重新枚举 ...")
