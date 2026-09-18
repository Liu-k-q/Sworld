"""生成 Sworld 一键启动：run_game.bat（CRLF） + 快捷方式 .lnk

遵循本机已踩过的三条坑：
1. 批处理必须 CRLF —— CMD 对 LF-only 的 bat 会静默不执行。用 newline='\\r\\n' 写。
2. 快捷方式 Target 直指 godot.exe，不指 bat —— 没有黑窗闪过。
3. 参数只写 --path .，靠 WorkingDirectory 定位项目 —— 中文路径完全不进命令行。
4. 环境里 PowerShell 禁用 COM，所以走 Python + ctypes 直接调 COM。
"""
import ctypes
import os
import struct

PROJ = r"F:\AIproject\myproject\game\Sworld"
GODOT_GUI = r"F:\Programs\Godot\godot.exe"
GODOT_CONSOLE = r"F:\Programs\Godot\godot_console.exe"

BAT = os.path.join(PROJ, "run_game.bat")
LNK = os.path.join(PROJ, "Sworld 启动.lnk")

BAT_BODY = f"""@echo off
rem Sworld one-click launcher (dev build, keeps console open to show errors)
rem %~dp0 means the project directory is never hardcoded.
setlocal
cd /d "%~dp0"

set "GODOT={GODOT_CONSOLE}"
if not exist "%GODOT%" (
    echo [ERROR] Godot not found: %GODOT%
    echo         Edit this file and fix the GODOT variable.
    pause
    exit /b 1
)

echo Launching Sworld ...
echo   engine : %GODOT%
echo   project: %~dp0
echo.

"%GODOT%" --path "%~dp0"
set "RC=%ERRORLEVEL%"

echo.
echo Sworld exited with code %RC%
if not "%RC%"=="0" echo Check the error output above.
pause
exit /b %RC%
"""


def guid(text: str) -> ctypes.Array:
    """把 '00021401-0000-0000-C000-000000000046' 打包成 GUID 内存块"""
    a, b, c, d, e = text.split("-")
    return ctypes.c_buffer(
        struct.pack("<IHH8s", int(a, 16), int(b, 16), int(c, 16), bytes.fromhex(d + e))
    )


class Com:
    CLSID_ShellLink = guid("00021401-0000-0000-C000-000000000046")
    IID_IShellLinkW = guid("000214F9-0000-0000-C000-000000000046")
    IID_IPersistFile = guid("0000010B-0000-0000-C000-000000000046")

    def __init__(self):
        self.ole32 = ctypes.windll.ole32
        self.ole32.CoInitialize(None)

    def create(self, clsid, iid):
        ptr = ctypes.c_void_p()
        hr = self.ole32.CoCreateInstance(
            ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(ptr))
        if hr != 0:
            raise OSError("CoCreateInstance hr=0x%08X" % (hr & 0xFFFFFFFF))
        return ptr

    @staticmethod
    def vcall(ptr, slot, argtypes, *args):
        """按 vtable 槽位调用。slot 0 = QueryInterface, 1 = AddRef, 2 = Release。
        argtypes 必须显式给出 —— 统一 cast 成 c_void_p 会在 DWORD 参数上炸。"""
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        addr = vtbl[slot]
        proto = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)
        return proto(addr)(ptr, *args)

    @staticmethod
    def w(ptr, slot, text):
        """只有一个 LPCOLESTR 参数的 Set*
        槽位：7 SetDescription / 9 SetWorkingDirectory / 11 SetArguments / 20 SetPath"""
        return Com.vcall(ptr, slot, [ctypes.c_wchar_p], text)

    def close(self):
        self.ole32.CoUninitialize()


def write_bat():
    with open(BAT, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(BAT_BODY)
    raw = open(BAT, "rb").read()
    crlf = raw.count(b"\r\n")
    bare_lf = raw.count(b"\n") - crlf
    ok = crlf > 0 and bare_lf == 0
    print("bat :", BAT)
    print("      CRLF=%d bareLF=%d -> %s" % (crlf, bare_lf, "OK" if ok else "FAIL"))
    return ok


def make_lnk():
    com = Com()
    try:
        link = com.create(Com.CLSID_ShellLink, Com.IID_IShellLinkW)
        # vtable: 0 QueryInterface / 1 AddRef / 2 Release / 3 GetPath ... 7 SetDescription
        #         9 SetWorkingDirectory / 11 SetArguments / 17 SetIconLocation / 20 SetPath
        com.w(link, 20, GODOT_GUI)                                  # SetPath
        com.w(link, 11, "--path .")                                 # SetArguments
        com.w(link, 9, PROJ)                                        # SetWorkingDirectory
        com.w(link, 7, "Sworld - 45度俯视 3D 生存建造")              # SetDescription
        Com.vcall(link, 17, [ctypes.c_wchar_p, ctypes.c_int],        # SetIconLocation
                  GODOT_GUI, 0)

        persist = ctypes.c_void_p()
        Com.vcall(link, 0, [ctypes.c_void_p, ctypes.c_void_p],       # QueryInterface
                  ctypes.byref(Com.IID_IPersistFile), ctypes.byref(persist))
        if not persist.value:
            print("lnk : FAIL 取不到 IPersistFile")
            return False
        # IPersistFile vtable: 0 QI / 1 AddRef / 2 Release / 3 GetClassID
        #                     4 IsDirty / 5 Load / 6 Save(LPCOLESTR, DWORD)
        Com.vcall(persist, 6, [ctypes.c_wchar_p, ctypes.c_uint32], LNK, 1)
    finally:
        com.close()

    ok = os.path.exists(LNK)
    print("lnk :", LNK, "->", "OK" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    a = write_bat()
    b = make_lnk()
    raise SystemExit(0 if (a and b) else 1)
