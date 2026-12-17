"""블로그 관리 화면의 상태·동작·뷰모델(P4b) — 순수 파이썬(화면 도구를 모른다). Qt 화면은 `view()` 가 만든 딕셔너리를 그리기만 한다: 어떤 칸이 비었는지·무엇이 바뀌었는지·어느 단추를 켤지·어떤 문장을 보일지는 여기서 정한다.

흐름과 규칙:
  · **읽기와 쓰기를 가른다**: 화면을 열고(`start_load`) 슬롯을 고르고 칸을 고치는 것은 파일에 닿지 않는다. 파일에 쓰는 일은 `start_save`·`start_clone`·`start_clear` 셋뿐이고 사용자가 저장·복제·삭제(확인창)를 눌렀을 때만 불린다(공급자의 쓰기 메서드 — 작업 스레드에서).
  · **입력은 지워지지 않는다**: 고친 값(초안)은 슬롯마다 이 상태가 들고 있다 — 저장이 실패해도(낡은 판·잠금·읽기 전용·디스크 가득·칸 오류) 그대로이고, 슬롯을 옮겼다 돌아와도 남는다. 성공하면 그 슬롯의 초안만 비운다.
  · 칸 옆 오류는 **고친 칸이나 저장을 시도한 뒤에만** 보인다(처음 보는 빈 등록 칸이 빨갛게 시작하지 않는다). 저장 단추는 바뀐 것이 있을 때 켜지고, 칸에 문제가 있으면 서비스를 부르지 않고 문제 칸을 알린다.
  · 다른 곳이 먼저 바꿔(낡은 판) 저장이 거절되면 최신 내용을 다시 읽고(읽기만) 초안은 그대로 둔다 — 확인한 뒤 다시 저장한다. 초안은 **고친 칸만** 들고 있어 안 고친 칸은 다시 읽은 최신 값을 따른다(다른 곳이 바꾼 칸을 낡은 값으로 되돌려 쓰지 않는다).
  · 오류 문장은 쉬운 말뿐이다(파이썬 목록·내부 예외·오류 코드·경로 없음). 코드는 읽기 오류의 접힌 '진단 정보'에만 있다.
  · **등록한 블로그만 카드로 보이고 맨 끝에 '블로그 추가' 카드가 있다**(저장 형식의 다섯 슬롯은 그대로 — 사용자 눈에서만 숨는다): 카드는 `blog_form.is_listed`(등록됐거나 내용이 있거나 새로 연결하는 중)인 슬롯뿐이고,
    '블로그 추가' 는 종류(네이버·Blogger·GitHub Pages)를 고르게 한 뒤 **같은 종류의 빈 슬롯**을 속에서 쓴다(`start_adding` — 사용자에게 슬롯 이름은 보이지 않는다). 새로 연결하는 슬롯의 이름 칸에는
    종류 + 번호 이름이 미리 들어 있다(고칠 수 있다). 빈 슬롯은 이 흐름에서만 열리고, 이미 내용이 있는 슬롯은 덮어쓰지 않는다.
  · **이름은 한 칸이다**(INPUTS-1): '블로그 이름'(`display_name`) 한 칸이 별명(`alias`)도 같은 값으로 정한다 — 별명 칸은 화면에 없고 저장 형식은 그대로다. 새 블로그에는 종류 + 번호 이름을 미리 넣고(고칠 수 있다),
    **블로그 ID 또는 주소**는 종류마다 다르게 묻는다(네이버 아이디 — 주소를 붙여 넣으면 아이디만 뽑는다 · Blogger 번호(숫자) · GitHub Pages 사이트 주소). 새 블로그의 소개글은 고른 값으로 만든 한 문장을 미리 넣는다.
  · **직접 입력은 보기로 고른다**: 낱말 칸(주요 주제·카테고리·우선·제외 키워드)은 제안 칩을 켜고 끄며(`toggle_choice` — 한도와 우선·제외 겹침 금지는 그대로), 한 줄 칸 셋(채널 역할·대상 독자·문체)은 보기 하나를 고르거나
    '직접 입력' 을 눌러 적고(`choose_option`·`open_custom`), 소개글은 제안 문장을 눌러 쓴다(`apply_suggestion` — 이름은 새 블로그에 미리 들어 있다). 저장하는 값은 기존과 같은 글이다.
실제 블로그 이름·아이디는 이 코드에 없다(저장된 값을 보이기만 하고, 보일 때는 비밀 모양을 가린 뒤 줄인다).
"""
from __future__ import annotations

from . import blog_form as bf
from .blogs import BlogFailure
from .jobs import JobFailure
from .save_gate import blocked_while_restoring
from .text import T

LOAD_KEY = "blogs-load"                                      # 프로필을 읽는 작업의 이름(홈·설정 읽기와 따로 돈다)
WRITE_KEY = "blogs-write"                                    # 저장·복제·삭제 작업의 이름 — 한 번에 하나(중복 클릭은 거절)
DEFAULT_SELECTED = "naver_a"
LIST_STATES = ("loading", "normal", "error")
FAILURE_TEXT = {"conflict": "blogs_fail_conflict", "busy": "blogs_fail_busy", "invalid": "blogs_fail_invalid", "disk": "blogs_fail_disk", "io": "blogs_fail_io", "corrupt": "blogs_fail_corrupt",
                "other": "blogs_fail_other"}


class BlogsController:
    save_gate = None                                         # 복원이 도는 중이면 참을 돌려주는 함수 — `AppState` 가 이어 준다(F030: 복원 중에는 저장·복제·삭제를 시작하지 않는다)
    import_view = None                                       # (슬롯 열쇠, 번호 칸의 지금 글) → '내 블로그 가져오기' 상자의 뷰모델을 돌려주는 함수 — `AppState` 가 이어 준다(없으면 상자가 없다, INPUTS-2 B)
    import_forget = None                                     # (슬롯 열쇠) → 그 슬롯의 '고른 블로그' 표시를 거두는 함수 — `AppState` 가 이어 준다. 슬롯의 입력 상태를 지울 때(`_pop_input`: 저장이 끝났거나 되돌렸거나 낡은 자료에서 사라졌을 때) 함께 부른다 — 표시가 남으면 같은 번호로 다시 연 폼에서 '고른 블로그' 줄이 되살아난다

    def __init__(self, provider, runner):
        self.provider, self.runner = provider, runner
        self.state = "loading"
        self.data = None
        self.failure = None
        self.failed_at = None
        self.selected = DEFAULT_SELECTED                     # 폼에 열린 슬롯 — 카드로 보이는 슬롯이 하나도 없으면 None(종류 고르기가 열린다)
        self.adding = set()                                  # 새 블로그로 열어 둔 빈 슬롯들 — 저장하기 전까지 카드에 '등록 전' 으로 보인다
        self.picking = False                                 # '블로그 추가' 의 종류 고르기가 열려 있나
        self.return_to = None                                # 새 블로그 폼을 열기 전에 폼에 열려 있던 카드 — 새 블로그 '취소' 뒤에 돌아가는 자리(없거나 사라졌으면 첫 카드)
        self.seeded = {}                                     # 슬롯 → 앱이 미리 넣은 제안 별명(새 블로그 폼·복제한 블로그) — 사용자가 친 것이 아니라서 앱 닫기 확인이 세지 않는다
        self.custom_open = set()                             # (슬롯, 칸 이름) — '직접 입력'·'직접 추가' 를 눌러 입력 칸을 연 칸들
        self.custom_typed = {}                               # (슬롯, 칸 이름) → 칩이 대신 들어가기 전에 '직접 입력' 칸에 쓴 글 — '직접 입력' 을 다시 열면 되살린다(화면 상태에만 있고 파일에 쓰지 않는다)
        self.auto_intro = set()                              # 앱이 소개글을 고른 값으로 만들어 미리 넣어 둔 새 블로그 슬롯 — 사용자가 소개글을 고치면 빠진다(앱 닫기 확인이 세지 않는다)
        self.ref_notes = {}                                  # 슬롯 → 블로그 ID 또는 주소 칸 아래 알림(붙여 넣은 주소에서 아이디·번호만 뽑았어요)
        self.site_hint = ""                                   # 저장소 연결에서 만든 GitHub Pages 공개 주소 제안 — 마지막 읽기(`apply_loaded`)가 알려 준 값. 새 GitHub 블로그 폼을 열 때 한 번만 미리 채운다(그 뒤 다시 읽어도 열린 폼은 바꾸지 않는다, D-1128)
        self.seeded_ref = {}                                 # 슬롯 → 앱이 미리 넣은 주소 제안 — 사용자가 고치지 않았다면 앱 닫기 확인이 세지 않는다
        self.imported_name = {}                              # 슬롯 → '내 블로그 가져오기' 가 이름 칸에 넣은 이름(앱이 넣은 글) — 사용자가 이름 칸을 고치기 전까지만 앱이 넣은 이름이다(다른 칩을 고르면 바꿔 넣는다). 사용자가 이름 칸을 고치면 `edit` 가 이 기억을 거둔다(같은 글을 다시 쳐도) — 칸의 글만으로는 앱이 넣은 것과 사용자가 친 것을 가를 수 없다
        self.folds_open = set()                              # (슬롯, 구역) — 사용자가 펼쳐 둔 접힌 구역
        self.drafts = {}                                     # 슬롯 → {고친 칸 이름: 입력값}(고친 칸만 — 안 고친 칸은 늘 저장된 최신 값을 따른다)
        self.touched = {}                                    # 슬롯 → 사용자가 고친 칸 이름들
        self.submitted = set()                               # 저장을 시도한 슬롯(그 슬롯은 모든 칸의 오류를 보인다)
        self.service_problems = {}                           # 슬롯 → {칸 이름: 문제 이름} — 서비스가 저장을 거절하며 알려 준 칸(그 칸을 다시 고치면 지운다)
        self.notice = None                                   # (수준, 글) — 마지막 동작의 결과(저장했어요·실패 이유 …)
        self.pending = None                                  # 돌고 있는 쓰기: {"kind", "key", "target"}
        self.reload_after_conflict = False
        self.load_count = 0

    # ---- 읽기(파일·폴더를 만들지 않는다) ----
    @property
    def loading(self):
        return self.runner.running(LOAD_KEY)

    @property
    def busy(self):
        return self.runner.running(WRITE_KEY)

    def start_load(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """프로필을 작업 스레드에서 읽는다 — 이미 읽는 중이면 None. 처음이거나 오류 뒤에는 '읽는 중' 모습이 되고, 보이는 내용이 있으면 그대로 둔 채 새 값이 오면 바꾼다. 쓰는 중에는 읽지 않는다."""
        if self.busy:
            return None
        job = self.runner.start(LOAD_KEY, self.provider.load_blogs, on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.load_count += 1
        if self.data is None or self.state == "error":
            self.state = "loading"
        return job

    def apply_loaded(self, data):
        self.site_hint = self._clean_hint(getattr(data, "site_address", ""))
        stale = self._adopt(data)
        self.failure = None
        self.state = "normal"
        self._normalize_selection()
        if self.reload_after_conflict:
            self.reload_after_conflict = False
            self.notice = stale or ("warning", T["blogs_stale_reloaded"])              # 입력을 옮겼거나 버렸다면 '입력한 내용은 그대로 두었어요' 가 사실이 아니라 그 이유를 알린다
        elif stale:
            self.notice = stale
        return True

    def apply_load_failed(self, failure, when=None):
        """읽기가 실패했다 — 이전에 보이던 내용은 지우지 않는다(다시 읽으면 이어서 쓴다). 상태에는 비밀 모양을 가린 글만 남긴다."""
        from .app_state import clean_failure
        self.failure, self.failed_at = clean_failure(failure), when
        self.reload_after_conflict = False
        self.state = "error"

    def apply_unexpected(self, error, when=None):
        """화면 스레드의 슬롯에서 예상하지 못한 예외가 났다 — 받아 둔 값을 버리고 오류 상태로(쉬운 문장 + 예외 이름만 진단 정보에). 입력한 초안은 남긴다."""
        from .app_state import clean_failure
        self.data, self.pending = None, None
        self.failure, self.failed_at = clean_failure(JobFailure(T["job_failed"], code=type(error).__name__)), when
        self.state = "error"

    def apply_cancelled(self):
        self.state = "normal" if self.data is not None else "error"

    # ---- 값 ----
    def slot_map(self):
        return self.data.by_key() if self.data is not None else {}

    def base_raw(self, key):
        """저장된 값 그대로 — 복제·삭제·'비어 있나' 판단은 이 값으로 한다."""
        return self.slot_map()[key].raw()

    def form_base(self, key):
        """폼의 바탕값 — 저장된 값이고, 단 비어 있는 슬롯은 이름 칸이 빈 글이다(`blog_form.form_base`)."""
        return bf.form_base(key, self.base_raw(key))

    def values(self, key):
        """그 슬롯의 지금 입력값 — 저장된(가장 최근에 읽은) 값 위에 고친 칸만 덮어쓴다. 안 고친 칸은 다시 읽어 온 최신 값을 따른다."""
        draft = self.drafts.get(key)
        values = {**self.form_base(key), **draft} if draft else self.form_base(key)
        if draft and "display_name" in draft:
            values["alias"] = values["display_name"]                                                          # '블로그 이름' 한 칸이 별명도 같은 값으로 정한다(별명 칸은 화면에 없다)
        return values

    def dirty_names(self, key):
        return bf.dirty_names(key, self.form_base(key), self.values(key)) if self.data is not None and key in self.slot_map() else ()

    # ---- 카드로 보이는 슬롯 · 새 블로그 연결 ----
    def listed_keys(self):
        """카드로 보이는 슬롯들(슬롯 순서) — 등록됐거나 내용이 있거나 새로 연결하는 중인 것(`blog_form.is_listed`)."""
        if self.data is None:
            return ()
        by_key = self.slot_map()
        return tuple(key for key in bf.DISPLAY_ORDER if key in by_key and bf.is_listed(key, by_key[key].raw(), key in self.adding))      # 종류별 채움 순서(저장 슬롯 순서가 아니다)

    def _normalize_selection(self, prefer=None):
        """폼에 열린 슬롯이 카드로 보이는 슬롯이 아니면 `prefer`(새 블로그 폼을 열기 전의 카드 — 아직 카드면)로, 아니면 첫 카드로 옮기고(없으면 None — 종류 고르기가 열린다)."""
        keys = self.listed_keys()
        if self.selected not in keys:
            self.selected = prefer if prefer in keys else (keys[0] if keys else None)

    def picker_shown(self):
        """종류 고르기가 보이나 — 사용자가 '블로그 추가' 로 열었거나, 폼에 열린 카드가 없어(카드가 하나도 없는 처음) 처음부터 열려 있다."""
        return self.data is not None and self.state == "normal" and (self.picking or self.selected not in self.listed_keys())

    def has_unsaved(self):
        """저장하지 않은 입력이 있나 — 고쳐서 저장 전인 카드가 있거나, 새 블로그 폼에 미리 넣은 제안 별명 말고 입력한 것이 있다. 쓰는 중이면 없다(앱을 닫아도 쓰기를 마칠 때까지 기다린다)."""
        if self.data is None or self.state != "normal" or self.busy:
            return False
        for key in self.listed_keys():
            if self._typed_names(key):
                return True
        return False

    def _typed_names(self, key):
        """사용자가 고친 칸들 — 앱이 미리 넣은 것(제안 이름·고른 값으로 만든 소개글)을 그대로 두었다면 뺀다. 앱 닫기·첫 화면 확인이 사용자가 치지 않은 것을 세지 않게."""
        names = set(self.dirty_names(key))
        if key in self.seeded and bf.clean_line(self.values(key).get("display_name")) == self.seeded[key]:
            names -= {"display_name", "alias"}
        if key in self.auto_intro and "intro" not in self.touched.get(key, set()):
            names.discard("intro")
        if key in self.seeded_ref and bf.normalize(bf.SPEC["blog_ref"], self.values(key).get("blog_ref")) == self.seeded_ref[key]:
            names.discard("blog_ref")                                                                         # 앱이 미리 채운 주소를 그대로 두었다면 사용자가 친 입력이 아니다
        names |= {name for (slot, name), text in self.custom_typed.items() if slot == key and bf.clean_line(text)}      # 칩이 대신해 칸에는 안 보여도 '직접 입력' 으로 되살릴 수 있게 기억해 둔 글도 사용자가 친 입력이다(닫을 때 말없이 사라지지 않게)
        return names

    def close_dialog(self):
        """앱 닫기 확인창의 글(없으면 None) — 저장하지 않은 입력이 있을 때만이다. 처음 포커스는 취소(삭제 확인창과 같은 원칙)."""
        if not self.has_unsaved():
            return None
        return {"title": T["blogs_close_title"], "body": T["blogs_close_body"], "ok": T["blogs_close_ok"], "cancel": T["blogs_close_cancel"], "blogs": True}      # `blogs` 표시 — 셸이 초안 확인(뒤에 이 확인이 이어질 수 있다)과 이 확인을 가른다

    # ---- 같은 메뉴를 다시 눌러 첫 화면으로 갈 때(NAV, D-1050) — 눈앞의 폼 하나만 본다 ----
    def surface_unsaved(self):
        """지금 폼에 열려 있는 슬롯에 저장하지 않은 입력이 있나 — 첫 화면으로 가며 폼을 닫을 때의 질문이다. 종류 고르기가 열려 있으면(폼이 눈에 안 보인다) 없고, 미리 넣은 제안 별명만 있는 새 블로그 폼도 없다(사용자가 친 것이 아니다).
        쓰는 중이면 없다(저장이 끝나기를 기다린다) — 쓰기 작업은 끝났는데 결과를 아직 화면 상태에 넣지 못한 틈(`pending` 이 남은 때)도 쓰는 중과 같다(검증 S F15: 그 틈에 묻고 나면 결과가 들어와도 낡은 확인창이 남았다).
        앱 닫기 질문(`has_unsaved`)은 카드 모두를 세지만 이 질문은 눈앞의 폼 하나만 센다."""
        key = self.selected
        if self.data is None or self.state != "normal" or self.busy or self.pending is not None or key is None or key not in self.listed_keys() or self.picker_shown():
            return False
        return bool(self._typed_names(key))

    def to_root(self):
        """블로그 관리의 첫 화면으로 — 눈앞의 폼 입력을 버리고(새로 연결하던 블로그면 연결을 그만둔다) 종류 고르기를 닫고 첫 카드의 폼을 연다 → 갔으면 True. 입력이 있으면 부른 쪽이 먼저 물었어야 한다.
        읽은 내용이 없거나 쓰는 중이면(결과를 아직 화면 상태에 넣지 못한 틈 포함) 아무것도 하지 않는다(False). 종류 고르기 뒤에 숨은 폼의 입력은 눈앞에 없으므로 그대로 둔다. 알림(저장했어요 …)은 지우지 않는다."""
        if self.data is None or self.state != "normal" or self.busy or self.pending is not None:
            return False
        if self.selected is not None and not self.picker_shown():
            dirty, notice = self.surface_unsaved(), self.notice
            self.revert()                                                                                     # 눈앞 폼의 입력을 버린다 — 새로 연결하던 슬롯이면 연결을 그만두고 카드도 사라진다
            if not dirty:
                self.notice = notice                                                                          # 버릴 입력이 없었다(방금 저장했다) — `저장했어요` 같은 알림은 그대로 둔다
        self.picking, self.selected = False, None
        self._normalize_selection()                                                                           # 카드로 보이는 첫 슬롯(없으면 None — 종류 고르기가 열린다)
        return True
    def _pop_input(self, key):
        """그 슬롯에 대한 입력 상태(초안·고친 칸·저장 시도·직접 입력 칸·서비스가 알린 문제·가져오기가 넣은 이름과 '고른 블로그' 표시)를 꺼내 지운다 → 꺼낸 것(옮길 때 쓴다 — '고른 블로그' 표시는 옮기지 않는다)."""
        taken = {"touched": self.touched.pop(key, None), "problems": self.service_problems.pop(key, None), "submitted": key in self.submitted, "seeded": self.seeded.pop(key, None),
                 "custom": {name for slot, name in self.custom_open if slot == key}, "typed": {name: text for (slot, name), text in self.custom_typed.items() if slot == key}, "auto_intro": key in self.auto_intro,
                 "imported": self.imported_name.pop(key, None)}
        if self.import_forget is not None:
            self.import_forget(key)                                                                           # 입력이 사라지면 '고른 블로그' 표시도 같이 거둔다(저장한 뒤 같은 번호로 다시 연 폼에 되살아나지 않게)
        self.auto_intro.discard(key)
        self.ref_notes.pop(key, None)
        self.seeded_ref.pop(key, None)
        self.folds_open = {item for item in self.folds_open if item[0] != key}
        self.drafts.pop(key, None)
        self.submitted.discard(key)
        self.custom_open = {item for item in self.custom_open if item[0] != key}
        self.custom_typed = {item: text for item, text in self.custom_typed.items() if item[0] != key}
        return taken

    def _carry_input(self, old, target, effective, taken):
        """새 블로그 폼의 입력을 `old` 슬롯에서 같은 종류의 `target` 슬롯으로 옮긴다 — 사용자가 본 값 그대로(`effective`)이고, 그 슬롯의 바탕값과 같은 칸은 초안에서 뺀다. 제안 별명을 그대로 두었다면 새 슬롯의 번호로 다시 제안한다."""
        effective = dict(effective)
        if bf.clean_line(effective.get("display_name")) == bf.suggest_alias(old):
            effective["display_name"] = bf.suggest_alias(target)
            if taken["seeded"] is not None:
                self.seeded[target] = bf.suggest_alias(target)
        effective["alias"] = effective.get("display_name", "")
        if taken["auto_intro"]:
            self.auto_intro.add(target)
        if taken["imported"] is not None:
            self.imported_name[target] = taken["imported"]                                                    # 가져오기가 넣은 이름이라는 기억도 따라간다 — 옮긴 폼에서 다른 칩을 고르면 이름을 바꿔 넣는다
        base = self.form_base(target)
        self.adding.add(target)
        self.drafts[target] = {name: effective[name] for name in bf.dirty_names(target, base, {**base, **effective})}
        if taken["touched"]:
            self.touched[target] = taken["touched"]
        if taken["problems"]:
            self.service_problems[target] = taken["problems"]
        if taken["submitted"]:
            self.submitted.add(target)
        self.custom_open |= {(target, name) for name in taken["custom"]}
        self.custom_typed.update({(target, name): text for name, text in taken["typed"].items()})
        if self.selected == old:
            self.selected = target

    def _adopt(self, data):
        """새로 읽은(또는 쓴 뒤 받은) 자료로 바꾸고, 화면이 들고 있던 입력을 그 자료에 맞게 다시 정리한다 → 알릴 말 `(수준, 글)` 또는 None.
        ① 새 블로그로 열어 둔 슬롯이 그 사이 다른 곳에서 채워졌으면(`_is_fresh` 가 아니다) 그 입력을 남의 블로그에 얹지 않는다 — 같은 종류의 다른 빈 슬롯이 있으면 입력을 그대로 옮겨 그 슬롯으로 폼을 다시 열고, 없으면 버린다(둘 다 이유를 알린다).
        ② 카드로 보이지도 않고 새 블로그로 열어 둔 것도 아닌 슬롯의 낡은 입력은 지운다 — 그 슬롯이 다른 곳에서 비워졌다면 다음 '블로그 추가' 에서 되살아나지 않게(고치던 입력을 버렸으면 알린다)."""
        before = {key: self.values(key) if self.data is not None else {**bf.form_base(key, bf.default_values(key)), **self.drafts.get(key, {})} for key in self.adding}     # 읽기 오류로 자료를 비운 뒤에도 입력은 남아 있다
        self.data = data
        moved, dropped = False, []
        for key in [slot for slot in bf.SLOTS if slot in self.adding]:
            if self._is_fresh(key):
                continue
            taken = self._pop_input(key)
            self.adding.discard(key)
            target = bf.free_slot(bf.KIND_KEY[key], self.slot_raws(), self.adding)
            if target is None:
                dropped.append(key)
            else:
                self._carry_input(key, target, before[key], taken)
                moved = True
        if self.selected in dropped:
            self.selected = None
            self._normalize_selection(self.return_to)
        listed = set(self.listed_keys())
        gone = {key for key in (*self.drafts, *self.touched, *self.service_problems, *self.submitted, *(slot for slot, _ in self.custom_open), *(slot for slot, _ in self.custom_typed)) if key not in listed}
        lost = any(self.drafts.get(key) for key in gone)
        for key in gone:
            self._pop_input(key)
        if dropped:
            return "warning", T["blogs_taken_dropped"]
        if moved:
            return "warning", T["blogs_taken_moved"]
        return ("warning", T["blogs_edit_gone"]) if lost else None

    def _is_fresh(self, key):
        """새로 연결하는 중이고 저장된 것이 아직 없는 슬롯."""
        return key in self.adding and bf.is_empty_values(key, self.base_raw(key))

    def slot_raws(self):
        return {key: slot.raw() for key, slot in self.slot_map().items()}

    def kind_free(self, kind):
        """그 종류에 새 블로그를 넣을 수 있는 빈 슬롯의 수."""
        return bf.free_count(kind, self.slot_raws(), self.adding) if self.data is not None else 0

    def open_picker(self):
        """'블로그 추가' 카드를 눌렀다 — 종류 고르기를 연다(고치던 내용은 그대로 남는다)."""
        if self.data is None or self.busy:
            return False
        self.picking, self.notice = True, None
        return True

    def close_picker(self):
        """종류 고르기를 닫고 카드로 돌아간다(카드가 하나도 없으면 닫아도 종류 고르기가 보인다)."""
        if self.busy or not self.picking:
            return False
        self.picking = False
        self._normalize_selection()
        return True

    def start_adding(self, kind):
        """종류를 골랐다 → 같은 종류의 빈 슬롯을 새 블로그로 열고 그 슬롯 열쇠를 돌려준다(없으면 None). 슬롯 이름은 사용자에게 보이지 않고, 별명은 종류 + 번호로 제안해 미리 넣는다."""
        if self.data is None or self.busy or kind not in bf.KINDS or not self.picker_shown():                  # 종류 고르기가 열려 있을 때만 — 신호가 겹쳐 두 번 와도 슬롯 둘이 잡히지 않는다
            return None
        key = bf.free_slot(kind, self.slot_raws(), self.adding)
        if key is None:
            return None
        self.return_to = self.selected if self.selected in self.listed_keys() else None                       # 새 블로그 '취소' 뒤에 돌아갈 카드
        self._pop_input(key)                                                                                  # 이 자리에 낡은 입력이 남아 있어도 되살리지 않는다
        self.adding.add(key)
        self.drafts[key] = {"display_name": bf.suggest_alias(key)}                                           # 이름은 종류 + 번호를 미리 넣는다 — 아직 못 정했어도 저장할 수 있고 고쳐도 된다
        self.seeded[key] = bf.suggest_alias(key)
        if kind == "github" and self.site_hint and "blog_ref" not in self.drafts[key]:                         # 저장소 연결에서 만든 공개 주소 제안 — 새 폼을 여는 이 한 번만, 빈 칸에만 채운다(사용자가 쓴 글은 덮어쓰지 않는다 — 새 폼에는 쓴 글이 없다). 고칠 수 있고 맞는지는 확인하지 않는다
            self.drafts[key]["blog_ref"] = self.site_hint
            self.seeded_ref[key] = self.site_hint
            self.ref_notes[key] = T["blogs_ref_prefilled"]
        self.selected, self.picking, self.notice = key, False, None
        return key

    @staticmethod
    def _clean_hint(address):
        """미리 채워도 되는 주소 제안인가 — 다듬어도 그대로이고 칸 검사와 GitHub 주소 모양(https)을 모두 지나야 한다. 아니면 빈 글(미리 채우지 않는다)."""
        spec = bf.SPEC["blog_ref"]
        typed = bf.normalize(spec, address)
        if not typed or typed != address or bf.problem_of(spec, typed) or bf.ref_kind_problem("github", typed):
            return ""
        return typed

    def is_dirty(self, key):
        return bool(self.dirty_names(key))

    def extra_tags(self, key):
        """저장된 협찬 분야 중 이름표가 없는 값(손으로 고친 파일에서 온 것) — 화면이 못 바꾸므로 저장해도 그대로 보관된다."""
        return tuple(tag for tag in self.slot_map()[key].monetization_focus if tag not in bf.TAG_ORDER)

    # ---- 선택·편집(파일에 닿지 않는다) ----
    def select(self, key):
        """카드를 눌러 그 슬롯의 폼을 연다. 카드가 없는 빈 슬롯을 열면 새 블로그를 연결하는 일이 된다(화면은 카드가 있는 슬롯만 누르게 하므로 시험·도구용 길)."""
        if key not in bf.SLOTS or self.busy:
            return False
        if self.data is not None and key in self.slot_map() and key not in self.listed_keys():
            self.adding.add(key)
        if key in self.adding and key != self.selected and self.selected in self.listed_keys():
            self.return_to = self.selected                                                                    # 입력 중인 새 블로그 카드로 옮겨 오면, 취소할 때 돌아갈 곳은 방금 있던 카드다
        self.selected, self.notice, self.picking = key, None, False
        return True

    def edit(self, name, value):
        """선택한 슬롯의 칸 하나를 고친다. 초안에는 고친 칸만 남기고, 저장된 값과 같아진 칸(다듬은 뜻이 같은 것)은 뺀다 — 모두 빠지면 그 슬롯의 초안을 비운다."""
        key = self.selected
        if self.data is None or self.busy or key is None or name not in {spec.name for spec in bf.fields_for(key)}:
            return False                                                                                      # (화면에 칸이 없는 별명도 저장 형식의 칸이라 여기서는 고칠 수 있다 — 화면은 이름 한 칸만 내보내고, 이름을 고치면 별명이 같은 값으로 따라간다)
        if name == "display_name":
            self.imported_name.pop(key, None)                                                                 # 사용자가 이름 칸을 고쳤다 — 이제 그 이름은 앱이 넣은 글이 아니다(앞 칩이 넣은 이름과 똑같은 글을 다시 쳐도 같다: 칸의 글만 봐서는 앱이 넣은 것과 사용자가 친 것을 가를 수 없어 '앱이 넣었다' 는 기억을 거둔다). 가져오기가 이름을 넣을 때는 이 호출 뒤에 그 기억을 다시 적는다
        base = self.form_base(key)
        if name == "blog_ref":                                                                                # 주소를 붙여 넣으면 그 종류의 아이디·번호만 뽑는다(네이버·Blogger) — 뽑았으면 칸 아래에 알린다
            kind = bf.KIND_KEY[key]
            value, extracted = bf.extract_ref(kind, value)
            self.ref_notes[key] = T[bf.NOTE_EXTRACTED[kind]] if extracted else ""
        draft = dict(self.drafts.get(key, {}))                # 고친 칸만 들고 있는다 — 안 고친 칸은 늘 저장된(최신) 값을 따른다(독립 검증 F1)
        draft[name] = value
        draft = {field: item for field, item in draft.items() if bf.dirty_names(key, base, {**base, field: item})}      # 저장된 값과 같아진 칸은 뺀다
        self.touched.setdefault(key, set()).add(name)
        self.service_problems.get(key, {}).pop(name, None)
        self.notice = None
        if draft:
            self.drafts[key] = draft
        else:
            self.drafts.pop(key, None)
        self._follow_intro(key, name)
        return True

    INTRO_SOURCES = ("channel_role", "main_topics", "audience", "tone", "categories")

    def _follow_intro(self, key, name):
        """새 블로그의 소개글 — 역할·독자·문체·주제를 고를 때마다 그 값으로 만든 한 문장을 미리 넣는다(사용자가 소개글을 직접 고치기 전까지만). 이미 저장한 블로그는 건드리지 않는다(제안 줄이 그대로 있다)."""
        if name not in self.INTRO_SOURCES or key not in self.adding or not self._is_fresh(key) or "intro" in self.touched.get(key, set()):
            return
        text = bf.suggest_intro(self.values(key))
        if text and bf.shown(text, bf.SPEC["intro"].limit) != text:
            text = ""                                                                                         # 키·토큰 모양이 섞인 글은 다른 칸에 옮겨 적지 않는다 — 제안 줄에 가려서 보이고 사용자가 눌러야 들어간다
        draft = dict(self.drafts.get(key, {}))
        if text:
            draft["intro"] = text
            self.auto_intro.add(key)
        else:
            draft.pop("intro", None)
            self.auto_intro.discard(key)
        if draft:
            self.drafts[key] = draft
        else:
            self.drafts.pop(key, None)

    def set_fold(self, section, opened):
        """접힌 구역을 펼치거나 접었다는 것만 기억한다(화면이 다시 그려져도 그대로 — 파일에 닿지 않는다)."""
        key = self.selected
        if key is None or section not in bf.FOLDED_SECTIONS:
            return False
        (self.folds_open.add if opened else self.folds_open.discard)((key, section))
        return True

    def toggle_choice(self, name, value):
        """여럿 고르는 칩의 값 하나를 켜고 끈다 — 협찬 가능 분야·선호 글 유형(`multi`)과 낱말 칸의 제안 칩(`words` — 주요 주제·카테고리·우선·제외 키워드). 그 칸이 아는 값만이다(목록에 없는 값은 칩으로 만들 수 없다).
        낱말 칸은 한도(`count`)를 넘겨 켤 수 없고, 우선·제외 키워드는 다른 칸에서 이미 고른 낱말을 켤 수 없다(저장 때의 겹침 오류를 칩으로는 만들지 않는다) — 켠 낱말을 끄는 것은 늘 된다."""
        spec = bf.SPEC.get(name)
        if spec is None or self.data is None or self.selected is None:
            return False
        if spec.kind == "multi":
            if value not in spec.options:
                return False
            current = set(self.values(self.selected).get(name, ()))
            current.symmetric_difference_update({value})
            return self.edit(name, tuple(current))
        if spec.kind != "words" or value not in spec.suggest:
            return False
        values = self.values(self.selected)
        other = values.get(next(field for field in bf.KEYWORD_FIELDS if field != name), "") if name in bf.KEYWORD_FIELDS else ""
        new = bf.next_words(values.get(name, ""), value, spec.count, other)                    # 새로 켜는 경우만 막는다(한도·짝 칸) — Seed 관리와 같은 규칙
        return False if new is None else self.edit(name, new)

    def choose_option(self, name, value):
        """보기가 있는 한 줄 칸(채널 역할·대상 독자·문체)에서 보기 하나를 고른다 — 이미 고른 보기를 다시 누르면 비운다. '직접 입력' 이 열려 있었다면 닫고 그 보기를 고른다.
        그 칸에 직접 쓴 글이 있었다면 보기가 대신하기 전에 따로 기억해 둔다(`custom_typed` — 화면 상태에만 있다): '직접 입력' 을 다시 열면 되살아난다(고침 라운드 1 — S 검증 F3)."""
        spec = bf.SPEC.get(name)
        if spec is None or not spec.choices or value not in spec.choices or self.data is None or self.busy or self.selected is None:
            return False
        key = self.selected
        was_custom = (key, name) in self.custom_open
        self.custom_open.discard((key, name))
        current = self.values(key).get(name)
        typed = bf.clean_line(current)
        if typed and typed not in spec.choices:
            self.custom_typed[(key, name)] = current                                                      # 보기가 직접 쓴 글을 대신하기 전에 따로 기억한다 — 보기를 다시 눌러 비워도 그대로 남는다
        same = typed == value
        return self.edit(name, "" if same and not was_custom else value)

    def open_custom(self, name):
        """'직접 입력' 을 눌렀다 — 그 보기 칸의 입력 칸을 연다(쓴 글은 그대로 두고 입력 칸만 보인다). 보기가 직접 쓴 글을 대신했던 칸(`custom_typed`)이면 칸이 비었거나 보기가 들어 있을 때
        그 글을 되살린다(다른 글이 이미 있으면 덮어쓰지 않는다)."""
        spec = bf.SPEC.get(name)
        if spec is None or not (spec.choices or (spec.kind == "words" and spec.suggest)) or self.data is None or self.busy or self.selected is None:
            return False
        self.custom_open.add((self.selected, name))
        remembered = self.custom_typed.get((self.selected, name))
        if remembered is not None and spec.choices:
            now = bf.clean_line(self.values(self.selected).get(name))
            if not now or now in spec.choices:
                del self.custom_typed[(self.selected, name)]
                self.edit(name, remembered)
        return True

    def suggestion_text(self, name, key=None):
        """그 칸의 제안 문장(없으면 빈 글) — 소개글은 지금 고른 값으로 만든 문장이다(별명 제안은 이름 칸에 미리 넣는 것으로 바뀌었다). 입력 칸에 넣는 글 그대로다(보이는 글은 따로 가려서 보인다)."""
        key = key or self.selected
        spec = bf.SPEC.get(name)
        if spec is None or not spec.assist or key is None or self.data is None or key not in self.slot_map():
            return ""
        return bf.suggest_intro(self.values(key))

    def apply_suggestion(self, name):
        """제안 문장을 입력 칸에 넣는다 — 사용자가 고쳐서 저장한다(넣는 것만으로는 저장되지 않는다)."""
        text = self.suggestion_text(name)
        return bool(text) and self.edit(name, text)

    def toggle_tag(self, tag):
        """협찬 가능 분야 하나를 켜고 끈다(이름표가 있는 여섯 가지만) — `toggle_choice` 의 협찬 분야 칸."""
        return self.toggle_choice("monetization_focus", tag)

    def apply_import_choice(self, slot, blog_id, name):
        """'내 블로그 가져오기' 에서 고른 블로그를 폼에 채운다 — 저장하지 않는다(사용자가 '저장' 을 눌러야 한다). 번호는 늘 채우고, 이름은 이름 칸이 비었거나 앱이 넣어 둔 이름(제안 이름·기본 이름·앞 칩이 넣은 이름) 그대로일 때만 채운다(사용자가 쓴 글은 덮어쓰지 않는다).
        → `None`(채우지 않았다 — 그 폼이 열려 있지 않거나 Blogger 블로그가 아니거나 번호가 규칙에 맞지 않거나 쓰는 중) · `"filled"`(번호와 이름) · `"kept"`(번호만 — 이름 칸에 사용자가 쓴 이름이 있다) · `"number"`(번호만 — 구글이 보낸 이름이 칸 규칙을 지나지 못한다: 길거나 표기·키 모양이 섞였다).
        앞 칩이 넣은 이름(`imported_name`)은 사용자가 이름 칸을 고치기 전까지 앱이 넣은 이름이라 다른 칩을 고르면 바꿔 넣는다(사용자가 이름 칸을 고치면 — 앞 칩의 이름과 똑같은 글을 다시 쳐도 — 그 기억이 거두어져 지킨다) — 새 이름이 칸 규칙을 못 지나면 앞 칩의 이름을 이 번호 옆에 남기지 않고 칸을 앞 칩을 고르기 전 모습으로 되돌린다."""
        key = self.selected
        if self.data is None or self.busy or key is None or key != slot or bf.KIND_KEY.get(key) != "blogger" or key not in self.listed_keys():
            return None
        if not isinstance(blog_id, str) or not bf.BLOGGER_NUMBER.fullmatch(blog_id):
            return None
        spec = bf.SPEC["display_name"]
        typed = bf.clean_line(name)
        usable = bool(typed) and not bf.problem_of(spec, typed) and bf.shown(typed, spec.limit) == typed
        shown_name = bf.clean_line(self.values(key).get("display_name"))
        current = bf.user_name(key, shown_name)
        ours = key in self.imported_name                                                                     # 앞 칩이 넣은 이름이 사용자가 고치지 않은 채 칸에 있다 — 사용자가 쓴 이름이 아니다(고치면 `edit` 가 이 기억을 거둔다 — 같은 글을 다시 쳐도)
        replaceable = not current or ours or (key in self.seeded and current == self.seeded[key] and "display_name" not in self.touched.get(key, set()))
        self.edit("blog_ref", blog_id)
        if not usable:
            if ours:
                self._take_back_imported_name(key)
            return "number"
        if not replaceable:
            return "kept"
        self.edit("display_name", typed)
        self.imported_name[key] = typed
        return "filled"

    def _take_back_imported_name(self, key):
        """앞 칩이 넣은 이름을 다음 칩의 이름으로 바꿀 수 없을 때 — 그 이름을 새 번호 옆에 두면 이름과 번호가 어긋난다. 이름 칸을 앞 칩을 고르기 전 모습(앱이 미리 넣은 제안 이름, 없으면 저장된 값)으로 되돌리고, 되돌린 글도 앱이 넣은 이름으로 기억한다(그다음 칩이 바꿔 넣을 수 있게)."""
        restored = self.seeded.get(key)
        if restored is None:
            restored = bf.clean_line(self.form_base(key).get("display_name"))
        self.edit("display_name", restored)
        if restored:
            self.imported_name[key] = restored
        else:
            self.imported_name.pop(key, None)

    def _import_of(self, key):
        """그 슬롯 폼에 놓일 '내 블로그 가져오기' 상자의 뷰모델 — Blogger 블로그 폼에만, 그리고 `AppState` 가 이어 준 뒤에만 있다."""
        if self.import_view is None or bf.KIND_KEY.get(key) != "blogger":
            return {"visible": False}
        ref = self.values(key).get("blog_ref")
        return self.import_view(key, ref if isinstance(ref, str) else "")

    def revert(self):
        """되돌리기 — 그 슬롯의 초안을 버린다. 새로 연결하던 슬롯이면 연결을 취소하는 일이다(카드가 사라지고 다른 카드로 옮겨 간다)."""
        key = self.selected
        if self.busy or key is None:
            return False
        fresh = self._is_fresh(key)
        self._pop_input(key)
        if fresh:
            self.adding.discard(key)
            self._normalize_selection(self.return_to)                                                         # 취소하면 새 블로그를 열기 전의 카드로 돌아간다(없거나 사라졌으면 첫 카드)
            self.return_to = None
        self.notice = None
        return True

    # ---- 쓰기(사용자가 눌렀을 때만) ----
    def problems(self, key):
        """그 슬롯의 칸 문제들 `{칸 이름: 문제 이름}` — 입력값을 다듬은 값의 검사 + 서비스가 거절하며 알려 준 칸."""
        found = self._local_problems(key)
        for name, problem in self.service_problems.get(key, {}).items():
            found.setdefault(name, problem)
        return found

    def _local_problems(self, key):
        """서비스를 부르기 전에 화면이 보는 문제들 — 서비스 생성자와 같은 판정(`check_all`) + 종류에 맞는 블로그 ID 또는 주소 규칙(서비스보다 엄격하지만 **사용자가 고친 값에만** 건다: 옛 파일의 값을 거절해 다른 칸 저장을 막지 않는다)."""
        values = self.values(key)
        found = bf.check_all(key, values, self.extra_tags(key))
        if "display_name" in found:
            found.pop("alias", None)                                                                          # 별명은 이름과 같은 값이라 같은 문제가 한 번 더 나오지 않게 한다(화면 칸은 이름 하나다)
        if "blog_ref" in self.dirty_names(key) and found.get("blog_ref") in (None, "bad_ref"):
            problem = bf.ref_kind_problem(bf.KIND_KEY[key], bf.normalize(bf.SPEC["blog_ref"], values.get("blog_ref")))
            if problem:
                found["blog_ref"] = problem
        return found

    @blocked_while_restoring
    def start_save(self, **callbacks):
        """저장 — `(상태, 내용)`: `("busy", None)` 이미 쓰는 중 · `("nothing", None)` 바뀐 것이 없음 · `("invalid", 문제들)` 칸에 문제가 있어 서비스를 부르지 않음(그 칸들을 보이게 한다) · `("started", 작업)`."""
        key = self.selected
        if self.data is None or self.busy or key is None:
            return "busy", None
        names = self.dirty_names(key)
        if not names:
            return "nothing", None
        problems = self._local_problems(key)
        if problems:
            self.submitted.add(key)
            self.notice = ("error", T["blogs_save_invalid"])
            return "invalid", problems
        typed = bf.typed_values(key, self.values(key))
        changes = {name: typed[name] for name in names}
        version = self.data.version
        provider = self.provider
        return self._start("save", key, None, lambda progress, cancelled: provider.save_blog(key, changes, version, progress, cancelled), callbacks)

    def clone_info(self, key=None):
        """복제 `(가능한가, 안 되는 이유, 복제해 넣을 슬롯)` — 저장된 값 기준이고, 저장하지 않은 변경이 있으면 먼저 저장하게 한다."""
        key = key or self.selected
        if self.data is None or key is None:
            return False, "", None
        allowed, reason, target = bf.clone_state(self.slot_raws(), key, self.adding)
        if allowed and self.is_dirty(key):
            return False, T["blogs_clone_unsaved"], target
        return allowed, reason, target

    @blocked_while_restoring
    def start_clone(self, **callbacks):
        key = self.selected
        allowed, _reason, target = self.clone_info(key)
        if self.data is None or self.busy or not allowed:
            return "busy" if self.busy else "unavailable", None
        version, provider = self.data.version, self.provider
        return self._start("clone", key, target, lambda progress, cancelled: provider.clone_blog(key, target, version, progress, cancelled), callbacks)

    def can_clear(self, key=None):
        key = key or self.selected
        return self.data is not None and key in self.slot_map() and not bf.is_empty_values(key, self.base_raw(key))

    def delete_dialog(self):
        """삭제 확인창의 글 — 무엇이 지워지는지·되돌릴 수 없다는 것·후보·초안·발행 기록은 지워지지 않는다는 것(저장된 파일은 이 일이 건드리지 않는다)."""
        slot = self.slot_map().get(self.selected)
        named = bf.user_name(slot.key, slot.display_name) if slot is not None else ""                    # 사용자가 정한 이름만 보인다 — 기본 프로필의 이름(슬롯 이름 `네이버 A`)이 저장돼 있어도 이 글에 나가지 않는다
        who = T["blogs_del_named"].format(name=bf.shown(named, 30)) if named else T["blogs_del_unnamed"]        # 이름이 없으면 `이 블로그` — `‘이름 없는 블로그’ 블로그` 처럼 '블로그' 가 두 번 읽히지 않는다
        return {"title": T["blogs_del_title"], "body": T["blogs_del_body"].format(who=who), "ok": T["blogs_del_ok"], "cancel": T["blogs_del_cancel"]}

    @blocked_while_restoring
    def start_clear(self, **callbacks):
        """삭제(슬롯 비우기) — 확인창에서 '지우기' 를 눌렀을 때만 불린다. 서비스에는 확인 표시가 진짜 `True` 로 간다."""
        key = self.selected
        if self.data is None or self.busy or not self.can_clear(key):
            return ("busy" if self.busy else "nothing"), None
        version, provider = self.data.version, self.provider
        return self._start("clear", key, None, lambda progress, cancelled: provider.clear_blog(key, version, progress, cancelled), callbacks)

    def _start(self, kind, key, target, work, callbacks):
        job = self.runner.start(WRITE_KEY, work, **callbacks)
        if job is None:
            return "busy", None
        self.pending = {"kind": kind, "key": key, "target": target}
        self.notice = None
        return "started", job

    def apply_write_ok(self, outcome):
        """쓰기가 끝났다 — 쓴 뒤의 상태를 받고 그 슬롯의 초안만 비운다."""
        work, self.pending = self.pending or {"kind": "save", "key": self.selected, "target": None}, None
        for key in (work["key"], work["target"]):
            if key is not None:
                self._pop_input(key)
                self.adding.discard(key)
        stale = self._adopt(outcome.data)                                                           # 쓴 뒤 받은 자료에 다른 곳의 바뀐 내용이 있으면 다른 입력도 그에 맞게 정리한다
        if outcome.kind == "unchanged":
            self.notice = ("info", T["blogs_unchanged"])
        elif work["kind"] == "clone":
            self.selected = work["target"]
            self.notice = ("ok", T["blogs_cloned"])
            if self._same_alias_as_source(work["key"], work["target"]):                                    # 복제하면 별명도 복사돼 두 카드의 제목이 같아진다 — 구분되는 제안 별명을 저장 전 초안으로 채워 둔다(고쳐서 저장할 수 있다)
                suggestion = bf.suggest_alias(work["target"])
                self.drafts[work["target"]] = {"display_name": suggestion}
                self.seeded[work["target"]] = suggestion
                self.notice = ("ok", f"{T['blogs_cloned']} {T['blogs_cloned_alias'].format(alias=bf.shown(suggestion, 30))}")
        else:
            self.notice = ("ok", T["blogs_cleared"] if work["kind"] == "clear" else T["blogs_saved"])
        if stale:
            self.notice = ("warning", f"{self.notice[1]} {stale[1]}")
        self.picking = False
        self._normalize_selection()                                                                 # 지운 슬롯은 더 카드가 아니다 — 다른 카드로 옮겨 가고(없으면 종류 고르기)

    def _same_alias_as_source(self, source, target):
        """복제한 뒤 두 슬롯이 같은 별명(대소문자 구분 없음)을 가졌나 — 별명이 없으면(제안 이름이 슬롯마다 다르다) 아니다."""
        slots = self.slot_map()
        alias = bf.clean_line(slots[target].alias)
        return bool(alias) and alias.casefold() == bf.clean_line(slots[source].alias).casefold()

    def apply_write_failed(self, failure):
        """쓰기가 실패했다 — 입력(초안)은 그대로다. 낡은 판이면 `True` 를 돌려줘 화면이 최신 내용을 다시 읽게 한다. 문장은 종류별로 정해진 쉬운 말뿐이다."""
        work, self.pending = self.pending or {"kind": "save", "key": self.selected, "target": None}, None
        kind = failure.kind if isinstance(failure, BlogFailure) else "other"
        problems = failure.problems if isinstance(failure, BlogFailure) else {}
        if problems:
            mapped = {}
            for name, problem in problems.items():
                mapped.setdefault("display_name" if name == "alias" else name, problem)                       # 별명 칸은 화면에 없다 — '블로그 이름' 한 칸이 같은 값을 정하므로 그 칸에 오류를 보인다
            self.service_problems[work["key"]] = mapped
            self.submitted.add(work["key"])
        self.notice = ("error", T[FAILURE_TEXT.get(kind, "blogs_fail_other")])
        if kind == "conflict":
            self.reload_after_conflict = True
        return kind == "conflict"

    def apply_write_unexpected(self, error):
        self.pending = None
        self.notice = ("error", T["blogs_fail_other"])

    # ---- 뷰모델 ----
    def _field(self, key, spec, values, dirty_names, shown):
        problem = shown.get(spec.name, "")
        raw = values.get(spec.name)
        view = {"name": spec.name, "kind": spec.kind, "label": spec.label, "required": spec.required, "required_text": T["blogs_required"] if spec.required else "", "value": raw, "hint": spec.hint(),
                "error": bf.problem_text(spec, problem, raw, kind=bf.KIND_KEY.get(key)) if problem else "", "warning": "", "options": [], "extra": "", "disabled": self.busy, "disabled_reason": "", "placeholder": "",
                "changed": spec.name in dirty_names, "custom": False, "suggestion": None, "assist": spec.assist, "readonly": spec.kind == "path"}
        if spec.kind in ("line", "ref"):
            view["placeholder"] = T.get("bf_placeholder_" + spec.name, "")
        elif spec.kind == "words":
            view["placeholder"] = T.get("bf_placeholder_" + spec.name, T["bf_placeholder_words"])
        elif spec.kind == "path":
            view["placeholder"] = T["bf_placeholder_path"]
        elif spec.name == "language":
            view["options"] = [{"value": code, "label": T["blogs_lang_" + code]} for code in ("ko", "en")]
        elif spec.name == "color_preset":
            view["options"] = [{"value": preset, "label": bf.preset_name(preset), "preset": preset} for preset in bf.PRESET_ORDER]
        elif spec.kind == "multi":
            view["options"] = bf.options_of(spec)                                              # 칸마다 다른 선택지(협찬 분야·선호 글 유형)
            extra = self.extra_tags(key) if spec.keep_extra else ()                            # 목록 밖 값 보존은 협찬 분야만(글 유형은 서비스가 목록 밖 값을 거절한다)
            view["extra"] = T["bf_extra_tags"].format(n=len(extra)) if extra else ""
        if spec.kind == "line" and spec.choices:                                               # 보기 하나를 고르거나 '직접 입력' — 보기 밖의 저장된 값은 입력 칸에 그대로 보인다
            custom, picked = bf.line_choice_state(spec, raw, (key, spec.name) in self.custom_open)
            view["options"] = [{"value": choice, "label": choice, "checked": choice == picked} for choice in spec.choices]
            view["custom"] = custom
            view["placeholder"] = T["bf_input_custom"]
        if spec.kind == "words" and spec.suggest:                                              # 제안 칩(여러 개) + 직접 추가 — 한도·우선/제외 겹침은 칩이 만들지 못한다
            words = bf.split_words(raw)
            other_raw = values.get(next(field for field in bf.KEYWORD_FIELDS if field != spec.name), "") if spec.name in bf.KEYWORD_FIELDS else ""
            view["options"], view["extra"] = bf.word_chips(spec.suggest, spec.count, raw, other_raw)       # 꺼진 칩의 이유는 툴팁·접근 설명에만 두지 않고 칸 아래 한 줄로도 보인다(꺼진 칩이 있을 때만 — 검증 Q-12)
            view["custom"] = bf.words_custom_state(spec, raw, (key, spec.name) in self.custom_open) or bool(problem)        # 직접 추가 입력 칸은 접혀 있다 — 눌렀거나 제안에 없는 낱말이 적혀 있거나 오류가 있을 때 보인다
            if spec.name == "main_topics" and bf.KIND_KEY[key] == "naver":                                           # 네이버 글 검토의 태그가 이 낱말이다 — 1개 이상 필요하다는 것을 칸 옆에서 미리 알린다
                view["required_text"] = T["bf_need_one"]
                view["hint"] = T["bf_hint_main_topics_naver"].format(limit=spec.limit, count=spec.count)
                if not words and not problem:
                    view["warning"] = T["bf_warn_topics_naver"]
        if spec.assist:                                                                        # 제안 문장(별명 — 종류 + 번호 / 소개글 — 고른 값으로 만든 문장): 이미 그 글을 쓰고 있으면 보이지 않는다
            suggestion = self.suggestion_text(spec.name, key)
            if suggestion and bf.clean_line(raw) != suggestion:
                view["suggestion"] = {"label": T["bf_suggest_label"], "text": bf.shown(suggestion, 300), "button": T["bf_suggest_use"], "a11y": T["bf_suggest_a11y"].format(label=spec.label)}
        if spec.name == "blog_ref":
            kind = bf.KIND_KEY[key]
            texts = bf.REF_TEXT[kind]
            view["label"], view["placeholder"], view["hint"] = T[texts["label"]], T[texts["placeholder"]], T[texts["help"]]      # 주소는 사용자만 안다 — 종류마다 이름표·예시·모양 도움말(예시는 가짜 아이디)
            view["extra"] = self.ref_notes.get(key, "")
            if not problem:
                typed = bf.normalize(spec, raw)
                same = typed.casefold()
                if typed and "blog_ref" not in dirty_names and texts["warn"] and bf.ref_kind_problem(kind, typed):                  # 옛 파일의 값은 거절하지 않고 알리기만 한다
                    view["warning"] = T[texts["warn"]]
                elif same and any(other != key and slot.blog_ref.casefold() == same for other, slot in self.slot_map().items()):
                    view["warning"] = T["bf_warn_same_ref"]
        return view

    def _form(self, key):
        slot = self.slot_map()[key]
        values = self.values(key)
        dirty_names = self.dirty_names(key)                                                    # 칸마다 다시 계산하지 않는다(칸 열여덟 × 값 다듬기 둘)
        computed = self.problems(key)
        reveal = key in self.submitted
        touched = self.touched.get(key, set())
        shown = {name: problem for name, problem in computed.items() if reveal or name in touched or name in self.service_problems.get(key, {})}
        dirty = bool(dirty_names)
        fresh = self._is_fresh(key)
        sections = []
        for section in bf.SECTIONS:
            fields = [self._field(key, spec, values, dirty_names, shown) for spec in bf.fields_for(key) if spec.section == section and spec.shown]
            if section == "basic" and key not in bf.GENERATION_SLOTS:                           # 후보 만들기는 네이버 블로그만 — 나머지는 꺼진 스위치와 이유(죽은 스위치가 아니라 이유가 있는 꺼짐)
                fields.append({"name": "generation_enabled", "kind": "flag", "label": T["bf_label_generation_enabled"], "required": False, "required_text": "", "value": bool(slot.generation_enabled),
                               "hint": T["bf_hint_generation_off"], "error": "", "warning": "", "options": [], "extra": "", "disabled": True, "disabled_reason": T["bf_hint_generation_off"],
                               "placeholder": "", "changed": False, "custom": False, "suggestion": None, "assist": "", "readonly": False})
            fold = section in bf.FOLDED_SECTIONS                                                  # 접어 두는 구역(고급) — 처음엔 닫혀 있고 사용자가 펼쳤거나 안의 칸에 오류가 보이면 열려 있다
            title = T["blogs_sec_" + section]
            sections.append({"key": section, "title": title, "desc": T["blogs_sec_" + section + "_desc"], "fields": fields, "fold": fold,
                             "open": (not fold) or (key, section) in self.folds_open or any(field["error"] for field in fields),
                             "fold_show": T["bf_fold_show"], "fold_hide": T["bf_fold_hide"], "fold_a11y": T["bf_fold_a11y"].format(title=title), "fold_a11y_open": T["bf_fold_a11y_open"].format(title=title)})
        clone_ok, clone_reason, clone_target = self.clone_info(key)
        can_clear = self.can_clear(key)
        busy = self.busy
        kind_name = T["blogs_kind_" + bf.KIND_KEY[key]]
        save = {"key": "save", "text": T["blogs_save"], "kind": "primary", "enabled": dirty and not busy, "reason": "" if dirty and not busy else (T["blogs_working"] if busy else T["blogs_save_nothing"])}
        if fresh:                                                                              # 새로 연결하는 블로그 — 저장과 취소뿐이다(복제할 것도 지울 것도 아직 없다). 취소는 연결을 그만두는 일이다
            actions = [save, {"key": "revert", "text": T["blogs_cancel"], "kind": "secondary", "enabled": not busy, "reason": T["blogs_working"] if busy else ""}]
        else:
            actions = [
                save,
                {"key": "revert", "text": T["blogs_revert"], "kind": "secondary", "enabled": dirty and not busy, "reason": "" if dirty and not busy else (T["blogs_working"] if busy else T["blogs_revert_nothing"])},
                {"key": "clone", "text": T["blogs_clone"], "kind": "secondary", "enabled": clone_ok and not busy, "reason": T["blogs_working"] if busy else clone_reason,
                 "hint": T["blogs_clone_hint"].format(kind=kind_name) if clone_ok and clone_target else ""},
                {"key": "delete", "text": T["blogs_delete"], "kind": "danger", "enabled": can_clear and not busy, "reason": T["blogs_working"] if busy else ("" if can_clear else T["blogs_delete_empty"])},
            ]
        title = bf.card_title(key, slot.alias)
        preset = values.get("color_preset") or ""
        if fresh:
            head, caption = T["blogs_form_new"].format(kind=kind_name), T["blogs_form_new_desc"]
        else:
            head, caption = T["blogs_form_edit" if slot.registered else "blogs_form_unfinished"].format(slot=title), kind_name
        return {"key": key, "title": head, "a11y": T["blogs_form_a11y"].format(slot=title if not fresh else kind_name),
                "registered": slot.registered, "fresh": fresh, "kind": caption, "preset_text": T["blogs_card_preset"].format(name=bf.preset_name(preset)) if preset else "",
                "status": {"tone": "ok" if slot.registered else "muted", "text": T["blogs_status_registered" if slot.registered else "blogs_status_new"]},
                "unsaved": {"tone": "warning", "text": T["blogs_status_unsaved"]} if dirty and not fresh else None,
                "sections": sections, "actions": actions, "dirty": dirty, "dirty_names": dirty_names, "saving": busy, "saving_text": T["blogs_saving"],
                "preset": preset, "actions_a11y": T["blogs_actions_a11y"], "import": self._import_of(key)}

    def _card(self, slot):
        key = slot.key
        registered = slot.registered
        fresh = self._is_fresh(key)
        unsaved = self.is_dirty(key) and not fresh                                              # 새로 연결하는 카드는 늘 저장 전이라 따로 '저장 전 변경' 을 붙이지 않는다(상태가 '등록 전' 이다)
        title = bf.card_title(key, slot.alias)                                                  # 별명(없으면 종류 + 번호) — 슬롯 이름은 사용자에게 보이지 않는다
        kind = T["blogs_kind_" + bf.KIND_KEY[key]]
        named = bf.user_name(key, slot.display_name)                                            # 저장된 이름이 그 슬롯의 기본 이름(슬롯 이름)이면 카드에는 종류 이름을 보인다 — 저장된 값은 그대로다
        name = bf.shown(named, 30) if named else kind
        if registered:
            headline, sub = name, T["blogs_card_ref"].format(ref=bf.shown(slot.blog_ref, 40))
        elif fresh:
            headline, sub = T["blogs_card_new_title"], T["blogs_card_new_desc"]
        else:                                                                                   # 주소 없이 내용만 있는 슬롯(손으로 고친 파일) — 숨기지 않고 주소를 넣으라고 알린다
            headline, sub = name, T["blogs_card_unfinished_desc"]
        role = bf.shown(slot.channel_role, 60) if slot.channel_role else bf.shown(" · ".join(slot.main_topics[:3]), 60) if slot.main_topics else ""
        chips = [{"tone": "muted", "text": T["blogs_lang_" + slot.language]}] if registered else []
        if key in bf.GENERATION_SLOTS:
            chips.append({"tone": "ok" if slot.generation_enabled else "muted", "text": T["blogs_gen_on" if slot.generation_enabled else "blogs_gen_off"]})
        else:
            chips.append({"tone": "muted", "text": T["blogs_gen_none"]})
        if unsaved:
            chips.append({"tone": "warning", "text": T["blogs_status_unsaved"]})
        same = bf.clean_line(title).casefold() == bf.clean_line(headline).casefold()           # 이름은 한 칸이라 새로 저장한 블로그는 카드 제목(별명)과 이름이 같은 글이다 — 같은 글을 두 줄로 보이지 않는다(제목 줄에는 배지만 남고 접근 이름도 한 번만 읽는다, INPUTS-1)
        if same:
            base = T["blogs_card_a11y_one"].format(slot=title, state=T["blogs_status_registered" if registered else "blogs_status_new"])
        else:
            base = T["blogs_card_a11y"].format(slot=title, state=T["blogs_status_registered"], name=headline) if registered else T["blogs_card_a11y_new"].format(slot=title, name=headline)
        selected = key == self.selected and not self.picking
        meta = " · ".join([kind] + [chip["text"] for chip in chips if chip["tone"] != "warning"]) if registered else kind                  # 카드의 마지막 줄 — 종류 · 언어 · 후보 만들기 상태(저장 전 변경은 카드 윗줄의 배지)
        return {"key": key, "title": title, "caption": "" if same else title, "kind": kind, "registered": registered, "fresh": fresh, "headline": headline, "sub": sub, "role": role if registered else "", "chips": chips, "meta": meta,
                "status": {"tone": "ok" if registered else "muted", "text": T["blogs_status_registered" if registered else "blogs_status_new"]}, "unsaved": unsaved,
                "preset": (slot.color_preset or "") if registered else "", "preset_text": T["blogs_card_preset"].format(name=bf.preset_name(slot.color_preset)) if registered and slot.color_preset else "",
                "selected": selected, "sample": slot.sample, "a11y": T["blogs_card_selected"].format(base=base) if selected else base}

    def _add_card(self, picker_open):
        """목록 맨 끝의 '블로그 추가' 카드 — 눌러서 종류 고르기를 연다."""
        return {"key": "add", "title": T["blogs_add_title"], "desc": T["blogs_add_desc"], "a11y": T["blogs_add_a11y"], "selected": picker_open}

    def _picker(self, listed):
        """종류 고르기 — 네이버·Blogger·GitHub Pages 각각 연결해 둔 수와 남은 자리, 자리가 없으면 이유. 카드가 있으면 닫을 수 있다."""
        kinds = []
        for kind in bf.KINDS:
            total, left = len(bf.KIND_SLOTS[kind]), self.kind_free(kind)
            name, count = T["blogs_kind_" + kind], T["blogs_pick_count"].format(used=total - left, left=left)
            kinds.append({"kind": kind, "title": name, "desc": T["blogs_kinddesc_" + kind], "count": count, "left": left, "enabled": left > 0, "reason": "" if left else T["blogs_pick_full"],
                          "a11y": T["blogs_pick_kind_a11y" if left else "blogs_pick_kind_full_a11y"].format(kind=name, count=count)})
        return {"title": T["blogs_pick_title"], "desc": T["blogs_pick_desc"], "a11y": T["blogs_pick_a11y"], "kinds": kinds, "close": T["blogs_pick_close"] if listed else "", "busy": self.busy}

    def view(self, diag_text=""):
        data = self.data
        state = self.state
        banners = []
        if data is not None and data.state == "missing" and not data.sample:
            banners.append(("info", T["blogs_missing_note"]))
        normal = state == "normal" and data is not None
        listed = self.listed_keys() if normal else ()
        picker_open = self.picker_shown()                                                        # 카드가 하나도 없으면(처음) 종류 고르기가 폼 자리에 열려 있다
        by_key = data.by_key() if normal else {}
        return {
            "title": T["blogs_title"], "sub": T["blogs_sub"], "refresh": T["blogs_refresh"], "sample": bool(data and data.sample), "sample_tag": T["sample_tag"], "sample_tip": T["blogs_sample_tip"],
            "state": state, "busy": self.busy, "loading": {"text": T["blogs_loading"], "a11y": T["blogs_loading_a11y"]},
            "error": {"title": T["blogs_error_title"], "desc": T["blogs_error_desc"], "button": T["blogs_error_btn"], "diag": diag_text, "user": ""},
            "banners": banners, "notice": {"level": self.notice[0], "text": self.notice[1]} if self.notice else None,
            "list": {"title": T["blogs_list_title"], "desc": T["blogs_list_desc"], "a11y": T["blogs_list_a11y"], "cards": [self._card(by_key[key]) for key in listed] if normal else [],
                     "add": self._add_card(picker_open) if normal else None},
            "selected": self.selected, "picker": self._picker(listed) if picker_open else None,
            "form": self._form(self.selected) if normal and not picker_open else None,
        }
