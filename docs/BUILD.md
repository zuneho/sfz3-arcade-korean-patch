# 빌드와 릴리즈

원본 ZIP 4개와 한글 ZIP 4개는 저장소 밖에 보관한다: `RetroArch\work\sfz3_base\stock`, `…\korean`.

```powershell
$K="D:\SteamLibrary\steamapps\common\RetroArch\work\sfz3_base"
python release.py v0.9 --korean "$K\korean" --source "$K\stock\sfz3j.zip" "$K\stock\sfz3up.zip" "$K\stock\sfz3dup.zip" "$K\stock\sfz3exj.zip" --dry-run
```

## arcadepatches 에 새 rc 가 나오면
1. 키트(`apply.py … --platform fbneo`)로 새 원본 ZIP 을 만든다.
2. `python tools/port.py up|dup <지금 한글 zip> <지금 원본 zip> <새 원본 zip> <새 한글 zip>`
3. 화면 확인: 대사, ISM 선택·대전 화면 표시, 지명판. 더블 어퍼는 port.py 의 구간 목록이 새 판에도 맞는지 본다.
4. 새 대사·캐릭터가 있으면 번역을 추가한다(지금은 글자를 롬에 넣는 빌더가 없어 따로 작업해야 한다).
5. `stock`·`korean` 을 새 것으로 바꾸고(옛 것은 버전 폴더로 보관), `build.py` 의 SETS·`meta/cards.json`·CHANGELOG 를 고친 뒤 `release.py <새 버전> … --new-base`.
