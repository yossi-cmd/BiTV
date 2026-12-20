from __future__ import annotations

import struct
import zipfile
from pathlib import Path

RES_STRING_POOL_TYPE = 0x0001
RES_XML_START_ELEMENT_TYPE = 0x0102
UTF8_FLAG = 1 << 8
TYPE_STRING = 0x03
VERSION_CODE_ATTR = 0x0101021B
VERSION_NAME_ATTR = 0x0101021C


def apk_version(apk_path: Path) -> tuple[int, str] | None:
    try:
        with zipfile.ZipFile(apk_path) as archive:
            manifest = archive.read("AndroidManifest.xml")
    except (OSError, KeyError, zipfile.BadZipFile):
        return None
    try:
        return _manifest_version(manifest)
    except (ValueError, struct.error, IndexError):
        return None


def _manifest_version(data: bytes) -> tuple[int, str] | None:
    strings, resource_ids, offset = _read_header_and_pools(data)
    version_code = 0
    version_name = ""
    while offset + 8 <= len(data):
        chunk_type, header_size, chunk_size = struct.unpack_from("<HHI", data, offset)
        if chunk_size < 8 or offset + chunk_size > len(data):
            break
        if chunk_type == RES_XML_START_ELEMENT_TYPE:
            version_code, version_name = _read_manifest_attrs(
                data, offset, header_size, strings, resource_ids
            )
            break
        offset += chunk_size
    if version_code <= 0:
        return None
    return version_code, version_name or str(version_code)


def _read_header_and_pools(data: bytes) -> tuple[list[str], list[int], int]:
    if len(data) < 8:
        raise ValueError("manifest too small")
    offset = 8
    strings: list[str] = []
    resource_ids: list[int] = []
    while offset + 8 <= len(data):
        chunk_type, header_size, chunk_size = struct.unpack_from("<HHI", data, offset)
        if chunk_size < 8 or offset + chunk_size > len(data):
            break
        if chunk_type == RES_STRING_POOL_TYPE:
            strings = _read_string_pool(data, offset, header_size, chunk_size)
        elif chunk_type == 0x0180:
            count = (chunk_size - header_size) // 4
            resource_ids = list(struct.unpack_from(f"<{count}I", data, offset + header_size))
        elif chunk_type == RES_XML_START_ELEMENT_TYPE:
            break
        offset += chunk_size
    return strings, resource_ids, offset


def _read_string_pool(data: bytes, offset: int, header_size: int, chunk_size: int) -> list[str]:
    string_count, _style_count, flags, strings_start, _styles_start = struct.unpack_from(
        "<IIIII", data, offset + 8
    )
    utf8 = bool(flags & UTF8_FLAG)
    offsets = struct.unpack_from(f"<{string_count}I", data, offset + header_size)
    pool = offset + strings_start
    end = offset + chunk_size
    strings: list[str] = []
    for item in offsets:
        start = pool + item
        if start >= end:
            strings.append("")
            continue
        strings.append(_read_pool_string(data, start, utf8))
    return strings


def _read_pool_string(data: bytes, start: int, utf8: bool) -> str:
    if utf8:
        _char_len, cursor = _decode_len8(data, start)
        byte_len, cursor = _decode_len8(data, cursor)
        return data[cursor : cursor + byte_len].decode("utf-8", errors="replace")
    char_len, cursor = _decode_len16(data, start)
    raw = data[cursor : cursor + char_len * 2]
    return raw.decode("utf-16le", errors="replace")


def _decode_len8(data: bytes, offset: int) -> tuple[int, int]:
    first = data[offset]
    if first & 0x80:
        value = ((first & 0x7F) << 8) | data[offset + 1]
        return value, offset + 2
    return first, offset + 1


def _decode_len16(data: bytes, offset: int) -> tuple[int, int]:
    first = struct.unpack_from("<H", data, offset)[0]
    if first & 0x8000:
        second = struct.unpack_from("<H", data, offset + 2)[0]
        return ((first & 0x7FFF) << 16) | second, offset + 4
    return first, offset + 2


def _read_manifest_attrs(
    data: bytes,
    offset: int,
    header_size: int,
    strings: list[str],
    resource_ids: list[int],
) -> tuple[int, str]:
    attr_start, attr_size, attr_count = struct.unpack_from("<HHH", data, offset + 24)
    cursor = offset + header_size + attr_start
    version_code = 0
    version_name = ""
    for _ in range(attr_count):
        _ns, name, raw_value, _size, _res0, data_type, value = struct.unpack_from(
            "<IIIHBBI", data, cursor
        )
        attr_id = resource_ids[name] if 0 <= name < len(resource_ids) else 0
        attr_name = strings[name] if 0 <= name < len(strings) else ""
        if attr_id == VERSION_CODE_ATTR or attr_name == "versionCode":
            version_code = int(value)
        elif attr_id == VERSION_NAME_ATTR or attr_name == "versionName":
            if data_type == TYPE_STRING and 0 <= value < len(strings):
                version_name = strings[value]
            elif 0 <= raw_value < len(strings):
                version_name = strings[raw_value]
        cursor += attr_size or 20
    return version_code, version_name
