#!/usr/bin/env python3
"""원본 → 한글 결과 → 차분 패치(IPS zip) + HTML 한 장 패처.

    python build.py --source <원본 zip 또는 ROM> [<추가 zip> ...] [--version v1.0]

산출물은 work/out/ (git 제외). 배포는 release.py 가 이 스크립트를 불러서 한다.
같은 입력이면 같은 바이트가 나와야 한다: 시각·난수·집합 순서를 결과에 넣지 않는다.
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

# =============================================================================
# [게임별 1] 설정. 새 게임마다 전부 채운다.
# =============================================================================
TITLE_EN = "Game Title"              # 정식 영문 타이틀
TITLE_KO = "게임 제목"
SLUG = "Game_Title"                  # 배포 파일 이름 머리 (영문·숫자·_)
SYSTEM = "Arcade"
ROM_VERSION = "지역·개정·세트 이름"   # 기반 판(해킹판·EX 포함)을 정확히 적는다
SOURCE_KIND = "zip"                  # "zip": 아케이드 ROM 세트 / "file": ROM 파일 하나
TARGETS: list[str] = []              # 고치는 파일 이름. "file" 이면 이름 하나(입력 파일 이름은 달라도 된다)
OUTPUT_NAME = "gamename.zip"         # 사용자가 받는 파일 이름 (FBNeo 는 드라이버명.zip)
INSTALL_NOTE = "설치: 받은 파일을 RetroArch 의 system\\fbneo\\patched 폴더에 복사하세요. 기존 롬은 그대로 두면 됩니다."
STRICT_CRC = False                   # False: 원본 CRC 가 달라도 경고 후 적용 (§8-3-1). True: 중단
DERIVED_FROM_THIRD_PARTY = False     # 남의 패치를 옮겨 만든 것이면 True (공개 저장소에 릴리즈 금지)

# --- HTML 패처 화면. 색은 그 게임의 타이틀 화면에서 뽑는다.
# 그림: html/poster.* (전단·타이틀), html/shots/ (한글 화면), html/decor.svg (선택, 직접 그린 헤더 장식)
HEADLINE = ("GAME", "")              # 큰 제목, 덧붙는 작은 글
INTRO = "게임 소개 한두 문장."
FACTS: list[tuple[str, str]] = [("개발·발매", ""), ("연도", ""), ("기판", ""), ("장르", "")]
SCOPE = "번역한 것과 그대로 둔 것."
SHOT_CAPTIONS: list[str] = []        # html/shots/ 파일 이름 순서
THEME = {"bg": "#111114", "panel": "#19181b", "line": "#3d3639", "text": "#f2eee9", "muted": "#a89e98",
         "head1": "#3a2a30", "head2": "#5a3a3c", "title": "#ffd76a", "shadow": "#241408",
         "accent": "#e0662f", "accent2": "#8a5a9a", "chip": "#9c3432"}


# =============================================================================
# [게임별 2] 글자 → 게임 코드
# =============================================================================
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


# =============================================================================
# [게임별 3] 원본 파일들을 받아 한글 파일들을 돌려준다
# =============================================================================
def patch_files(roms: dict[str, bytes]) -> dict[str, bytes]:
    """roms = {TARGETS 의 이름: 원본 바이트}. 같은 이름으로 결과를 돌려준다.

    기본 구현은 meta/strings.json 의 고정 위치에 translation/*.jsonl 의 번역을 덮어쓴다.
    글꼴·타일·압축·포인터 재배치가 있으면 여기서 tools/ 의 도구를 불러 처리한다.
    """
    out = {name: bytearray(data) for name, data in roms.items()}
    texts = load_translation()
    for slot in load_strings():
        if slot.get("keep"):
            continue
        sid, name, offset, size = slot["id"], slot["file"], slot["offset"], slot["max_bytes"]
        if sid not in texts:
            raise P.PatchError(f"번역 없음: {sid}")
        code = encode(texts[sid])
        if len(code) > size:
            raise P.PatchError(f"길이 초과: {sid} {len(code)} > {size}")
        if name not in out or offset + size > len(out[name]):
            raise P.PatchError(f"위치가 파일 밖: {sid} {name}+0x{offset:x}")
        out[name][offset:offset + size] = code + bytes([slot.get("pad", 0)]) * (size - len(code))
    return {name: bytes(data) for name, data in out.items()}


# =============================================================================
# 아래는 공통. 보통 고치지 않는다.
# =============================================================================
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


def load_originals(sources: list[Path], base: dict) -> tuple[dict[str, bytes], dict[str, str]]:
    """(출력에 들어갈 모든 파일, {대상 이름: 그 파일의 키})."""
    if SOURCE_KIND == "file":
        if len(sources) != 1 or len(TARGETS) != 1:
            raise P.PatchError('SOURCE_KIND="file" 은 원본 하나, TARGETS 하나여야 한다')
        return {OUTPUT_NAME: sources[0].read_bytes()}, {TARGETS[0]: OUTPUT_NAME}
    if SOURCE_KIND != "zip":
        raise P.PatchError(f"SOURCE_KIND 값이 잘못됐다: {SOURCE_KIND}")
    files = P.merge_entries([P.read_zip(s) for s in sources], base)
    return files, {name: P.resolve(files, name, base.get(name)) for name in TARGETS}


def data_url(path: Path) -> str:
    mime = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def render_html(version: str, patches: list[dict], ips_name: str, ips_readme: str) -> str:
    page = (ROOT / "html" / "template.html").read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    data = {
        "title": TITLE_EN, "version": version, "kind": SOURCE_KIND, "output": OUTPUT_NAME,
        "strict": STRICT_CRC, "files": patches, "ipsName": ips_name, "ipsReadme": ips_readme,
    }
    images = sorted((ROOT / "html").glob("poster.*"))
    poster = f'<img class="poster" alt="타이틀" src="{data_url(images[0])}">' if images else ""
    pictures = sorted(p for p in (ROOT / "html" / "shots").glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    shots = ""
    for i, p in enumerate(pictures):
        caption = html.escape(SHOT_CAPTIONS[i] if i < len(SHOT_CAPTIONS) else f"한글 화면 {i + 1}")
        shots += f'<figure><img alt="{caption}" src="{data_url(p)}"><figcaption>{caption}</figcaption></figure>'
    decor_file = ROOT / "html" / "decor.svg"
    decor = decor_file.read_text(encoding="utf-8").strip() if decor_file.exists() else ""
    facts = "".join(f"<div><dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd></div>" for k, v in FACTS)
    headline = html.escape(HEADLINE[0]) + (f"<small>{html.escape(HEADLINE[1])}</small>" if HEADLINE[1] else "")
    values = {
        "__THEME__": "".join(f"--{k}:{v};" for k, v in THEME.items()), "__HEADLINE__": headline,
        "__INTRO__": html.escape(INTRO), "__SCOPE__": html.escape(SCOPE),
        "__HERO_CLASS__": "" if images else " noposter",
        "__TITLE_EN__": html.escape(TITLE_EN), "__TITLE_KO__": html.escape(TITLE_KO),
        "__VERSION__": html.escape(version), "__SYSTEM__": html.escape(SYSTEM),
        "__ROM_VERSION__": html.escape(ROM_VERSION), "__INSTALL_NOTE__": html.escape(INSTALL_NOTE),
        "__INPUT_HINT__": "원본 ROM ZIP 을 여기에 놓거나 눌러서 선택 (분할 세트는 여러 개를 함께)" if SOURCE_KIND == "zip" else "원본 ROM 파일 선택",
    }
    for token, value in values.items():
        page = page.replace(token, value)
    # 큰 데이터는 마지막에 넣는다 (데이터 안의 글자가 토큰으로 바뀌지 않게).
    for token, value in (
        ("__PATCH_DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")),
        ("__SHOTS__", shots), ("__POSTER__", poster), ("__DECOR__", decor), ("__FACTS__", facts),
    ):
        if token not in page:
            raise P.PatchError(f"html/template.html 에 {token} 이 없다")
        page = page.replace(token, value)
    return page


def build(sources: list[Path], version: str, out_dir: Path) -> dict:
    if not TARGETS:
        raise P.PatchError("build.py 의 [게임별 1] TARGETS 가 비어 있다")
    base = load_manifest().get("source", {}).get("files", {})
    files, keys = load_originals(sources, base)
    originals = {name: files[key] for name, key in keys.items()}
    results = patch_files(dict(originals))
    if set(results) != set(originals):
        raise P.PatchError(f"patch_files 는 TARGETS 와 같은 이름을 돌려줘야 한다: {sorted(results)}")
    changed = [name for name in TARGETS if results[name] != originals[name]]
    if not changed:
        raise P.PatchError("바뀐 파일이 없다. patch_files / meta / translation 을 확인한다")

    out_dir.mkdir(parents=True, exist_ok=True)
    patches, ips_entries, source_info, result_info = [], {}, {}, {}
    for name in changed:
        old, new = originals[name], results[name]
        ips = P.make_ips(old, new)
        if P.apply_ips(old, ips) != new:
            raise P.PatchError(f"IPS 재적용 결과가 다르다: {name}")
        source_info[name], result_info[name] = P.hashes(old), P.hashes(new)
        if name in base and base[name]["crc32"] != source_info[name]["crc32"]:
            print(f"경고: {name} 원본 CRC {source_info[name]['crc32']} != 기준 {base[name]['crc32']}")
        ips_entries[f"ips/{name}.ips"] = ips
        patches.append({"name": name, "size": len(old), "crc": source_info[name]["crc32"],
                        "newcrc": result_info[name]["crc32"], "ips": base64.b64encode(ips).decode()})
        files[keys[name]] = new

    output = out_dir / OUTPUT_NAME
    if SOURCE_KIND == "zip":
        P.write_zip(output, files)
    else:
        output.write_bytes(files[OUTPUT_NAME])

    ips_path = out_dir / f"{SLUG}_KR_{version}_IPS.zip"
    table = "\n".join(f"- ips/{n}.ips -> {n}  (원본 CRC32 {source_info[n]['crc32']}, "
                      f"{source_info[n]['size']:,} 바이트 / 적용 후 {result_info[n]['crc32']})" for n in changed)
    readme = (f"{TITLE_EN} 한글패치 {version}\n대상: {ROM_VERSION}\n\n"
              f"각 IPS 를 같은 이름의 원본 파일에 적용합니다. 원본은 따로 보관하세요.\n{table}\n\n"
              f"IPS 도구는 CRC 를 검사하지 않습니다. 적용 전에 위 CRC32 를 확인하세요.\n"
              f"게임 원본 데이터는 들어 있지 않습니다.\n")
    P.write_zip(ips_path, {"README.txt": readme.encode("utf-8"), **ips_entries})
    # HTML 은 IPS 묶음의 이름과 안내문을 담으므로 그 뒤에 만든다.
    html_path = out_dir / f"{SLUG}_KR_{version}.html"
    html_path.write_bytes(render_html(version, patches, ips_path.name, readme).encode("utf-8"))

    info = {
        "version": version,
        "game": f"{TITLE_EN} / {SYSTEM} / {ROM_VERSION}",
        "source": {"kind": SOURCE_KIND, "files": source_info},
        "result": {"files": result_info},
        "output": OUTPUT_NAME,
        "assets": {p.name: {"size": p.stat().st_size, "sha256": P.hashes(p.read_bytes())["sha256"]}
                   for p in (html_path, ips_path)},
        "output_hash": P.hashes(output.read_bytes()),
    }
    (out_dir / "build_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8", newline="\n")
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", nargs="+", required=True, type=Path, help="원본 (읽기만 한다)")
    ap.add_argument("--version", default="v0.0-dev")
    ap.add_argument("--out", type=Path, default=ROOT / "work" / "out")
    a = ap.parse_args()
    try:
        info = build(a.source, a.version, a.out.resolve())
    except (P.PatchError, OSError, ValueError, KeyError) as e:
        print(f"빌드 실패: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    for kind, key in (("원본", "source"), ("결과", "result")):
        for name, h in info[key]["files"].items():
            print(f"{kind} {name}: {h['size']:,} B  crc32 {h['crc32']}  sha1 {h['sha1']}")
    for name, h in info["assets"].items():
        print(f"배포 {name}: {h['size']:,} B  sha256 {h['sha256']}")
    print(f"산출물: {a.out.resolve()}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
