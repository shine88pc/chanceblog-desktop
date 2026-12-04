"""시험이 이 빌드의 소스 상수 관문(`capabilities.py`)을 **임시로만** 바꾸는 도우미(시험이 아니다 — PCSEC1).

스위치는 소스 상수다 — 설정·환경 변수·명령줄이 바꿀 수 없고 생산 코드에는 켜기 훅이 없다. 이 빌드가 켠 채 내보내는 것은 아래 `SHIPPED_ON` 표가 말한다(켜기 묶음 OPEN C1, D-950 — 단계 O1·O2·O3 마다 이 표 한 곳만 바뀐다).
기존 게시·자격 증명 구조 시험은 시험 모듈의 `setUpModule` 에서 `mock.patch.object` 로 켜 두고 `tearDownModule` 에서 되돌린다(켠 채로 다른 시험에 새지 않는다). **꺼진 판을 시험하는 쪽**은 `closed_world()`(열 상수를
모두 `False` 로 패치한 합성 닫힌 판 — 1.0.0 과 같은 모양)나 `only_open(...)`(이름들만 열린 합성 판)을 쓴다 — 출하 값이 무엇이든 그 장면이 시험되고, 켜진 판의 어댑터 등록부가 꺼진 판으로 새지 않는다.
"""
import contextlib
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.publish import gitrepo  # noqa: E402

# 이 나무가 켠 채 내보내는 스위치 — 소스 상수가 글자 그대로 True 인 것과 출하 표(`packaging/pkgcommon.py`)의 이름이 모두 이 표와 정확히 같아야 한다(`test_net_switches.ShippedShapeTest` 가 셋을 견준다).
# 켜기 묶음의 단계마다 이 한 곳만 바뀐다: O1 Pages 올리기 셋 → O2 Blogger 로그인 둘 더함 → O3 Blogger 초안 쓰기 하나 더함. 이름은 `capabilities.SWITCH_NAMES` 의 순서다.
SHIPPED_ON = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")
# 그 출하 모양에서 `require_net` 이 지나가는(열린) 용도 — 진리표(`test_net_switches.TRUTH`)가 따로 계산한 값과 같아야 하고, 단계마다 이 표도 함께 바뀐다(O2 가 `blogger_oauth`·`blogger_read`, O3 가 `blogger_draft` 를 더한다).
# `update_check` 는 어느 단계에서도 없다(업데이트 스위치는 켜기 묶음 밖).
OPEN_USES = ("blogger_draft", "blogger_oauth", "blogger_read", "pages_branch", "pages_site")
# `scripts/release_check.py` 5번(Pages)·6번(Blogger) 행이 그 출하 모양에서 내야 하는 상태 — 점검표 요약의 기대도 같이 바뀐다. PASS 는 어느 단계에서도 없다(운영자 실기 없이는 판정되지 않는다).
# 기준(M152 직후 — 스위치가 모두 꺼진 나무)은 PASS 2 · FAIL 0 · 수동(운영자) 8 · 아직(미구현) 2 였다 — 5번은 O1 에서, 6번은 넷(입력·로그인·초안·외부 쓰기)이 모두 켜지는 O3 에서 '아직' 에서 '수동' 으로 오른다.
RELEASE_ROWS = {5: "수동(운영자)", 6: "수동(운영자)"}
RELEASE_COUNTS = {"PASS": 2, "FAIL": 0, "수동(운영자)": 10, "아직(미구현)": 0}
# 켜기 묶음 승인(D-950)에 들지 않아 계속 꺼져 있고 출하 표에 없는 스위치 — 켜지는 순간 시험이 빨개진다. AI 보조 접속(`NET_AI_ASSIST`, 확인 072 ①)도 이 묶음의 승인에 없다(켜는 것은 새 번호로만 — OPENR 의도적 갱신: 이전 판은 이 이름을 몰랐다).
STAYS_OFF = ("LOCAL_OCR", "NET_UPDATE_CHECK", "UPDATE_APPLY", "NET_AI_ASSIST")
SWITCHES = tuple(capabilities.SWITCH_NAMES)

_PATCHERS = {"EXTERNAL_WRITE": [], "BLOGGER_OAUTH_INPUT": [], "LOCAL_OCR": [],
             # 인터넷 접속 스위치 다섯(NET, D-720) — 시험이 임시로만 켠다
             "NET_UPDATE_CHECK": [], "NET_PAGES_SITE": [], "PAGES_BRANCH_PUSH": [], "NET_BLOGGER_OAUTH": [], "NET_BLOGGER_DRAFT": [],
             # 업데이트 설치 스위치(UPDATE 갈래) — 시험이 임시로만 켠다
             "UPDATE_APPLY": [],
             # AI 보완 직접 호출 스위치(AI-2a) — 시험이 임시로만 켠다
             "NET_AI_ASSIST": []}


def shipped_literal(name):
    """소스에 적혀 있어야 하는 글자 그대로의 값(`'True'`·`'False'`) — 출하 표 `SHIPPED_ON` 에 있으면 True."""
    return "True" if name in SHIPPED_ON else "False"


def shipped_open(use):
    """출하 모양에서 그 용도(`OPEN_USES` 의 이름)가 열려 있는가 — 화면의 열림 판정(`ui/core/open_state.py`)이 읽는 값과 같은 뜻이다(`pages_branch` = 올리기 길이 열림 = `OpenState.pages_push`, `pages_site` = 공개 주소 확인 길, `blogger_oauth` = Blogger 로그인, `blogger_draft` = 초안 쓰기)."""
    return use in OPEN_USES


@contextlib.contextmanager
def only_open(*names, **extra):
    """합성 판 — 열 상수를 모두 패치해 `names` 만 글자 그대로 `True` 로 두고 나머지는 `False` 로 둔다(출하 값이 무엇이든 같은 모양). `extra` 는 이름=값으로 한두 개를 따로 덮는다(참 비슷한 값 시험용).
    어댑터 등록부(`service/external.py`)도 비웠다가 나갈 때 원래대로 돌린다 — 켜진 판의 `make_context` 가 꽂은 어댑터가 닫힌 판 시험으로 새지 않고, 닫힌 판에서 꽂은 것이 켜진 판으로 새지도 않는다."""
    from chanceblog_desktop.service import external
    unknown = [name for name in (*names, *extra) if name not in SWITCHES]
    if unknown:
        raise ValueError(f"모르는 스위치 이름: {unknown}")
    before = {kind: external.adapter_factory(kind) for kind in external.registered_kinds()}
    with contextlib.ExitStack() as stack:
        for kind in before:
            external.unregister(kind)
        for name in SWITCHES:
            stack.enter_context(mock.patch.object(capabilities, name, extra.get(name, name in names)))
        try:
            yield
        finally:
            for kind in external.registered_kinds():
                external.unregister(kind)
            for kind, factory in before.items():
                external.register(kind, factory)


def closed_world():
    """합성 닫힌 판 — 열 상수가 모두 `False` 다(1.0.0 과 같은 모양). 켜진 판이 출하되는 지금도 '꺼진 판에서 호출 0' 을 그대로 시험하는 자리다."""
    return only_open()


def use_world(case, *names, **extra):
    """`unittest.TestCase.setUp` 에서 부르면 그 시험이 끝날 때 자동으로 되돌리는 `only_open` — `use_world(self)` 는 닫힌 판이다."""
    manager = only_open(*names, **extra)
    manager.__enter__()
    case.addCleanup(manager.__exit__, None, None, None)


def _on(name):
    patcher = mock.patch.object(capabilities, name, True)
    patcher.start()
    _PATCHERS[name].append(patcher)


def _off(name):
    while _PATCHERS[name]:
        _PATCHERS[name].pop().stop()


def switch_on(name):
    """이름으로 스위치 하나를 시험에서만 임시로 연다(`switch_off` 로 되돌린다 — 켠 채 다른 시험에 새지 않게)."""
    _on(name)


def switch_off(name):
    _off(name)


_TRANSPORT_PATCHERS = []


def local_origin_transport_on():
    """진짜 git·로컬 bare 저장소 시험이 `file` 전송을 임시로 허용한다(`gitrepo._EXTRA_TRANSPORTS` — 시험 접합부. 생산 코드는 https·ssh 만 허용한다)."""
    patcher = mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file",))
    patcher.start()
    _TRANSPORT_PATCHERS.append(patcher)


def local_origin_transport_off():
    while _TRANSPORT_PATCHERS:
        _TRANSPORT_PATCHERS.pop().stop()


APPROVED_OPEN = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")      # 운영자가 승인한 여섯(D-950) — 단계가 몇까지 켜졌든(되돌린 판이어도) '다 켠 모양' 이 필요한 합성 판(등록부 오염 시험)이 쓴다
REGISTRY_KINDS = ("pages_git", "blogger", "update")           # `wiring.register_enabled()` 가 꽂을 수 있는 어댑터 종류 셋(`service/external.py` 의 `KIND_PAGES_GIT`·`KIND_BLOGGER`·`KIND_UPDATE` — 시험이 이름을 견준다)


def external_write_on():
    """외부 Write 관문을 시험에서만 임시로 연다. NET(D-720)부터 올린 글의 공개 주소 확인은 좁은 스위치(`NET_PAGES_SITE`)도 함께 요구하므로, 예전에 `EXTERNAL_WRITE` 하나가 열던 같은 흐름을 이 시험들이 그대로 돌게 그 스위치도 함께 임시로 연다.
    PUBPR(D-740)부터 git 받기·올리기도 좁은 스위치(`PAGES_BRANCH_PUSH`)를 함께 요구하므로 같은 까닭으로 그것도 함께 연다 — 그리고 로컬 bare 저장소(원격 대신 폴더 경로)를 쓰는 시험을 위해 `file` 전송을 임시로 허용한다."""
    _on("EXTERNAL_WRITE")
    _on("NET_PAGES_SITE")
    _on("PAGES_BRANCH_PUSH")
    local_origin_transport_on()


def external_write_off():
    _off("EXTERNAL_WRITE")
    _off("NET_PAGES_SITE")
    _off("PAGES_BRANCH_PUSH")
    local_origin_transport_off()
    # 스위치가 켜진 동안 `make_context` 가 꽂은 어댑터 공장(`wiring.register_enabled` 는 더하기만 한다)이 다른 시험으로 새지 않게 **셋 다** 거둔다 —
    # PUBPR 이전에는 꽂히는 것이 아무 일도 안 하는 자리표시자라 새도 티가 나지 않았지만 지금은 진짜 어댑터라, 새면 기본 문맥의 `backend` 가 `LocalOnlyBackend` 가 아니게 된다.
    # 켜기 묶음(D-950)의 출하 판은 `blogger`·`update` 도 꽂으므로(앱 검사 조각 한 프로세스에서 앞선 시험의 `make_context()` 가 남긴 등록부가 `test_update_folder` 를 빨갛게 했다) 하나만 거두면 모자란다.
    from chanceblog_desktop.service import external
    for kind in REGISTRY_KINDS:
        external.unregister(kind)


def blogger_input_on():
    _on("BLOGGER_OAUTH_INPUT")


def blogger_input_off():
    _off("BLOGGER_OAUTH_INPUT")


def local_ocr_on():
    """글자 읽기 작업자 관문(`LOCAL_OCR`, 결정 D-512)을 시험에서만 임시로 연다 — 켠 채 다른 시험에 새지 않게 `local_ocr_off` 로 되돌린다."""
    _on("LOCAL_OCR")


def local_ocr_off():
    _off("LOCAL_OCR")
