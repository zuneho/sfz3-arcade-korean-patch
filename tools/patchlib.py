"""패치 공통 함수. 게임마다 고치지 않는다 (게임별 내용은 ../build.py).

원본 읽기 규칙(merge_entries / resolve)은 html/template.html 의 자바스크립트와 같아야 한다.
한쪽을 고치면 다른 쪽도 고친다. release.py 가 두 결과를 파일 단위로 대조한다.
"""
from __future__ import annotations

import hashlib
import zipfile
import zlib
from pathlib import Path

IPS_LIMIT = 0x1000000          # IPS 오프셋은 3바이트 (16 MiB)
IPS_EOF = 0x454F46             # 이 오프셋에서 시작하는 레코드는 'EOF' 로 읽힌다


class PatchError(Exception):
    pass


def crc32(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08x}"


def hashes(data: bytes) -> dict:
    return {
        "size": len(data),
        "crc32": crc32(data),
        "md5": hashlib.md5(data).hexdigest(),
        "sha1": hashlib.sha1(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def make_ips(old: bytes, new: bytes) -> bytes:
    """달라진 바이트만 담는다. 같은 구간을 묶어 넣지 않는다 (원본 데이터가 패치에 섞이지 않게)."""
    if len(new) > IPS_LIMIT or len(old) > IPS_LIMIT:
        raise PatchError("IPS 는 16 MiB 를 넘는 파일을 다루지 못한다. xdelta 나 설치 exe 로 낸다 (PROTOCOL §8-3-1).")
    out = bytearray(b"PATCH")
    n, i = len(new), 0

    def differs(k: int) -> bool:
        return k >= len(old) or old[k] != new[k]

    while i < n:
        if not differs(i):
            i += 1
            continue
        start = i - 1 if i == IPS_EOF else i
        end = i + 1
        while end < n and end - start < 0xFFFF and differs(end):
            end += 1
        out += start.to_bytes(3, "big") + (end - start).to_bytes(2, "big") + new[start:end]
        i = end
    out += b"EOF"
    if n < len(old):
        out += n.to_bytes(3, "big")
    return bytes(out)


def apply_ips(data: bytes, ips: bytes) -> bytes:
    if ips[:5] != b"PATCH":
        raise PatchError("IPS 머리말이 아니다")
    out, p = bytearray(data), 5
    while True:
        head = ips[p:p + 3]
        p += 3
        if head == b"EOF":
            break
        if len(head) != 3:
            raise PatchError("IPS 가 중간에 끊겼다")
        offset = int.from_bytes(head, "big")
        size = int.from_bytes(ips[p:p + 2], "big")
        p += 2
        if size:
            chunk = ips[p:p + size]
            p += size
        else:  # RLE
            size = int.from_bytes(ips[p:p + 2], "big")
            chunk = ips[p + 2:p + 3] * size
            p += 3
        if len(chunk) != size:
            raise PatchError("IPS 가 중간에 끊겼다")
        if offset + size > len(out):
            out.extend(bytes(offset + size - len(out)))
        out[offset:offset + size] = chunk
    if len(ips) - p == 3:
        del out[int.from_bytes(ips[p:p + 3], "big"):]
    return bytes(out)


def read_zip(path: Path) -> list[tuple[str, bytes]]:
    with zipfile.ZipFile(path) as z:
        return [(i.filename, z.read(i)) for i in z.infolist() if not i.is_dir()]


def merge_entries(archives: list[list[tuple[str, bytes]]], base: dict) -> dict[str, bytes]:
    """여러 ZIP(분할·논머지 세트)을 합친다. 이름이 겹치면 먼저 넣은 것, 단 기준 CRC 인 것이 우선."""
    known = {info["crc32"] for info in base.values()}
    merged: dict[str, bytes] = {}
    for entries in archives:
        for name, data in entries:
            if name not in merged or (crc32(data) in known and crc32(merged[name]) not in known):
                merged[name] = data
    return merged


def resolve(files: dict[str, bytes], target: str, info: dict | None) -> str:
    """패치 대상 파일이 ZIP 안 어느 항목인지 고른다. 경로가 달라도 파일 이름으로 찾는다."""
    found = [name for name in files if name.split("/")[-1] == target]
    if not found:
        raise PatchError(f"원본에 {target} 이(가) 없다")
    if info:
        same_size = [n for n in found if len(files[n]) == info["size"]]
        for name in same_size:
            if crc32(files[name]) == info["crc32"]:
                return name
        if same_size:
            return same_size[0]
    return found[0]


def write_zip(path: Path, entries: dict[str, bytes]) -> None:
    """같은 입력이면 같은 바이트가 나오게 시각·속성을 고정한다."""
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries.items():
            item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.create_system = 0
            item.external_attr = 0
            z.writestr(item, data, compresslevel=9)
