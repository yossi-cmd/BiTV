from __future__ import annotations

import ctypes
import ctypes.util
import os


def enable_native_ige() -> bool:
    """Use the packaged OpenSSL AES-IGE implementation when Telethon did not find one.

    Chaquopy ships libcrypto, but Telethon's loader looks for a system ``ssl``
    library and otherwise falls back to pure-Python AES, which makes Telegram
    downloads much slower.
    """
    from telethon.crypto import libssl

    if libssl.encrypt_ige and libssl.decrypt_ige:
        return True

    library = _load_libcrypto()
    if library is None:
        return False
    for symbol in ("AES_ige_encrypt", "AES_set_encrypt_key", "AES_set_decrypt_key"):
        if not hasattr(library, symbol):
            return False

    libssl._libssl = library
    libssl.encrypt_ige = _ige_function(library, encrypt=True)
    libssl.decrypt_ige = _ige_function(library, encrypt=False)
    return True


def _load_libcrypto():
    candidates = [
        "libcrypto_python.so",
        "libcrypto.so",
        ctypes.util.find_library("crypto"),
        ctypes.util.find_library("ssl"),
    ]
    search_roots = [
        os.environ.get("BITV_NATIVE_LIB_DIR"),
        os.path.dirname(os.__file__) if getattr(os, "__file__", None) else None,
    ]
    for root in search_roots:
        if not root:
            continue
        for name in ("libcrypto_python.so", "libcrypto.so"):
            candidates.append(os.path.join(root, name))

    for candidate in candidates:
        if not candidate:
            continue
        try:
            return ctypes.CDLL(candidate)
        except OSError:
            continue
    return None


def _ige_function(library, encrypt: bool):
    aes_encrypt = ctypes.c_int(1)
    aes_decrypt = ctypes.c_int(0)
    aes_max_rounds = 14

    class AesKey(ctypes.Structure):
        _fields_ = [
            ("rd_key", ctypes.c_uint32 * (4 * (aes_max_rounds + 1))),
            ("rounds", ctypes.c_uint),
        ]

    def transform(data, key, iv):
        aes_key = AesKey()
        key_len = ctypes.c_int(8 * len(key))
        key_buf = (ctypes.c_ubyte * len(key)).from_buffer_copy(key)
        iv_buf = (ctypes.c_ubyte * len(iv)).from_buffer_copy(iv)
        in_len = ctypes.c_size_t(len(data))
        in_buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        out_buf = (ctypes.c_ubyte * len(data))()
        setter = library.AES_set_encrypt_key if encrypt else library.AES_set_decrypt_key
        setter(key_buf, key_len, ctypes.byref(aes_key))
        library.AES_ige_encrypt(
            ctypes.byref(in_buf),
            ctypes.byref(out_buf),
            in_len,
            ctypes.byref(aes_key),
            ctypes.byref(iv_buf),
            aes_encrypt if encrypt else aes_decrypt,
        )
        return bytes(out_buf)

    return transform
