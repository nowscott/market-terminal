"""用 Windows DPAPI 加密落盘的 AI API Key。

密文绑定当前 Windows 用户，复制数据库到其他用户或机器后无法解密，需要重新填写 Key。
DPAPI 只能降低备份/数据库文件外泄时的明文暴露，不能防御以同一用户运行且能调用
CryptUnprotectData 的恶意程序。
"""

from __future__ import annotations

import base64
import logging
import os

log = logging.getLogger("market_terminal.secrets")

SECRET_PREFIX = "dpapi:v1:"


class SecretProtectionError(RuntimeError):
    pass


def is_secret_protection_available() -> bool:
    return os.name == "nt"


def is_protected_secret(value: object) -> bool:
    return isinstance(value, str) and value.startswith(SECRET_PREFIX)


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
    _CRYPTPROTECT_UI_FORBIDDEN = 0x01

    def _transform(data: bytes, *, protect: bool) -> bytes:
        buffer = ctypes.create_string_buffer(data, len(data))
        blob_in = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
        blob_out = _DataBlob()
        function = _crypt32.CryptProtectData if protect else _crypt32.CryptUnprotectData
        ok = function(
            ctypes.byref(blob_in), None, None, None, None,
            _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out),
        )
        if not ok:
            raise SecretProtectionError("Windows DPAPI 加密失败" if protect else "Windows DPAPI 解密失败")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(blob_out.pbData)


def protect_secret(plaintext: str) -> str:
    value = str(plaintext or "")
    if not value:
        return ""
    if not is_secret_protection_available():
        return value
    cipher = _transform(value.encode("utf-8"), protect=True)
    return SECRET_PREFIX + base64.b64encode(cipher).decode("ascii")


def unprotect_secret(stored: str) -> str:
    value = str(stored or "")
    if not value:
        return ""
    if not is_protected_secret(value):
        # 兼容升级前已存在的明文值；下次保存或启动迁移会转为密文。
        return value
    if not is_secret_protection_available():
        raise SecretProtectionError("当前系统不支持 Windows DPAPI 解密")
    try:
        cipher = base64.b64decode(value[len(SECRET_PREFIX):].encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError):
        raise SecretProtectionError("已保存的 API Key 密文格式无效") from None
    try:
        return _transform(cipher, protect=False).decode("utf-8")
    except (SecretProtectionError, UnicodeDecodeError):
        raise SecretProtectionError("已保存的 API Key 无法解密") from None
