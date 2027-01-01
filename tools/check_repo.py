#!/usr/bin/env python3
"""원본 ROM 없이 하는 검사 (GitHub Actions 와 release.py 가 같이 쓴다).

번역 형식·id 짝·길이·원문 혼입, 올리면 안 되는 파일이 git 에 있는지를 본다.
태그·플레이스홀더 대조는 원문이 있어야 하므로 여기서 하지 않는다 (work/ 에서 /loc-verify).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
import build as B  # noqa: E402

FORBIDDEN = {".sfc", ".smc", ".bin", ".rom", ".iso", ".cue", ".chd", ".gdi", ".zip", ".7z", ".rar", ".xdelta",
             ".ips", ".srm", ".state", ".ttf", ".otf", ".ttc", ".bdf", ".exe", ".dll", ".so"}
ALLOWED: set[str] = set()      # 예외는 'meta/…' 처럼 파일 하나씩 (.gitignore 의 ! 와 함께)
KANA = re.compile("[\u3041-\u30fa\uff66-\uff9f]")


def check() -> list[str]:
    errors: list[str] = []
    try:
        slots = B.load_strings()
    except (OSError, ValueError) as e:
        return [f"meta/strings.json 읽기 실패: {e}"]
    by_id = {}
    for slot in slots:
        missing = {"id", "file", "offset", "max_bytes"} - set(slot)
        if missing:
            errors.append(f"meta/strings.json 항목에 {sorted(missing)} 없음: {slot}")
            continue
        if slot["id"] in by_id:
            errors.append(f"meta/strings.json 중복 id: {slot['id']}")
        by_id[slot["id"]] = slot

    seen = set()
    for path in sorted((ROOT / "translation").glob("*.jsonl")):
        for no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            where = f"{path.name}:{no}"
            try:
                row = json.loads(line)
                sid, tgt = row["id"], row["tgt"]
            except (ValueError, KeyError, TypeError):
                errors.append(f'{where} 형식 오류 (필요: {{"id": …, "tgt": …}})')
                continue
            if set(row) - {"id", "tgt", "note"}:
                errors.append(f"{where} 허용하지 않는 필드 {sorted(set(row) - {'id', 'tgt', 'note'})} (원문은 커밋하지 않는다)")
            if sid in seen:
                errors.append(f"{where} 중복 id {sid}")
            seen.add(sid)
            if not isinstance(tgt, str):
                errors.append(f"{where} tgt 가 문자열이 아니다")
                continue
            if KANA.search(tgt) or KANA.search(str(row.get("note", ""))):
                errors.append(f"{where} 일본어 가나가 들어 있다: {sid}")
            if by_id:
                if sid not in by_id:
                    errors.append(f"{where} meta/strings.json 에 없는 id {sid}")
                else:
                    try:
                        used = len(B.encode(tgt))
                        if used > by_id[sid]["max_bytes"]:
                            errors.append(f"{where} 길이 초과 {used} > {by_id[sid]['max_bytes']}: {sid}")
                    except (B.P.PatchError, UnicodeError) as e:
                        errors.append(f"{where} 인코딩 실패: {e}")
    errors += [f"번역 없음: {sid}" for sid, s in by_id.items() if sid not in seen and not s.get("keep")]

    if (ROOT / ".git").exists():
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout
        for name in filter(None, out.decode("utf-8").split("\0")):
            if name not in ALLOWED and (name.startswith(("work/", "out/", "dist/")) or Path(name).suffix.lower() in FORBIDDEN):
                errors.append(f"올리면 안 되는 파일이 git 에 있다: {name}")
    return errors


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    problems = check()
    for p in problems:
        print("실패:", p)
    print(f"검사 결과: 문제 {len(problems)}건")
    sys.exit(1 if problems else 0)
