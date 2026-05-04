# YouTube Subtitle Translator Launcher

Chrome에서 현재 보고 있는 YouTube URL을 로컬 `YouTube Subtitle Translator.exe`로 보내는 런처 확장프로그램입니다.

## 사용 전 준비

1. 먼저 루트 폴더의 `register_yst_protocol.bat`을 실행합니다.
2. Windows가 보안 확인을 띄우면 허용합니다.
3. Chrome에서 `chrome://extensions`를 엽니다.
4. `개발자 모드`를 켭니다.
5. `압축해제된 확장 프로그램을 로드합니다`를 누르고 `chrome-extension` 폴더를 선택합니다.

## 사용법

1. YouTube 영상 페이지를 엽니다.
2. 확장프로그램 아이콘을 누릅니다.
3. `현재 URL을 로컬 앱으로 열기`를 누릅니다.
4. Chrome이 외부 앱 실행 확인창을 띄우면 허용합니다.
5. 로컬 앱이 열리면서 YouTube URL 입력칸에 현재 URL이 자동 입력됩니다.

## 구조

- Chrome 확장프로그램은 자막을 직접 가져오지 않습니다.
- 자막 추출, 번역, TXT/SRT export는 로컬 Python/Windows 앱이 처리합니다.
- 연결 방식은 Windows 커스텀 프로토콜 `yst://`입니다.
