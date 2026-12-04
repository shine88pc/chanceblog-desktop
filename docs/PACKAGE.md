# 설치 파일·휴대용 압축 파일(Package) — 만들기·구성·점검 (개발자용)

**코드 서명 없음 — 처음 실행할 때 윈도 경고(SmartScreen)가 뜰 수 있습니다**

> 정정(1.0.0): 바로 아래 첫 문단에는 2026-11-11 의 '개인 PC 제한 시험용 Package' 때 쓴 말('시험용 빌드와 시험지를 준비하는 것이다'·'제안은 … 통과한 뒤에만 한다')이 남아 있다. 1.0.0 은 이 도구로 만든 설치 파일과 휴대용 압축 파일이 공개 릴리스로 나가므로 그 말은 더는 사실이 아니다. 제목과 맨 위 굵은 줄은 점검표([`V1_RELEASE_CHECKLIST.md`](V1_RELEASE_CHECKLIST.md)) D05 로 고쳤고, 본문의 나머지 낡은 곳(자동 업데이트·아이콘·예시 파일 이름)은 같은 점검표의 D06에서 D09 가 고친다. 릴리스 흐름은 [`RELEASE.md`](RELEASE.md) 에 있다.

운영자 2026-11-11 결정 8·9항에 따라 첫 Package 를 **재현 가능하게 만드는 도구**(`packaging/`)와 그 사용법을 적는다. 운영자가 개인 PC 에서 직접 해 보는 순서는 [`PERSONAL_PC_TEST.md`](PERSONAL_PC_TEST.md) 에 있다. 이 문서와 도구는 Package 를 **제안**하는 것이 아니라 시험용 빌드와 시험지를 준비하는 것이다 — 제안은 운영자의 Package Gate 12항목(H1 수정·H2 제거·H3 외부 Write 완전 비활성·M3 Secret 저장 방지·표준 사용자 실행·다른 일반 계정 데이터 접근 차단·Backup Secret 0·Log Secret 0·Credential 사용자 범위 확인·SHA-256 제공·외부 게시 0 증명·전체 시험과 독립 검증)를 모두 통과한 뒤에만 한다. **NET 갈래(D-722)부터 'H3 외부 Write 완전 비활성'·'외부 게시 0 증명' 의 기대값은 '스위치 모두 꺼짐' 에서 '승인받은 스위치만 켜짐'(출하 표 `packaging/pkgcommon.py` 의 `SHIPPED_OPEN_SWITCHES`)으로 일반화됐다** — 출하 표가 비어 있던 1.0.0 은 켜진 것 0 이 통과 조건이었고, 켜기 묶음(D-950)부터는 승인받은 이름이 표에 오른 만큼만 켜져 있어야 통과한다(지금 표의 이름은 `docs/SECURITY.md` 의 스위치 표에서 출하 값이 `True` 인 것과 같다). 스위치를 켜는 변경은 상수 한 줄 + 출하 표 한 줄이고 갈래마다 새 번호 승인을 받는다. 결정 기록은 D-400 이후다.

## 1. 무엇이고 무엇이 아닌가

- **한 폴더(`--onedir`) 휴대용 묶음**이다: 압축을 풀어 `ChanceBlogDesktop.exe` 를 열면 된다. 설치 프로그램·시작 메뉴 항목·레지스트리 기록·자동 업데이트·서비스 등록이 **없다**. 지우려면 폴더(와 데이터 폴더·자격 증명 항목)만 지우면 된다(§9).
- **화면(GUI) 전용**이다. 시작 파일 `packaging/gui_entry.py` 는 명령줄 부명령(`publish-pages`·`doctor`·`keys` …)과 `--yes` 계열 옵션을 열지 않는다. 인자가 오면 값을 되풀이하지 않는 고정 문장으로 거절하고 종료 코드 2 로 끝낸다. 개발자용 명령줄은 **소스 실행**(`python -m chanceblog_desktop …`)에서만 쓴다.
- **서명이 없다**(코드 서명 인증서를 사지 않았다 — D-05). 그래서 Windows SmartScreen 의 파란 경고가 처음 한 번 뜰 수 있고, 스마트 앱 컨트롤이 켜져 있는 PC 에서는 막힐 수 있다(§10).
- 키·토큰·사용자 데이터를 **담지 않는다**. 키는 Windows 자격 증명 관리자에만 저장되고 데이터는 사용자별 `%LOCALAPPDATA%\ChanceblogDesktop` 에만 생긴다(폴더 이름은 운영자 결정으로 유지 — 소문자 b).
- 앱 코드(`src/`)는 거의 고치지 않고 묶는다. 이 묶음이 앱에 더한 것은 '정보' 카드의 커밋 앞 7자리와 미서명 표시 한 줄뿐이다 — `ui/core/version.py` 가 묶음 안 정보 파일을 읽고, 카드를 만드는 `ui/core/settings_view.py`·`ui/qt/screens.py` 에 작은 변경이 이어진다(세 파일, D-401).

## 2. 만드는 방법

조건: Windows 10/11 64비트(다른 운영체제에서는 빌드가 처음에 거절한다), Python 3.12(64비트), **깨끗한 작업 트리**(커밋되지 않은 변경·새 파일이 없어야 하고, 빌드 입력 폴더 `src`·`vendor`·`packaging` 안에 git 이 무시하는 파일도 없어야 한다 — 있으면 빌드가 거절한다. 바이트코드 캐시는 괜찮다. git 설정(`status.showUntrackedFiles`)이나 `skip-worktree`·`assume-unchanged` 표시로 `git status` 에 안 보이게 가려진 변경도 거절한다 — 입력 폴더의 실제 파일 목록을 `git ls-files` 와 대조한다, D-441), 잠금 파일의 도구가 정확한 버전으로 설치된 환경. **가상환경은 저장소 밖에 만든다** — 저장소 안에 만들면(`.venv-package` 처럼 git 이 무시하지 않는 이름) 깨끗한 작업 트리 검사에 걸려 거절된다. 아래 `..` 는 저장소 폴더의 부모이고 명령은 저장소 맨 위 폴더에서 친다(D-417).

```text
python -m venv ..\chanceblog-package-venv
..\chanceblog-package-venv\Scripts\python -m pip install -r packaging/requirements-package.txt
..\chanceblog-package-venv\Scripts\python packaging/build_package.py
```

| 옵션 | 뜻 |
|---|---|
| `--out-dir 폴더` | 출력 폴더(기본: 저장소의 `dist/package` — git 이 무시하는 곳). 저장소 자신·저장소를 품은 폴더·드라이브 맨 위(다른 드라이브 포함)·빌드 입력 폴더(`src`·`vendor`·`packaging`)와 `.git` 안·git 이 무시하지 않는 저장소 안 폴더는 거절한다. 경로의 이름이 공백이나 점으로 끝나거나(윈도가 그 글자를 지워 다른 폴더가 된다)·쓸 수 없는 글자(꺾쇠·따옴표·세로줄·물음표·별표·콜론·제어 문자)가 있거나·예약 이름(`CON`·`NUL`·`COM1` 등)이거나·경로 전체가 130자를 넘으면 거절 문장으로 알린다(D-440). 이미 있는 폴더가 비어 있지 않은데 이 도구의 표지 파일(`.chanceblog-package-out`)이 없으면 아무것도 지우지 않고 거절한다(이미 있는 파일 경로도 거절 — 옛 도구가 만든 폴더는 표지가 없으니 새 폴더를 쓴다). 지우는 곳은 표지가 있는 폴더 안의 `work`·`spec`·`dist`·`bundle`·`release` 뿐이다 |
| `--skip-scan` | Windows Defender 읽기 전용 검사를 건너뛴다(정보 파일에 '검사 안 함'으로 적힌다) |
| `--allow-missing-gate` | 외부 쓰기 관문(`chanceblog_desktop.capabilities`) 모듈이 **아직 없는** 소스로 **시험 빌드**를 만든다 — **압축 파일·묶음 폴더 이름에 `TESTBUILD` 가 붙고**(`ChanceBlogDesktop-0.1.0-preview.1-TESTBUILD-win64.zip`) 정보 파일(안·밖) 맨 위 배너·Build 방법·자가 점검 줄·윈도 버전 정보·화면 '정보' 카드에도 시험 빌드라고 적히며 `release_eligible` 이 거짓이다(D-416). 넘기는 것은 '모듈이 **없음**' 하나뿐이다 — 모듈은 있는데 열려 있거나(`True`) 안에서 가져오기가 실패하는 경우는 이 옵션으로도 넘기지 않는다(D-419). 모듈 소스가 있는 소스에 이 옵션을 붙이면 아무 효과가 없고 정식 빌드가 된다 |

순서(스크립트가 한 줄씩 알린다): ① 작업 트리·잠금 파일·VERSION 확인 → ② PyInstaller(`--onedir --windowed`, `--python-option "X utf8"`, 앱이 쓰지 않는 `--exclude-module PySide6.QtNetwork`, GUI 전용 시작 파일, 윈도 버전 정보 파일) → ③ 실행 파일 **옆**에 `vendor/`·`VERSION`·`LICENSES/` 배치 → 묶음 점검(PyInstaller 가 남긴 묶음 목록의 모든 DLL·확장 모듈이 이 가상환경·기본 Python·Windows 폴더에서 왔는지, 앱이 쓰지 않는 네트워크 부품 — QtNetwork 모듈·TLS 플러그인·`-x64` OpenSSL — 이 없는지, 비밀 모양 이름·글과 앱이 정의한 사용자 데이터 파일 이름(보관함·설정·백업 표지와 그 `.bak`·`.tmp` 사본 — D-446)이 없는지; 어긋나면 거절 — D-415) → ④ 묶음 안 `PACKAGE_INFO.*` → ⑤ 묶음 실행 파일의 `--selftest`(**실패하면 압축 파일과 정보 파일을 만들지 않는다**) → ⑥ 결정적 zip → ⑦ 압축 파일 옆 `PACKAGE_INFO.*`·`SHA256SUMS`(+ 읽기 전용 악성코드 검사) → ⑧ 요약.

산출물(출력 폴더의 `release`): 압축 파일 `ChanceBlogDesktop-0.1.0-preview.1-win64.zip`(시험 빌드는 `ChanceBlogDesktop-0.1.0-preview.1-TESTBUILD-win64.zip`), `SHA256SUMS`, `PACKAGE_INFO.md`, `PACKAGE_INFO.json`. **이 넷만** 밖으로 내보낸다(빌드 로그 `build.log`·`work`·`spec` 에는 이 PC 의 경로가 들어 있어 내보내지 않는다).

경로 가정을 코드로 고치지 않았다: 앱은 `vendor/`(`core.py`)와 `VERSION`(`ui/core/version.py`)을 **실행 파일 옆**에서 찾는다(PyInstaller 6 의 `_internal` 안 모듈 위치에서 계산). 빌드가 정확히 그 자리에 놓고, `--selftest` 가 '앱이 찾는 자리와 실제 자리가 같은가'를 확인한다. 없으면 `No module named pipeline` 으로 시작하지 못한다(조사에서 확인).

## 3. 산출물 구성

압축을 풀면 폴더 하나(`ChanceBlogDesktop-0.1.0-preview.1`)가 생긴다. 데이터 폴더 `ChanceblogDesktop` 과 이름이 달라 같은 곳에 풀어도 겹치지 않는다.

| 위치 | 내용 |
|---|---|
| `ChanceBlogDesktop.exe` | 시작 파일과 앱 코드(컴파일된 `chanceblog_desktop`·`gui_entry`·`pkgcommon` 이 이 파일 안에 있다 — 창 없음, 더블클릭용, 일반 사용자 권한 `asInvoker`, 서명 없음) |
| `_internal/` | PyInstaller 가 모은 Python 런타임(`python312.dll`·표준 모듈 `.pyd`)·PySide6(Qt DLL·플러그인: `platforms/qwindows.dll`·`imageformats/qjpeg·qwebp·qsvg`) — 전부 별개 파일이다 |
| `vendor/` | chanceblog 에서 한 글자도 바꾸지 않고 가져온 파일(`VENDOR.json` 해시와 같다) |
| `VERSION` | 버전 번호 한 줄(줄 끝 LF) |
| `LICENSES/` | `LGPL-3.0.txt`·`GPL-3.0.txt`·`PYTHON-LICENSE.txt`·`PYINSTALLER-COPYING.txt`·`THIRD_PARTY_NOTICES.md`·`LICENSE.txt`(앱 자체의 라이선스 — 저장소 맨 위 `LICENSE` 를 바이트 그대로 복사) |
| `PACKAGE_INFO.md`·`PACKAGE_INFO.json` | 묶음 안 사본(§4) |

## 4. 정보 파일 — 운영자가 요구한 여덟 가지

`packaging/make_manifest.py` 가 만든다. **두 갈래**다 — 같은 입력이면 같은 바이트의 압축 파일이 나오게 하려고 묶음 안 사본에는 시계·압축 파일 해시·검사 결과를 넣지 않는다.

| 갈래 | 어디에 | 더 들어 있는 것 |
|---|---|---|
| inner | 묶음 폴더 안 | 아래 여덟 가지 중 시계가 없는 것 + 묶음 안 모든 파일의 SHA-256 목록(`files`). 화면 '정보' 카드와 `--selftest` 가 읽는다 |
| outer | 압축 파일 옆 | inner + 압축 파일의 SHA-256·크기, Defender 읽기 전용 검사 결과(또는 '검사 안 함 — 이유'), 만든 시각, 자가 점검 결과, `release_eligible` |

여덟 가지: ① **Version**(`VERSION` 과 같은 `1.0.0`) ② **Git Commit**(전체 해시·트리 해시·작업 트리가 깨끗한지·커밋 시각) ③ **SHA-256**(압축 파일과 묶음 안 모든 파일) ④ **Dependency 목록**(`pip freeze` 모양의 정확한 버전·역할·라이선스 표기·설치 내용 지문) ⑤ **Build 방법**(재현 명령 그대로·환경 변수) ⑥ **Malware 검사 결과** ⑦ **서명 여부**(실행 파일의 Authenticode 보안 디렉터리를 읽어 '미서명'을 사실로 확인) ⑧ **SmartScreen 예상 동작**. 맨 위에 굵게 '코드 서명 없음 — 처음 실행할 때 윈도 경고(SmartScreen)가 뜰 수 있습니다' 가 있다. `SHA256SUMS` 는 `sha256sum -c` 로 확인할 수 있는 한 줄(`<해시>  <압축 파일 이름>`)이다. **시험 빌드**(`--allow-missing-gate`)면 두 사본 모두 `trial` 이 참이고 맨 위 배너가 '이 빌드는 시험 빌드(TESTBUILD)입니다' 로 시작하며 Build 방법에 `--allow-missing-gate` 명령 한 줄이 적히고, 밖 사본의 자가 점검 줄은 '허용된 관문 실패 1' 을 숫자에서 빼지 않고 따로 적는다(D-416).

**악성코드 검사**: 이 PC 의 Windows Defender 가 쓸 수 있으면 `MpCmdRun.exe -Scan -ScanType 3 -File <대상> -DisableRemediation`(읽기 전용 — 치료·격리·삭제를 끈다)로 압축 파일과 묶음 폴더를 검사하고 종료 코드·엔진·서명 정의 버전·시각을 적는다. 서비스가 꺼져 있거나 도구가 없으면 `검사 안 함 — 이유` 로 정직하게 적는다. 시스템·보안 설정은 바꾸지 않는다. 운영자 개인 PC 의 직접 검사는 시험지 0단계다.

**화면 '정보' 카드**: 묶음 안 `PACKAGE_INFO.json` 이 있고 `version` 이 `VERSION` 과 같고 `channel` 이 `stable`·`rc`·`dev` 중 하나(버전 모양에서 만든 이름 — 정식 `X.Y.Z` 는 `stable`, 후보 `X.Y.Z-rc.N` 은 `rc`, 그 밖은 `dev`)이고 `signing.signed` 가 `false` 이면 `버전 v1.0.0 · 커밋 abc1234` 와 `코드 서명 없음` 한 줄이 보인다. 파일 안의 글을 그대로 보이지 않는다(커밋은 40자리 16진수일 때만 앞 7자리, 안내 문장은 코드의 고정 문장). 파일이 없거나 틀리면 이 두 줄은 더하지 않는다(개발 화면은 버전 한 줄 그대로). 이와 따로 정보 카드에는 늘 '열려 있는 인터넷 기능' 한 줄이 있다 — 켜진 스위치가 없는 판(지금의 모든 판)은 `이 버전에서 열려 있는 인터넷 기능: 없음` 이고, 열려 있으면 그 기능의 이름이 줄에 나온다(접힌 진단 정보에는 실행 때 읽은 스위치 이름 그대로 `open_switches: …`). 빌드 도구는 켜진 채 출하하는 스위치(출하 표 `SHIPPED_OPEN_SWITCHES`)의 정렬된 이름을 `PACKAGE_INFO.json` 의 선택 칸 `open_switches` 에 적고(`schema` 는 1 그대로, 지금은 빈 목록), 지금 열려 있는 스위치가 그 목록과 다르면 카드에 `묶음 정보와 다르게 열려 있어요. 알려 주세요` 한 줄이 더해진다.

## 5. 결정적(재현 가능한) 빌드

같은 커밋·같은 잠금 파일의 도구·같은 Python 이고 **묶음에 들어가는 DLL 이 같은 곳(이 가상환경·기본 Python·Windows 폴더)에서 오면** 같은 압축 파일이 나오게 최선을 다했다. 독립 검증이 찾은 틈: 빌드 PC 의 PATH 에 따라 묶음이 달라졌다 — PyInstaller 의 Qt 훅이 앱이 쓰지 않는 QtNetwork 용 OpenSSL `-x64` DLL 을 PATH 에서 처음 찾은 폴더(이 PC 에서는 Git for Windows 나 사내 프로그램 폴더)에서 가져와 묶음에 넣었다. 그래서 ① 앱이 쓰지 않는 `PySide6.QtNetwork` 를 PyInstaller 에서 빼고 ② 묶음 목록의 모든 DLL·확장 모듈의 출처가 허용된 뿌리인지 빌드가 확인해 어긋나면 거절하며 ③ 앱이 쓰지 않는 네트워크 부품이 묶음에 있으면 거절한다(D-415 — PATH 가 다른 두 셸에서 빌드한 압축 파일 비교 측정값도 거기에 있다). 쓴 방법: 환경 변수 `PYTHONHASHSEED=0`·`SOURCE_DATE_EPOCH=<커밋 시각>`·`PYTHONUTF8=1`·`PYTHONDONTWRITEBYTECODE=1`(PyInstaller 를 부를 때), PyInstaller `--clean`, zip 은 항목을 경로 순으로 쓰고 모든 항목의 시각을 커밋 시각(UTC, 2초 단위)으로·속성과 압축 수준(9)을 고정, 묶음 안 정보 파일에 시계를 넣지 않음, `vendor/`·라이선스 전문은 바이트 그대로 복사(`.gitattributes` 의 `-text`). 같은 입력으로 두 번 만들어 비교한 결과와 남은 차이는 결정 기록과 작업 보고서에 있다. **한계**: 다른 PC 에서 같은 해시가 나오는지는 시험하지 못했다(Windows 시스템 폴더의 DLL 버전·zlib·Python 패치 버전이 다르면 달라질 수 있다 — 출처 확인은 '어느 폴더에서 왔는가' 만 본다). 정보 파일에 zlib 버전·Python 버전·도구 버전을 적어 차이를 설명할 수 있게 했다.

의존성 잠금 `packaging/requirements-package.txt` 는 정확한 버전(`==`)만 쓴다. 설치된 버전이 다르면 빌드가 거절한다. **배포 파일(wheel)의 `--hash` 는 담지 못했다**(이 파일을 만든 PC 에서 네트워크를 쓰지 않았다) — 네트워크가 있는 곳에서 `python -m pip hash` 나 `pip-compile --generate-hashes` 로 해시를 더하면 `--require-hashes` 로 설치할 수 있다. 대신 설치된 배포본의 `RECORD`(파일 경로·해시 목록)를 요약한 **설치 내용 지문**을 `PACKAGE_INFO.json` 에 적는다.

## 6. 자가 점검 `--selftest`

숨은 옵션이다(정확히 `ChanceBlogDesktop.exe --selftest` 한 단어일 때만 — 다른 인자는 모두 거절). 창 없는 실행 파일이라 콘솔에서 열면 그 콘솔에 쓰고, 더블클릭이면 메시지 상자로 보인다. 파일로 받으려면 `ChanceBlogDesktop.exe --selftest > 결과.txt`. 종료 코드 0 이 정상이다. **데이터 폴더를 만들지 않으려고** 점검 안에서만 `LOCALAPPDATA` 를 임시 폴더로 바꾸고 `.pyc` 를 쓰지 않으며, 끝에 그 폴더가 비어 있는지 확인한다. 묶음(frozen)에서는 건너뜀도 실패로 센다.

| 이름 | 확인하는 것 |
|---|---|
| `utf8_mode` | 파이썬 UTF-8 모드(빌드 옵션 `X utf8`) — 묶음 실행 파일은 `PYTHONUTF8` 환경 변수를 무시하므로 옵션으로 켠다(cp949 인코딩 오류 방지) |
| `version_file` | `VERSION` 이 앱이 찾는 자리(실행 파일 옆)에 있고 번호 모양이며 정보 파일의 버전과 같다 |
| `package_info` | `PACKAGE_INFO.json`·`.md` 가 있고 채널·미서명·`trial`(참·거짓)·커밋 40자리·깨끗함·문구·파일 목록이 맞다 |
| `file_hashes` | 정보 파일의 파일별 SHA-256 목록과 실제 파일이 모두 같다(압축 해제 실패·백신 격리로 빠진 파일을 찾는다) |
| `licenses` | `LICENSES/` 의 여섯 파일이 있고 LGPL·GPL 전문, 앱 자체의 라이선스(MIT)와 고지문의 핵심 문장이 있다 |
| `vendor_core` | 앱이 찾는 `vendor/` 자리가 실제 자리와 같고 `VENDOR.json` 해시가 같고 모듈이 불러와지며 그 파일들이 쓰는 표준 모듈이 묶음에 있다 |
| `capabilities` | 소스 상수 스위치 아홉(외부 쓰기 `EXTERNAL_WRITE`·Blogger 입력 `BLOGGER_OAUTH_INPUT`·인터넷 접속 여섯 `NET_UPDATE_CHECK`·`NET_PAGES_SITE`·`PAGES_BRANCH_PUSH`·`NET_BLOGGER_OAUTH`·`NET_BLOGGER_DRAFT`·`NET_AI_ASSIST`·업데이트 적용 `UPDATE_APPLY` — `LOCAL_OCR` 는 알림 줄이라 세지 않는다)에서 **켜진 것의 집합이 출하 표(`packaging/pkgcommon.py` 의 `SHIPPED_OPEN_SWITCHES`)와 정확히 같다** — 표 밖이 켜졌거나 표의 것이 꺼졌거나 상수가 없으면 실패. 출하 표가 비어 있던 1.0.0 은 모두 `False` 여야 했고, 켜기 묶음(D-950)부터는 표에 오른 이름(위 `docs/SECURITY.md` 의 스위치 표에서 출하 값이 `True` 인 것)이 켜져 있어야 한다(D-722·D-950). 모듈이 없어도 실패 — '모듈이 없음'과 '모듈은 있는데 안에서 가져오기 실패'는 다른 글로 알리고 `--allow-missing-gate` 는 앞의 것만 넘긴다 |
| `tls` | 보안 접속(TLS) 부품 — `ssl` 이 불러와지고 기본 보안 환경이 만들어지며 윈도 신뢰 저장소에서 루트를 읽는다. 접속은 하지 않고 출하 표(`SHIPPED_OPEN_SWITCHES`)가 비어 있는 동안은 **실패해도 알림일 뿐 빌드를 거절하지 않는다** — 표에 스위치가 하나라도 오르면(켜기 묶음 D-950 이 표를 채운 판은 이쪽이다) 실패 조건이 되고 빌드는 `tls` 줄이 없는 묶음도 거절한다(묶음에서 `_ssl`·`libssl` 이 빠진 것을 빨리 알리려는 점검 — D-415 의 쌍둥이, D-723·D-738) |
| `uac_manifest` | 실행 파일 매니페스트가 `asInvoker`(관리자 권한 요구 0) |
| `qt_plugins` | `platforms/qwindows.dll`·`imageformats/qjpeg·qwebp·qsvg` 가 있고 `QImageReader` 가 jpeg·png·webp·svg 를 읽는다 |
| `qt_screens` | 창 없이(offscreen) 화면 여섯(홈·후보·초안·Seed·블로그·설정)이 열리고 처리 못 한 예외가 없다 |
| `gui_only_entry` | 인자 일곱 가지를 모두 거절하고(고정 문장만 — 입력값 되풀이 0) 명령줄 모듈을 불러오지 않았다 |
| `data_dir_untouched` | 점검이 데이터 폴더에 아무것도 만들지 않았다 |

소스 실행(`python packaging/gui_entry.py --selftest`)에서는 묶음에만 있는 것(정보 파일·파일 해시 목록·라이선스·UAC 매니페스트, PySide6 가 없으면 Qt 두 점검도)을 '건너뜀'으로 센다.

## 7. 외부 쓰기 경계

이 Package 는 외부로 쓰는 길을 **출하 표가 정한 스위치만** 연다(운영자 결정 5항의 '완전 비활성' 을 켜기 묶음 D-950 이 승인받은 스위치별로 풀었다 — 연 것은 위 `capabilities` 행의 표뿐이고 업데이트·글자 읽기 스위치는 닫혀 있다). 이 묶음이 하는 일은 **빌드·시작 쪽의 경계**다: 시작 파일이 명령줄을 열지 않고, `--selftest` 가 `capabilities` 상수를 확인하며, 빌드가 관문 없는 소스를 거절한다(`--allow-missing-gate` 는 시험 빌드 표시를 남긴다). 앱 안의 외부 쓰기 차단(외부 쓰기 서비스 비활성·어댑터 미등록·실행 시점 관문·Network Write 0 시험)은 보안 수정 묶음의 몫이다. 묶음 안에는 네트워크를 쓸 수 있는 표준 모듈(`ssl`·`socket`·`urllib` 등)과 `publish/` 코드가 **들어 있을 수 있다**(앱의 서비스 층이 가져오므로) — 화면은 그 길을 부르지 않는다는 것이 보안 묶음의 시험이 지키는 사실이다. 빌드의 관문 점검(`--selftest` 의 `capabilities`)은 예전에는 상수 두 개(`EXTERNAL_WRITE`·`BLOGGER_OAUTH_INPUT`)가 `False` 로 적혀 있는지만 읽었고, 지금은 소스 상수 스위치 아홉(`LOCAL_OCR` 는 알림 줄이라 세지 않는다)에서 켜진 것의 집합이 **출하 표와 정확히 같은지**를 읽는다(1.0.0 의 표는 비어 있어 '켜진 것 0' 이 통과 조건이었고, 켜기 묶음부터는 표의 이름이 켜져 있는 것이 통과 조건 — D-722·D-950) — 환경 변수로 값을 정하는 코드나 `require_external_write` 함수가 없는 경우를 이 점검이 잡는다고 보지 않는다(실제 차단은 보안 수정 묶음의 시험 몫, D-443).

## 8. 제3자 고지 (법률 판단이 아니다)

묶음 안 `LICENSES/THIRD_PARTY_NOTICES.md` 에 구성 요소 표가 있고, 전문은 같은 폴더에 있다.

- **PySide6(Qt for Python)·Shiboken6·Qt 6 는 LGPL 이다.** 패키지의 라이선스 표기는 `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` 이고 이 묶음은 **LGPL-3.0 조건**으로 쓴다. 지키는 것: 라이선스 전문(`LGPL-3.0.txt`, LGPL-3.0 이 GPL-3.0 의 조건을 포함하므로 `GPL-3.0.txt` 도) 동봉 · **동적 링크**(Qt DLL·PySide6 모듈이 `_internal/PySide6` 안에 별개 파일로 있어 같은 버전의 파일로 바꿔 끼울 수 있다 — 한 파일로 합치지 않았다) · 소스 제공(고지문에 정확한 Qt·PySide6 판과 받는 곳 — `download.qt.io` 의 같은 판 소스 압축 파일 이름 — 과 '이 판을 받을 수 있는 동안과 그 뒤 3년 동안 요청하면 소스를 보낸다' 는 서면 제안을 적는다. Qt 공식 안내가 Qt 쪽 소스로 가는 링크만으로는 부족하다고 해서 링크 안내만 있던 것을 바꿨다) · 이 앱이 Qt·PySide6 를 고치지 않았다는 사실. 판 번호는 빌드가 잠금 파일의 값으로 채우고 `X.Y.Z`(앞자리 0 없는 숫자 셋)가 아니면(`6.12` 같은 두 자리·`rc1` 꼬리표·네 자리 포함) 소스 위치를 지어내지 않고 빌드를 거절한다. 소스 압축 파일 자체는 공식 주소에서 받아 크기·md5·SHA-256 목록과 함께 저장소 밖에 보관하고 이 저장소에는 올리지 않는다.
- **앱 자체의 라이선스는 MIT 다**(결정 D-13, 저작권자 표기 `Copyright (c) 2026 ChanceBlog`). 저장소 맨 위 `LICENSE` 를 빌드가 `LICENSES/LICENSE.txt` 로 바이트 그대로 복사하고 `--selftest` 의 `licenses` 점검이 그 내용을 본다(저장소의 `.gitattributes` 가 `LICENSE -text` 로 줄바꿈 변환을 막는다). 이 라이선스는 Qt·PySide6 같은 제3자 구성 요소에는 적용되지 않고, 고지문도 그렇게 적으며 받은 사람이 Qt 부분을 바꾸거나 분석하는 일을 이 앱의 조건이 막지 않는다고 적는다. 고지문 끝의 옛 '재배포 금지' 안내 줄(앱 라이선스가 정해지지 않은 동안의 임시 문장)은 없어졌고, 시험이 되돌아오지 않게 지킨다.
- **Qt 안 제3자 부품의 문장**: 고지문의 'Qt 안에 들어 있는 제3자 부품' 절이 libjpeg-turbo(Independent JPEG Group 문장)와 FreeType(FreeType Team 문장)을 적고 부품별 고지(`qt_attribution.json`)가 있는 Qt 소스 안의 폴더를 알린다. expat·zlib·libmpdec 은 Python 이 싣는 것으로 표에 줄을 더했다.
- **OpenSSL**: Python 이 싣는 `libssl-3.dll`·`libcrypto-3.dll`(Apache-2.0)뿐이다. 이 DLL 과 Python 표준 `ssl` 은 **이 앱의 접속 틀(`net/`)이 보안 접속(TLS)에 쓴다**(출하 표가 비어 있는 닫힌 판은 접속하지 않고, 표에 이름이 있는 판은 켜진 스위치의 기능에서만 사용자가 누를 때만 접속한다 — 켜진 목록은 `PACKAGE_INFO.json` 의 `open_switches`) — 인증서는 윈도 신뢰 저장소를 쓰고 앱은 인증서 묶음을 싣지 않는다(D-737). Qt 네트워크 파이썬 모듈(QtNetwork)·TLS 플러그인과 그 `-x64` OpenSSL 은 묶음에서 뺐다(앱이 쓰지 않는다 — 독립 검증 전에는 빌드 PC 의 PATH 에 있던 다른 프로그램의 DLL 이 들어 있었다, D-415).
- **Python 런타임**(PSF License)·**PyInstaller 부트로더**(GPL-2.0 와 '비공개 프로그램도 만들 수 있게 하는' 예외)의 라이선스 전문도 동봉한다.
- 전문의 출처: 이 PC 에 설치된 Git for Windows 의 라이선스 폴더에 있던 FSF 원문을 한 글자도 바꾸지 않고 복사했다(`packaging/LICENSES/SOURCES.txt` 에 크기·SHA-256). 공식 배포처의 원문과 대조는 하지 못했다.
- **알려진 한계**: Qt 안의 제3자 구성 요소(libpng·FreeType·HarfBuzz·libwebp·libtiff 등)와 Python 이 싣는 DLL(OpenSSL 등)의 개별 고지는 각 프로젝트 문서를 따르며 이 묶음이 모두 담았다고 보장하지 않는다 — 위 두 문장(Independent JPEG Group·FreeType Team) 말고 BSD 계열 부품의 저작권 문구 전문은 이 폴더에 없다. 묶음에 실제로 든 Qt 파일의 전체 목록은 아직 보지 못했고, Qt 소스 압축 파일 네 개는 이름 목록만 읽었다(`qtbase`·`qtimageformats` 의 `src/3rdparty` 아래에 부품별 폴더와 `qt_attribution.json` 이 있음을 확인했을 뿐 그 내용과 고지문의 대조는 하지 않았다).

## 9. 지우는 방법

설치 프로그램이 아니므로 아래 셋이 전부다(시험지 8단계와 같다): ① 압축을 푼 폴더 지우기 ② `%LOCALAPPDATA%\ChanceblogDesktop`(데이터·백업) 지우기 — 계정마다 따로 ③ Windows 자격 증명 관리자의 `ChanceBlogDesktop:` 로 시작하는 항목 지우기(앱의 키 `삭제` 단추로 이미 지웠다면 없다).

## 10. 한계와 다음 일

- **서명이 없다.** SmartScreen 평판은 서명해도 수 주가 걸리며, 스마트 앱 컨트롤은 서명 없는 프로그램을 막을 수 있다. 서명 서비스(SignPath 등)는 앱 라이선스가 MIT 로 정해졌지만(D-13) 신청 여부와 시점을 따로 정한다 — 신청 조건(Qt 처럼 상용과 이중으로 제공되는 부품을 받아 주는지 등)은 확인하지 않았다. 이 묶음을 만든 PC 와 운영자 PC 의 스마트 앱 컨트롤 상태는 확인하지 못했다.
- **아이콘이 없다**(PyInstaller 기본 아이콘). 윈도 버전 정보(속성 → 자세히)에는 제품 이름·버전과 설명 칸의 '코드 서명 없음' 이 들어 있다.
- **묶음 점검의 한계**: DLL 출처 검사는 PyInstaller 가 적은 출처 글을 `..`·슬래시·대소문자를 풀어 견줄 뿐(D-443) 바로가기·정션을 따라가 실제 위치를 확인하지 않고, 금지 이름 점검은 정확한 이름(OpenSSL `-x64` 쌍은 이름 꼴)만 봐서 낯선 이름은 걸러 내지 못한다 — 넓은 그물은 출처 검사 몫이다. 깨끗함 검사(D-441)도 파일의 크기·수정 시각을 같게 맞춰 git 의 상태 캐시를 속이는 수정은 보지 않는다.
- 업데이트·롤백·마이그레이션 코드가 없다(새 버전은 새로 풀어서 쓴다 — 데이터 폴더는 같고, 백업·복원 화면이 있는 Package 에서는 그 기능으로 옮긴다).
- **정정(UPDATE 갈래, D-790에서 D-805):** 바로 위 줄의 '코드가 없다' 는 이제 사실이 아니다 — 업데이트 확인·서명 검증·복구 코드가 앱에 들어왔지만(`update/`·`service/update_flow.py`) 스위치가 모두 꺼져 있어 이 Package 에서는 실행되지 않는다. 새 버전을 새로 풀어서 쓰는 방식은 그대로다. 끝의 '업데이트 코드가 들어왔다' 절을 본다.
- **빌드 워크플로**(`.github/workflows/package.yml`)는 `.github` 변경이라 T3 였고 운영자 승인으로 병합돼 지금 main 에 있다: **수동 실행만**(`workflow_dispatch` — 푸시·PR·예약으로는 돌지 않고 입력 칸도 없다)·`windows-latest`·Python 3.12·잠금 파일로 설치·위 스크립트 실행(시험 빌드 옵션 `--allow-missing-gate` 는 쓰지 않는다)·**압축 파일·`SHA256SUMS`·`PACKAGE_INFO.md`·`PACKAGE_INFO.json` 네 개만** `ChanceBlogDesktop-preview` 라는 이름으로 **14일** 보존해 올림·읽기 권한만·비밀 값 0·서명 단계 없음. 운영자는 Actions 의 실행 화면 맨 아래 `Artifacts` 에서 받는다(올린 것을 GitHub 가 한 겹 더 압축해 주므로 풀면 안쪽에 압축 파일이 또 있다 — 시험지 0-0). 빌드가 빨간 실행이면 아래 '실패 문장 읽는 법' 대로 한 줄을 복사해 알린다.
- PySide6·PyInstaller 는 CI(Linux·Windows 시험 칸)에 없으므로(D-32) 이 도구의 시험은 PyInstaller 없이 도는 부분(`tests/test_packaging_*.py`)이고, 실제 빌드는 개발 PC 에서 돌려 결과를 보고서에 남긴다.

## 빌드는 PATH 를 좁힌다 (D-468)

번호 없는 절이다(위 1에서 10 절과 번호가 겹치지 않게). 운영자가 GitHub Actions 의 'Package — 개인 PC 제한 시험용 빌드(수동)' 를 처음 돌렸을 때(2026-11-13 아침) 빌드가 **묶음 점검(허용 뿌리 밖 DLL 거절)에서 멈췄다**(운영자가 블로그 저장소 이슈 #186 에 붙인 로그). 로그 조각: `[3/8] 배치` 다음 줄에 `묶음 점검에서 문제가 나왔어요:` 와 `api-ms-win-core-console-l1-1-0.dll(출처 C:/hostedtoolcache/windows/Java_Temurin-Hotspot_jdk/17.0.21-9/x64/bin/…)` 꼴의 여섯 개(그때는 앞 여섯 건만 적는 문장이었다)가 있었다.

**원인.** 허용 뿌리 검사(`allowed_roots` — 이 가상환경·기본 Python·Windows 폴더, D-415)는 설계대로 일했다. PyInstaller(6.22)는 묶을 DLL 이 부르는 DLL 을 ① 그 DLL 자신의 폴더 ② 가져오기를 흉내 내며 알아낸 추가 폴더 ③ **PATH 의 폴더들(앞에서부터)** 순서로 찾고, `ucrtbase.dll`·`vcruntime140.dll`·`msvcp140.dll`·`api-ms-win-core-*.dll`·`api-ms-win-crt-*.dll` 은 Windows 폴더 것이라도 일부러 묶도록 PyInstaller 의 허용 목록(`_win_includes`)에 들어 있다. 러너의 PATH 에서는 자바(Temurin JDK 17)의 bin 폴더가 Windows 폴더보다 앞에 있었고 그 폴더에는 UCRT 를 앱에 싣는 DLL 들이 있어서, 그 폴더 것이 묶음 목록에 들어갔다. 이 PC 의 PATH 에는 그런 폴더가 없고 System32 에 `api-ms-win-*.dll` 파일이 없어(이 PC 에서는 `System32/downlevel` 에만 있다) 같은 빌드가 통과했다. 같은 소스·같은 도구인데 빌드한 PC 의 PATH 에 따라 묶음이 달라지는 틈이었고, D-415 가 'PATH 를 좁히는 대신 QtNetwork 를 뺀다' 로 한 곳만 막고 남겨 둔 바로 그 틈이다.

**재현(이 PC).** 이 PC 의 System32·downlevel 에 실제로 있는 같은 이름의 DLL 46개(`api-ms-win-core-*`·`api-ms-win-crt-*`·`ucrtbase.dll`·`vcruntime140.dll`·`vcruntime140_1.dll`·`msvcp140.dll`)를 임시 폴더에 복사해 가짜 자바 bin 으로 삼고, **하위 프로세스의 환경 변수로만** PATH 맨 앞에 넣어(이 PC 의 PATH·설정은 그대로) 수정 전 소스(기준 `270c7cc`)를 진짜로 빌드했다 → `[3/8]` 뒤 같은 실패. 묶음 목록은 198항목(보통 PATH 의 158항목보다 40개 많고 40개가 모두 가짜 폴더)이고 문제 글의 앞 다섯 이름(console·datetime·debug·errorhandling·fibers-l1-1-0)과 순서가 로그와 같았다. 여섯째 이름은 달랐다 — 이 PC 의 `ucrtbase.dll` 이 가져오는 `api-ms-win-core-*` 이름이 러너 자바 폴더의 것과 다르기 때문으로 보지만 확인하지는 못했다.

**결정(D-468).** 빌드는 PyInstaller 를 부를 때 PATH 를 **결정적으로 좁힌다** — 정책 이름 `narrow-v1`: ① 이 가상환경 폴더와 그 `Scripts` ② 기본 Python 폴더와 그 `DLLs`·`Scripts` ③ `%SystemRoot%/System32`·`%SystemRoot%`·`%SystemRoot%/System32/Wbem`(이 순서, 존재하는 폴더만, 같은 폴더는 한 번만 — 가상환경이 없으면 ①과 ②가 한 곳으로 겹친다). 그 PC 의 PATH 는 이름(`Path`·`PATH` 어느 대소문자든)과 값을 모두 버린다. 덧붙는 효과: PyInstaller 6.22 는 PATH 에서 `upx -V` 가 불리면 윈도에서 UPX 로 바이너리를 압축하려 하는데(`PyInstaller/configure.py`, 스펙의 기본이 `upx=True` 이고 이 빌드는 `--noupx` 를 주지 않는다) 좁힌 PATH 에서는 PATH 의 UPX 도 보이지 않는다 — 소스로만 확인했고 이 PC 에는 UPX 가 없어 이 PC 의 결과는 달라지지 않았다. 허용 뿌리 검사는 **그대로**다(느슨하게 하지 않았다 — 다른 길로 들어오는 DLL 은 여전히 거절된다). 묶음의 자가 점검 같은 다른 하위 프로세스는 그 PC 의 보통 환경 그대로 돈다. 정보 파일의 `build.env` 에는 `PATH_POLICY=narrow-v1` 한 줄만 적는다(폴더 목록은 PC 마다 달라 적지 않는다 — 압축 파일이 빌드한 PC 의 PATH 에 달리지 않게).

**측정(이 PC).** 같은 커밋(`c6bd62c`)을 ⓐ 가짜 자바 폴더를 PATH 맨 앞에 둔 환경 ⓑ 이 PC 의 보통 PATH ⓒ 가상환경이 없는 파이썬 사본(러너의 setup-python 처럼 `sys.prefix` 와 `sys.base_prefix` 가 같은 모양, `hostedtoolcache/windows/Python/3.12.10/x64` 아래)에 가짜 자바 PATH 로 빌드했다 → 셋 다 통과했고 압축 파일 SHA-256 이 **같았다**(`c898534a…77c7`, 40,132,624바이트), 묶음 목록도 158항목·바이너리류 58 로 같다. 수정 전 소스는 ⓐ 와 ⓒ 에서 모두 같은 실패(묶음 목록에 가짜 폴더 DLL 40개)였다. 코드가 마지막 모습이 된 뒤(`4c1b69b`)에도 ⓐ 와 ⓑ 를 다시 빌드해 압축 파일 SHA-256 이 같음을 확인했다(D-470). 수정 전 소스를 보통 PATH 로 빌드한 묶음과 견주면 파일 172개 중 168개가 한 바이트도 다르지 않고, 다른 넷(`ChanceBlogDesktop.exe`·`THIRD_PARTY_NOTICES.md`·`PACKAGE_INFO.json`·`PACKAGE_INFO.md`)은 커밋 시각·커밋 해시·새 `PATH_POLICY` 줄 때문이다 — 이 PC 에서는 PATH 를 좁혀도 묶음 안 DLL 이 바뀌지 않았다.

**실패 문장 읽는 법.** 묶음 점검이 다시 걸리면 `묶음 점검에서 문제가 나왔어요(총 N건): 앞 6건 / …외 M건 — 출처 폴더별 건수: 폴더 N건 · … · 출처를 알 수 없는 문제 K건` 으로 나온다. 한 폴더가 대부분이면 그 폴더(PATH 의 다른 프로그램이거나 설치된 패키지가 싣는 DLL)를 찾으면 된다. 요약의 폴더는 사용자 폴더 이름을 가려 적는다(`C:/Users/<사용자>/…`) — 앞 문제 글은 예전 그대로다. `[2/8]` 줄에는 좁힌 PATH 의 폴더들이 적힌다. **GitHub 에서 빌드가 실패하면**: Actions 의 해당 단계 로그에서 `묶음 점검에서 문제가 나왔어요` 로 시작하는 한 줄(과 그 위의 `[2/8]` 줄)을 그대로 복사해 알려 주면 된다 — 키·비밀은 그 줄에 들어 있지 않다.

**한계(사실대로).**

- **러너에서 다시 돌려 확인해야 한다.** 위 재현과 측정은 이 PC 에서 가짜 자바 폴더로 한 것이다. 러너의 실제 PATH 순서·자바 폴더의 파일·System32 내용은 보지 못했다. 이 수정이 러너에서 [4/8] 이후까지 통과하는지는 운영자가 Actions 의 Run workflow 로 다시 돌려 봐야 안다(AI 는 누를 수 없다).
- 첫 로그는 앞 여섯 건만 적었으므로 **여섯 개 너머에 다른 폴더의 문제가 더 있었는지 모른다.** 또 [4/8] 이후(정보 파일·자가 점검·압축·검사)는 러너에서 아직 돌아 본 적이 없어 다른 문제가 나올 수 있다. 그때는 위의 총 건수와 폴더별 요약이 한 번에 원인을 알려 준다.
- 좁히는 것은 PyInstaller 를 부르는 환경 하나다. 빌드 스크립트 자신의 `git` 찾기와 Defender 도구 찾기는 그 PC 의 PATH 를 쓴다. 가상환경·기본 Python·Windows 폴더의 이름에 세미콜론(;)이 있으면 PATH 에 넣을 수 없어 빌드가 출력 폴더를 지우기 전에 거절한다(조용히 빼면 묶음이 달라진다).
- PATH 가 아닌 길(PyInstaller 훅이 더하는 DLL 폴더·설치된 패키지가 싣는 DLL)로 허용 뿌리 밖 DLL 이 들어오면 허용 뿌리 검사가 여전히 거절한다 — 그 검사가 마지막 그물이다.
- Windows 폴더 안의 DLL 은 허용 뿌리 안이라 검사를 통과한다. 이 PC 의 묶음에는 Windows 폴더에서 온 DLL 이 하나도 없지만(바이너리류 58개 중 빌드 산출물인 시작 파일 하나를 뺀 57개가 모두 가상환경·기본 Python 폴더 것) 러너의 `System32` 에 `ucrtbase.dll` 같은 파일이 실제로 있으면 PyInstaller 가 묶을 수 있고, 제3자 고지문에는 UCRT 줄이 없다 — 러너에서 만든 묶음의 `_internal` 에 `ucrtbase.dll`·`api-ms-win-*.dll` 이 있는지 보면 안다.
- 위 §10 의 빌드 워크플로 항목은 한때 '이 가지에 없다·별도 가지에 초안만 있다'고 적혀 있었다 — 그것은 병합 전 상태였고 지금은 병합된 사실로 고쳐 적었다. 이 수정(D-468)은 워크플로 파일을 건드리지 않았다.

## 단일 실행 — 같은 앱을 두 번 열어도 창은 하나 (SINGLEWIN, D-471 이후)

운영자 개인 PC 시험(블로그 저장소 이슈 #190, 2026-11-13)에서 '프로그램 창이 한 개만 뜨도록 수정해 달라' 는 요청이 나왔다. 코드를 다시 읽어 보니 앱에는 단일 실행 장치가 없었고(자기 자신을 다시 실행하는 길도, 최상위 창을 둘 만드는 길도 없다) 실행 파일(`ChanceBlogDesktop.exe`)을 두 번 누르면 프로세스가 둘 떠서 창도 둘이 됐다. 같은 데이터 폴더를 두 창이 쓰면 저장이 엇갈릴 수 있다.

- **방식**: `ui/single_instance.py` 가 윈도의 이름 있는 뮤텍스를 만든다(`Local` 이름 공간 + 해결한 데이터 폴더 경로의 SHA-256 앞 16자리). 이미 있으면 열려 있는 창(제목이 앱의 창 제목 상수로 시작하고 같은 실행 파일 경로의 프로세스가 가진 보이는 최상위 창)을 앞으로 가져오고 새 창 없이 종료 코드 0 으로 끝난다. 못 찾거나 응답이 없으면 쉬운 한국어 안내 상자 하나를 보인다. 기다리는 사이 먼저 열려 있던 앱이 끝나면(방금 닫고 곧바로 다시 연 경우) 뮤텍스를 넘겨받아 평소처럼 연다.
- **부르는 곳**: `ui/launcher.py` 의 `main` 한 곳(PySide6 확인 뒤·Qt 를 불러오기 전). 묶음 시작 파일 `gui_entry.start_gui` 도 이 `main` 을 부르므로 같은 길이고, `--selftest`·명령줄은 이 장치를 지나지 않아 뮤텍스를 잡지 않는다 — 빌드의 자가 점검(`--selftest`)이 화면과 동시에 돌 수 있다.
- **묶음에 미치는 영향**: 표준 `ctypes` 만 쓴다(새 의존성·새 DLL 0, Qt 네트워크 모듈 0). `launcher` 가 가져오는 모듈이라 PyInstaller 가 코드 분석으로 찾는다 — `--hidden-import` 를 더하지 않았다. 파일 쓰기·하위 프로세스·네트워크 0, 관리자 권한 요구 0(`asInvoker` 그대로, 자가 점검 `uac_manifest` 가 확인한다).
- **시험지**: [`PERSONAL_PC_TEST.md`](PERSONAL_PC_TEST.md) 의 1-4(앱을 연 채 실행 파일을 한 번 더 누르면 새 창 없이 열려 있는 창이 앞으로 오거나 안내 상자 하나만 뜬다)와 7단계 표의 1-4 줄. 이 수정이 들어간 Package 를 다시 만들어 개인 PC 에서 같은 확인을 해야 한다 — 개발 PC 의 시험은 진짜 프로세스 둘로 뮤텍스를 확인하지만 묶음 실행 파일로 진짜 창을 앞으로 가져오는 것은 개인 PC 에서만 확인할 수 있다.
- **한계**: ① 같은 윈도 세션에서 다른 사용자(`runas`)가 같은 이름을 먼저 만들었으면 만들 수 없어(접근 거부) 장치가 꺼진 채 열린다(막지 않는 쪽으로 정했다). ② 압축을 풀어 둔 폴더가 다른 사본이라도 데이터 폴더가 같으면 둘째가 막히는데, 실행 파일 경로가 달라 창을 찾지 못하므로 12초 뒤 안내 상자만 뜬다. ③ 윈도가 다른 앱의 앞으로 가져오기를 막으면 작업 표시줄 단추가 깜박일 뿐 앞으로 오지는 않는다. ④ 첫 창이 12초 넘게 뜨지 않는 아주 느린 시작에서는 둘째 실행이 안내 상자를 먼저 보일 수 있다(열려 있거나 열리는 중이라는 문구가 그 경우를 덮는다).

## 글자 읽기 추가 도구(선택 기능)는 따로 만든다 (D-527 에서 D-533)

사진 속 글자를 이 PC 안에서만 읽는 작업자 프로그램은 본체 Package 와 **별개의 압축 파일**이다 — 만드는 법·운영자가 받는 법·점검 규칙·핀 갱신 정책·막힐 수 있는 곳은 [`PACKAGE_OCR.md`](PACKAGE_OCR.md) 에 있다. 본체 묶음에는 이 도구가 들어가지 않고 본체 빌드 흐름(`package.yml`)과 위의 점검은 그대로다(추가 도구용 점검은 `ocr_addon/build_rules.py` 로 따로 둔다).

## 자가 점검 `vendor_core` 가 더 엄격해졌다(D-692)

`vendor_core` 항목은 이제 ① 목록(`VENDOR.json`)의 파일 해시 ② **소스에 고정한 총 요약값**(`src/chanceblog_desktop/vendor_pin.py` — 파일과 목록을 같이 고친 사본을 거절한다) ③ **목록에 없는 파일이 `vendor/` 에 하나도 없음**(`json.py` 같은 파일이 표준 모듈을 가리는 것을 막는다 — 링크 포함, `desktop.ini` 같은 운영체제 파일만 뺀다) ④ 모듈이 불러와짐 ⑤ 그 파일들이 쓰는 표준 모듈이 묶음에 있음을 본다. 앱도 열 때 같은 확인(설치본은 ③ 까지, 소스 실행은 ① ② 만)을 한 번 하고, 어긋나면 화면을 열지 않고 '검사 규칙 파일(vendor 폴더)이 원래와 달라서 열지 않았어요 — 압축을 다시 풀어 새로 설치해 주세요' 라고 알린다. 새 설치 파일을 만든 뒤 `--selftest` 가 열세 항목 모두 통과하는지 운영자가 확인한다(이 PC 에서는 빌드하지 않았다).

## 설치 도구 시험(수동, 병합 뒤 운영자 실행) (D-700 에서 D-708)

설치 파일(Setup)을 만드는 도구를 문서가 아니라 **측정**으로 고르려고 수동 워크플로 한 개와 스크립트를 더했다(운영자 확인 037 ①, 변경 등급 T3 예외 — 설계서 INSTALLER 3-1). 구성: `.github/workflows/installer-spike.yml`(수동 실행만·입력칸 0·읽기 권한만·비밀 0·`package.yml` 과 같은 SHA 고정 액션만·보고서 둘만 올림)과 `packaging/spike/` — `tools.lock.json`(고정 도구 둘의 크기·SHA-256)·`fetch_tools.py`(고정 호스트 하나에서만, 크기·시간 상한, 받은 직후 크기와 SHA-256 이 다르면 지우고 실패)·`run_spike.py`(`install-tools`·`build-bundles`·`pack`·`measure`·`report` 다섯 단계)·`measure.py`(측정 M01에서 M22 와 판정 부품)·`spike_app.py`·`spike_app_sdk.py`(훅 인자·버전·종료 코드를 흉내 내는 작은 앱)·`ChanceBlogSpike.iss`(Inno 스크립트). 세 갈래(A Velopack 과 파이썬 SDK, B Velopack SDK 없이, C Inno Setup)를 같은 PyInstaller 묶음에 적용해 무음 설치·제거·업데이트·훅·한국어·Defender·크기·시간을 재고 관문 G1에서 G8 을 판정한다. 시험 쪽은 이 워크플로의 업로드 모양 둘(`INSTALLER_SPIKE_REPORT.md`·`.json`)을 '올려도 되는 파일 모양' 에 더했다(허용 모양은 정확히 여섯 — 결정 D-344·D-700).

**이 가지는 준비만 한다.** 이 워크플로는 이 PC 에서 실행하지 않았고 병합과 실행은 운영자만 한다(수동 실행은 파일이 main 에 있어야 Run workflow 단추가 보인다). 운영자 안내는 [`INSTALLER_SPIKE_RUN.md`](INSTALLER_SPIKE_RUN.md). 결과로 설치 도구를 정하는 일(점수 다시 매기기)과 `packaging/` 변경 목록은 설계서 I-A 이후 갈래의 몫이다.

## 업데이트 코드가 들어왔다 — 이 Package 에서는 꺼진 채 (D-790에서 D-805)

앱에 업데이트 확인·서명 검증·복구 코드(`update/`·`service/update_flow.py`)가 들어왔지만 **이 Package 는 그 코드를 한 번도 부르지 않는다.** 스위치 `NET_UPDATE_CHECK`·`UPDATE_APPLY` 가 모두 `False` 이고(`--selftest` 의 `capabilities` 점검이 켜진 스위치가 출하 표와 같은지 보며, 출하 표에 이 둘은 없다 — 켜기 묶음 D-950 이 열지 않았다), 서명을 확인할 공개키 자리에는 운영자가 만든 공개키가 들어 있지만(결정 D-902) 확인하는 코드를 부르는 스위치가 꺼져 있어 쓰이지 않는다. 시작 파일 `packaging/gui_entry.py` 에 한 줄(`note_update_boot()`)이 더해졌지만 `UPDATE_APPLY` 가 꺼져 있으면 아무것도 읽지도 쓰지도 않고 어떤 실패도 삼킨다. 이 Package 의 사용법은 그대로다 — 새 버전은 새로 풀어서 쓰고(데이터 폴더는 같다) 설치 파일(Setup)과 자동 업데이트는 아직 없다. 규칙과 한계는 [`SECURITY.md`](SECURITY.md) '업데이트 코드' 절, 매니페스트 규칙은 [`RELEASE.md`](RELEASE.md) 의 'schema 1' 절에 있다.

## 업데이트 설치 도구 어댑터(Inno Setup)가 들어왔다 — 이 Package 에서는 꺼진 채 (D-850에서 D-857)

설치 도구는 Inno Setup 으로 정해져(설치 도구 시험 2차 측정 결과, 이슈 #288) 앱의 업데이트 코드에 **Inno 어댑터**(`update/apply.py` 의 `InnoAdapter`·`launch_setup` — 앱이 설치 도구를 띄우는 유일한 곳)가 들어왔다. Velopack 감지와 어댑터는 만들지 않았다(`velopack` 은 매니페스트를 읽기만 하고 적용하지 않는다). 하지만 **이 Package 는 그 코드를 한 번도 부르지 않는다** — 스위치 `UPDATE_APPLY` 가 `False` 이고 서명 공개키 자리에는 운영자가 만든 공개키가 들어 있지만(결정 D-902) 쓰는 코드가 꺼져 있다. 앱이 읽는 설치 종류는 `inno`(실행 파일 폴더에 `unins000.exe`)·`portable`·`source` 셋이고, 모르면 적용하지 않는 쪽(휴대용)이다. 설치 구현 갈래가 `packaging/` 에 만드는 `.iss` 는 앱의 기대를 지켜야 한다: 실행 파일 폴더에 제거 도구(`unins000.exe`)가 남을 것·무음 인자(`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /CLOSEAPPLICATIONS` — 설치 쪽 `INNO_SILENT_UPDATE_ARGS` 와 같은 값)로 끝까지 설치될 것·낮은 판 재설치(복구)를 위해 파일 복사가 `ignoreversion` 일 것. 규칙과 한계는 [`SECURITY.md`](SECURITY.md) 의 '설치 도구 어댑터(Inno Setup)' 절, 파일 역할 표는 [`RELEASE.md`](RELEASE.md) 의 '설치 종류와 파일 역할 확정' 에 있다.

## 설치 파일(Inno Setup) — 만드는 법·무음 설치와 제거·한계 (V1INSTALL, D-830에서 D-836)

위 1에서 10 절은 압축 폴더(휴대용) 이야기다. 이 절은 **같은 묶음 폴더로 설치 파일(Setup)도 만드는** 도구를 설명한다. 설치 파일을 만드는 도구는 **Inno Setup** 이다(설치 도구 시험 2차 결과 — 세 후보 모두 관문을 통과했고 점수가 가장 높았다, 이슈 #288). 설치 파일은 휴대용 압축 파일과 **바이트가 같은 프로그램**을 담고, 압축 파일과 정보 파일을 만드는 방법(위 2·4 절)은 그대로다. 앱 소스(`src/`)·스위치(모두 꺼짐)·`.github`·의존성은 이 절의 변경에 들어 있지 않다.

### 만드는 법

먼저 위 2 절대로 `python packaging/build_package.py` 를 돌린다(출력 폴더 `dist/package`). 그다음 **윈도에서 Inno Setup 6.5.0 이상이 깔린 곳**(GitHub 의 윈도 러너 이미지에는 미리 깔려 있다)에서 저장소 맨 위 폴더에서 `python packaging/build_installer.py` 를 돌린다. 구현에 쓴 개발 PC 에는 Inno 가 없었고 설치·내려받기는 하지 않았다 — 진짜 컴파일은 러너에서 처음 확인한다(아래 '알려진 한계').

| 옵션 | 뜻 |
|---|---|
| `--out-dir 폴더` | `build_package.py` 의 출력 폴더(기본 저장소의 `dist/package`). 표지 파일(`.chanceblog-package-out`)이 없으면 거절한다. **상대 경로면 이 도구를 부른 폴더 기준으로 시작할 때 한 번 절대 경로로 바꾼다** — 컴파일러는 `packaging` 폴더에서 돌아 상대 경로를 그대로 넘기면 그 폴더 기준으로 읽어 묶음 폴더를 못 찾기 때문이다(릴리스 워크플로가 `--out-dir <상대 폴더>` 로 불러도 의도한 폴더에서 돈다) |
| `--iscc ISCC.exe 경로` | 컴파일러 위치(상대 경로는 위와 같이 절대 경로로 바꾼다). 없으면 환경 변수 `CHANCEBLOG_ISCC` → PATH → 잘 알려진 설치 폴더(`Program Files` 의 `Inno Setup 6`·사용자 프로그램 폴더) 순으로 찾는다. **PATH 는 절대 폴더만 훑고 현재 폴더·상대 폴더·빈 항목은 보지 않는다**(윈도 기본 환경의 `shutil.which` 는 현재 폴더를 PATH 보다 먼저 봐서 저장소 맨 위에 둔 가짜 `ISCC.exe` 가 걸릴 수 있었다). 준 경로가 틀리면 다른 것으로 바꿔치기하지 않고 거절한다 |
| `--icon 아이콘.ico` | 설치 파일의 아이콘(상대 경로는 위와 같이 절대 경로로 바꾼다). 없으면 `packaging/ChanceBlogDesktop.ico` 가 있을 때만 쓰고, 그것도 없으면 기본 아이콘이다(아래 '아이콘') |

순서(스크립트가 한 줄씩 알린다): ① 입력 확인 — 출력 폴더 표지·바깥 정보(outer)·**시험 빌드(`TESTBUILD`)가 아님**·`release_eligible`·압축 파일의 크기와 SHA-256 이 정보 파일·`SHA256SUMS` 와 같음 → ② 묶음 폴더 바이트가 압축 파일과 같은지(파일마다 SHA-256, 압축 파일 안 항목과도 견줌) → ③ 스크립트 `packaging/ChanceBlogDesktop.iss` 점검(`iss_problems`)과 기본 설치 폴더·데이터 폴더가 안 겹치는지 → ④ 컴파일러 찾기와 판 확인 → ⑤ 컴파일(`ISCC`) → ⑥ 컴파일러가 컴파일 출력에서 스스로 밝힌 판 확인과 설치 파일 점검 → ⑦ 바깥 정보·`SHA256SUMS` 갱신.

산출물: `release` 폴더에 `ChanceBlogDesktop-0.1.0-preview.1-Setup.exe` 가 더해지고, `SHA256SUMS` 는 두 줄(압축 파일·설치 파일), 바깥 `PACKAGE_INFO.json`·`.md` 에 선택 칸 `installer`(도구 이름 `inno-setup`·판·컴파일러 파일의 SHA-256·만든 곳)와 `artifacts`(역할 `setup`·`portable` 별 이름·SHA-256·크기)가 더해진다. **`schema` 번호는 올리지 않았고(1 그대로) 안쪽 정보·`gui_entry` 의 점검·화면 '정보' 카드는 건드리지 않았다** — 옛 묶음·휴대용 정보를 읽는 길은 바이트까지 그대로다(`schema` 2·`channel`·`notice`·`update` 확장은 RELEASE·UPDATE 갈래 몫으로 미뤘다 — 총괄 결정, D-833). 압축 파일·묶음 폴더·안쪽 정보는 한 바이트도 바뀌지 않는다(시험이 해시로 견준다).

하지 않는 일: **시험 빌드에는 설치 파일을 만들지 않는다**(이름 함수 `pkgcommon.setup_name` 도 거절). 서명하지 않는다(`/S` 인자 0). 네트워크 0. **하위 프로세스는 ISCC 한 곳**이다(`Host.run_iscc` — 이름이 `ISCC.exe` 가 아니면 거절, 셸 없음, 비밀처럼 보이는 이름의 환경 변수는 넘기지 않는다). 지우는 곳은 출력 폴더 안의 임시 폴더 `work/installer` 뿐이다.

### 판 읽기 — 읽지 못하거나 6.5.0 보다 낮으면 만들지 않는다

러너 이미지가 바뀌어 다른 판의 컴파일러가 걸리는 일(위협 T11)을 막으려고 판을 이 순서로 읽는다: ① 컴파일러가 **컴파일 출력에서 스스로 밝힌 판**(`Compiler engine version` 줄) ② 레지스트리 제거 항목 — **항목의 설치 위치가 이 컴파일러가 든 폴더와 정확히 같은 폴더**(대소문자·`/`·끝 구분자는 무시)일 때만이고, 윗 폴더·아랫 폴더·이웃 폴더(`inno` 대 `inno2`)는 읽지 않으며, 제품 이름도 `Inno Setup 6`·`Inno Setup version 6.7.1` 꼴만 읽는다(이름이 `Inno Setup` 으로 시작하기만 하는 다른 제품의 항목은 읽지 않는다) ③ 파일 제품 판 ④ 파일 판. 위에서부터 처음 읽힌 값을 쓴다(파일 판은 러너에서 0.0.0.0 으로 나왔다 — 그래서 레지스트리로 읽었다). **하나도 읽지 못하거나 6.5.0(한국어 안내 파일 `Korean.isl` 이 들어 있는 첫 판)보다 낮으면 빌드를 거절**하고 설치 파일을 내놓지 않는다. 컴파일 전에 이 컴파일러가 든 폴더의 레지스트리 항목으로 읽힌 판이 낮으면 컴파일도 하지 않는다(파일 판은 바로가기 같은 껍데기 파일이면 엉뚱한 값일 수 있어 컴파일 전의 판정에는 쓰지 않는다 — 최종 판정은 컴파일 출력이 밝힌 판이다). 읽은 판과 컴파일러 파일의 SHA-256 은 바깥 정보의 `installer` 칸에 남는다. 시험 안 우회용 인자는 만들지 않았다.

### 설치 파일의 모양(`packaging/ChanceBlogDesktop.iss`)

스파이크(`packaging/spike/ChanceBlogSpike.iss`)에서 러너가 실제로 컴파일하고 설치·제거·업데이트까지 통과한 스크립트를 바탕으로 줄 모양을 맞췄고, 이름과 ID 는 생산 값이다. **스파이크에 없던 새 모양이 셋 있고 러너가 아직 컴파일해 본 적이 없다**: ① `AppId` 줄 — 여는 중괄호를 두 번 겹쳐 쓰는 Inno 의 표준 모양이다(스파이크는 이 값을 `/D` 정의 글로 넣었다) ② `[Setup]` 끝의 `#ifdef IconFile` 로 싼 `SetupIconFile` 줄 — 아이콘이 있을 때만 켜지는 구역이라 아이콘이 없으면 컴파일되지 않는다 ③ `#error AppVersion …` 줄 — 버전 정의가 없으면 멈춘다(스파이크의 `#error` 는 `SourceDir` 용이었고 버전은 기본값을 넣었다). 스파이크에서 뺀 것은 시험용 `[Code]`(로그용)와 설치 확인 쪽을 건너뛰는 `DisableReadyPage`, 정의로 받던 실행 파일·설치 폴더 이름(스크립트에 글자로 적었다)이고, 컴파일러를 `/Q` 없이 부르는 것도 다르다(컴파일 출력에서 판을 읽으려고). 값은 ISCC 의 `/D` 정의(`AppVersion`·`SourceDir`, 아이콘이 있으면 `IconFile`)와 `/O`·`/F` 로 받는다.

- `PrivilegesRequired=lowest` — **관리자 권한 없이** 사용자 폴더에 설치한다(Setup 의 실행 수준은 `asInvoker`로 측정됐다). `DefaultDirName={autopf}\ChanceBlogDesktop` 는 사용자 권한에서 `%LocalAppData%\Programs\ChanceBlogDesktop` 이 된다.
- `Languages` 는 공식 `compiler:Languages\Korean.isl` 하나(한국어 안내, `/LANG=korean` 으로 확인했다).
- `CloseApplications=yes`·`RestartApplications=yes` — **쉬운 말로**: 설치하는 도중 이 앱이 켜져 있으면 Setup 이 윈도의 다시 시작 관리자에게 '이 앱을 닫아 주세요' 라고 요청하고, 끝난 뒤 '다시 켜 주세요' 라고 요청한다. 윈도가 다시 켜 줄 수 있는 앱만 다시 켜지는데 이 앱이 거기에 해당하는지는 측정하지 못했다. 조용한 설치에서 앱을 닫게 하려면 Setup 을 `/CLOSEAPPLICATIONS` 인자로 부른다(아래 무음 설치 — 이 인자는 설계에서 가져온 것이고 러너에서 재 본 적이 없다).
- `Compression=lzma2/max`·`SolidCompression=yes`(러너 측정: 묶음 95.8 MB → Setup 29.1 MB, 컴파일 25.2초)·`ArchitecturesInstallIn64BitMode=x64compatible`·`DisableProgramGroupPage=yes`·`UninstallDisplayIcon`·`OutputBaseFilename`.
- 시작 메뉴 바로가기 **하나뿐**(바탕화면 0). `[Run]` 은 `postinstall skipifsilent` — 화면으로 설치할 때만 '앱 실행' 을 묻고 조용한 설치에서는 앱을 띄우지 않는다.
- **`[UninstallDelete]`·`[Registry]`·`[Tasks]`·`[Code]` 구역이 없고 시작 자동 실행·예약 작업도 없다.** 점검 함수 `build_installer.iss_problems` 가 컴파일 전에 같은 규칙을 걸고(구역은 다섯뿐·구역마다 필수 줄이 정확히 한 번·코드 줄은 ASCII·바탕화면·시작 자동 실행·사용자 데이터 폴더 상수 거절), 시험(`test_installer_build_rules`)이 쉰 가지가 넘는 변이로 규칙 자체를 시험한다. **줄은 `str.splitlines` 가 보는 모든 줄 구분(CR 단독·VT·FF·FS·GS·RS·NEL·LS·PS 까지)으로 나눠 읽고, 탭·줄바꿈 말고 널 문자를 포함한 제어 문자나 줄 나눔 글자가 하나라도 있으면 그 글자만으로 거절한다** — 줄을 `\n` 으로만 나누던 점검은 주석 한 줄 안의 줄 구분 글자 뒤에 숨긴 `[UninstallDelete]` 를 주석으로 보고 지나쳤다(독립 검증 S 권고 R2, 재작업 1에서 막았다).
- `AppId` 는 이 갈래가 한 번 만들어 **영구 고정**한 GUID 다(`packaging/pkgcommon.py` 의 `INNO_APP_GUID`, 값은 결정 D-830). 바꾸면 같은 앱의 새 판이 아니라 별개 앱으로 설치된다. 스크립트에는 여는 중괄호를 두 번 겹쳐 쓰는 Inno 의 규칙으로 적는다(시험이 이 모양을 묶는다).
- 이 파일의 코드 줄은 모두 ASCII 이고 한글은 주석뿐이다(한국어 화면은 `Korean.isl` 이 맡는다).

### 무음 설치·제거 명령 줄 — 러너에서 잰 것과 설계에서 가져온 것을 갈라 적는다

- **설치(러너에서 측정)**: `ChanceBlogDesktop-0.1.0-preview.1-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-` — 필요하면 `/DIR=폴더`·`/LOG=파일`, 한국어 안내 글이 필요하면 `/LANG=korean` 을 더한다. 측정: 종료 코드 0·실제 묶음 3.1초·앱은 저절로 뜨지 않음·설치본 `--selftest` 13개 통과·방화벽을 막아도 됨·한글과 공백이 든 103자 경로에도 됨.
- **제거(러너에서 측정)**: 설치 폴더 안에서 `unins000.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`. 측정: 종료 코드 0·설치 폴더·바로가기·제거 항목이 사라지고 **센티넬 데이터 파일과 가짜 자격 증명은 그대로**였다.
- **업데이트 호출(설계에서 가져온 것 — 러너에서 재 본 적 없다)**: 위 설치 인자에 `/CLOSEAPPLICATIONS` 를 더한다(앱이 먼저 끝난 뒤 Setup 이 남은 앱을 닫게 — UPDATE 설계서 3-8). 스파이크는 이 인자를 한 번도 쓰지 않았다. 켜 둔 앱이 있을 때 측정한 M09 는 이 인자 없이·앱이 먼저 끝나지 않은 채·창 없는 시험 앱으로 돌렸고 새 판이 적용되지 않았다 — 그래서 **이 인자가 켜 둔 앱을 닫고 새 판을 적용하게 하는지는 확인하지 못했다**(재측정은 릴리스 갈래의 러너 시험 몫, 아래 '알려진 한계').
- **인자의 단일 출처**: 위 인자는 `packaging/pkgcommon.py` 의 `INNO_SILENT_INSTALL_ARGS`·`INNO_SILENT_UNINSTALL_ARGS`·`INNO_UPDATE_EXTRA_ARGS`(와 합친 `INNO_SILENT_UPDATE_ARGS`·제거 프로그램 이름 `INNO_UNINSTALLER_NAME`)에만 적혀 있고 `build_installer.py` 는 이 글자를 다시 쓰지 않는다. **`packaging/` 도구는 앱 소스(`src/`)를 불러오지 못하고 앱 소스도 `packaging/` 을 불러오지 못한다**(`pkgcommon.py` 는 표준 라이브러리만). 그래서 UPDATE U-4(설치 도구 어댑터 `update/apply.py`·`install_kind.py` 의 Inno 판, 나중 갈래)가 **같은 값을 `src/` 쪽에 따로 두고, 두 값이 같음을 지키는 시험**(`VERSION_PATTERN` 과 `ui/core/version.py` 의 같음 시험과 같은 모양)을 더해야 한다. 이 갈래는 `src/` 를 건드리지 않아 그 같음 시험을 만들지 않았다.

### 설치 폴더와 데이터 — 겹치지 않고, 제거해도 남는다

설치 폴더 `%LocalAppData%\Programs\ChanceBlogDesktop` 와 데이터 폴더 `%LOCALAPPDATA%\ChanceblogDesktop`(소문자 b — 이름은 바꾸지 않았다)은 부모 폴더가 달라 겹치지 않는다. 순수 함수 `install_dir_problem(설치 폴더, 데이터 폴더)` 는 대소문자·끝의 점·공백·슬래시·`..`·유니코드 정규화를 무시하고 **같거나 한쪽이 다른 쪽 안에 들면** 문제 글을 돌려주고(Velopack 판의 `pack_id_problem` 은 만들지 않았다 — D-831), 빌드가 기본 위치로 한 번 확인한다(시험이 일부러 겹친 값으로 변이를 확인한다). **제거해도 데이터 폴더·자격 증명 관리자 항목·백업은 그대로 남는다**(`[UninstallDelete]` 0 — 지우는 법은 위 9 절).

### 알려진 한계(사실대로)

- **켜 둔 앱이 있으면 무음 Setup 이 새 판을 적용하지 못한다(측정 M09)**: 작은 앱을 켜 둔 채 새 Setup 을 `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-` 로 돌리자 새 판이 적용되지 않았고 옛 판과 켜진 앱이 그대로였다(반쯤 바뀐 상태는 없음). 단 그 측정은 생산 호출과 달랐다 — 앱이 먼저 끝나지 않았고 `/CLOSEAPPLICATIONS` 가 없었고 창 없는 시험 앱이었다. **생산 호출(앱이 먼저 끝남 + `/CLOSEAPPLICATIONS`)의 재측정은 릴리스 갈래의 러너 시험 몫**이다.
- **낮은 판으로 되돌리기**는 옛 Setup 을 다시 돌려서 된다(측정 M10) — 그래서 이전 Setup 을 보관해야 한다(UPDATE 설계의 `update/keep`). **깨진 새 판은 도구가 되돌리지 않는다**(측정 M11 — 새 판이 시작하자마자 끝나도 그대로 남았다) — 복구는 앱의 복구 코드와 사용자 몫이다.
- **서명이 없다.** 설치 파일도 처음 실행할 때 SmartScreen 경고가 뜰 수 있고 스마트 앱 컨트롤이 켜진 PC 에서는 막힐 수 있다(위 10 절). SHA-256 이 변조를 알아보는 수단이다(`SHA256SUMS`·릴리스 화면의 값).
- **표준 사용자 계정에서의 설치(T-INST-04)는 러너에서 만들지 못했다**('다른 계정으로 프로그램을 띄우지 못함') — 운영자 실기 시험지(`PERSONAL_PC_TEST_V1_DRAFT.md` 의 T-INST 표)로 넘겼다.
- **진짜 컴파일은 러너에서 처음 확인한다**: 구현에 쓴 개발 PC 에는 Inno 가 없었고 설치·내려받기는 금지라 `tests/test_installer_build_rules.py` 의 진짜 컴파일 시험(생산 `.iss` 로 작은 가짜 묶음을 컴파일해 이름·크기·판 기록을 확인)은 거기서 건너뛰었다. GitHub 의 윈도 러너(Inno 6.7.1)에서 도는 앱 검사(CI)가 생산 `.iss` 를 **처음 진짜로 컴파일한다** — 거기서 빨개지면 스크립트 줄이나 판 읽기를 고친다. 먼저 의심할 곳은 스파이크에 없던 새 모양 셋(위 '설치 파일의 모양')이고, 나머지 줄은 스파이크와 같게 해서 이 위험을 줄였다.
- **앱 검사 초록이 '컴파일했다' 는 뜻은 아니다**: 진짜 컴파일 시험은 컴파일러를 못 찾으면 실패가 아니라 건너뛴다(러너 이미지가 바뀌어도 모든 병합이 막히지 않게 한 총괄 결정이고, 릴리스 워크플로가 안정되면 다시 검토한다). 그래서 러너(`GITHUB_ACTIONS` 가 `true` 인 윈도)에서는 컴파일하면 검사 주석에 `::notice`(Inno 판·설치 파일 크기)를, 컴파일러를 못 찾아 건너뛰면 `::warning` 을 남긴다 — **검사 주석에 notice 가 있어야 컴파일한 것이다**(로컬·우분투에서는 아무것도 쓰지 않고 조용히 건너뛴다).
- **아이콘**: `.ico` 가 없어 기본 아이콘이다. `packaging/ChanceBlogDesktop.ico` 가 있거나 `--icon` 을 주면 `SetupIconFile` 이 켜진다(`IconFile` 정의가 있을 때만). 아이콘을 정하는 것은 운영자 결정이다(D-834).
- **고지문**: `THIRD_PARTY_NOTICES.md` 에 'Inno Setup 으로 만든 설치 파일' 사실만 적었다. Inno Setup 의 저작권자 표시·라이선스 이름·전문은 릴리스 갈래가 러너의 Inno 설치 폴더에서 복사해 채워야 한다(법률 판단이 아니다).
- 짧은 이름(8.3)·링크·정션은 풀지 않고 글자만 본다(`install_dir_problem` 의 한계). 설치 파일 크기는 업데이트 매니페스트의 파일 하나 상한(200 MiB)을 넘으면 거절한다.
