"""설치된 한글판의 한글 부분만 새 판에 옮긴다.

    python -I -X utf8 tools/port.py up  <설치 한글판.zip> <옛 순정.zip> <새 순정.zip> <출력.zip>
    python -I -X utf8 tools/port.py dup <설치 한글판.zip> <옛 순정.zip> <새 순정.zip> <출력.zip>
파일은 확장자로 짝짓는다(판마다 이름 머리가 다르다). 문장 주소는 모든 판이 같아 바꾸지 않는다.
up: 설치판이 옛 순정과 다르고 옛 순정 = 새 순정인 바이트. 새 판이 고친 곳은 새 판을 둔다.
dup: 설치판의 밑판이 옛 순정보다 앞서서, 아래 DUP 에 적은 위치만 옮긴다.
"""
import sys, zipfile
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import patchlib as P
import sfa3lib as L

# 프로그램: 확장자 -> 파일 안 범위 (None = 다른 곳 전부)
DUP_BYTES = {
    "03c": [(0x2113C, 0x21142)],
    "04c": [(0x3391A, 0x33922), (0x7F1C0, 0x7F204), (0x7F300, 0x7F330)],
    "05c": None,
    "08c": [(0x73380, 0x73790)],
    "09c": None,
    "prg": [(0x3BEF50, 0x3BF3E0), (0x3E8400, 0x3E8800), (0x263800, 0x263B00), (0x84000, 0x84100)],
    "win": [(0x1A8000, 0x400000)],
}
# 그래픽: (ROM 4개) -> 타일 번호 범위(끝 포함)
DUP_TILES = {
    ("13m", "15m", "17m", "19m"): [(0x19899, 0x19EE8)],
    ("21m", "23m", "25m", "27m"): [(0x10670, 0x1072D), (0x15441, 0x154BA)],
    ("22m", "24m", "26m", "28m"): [(0x1E7E0, 0x1E8FD), (0x1F190, 0x1F19D), (0x1F220, 0x1F25D), (0x1F9D0, 0x1F9ED), (0x1FB00, 0x1FCCC)],
}
TILES_PER_BANK = L.BANK_BYTES // 128


def by_ext(path):
    z = zipfile.ZipFile(path)
    return {n.rsplit(".", 1)[1]: (n, z.read(n)) for n in z.namelist()}


def arr(b):
    return np.frombuffer(b, np.uint8)


def main():
    kind, inst_path, old_path, new_path, out_path = sys.argv[1:]
    inst, old, new = by_ext(inst_path), by_ext(old_path), by_ext(new_path)
    out = {ext: bytearray(data) for ext, (_, data) in new.items()}
    if kind == "up":
        for ext in out:
            a, b, c = arr(inst[ext][1]), arr(old[ext][1]), arr(new[ext][1])
            take = (a != b) & (b == c)
            kept = int(((a != b) & (b != c) & (a != c)).sum())
            np.frombuffer(out[ext], np.uint8)[take] = a[take]
            if take.any() or kept:
                print(f"{ext}: 옮김 {int(take.sum())}, 새 판 유지 {kept}")
    else:
        for ext, ranges in DUP_BYTES.items():
            a, target = arr(inst[ext][1]), np.frombuffer(out[ext], np.uint8)
            mask = np.zeros(len(a), bool)
            for lo, hi in ranges or [(0, len(a))]:
                mask[lo:hi] = True
            if ranges is None:
                mask &= a != arr(old[ext][1])
            mask &= a != target
            target[mask] = a[mask]
            print(f"{ext}: 옮김 {int(mask.sum())}")
        for group, ranges in DUP_TILES.items():
            banks = {t // TILES_PER_BANK for lo, hi in ranges for t in (lo, hi)}
            for bank in sorted(banks):
                src = L.decode_bank(inst_path, [inst[e][0] for e in group], bank)
                dst = bytearray(L.decode_bank(new_path, [new[e][0] for e in group], bank))
                count = 0
                for lo, hi in ranges:
                    for t in range(lo, hi + 1):
                        if t // TILES_PER_BANK == bank:
                            o = (t % TILES_PER_BANK) * 128
                            count += dst[o:o + 128] != src[o:o + 128]
                            dst[o:o + 128] = src[o:o + 128]
                size = L.BANK_BYTES // 4
                for ext, part in zip(group, L.encode_bank(bytes(dst))):
                    out[ext][bank * size:(bank + 1) * size] = part
                print(f"gfx {group[0]} 뱅크 {bank}: 타일 {count}")
    P.write_zip(Path(out_path), {new[ext][0]: bytes(data) for ext, data in out.items()})
    print("저장", out_path)


if __name__ == "__main__":
    main()
