# 빌드와 릴리즈

필요한 것: Python 3.10+, git, gh(로그인), Edge 또는 Chrome. 추가 파이썬 패키지는 없습니다.

## 새 게임에 적용
1. 이 폴더를 통째로 새 프로젝트로 복사합니다 (숨김 파일 `.gitignore` `.gitattributes` `.github` 포함).
   조사 단계에서는 만들지 않습니다. 착수하기로 하면 **샘플 패치 전에** 비공개 원격 저장소에 올리고 조사 기록을 `docs/TECHNICAL.md` 에 담습니다. 저장소 생성은 사용자 승인 후에 합니다.
   ```bash
   git init -b main
   git add .
   python tools/check_repo.py
   git commit -m "start from korean-patch-repo template"
   gh repo create <게임>-<기종>-korean-patch --private --source . --push
   ```
   이후 작업한 날마다 커밋하고 push 합니다. `work/` 는 올라가지 않으므로, 다시 만들 수 없는 것은 `work/` 에만 두지 않습니다.
2. `build.py` 의 `[게임별 1]` 설정(HTML 화면의 색·소개 포함), `[게임별 2]` `encode`, `[게임별 3]` `patch_files` 를 채웁니다.
3. `meta/strings.json` 에 위치를, `translation/*.jsonl` 에 번역을 넣습니다.
   - `{"id":"menu/001","file":"rom.u5","offset":4660,"max_bytes":16,"pad":0}` (그대로 둘 항목은 `"keep": true`)
   - `{"id":"menu/001","tgt":"시작"}` — 일본어 원문은 `work/` 에만 둡니다.
   - 직접 그린 한글 타일·이미지(와 그 편집 원본)는 `art/` 에 넣고, `patch_files` 가 거기서 읽습니다. 원본 게임 그림의 픽셀이 섞인 파일은 넣지 않고 `work/` 에 둡니다.
4. `html/poster.png`(선택), `html/shots/`(한글 플레이 화면 2~3장)를 넣습니다.
5. 창 없는 실행 검증을 `tools/verify_run.py <결과 파일>` 로 만듭니다 (실패 시 종료 코드 1).
6. README · RIGHTS · CHANGELOG 의 `< >` 를 채웁니다.

## 명령
```bash
python tools/check_repo.py                                   # 원본 없이 하는 검사
python build.py --source <원본> [<추가 zip>]                  # work/out/
python release.py v0.1 --source <원본> --dry-run             # 저장소·GitHub 를 바꾸지 않음
python release.py v0.1 --source <원본>                       # 릴리즈 '초안'까지
```
- 실행 검증이 없으면 `--no-run-check "사유"`. 기반 판이 바뀌면 `--new-base`.
- 브라우저를 못 찾으면 환경변수 `PATCH_BROWSER` 에 경로를 지정합니다.
- 실행 검증 호스트는 `tools/lrhost.py` 입니다. 코어 경로는 장비마다 다르므로 `verify_run.py` 는 환경변수 `PATCH_CORE` 를 받게 만듭니다. macOS 에서는 아직 돌려 보지 않았습니다.
- 게시(publish), 저장소 생성, 공개 전환은 사람이 정합니다.

## 마무리: 다시 받아 만들 수 있는지 확인하고 지운다
1. 새 폴더에 `git clone` 해서 `python build.py --source <원본>` 을 돌립니다.
2. 결과 파일의 SHA-256 이 `release_manifest.json` 의 `result` 와 같은지 봅니다. 다르면 빠진 것이 저장소 밖에 있는 것이므로 아무것도 지우지 않습니다.
3. 같으면 임시 폴더, 롬 사본, 화면 캡처, `work/` 를 묻지 않고 지웁니다.

다시 만들 때 저장소 밖에서 필요한 것은 원본 게임(해시는 manifest), Python, git, 브라우저입니다. 그 밖의 도구(실행 검증 호스트 포함)는 `tools/` 에 넣습니다. 글꼴은 올리지 않으므로, 만든 한글 그림을 `art/` 에 넣고 빌드는 글꼴 없이 그 그림을 쓰게 합니다.

## 제한
- IPS 만 만듭니다. 16 MiB 를 넘는 파일(디스크 이미지 등)은 xdelta 나 설치 exe 가 필요합니다.
- 원본 ZIP 안의 중첩 ZIP, ZIP64, 암호 ZIP 은 지원하지 않습니다.
- IPS 는 위치가 옮겨진 원본 데이터를 "새 바이트"로 담습니다. 데이터를 재배치하는 패치는 배포 전에 패치 내용을 확인합니다.
