"""설치된 한글 sfz3j 에서 대사 위치표와 번역을 되살린다 (빌더 소스가 사라져 한 번 쓰는 복원 도구).

    python -I -X utf8 tools/extract.py <한글 sfz3j.zip>
쓰는 것: meta/strings.json(원문 주소), meta/charmap.json(글자 -> 글리프 번호), translation/ko.jsonl
검증: 번역을 다시 인코딩한 바이트가 한글 롬의 문장과 전부 같아야 저장한다. 일본어 원문은 저장하지 않는다.
"""
import json, sys, zipfile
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
    "、：？！―□％０１２４５６" "８９…ＡＣＤＥＦＧＨＩＫＬＭＮＯＰＲＳＴＵＷＸＹ「」（）"))
SYMBOLS.update(zip([126, 214, 215, 216, 217, 232, 236, 243], "／『』＋－３７Ｂ"))
SYMBOLS.update(zip([116, 118, 251, 263, 267], "，・ＪＶＺ"))
# 반각 글자(폭 7): 글리프 번호 0~29. 코드가 음수이고 -1 은 공백이다.
HALF = "ABCDEFGHIJKLMNOPQRSTUVWXYZ!?.,"


def hangul_table(cache):
    """맑은 고딕 Bold(순정·어퍼)와 굴림(더블 어퍼)로 그린 전 음절의 모양."""
    chars, rows = [], []
    for name, bolds in (("malgunbd.ttf", (0, 1, 2)), ("gulim.ttc", (0,))):
        font = ImageFont.truetype(rf"C:\Windows\Fonts\{name}", 14)
        for bold in bolds:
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


RA = r"D:\SteamLibrary\steamapps\common\RetroArch\system\fbneo\patched"


def view(path):
    """CPU 주소 그대로 읽는 메모리(프로그램 0~, .prg 0xA00000~, .win 0xE00000~)와 글꼴 타일."""
    names = zipfile.ZipFile(path).namelist()
    pick = lambda ext: sorted(n for n in names if n.endswith("." + ext))
    order = [pick(e)[0] for e in ("03c", "04c", "05c", "06c", "07c", "08c", "09c", "10b")]
    mem = bytearray(0x1200000)
    mem[:0x400000] = L.load_program(path, order)
    for ext, base in (("prg", 0xA00000), ("win", 0xE00000)):
        if pick(ext):
            mem[base:base + 0x400000] = L.load_program(path, pick(ext))
    gfx = L.decode_bank(path, [pick(e)[0] for e in ("13m", "15m", "17m", "19m")], L.FONT_BANK)
    return bytes(mem), gfx


def read_rom(path, table_at, count, hangul):
    """한글 롬 -> ({원문 주소: (번역, 새 주소)}, {글자: 글리프}, 재인코딩이 다른 주소)."""
    mem, gfx = view(path)
    pairs = [(L.be32(mem, table_at + 8 * n), L.be32(mem, table_at + 8 * n + 4)) for n in range(count)]
    strings = {a: L.decode_string(mem, b) for a, b in pairs}
    used = sorted({c + 32 for s in strings.values() for _, cs in s for c in cs if c != -1})
    chars, table = hangul
    glyph, unknown = {}, []
    for i in used:
        if i < len(HALF):
            glyph[i] = HALF[i]
        elif i in SYMBOLS:
            glyph[i] = SYMBOLS[i]
        else:
            pens = L.tile_pens(gfx, L.FONT_TILE + i)
            # 순정·어퍼는 미국판 색(펜 0 = 그림자), 더블 어퍼는 획 9 + 그림자 14
            mask = pens == 9 if (pens == 9).sum() > 5 and (pens == 14).any() else (pens != 15) & (pens != 0)
            d = np.abs(table - norm(mask).astype(np.int16)).sum(1)
            k = int(d.argmin())
            if d[k]:
                unknown.append((i, pens))
                continue
            glyph[i] = chars[k]
    if unknown:
        sheet = Image.new("L", (18 * len(unknown), 18), 128)
        for n, (_, pens) in enumerate(unknown):
            sheet.paste(Image.fromarray((pens * 17).astype(np.uint8)), (18 * n, 0))
        sheet.resize((sheet.width * 4, 72), 0).save(ROOT / "work" / "unknown.png")
        raise SystemExit(f"판독 실패: {path} 글리프 {[i for i, _ in unknown]}")
    charmap = {}
    for i, ch in glyph.items():
        charmap.setdefault(ch, i)
    out, odd, indents = {}, [], {}
    for adr, new in pairs:
        text = "\n".join("".join(" " if c == -1 else glyph[c + 32] for c in cs) for _, cs in strings[adr])
        try:
            enc = L.encode_text(text, charmap)
        except (KeyError, ValueError):
            enc = b""
        if enc and mem[new:new + len(enc)] != enc:      # 들여쓰기를 손으로 정한 문장
            own = [indent for indent, _ in strings[adr]]
            enc = L.encode_text(text, charmap, own)
            if mem[new:new + len(enc)] == enc:
                indents[adr] = own
        if mem[new:new + len(enc)] != enc or not enc:
            odd.append(adr)
        out[adr] = (text, len(enc) or 2)
    return out, charmap, odd, indents


def dump(name, obj):
    (ROOT / name).write_text(obj, encoding="utf-8", newline="\n")


def main():
    (ROOT / "work").mkdir(exist_ok=True)
    hangul = hangul_table(None)
    base, cm, odd, _ = read_rom(RA + r"\sfz3j.zip", TABLE, COUNT, hangul)
    if odd:
        raise SystemExit(f"sfz3j 재인코딩 불일치 {len(odd)}")
    rows = lambda d: "".join(json.dumps({"id": k, "tgt": t}, ensure_ascii=False) + "\n" for k, t in d)
    slots = [{"id": f"{a:06x}", "file": "program", "offset": a, "max_bytes": n} for a, (t, n) in base.items()]
    dump("translation/ko.jsonl", rows((f"{a:06x}", t) for a, (t, n) in base.items()))
    dump("meta/charmap.json", json.dumps(cm, ensure_ascii=False, indent=0) + "\n")
    print(f"sfz3j: 원판 {len(base)}문장")
    seen = {a: t for a, (t, n) in base.items()}
    for tag, path, table_at, count in (("up", RA + r"\sfz3up.zip", 0xCA5890, 3030), ("dup", RA + r"\sfz3dup.zip", 0xFA8000, 4875)):
        got, gcm, odd, indents = read_rom(path, table_at, count, hangul)
        differ = {a: got[a][0] for a in base if got[a][0] != base[a][0]}
        new = {a: v for a, v in got.items() if a not in seen}
        changed = {a: v for a, v in got.items() if a in seen and a not in base and v[0] != seen[a]}
        dump(f"translation/extra_{tag}.jsonl", rows((f"{tag}:{a:06x}", t) for a, (t, n) in new.items()))
        if differ:
            dump(f"translation/override_{tag}.jsonl", rows((f"{tag}:{a:06x}", t) for a, t in differ.items()))
        slots += [{"id": f"{tag}:{a:06x}", "file": "program", "offset": a, "max_bytes": n} for a, (t, n) in new.items()]
        slots += [{"id": f"{tag}:{a:06x}", "file": "program", "offset": a, "max_bytes": got[a][1]} for a in differ]
        for slot in slots:
            head, _, adr = slot["id"].partition(":")
            if head == tag and int(adr, 16) in indents:
                slot["indent"] = indents[int(adr, 16)]
        if odd:
            raise SystemExit(f"{tag}: 재인코딩 불일치 {[hex(a) for a in odd]}")
        seen.update({a: v[0] for a, v in new.items()})
        dump(f"meta/charmap_{tag}.json", json.dumps(gcm, ensure_ascii=False, indent=0) + "\n")
        print(f"{tag}: 표 {len(got)}, 원판과 다른 번역 {len(differ)}, 새 문장 {len(new)}, 앞 판과 다른 추가 문장 {len(changed)}, 재인코딩 불일치 {len(odd)} {[hex(a) for a in odd[:8]]}")
    dump("meta/strings.json", json.dumps(slots, indent=0) + "\n")


if __name__ == "__main__":
    main()
