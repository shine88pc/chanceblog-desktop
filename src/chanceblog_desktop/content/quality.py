"""글 품질 점검표 — 글 하나가 **무엇이 모자란가**를 AI 없이 규칙만으로 잰다(AI-1a, 결정 D-1117, 정본 문서 `docs/AI_QUALITY.md`·설계서 B 절).

순수 계산이다 — 접속·파일·시계·무작위가 없고 실행 중 바뀌는 상태가 없다(첫 호출 때 보안 모듈을 한 번 읽는다). AI 를 부르지 않고 오늘 날짜도 인자로 받는다. 결과에는 **글 문장이 한 글자도 담기지 않는다**(칸마다 숫자·짧은 이름·코드뿐 — 시험이 타입과 CANARY 문장으로 확인한다).
화면·요청서·AI 호출·스위치는 이 모듈의 일이 아니다. 이 모듈은 '무엇이 부족한가'만 안다 — 점검 결과를 요청서 재료로 바꾸고 '자동' 일 때 보완 항목을 고르는 이음은 AI-1c 의 몫이다.

**지표 15개**(번호는 설계서 B 표와 같다): 1 분량 · 2 구조 · 3 도입부 · 4 되풀이 · 5 글 모양 깨짐 · 6 AI 흘림 · 7 지어내지 않기 · 8 건강·금융·법률 단정 · 9 비슷함·중복 · 10 제목 · 11 말투 일관성 · 12 시기 맞음 ·
13 사용자 사실 반영 · 14 비밀·개인 정보 · 15 AI 활용 표시. 지표마다 `MetricResult` 하나(상태·단계·재지 못한 이유·잰 값·기준 값·알림)이고 15개가 `QualityReport` 에 번호 순으로 들어간다.
상태는 `충분`(`STATE_OK`) · `부족`(`STATE_LACKING` — 단계 `경고`/`권장`) · `참고 신호`(`STATE_HINT` — 어림 규칙이 걸렸다, 막지 않는다) · `재지 못함`(`STATE_UNKNOWN` — 재료가 없거나 이 종류의 글에 규칙이 없다, **이유 코드**와 함께, 지어내서 '충분' 으로 채우지 않는다) ·
`해당 없음`(`STATE_NA`) 다섯이다. `AI 도움` 표지는 아래 `AI_HELP` 표 하나가 정본이다(`MetricResult.ai_help` 는 그 표를 읽는다). 맨 위의 표 넷(`AI_HELP`·`METRIC_KEYS`·`MODE_METRIC`·`REDUCE_ONLY_SIGNALS`)은 읽기 전용(`MappingProxyType`)이라 실행 중 바뀌지 않는다.

**기준 숫자를 복제하지 않는다**(D-1106): 분량·소제목 수·문단 길이·제목 길이·금칙·표 크기는 프로필(`NaverProfile`)·게이트·검사 모듈의 상수를 **읽는다**(`quality_rules.profile_value`·`draft_body.LOW_CHARS`·`garbage.KINDS`·`style_stats.MIN_SENTENCES` …).
이 모듈이 새로 정하는 숫자는 `INTRO_TABLE`(도입부 어림 규칙)·`SHORTFALL_ORDER`(보완 순서)·몇 가지 상한(`MAX_OTHER_POSTS`·`MAX_PARAGRAPHS_COMPARED`·`MAX_TITLE_COMPARED_CHARS`·`MAX_USER_SENTENCES`) 뿐이고 모두 한 곳에 표로 있다.
기준을 읽은 곳은 결과의 `basis`(이름·값)에 남는다 — 이름은 '프로필의 어느 칸/어느 상수'다.

**글 읽기**: 본문은 마크다운(`#` 소제목·`-`/`1.` 목록·`>` 인용·코드 블록)이거나 규칙 초안처럼 소제목이 한 줄뿐인 평문이다. 소제목(`#` 줄)이 하나라도 있으면 마크다운으로 읽고, 없으면 평문으로 읽어 '한 줄뿐이고 제목 길이 이하이며 마침표로 끝나지 않는 문단'을 소제목으로
어림한다(이 어림은 결과의 알림 `HEADINGS_ESTIMATED` 로 알린다). Pages·Blogger 글은 늘 마크다운이다.

**종류**(`KIND_NAVER`·`KIND_PAGES`·`KIND_BLOGGER`)별 차이: 네이버는 프로필(없으면 `NaverProfile` 기본값)의 기준을 읽는다. Pages·Blogger 는 프로필이 없으므로 분량 기준(`Materials.length_min`·`length_max`)·문단 길이(`paragraph_max_chars`)를 부르는 쪽이 준다 —
주지 않으면 분량은 `재지 못함(NO_CRITERION)`·구조(2)는 규칙이 없어 `재지 못함(NO_RULE)`·도입부의 '너무 긺' 규칙은 건너뛴다(알림 `PARAGRAPH_LIMIT_SKIPPED`). 제목 길이는 `Materials.title_max_chars`, 없으면 글 모델의 제목 상한(`content.model.MAX_TITLE`)이다.

**큰 글·병적 입력**: 본문이나 제목이 `garbage.MAX_SCAN_CHARS`(10만 자)를 넘거나 글을 NFKC·소문자로 풀어서 10만 자(`MAX_EXPANDED_CHARS` — 같은 상수에서 파생한다)를 넘으면 분량(1)·제목(10)만 재고 나머지는 `재지 못함(TOO_LONG)` 이다(합자 `U+FDFA` 한 자가 열여덟 글자로 풀리는 것처럼 원문은 한도 안이어도 풀면 한도를 크게 넘는 글이 있고, `check/similarity` 가 한 번 견줄 때 두 글 합쳐 약 여덟 번 분량을 풀어서 시간이 풀린 길이에 비례해 늘기 때문이다 — 관문은 `NFKC_CHUNK` 자씩 풀어 더하다가 한도를 넘으면 멈추며 결합 글자 이음은 줄인 글로 잰다). 다른 글은 제목·본문·도입부·태그를 붙인 글 가운데 하나라도 넘으면 그 글만 건너뛴다(알림 `OTHER_POSTS_SKIPPED`). AI 흘림 표(6)는 `quality_rules` 의 큰 입력 가드를 그대로 따른다 — 글을 `REPLY_LIMIT_MAX` 자씩 줄 경계에서 나눠 걸고,
`MAX_WHITESPACE_RUN` 자를 넘게 이어진 공백은 줄바꿈 둘로 접어 읽는다(AI 의 답을 막는 AI-4 와 달리 점검표는 글을 막지 않으므로 읽기를 계속한다). 제목 금칙표(10)는 제목의 공백을 하나로 접고 `quality_rules.reply_limit`(제목)
이하일 때만 `title_ban_hits` 를 부른다(넘으면 알림 `TITLE_TABLE_SKIPPED`) — 금지 표현은 그 함수 안에서 제목에만 걸리고 본문에는 `forbidden_hits` 를 부르지 않는다. 그래서 AI-4 의 찾기 함수 셋(`leak_hits`·`title_ban_hits`·`forbidden_hits`)은 늘
AI-4 두 가드의 한도(읽을 길이 — 제목은 `reply_limit`(제목)·본문은 상한 `REPLY_LIMIT_MAX` — 와 `MAX_WHITESPACE_RUN` 넘는 공백 이음)를 지킨 글만 받는다(정규화로 길어지는 합자 같은 글은 늘어난 뒤 길이가 한도를
넘을 수 있으나 선형이다) — 시험이 호출마다 지켜본다. 비슷함(9)은 문단이 `MAX_PARAGRAPHS_COMPARED` 개를 넘는 글을 견주지 않고(내 글이면 `재지 못함(TOO_LONG)`, 다른 글이면 그 글만 건너뛰고 알림 `OTHER_POSTS_SKIPPED`) 다른 글은 `MAX_OTHER_POSTS` 편까지만 견주며, 제목은 정규화(NFKC·소문자·공백과 기호 빼기)한 뒤의 앞 `MAX_TITLE_COMPARED_CHARS` 자만 견준다
(`check/similarity` 의 문단 모양 견주기와 제목 견주기는 되풀이 입력에서 크기의 세제곱에 가깝게 늘어난다). 그래서 점검표의 시간은 글 길이와 견주는 다른 글의 수에는 선형이지만 비슷함(9)만은 입력 모양에 따라 시간이 크게 다르다(무작위 모양은 빠르고 되풀이 모양이 최악이다 — 병적 입력 시험은 선형인 쪽과 아래의 두 상한을 잰다).
한도 안의 최악은 풀어도 길어지지 않는 글이면(한 입력이 문단 모양·제목·글자 수 세 항을 다 키울 때) 다른 글 한 편에 개발 PC 에서 CPU 시간 약 0.15초에서 0.19초이고 200편이면 약 31초에서 37초이며, 풀면 늘어나는 글자로 풀어서 10만 자까지 채운 글이면 내 글만 약 0.8초에서 1.5초에 다른 글 한 편 몫 약 0.3초에서 0.6초를 더해 약 1.1초에서 2.1초이고 200편이면 몫만 약 55초에서 120초다 — 둘 다 참고 측정(CPU 시간·PC 부하에 따라 달라짐)이며 같은 입력을 다시 재면 위쪽 끝이 3%에서 9% 더 나온 적이 있다. 이 둘은 다른 글 한 편 몫과 풀어서 늘어나는 글자로 채운 경우의 값이고, 내 글만 풀어도 안 늘어나는 글자로 채우면 모양에 따라 더 길다(10만 자에 가까운 한 덩이 코드 펜스 약 2.9초에서 3.4초·번호 목록 약 2.7초에서 2.9초·소제목 줄만 이은 글 약 1.9초에서 2.2초 — 참고 측정(CPU 시간·PC 부하에 따라 달라짐)이며 관문이 없던 WIP9 머리에서도 같은 크기라 관문과 무관한 옛부터의 성질이다). 시험이 지키는 것은 숫자가 아니라 모양과 느슨한 상한 둘 — 풀어서 한도를 넘는 글과 다른 글 한 편이 2초 안, 풀어서 한도까지 채운 최악이 8초 안 — 이고, 시험이 지키지 않는 것은 문장의 초 단위 숫자와 점검표 밖에서 같은 견주기를 부르는 길이다(그 길은 이 관문을 지나지 않는다 — D-1117 ⑨). 전의 한도에서 같은 되풀이 입력은 문단 300개에서 한 편에 약 0.9초(200편이면 3분 남짓)·문단 1,000개에서 약 35초(200편이면 약 2시간)·제목 500자에서 약 4.4초(200편이면 약 15분)였고,
전에 적은 시간은 문단 모양이 무작위인 입력만 재서 틀렸고 '한도 안의 최악' 이라고 적은 시간은 풀면 늘어나는 글자를 재지 않아 틀렸다(정정 이력은 D-1117 ⑮). 한도에는 알려진 한계가 있다: 정규화한 제목이 `MAX_TITLE_COMPARED_CHARS` 자를 넘는 두 글은 앞부분만 견주므로 앞이 같고 뒤만 다른 긴 제목 둘은 같은 제목처럼 보일 수 있고, 빈 줄로 가른 항목이 많은 긴 안내글은 문단이 한도를 넘어 `재지 못함(TOO_LONG)` 이 될 수 있다. 정규화한 길이가 `MAX_TITLE_COMPARED_CHARS` 자 이하인 제목은 자르지 않고 원래 제목 그대로 견준다.
`재지 못함(TOO_LONG)` 은 아직 어떤 관문에도 연결돼 있지 않다(AI-1c 가 붙기 전). **그래도 부르는 쪽은 `assess` 를 화면 스레드 밖에서 부른다.** 한도를 더 낮추는 것은 견주지 않는 글이 늘어나는 동작 변경이라 문장이 아니라 새 결정으로 한다(D-1117 ⑨·⑮).

계약(AI-1b·AI-1c 가 부르는 것) — 이 파일 맨 아래 `__all__` 과 같다:
  `assess(title, body, *, kind=KIND_NAVER, profile=None, materials=None)` → `QualityReport`. 글(str)이 아니거나 `kind`·`profile`·재료 모양이 틀리면 ValueError(고정 문구, 입력한 글은 담지 않는다 — 견줄 다른 글의 칸 모양과 오늘 날짜의 `YYYY-MM-DD` 모양도 본다). 프로필 칸 값의 모양은 보지 않는다: 이름 맞는 속성에 엉뚱한 값이 들어 있으면 원시 오류가 그 값을 되풀이할 수 있다(설정 값이며 글 문장은 아니다). 글 내용 때문에 예외가 나지 않는다.
  `compare(before, after)` → `Comparison`(지표마다 나아짐·그대로·나빠짐·새로 생김·비교 못함 + 숫자 변화). '이런 부분이 보완됐어요' 문장의 **유일한 재료**다(AI 의 자기 설명을 쓰지 않는다).
  `shortfall_order(report, *, include_hints=False)` → 번호 튜플 — AI 도움이 예·조건부이고 상태가 `부족` 인 지표를 단계(경고 먼저)·`SHORTFALL_ORDER`·지표 번호 순으로(줄이기만 하면 풀리는 걸림 `REDUCE_ONLY_SIGNALS` 뿐인 지표는 뺀다).
  `mode_availability(report)` → `ModeAvailability` 다섯(자동·분량·구조·도입부·제목)의 쓸 수 있음·이유(없음·재지 못함·해당 없음·넘침).
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from types import MappingProxyType
from typing import NamedTuple

from ..check import claims as _claims
from ..check import garbage as _garbage
from ..check import similarity as _similarity
from . import body_bank as _bank
from . import draft_body as _draft
from . import quality_rules as _rules
from . import style_stats as _style
from .model import MAX_TITLE
from .photo_manifest import personal_number_problem

# ---- 종류·상태·단계·AI 도움 ------------------------------------------------------------------------------------------------------
KIND_NAVER, KIND_PAGES, KIND_BLOGGER = "naver", "pages", "blogger"
KINDS = (KIND_NAVER, KIND_PAGES, KIND_BLOGGER)

STATE_OK = "ok"                      # 충분
STATE_LACKING = "lacking"            # 부족
STATE_HINT = "hint"                  # 참고 신호
STATE_UNKNOWN = "unknown"            # 재지 못함
STATE_NA = "na"                      # 해당 없음
STATES = (STATE_OK, STATE_LACKING, STATE_HINT, STATE_UNKNOWN, STATE_NA)
LEVEL_NONE = ""                      # 부족이 아니면 단계가 없다
LEVEL_WARN = "warn"                  # 경고 — 이 블로그·이 글의 기준을 어겼다
LEVEL_ADVISE = "advise"              # 권장 — 기준은 지켰지만 권장에 못 미친다
LEVELS = (LEVEL_NONE, LEVEL_WARN, LEVEL_ADVISE)

AI_YES, AI_CONDITIONAL, AI_NO, AI_NA = "yes", "conditional", "no", "na"          # 예 / 조건부 / 아니오 / 해당 없음
AI_VALUES = (AI_YES, AI_CONDITIONAL, AI_NO, AI_NA)

LENGTH, STRUCTURE, INTRO, REPEAT, SHAPE, AI_LEAK, NO_INVENT, ADVICE, SIMILAR, TITLE, VOICE, SEASON, USER_FACTS, PRIVACY, AI_NOTICE = range(1, 16)
METRICS = tuple(range(1, 16))
METRIC_KEYS = MappingProxyType({LENGTH: "length", STRUCTURE: "structure", INTRO: "intro", REPEAT: "repeat", SHAPE: "shape", AI_LEAK: "ai_leak", NO_INVENT: "no_invent", ADVICE: "advice", SIMILAR: "similar", TITLE: "title",
                                VOICE: "voice", SEASON: "season", USER_FACTS: "user_facts", PRIVACY: "privacy", AI_NOTICE: "ai_notice"})
# 'AI 도움' 표 — **이 표가 정본이다**(결정 D-1106 ④⑤·`docs/AI_QUALITY.md` §2·§3). 설계서 B 표는 4·11 을 '조건부'로 적었으나 AI-0 가 글 문장을 못 보내는 이번 범위에서 '아니오'로 확정했다(D-1117 에 적음).
AI_HELP = MappingProxyType({LENGTH: AI_CONDITIONAL, STRUCTURE: AI_YES, INTRO: AI_YES, REPEAT: AI_NO, SHAPE: AI_NO, AI_LEAK: AI_NA, NO_INVENT: AI_NO, ADVICE: AI_NO, SIMILAR: AI_CONDITIONAL, TITLE: AI_YES, VOICE: AI_NO,
                            SEASON: AI_CONDITIONAL, USER_FACTS: AI_YES, PRIVACY: AI_NO, AI_NOTICE: AI_NA})

# ---- 재지 못한 이유 코드 · 알림 코드 · 신호 코드 ---------------------------------------------------------------------------------------
REASON_EMPTY = "EMPTY"                          # 글(또는 제목)이 비었다
REASON_TOO_LONG = "TOO_LONG"                    # 글이 읽을 수 있는 길이를 넘었다
REASON_NO_CRITERION = "NO_CRITERION"            # 이 종류의 글에는 분량 기준이 주어지지 않았다
REASON_NO_RULE = "NO_RULE"                      # 이 종류의 글에는 이 규칙이 없다(구조)
REASON_NO_PARAGRAPH = "NO_PARAGRAPH"            # 첫 문단을 찾지 못했다(소제목·목록뿐인 글)
REASON_NO_OTHER_POSTS = "NO_OTHER_POSTS"        # 견줄 다른 글 목록이 없다
REASON_NO_OWN_STYLES = "NO_OWN_STYLES"          # 내 글의 말투 숫자가 없다
REASON_OWN_STYLES_FEW = "OWN_STYLES_FEW"        # 범위를 낼 만큼의 내 글(짧지 않은 글 둘 이상)이 없다
REASON_POST_SHORT = "POST_SHORT"                # 이 글이 짧아 말투 숫자가 흔들린다
REASON_NO_SEASON_INFO = "NO_SEASON_INFO"        # 후보의 계절 정보가 주어지지 않았다
REASON_NO_TODAY = "NO_TODAY"                    # 오늘 날짜가 주어지지 않았다
REASON_NO_USER_FACTS = "NO_USER_FACTS"          # 사용자가 넣은 문장이 없다
REASON_NO_SLOT = "NO_SLOT"                      # AI 반영 여부를 남기는 칸이 아직 없다
REASONS = (REASON_EMPTY, REASON_TOO_LONG, REASON_NO_CRITERION, REASON_NO_RULE, REASON_NO_PARAGRAPH, REASON_NO_OTHER_POSTS, REASON_NO_OWN_STYLES, REASON_OWN_STYLES_FEW, REASON_POST_SHORT,
           REASON_NO_SEASON_INFO, REASON_NO_TODAY, REASON_NO_USER_FACTS, REASON_NO_SLOT)

NOTE_HEADINGS_ESTIMATED = "HEADINGS_ESTIMATED"          # 소제목 표시(`#`)가 없어 한 줄짜리 문단으로 소제목 수를 어림했다
NOTE_DEFAULT_PROFILE = "DEFAULT_PROFILE"                # 프로필이 없어 `NaverProfile` 의 기본 기준을 읽었다
NOTE_KEYWORD_SKIPPED = "KEYWORD_RULE_SKIPPED"           # 핵심 키워드가 없어 키워드 규칙은 건너뛰었다
NOTE_PARAGRAPH_LIMIT_SKIPPED = "PARAGRAPH_LIMIT_SKIPPED"          # 문단 길이 기준이 없어 '너무 긺' 규칙은 건너뛰었다
NOTE_LIMIT_PERSONAL = "LIMIT_PHONE_EMAIL_NAME_ADDRESS"            # 알려진 한계 — 전화·이메일·실명·주소를 찾는 점검은 아직 없다(보내기 전 점검은 AI-1b)
NOTE_LOCAL_PATH_UNCHECKED = "LOCAL_PATH_UNCHECKED"      # 이 PC 의 폴더 경로는 부르는 쪽이 알려 주지 않아 보지 않았다
NOTE_STOP_STAGE_UNCHECKED = "STOP_STAGE_UNCHECKED"      # 주제 안전 판정의 '중지' 단계는 이 층에서 부를 수 없어 보지 않았다
NOTE_CONSULT_DENIAL_UNCHECKED = "CONSULT_DENIAL_UNCHECKED"        # '상담 부정' 표현을 찾는 낱말 표가 없어 보지 않았다
NOTE_PROMISE_UNCHECKED = "TITLE_PROMISE_UNCHECKED"      # 제목의 약속과 본문의 일치는 재지 않는다
NOTE_PREPARING_UNCHECKED = "SEASON_PREPARING_UNCHECKED"           # '준비 시기'(철 직전)는 보지 않는다 — 달 포함 여부만 본다
NOTE_OTHERS_TRIMMED = "OTHER_POSTS_TRIMMED"             # 다른 글이 너무 많아 최근 글만 견줬다
NOTE_OTHERS_SKIPPED = "OTHER_POSTS_SKIPPED"             # 문단이 너무 많거나 풀어서 너무 긴 다른 글은 견주지 않았다(제목·본문·도입부·태그 어느 쪽이든)
NOTE_FACTS_TRIMMED = "USER_SENTENCES_TRIMMED"           # 사용자 문장이 너무 많아 일부만 견줬다
NOTE_TITLE_NOT_SCANNED = "TITLE_TABLE_SKIPPED"          # 제목이 너무 길어 금칙 표는 걸지 않았다
NOTES = (NOTE_HEADINGS_ESTIMATED, NOTE_DEFAULT_PROFILE, NOTE_KEYWORD_SKIPPED, NOTE_PARAGRAPH_LIMIT_SKIPPED, NOTE_LIMIT_PERSONAL, NOTE_LOCAL_PATH_UNCHECKED, NOTE_STOP_STAGE_UNCHECKED, NOTE_CONSULT_DENIAL_UNCHECKED,
         NOTE_PROMISE_UNCHECKED, NOTE_PREPARING_UNCHECKED, NOTE_OTHERS_TRIMMED, NOTE_OTHERS_SKIPPED, NOTE_FACTS_TRIMMED, NOTE_TITLE_NOT_SCANNED)

# 신호 — 어느 하위 규칙이 걸렸나(걸린 순서가 아니라 규칙 순서)
SIG_LENGTH_LOW, SIG_LENGTH_HIGH, SIG_LENGTH_TARGET = "length_low", "length_high", "length_target"
SIG_INTRO_SHORT, SIG_INTRO_LONG, SIG_KEYWORD_MISSING, SIG_CLICHE = "intro_short", "intro_long", "keyword_missing", "cliche"
SIG_TITLE_LONG, SIG_TITLE_BAN, SIG_TITLE_FORBIDDEN = "title_long", "title_ban", "title_forbidden"
SIG_SIMILAR_HIGH, SIG_SIMILAR_WARN = "similar_high", "similar_warn"
SIG_SEASON_OFF = "season_off"
SIG_FACT_MISSING = "fact_missing"
SIG_SECRET, SIG_PERSONAL_NUMBER, SIG_LOCAL_PATH = "secret", "personal_number", "local_path"
VOICE_ITEMS = ("sentence_length", "per_paragraph", "headings", "endings", "question", "list")      # 말투 여섯 항목(`content/style_stats.py` 의 여섯 가지 — 문장 끝은 네 부류를 한 항목으로)

# ---- 새로 정하는 표와 상한(D-1117) ----------------------------------------------------------------------------------------------------
class IntroTable(NamedTuple):
    min_chars: int                   # 첫 문단(공백 포함)이 이보다 짧으면 '너무 짧다' — 앱이 만든 초안 60편의 첫 문단은 64자에서 79자라 걸리지 않는다
    keyword_sentences: int           # 핵심 키워드가 들어 있어야 하는 앞 문장 수
    cliches: tuple                   # (번호, 상투구) — 상투구는 `claims.flat` 모양(띄어쓰기·기호 없음·소문자)이다. 앱이 새로 만든 어림 표다(앱·클라우드 모두 측정이 없다 — 설계서 B 3행)


INTRO_TABLE = IntroTable(
    50, 2,
    ((1, "안녕하세요"), (2, "여러분"), (3, "에대해알아보"), (4, "알아볼까요"), (5, "알아봅시다"), (6, "소개해드리"), (7, "이번포스팅"), (8, "많은분들이궁금"), (9, "궁금해하시는"),
     (10, "시작해볼까요"), (11, "시작해보겠"), (12, "함께알아"), (13, "한번알아보"), (14, "방문해주셔서"), (15, "찾아주셔서"), (16, "이웃님")),
)
# 보완 순서 — 자동 모드('부족한 곳부터')가 이 순서로 고른다. 근거(D-1117): ① 사용자가 직접 적은 사실(13)이 빠졌으면 나머지 보완이 그 위에 쌓이므로 먼저 ② 틀(2) → 도입부(3) → 분량(1): 소제목이 정해져야 그 아래를 채우고,
# 분량은 도입부·구조가 글자 수를 바꾼 뒤에 목표를 맞추는 일이다 ③ 비슷함(9)은 소제목·각도를 바꾸는 일이라 틀이 정해진 뒤 ④ 제목(10)은 본문이 정해진 뒤 본문과 맞게 ⑤ 시기 문장(12)은 맨 끝. 표에 없는 지표는 AI 도움이 '아니오'·'해당 없음' 이다.
SHORTFALL_ORDER = (USER_FACTS, STRUCTURE, INTRO, LENGTH, SIMILAR, TITLE, SEASON)
# 줄이거나 합쳐야만 풀리는 걸림 — AI 보완은 '더하거나 새로 쓰는 일'만이라(총괄 결정 12-03) 이 걸림만 있는 지표는 상태는 그대로 `부족` 으로 보이되 AI 도움(자동 순서·드롭다운 항목)은 켜지지 않는다.
# 소제목이 프로필 상한보다 많음(앱이 만든 초안 60편은 소제목이 7개(36편)와 8개(24편)이고 프로필의 소제목 수는 3개에서 5개라 점검표는 60편 모두를 이렇게 본다)·분량이 상한보다 많음이다.
# 기존 `draft_body` 검사의 소제목 경고는 이와 다르다 — 프로필이 없으면 0편, 프로필을 주면 내용 블록이 6개인 24편에만 나오고 그 숫자는 소제목이 아니라 내용 블록의 수다(D-1117 ⑦). 이 어긋남은 기존 문제라 AI-1c 화면 전에 정한다.
# 소제목 적음·문단 너무 김·목록 필요·분량 모자람은 '모자람'이라 켠다.
REDUCE_ONLY_SIGNALS = MappingProxyType({STRUCTURE: (_rules.STRUCT_HEADINGS_MANY,), LENGTH: (SIG_LENGTH_HIGH,)})
MAX_OTHER_POSTS = 200                # 견주는 다른 글의 수 — 넘으면 날짜가 최근인 글부터(입력 순서와 상관없이 같은 글들)
MAX_PARAGRAPHS_COMPARED = 100        # 문단이 이보다 많은 글은 비슷함을 견주지 않는다(전에는 1,000 에서 300 으로 — D-1117 ⑨·⑮) — `check/similarity` 의 문단 모양 견주기는 되풀이 모양에서 문단 수의 세제곱에 가깝게 늘고 시간이 모양에 따라 크게 다르다
MAX_TITLE_COMPARED_CHARS = 100       # 견줄 때 정규화한 제목의 앞 이만큼만 본다(전에는 `check/similarity` 가 정하는 500자 — D-1117 ⑮) — 제목 견주기도 되풀이 모양에서 글자 수의 세제곱에 가깝다. 정규화한 제목이 이 길이 이하면 한 글자도 안 달라진다
MAX_EXPANDED_CHARS = _garbage.MAX_SCAN_CHARS      # 제목·본문(다른 글은 도입부와 태그를 붙인 글도)을 NFKC·소문자로 풀어서 센 글자 수의 상한 — 읽는 글자 수(원문)의 상한과 같은 값이라 숫자는 `garbage.MAX_SCAN_CHARS` 한 곳에만 있다. 풀어서 이 길이를 넘는 글은 읽지 않는다(내 글은 `재지 못함(TOO_LONG)`, 다른 글은 건너뜀 — D-1117 ⑮ (사))
MAX_USER_SENTENCES = 200             # 견주는 사용자 문장의 수 — 넘는 문장은 견주지 않는다(정렬한 차례로 앞 200개 — 입력 순서와 상관없이 같다)
MAX_MARK_RUN = 30                    # 결합 글자(악센트·모음 표시 등)가 연달아 이어질 수 있는 길이 — 유니코드 '스트림 안전 형식'의 한도다. 넘게 이어진 곳은 넘는 글자를 버리고 읽는다: 기존 검사들의 정규화(NFKC)가 이런 이음에서 제곱 시간이다(D-322)
LEAK_RULES_MARKDOWN_OK = (15, 16)    # 마크다운 글에서는 정상 서식인 AI 흘림 표 줄(`**` 굵게·`#` 제목 줄) — 평문 글(네이버 초안)에서만 흘림으로 센다
MIN_OWN_POSTS = 2                    # 말투(11)는 내 글의 값 범위와 견준다 — 범위가 되려면 말투 숫자를 믿을 만한(짧지 않은) 내 글이 이만큼은 있어야 한다(한 편은 범위가 아니라 점이다)
MAX_VALUE_TEXT = 40                  # 결과 값(`Value`)이 글이면 이 길이까지만 — 글 문장이 아니라 짧은 이름·쉼표로 이은 숫자뿐이라는 약속의 상한
MONTHS_PER_YEAR = 12                 # 달 번호의 상한(달력의 사실)
PERMILLE = 1000                      # 비슷함의 비율(0에서 1 사이)을 천분율 정수로 내보내는 단위(결과에 소수를 두지 않는다)
PRIVACY_DETECTORS = ("scan_secrets", "named_secret_spans", "looks_secret", "personal_number_problem")          # 비밀·개인 정보(14)가 부르는 탐지기 — 결과 `basis` 의 개수가 이 목록의 길이다

# 보완 방식 드롭다운 — 항목 키와 그 항목이 가리키는 지표
MODE_AUTO, MODE_LENGTH, MODE_STRUCTURE, MODE_INTRO, MODE_TITLE = "auto", "length", "structure", "intro", "title"
MODES = (MODE_AUTO, MODE_LENGTH, MODE_STRUCTURE, MODE_INTRO, MODE_TITLE)
MODE_METRIC = MappingProxyType({MODE_LENGTH: LENGTH, MODE_STRUCTURE: STRUCTURE, MODE_INTRO: INTRO, MODE_TITLE: TITLE})
MODE_REASON_NONE, MODE_REASON_NO_SHORTFALL, MODE_REASON_UNMEASURED, MODE_REASON_NOT_APPLICABLE, MODE_REASON_TOO_MUCH = "", "NO_SHORTFALL", "UNMEASURED", "NOT_APPLICABLE", "TOO_MUCH"
MODE_REASONS = (MODE_REASON_NONE, MODE_REASON_NO_SHORTFALL, MODE_REASON_UNMEASURED, MODE_REASON_NOT_APPLICABLE, MODE_REASON_TOO_MUCH)          # 넘침 — 부족은 있으나 줄여야만 풀려서 AI 가 도울 수 없다

CHANGE_IMPROVED, CHANGE_SAME, CHANGE_WORSE, CHANGE_NEW, CHANGE_UNKNOWN = "improved", "same", "worse", "new", "unknown"          # 나아짐 / 그대로 / 나빠짐 / 새로 생김 / 비교 못함
CHANGES = (CHANGE_IMPROVED, CHANGE_SAME, CHANGE_WORSE, CHANGE_NEW, CHANGE_UNKNOWN)


# ---- 결과 자료형 ---------------------------------------------------------------------------------------------------------------------
class Value(NamedTuple):
    """잰 값·기준 값 하나 — 이름은 짧은 코드(`chars`·`profile.min_chars` …), 값은 정수나 짧은 이름뿐이다(글 문장 없음)."""
    name: str
    value: object


def _valid_value(item):
    return isinstance(item, Value) and isinstance(item.name, str) and (isinstance(item.value, str) and len(item.value) <= MAX_VALUE_TEXT or isinstance(item.value, int) and not isinstance(item.value, bool))


@dataclass(frozen=True)
class MetricResult:
    metric: int                      # 1에서 15
    state: str                       # STATES
    level: str = LEVEL_NONE          # 부족이면 `LEVEL_WARN`·`LEVEL_ADVISE`, 아니면 ''
    reason: str = ""                 # 재지 못함이면 REASONS 중 하나, 아니면 ''
    gap: int = 0                     # 충분과의 거리(0 = 충분) — 걸린 곳의 수·모자란 글자 수 같은 정수. 전·후 비교가 이것으로 나아짐을 가른다
    signals: tuple = ()              # 걸린 하위 규칙의 코드(규칙 순서)
    measured: tuple = ()             # `Value` 들 — 잰 값
    basis: tuple = ()                # `Value` 들 — 기준을 읽은 곳과 그 값
    notes: tuple = ()                # 알림 코드(NOTES) — 알려진 한계·건너뛴 규칙

    def __post_init__(self):
        try:
            ok = (isinstance(self.metric, int) and not isinstance(self.metric, bool) and self.metric in METRICS and self.state in STATES and self.level in LEVELS
                  and (self.level == LEVEL_NONE) == (self.state != STATE_LACKING) and (self.reason in REASONS) == (self.state == STATE_UNKNOWN)
                  and isinstance(self.gap, int) and not isinstance(self.gap, bool) and self.gap >= 0 and all(isinstance(code, str) for code in (*self.signals, *self.notes))
                  and all(_valid_value(item) for item in (*self.measured, *self.basis)) and all(code in NOTES for code in self.notes))
        except TypeError:                                      # 칸이 목록이 아니거나 비교할 수 없는 값이면 모양이 틀린 것이다
            ok = False
        if not ok:
            raise ValueError("점검 결과의 칸 모양이 올바르지 않다")

    @property
    def key(self):
        return METRIC_KEYS[self.metric]

    @property
    def ai_help(self):
        return AI_HELP[self.metric]

    def measure(self, name, default=None):
        """잰 값 하나(없으면 `default`)."""
        return next((item.value for item in self.measured if item.name == name), default)

    def basis_value(self, name, default=None):
        return next((item.value for item in self.basis if item.name == name), default)


@dataclass(frozen=True)
class QualityReport:
    kind: str
    results: tuple                   # MetricResult 15개 — 번호 순

    def __post_init__(self):
        if self.kind not in KINDS or not isinstance(self.results, tuple) or tuple(getattr(item, "metric", 0) for item in self.results) != METRICS or not all(isinstance(item, MetricResult) for item in self.results):
            raise ValueError("점검표는 종류 하나와 번호 순 지표 15개여야 한다")

    def result(self, metric):
        if isinstance(metric, bool) or metric not in METRICS:
            raise ValueError("지표 번호는 1에서 15 사이여야 한다")
        return self.results[metric - 1]

    def with_state(self, state):
        """그 상태인 지표의 번호들(번호 순)."""
        return tuple(item.metric for item in self.results if item.state == state)


class Delta(NamedTuple):
    name: str
    before: int
    after: int


class MetricChange(NamedTuple):
    metric: int
    kind: str                        # CHANGES
    before_state: str
    after_state: str
    deltas: tuple                    # `Delta` 들 — 전·후 둘 다 있는 정수 값 가운데 달라진 것(잰 값 순서)


@dataclass(frozen=True)
class Comparison:
    changes: tuple                   # MetricChange 15개 — 번호 순

    def of_kind(self, kind):
        return tuple(item for item in self.changes if item.kind == kind)

    def change(self, metric):
        if isinstance(metric, bool) or metric not in METRICS:
            raise ValueError("지표 번호는 1에서 15 사이여야 한다")
        return self.changes[metric - 1]


class ModeAvailability(NamedTuple):
    mode: str                        # MODES
    metric: object                   # 항목이 가리키는 지표 번호(자동은 None)
    available: bool
    reason: str                      # MODE_REASONS — 쓸 수 있으면 ''
    order: tuple                     # 쓸 수 있으면 고를 지표 번호들(자동은 `shortfall_order`, 나머지는 (지표,)), 아니면 ()
    detail: str = ""                 # 이유가 `UNMEASURED` 일 때 그 지표가 재지 못한 이유 코드(REASONS). 자동 항목과 다른 이유는 ''


@dataclass(frozen=True)
class Materials:
    """선택 재료 — 모두 없어도 된다(없으면 그 재료가 필요한 지표는 `재지 못함` 이유 코드로 남는다). 목록 칸에 하나(글 `str`·`StyleStats`·`Comparable`)만 주면 하나짜리 목록으로 본다(낱말을 글자 하나씩 읽는 실수 방지)."""
    must_include: tuple = ()                 # 사용자가 '반드시 넣을 문장'으로 입력한 문장들 → 13, 그리고 7 의 사용자 문장 예외
    user_sentences: tuple = ()               # 사용자가 선택 입력에 적은 모든 문장 → 7 의 예외(`experience_given` 일 때만)
    experience_given: bool = False           # 사용자가 '실제 경험'을 입력했다 — `check/claims.find_claims` 의 같은 이름 인자
    core_keywords: tuple = ()                # 핵심 키워드들 → 3
    own_styles: tuple = ()                   # 내 글들의 말투 숫자 — `style_stats.StyleStats` 들 → 11
    other_posts: tuple = ()                  # 견줄 다른 글들 — `check/similarity.Comparable` 들 → 9
    similarity_thresholds: object = None     # `similarity.Thresholds`(없으면 기본값) → 9
    season_months: object = None             # 후보의 계절 달(1에서 12 사이의 정수 튜플). None 이면 정보가 없음, () 이면 사계절 글이라 시기를 따지지 않음 → 12
    today: object = None                     # 오늘 날짜(`datetime.date` 또는 'YYYY-MM-DD') — 시계를 읽지 않으므로 부르는 쪽이 준다 → 12
    local_path_found: object = None          # 글에 이 PC 폴더 경로가 있나(True/False) — `service/gate.local_path_problem` 으로 부르는 쪽이 재서 준다(이 층은 서비스를 가져올 수 없다) → 14
    length_min: object = None                # Pages·Blogger 분량 하한(공백 뺀 글자 수 — 서비스의 `gate.LENGTH_MIN[언어]`) → 1
    length_max: object = None                # Pages·Blogger 분량 상한(없어도 된다) → 1
    chars: object = None                     # Pages·Blogger 글의 읽는 글자 수 — 서비스의 `gate.readable_chars` 값(없으면 이 모듈이 어림해 센다) → 1
    paragraph_max_chars: object = None       # Pages·Blogger 문단 길이 기준 → 3 의 '너무 긺'
    title_max_chars: object = None           # Pages·Blogger 제목 길이 기준(없으면 `content.model.MAX_TITLE`) → 10


# ---- 입력 다듬기(모양 틀림은 글을 보기 전에 ValueError) -------------------------------------------------------------------------------
_MARK_CATEGORIES = ("Mn", "Mc", "Me")                                                         # 결합 글자 — 글자에 붙어 모양을 바꾸는 표시(악센트·모음 표시 …)
_MARK_CANDIDATE = re.compile(r"[^\w\s]{%d}" % (MAX_MARK_RUN + 1))                          # 걸러내기 — 결합 글자는 글자·숫자도 공백도 아니라서, 그런 글자가 한도를 넘게 이어지지 않으면 줄일 곳이 없다


def _trim_marks(text):
    """결합 글자가 `MAX_MARK_RUN` 개를 넘게 이어진 곳에서 넘는 글자를 뺀 글 — 그런 곳이 없으면 같은 글(같은 객체)이다. 정규화(NFKC)를 하는 기존 검사에 넘기기 **전에** 거친다(제곱 시간이 되는 이음을 막는다).
    낱말 규칙은 결합 글자를 세지 않으므로 결과를 바꾸지 않고, 글자 수·문단 길이처럼 길이를 재는 곳은 줄이지 않은 글로 잰다(줄인 글로 재면 긴 글이 짧아 보여 '충분' 이 지어진다)."""
    if not isinstance(text, str) or text.isascii() or not _MARK_CANDIDATE.search(text):
        return text
    kept, run, dropped = [], 0, False
    for char in text:
        if unicodedata.category(char) in _MARK_CATEGORIES:
            run += 1
            if run > MAX_MARK_RUN:
                dropped = True
                continue
        else:
            run = 0
        kept.append(char)
    return "".join(kept) if dropped else text                 # 걸러내기를 지났어도(기호가 길게 이어진 글) 줄일 곳이 없으면 같은 글


def _trim_other(item):
    """견줄 다른 글(`Comparable`)에서 글 칸(제목·본문·도입부·태그)만 `_trim_marks` 로 줄인 글 — 바뀐 곳이 없으면 같은 객체."""
    title, body, intro = _trim_marks(item.title), _trim_marks(item.body), _trim_marks(item.intro)
    tags = tuple(_trim_marks(tag) if isinstance(tag, str) else tag for tag in item.tags)
    if title is item.title and body is item.body and intro is item.intro and tags == tuple(item.tags):
        return item
    return replace(item, title=title, body=body, intro=intro, tags=tags)


def _expanded_over(text, limit=MAX_EXPANDED_CHARS):
    """글이 한도를 넘게 긴가 — 원문이 `limit` 자를 넘거나, NFKC·소문자로 푼 글자 수가 `limit` 자를 넘으면 참이다. `ﷺ` 한 자가 열여덟 자로 풀리는 것처럼 풀면 늘어나는 글자로 채운 글은 원문이 한도 안이어도 정규화를 부르는 검사가 원문의 열여덟 배까지 읽는다.
    `garbage._nfkc` 처럼 `NFKC_CHUNK` 자씩 나눠 풀며(긴 결합 글자 이음을 한 덩어리로 풀면 제곱 시간이다 — D-322) 합이 한도를 넘는 것이 정해지면 거기서 멈춘다: 일의 양이 한도에 비례한다. 공백·기호를 빼지 않고 센다 — `‴` 처럼 기호로만 풀리는 글자도 센다
    (기호를 뺀 `similarity.normalize` 의 길이로 재면 이런 글자를 놓치고, 그 길이를 한 번에 재면 관문 자체가 2초 넘게 걸린다). 조각 합은 한 번에 푼 길이와 양쪽으로 어긋난다(WIP11 정정): 조각 경계에서 앞 글자와 합쳐지지 못한 결합 글자·한글 자모는 경계마다 많게는 2글자를 더 세고,
    분해된 그리스 ι·υ 이음(U+0308 뒤 악센트 — 글자로는 U+0390·U+03B0·U+1FD2·U+1FD3·U+1FD7·U+1FE2·U+1FE3·U+1FE7 여덟)이 경계에서 악센트와 갈리거나 결합 글자 순서 바꿈(`I` + U+0308 + U+0301 뒤 U+0323 같은)이 경계 너머에서 일어나면 1글자를 덜 센다(한 번에 풀면 한 글자로 합쳐졌다가 소문자로 바꿀 때 도로 세 글자가 된다 — 경계마다 1글자·2글자는 열거한 공간의 측정이며 증명은 아니다: 모든 코드 포인트의 분해열 전수는 파이썬 3.12.0·유니코드 15.0.0 과 3.10.5·유니코드 13.0.0 에서 같다). 그래서 원문이 한도 이하이면 경계가 최대 195개라
    한 번에 푼 길이가 한도를 최대 195자(약 0.2%) 넘고도 통과하는 글이 있고(조작한 글로 재현 — 조각 합이 더 짧은 가장 작은 글은 513자, `a` 510개 뒤에 U+03B9 + U+0308 + U+0301 이며, 통과하는 가장 작은 예는 한도 513 에 `a` 509개·`ß`·U+03B9 + U+0308 + U+0301 이다) 한 번에 푼 길이가 한도 이하인데 넘는다고 하는 글도 최대 390자(2 × 195) 밑까지 있다. 시간에는 영향이 없다: 관문의 일은 조각 196개 이하이고 그 뒤의 일은 한 번에 푼 길이에 비례한다.
    D-1117 ⑮ 의 (사) 와 `ExpandedLimitTest` 가 이 모양을 고정 입력으로 못박는다."""
    if len(text) > limit:
        return True
    total, step = 0, _garbage.NFKC_CHUNK
    for start in range(0, len(text), step):
        total += len(unicodedata.normalize("NFKC", text[start:start + step]).casefold())
        if total > limit:
            return True
    return False


def _is_int(value, low=1):
    return isinstance(value, int) and not isinstance(value, bool) and value >= low


def _listing(value, name, single=()):
    if value is None:
        return ()
    if isinstance(value, str) or (single and isinstance(value, single)):
        return (value,)
    if isinstance(value, (bytes, bytearray)) or not isinstance(value, Iterable):
        raise ValueError(f"{name} 는 글이나 목록이어야 한다")
    return tuple(value)


def _texts(value, name):
    items = _listing(value, name)
    if not all(isinstance(item, str) for item in items):
        raise ValueError(f"{name} 의 항목은 글이어야 한다")
    return items


def _clean(value, name):
    return tuple(_trim_marks(item) for item in _texts(value, name))


def _optional_int(value, name, low=1):
    if value is not None and not _is_int(value, low):
        raise ValueError(f"{name} 는 {low} 이상의 정수나 None 이어야 한다")
    return value


_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")                  # 오늘 날짜 글의 모양 — `date.fromisoformat` 은 파이썬 판마다 받는 모양이 달라(3.11 부터는 `20261203` 같은 글도 받는다) 먼저 이 모양만 통과시킨다
_COMPARABLE_TEXTS = ("title", "body", "intro", "date")                  # 견줄 다른 글(`Comparable`)의 글 칸 — 글(str)이어야 한다
_COMPARABLE_LISTS = ("tags", "images")                                  # 견줄 다른 글의 목록 칸 — 글의 튜플(목록도 받는다)이어야 한다
_PROFILE_FIELDS = ("min_chars", "max_chars", "subheading_min", "subheading_max", "paragraph_max_chars", "max_title_chars", "require_list", "forbidden_phrases")          # 점검표가 프로필에서 읽는 칸 — 프로필 객체는 이 이름의 속성이 하나라도 있으면 된다


def _comparable_shaped(item):
    """견줄 다른 글(`Comparable`)의 칸 모양이 맞나 — 글 칸(제목·본문·도입부·날짜)은 글(str), 태그·이미지는 글의 튜플(목록도 받는다). `Comparable` 은 칸 모양을 검사하지 않아 틀린 모양이 정렬·견주기까지 가면 원시 TypeError 가 새므로 그 전에 거른다."""
    return (all(isinstance(getattr(item, name), str) for name in _COMPARABLE_TEXTS)
            and all(isinstance(getattr(item, name), (tuple, list)) and all(isinstance(entry, str) for entry in getattr(item, name)) for name in _COMPARABLE_LISTS))


def _profile_shaped(profile):
    """프로필 칸이 `None` 이거나 점검표가 읽는 칸(`_PROFILE_FIELDS`)을 속성으로 가진 객체인가 — `NaverProfile` 이든 이름이 같은 속성만 있는 객체든 된다(`quality_rules.profile_value` 의 약속). 숫자·글·목록·사전이 조용히 '프로필 없음' 처럼 읽히지 않게 거른다."""
    return profile is None or any(hasattr(profile, name) for name in _PROFILE_FIELDS)


class _Given(NamedTuple):
    must: tuple
    users: tuple
    experience: bool
    keywords: tuple
    styles: tuple
    others: tuple
    thresholds: object
    months: object
    today: object
    local_path: object
    length_min: object
    length_max: object
    chars: object
    paragraph_max: object
    title_max: object


def _given(materials):
    if materials is None:
        materials = Materials()
    if not isinstance(materials, Materials):
        raise ValueError("재료는 Materials 여야 한다")
    styles = _listing(materials.own_styles, "own_styles", _style.StyleStats)
    if not all(isinstance(item, _style.StyleStats) for item in styles):
        raise ValueError("own_styles 의 항목은 StyleStats 여야 한다")
    others = _listing(materials.other_posts, "other_posts", _similarity.Comparable)
    if not all(isinstance(item, _similarity.Comparable) and _comparable_shaped(item) for item in others):
        raise ValueError("other_posts 의 항목은 Comparable 이어야 한다")
    thresholds = materials.similarity_thresholds
    if thresholds is not None and not isinstance(thresholds, _similarity.Thresholds):
        raise ValueError("similarity_thresholds 는 Thresholds 여야 한다")
    months = materials.season_months
    if months is not None:
        months = _listing(months, "season_months")
        if not all(_is_int(item) and item <= MONTHS_PER_YEAR for item in months):
            raise ValueError("season_months 의 항목은 1에서 12 사이의 정수여야 한다")
        months = tuple(sorted(set(months)))
    today = materials.today
    if isinstance(today, str):
        try:
            if not _ISO_DATE.fullmatch(today):                        # `YYYY-MM-DD` 한 모양만 — 파이썬 판마다 달리 받는 `20261203`·`2026-W49-4` 같은 글은 거절한다
                raise ValueError
            today = date.fromisoformat(today)
        except ValueError:
            raise ValueError("today 는 날짜(YYYY-MM-DD)여야 한다") from None
    elif today is not None and not isinstance(today, date):
        raise ValueError("today 는 날짜(YYYY-MM-DD)여야 한다")
    if not isinstance(materials.experience_given, bool):
        raise ValueError("experience_given 은 참/거짓이어야 한다")
    if materials.local_path_found is not None and not isinstance(materials.local_path_found, bool):
        raise ValueError("local_path_found 는 참/거짓이나 None 이어야 한다")
    return _Given(_clean(materials.must_include, "must_include"), _clean(materials.user_sentences, "user_sentences"), materials.experience_given, _clean(materials.core_keywords, "core_keywords"), styles,
                  tuple(_trim_other(item) for item in others),
                  thresholds, months, today, materials.local_path_found, _optional_int(materials.length_min, "length_min"), _optional_int(materials.length_max, "length_max"), _optional_int(materials.chars, "chars", 0),
                  _optional_int(materials.paragraph_max_chars, "paragraph_max_chars"), _optional_int(materials.title_max_chars, "title_max_chars"))


# ---- 본문 읽기(마크다운·평문) --------------------------------------------------------------------------------------------------------
_ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*))?$")          # `render/markdown.py` 와 같은 모양 — 어느 단계든 소제목 하나. 글은 줄 끝까지 받고 닫는 샵·끝 공백은 `_atx_text` 가 뗀다(느긋한 `(.*?)` 뒤에 선택 묶음과 `$` 가 오는 옛 한 줄 정규식은 줄 안 긴 공백에서 글자 수의 제곱 시간이었다 — D-1117 ⑮)
_FENCE = re.compile(r"^ {0,3}(`{3,}|" + _style.TILDE + r"{3,})[^\n]*$")                # 물결 글자는 소스에 직접 쓰지 않는다 — `style_stats.TILDE` 를 쓴다
_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_QUOTE = re.compile(r"^ {0,3}>[ ]?")
_BULLET = re.compile(r"^ *(?:[-*+•ㆍ▪○●□■▶✔])[ \t]+\S")
_ORDERED_FIRST = re.compile(r"^ *1[.)][ \t]+\S")                                    # 번호 목록은 1 로 시작할 때만 목록이다('2026. 10. 30' 같은 글이 목록이 되지 않게)
_ORDERED = re.compile(r"^ *\d{1,9}[.)][ \t]+\S")
_MARK = re.compile(r"^ *(?:[-*+•ㆍ▪○●□■▶✔]|\d{1,9}[.)])[ \t]+")
_DECLARATIVE_END = re.compile(r"[.!。！…][\"'”’」』)\]]*$")                       # 평서문·감탄문으로 끝남 — 평문에서 소제목이 아니라 문단으로 본다
_INVISIBLE = _garbage._INVISIBLE


def _atx_text(rest):
    """소제목 줄에서 `_ATX` 가 받은 글(`#` 묶음과 공백 뒤, 없으면 None)에서 닫는 샵(앞에 공백이나 탭이 있는 `#` 이음)과 끝 공백을 뗀 글. 옛 한 줄 정규식(소제목 글을 느긋한 반복으로 받고 닫는 샵·끝 공백을 정규식 안에서 맞췄다 — D-1117 ⑮)이 돌려주던
    소제목 글과 모든 줄에서 같다(시험이 작은 알파벳 전수와 긴 무작위·되풀이 줄로 옛 정규식과 맞대 본다). `str` 메서드뿐이라 줄 길이에 선형이다."""
    if not rest:
        return ""
    text = rest.rstrip(" \t")
    without = text.rstrip("#")
    if len(without) < len(text) and without.endswith((" ", "\t")):
        text = without.rstrip(" \t")
    return text


class _Block(NamedTuple):
    kind: str                        # heading · paragraph · list · quote · fence
    text: str                        # 줄을 한 칸으로 이은 글(목록·인용은 표시를 뗀 글)
    lines: int


def _item(line):
    return bool(_BULLET.match(line) or _ORDERED.match(line))


def _starts_block(line):
    return bool(_FENCE.match(line) or _ATX.match(line) or _RULE.match(line) or _QUOTE.match(line) or _BULLET.match(line) or _ORDERED_FIRST.match(line))


def _squeeze(parts):
    return " ".join(" ".join(parts).split())


def _blocks(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out, size, i = [], len(lines), 0
    markdown = False
    while i < size:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        fence = _FENCE.match(line)
        if fence:
            char, width = fence.group(1)[0], len(fence.group(1))
            j, body = i + 1, []
            while j < size and not (set(lines[j].strip()) == {char} and len(lines[j].strip()) >= width):
                body.append(lines[j])
                j += 1
            if body:
                out.append(_Block("fence", _squeeze(body), len(body)))
            i = j + 1
            continue
        if _RULE.match(line):
            i += 1
            continue
        atx = _ATX.match(line)
        if atx:
            content = _atx_text(atx.group(2)).strip()
            if content:
                out.append(_Block("heading", content, 1))
                markdown = True
            i += 1
            continue
        if _QUOTE.match(line):
            j, inner = i, []
            while j < size and _QUOTE.match(lines[j]):
                inner.append(_QUOTE.sub("", lines[j], count=1))
                j += 1
            out.append(_Block("quote", _squeeze(inner), len(inner)))
            i = j
            continue
        if _BULLET.match(line) or _ORDERED_FIRST.match(line):
            j, region = i, []
            while j < size:
                row = lines[j]
                if not row.strip():
                    k = j
                    while k < size and not lines[k].strip():
                        k += 1
                    if k < size and (_item(lines[k]) or lines[k].startswith("  ")) and not _RULE.match(lines[k]):
                        j = k
                        continue
                    break
                if (_item(row) or row.startswith("  ")) and not (_RULE.match(row) and not row.startswith("  ")):
                    region.append(_MARK.sub("", row, count=1))
                    j += 1
                    continue
                break
            out.append(_Block("list", _squeeze(region), len(region)))
            i = j
            continue
        j, paragraph = i + 1, [line]
        while j < size and lines[j].strip() and not _starts_block(lines[j]):
            paragraph.append(lines[j])
            j += 1
        out.append(_Block("paragraph", _squeeze(paragraph), len(paragraph)))
        i = j
    return out, markdown


def _plain_headings(blocks, limit):
    """평문(소제목 표시 없음)의 소제목 어림 — 한 줄뿐이고 `limit`(제목 길이 상한) 이하이며 평서문 끝으로 끝나지 않는 문단."""
    return [_Block("heading", item.text, 1) if item.kind == "paragraph" and item.lines == 1 and len(item.text) <= limit and not _DECLARATIVE_END.search(item.text) else item for item in blocks]


def _chars(text):
    return len("".join(_INVISIBLE.sub("", text).split()))


# ---- 한 번의 점검이 함께 쓰는 것 ---------------------------------------------------------------------------------------------------
def _value(name, value):
    return Value(name, int(value) if isinstance(value, bool) else value)


def _result(metric, state, level=LEVEL_NONE, *, gap=0, signals=(), measured=(), basis=(), notes=()):
    return MetricResult(metric, state, level, "", gap, tuple(signals), tuple(measured), tuple(basis), tuple(notes))


def _unknown(metric, reason, *, measured=(), basis=(), notes=()):
    return MetricResult(metric, STATE_UNKNOWN, LEVEL_NONE, reason, 0, (), tuple(measured), tuple(basis), tuple(notes))


def _unify_line_ends(text):
    """줄 끝을 모두 LF 로 — CRLF(윈도 편집기)·CR(옛 Mac)도 같은 글로 읽는다(기존 비슷함 검사가 문단을 `\\n` 으로만 가르는 일 등이 줄 끝 때문에 달라지지 않게). 보이지 않는 글자는 세지 않으므로 글자 수는 같다."""
    return text.replace("\r\n", "\n").replace("\r", "\n") if "\r" in text else text


class _Context:
    def __init__(self, title, body, kind, profile, given):
        title, body = _unify_line_ends(title), _unify_line_ends(body)
        self.raw_title, self.raw_body, self.kind, self.profile, self.given = title, body, kind, profile, given
        body_too_long, title_too_long = len(body) > _garbage.MAX_SCAN_CHARS, len(title) > _garbage.MAX_SCAN_CHARS
        self.title = title if title_too_long else _trim_marks(title)          # 정규화하는 기존 검사에는 이 글을 넘긴다 — 길이를 재는 곳(분량·문단·제목 글자 수)은 `raw_*` 로 잰다(`_trim_marks` 설명)
        self.body = body if body_too_long else _trim_marks(body)
        if not body_too_long and _expanded_over(self.body):               # 원문은 한도 안이지만 풀면 한도를 넘는 글(`ﷺ` 처럼 풀면 늘어나는 글자로 채운 글) — 정규화를 부르는 검사에 넘길 글(`_trim_marks` 로 줄인 글)로 세고, 넘으면 큰 글로 보고 원문을 그대로 둔다
            body_too_long, self.body = True, body
        if not title_too_long and _expanded_over(self.title):
            title_too_long, self.title = True, title
        self.too_long = body_too_long or title_too_long                  # 제목·본문 어느 쪽이든 읽을 수 있는 길이를 넘으면(원문으로든 풀어서든) 분량(1)과 제목(10)만 잰다
        self.empty = not body_too_long and not _INVISIBLE.sub("", body).strip()
        self.title_empty = not title_too_long and not _INVISIBLE.sub("", title).strip()
        self.limit = int(self.profile_number("max_title_chars")) if kind == KIND_NAVER else (given.title_max or MAX_TITLE)
        self._cache = {}
        self.blocks, self.markdown, self.estimated = (), False, False
        if not self.too_long and not self.empty:
            blocks, markdown = _blocks(body)
            if not markdown and kind == KIND_NAVER:                  # Pages·Blogger 글은 늘 마크다운이라 소제목을 어림하지 않는다
                guessed = _plain_headings(blocks, _rules.profile_value(profile, "max_title_chars"))
                self.estimated = any(old.kind != new.kind for old, new in zip(blocks, guessed))
                blocks = guessed
            self.blocks, self.markdown = blocks, markdown

    def profile_number(self, name):
        return _rules.profile_value(self.profile, name)

    @property
    def markdown_like(self):
        return self.kind != KIND_NAVER or self.markdown

    def once(self, key, make):
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    @property
    def headings(self):
        return [item for item in self.blocks if item.kind == "heading"]

    @property
    def paragraphs(self):
        return [item for item in self.blocks if item.kind == "paragraph"]

    @property
    def visible_chars(self):
        return sum(_chars(item.text) for item in self.blocks)

    def report(self):
        return self.once("garbage", lambda: _garbage.scan(self.raw_title, self.raw_body))          # 줄이지 않은 글을 넘긴다 — `garbage.scan` 은 정규화를 조각으로 나눠 불러 이미 제곱을 막는다(D-322)

    def default_notes(self, *notes):
        return tuple(notes) + ((NOTE_DEFAULT_PROFILE,) if self.profile is None and self.kind == KIND_NAVER else ())


# ---- 지표 1 분량 ---------------------------------------------------------------------------------------------------------------------
def _m_length(ctx):
    if ctx.empty:
        return _unknown(LENGTH, REASON_EMPTY)
    given = ctx.given
    if ctx.kind == KIND_NAVER:
        low, high = int(ctx.profile_number("min_chars")), int(ctx.profile_number("max_chars"))
        target = min(_draft.LOW_CHARS, high)                  # 권장 하한은 프로필 상한을 넘지 않는다(상한이 목표보다 작은 블로그에서 서로 어긋나지 않게)
        chars = ctx.visible_chars if not ctx.too_long else _chars(ctx.body)
        basis = (Value("profile.min_chars", low), Value("profile.max_chars", high), Value("draft_body.LOW_CHARS", target))
        signals = ([SIG_LENGTH_LOW] if chars < low else []) + ([SIG_LENGTH_HIGH] if chars > high else []) + ([SIG_LENGTH_TARGET] if chars < target else [])
        floor = max(low, target)
        gap = max(floor - chars, 0) + max(chars - high, 0)
        level = LEVEL_WARN if chars < low or chars > high else LEVEL_ADVISE if chars < target else LEVEL_NONE
        return _result(LENGTH, STATE_LACKING if level else STATE_OK, level, gap=gap, signals=signals, measured=(Value("chars", chars),), basis=basis, notes=ctx.default_notes())
    low, high = given.length_min, given.length_max
    if low is None and high is None:
        return _unknown(LENGTH, REASON_NO_CRITERION)
    chars = given.chars if given.chars is not None else (ctx.visible_chars if not ctx.too_long else _chars(ctx.body))
    basis = tuple(Value(name, number) for name, number in (("length_min", low), ("length_max", high)) if number is not None)
    signals = ([SIG_LENGTH_LOW] if low is not None and chars < low else []) + ([SIG_LENGTH_HIGH] if high is not None and chars > high else [])
    gap = (max(low - chars, 0) if low is not None else 0) + (max(chars - high, 0) if high is not None else 0)
    return _result(LENGTH, STATE_LACKING if signals else STATE_OK, LEVEL_WARN if signals else LEVEL_NONE, gap=gap, signals=signals, measured=(Value("chars", chars),), basis=basis)


# ---- 지표 2 구조 ---------------------------------------------------------------------------------------------------------------------
def _m_structure(ctx):
    if ctx.kind != KIND_NAVER:
        return _unknown(STRUCTURE, REASON_NO_RULE)
    if ctx.empty:
        return _unknown(STRUCTURE, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(STRUCTURE, REASON_TOO_LONG)
    lengths = [len(item.text) for item in ctx.paragraphs]
    has_list = any(item.kind == "list" for item in ctx.blocks)
    needed = bool(getattr(ctx.profile, "require_list", False))
    problems = _rules.structure_problems(len(ctx.headings), lengths, has_list, ctx.profile, require_list=needed)
    signals = tuple(dict.fromkeys(problem.kind for problem in problems))
    measured = (Value("headings", len(ctx.headings)), Value("paragraphs", len(lengths)), Value("longest_paragraph", max(lengths, default=0)), Value("lists", int(has_list)))
    basis = (Value("profile.subheading_min", ctx.profile_number("subheading_min")), Value("profile.subheading_max", ctx.profile_number("subheading_max")),
             Value("profile.paragraph_max_chars", ctx.profile_number("paragraph_max_chars")), Value("profile.require_list", int(needed)))
    notes = ctx.default_notes(*((NOTE_HEADINGS_ESTIMATED,) if ctx.estimated else ()))
    return _result(STRUCTURE, STATE_LACKING if problems else STATE_OK, LEVEL_WARN if problems else LEVEL_NONE, gap=len(problems), signals=signals, measured=measured, basis=basis, notes=notes)


# ---- 지표 3 도입부 -------------------------------------------------------------------------------------------------------------------
def _head_sentences(ctx):
    found = []
    for item in ctx.paragraphs:
        found += _claims.split_sentences(_trim_marks(item.text))
        if len(found) >= INTRO_TABLE.keyword_sentences:
            break
    return found[:INTRO_TABLE.keyword_sentences]


def _m_intro(ctx):
    if ctx.empty:
        return _unknown(INTRO, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(INTRO, REASON_TOO_LONG)
    paragraphs = ctx.paragraphs
    if not paragraphs:
        return _unknown(INTRO, REASON_NO_PARAGRAPH)
    first = paragraphs[0].text
    size = len(first)
    signals, notes, measured = [], [], [Value("first_chars", size)]
    basis = [Value("intro.min_chars", INTRO_TABLE.min_chars), Value("intro.keyword_sentences", INTRO_TABLE.keyword_sentences), Value("intro.cliche_entries", len(INTRO_TABLE.cliches))]
    if size < INTRO_TABLE.min_chars:
        signals.append(SIG_INTRO_SHORT)
    limit = int(ctx.profile_number("paragraph_max_chars")) if ctx.kind == KIND_NAVER else ctx.given.paragraph_max
    if limit is None:
        notes.append(NOTE_PARAGRAPH_LIMIT_SKIPPED)
    else:
        basis.append(Value("paragraph_max_chars", limit))
        if size > limit:
            signals.append(SIG_INTRO_LONG)
    wanted = [key for key in (_claims.flat(word) for word in ctx.given.keywords) if key]
    if wanted:
        head = _claims.flat(" ".join(_head_sentences(ctx)))
        present = any(key in head for key in wanted)
        measured.append(Value("keyword_in_head", int(present)))
        if not present:
            signals.append(SIG_KEYWORD_MISSING)
    else:
        notes.append(NOTE_KEYWORD_SKIPPED)
    flat_first = _claims.flat(_trim_marks(first))
    cliches = [number for number, phrase in INTRO_TABLE.cliches if phrase in flat_first]
    measured.append(Value("cliche_hits", len(cliches)))
    if cliches:
        signals.append(SIG_CLICHE)
    return _result(INTRO, STATE_HINT if signals else STATE_OK, gap=len(signals), signals=signals, measured=measured, basis=basis, notes=ctx.default_notes(*notes))


# ---- 지표 4 되풀이 · 5 글 모양 깨짐(한 번의 `garbage.scan`) ---------------------------------------------------------------------------------
_REPEAT_KINDS = ("dup_word", "dup_sentence")
_SHAPE_KINDS = tuple(kind for kind in _garbage.KINDS if kind not in _REPEAT_KINDS)


def _scan_metric(ctx, metric, kinds, level):
    if ctx.empty:
        return _unknown(metric, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(metric, REASON_TOO_LONG)
    report = ctx.report()
    if report.skipped:
        return _unknown(metric, REASON_TOO_LONG)
    counts = {kind: sum(1 for item in report.findings if item.kind == kind) for kind in kinds}
    total = sum(counts.values())
    return _result(metric, STATE_LACKING if total else STATE_OK, level if total else LEVEL_NONE, gap=total, signals=[kind for kind in kinds if counts[kind]],
                   measured=tuple(Value(kind, counts[kind]) for kind in kinds), basis=(Value("garbage.kinds", len(kinds)),))


def _m_repeat(ctx):
    return _scan_metric(ctx, REPEAT, _REPEAT_KINDS, LEVEL_ADVISE)


def _m_shape(ctx):
    return _scan_metric(ctx, SHAPE, _SHAPE_KINDS, LEVEL_WARN)


# ---- 지표 6 AI 흘림 ------------------------------------------------------------------------------------------------------------------
_LONG_WHITESPACE = re.compile(r"\s{%d,}" % (_rules.MAX_WHITESPACE_RUN + 1))


def _pieces(text, size):
    """글을 줄 경계에서 `size` 자 이하 조각으로 — 한 줄이 `size` 보다 길면 그 줄을 자른다(표를 거는 함수의 길이 가드 안에서 읽으려고)."""
    piece, used = [], 0
    for line in text.split("\n"):
        while len(line) > size:
            if piece:
                yield "\n".join(piece)
                piece, used = [], 0
            yield line[:size]
            line = line[size:]
        if used + len(line) + 1 > size and piece:
            yield "\n".join(piece)
            piece, used = [], 0
        piece.append(line)
        used += len(line) + 1
    if piece:
        yield "\n".join(piece)


def _leak_count(text, markdown_like):
    total, hit_rules = 0, []
    for piece in _pieces(text, _rules.REPLY_LIMIT_MAX):
        folded = _LONG_WHITESPACE.sub("\n\n", _rules.normalize_for_rules(piece))
        for hit in _rules.leak_hits(folded):
            if markdown_like and hit.rule in LEAK_RULES_MARKDOWN_OK:
                continue
            total += 1
            hit_rules.append(hit.rule)
    return total, hit_rules


def _m_ai_leak(ctx):
    """AI 의 답을 거르려고 만든 표라 사용자가 일부러 쓴 말('죄송'·'[사진]'·'내용:' 줄 …)에도 걸릴 수 있다 — 그래서 걸려도 '부족' 이 아니라 `참고 신호`(확인해 보라는 뜻, 막지 않는다)이고 AI 도움에도 걸리지 않는다.
    제목은 길이와 상관없이 같은 조각 읽기로 읽는다(`ctx.too_long` 이 이미 10만 자 위를 걸러 냈다) — 긴 제목을 읽지 않고 '충분' 으로 채우지 않는다."""
    if ctx.empty:
        return _unknown(AI_LEAK, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(AI_LEAK, REASON_TOO_LONG)
    body_total, rules = _leak_count(ctx.body, ctx.markdown_like)
    title_total, title_rules = _leak_count(ctx.title, ctx.markdown_like)
    total = body_total + title_total
    numbers = sorted(set(rules) | set(title_rules))
    return _result(AI_LEAK, STATE_HINT if total else STATE_OK, gap=total, signals=[f"leak-{number:02d}" for number in numbers],
                   measured=(Value("leak_hits", total),), basis=(Value("quality_rules.AI_LEAK_RULES", len(_rules.AI_LEAK_RULES)),))


# ---- 지표 7 지어내지 않기 --------------------------------------------------------------------------------------------------------------
def _claims_of(text, given):
    sentences = _claims.split_sentences(text)
    users = tuple((*given.users, *given.must)) if given.experience else ()
    return _claims.find_claims(sentences, experience_given=given.experience, user_sentences=users)


def _m_no_invent(ctx):
    if ctx.empty:
        return _unknown(NO_INVENT, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(NO_INVENT, REASON_TOO_LONG)
    seen = set()
    violations, reviews, categories = 0, 0, set()
    for unit, text in enumerate((ctx.body, ctx.title)):
        for claim in _claims_of(text, ctx.given):
            key = (unit, claim.position, claim.category, claim.word)
            if key in seen:
                continue
            seen.add(key)
            categories.add(claim.category)
            if _claims.is_violation(claim.category):
                violations += 1
            else:
                reviews += 1
    order = (*_claims.VIOLATIONS, *_claims.REVIEWS)
    signals = [category for category in order if category in categories]
    measured = (Value("violations", violations), Value("reviews", reviews))
    basis = (Value("claims.VIOLATIONS", len(_claims.VIOLATIONS)), Value("claims.REVIEWS", len(_claims.REVIEWS)), Value("experience_given", int(ctx.given.experience)))
    if violations:
        return _result(NO_INVENT, STATE_LACKING, LEVEL_WARN, gap=violations, signals=signals, measured=measured, basis=basis)
    return _result(NO_INVENT, STATE_HINT if reviews else STATE_OK, gap=reviews, signals=signals, measured=measured, basis=basis)


# ---- 지표 8 건강·금융·법률 단정 --------------------------------------------------------------------------------------------------------
def _m_advice(ctx):
    if ctx.empty:
        return _unknown(ADVICE, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(ADVICE, REASON_TOO_LONG)
    flagged, sensitive, domains = 0, 0, set()
    for unit in (*_claims.split_sentences(ctx.body), *_claims.split_sentences(ctx.title)):
        domain = _bank.sensitive_kind([unit])
        if not domain:
            continue
        sensitive += 1
        if _bank.assertion_hits([unit]):
            flagged += 1
            domains.add(domain)
    basis = (Value("body_bank.SENSITIVE_WORDS", sum(len(words) for words in _bank.SENSITIVE_WORDS.values())), Value("body_bank.ASSERTION_WORDS", len(_bank.ASSERTION_WORDS)))
    return _result(ADVICE, STATE_LACKING if flagged else STATE_OK, LEVEL_WARN if flagged else LEVEL_NONE, gap=flagged, signals=[name for name in _bank.SENSITIVE_WORDS if name in domains],
                   measured=(Value("flagged_sentences", flagged), Value("sensitive_sentences", sensitive)), basis=basis, notes=(NOTE_STOP_STAGE_UNCHECKED, NOTE_CONSULT_DENIAL_UNCHECKED))


# ---- 지표 9 비슷함·중복 ------------------------------------------------------------------------------------------------------------------
def _comparable_key(item):
    return (item.date, item.title, len(item.body), tuple(item.tags), tuple(item.images), item.intro, item.body)


_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


def _paragraph_count(body):
    return sum(1 for part in _PARAGRAPH_SPLIT.split(body) if part.strip())


def _compared_title(title):
    """견주기(`similarity.compare`)에 넘기는 제목 — 정규화한 제목이 `MAX_TITLE_COMPARED_CHARS` 자를 넘으면 정규화한 앞 그만큼, 아니면 그 제목 그대로(같은 객체). 합자처럼 정규화로 길어지는 글자가 있어 줄이지 않은 글자 수가 아니라 정규화한 글자 수로 센다
    정규화한 길이가 한도 이하인 제목은 자르지 않고 원래 제목을 그대로 넘긴다 — 정규화한 글을 `compare` 가 한 번 더 정규화하면 기호로 떨어져 있던 한글 자모(`가(ᆨ가` 꼴)가 합쳐져 드물게 달라지므로(길이는 줄 뿐 늘지 않는다 — 시험이 확인한다)
    한도 이하의 제목은 옛 판정과 글자 그대로 같게 둔다. 다른 글을 줄 세우는 열쇠(`_comparable_key`)에는 쓰지 않는다: 그쪽은 늘 전체 제목이다."""
    head = _similarity.normalize(title)
    return title if len(head) <= MAX_TITLE_COMPARED_CHARS else head[:MAX_TITLE_COMPARED_CHARS]


def _permille(value):
    return int(round(value * PERMILLE))


def _m_similar(ctx):
    given = ctx.given
    if not given.others:
        return _unknown(SIMILAR, REASON_NO_OTHER_POSTS)
    if ctx.empty:
        return _unknown(SIMILAR, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(SIMILAR, REASON_TOO_LONG)
    thresholds = given.thresholds or _similarity.Thresholds()
    notes = []
    if _paragraph_count(ctx.body) > MAX_PARAGRAPHS_COMPARED:
        return _unknown(SIMILAR, REASON_TOO_LONG)
    others = sorted(given.others, key=_comparable_key)
    if len(others) > MAX_OTHER_POSTS:
        others = others[-MAX_OTHER_POSTS:]
        notes.append(NOTE_OTHERS_TRIMMED)
    me = _similarity.Comparable(_compared_title(ctx.title), ctx.body)
    rank, best, compared, skipped = 0, {"overall": 0.0, "body": 0.0, "title": 0.0, "intro": 0.0}, 0, 0
    for other in others:
        if _paragraph_count(other.body) > MAX_PARAGRAPHS_COMPARED or any(_expanded_over(text) for text in (other.body, other.title, other.intro, "".join(other.tags))):          # 문단이 너무 많거나 풀어서 너무 긴(제목·본문·도입부·태그 붙인 글) 다른 글 — 견주지 않는다. 한도 이하인 글은 원래 글 그대로 견준다
            skipped += 1
            continue
        title = _compared_title(other.title)
        report = _similarity.compare(me, other if title is other.title else replace(other, title=title), thresholds)
        compared += 1
        best = {name: max(best[name], getattr(report, name)) for name in best}
        rank = max(rank, {"ok": 0, "warn": 1, "high": 2}[report.level])
    if skipped:
        notes.append(NOTE_OTHERS_SKIPPED)
    if not compared:
        return _unknown(SIMILAR, REASON_NO_OTHER_POSTS, notes=notes)
    measured = (Value("overall_permille", _permille(best["overall"])), Value("body_permille", _permille(best["body"])), Value("title_permille", _permille(best["title"])),
                Value("intro_permille", _permille(best["intro"])), Value("compared", compared), Value("skipped", skipped))
    basis = tuple(Value(f"similarity.Thresholds.{name}", _permille(getattr(thresholds, name))) for name in ("high_overall", "high_body", "high_title", "high_intro", "warn_overall", "warn_body", "warn_title", "warn_intro"))
    if not rank:
        return _result(SIMILAR, STATE_OK, measured=measured, basis=basis, notes=notes)
    return _result(SIMILAR, STATE_LACKING, LEVEL_WARN if rank == 2 else LEVEL_ADVISE, gap=max(_permille(best["overall"]), 1), signals=[SIG_SIMILAR_HIGH if rank == 2 else SIG_SIMILAR_WARN],
                   measured=measured, basis=basis, notes=notes)


# ---- 지표 10 제목 --------------------------------------------------------------------------------------------------------------------
def _m_title(ctx):
    if ctx.title_empty:
        return _unknown(TITLE, REASON_EMPTY)
    size, limit = len(" ".join(ctx.raw_title.split())), ctx.limit                 # 글자 수는 줄이지 않은 제목으로 잰다
    signals, ban, forbidden, notes = [], 0, 0, []
    if size > limit:
        signals.append(SIG_TITLE_LONG)
    phrases = getattr(ctx.profile, "forbidden_phrases", ()) if ctx.profile is not None else ()
    if size <= _rules.reply_limit(_rules.KIND_TITLE, None, ctx.profile):
        for hit in _rules.title_ban_hits(" ".join(ctx.title.split()), phrases):
            if hit.table == _rules.TABLE_TITLE:
                ban += 1
            else:
                forbidden += 1
    else:
        notes.append(NOTE_TITLE_NOT_SCANNED)
    if ban:
        signals.append(SIG_TITLE_BAN)
    if forbidden:
        signals.append(SIG_TITLE_FORBIDDEN)
    gap = max(size - limit, 0) + ban + forbidden
    basis = (Value("profile.max_title_chars" if ctx.kind == KIND_NAVER else "title_max_chars", limit), Value("quality_rules.TITLE_BAN_RULES", len(_rules.TITLE_BAN_RULES)),
             Value("profile.forbidden_phrases", len(_rules.accepted_phrases(phrases))))
    notes.append(NOTE_PROMISE_UNCHECKED)
    return _result(TITLE, STATE_LACKING if signals else STATE_OK, LEVEL_WARN if signals else LEVEL_NONE, gap=gap, signals=signals,
                   measured=(Value("title_chars", size), Value("ban_hits", ban), Value("forbidden_hits", forbidden)), basis=basis, notes=ctx.default_notes(*notes))


# ---- 지표 11 말투 일관성 -----------------------------------------------------------------------------------------------------------------
def _voice_values(stats):
    return {"sentence_length": _style.value(stats, "sentence_length"), "per_paragraph": _style.value(stats, "per_paragraph"), "headings": _style.value(stats, "headings"),
            "endings": tuple(_style.value(stats, name) for name in ("end_formal", "end_polite", "end_plain", "end_other")) if stats.sentences else None,
            "question": _style.value(stats, "question"), "list": _style.value(stats, "list")}


def _out_of_range(mine, others):
    if mine is None or any(value is None for value in others):
        return None
    if isinstance(mine, tuple):
        return any(not min(item[index] for item in others) <= mine[index] <= max(item[index] for item in others) for index in range(len(mine)))
    return not min(others) <= mine <= max(others)


def _m_voice(ctx):
    given = ctx.given
    if not given.styles:
        return _unknown(VOICE, REASON_NO_OWN_STYLES)
    usable = [stats for stats in given.styles if not stats.no_sentences and not stats.short]
    if len(usable) < MIN_OWN_POSTS:
        return _unknown(VOICE, REASON_OWN_STYLES_FEW)
    if ctx.empty:
        return _unknown(VOICE, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(VOICE, REASON_TOO_LONG)
    mine = _style.analyze(ctx.body, "md" if ctx.markdown_like else "txt")
    if mine.no_sentences or mine.short:
        return _unknown(VOICE, REASON_POST_SHORT)
    mine_values = _voice_values(mine)
    others = [_voice_values(stats) for stats in usable]
    outside, compared = [], 0
    for name in VOICE_ITEMS:
        verdict = _out_of_range(mine_values[name], [item[name] for item in others])
        if verdict is None:
            continue
        compared += 1
        if verdict:
            outside.append(name)
    basis = (Value("style_stats.MIN_SENTENCES", _style.MIN_SENTENCES), Value("style_stats.MIN_CHARS", _style.MIN_CHARS), Value("quality.MIN_OWN_POSTS", MIN_OWN_POSTS), Value("own_posts_used", len(usable)))
    measured = (Value("items_compared", compared), Value("items_outside", len(outside)))
    if not compared:
        return _unknown(VOICE, REASON_OWN_STYLES_FEW, measured=measured, basis=basis)
    return _result(VOICE, STATE_HINT if outside else STATE_OK, gap=len(outside), signals=outside, measured=measured, basis=basis)


# ---- 지표 12 시기 맞음 ------------------------------------------------------------------------------------------------------------------
def _m_season(ctx):
    months, today = ctx.given.months, ctx.given.today
    if months is None:
        return _unknown(SEASON, REASON_NO_SEASON_INFO)
    if not months:
        return _result(SEASON, STATE_NA)
    if today is None:
        return _unknown(SEASON, REASON_NO_TODAY)
    inside = today.month in months
    basis = (Value("candidate.seasonality", ",".join(str(month) for month in months)), Value("candidate.seasonality_months", len(months)))
    return _result(SEASON, STATE_OK if inside else STATE_LACKING, LEVEL_NONE if inside else LEVEL_ADVISE, gap=0 if inside else 1, signals=() if inside else (SIG_SEASON_OFF,),
                   measured=(Value("today_month", today.month), Value("in_season", int(inside))), basis=basis, notes=(NOTE_PREPARING_UNCHECKED,))


# ---- 지표 13 사용자 사실 반영 ------------------------------------------------------------------------------------------------------------
def _m_user_facts(ctx):
    wanted = sorted({key for key in (_claims.flat(text) for text in ctx.given.must) if len(key) >= _claims.MIN_FLAT})          # 접으면 글자·숫자가 `claims.MIN_FLAT` 보다 짧은 입력은 어디에나 맞아서 따지지 않는다
    if not wanted:
        return _unknown(USER_FACTS, REASON_NO_USER_FACTS)
    if ctx.empty:
        return _unknown(USER_FACTS, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(USER_FACTS, REASON_TOO_LONG)
    notes = []
    if len(wanted) > MAX_USER_SENTENCES:
        wanted = wanted[:MAX_USER_SENTENCES]
        notes.append(NOTE_FACTS_TRIMMED)
    flat_body = _claims.flat(ctx.body)
    missing = sum(1 for key in wanted if key not in flat_body)
    return _result(USER_FACTS, STATE_LACKING if missing else STATE_OK, LEVEL_WARN if missing else LEVEL_NONE, gap=missing, signals=(SIG_FACT_MISSING,) if missing else (),
                   measured=(Value("given", len(wanted)), Value("included", len(wanted) - missing), Value("missing", missing)), basis=(Value("claims.flat", 1),), notes=notes)


# ---- 지표 14 비밀·개인 정보 --------------------------------------------------------------------------------------------------------------
def _secret_spans(text):
    from ..security import scan, shape                                    # 늦게 가져온다 — 보안 패키지는 가져올 때 vendor/ 를 먼저 올린다(`content/draft_body.py` 와 같다)
    spans = len(scan.scan_secrets(text)) + len(shape.named_secret_spans(text))
    return spans or int(shape.looks_secret(text))                         # 낱낱이 짚은 곳이 있으면 그 수, 없고 모양만 비밀 같으면 1


def _m_privacy(ctx):
    if ctx.empty:
        return _unknown(PRIVACY, REASON_EMPTY)
    if ctx.too_long:
        return _unknown(PRIVACY, REASON_TOO_LONG)
    secrets = _secret_spans(ctx.body) + (_secret_spans(ctx.title) if ctx.title else 0)
    personal = int(personal_number_problem(ctx.body) is not None or personal_number_problem(ctx.title) is not None)
    path = ctx.given.local_path
    signals = ([SIG_SECRET] if secrets else []) + ([SIG_PERSONAL_NUMBER] if personal else []) + ([SIG_LOCAL_PATH] if path else [])
    total = secrets + personal + (1 if path else 0)
    measured = [Value("secret_findings", secrets), Value("personal_numbers", personal)]
    notes = [NOTE_LIMIT_PERSONAL]
    if path is None:
        notes.append(NOTE_LOCAL_PATH_UNCHECKED)
    else:
        measured.append(Value("local_path", int(path)))
    return _result(PRIVACY, STATE_LACKING if total else STATE_OK, LEVEL_WARN if total else LEVEL_NONE, gap=total, signals=signals, measured=measured, basis=(Value("quality.PRIVACY_DETECTORS", len(PRIVACY_DETECTORS)),), notes=notes)


# ---- 지표 15 AI 활용 표시 ---------------------------------------------------------------------------------------------------------------
def _m_ai_notice(_ctx):
    return _unknown(AI_NOTICE, REASON_NO_SLOT)


_BUILDERS = (_m_length, _m_structure, _m_intro, _m_repeat, _m_shape, _m_ai_leak, _m_no_invent, _m_advice, _m_similar, _m_title, _m_voice, _m_season, _m_user_facts, _m_privacy, _m_ai_notice)


def assess(title, body, *, kind=KIND_NAVER, profile=None, materials=None):
    """글 하나의 점검표 — 지표 15개 각각의 상태. 계약은 이 파일 맨 위 설명."""
    if kind not in KINDS:
        raise ValueError("kind 는 KIND_NAVER·KIND_PAGES·KIND_BLOGGER 중 하나여야 한다")
    if not isinstance(title, str) or not isinstance(body, str):
        raise ValueError("제목과 본문은 글(str)이어야 한다")
    if not _profile_shaped(profile):
        raise ValueError("profile 은 프로필 객체나 None 이어야 한다")
    given = _given(materials)
    ctx = _Context(title, body, kind, profile, given)
    return QualityReport(kind, tuple(build(ctx) for build in _BUILDERS))


# ---- 전·후 비교 ----------------------------------------------------------------------------------------------------------------------
def _rank(result):
    if result.state == STATE_LACKING:
        return 3 if result.level == LEVEL_WARN else 2
    return 1 if result.state == STATE_HINT else 0


def _deltas(before, after):
    found = []
    for item in before.measured:
        if isinstance(item.value, int):
            other = after.measure(item.name)
            if isinstance(other, int) and other != item.value:
                found.append(Delta(item.name, item.value, other))
    return tuple(found)


def _change(before, after):
    kind = CHANGE_UNKNOWN
    if before.state == STATE_NA and after.state == STATE_NA:
        kind = CHANGE_SAME
    elif before.state in (STATE_OK, STATE_LACKING, STATE_HINT) and after.state in (STATE_OK, STATE_LACKING, STATE_HINT):
        before_rank, after_rank = _rank(before), _rank(after)
        if after_rank < before_rank or (after_rank == before_rank and after.gap < before.gap):
            kind = CHANGE_IMPROVED
        elif after_rank > before_rank:
            kind = CHANGE_NEW if before_rank == 0 else CHANGE_WORSE
        elif after.gap > before.gap:
            kind = CHANGE_WORSE
        else:
            kind = CHANGE_SAME
    deltas = _deltas(before, after) if kind != CHANGE_UNKNOWN else ()
    return MetricChange(before.metric, kind, before.state, after.state, deltas)


def compare(before, after):
    """보완 전·후 점검표를 지표마다 견준다 — `나아짐`(상태가 나아지거나 같은 상태에서 `gap` 이 줄었다)·`그대로`·`나빠짐`(이미 문제였는데 더 나빠졌다)·`새로 생김`(충분했는데 문제가 생겼다)·
    `비교 못함`(어느 쪽이든 재지 못했거나 해당 없음). 숫자 변화는 `deltas`(전→후). 점검표가 아니거나 종류가 다르면 ValueError."""
    if not isinstance(before, QualityReport) or not isinstance(after, QualityReport):
        raise ValueError("비교하는 것은 점검표(QualityReport)여야 한다")
    if before.kind != after.kind:
        raise ValueError("종류가 다른 점검표는 견줄 수 없다")
    return Comparison(tuple(_change(old, new) for old, new in zip(before.results, after.results)))


# ---- '부족한 곳부터' 순서 · 드롭다운 항목 -----------------------------------------------------------------------------------------------
def _results_of(report):
    if isinstance(report, QualityReport):
        return report.results
    items = tuple(report) if isinstance(report, Iterable) and not isinstance(report, (str, bytes)) else ()
    if not items or not all(isinstance(item, MetricResult) for item in items) or len({item.metric for item in items}) != len(items):
        raise ValueError("점검표나 지표 결과들(번호가 겹치지 않게)이어야 한다")
    return items


def _fixable(item):
    """AI 가 '더하거나 새로 써서' 고칠 수 있는 걸림이 하나라도 있나 — 걸린 규칙이 줄이기만 하면 풀리는 것(`REDUCE_ONLY_SIGNALS`)뿐이면 False. 걸린 규칙 코드가 없는 지표는 판단할 수 없으니 True."""
    reduce_only = REDUCE_ONLY_SIGNALS.get(item.metric, ())
    return not item.signals or any(signal not in reduce_only for signal in item.signals)


def _helpable(item):
    return AI_HELP[item.metric] in (AI_YES, AI_CONDITIONAL)


def _order_key(item):
    """고를 차례의 열쇠 — ① `부족` 이 `참고 신호` 보다 먼저 ② 단계(경고가 먼저) ③ `SHORTFALL_ORDER` 에서의 자리(표에 없는 지표는 맨 뒤) ④ 그래도 같으면 지표 번호가 작은 쪽(동점 규칙 — 입력 순서는 보지 않는다)."""
    position = SHORTFALL_ORDER.index(item.metric) if item.metric in SHORTFALL_ORDER else len(SHORTFALL_ORDER)
    return (0 if item.state == STATE_LACKING else 1, 0 if item.level == LEVEL_WARN else 1, position, item.metric)


def shortfall_order(report, *, include_hints=False):
    """AI 도움이 예·조건부이고 상태가 `부족`(`include_hints` 면 `참고 신호` 포함)이며 AI 가 더하거나 새로 써서 고칠 수 있는 걸림이 있는(`REDUCE_ONLY_SIGNALS` 만 걸린 지표는 뺀다) 지표의 번호를
    고를 차례로 — `부족` 이 `참고 신호` 보다 먼저, 같은 상태에서는 단계가 경고인 것이 먼저이고, 같은 단계끼리는 `SHORTFALL_ORDER` 순서이고, 그래도 같으면 지표 번호 순이다(동점 규칙).
    같은 입력이면 늘 같은 차례이고 입력 순서를 섞어도 같다. `include_hints` 가 참/거짓이 아니면 ValueError(고정 문구)."""
    if not isinstance(include_hints, bool):
        raise ValueError("include_hints 는 참/거짓이어야 한다")
    wanted = (STATE_LACKING, STATE_HINT) if include_hints else (STATE_LACKING,)
    found = [item for item in _results_of(report) if item.state in wanted and _helpable(item) and _fixable(item)]
    found.sort(key=_order_key)
    return tuple(item.metric for item in found)


def mode_availability(report):
    """`보완 방식` 드롭다운 다섯 항목(자동·분량 채우기·소제목·구조 잡기·도입부 쓰기·제목 후보)의 쓸 수 있음과 이유 — 부족이 없으면 회색+이유(K-1 3번). 도입부 항목은 참고 신호도 쓸 수 있다.
    부족이 있어도 줄이기만 하면 풀리는 것(`REDUCE_ONLY_SIGNALS`)뿐이면 회색+`넘침` 이유다(AI 보완은 더하거나 새로 쓰는 일만 한다)."""
    results = {item.metric: item for item in _results_of(report)}
    found = []
    order = shortfall_order(tuple(results.values()))
    candidates = [metric for metric in SHORTFALL_ORDER if metric in results]
    measured = any(results[metric].state in (STATE_OK, STATE_LACKING, STATE_HINT) for metric in candidates)
    too_much = any(results[metric].state == STATE_LACKING and _helpable(results[metric]) and not _fixable(results[metric]) for metric in candidates)
    auto_reason = MODE_REASON_NONE if order else MODE_REASON_TOO_MUCH if too_much else MODE_REASON_NO_SHORTFALL if measured else MODE_REASON_UNMEASURED
    found.append(ModeAvailability(MODE_AUTO, None, bool(order), auto_reason, order))
    for mode in MODES[1:]:
        metric = MODE_METRIC[mode]
        item = results.get(metric)
        if item is None:
            raise ValueError("점검표에 이 항목의 지표가 없다")
        if not _helpable(item):
            found.append(ModeAvailability(mode, metric, False, MODE_REASON_NOT_APPLICABLE, ()))
        elif item.state == STATE_LACKING or (item.state == STATE_HINT and mode == MODE_INTRO):
            if _fixable(item):
                found.append(ModeAvailability(mode, metric, True, MODE_REASON_NONE, (metric,)))
            else:
                found.append(ModeAvailability(mode, metric, False, MODE_REASON_TOO_MUCH, ()))
        elif item.state == STATE_UNKNOWN:
            found.append(ModeAvailability(mode, metric, False, MODE_REASON_UNMEASURED, (), item.reason))
        else:
            found.append(ModeAvailability(mode, metric, False, MODE_REASON_NO_SHORTFALL, ()))
    return tuple(found)


__all__ = (
    "ADVICE", "AI_CONDITIONAL", "AI_HELP", "AI_LEAK", "AI_NA", "AI_NO", "AI_NOTICE", "AI_VALUES", "AI_YES", "CHANGES", "CHANGE_IMPROVED", "CHANGE_NEW", "CHANGE_SAME", "CHANGE_UNKNOWN", "CHANGE_WORSE", "Comparison",
    "Delta", "INTRO", "INTRO_TABLE", "IntroTable", "KINDS", "KIND_BLOGGER", "KIND_NAVER", "KIND_PAGES", "LEAK_RULES_MARKDOWN_OK", "LENGTH", "LEVELS", "LEVEL_ADVISE", "LEVEL_NONE", "LEVEL_WARN", "MAX_EXPANDED_CHARS", "MAX_MARK_RUN",
    "MAX_OTHER_POSTS", "MAX_PARAGRAPHS_COMPARED", "MAX_TITLE_COMPARED_CHARS", "MAX_USER_SENTENCES", "MAX_VALUE_TEXT", "METRICS", "METRIC_KEYS", "MIN_OWN_POSTS", "MODES", "MODE_AUTO", "MODE_INTRO", "MODE_LENGTH", "MODE_METRIC", "MODE_REASONS",
    "MODE_REASON_NONE", "MODE_REASON_NOT_APPLICABLE", "MODE_REASON_NO_SHORTFALL", "MODE_REASON_TOO_MUCH", "MODE_REASON_UNMEASURED", "MODE_STRUCTURE", "MODE_TITLE", "MONTHS_PER_YEAR", "Materials", "MetricChange",
    "MetricResult", "ModeAvailability", "NOTES", "NOTE_CONSULT_DENIAL_UNCHECKED", "NOTE_DEFAULT_PROFILE", "NOTE_FACTS_TRIMMED", "NOTE_HEADINGS_ESTIMATED", "NOTE_KEYWORD_SKIPPED", "NOTE_LIMIT_PERSONAL",
    "NOTE_LOCAL_PATH_UNCHECKED", "NOTE_OTHERS_SKIPPED", "NOTE_OTHERS_TRIMMED", "NOTE_PARAGRAPH_LIMIT_SKIPPED", "NOTE_PREPARING_UNCHECKED", "NOTE_PROMISE_UNCHECKED", "NOTE_STOP_STAGE_UNCHECKED",
    "NOTE_TITLE_NOT_SCANNED", "NO_INVENT", "PERMILLE", "PRIVACY", "PRIVACY_DETECTORS", "QualityReport", "REASONS", "REASON_EMPTY", "REASON_NO_CRITERION", "REASON_NO_OTHER_POSTS", "REASON_NO_OWN_STYLES",
    "REASON_NO_PARAGRAPH", "REASON_NO_RULE", "REASON_NO_SEASON_INFO", "REASON_NO_SLOT", "REASON_NO_TODAY", "REASON_NO_USER_FACTS", "REASON_OWN_STYLES_FEW", "REASON_POST_SHORT", "REASON_TOO_LONG",
    "REDUCE_ONLY_SIGNALS", "REPEAT", "SEASON", "SHAPE", "SHORTFALL_ORDER", "SIG_CLICHE", "SIG_FACT_MISSING", "SIG_INTRO_LONG", "SIG_INTRO_SHORT", "SIG_KEYWORD_MISSING", "SIG_LENGTH_HIGH", "SIG_LENGTH_LOW",
    "SIG_LENGTH_TARGET", "SIG_LOCAL_PATH", "SIG_PERSONAL_NUMBER", "SIG_SEASON_OFF", "SIG_SECRET", "SIG_SIMILAR_HIGH", "SIG_SIMILAR_WARN", "SIG_TITLE_BAN", "SIG_TITLE_FORBIDDEN", "SIG_TITLE_LONG", "SIMILAR",
    "STATES", "STATE_HINT", "STATE_LACKING", "STATE_NA", "STATE_OK", "STATE_UNKNOWN", "STRUCTURE", "TITLE", "USER_FACTS", "VOICE", "VOICE_ITEMS", "Value", "assess", "compare", "mode_availability", "shortfall_order",
)
