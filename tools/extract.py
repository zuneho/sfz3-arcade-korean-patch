"""설치된 한글 sfz3j 에서 대사 위치표와 번역을 되살린다 (빌더 소스가 사라져 한 번 쓰는 복원 도구).

    python -I -X utf8 tools/extract.py <한글 sfz3j.zip>
쓰는 것: meta/strings.json(원문 주소), meta/charmap.json(글자 -> 글리프 번호), translation/ko.jsonl
검증: 번역을 다시 인코딩한 바이트가 한글 롬의 문장과 전부 같아야 저장한다. 일본어 원문은 저장하지 않는다.
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import sfa3lib as L

ROOT = Path(__file__).resolve().parent.parent
TABLE, COUNT = 0x3C8540, 2113
SYMBOLS = dict(zip(
    [114, 119, 121, 122, 125, 127, 224, 229, 230, 231, 233, 234, 235, 237, 238, 241, 242, 244, 245, 246, 247, 248, 249,
     250, 252, 253, 254, 255, 256, 257, 259, 260, 261, 262, 264, 265, 266, 268, 269, 271, 272],
    "、：？！―□％012456" "89…ACDEFGHIKLMNOPRSTUWXY「」()"))


def hangul_table(cache):
    font = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 14)
    chars, rows = [], []
    for bold in range(3):
        for threshold in (90, 110, 140):
            for code in range(0xAC00, 0xD7A4):
                im = Image.new("L", (24, 24), 0)
                ImageDraw.Draw(im).text((3, 1), chr(code), font=font, fill=255)
                m = np.array(im) >= threshold
                if bold == 1:
                    m = m | np.roll(m, 1, 1)
                elif bold == 2:
                    m = m | (np.roll(m, 1, 1) & ~np.roll(m, -1, 1))
                chars.append(chr(code))
                rows.append(norm(m))
    return chars, np.array(rows, np.int16)


def norm(m):
    ys, xs = np.where(m)
    out = np.zeros((16, 16), bool)
    if len(ys):
        out[np.minimum(ys - ys.min(), 15), np.minimum(xs - xs.min(), 15)] = True
    return out.reshape(-1)


def width(codes):
    return sum(7 if c < 0 else 15 for c in codes)


def encode_line(indent, codes):
    out = bytearray([indent & 0xFF])
    words = [c & 0xFFF for c in codes]
    for i in range(0, len(words), 2):
        h1 = words[i + 1] if i + 1 < len(words) else 0
        out += ((words[i] << 12) | h1).to_bytes(3, "big")
    if len(words) % 2 == 0:
        out += b"\0\0"
    return bytes(out)


def main():
    rom = Path(sys.argv[1])
    prg = L.load_program(rom)
    gfx = L.decode_bank(rom, L.GFX1, L.FONT_BANK)
    pairs = [(L.be32(prg, TABLE + 8 * n), L.be32(prg, TABLE + 8 * n + 4)) for n in range(COUNT)]
    strings = {a: L.decode_string(prg, b) for a, b in pairs}
    used = sorted({c + 32 for s in strings.values() for _, cs in s for c in cs if c >= 0})
    chars, table = hangul_table(None)
    glyph = {}
    for i in used:
        if i in SYMBOLS:
            glyph[i] = SYMBOLS[i]
            continue
        pens = L.tile_pens(gfx, L.FONT_TILE + i)
        d = np.abs(table - norm((pens != 15) & (pens != 0)).astype(np.int16)).sum(1)
        k = int(d.argmin())
        if d[k]:
            raise SystemExit(f"판독 실패: 글리프 {i} (가장 가까운 {chars[k]} 차이 {d[k]})")
        glyph[i] = chars[k]
    if len(set(glyph.values())) != len(glyph):
        raise SystemExit("같은 글자로 읽힌 글리프가 있다")
    charmap = {ch: i for i, ch in glyph.items()}
    rows, slots, odd = [], [], []
    for adr, new in pairs:
        lines = strings[adr]
        text = "\n".join("".join(" " if c < 0 else glyph[c + 32] for c in cs) for _, cs in lines)
        enc = b"".join(encode_line(120 - width(cs) // 2, cs) for _, cs in lines) + (b"\x70" if len(lines) == 1 else b"")
        if prg[new:new + len(enc)] != enc:
            odd.append(hex(adr))
        rows.append({"id": f"{adr:06x}", "tgt": text})
        slots.append({"id": f"{adr:06x}", "file": "program", "offset": adr, "max_bytes": len(enc)})
    if odd:
        raise SystemExit(f"다시 인코딩한 바이트가 다른 문장 {len(odd)}개: {odd[:10]}")
    (ROOT / "meta" / "strings.json").write_text(json.dumps(slots, indent=0) + "\n", encoding="utf-8", newline="\n")
    (ROOT / "meta" / "charmap.json").write_text(json.dumps(charmap, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    (ROOT / "translation" / "ko.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print(f"문장 {len(rows)}개, 글자 {len(charmap)}개, 재인코딩 전부 일치")


if __name__ == "__main__":
    main()
