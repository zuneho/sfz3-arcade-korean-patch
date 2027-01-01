#!/usr/bin/env python3
"""네 판의 원본 ZIP 과 한글 ZIP → 판별 IPS zip + 올인원 HTML 패처.

    python build.py --source <원본 4개> --korean <한글 ZIP 폴더> [--version v0.9]

번역에서 한글 롬을 만드는 빌더는 아직 없다. 한글 ZIP 은 tools/port.py 로 만든 것을 쓴다.
산출물은 work/out/ (git 제외). 같은 입력이면 같은 바이트가 나온다.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
sys.dont_write_bytecode = True
import patchlib as P  # noqa: E402
import sfa3lib as L  # noqa: E402

TITLE_EN = "Street Fighter Zero 3"
TITLE_KO = "스트리트 파이터 제로 3"
SLUG = "Street_Fighter_Zero_3"
DERIVED_FROM_THIRD_PARTY = True      # 어퍼·MAX·EX 는 남의 패치 위에 만든 것 (공개 저장소에 릴리즈 금지)

SETS = {  # 세트: 기반 판
    "sfz3j": "일본판 원본 (980904)",
    "sfz3up": "arcadepatches Alpha 3 Upper (CPS-2) rc9 일본판",
    "sfz3dup": "arcadepatches Alpha 3 MAX (CPS-2) rc6 일본판",
    "sfz3exj": "arcadepatches Alpha 3 EX rc1 일본판",
}
SHOT_CAPTIONS = ["스토리 · 어퍼", "승리 대사 · 더블 어퍼", "지명판 · 더블 어퍼"]


def encode(text: str) -> bytes:
    """meta/charmap.json({글자: 글리프 번호})으로 게임의 12비트 대사 형식을 만든다."""
    # 판마다 글꼴 칸 배정이 다르다. 길이 검사에는 글자만 있으면 되므로 합쳐 읽는다 (원판 배정 우선).
    charmap = {}
    for name in ("charmap_dup.json", "charmap_up.json", "charmap.json"):
        path = ROOT / "meta" / name
        if path.exists():
            charmap.update(json.loads(path.read_text(encoding="utf-8-sig")))
    try:
        return L.encode_text(text, charmap)
    except KeyError as e:
        raise P.PatchError(f"charmap 에 없는 글자: {e.args[0]!r} ({text!r})") from None


def load_strings() -> list[dict]:
    return json.loads((ROOT / "meta" / "strings.json").read_text(encoding="utf-8-sig"))


def load_translation() -> dict[str, str]:
    texts: dict[str, str] = {}
    for path in sorted((ROOT / "translation").glob("*.jsonl")):
        for no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if row["id"] in texts:
                raise P.PatchError(f"{path.name}:{no} 중복 id {row['id']}")
            texts[row["id"]] = row["tgt"]
    return texts


def load_manifest() -> dict:
    return json.loads((ROOT / "release_manifest.json").read_text(encoding="utf-8-sig"))


def data_url(path: Path) -> str:
    mime = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def render_html(version: str, sets: list[dict]) -> str:
    page = (ROOT / "html" / "template.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    pictures = sorted((ROOT / "html" / "shots").glob("*.png"))
    figs = "".join(f'<figure><img alt="{c}" src="{data_url(p)}"><figcaption>{c}</figcaption></figure>'
                   for p, c in zip(pictures, map(html.escape, SHOT_CAPTIONS)))
    cards = re_cards()
    js = "".join((ROOT / "html" / n).read_text(encoding="utf-8").replace("\r\n", "\n")
                 for n in ("patch_core.js", "patch_app.js"))
    data = json.dumps({"version": version, "sets": sets}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    for token, value in (("__VERSION__", version), ("__TITLE__", data_url(ROOT / "html" / "poster.jpg")),
                         ("__FIGS__", figs), ("__CARDS__", cards), ("__PATCH_JS__", js), ("__PATCH_DATA__", data)):
        if token not in page:
            raise P.PatchError(f"html/template.html 에 {token} 이 없다")
        page = page.replace(token, value)
    return page


def re_cards() -> str:
    cards = json.loads((ROOT / "meta" / "cards.json").read_text(encoding="utf-8"))
    return "".join(
        f'<article class="game" data-file="{c["set"]}.zip"><div class="tag">{c["tag"]}</div><h3>{c["title"]}</h3>'
        f'<dl><dt>넣을 파일</dt><dd><code>{c["set"]}.zip</code></dd><dt>기반 판</dt><dd>{c["base"]}</dd>'
        f'<dt>필요한 패치</dt><dd>{c["need"]}</dd><dt>코어</dt><dd>{c["core"]}</dd></dl>'
        f'<div class="state">기다리는 중</div><div class="row"><a class="btn main dl">패치한 ROM 받기</a>'
        f'<a class="btn sub ips">IPS 패치만 받기</a></div></article>' for c in cards)


def build(sources: list[Path], korean: Path, version: str, out_dir: Path) -> dict:
    by_name = {s.stem.lower(): s for s in sources}
    if sorted(by_name) != sorted(SETS):
        raise P.PatchError(f"--source 에는 {', '.join(n + '.zip' for n in SETS)} 네 개를 준다")
    out_dir.mkdir(parents=True, exist_ok=True)
    sets, source_info, result_info, assets = [], {}, {}, []
    for name, base in SETS.items():
        old = dict(P.read_zip(by_name[name]))
        new = dict(P.read_zip(korean / f"{name}.zip"))
        if set(old) != set(new):
            raise P.PatchError(f"{name}: 원본과 한글 ZIP 의 파일 목록이 다르다")
        patches, entries, table = [], {}, []
        for f in old:
            if old[f] == new[f]:
                continue
            if len(old[f]) != len(new[f]):
                raise P.PatchError(f"{name}/{f}: 크기가 다르다")
            ips = P.make_ips(old[f], new[f])
            if P.apply_ips(old[f], ips) != new[f]:
                raise P.PatchError(f"IPS 재적용 결과가 다르다: {name}/{f}")
            a, b = P.hashes(old[f]), P.hashes(new[f])
            source_info[f"{name}/{f}"], result_info[f"{name}/{f}"] = a, b
            entries[f"ips/{f}.ips"] = ips
            table.append(f"- ips/{f}.ips -> {f}  (원본 CRC32 {a['crc32']}, {a['size']:,} 바이트 / 적용 후 {b['crc32']})")
            patches.append({"name": f, "size": a["size"], "crc": a["crc32"], "newcrc": b["crc32"],
                            "ips": base64.b64encode(ips).decode()})
        ips_name = f"{name}_KR_{version}_IPS.zip"
        readme = (f"{TITLE_EN} 한글패치 {version} - {name}\n대상: {base}\n\n"
                  f"각 IPS 를 같은 이름의 원본 파일에 적용합니다. 원본은 따로 보관하세요.\n" + "\n".join(table) +
                  "\n\nIPS 도구는 CRC 를 검사하지 않습니다. 적용 전에 위 CRC32 를 확인하세요.\n")
        P.write_zip(out_dir / ips_name, {"README.txt": readme.encode("utf-8"), **entries})
        P.write_zip(out_dir / f"{name}.zip", new)
        sets.append({"set": name, "files": patches, "ipsName": ips_name, "readme": readme})
        assets.append(ips_name)
    page = f"{SLUG}_KR_{version}.html"
    (out_dir / page).write_bytes(render_html(version, sets).encode("utf-8"))
    info = {
        "version": version, "game": f"{TITLE_EN} / Upper / Double Upper / EX (CPS-2)",
        "source": {"files": source_info}, "result": {"files": result_info},
        "assets": {n: {"size": (out_dir / n).stat().st_size, "sha256": P.hashes((out_dir / n).read_bytes())["sha256"]}
                   for n in [page, *assets]},
    }
    (out_dir / "build_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8", newline="\n")
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", nargs="+", required=True, type=Path, help="원본 ZIP 4개 (읽기만 한다)")
    ap.add_argument("--korean", required=True, type=Path, help="한글 ZIP 4개가 있는 폴더")
    ap.add_argument("--version", default="v0.0-dev")
    ap.add_argument("--out", type=Path, default=ROOT / "work" / "out")
    a = ap.parse_args()
    try:
        info = build(a.source, a.korean, a.version, a.out.resolve())
    except (P.PatchError, OSError, ValueError, KeyError) as e:
        print(f"빌드 실패: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(f"고친 파일 {len(info['source']['files'])}개")
    for name, h in info["assets"].items():
        print(f"배포 {name}: {h['size']:,} B  sha256 {h['sha256']}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
