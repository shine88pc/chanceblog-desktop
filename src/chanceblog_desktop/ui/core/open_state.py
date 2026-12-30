"""화면이 **지금 어떤 인터넷 기능이 열려 있는지** 읽는 유일한 새 순수 모듈(UI1C-BASE B3, 결정 D-945) — PySide6·서비스·파일·환경 변수를 모른다.

`read_open_state()` 는 `capabilities.py` 의 **읽는 함수만** 부른다(`external_write_enabled()` 같은 `…_enabled()` 열둘과 `open_switch_names()`). 스위치 상수 이름은 이 파일에 글자로도 이름으로도 없다
(`tests/test_net_switches.py` 가 `capabilities.py` 밖의 소스에서 그 이름을 찾는다 — 그래서 쉬운 설명은 스위치 이름이 아니라 **용도** 이름(`KINDS`)으로 만든다). 이 모듈에는 스위치를 켜는 길이 없다:
값을 쓰지 않고(`= True` 도 없다) 읽은 값을 어디에 담아 두지도 않는다 — 부를 때마다 읽는다(값 읽기는 값싸고 시험이 `mock.patch.object` 로 바꾼다).

화면은 이 값으로 **그림을 정한다**: 열리지 않은 기능은 단추를 만들지 않고 서비스를 부르지 않는다(꺼짐 안내 한 줄). 서비스 관문(`require_external_write`·`require_net`·`accepts_input`)은 둘째 방어로 그대로이고,
둘이 어긋나지 않게 관련 상수 여섯의 64가지 조합마다 이 값이 실제 관문의 통과·거절과 같음을 시험이 지킨다(`OpenStateTruthTableTest`) — 관문을 부르는 것은 시험이지 화면이 아니다.

값(모두 읽는 함수에서만 온 참·거짓):
  · `pages_push`    — GitHub 새 가지에 올리기(외부 쓰기 ∧ 가지 올리기). 서비스 용도 `pages_branch` 의 관문과 같다.
  · `pages_site`    — 올린 글의 공개 주소 확인(외부 쓰기 ∧ 사이트 확인). 용도 `pages_site`.
  · `blogger_input` — Blogger 로그인 정보 입력 칸을 받는가(`accepts_input` 과 같다).
  · `blogger_login` — Blogger 로그인·읽기(용도 `blogger_oauth`·`blogger_read`).
  · `blogger_draft` — Blogger 초안 저장((외부 쓰기 ∨ 앱 토글) ∧ 로그인 ∧ 초안 저장, D-1176). 용도 `blogger_draft`.
  · `blogger_app`   — 운영자가 앱 설정에서 켠 Blogger 토글 자체(설정 화면의 켜기·끄기 단추가 본다).
  · `names`         — 실행 때 읽은 열린 스위치 이름들(`open_switch_names()` 그대로 — 진단 정보 한 줄용).
  · `kinds`         — 열린 스위치마다 그 **용도** 이름(`KINDS` 의 순서, 정보 카드의 쉬운 말용) — `names` 와 개수가 늘 같다.
"""
from __future__ import annotations

from dataclasses import dataclass

from ... import capabilities

# 열린 스위치의 용도 이름(스위치 이름이 아니다) — 정보 카드의 쉬운 문구(`ui/core/text.py` 의 `open_kind_<용도>`)가 이 이름으로 만들어진다. 순서가 곧 카드에 보이는 순서다.
KIND_PAGES_BRANCH = "pages_branch"
KIND_PAGES_SITE = "pages_site"
KIND_BLOGGER_INPUT = "blogger_input"
KIND_BLOGGER_OAUTH = "blogger_oauth"
KIND_BLOGGER_DRAFT = "blogger_draft"
KIND_UPDATE_CHECK = "update_check"
KIND_UPDATE_APPLY = "update_apply"
KIND_LOCAL_OCR = "local_ocr"
KIND_EXTERNAL_WRITE = "external_write"
KIND_AI_ASSIST = "ai_assist"
KIND_AI_ASK_DIRECT = "ai_ask_direct"
KIND_TELEGRAM = "telegram"
KIND_NAVER_APIHUB = "naver_apihub"
KINDS = (KIND_PAGES_BRANCH, KIND_PAGES_SITE, KIND_BLOGGER_INPUT, KIND_BLOGGER_OAUTH, KIND_BLOGGER_DRAFT, KIND_UPDATE_CHECK, KIND_UPDATE_APPLY, KIND_LOCAL_OCR, KIND_EXTERNAL_WRITE, KIND_AI_ASSIST, KIND_AI_ASK_DIRECT, KIND_TELEGRAM, KIND_NAVER_APIHUB)


@dataclass(frozen=True)
class OpenState:
    """읽는 순간의 열림 값 — 읽기 전용(바꾸지 못한다). 값이 없던 때의 기본은 모두 닫힘이다."""
    pages_push: bool = False
    pages_site: bool = False
    blogger_input: bool = False
    blogger_login: bool = False
    blogger_draft: bool = False
    blogger_app: bool = False
    blogger_app_names: tuple = ()
    names: tuple = ()
    kinds: tuple = ()


def read_open_state():
    """지금의 `OpenState` — `capabilities` 의 읽는 함수를 **한 번씩만** 불러 같은 순간의 값에서 모두 만든다(읽는 사이에 값이 어긋나지 않는다)."""
    external = capabilities.external_write_enabled()
    branch = capabilities.pages_branch_push_enabled()
    site = capabilities.net_pages_site_enabled()
    oauth = capabilities.net_blogger_oauth_enabled()
    draft = capabilities.net_blogger_draft_enabled()
    entry = capabilities.blogger_oauth_input_enabled()
    update_check = capabilities.net_update_check_enabled()
    update_apply = capabilities.update_apply_enabled()
    local_ocr = capabilities.local_ocr_enabled()
    ai_assist = capabilities.net_ai_assist_enabled()
    ai_ask_direct = capabilities.ai_ask_direct_enabled()
    telegram = capabilities.net_telegram_enabled()
    naver_apihub = capabilities.net_naver_apihub_enabled()
    app = capabilities.blogger_app_enabled()
    on = {KIND_PAGES_BRANCH: branch, KIND_PAGES_SITE: site, KIND_BLOGGER_INPUT: entry, KIND_BLOGGER_OAUTH: oauth, KIND_BLOGGER_DRAFT: draft, KIND_UPDATE_CHECK: update_check,
          KIND_UPDATE_APPLY: update_apply, KIND_LOCAL_OCR: local_ocr, KIND_EXTERNAL_WRITE: external, KIND_AI_ASSIST: ai_assist, KIND_AI_ASK_DIRECT: ai_ask_direct, KIND_TELEGRAM: telegram, KIND_NAVER_APIHUB: naver_apihub}
    return OpenState(pages_push=external and branch, pages_site=external and site, blogger_input=entry, blogger_login=oauth, blogger_draft=(external or app) and oauth and draft, blogger_app=app, blogger_app_names=tuple(capabilities.blogger_app_switch_names()) if app else (),
                     names=tuple(capabilities.open_switch_names()), kinds=tuple(kind for kind in KINDS if on[kind]))


__all__ = ["KINDS", "OpenState", "read_open_state"]
