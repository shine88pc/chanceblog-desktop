"""고정 레퍼런스 글감 링크(결정 D-1191)의 화면 쪽 규칙 — 관리 대화상자(`ReferenceLinksBoard`)와 초안 작성 화면의 '참고 URL' 칸에
별칭으로 고른 링크의 주소를 넣고 빼는 순수 함수들. PySide6·파일·서비스를 모른다(그래서 CI 에서 시험한다).

  · **고정 레퍼런스**는 별칭과 주소 한 쌍이다 — 사용자 데이터 폴더의 보관 파일에 남고(`service/reference_links.py`), 공급자 틀(`ReferenceLinksProvider`)을
    실제 어댑터(`ui/reference_links_adapter.py`)와 가짜(`FakeReferenceLinksProvider` — `--sample`·시험)가 채운다. 모든 거절은 `ReferenceLinksRefusal`(고정 문장)이다.
  · **이번 글에만**: 초안 작성 화면의 고르기 칩은 저장된 링크의 주소를 기존 `참고 URL` 칸(글)에 줄 하나로 넣거나 뺄 뿐이다(None 을 고르면 그 칸은 손대지 않는다 — 예전 글쓰기와 같다).
    고른 상태는 따로 저장하지 않는다 — 칸의 글에 그 주소 줄이 있는지가 곧 고른 상태다. 글을 새로 만들거나 떠나면 칸과 함께 사라진다.
  · **관리 대화상자**는 목록·고치는 중인 번호·지우기 확인·거절 문장만 쥔다. 별칭·주소 글은 편집 칸에만 있고 `save` 를 부를 때 값으로만 넘어온다.
  · 이 파일은 파일·네트워크·로그·시계를 쓰지 않는다. 오류 문장은 공급자가 준 고정 문장이고, 경로·번호·별칭·주소는 어디에도 되풀이하지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlsplit

from .text import T, display_text

MAX_LINKS = 30                                    # 저장 개수 상한 — 서비스 `reference_links.MAX_LINKS` 와 같은 값(시험이 견준다)
ALIAS_MAX = 40                                    # 별칭 글자 수 상한 — 서비스와 같은 값
MAX_URL = 300                                     # 주소 글자 수 상한 — 서비스와 `참고 URL` 칸과 같은 값
MAX_URLS = 10                                     # `참고 URL` 칸의 줄 수 한도 — `content/draft_options.MAX_URLS` 와 같은 값(시험이 견준다)
COUNT_SLIVER = 30                                 # 칩 글자 최대 길이(별칭은 40자까지 — 칩에는 줄여 보인다)


class ReferenceLinksRefusal(Exception):
    """공급자가 일을 거절·실패로 돌려보낼 때 — `message` 는 고정 문장이다(경로·번호·별칭·주소는 없다). 이 예외에는 앞 오류가 따라붙지 않는다."""

    def __init__(self, message):
        super().__init__("")
        self.message = str(message)


@dataclass(frozen=True)
class SavedLink:
    """고정 레퍼런스 하나 — 번호·별칭·주소. 별칭과 주소는 `repr` 에 나오지 않는다."""
    link_id: str
    alias: str = field(repr=False)
    url: str = field(repr=False)


class ReferenceLinksProvider:
    """공급자 틀 — 실제는 `ui/reference_links_adapter.py`(서비스 `service/reference_links.py`), 시험·사진은 가짜. 모든 거절은 `ReferenceLinksRefusal`(고정 문장)이다."""
    sample = False

    def list_links(self):
        """저장한 고정 레퍼런스 → `tuple[SavedLink, ...]`."""
        raise NotImplementedError

    def add(self, alias, url):
        """별칭·주소로 하나 더하기 → `SavedLink`."""
        raise NotImplementedError

    def update(self, link_id, alias, url):
        """별칭·주소 고치기 → `SavedLink`."""
        raise NotImplementedError

    def delete(self, link_id):
        """하나 지우기(화면이 확인을 마친 뒤에만 부른다)."""
        raise NotImplementedError


FAKE_SEED = ("seedlink", "쁘띠엘의 작은세상", "https://m.blog.naver.com/yamyam0429")      # 서비스 기본 링크와 같은 값(시험이 견준다)


class FakeReferenceLinksProvider(ReferenceLinksProvider):
    """시험·사진용 — 메모리에 든 링크(`items`: {번호: [별칭, 주소]})를 다룬다. `refuse` 안에 든 일 이름은 거절하고 `calls` 에 부른 일이 남는다."""
    sample = True

    def __init__(self, items=None, refuse=()):
        self.items = {key: list(value) for key, value in (items if items is not None else {FAKE_SEED[0]: list(FAKE_SEED[1:])}).items()}
        self.refuse, self.calls, self.counter = tuple(refuse), [], 0

    def _gate(self, name):
        self.calls.append(name)
        if name in self.refuse:
            raise ReferenceLinksRefusal("가짜 공급자의 고정 거절 문장이에요")

    @staticmethod
    def _check(alias, url):
        alias, url = str(alias).strip(), str(url).strip()
        if not alias or len(alias) > ALIAS_MAX or not url or len(url) > MAX_URL or urlsplit(url).scheme.casefold() not in ("http", "https"):
            raise ReferenceLinksRefusal("가짜 공급자의 고정 거절 문장이에요")

    def list_links(self):
        self._gate("list")
        return tuple(SavedLink(key, value[0], value[1]) for key, value in self.items.items())

    def add(self, alias, url):
        self._gate("add")
        self._check(alias, url)
        if len(self.items) >= MAX_LINKS:
            raise ReferenceLinksRefusal("가짜 공급자의 고정 거절 문장이에요")
        self.counter += 1
        link_id = f"fakefl{self.counter:02d}"
        self.items[link_id] = [str(alias).strip(), str(url).strip()]
        return SavedLink(link_id, *self.items[link_id])

    def update(self, link_id, alias, url):
        self._gate("update")
        self._check(alias, url)
        if link_id not in self.items:
            raise ReferenceLinksRefusal("가짜 공급자의 고정 거절 문장이에요")
        self.items[link_id] = [str(alias).strip(), str(url).strip()]
        return SavedLink(link_id, *self.items[link_id])

    def delete(self, link_id):
        self._gate("delete")
        if link_id not in self.items:
            raise ReferenceLinksRefusal("가짜 공급자의 고정 거절 문장이에요")
        del self.items[link_id]


# ---- 참고 URL 칸(글)에 주소 줄 넣고 빼기 -------------------------------------------------------------------------------------------------------------
def url_lines(text):
    """`참고 URL` 칸의 글 → 빈 줄을 뺀 줄 목록(앞뒤 공백은 걷는다)."""
    return [line.strip() for line in str(text or "").splitlines() if line.strip()]


def same_url(left, right):
    """같은 주소인지 가리는 모양 — 방식과 사이트 이름만 대소문자를 무시하고 경로·인자는 구분한다(`참고 URL` 칸의 겹침 규칙과 같다)."""
    try:
        one, two = urlsplit(str(left).strip()), urlsplit(str(right).strip())
    except ValueError:
        return str(left).strip() == str(right).strip()
    return (one.scheme.casefold(), one.netloc.casefold(), one.path, one.query, one.fragment) == (two.scheme.casefold(), two.netloc.casefold(), two.path, two.query, two.fragment)


def has_url(text, url):
    """`참고 URL` 칸의 글에 그 주소 줄이 이미 있는가 — 고르기 칩의 선택 표시가 이것이다."""
    return any(same_url(line, url) for line in url_lines(text))


def add_url(text, url, *, limit=MAX_URLS):
    """`참고 URL` 칸의 글에 주소 줄 하나를 더한다 → `(새 글, 상태)` — 상태 `added` · `exists`(이미 있다 — 글 그대로) · `limit`(줄 수 한도 — 글 그대로)."""
    current = url_lines(text)
    if any(same_url(line, url) for line in current):
        return str(text or ""), "exists"
    if len(current) >= limit:
        return str(text or ""), "limit"
    base = str(text or "").rstrip()
    return (base + "\n" + url if base else url), "added"


def remove_url(text, url):
    """`참고 URL` 칸의 글에서 그 주소 줄만 뺀다(다른 줄의 글·순서는 그대로) → 새 글."""
    return "\n".join(line for line in url_lines(text) if not same_url(line, url))


def selected_ids(text, links):
    """지금 `참고 URL` 칸에 들어 있는 저장 링크들의 번호(넣은 순서)."""
    return tuple(link.link_id for link in links if has_url(text, link.url))


# ---- 관리 대화상자 ---------------------------------------------------------------------------------------------------------------------------------
class ReferenceLinksBoard:
    """고정 레퍼런스 관리 대화상자의 규칙 — 목록·고치는 중 번호·지우기 확인·거절 문장·뷰모델. 별칭·주소 글은 쥐지 않는다."""

    def __init__(self, provider):
        self.provider = provider
        self.links = ()
        self.loaded = False
        self.failed = False
        self.editing = None                                # 고치는 중인 링크 번호(`None` = 새 링크)
        self.deleting = None                               # 지우기 확인 중인 링크 번호
        self.message = ""                                  # 거절 문장(빨간 글)
        self.notice = ""                                   # 결과 안내(저장했어요·지웠어요)

    # ---- 읽기 ----
    def reload(self):
        """목록을 다시 읽는다 → 성공 True. 거절은 고정 문장으로 남긴다."""
        self.message = ""
        try:
            self.links = tuple(self.provider.list_links())
        except ReferenceLinksRefusal as error:
            self.links, self.failed, self.loaded = (), True, True
            self.message = error.message
            return False
        self.failed, self.loaded = False, True
        if self.editing is not None and all(link.link_id != self.editing for link in self.links):
            self.editing = None
        return True

    # ---- 상태 바꾸기 ----
    def begin(self):
        """대화상자를 열 때 — 목록을 읽고 확인·안내를 거둔다."""
        self.editing, self.deleting, self.notice, self.message = None, None, "", ""
        return self.reload()

    def start_new(self):
        """새 링크 — 고치는 중인 번호와 확인을 거둔다(편집 칸은 화면이 비운다)."""
        self.editing, self.deleting, self.message, self.notice = None, None, "", ""

    def start_edit(self, link_id):
        """링크 하나를 골라 고친다 → `SavedLink` 또는 None(없는 번호)."""
        found = next((link for link in self.links if link.link_id == link_id), None)
        if found is None:
            self.message = T["reflink_none_selected"]
            return None
        self.editing, self.deleting, self.message, self.notice = found.link_id, None, "", ""
        return found

    def save(self, alias, url):
        """편집 칸의 별칭·주소로 새로 저장하거나 고친다 → 성공 True. 거절은 고정 문장으로 남긴다."""
        self.deleting, self.message, self.notice = None, "", ""
        try:
            if self.editing is None:
                saved = self.provider.add(alias, url)
            else:
                saved = self.provider.update(self.editing, alias, url)
        except ReferenceLinksRefusal as error:
            self.message = error.message
            return False
        self.editing = saved.link_id
        self.reload()
        self.message = ""
        self.notice = T["reflink_done_saved"]
        return True

    def ask_delete(self, link_id):
        """지우기 확인을 띄운다 → 링크가 있으면 True."""
        self.deleting = link_id if any(link.link_id == link_id for link in self.links) else None
        self.message, self.notice = "", ""
        return self.deleting is not None

    def cancel_delete(self):
        self.deleting = None

    def delete_confirmed(self):
        """확인한 링크를 지운다 → 성공 True. 거절은 고정 문장으로 남긴다."""
        link_id, self.deleting = self.deleting, None
        if link_id is None:
            return False
        try:
            self.provider.delete(link_id)
        except ReferenceLinksRefusal as error:
            self.message = error.message
            return False
        if self.editing == link_id:
            self.editing = None
        self.reload()
        self.message = ""
        self.notice = T["reflink_done_deleted"]
        return True

    def close(self):
        """대화상자가 닫힐 때 — 쥔 목록과 상태를 모두 비운다. 여러 번 불러도 같다."""
        self.links, self.loaded, self.failed = (), False, False
        self.editing = self.deleting = None
        self.message = self.notice = ""

    # ---- 뷰모델 ----
    def _editing_link(self):
        return next((link for link in self.links if link.link_id == self.editing), None)

    def view(self):
        editing = self._editing_link()
        rows = []
        for link in self.links:
            alias, url = display_text(link.alias, COUNT_SLIVER), display_text(link.url, 200)
            text = T["reflink_row_editing" if link.link_id == self.editing else "reflink_row"].format(alias=alias, url=url)
            rows.append({"id": link.link_id, "label": text, "a11y": T["reflink_row_a11y"].format(alias=alias, url=url), "editing": link.link_id == self.editing,
                         "open": {"text": T["reflink_open"], "a11y": T["reflink_open_a11y"].format(alias=alias)},
                         "delete": {"text": T["reflink_delete"], "a11y": T["reflink_delete_a11y"].format(alias=alias)}})
        return {
            "title": T["reflink_title"], "intro": T["reflink_intro"], "limits": T["reflink_limits"].format(n=MAX_LINKS, alias=ALIAS_MAX, url=MAX_URL),
            "list": {"title": T["reflink_list_title"], "a11y": T["reflink_list_a11y"], "count": T["reflink_list_count"].format(n=len(self.links)) if self.loaded else "",
                     "rows": rows, "empty": T["reflink_list_empty"] if self.loaded and not self.failed and not rows else "", "failed": T["reflink_list_failed"] if self.failed else ""},
            "editor": {"heading": T["reflink_editor_edit" if editing is not None else "reflink_editor_new"],
                       "alias_label": T["reflink_alias_label"], "alias_hint": T["reflink_alias_hint"], "alias_value": editing.alias if editing is not None else "",
                       "url_label": T["reflink_url_label"], "url_hint": T["reflink_url_hint"], "url_value": editing.url if editing is not None else ""},
            "delete": {"open": self.deleting is not None, "question": T["reflink_delete_question"],
                       "yes": {"text": T["reflink_delete_yes"], "a11y": T["reflink_delete_yes_a11y"]}, "no": {"text": T["reflink_delete_no"], "a11y": T["reflink_delete_no_a11y"]}},
            "message": self.message, "notice": self.notice,
            "buttons": {"save": {"text": T["reflink_save"], "a11y": T["reflink_save_a11y"], "enabled": True},
                        "new": {"text": T["reflink_new"], "a11y": T["reflink_new_a11y"], "enabled": editing is not None},
                        "close": {"text": T["reflink_close"], "a11y": T["reflink_close_a11y"], "enabled": True}},
        }


__all__ = ["ALIAS_MAX", "FakeReferenceLinksProvider", "FAKE_SEED", "MAX_LINKS", "MAX_URL", "MAX_URLS", "ReferenceLinksBoard", "ReferenceLinksProvider", "ReferenceLinksRefusal", "SavedLink",
           "add_url", "has_url", "remove_url", "same_url", "selected_ids", "url_lines"]
