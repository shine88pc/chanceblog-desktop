"""로그·오류 보고서에 나가는 글에서 비밀로 보이는 것을 가린다(docs/SECURITY.md §2).

규칙의 정본은 chanceblog 의 `pipeline/secret_patterns.py` 이고(`vendor/` 로 원본 그대로 가져온 것), 여기서는 그 패턴을 그대로 써서 글 속 비밀 모양을
`[가림: <이름>]` 으로 바꾼다. 거기에 이 앱이 다루는 글에서 더 필요한 세 가지를 더한다: 주소 속 `사용자:토큰@`(비밀번호에 `@` 가 들어 있어도),
주소의 `?access_token=…` 같은 인자, `Bearer <토큰>`. 정본의 `sk-` 패턴이 못 알아보는 붙임표·밑줄이 든 새 키 모양(OpenAI `sk-proj-…`·Anthropic `sk-ant-api03-…`·OpenRouter `sk-or-v1-…`과 그 밖의 `sk-` 긴 모양)도 가린다. 어떤 입력이 와도 예외를 내지 않고(없는 값은 빈 글), 이미 가린 글을 다시 가려도 같다.
L8(D-557)이 정본·옛 모양에 없던 최근 키·토큰 모양 열여덟(`_RECENT_PATTERNS` — Stripe·GitLab·Hugging Face·Groq·NVIDIA 같은 것)과 글 끝까지 보는 `has_key_shape_anywhere` 를 더했다.
PCSEC1 H1 로 더한 것: 이름 목록 확장(serviceKey·authKey·appKey·secretKey·clientSecret·X-Api-Key·Ocp-Apim-Subscription-Key …), `Authorization`·`Proxy-Authorization`·`Cookie`·`Set-Cookie` 줄(쿠키는 이름 불문 모든 값), 전각·키릴 동형 문자·퍼센트로 쓴 이름과 이스케이프 JSON, XML 태그·`--옵션 값`·`Key=값`, base64 로 감싼 값, 쪼갠 값 — 아래 `_hidden_forms` 에 모였다(원문 규칙 뒤에 돈다).
"""
from __future__ import annotations

import base64
import bisect
import re
import unicodedata

from ..core import use_vendored_core

use_vendored_core()
from pipeline.secret_patterns import SECRET_PATTERNS  # noqa: E402  (vendor/ 경로를 먼저 올려야 한다)

MAX_LOG_CHARS = 2000
MAX_MASK_INPUT = 200_000           # 이보다 긴 글은 앞부분만 가린다(나머지는 내보내지 않는다 — 아주 긴 글에서 오래 걸리지 않게)
_HIDDEN = frozenset({"Cf", "Cc", "Cs", "Co", "Zl", "Zp"})     # 서식·제어·대용·사용자 지정·줄/문단 구분 문자 — 눈에 안 보이거나 글자 방향을 바꾼다
# 눈에 안 보이는 글자(폭 없는 글자·방향 제어·태그·변형 선택자·채움 글자 …) — 비밀을 이 글자로 쪼개 패턴을 피하는 것을 막으려고 먼저 지운다.
# 서식 문자(Cf)는 아래 범주 검사로도 지워지지만 범위로도 적어 둔다: 아직 글자가 배정되지 않은 빈 자리(U+2065·U+E0000 …)와 파이썬의 유니코드 버전 차이까지 같은 결과가 되게
_INVISIBLE = re.compile(r"[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u2800\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufffb\U000e0000-\U000e0fff]")
# 줄 구분 글자 아홉(U+000B·U+000C·U+001C–U+001F·U+0085·U+2028·U+2029)은 위 목록에 적지 않아도 범주(제어 Cc·줄 구분 Zl·문단 구분 Zp)로 지워진다(아래 `_strip_invisible`). 그래서 키 한가운데에 끼어 쪼갠 모양도 이어서 찾아 가린다.
# 이 목록을 늘려 적지 않는 까닭: 화면 규칙(`ui/core/post_rules.py`)의 목록과 모든 코드 포인트에서 같아야 한다(시험이 견준다). 저장 검사(`scan.py`)도 같은 아홉을 지우고 찾는다(SECSEP, 결정 D-760) —
# 시험이 모든 코드 포인트에서 '저장 검사가 지우는 글자는 엔진이 지우는 글자의 부분집합' 임을 견주므로 한쪽만 고쳐지면 빨개진다. 지우는 글자는 가린 글에서도 사라진다(예: 일부러 넣은 줄 구분이 없어진다).
# `//` 바로 뒤에서 '/' 나 공백 전까지 가장 긴 `…@`(비밀번호에 @ 가 있어도 마지막 @ 까지). JSON 에서 `/` 를 `\/` 로 쓴 주소(`https:\/\/사용자:비밀@…`)도
_USERINFO = re.compile(r"(?<=//)[^/\s]*@")
_USERINFO_ESCAPED = re.compile(r"(?<=\\/\\/)[^\\/\s]*@")
# 비밀 이름 조각 — 질의(`_QUERY_SECRET`)·대입(`_ASSIGNMENT`)과 아래의 추가 규칙(XML·옵션·눈속임)이 같은 목록을 쓴다(PCSEC1 H1: serviceKey·authKey·appKey·secretKey·clientSecret·X-Api-Key·Ocp-Apim-Subscription-Key 계열).
# `…key` 이름은 앞 낱말(api·service·auth …)이 붙은 것만 본다 — `monkey`·`keyword` 같은 평범한 낱말은 이름이 아니다. `pwd` 는 대입 이름이 아니다(`PWD=C:/…` 는 작업 폴더 환경 변수).
_KEY_PREFIXES = "api|service|auth|app|crtfc|access|private|subscription|consumer|license|signing|encryption|master|secret|client"
# 앞 낱말과 `key` 사이는 없어도·`_`·`-`·`.`·한 칸 공백 어느 것이든 이름이다(`API key: x`·`secret key = x`·`api.key=x` — 자연어 문장에서 흔한 모양, PCSEC1 D4).
_NAME_WORDS = "password|passwd|secret|token|credential|sessionid|session_id|(?:" + _KEY_PREFIXES + ")[ _.-]?key"
_COMPOUND_WORDS = "(?:" + _KEY_PREFIXES + ")[_-]?(?:key|token)|(?:access|refresh|id)[_-]?token|(?:client|api|app)[_-]?secret"
_QUERY_NAMES = ("(?:access|refresh|id)[_-]?token|token|(?:" + _KEY_PREFIXES + ")[_-]?key|x-api-key|x-naver-client-secret|ocp-apim-subscription-key|key|client[_-]?id|(?:client|api)[_-]?secret|secret|password|passwd|pwd|sig|signature|auth|authorization|bearer|cookies?|"
                 "private_token|x-amz-signature|x-amz-credential|session|sessionid|session_id|jwt")
_QUERY_SECRET = re.compile(r"(?i)([?&;](?:" + _QUERY_NAMES + r")=)(?!\[가림: 주소 인자\])[^&\s#\"']+")
_QUERY_CODE = re.compile(r"(?i)([?&;]code=)(?!\[가림: 주소 인자\])[^&\s#\"']{8,}")           # `?code=200` 같은 짧은 값은 상태 번호라 두고, OAuth 인증 코드처럼 긴 것만
_BEARER = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{16,}")
_BASIC = re.compile(r"(?i)\b(basic\s+)(?-i:(?![A-Za-z0-9+/]*=[A-Za-z0-9+/])(?=[a-z0-9+/]*[A-Z0-9+/=])[A-Za-z0-9+/=]{16,})")        # 대문자·숫자·`+/=` 가 하나도 없으면(`Basic internationalization`) 글이다
_SPACED_VALUE = re.compile(r"(?i)\b((?:" + _NAME_WORDS + r")s?[ \t]+)(?=[A-Za-z0-9._~+/=-]*[0-9])(?=[A-Za-z0-9._~+/=-]*[A-Za-z])[A-Za-z0-9._~+/=-]{16,}")        # 이름 바로 뒤에 구분자 없이 값만 오는 글(`auth token Zq8…`·`Your API key Zq8… is not valid`) — 자연어에서 이름 다음 낱말은 값이 아닌 경우가 대부분이라 값이 '모양을 갖춘 것'(16자 이상·숫자와 글자가 모두 있음)일 때만 가린다(PCSEC1V D4)
_JWT = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")       # 시작을 덩어리 맨 앞으로 한정 — 같은 글자들이 길게 이어져도 제곱으로 느려지지 않는다
_PEM = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)")        # 머리글 줄만이 아니라 본문까지(끝이 없으면 글 끝까지). PGP 는 `… PRIVATE KEY BLOCK-----`
_SLACK_HOOK = re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+")
_NPM_TOKEN = re.compile(r"\bnpm_[A-Za-z0-9]{30,}")
_AWS_SECRET = re.compile(r"(?i)(aws_secret_access_key\s*[=:]\s*[\"']?)[A-Za-z0-9/+=]{20,}")
# 정본의 `sk-` 패턴(`\bsk-[A-Za-z0-9]{32,}\b`)은 영숫자만 받아서, 붙임표·밑줄이 든 새 키 모양을 못 알아본다: OpenAI 프로젝트 키(`sk-proj-…`)·Anthropic 키(`sk-ant-api03-…`)·OpenRouter 키(`sk-or-v1-…`).
# 앞 셋은 접두사가 종류를 정하므로 낱말(`sk-project`·`sk-ant-colony`)과 섞이지 않고, 꼬리는 영숫자·`-`·`_` 20자 이상이다(실제 키는 64~160자). 앞 글자는 ASCII 영숫자가 아니면 된다(한글 바로 옆·밑줄 뒤의 키도 가린다 — 정본의 ASCII 경계 판과 같다).
# 넷째는 그 밖의 `sk-` 긴 모양(`sk-svcacct-…`·`sk-admin-…`) — 꼬리가 40자 이상이고 앞 60자 안에 대문자와 숫자가 모두 있을 때만이다(소문자 낱말을 붙임표로 이은 주소 조각 `sk-hynix-…` 는 대문자가 없어 글이다).
# 앞내다보기는 60자로 막아 두었다(입력 길이에 선형 — `sk-aa-sk-aa-…` 같은 입력에서도 제곱으로 느려지지 않는다).
_NEW_SK_PATTERNS = (
    ("OpenAI 프로젝트 키", re.compile(r"(?<![A-Za-z0-9])sk-proj-[A-Za-z0-9_-]{20,}")),
    ("Anthropic 키", re.compile(r"(?<![A-Za-z0-9])sk-ant-[a-z]{2,8}[0-9]{2}-[A-Za-z0-9_-]{20,}")),
    ("OpenRouter 키", re.compile(r"(?<![A-Za-z0-9])sk-or-v[0-9]{1,2}-[A-Za-z0-9_-]{20,}")),
    ("sk- 형식 API 키(긴 모양)", re.compile(r"(?<![A-Za-z0-9])sk-(?=[A-Za-z0-9_-]{0,60}[A-Z])(?=[A-Za-z0-9_-]{0,60}[0-9])[A-Za-z0-9_-]{40,}")),
)
# 최근에 생긴 키·토큰 모양(L8 F069, 결정 D-557) — 정본(vendor/)이 아직 모르는 접두사 모양만 더했다(정본·위 `sk-` 모양·검사기 여섯 유형에 이미 있는 것은 되풀이하지 않는다: GitHub `ghp_`·`github_pat_`·텔레그램·`AIza`·`xox[baprs]`·개인 키 머리말·npm·JWT·AWS `AKIA` 는 그대로다. AWS 는 `AKIA` 말고 임시·식별 접두어 일곱을 더한다 — 검사기(`scan.py`)는 아는데 이 가리기 목록만 몰랐다).
# 앞은 ASCII 영숫자가 아닐 것(한글 바로 옆·밑줄 뒤의 키도 가린다), 꼬리는 실제 키 길이보다 짧게 잡아 여유를 뒀다. 항목은 (이름, 정규식, 규칙이 일치하려면 글에 반드시 있어야 하는 낱말들 — `_CHAIN` 의 사전 확인). 모든 정규식은 입력 길이에 선형이다(`nvapi-` 만 앞내다보기를 60자로 막았다).
_RECENT_PATTERNS = (
    ("AWS 임시·식별 키", re.compile(r"(?<![A-Za-z0-9])(?:ASIA|AGPA|AIDA|AROA|ANPA|ANVA|AIPA)[A-Z0-9]{16}(?![A-Za-z0-9])"), ("ASIA", "AGPA", "AIDA", "AROA", "ANPA", "ANVA", "AIPA")),
    ("Slack 앱 토큰", re.compile(r"(?<![A-Za-z0-9])xapp-[0-9]-[A-Z0-9]{8,}-[0-9]{8,}-[A-Za-z0-9]{32,}"), ("xapp-",)),
    ("Slack 갱신 토큰", re.compile(r"(?<![A-Za-z0-9])xoxe-[0-9]-[A-Za-z0-9-]{40,}"), ("xoxe-",)),
    ("Stripe 비밀 키", re.compile(r"(?<![A-Za-z0-9])(?:sk|rk)_live_[0-9A-Za-z]{24,}"), ("_live_",)),
    ("Stripe 웹훅 서명 비밀", re.compile(r"(?<![A-Za-z0-9])whsec_[0-9A-Za-z]{32,}"), ("whsec_",)),
    ("GitLab 토큰", re.compile(r"(?<![A-Za-z0-9])gl(?:pat|ptt|rt|dt|soat|cbt|imt|agent|ft|oas)-[0-9A-Za-z_-]{20,}"), ("glpat-", "glptt-", "glrt-", "gldt-", "glsoat-", "glcbt-", "glimt-", "glagent-", "glft-", "gloas-")),
    ("Hugging Face 토큰", re.compile(r"(?<![A-Za-z0-9])hf_[A-Za-z0-9]{34,}(?![A-Za-z0-9_])"), ("hf_",)),
    ("SendGrid 키", re.compile(r"(?<![A-Za-z0-9])SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}"), ("SG.",)),
    ("PyPI 토큰", re.compile(r"(?<![A-Za-z0-9])pypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{50,}"), ("pypi-AgEI",)),
    ("Groq 키", re.compile(r"(?<![A-Za-z0-9])gsk_[A-Za-z0-9]{40,}"), ("gsk_",)),
    ("NVIDIA 키", re.compile(r"(?<![A-Za-z0-9])nvapi-(?=[A-Za-z0-9_-]{0,60}[0-9])(?=[A-Za-z0-9_-]{0,60}[A-Z])[A-Za-z0-9_-]{40,}"), ("nvapi-",)),
    ("DigitalOcean 토큰", re.compile(r"(?<![A-Za-z0-9])do[opr]_v1_[0-9a-f]{64}"), ("_v1_",)),
    ("Shopify 토큰", re.compile(r"(?<![A-Za-z0-9])shp(?:at|ss|ca|pa)_[0-9a-fA-F]{32}"), ("shpat_", "shpss_", "shpca_", "shppa_")),
    ("Notion 토큰", re.compile(r"(?<![A-Za-z0-9])ntn_[A-Za-z0-9]{40,}"), ("ntn_",)),
    ("Linear 키", re.compile(r"(?<![A-Za-z0-9])lin_api_[A-Za-z0-9]{40,}"), ("lin_api_",)),
    ("Perplexity 키", re.compile(r"(?<![A-Za-z0-9])pplx-[A-Za-z0-9]{40,}"), ("pplx-",)),
    ("xAI 키", re.compile(r"(?<![A-Za-z0-9])xai-[A-Za-z0-9]{70,}"), ("xai-",)),
    ("Replicate 토큰", re.compile(r"(?<![A-Za-z0-9])r8_[A-Za-z0-9]{37}(?![A-Za-z0-9])"), ("r8_",)),
)
# `password: 값`·`token=값`, 환경 변수식 `DB_PASSWORD=값`·`MY_SERVICE_TOKEN=값`·쿠키 `csrftoken=값`, JSON `"password": "값"`·짧은 따옴표 값 `secret = "x"`. 이름은 그 자리에서 바로 찾는다(앞 덩어리를 끝까지 먹고 되돌아가지 않는다 — 제곱으로 느려지지 않게)
_ASSIGNMENT = re.compile(
    r"(?i)((?:" + _NAME_WORDS + r")s?[\"']?\s*[:=]\s*)"
    r"(?![\"']?\[가림)(\"[^\"\n]+\"|'[^'\n]+'|[^\s\"',;&]{4,})")


_WORD_B = chr(92) + "b"                                         # 정규식의 단어 경계
_NOT_AFTER = "(?<![A-Za-z0-9])"                                  # 바로 앞이 ASCII 영숫자가 아니다(밑줄은 괜찮다 — 정본의 `AQ.` 패턴과 같다: `KEY_AKIA…` 도 가린다)
_NOT_BEFORE = "(?![A-Za-z0-9])"                                  # 바로 뒤가 ASCII 영숫자가 아니다


def _ascii_bounded(pattern):
    """단어 경계 기호(단어 경계)가 든 패턴을 ASCII 기준 앞뒤 확인으로 바꾼 같은 패턴 — 단어 경계 기호 는 한글 같은 유니코드 글자도 단어로 봐서 `키는AKIA…를` 처럼 한글에 붙은 키를 못 알아본다.
    패턴 맨 앞(또는 `(`·`|`·`(?i)` 바로 뒤)의 단어 경계 기호 는 '바로 앞이 ASCII 영숫자·밑줄이 아니다', 그 밖의 단어 경계 기호 는 '바로 뒤가 아니다'. 단어 경계 기호 가 없으면 None."""
    source = pattern.pattern
    if _WORD_B not in source:
        return None
    pieces, last = [], 0
    while True:
        found = source.find(_WORD_B, last)
        if found < 0:
            break
        before = source[:found]
        flags = before.rfind("(?")
        starts = before == "" or before.endswith(("(", "|")) or (before.endswith(")") and flags >= 0 and before[flags:].strip("(?)").isalpha())
        pieces.append(source[last:found] + (_NOT_AFTER if starts else _NOT_BEFORE))
        last = found + len(_WORD_B)
    pieces.append(source[last:])
    return re.compile("".join(pieces), pattern.flags)


# 이 모듈 안의 단어 경계 기호 패턴도 같은 경계로(정본이 아니라 여기서 만든 것들)
_BEARER, _BASIC, _SPACED_VALUE, _NPM_TOKEN = (_ascii_bounded(item) or item for item in (_BEARER, _BASIC, _SPACED_VALUE, _NPM_TOKEN))
# 정본 패턴 중 단어 경계 기호 가 든 것(GitHub 토큰·Slack 토큰·AWS 액세스 키·sk- 키·Google 토큰 …)의 ASCII 경계 판 — 정본(vendor/)은 그대로 두고 여기서 더 돌린다
_BOUNDED_PATTERNS = tuple((label, bounded) for label, pattern in SECRET_PATTERNS for bounded in (_ascii_bounded(pattern),) if bounded is not None)
_SHAPE_PATTERNS = (_PEM, _JWT, _SLACK_HOOK, _NPM_TOKEN, _BEARER, *(pattern for _label, pattern in SECRET_PATTERNS), *(pattern for _label, pattern in _BOUNDED_PATTERNS), *(pattern for _label, pattern in _NEW_SK_PATTERNS),
                   *(pattern for _label, pattern, _need in _RECENT_PATTERNS))


_CUT_WINDOW = 400                  # 상한에서 이만큼 안쪽까지 공백을 찾아 거기서 자른다


def _cut_point(text):
    """상한에서 자를 자리 — 비밀이 반쪽으로 잘려 앞부분이 그대로 남지 않게(비밀에는 공백이 없다) 상한 가까이의 마지막 공백·줄바꿈에서 자른다. 없으면 상한 그대로."""
    window = text[MAX_MASK_INPUT - _CUT_WINDOW:MAX_MASK_INPUT]
    best = max(window.rfind(" "), window.rfind("\n"), window.rfind("\t"))
    return MAX_MASK_INPUT - _CUT_WINDOW + best if best >= 0 else MAX_MASK_INPUT


def mask(value):
    """value 안의 비밀 모양을 가린 글(문자열이 아니면 str() 로 바꾼 뒤). None 은 빈 글."""
    if value is None:
        return ""
    try:
        text = value if isinstance(value, str) else str(value)
    except Exception:                                # 문자열로 바꿀 수 없는 객체 — 오류를 안내하다 또 오류가 나지 않게
        return "(표시할 수 없는 값)"
    if len(text) > MAX_MASK_INPUT:
        text = text[:_cut_point(text)] + "…(이하 생략)"
    for _ in range(3):                                # 붙어 있는 비밀은 한 번에 다 못 가릴 수 있어 달라지지 않을 때까지(다시 가려도 같게)
        masked = _mask_once(text)
        if masked == text:
            break
        text = masked
    return text


def has_key_shape(value):
    """글에 키·토큰 모양(정본 패턴과 그 ASCII 경계 판·이 모듈의 JWT·Bearer·npm·Slack 웹훅·개인 키 블록·최근에 생긴 모양 `_RECENT_PATTERNS`)이 들어 있는가. 앞 20만 자만 본다(끝까지는 `has_key_shape_anywhere`). `이름=값` 꼴(주소 인자·대입)은 보지 않는다 — 어떤 입력에도 예외를 내지 않는다. 숨은 글자가 든 글은 눈이 셋이다(지운 글 눈·원문 눈·이음 눈 — 결정 D-820, 아래 설명)."""
    try:
        text = value if isinstance(value, str) else str(value)
    except Exception:
        return False
    text = text[:MAX_MASK_INPUT]
    clean = _strip_invisible(text)
    if any(pattern.search(clean) for pattern in _SHAPE_PATTERNS):                                       # 지운 글 눈
        return True
    if len(clean) == len(text):                                                                         # 숨은 글자가 없다 — 눈은 하나다
        return False
    spaced = _spaced(text, clean)
    if any(pattern.search(spaced) for pattern in _raw_shapes()):                                      # 원문 눈(SECSEP2, 결정 D-820): 숨은 글자가 앞뒤 경계가 되어 붙은 키를 찾는다(공백으로 읽히는 구분 글자는 공백 한 칸으로)
        return True
    mapping = _hidden_cuts(text, clean)
    touching = _touching(mapping)
    for pattern in _relaxed_shapes():                                                                   # 이음 눈: 낱말에 붙고 속도 쪼개진 키 — 지운 글에 경계 조각 없는 패턴을 걸고 지운 자리에 닿는 일치만
        if next(_loose_matches(pattern, clean, touching), False) is not False:                         # 일치(또는 병적으로 후보가 많아 믿을 수 없는 글 — None)는 모두 '있다'
            return True
    cutset, low = frozenset(mapping), _lowered(clean)
    for variant, need in _gap_shapes():                                                                 # 공백 자리 눈(SECSEP3, 결정 D-822): 공백 자리를 숨은 글자가 대신한 개인 키 머리말·`Bearer`
        if (not _USE_PREFILTERS or _applies(clean, low, need)) and next(_gap_matches(variant, clean, cutset, touching), False) is not False:
            return True
    return False


_SCAN_WINDOW, _SCAN_OVERLAP = 150_000, 4_096         # `has_key_shape` 는 앞 20만 자만 본다(가리기용) — 끝까지 보려면 그보다 작은 창으로 겹쳐 훑는다. 키·토큰 모양은 겹침보다 짧아 창 경계에서 놓치지 않는다


def has_key_shape_anywhere(value):
    """`has_key_shape` 인데 글 **끝까지** 본다(겹친 창으로) — 내보내기 직전 관문(발행)이 쓴다: 가리기용 상한(20만 자) 뒤에 숨은 키도 막는다. 어떤 입력에도 예외를 내지 않는다(글로 바꿀 수 없으면 `has_key_shape` 처럼 False)."""
    try:
        text = value if isinstance(value, str) else str(value)
    except Exception:
        return False
    if len(text) <= MAX_MASK_INPUT:
        return has_key_shape(text)
    text = _collapse_hidden(text)                                                                        # 숨은 글자 덩어리를 하나로 줄여 창 경계에 걸친 패딩 속 키를 놓치지 않는다(SECSEP2, 결정 D-820)
    if len(text) <= MAX_MASK_INPUT:
        return has_key_shape(text)
    return any(has_key_shape(text[start:start + _SCAN_WINDOW]) for start in range(0, len(text), _SCAN_WINDOW - _SCAN_OVERLAP))


def _strip_invisible(text):
    """눈에 안 보이는 글자(폭 없는 글자·방향 제어·태그·변형 선택자·채움 글자 …)를 지운다 — 비밀을 이 글자로 쪼개 패턴을 피하는 것을 막는다. 줄바꿈·탭은 둔다."""
    text = _INVISIBLE.sub("", text)
    if text.replace("\n", "").replace("\r", "").replace("\t", "").isprintable():                                  # 보이는 글자(와 줄바꿈·탭)뿐이면 지울 것이 없다 — 글자마다 범주를 묻는 길은 20만 자에서 약 45ms
        return text
    return "".join(ch for ch in text if ch in "\n\r\t" or unicodedata.category(ch) not in _HIDDEN)


# ---- 눈속임을 푼 '보기(view)' 위에서 도는 추가 규칙(PCSEC1 H1) -------------------------------------------------------------------------------------
# 위의 규칙들은 원문 위에서 돈다. 아래는 그 규칙이 놓치던 것을 잡는다: ① 이름·구분 글자를 전각·키릴/그리스 동형 문자·퍼센트로 바꿔 쓴 눈속임 ② 이스케이프된 JSON 속 값
# ③ `Authorization`·`Proxy-Authorization`·`Cookie`·`Set-Cookie` 줄(스킴 불문·쿠키는 이름 불문 모든 값) ④ XML 태그·`--옵션 값`·본문 속 `Key=값` ⑤ base64 로 감싼 값
# ⑥ 한 칸·줄바꿈으로 쪼갠 값. 새 규칙은 항상 위 규칙 **뒤에** 돌고, `[가림` 표지가 이미 있는 값은 정규식 안에서 건너뛴다(두 번째 패스에서 같은 글이 다시 바뀌지 않는다).
# 이름 목록은 위 `_QUERY_SECRET`·`_ASSIGNMENT` 와 같은 조각(`_NAME_WORDS`)을 쓴다. 모든 정규식은 입력 길이에 선형이다(일치마다 값을 따로 찾는 곳은 4096자·1000자·300자 상한).
_HOMOGLYPH_SPEC = (
    "430:a 410:A 441:c 421:C 435:e 415:E 43e:o 41e:O 440:p 420:P 445:x 425:X 443:y 423:Y 456:i 406:I 458:j 408:J 455:s 405:S 501:d 51b:q 51d:w 4bb:h 43a:k 41a:K 43c:m 41c:M "
    "442:t 422:T 412:B 41d:H 4cf:l 3b1:a 391:A 392:B 395:E 396:Z 397:H 399:I 39a:K 39c:M 39d:N 39f:O 3a1:P 3a4:T 3a5:Y 3a7:X 3b9:i 3ba:k 3bd:v 3bf:o 3c1:p 3c4:t 3c5:u 3c7:x "
    "130:I 131:i 261:g 578:n 57d:u 585:o 581:g 2010:- 2011:- 2012:- 2013:- 2014:- 2015:- 2212:- fe63:- 2018:' 2019:' 201a:' 201c:\" 201d:\" 201e:\""
)                                                                                                    # 키릴·그리스·아르메니아 문자 중 영문 이름 글자처럼 보이는 것(코드:영문) + 붙임표처럼 보이는 줄표·둥근 따옴표 — NFKC 가 못 접는 것들
_FOLD_RANGES = ((0xA0, 0xBA), (0x2000, 0x200A), (0x202F, 0x202F), (0x205F, 0x2071), (0x2074, 0x209F), (0x2100, 0x218F), (0x2460, 0x24FF), (0x2C7C, 0x2C7D), (0x3000, 0x3000), (0xA69C, 0xA69D),
                (0xA770, 0xA7FF), (0x1D2C, 0x1DBF), (0xFE30, 0xFE6B), (0xFF01, 0xFF5E), (0x1D400, 0x1D7FF), (0x1F100, 0x1F1FF))       # NFKC 가 한 글자를 영문·숫자·기호 한 글자로 바꾸는 구역(전각·원문자·수학 글자·위아래 첨자·공백 종류)
_FOLD_TABLE = None


def _fold_table():
    """눈속임 글자 → 영문 한 글자(1:1) 표 — 처음 비ASCII 글을 볼 때 한 번만 만든다(약 3천 번의 NFKC)."""
    global _FOLD_TABLE
    table = _FOLD_TABLE
    if table is None:
        table = {}
        for low, high in _FOLD_RANGES:
            for code in range(low, high + 1):
                try:
                    folded = unicodedata.normalize("NFKC", chr(code))
                except ValueError:
                    continue
                if len(folded) == 1 and folded != chr(code):
                    table[code] = folded
        for item in _HOMOGLYPH_SPEC.split():
            code, _colon, letter = item.partition(":")
            table[int(code, 16)] = letter
        _FOLD_TABLE = table
    return table


_PERCENT = re.compile(r"%([0-9A-Fa-f]{2})")


def _decode_percent(view):
    """`%5F` 같은 퍼센트 글자를 풀어 쓴 글과 위치 대응표(보기 위치 → 원문 위치) — 풀린 것이 없으면 (view, None). 풀 수 있는 것은 줄 구분·탭과 보이는 ASCII 뿐이다."""
    pieces, view_pos, orig_pos = [], [], []
    last = shown = 0
    found = False
    for match in _PERCENT.finditer(view):
        code = int(match.group(1), 16)
        if not (code in (9, 10, 13) or 32 <= code < 127):
            continue
        found = True
        start = match.start()
        if start > last:
            view_pos.append(shown)
            orig_pos.append(last)
            pieces.append(view[last:start])
            shown += start - last
        view_pos.append(shown)
        orig_pos.append(start)
        pieces.append(chr(code))
        shown += 1
        last = match.end()
    if not found:
        return view, None
    if last < len(view):
        view_pos.append(shown)
        orig_pos.append(last)
        pieces.append(view[last:])
        shown += len(view) - last
    return "".join(pieces), (view_pos, orig_pos, len(view), shown)


def _view_of(text):
    """탐지용 글(view)과 위치 대응표 — 눈속임 글자(전각·동형 문자·공백 종류)를 영문 한 글자로 접고(1:1) `%XX` 를 푼다. 바뀐 것이 없으면 (text, None)."""
    view = text
    if not text.isascii():
        folded = text.translate(_fold_table())                                                           # 정규식으로 먼저 찾는 것보다 빠르다(20만 자 한글에서 약 25ms — 3천 글자 집합 검색은 약 200ms)
        if folded != text:
            view = folded
    if "%" in view:
        return _decode_percent(view)
    return view, None


def _origin(anchors, index):
    """보기 위치 → 원문 위치(그 글자가 시작한 곳). 보기 끝이면 원문 끝."""
    if anchors is None:
        return index
    view_pos, orig_pos, orig_len, view_len = anchors
    if index >= view_len:
        return orig_len
    found = bisect.bisect_right(view_pos, index) - 1
    next_view = view_pos[found + 1] if found + 1 < len(view_pos) else view_len
    next_orig = orig_pos[found + 1] if found + 1 < len(orig_pos) else orig_len
    if next_view - view_pos[found] == next_orig - orig_pos[found]:
        return orig_pos[found] + (index - view_pos[found])                                              # 바뀌지 않은 구간
    return orig_pos[found]                                                                                # 풀린 글자 하나(원문 세 글자)


def _apply_spans(text, anchors, spans):
    """보기 위의 (시작, 끝, 바꿀 글) 구간들을 원문 위치로 되돌려 text 를 바꾼다. 겹치는 구간은 먼저 시작한(같으면 더 긴) 것만 쓴다."""
    if not spans:
        return text
    spans.sort(key=lambda item: (item[0], -item[1]))
    out, last = [], 0
    for start, end, replacement in spans:
        begin = _origin(anchors, start)
        stop = _origin(anchors, end)
        if begin < last or stop < begin:
            continue
        out.append(text[last:begin])
        out.append(replacement)
        last = stop
    out.append(text[last:])
    return "".join(out)


_MARKED = r"\[가림"                                                                                          # 이미 가린 값(표지의 머리) — 앞내다보기로 건너뛴다
_SCHEME_MARKED = r"(?:\\*[\"'])?(?:[A-Za-z][A-Za-z0-9._-]{1,31}[ \t]+)?" + _MARKED                                         # `Bearer [가림: 토큰]`·`"Bearer [가림: 토큰]"` 처럼 따옴표·스킴 낱말 뒤에 표지가 온 값도 가린 것이다
_HEADER = re.compile(
    r"(?i)(?<![A-Za-z0-9_?&;-])(?:(?<=\")(?P<dq>))?(?:(?<=')(?P<sq>))?(?P<name>proxy-authorization|authorization|set-cookie|cookies?)(?P<gap>\\*[\"']?[ \t]*[:=][ \t]*)(?![ \t])"
    r"(?:(?P<oq>\\*[\"'])(?!" + _SCHEME_MARKED + r")(?P<qv>[^\"'\\\r\n]{1,4096})(?P<cq>\\*[\"'])"
    r"|(?!" + _SCHEME_MARKED + r")(?P<uv>(?(dq)[^\r\n\"]*|(?(sq)[^\r\n']*|[^\r\n]*(?:\r?\n[ \t]+[A-Za-z0-9._~+/=;,%-][A-Za-z0-9._~+/=;,% \t-]*(?=\r?\n|\Z))*))))")                               # 값: 따옴표로 묶음 | 줄 끝까지(셸 인자의 따옴표 안이면 그 따옴표까지, 접힌 줄 포함)
_COOKIE_OPTION = re.compile(r"(?<![A-Za-z0-9_-])(?:--cookie|-b)(?:[ \t]+|=)(?:(?P<oq>[\"'])(?!" + _MARKED + r")(?P<qv>[^\"'\r\n]{1,4096})(?P=oq)|(?!" + _MARKED + r")(?P<uv>[^\s\"']{1,4096}))")
_SCHEMES = frozenset({"bearer", "basic", "token", "apikey", "api-key", "digest", "oauth", "aws4-hmac-sha256", "googlelogin", "negotiate", "ntlm", "hawk", "mac", "jwt", "bot", "splunk"})
_SCHEME_SPLIT = re.compile(r"([A-Za-z][A-Za-z0-9._-]{1,31}) (\S.*)", re.S)
_COOKIE_ATTRS = frozenset({"path", "domain", "expires", "max-age", "samesite", "secure", "httponly", "partitioned", "priority", "version", "comment"})
_PAIR_SPLIT = re.compile(r"(;[ \t]*)")
_CONTAINER_VALUE = re.compile(r"(?P<key>[:=][ \t]*)(?P<quote>[\"'])(?!" + _MARKED + r")[^\"'\r\n]{1,300}(?P=quote)")
_ASSIGN_VIEW = re.compile(
    r"(?i)(?:" + _NAME_WORDS + r")s?(?:\\*[\"'])?[ \t]*[:=][ \t]*"
    r"(?:(?P<eq>\\+[\"'])(?!" + _MARKED + r")(?P<ev>(?:(?!\\+[\"']).){1,300}?)(?=\\+[\"'])"                       # \"값\"  (이스케이프된 JSON)
    r"|(?P<mq>[\"']{2,})(?!" + _MARKED + r")(?P<mv>[^\"'\s\\]+)"                                                  # ""값""  (따옴표 두 겹 이상)
    r"|(?!" + _MARKED + r")(?P<uv>(?:[^\s\"',;&<>\\]|\\(?![\"'])){4,}))")                                          # 값  (따옴표 없음 — 4자 이상, 위 `_ASSIGNMENT` 와 같다)
_ASSIGN_TAB = re.compile(r"(?i)(?:" + _COMPOUND_WORDS + r")s?\t+(?!" + _MARKED + r")(?P<uv>[^\s\"',;&<>\\]{4,})")                  # `api_key<탭>값`
_XML_VALUE = re.compile(r"(?i)<(?P<tag>[A-Za-z0-9_.:-]*(?:" + _NAME_WORDS + r")s?)(?:[ \t][^<>]{0,200})?>(?!" + _MARKED + r")(?P<v>[^<>\s][^<>]{0,1000}?)</(?P=tag)>")
_OPTION_VALUE = re.compile(
    r"(?i)(?<![A-Za-z0-9_-])--(?:[a-z0-9]+-)*(?:(?:" + _KEY_PREFIXES + r")-?key|(?:access|refresh|id)-?token|token|(?:client|api)-?secret|secret|password|passwd)(?![A-Za-z0-9_-])"
    r"[ \t]+(?!" + _MARKED + r")(?P<v>\"[^\"\r\n]{1,300}\"|'[^'\r\n]{1,300}'|[^\s\"'-][^\s\"']{0,300})")                                         # `--api-key 값`(공백 구분)
_QUERY_VIEW = re.compile(r"(?i)([?&;](?:" + _QUERY_NAMES + r")=)(?!" + _MARKED + r")[^&\s#\"']+")                                                                    # 보기 위의 주소 인자 — 위 `_QUERY_SECRET` 과 같은 이름·값이고, 앞의 다른 규칙이 남긴 표지(`[가림: 값]`)는 어느 것이든 건너뛴다
_BARE_KEY = re.compile(r"(?i)(?<![A-Za-z0-9_.-])key=(?!" + _MARKED + r")(?P<v>[^\s\"',;&<>]{8,})")                                                                    # 본문 속 `Key=값`
_B64_RUN = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{24,}={0,2}(?![A-Za-z0-9+/_=-])")
_PRINTABLE = re.compile(rb"[\t\n\r\x20-\x7e]+")
_CONTINUATION = re.compile(r"(\[가림: (?:값|토큰|쿠키|주소 인자)\])(?:[ \t]|\r?\n)(?=[A-Za-z0-9._~+/=-]*[0-9])[A-Za-z0-9._~+/=-]{12,}(?![A-Za-z0-9._~+/=-])")        # 가림 표지 바로 뒤에 이어진 값 조각
MAX_ENCODED_DECODES = 64                                                                                  # base64 로 풀어 보는 덩어리의 상한(글 한 번에)
MAX_ENCODED_RUN = 8192                                                                                    # 풀어 볼 덩어리 하나의 최대 길이(4의 배수 — 더 긴 덩어리는 앞부분만)


def _authorization_value(value):
    """`Authorization` 줄의 값을 가린 글(바꿀 것이 없으면 None) — 알려진 스킴 낱말(Bearer·Basic·Token …)은 남기고 뒤를 가린다. 스킴이 없거나 모르는 스킴이면 값 전체."""
    collapsed = " ".join(value.split())
    if not collapsed or collapsed.startswith("[가림"):
        return None
    found = _SCHEME_SPLIT.fullmatch(collapsed)
    if found is not None and found.group(1).lower() in _SCHEMES:
        return None if found.group(2).startswith("[가림") else found.group(1) + " [가림: 토큰]"
    if collapsed.lower() in _SCHEMES:
        return None                                                                                      # 스킴 낱말만 있다 — 가릴 값이 없다
    return "[가림: 토큰]"


def _cookie_value(value, set_cookie):
    """`Cookie`·`Set-Cookie` 줄의 값을 가린 글(바꿀 것이 없으면 None) — 쿠키 이름은 남기고 **모든 쿠키 값**을 가린다(Set-Cookie 는 첫 쌍과 모르는 속성의 값). `{…}` 같은 묶음이면 그 안의 따옴표 값."""
    probe = value.lstrip()
    if probe[:1] in ("{", "[", "(") or probe[:5].lower() == "dict(":
        masked = _CONTAINER_VALUE.sub(r"\g<key>\g<quote>[가림: 쿠키]\g<quote>", value)
        return masked if masked != value else None
    parts = _PAIR_SPLIT.split(value)
    changed = False
    for index in range(0, len(parts), 2):
        piece = parts[index]
        body = piece.strip()
        if not body or body.startswith("[가림"):
            continue
        name, equal, rest = body.partition("=")
        lead = piece[:len(piece) - len(piece.lstrip())]
        if equal:
            rest = rest.strip()
            if not rest or rest.startswith("[가림"):
                continue
            if set_cookie and index and name.strip().lower() in _COOKIE_ATTRS:
                continue                                                                                 # Path=/ 같은 속성
            parts[index] = f"{lead}{name.strip()}=[가림: 쿠키]"
        elif set_cookie:
            continue                                                                                     # HttpOnly·Secure 같은 값 없는 속성
        else:
            parts[index] = f"{lead}[가림: 쿠키]"
        changed = True
    return "".join(parts) if changed else None


def _header_spans(view, spans):
    pos = 0
    search = _HEADER.search
    while True:
        found = search(view, pos)
        if found is None:
            return
        pos = max(found.end(), found.start() + 1)
        group = "qv" if found.group("qv") is not None else "uv"
        value = found.group(group)
        if not value or not value.strip():
            continue
        name = found.group("name").lower()
        replacement = _authorization_value(value) if name.endswith("authorization") else _cookie_value(value, name == "set-cookie")
        if replacement is not None and replacement != value:
            start, end = found.span(group)
            spans.append((start, end, replacement))


def _cookie_option_spans(view, spans):
    pos = 0
    while True:
        found = _COOKIE_OPTION.search(view, pos)
        if found is None:
            return
        pos = max(found.end(), found.start() + 1)
        group = "qv" if found.group("qv") is not None else "uv"
        value = found.group(group)
        if "=" in value:                                                                                 # `-b feature`(git 브랜치 만들기) 같은 것은 쿠키가 아니다
            replacement = _cookie_value(value, False)
            if replacement is not None and replacement != value:
                start, end = found.span(group)
                spans.append((start, end, replacement))


def _assignment_spans(view, spans):
    pos = 0
    while True:
        found = _ASSIGN_VIEW.search(view, pos)
        if found is None:
            return
        pos = max(found.end(), found.start() + 1)
        for group in ("ev", "mv", "uv"):
            if found.group(group) is not None:
                start, end = found.span(group)
                spans.append((start, end, "[가림: 값]"))
                break


def _tab_spans(view, spans):
    for found in _ASSIGN_TAB.finditer(view):
        start, end = found.span("uv")
        spans.append((start, end, "[가림: 값]"))


def _xml_spans(view, spans):
    for found in _XML_VALUE.finditer(view):
        start, end = found.span("v")
        spans.append((start, end, "[가림: 값]"))


def _option_spans(view, spans):
    for found in _OPTION_VALUE.finditer(view):
        start, end = found.span("v")
        spans.append((start, end, "[가림: 값]"))


def _bare_key_spans(view, spans):
    for found in _BARE_KEY.finditer(view):
        value = found.group("v")
        if len(value) >= 20 or any(ch.isdigit() for ch in value) or (any(ch.islower() for ch in value) and any(ch.isupper() for ch in value)):        # `key=value` 같은 평범한 글은 두고 키처럼 생긴 것만
            start, end = found.span("v")
            spans.append((start, end, "[가림: 값]"))


def _decoded_text(run):
    """base64(표준·urlsafe)로 읽히고 풀면 보이는 ASCII 글이면 그 글, 아니면 None(해시·이진 자료는 건너뛴다)."""
    body = run.rstrip("=")
    if len(body) % 4 == 1:
        return None
    padded = body + "=" * (-len(body) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded) if ("-" in body or "_" in body) else base64.b64decode(padded)
    except ValueError:
        return None
    if len(raw) < 12 or _PRINTABLE.fullmatch(raw) is None:
        return None
    return raw.decode("ascii")


def _hide_encoded(text, depth):
    """base64 로 감싼 비밀 — 풀어서 가릴 것이 나오는 덩어리는 통째로 가린다(깊이 1 — 풀린 글 속 base64 는 다시 풀지 않는다). 아주 긴 덩어리는 앞 `MAX_ENCODED_RUN` 자만 풀어 본다.
    글로 읽히는 덩어리(풀면 보이는 ASCII)가 `MAX_ENCODED_DECODES` 개를 넘으면 그 뒤의 것은 풀어 보지 않고 가린다(실패하면 가리는 쪽) — 이진 자료(해시·그림)는 글로 읽히지 않아 어느 쪽이든 그대로다."""
    if depth:
        return text
    budget = MAX_ENCODED_DECODES
    out, last = [], 0
    for found in _B64_RUN.finditer(text):
        run = found.group()
        decoded = _decoded_text(run[:MAX_ENCODED_RUN] if len(run) > MAX_ENCODED_RUN else run)
        if decoded is None:
            continue
        if budget > 0:
            budget -= 1
            hidden = _mask_once(decoded, 1) != decoded
        else:
            hidden = True
        if hidden:
            out.append(text[last:found.start()])
            out.append("[가림: 인코딩된 비밀]")
            last = found.end()
    if not out:
        return text
    out.append(text[last:])
    return "".join(out)


_ODD_QUOTES = re.compile(r"\\[\"']|[\"'][\"']")                                                            # 이스케이프된 따옴표(`\"`)·따옴표 두 겹 — 위 `_ASSIGNMENT` 가 못 보는 따옴표 모양
_NAME_LITERALS = ("password", "passwd", "secret", "token", "credential", "sessionid", "session_id", "key")      # `_NAME_WORDS` 의 어느 이름이든 이 낱말 중 하나를 품는다(소문자판에서)
_SPACED_NEEDS = tuple(word + gap for word in _NAME_LITERALS for gap in (" ", "\t", "s ", "s\t"))        # `_SPACED_VALUE` 는 이름 낱말 바로 뒤에 공백이 있을 때만 뜻이 있다 — `?token=a&` 같은 글에서는 정규식을 돌리지 않는다(PCSEC1V D10)
_XML_NEEDLE, _OPTION_NEEDLE, _BARE_NEEDLE = "<", "--", "key="


def _hidden_forms(text, depth=0):
    """위 규칙 뒤에 도는 추가 규칙들(이 블록 첫머리 설명). 어떤 입력에도 예외를 내지 않는다. 각 규칙은 그 규칙이 쓰는 낱말이 글에 있을 때만 돈다(`_USE_PREFILTERS` 를 끄면 모두 늘 돈다 — 시험이 둘이 같은지 견준다)."""
    if len(text) < 8:
        return text
    view, anchors = _view_of(text)
    low = _lowered(view)
    pre = _USE_PREFILTERS
    spans = []
    if not pre or "authorization" in low or "cookie" in low:
        _header_spans(view, spans)
    if not pre or "-b" in low or "cookie" in low:
        _cookie_option_spans(view, spans)
    if not pre or ((":" in low or "=" in low) and any(word in low for word in _NAME_LITERALS)):
        if not pre or view is not text or _ODD_QUOTES.search(low) is not None:                              # 보기가 원문과 같고 따옴표가 평범하면 위 `_ASSIGNMENT` 가 이미 한 일이다
            _assignment_spans(view, spans)
    if not pre or ("\t" in low and any(word in low for word in ("key", "token", "secret"))):
        _tab_spans(view, spans)
    if not pre or _XML_NEEDLE in low:
        _xml_spans(view, spans)
    if not pre or _OPTION_NEEDLE in low:
        _option_spans(view, spans)
    if not pre or _BARE_NEEDLE in low:
        _bare_key_spans(view, spans)
    if view is not text and (not pre or "=" in low):                                                         # 눈속임을 푼 뒤에야 보이는 주소 인자(`service%4Bey=…`·전각·동형 문자 이름)
        for found in _QUERY_VIEW.finditer(view):
            spans.append((found.end(1), found.end(), "[가림: 주소 인자]"))
    text = _apply_spans(text, anchors, spans)
    text = _hide_encoded(text, depth)
    if "[가림: " in text:
        text = _CONTINUATION.sub(r"\1", text)
    return text


# ---- 원문 규칙의 사전 확인 ---------------------------------------------------------------------------------------------------
# 규칙마다 '이 규칙이 일치하려면 글에 반드시 있어야 하는 낱말·글자'를 적어 두고, 없으면 그 규칙의 검색을 건너뛴다(같은 결과 — 검색할 것이 없으니 바뀔 것도 없다). 20만 자 평범한 글에서 규칙 서른아홉 번의 훑기가 사라진다.
# 필요 조건은 (글에 이 낱말 중 하나, 소문자판에 이 낱말 중 하나, 글에 이 글자가 모두)이고 느슨해도 된다(꼭 필요한 것만). 모르는 규칙(정본에 새 패턴이 생겼을 때)은 조건이 없어 늘 돈다.
# 소문자판은 정규식의 대소문자 무시(`(?i)`)와 같은 눈으로 읽는다: 그것이 영문 글자와 같다고 보는 비ASCII 글자는 `İ`·`ı`(i), `ſ`(s), 켈빈 기호(k) 뿐이다(시험이 파이썬 판마다 확인한다).
_USE_PREFILTERS = True
_LOWER_FIX = {0x130: "i", 0x131: "i", 0x17F: "s", 0x212A: "k"}
_NO_NEED = ((), (), ())
_VENDOR_NEEDS = {
    "Google API 키": (("AIza",), (), ()), "Google API 키(새 형식)": (("AQ.",), (), ()), "Google OAuth 클라이언트 시크릿": (("GOCSPX-",), (), ()), "Google refresh token": (("1//0",), (), ()),
    "Google access token": (("ya29.",), (), ()), "GitHub 토큰": (("ghp_", "gho_", "ghu_", "ghs_", "ghr_"), (), ()), "GitHub PAT": (("github_pat_",), (), ()), "개인 키 블록": (("-----BEGIN",), (), ()),
    "Slack 토큰": (("xoxb-", "xoxa-", "xoxp-", "xoxr-", "xoxs-"), (), ()), "AWS 액세스 키": (("AKIA",), (), ()), "Telegram 봇 토큰": ((":",), (), ()), "sk- 형식 API 키": (("sk-",), (), ()),
    "client_secret JSON 값": ((chr(34) + "client_secret" + chr(34),), (), ()), "키/토큰 할당": (("'", '"'), ("key", "secret", "token", "passwd", "password"), ()),
}


_LOWER_FIX_CHARS = tuple(chr(code) for code in _LOWER_FIX)


def _lowered(text):
    if text.isascii() or not any(char in text for char in _LOWER_FIX_CHARS):
        return text.lower()                          # `translate` 는 긴 글이 ASCII 가 아니면(가림 표지의 한글 때문에 흔하다) 느리다 — 바꿀 글자(넷)가 없으면 건너뛴다(결과는 같다, PCSEC1V D10)
    return text.translate(_LOWER_FIX).lower()


def _applies(text, low, need):
    any_text, any_low, all_text = need
    if any_text and not any(piece in text for piece in any_text):
        return False
    if any_low and not any(piece in low for piece in any_low):
        return False
    return all(piece in text for piece in all_text)


_CHAIN = (
    (_PEM, "[가림: 개인 키 블록]", (("-----BEGIN",), (), ())),
    (_USERINFO, "***@", ((), (), ("//", "@"))),
    (_USERINFO_ESCAPED, "***@", ((), (), (chr(92) + "/", "@"))),
    (_QUERY_SECRET, r"\1[가림: 주소 인자]", (("?", "&", ";"), (), ("=",))),
    (_QUERY_CODE, r"\1[가림: 주소 인자]", ((), ("code=",), ())),
    (_BEARER, r"\1[가림: 토큰]", ((), ("bearer",), ())),
    (_BASIC, r"\1[가림: 토큰]", ((), ("basic",), ())),
    (_JWT, "[가림: JWT]", (("eyJ",), (), ())),
    (_SLACK_HOOK, "[가림: Slack 웹훅]", (("hooks.slack.com/services/",), (), ())),
    (_NPM_TOKEN, "[가림: npm 토큰]", (("npm_",), (), ())),
    (_AWS_SECRET, r"\1[가림: AWS 비밀 키]", ((), ("aws_secret_access_key",), ())),
    *((pattern, f"[가림: {label}]", _VENDOR_NEEDS.get(label, _NO_NEED)) for label, pattern in SECRET_PATTERNS),                       # 이름이 있는 정본 패턴이 먼저(어떤 종류인지 남긴다) — 아래의 일반 대입 규칙은 그 나머지를 가린다
    *((pattern, f"[가림: {label}]", _VENDOR_NEEDS.get(label, _NO_NEED)) for label, pattern in _BOUNDED_PATTERNS),                    # 한글 바로 옆의 키까지(정본이 먼저 돌았으니 이미 가려지던 글의 출력은 그대로다)
    *((pattern, f"[가림: {label}]", (("sk-",), (), ())) for label, pattern in _NEW_SK_PATTERNS),                                     # 붙임표·밑줄이 든 새 `sk-` 키 모양(정본이 못 알아보던 것)
    *((pattern, f"[가림: {label}]", (need, (), ())) for label, pattern, need in _RECENT_PATTERNS),                                    # 최근에 생긴 키·토큰 모양(L8 F069) — 이름이 붙은 가림 표지로 어떤 종류인지 남긴다
    (_ASSIGNMENT, r"\1[가림: 값]", ((":", "="), _NAME_LITERALS, ())),
    (_SPACED_VALUE, r"\1[가림: 토큰]", ((), _SPACED_NEEDS, ())),                                    # 맨 끝 — `이름 key=값` 처럼 위 대입 규칙이 먼저 가려야 할 글을 이 규칙이 덩어리째 가로채지 않게
)


# ---- 숨은 글자가 든 글의 눈 셋 — 지운 글 눈·원문 눈·이음 눈(SECSEP2, 결정 D-820) ----------------------------------------------------------------------------------
# 숨은 글자(`_strip_invisible` 이 지우는 글자)를 지운 글 하나만 보면, 키 앞에 영숫자 낱말이 붙고 사이에 숨은 글자가 낀 모양(낱말 + 숨은 글자 + 키, 앞붙임)에서 지우고 나면 키가 낱말에 붙어 앞뒤 경계 규칙(영숫자가 바로 앞·뒤에 없을 것)이
# 실패한다 — 엔진 전용 모양 전부가 이렇게 샜다(SECSEP 독립 검증 S 실측). 그래서 숨은 글자가 든 글은 눈을 둘 더 둔다: ① 원문 눈 — 사슬 가운데 경계 조각이 있는 규칙과 개인 키 머리말 규칙을 지우지 않은 원문에 그대로 건다(숨은 글자가 경계가 되어 붙은 키를 찾는다. 나머지 규칙은 값의 길이를 세는데 숨은 글자가 길이를 부풀리므로 지운 글 눈 하나로 본다)
# ② 이음 눈 — 지운 글에 경계 조각을 뺀 패턴(`_boundaryless`)을 걸고 **숨은 글자가 지워진 자리에 닿는** 일치만 받는다(낱말에 붙고 속도 쪼개진 키 — 어느 눈에도 경계가 안 맞던 것. 경계는 닿는 자리에서만 풀린다).
# 가리기는 눈마다 따로 가리지 않는다 — 두 번 가리면 먼저 가린 조각이 나머지의 모양을 깨서 뒷부분이 새거나 표지가 겹친다. 세 눈이 찾은 구간을 **원문 자리의 합집합**으로 묶어 한 번에 가린다(`_union_replace`): 지운 글 눈이 하나로 다 덮는 덩어리는
# 옛 사슬이 그대로 가리고(출력이 달라지지 않는다), 나머지 덩어리만 먼저 표지 하나로 바꾼 뒤 옛 사슬이 돈다. 숨은 글자가 없는 글은 눈이 하나뿐이라 아무것도 바뀌지 않는다.
_BOUNDARY_PIECES = ("(?<![A-Za-z0-9])", "(?<![A-Za-z0-9_-])", "(?![A-Za-z0-9])", "(?![A-Za-z0-9_])", "(?![A-Za-z0-9_" + chr(92) + "-])")          # 패턴 속 앞·뒤 경계 조각(영숫자·`_`·`-` 이웃이 없을 것) — 단어 경계 기호(`_WORD_B`)와 함께 이음 눈이 뺀다
_LOOSE_BUDGET = 262_144                                                                                                        # 닿지도 않고 경계도 안 맞는 후보가 훑은 글자 수의 예산(후보 개수가 아니라 글자 수 — 병적 입력에서 선형을 지킨다). 글 길이 상한(MAX_MASK_INPUT)보다 크다: 서로 겹치지 않는 후보는 글 길이를 넘게 셀 수 없어서 예산은 후보가 서로 겹치는 병적 글에서만 넘는다
_LOOSE_REACH = 8_192                                                                                                           # 예산을 넘으면 글 전체 대신 숨은 글자가 지워진 자리 앞뒤 이만큼의 창에서만 이음 눈을 다시 돌린다(창에서도 예산을 넘으면 믿을 수 없는 글로 본다)
_JWT_HEAD = "eyJ[A-Za-z0-9_-]{8,}"                                                                                      # `_JWT` 의 첫 조각(앞 경계를 뺀 모양)
_JWT_GUARDED = "eyJ(?:(?!eyJ)[A-Za-z0-9_-]){8,}"                                                                        # 첫 조각이 다음 `eyJ` 앞에서 끝난다 — 이음 눈의 JWT 판이 병적 입력(`eyJ…` 반복)에서 제곱으로 느려지지 않는다
_CAPPED = "[가림: 후보가 너무 많은 글]"                                                                                          # 이음 눈이 끝까지 볼 수 없는 글 전체를 대신하는 표지(막는 쪽)
_RAW_CHAIN = None
_RAW_SHAPES = None
_RELAXED_CHAIN = None
_RELAXED_SHAPES = None
_LOOSE_ORIGIN = {}                                                                                                             # 경계 없는 패턴 → 그것을 만든 원래 패턴들(경계가 이미 맞는 일치를 가려내는 데 쓴다)


def _strip_boundaries(source):
    """패턴 글에서 단어 경계 기호와 경계 조각(`_BOUNDARY_PIECES`)을 뺀 글."""
    loose = source.replace(_WORD_B, "")
    for piece in _BOUNDARY_PIECES:
        loose = loose.replace(piece, "")
    return loose


def _boundaryless(pattern):
    """경계 조각(`_BOUNDARY_PIECES`)과 단어 경계 기호를 뺀 같은 패턴 — 뺄 것이 없으면 None. 경계 없는 패턴은 이음 눈에서만 쓰고, 일치한 자리가 숨은 글자가 지워진 자리에 닿는지는 따로 본다."""
    loose = _strip_boundaries(pattern.pattern)
    if loose != pattern.pattern and loose.startswith(_JWT_HEAD):                                       # 앞 경계를 빼면 `eyJ` 가 길게 이어진 글에서 모든 `eyJ` 가 시작이 되어 첫 조각을 끝까지 읽고 점이 없어 되돌아오는 일이 제곱으로 는다 — 첫 조각은 다음 `eyJ` 앞에서 끝나게 한다(정본 JWT 는 `eyJ` 안쪽에 `eyJ` 가 거의 없고, 이음 눈은 낱말에 붙은 쪼갠 JWT 만 맡는다)
        loose = _JWT_GUARDED + loose[len(_JWT_HEAD):]
    return re.compile(loose, pattern.flags) if loose != pattern.pattern else None


def _raw_eye(pattern):
    """원문 눈에 거는 패턴인가 — 경계 조각이 있는 모양(낱말에 붙은 키)과 개인 키 머리말(글자 그대로의 공백을 요구한다)만이다. 그 밖의 규칙(이름 붙은 값·주소 인자·사용자 정보 …)은 값의 길이를 세는데 원문 눈에서는 숨은 글자도 길이로 세어져
    짧은 값이 길이 기준을 넘는 일이 생기므로 지운 글 눈 하나로 본다(숨은 글자가 낱말 둘레에 붙어 놓치게 하는 것은 경계 규칙뿐이다)."""
    return pattern.pattern.startswith("-----BEGIN") or _strip_boundaries(pattern.pattern) != pattern.pattern


def _raw_chain():
    """`_CHAIN` 에서 원문 눈에 거는 규칙(`_raw_eye`) — 처음 쓸 때 한 번 만든다."""
    global _RAW_CHAIN
    chain = _RAW_CHAIN
    if chain is None:
        chain = _RAW_CHAIN = tuple(entry for entry in _CHAIN if _raw_eye(entry[0]))
    return chain


def _raw_shapes():
    """`_SHAPE_PATTERNS` 에서 원문 눈에 거는 패턴(`_raw_eye`) — 처음 쓸 때 한 번 만든다."""
    global _RAW_SHAPES
    shapes = _RAW_SHAPES
    if shapes is None:
        shapes = _RAW_SHAPES = tuple(pattern for pattern in _SHAPE_PATTERNS if _raw_eye(pattern))
    return shapes


def _relaxed_chain():
    """`_CHAIN` 에서 경계 조각이 있는 규칙의 경계 없는 판 `(패턴, 바꿀 글, 사전 확인)` — 처음 쓸 때 한 번 만든다(같은 패턴·같은 바꿀 글은 하나로)."""
    global _RELAXED_CHAIN
    chain = _RELAXED_CHAIN
    if chain is None:
        seen, items = set(), []
        for pattern, replacement, need in _CHAIN:
            loose = _boundaryless(pattern)
            if loose is None:
                continue
            _LOOSE_ORIGIN.setdefault(loose, []).append(pattern)
            if (loose.pattern, loose.flags, replacement) not in seen:
                seen.add((loose.pattern, loose.flags, replacement))
                items.append((loose, replacement, need))
        chain = _RELAXED_CHAIN = tuple(items)
    return chain


def _relaxed_shapes():
    """`_SHAPE_PATTERNS` 의 경계 없는 판(`has_key_shape` 의 이음 눈) — 처음 쓸 때 한 번 만든다."""
    global _RELAXED_SHAPES
    shapes = _RELAXED_SHAPES
    if shapes is None:
        seen, items = set(), []
        for pattern in _SHAPE_PATTERNS:
            loose = _boundaryless(pattern)
            if loose is None:
                continue
            _LOOSE_ORIGIN.setdefault(loose, []).append(pattern)
            if (loose.pattern, loose.flags) not in seen:
                seen.add((loose.pattern, loose.flags))
                items.append(loose)
        shapes = _RELAXED_SHAPES = tuple(items)
    return shapes


def _hidden_cuts(text, clean):
    """지운 글자들의 위치표 — `n` 번째 값은 `n` 번째로 지운 글자 앞에 남은 글자 수(지운 글에서 그 자리 바로 뒤 글자의 자리이기도 하다). `clean` 은 `_strip_invisible(text)` 라서 원문에는 있고 지운 글에는 없는 글자가 곧 지운 글자다."""
    removed = set(text).difference(clean)
    cuts = [at for at, char in enumerate(text) if char in removed]
    return [at - number for number, at in enumerate(cuts)]


def _spaced(text, clean):
    """원문 눈이 보는 글 — 원문에서 지워진 글자 가운데 공백으로 읽히는 것(줄 구분 글자 아홉 — `str.isspace`)을 공백 한 칸으로 바꾼 같은 길이의 글(그 밖의 숨은 글자는 그대로 둔다). 정규식의 `\\s` 는 이 글자를 이미 공백으로 읽지만
    글자 그대로의 공백(`PRIVATE KEY` 사이·`password 값`)을 요구하는 규칙은 읽지 못해서, 미리보기 변환기가 이 글자를 공백으로 바꾸던 때 가려지던 것(`-----BEGIN` + 구분 글자 + `PRIVATE KEY-----`)이 새지 않게 한다. 길이가 같아 자리는 그대로다."""
    blanks = {ord(char): " " for char in set(text).difference(clean) if char.isspace()}
    return text.translate(blanks) if blanks else text


def _collapse_hidden(text):
    """숨은 글자(`_strip_invisible` 이 지우는 글자)가 이어진 덩어리를 첫 글자 하나로 줄인 글 — 경계 노릇과 닿는 자리는 그대로이고 길이만 준다. 긴 글을 창으로 나눠 볼 때 키 속에 낀 수천 개의 패딩이 창 경계에 걸쳐 키가 어느 창에도 통째로 들어가지 않는 일을 막는다(SP-6 F1 — 지운 글은 먼저 지워서 막았고, 원문 눈·이음 눈이 볼 원문은 이렇게 줄인다)."""
    clean = _strip_invisible(text)
    if len(clean) == len(text):
        return text
    removed = set(text).difference(clean)
    pieces, inside = [], False                                                                       # 덩어리 안에서는 첫 글자만 남긴다 — 글자 모음 정규식 없이 한 번 훑는다(서로 다른 숨은 글자가 아주 많은 글에서 제곱으로 느려지던 것을 없앴다, 독립 검증 S 권고-3, 결과는 같다)
    for char in text:
        if char in removed:
            if not inside:
                pieces.append(char)
            inside = True
        else:
            pieces.append(char)
            inside = False
    return "".join(pieces)


def _raw_index(value, mapping):
    """지운 글의 글자 자리 → 원문 자리 — 그 글자 앞에서 지운 글자 수만큼 뒤로 간다(`mapping` 은 `_hidden_cuts` 의 위치표)."""
    return value + bisect.bisect_right(mapping, value)


def _touching(mapping):
    """지운 글의 일치 `[시작, 끝]` 이 숨은 글자가 지워진 자리(앞 글자와 뒤 글자 사이)에 닿는지 묻는 함수 — 시작·끝 자리도 닿는 것으로 본다(키 바로 앞·뒤에 붙은 숨은 글자). 함수의 `cuts` 는 지워진 자리들(지운 글 자리, 오름차순·중복 없음)이다 — 예산을 넘었을 때 창을 잡는 데 쓴다."""
    cuts = sorted(set(mapping))

    def touches(start, end):
        at = bisect.bisect_left(cuts, start)
        return at < len(cuts) and cuts[at] <= end
    touches.cuts = cuts
    return touches


def _near_hidden(mapping):
    """원문의 일치 `[시작, 끝)` 이 지워진 숨은 글자 바로 앞·안·바로 뒤에 닿는지 묻는 함수 — 닿지 않는 일치는 지운 글에서도 같은 글자·같은 앞뒤라서 지운 글 눈이 같은 자리를 이미 찾으므로 합집합에 더하지 않아도 된다."""
    raw_cuts = [value + number for number, value in enumerate(mapping)]

    def near(start, end):
        at = bisect.bisect_left(raw_cuts, start - 1)
        return at < len(raw_cuts) and raw_cuts[at] <= end
    return near


def _loose_zone(pattern, text, touching, originals, begin, last, stop, budget, accept=None):
    """이음 눈이 한 구역을 훑는다 — 후보가 시작할 수 있는 자리는 `begin` 에서 `last` 까지이고 `stop` 너머는 보지 않는다(글 전체를 훑을 때는 0·글 길이·글 길이). 닿는 일치를 차례로 낸다.
    닿지도 않고 경계도 안 맞는 후보는 건너뛴다: 원래 패턴도 같은 자리에서 일치하는(경계가 이미 맞는) 것은 지운 글 눈의 몫이라 세지 않고 그 끝에서 다시 찾고, 그 밖의 것은 훑은 글자 수(일치의 길이)를 예산(`budget[0]`)에서 빼고 시작 바로 다음부터 다시 찾는다(안에서 시작하는 일치를 놓치지 않게).
    예산이 모자라면(남은 것이 0 아래로 내려가면 — 딱 맞게 쓴 것은 넘은 것이 아니다) 그 후보의 시작 다음 자리를 돌려주고, 구역을 끝까지 훑었으면 None 을 돌려준다. 구역 끝(`stop`)에서 잘린 일치는 글 전체에서 같은 자리를 다시 읽어 끝까지 본다(잘린 채로 가리면 키 꼬리가 남는다).
    마지막으로 지워진 자리(`touching.cuts` 의 끝) 뒤에서 시작하는 후보는 어떤 숨은 글자에도 닿을 수 없으므로 훑지도 세지도 않는다(독립 검증 S 권고 1 — 닿지도 않는 후보를 영원히 세던 것). 출력은 그대로이고 글 앞쪽에 숨은 글자 하나(BOM 등)만 있는 긴 글에서 시간이 준다. `accept` 가 있으면 닿는지(`touching`) 대신 그 함수가 일치를 받을지 정한다(공백 자리 눈 — SECSEP3, 결정 D-822)."""
    cuts = getattr(touching, "cuts", None)
    if cuts is not None:
        last = min(last, cuts[-1]) if cuts else -1
    position = begin
    while position <= last:
        found = pattern.search(text, position, stop)
        if found is None or found.start() > last:
            return None
        start = found.start()
        if found.end() == stop < len(text):
            found = pattern.match(text, start)
            if found is None:                                                                                # 구역 끝에서는 일치했는데 글 전체에서는 안 맞는다 — 후보가 아니다
                budget[0] -= stop - start
                if budget[0] < 0:
                    return start + 1
                position = start + 1
                continue
        end = found.end()
        if (touching(start, end) if accept is None else accept(found)):
            yield found
            position = max(end, start + 1)
            continue
        if any(original.match(text, start) for original in originals):                                      # 경계가 이미 맞는 일치 — 지운 글 눈의 몫이다(세지 않고 그 끝에서 다시 찾는다)
            position = max(end, start + 1)
            continue
        budget[0] -= end - start
        if budget[0] < 0:
            return start + 1
        position = start + 1
    return None


def _loose_windows(cuts, resume, reach, size):
    """예산을 넘은 뒤 다시 훑을 창들 `[후보가 시작할 수 있는 처음 자리, 마지막 자리, 글의 끝]` — 숨은 글자가 지워진 자리(`cuts`, 지운 글 자리) 앞 `reach` 자부터 그 자리까지가 시작할 수 있는 자리이고 글의 끝은 뒤 `reach` 자까지다.
    `resume` 앞은 이미 훑었으므로 뺀다. 가까운 것(사이가 `2 * reach` 이하)은 한 창으로 묶는다 — 창들은 서로 겹치지 않아 훑는 글자 수가 글 길이를 넘지 않는다."""
    windows = []
    for cut in cuts:
        if cut < resume:
            continue
        if windows and cut - reach <= windows[-1][2]:
            windows[-1][1] = cut
            windows[-1][2] = min(size, cut + reach)
        else:
            windows.append([max(resume, cut - reach), cut, min(size, cut + reach)])
    return windows


def _loose_matches(pattern, text, touching, limit=None, reach=None, accept=None):
    """경계 없는 패턴의 일치 가운데 `touching` 이 참인 것을 차례로 낸다(닿지 않는 후보를 건너뛰는 방법은 `_loose_zone`). **훑은 글자 수 예산**(`limit` 글자, 기본 `_LOOSE_BUDGET`)을 넘으면 글 전체를 더 훑지 않고 숨은 글자가 지워진 자리(`touching.cuts`) 앞뒤 `reach` 자(기본 `_LOOSE_REACH`)의 창에서만 다시 훑는다.
    예산은 글 길이 상한보다 커서 서로 겹치지 않는 후보(평범한 글의 식별자 목록)는 넘지 못한다 — 넘는 것은 후보가 서로 겹치는 병적 글뿐이고, 그때도 숨은 글자에 닿는 후보는 창 안에서 찾는다(창 밖은 숨은 글자에 닿을 수 없다. 숨은 글자보다 `reach` 자 넘게 앞에서 시작한 후보만 놓친다).
    창에서도 예산(새로 `limit` 글자)을 넘으면 None 을 하나 내고 끝낸다 — 숨은 글자 곁에 후보가 병적으로 몰려 이 눈이 끝까지 볼 수 없다는 뜻이다(부르는 쪽이 '있다'로 읽거나 글 전체를 가린다)."""
    originals = _LOOSE_ORIGIN.get(pattern, ())
    limit = _LOOSE_BUDGET if limit is None else limit
    reach = _LOOSE_REACH if reach is None else reach
    size = len(text)
    resume = yield from _loose_zone(pattern, text, touching, originals, 0, size, size, [limit], accept)
    if resume is None:
        return
    budget = [limit]
    for begin, last, stop in _loose_windows(getattr(touching, "cuts", ()), resume, reach, size):
        if (yield from _loose_zone(pattern, text, touching, originals, begin, last, stop, budget, accept)) is not None:
            yield None
            return


# ---- 네 번째 눈: 공백 자리 눈(SECSEP3, 결정 D-822) ----------------------------------------------------------------------------------------------------------
# 글자 그대로의 공백을 요구하는 모양 — 개인 키 머리말(`BEGIN` + 공백 + `PRIVATE KEY`)·`Bearer`·`Basic`·이름 낱말 + 공백 + 값 — 에서 그 공백 자리를 숨은 글자(ZWSP·WJ·BOM·소프트 하이픈·한글 채움 글자 …)가 대신하면
# 지운 글에서는 두 낱말이 붙어 버려 앞의 세 눈이 모두 못 본다(독립 검증 S 의 `p12`·`p13`: 개인 키 본문이 그대로 올라갈 수 있었다). 그래서 그런 규칙(코드로 뽑은 목록 — 시험 `SpaceRuleListTest`)마다 공백 요구를 '있어도 없어도 되는 이름 붙은 틈' 으로 푼
# 같은 패턴을 만들어(`_gap_variant`) 지운 글에 걸고, **틈이 비었다면 그 자리에서 숨은 글자가 지워진 것일 때만** 받는다(`_gap_accepts` — 숨은 글자 덩어리는 길이가 몇이든 지운 자리 하나이고, 낱말 안쪽에서 지워진 글자는 틈이 아니라 그대로 지워진다).
# 공백 한 칸을 요구하는 틈에 진짜 공백이 둘 이상 이어졌고 그 사이에서 숨은 글자가 지워졌다면(공백 + 숨은 글자 + 공백) 그것도 틈 하나로 읽는다 — 진짜 공백 둘(숨은 글자 없이)은 예전 그대로 받지 않는다.
# 숨은 글자를 모두 공백으로 바꾸지 않는 까닭: 낱말 한가운데·값 속에 낀 숨은 글자까지 공백이 되어 낱말과 값을 쪼개 버린다(`BEGIN` + 숨은 글자 + `PRI` + 숨은 글자 + `VATE KEY` 처럼 섞인 모양과 길게 늘어난 값을 놓친다). 틈 눈은 틈 자리만 풀고 나머지는 지운 글 그대로다.
# 가리기는 합집합(`_union_replace`)에 한 눈으로 더한다 — 눈마다 따로 가리지 않는다. 후보 훑기는 이음 눈과 같은 예산(`_loose_matches`)을 쓰고, 앞내다보기 속 `*` 는 `_GAP_BOUND` 자로 막아 후보마다 값 덩어리를 끝까지 훑는 일(이름 + 숨은 글자 + 짧은 값 반복)이 제곱이 되지 않게 한다.
_GAP_BOUND = 256
_GAP_SPACES = 8                                                                                                                  # 공백 한 칸을 요구하는 틈이 받는 진짜 공백의 상한 — 문자 모음 `[A-Z ]*` 와 이웃한 틈이 공백 덩어리를 나눠 갖는 경우의 수가 상수로 묶인다(제곱으로 느려지지 않게)
_GAP_CHAIN = None
_GAP_SHAPES = None
_GAP_META = {}                                                                                                                   # 틈으로 푼 패턴 → (원래 패턴, 앞 경계가 있었나, 앞에 낱말 끝 `s` 선택이 붙은 틈 이름들, 리터럴 공백 틈 이름들)
_BS = chr(92)


def _class_end(source, index):
    """`source[index]` 의 `[` 로 연 문자 모음이 닫히는 `]` 의 다음 자리(닫는 짝이 없으면 글 끝)."""
    at = index + 1
    if source[at:at + 1] == "^":
        at += 1
    if source[at:at + 1] == "]":
        at += 1
    while at < len(source):
        if source[at] == _BS:
            at += 2
        elif source[at] == "]":
            return at + 1
        else:
            at += 1
    return len(source)


def _gap_source(source):
    """패턴 글 → `(틈으로 푼 글, 틈 개수, 앞에 낱말 끝 s 선택이 붙은 틈 번호 집합, 리터럴 공백 틈 번호 집합)`. 푸는 것은 문자 모음 밖의 세 가지 — 리터럴 공백 한 칸·공백 문자 종류의 한 칸 이상 반복·공백과 탭 모음의 한 칸 이상 반복 — 이고
    하나하나가 이름 붙은 선택 묶음(`_g0`…)이 된다(공백 문자 종류·공백과 탭 모음은 0 번 이상, 리터럴 공백은 0–`_GAP_SPACES` 칸). **앞·뒤내다보기 속은 글자를 쓰지 않으므로 풀지 않는다**(가림 표지 속 공백 `[가림: …]` 을 건너뛰는 앞내다보기가 있다 — 사용자 글의 공백이 아니다).
    앞내다보기 속 문자 모음 뒤의 `*` 는 `{0,_GAP_BOUND}` 로 막는다. 그 밖의 글자는 그대로다(문자 모음 속 공백은 건드리지 않는다)."""
    out, gaps, plural, literal, index, last = [], 0, set(), set(), 0, ""
    depth, looks = 0, []                                                                                                         # 안긴 내다보기들의 (괄호 깊이, 앞내다보기인가)
    while index < len(source):
        char = source[index]
        take, body = 0, ""
        if char == _BS:
            if source.startswith(_BS + "s+", index) and not looks:
                take, body = 3, _BS + "s*"
            else:
                out.append(source[index:index + 2])
                index += 2
                last = "escape"
                continue
        elif char == "[":
            end = _class_end(source, index)
            piece = source[index:end]
            if piece == "[ " + _BS + "t]" and source[end:end + 1] == "+" and not looks:
                take, body = len(piece) + 1, piece + "*"
            else:
                out.append(piece)
                index = end
                if any(ahead for _depth, ahead in looks) and source[index:index + 1] == "*":
                    out.append("{0,%d}" % _GAP_BOUND)
                    index += 1
                last = "class"
                continue
        elif char == " " and not looks:
            take, body = 1, " {0,%d}" % _GAP_SPACES
            literal.add(gaps)
        if take:
            if last == "s?":
                plural.add(gaps)
            out.append("(?P<_g%d>%s)" % (gaps, body))
            gaps += 1
            index += take
            last = "gap"
            continue
        if char == "(":
            depth += 1
            for opener in ("(?=", "(?!", "(?<=", "(?<!"):
                if source.startswith(opener, index):
                    looks.append((depth, opener[2] in "=!"))
                    break
        elif char == ")":
            if looks and looks[-1][0] == depth:
                looks.pop()
            depth -= 1
        out.append(char)
        index += 1
        last = "s?" if char == "?" and len(out) > 1 and out[-2] == "s" else char
    return "".join(out), gaps, plural, literal


def _gap_variant(pattern):
    """공백 자리 눈에 거는 패턴 — 글자 그대로의 공백을 요구하는 자리를 틈으로 푼 같은 패턴. 맨 앞의 경계 조각(`(?<![A-Za-z0-9])`) 하나는 뺀다(낱말에 붙은 키 앞의 숨은 글자가 경계 노릇을 하는 것은 `_gap_accepts` 가 지운 자리를 헤아려 따로 본다).
    푸는 자리가 없거나(공백을 요구하지 않는 패턴) 맨 앞 하나 밖의 경계 조각이 있으면(지원하지 않는다 — 시험이 이 경우가 없음을 못박는다) None."""
    source = pattern.pattern
    flags = re.match(r"\(\?[a-z]+\)", source)
    head = flags.group(0) if flags else ""
    rest = source[len(head):]
    bounded = rest.startswith(_NOT_AFTER)
    if bounded:
        rest = rest[len(_NOT_AFTER):]
    if _strip_boundaries(rest) != rest:
        return None
    text, gaps, plural, literal = _gap_source(head + rest)
    if not gaps:
        return None
    variant = re.compile(text, pattern.flags)
    _GAP_META[variant] = (pattern, bounded, frozenset("_g%d" % number for number in plural), frozenset("_g%d" % number for number in literal))
    origins = _LOOSE_ORIGIN.setdefault(variant, [])
    if pattern not in origins:
        origins.append(pattern)
    return variant


def _gap_chain():
    """`_CHAIN` 에서 틈으로 풀 수 있는 규칙의 `(풀린 패턴, 바꿀 글, 사전 확인)` — 처음 쓸 때 한 번 만든다. 사전 확인은 원래 규칙의 것에서 앞뒤 공백을 뺀 낱말이다(`password ` → `password` — 공백 자리를 숨은 글자가 대신한 글에는 공백이 없다)."""
    global _GAP_CHAIN
    chain = _GAP_CHAIN
    if chain is None:
        items = []
        for pattern, replacement, need in _CHAIN:
            variant = _gap_variant(pattern)
            if variant is not None:
                items.append((variant, replacement, tuple(tuple(dict.fromkeys(word.strip(" \t") for word in group)) for group in need)))
        chain = _GAP_CHAIN = tuple(items)
    return chain


def _gap_shapes():
    """`_SHAPE_PATTERNS` 에서 틈으로 풀 수 있는 패턴의 `(풀린 패턴, 사전 확인)`(`has_key_shape` 의 공백 자리 눈) — 처음 쓸 때 한 번 만든다."""
    global _GAP_SHAPES
    shapes = _GAP_SHAPES
    if shapes is None:
        needs = {pattern: need for pattern, _replacement, need in _CHAIN}
        seen, items = set(), []
        for pattern in _SHAPE_PATTERNS:
            variant = _gap_variant(pattern)
            if variant is not None and variant not in seen:
                seen.add(variant)
                need = needs.get(pattern, _NO_NEED)
                items.append((variant, tuple(tuple(dict.fromkeys(word.strip(" \t") for word in group)) for group in need)))
        shapes = _GAP_SHAPES = tuple(items)
    return shapes


def _ascii_alnum(char):
    return char.isascii() and char.isalnum()


def _gap_accepts(found, clean, cutset):
    """틈으로 푼 패턴의 일치를 받을까 — 틈이 빈 채 일치한 자리마다 지운 자리(`cutset`)여야 하고, 공백 한 칸을 요구하는 틈에 진짜 공백이 둘 이상 잡혔다면 그 사이(공백과 공백 사이)에서 숨은 글자가 지워졌어야 한다.
    그런 틈이 하나는 있어야 한다(없으면 원래 패턴이 그대로 일치하는 것이라 지운 글 눈의 몫이다).
    낱말 끝 `s` 선택이 앞에 붙은 틈은 그 `s` 를 값의 첫 글자로 읽은 모양도 받는다(`password` + 숨은 글자 + `short…` 를 `passwords` + 틈 + `hort…` 로 먼저 읽는 일 — 정규식은 첫 읽기만 낸다).
    앞 경계가 있던 패턴은 일치의 시작 바로 앞이 ASCII 영숫자가 아니거나 시작 자리에서 숨은 글자가 지워졌을 때만 받는다(숨은 글자가 경계 노릇을 한다 — `낱말` + 숨은 글자 + `Bearer` + 숨은 글자 + 값)."""
    _original, bounded, plural, literal = _GAP_META[found.re]
    special = 0
    for name in found.re.groupindex:
        shown = found.group(name) if name.startswith("_g") else None
        if shown is None:
            continue
        at = found.start(name)
        if shown == "":
            if at not in cutset and not (name in plural and at - 1 in cutset and clean[at - 1] in "sS"):
                return False
            special += 1
        elif len(shown) > 1 and name in literal:                                                       # 공백 한 칸을 요구하는 틈에 공백이 둘 이상 — 그 사이에서 숨은 글자가 지워진 것만(진짜 공백 둘은 예전과 같다)
            if not any(inner in cutset for inner in range(at + 1, at + len(shown))):
                return False
            special += 1
    if not special:
        return False
    if bounded:
        start = found.start()
        return start == 0 or start in cutset or not _ascii_alnum(clean[start - 1])
    return True


def _gap_matches(variant, clean, cutset, touching):
    """틈으로 푼 패턴의 받을 일치를 차례로 낸다(후보를 건너뛰는 방법·예산·창은 이음 눈과 같다 — `_loose_matches`). 예산을 넘어 끝까지 볼 수 없으면 None 을 하나 낸다."""
    yield from _loose_matches(variant, clean, touching, accept=lambda found: _gap_accepts(found, clean, cutset))


def _gap_expand(found, replacement):
    """바꿀 글 — 원래 규칙의 바꿀 글을 풀고, 낱말을 남기는 규칙(`Bearer` + 표지)은 낱말과 표지 사이에 공백 한 칸을 둔다(틈이 비어 있었으므로 — 진짜 공백으로 이은 글을 가린 모양과 같다)."""
    text = found.expand(replacement)
    if replacement.startswith(_BS + "1"):
        head = found.group(1)
        if head and not head[-1:].isspace():
            text = head + " " + text[len(head):]
    return text


def _gap_spans(clean, mapping, whole):
    """공백 자리 눈이 찾은 `(시작, 끝, 바꿀 글)` 목록 — 자리는 원문 자리다(`mapping` 은 지운 글자의 위치표). 후보가 병적으로 많아 끝까지 볼 수 없으면 글 전체(`whole` 글자)를 표지 하나로 가리는 구간을 더한다(막는 쪽)."""
    chain = _gap_chain()
    cutset = frozenset(mapping)
    touching = _touching(mapping)
    low = _lowered(clean) if _USE_PREFILTERS else None
    spans = []
    for variant, replacement, need in chain:
        if low is not None and not _applies(clean, low, need):
            continue
        for found in _gap_matches(variant, clean, cutset, touching):
            if found is None:
                spans.append((0, whole, _CAPPED))
                break
            start, end = found.span()
            spans.append((_raw_index(start, mapping), _raw_index(end - 1, mapping) + 1, _gap_expand(found, replacement)))
    return spans


_SPACE_LIKE = frozenset(map(chr, (0xA0, 0x1680, 0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x2007, 0x2008, 0x2009, 0x200A, 0x202F, 0x205F, 0x3000)))     # 범주 Zs 의 공백 모양 글자(ASCII 공백 제외) — 숨은 글자가 아니다. 시험이 모든 코드 포인트에서 견준다


_SPACE_LIKE_RE = re.compile("[" + "".join(sorted(_SPACE_LIKE)) + "]")


_SPACE_LIKE_TABLE = {ord(char): " " for char in _SPACE_LIKE}


def _spaced_at(clean, cuts):
    """`clean` 의 `cuts`(지운 자리 — 글자 `at` 바로 앞, 작은 것부터) 가운데 앞뒤가 모두 공백 아닌 글자인 자리마다 공백 한 칸을 끼운 글 — 끼울 곳이 없으면 `clean` 그대로(같은 글 객체)."""
    pieces, last, size = [], 0, len(clean)
    for at in cuts:
        if 0 < at < size and not clean[at - 1].isspace() and not clean[at].isspace():
            pieces.append(clean[last:at])
            pieces.append(" ")
            last = at
    if not pieces:
        return clean
    pieces.append(clean[last:])
    return "".join(pieces)


def hidden_as_space(text, clean=None):
    """숨은 글자(`_strip_invisible` 이 지우는 글자)가 이어진 덩어리와 공백 모양 글자(`_SPACE_LIKE` — 범주 Zs)를 공백 한 칸으로 읽은 글 — 덩어리 바로 앞이나 뒤가 이미 공백이거나 글의 맨 앞·맨 끝이면 덩어리를 그냥 지운다(공백이 둘이 되지 않게).
    올리기 직전 관문(`publish/pages.py` 의 `secret_labels`)이 글자 그대로의 공백을 요구하는 정본 패턴·저장 검사 규칙에 이 글을 한 번 더 건다(SECSEP3, 결정 D-822). 공백 모양 글자도 읽는 까닭: 저장 검사는 NFKC 로 NBSP 같은 글자를 공백으로 접지만
    U+1680 은 접히지 않아 개인 키 머리말의 공백 자리를 그 글자가 대신하면 관문이 통과시켰다. 읽을 것이 없으면 같은 글 객체. `clean` 은 `_strip_invisible(text)` 를 이미 구했을 때 넘긴다(이 글의 지운 글이 아니면 엉뚱한 글자를 숨은 글자로 읽는다 — 안에서만 부른다).
    **낱말 속 숨은 글자도 공백이 된다**: 이 글은 '모든 덩어리 = 공백' 이라 `PRI` + 숨은 글자 + `VATE` 가 `PRI VATE` 가 된다. 낱말 속과 공백 자리를 가르는 눈은 엔진의 틈 눈과 `anchored_space_read` 다.
    덩어리는 글자 모음 정규식이 아니라 위치표(`_hidden_cuts`)로 찾는다 — 서로 다른 숨은 글자가 아주 많은 글에서 글자 모음이 커져 제곱으로 느려지던 것을 없앴다(독립 검증 S 권고-3, 결과는 같다)."""
    clean = _strip_invisible(text) if clean is None else clean
    like = not text.isascii() and _SPACE_LIKE_RE.search(text) is not None
    if len(clean) == len(text) and not like:
        return text
    cuts = dict.fromkeys(_hidden_cuts(text, clean)) if len(clean) != len(text) else ()                # 지운 자리(덩어리마다 하나, 작은 것부터)
    if like:
        clean = clean.translate(_SPACE_LIKE_TABLE)                                                    # 같은 길이 — 위치표는 번역 전의 글로 구했고 지운 자리는 그대로다
    return _spaced_at(clean, cuts)


# ---- 다섯 번째 읽기: 열쇠 낱말 곁 공백 읽기(SECSEP3 독립 검증 S 필수-1·필수-2, 결정 D-822) --------------------------------------------------------------
# 올리기 직전 관문의 앞 읽기 셋(전부 지움·전부 공백·원문)은 낱말 속 숨은 글자와 공백 자리 숨은 글자를 따로 읽지 못한다: 둘이 함께 있고 모양이 저장 검사(`scan.py`)만 아는 문법(소문자·첫 글자 대문자·숫자 낱말·`KEY -----`·탭·전각)이면
# 지운 글에서는 공백 자리가 붙어 버리고 공백으로 읽은 글에서는 낱말이 쪼개져 둘 다 못 본다. 엔진의 틈 눈은 엔진 문법(대문자 ASCII 개인 키 머리말·`Bearer`)에만 건다. 저장 검사 패턴을 틈 눈으로 푸는 대신 — 저장 검사의 정규식은 반복 묶음·선택 낱말이
# 있어 기계적으로 풀기 어렵고 `scan.py` 는 이 갈래가 바꾸지 않는다 — **글자 그대로의 공백을 요구하는 낱말이 정해져 있다는 점을 쓴다**: 개인 키 머리말의 `BEGIN` 뒤·`PRIVATE` 앞·`KEY` 앞·`BLOCK` 앞과 `Bearer` 앞뒤. 그 낱말 곁에서 숨은 글자가
# 지워진 자리(지운 자리)만 공백 한 칸으로 읽고 낱말 한가운데·그 밖의 자리는 그냥 지운다. 낱말은 저장 검사와 같은 글자 모양 맞추기(전각 → ASCII)를 한 글에서 찾고(대소문자 무시), 읽은 글은 공백 모양 글자(Zs)도 공백으로 바꾼 글이다.
# 이 글을 정본 패턴·저장 검사에 한 번 더 걸면 저장 검사 문법의 모든 변형(소문자·숫자 낱말·`KEY -----`·탭·NBSP·전각)이 진짜 공백으로 이은 글과 같은 판정이 된다 — 문법을 베끼지 않고 그 패턴을 그대로 쓰므로 어긋날 수 없다.
_ANCHORS = re.compile(r"(?i)(?P<bearer>bearer)|(?P<begin>begin)|(?P<private>private)|(?P<key>key)|(?P<block>block)")
_ANCHOR_SIDES = {"bearer": (True, True), "begin": (False, True), "private": (True, False), "key": (True, False), "block": (True, False)}       # (낱말 앞, 낱말 뒤) 가운데 공백이 필요한 쪽 — `-----BEGIN` 은 붙어 있어야 하므로 앞은 아니다


def anchored_space_read(text, clean=None):
    """숨은 글자가 열쇠 낱말(`Bearer`·`BEGIN`·`PRIVATE`·`KEY`·`BLOCK`, 대소문자 무시·전각도 같은 낱말)의 공백이 필요한 쪽 곁에 있으면 그 자리를 공백 한 칸으로, 그 밖의 숨은 글자는 지우고, 공백 모양 글자(Zs)는 공백으로 바꾼 글
    (`secret_labels` 의 넷째 눈 — 저장 검사 전용 문법에서 낱말 속 숨은 글자와 공백 자리 숨은 글자가 함께 있는 모양을 읽는다). 앞뒤가 이미 공백이면 더하지 않는다. 숨은 글자가 없는 글은 같은 글 객체(공백 모양 글자만 있는 글은 `hidden_as_space` 가 읽는다).
    `clean` 은 `_strip_invisible(text)` 를 이미 구했을 때 넘긴다."""
    clean = _strip_invisible(text) if clean is None else clean
    if len(clean) == len(text):
        return text
    from . import scan                                                                              # 늦게 — 저장 검사의 글자 모양 맞추기(`_fold`, 글자 하나를 글자 하나로만 바꾼다)를 그대로 쓴다
    cuts = set(_hidden_cuts(text, clean))
    wanted = set()
    for found in _ANCHORS.finditer(scan._fold(clean)):
        start_side, end_side = _ANCHOR_SIDES[found.lastgroup]
        if start_side and found.start() in cuts:
            wanted.add(found.start())
        if end_side and found.end() in cuts:
            wanted.add(found.end())
    if not clean.isascii():
        clean = clean.translate(_SPACE_LIKE_TABLE)
    return _spaced_at(clean, sorted(wanted))


def _chain_spans(view, mapping, chain, touching=None, whole=0):
    """사슬 규칙마다 `view` 에서 찾은 `(시작, 끝, 바꿀 글)` 목록 — 바꿀 글은 `sub` 가 넣을 글이다(묶음 참조를 푼다). `mapping` 이 있으면 `view` 가 숨은 글자를 지운 글이라는 뜻이고 자리를 원문 자리로 되돌린다.
    `touching` 이 있으면 경계 없는 패턴을 `_loose_matches` 로 훑어 닿는 것만 받는다 — 후보가 병적으로 많아 끝까지 볼 수 없다는 신호(None)가 오면 글 전체(`whole` 글자)를 표지 하나로 가리는 구간을 더한다(막는 쪽).
    사전 확인(`_applies`)은 `_mask_once` 와 같은 방식으로 쓴다."""
    low = _lowered(view) if _USE_PREFILTERS else None
    spans = []
    for pattern, replacement, need in chain:
        if low is not None and not _applies(view, low, need):
            continue
        found_iter = pattern.finditer(view) if touching is None else _loose_matches(pattern, view, touching)
        for found in found_iter:
            if found is None:                                                                                # 후보가 병적으로 많아 끝까지 볼 수 없다 — 글 전체를 가린다
                spans.append((0, whole, _CAPPED))
                break
            start, end = found.span()
            if mapping is not None:
                start, end = _raw_index(start, mapping), _raw_index(end - 1, mapping) + 1
            spans.append((start, end, found.expand(replacement)))
    return spans


def _union_replace(text, found, known):
    """원문 자리 구간의 합집합을 한 덩어리씩 표지 하나로 바꾼 글. `found`: 원문 눈·이음 눈이 찾은 `(시작, 끝, 바꿀 글)`, `known`: 지운 글 눈(옛 사슬)이 찾은 같은 꼴 — 둘 다 원문 자리다.
    서로 겹치는 구간은 한 덩어리로 묶는다(맞닿기만 하는 것은 따로). 덩어리마다: 새로 찾은 것이 없으면 그대로 두고(옛 사슬이 가린다), 지운 글 눈의 구간 하나가 덩어리 전체를 덮어도 그대로 둔다(옛 사슬이 그 구간을 그대로 가린다 — 출력이 달라지지 않는다).
    그 밖에는 덩어리 전체(합집합)를 새로 찾은 것 가운데 가장 먼저 시작하는(같으면 더 긴) 것의 바꿀 글 하나로 바꾼다 — 앞 조각만 가려 뒷조각이 남거나 표지가 둘 겹치지 않는다. 바꾼 것이 없으면 같은 글 객체를 돌려준다."""
    items = [(start, end, 0, replacement) for start, end, replacement in found] + [(start, end, 1, replacement) for start, end, replacement in known]
    items.sort(key=lambda item: (item[0], -item[1], item[2]))
    groups = []
    for item in items:
        if groups and item[0] < groups[-1][1]:
            groups[-1][1] = max(groups[-1][1], item[1])
            groups[-1][2].append(item)
        else:
            groups.append([item[0], item[1], [item]])
    pieces, last = [], 0
    for start, end, members in groups:
        fresh = [member for member in members if member[2] == 0]
        if not fresh or any(member[2] == 1 and member[0] <= start and member[1] >= end for member in members):
            continue
        pieces.append(text[last:start])
        pieces.append(fresh[0][3])
        last = end
    if not pieces:
        return text
    pieces.append(text[last:])
    return "".join(pieces)


def _premask_hidden(text, clean):
    """숨은 글자가 든 글에서 원문 눈·이음 눈이 더 찾은 곳을 지운 글 눈과의 합집합으로 먼저 가린 글(숨은 글자는 가린 자리 밖에 그대로 남는다 — 옛 사슬이 이어서 지운다). 더 찾은 것이 없으면 같은 글 객체."""
    mapping = _hidden_cuts(text, clean)
    near = _near_hidden(mapping)
    found = [item for item in _chain_spans(_spaced(text, clean), None, _raw_chain()) if near(item[0], item[1])]      # 원문 눈(공백으로 읽히는 구분 글자는 공백 한 칸으로 — 같은 길이라 자리가 그대로다). 숨은 글자에 닿지 않는 일치는 지운 글 눈과 같으니 뺀다
    found += _chain_spans(clean, mapping, _relaxed_chain(), _touching(mapping), len(text))           # 이음 눈
    found += _gap_spans(clean, mapping, len(text))                                                    # 공백 자리 눈(SECSEP3, 결정 D-822): 공백 자리를 숨은 글자가 대신한 개인 키 머리말·`Bearer`·`Basic`·이름 + 값
    if any(item[2] == _CAPPED for item in found):                                                       # 이음 눈이 끝까지 볼 수 없는 글 — 글 전체를 표지 하나로 가린다(아래 거름은 지운 글 눈이 같은 자리에서 더 짧게 끝낸 것을 버리는데 이 표지도 버려 글이 키·`Bearer 값`·`password: 값` 으로 시작하면 표지가 꺼졌다 — 검증자 Q 의 권고 1)
        return _CAPPED
    if not found:
        return text
    known = _chain_spans(clean, mapping, _CHAIN)                                                      # 지운 글 눈은 겹침을 가르려고 쓴다
    shortest = {}
    for start, end, _replacement in known:
        shortest[start] = min(end, shortest.get(start, end))
    found = [item for item in found if shortest.get(item[0], item[1]) >= item[1]]                    # 지운 글 눈이 같은 자리에서 더 짧게 끝낸 곳을 원문 눈이 더 길게 읽은 것은 새로 찾은 것이 아니다 — 개인 키 꼬리 낱말을 숨은 글자가 쪼개면 원문 눈은 꼬리를 못 읽어 글 끝까지 가리는데, 예전(지운 글)처럼 꼬리에서 닫는다
    return _union_replace(text, found, known) if found else text


def _mask_once(text, _depth=0):
    clean = _strip_invisible(text)
    if len(clean) != len(text):                                                                        # 숨은 글자가 있다 — 원문 눈·이음 눈이 더 찾은 곳을 먼저 한 번에 가린다(없으면 아래가 예전 그대로다)
        covered = _premask_hidden(text, clean)
        if covered is not text:
            clean = _strip_invisible(covered)
    text = clean
    low = _lowered(text) if _USE_PREFILTERS else None
    for pattern, replacement, need in _CHAIN:
        if low is not None and not _applies(text, low, need):
            continue
        changed = pattern.sub(replacement, text)
        if changed is not text:                                                                              # 바뀐 것이 없으면 `sub` 는 같은 글 객체를 돌려준다
            text = changed
            low = _lowered(text) if low is not None else None
    return _hidden_forms(text, _depth)


def safe_detail(value, limit=MAX_LOG_CHARS):
    """로그에 쓸 한 줄 글 — 가리고, 줄바꿈·연속 공백을 한 칸으로 줄이고, limit 글자를 넘으면 자르고 '…' 를 붙인다."""
    text = " ".join(mask(value).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
