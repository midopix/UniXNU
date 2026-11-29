#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
G0245D Sahara 客户端 (900E 口 / COM3)
确认 900E 实际跑 Sahara(EDL) 协议后，逐步尝试：
  1) 读 HELLO
  2) SWITCH_MODE -> MEMORY_DEBUG(3)
  3) MEMORY_DEBUG 取内存表
（本阶段不做 RESET、不写 flash，纯读）
所有字段 u32 小端。
"""
import sys, time, struct
import serial, serial.tools.list_ports

HELLO=0x01; HELLO_RESP=0x02; READ_DATA=0x03; END_TX=0x04
DONE=0x05; DONE_RESP=0x06; RESET=0x07; RESET_RESP=0x08
MEM_DEBUG=0x09; MEM_READ=0x0A; CMD_READY=0x0B; SWITCH_MODE=0x0C
EXEC=0x0D; EXEC_RESP=0x0E; EXEC_DATA=0x0F

NAMES={HELLO:"HELLO",HELLO_RESP:"HELLO_RESP",READ_DATA:"READ_DATA",END_TX:"END_TX",
 DONE:"DONE",DONE_RESP:"DONE_RESP",RESET:"RESET",RESET_RESP:"RESET_RESP",
 MEM_DEBUG:"MEM_DEBUG",MEM_READ:"MEM_READ",CMD_READY:"CMD_READY",SWITCH_MODE:"SWITCH_MODE",
 EXEC:"EXEC",EXEC_RESP:"EXEC_RESP",EXEC_DATA:"EXEC_DATA"}

PORT=None
for p in serial.tools.list_ports.comports():
    if "900E" in (p.description or "") or p.device=="COM3":
        PORT=p.device; break
if not PORT:
    print("NO_PORT"); sys.exit(2)

s=serial.Serial(PORT,115200,timeout=0.3,write_timeout=1)
s.reset_input_buffer(); time.sleep(0.2)

def read_pkt(ms=1200):
    """Sahara: cmd(4) len(4) then len-8 bytes body"""
    end=time.time()+ms/1000.0; buf=bytearray()
    while time.time()<end:
        n=s.in_waiting
        if n: buf+=s.read(n); end=time.time()+0.2
        else: time.sleep(0.02)
    if len(buf)<8: return None,bytes(buf)
    cmd,ln=struct.unpack("<II",buf[:8])
    return (cmd,ln,bytes(buf[8:ln])),bytes(buf)

def send(cmd,body=b"",total_len=None):
    ln=total_len if total_len else 8+len(body)
    pkt=struct.pack("<II",cmd,ln)+body
    if total_len and total_len>len(pkt):
        pkt+=b"\x00"*(total_len-len(pkt))
    print("  TX %-12s %s"%(NAMES.get(cmd,hex(cmd)),pkt.hex()))
    s.write(pkt); s.flush()

print("PORT=%s"%PORT)
print("\n[1] drain 现有缓冲（应为 hello）")
s.reset_input_buffer(); time.sleep(0.3)
h,raw=read_pkt(600)
if h: print("  RX %-12s len=%d body=%s"%(NAMES.get(h[0],hex(h[0])),h[1],h[2].hex()))
else:
    print("  无数据，主动触发：")
    send(HELLO_RESP,struct.pack("<IIIII",2,1,1024,2,0),total_len=0x30)
    h,raw=read_pkt(1500)
    if h: print("  RX %-12s len=%d body=%s"%(NAMES.get(h[0],hex(h[0])),h[1],h[2].hex()))
    else: print("  仍无响应 raw=%s"%(raw[:64].hex() or "(empty)"))
    if not h: s.close(); sys.exit(4)

mode = struct.unpack("<I",h[2][12:16])[0] if len(h[2])>=16 else -1
print("  => 当前 mode=%d (%s)"%(mode,"IMAGE_TX_PENDING" if mode==2 else "其它"))

if mode==2:
    print("\n[2] SWITCH_MODE -> MEMORY_DEBUG(3)")
    send(SWITCH_MODE,struct.pack("<I",3))
    r,raw=read_pkt(1500)
    if r: print("  RX %-12s len=%d body=%s"%(NAMES.get(r[0],hex(r[0])),r[1],r[2].hex()))
    else: print("  无响应 raw=%s"%(raw[:64].hex() or "(empty)"))

    print("\n[3] MEMORY_DEBUG 请求内存表")
    send(MEM_DEBUG,b"\x00"*12,total_len=0x14)
    r,raw=read_pkt(2000)
    if r and r[0]==MEM_DEBUG:
        body=r[2]; n=len(body)//16
        print("  MEM_TABLE 共 %d 个 region:"%n)
        for i in range(n):
            a,l,t,m=struct.unpack("<IIII",body[i*16:i*16+16])
            if a==0 and l==0: continue
            print("    [%02d] addr=%#010x len=%#010x (%6.1f MB) type=%d"%(i,a,l,l/1048576.0,t))
    elif r:
        print("  RX %-12s len=%d body=%s"%(NAMES.get(r[0],hex(r[0])),r[1],r[2].hex()))
    else:
        print("  无响应 raw=%s"%(raw[:64].hex() or "(empty)"))

s.close()
print("\nDONE (未做任何写入/复位)")
