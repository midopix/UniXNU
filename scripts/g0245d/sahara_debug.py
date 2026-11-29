#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
G0245D Sahara 内存读取 (900E)
目标：不用拍照，直接从崩溃现场读内存，捞 panic / trace / hb 快照。
流程: HELLO -> HELLO_RESP(mode=3 MEMORY_DEBUG) -> MEM_DEBUG(table) -> MEM_READ(...)
只读，不写 flash、不复位。
用法:
  python sahara_debug.py table              # 只取内存表
  python sahara_debug.py scan <hexaddr> <MB>  # 扫描区域内 'panic' / 已知 tag
"""
import sys, time, struct, re
import serial, serial.tools.list_ports

HELLO=0x01; HELLO_RESP=0x02; READ_DATA=0x03; END_TX=0x04
DONE=0x05; DONE_RESP=0x06; RESET=0x07; RESET_RESP=0x08
MEM_DEBUG=0x09; MEM_READ=0x0A
NAMES={HELLO:"HELLO",HELLO_RESP:"HELLO_RESP",READ_DATA:"READ_DATA",END_TX:"END_TX",
 DONE:"DONE",DONE_RESP:"DONE_RESP",RESET:"RESET",RESET_RESP:"RESET_RESP",
 MEM_DEBUG:"MEM_DEBUG",MEM_READ:"MEM_READ"}

def find_port():
    for p in serial.tools.list_ports.comports():
        if "900E" in (p.description or "") or p.device=="COM3":
            return p.device
    return None

class Sahara:
    def __init__(self, port, baud=115200):
        self.s = serial.Serial(port, baud, timeout=0.3, write_timeout=2)
        self.s.reset_input_buffer(); time.sleep(0.2)

    def read_pkt(self, ms=1500, want=None):
        end=time.time()+ms/1000.0; buf=bytearray()
        while time.time()<end:
            n=self.s.in_waiting
            if n:
                buf+=self.s.read(n); end=time.time()+0.15
                if len(buf)>=8:
                    cmd,ln=struct.unpack("<II",buf[:8])
                    if len(buf)>=ln:
                        return cmd, ln, bytes(buf[8:ln])
            else:
                time.sleep(0.01)
        return None,0,b""

    def send(self, cmd, body=b"", total_len=None):
        ln=total_len if total_len else 8+len(body)
        pkt=struct.pack("<II",cmd,ln)+body
        if total_len and total_len>len(pkt): pkt+=b"\x00"*(total_len-len(pkt))
        self.s.write(pkt); self.s.flush()

    def hello(self, mode):
        self.s.reset_input_buffer(); time.sleep(0.25)
        cmd,ln,body=self.read_pkt(600)
        if cmd is None:
            self.send(HELLO_RESP, struct.pack("<IIIII",2,1,1024,mode,0), total_len=0x30)
        else:
            print("  got %s len=%d"%(NAMES.get(cmd,hex(cmd)),ln))
            self.send(HELLO_RESP, struct.pack("<IIIII",2,1,1024,mode,0), total_len=0x30)
        return self.read_pkt(2000)

    def close(self):
        try: self.s.close()
        except: pass

def main():
    port=find_port()
    if not port:
        print("NO_PORT (设备不在 900E)"); return 2
    mode = sys.argv[1] if len(sys.argv)>1 else "table"
    print("PORT=%s mode=%s"%(port,mode))
    sa=Sahara(port)
    try:
        cmd,ln,body=sa.hello(3)
        print("[hello mode=3] RX %s len=%d body=%s"%(NAMES.get(cmd,hex(cmd)) if cmd else "NONE", ln, body[:64].hex()))
        if cmd!=MEM_DEBUG:
            print("!! 未进入 MEMORY_DEBUG，设备可能不支持该 mode")
            if cmd==END_TX:
                # 退化为正常收尾，避免把设备卡在半握手
                sa.send(DONE,total_len=8); sa.read_pkt(800)
            return 3
        n=len(body)//16
        regions=[]
        for i in range(n):
            a,l,t,m=struct.unpack("<IIII",body[i*16:i*16+16])
            if a==0 and l==0: continue
            regions.append((a,l,t))
            print("  [%02d] addr=%#010x len=%#010x (%7.1f MB) type=%d"%(i,a,l,l/1048576.0,t))
        if mode=="table": return 0

        # ---- 扫描模式 ----
        addr=int(sys.argv[2],16) if len(sys.argv)>2 else regions[0][0]
        mb=float(sys.argv[3]) if len(sys.argv)>3 else 64
        total=int(mb*1048576); CHUNK=0x10000; off=0
        pats=[b"panic", b"Kernel data abort", b"hb307", b"v329", b"Debugger"]
        print("\n扫描 %#x .. %#x"%(addr, addr+total))
        while off<total:
            req=struct.pack("<II",addr+off,min(CHUNK,total-off))
            sa.send(MEM_READ, req, total_len=0x14)
            c,l,b=sa.read_pkt(3000)
            if c!=MEM_READ:
                print("  READ 失败 @%#x cmd=%s"%(addr+off, NAMES.get(c,hex(c)) if c else "NONE")); break
            data=b[8:]
            for p in pats:
                idx=data.find(p)
                while idx>=0:
                    s=max(0,idx-40); e=min(len(data),idx+120)
                    txt=data[s:e]
                    txt=re.sub(rb"[^\x20-\x7e]+",b" ",txt).decode("ascii","replace").strip()
                    print("  HIT %r @%#x :: %s"%(p.decode(), addr+off+idx, txt[:150]))
                    idx=data.find(p, idx+1)
            off+=len(data)
            if off % (8*1048576) < CHUNK: print("  ... %6.1f MB"%(off/1048576.0))
        print("扫描完成")
        return 0
    finally:
        sa.close()

if __name__=="__main__":
    sys.exit(main())
