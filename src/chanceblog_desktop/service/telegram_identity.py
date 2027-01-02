"""텔레그램 봇 이름 확인 — 기대 봇 이름이 설정된 경우에만 `getMe` 한 번으로 봇 신원을 확인한다(목표 4 보안 감사 후속, 2027-01-03 밤샘 00:52).

감사 지적: 이 앱의 텔레그램 키 카드와 저장 경로는 아무 봇의 값이나 받고 이름을 확인하지 않았다 — 잘못 넣은 값이면 다른 방으로 오발송될 수 있다.
그래서 **기대 봇 이름이 설정된 경우에만** 다음 규칙으로 확인한다:

  · 기대 이름은 환경 변수 `CHANCEBLOG_TELEGRAM_BOT_USERNAME` 으로만 정한다(기본 없음 — 설정되지 않으면 지금까지와 똑같이 아무것도 하지 않는다).
    이름 앞의 `@` 는 있어도 없어도 같고 대소문자를 가리지 않는다(텔레그램 사용자 이름 규칙). 설정됐는데 모양이 틀리면 확인할 수 없으므로 막는다(fail closed).
  · 확인은 `getMe` 한 번이다 — 메시지는 보내지 않는다. **같은 봇 값은 지문(SHA-256)으로만 기억**해 다음부터 다시 부르지 않고, 값이 바뀌면 지문이 달라져 다시 확인한다.
  · 이름이 다르면 `TELEGRAM_NOT_CONNECTED` 로 막는다(발송·키 카드 연결 시험이 실패로 선다). 오류 문구·기억 어디에도 봇 값 원문은 없다 — 지문만 쓴다.
  · 파일·네트워크를 직접 쓰지 않는다 — `getMe` 는 넘겨받은 텔레그램 어댑터(`BotApi.get_me`)가 부른다.
"""
from __future__ import annotations

import hashlib
import re

from ..errors import AppError

_USERNAME = re.compile(r"[A-Za-z0-9_]{5,32}")          # 텔레그램 봇 사용자 이름 모양
_VERIFIED = {}                                         # (지문, 기대 이름) → 확인한 이름. 원문은 남기지 않는다


def normalize(value):
    """봇 사용자 이름 글 → 비교용 소문자. 앞의 `@` 는 떼고, 텔레그램 사용자 이름 모양이 아니면 빈 글."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if text.startswith("@"):
        text = text[1:]
    return text.casefold() if _USERNAME.fullmatch(text) else ""


def configured(raw):
    """설정된 기대 봇 이름 글 → `(설정됨, 비교용 이름)`. 비어 있으면 `(False, "")`, 설정됐는데 모양이 틀리면 `(True, "")` — 부르는 쪽이 막는다."""
    if not isinstance(raw, str) or not raw.strip():
        return False, ""
    return True, normalize(raw)


def fingerprint(value):
    """봇 값 원문 대신 기억할 지문 — 원문은 어디에도 남지 않는다."""
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


def reset_cache():
    """기억해 둔 확인 결과를 지운다(시험·키 값 변경 뒤)."""
    _VERIFIED.clear()


def _blocked(detail):
    return AppError("TELEGRAM_NOT_CONNECTED", detail=detail)


def check_me(me, expected):
    """`getMe` 응답 dict → 기대 봇 이름과 같은가. 기대 이름이 빈 글이거나 응답이 dict 가 아니거나 봇(`is_bot`)이 아니면 False."""
    if not expected or not isinstance(me, dict) or me.get("is_bot") is not True:
        return False
    return normalize(me.get("username")) == expected


def remember(value, expected, me):
    """이미 확인한 봇 값의 지문을 기억한다 — 같은 값이면 `getMe` 를 다시 부르지 않는다. 이름이 맞을 때만 기억한다."""
    if expected and check_me(me, expected):
        _VERIFIED[(fingerprint(value), expected)] = expected
        return True
    return False


def verify(bot, value, raw_expected):
    """발송 전 확인 — 기대 봇 이름이 설정된 경우에만 `getMe` 를 한 번 부른다(같은 봇 값은 지문으로 기억, 값이 바뀌면 다시 확인).
    기대 이름과 다르거나 설정 모양이 틀리면 `TELEGRAM_NOT_CONNECTED` 로 막는다 — 보내지 않는다. 오류·기억에 봇 값 원문은 없다."""
    on, expected = configured(raw_expected)
    if not on:
        return ""
    if not expected:
        raise _blocked("설정한 기대 봇 이름의 모양이 올바르지 않다")
    key = (fingerprint(value), expected)
    if key in _VERIFIED:
        return expected
    if bot is None:
        raise _blocked("봇 이름을 확인할 수단이 없다")
    me = bot.get_me()
    if not check_me(me, expected):
        raise _blocked("봇 이름이 설정한 기대 이름과 다르다")
    _VERIFIED[key] = expected
    return expected


__all__ = ["check_me", "configured", "fingerprint", "normalize", "remember", "reset_cache", "verify"]
