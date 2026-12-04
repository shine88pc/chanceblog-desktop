"""'GitHub 에 글 올리기'(Pages) 화면(UI1C-PAGES B1, 결정 D-920–D-929)이 아는 값과 공급자의 모양 — 화면은 이 모양만 안다. 실제 서비스(`service/pages_connect.py`·`pages_flow.py`)는 얇은 어댑터(`ui/pages_adapter.py`)가
같은 모양으로 맞추고, 메모리에서만 일하는 가짜(`pages_fake.py`)가 예시·시험을 맡는다.

이 화면이 하는 일은 **사용자가 단추를 눌렀을 때만**이다: 저장소 폴더 연결·연결 끊기·올리기 권한 확인(연결 구역), 올리기·병합했는지 확인·병합하지 않기로 했어요·공개 주소 확인·이 PC 의 기록만 되돌리기(글 상세).
화면을 여는 읽기(`load_connection`)는 파일만 읽는다(하위 프로세스·접속 0). 계획 읽기(`plan_publish`)는 아무것도 쓰지 않는다. 모든 메서드는 **작업 스레드**에서 불린다(화면 스레드가 아니다) — 끝 두 인자는 `progress, cancelled`.
PySide6 도 파일도 서비스도 모른다. 글 제목·폴더·가지 이름·주소는 값 객체의 `repr` 에 나오지 않는다(오류·로그에 새지 않게).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .jobs import JobFailure
from .posts import PAGES

KINDS_OF_FAILURE = ("retry", "wait", "fix_post", "fix_setup", "operator", "internal", "state", "off", "info", "folder_shape")
CONNECTION_STATES = ("none", "connected", "invalid", "unreadable")                  # 연결 안 됨 · 연결됨 · 폴더를 확인해 주세요 · 읽지 못함
PROBLEMS = ("repo", "not_main", "settings", "shape", "config")                    # 폴더를 확인해 주세요 의 종류 — 저장소가 아님·main 이 아님·설정 파일이 깨짐·이 PC 의 보통 폴더 모양이 아님·폴더 안 Git 설정에 위험할 수 있는 줄이 있음(`config`, 켜기 묶음 4-e)
STAGES = ("branch", "merge_check", "verify", "done")                               # 서비스 `PagesPlan.stage` 와 같다 — 올리기 · 병합 기다림 · 공개 확인 · 끝


class PagesFailure(JobFailure):
    """Pages 화면의 실패 — 쉬운 문장(`user_message`)과 진단용 코드, 화면이 다르게 다룰 종류(`kind`)."""

    def __init__(self, user_message, code="", *, kind="internal", retryable=True):
        super().__init__(user_message, code, retryable)
        self.kind = kind if kind in KINDS_OF_FAILURE else "internal"


@dataclass(frozen=True)
class Connection:
    """설정 카드의 연결 상태 한 장 — `state` 가 `connected` 면 `folder`(가린 뒤 줄인 글)·`branch` 가 있고, `invalid` 면 `problem`(`PROBLEMS`)·`code`(진단 코드)가 있다."""
    state: str = "none"
    folder: str = field(default="", repr=False)
    branch: str = ""
    by_environment: bool = False
    problem: str = ""
    code: str = ""
    epoch: object = None                                     # 컨트롤러가 읽기를 시작할 때 붙이는 세대 번호 — 그 뒤에 쓰기가 끝났으면 낡은 값이라 버린다(공급자는 비워 둔다)
    sample: bool = False
    names: str = field(default="", repr=False)               # `problem == "config"` 일 때만 — 위험한 설정 줄의 **고정 이름들**(서비스 오류의 `설정` 칸을 가린 뒤 줄인 글, 값은 없다)

    @property
    def connected(self):
        return self.state == "connected"


@dataclass(frozen=True)
class PlanInfo:
    """올리기 계획의 화면용 모습 — 확인창이 보이는 줄들의 재료다. 서비스가 만든 문장(`actions`)은 담지 않는다(명령줄 이름이 섞여 있다)."""
    project_id: str
    title: str = field(default="", repr=False)
    status: str = ""
    stage: str = "branch"
    category: str = field(default="", repr=False)
    lang: str = ""
    size_bytes: int = 0
    file_name: str = field(default="", repr=False)           # 글 파일 이름의 마지막 한 토막(시각이 든 이름)
    branch: str = field(default="", repr=False)              # 올릴(또는 올린) 새 가지 이름 — 사용자 글에서 온 글자가 없는 정해진 모양
    expected_url: str = field(default="", repr=False)        # 합친 뒤의 공개 주소(글자로만 보인다)
    link: str = field(default="", repr=False)                # GitHub 비교 화면 주소(글자로만 — 앱이 열지 않는다)
    epoch: object = None
    sample: bool = False


@dataclass(frozen=True)
class PagesOutcome:
    """쓰기 하나가 끝난 모습 — `kind` 는 `connected`·`disconnected`·`access_ok`·`published`·`merged`·`not_merged`·`already_published`·`deployed`·`deploy_waiting`·`abandoned`·`legacy_cancelled`.
    화면은 이 값으로 알림을 정하고 **글 상태는 다시 읽어서** 그린다(상태를 이 값에서 지어내지 않는다)."""
    kind: str
    connection: object = None                                # Connection(connected·disconnected)
    plan: object = None                                      # PlanInfo(published — 올린 가지·비교 링크·공개 주소)
    status: str = ""                                         # 서비스가 돌려준 Pages 상태 낱말(알림 문장 고르기용)
    url: str = field(default="", repr=False)                 # 공개를 확인한 주소(deployed)
    by_environment: bool = False


@dataclass(frozen=True)
class ConnectRequest:
    folder: str = field(repr=False)                          # 폴더 고르기 창이 돌려준 위치 — 요청에만 담기고 저장·기록하지 않는다


@dataclass(frozen=True)
class DisconnectRequest:
    confirmed: bool = False                                  # 확인창에서 `끊기` 를 눌렀다(글자 그대로 True 일 때만 서비스를 부른다)


@dataclass(frozen=True)
class PlanRequest:
    project_id: str


@dataclass(frozen=True)
class PublishRequest:
    project_id: str
    confirmed: bool = False                                  # 확인창에서 `올리기` 를 눌렀다(글자 그대로 True 일 때만 서비스를 부른다)


@dataclass(frozen=True)
class MergeCheckRequest:
    project_id: str


@dataclass(frozen=True)
class AbandonRequest:
    project_id: str
    confirmed: bool = False


@dataclass(frozen=True)
class DeployRequest:
    project_id: str


@dataclass(frozen=True)
class LegacyCancelRequest:
    project_id: str
    confirmed: bool = False


class PagesProvider:
    """Pages 화면 데이터 공급자 공통 모양 — 모든 메서드는 작업 스레드에서 불린다. 읽기는 `load_connection`·`plan_publish`, 쓰기는 나머지 여덟(사용자가 눌렀을 때만)."""
    sample = False

    def load_connection(self, progress, cancelled):
        raise NotImplementedError

    def connect(self, request, progress, cancelled):
        raise NotImplementedError

    def disconnect(self, request, progress, cancelled):
        raise NotImplementedError

    def check_access(self, progress, cancelled):
        raise NotImplementedError

    def plan_publish(self, request, progress, cancelled):
        raise NotImplementedError

    def publish(self, request, progress, cancelled):
        raise NotImplementedError

    def merge_check(self, request, progress, cancelled):
        raise NotImplementedError

    def abandon(self, request, progress, cancelled):
        raise NotImplementedError

    def check_deploy(self, request, progress, cancelled):
        raise NotImplementedError

    def cancel_legacy(self, request, progress, cancelled):
        raise NotImplementedError


__all__ = ["AbandonRequest", "ConnectRequest", "Connection", "DeployRequest", "DisconnectRequest", "LegacyCancelRequest", "MergeCheckRequest", "PAGES", "PagesFailure", "PagesOutcome", "PagesProvider", "PlanInfo", "PlanRequest",
           "PublishRequest"]
