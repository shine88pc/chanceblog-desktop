"""'고정 레퍼런스 글감 링크'(결정 D-1191)의 실제 공급자 — 서비스(`service/reference_links.py`)를 화면이 아는 모양(`ui/core/reference_links.py`)으로 맞추는 얇은 어댑터다.
**이 앱에서 고정 레퍼런스를 더하고 고치고 지우는 유일한 어댑터**이고, 쓰는 길은 이 파일의 메서드(`add`·`update`·`delete`)가 부르는 서비스 함수뿐이다 —
화면 코드(`ui/qt`·`ui/core`)에는 파일을 쓰거나 지우는 호출이 없다(시험이 소스를 훑는다). 지우기의 확인(`confirmed=True`)을 넘기는 것은 화면이 지우기 확인을 받은 뒤에만 이 메서드를 부르기 때문이다.

**오류 문구**: 서비스 오류(`AppError`)는 고정 문장만 `ReferenceLinksRefusal` 로 바꿔 화면에 알린다 — 오류의 세부·경로·별칭·주소는 화면에 나가지 않는다. `AppError` 를 잡으면
`error.__traceback__ = None` 으로 호출 흔적(글·경로를 쥔 지역 변수)을 끊고 `except` 밖에서 새로 낸다(앞 오류가 따라붙지 않게). 별칭·주소는 이 어댑터의 지역 변수로만 있다가 서비스로 넘어가면 버려진다. 이 모듈은 PySide6 를 모른다.
"""
from __future__ import annotations

from ..errors import AppError
from ..service import reference_links as service
from ..service.context import make_context
from .core.reference_links import ReferenceLinksProvider, ReferenceLinksRefusal, SavedLink
from .core.text import T


SERVICE_CODES = frozenset({"CONTENT_INVALID", "CONTENT_NOT_FOUND", "CONFIRMATION_REQUIRED", "FILE_WRITE_FAILED", "DISK_FULL"})      # 서비스(`service/reference_links.py`)가 내는 오류 — 문장이 고정이라 그대로 알린다
FOLDER_CODES = frozenset({"DATA_DIR_UNSAFE", "FILE_PATH_TOO_LONG"})                                                                 # 데이터 폴더를 정하지 못하는 오류 — 문구에 폴더 경로가 들어 있어 고정 안내문으로 바꾼다


def _saved(link):
    return SavedLink(link.link_id, link.alias, link.url)


def _reason_of(error):
    """이 서비스가 낸 `CONTENT_INVALID` 의 이유 문장(서비스가 쓴 고정 해요체 — 별칭·주소·경로·번호가 없다). 항목 글이 `고정 레퍼런스 — ` 로 시작할 때만 쓰고 그 밖의 오류 세부는 쓰지 않는다. 없으면 빈 글."""
    item = str(error.slots.get("항목", "")) if error.code == "CONTENT_INVALID" else ""
    prefix = f"{service.SUBJECT} — "
    return item[len(prefix):] if item.startswith(prefix) else ""


def sentence_of(error, write_failure=""):
    """서비스 오류 → 화면에 나가는 고정 문장. 서비스가 낸 고정 문장의 오류만 그대로이고, 폴더를 못 정한 오류와 그 밖의 오류는 경로·세부 없는 고정 안내문이다.
    이 서비스가 직접 거절한 것(별칭·주소 모양·한도·겹침·깨진 파일)은 앱 공통의 딱딱한 문장 대신 이유 문장 하나를 해요체 그대로 쓴다."""
    if write_failure and error.code == "FILE_WRITE_FAILED":                     # 지우기가 실패한 것을 '저장하지 못했습니다' 로 말하지 않도록 일에 맞는 고정 문장을 쓴다
        return write_failure
    if error.code in SERVICE_CODES:
        reason = _reason_of(error)
        return f"{reason}." if reason else error.rendered().message
    return T["reflink_fail_folder"] if error.code in FOLDER_CODES else T["reflink_fail_other"]


class ServiceReferenceLinksProvider(ReferenceLinksProvider):
    """서비스를 화면이 아는 모양으로 맞춘다. 거절은 고정 문장(`ReferenceLinksRefusal`)뿐이다."""
    sample = False

    def __init__(self, data_dir=None, *, context_factory=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context      # 데이터 폴더는 홈과 같은 `--data-dir` 이다 — 만드는 것은 일할 때다(읽기만 하는 길은 파일을 만들지 않는다)

    def _run(self, work):
        """서비스 일 하나 — 서비스 오류를 고정 문장의 `ReferenceLinksRefusal` 로 바꾼다. 거절은 `except` 밖에서 낸다(앞 오류가 `__context__` 로 따라붙어 호출 흔적이 남지 않게)."""
        message, result = None, None
        try:
            result = work(self._factory(data_dir=self._data_dir))
        except AppError as error:
            message = sentence_of(error)
            error.__traceback__ = None
        if message is not None:
            raise ReferenceLinksRefusal(message)
        return result

    def list_links(self):
        listing = self._run(service.list_links)
        return tuple(_saved(link) for link in listing.links)

    def add(self, alias, url):
        try:
            return _saved(self._run(lambda ctx: service.add_link(ctx, alias=alias, url=url)))
        finally:
            alias = url = None                                                         # 어느 길로 끝나든(오류 포함) 이 틀의 글을 놓는다

    def update(self, link_id, alias, url):
        try:
            return _saved(self._run(lambda ctx: service.update_link(ctx, link_id, alias=alias, url=url)))
        finally:
            alias = url = None

    def delete(self, link_id):
        self._run(lambda ctx: service.delete_link(ctx, link_id, confirmed=True))       # 화면이 지우기 확인을 받은 뒤에만 부른다


__all__ = ["ServiceReferenceLinksProvider"]
