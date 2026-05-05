# YouTube Subtitle Aligner

YouTube 자막을 가져와 세그먼트 정렬 정보를 유지한 채 TXT/SRT로 내보내기 위한 로컬 데스크톱 도구입니다.

현재 MVP 범위에서 구현됨:
- YouTube URL에서 video ID 추출
- 사용 가능한 자막 트랙 조회
- 수동 자막 우선, 없으면 자동 생성 자막 선택
- raw cue / sentence grouped / plain text 처리
- 선택 시간 범위 필터
- batch 기반 한국어 번역 옵션
- TXT / SRT export
- PySide6 GUI에서 트랙 조회, 실행, 상태 로그, 진행률, 중단, 미리보기
- mock 기반 테스트 9개
- MBC 퍼플 계열 테마 적용

## 핵심 설계 원칙

- 번역 품질보다 세그먼트 정렬 추적성을 우선합니다.
- 모든 출력은 공통 intermediate segment 모델에서 생성합니다.
- 원본 자막 텍스트는 `source_text_raw`에 항상 보존합니다.
- 한국어 텍스트는 별도 필드로 유지하고, export 시 레이아웃만 달라집니다.

## 폴더 구조

```text
src/yt_subtitle_aligner/
  app.py
  __main__.py
  core/
    errors.py
    models.py
    text.py
    timecode.py
    url_utils.py
  exporters/
    base.py
    factory.py
    srt_exporter.py
    txt_exporter.py
  config/
    settings.py
  gui/
    main_window.py
  services/
    fetcher.py
    pipeline.py
    processing.py
    translation.py
tests/
samples/
  exports/
config.example.json
requirements.txt
```

## 설치

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 기존 ZIP 사용자 업데이트

이미 `YouTube Subtitle Translator Package` 폴더를 받아 사용 중인 사람은
`YouTube Subtitle Translator Updater.exe` 하나만 기존 패키지 폴더 안에 넣고 실행하면 됩니다.

업데이트 exe는 최신 패키지 ZIP을 내부에 포함하고 있어 GitHub나 인터넷 연결 없이 기존 폴더를 덮어씁니다.
`exports`, `config.json`, Gemini 사용량 기록, 번역 캐시, 사용자 설정은 보존됩니다.

자세한 순서는 [update-guide.txt](update-guide.txt)를 참고하세요.

## 설정

기본적으로 `config.json`이 없으면 내장 기본값을 사용합니다.

원하면 [config.example.json](config.example.json)을 `config.json`으로 복사해 다음 값을 조정할 수 있습니다.

- sentence grouping 임계값
- 번역 provider
- 기본 출력 포맷 / 출력 모드 / 번역 모드

기본 번역 provider는 `google`입니다.
네트워크 의존성을 피하고 싶으면 `mock`으로 바꿀 수 있습니다.

## 고품질 Gemini 번역 모드

기본 무료 번역은 별도 설정 없이 계속 사용할 수 있습니다.
문맥을 더 잘 반영한 번역이 필요하면 앱 화면의 `번역 엔진`에서 `고품질 Gemini`를 선택합니다.

1. `무료 Gemini API 키 받기`를 눌러 Google AI Studio API 키 페이지를 엽니다.
2. 본인 Google 계정으로 API 키를 만든 뒤 복사합니다.
3. 앱의 `Gemini 키` 칸에 붙여넣습니다.
4. 번역 모드를 `한국어` 또는 `원문-한국어 병기`로 두고 실행합니다.

Gemini API 무료 tier는 Google 정책과 사용량 제한을 따릅니다. 키가 없거나 제한에 걸리면 기존 기본 번역을 사용하세요.
앱은 오늘 이 프로그램에서 Gemini로 보낸 추정 글자 수를 로컬에 기록하고, 설정된 안전 예산 대비 남은 분량을 화면에 보여줍니다.
실제 Google 계정 quota를 직접 조회하는 값은 아니므로 AI Studio의 사용량/제한 화면과 다를 수 있습니다.
긴 자막은 한 번에 보내지 않고 여러 묶음으로 자동 분할해 번역합니다.

## 실행

가장 간단한 방법:

```powershell
python run_app.py
```

또는 Windows에서:

```powershell
.\run_app.bat
```

기존 방식:

```powershell
python -m yt_subtitle_aligner
```

또는 `src` 기반 실행:

```powershell
$env:PYTHONPATH="src"
python -m yt_subtitle_aligner
```

## 테스트

가장 간단한 방법:

```powershell
python run_tests.py
```

또는:

```powershell
.\run_tests.bat
```

기존 방식:

```powershell
$env:PYTHONPATH="src"
pytest
```

## 현재 export 지원 내용

- 형식: `.txt`, `.srt`
- translation mode:
  - `source_only`
  - `korean_only`
  - `bilingual_source_ko`
- output mode:
  - `raw_cue`
  - `sentence_grouped`
  - `plain_text`

`sentence_grouped` 모드에서는 `source cue ids`가 함께 출력됩니다.

`plain_text + srt` 조합은 SRT 형식 특성상 시간 라인은 유지되고, 본문만 최소 텍스트 형태로 출력됩니다.

## GUI 사용 순서

1. YouTube URL 입력
2. `자막 불러오기` 클릭
3. 자막 트랙 선택
4. 출력 모드:
기본 자막 형식 / 문장끼리 합치기 / 본문 전체
5. 번역 모드:
원문 / 한국어 / 원문-한국어 병기
6. 포맷 선택
7. 필요하면 시작/종료 시간 입력
8. 출력 폴더 선택
9. `실행` 클릭
10. 진행률 바와 로그 확인
11. 필요하면 `중단` 클릭

## 처리 규칙

- 원본 자막은 `source_text_raw`에 유지됩니다.
- 화면 표시/출력용 텍스트는 공백과 줄바꿈만 가볍게 정리한 `source_text_display`를 사용합니다.
- 의미를 바꾸는 STT 자동 보정은 넣지 않았습니다.
- 시간 범위 필터는 cue 경계 보존을 위해 겹치는 세그먼트를 포함합니다.
- sentence grouping은 gap / duration / char 수 / 문장부호를 이용한 실용적 heuristic입니다.
- 번역은 여러 세그먼트를 묶는 batch 방식으로 처리해 긴 영상에서 속도를 줄였습니다.
- raw cue / plain text 번역은 먼저 문장 단위로 잠시 묶어 문맥을 반영한 뒤, 다시 원래 cue 경계에 맞게 분배합니다.
- 중단 버튼은 현재 단계가 끝나는 즉시 작업을 멈추는 cooperative cancel 방식입니다.

## 배포

배포용 파일은 로컬 빌드 후 `dist/YouTube Subtitle Translator Package.zip`에 생성됩니다.
GitHub 릴리즈에 이 ZIP을 첨부하면 설치된 앱이 자동 업데이트 대상으로 인식합니다.
