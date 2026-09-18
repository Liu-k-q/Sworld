import json
import os
import subprocess
import sys
import threading
import time

LOG = r"F:\AIproject\myproject\game\Sworld\.workbuddy\tools\probe_log.txt"
UVX = r"C:\Users\L\.local\bin\uvx.exe"

logf = open(LOG, "w", encoding="utf-8", buffering=1)


def w(*a):
    s = " ".join(str(x) for x in a)
    logf.write(s + "\n")
    logf.flush()


cmd = [UVX, "mcp-for-blender"]
w("CMD:", " ".join(cmd))
t0 = time.time()

proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, encoding="utf-8",
                        errors="replace", bufsize=1)


def drain(name, stream):
    for line in stream:
        w("[%s %5.1fs] %s" % (name, time.time() - t0, line.rstrip()))


threading.Thread(target=drain, args=("ERR", proc.stderr), daemon=True).start()
threading.Thread(target=drain, args=("OUT", proc.stdout), daemon=True).start()

time.sleep(2)
w("--- sending initialize ---")
proc.stdin.write(json.dumps({
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2024-11-05", "capabilities": {},
               "clientInfo": {"name": "probe", "version": "1.0"}},
}) + "\n")
proc.stdin.flush()

time.sleep(5)
w("--- sending tools/list ---")
proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n")
proc.stdin.flush()

time.sleep(8)
w("--- killing ---")
try:
    proc.kill()
except Exception:
    pass
w("DONE elapsed %.1fs" % (time.time() - t0))
logf.close()
print("log written to", LOG)
