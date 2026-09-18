"""加载 .lnk 并用 IShellLink 读回属性，做权威校验（不信二进制字符串搜索）"""
import ctypes
import os
import struct

LNK = r"F:\AIproject\myproject\game\Sworld\Sworld 启动.lnk"
EXPECT_PATH = r"F:\Programs\Godot\godot.exe"
EXPECT_ARGS = "--path ."
EXPECT_WORKDIR = r"F:\AIproject\myproject\game\Sworld"


def guid(text):
    a, b, c, d, e = text.split("-")
    return ctypes.c_buffer(struct.pack("<IHH8s", int(a, 16), int(b, 16), int(c, 16),
                                       bytes.fromhex(d + e)))


CLSID_ShellLink = guid("00021401-0000-0000-C000-000000000046")
IID_IShellLinkW = guid("000214F9-0000-0000-C000-000000000046")
IID_IPersistFile = guid("0000010B-0000-0000-C000-000000000046")

ole32 = ctypes.windll.ole32
ole32.CoInitialize(None)


def vcall(ptr, slot, argtypes, *args):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)
    return proto(vtbl[slot])(ptr, *args)


link = ctypes.c_void_p()
hr = ole32.CoCreateInstance(ctypes.byref(CLSID_ShellLink), None, 1,
                            ctypes.byref(IID_IShellLinkW), ctypes.byref(link))
print("CoCreateInstance hr =", hr)

persist = ctypes.c_void_p()
vcall(link, 0, [ctypes.c_void_p, ctypes.c_void_p],
      ctypes.byref(IID_IPersistFile), ctypes.byref(persist))
# IPersistFile::Load(LPCOLESTR, DWORD) = slot 5
hr = vcall(persist, 5, [ctypes.c_wchar_p, ctypes.c_uint32], LNK, 0)
print("IPersistFile::Load hr =", hr)

buf = ctypes.create_unicode_buffer(1024)

# IShellLinkW vtable:
# 0 QI / 1 AddRef / 2 Release / 3 GetPath / 4 GetIDList / 5 SetIDList / 6 GetDescription
# 7 SetDescription / 8 GetWorkingDirectory / 9 SetWorkingDirectory
# 10 GetArguments / 11 SetArguments / 12 GetHotkey / 13 SetHotkey
# 14 GetShowCmd / 15 SetShowCmd / 16 GetIconLocation / 17 SetIconLocation

buf.value = ""
vcall(link, 3, [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32],
      ctypes.byref(buf), 1024, None, 0)                                  # GetPath
path = buf.value

buf.value = ""
vcall(link, 6, [ctypes.c_void_p, ctypes.c_int], ctypes.byref(buf), 1024)  # GetDescription
desc = buf.value

buf.value = ""
vcall(link, 8, [ctypes.c_void_p, ctypes.c_int], ctypes.byref(buf), 1024)  # GetWorkingDirectory
workdir = buf.value

buf.value = ""
vcall(link, 10, [ctypes.c_void_p, ctypes.c_int], ctypes.byref(buf), 1024)  # GetArguments
args = buf.value

print()
print("Path        :", path)
print("Arguments   :", args)
print("WorkingDir  :", workdir)
print("Description :", desc)
print()

results = [
    ("Path 指向 godot.exe", path.lower() == EXPECT_PATH.lower()),
    ("Arguments = '--path .'", args == EXPECT_ARGS),
    ("WorkingDirectory 正确", workdir.lower() == EXPECT_WORKDIR.lower()),
    ("Description 非空", bool(desc)),
]
ok = True
for label, passed in results:
    print("  [%s] %s" % ("PASS" if passed else "FAIL", label))
    ok = ok and passed

ole32.CoUninitialize()
print()
print("结论:", "快捷方式验证通过" if ok else "快捷方式有问题")
raise SystemExit(0 if ok else 1)
