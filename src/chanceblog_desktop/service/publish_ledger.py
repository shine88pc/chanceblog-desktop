"""자동 발행 이력 원장 — `글 번호 + 채널` 조합마다 마지막 결과를 남긴다(2027-01-03 밤샘 00:52, 안건 4).

왜: 자동 발행 파이프라인을 다시 돌릴 때 이미 성공한 채널에 같은 글을 또 보내면 중복 발행이 된다.
성공한 조합을 기억해 두었다가 다음 실행에서 건너뛰고, 실패한 채널만 다시 시도한다.

  · 파일은 데이터 폴더의 `publish/publish_ledger.json` 하나다(발행 기록 폴더 안 — 백업에서 빠지는 자리와 같다).
  · 칸은 `{"schema": 1, "entries": {글 번호: {채널: 기록}}}` 이다. 기록에는 성공 여부(`status` — `published` 또는 `failed`),
    성공 시각(`published_at`)·결과 상태(`result_status`)·안전한 주소(`link`), 마지막 실패(`last_failure`: 시각·오류 코드·한 줄 안내)만 있다.
    글 본문·복사용 글·자격 증명 값은 넣지 않는다.
  · **성공 키는 `status == "published"` 인 기록뿐이다.** 실패는 `last_failure` 에 남기되 성공 키로 적지 않는다.
    한 번 성공한 조합이 나중에 강제 재시도에서 실패해도 성공 기록은 그대로 남고 `last_failure` 만 바뀐다.
  · 파일이 깨졌거나 모양이 틀리면 읽지 않고 `SETTINGS_INVALID` 로 멈춘다(그 파일은 건드리지 않는다) — 조용히 빈 원장으로 보고 다시 보내는 일이 없다.
  · 쓰기는 `context.write_json` 하나로만 한다(임시 파일에 다 쓴 뒤 이름을 바꿔 넣는다).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..errors import AppError
from .context import write_json

SCHEMA = 1
FILE_NAME = "publish_ledger.json"
STATUS_PUBLISHED = "published"          # 성공 키 — 이 기록이 있는 조합은 다시 보내지 않는다
STATUS_FAILED = "failed"
STATUSES = (STATUS_PUBLISHED, STATUS_FAILED)
MAX_DRAFT_ID = 100
MAX_RESULT_STATUS = 40
MAX_LINK = 500
MAX_ERROR_CODE = 64
MAX_MESSAGE = 300
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_CHANNEL = re.compile(r"[a-z_]{1,32}")
_RECORD_KEYS = frozenset({"status", "published_at", "result_status", "link", "last_failure"})
_FAILURE_KEYS = frozenset({"at", "error_code", "message"})


def ledger_path(ctx):
    """원장 파일 자리 — 데이터 폴더의 `publish/publish_ledger.json`(발행 기록 폴더 안, 백업에서 빠진다)."""
    return Path(ctx.workspace.journal_dir) / FILE_NAME


def _bad(detail):
    return AppError("SETTINGS_INVALID", {"파일": FILE_NAME}, detail=detail)


def _is_text(value, high, *, allow_empty=True):
    return isinstance(value, str) and len(value) <= high and (allow_empty or bool(value))


def _check_draft(draft_id):
    if not isinstance(draft_id, str) or not draft_id.strip() or len(draft_id) > MAX_DRAFT_ID or draft_id != draft_id.strip():
        raise AppError("CONTENT_INVALID", {"항목": "글 번호"})
    if any(ord(ch) < 32 for ch in draft_id):
        raise AppError("CONTENT_INVALID", {"항목": "글 번호"})
    return draft_id


def _check_channel(channel):
    if not isinstance(channel, str) or _CHANNEL.fullmatch(channel) is None:
        raise AppError("CONTENT_INVALID", {"항목": "발행 채널"})
    return channel


def _valid_record(record):
    if not isinstance(record, dict) or set(record) != _RECORD_KEYS:
        return False
    status, at, result_status, link, failure = record["status"], record["published_at"], record["result_status"], record["link"], record["last_failure"]
    if status not in STATUSES or not isinstance(at, str) or not (at == "" or _STAMP.fullmatch(at)):
        return False
    if status == STATUS_PUBLISHED and not at:
        return False
    if not _is_text(result_status, MAX_RESULT_STATUS) or not _is_text(link, MAX_LINK):
        return False
    if failure is None:
        return True
    return (isinstance(failure, dict) and set(failure) == _FAILURE_KEYS and isinstance(failure["at"], str) and _STAMP.fullmatch(failure["at"]) is not None
            and _is_text(failure["error_code"], MAX_ERROR_CODE) and _is_text(failure["message"], MAX_MESSAGE))


def _empty():
    return {"schema": SCHEMA, "entries": {}}


class PublishLedger:
    """발행 이력 원장 한 파일 — 읽기(`load`)와 기록(`record_success`·`record_failure`)·쓰기(`save`)."""

    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        """원장을 읽는다 — 없으면 빈 원장, 깨졌거나 모양이 틀리면 `SETTINGS_INVALID`(파일은 그대로 둔다)."""
        if not self.path.exists():
            return _empty()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as error:                 # 깊게 겹친 JSON 의 RecursionError 도 같은 거절이다(다른 발행 기록과 같은 처리)
            raise _bad(f"읽을 수 없다: {type(error).__name__}") from None
        if not isinstance(raw, dict) or set(raw) != {"schema", "entries"} or type(raw["schema"]) is not int or raw["schema"] != SCHEMA or not isinstance(raw["entries"], dict):
            raise _bad("칸이 올바르지 않다")
        for draft_id, channels in raw["entries"].items():
            if (not isinstance(draft_id, str) or not draft_id.strip() or len(draft_id) > MAX_DRAFT_ID or draft_id != draft_id.strip()
                    or any(ord(ch) < 32 for ch in draft_id) or not isinstance(channels, dict)):
                raise _bad("값이 올바르지 않다")
            for channel, record in channels.items():
                if not isinstance(channel, str) or _CHANNEL.fullmatch(channel) is None or not _valid_record(record):
                    raise _bad("값이 올바르지 않다")
        return raw

    def published(self, data, draft_id, channel):
        """그 글·그 채널의 **성공** 기록 — 없거나 실패만 있으면 None."""
        record = data["entries"].get(draft_id, {}).get(channel)
        return record if record is not None and record.get("status") == STATUS_PUBLISHED else None

    @staticmethod
    def _slot(data, draft_id, channel):
        draft_id, channel = _check_draft(draft_id), _check_channel(channel)
        channels = data["entries"].setdefault(draft_id, {})
        prior = channels.get(channel)
        return channels, channel, prior

    def record_success(self, data, draft_id, channel, result_status, link, when):
        """성공 기록 — 성공 키(`status: published`)가 된다. 앞서 쌓인 실패 이력(`last_failure`)은 지우지 않는다."""
        channels, channel, prior = self._slot(data, draft_id, channel)
        if not _STAMP.fullmatch(str(when)) or not _is_text(result_status, MAX_RESULT_STATUS) or not _is_text(link, MAX_LINK):
            raise AppError("CONTENT_INVALID", {"항목": "발행 이력"})
        channels[channel] = {"status": STATUS_PUBLISHED, "published_at": when, "result_status": result_status, "link": link,
                             "last_failure": prior.get("last_failure") if isinstance(prior, dict) else None}
        return data

    def record_failure(self, data, draft_id, channel, error_code, message, when):
        """실패 이력 — `last_failure` 에 남기되 **성공 키가 되지 않는다**. 이미 성공한 조합이면 성공 기록은 그대로 두고 실패 이력만 붙인다."""
        channels, channel, prior = self._slot(data, draft_id, channel)
        if not _STAMP.fullmatch(str(when)) or not _is_text(error_code, MAX_ERROR_CODE):
            raise AppError("CONTENT_INVALID", {"항목": "발행 이력"})
        failure = {"at": when, "error_code": error_code, "message": str(message)[:MAX_MESSAGE] if isinstance(message, str) else ""}
        if isinstance(prior, dict) and prior.get("status") == STATUS_PUBLISHED:
            record = dict(prior)
            record["last_failure"] = failure
        else:
            record = {"status": STATUS_FAILED, "published_at": "", "result_status": "", "link": "", "last_failure": failure}
        channels[channel] = record
        return data

    def save(self, data):
        """원장 파일에 쓴다 — 임시 파일에 다 쓴 뒤 이름을 바꿔 넣는다(`context.write_json`)."""
        write_json(self.path, data)
        return self.path


__all__ = ["FILE_NAME", "PublishLedger", "SCHEMA", "STATUS_FAILED", "STATUS_PUBLISHED", "STATUSES", "ledger_path"]
