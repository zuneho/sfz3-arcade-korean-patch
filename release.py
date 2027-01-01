#!/usr/bin/env python3
"""검증 → manifest·README·릴리즈 노트 → 커밋·태그·push → GitHub 릴리즈 '초안'.

    python release.py v1.0 --source <원본> [<추가 zip> ...] --dry-run
    python release.py v1.0 --source <원본> [<추가 zip> ...]

--dry-run 은 저장소 파일·git·GitHub 를 바꾸지 않고 work/dryrun/<버전>/ 에 결과를 만든다.
게시(publish)는 사람이 GitHub 에서 한다. 이 스크립트에는 게시 기능이 없다.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
import build as B  # noqa: E402
import check_repo  # noqa: E402
import html_check  # noqa: E402
import patchlib as P  # noqa: E402

RUN_CHECK = ROOT / "tools" / "verify_run.py"   # [게임별] 창 없는 실행 검증. 인자: 결과 파일 경로. 실패면 종료 코드 != 0
TABLE_START, TABLE_END = "<!-- HASH_TABLE_START -->", "<!-- HASH_TABLE_END -->"


class Stop(Exception):
    pass


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    exe = shutil.which(args[0])
    if not exe:
        raise Stop(f"{args[0]} 명령이 없다")
    proc = subprocess.run([exe, *args[1:]], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and proc.returncode:
        raise Stop(f"{' '.join(args)} 실패:\n{proc.stderr.strip()}")
    return proc


def step(text: str) -> None:
    print(f"- {text}", flush=True)


def git_problems(tag: str) -> list[str]:
    """실제 릴리즈를 막는 git·GitHub 상태."""
    if not (ROOT / ".git").exists():
        return ["이 폴더가 git 저장소가 아니다"]
    problems = []
    if run("git", "status", "--porcelain").stdout.strip():
        problems.append("작업 트리가 깨끗하지 않다 (커밋하지 않은 변경이 있다)")
    if not run("git", "symbolic-ref", "-q", "HEAD", check=False).stdout.strip():
        problems.append("브랜치가 아니라 분리된 HEAD 다")
    if run("git", "tag", "--list", tag).stdout.strip():
        problems.append(f"태그 {tag} 가 이미 있다. 배포한 버전은 덮어쓰지 않는다")
    if run("git", "remote", "get-url", "origin", check=False).returncode:
        return problems + ["origin 원격이 없다"]
    remote = run("git", "ls-remote", "--tags", "origin", f"refs/tags/{tag}", check=False)
    if remote.returncode:
        problems.append("원격에 접속할 수 없다")
    elif remote.stdout.strip():
        problems.append(f"원격에 태그 {tag} 가 이미 있다")
    return problems


def github_problems(tag: str) -> list[str]:
    if run("gh", "auth", "status", check=False).returncode:
        return ["gh 로그인이 안 돼 있다"]
    view = run("gh", "repo", "view", "--json", "visibility", "--jq", ".visibility", check=False)
    if view.returncode:
        return ["gh 가 GitHub 저장소를 찾지 못한다"]
    problems = []
    visibility = view.stdout.strip().upper()
    if B.DERIVED_FROM_THIRD_PARTY and visibility != "PRIVATE":
        problems.append("남의 패치를 옮긴 프로젝트는 private 저장소에만 올린다 (§8-2)")
    elif visibility == "PUBLIC":
        print("주의: 공개 저장소다")
    if run("gh", "release", "view", tag, check=False).returncode == 0:
        problems.append(f"GitHub 에 릴리즈 {tag} 가 이미 있다")
    return problems


def changelog_section(tag: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8-sig")
    m = re.search(rf"^## {re.escape(tag)}(?![\w.-])[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m or not m.group(1).strip():
        raise Stop(f"CHANGELOG.md 에 '## {tag}' 절이 없거나 비어 있다")
    return m.group(1).strip()


def hash_table(m: dict) -> str:
    rows = [f"| 버전 | {m['version']} ({m['date']}) |", f"| 대상 | {m['game']} |"]
    for name, h in m["source"]["files"].items():
        rows += [f"| 원본 `{name}` 크기 | {h['size']:,} 바이트 |"]
        rows += [f"| 원본 `{name}` {k.upper()} | `{h[k]}` |" for k in ("crc32", "md5", "sha1", "sha256")]
    for name, h in m["result"]["files"].items():
        rows += [f"| 결과 `{name}` 크기 | {h['size']:,} 바이트 |",
                 f"| 결과 `{name}` CRC32 | `{h['crc32']}` |", f"| 결과 `{name}` SHA-256 | `{h['sha256']}` |"]
    for name, h in m["assets"].items():
        rows += [f"| 첨부 `{name}` | {h['size']:,} 바이트 · SHA-256 `{h['sha256']}` |"]
    return "\n".join(["| 항목 | 값 |", "| --- | --- |", *rows])


def same_outputs(a: Path, b: Path) -> None:
    names = sorted(p.name for p in a.iterdir())
    if names != sorted(p.name for p in b.iterdir()):
        raise Stop("두 번 빌드한 산출물 목록이 다르다")
    for name in names:
        if (a / name).read_bytes() != (b / name).read_bytes():
            raise Stop(f"재현되지 않는 빌드: 두 번 빌드한 {name} 이(가) 다르다")


def built_files(out: Path, info: dict) -> dict[str, bytes]:
    path = out / info["output"]
    return dict(P.read_zip(path)) if info["source"]["kind"] == "zip" else {info["output"]: path.read_bytes()}


def compare(expected: dict[str, bytes], actual: dict[str, bytes], what: str) -> None:
    if set(expected) != set(actual):
        raise Stop(f"{what}: 파일 목록이 다르다 {sorted(set(expected) ^ set(actual))}")
    for name in expected:
        if expected[name] != actual[name]:
            raise Stop(f"{what}: {name} 이(가) 빌드 산출물과 다르다")


def verify_ips(out: Path, info: dict, sources: list[Path], base: dict) -> None:
    """배포할 IPS zip 을 원본 사본에 적용해 빌드 결과와 대조한다."""
    files, keys = B.load_originals(sources, base)
    ips_zip = next(out / n for n in info["assets"] if n.endswith("_IPS.zip"))
    patches = dict(P.read_zip(ips_zip))
    for name in info["result"]["files"]:
        files[keys[name]] = P.apply_ips(files[keys[name]], patches[f"ips/{name}.ips"])
    compare(built_files(out, info), files, "IPS 적용")


def verify_html(out: Path, info: dict, sources: list[Path]) -> None:
    page = next(out / n for n in info["assets"] if n.endswith(".html"))
    got = html_check.run_html(page, sources)
    if not got.get("ok"):
        raise Stop(f"HTML 패처 실패: {got.get('msg')}")
    if got.get("kind") == "warn":
        raise Stop(f"HTML 패처가 경고를 냈다: {got.get('msg')}")
    if got.get("name") != info["output"]:
        raise Stop(f"HTML 패처의 파일 이름이 다르다: {got.get('name')}")
    if info["source"]["kind"] == "zip":
        tmp = out.parent / "html_result.zip"
        tmp.write_bytes(got["data"])
        actual = dict(P.read_zip(tmp))
        tmp.unlink()
    else:
        actual = {info["output"]: got["data"]}
    compare(built_files(out, info), actual, "HTML 패처")
    # HTML 의 'IPS 패치만 받기' 도 릴리즈의 IPS zip 과 같은 내용이어야 한다.
    ips_zip = next(out / n for n in info["assets"] if n.endswith("_IPS.zip"))
    tmp = out.parent / "html_ips.zip"
    tmp.write_bytes(got.get("ips", b""))
    compare(dict(P.read_zip(ips_zip)), dict(P.read_zip(tmp)), "HTML 패처의 IPS 묶음")
    tmp.unlink()


def release(a: argparse.Namespace) -> None:
    tag, dry = a.version, a.dry_run
    if not re.fullmatch(r"v\d+(\.\d+){1,3}", tag):
        raise Stop("버전 형식은 v1.0 / v0.3.5 처럼 쓴다")
    sources = [s.resolve() for s in a.source]
    for s in sources:
        if not s.is_file():
            raise Stop(f"원본이 없다: {s}")
    old = B.load_manifest()
    dist = ROOT / "work" / "dist" / tag
    work = ROOT / "work" / ("dryrun" if dry else "release") / tag

    step("저장소 상태 확인")
    problems = git_problems(tag)
    if old.get("version") == tag:
        problems.append(f"release_manifest.json 이 이미 {tag} 다")
    if dist.exists():
        problems.append(f"{dist} 가 이미 있다. 배포한 버전은 덮어쓰지 않는다")
    if not dry and not problems:
        problems += github_problems(tag)
    if problems:
        if not dry:
            raise Stop("\n".join(problems))
        for p in problems:
            print(f"  (실제 실행이면 중단) {p}")

    notes_body = changelog_section(tag)
    readme = (ROOT / "README.md").read_text(encoding="utf-8-sig")
    if readme.count(TABLE_START) != 1 or readme.count(TABLE_END) != 1 or readme.index(TABLE_START) > readme.index(TABLE_END):
        raise Stop(f"README.md 에 {TABLE_START} … {TABLE_END} 가 한 쌍 있어야 한다")
    run_check = None
    if RUN_CHECK.is_file():
        run_check = "통과"
    elif a.no_run_check:
        run_check = f"안 함: {a.no_run_check}"
    else:
        raise Stop("tools/verify_run.py 가 없다. 만들거나 --no-run-check \"사유\" 를 적는다 (노트에 남는다)")

    step("기계 검증 (tools/check_repo.py)")
    errors = check_repo.check()
    if errors:
        raise Stop("\n".join(errors[:30]))

    step("두 번 빌드해 비교")
    if work.exists():
        shutil.rmtree(work)
    out, again = work / "assets", work / "again"
    for target in (out, again):
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "build.py"), "--version", tag, "--out", str(target), "--source", *map(str, sources)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONHASHSEED": "random"})
        if proc.returncode:
            raise Stop(proc.stderr.strip() or proc.stdout.strip())
    same_outputs(out, again)
    shutil.rmtree(again)
    info = json.loads((out / "build_info.json").read_text(encoding="utf-8"))

    base = old.get("source", {}).get("files", {})
    if base:
        now = info["source"]["files"]
        changed = sorted(n for n in set(base) | set(now) if base.get(n, {}).get("sha256") != now.get(n, {}).get("sha256"))
        if changed and not a.new_base:
            raise Stop(f"원본(또는 고치는 파일 목록)이 기준과 다르다: {changed}\n기반 판이 정말 바뀌었으면 --new-base")

    step("IPS 를 원본 사본에 적용해 대조")
    verify_ips(out, info, sources, base)
    if RUN_CHECK.is_file():
        step("창 없는 실행 검증 (tools/verify_run.py)")
        proc = subprocess.run([sys.executable, "-B", str(RUN_CHECK), str(out / info["output"])], cwd=ROOT)
        if proc.returncode:
            raise Stop("실행 검증 실패")
    step("HTML 패처를 창 없는 브라우저에서 돌려 파일 단위 대조")
    verify_html(out, info, sources)

    manifest = {
        "version": tag, "date": datetime.date.today().isoformat(), "game": info["game"],
        "source": info["source"], "result": info["result"], "assets": info["assets"],
        "verification": {"reproducible_build": "통과", "ips_apply": "통과", "html_patcher": "통과", "headless_run": run_check},
    }
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"
    head, rest = readme.split(TABLE_START)
    readme_new = f"{head}{TABLE_START}\n{hash_table(manifest)}\n{TABLE_END}{rest.split(TABLE_END)[1]}"
    notes = (f"{notes_body}\n\n## 적용 방법\n`{next(n for n in info['assets'] if n.endswith('.html'))}` 를 내려받아 브라우저로 열고 "
             f"원본을 넣으면 `{info['output']}` 를 받습니다. IPS zip 은 직접 적용하려는 분용입니다.\n"
             f"아래 원본 해시와 다르면 결과를 보장하지 않습니다.\n\n## 해시\n{hash_table(manifest)}\n\n"
             f"## 자동 검증\n- 두 번 빌드 동일 · IPS 적용 결과 동일 · HTML 패처 결과 동일\n- 창 없는 실행 검증: {run_check}\n")
    notes_path = work / "release_notes.md"
    notes_path.write_text(notes, encoding="utf-8", newline="\n")
    assets = [str(out / n) for n in info["assets"]]
    title = f"{B.TITLE_KO} 한글패치 {tag}"
    flags = ["--prerelease"] if tag.startswith("v0.") else []
    gh_args = ["release", "create", tag, "--draft", "--verify-tag", "--title", title, "--notes-file", str(notes_path), *flags]

    if dry:
        (work / "release_manifest.json").write_text(manifest_text, encoding="utf-8", newline="\n")
        (work / "README.md").write_text(readme_new, encoding="utf-8", newline="\n")
        print(f"\n[dry-run] 검증 통과. 저장소는 바꾸지 않았다. 미리보기: {work}")
        print("[dry-run] 실제 실행이 할 일:")
        for cmd in ("git add release_manifest.json README.md", f'git commit -m "release {tag}"', f"git tag -a {tag}",
                    "git push origin HEAD", f"git push origin {tag}",
                    "gh " + subprocess.list2cmdline([*gh_args, *assets])):
            print("  " + cmd)
        return

    step("manifest·README 갱신, 커밋, 태그")
    dist.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(out, dist)
    assets = [str(dist / n) for n in info["assets"]]
    (ROOT / "release_manifest.json").write_text(manifest_text, encoding="utf-8", newline="\n")
    (ROOT / "README.md").write_text(readme_new, encoding="utf-8", newline="\n")
    todo = [["git", "add", "release_manifest.json", "README.md"], ["git", "commit", "-m", f"release {tag}"],
            ["git", "tag", "-a", tag, "-m", f"release {tag}"], ["git", "push", "origin", "HEAD"],
            ["git", "push", "origin", f"refs/tags/{tag}"], ["gh", *gh_args, *assets]]
    for i, cmd in enumerate(todo):
        try:
            result = run(*cmd)
        except Stop as e:
            rest_cmds = "\n".join("  " + subprocess.list2cmdline(c) for c in todo[i:])
            raise Stop(f"{e}\n원인을 고친 뒤 남은 명령을 직접 실행한다:\n{rest_cmds}") from None
    print(f"\n릴리즈 초안을 만들었다: {result.stdout.strip()}\n내용을 확인하고 게시(publish)하는 것은 사람이다.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version")
    ap.add_argument("--source", nargs="+", required=True, type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--new-base", action="store_true", help="기반 판이 바뀌어 원본 기준을 새로 잡는다")
    ap.add_argument("--no-run-check", metavar="사유", help="실행 검증을 못 하는 이유 (노트와 manifest 에 남는다)")
    try:
        release(ap.parse_args())
    except (Stop, P.PatchError, RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        print(f"\n중단: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
