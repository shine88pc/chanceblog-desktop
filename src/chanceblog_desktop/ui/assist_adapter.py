"""AI 글쓰기 길의 실제 공급자(AI-1c) — 화면 상태 기계(`ui/core/assist_view.py` 의 `AssistBoard`)가 아는 모양(값 셋 + 호출 열 개)을 서비스·점검표·요청서 쪽 함수(`service/`·`content/quality.py`·`assist/`)에 이어 주는 **한 곳**이다.
`assist/`(요청서·답 읽기·공급자 틀·문장표)를 가져오는 `assist/` 밖 소스는 이 파일과 `ui/assist_plan.py`(순수 접착) 둘뿐이다(문서 알람 (b) — `tests/test_ai_writing_docs.py`). 화면 코드(`ui/core`·`ui/qt`)는 `assist/` 를 가져오지 않고 이 파일이 주는 사전(vm)만 읽는다.

**이 공급자가 하는 일은 모두 작업 스레드에서만 불린다**(보드가 `(progress, cancelled)` 람다로 시작한다). 일은 `보완하기`·`추가 보완`(요청서 만들기 `prepare` — 요청서를 만드는 유일한 호출)과 그 뒤 사용자가 누른 단추(복사 직전 재점검·붙인 답 읽기·합친 글 확인·요약)와
화면이 열릴 때의 점검표 읽기(`assess`)·설정 값 넷 읽고 쓰기·프롬프트 점검뿐이다. 체크박스·방식·프롬프트·카드 펼침은 요청서도 AI 도 부르지 않는다(운영자 정정 K-5).

규칙:
  · **접속 0** — 소켓·HTTP·스레드·시계를 이 파일이 만들지 않는다. 앱이 AI 를 직접 부르는 길은 `assistant`(공급자 틀 `assist.provider.AssistProvider`)가 있을 때만 열리고, 이 판에 들어가는 공급자는 `NullAssistant`(`available` 거짓)뿐이라 복사 길이다.
  · **쓰기는 설정 값 넷 한 파일뿐** — `assist_prefs.json`(체크·방식·프롬프트·고른 말투 프로필 번호 — `service/assist_prefs.py` 가 쓴다, 설정 파일은 건드리지 않는다). 글·요청서·붙인 답·점검 결과는 어디에도 저장하지 않는다.
  · **요청서는 `build_request` 하나로만 만든다**(`prepare` 안에서만) — 재료는 점검표가 잰 값·초안 결과·채널 프로필·사용자가 적은 칸에서만 오고(값마다 출처는 `*_SOURCES` 표) 글 문단 원문은 어디에도 없다. 앱이 채우는 이름 칸(주제·키워드·소제목·독자·말투·글 종류)은
    NFC 로 접고 요청서의 글자표(P0) 밖 글자(긴 줄표·따옴표 따위)는 공백으로 바꿔 넘긴다(`_fit` — 분해형 한글·'주제 — 부제' 가 글자표를 못 통과해 '재료가 모자라요' 로 거절되는 일을 막는다. 글자를 더하지는 않고 길이는 줄이지 않는다 — 길이 상한을 넘는 값은 요청서가
    비운다). 금지 표현·다루지 않을 주제는 NFC 로만 접는다(바꾸면 뜻이 달라진다). 프롬프트와 사용자 사실은 원문 그대로다(D-1102).
  · **붙인 답·직접 받은 답은 `read_answer` 로만 읽는다**(NFC 로 접고) — 읽은 제안마다 화면 쪽 닫힘 점검을 한 번 더 한다: 링크·HTML 모양(`assist_merge.screen_problems`)과 비밀·경로·번호·연락처·보이지 않는 글자 모양(`check_user_text`; 긴 글은 줄 단위로 나눠 모두 본다 — 못 나누면 막는다).
  · 어댑터는 글·요청서·붙인 답·키를 `repr`·예외·로그에 싣지 않는다(손잡이 `repr` 은 글자 수와 차례뿐). 서비스 오류(`AppError`)는 코드만 진단용으로 남기고 화면 문장은 정해진 쉬운 말이다.
"""
from __future__ import annotations

import dataclasses
import functools
import re
import unicodedata

from ..assist import messages as _messages
from ..assist import provider as _provider
from ..assist import reply as _reply
from ..assist import request as _req
from ..assist import session as _session
from ..content import quality as _q
from ..content import quality_rules as _rules
from ..errors import AppError
from ..service import assist_prefs as _prefs
from ..service import tone_profiles as _tone_profiles
from ..service.context import make_context
from . import assist_plan as _plan
from .adapters import is_folder
from .core import assist_merge as _am
from .core import draft_rules as _drules
from .core import quality_text as _qt
from .core.drafts import review_health
from .core.jobs import JobCancelled, JobFailure
from .core.text import T

# ---- 보드가 읽는 값 셋(함수가 아니다) — 문장·단추 이름은 `assist/messages.py` 의 것을 그대로 쓴다(다시 쓰지 않는다) --------------------------------------------------
ACTIONS = {                                      # 단추 열쇠 열여덟 → 이름(`messages.ACT_*` 열여덟과 하나씩 짝 — 시험이 견준다)
    "copy": _messages.ACT_COPY, "edit": _messages.ACT_EDIT, "settings": _messages.ACT_SETTINGS, "place": _messages.ACT_GO_TO_PLACE, "prompt": _messages.ACT_WRITE_PROMPT, "keep": _messages.ACT_KEEP,
    "shorten": _messages.ACT_SHORTEN, "later": _messages.ACT_TRY_LATER, "paste": _messages.ACT_PASTE, "recopy": _messages.ACT_RECOPY, "view": _messages.ACT_VIEW_ONLY, "extra": _messages.ACT_EXTRA,
    "undo": _messages.ACT_UNDO, "save": _messages.ACT_SAVE, "leave": _messages.ACT_LEAVE, "continue": _messages.ACT_CONTINUE, "again": _messages.ACT_PRESS_AGAIN, "retry": _messages.ACT_ASK_AGAIN,
}
KEY_OF_NAME = {name: key for key, name in ACTIONS.items()}
SENTENCE_CODES = (_messages.NO_CONNECTION, _messages.NOTHING_TO_IMPROVE, _messages.EMPTY_PASTE, _messages.CANCELLED, _messages.ROUNDS_EXHAUSTED, _messages.SAVE_CONFIRM)     # 보드가 직접 찾는 상황 문장 여섯


def _sentences():
    found = {}
    for code in SENTENCE_CODES:
        item = _messages.message(code)
        found[code] = {"text": item.text, "actions": tuple(KEY_OF_NAME[name] for name in item.actions)}
    return found


SENTENCES = _sentences()
CONSTANTS = {"ask_limit": _req.MAX_ASK_CHARS, "max_rounds": _session.MAX_ROUNDS, "label_first": _session.LABEL_FIRST, "label_extra": _session.LABEL_EXTRA,
             "modes": tuple((mode, _qt.mode_label(mode)) for mode in _q.MODES)}

MERGE_REASON_SECRET, MERGE_REASON_HEALTH = "키 모양 글", "건강 효과 단정"           # 합친 글을 막는 이유 이름('합쳐 보니 … 때문에 다음 단계로 갈 수 없어요' 에 들어간다) — 초안 화면의 복사 관문이 막는 두 가지와 같다
SCAN_CHUNK = _req.MAX_REQUEST_CHARS                                               # 답 조각의 화면 쪽 점검이 한 번에 보는 글자 수 — 이보다 긴 글은 `check_user_text` 가 읽지 않으므로 줄 단위로 나눠 본다

# ---- 재료마다 출처(보고서의 '칸마다 근거' 표와 시험이 쓴다) — 이 표에 없는 칸은 요청서·점검표에 들어가지 않는다. '못 찾음' 은 이 화면까지 값을 건네 주는 길이 없다는 뜻이다(그 지표는 '재지 못함' 으로 남는다) --------------
POST_INFO_SOURCES = {
    "topic": "초안 결과의 주제(`DraftBody.topic` — 저장한 초안을 열었으면 저장된 주제)",
    "keywords": "초안 결과의 핵심 키워드(`core_keywords`, 없으면 `keyword` 하나)",
    "sub_keywords": "초안 결과의 보조 키워드(`sub_keywords`)",
    "blog": "블로그 구분의 이름표(`service.draft.PLATFORM_NAMES` — '네이버 A' 같은 플랫폼 이름이고 사용자가 정한 표시명이 아니다)",
    "audience": "초안 결과의 대상 독자(`DraftBody.audience`, 저장한 초안이면 채널 프로필의 대상 독자)",
    "tone": "채널 프로필의 말투(`profile.tone` — 프로필이 아직 없으면 비운다)",
    "post_type": "초안 화면의 글 종류(`snapshot['post_type']`)",
}
STRUCTURE_SOURCE = "지금 글의 소제목 이름들 — `assist_merge.headings_of`(점검표의 소제목 수와 개수·순서가 같다는 일치 시험이 있다), 이름 칸이라 NFC 로 접는다"
TABOO_SOURCES = {"phrases": "채널 프로필의 금지 표현(`profile.forbidden_phrases`)", "excluded_topics": "채널 프로필의 다루지 않을 주제(`profile.excluded_topics`)"}
TONE_SOURCE = "고른 말투 프로필의 숫자(`service/tone_profiles.py` 보관 파일 — 이름·참고 글 원문·제목은 넣지 않고 숫자에서 만든 지시문만, D-1173)"
FACTS_SOURCE = "초안 선택 입력 중 경험(`experience`)·의견(`opinion`)·반드시 넣을 문장(`must_include` 줄들)·가격과 날짜(`price_date` 줄들) — 있는 것만 원문 그대로(D-1102 ①)"
MATERIAL_SOURCES = {                              # 점검표 재료(`quality.Materials` 의 칸 전부)
    "must_include": "초안 선택 입력 `must_include` 의 줄들(사용자가 적은 '반드시 넣을 문장')",
    "user_sentences": "`ui/core/draft_rules.user_texts(options)` — 선택 입력에 적은 모든 글(칸마다 한 덩어리, 여러 줄 칸은 줄마다)",
    "experience_given": "초안 선택 입력 `experience` 가 비어 있지 않은가",
    "core_keywords": "초안 결과의 핵심 키워드(없으면 `keyword` 하나)",
    "own_styles": "못 찾음 — 내 글들의 말투 숫자를 이 화면에 건네 주는 길이 없다(말투 지표 11 은 '재지 못함')",
    "other_posts": "못 찾음 — 견줄 다른 글 목록(`Comparable`)을 이 화면에 건네 주는 길이 없다(비슷함 지표 9 는 '재지 못함')",
    "similarity_thresholds": "기본값(건네지 않는다)",
    "season_months": "못 찾음 — 후보의 계절 달이 초안 결과에 실려 오지 않는다(시기 지표 12 는 '재지 못함')",
    "today": "`service.draft.today_kst(ctx)` — 한국 시간의 오늘(`YYYY-MM-DD` 글)",
    "local_path_found": "`service.gate.local_path_problem(제목 + 본문, ctx.local_paths())`",
    "length_min": "네이버는 쓰지 않는다(점검표가 채널 프로필 기준 `profile.min_chars` 를 직접 읽는다). Pages·Blogger 글은 못 찾음(이 화면에 건네 주는 길이 없다 — 글 고치기 갈래의 몫)",
    "length_max": "네이버는 쓰지 않는다(`profile.max_chars`). Pages·Blogger 글은 못 찾음",
    "chars": "네이버는 쓰지 않는다(점검표가 직접 센다). Pages·Blogger 글은 못 찾음",
    "paragraph_max_chars": "네이버는 쓰지 않는다(`profile.paragraph_max_chars`). Pages·Blogger 글은 못 찾음",
    "title_max_chars": "네이버는 쓰지 않는다(`profile.max_title_chars`). Pages·Blogger 글은 못 찾음",
}


# ---- 작은 도구 -------------------------------------------------------------------------------------------------------------------------
NAME_CHARS = "0-9A-Za-z가-힣 .,·:/()+&%'!?\\-–"                                  # 요청서가 이름 칸(주제·키워드·소제목·글 종류)에서 받는 글자 — `assist/request.py` 의 글자표(P0)와 같다(시험이 모든 글자를 견준다)
_NAME_CHAR = re.compile("[" + NAME_CHARS + "]")
_HINT_CHAR = re.compile("[" + NAME_CHARS + "\\x7e]")                              # 대상 독자·말투 칸은 범위를 나타내는 물결표도 받는다(소스에 날것으로 쓰지 않는다)
_LEAD = re.compile("^[^0-9A-Za-z가-힣]+")                                          # 이름 칸은 글자·숫자로 시작해야 한다


def _fit(text, *, hint=False):
    """앱이 채우는 이름 칸의 글 → 요청서 글자표(P0)에 맞춘 글 — NFC 로 접고, 글자표 밖 글자(긴 줄표·따옴표·괄호표·물결표 따위)는 공백으로 바꾼 뒤 공백을 한 칸으로 모으고 맨 앞의 기호를 뗀다.
    글자를 **지우거나 공백으로 바꾸기만** 하고 더하지 않는다(요청서의 글자표가 막으려던 것 — 줄바꿈·표지·인용 기호 — 은 그대로 못 들어간다). 글이 아니면 빈 글. 이렇게 하지 않으면 '주제 — 부제' 처럼 줄표가 든 주제가 '재료가 모자라요' 로 거절된다."""
    if not isinstance(text, str):
        return ""
    allowed = _HINT_CHAR if hint else _NAME_CHAR
    kept = "".join(char if allowed.fullmatch(char) else " " for char in unicodedata.normalize("NFC", text))
    return _LEAD.sub("", " ".join(kept.split()))


def _unfitted_problems(pairs, paths):
    """`_fit` 을 거치기 **전** 의 원본 이름 칸(주제·키워드·소제목·대상 독자·말투·글 종류)에 요청서와 같은 개인정보 점검을 돌려 걸린 것(키·경로·번호·연락처 모양)을 모은다. `_fit` 은 `@`·`\\`·`=`·`_` 같은 글자를
    공백으로 바꾸므로 바뀐 글에서는 이메일·PC 경로·키 모양이 사라져 요청서 안의 점검을 빠져나간다(독립 검증 S 의 F-S1). 보이지 않는 글자·표지 종류는 `_fit` 이 지우므로 보지 않는다. 값은 돌려주지 않는다 → (Problem, …)."""
    found = []
    for where, value in pairs:
        if isinstance(value, str) and value.strip():
            found.extend(item for item in _req.check_user_text(where, value, local_paths=paths) if item.kind in _PRIVATE_KINDS)
    return tuple(found)


def _nfc(text):
    return unicodedata.normalize("NFC", text) if isinstance(text, str) else ""


def _fit_all(values):
    found = []
    for value in values if isinstance(values, (tuple, list)) else ():
        text = _fit(value)
        if text and text not in found:
            found.append(text)
    return tuple(found)


def _strings(values):
    """글인 값만, 비지 않은 것만, 중복 없이(차례 유지) — 글자는 건드리지 않는다."""
    return tuple(dict.fromkeys(item for item in values if isinstance(item, str) and item.strip())) if isinstance(values, (tuple, list)) else ()


def _str(value):
    """글이면 그대로, 아니면 빈 글 — 화면이 건넨 값의 모양이 틀려도 죽지 않고 빈 칸으로 읽는다."""
    return value if isinstance(value, str) else ""


def _text_of(options, name):
    return _str(options.get(name))


def _lines_of(text):
    return tuple(line.strip() for line in text.splitlines() if line.strip())


def _guarded(method):
    """서비스 오류(`AppError`)는 코드만 남긴 `JobFailure` 로 — 화면 문장은 정해진 쉬운 말이다(오류의 세부·경로·글은 화면에 나가지 않는다)."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except AppError as error:
            raise JobFailure(T["job_failed"], code=str(getattr(error, "code", "") or type(error).__name__)) from None
    return wrapper


def message_vm(message, where=None):
    """`assist.messages.Message` → 보드가 읽는 문장 사전 `{code, text, actions:[{key, text}], where}` — 단추 이름은 열쇠로 바꾼다."""
    return {"code": message.code, "text": message.text, "actions": [{"key": KEY_OF_NAME[name], "text": name} for name in message.actions], "where": where}


def _where_for(problems, kinds):
    """프롬프트 칸 안의 걸린 자리(첫 번째) → `{kind: 'user_ask', start, end}` — `위치로 이동` 이 이 자리로 간다. 프롬프트 밖(사실 칸·요청서)은 None."""
    for item in problems:
        if item.kind in kinds and item.where == "user_ask" and item.start >= 0:
            return {"kind": "user_ask", "start": item.start, "end": item.end}
    return None


_PRIVATE_KINDS = (_req.KIND_SECRET, _req.KIND_LOCAL_PATH, _req.KIND_PERSONAL_NUMBER, _req.KIND_CONTACT)
_HIDDEN_KINDS = (_req.KIND_INVISIBLE, _req.KIND_MARKER)


def refusal_vm(refusal):
    """요청서를 만들지 않은 결과(`request.Refusal`) → 문장 사전 — 문장은 `messages.for_refusal` 의 것이고, 프롬프트 안의 걸린 자리가 있으면 `where` 에 담는다."""
    message = _messages.for_refusal(refusal)
    kinds = {_messages.ASK_TOO_LONG: (_req.KIND_ASK_TOO_LONG,), _messages.PRECHECK_BLOCKED: _PRIVATE_KINDS, _messages.PRECHECK_HIDDEN: _HIDDEN_KINDS}.get(message.code, ())
    return message_vm(message, _where_for(refusal.problems, kinds))


def _name_refusal_vm(leaks):
    """앱이 채우는 이름 칸(주제·키워드·소제목·대상 독자·말투·글 종류)의 원본이 키·경로·번호·연락처 모양이라 요청서를 만들지 않았을 때의 문장 사전. 이 걸림은 프롬프트 칸 안의 자리가 없어(`where` 는 None — 보드는 `위치로 이동` 을 숨긴다)
    문장표(AI-1b)의 '(종류와 위치만 알려 드려요)' 는 보이지 않는 위치를 약속하게 된다 → 화면 문구표의 별칭 문장(`assist_name_blocked`)이 어느 칸인지를 **이름으로** 말한다. 칸 이름은 `messages.where_label` 의 닫힌 이름표에서만 오고
    (걸린 값·글자 위치는 쓰지 않는다) 같은 칸은 한 번만 적는다. 코드는 `precheck_blocked` 그대로(문장표의 상황과 같다), 단추는 `직접 고치기` 하나다."""
    names = tuple(dict.fromkeys(_messages.where_label(item.where) for item in leaks))
    return {"code": _messages.PRECHECK_BLOCKED, "text": T["assist_name_blocked"].format(names=", ".join(names)), "actions": [{"key": "edit", "text": ACTIONS["edit"]}], "where": None}


class _Inputs:
    """한 번의 일감이 읽은 글 정보 묶음 — 화면 스냅샷에서 한 번만 뽑는다(점검표·요청서가 같은 값을 보게)."""
    __slots__ = ("kind", "blog", "post_type", "topic", "keywords", "sub_keywords", "audience", "options", "must_include", "user_texts", "experience_given", "facts")

    def __repr__(self):
        return f"_Inputs(kind={self.kind})"


def _inputs_of(snapshot):
    """화면 스냅샷(`{kind, blog, post_type, title, body, context …}`) → `_Inputs`. 종류가 모르는 값이면 ValueError(고정 문구 — 글은 싣지 않는다)."""
    kind = snapshot.get("kind", _q.KIND_NAVER)
    if kind not in _q.KINDS:
        raise ValueError("글 종류가 올바르지 않다")
    context = snapshot.get("context")
    body = getattr(context, "body", None)
    raw = getattr(context, "options", None)
    options = {name: value for name, value in (raw.items() if isinstance(raw, dict) else ()) if isinstance(name, str) and isinstance(value, str)}
    found = _Inputs()
    found.kind = kind
    found.blog = _str(snapshot.get("blog")) or _str(getattr(context, "blog", None))
    found.post_type = _str(snapshot.get("post_type")) or _str(getattr(context, "post_type", None))
    found.topic = _str(getattr(body, "topic", None))
    single = getattr(body, "keyword", None)
    found.keywords = _strings(getattr(body, "core_keywords", ())) or _strings((single,))       # 점검표(재료)는 초안 결과의 글 그대로 읽고, 요청서 칸에 넣을 때만 글자표에 맞춘다(`prepare` — 같은 글을 점검표가 다르게 재지 않게). 글 목록이 아니면 빈 목록으로 읽는다
    found.sub_keywords = _strings(getattr(body, "sub_keywords", ()))
    found.audience = _str(getattr(body, "audience", None))
    found.options = options
    found.must_include = _lines_of(_text_of(options, "must_include"))
    found.user_texts = _drules.user_texts(options)
    found.experience_given = bool(_text_of(options, "experience").strip())
    parts = [text.strip() for text in (_text_of(options, "experience"), _text_of(options, "opinion")) if text.strip()]
    found.facts = "\n".join(parts + list(_lines_of(_text_of(options, "must_include"))) + list(_lines_of(_text_of(options, "price_date"))))
    return found


class ReportHandle:
    """점검표 손잡이 — 보드는 안을 모르고 돌려주기만 한다(`카드['report']`). `prepare` 는 같은 글·같은 기준·같은 재료일 때만 이 점검표를 다시 쓴다(아니면 다시 잰다). 글은 `repr` 에 없다."""
    __slots__ = ("report", "title", "body", "profile", "kind", "title_limit", "headings", "materials")

    def __init__(self, report, title, body, profile, kind, title_limit, headings, materials):
        self.report, self.title, self.body, self.profile, self.kind, self.title_limit, self.headings, self.materials = report, title, body, profile, kind, title_limit, headings, materials

    def same(self, title, body, profile, kind, materials):
        return self.title == title and self.body == body and self.profile == profile and self.kind == kind and self.materials == materials

    def __repr__(self):
        return f"ReportHandle(kind={self.kind}, chars={len(self.body)})"


class RequestHandle:
    """요청서 손잡이 — 보드는 안을 모르고 돌려주기만 한다. 복사 직전 재점검(`recheck`)과 답 읽기(`read`·`ask`)가 이 안의 `Request` 와 읽을 때 쓸 기준(프로필·소제목·제목 길이)을 쓴다. `text` 는 사용자가 복사해 갈 요청서 글이다."""
    __slots__ = ("request", "round", "mode", "kind", "title_limit", "profile", "headings")

    def __init__(self, request, round_, mode, kind, title_limit, profile, headings):
        self.request, self.round, self.mode, self.kind, self.title_limit, self.profile, self.headings = request, round_, mode, kind, title_limit, profile, tuple(headings)

    @property
    def text(self):
        return self.request.text

    def __repr__(self):
        return f"RequestHandle(round={self.round}, chars={self.request.chars})"


class ServiceAssistProvider:
    """AI 글쓰기 길의 공급자 — 값 셋(`available`·`constants`·`actions`·`sentences`) + 호출 열 개. 호출은 모두 작업 스레드에서만 부르고 결과는 사전(vm)이다(모양은 `ui/core/assist_fake.py` 의 가짜와 같다)."""
    constants = CONSTANTS
    actions = ACTIONS
    sentences = SENTENCES

    def __init__(self, data_dir=None, *, context_factory=None, assistant=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context
        self._assistant = assistant if assistant is not None else _provider.NullAssistant()
        self.available = bool(getattr(self._assistant, "available", False))               # 앱이 AI 를 직접 부르는 길 — 이 판에 들어가는 공급자(`NullAssistant`)는 거짓이라 복사 길이다

    def __repr__(self):
        return f"ServiceAssistProvider(available={self.available})"

    # ---- 바탕 -----------------------------------------------------------------------------------------------------------------------
    def _context(self):
        if self._data_dir is not None and not is_folder(self._data_dir):                  # 직접 정한 데이터 폴더가 없거나 파일이면 빈 화면이 아니라 쉬운 안내(다른 어댑터와 같다)
            raise JobFailure(T["data_dir_missing"], code="DATA_DIR_NOT_FOUND")
        return self._factory(data_dir=self._data_dir)

    @staticmethod
    def _local_paths(ctx, *, strict):
        """글에 들어가면 안 되는 이 PC 의 폴더들 — 요청서를 만들고 읽는 일(`strict`)은 못 읽으면 멈추고, 점검표·프롬프트 점검은 데이터 폴더만으로 계속한다(설정이 깨졌을 때 카드가 아예 안 뜨지 않게)."""
        try:
            return tuple(ctx.local_paths())
        except AppError:
            if strict:
                raise
            return (str(ctx.workspace.root),)

    @staticmethod
    def _profile(ctx, inputs):
        """채널 프로필(네이버 글만 — 아직 없으면 None, 점검표가 기본 기준을 읽고 알림을 단다). 설정 파일이 깨졌으면 `AppError`."""
        if inputs.kind != _q.KIND_NAVER:
            return None
        from ..service import draft
        return draft.load_profile(ctx, inputs.blog)[0]

    @staticmethod
    def _materials(ctx, inputs, title, body, paths):
        from ..service import draft, gate
        return _q.Materials(must_include=inputs.must_include, user_sentences=inputs.user_texts, experience_given=inputs.experience_given, core_keywords=inputs.keywords, today=draft.today_kst(ctx),
                            local_path_found=bool(gate.local_path_problem(title + "\n" + body, paths)))

    @staticmethod
    def _measure(inputs, profile, title, body, materials):
        """점검표를 재고 소제목 이름을 읽는다 → `ReportHandle`. 점검표(`assess`)는 작업 스레드에서만 부른다(비슷함 지표의 최악 시간 때문 — 화면 스레드 금지)."""
        report = _q.assess(title, body, kind=inputs.kind, profile=profile, materials=materials)
        limit = int(_rules.profile_value(profile, "max_title_chars")) if inputs.kind == _q.KIND_NAVER else None
        headings = _fit_all(_am.headings_of(body, inputs.kind, limit))
        return ReportHandle(report, title, body, profile, inputs.kind, limit, headings, materials)

    @staticmethod
    def _card(measured):
        card = _plan.card_of(measured.report, headings=measured.headings)
        card["report"] = measured
        return card

    # ---- 설정 값 넷(체크·방식·프롬프트·말투 프로필) ----------------------------------------------------------------------------------------------
    def _prefs_value(self, ctx):
        saved = _prefs.read(_prefs.prefs_path(ctx.workspace))
        try:
            listing = _tone_profiles.list_profiles(ctx)
            profiles = [{"id": entry.profile_id, "name": entry.name} for entry in listing.entries]
            broken = listing.skipped
        except AppError:
            profiles, broken = [], 1
        return {"on": saved.on, "mode": saved.mode, "ask": saved.ask, "tone_profile": saved.tone_profile,
                "tone_profiles": profiles, "tone_profiles_broken": broken}

    @_guarded
    def load_prefs(self, progress, cancelled):
        """저장된 설정 값 넷 `{on, mode, ask, tone_profile}` 와 고를 수 있는 말투 프로필 목록 — 파일이 없거나 틀리면 기본값(해제·자동·빈 글·적용 안 함)이다. 읽기뿐이다."""
        ctx = self._context()
        return self._prefs_value(ctx)

    _REFUSE_KIND = {_prefs.REFUSE_SECRET: _req.KIND_SECRET, _prefs.REFUSE_TOO_LONG: _req.KIND_ASK_TOO_LONG, _prefs.REFUSE_SHAPE: _req.KIND_INVISIBLE, _prefs.REFUSE_MODE: _req.KIND_INVISIBLE}       # 저장 쪽 거절 → 화면 문장 종류

    @_guarded
    def save_prefs(self, change, progress, cancelled):
        """바뀐 칸만 저장하고 저장된 값을 돌려준다. 값이 맞지 않거나 쓰지 못해도 화면에는 조용히 — 읽어 온 값을 돌려줄 뿐이다(알려진 한계: 저장 실패를 사용자에게 알리지 않는다)."""
        ctx = self._context()
        path = _prefs.prefs_path(ctx.workspace)
        picked = {name: change[name] for name in ("on", "mode", "ask", "tone_profile") if isinstance(change, dict) and name in change}
        try:
            _prefs.save(path, **picked)
        except (_prefs.PrefsRefused, AppError):
            pass
        return self._prefs_value(ctx)

    @_guarded
    def sync_ask(self, text, progress, cancelled):
        """프롬프트 점검 + 저장 → `{text, problem}`(`problem` 은 문장 사전 또는 None). 걸리면 저장하지 않는다. 점검은 요청서를 만들 때와 같은 함수(`check_ask`)에 저장 쪽 비밀 점검을 더한 것이다."""
        ctx = self._context()
        text = text if isinstance(text, str) else ""
        paths = self._local_paths(ctx, strict=False)
        problems = list(_req.check_ask(text, local_paths=paths))
        if not any(item.kind in _req.SENSITIVE_KINDS for item in problems) and _prefs.secret_like(text):
            problems.append(_req.Problem(_req.KIND_SECRET, "user_ask", 0, len(text)))
        if not problems:
            try:
                _prefs.save(_prefs.prefs_path(ctx.workspace), ask=text)
            except _prefs.PrefsRefused as refused:
                problems.append(_req.Problem(self._REFUSE_KIND.get(refused.kind, _req.KIND_INVISIBLE), "user_ask", 0, len(text), len(text)))
            except AppError:
                pass                                                                  # 알려진 한계: 저장 실패는 알리지 않는다(다음 변경 때 다시 쓴다)
        return {"text": text, "problem": refusal_vm(_req.Refusal(tuple(problems))) if problems else None}

    # ---- 점검표 -----------------------------------------------------------------------------------------------------------------------
    @_guarded
    def assess(self, spec, progress, cancelled):
        """지금 글의 점검표 카드 `{counts, rows, notes, modes, report}` — 규칙 점검뿐이다(AI·접속 없음). 읽는 것은 화면이 건넨 글·초안 결과·채널 프로필뿐이다."""
        snapshot = spec["snapshot"]
        ctx = self._context()
        paths = self._local_paths(ctx, strict=False)
        inputs = _inputs_of(snapshot)
        profile = self._profile(ctx, inputs)
        title, body = snapshot["title"], snapshot["body"]
        measured = self._measure(inputs, profile, title, body, self._materials(ctx, inputs, title, body, paths))
        if cancelled():
            raise JobCancelled()
        return self._card(measured)

    # ---- 요청서 -----------------------------------------------------------------------------------------------------------------------
    @_guarded
    def prepare(self, spec, progress, cancelled):
        """`보완하기`·`추가 보완` — 점검표(이미 잰 것이 같은 글이면 그대로, 아니면 새로)에서 보완 항목을 정하고 요청서를 만든다(**요청서를 만드는 유일한 호출**).
        → `{request: 손잡이, preview: {included, excluded, text}, card?}` 또는 `{refusal: 문장 사전, card?}`. `card` 는 이 호출 안에서 새로 쟀을 때만 싣는다."""
        snapshot, mode = spec["snapshot"], spec["mode"]
        ask = spec.get("ask") if isinstance(spec.get("ask"), str) else ""
        ctx = self._context()
        paths = self._local_paths(ctx, strict=True)
        inputs = _inputs_of(snapshot)
        profile = self._profile(ctx, inputs)
        title, body = snapshot["title"], snapshot["body"]
        materials = self._materials(ctx, inputs, title, body, paths)
        measured = spec.get("report")
        fresh = not (isinstance(measured, ReportHandle) and measured.same(title, body, profile, inputs.kind, materials))
        if fresh:
            measured = self._measure(inputs, profile, title, body, materials)
        if cancelled():
            raise JobCancelled()
        card = self._card(measured) if fresh else None
        plan = _plan.plan_for(measured.report, mode, headings=measured.headings)
        if not plan.items and not ask.strip():                                      # 보완 항목도 사용자 부탁도 없다 — 요청서를 만들지 않고 왜 없는지만 알린다
            return self._nothing(plan, card)
        names = (("topic", inputs.topic), *(("keyword", item) for item in inputs.keywords), *(("sub_keyword", item) for item in inputs.sub_keywords),
                 ("audience", inputs.audience or getattr(profile, "audience", "")), ("tone", getattr(profile, "tone", "")), ("post_type", inputs.post_type),
                 *(("heading", item) for item in _am.headings_of(body, inputs.kind, measured.title_limit)))
        leaks = _unfitted_problems(names, paths)                                     # `_fit` 앞의 원본 이름이 키·경로·번호·연락처 모양이면 요청서를 만들지 않는다(F-S1 — `_fit` 이 `@`·`\`·`=`·`_` 를 공백으로 바꾸기 전의 글을 본다)
        if leaks:
            return dict({"refusal": _name_refusal_vm(leaks)}, **({"card": card} if card is not None else {}))
        pieces = [_req.PostInfo(topic=_fit(inputs.topic), keywords=_fit_all(inputs.keywords), sub_keywords=_fit_all(inputs.sub_keywords), blog=self._blog_name(inputs.blog), audience=_fit(inputs.audience or getattr(profile, "audience", ""), hint=True),
                                 tone=_fit(getattr(profile, "tone", ""), hint=True), post_type=_fit(inputs.post_type)),
                   _req.Structure(headings=measured.headings),
                   _req.Taboo(phrases=tuple(_nfc(item) for item in getattr(profile, "forbidden_phrases", ()) or ()), excluded_topics=tuple(_nfc(item) for item in getattr(profile, "excluded_topics", ()) or ()))]
        tone_id = spec.get("tone_profile") if isinstance(spec.get("tone_profile"), str) else ""
        if tone_id:
            stored = _tone_profiles.open_profile(ctx, tone_id)          # 없는 번호·깨진 파일이면 요청서를 만들지 않는다(조용히 빼지 않음 — _guarded 가 쉬운 실패로 바꾼다)
            pieces.append(_req.ToneGuide(stored.profile))
        if inputs.facts.strip():
            pieces.append(_req.UserFacts(inputs.facts))
        if ask.strip():
            pieces.append(_req.UserAsk(ask))
        blocked = tuple(spec.get("blocked") or ())
        if blocked:
            pieces.append(_req.BlockedKinds(blocked))
        if plan.items:
            pieces.append(_req.Improvements(plan.items))
        built = _req.build_request(pieces, local_paths=paths, safety_stop=False)
        result = {} if card is None else {"card": card}
        if type(built) is _req.Refusal:
            result["refusal"] = refusal_vm(built)
            return result
        result["request"] = RequestHandle(built, spec.get("round"), mode, inputs.kind, measured.title_limit, profile, measured.headings)
        result["preview"] = {"included": tuple(built.included), "excluded": tuple(built.excluded), "text": built.text}
        return result

    @staticmethod
    def _blog_name(blog):
        from ..service import draft
        return draft.PLATFORM_NAMES.get(blog, "")

    @staticmethod
    def _nothing(plan, card):
        """요청서를 만들 항목이 없을 때의 문장 — 부족이 전혀 없으면 기존 '보완할 곳이 눈에 띄지 않아요', 그 밖(AI 가 못 고치는 부족·회색 방식)은 점검표 카드와 같은 이유 글이다."""
        if plan.status == _plan.NOTHING:
            message = message_vm(_messages.message(_messages.NOTHING_TO_IMPROVE))
        else:
            message = {"code": plan.status, "text": plan.reason, "actions": [{"key": key, "text": ACTIONS[key]} for key in ("prompt", "keep")], "where": None}
        return dict({"refusal": message}, **({"card": card} if card is not None else {}))

    # ---- 복사 길 ----------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _handle(spec):
        handle = spec.get("request")
        if type(handle) is not RequestHandle:
            raise JobFailure(T["job_failed"], code="BAD_REQUEST_HANDLE")
        return handle

    @_guarded
    def recheck(self, spec, progress, cancelled):
        """`복사` 단추 — 복사한 순간부터 요청서가 앱 밖에 있으므로 보내기 직전에 한 번 더 점검한다 → `{ok: True, text}` 또는 `{message}`."""
        handle = self._handle(spec)
        paths = self._local_paths(self._context(), strict=True)
        refusal = _req.recheck(handle.request, local_paths=paths)
        if refusal is None:
            return {"ok": True, "text": handle.request.text}
        return {"message": refusal_vm(refusal)}

    @_guarded
    def read(self, spec, progress, cancelled):
        """`답 읽기` — 붙여 넣은 글을 요청서에 맞춰 읽는다 → `{reading}` 또는 `{message}`. 글은 NFC 로 접어 읽는다."""
        handle = self._handle(spec)
        paths = self._local_paths(self._context(), strict=True)
        return self._read(handle, spec.get("text"), paths)

    # ---- 직접 길(공급자가 있을 때만 보드가 부른다) --------------------------------------------------------------------------------------------
    @_guarded
    def ask(self, spec, progress, cancelled):
        """공급자를 **한 번만** 부르고(`ask_once` — 재시도 0·보내기 직전 점검 포함) 받은 답을 읽는다 → `{reading}` 또는 `{message}`. 취소하면 `JobCancelled`."""
        handle = self._handle(spec)
        paths = self._local_paths(self._context(), strict=True)
        outcome = _provider.ask_once(self._assistant, handle.request, cancelled, local_paths=paths)
        if type(outcome) is _provider.Failure:
            if outcome.kind == _provider.FAIL_CANCELLED:
                raise JobCancelled()
            return {"message": message_vm(_messages.for_failure(outcome))}
        return self._read(handle, outcome.text, paths)

    # ---- 읽은 답 → 화면 값 ------------------------------------------------------------------------------------------------------------
    def _read(self, handle, text, paths):
        reading = _reply.read_answer(_nfc(text), handle.request, profile=handle.profile, local_paths=paths)
        if not reading.ok:
            return {"message": message_vm(_messages.for_reading(reading))}
        return {"reading": self._reading_vm(handle, reading, paths)}

    @staticmethod
    def _risky(text, paths):
        """AI 가 쓴 글에 비밀·경로·번호·연락처·보이지 않는 글자 모양이 있나(`check_user_text` — 요청서의 사용자 글과 같은 점검, 전각 글자·`/home/…` 경로·연락처 포함). 긴 글은 줄 단위로 나눠 모두 보고 한 줄이 상한보다 길면 읽지 못한 것이라 막는다(실패 닫힘)."""
        chunk, size = [], 0
        for line in text.split("\n"):                                                    # 줄바꿈만 가른다(다른 줄 구분 글자는 그대로 두어 `check_user_text` 가 보이지 않는 글자로 본다)
            if len(line) > SCAN_CHUNK:
                return True
            if size + len(line) + 1 > SCAN_CHUNK and chunk:
                if any(item.kind in _req.SENSITIVE_KINDS for item in _req.check_user_text("answer", "\n".join(chunk), local_paths=paths)):
                    return True
                chunk, size = [], 0
            chunk.append(line)
            size += len(line) + 1
        return bool(chunk) and any(item.kind in _req.SENSITIVE_KINDS for item in _req.check_user_text("answer", "\n".join(chunk), local_paths=paths))

    @staticmethod
    def _piece_of(proposal):
        """읽은 제안(`reply.Proposal`) → 합치기 조각(`assist_merge.Piece`) — 소제목 아래 줄들(문단·목록)과 제목 후보. 화면 막힘은 호출하는 쪽이 붙인다."""
        sections = tuple(_am.Section(block.heading, tuple(_am.Line(part.text, part.label == _reply.PART_LIST) for part in block.parts if part.label in (_reply.PART_PARAGRAPH, _reply.PART_LIST)))
                         for block in proposal.blocks)
        return _am.Piece(proposal.number, proposal.kind, sections, tuple(proposal.titles))

    @staticmethod
    def _unique(values):
        return list(dict.fromkeys(item for item in values if item))

    def _item_of(self, proposal, piece):
        verdict = proposal.verdict
        shown = _rules.VERDICT_BLOCK if piece.problems else verdict.verdict                  # 화면 막힘(링크·HTML·비밀 모양)은 관문이 보지 못한 막힘이다 — 낱말과 색이 '통과' 로 남지 않게 막힘으로 보인다
        issue_texts = [_messages.issue_text(issue) for issue in proposal.issues]
        blocked_text = ""
        if not proposal.selectable:
            gate_message = _messages.for_proposal(proposal)
            if gate_message is not None:
                blocked_text = gate_message.text
            elif proposal.truncated:
                blocked_text = _messages.note_text(_reply.Note(_reply.NOTE_TRUNCATED, proposal.number))
            else:
                blocked_text = " ".join(self._unique(issue_texts))
        lines = [line.text for section in piece.sections for line in section.lines] + list(piece.titles)
        preview = [] if verdict.blocked or piece.problems else [_drules.shown(line, 100) for line in lines[:3]]            # 막힌·위험한 제안의 글은 카드에 미리 보이지 않는다
        return {"number": proposal.number, "label": proposal.label, "verdict": shown, "verdict_label": _rules.VERDICT_LABELS[shown], "selectable": proposal.selectable,
                "blocked_text": blocked_text, "short": self._unique(item.short for item in verdict.findings), "reasons": self._unique([item.label for item in verdict.findings] + issue_texts),
                "preview": preview, "titles": list(piece.titles) if not verdict.blocked and not piece.problems else []}

    def _reading_vm(self, handle, reading, paths):
        pieces, items = [], []
        moved = {_rules.VERDICT_PASS: 0, _rules.VERDICT_REVIEW: 0}                           # 관문은 통과·확인 권장이었지만 화면이 막은 제안 수 — 숫자 줄에서만 '막힘' 으로 옮겨 센다(읽은 개수 `reading.counts` 는 그대로 둔다)
        for proposal in reading.proposals:
            piece = self._piece_of(proposal)
            problems = _am.screen_problems("\n".join(piece.texts()), lambda text: self._risky(text, paths))
            if problems:
                piece = dataclasses.replace(piece, problems=problems)
                if proposal.verdict.verdict in moved:                                        # 관문이 이미 막은 제안은 막힘에 이미 들어 있다 — 두 번 세지 않는다
                    moved[proposal.verdict.verdict] += 1
            pieces.append(piece)
            items.append(self._item_of(proposal, piece))
        counts = reading.counts
        shown = ((_rules.VERDICT_PASS, counts.passed - moved[_rules.VERDICT_PASS]), (_rules.VERDICT_BLOCK, counts.blocked + sum(moved.values())), (_rules.VERDICT_REVIEW, counts.review - moved[_rules.VERDICT_REVIEW]))
        counts_line = " · ".join(f"{_rules.VERDICT_LABELS[kind]} {number}" for kind, number in shown)
        notes = [_messages.note_text(note) for note in reading.notes] + [_messages.missing_text(number) for number in reading.missing_numbers]
        return {"kind": handle.kind, "title_limit": handle.title_limit if handle.kind == _q.KIND_NAVER else None, "pieces": tuple(pieces), "items": items, "block_codes": tuple(reading.block_codes),
                "counts_line": counts_line, "notes": notes, "cleaned": _messages.cleaned_text(reading.cleaned)}

    # ---- 합친 글 확인·요약 ----------------------------------------------------------------------------------------------------------
    @_guarded
    def check_merged(self, spec, progress, cancelled):
        """`이대로 사용` 직전 — 합친 글을 한 번 더 점검한다(키 모양 글·건강 효과 단정이면 글에 넣지 않는다 — 초안 화면의 복사 관문이 막는 두 가지와 같다) → `{ok: True}` 또는 `{message}`."""
        snapshot = spec["snapshot"]
        inputs = _inputs_of(snapshot)
        title, body = snapshot["title"], snapshot["body"]
        health = review_health((T["drf_where_title"], _drules.health_units(title)), (T["drf_where_body"], _drules.health_units(body)))
        inspection = _drules.inspect_text(title, body, options=inputs.options, health=health)
        reasons = ([MERGE_REASON_SECRET] if inspection.secret else []) + ([MERGE_REASON_HEALTH] if health.stage == _drules.HEALTH_STOP else [])
        if reasons:
            return {"message": message_vm(_messages.message(_messages.MERGE_BLOCKED, reason=", ".join(reasons)))}
        return {"ok": True}

    @_guarded
    def summarize(self, spec, progress, cancelled):
        """보완된 부분 — 합치기 전·후의 글을 각각 재서 견준다(`quality.compare` → 문장은 `quality_text.summarize`) → `{title, lines, worse_title, worse, skipped, none}`."""
        snapshot = spec["snapshot"]
        ctx = self._context()
        paths = self._local_paths(ctx, strict=False)
        inputs = _inputs_of(snapshot)
        profile = self._profile(ctx, inputs)
        measured = []
        for title, body in (spec["before"], spec["after"]):
            measured.append(self._measure(inputs, profile, title, body, self._materials(ctx, inputs, title, body, paths)))
            if cancelled():
                raise JobCancelled()
        summary = _qt.summarize(_q.compare(measured[0].report, measured[1].report))
        return {"title": summary.title, "lines": [{"metric": item.metric, "text": item.text, "kind": "up"} for item in summary.improved], "worse_title": summary.worse_title,
                "worse": [{"metric": item.metric, "text": item.text, "kind": "down"} for item in summary.worse], "skipped": summary.skipped, "none": not summary.improved}


__all__ = ["ACTIONS", "CONSTANTS", "FACTS_SOURCE", "KEY_OF_NAME", "MATERIAL_SOURCES", "MERGE_REASON_HEALTH", "MERGE_REASON_SECRET", "POST_INFO_SOURCES", "ReportHandle", "RequestHandle", "SENTENCES", "SENTENCE_CODES",
           "STRUCTURE_SOURCE", "ServiceAssistProvider", "TABOO_SOURCES", "TONE_SOURCE", "message_vm", "refusal_vm"]
