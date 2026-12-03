# 에셋 모음 — 한판공방

한판공방 브라우저 게임에 쓰는 그림 에셋을 모아 두는 라이브러리입니다.

- 페이지: https://parkbeommin.github.io/game-assets/
- 저장소: https://github.com/ParkBeomMin/game-assets

원본은 Muse로 만들고, 흰 배경을 지운 뒤 잘라 웹용 WebP로 맞춥니다. 게임에서 바로 쓸 가공 파일은 `assets/`에, Muse에서 받은 원본은 `raw/`에 둡니다.

## 폴더 구조

```
raw/<game>/                 Muse에서 받은 원본 (가공하지 않음)
assets/<kind>/              투명 PNG 원본(master)과 웹용 WebP (각 300KB 이하 목표)
tools/prompts/              생성에 쓴 프롬프트 원문
tools/process_handhoard.py  한줌모아 1차 가공 스크립트
tools/add_asset.py          manifest.json에 항목을 추가하는 스크립트
manifest.json               카탈로그 (페이지가 이것을 읽어 보여 줍니다)
index.html                  에셋 모음 페이지
```

`kind`는 `boards`, `pieces`, `backgrounds`, `icons`, `ui`, `characters`처럼 종류별 폴더를 씁니다.

## 새 에셋 추가

1. 아래 공통 스타일 접미사를 붙여 Muse에서 이미지를 만듭니다.

   > Bright, soft, cute 3D casual mobile game style, clean, pastel-teal and warm-wood palette, soft studio lighting, high quality, no text, no logos, no watermark.

2. 원본을 `raw/<game>/`에 저장합니다. 파일 이름과 프롬프트 원문을 함께 남깁니다 (`tools/prompts/` 권장).
3. 흰 배경은 투명 PNG로 바꿉니다. 테두리에 흰 잔상이 남지 않게 다듬고, 필요할 때만 잘라 냅니다. 돌·말처럼 여러 개가 한 장에 있으면 개별 스프라이트로 나눕니다. 보드라면 구덩이·곳간 중심과 반지름을 비율 좌표로 메타데이터에 넣습니다.
4. 웹용 WebP를 만듭니다. 목표 용량은 파일당 300KB 이하입니다. 원본 PNG는 그대로 둡니다.
5. 카탈로그에 등록합니다.

```bash
python tools/add_asset.py \
  --id my-asset-id \
  --name-ko "한글 이름" --name-en "English name" \
  --kind board \
  --tags tag-one,tag-two \
  --style "Bright, soft, cute 3D casual mobile game style, ..." \
  --tool Muse --tool-url https://muse.ai/thread/... \
  --prompt-file tools/prompts/my-asset.txt \
  --created 2026-12-03 \
  --games handhoard \
  --file raw=raw/game/file.webp \
  --file master=assets/boards/file.png \
  --file web=assets/boards/file.webp \
  --file meta=assets/boards/file.meta.json \
  --meta-file assets/boards/file.meta.json
```

이미 있는 `id`를 고치려면 `--replace`를 붙입니다. 로컬에서 `index.html`을 열어 카드·미리보기·다운로드가 보이는지 확인한 뒤 커밋하고 푸시하면 GitHub Pages에 반영됩니다.

`board-v1`처럼 쓰지 않기로 한 원본은 `raw/`에만 남기고 `manifest.json`에는 넣지 않습니다.

## 재사용

- 게임 빌드는 `assets/…/*.webp`(웹) 또는 `assets/…/*.png`(투명 원본)를 복사해 쓰면 됩니다. 경로는 매니페스트의 `files.web.path` / `files.master.path`입니다.
- 만칼라 보드에 돌을 놓을 때는 `assets/boards/handhoard-board.meta.json`(또는 매니페스트 `meta`)의 비율 좌표를 씁니다. `cx`, `cy`는 잘린 마스터 이미지 기준 0–1이고, 구덩이 `r`은 (반지름 ÷ 이미지 너비)입니다. 곳간은 `rx`(반너비 ÷ 이미지 너비), `ry`(반높이 ÷ 이미지 높이)입니다.
- 구덩이 번호 `p0`–`p5`는 아래쪽(남쪽) 줄 왼쪽에서 오른쪽, `p6`–`p11`은 위쪽 줄을 오른쪽에서 왼쪽으로 도는 표준 Kalah 순서입니다. `store_south`는 오른쪽 곳간, `store_north`는 왼쪽 곳간입니다. 좌표가 맞는지 보려면 `assets/boards/handhoard-board-pockets.webp`를 참고하세요.

## 현재 항목

한줌모아(Handhoard) 첫 묶음 (2026-12-03, Muse).

| id | 종류 | 설명 |
| --- | --- | --- |
| `handhoard-board` | board | 빈 나무 만칼라 보드, 6+6 구덩이, 양끝 곳간 |
| `handhoard-pebbles` | piece | 파스텔 돌 5개가 한 장에 있는 시트 |
| `handhoard-pebble-pink` 외 4개 | piece | 분홍·청록·노랑·보라·살구 개별 스프라이트 |
| `handhoard-background` | background | 9:16 파스텔 청록 배경 |
| `handhoard-icon` | icon | 둥근 사각 앱 아이콘 |

`raw/handhoard/board-v1.webp`는 구덩이가 5개로 나온 실패작이라 카탈로그에 없습니다.

알꿰기(Threadrow) 묶음 (2026-12-03).

| id | 종류 | 설명 |
| --- | --- | --- |
| `threadrow-rack` | board | 빈 나무 구슬 랙, 막대 7개, 구멍 없음 (6줄 좌표는 메타데이터) |
| `threadrow-bead-a` | piece | 감색(persimmon) 둥근 구슬, 가운데 구멍 |
| `threadrow-bead-b` | piece | 남색(indigo) 바이콘 구슬 |
| `threadrow-background` | background | 한지 질감 배경 (찢긴 가장자리는 가운데를 잘라 씀) |
| `threadrow-icon` | icon | 둥근 사각 앱 아이콘 |

`raw/threadrow/rack-v1.webp`는 막대마다 구멍이 5개로 나와 6줄 게임과 맞지 않아 카탈로그에 없습니다.

