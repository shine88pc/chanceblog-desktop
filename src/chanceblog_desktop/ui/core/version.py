"""앱 버전 — `VERSION` 파일을 읽어 화면에 보일 글(`v0.0.0` 꼴)과 출처를 정하는 순수 규칙(UI-C1a, D-173). PySide6 를 불러오지 않는다.

- 읽으면 `v` + 번호(예 `v0.0.0`), 못 읽으면(파일 없음·읽기 실패·모양이 번호가 아님) 개발 화면에는 `개발 버전`.
- **Release 에서는 못 읽는 것을 오류로 잡는다**(`release_problem`) — Release 판정은 묶음 실행 파일(`sys.frozen`) 이거나 환경 변수 `CHANCEBLOG_RELEASE=1` 일 때다. 릴리스 도구는 아직 없어 이 묶음은 함수·시험·문서까지 하고, 앱 시작(`ui/launcher.py`)이 Release 인데 못 읽으면 쉬운 한국어 안내로 끝낸다.
- 새 오류 코드를 만들지 않는다(시작 때 한 번 보이는 안내 글뿐 — 카탈로그에 올릴 실패 경로가 아니다).
- 묶음(Package — 설치 파일과 휴대용 압축 파일이 같은 바탕으로 쓴다)에는 `VERSION` 옆에 `PACKAGE_INFO.json` 이 있다 — 있고 모양이 맞으면 커밋 앞 7자리와 '코드 서명 없음' 한 줄(1.0.0 의 사실: 실행 파일과 설치 파일에 코드 서명이 없다)이 '정보' 카드에 더해진다. 시험 빌드(정보 파일의 `trial` 이 참)면 그 줄 뒤에 '시험 빌드 — 개인 PC 로 보내지 않는 빌드예요' 가 이어진다.(파일 안의 글을 그대로 보이지 않는다: 커밋은 40자리 16진수일 때만 앞 7자리, 안내 글은 이 파일의 고정 문장이고 `channel`·`signed`·`trial` 값이 맞을 때만. 없거나 틀리면 아무것도 더하지 않는다.)
- 정보 파일의 선택 칸 `open_switches`(영문 대문자로 시작하는 대문자·숫자·밑줄 이름 40자 이하로 열두 개 이하 — 켜진 채 출하하는 스위치, 빌드 도구가 출하 표에서 만든다)는 `parse_open_switches` 가 따로 읽는다(`parse_package_info` 의 반환은 그대로다). 모양이 틀리거나 칸이 없으면 빈 튜플이다 — 정보 카드가 실행 때 읽은 열린 스위치와 견줘 다르면 한 줄 알린다(UI1C-BASE B3, 결정 D-946).
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from .text import T

RELEASE_ENV = "CHANCEBLOG_RELEASE"
SOURCE_FILE = "file"                                   # VERSION 파일에서 읽음
SOURCE_DEV = "dev"                                     # 못 읽어 개발 표시
PACKAGE_INFO_NAME = "PACKAGE_INFO.json"                     # 묶음의 정보 파일 — `VERSION` 과 같은 폴더(packaging/make_manifest.py 가 만든다)
PACKAGE_CHANNELS = ("stable", "rc", "dev")                  # 정보 파일의 `channel` 이 이 이름일 때만 안내 한 줄이 켜진다 — 정식(`stable`)·후보(`rc`)는 업데이트 매니페스트·릴리스 사슬이 쓰는 이름이고 `dev` 는 그 두 모양이 아닌 개발 빌드다(packaging/pkgcommon.py 의 CHANNELS 와 같다 — 시험이 지킨다)
PACKAGE_NOTICE = "코드 서명 없음"                            # packaging/pkgcommon.py 의 NOTICE 와 같다 — 시험이 지킨다
PACKAGE_TRIAL_NOTICE = "시험 빌드 — 개인 PC 로 보내지 않는 빌드예요"     # 정보 파일의 `trial` 이 참일 때만 위 안내 뒤에 붙는다(packaging/pkgcommon.py 의 TRIAL_NOTICE 와 같다 — 시험이 지킨다)
COMMIT_LABEL = "커밋"
INFO_READ_LIMIT = 4 * 1024 * 1024                           # 정보 파일은 파일마다 해시 목록이 있어 수백 KB 다 — 이보다 크면 읽지 않는다
OPEN_SWITCHES_MAX = 12                                      # 정보 파일의 `open_switches` 이름은 열두 개 이하 — 더 많으면 칸이 틀린 것으로 보고 무시한다
_OPEN_SWITCH_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,39}")      # 스위치 이름 하나의 모양(영문 대문자·숫자·밑줄) — 파일 안의 글을 그대로 믿지 않는다
_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHORT_COMMIT = re.compile(r"[0-9a-f]{7}")             # 화면에 보이는 커밋 앞 7자리 — 모양이 다르면 보이지 않는다
_NUMBER = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z][0-9A-Za-z.+-]{0,30})?")      # 0.0.0 · 0.1.0-beta · 1.0.0+3 (공백·줄바꿈·글 없음)


@dataclass(frozen=True)
class VersionInfo:
    text: str                                          # 화면에 보일 글 — `v0.0.0` 또는 `개발 버전`
    source: str                                        # `file` 또는 `dev`
    commit: str = ""                                    # 묶음의 `PACKAGE_INFO.json` 에서 읽은 커밋 앞 7자리 — 개발 화면은 빈 글
    notice: str = ""                                    # '코드 서명 없음' — 묶음의 정보 파일이 그렇다고 알릴 때만
    open_switches: tuple = ()                           # 묶음의 `PACKAGE_INFO.json` 선택 칸 `open_switches` — 켜진 채 출하하는 스위치 이름들(칸이 없거나 모양이 틀리면 빈 튜플)

    @property
    def known(self):
        return self.source == SOURCE_FILE


def default_path():
    """저장소 맨 위 폴더의 `VERSION` — `ui/core/version.py` 에서 네 단계 위."""
    return Path(__file__).resolve().parents[4] / "VERSION"


def parse_version(raw):
    """파일 내용 → 번호(`0.0.0` 꼴) 또는 None. 앞뒤 공백·줄바꿈만 허용하고 안에 다른 글이 있으면 못 읽은 것으로 본다(이상한 글을 화면에 그대로 내보내지 않는다)."""
    if not isinstance(raw, str):
        return None
    number = raw.lstrip("\ufeff").strip()                # 메모장 등이 맨 앞에 붙이는 UTF-8 BOM(보이지 않는 글자)은 번호가 아니다
    return number if _NUMBER.fullmatch(number) else None


def _read_info_text(path, reader):
    """`PACKAGE_INFO.json` 글 또는 None(없음·너무 큼·읽기 실패 — 어느 경우도 예외로 번지지 않는다)."""
    try:
        if reader is not None:
            return reader(path)
        if path.stat().st_size > INFO_READ_LIMIT:
            return None
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError, ValueError):
        return None


def parse_package_info(raw, number):
    """묶음의 `PACKAGE_INFO.json` 글 → (커밋 앞 7자리, 안내 글). 못 읽거나 `version` 이 VERSION 과 다르거나(섞인 묶음) 모양이 틀리면 ('', '') — 틀린 정보를 보이지 않는다."""
    if not isinstance(raw, str) or len(raw) > INFO_READ_LIMIT:
        return "", ""
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):                   # 깨진 글·깊게 중첩된 글 — 어느 쪽이든 아무것도 더하지 않는다
        return "", ""
    if not isinstance(data, dict) or data.get("version") != number:
        return "", ""
    git, signing = data.get("git"), data.get("signing")
    commit = git.get("commit") if isinstance(git, dict) else None
    short = commit[:7] if isinstance(commit, str) and _COMMIT.fullmatch(commit) else ""
    unsigned = data.get("channel") in PACKAGE_CHANNELS and isinstance(signing, dict) and signing.get("signed") is False
    if not unsigned:
        return short, ""
    return short, f"{PACKAGE_NOTICE} · {PACKAGE_TRIAL_NOTICE}" if data.get("trial") is True else PACKAGE_NOTICE      # `trial` 은 참(true)일 때만 인정한다 — 글·숫자 1 은 무시


def parse_open_switches(raw, number):
    """묶음의 `PACKAGE_INFO.json` 글 → 선택 칸 `open_switches` 의 이름들(튜플). 칸이 없거나 모양이 틀리면(목록이 아님·글이 아닌 이름·대문자·숫자·밑줄이 아닌 이름·열두 개 초과·같은 이름 두 번) 또는
    정보 파일 자체를 못 읽거나 `version` 이 VERSION 과 다르면 빈 튜플 — 틀린 정보를 보이지 않는다. `parse_package_info` 와 같은 앞 검사를 한다."""
    if not isinstance(raw, str) or len(raw) > INFO_READ_LIMIT:
        return ()
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return ()
    if not isinstance(data, dict) or data.get("version") != number:
        return ()
    names = data.get("open_switches")
    if not isinstance(names, list) or len(names) > OPEN_SWITCHES_MAX or len(set(map(str, names))) != len(names):
        return ()
    if not all(isinstance(name, str) and _OPEN_SWITCH_NAME.fullmatch(name) for name in names):
        return ()
    return tuple(names)


def read_version(path=None, *, reader=None):
    """버전 글과 출처를 정한다 — `reader(path)` 는 시험에서 파일 대신 쓰는 읽개(없으면 UTF-8 로 읽는다 — 맨 앞의 BOM 은 있어도 없어도 같다). 어떤 읽기 실패도 예외로 번지지 않고 `개발 버전` 이 된다."""
    target = Path(path) if path is not None else default_path()
    try:
        raw = reader(target) if reader is not None else target.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError, ValueError):
        raw = None
    number = parse_version(raw)
    if number is None:
        return VersionInfo(T["dev_version"], SOURCE_DEV)
    info_text = _read_info_text(target.with_name(PACKAGE_INFO_NAME), reader)
    commit, notice = parse_package_info(info_text, number)
    return VersionInfo(f"v{number}", SOURCE_FILE, commit, notice, parse_open_switches(info_text, number))


def version_label(info=None):
    """화면에 한 줄로 보일 글 — `v1.4.5` 또는 `v1.4.5 · 커밋 ad363cf`(묶음의 `PACKAGE_INFO.json` 에서 커밋 7자리를 읽었을 때만).
    빌드 정보(커밋)가 없으면 버전 글만 보인다(개발 화면은 `개발 버전`) — 정보가 없는 것을 지어내지 않는다.
    사이드바 아래·설정 '정보' 묶음이 같은 규칙 하나를 쓴다(2027-01-03 밤샘 00:52 — 1.4.5 와 이전 로컬 시험 판본 1.4.6 의 혼선 뒤 기준 버전과 커밋을 함께 보인다)."""
    if info is None:
        return T["dev_version"]
    shown = info.text if isinstance(info.text, str) and info.text else T["dev_version"]
    commit = getattr(info, "commit", "")
    if isinstance(commit, str) and _SHORT_COMMIT.fullmatch(commit):
        return f"{shown} · {COMMIT_LABEL} {commit}"
    return shown


def is_release(environ=None, frozen=None):
    """Release 인가 — 묶음 실행 파일(`sys.frozen` 참)이거나 환경 변수 `CHANCEBLOG_RELEASE` 가 정확히 `1` 일 때. 그 밖의 값(`true`·`0`·빈 글)은 개발로 본다(켜진 줄 알았는데 꺼진 것보다 안전한 쪽이 아니라 **명확한 한 값**만 인정한다)."""
    env = os.environ if environ is None else environ
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    return bool(frozen) or env.get(RELEASE_ENV) == "1"


def release_problem(info, release):
    """Release 인데 버전을 못 읽었으면 쉬운 한국어 안내 글, 아니면 None(개발 화면은 `개발 버전` 으로 계속)."""
    if release and not info.known:
        return T["version_release_error"]
    return None
