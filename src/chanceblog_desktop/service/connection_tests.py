"""등록된 키의 **연결 시험** 실제 함수(결정 D-1179) — 텔레그램·Gemini·네이버 API HUB.

사용자가 설정 화면에서 '연결 시험'을 누를 때만 최소 호출 한 번을 보낸다:
  · 텔레그램: Bot API `getMe` 한 번(메시지를 보내지 않는다).
  · Gemini(AI 보조): 고정 문장 하나로 `generateContent` 한 번(사용자 글·요청 내용은 보내지 않는다).
  · 네이버 API HUB: 검색어 트렌드 최소 조회 한 번. 응답 본문은 구조만 보고 즉시 버린다 —
    저장·화면 표시·AI 입력에 쓰지 않는다(약관 일반조건의 허용 범위 안).
키 값은 보관소에서 꺼낸 자리에서만 쓰고 오류·기록·반환값에 넣지 않는다. 결과는
`connections.ProviderResult`(ok·auth_failed·rate_limited·error)뿐이다.
스위치가 꺼져 있으면 접속 틀 관문(`require_net`)이 접속 전에 거절한다.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from .. import capabilities
from ..errors import AppError
from . import connections, external

GEMINI_TEST_MODEL = "gemini-3.5-flash-lite"     # 새 프로젝트도 쓸 수 있는 접속 표의 안정·무료 경량 모델(2.5 계열은 기존 사용 프로젝트만 허용돼 새 키에서 404가 될 수 있다)
GEMINI_TEST_TEXT = "연결 시험입니다. 한 글자로만 답하세요."
_PROVIDER_ERROR_NAMES = frozenset({"INVALID_ARGUMENT", "FAILED_PRECONDITION", "PERMISSION_DENIED", "UNAUTHENTICATED", "NOT_FOUND", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "INTERNAL", "DEADLINE_EXCEEDED", "ABORTED", "ALREADY_EXISTS", "OUT_OF_RANGE", "UNIMPLEMENTED", "DATA_LOSS", "UNKNOWN", "CANCELLED"})


def _values(fields):
    """보관소 값 묶음 → dict. 값은 이 모듈 밖으로 나가지 않는다."""
    if hasattr(fields, "to_dict"):
        return dict(fields.to_dict())
    return dict(fields)


def _detail(response):
    """화면에 보여도 되는 실패 상세 — HTTP 상태와 제공처 오류 이름만. 본문 문장·키는 싣지 않는다."""
    status = getattr(response, "status", None)
    if not isinstance(status, int) or isinstance(status, bool):
        return ""
    name = ""
    try:
        data = response.json()
    except Exception:
        data = None
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        raw = data["error"].get("status", "")
        if isinstance(raw, str) and raw in _PROVIDER_ERROR_NAMES:
            name = raw
    return f"HTTP {status}" + (f" · {name}" if name else "")


def _outcome(status):
    if 200 <= status <= 299:
        return "ok"
    if status in (401, 403):
        return "auth_failed"
    if status == 429:
        return "rate_limited"
    return "error"


def _telegram(fields, net):
    from ..telegram.client import BotApi
    from . import telegram_identity
    from .context import expected_telegram_bot
    capabilities.require_net("telegram", "텔레그램 연결 시험")
    client = net if net is not None else external.telegram_adapter()
    value = _values(fields).get("bot_token", "")
    try:
        me = BotApi(client, value).get_me()
    except AppError as error:
        status = str((error.slots or {}).get("상태", ""))
        # 200 인데 ok 가 아닌 답·모양 오류는 성공이 아니다 — 상태만으로 ok 로 적지 않는다
        outcome = _outcome(int(status)) if status.isdigit() and int(status) != 200 else "error"
        return connections.ProviderResult(outcome)
    # 기대 봇 이름이 설정된 경우에만 키 카드의 연결 시험이 그 봇인지 확인한다(목표 4 감사 후속 — 2027-01-03 밤샘 00:52). 이름이 다르면 성공으로 보지 않는다
    on, expected = telegram_identity.configured(expected_telegram_bot())
    if on:
        if not expected:
            return connections.ProviderResult("error", detail="설정한 기대 봇 이름의 모양이 올바르지 않다")
        if not telegram_identity.check_me(me, expected):
            return connections.ProviderResult("error", detail="봇 이름이 설정한 기대 이름과 다르다")
        telegram_identity.remember(value, expected, me)               # 확인한 봇 값은 지문으로 기억 — 곧바로 보낼 때 다시 부르지 않는다
    return connections.ProviderResult("ok")


def _gemini(fields, net):
    capabilities.require_net("ai_assist", "AI 보조 연결 시험")
    client = net if net is not None else external.ai_assist_adapter()
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": GEMINI_TEST_TEXT}]}],
                       "generationConfig": {"maxOutputTokens": 1}},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_TEST_MODEL}:generateContent"
    response = client.request("ai_assist", "POST", url, body=body, bearer=_values(fields).get("key", ""))
    return connections.ProviderResult(_outcome(response.status), headers=getattr(response, "headers", None), detail=_detail(response))


def _naver(fields, net, *, today=None):
    capabilities.require_net("naver_apihub", "네이버 API HUB 연결 시험")
    client = net if net is not None else external.naver_apihub_adapter()
    values = _values(fields)
    end = (today or date.today()) - timedelta(days=1)
    start = end - timedelta(days=30)
    body = json.dumps({"startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "month",
                       "keywordGroups": [{"groupName": "연결시험", "keywords": ["날씨"]}]},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    response = client.request("naver_apihub", "POST", "https://naverapihub.apigw.ntruss.com/search-trend/v1/search",
                              body=body, bearer=values.get("client_secret", ""), key_id=values.get("client_id", ""))
    outcome = _outcome(response.status)
    if outcome == "ok":
        # 구조만 확인하고 본문은 버린다 — 저장·표시·AI 입력 없음(D-1179)
        try:
            data = response.json()
        except AppError:
            return connections.ProviderResult("error")
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            return connections.ProviderResult("error")
    return connections.ProviderResult(outcome, headers=getattr(response, "headers", None), detail=_detail(response))


def test_connection(spec, entry, fields, *, net=None):
    """연결 시험 함수 — `connections.test_entry` 의 `tester` 자리에 꽂힌다. 모르는 용도는 호출하지 않는다."""
    if spec.key == "telegram":
        return _telegram(fields, net)
    if spec.key == "ai_assist":
        return _gemini(fields, net)
    if spec.key == "naver_apihub":
        return _naver(fields, net)
    return connections.ProviderResult("error")


__all__ = ["GEMINI_TEST_MODEL", "test_connection"]
