"""SFZ3 (CPS-2) 공용: 프로그램 읽기, 12비트 대사 코덱, 그래픽 타일 디코드. 게임 데이터는 담지 않는다."""
import zipfile
import numpy as np

PRG_ORDER = ["sz3j.03c", "sz3j.04c", "sz3.05c", "sz3.06c", "sz3.07c", "sz3.08c", "sz3.09c", "sz3.10b"]
GFX1 = ["sz3.13m", "sz3.15m", "sz3.17m", "sz3.19m"]
FONT_BANK, FONT_TILE = 6, 0x1740   # 글리프 번호 = 코드 + 32, 타일 = 뱅크 6 안의 FONT_TILE + 번호
BANK_BYTES = 0x200000


def load_program(zip_path, order=PRG_ORDER) -> bytes:
    """CPU 가 데이터로 읽는 순서(16비트 바이트 교환)로 프로그램 ROM 을 잇는다."""
    z = zipfile.ZipFile(zip_path)
    out = bytearray()
    for name in order:
        d = bytearray(z.read(name))
        d[0::2], d[1::2] = d[1::2], d[0::2]
        out += d
    return bytes(out)


def be32(b, o):
    return int.from_bytes(b[o:o + 4], "big")


def _line(b, i):
    indent = b[i] - 256 if b[i] > 127 else b[i]
    i += 1
    codes = []
    while True:
        v = int.from_bytes(b[i:i + 3], "big")
        h0, h1 = v >> 12, v & 0xFFF
        if h0 == 0:
            return (indent, codes), i + 2
        codes.append(h0 - 0x1000 if h0 & 0x800 else h0)
        if h1 == 0:
            return (indent, codes), i + 3
        codes.append(h1 - 0x1000 if h1 & 0x800 else h1)
        i += 3


def decode_string(b, i):
    """주소 i 의 문장 -> [(들여쓰기, [코드...]), ...] 1~2줄. 코드 -1 은 공백."""
    first, i = _line(b, i)
    if b[i] == 0x70:
        return [first]
    return [first, _line(b, i)[0]]


def _unshuffle(a):
    n = len(a)
    if n == 2:
        return
    h = n // 2
    _unshuffle(a[:h])
    _unshuffle(a[h:])
    q = h // 2
    tmp = a[q:h].copy()
    a[q:h] = a[h:h + q]
    a[h:h + q] = tmp


def decode_bank(zip_path, names, bank) -> bytes:
    """그래픽 ROM 4개의 한 뱅크(2MB) -> 128바이트 타일이 순서대로 놓인 데이터."""
    z = zipfile.ZipFile(zip_path)
    size = BANK_BYTES // 4
    parts = [np.frombuffer(z.read(n)[bank * size:(bank + 1) * size], "<u2") for n in names]
    words = np.stack(parts, axis=1).reshape(-1).view("<u8").copy()
    _unshuffle(words)
    return words.tobytes()


def tile_pens(data, tile):
    """16x16 펜 배열."""
    d = np.frombuffer(data, np.uint8, 128, tile * 128).reshape(32, 4)
    bits = (d[:, :, None] >> (7 - np.arange(8))) & 1
    return (bits * (1 << np.arange(4))[None, :, None]).sum(axis=1).reshape(16, 16)


def encode_text(text, charmap, indents=None):
    """번역 문장 -> 게임 바이트. charmap = {글자: 글리프 번호}. 줄마다 화면 가운데(x=120)로 들여쓴다 (indents 를 주면 그 값)."""
    out = bytearray()
    parts = text.split("\n")
    if len(parts) > 2:
        raise ValueError(f"두 줄까지만: {text!r}")
    for n, part in enumerate(parts):
        codes = [-1 if ch == " " else charmap[ch] - 32 for ch in part]
        width = sum(7 if c < 0 else 15 for c in codes)
        out.append((indents[n] if indents else 120 - width // 2) & 0xFF)
        words = [c & 0xFFF for c in codes]
        for i in range(0, len(words), 2):
            second = words[i + 1] if i + 1 < len(words) else 0
            out += ((words[i] << 12) | second).to_bytes(3, "big")
        if len(words) % 2 == 0:
            out += b"\0\0"
    if len(parts) == 1:
        out.append(0x70)
    return bytes(out)


def _shuffle(a):
    n = len(a)
    if n == 2:
        return
    h = n // 2
    q = h // 2
    tmp = a[q:h].copy()
    a[q:h] = a[h:h + q]
    a[h:h + q] = tmp
    _shuffle(a[:h])
    _shuffle(a[h:])


def encode_bank(data):
    """decode_bank 의 역: 2MB 타일 데이터 -> ROM 4개에 들어갈 조각 4개."""
    words = np.frombuffer(data, "<u8").copy()
    _shuffle(words)
    parts = np.frombuffer(words.tobytes(), "<u2").reshape(-1, 4)
    return [parts[:, k].tobytes() for k in range(4)]
