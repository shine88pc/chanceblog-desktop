"""초안 작성 화면의 상태·동작·뷰모델 — 순수 파이썬(화면 도구를 모른다). Qt 화면은 `view()` 가 만든 딕셔너리를 그리기만 한다: 어떤 칸을 보일지·어느 단추를 켤지·어떤 문장을 보일지·복사 전에 무엇을 물을지는 여기서 정한다.

흐름과 규칙:
  · **초안을 만들고 고치고 복사하는 것은 아무것도 저장하지 않는다.** 초안은 메모리에만 있고(`result`·`title`·`body`) 후보 상태·엔진 DB 에 쓰는 길이 없다. 초안을 만드는 것은 후보 번호로 서비스가 다시 읽어 하는 일이다.
    **저장은 사용자가 `저장`(Ctrl+S)을 눌렀을 때뿐이다**(결정 D-361): 저장·목록·열기·지우기는 모두 작업 스레드에서 서비스(`service/draft_store.py`)가 하고, 한 번에 하나만 돈다(`STORE_KEY`). 저장한 초안은 글 보관함(`chanceblog.db`)의 `drafts` 표에 있다.
    저장 직전에 서비스가 키·토큰 모양을 검사하고 찾으면 저장하지 않는다(위치와 종류만 알린다) — **'무시하고 저장' 은 없다.** 저장 기능이 없는 공급자(`saving` 이 거짓)에서는 저장 단추·상태·목록이 모두 없고 예전 그대로다.
    **고친 내용**의 기준은 저장한 판이 있으면 그 판(저장한 뒤 고쳤나), 없으면 만든 초안(`has_unsaved`)이다. 떠나기·앱 닫기 앞의 확인창은 저장 기능이 있으면 세 갈래(저장 / 저장 안 하고 나가기 / 계속 고치기)다.
  · **자동 실행은 없다**: 후보 화면에서 `이 주제로 만들기` 를 눌렀을 때만 만든다(`open_target` → `start_make`). 복사도 단추를 눌렀을 때만 — 초안을 만들거나 창을 열거나 검사해도 클립보드는 그대로다(클립보드에 쓰는 것은 화면 틀이고 이 파일은 복사할 **글**만 돌려준다).
  · **안전 판정이 '자동 초안 중지' 로 표시한 후보는 본문이 화면에 나오지 않는다** — 단추도 꺼 있고(후보 화면), `start_make` 도 공급자를 부르지 않고 거절하며, 공급자가 돌려준 초안의 후보 번호가 고른 후보와 다르면 버린다.
  · **복사 전 관문**(`copy_decision`): 키·토큰 모양이 있거나 **건강 효과를 단정하는 문장**(주제 엔진 판정기가 중지 단계로 본 것 — 서비스가 만든 글·선택 입력·고친 글 모두, `review_health`)이 있으면 복사하지 않고(막음 — 어느 부분이 걸렸는지 앞부분만 짚는다),
    이 글에만 해당하는 확인 권장·분야 못 읽음·편집기 글의 점검 걸림·거의 안 고침이 있으면 확인창을 먼저 띄운다(처음 포커스는 취소 — `confirm_copy` 만 글을 돌려준다).
    이미 확인한 것은 다시 묻지 않고 새로 생긴 것만 다시 묻는다. 복사할 글은 확인창 뒤에도 한 번 더 막을 이유를 본다(`final_text`).
  · **고친 내용은 확인 없이 사라지지 않는다**: 제목·본문을 고쳤거나 선택 입력을 적고 아직 반영하지 않았으면(`has_unsaved`) 다시 만들기·다른 제목 후보 고르기·화면 떠나기·앱 닫기 전에 확인창이 먼저다.
    다시 만드는 동안(`locked`)에는 제목·본문을 고칠 수 없다 — 새 초안이 오면 덮이므로 그 사이에 친 글이 조용히 사라지지 않게 편집기를 읽기 전용으로 둔다.
오류 문장은 쉬운 말뿐이다(파이썬 목록·내부 예외·오류 코드·경로 없음). 후보 제목·키워드는 이 코드에 없고(저장된 값을 보이기만 한다) 보일 때는 비밀 모양을 가린 뒤 줄인다.
"""
from __future__ import annotations

from ...content.profiles import POST_TYPES
from ...errors import AppError
from . import draft_garbage as garbage
from . import channel_names as cn
from . import draft_rules as rules
from . import draft_status as dstatus
from . import reference_links as link_rules
from . import write_flow
from .board_view import time_text
from .drafts import DraftFailure, DraftRequest, DraftResult, DraftTarget, ImageRequestSpec, PhotoDraftSpec, PreviewRequest, SaveRequest, ShortsSpec, review_health
from .image_request_view import ImageRequestBoard
from .photo_draft_view import PhotoDraftBoard
from .shorts_view import ShortsBoard
from .jobs import Job, JobFailure
from .photo_rules import short_name
from .photo_view import PhotoBoard
from .save_gate import blocked_while_restoring
from .text import T


def _blog_label(key, names, limit=30, empty=None):
    """초안 화면의 블로그 이름 — 네이버 블로그 둘(`naver_a`·`naver_b`)은 다른 화면과 같은 화면 이름(별명 — `channel_names`), 그 밖은 읽어 온 표시 이름. 이름이 없고 `empty` 가 주어지면 `empty`."""
    if key in rules.BLOG_NAMES:
        return cn.label(key)
    name = rules.shown(dict(names).get(key) or "", limit)
    return name or (key if empty is None else empty)

def _reason_before_question(body, reason):
    """확인창 글의 맨 끝 물음 앞에 이유 문장을 끼운다 — 물음이 늘 맨 끝이다(POLISH-1 PQ-24: 이유가 `…이동할까요?` 뒤에 붙으면 답을 고른 뒤의 말처럼 읽혔다). 맨 끝 문장은 마지막 `. ` 다음부터이고, 그런 자리가 없으면 이유를 앞에 둔다."""
    head, dot, question = body.rpartition(". ")
    return f"{head}. {reason} {question}" if dot else f"{reason} {body}"


DRAFT_KEY = "drafts-make"                                    # 초안을 만드는 작업의 이름(후보·홈·설정 읽기와 따로 돈다)
STORE_KEY = "drafts-store"                                   # 저장한 초안의 저장·목록·열기·지우기 작업의 이름 — 넷은 한 번에 하나만 돈다(서로 겹쳐 보관함을 두 번 쓰지 않는다)
IMAGE_REQUEST_KEY = "drafts-image-request"                   # 크루 이미지 요청·상태 확인·가져오기·복원 작업의 이름 — 한 번에 하나만 돈다
PHOTO_DRAFT_KEY = "drafts-photo-draft"                     # 사진으로 글감 만들기(요청 쓰기·상태 확인·가져오기·복원·그만두기) 작업의 이름 — 한 번에 하나만 돈다
SHORTS_KEY = "drafts-shorts"                                # 쇼츠로 보내기(요청 쓰기·상태 확인) 작업의 이름 — 한 번에 하나만 돈다
PREVIEW_KEY = "drafts-preview-doc"                           # 미리보기 문서 저장(HTML) 작업의 이름 — 한 번에 하나만 돈다(D-1215)
MAX_PHOTO_DRAFT_PHOTOS = 8                                 # 확인 창에서 고를 수 있는 사진 수(1~8장)
SAVE_STATES = ("none", "unsaved", "saved", "changed", "saving")
STATES = ("empty", "loading", "normal", "refused", "notfound", "error")
FAILURE_TEXT = {"io": "drf_fail_io", "newer": "drf_fail_newer", "corrupt": "drf_fail_corrupt", "invalid": "drf_fail_invalid", "notfound": "drf_fail_notfound", "stopped": "drf_refused_desc", "channel": "drf_channel_desc", "other": "drf_fail_other"}
IMAGE_STATES = ("before", "skip")
PHOTO_SAVE_CODE = "PHOTO_SAVE_FAILED"                        # 사진 정보만 저장하지 못했을 때 `save_problem` 의 진단 코드 — `save_failure_dialog` 가 이 코드로 사진 정보용 경고창을 고른다
UPLOAD_LINES = 8                                             # 복사 전 확인창에 보이는 '올릴 사진' 줄의 수(나머지는 외 N건)
KEYWORD_SEPARATOR = ", "


class DraftsController:
    save_gate = None                                         # 복원이 도는 중이면 참을 돌려주는 함수 — `AppState` 가 이어 준다(F030: 복원 중에는 저장한 초안의 저장·지우기를 시작하지 않는다)

    def __init__(self, provider, runner):
        self.provider, self.runner = provider, runner
        self.target = None
        self.pending = None
        self.make_count = 0
        self.garbage = garbage.GarbageTracker()              # 글 모양 점검(N-2) — 복사 관문과 다른 결과 칸이다(경고만, `gate`·`copy_decision` 은 이 상태를 읽지 않는다)
        self._garbage_job = None
        self.listing = None                                  # 저장한 초안 목록(`SavedListing` — 마지막으로 읽은 것)
        self.list_state = "idle"                             # idle · loading · ok · error
        self.list_failure = None
        self.list_notice = None                              # 목록 위의 알림 한 줄 `(level, 글)` — 지웠다·열지 못했다
        self.store_pending = None                            # 도는 저장 작업 하나 `{"op": save|list|open|delete, …}`
        self.save_problem = None                             # 마지막 저장 실패(`DraftFailure`) — 화면이 한 번 알리고 거둔다
        self.photos = PhotoBoard()                           # 사진 정리(사진 연동 2단계, D-499) — 사진 목록은 이 화면의 메모리에 있고 초안을 저장할 때 사진 정보 파일로 함께 저장되며(3단계 `start_save`·`apply_opened`) 새 초안·떠남·저장한 초안 열기에서 비워진다
        self.image_request = ImageRequestBoard()             # 크루에 이미지 요청(2단계 초안 작성) — 로컬 요청 폴더로 맡기고 받은 그림을 사진 정리에 넣는다(네트워크 호출 없음)
        self.image_pending = None                            # 도는 크루 이미지 요청 작업 하나 `{"op": create|check|import|restore, …}`
        self.image_spec = None                               # 마지막으로 보낸 이미지 요청 값(`ImageRequestSpec`) — 같은 초안을 확인 창 없이 바로 다시 보낼 때(`start_image_request_retry`) 쓴다
        self.photo_draft = PhotoDraftBoard()                 # 사진으로 글감 만들기(① 주제·레퍼런스) — 로컬 요청 폴더로 맡기고 받은 초안·사진을 ② 초안 작성과 사진 정리에 넣는다(네트워크 호출 없음)
        self.photo_draft_pending = None                      # 도는 사진 글감 요청 작업 하나 `{"op": create|check|import|restore|cancel, …}`
        self.shorts = ShortsBoard()                          # 쇼츠로 보내기(② 초안 작성) — 로컬 요청 폴더로 제목·본문·확인한 사진을 보낸다(네트워크 호출 없음)
        self.shorts_pending = None                           # 도는 쇼츠 요청 작업 하나 `{"op": create|check, …}`
        self.ref_links = ()                                  # 저장한 고정 레퍼런스(`SavedLink` — 앱이 사는 동안 셸이 읽어 넣는다, D-1191). 초안마다 비우지 않는다
        self.ref_links_notice = ""                           # 고르기 칩을 눌러 참고 URL 칸이 가득 찼을 때의 안내
        self._clear_draft()
        self.state = "empty"

    def _clear_draft(self, keep_active=False):
        """초안 화면의 내용을 지운다 — `keep_active` 가 참이면 아직 끝나지 않은 크루 요청(대기·진행)은 그대로 둔다(D-1206: 화면을 떠나거나 새 초안을 열어도 폴링과 상태를 잃지 않는다)."""
        self.result = None
        self.failure = None
        self.failed_at = None
        self.refusal = ""                                    # 거절 화면의 종류: `stopped`·`channel`
        self.title = ""
        self.body = ""
        self.ai_marks = rules.NO_AI_MARKS                    # AI 글쓰기 길이 더하고 뺀 문단·제목의 기억(D-1104 ②) — '고친 양' 에서 AI 가 바꾼 글자를 빼려고. 새 초안·떠남·저장한 초안 열기에서 비운다
        self.ai_trail = []                                   # AI 가 글을 바꿀 때마다 그 직전의 `(제목, 본문, 기억)` — `되돌리기` 가 같은 글로 돌아오면 그때의 기억으로 되돌린다
        self.fields = {}                                     # 선택 입력 칸에 적은 글(아직 반영하지 않은 것 포함)
        self.blog = None                                     # 화면에서 고른 블로그(None = 후보 기준)
        self.post_type = None
        self.options_open = False
        self.common_open = False
        self.image_state = "before"
        self.notice = None
        self.copied = set()
        self.ack = {}                                        # 묶음 이름 → 이미 확인한 항목들
        self.inspection = None
        self.inspected_for = None
        self.copy_asked = None
        self.pick_asked = None
        self.regen_asked = False
        self.leave_asked = None
        self.made_photos = ()                                # 이 초안을 만들 때(또는 열었을 때) 본문에 넣은 사진 — 지금 확정한 사진과 다르면 카드가 '다시 만들기' 를 안내한다
        self.opened_saved = False                            # 저장해 둔 초안을 열어 둔 채다(새로 만들면 거짓) — 읽은 글은 저장하지 않아서 연 초안의 사진 정보에는 읽은 글이 없다(`photo_text_at_risk`, D-517)
        self.saved_id = None                                # 이 화면의 초안이 저장한 초안이면 그 번호(처음 저장하기 전·새로 만든 초안은 None)
        self.saved_rev = None                                # 저장한 횟수(다른 곳에서 먼저 고친 초안을 덮어쓰지 않으려고 저장할 때 서비스에 돌려준다)
        self.saved_at = ""
        self.saved_snapshot = None                           # 저장한 (제목, 본문) — 저장한 뒤 고쳤나를 이것과 견준다
        self.opening = None                                  # 여는 중인 저장한 초안의 번호
        self.delete_asked = None                             # 지우기 확인창을 보인 저장한 초안의 번호
        self._cancel_garbage()                               # 새 초안·떠남 — 도는 글 모양 점검의 답은 받지 않고 결과·무시 기억을 지운다(저장하지 않는다)
        self.photos.clear()                                  # 새 초안·떠남·저장한 초안 열기 — 사진 목록도 비운다
        if not (keep_active and self.image_request.active):
            self.image_request.clear()                       # 크루 이미지 요청 상태·확인 창 고르기도 비운다(받은 그림은 사진 목록에 남는다) — 진행 중인 요청은 지우지 않는다
            self.image_pending = None
            self.image_spec = None                            # 다른 초안에서는 앞 초안의 값으로 바로 다시 보낼 수 없다
        if not (keep_active and self.photo_draft.active):
            self.photo_draft.clear()                         # 사진으로 글감 만들기 상태·확인 창 고르기도 비운다 — 진행 중인 요청은 지우지 않는다
            self.photo_draft_pending = None
        if not (keep_active and self.shorts.active):
            self.shorts.clear()                              # 쇼츠로 보내기 상태·확인 창 요약도 비운다 — 진행 중인 요청은 지우지 않는다
            self.shorts_pending = None
        self.shorts_open_path = ""
        self.photos_baseline = None                          # 저장한(또는 연) 사진 정보 — 지금 사진 목록이 이것과 다르면 '사진 정보를 고쳤어요'(None = 비어 있는 것)
        self.photos_state = "none"                           # 연 초안의 사진 정보 파일 상태: none · ok · broken(깨졌다 — 건드리지 않는다) · unreadable(지금 못 연다)
        self.photos_trash = False                            # 이 초안에 되돌릴 사본이 남아 있다(확인 024 — 지운 뒤 되살린 초안)
        self.trash_asked = False                             # 사진 정보 사본 비우기 확인창을 보였다
        self.preview_pending = None                          # 도는 미리보기 문서 저장 작업 하나 `{"request": PreviewRequest}`(D-1215)
        self.style_profile = None                            # 레퍼런스 문체 프로필(`StyleProfile`) 또는 None — 있으면 초안 문체 점검을 보여 준다(D-1216)

    # ---- 읽기(파일·폴더를 만들지 않는다) ----
    @property
    def busy(self):
        return self.runner.running(DRAFT_KEY)

    def draft_body(self):
        """서비스가 만든 초안(`DraftBody`) — 없으면 None."""
        return self.result.body if self.result is not None else None

    def generated_titles(self):
        body = self.draft_body()
        return tuple(body.titles) if body is not None else ()

    # ---- 후보를 고르고 초안을 만든다 ----
    def open_target(self, target, *, keep_urls=False):
        """후보를 골라 이 화면으로 왔다 — 이전 초안·고친 내용·선택은 모두 지운다(고친 내용이 있었다면 부른 쪽이 먼저 물었어야 한다: `leave_dialog`). 후보가 없으면 빈 화면.
        `keep_urls` 가 참이면 단일 스텝 ①에서 적은 `참고 URL` 칸(`fields['urls']`)만은 그대로 이어 간다 — ①→② 로 넘어갈 때 ②의 참고 URL 칸과 초안 본문 끝 `참고한 자료` 절에 그대로 반영되게."""
        urls = self.fields.get("urls", "") if keep_urls else ""
        self._clear_draft(keep_active=True)                                    # 진행 중인 크루 요청은 새 초안을 골라도 계속 지켜본다(D-1206)
        if isinstance(urls, str) and urls.strip():
            self.fields["urls"] = urls
        self.target = target
        self.state = "loading" if target is not None else "empty"
        if target is not None and target.stop:
            self._refuse("stopped")
        elif target is not None and target.channel not in rules.BLOG_NAMES:
            self._refuse("channel")
        return self.state

    def _refuse(self, kind):
        self.result, self.title, self.body = None, "", ""
        self.refusal, self.state = kind, "refused"

    def start_make(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """초안을 작업 스레드에서 만든다(읽기뿐). `(상태, 작업)`: `unavailable`(고른 후보 없음)·`refused`(중지 후보·네이버가 아닌 채널 — 공급자를 부르지 않는다)·`busy`·`started`.
        이미 초안이 있으면(다시 만들기) 보이던 초안·고친 내용은 새 초안이 올 때까지 그대로다."""
        target = self.target
        if target is None:
            return "unavailable", None
        if target.stop:
            self._refuse("stopped")
            return "refused", None
        if target.channel not in rules.BLOG_NAMES:
            self._refuse("channel")
            return "refused", None
        if self.busy:
            return "busy", None
        photos = self._photos_to_place()
        if photos is None:                                   # 사진 정보 검사가 막았다 — 사진을 빼고 몰래 만들지 않는다
            self.notice = ("error", T["pho_make_blocked"])
            return "photos", None
        request = DraftRequest(target.candidate_id, self.blog, self.post_type, rules.options_dict(self.fields), photos)
        provider = self.provider
        job = self.runner.start(DRAFT_KEY, lambda progress, cancelled: provider.make_draft(request, progress, cancelled), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return "busy", None
        self.pending = {"request": request}
        self.make_count += 1
        self.regen_asked = False
        if self.result is None:
            self.state = "loading"
        else:
            self.notice = ("info", T["drf_making"])
        return "started", job

    def apply_made(self, result):
        """초안이 왔다 — 고른 후보의 것이고 안전 판정이 중지한 후보가 아닐 때만 보인다(아니면 버리고 오류). 새 초안이 오면 고친 내용·확인·복사 표시는 모두 새로 시작한다."""
        pending, self.pending = self.pending, None
        target = self.target
        if target is None:                                   # 그 사이 화면을 떠났다 — 늦게 온 답은 어디에도 보이지 않는다
            return False
        request = (pending or {}).get("request")
        if request is None or target.stop or result is None or getattr(result, "candidate_id", None) != target.candidate_id or getattr(result, "body", None) is None:
            self.apply_make_failed(DraftFailure(T["job_failed"], code="DRAFT_MISMATCH", kind="other"))
            return False
        again = self.result is not None
        self.result = result
        self.style_profile = getattr(result, "style_profile", None)                 # 레퍼런스 문체 프로필 — 있으면 초안 문체 점검을 보여 준다(D-1216)
        self.title, self.body = result.body.selected_title, result.body.body_text
        self.ai_marks, self.ai_trail = rules.NO_AI_MARKS, []                       # 새 초안은 새 기준이다 — AI 가 이전 초안에서 바꾼 글자의 기억은 쓸 데가 없다
        self.blog, self.post_type = result.blog, request.post_type
        self.made_photos = tuple(getattr(request, "photos", ()))                       # 본문에 넣은 사진 — 만든 뒤 사진 정보를 바꾸면 카드가 알린다
        self.photos_baseline, self.photos_trash = None, False                # 새 초안이라 사진 정보도 아직 저장하지 않았다(저장하면 이 사진 목록이 새 초안의 것으로 저장된다)
        self.photos_state = "none"                                           # 새 초안은 새 번호라 저장해 둔 사진 정보 파일이 없다 — 열 때 깨졌거나 못 열렸던 파일의 상태를 이어받으면 새 초안의 사진 정보가 영영 저장되지 않는다(검증 S PS-12·Q PQ-17)
        self.saved_id = self.saved_rev = self.saved_snapshot = None          # 새로 만든 초안은 새 초안이다 — 저장하면 이전에 저장한 초안을 덮어쓰지 않고 새 초안으로 저장된다(앞의 것은 목록에 그대로 있다)
        self.saved_at = ""
        self.ack, self.copied, self.inspection, self.inspected_for = {}, set(), None, None
        self.copy_asked = self.pick_asked = self.leave_asked = None
        self.regen_asked = False
        self.opened_saved = False                            # 새 글은 지금 메모리의 사진 정보로 만든 것이다 — 열어 둔 저장한 글의 문단이 빠질 걱정은 이 글에는 없다
        self._cancel_garbage()                               # 새 초안이 오면 글 모양 점검의 결과·무시 기억도 새로 시작한다
        self.failure, self.state = None, "normal"
        notes = []
        if result.rejected:
            notes.append(T["drf_note_rejected"])
        names = dict(result.blog_names)
        if target.channel in rules.BLOG_NAMES and target.channel != result.blog:
            notes.append(T["drf_note_other_blog"].format(channel=_blog_label(target.channel, names) or rules.shown(target.channel_name, 30), blog=_blog_label(result.blog, names)))
        if again:
            notes.append(T["drf_made_again"])
        self.notice = ("ok" if again else "info", " ".join(notes)) if notes else None
        return True

    def apply_make_failed(self, failure, when=None):
        """만들지 못했다 — 중지 후보·네이버가 아닌 채널은 본문 없이 거절 화면, 후보가 없으면 그 안내, 그 밖의 실패는 이미 보이던 초안이 있으면 **그대로 두고** 알림만(고친 내용을 지우지 않는다), 없으면 오류 화면. 문장은 정해진 쉬운 말뿐이다."""
        from .app_state import clean_failure
        self.pending = None
        if self.target is None:                              # 그 사이 화면을 떠났다 — 늦게 온 실패는 어디에도 보이지 않는다
            return "left"
        kind = failure.kind if isinstance(failure, DraftFailure) else "other"
        # 화면에 나가는 문장은 종류별로 정해진 쉬운 말뿐이다(공급자가 준 글은 쓰지 않는다) — 선택 입력의 틀린 칸만 칸 이름과 고정 이유를 보인다
        text = getattr(failure, "user_message", "") if kind == "option" else T[FAILURE_TEXT.get(kind, "drf_fail_other")]
        self.failure, self.failed_at = clean_failure(JobFailure(text or T["drf_fail_option_plain"], code=getattr(failure, "code", ""))), when
        text = self.failure.user_message
        if kind in ("stopped", "channel"):
            self._refuse(kind)
            return kind
        if kind == "notfound" and self.result is None:
            self.state = "notfound"
            return kind
        if self.result is not None:
            self.notice, self.state = ("error", text), "normal"
            return kind
        self.state = "error"
        return kind

    def apply_unexpected(self, error, when=None):
        """화면 스레드의 슬롯에서 예상하지 못한 예외가 났다 — 받아 둔 값을 버리고 오류 상태로(쉬운 문장 + 예외 이름만 진단 정보에)."""
        from .app_state import clean_failure
        target = self.target
        self._clear_draft()
        self.pending, self.target = None, target
        self.failure, self.failed_at = clean_failure(JobFailure(T["job_failed"], code=type(error).__name__)), when
        self.state = "error"

    def apply_cancelled(self):
        self.pending = None
        self.state = "normal" if self.result is not None else ("error" if self.target is not None else "empty")
        if self.target is not None and self.result is None:
            from .app_state import clean_failure
            self.failure = clean_failure(JobFailure(T["drf_fail_other"], code="CANCELLED"))

    # ---- 고치기(파일·클립보드에 닿지 않는다) ----
    @property
    def locked(self):
        """새 초안을 만드는 중(다시 만들기)이라 제목·본문을 고칠 수 없다 — 새 초안이 오면 제목·본문이 덮이므로 그 사이에 친 글이 확인 없이 사라지지 않게 편집기를 잠근다(독립 검증 V5). 처음 만드는 중에는 편집기가 없다."""
        return self.result is not None and self.busy

    def set_title(self, text):
        """제목을 고친다 → 바꿨으면 True. 다시 만드는 동안(`locked`)에는 바꾸지 않는다."""
        if self.locked:
            return False
        self.title = text if isinstance(text, str) else ""
        return True

    def set_body(self, text):
        """본문을 고친다 → 바꿨으면 True. 다시 만드는 동안(`locked`)에는 바꾸지 않는다."""
        if self.locked:
            return False
        self.body = text if isinstance(text, str) else ""
        return True

    def assist_write(self, title, body):
        """AI 글쓰기 길(`이대로 사용`·`되돌리기`)이 편집기 글을 바꿨다 → 바꿨으면 True. 다시 만드는 동안(`locked`)이거나 글이 아니면 바꾸지 않는다.
        글은 `set_title`·`set_body` 와 똑같이 바꾸되, AI 가 더하고 뺀 문단·제목을 `ai_marks` 에 기억해 '거의 고치지 않음'(D-285)의 **사람이 고친 양**(`inspect`·`editor_status`)에서 뺀다(D-1104 ②).
        AI 가 바꾸기 직전의 글로 돌아오는 쓰기(`되돌리기`)는 그때의 기억으로 되돌린다 — 적용 뒤 손으로 고친 것이 섞여 있어도 셈이 적용 전과 같다. 사람이 치는 글은 `set_title`·`set_body` 로 오고 기억을 건드리지 않는다."""
        if self.locked or not isinstance(title, str) or not isinstance(body, str):
            return False
        for index, (old_title, old_body, old_marks) in enumerate(self.ai_trail):
            if (old_title, old_body) == (title, body):
                self.ai_marks, self.ai_trail = old_marks, self.ai_trail[:index]
                self.title, self.body = title, body
                return True
        self.ai_trail.append((self.title, self.body, self.ai_marks))
        self.ai_marks = rules.ai_marks_after(self.ai_marks, self.title, self.body, title, body)
        self.title, self.body = title, body
        return True

    def audience_prefill(self):
        """'특정 독자층' 칸에 미리 보이는 글(INPUTS-1 T08) — 지금 초안이 겨냥한 독자(블로그 프로필의 대상 독자, 프로필에 없으면 후보의 독자)를 한 줄로 줄인 것. **보이기만 한다**: 사용자가 고치지 않으면 서비스에 보내지 않는다
        (보내면 글 구성이 달라진다 — 사용자가 독자를 적으면 그 문장이 도입에 꼭 들어간다). 초안이 없거나 독자를 모르면 ''."""
        body = self.draft_body()
        text = " ".join(str(getattr(body, "audience", "") or "").split())
        return text[:rules.option_limits()["audience"][1]]

    def set_ref_links(self, links):
        """저장한 고정 레퍼런스 목록을 받아 둔다 — 고르기 칩이 이것을 별칭으로 보인다(셸이 데이터 폴더에서 읽어 넘긴다). 목록이 바뀌면 지난 안내는 거둔다."""
        self.ref_links = tuple(links or ())
        self.ref_links_notice = ""
        return self.ref_links

    def toggle_ref_link(self, link_id):
        """고르기 칩 하나 — 별칭에 맞는 링크의 주소를 기존 `참고 URL` 칸(초안 메모리의 `fields`)에 줄 하나로 넣거나 뺀다(저장·다른 글에 넘기지 않는다 — 이번 글에만).
        넣을 줄이 이미 10줄이면 아무것도 바꾸지 않고 안내 문장을 남긴다 → `added`·`removed`·`exists`·`limit`·`missing`. 고르지 않으면 이 칸은 손대지 않는다. 바뀐 주소는 본문 끝 ‘참고한 자료’ 절에 바로 반영한다."""
        link = next((item for item in self.ref_links if item.link_id == link_id), None)
        if link is None:
            return "missing"
        text = str(self.fields.get("urls", ""))
        if link_rules.has_url(text, link.url):
            self.fields["urls"] = link_rules.remove_url(text, link.url)
            self.ref_links_notice = ""
            self._sync_reference_body()
            return "removed"
        changed, state = link_rules.add_url(text, link.url)
        if state == "limit":
            self.ref_links_notice = T["drf_refs_limit"]
            return "limit"
        self.fields["urls"] = changed
        self.ref_links_notice = ""
        self._sync_reference_body()
        return state

    def _sync_reference_body(self):
        """참고 URL 칸의 공개 주소들을 지금 본문 끝 ‘참고한 자료’ 절에 그 자리에서 넣고 뺀다(`write_flow.apply_reference_urls`) — 다시 만들기 없이 바로 반영하고, 고친 제목·본문은 그대로 둔다. 바꿨으면 True."""
        if self.result is None or self.state != "normal" or self.locked:
            return False
        urls = write_flow.valid_urls(self.fields.get("urls", ""))
        updated = write_flow.apply_reference_urls(self.body, urls)
        if updated == self.body:
            return False
        self.body = updated
        return True

    def set_option(self, name, text):
        if name in dict(rules.OPTION_FIELDS) and isinstance(text, str):
            if name == "audience" and "audience" not in dict(getattr(self.result, "options", None) or {}) and text.strip() and " ".join(text.split()) == self.audience_prefill():
                self.fields.pop(name, None)                         # 미리 넣은 글 그대로다 — 사용자가 적은 것이 아니라서 '적은 칸' 으로 치지 않는다(보내지 않는다)
                return True
            self.fields[name] = text
            if name == "urls":
                self._sync_reference_body()
            return True
        return False

    def set_blog(self, key):
        if key in rules.BLOG_NAMES:
            self.blog = key
            return True
        return False

    def set_post_type(self, key):
        if key is None or key in POST_TYPES:
            self.post_type = key
            return True
        return False

    def toggle_options(self):
        self.options_open = not self.options_open
        return self.options_open

    def set_common_open(self, opened):
        self.common_open = bool(opened)

    def toggle_image(self):
        self.image_state = "before" if self.image_state == "skip" else "skip"
        return self.image_state

    def title_edited(self):
        body = self.draft_body()
        if body is None:
            return False
        return " ".join(self.title.split()) not in {" ".join(item.split()) for item in body.titles}

    def body_edited(self):
        body = self.draft_body()
        return body is not None and self.body != body.body_text

    def options_pending(self):
        """‘다시 만들기’를 눌러야 반영되는 선택 입력이 남았나 — 참고 URL 은 본문에 바로 반영하므로 세지 않는다."""
        if self.result is None:
            return False
        current = {name: value for name, value in rules.options_dict(self.fields).items() if name != "urls"}
        applied = {name: value for name, value in dict(self.result.options or {}).items() if name != "urls"}
        return current != applied

    def has_unsaved(self):
        """떠나거나 닫을 때 확인해야 할 고친 내용이 있는가 — 글(`text_unsaved`)이거나 사진 정보(`photos_unsaved`)이거나 저장할 길 없이 넣어 둔 사진 정보(`photos_lost`)."""
        return self.text_unsaved() or self.photos_unsaved() or self.photos_lost()

    def photos_savable(self):
        """이 화면에서 이 초안의 사진 정보를 저장할 수 있는가 — 열 때 저장해 둔 사진 정보 파일이 깨졌거나(`broken`) 지금 못 열었다면(`unreadable`) 그 파일을 덮어쓰지 않으려고 저장하지 않는다(D-501 ② '그 위에 저장하지 않는다' — 잠금이 풀린 뒤
        멀쩡한 파일을 소리 없이 덮던 길을 막는다, 검증 S PS-2). 저장 요청에 사진 정보를 싣지 않으므로 '다시 저장해 보세요' 가 아무리 해도 안 풀리는 일(PS-11·PQ-11)도 없다."""
        return self.photos_state not in ("broken", "unreadable")

    def photos_lost(self):
        """넣어 둔 사진 정보가 이 화면을 떠나면 사라지는데 저장할 길도 없나 — 초안이 아직 없거나(`result is None`) 저장할 수 없는 상태(`photos_savable` 거짓)에서 사진을 넣었다. 사진이 없으면 잃을 것도 없다."""
        return self.photos.count > 0 and (self.result is None or not self.photos_savable())

    def photos_unsaved(self):
        """사진 정보를 고쳤는데 아직 저장하지 않았나 — 저장한(또는 연) 사진 정보와 다르면 참이다(사진을 한 번도 안 넣었으면 늘 거짓 — 사진이 없으면 초안은 지금과 같다). 저장할 수 없는 상태(`photos_savable` 거짓)는 '고쳤는데 저장 안 함' 이 아니라
        '저장되지 않아요' 라 거짓이다(`photos_lost` 가 알린다 — 저장 요청에도 안 싣는다)."""
        if self.result is None:                             # 초안이 아직 없다(초안을 만들기 전에 사진부터 넣었다) — 사진 정보를 저장할 곳이 없으므로 사진이 하나라도 있으면 떠날 때 사라진다(검증 Q N-2)
            return self.photos.count > 0
        if not self.photos_savable():
            return False
        return self.photos.differs_from(self.photos_baseline)

    def text_unsaved(self):
        """고친 글이 있는가 — 저장한 판이 있으면 **그 판과 다른 제목·본문**, 없으면 만든 초안에서 제목·본문을 고쳤거나, 선택 입력을 적고 아직 반영하지 않았다. 있으면 사라지는 일(다시 만들기·떠나기·닫기) 전에 확인창이 먼저다.
        저장한 글은 저장해 둔 것이라 그대로 두고 나가도 사라지지 않는다(저장한 초안 목록에 있다)."""
        if self.result is None:
            return False
        if self.saved_snapshot is not None:
            return (self.title, self.body) != self.saved_snapshot or self.options_pending()
        return self.title_edited() or self.body_edited() or self.options_pending()

    # ---- 제목 후보 고르기 ----
    def pick_title(self, index):
        """제목 후보를 골랐다 → `ok`(제목을 바꿨다)·`confirm`(고친 제목이 사라지므로 확인창이 먼저 — `pick_dialog`)·`unavailable`."""
        titles = self.generated_titles()
        if self.locked or not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(titles):
            return "unavailable"
        if self.title_edited():
            self.pick_asked = index
            return "confirm"
        self.title = titles[index]
        return "ok"

    def pick_dialog(self):
        if self.pick_asked is None:
            return None
        return {"title": T["drf_pick_title"], "body": T["drf_pick_body"], "ok": T["drf_pick_ok"], "cancel": T["drf_cancel"]}

    def confirm_pick(self):
        index, self.pick_asked = self.pick_asked, None
        titles = self.generated_titles()
        if self.locked or index is None or not 0 <= index < len(titles):
            return False
        self.title = titles[index]
        return True

    def discard_pick(self):
        self.pick_asked = None

    # ---- 다시 만들기 ----
    def photo_text_at_risk(self):
        """저장해 둔 초안을 열어 둔 채 다시 만들면 저장해 둔 글의 '사진 속 글자' 문단이 새 글에서 소리 없이 빠질 수 있나(D-517). 읽은 글은 저장하지 않으므로(설계 4-3) 연 초안의 사진 정보에는 읽은 글이 없다 —
        글자 읽기를 쓸 수 있는 실행에서(컨트롤러가 붙어 있다) 연 초안에 **확정한 사진**이 있는데 그 가운데 하나라도 지금 확정한 읽은 글이 없으면 참이다(문단은 확정한 사진의 확정한 줄로만 생기므로 일부 사진만 다시 읽었어도 나머지 사진의 문단은 빠진다 — 독립 검증 S SP-2). 저장해 둔 글에 그 문단이 있었는지는 글을 읽어 보지 않고는 모르므로
        있었을 수 있다고 본다(글에서 틀 문장을 찾지 않는다). 글자 읽기가 없는 빌드·실행(컨트롤러 없음)은 늘 거짓이라 다시 만들기 확인은 지금과 같다."""
        if self.photos.ocr is None or not self.opened_saved:
            return False
        placed = self._photos_to_place()                     # 확정한 사진만(검사가 막으면 None — 어차피 만들지 못하니 묻지 않는다)
        return bool(placed) and not all(photo.confirmed_texts for photo in placed)

    def regen_dialog(self):
        """고친 내용이 사라지면 확인창의 글, 아니면 None(바로 만들어도 된다). 사진 목록은 다시 만들어도 남으므로 글만 본다 — 다만 저장해 둔 글의 사진 속 글자 문단이 빠질 수 있으면(`photo_text_at_risk`)
        고친 내용이 없어도 먼저 묻고, 고친 내용도 있으면 그 확인창 글에 한 문장을 더한다."""
        unsaved, at_risk = self.text_unsaved(), self.photo_text_at_risk()
        if not unsaved and not at_risk:
            return None
        self.regen_asked = True
        if not unsaved:
            return {"title": T["pho_ocr_regen_title"], "body": T["pho_ocr_regen_body"], "ok": T["pho_ocr_regen_ok"], "cancel": T["drf_cancel"]}
        return {"title": T["drf_regen_title"], "body": T["drf_regen_body"] + (" " + T["pho_ocr_regen_more"] if at_risk else ""), "ok": T["drf_regen_ok"], "cancel": T["drf_cancel"]}

    def discard_regen(self):
        self.regen_asked = False

    def start_regenerate(self, **callbacks):
        """다시 만들기 — 고친 내용이 있는데 확인창을 보이지 않았으면 아무것도 하지 않는다(`unconfirmed`)."""
        if self.result is None:
            return "unavailable", None
        if (self.text_unsaved() or self.photo_text_at_risk()) and not self.regen_asked:
            return "unconfirmed", None
        return self.start_make(**callbacks)

    # ---- 화면을 떠나거나 앱을 닫기 ----
    def leave_dialog(self, kind="leave"):
        """고친 내용이 있으면 확인창의 글(`leave`: 다른 화면으로 — 후보를 바꾸러 가는 것도 같다 · `close`: 앱 닫기), 없으면 None.
        저장 기능이 있으면 **세 갈래**다(`choices`: `save` 저장 · `discard` 저장 안 하고 나가기/닫기 · `stay` 계속 고치기 — Esc 는 `stay`, 처음 포커스는 `save`). 없으면 예전의 두 갈래(그래도 이동·취소)다."""
        if not self.has_unsaved():
            return None
        self.leave_asked = kind
        closing = kind == "close"
        lost = self.photos_lost()
        if lost and not self.text_unsaved():                # 초안이 없거나 저장할 수 없는 상태라 사진 정보를 저장할 길이 없고 글은 그대로다 — 사진 정보가 사라진다는 두 갈래 확인창(검증 Q N-2 — 사진이 없으면 이 갈래를 타지 않는다)
            body = T["pho_close_body" if closing else "pho_leave_body"].format(n=self.photos.count)
            if self.result is not None:                     # 초안이 있는데 저장할 수 없는 상태면 곧 저장될 것처럼 읽히지 않게 이유를 덧붙인다(검증 Q PQ-20) — 물음 앞에(POLISH-1 PQ-24)
                body = _reason_before_question(body, T["pho_leave3_lost"])
            return {"title": T["pho_leave_title"], "body": body, "ok": T["drf_close_ok" if closing else "drf_leave_ok"], "cancel": T["drf_cancel"]}
        if self.can_save:
            discard = T["drf_choice_discard_close" if closing else "drf_choice_discard_leave"]
            body = T["drf_close3_body" if closing else "drf_leave3_body"]
            return {"title": T["drf_leave3_title"], "body": _reason_before_question(body, T["pho_leave3_lost"]) if lost else body, "ok": T["drf_choice_save"], "cancel": T["drf_choice_stay"],
                    "choices": [{"key": "save", "text": T["drf_choice_save"], "kind": "primary"}, {"key": "discard", "text": discard, "kind": "danger"}, {"key": "stay", "text": T["drf_choice_stay"], "kind": "secondary"}],
                    "first": "save", "after": kind}
        return {"title": T["drf_leave_title"], "body": T["drf_close_body"] if closing else T["drf_leave_body"], "ok": T["drf_close_ok"] if closing else T["drf_leave_ok"], "cancel": T["drf_cancel"]}

    def discard_leave(self):
        self.leave_asked = None

    def bridge_text(self):
        """`글 검토로 보내기`(BRIDGE, D-1070)가 가져갈 글 → `(제목, 본문)` — **지금 편집기에 있는 글 그대로**(저장하지 않고 고친 곳도 함께)다. 초안이 없거나 새로 만드는 중이면 None.
        셸은 화면을 떠나는 확인창(저장 / 저장 안 하고 나가기 / 계속 고치기)을 **띄우기 전에** 이 글을 한 번 읽어 가져오기 창에 넘기는 일에 붙들어 둔다 — 그래서 `저장 안 하고 나가기` 로 초안이 메모리에서 지워져도
        글은 가져오기 창에 남는다(컨트롤러는 이 글을 어디에도 쥐지 않는다)."""
        if self.state != "normal" or self.result is None or self.busy:
            return None
        return self.title, self.body

    def leave(self):
        """화면을 떠난다 — 초안은 메모리에서 지운다(저장하지 않는다. 고친 내용이 있으면 부른 쪽이 먼저 물었어야 한다). 돌고 있던 만들기는 취소하고 늦게 오는 답은 버린다.
        아직 끝나지 않은 크루 요청(대기·진행)의 상태 확인은 멈추지 않고 그대로 둔다 — 화면을 떠나도 폴링을 이어가고 돌아오면 이어서 보인다(D-1206)."""
        self.runner.cancel(DRAFT_KEY)
        if not self.image_request.active:
            self.runner.cancel(IMAGE_REQUEST_KEY)
        if not self.photo_draft.active:
            self.runner.cancel(PHOTO_DRAFT_KEY)
        if not self.shorts.active:
            self.runner.cancel(SHORTS_KEY)
        self._clear_draft(keep_active=True)
        self.target, self.pending, self.state = None, None, "empty"
        if self.store_pending is not None and self.store_pending.get("op") == "open":
            self.store_pending = None                         # 여는 중이던 저장한 초안의 답은 받지 않는다(그 사이 떠났다) — 저장·목록 같은 다른 작업의 답은 그대로 받는다

    # ---- 저장한 초안(D-361) — 저장·목록·열기·지우기. 모두 작업 스레드에서 서비스가 하고 한 번에 하나만 돈다(`STORE_KEY`) ----
    @property
    def can_save(self):
        """저장 기능이 있는 공급자인가 — 아니면 저장 단추·상태·목록이 없고 화면은 예전 그대로다."""
        return bool(getattr(self.provider, "saving", False))

    @property
    def store_busy(self):
        return self.runner.running(STORE_KEY)

    def _saveable(self):
        return self.can_save and self.result is not None and self.state == "normal"

    def save_state(self):
        """이 초안의 저장 상태 — `none`(초안이 없거나 저장 기능이 없다) · `saving`(저장하는 중) · `unsaved`(아직 저장하지 않았다) · `saved`(저장한 글과 같다) · `changed`(저장한 뒤 고쳤다)."""
        if not self.can_save or self.result is None:
            return "none"
        if self.store_pending is not None and self.store_pending.get("op") == "save":
            return "saving"
        if self.saved_snapshot is None:
            return "unsaved"
        return "saved" if (self.title, self.body) == self.saved_snapshot and not self.photos_unsaved() else "changed"

    def _start_store(self, op, work, callbacks, **fields):
        """저장 작업 하나를 시작한다 — 진행 정보(`store_pending`)를 **먼저** 적고 시작한다(작업이 곧바로 끝나도 답이 받을 곳을 안다). 이미 도는 작업이 있으면 None."""
        if self.store_busy:
            return None
        self.store_pending = {"op": op, **fields}
        job = self.runner.start(STORE_KEY, work, **callbacks)
        if job is None:
            self.store_pending = None
        return job

    def _save_request(self):
        body, result, target = self.draft_body(), self.result, self.target
        replaced = getattr(body, "replaced", None)
        base = {"title": body.selected_title, "titles": tuple(body.titles), "body": body.body_text, "checks": tuple(body.checks), "domain": getattr(body, "domain", "") or "",
                "replaced": tuple(replaced) if replaced else None}
        return SaveRequest(self.title, self.body, tuple(body.core_keywords), tuple(body.sub_keywords), tuple(body.tags), body.category or "", body.summary or "",
                           getattr(result, "candidate_id", "") or (target.candidate_id if target is not None else ""), getattr(body, "topic", "") or "", self.blog or result.blog,
                           self.post_type, result.post_type, dict(result.options or {}), base, self.saved_id, self.saved_rev, self.photos.manifest if self.photos_unsaved() else None)

    @blocked_while_restoring
    def start_save(self, on_progress=None, on_done=None, on_error=None, on_cancel=None, *, after=None):
        """`저장`(Ctrl+S) — 지금 편집기의 글을 작업 스레드에서 저장한다. `(상태, 작업)`: `unavailable`(저장 기능이 없다·초안이 없다) · `making`(새 초안을 만드는 중) · `busy`(다른 저장 작업이 도는 중) · `started`.
        `after` 는 저장이 끝난 뒤 이어서 할 일(`("leave", 화면 열쇠)`·`("close", None)` — 확인창에서 `저장` 을 골랐을 때)이고 `apply_saved` 가 돌려준다. 키·토큰 모양이 있으면 서비스가 저장하지 않는다."""
        if not self._saveable():
            return "unavailable", None
        if self.locked or self.busy:
            return "making", None
        if self.store_busy:
            return "busy", None
        request, provider = self._save_request(), self.provider
        job = self._start_store("save", lambda progress, cancelled: provider.save_draft(request, progress, cancelled),
                                {"on_progress": on_progress, "on_done": on_done, "on_error": on_error, "on_cancel": on_cancel}, request=request, after=after)
        return ("started", job) if job is not None else ("busy", None)

    def apply_saved(self, outcome):
        """저장이 끝났다 → `(상태, 이어서 할 일)`: `saved` · `photos_failed`(글은 저장했는데 **사진 정보만** 저장하지 못했고 저장하고 나가려던 중이다 — 부른 쪽이 나가지 말고 `save_failure_dialog` 로 먼저 경고한다: 그냥 나가면 고친 사진 정보가 조용히 사라진다, 검증 S PS-1·Q PQ-1) · `left`(그 사이 화면을 떠났다 — 저장은 됐고 이 화면에는 아무것도 하지 않는다). 저장한 글을 기억해 '저장됨' 이 된다(저장하는 동안 더 친 글은 '저장한 뒤 고쳤어요')."""
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "save" or self.result is None:
            return "left", None
        request = pending["request"]
        self.saved_id, self.saved_rev, self.saved_at = outcome.draft_id, outcome.revision, outcome.updated_at
        self.saved_snapshot = (request.title, request.body)
        self.save_problem = None
        self.notice = ("ok", T["drf_saved_notice"].format(when=time_text(outcome.updated_at)))
        if self.photos_lost():                                                       # 깨졌거나 못 열린 사진 정보 파일 위라 넣은 사진 정보는 이 저장에 안 들어갔다 — 알림이 글만 저장했다고 사실대로 말한다(검증 S PS-15 — 사진 정보 저장이 실패한 길과 다르다)
            self.notice = ("info", T["pho_saved_with_note"].format(saved=self.notice[1], note=T["pho_saved_without_photos"]))          # 시각과 둘째 문장이 붙어 읽히지 않게 ` · ` 로 가른다(POLISH-1 PQ-26)
        photos = getattr(outcome, "photos", "none")
        if getattr(request, "photos", None) is not None and photos != "failed":
            self.photos_baseline = request.photos                                    # 사진 정보도 저장했다 — 이 목록이 저장한 판이다(저장하지 못했으면 기준을 그대로 둬 '고쳤어요' 가 남는다)
        if photos == "failed":
            message = getattr(outcome, "photos_problem", "") or T["pho_save_fail"]
            self.notice = ("error", message)
            after = pending.get("after")
            if after is not None:                                                    # 확인창에서 `저장` 을 골라 나가려는데 사진 정보만 못 저장했다 — 이어서 나가면 고친 사진 정보가 사라지므로 글 저장 실패와 같은 경고창이 먼저다
                self.save_problem = DraftFailure(message, code=PHOTO_SAVE_CODE, kind="other")
                return "photos_failed", after
        self._note_style_after_save()                                                # 저장은 그대로 두고 문체 점검이 남았으면 알림 끝에 보완할 곳 수만 덧붙인다(비차단, D-1216)
        return "saved", pending.get("after")

    def _note_style_after_save(self):
        """저장·미리보기가 끝난 알림이 성공(`ok`)인데 문체 점검에 보완할 곳이 남았으면 그 수만 끝에 덧붙인다 — 저장·미리보기를 막지 않는다(D-1216)."""
        style = self.style_check_vm()
        if self.notice is not None and self.notice[0] == "ok" and style is not None and style["count"]:
            self.notice = ("ok", self.notice[1] + T["drf_style_saved_suffix"].format(n=style["count"]))

    def apply_save_failed(self, failure):
        """저장하지 못했다 → `(종류, 이어서 하려던 일)`. 저장한 글·저장 상태는 그대로이고 복사·편집은 막지 않는다. 키·토큰 모양(`keyshape`)은 위치·종류 안내를 `save_problem` 에 두어 화면이 알림창으로 보이게 하고
        나머지는 알림 줄이다(확인창에서 `저장` 을 골랐을 때의 실패는 알림 줄 대신 `save_failure_dialog` 가 나가기를 막지 않되 경고한다)."""
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "save" or self.result is None:
            return "left", None
        failure = failure if isinstance(failure, DraftFailure) else DraftFailure(T["drf_savefail_other"], code=getattr(failure, "code", ""), kind="other")
        self.save_problem = failure
        after = pending.get("after")
        if after is None and failure.kind != "keyshape":
            self.notice = ("error", failure.user_message)
        return failure.kind, after

    def take_save_problem(self):
        """마지막 저장 실패를 한 번만 돌려주고 거둔다."""
        problem, self.save_problem = self.save_problem, None
        return problem

    def save_failure_dialog(self, failure, after=None):
        """저장 실패를 알리는 창의 글. `after` 가 없으면(`저장` 단추) 키·토큰 모양일 때만 창(확인 하나)이고 나머지는 알림 줄이라 None. `after` 가 있으면(확인창에서 `저장` 을 골랐다) **나가기를 막지 않되 경고**한다 —
        `ok`(저장 안 하고 나가기/닫기)·`cancel`(계속 고치기, 처음 포커스)이고 위치·종류 안내(있다면)와 '그래도 나가면 사라져요' 가 본문이다. 찾은 글은 어디에도 없다."""
        secret, photos = failure.kind == "keyshape", failure.code == PHOTO_SAVE_CODE
        reason = "\n".join(line for line in (failure.user_message, failure.advice) if line)
        if after is None:
            if not secret:
                return None
            return {"title": T["drf_savefail_secret_title"], "body": reason, "ok": T["drf_savefail_secret_ok"], "cancel": None}
        closing = after[0] == "close"
        if photos:                                                                   # 글은 저장했고 사진 정보만 못 저장했다 — 그래도 나가면 고친 사진 정보가 사라진다(단추도 글은 저장됐음을 숨기지 않는다)
            return {"title": T["pho_savefail_leave_title"], "body": reason + "\n\n" + T["pho_savefail_leave_tail"], "ok": T["pho_choice_discard_close" if closing else "pho_choice_discard_leave"],
                    "cancel": T["drf_choice_stay"], "after": after}
        return {"title": T["drf_savefail_secret_title" if secret else "drf_savefail_leave_title"], "body": reason + "\n\n" + T["drf_savefail_leave_tail"],
                "ok": T["drf_choice_discard_close" if closing else "drf_choice_discard_leave"], "cancel": T["drf_choice_stay"], "after": after}

    # ---- 저장한 초안 목록 ----
    def start_list(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """저장한 초안 목록을 읽는다(읽기뿐). `(상태, 작업)`: `unavailable`(저장 기능이 없다) · `busy` · `started`."""
        if not self.can_save:
            return "unavailable", None
        if self.store_busy:
            return "busy", None
        provider = self.provider
        job = self._start_store("list", lambda progress, cancelled: provider.list_saved(progress, cancelled), {"on_progress": on_progress, "on_done": on_done, "on_error": on_error, "on_cancel": on_cancel})
        if job is None:
            return "busy", None
        if self.listing is None or self.list_state == "error":
            self.list_state = "loading"
        return "started", job

    def apply_listing(self, listing):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "list":
            return False
        self.listing, self.list_state, self.list_failure = listing, "ok", None
        return True

    def apply_list_failed(self, failure):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "list":
            return False
        self.list_state, self.list_failure = "error", failure
        return True

    # ---- 저장한 초안 열기 ----
    def start_open_saved(self, draft_id, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """저장한 초안을 연다(읽기뿐). 고친 내용이 있는 초안이 열려 있으면 열지 않는다(`unconfirmed` — 부른 쪽이 먼저 `leave_dialog` 를 거친다). `(상태, 작업)`: `unavailable` · `unconfirmed` · `busy` · `started`."""
        if not self.can_save or not isinstance(draft_id, str):
            return "unavailable", None
        if self.result is not None and self.has_unsaved():
            return "unconfirmed", None
        if self.store_busy:
            return "busy", None
        provider = self.provider
        job = self._start_store("open", lambda progress, cancelled: provider.open_saved(draft_id, progress, cancelled), {"on_progress": on_progress, "on_done": on_done, "on_error": on_error, "on_cancel": on_cancel},
                                draft_id=draft_id)
        if job is None:
            return "busy", None
        self.opening, self.state = draft_id, "loading"
        self.list_notice = None
        return "started", job

    def apply_opened(self, opened):
        """저장한 초안을 열었다 — 편집기에는 **저장한 제목·본문이 글자 그대로** 들어가고, 이어진 후보가 있으면 `다시 만들기` 도 쓸 수 있다(없으면 안내만 하고 글은 그대로 연다)."""
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "open":
            return False
        result = opened.result
        names = dict(result.blog_names)
        self._clear_draft(keep_active=True)                                 # 진행 중인 크루 요청은 이어서 지켜본다(D-1206)
        self.target = (DraftTarget(result.candidate_id, rules.shown(opened.topic, 80), result.blog, _blog_label(result.blog, names, empty=""), False, bool(result.sample))
                       if opened.candidate == "found" else None)
        self.result = result
        self.style_profile = getattr(result, "style_profile", None)                 # 레퍼런스 문체 프로필 — 있으면 초안 문체 점검을 보여 준다(D-1216)
        self.title, self.body = opened.title, opened.body
        self.blog, self.post_type = result.blog, opened.post_type_choice
        self.fields = {name: value for name, value in dict(result.options or {}).items() if name in dict(rules.OPTION_FIELDS) and isinstance(value, str)}
        self.saved_id, self.saved_rev, self.saved_at = opened.draft_id, opened.revision, opened.updated_at
        self.saved_snapshot = (opened.title, opened.body)
        self.opened_saved = True
        self.state, self.failure, self.pending = "normal", None, None
        notes = ([T["drf_open_nocandidate"]] if opened.candidate != "found" else []) + ([T["drf_open_context_problem"]] if opened.context_problem else [])
        state = getattr(opened, "photos_state", "none")
        manifest = getattr(opened, "photos", None)
        self.photos_state, self.photos_trash = state, bool(getattr(opened, "photos_trash", False))
        if state == "ok" and manifest is not None:
            self.photos.load(manifest)
            self.photos_baseline = manifest
            self.made_photos = self._photos_to_place() or ()                    # 연 초안의 본문이 어떤 사진으로 만들어졌는지는 모른다 — 연 순간의 사진과 같다고 본다(그 뒤 바꾸면 알린다)
        notes += [T["pho_open_broken"]] if state == "broken" else ([T["pho_open_unreadable"]] if state == "unreadable" else [])
        self.notice = ("info", " ".join(notes)) if notes else None
        return True

    def apply_open_failed(self, failure):
        """열지 못했다 → 종류(`notfound`·`corrupt` …) — 목록으로 돌아가 위에 알림 한 줄을 둔다(다른 저장한 초안은 그대로 열 수 있다). 파일은 고치거나 지우지 않았다."""
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "open":
            return "left"
        self.opening = None
        self.state = "empty" if self.result is None else "normal"
        kind = failure.kind if isinstance(failure, DraftFailure) else "other"
        self.list_notice = ("error", T[{"notfound": "drf_openfail_notfound", "corrupt": "drf_openfail_corrupt", "record": "drf_openfail_corrupt"}.get(kind, "drf_openfail_other")])
        return kind

    # ---- 저장한 초안 지우기(확인창이 먼저) ----
    def delete_dialog(self, draft_id):
        """`지우기` 를 눌렀다 — 확인창의 글(처음 포커스는 취소). 목록에 없는 번호면 None."""
        listing = self.listing
        row = next((item for item in (listing.rows if listing else ()) if item.draft_id == draft_id), None)
        unreadable = draft_id in (listing.unreadable if listing else ())
        if row is None and not unreadable:
            return None
        self.delete_asked = draft_id
        body = T["drf_delete_body"].format(title=rules.shown(row.title, 60) or T["drf_saved_no_title"]) if row is not None else T["drf_delete_unreadable_body"].format(number=draft_id[:11])
        return {"title": T["drf_delete_title"], "body": body, "ok": T["drf_delete_ok"], "cancel": T["drf_cancel"]}

    def discard_delete(self):
        self.delete_asked = None

    @blocked_while_restoring
    def start_delete(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """확인창에서 `지우기` 를 눌렀다 — 확인창을 보이지 않았으면 아무것도 하지 않는다(`unconfirmed`). 지우기 직전 상태는 서비스가 백업해 둔다. `(상태, 작업)`: `unconfirmed` · `busy` · `started`."""
        draft_id = self.delete_asked
        if draft_id is None or not self.can_save:
            return "unconfirmed", None
        if self.store_busy:
            return "busy", None
        provider = self.provider
        job = self._start_store("delete", lambda progress, cancelled: provider.delete_saved(draft_id, progress, cancelled), {"on_progress": on_progress, "on_done": on_done, "on_error": on_error, "on_cancel": on_cancel},
                                draft_id=draft_id)
        if job is None:
            return "busy", None
        self.delete_asked = None
        return "started", job

    def apply_deleted(self, outcome):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "delete":
            return False
        photos = getattr(outcome, "photos", "none")
        text = T["drf_deleted_notice"] + (" " + T["pho_deleted_trash"] if photos == "trash" else (" " + T["pho_deleted_trash_fail"] if photos == "failed" else ""))
        self.list_notice = ("error" if photos == "failed" else "ok", text)
        return True

    def apply_delete_failed(self, failure):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "delete":
            return False
        self.list_notice = ("error", T["drf_deletefail"])
        return True

    # ---- 사진 정보 되돌리기·사본 비우기(운영자 확인 024) — 저장한 초안을 지울 때 사진 정보가 되돌릴 사본으로 남는다. 모두 작업 스레드에서 서비스가 하고 한 번에 하나만 돈다 ----
    def _photos_to_place(self):
        """본문에 넣을 사진 — 확정한 사진만, 경로·파일 이름 없이(`draft_inputs`). 사진 정보 검사(키·토큰 모양)가 막으면 None."""
        from ...content.photo_manifest import draft_inputs                       # 무거운 모듈은 쓰는 함수 안에서 늦게 가져온다(이 파일의 규칙)
        try:
            return draft_inputs(self.photos.manifest)
        except AppError:
            return None

    def photos_card(self):
        """오른쪽 '사진' 카드 — 사진 목록의 카드에 '고쳤는데 저장 안 함' 안내와 되돌릴 사본의 단추(되돌리기·비우기)를 더한다. 사진이 있으면 되돌리기는 꺼진다(지금 사진을 덮어쓰지 않는다)."""
        trash = self.can_save and self.saved_id is not None and self.photos_trash
        card = self.photos.card(unsaved=self.photos_unsaved(), trash=trash)
        if self.result is not None and self.photos_lost():                              # 저장할 수 없는 상태 — 카드가 '저장되지 않아요' 를 지속 안내로 말한다(깨짐·못 엶 상태별 문장)
            card["unsaved"] = T["pho_card_lost_broken" if self.photos_state == "broken" else "pho_card_lost_unreadable"]
        current = self._photos_to_place() if self.result is not None else None
        card["remake"] = T["pho_card_remake"] if current is not None and current != self.made_photos else ""          # 만든 뒤 확정한 사진·자리·글이 바뀌었다 — 본문은 몰래 고치지 않는다
        card["request"] = self.image_request.card(allow=self._image_allow(), retry_ready=self.image_retry_ready())      # 크루에 이미지 요청 — 상태 한 줄·실패 원인·단추·꺼진 까닭
        if card["trash"] is not None:
            savable = self.photos_savable()
            card["trash"] = dict(card["trash"], restore_enabled=self.photos.count == 0 and not self.store_busy and savable, clear_enabled=not self.store_busy)
            if not savable:                                                          # 저장해 둔 사진 정보 파일이 깨졌거나 못 열렸다 — 되돌리기는 그 파일 때문에 늘 거절된다(서비스의 안전한 거절): 켜 두지 않고 까닭을 사실대로 말한다(검증 S PS-13)
                card["trash"]["restore_note"] = T["pho_restore_blocked_file"]
        card["preview"] = self.preview_vm()                                          # 미리보기 문서 저장(사진 포함 HTML — 네이버 임시저장 없음, D-1215)
        return card

    def start_restore_photos(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """`사진 정보 되돌리기` — 되돌릴 사본을 사진 정보로 되돌린다. `(상태, 작업)`: `unavailable`(되돌릴 사본이 없거나 저장한 초안이 아니다) · `occupied`(지금 사진이 있다 — 덮어쓰지 않는다) · `busy` · `started`."""
        if not (self.can_save and self.result is not None and self.saved_id is not None and self.photos_trash):
            return "unavailable", None
        if self.photos.count:
            return "occupied", None
        if self.store_busy:
            return "busy", None
        draft_id, provider = self.saved_id, self.provider
        job = self._start_store("restore_photos", lambda progress, cancelled: provider.restore_photos(draft_id, progress, cancelled), {"on_progress": on_progress, "on_done": on_done, "on_error": on_error, "on_cancel": on_cancel},
                                draft_id=draft_id)
        return ("started", job) if job is not None else ("busy", None)

    def apply_photos_restored(self, outcome):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "restore_photos" or self.result is None or self.saved_id != pending.get("draft_id"):
            return False
        self.photos.load(outcome.manifest)
        self.photos_baseline, self.photos_trash, self.photos_state = outcome.manifest, False, "ok"
        from ...content import photo_manifest as pm                              # 무거운 모듈은 쓰는 함수 안에서 늦게 가져온다(이 파일의 규칙)
        if pm.placeholder_report(self.photos.manifest, self.body).ok:              # 본문에 이미 그 사진들의 자리가 있고 어긋남이 없다 — 열 때와 같은 규칙으로 '본문을 만든 사진' 으로 본다(어긋나면 그대로 둬 '다시 만들기' 안내가 남는다, 검증 Q PQ-3)
            self.made_photos = self._photos_to_place() or ()
        self.notice = ("ok", T["pho_restored_notice"])
        return True

    def apply_restore_photos_failed(self, failure):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "restore_photos" or self.result is None:
            return "left"
        kind = failure.kind if isinstance(failure, DraftFailure) else "other"
        if kind == "notfound":
            self.photos_trash = False                         # 사본이 이미 없다 — 단추도 거둔다
        self.notice = ("error", failure.user_message if isinstance(failure, DraftFailure) else T["pho_restore_fail"])
        return kind

    def trash_clear_dialog(self):
        """`사진 정보 사본 비우기` 확인창의 글 — 사본이 없으면 None. 비우면 되돌릴 수 없다(사진 파일은 그대로)."""
        if not (self.can_save and self.saved_id is not None and self.photos_trash):
            return None
        self.trash_asked = True
        return {"title": T["pho_trash_clear_btn"], "body": T["pho_trash_clear_ask"], "ok": T["pho_trash_clear_yes"], "cancel": T["pho_trash_clear_no"]}

    def discard_trash_clear(self):
        self.trash_asked = False

    def start_clear_trash(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """확인창에서 `사본 비우기` 를 눌렀다 — 확인창을 보이지 않았으면 아무것도 하지 않는다(`unconfirmed`). `(상태, 작업)`: `unconfirmed` · `busy` · `started`."""
        if not self.trash_asked or self.saved_id is None or not self.photos_trash or not self.can_save:
            return "unconfirmed", None
        if self.store_busy:
            return "busy", None
        draft_id, provider = self.saved_id, self.provider
        job = self._start_store("clear_photos_trash", lambda progress, cancelled: provider.clear_photos_trash(draft_id, progress, cancelled), {"on_progress": on_progress, "on_done": on_done, "on_error": on_error, "on_cancel": on_cancel},
                                draft_id=draft_id)
        if job is None:
            return "busy", None
        self.trash_asked = False
        return "started", job

    def apply_trash_cleared(self, outcome):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "clear_photos_trash" or self.result is None or self.saved_id != pending.get("draft_id"):
            return False
        self.photos_trash = False
        self.notice = ("ok", T["pho_trash_cleared_notice"])
        return True

    def apply_clear_trash_failed(self, failure):
        pending, self.store_pending = self.store_pending, None
        if pending is None or pending.get("op") != "clear_photos_trash" or self.result is None:
            return "left"
        kind = failure.kind if isinstance(failure, DraftFailure) else "other"
        if kind == "notfound":
            self.photos_trash = False
        self.notice = ("error", T["pho_trash_clear_fail"])
        return kind

    # ---- 미리보기 문서 저장(테스트 단계) — 네이버 임시저장 없이 사진을 포함한 초안을 한 파일 HTML 문서로 저장한다(D-1215) ----
    def preview_vm(self):
        """`미리보기 문서 저장` 단추 — 초안이 있고 만드는·저장하는 중이 아니며 저장할 수 있는 공급자일 때 켜진다."""
        has = self.result is not None and self.state == "normal"
        busy = self.preview_pending is not None or self.store_busy or self.busy or self.locked
        enabled = bool(has and not busy and getattr(self.provider, "previewing", False))
        why = "" if enabled else (T["drf_preview_doc_busy"] if has else T["drf_preview_doc_why"])
        return {"text": T["drf_preview_doc"], "a11y": T["drf_preview_doc_a11y"], "note": T["drf_preview_doc_note"], "enabled": enabled, "why": why}

    def _preview_ready(self):
        return (self.result is not None and self.state == "normal" and not self.busy and not self.store_busy and not self.locked
                and self.preview_pending is None and bool(getattr(self.provider, "previewing", False)))

    def start_preview_document(self, folder="", on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """`미리보기 문서 저장` — 지금 편집기의 제목·본문·태그와 첨부한 사진을 작업 스레드에서 HTML 문서로 저장한다. `(상태, 작업)`: `unavailable`·`busy`·`started`.
        저장 직전에 키·토큰 모양과 폴더를 서비스가 다시 검사한다(이 함수는 파일을 만지지 않는다)."""
        if not self._preview_ready():
            return "unavailable", None
        body = self.draft_body()
        tags = tuple(getattr(body, "tags", ()) or ()) if body is not None else ()
        request = PreviewRequest(self.title, self.body, tags, self.photos.manifest, folder if isinstance(folder, str) else "")
        provider = self.provider
        self.preview_pending = {"request": request}
        job = self.runner.start(PREVIEW_KEY, lambda progress, cancelled: provider.preview_document(request, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.preview_pending = None
            return "busy", None
        self.notice = ("info", T["drf_preview_doc_saving"])
        return "started", job

    def apply_preview_saved(self, outcome):
        """미리보기 문서를 저장했다 → `saved`·`failed`(답 모양이 틀렸다)·`left`. 알림 한 줄에 파일 이름·사진 수·폴더와 넣지 못한 사진 번호를 적는다."""
        pending, self.preview_pending = self.preview_pending, None
        if pending is None or self.result is None:
            return "left"
        name = getattr(outcome, "file_name", "")
        if not isinstance(name, str) or not name:
            self.notice = ("error", T["drf_preview_doc_fail"])
            return "failed"
        embedded = getattr(outcome, "embedded", 0)
        folder = getattr(outcome, "folder", "") or ""
        text = T["drf_preview_doc_saved"].format(name=name, n=embedded if isinstance(embedded, int) else 0, folder=folder)
        skipped = tuple(number for number in (getattr(outcome, "skipped", ()) or ()) if isinstance(number, int))
        if skipped:
            text += " " + T["drf_preview_doc_skipped"].format(numbers=", ".join(str(number) for number in skipped))
        self.notice = ("ok", text)
        self._note_style_after_save()                                                # 미리보기 저장은 그대로 두고 문체 점검의 보완할 곳 수만 덧붙인다(비차단, D-1216)
        return "saved"

    def apply_preview_failed(self, failure):
        """미리보기 문서를 저장하지 못했다 — 서비스가 정한 고정 문장만 알리고 다시 시도할 수 있게 둔다."""
        pending, self.preview_pending = self.preview_pending, None
        if pending is None:
            return "left"
        message = getattr(failure, "user_message", "") or T["drf_preview_doc_fail"]
        self.notice = ("error", message)
        return getattr(failure, "kind", "other")

    def apply_preview_cancelled(self):
        """미리보기 문서 저장을 그만뒀다 — 도는 표시를 거두고 알린다."""
        op = self.preview_pending is not None
        self.preview_pending = None
        if op:
            self.notice = ("info", T["drf_preview_doc_cancelled"])
        return "cancelled"

    # ---- 크루에 이미지 요청(2단계 초안 작성) — 로컬 요청 폴더로 크루에 맡기고(네트워크 0) 받은 그림을 사진 정리에 넣는다(확인은 사용자가) ----
    def _image_allow(self):
        """지금 크루 이미지 요청 확인 창을 열 수 있는가 — 초안이 있고, 만드는 중이 아니며, 저장 작업에 잠기지 않았다."""
        return self.result is not None and self.state == "normal" and not self.busy and not self.locked

    def _image_headings(self):
        """지금 초안 본문의 소제목들(비어 있지 않은 것, 처음 12개, 60자 이하) — 저장해 연 초안은 블록 구조가 없어 빈 목록이다(대표 그림만 요청)."""
        body = self.draft_body()
        blocks = getattr(body, "blocks", None) if body is not None else None
        if not blocks:
            return ()
        found = []
        for block in blocks:
            heading = getattr(block, "heading", "")
            if isinstance(heading, str) and heading.strip() and heading not in found and len(heading) <= 60:
                found.append(heading)
            if len(found) >= 12:
                break
        return tuple(found)

    def image_request_dialog(self):
        """`크루에 이미지 요청` 단추 — 확인 창을 열고 뷰모델을 돌려준다(초안이 없으면 None). 스타일 칩·소제목 고르기(최대 2장)·장수·단추 글."""
        if self.result is None or self.state != "normal":
            return None
        if not self.image_request.asking:
            self.image_request.reset_ask(self._image_headings())
        return self.image_request.dialog()

    def image_request_dialog_vm(self):
        """열려 있는 확인 창의 뷰모델(열려 있지 않으면 None) — 칩·체크를 누른 뒤 그 자리에서 맞춘다."""
        return self.image_request.dialog()

    def image_request_set_preset(self, preset):
        return self.image_request.set_preset(preset)

    def image_request_toggle_heading(self, index):
        return self.image_request.toggle_heading(index)

    def image_request_cancel(self):
        self.image_request.close_ask()
        return "closed"

    def _image_spec(self):
        """확인 창에서 고른 값과 지금 편집 중인 글 → `ImageRequestSpec`(확인 창이 닫혀 있으면 None)."""
        body = self.result.body if self.result is not None else None
        preset, chosen = self.image_request.selection()
        if body is None or preset is None:
            return None
        title = self.title or getattr(body, "selected_title", "") or getattr(body, "topic", "")
        keywords = []
        for value in (*getattr(body, "core_keywords", ()), *getattr(body, "sub_keywords", ())):
            if isinstance(value, str) and value.strip() and value not in keywords:
                keywords.append(value)
            if len(keywords) >= 8:
                break
        tone = getattr(body, "style", "") or "haeyo"
        return ImageRequestSpec(self.saved_id or "", title, getattr(body, "summary", "") or "", self._image_headings(), chosen, preset, tone if tone in ("haeyo", "hapsyo") else "haeyo",
                                self.blog or getattr(self.result, "blog", "") or "", getattr(self.result, "post_type", "") or getattr(body, "post_type", "") or "", tuple(keywords))

    def start_image_request(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """확인 창에서 `요청 보내기` — 요청 파일을 작업 스레드에서 쓴다 → `(상태, 작업)`: `unavailable`·`unconfirmed`·`busy`·`started`. 대기·진행 중이면 새 요청을 막는다."""
        if self.result is None or self.state != "normal":
            return "unavailable", None
        if not self.image_request.asking:
            return "unconfirmed", None
        if self.image_request.active or self.runner.running(IMAGE_REQUEST_KEY):
            return "busy", None
        spec = self._image_spec()
        if spec is None:
            return "unavailable", None
        provider = self.provider
        self.image_spec = spec                              # 같은 초안의 같은 값으로 바로 다시 보낼 수 있게 기억한다
        self.image_pending = {"op": "create", "draft_id": spec.draft_id}
        job = self.runner.start(IMAGE_REQUEST_KEY, lambda progress, cancelled: provider.create_image_request(spec, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.image_pending = None
            return "busy", None
        self.image_request.close_ask()
        return "started", job

    def image_retry_ready(self):
        """지금 같은 초안에서 바로 다시 보낼 수 있는가 — 보낸 적(또는 되살린) 요청 값이 있고, 새 요청을 보낼 수 있는 상태다."""
        if self.result is None or self.state != "normal" or self.busy or self.locked:
            return False
        if self.image_request.active or self.runner.running(IMAGE_REQUEST_KEY):
            return False
        return isinstance(self.image_request.request, dict) or self.image_spec is not None

    def start_image_request_retry(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """`바로 다시 시도` — 확인 창 없이 같은 초안의 같은 값(그림 스타일·소제목·글 내용)으로 새 이미지 요청을 보낸다 → `(상태, 작업)`: `unavailable`·`busy`·`started`.
        보낸 요청이 있으면 그 요청을 그대로 다시 보내고(서버가 새 요청 번호 = 새 폴더를 만든다), 보내다 실패해 요청이 없으면 기억해 둔 값으로 새 요청을 만든다."""
        if self.result is None or self.state != "normal":
            return "unavailable", None
        if self.image_request.active or self.runner.running(IMAGE_REQUEST_KEY):
            return "busy", None
        request, spec = self.image_request.request, self.image_spec
        provider = self.provider
        if isinstance(request, dict):
            draft_id = request.get("draft_id", "")
            job = self.runner.start(IMAGE_REQUEST_KEY, lambda progress, cancelled: provider.retry_image_request(request, progress, cancelled),
                                    on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        elif spec is not None:
            draft_id = getattr(spec, "draft_id", "") or ""
            job = self.runner.start(IMAGE_REQUEST_KEY, lambda progress, cancelled: provider.create_image_request(spec, progress, cancelled),
                                    on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        else:
            return "unavailable", None
        if job is None:
            return "busy", None
        self.image_pending = {"op": "create", "draft_id": draft_id}
        self.image_request.close_ask()
        return "started", job

    def can_poll_image_request(self):
        """지금 상태를 확인할 수 있는가 — 대기·진행 중이고 그 작업이 돌고 있지 않다(화면을 떠나 초안이 비어도 계속 확인한다, D-1206)."""
        return self.image_request.active and not self.runner.running(IMAGE_REQUEST_KEY)

    def start_image_request_check(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """보낸 요청의 상태를 작업 스레드에서 확인한다(읽기뿐) → `(상태, 작업)`: `unavailable`·`busy`·`started`."""
        if not self.can_poll_image_request():
            return "unavailable", None
        request_id, request = self.image_request.request_id, self.image_request.request
        if not request_id or not isinstance(request, dict):
            return "unavailable", None
        provider = self.provider
        self.image_pending = {"op": "check", "request_id": request_id}
        job = self.runner.start(IMAGE_REQUEST_KEY, lambda progress, cancelled: provider.check_image_request(request_id, request, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.image_pending = None
            return "busy", None
        return "started", job

    def start_image_request_import(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """완료된 결과의 그림 파일을 작업 스레드에서 다시 검증해 가져온다 → `(상태, 작업)`: `unavailable`·`busy`·`started`."""
        if self.image_request.state != "completed" or self.runner.running(IMAGE_REQUEST_KEY):
            return "unavailable", None
        request_id, request = self.image_request.request_id, self.image_request.request
        if not request_id or not isinstance(request, dict):
            return "unavailable", None
        provider = self.provider
        self.image_pending = {"op": "import", "request_id": request_id}
        job = self.runner.start(IMAGE_REQUEST_KEY, lambda progress, cancelled: provider.import_image_request(request_id, request, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.image_pending = None
            return "busy", None
        return "started", job

    def start_image_request_restore(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """저장한 초안을 열었을 때 — 같은 초안 번호의 가장 새 요청을 작업 스레드에서 찾는다(읽기뿐) → `(상태, 작업)`."""
        if not self.can_save or not self.saved_id or self.result is None or self.state != "normal" or self.runner.running(IMAGE_REQUEST_KEY):
            return "unavailable", None
        draft_id, provider = self.saved_id, self.provider
        self.image_pending = {"op": "restore", "draft_id": draft_id}
        job = self.runner.start(IMAGE_REQUEST_KEY, lambda progress, cancelled: provider.restore_image_request(draft_id, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.image_pending = None
            return "busy", None
        return "started", job

    def start_image_request_switch(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """`이 폴더로 바꾸기` — 사용자가 누르면 제안받은 대체 폴더를 설정에 저장한다(자동 뎮어쓰기 금지) → `(상태, 작업)`: `unavailable`·`busy`·`started`."""
        fix = self.image_request.root_fix
        if not fix or self.runner.running(IMAGE_REQUEST_KEY):
            return "unavailable", None
        provider = self.provider
        self.image_pending = {"op": "switch", "path": fix}
        job = self.runner.start(IMAGE_REQUEST_KEY, lambda progress, cancelled: provider.switch_image_request_root(fix, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.image_pending = None
            return "busy", None
        return "started", job

    def apply_image_request_result(self, result):
        """크루 이미지 요청 작업의 답 → `poll`(계속 확인)·`import`(가져오기 시작)·`done`·`failed`·`left`(그 사이 떠났다)."""
        pending, self.image_pending = self.image_pending, None
        if pending is None:
            return "left"
        op = pending.get("op")
        if op == "create":
            request = getattr(result, "request", None)
            if not isinstance(request, dict):
                self.image_request.send_failed()
                self.notice = ("error", T["pho_crew_send_failed"])
                return "failed"
            if request.get("draft_id") != pending.get("draft_id"):
                return "left"
            self.image_request.remember(request)
            self.notice = ("info", T["pho_crew_queued"])
            return "poll"
        if op == "check":
            if getattr(result, "request_id", "") != self.image_request.request_id:
                return "left"
            state = str(getattr(result, "state", "invalid"))
            if self.image_request.apply_state(state, getattr(result, "failure", None)) != "ok":
                return "left"
            if state == "completed":
                return "import"
            if state in ("queued", "in_progress"):
                return "poll"
            self.notice = ("error", T["pho_crew_unverified"]) if state == "invalid" else None
            return "done"
        if op == "import":
            if self.image_request.request_id != pending.get("request_id"):
                return "left"
            files = tuple(getattr(result, "files", ()) or ())
            entries = [(item.path, "도입" if item.slot == "thumb" else item.heading, item.alt) for item in files]
            added, refused = self.photos.add_requested(entries)
            self.image_request.apply_import(added, refused)
            self.notice = ("ok" if added else "error", self.image_request.status_text())
            return "done"
        if op == "restore":
            if result is None or self.saved_id != pending.get("draft_id"):
                return "done"
            request = getattr(result, "request", None)
            if not isinstance(request, dict) or request.get("draft_id") != self.saved_id:
                return "done"
            self.image_request.remember(request)
            state = str(getattr(result, "state", "queued"))
            if self.image_request.apply_state(state, getattr(result, "failure", None)) != "ok":
                return "done"
            if state == "completed":
                return "import"
            return "poll" if state in ("queued", "in_progress") else "done"
        if op == "switch":
            chosen = result if isinstance(result, str) else ""
            if not chosen or chosen != pending.get("path"):
                return "left"
            self.image_request.clear_root_fix()
            self.notice = ("ok", T["pho_crew_fix_done"].format(path=chosen))
            return "done"
        return "left"

    def apply_image_request_error(self, failure):
        """크루 이미지 요청 작업이 실패했다 — 고정 문장만 알리고 다시 시도할 수 있게 둔다 → `failed`·`left`.
        요청 폴더를 쓸 수 없어 실패했으면(대체 폴더 `suggestion` 가 실려 왔다) 사용자가 바꿀 수 있는 폴더와 안내를 카드에 남긴다 — 설정은 사용자가 누를 때만 바뀐다."""
        pending, self.image_pending = self.image_pending, None
        if pending is None:
            return "left"
        op = pending.get("op")
        message = getattr(failure, "user_message", "") or T["pho_crew_send_failed"]
        suggestion = getattr(failure, "suggestion", "")
        suggestion = suggestion if isinstance(suggestion, str) else ""
        if op == "create":
            self.image_request.send_failed()
            if suggestion:
                self.image_request.offer_root_fix(suggestion, message)
        elif op == "check":
            if suggestion:
                self.image_request.send_failed()
                self.image_request.offer_root_fix(suggestion, message)
        elif op == "restore":
            if suggestion:
                self.image_request.offer_root_fix(suggestion, message)
        elif op == "import":
            self.image_request.apply_state("invalid")
            if suggestion:
                self.image_request.offer_root_fix(suggestion, message)
        cause = getattr(failure, "cause", None)
        if cause:
            self.image_request.note_failure(cause)             # 실패 단계·오류 종류·시각만 남긴 기록(비밀값·글·경로 없다)
        self.notice = ("error", message)
        return "failed"

    def apply_image_request_cancelled(self):
        op = (self.image_pending or {}).get("op")
        self.image_pending = None
        if op == "create":
            self.image_request.send_failed()
        return "cancelled"

    def image_request_dismiss(self):
        """시간이 지난 이미지 요청 상태를 치운다(닫기, D-1206) → `ok`·`refused`."""
        if self.image_request.state != "timeout":
            return "refused"
        self.image_request.send_failed()
        return "ok"

    # ---- 쇼츠로 보내기(② 초안 작성) — 로컬 요청 폴더로 제목·본문·확인한 사진을 보내고(네트워크 0) 결과 상태만 읽는다 ----
    def _shorts_allow(self):
        """지금 쇼츠로 보낼 수 있는 상태인가 — 초안이 있고, 만드는 중이 아니며, 저장 작업에 잠기지 않았다."""
        return self.result is not None and self.state == "normal" and not self.busy and not self.locked

    def _shorts_title(self):
        """쇼츠 요청에 실을 제목 — 지금 편집기의 제목, 비면 만든 초안의 제목·주제."""
        body = self.result.body if self.result is not None else None
        return self.title or getattr(body, "selected_title", "") or getattr(body, "topic", "") or ""

    def _shorts_materials(self):
        """함께 보낼 사진 — `확인했어요` 를 켠 사진의 절대 경로만 순서대로, 겹침 없이, 최대 20장."""
        paths, seen = [], set()
        for item in self.photos.manifest.photos:
            if item.confirmed_by_user and item.local_path and item.local_path not in seen:
                seen.add(item.local_path)
                paths.append(item.local_path)
            if len(paths) >= 20:
                break
        return tuple(paths)

    def _shorts_preview(self):
        """지금 본문으로 보낼 수 있는지 — `{"sentences", "texts", "assets"}` 또는 None(본문이 세 문장보다 짧다). 파일은 쓰지 않는다."""
        from ...content import shorts_request as sr
        if self.result is None:
            return None
        try:
            texts = sr.script_from_body(self.body, title=self._shorts_title())
        except AppError:
            return None
        return {"sentences": len(texts), "texts": tuple(texts), "assets": len(self._shorts_materials())}

    def shorts_card(self):
        """오른쪽 `쇼츠로 보내기` 카드 뷰모델."""
        return self.shorts.card(allow=self._shorts_allow(), ready=self._shorts_preview() is not None)

    def shorts_dialog(self):
        """`쇼츠로 보내기` 단추 — 확인 창을 열고 뷰모델을 돌려준다(초안이 없거나 본문이 짧으면 None)."""
        if not self._shorts_allow():
            return None
        preview = self._shorts_preview()
        if preview is None:
            self.notice = ("error", T["shorts_need_more"])
            return None
        if not self.shorts.asking:
            self.shorts.reset_ask(preview)
        return self.shorts.dialog()

    def shorts_cancel(self):
        self.shorts.close_ask()
        return "closed"

    def shorts_toggle(self, index, checked):
        """확인 창의 대본 문장 하나를 포함/제외로 바꾼다 → 지금 확인 창 뷰모델(창이 닫혀 있으면 None)."""
        if not self.shorts.asking:
            return None
        return self.shorts.toggle_ask(index, checked)

    def _shorts_spec(self):
        """확인 창에서 보낼 값 — 지금 편집기의 제목·본문, 확인한 사진 경로들, 고른 문장 번호(확인 창이 닫혀 있으면 None)."""
        body = self.result.body if self.result is not None else None
        if body is None or not self.shorts.asking:
            return None
        return ShortsSpec(self.saved_id or "", self._shorts_title(), self.body, self._shorts_materials(), self.shorts.ask_selected())

    def start_shorts_request(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """확인 창에서 `보내기` — 요청 파일을 작업 스레드에서 쓴다 → `(상태, 작업)`: `unavailable`·`unconfirmed`·`busy`·`started`. 대기·진행 중이면 새 요청을 막는다."""
        if not self._shorts_allow():
            return "unavailable", None
        if not self.shorts.asking:
            return "unconfirmed", None
        if not self.shorts.can_send():
            self.notice = ("error", T["shorts_select_min"])
            return "unconfirmed", None
        if self.shorts.active or self.runner.running(SHORTS_KEY):
            return "busy", None
        spec = self._shorts_spec()
        if spec is None:
            return "unavailable", None
        provider = self.provider
        self.shorts_pending = {"op": "create", "draft_id": spec.draft_id}
        job = self.runner.start(SHORTS_KEY, lambda progress, cancelled: provider.create_shorts_request(spec, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.shorts_pending = None
            return "busy", None
        self.shorts.close_ask()
        return "started", job

    def can_poll_shorts(self):
        """지금 상태를 확인할 수 있는가 — 대기·진행 중이고 그 작업이 돌고 있지 않다(화면을 떠나 초안이 비어도 계속 확인한다, D-1206)."""
        return self.shorts.active and not self.runner.running(SHORTS_KEY)

    def start_shorts_check(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """보낸 쇼츠 요청의 상태를 작업 스레드에서 확인한다(읽기뿐) → `(상태, 작업)`: `unavailable`·`busy`·`started`."""
        if not self.can_poll_shorts():
            return "unavailable", None
        request_id, request = self.shorts.request_id, self.shorts.request
        if not request_id or not isinstance(request, dict):
            return "unavailable", None
        provider = self.provider
        self.shorts_pending = {"op": "check", "request_id": request_id}
        job = self.runner.start(SHORTS_KEY, lambda progress, cancelled: provider.check_shorts_request(request_id, request, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.shorts_pending = None
            return "busy", None
        return "started", job

    def _shorts_request_present(self):
        return bool(self.shorts.request_id) and isinstance(self.shorts.request, dict)

    def start_shorts_verify(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """완료된 쇼츠 영상 파일을 다시 검증한다(읽기뿐, D-1206) → `(상태, 작업)`."""
        return self._start_shorts_output("verify", on_progress, on_done, on_error, on_cancel)

    def start_shorts_open(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """`완성 영상 열기` — 여는 직전에 파일을 다시 검증한다(바꿔치기·없어짐을 막는다, D-1206) → `(상태, 작업)`."""
        return self._start_shorts_output("open", on_progress, on_done, on_error, on_cancel)

    def _start_shorts_output(self, op, on_progress, on_done, on_error, on_cancel):
        if self.shorts.state != "completed" or not self._shorts_request_present() or self.runner.running(SHORTS_KEY):
            return "unavailable", None
        request_id, request = self.shorts.request_id, self.shorts.request
        provider = self.provider
        self.shorts_pending = {"op": op, "request_id": request_id}
        job = self.runner.start(SHORTS_KEY, lambda progress, cancelled: provider.verify_shorts_output(request_id, request, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.shorts_pending = None
            return "busy", None
        return "started", job

    def start_shorts_restore(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """앱을 다시 켰을 때 — `pending.json` 이 가리키는 보낸 쇼츠 요청을 찾는다(읽기뿐, D-1206) → `(상태, 작업)`."""
        if self.runner.running(SHORTS_KEY):
            return "unavailable", None
        provider = self.provider
        self.shorts_pending = {"op": "restore"}
        job = self.runner.start(SHORTS_KEY, lambda progress, cancelled: provider.restore_shorts_request(progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.shorts_pending = None
            return "busy", None
        return "started", job

    def start_shorts_dismiss(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """`닫기` — 끝난 쇼츠 요청 상태와 `pending.json` 을 지운다(요청 폴더는 남긴다, D-1206) → `(상태, 작업)`."""
        if self.shorts.state == "idle" or not self._shorts_request_present() or self.runner.running(SHORTS_KEY):
            return "unavailable", None
        provider = self.provider
        self.shorts_pending = {"op": "dismiss"}
        job = self.runner.start(SHORTS_KEY, lambda progress, cancelled: provider.clear_shorts_pending(progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.shorts_pending = None
            return "busy", None
        return "started", job

    def apply_shorts_result(self, result):
        """쇼츠 요청 작업의 답 → `poll`(계속 확인)·`verify`(영상 파일 검증)·`open`(완성 영상 열기)·`done`·`failed`·`left`(그 사이 떠났다)."""
        pending, self.shorts_pending = self.shorts_pending, None
        if pending is None:
            return "left"
        op = pending.get("op")
        if op == "create":
            request = getattr(result, "request", None)
            if not isinstance(request, dict):
                self.shorts.send_failed()
                self.notice = ("error", T["shorts_send_failed"])
                return "failed"
            self.shorts.remember(request)
            self.notice = ("info", T["shorts_queued"])
            return "poll"
        if op == "check":
            if getattr(result, "request_id", "") != self.shorts.request_id:
                return "left"
            state = str(getattr(result, "state", "invalid"))
            if self.shorts.apply_state(state) != "ok":
                return "left"
            if state in ("queued", "in_progress"):
                return "poll"
            if state == "completed":
                return "verify"                                 # 완성 영상 파일을 다시 검증한 뒤에야 `완성 영상 열기` 를 연다(D-1206)
            if state == "invalid":
                self.notice = ("error", T["shorts_unverified"])
            return "done"
        if op in ("verify", "open"):
            if not hasattr(result, "path") or not getattr(result, "path", ""):
                self.shorts.apply_state("invalid")
                self.notice = ("error", T["shorts_output_missing"])
                return "failed"
            self.shorts.apply_output_ready(True)
            self.notice = ("ok", T["shorts_completed_ready"])
            if op == "open":
                self.shorts_open_path = str(result.path)
                return "open"
            return "done"
        if op == "restore":
            if result is None:
                return "done"
            request = getattr(result, "request", None)
            if not isinstance(request, dict):
                return "done"
            self.shorts.remember(request)
            state = str(getattr(result, "state", "queued"))
            if self.shorts.apply_state(state) != "ok":
                return "done"
            if state == "completed":
                return "verify"
            return "poll" if state in ("queued", "in_progress") else "done"
        if op == "dismiss":
            self.shorts.dismiss()
            return "done"
        return "left"

    def apply_shorts_error(self, failure):
        """쇼츠 요청 작업이 실패했다 — 고정 문장만 알리고 다시 시도할 수 있게 둔다 → `failed`·`left`."""
        pending, self.shorts_pending = self.shorts_pending, None
        if pending is None:
            return "left"
        op = pending.get("op") or ""
        message = getattr(failure, "user_message", "") or T["shorts_send_failed"]
        if op == "create":
            self.shorts.send_failed()
        elif op in ("verify", "open"):
            self.shorts.apply_state("invalid")                # 완성됐다던 영상 파일이 없거나 달라졌다 — 다시 보내기만 연다
        elif op == "restore":
            return "left"
        self.notice = ("error", message)
        return "failed"

    def apply_shorts_cancelled(self):
        op = (self.shorts_pending or {}).get("op")
        self.shorts_pending = None
        if op == "create":
            self.shorts.send_failed()
        return "cancelled"

    # ---- 사진으로 글감 만들기(① 주제·레퍼런스) — 로컬 요청 폴더로 크루에 맡기고(네트워크 0) 받은 초안·사진을 ② 초안 작성과 사진 정리에 넣는다(확인은 사용자가) ----
    def photo_draft_card(self):
        """① 화면의 `사진으로 글감 만들기` 카드 뷰모델."""
        return self.photo_draft.card(allow=True)

    def photo_draft_dialog(self, references=None):
        """`사진으로 글감 만들기` 단추 — 확인 창을 열고 뷰모델을 돌려준다. `references` 는 참고 글 보관함의 `(번호, 제목)` 나열이다."""
        if not self.photo_draft.asking:
            self.photo_draft.reset_ask(references or ())
        return self.photo_draft.dialog()

    def photo_draft_dialog_vm(self):
        """열려 있는 확인 창의 뷰모델(열려 있지 않으면 None)."""
        return self.photo_draft.dialog()

    def photo_draft_add_paths(self, paths):
        """확인 창에서 고른 사진 파일들 — 사진 정리와 같은 검사(위치 모양 → inspect → judge → 20MB)로 걸러 8장까지 넣는다 → `(넣은 수, 못 넣은 수)`.
        못 넣은 파일은 이름과 고정 이유만 확인 창에 보인다(경로·글 없음)."""
        board = self.photo_draft
        if not board.asking:
            return 0, 0
        from ...content import photo_manifest as pm
        from . import imagerules as R
        from .photo_rules import BADGE_KEY
        accepted, rejected, seen = [], [], set()
        provider = self.photos.provider
        for path in [path for path in (paths or ()) if isinstance(path, str) and path]:
            name = short_name(path) or T["pho_gate_no_name"]
            if board.count() + len(accepted) >= MAX_PHOTO_DRAFT_PHOTOS:
                rejected.append((name, T["pdr_photos_full"]))
                continue
            reason = ""
            problem = pm.path_problem(path)
            if problem is not None:
                reason = problem
            elif pm.path_key(path) in seen or path in [item["path"] for item in board.ask["photos"]]:
                reason = T["pho_rejected_dup"]
            else:
                try:
                    place, message = provider.inspect(path)              # 읽기 전에 먼저(lstat 뿐) — 링크·폴더·내려받지 않은 파일은 거절한다
                except Exception:
                    place, message = R.UNREADABLE, ""
                if place != R.OK:
                    reason = message or T[BADGE_KEY.get(place, "pho_file_unknown")]
                else:
                    try:
                        verdict = provider.judge(path)
                    except Exception:
                        verdict = None
                    if verdict is None or not verdict.ok:
                        reason = (getattr(verdict, "message", "") if verdict is not None else "") or T["img_local_unreadable"]
            if reason:
                rejected.append((name, reason))
            else:
                accepted.append((path, name))
                seen.add(pm.path_key(path))
        added = board.add_photos(accepted, rejected)
        return added, len(rejected)

    def photo_draft_move(self, index, delta):
        return self.photo_draft.move_photo(index, delta)

    def photo_draft_remove(self, index):
        return self.photo_draft.remove_photo(index)

    def photo_draft_set_title(self, text):
        return self.photo_draft.set_title(text)

    def photo_draft_set_memo(self, text):
        return self.photo_draft.set_memo(text)

    def photo_draft_toggle_ref(self, ref_id):
        return self.photo_draft.toggle_ref(ref_id)

    def photo_draft_cancel(self):
        self.photo_draft.close_ask()
        return "closed"

    def start_photo_draft(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """확인 창에서 `요청 보내기` — 요청 파일을 작업 스레드에서 쓴다 → `(상태, 작업)`: `unconfirmed`·`unready`(사진·제목이 모자라다)·`busy`·`started`. 대기·진행 중이면 새 요청을 막는다."""
        if not self.photo_draft.asking:
            return "unconfirmed", None
        if not self.photo_draft.ready():
            return "unready", None
        if self.photo_draft.active or self.runner.running(PHOTO_DRAFT_KEY):
            return "busy", None
        title, memo, paths, refs = self.photo_draft.selection()
        spec = PhotoDraftSpec(title, memo, tuple(paths), tuple(ref_id for ref_id, _title in refs))
        provider = self.provider
        self.photo_draft_pending = {"op": "create"}
        job = self.runner.start(PHOTO_DRAFT_KEY, lambda progress, cancelled: provider.create_photo_draft(spec, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.photo_draft_pending = None
            return "busy", None
        self.photo_draft.close_ask()
        return "started", job

    def can_poll_photo_draft(self):
        """지금 상태를 확인할 수 있는가 — 대기·진행 중이고 그 작업이 돌고 있지 않다."""
        return self.photo_draft.active and not self.runner.running(PHOTO_DRAFT_KEY)

    def start_photo_draft_check(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """보낸 사진 글감 요청의 상태를 작업 스레드에서 확인한다(읽기뿐) → `(상태, 작업)`: `unavailable`·`busy`·`started`."""
        if not self.can_poll_photo_draft():
            return "unavailable", None
        request_id, request = self.photo_draft.request_id, self.photo_draft.request
        if not request_id or not isinstance(request, dict):
            return "unavailable", None
        provider = self.provider
        self.photo_draft_pending = {"op": "check", "request_id": request_id}
        job = self.runner.start(PHOTO_DRAFT_KEY, lambda progress, cancelled: provider.check_photo_draft(request_id, request, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.photo_draft_pending = None
            return "busy", None
        return "started", job

    def start_photo_draft_import(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """완료된 사진 글감 결과를 작업 스레드에서 다시 검증해 가져온다 → `(상태, 작업)`: `unavailable`·`busy`·`started`."""
        if self.photo_draft.state != "completed" or self.runner.running(PHOTO_DRAFT_KEY):
            return "unavailable", None
        request_id, request = self.photo_draft.request_id, self.photo_draft.request
        if not request_id or not isinstance(request, dict):
            return "unavailable", None
        provider = self.provider
        self.photo_draft_pending = {"op": "import", "request_id": request_id}
        job = self.runner.start(PHOTO_DRAFT_KEY, lambda progress, cancelled: provider.import_photo_draft(request_id, request, progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.photo_draft_pending = None
            return "busy", None
        return "started", job

    def start_photo_draft_restore(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """앱을 다시 켰을 때 — `pending.json` 이 가리키는 보낸 요청을 작업 스레드에서 찾는다(읽기뿐) → `(상태, 작업)`."""
        if self.runner.running(PHOTO_DRAFT_KEY):
            return "unavailable", None
        provider = self.provider
        self.photo_draft_pending = {"op": "restore"}
        job = self.runner.start(PHOTO_DRAFT_KEY, lambda progress, cancelled: provider.restore_photo_draft(progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.photo_draft_pending = None
            return "busy", None
        return "started", job

    def start_photo_draft_cancel(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """대기·진행 중인 요청 그만두기·시간 초과 상태 닫기 — `pending.json` 을 지운다(요청 폴더는 남긴다). `(상태, 작업)`: `unavailable`·`busy`·`started`."""
        if not (self.photo_draft.active or self.photo_draft.state == "timeout") or self.runner.running(PHOTO_DRAFT_KEY):
            return "unavailable", None
        provider = self.provider
        self.photo_draft_pending = {"op": "cancel", "active": self.photo_draft.active}
        job = self.runner.start(PHOTO_DRAFT_KEY, lambda progress, cancelled: provider.cancel_photo_draft(progress, cancelled),
                                on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            self.photo_draft_pending = None
            return "busy", None
        return "started", job

    def _draft_text_present(self):
        """2단계에 이미 쓰던 글이 있나 — 덮어쓰기 전에 반드시 묻는다."""
        return self.result is not None and (bool((self.body or "").strip()) or bool((self.title or "").strip()))

    def photo_draft_overwrite_dialog(self):
        """덮어쓰기 확인 창의 글 — 기다리는 결과가 없으면 None. 처음 포커스는 취소(바꾸지 않음)다."""
        if self.photo_draft.pending_import is None:
            return None
        return {"title": T["pdr_overwrite_title"], "body": T["pdr_overwrite_body"], "ok": T["pdr_overwrite_ok"], "cancel": T["pdr_overwrite_cancel"]}

    def confirm_photo_draft_overwrite(self):
        """확인 창에서 `바꾸기` — 받아 둔 글감으로 지금 초안을 바꾼다."""
        imported, self.photo_draft.pending_import = self.photo_draft.pending_import, None
        if imported is None:
            return "unavailable"
        return self._apply_photo_draft_import(imported)

    def discard_photo_draft_overwrite(self):
        """확인 창에서 `취소`·Esc — 지금 초안을 그대로 두고 받아 둔 결과를 버린다."""
        self.photo_draft.discard_pending()
        self.notice = ("info", T["pdr_discard_notice"])
        return "discarded"

    def _apply_photo_draft_import(self, imported):
        """검증을 마친 사진 글감 결과를 ② 초안 작성과 사진 정리에 넣는다 — 제목·본문을 채우고 `[이미지 N]` 을 `{{사진 K}}` 로 바꿔 `사진 정리` 에 사진을 넣는다(`확인했어요` 는 0/N)."""
        from ...content import photo_draft as pd
        entries = [{"path": item.path, "photo_id": item.photo_id, "order": item.order, "section": item.section, "caption": item.caption, "alt": item.alt,
                    "uncertain_label": item.uncertain_label, "uncertain_reason": item.uncertain_reason} for item in imported.photos if item.path]
        added, refused, numbers = self.photos.add_photo_draft(entries)
        mapping = {}
        for item in imported.photos:
            number = numbers.get(item.photo_id) or (int(item.photo_id[1:]) if isinstance(item.photo_id, str) and item.photo_id[1:].isdigit() else 0)
            if number and isinstance(item.slot, int):
                mapping[item.slot] = number
        converted = pd.converted_body(imported.body, mapping)
        blog = self.blog or "naver_a"
        self.result = DraftResult("", self._photo_draft_body(imported, converted, blog), blog, "사진 글감", {}, (), "", False, False, False, False, "none")
        self.target = None
        self.title, self.body = imported.title, converted
        self.blog, self.post_type = blog, "사진 글감"
        self.ai_marks, self.ai_trail = rules.NO_AI_MARKS, []
        self.fields = {}
        self.made_photos = self._photos_to_place() or ()
        self.photos_baseline, self.photos_trash, self.photos_state = None, False, "none"
        self.opened_saved = False
        self.saved_id = self.saved_rev = self.saved_snapshot = None
        self.saved_at = ""
        self.ack, self.copied, self.inspection, self.inspected_for = {}, set(), None, None
        self.copy_asked = self.pick_asked = self.leave_asked = None
        self.regen_asked = False
        self._cancel_garbage()
        self.failure, self.state = None, "normal"
        self.photo_draft.apply_import(added, refused, len(imported.missing))
        if imported.missing:
            numbers = ", ".join(str(int(photo_id[1:])) for photo_id in imported.missing if isinstance(photo_id, str) and photo_id[1:].isdigit()) or "일부"
            self.notice = ("error" if not added else "info", T["pdr_missing_notice"].format(numbers=numbers))
        elif not added:
            self.notice = ("error", T["pdr_unverified"])
        else:
            self.notice = ("ok", T["pdr_completed"].format(n=added))
        return "done"

    def _photo_draft_body(self, imported, converted, blog):
        """사진 글감 결과 → 초안 화면이 아는 `DraftBody` — 제목 후보 1개, 본문 블록(도입 + 들어갈 곳 소제목마다), `warnings` 는 확인 권장으로."""
        from ...content import draft_body as db
        heading_keys = {}
        for item in imported.photos:
            section = item.section if isinstance(item.section, str) else ""
            if section and section != "도입":
                heading_keys[" ".join(section.split())] = section
        blocks, paras, buf = [], [], []

        def flush():
            if buf:
                text = "\n".join(buf).strip()
                if text:
                    paras.append(text)
                buf.clear()

        kind, heading = "intro", ""
        for line in converted.split("\n"):
            key = " ".join(line.split())
            if key and key in heading_keys and not buf:
                flush()
                blocks.append(db.BodyBlock(kind, "", heading, tuple(paras), tuple(False for _ in paras)))
                kind, heading, paras = "section", heading_keys[key], []
                continue
            if not line.strip():
                flush()
            else:
                buf.append(line)
        flush()
        blocks.append(db.BodyBlock(kind, "", heading, tuple(paras), tuple(False for _ in paras)))
        title = imported.title
        chars = len("".join(converted.split()))
        spaced = sum(len(line) for line in converted.split("\n"))
        return db.DraftBody(blog=blog, keyword="", topic="", post_type="사진 글감", style="haeyo", domain="", audience="", titles=(title,), selected_title=title, blocks=tuple(blocks),
                            core_keywords=(), sub_keywords=(), tags=(), category="", summary="", checks=tuple(imported.warnings), title_text=title, body_text=converted,
                            plain_text=title + "\n\n" + converted, tags_text="", chars=chars, chars_with_spaces=spaced, used=(), sponsor_slot=False, sensitive=None, dropped=0, replaced=None)

    def apply_photo_draft_result(self, result):
        """사진 글감 요청 작업의 답 → `poll`(계속 확인)·`import`(가져오기 시작)·`confirm_overwrite`(덮어쓰기 확인 창)·`done`·`failed`·`left`(그 사이 떠났다)."""
        pending, self.photo_draft_pending = self.photo_draft_pending, None
        if pending is None:
            return "left"
        op = pending.get("op")
        if op == "create":
            request = getattr(result, "request", None)
            if not isinstance(request, dict):
                self.photo_draft.send_failed()
                self.notice = ("error", T["pdr_send_failed"])
                return "failed"
            self.photo_draft.remember(request)
            self.notice = ("info", T["pdr_queued"])
            return "poll"
        if op == "check":
            if getattr(result, "request_id", "") != self.photo_draft.request_id:
                return "left"
            state = str(getattr(result, "state", "invalid"))
            if self.photo_draft.apply_state(state) != "ok":
                return "left"
            if state == "completed":
                return "import"
            if state in ("queued", "in_progress"):
                return "poll"
            self.notice = ("error", T["pdr_unverified"]) if state == "invalid" else None
            return "done"
        if op == "import":
            if self.photo_draft.request_id != pending.get("request_id"):
                return "left"
            if result is None or not hasattr(result, "photos"):
                self.photo_draft.apply_state("invalid")
                self.notice = ("error", T["pdr_unverified"])
                return "failed"
            if self._draft_text_present():
                self.photo_draft.pending_import = result
                return "confirm_overwrite"
            return self._apply_photo_draft_import(result)
        if op == "restore":
            if result is None:
                return "done"
            request = getattr(result, "request", None)
            if not isinstance(request, dict):
                return "done"
            self.photo_draft.remember(request)
            state = str(getattr(result, "state", "queued"))
            if self.photo_draft.apply_state(state) != "ok":
                return "done"
            if state == "completed":
                return "import"
            return "poll" if state in ("queued", "in_progress") else "done"
        if op == "cancel":
            was_active = bool(pending.get("active"))
            self.photo_draft.send_failed()
            if was_active:
                self.notice = ("info", T["pdr_cancelled_notice"])
            return "cancelled"
        return "left"

    def apply_photo_draft_error(self, failure):
        """사진 글감 작업이 실패했다 — 고정 문장만 알리고 다시 시도할 수 있게 둔다 → `failed`·`left`."""
        pending, self.photo_draft_pending = self.photo_draft_pending, None
        if pending is None:
            return "left"
        op = pending.get("op")
        message = getattr(failure, "user_message", "") or T["pdr_send_failed"]
        if op == "create":
            self.photo_draft.send_failed()
        elif op == "import":
            self.photo_draft.apply_state("invalid")
        elif op == "restore":
            return "left"
        self.notice = ("error", message)
        return "failed"

    def apply_photo_draft_cancelled(self):
        pending, self.photo_draft_pending = self.photo_draft_pending or {}, None
        op = pending.get("op")
        if op in ("create", "cancel"):
            self.photo_draft.send_failed()
        if op == "cancel" and pending.get("active"):
            self.notice = ("info", T["pdr_cancelled_notice"])
        return "cancelled"

    # ---- 점검 ----
    def inspect(self):
        """`검사하기` — 편집기의 제목·본문을 훑는다(읽기뿐 — 파일·클립보드에 닿지 않는다). 결과는 `view()` 의 검사 카드에 보인다."""
        if self.result is None:
            return None
        self.inspection = self._inspect_now()
        self.inspected_for = (self.title, self.body)
        return self.inspection

    def _inspect_now(self):
        body = self.draft_body()
        return rules.inspect_text(self.title, self.body, generated_title=body.selected_title, generated_titles=body.titles, generated_body=body.body_text, options=dict(self.result.options), health=self.health_for("all"), ai=self.ai_marks)

    def inspection_fresh(self):
        return self.inspection is not None and self.inspected_for == (self.title, self.body)

    # ---- 글 모양 점검(N-2) — 경고만 한다: 복사 관문(`gate`·`copy_decision` …)과 다른 결과 칸이고 그쪽은 이 상태를 읽지 않는다. 글을 바꾸지도 않는다 ----
    def start_garbage(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """`검사하기` 를 눌렀을 때만 — 글 모양 점검을 **작업 스레드**에서 시작한다(읽기뿐, 글을 치는 동안·복사할 때는 부르지 않는다). 글의 바뀌지 않는 복사본(문자열)만 넘기고 결과 값(걸린 글 없음)을 받는다.
        `(상태, 작업)`: `unavailable`(초안이 없다·새 초안을 만드는 중)·`busy`(도는 검사가 이미 있다 — 중복 실행 방지)·`started`. 화면 도구는 콜백을 자기 화면 스레드로 넘겨(Qt: 시그널) `apply_garbage`·`apply_garbage_failed` 를 부른다."""
        if self.result is None or self.state != "normal" or self.busy:
            return "unavailable", None
        title, body = self.title, self.body
        generation = self.garbage.begin(title, body)
        if generation is None:
            return "busy", None

        def failed(failure, payload):
            failure.generation = payload                         # 어느 검사의 실패인지(낡은 검사의 실패가 지금 검사를 실패로 만들지 않게)
            if on_error is not None:
                on_error(failure, payload)

        job = Job(garbage.GARBAGE_KEY, lambda progress, cancelled: garbage.run(generation, title, body), payload=generation, on_done=on_done, on_error=failed, on_cancel=on_cancel)
        self._garbage_job = job
        job.start()
        return "started", job

    def apply_garbage(self, result):
        """검사 결과가 왔다 → 받았으면 True. 세대 번호가 지금 도는 검사와 다르면(그 사이 새 초안·떠남) 버린다."""
        return self.garbage.deliver(result)

    def apply_garbage_failed(self, failure):
        """검사가 끝내 실패했다 → 지금 검사의 실패였으면 True(카드가 `점검을 끝내지 못했어요` 를 보인다)."""
        return self.garbage.fail(getattr(failure, "generation", None))

    def apply_garbage_cancelled(self):
        """취소된 검사의 알림 — 취소는 새 초안·떠남·닫기에서만 일어나고 그때 이미 모두 지웠으므로 할 일이 없다."""
        return False

    def _cancel_garbage(self):
        job, self._garbage_job = self._garbage_job, None
        if job is not None:
            job.cancel()                                         # 기다리지 않는다 — 끝난 스레드의 답은 세대가 달라 어디에도 보이지 않는다
        self.garbage.reset()

    def shutdown(self):
        """앱을 닫는다 — 도는 글 모양 점검의 답을 버린다(작업자 종료를 기다리지 않는다)."""
        self._cancel_garbage()

    def garbage_card(self):
        """글 모양 점검 카드의 글(검사 전·검사 중·결과 있음·결과 없음·본문이 변경됨·너무 길어 건너뜀) — 글을 칠 때마다 이것만 다시 만들어 보인다(결과는 지우지 않고 낡았음을 알린다)."""
        return self.garbage.card(self.title, self.body)

    def ignore_garbage(self, key):
        """항목 하나를 무시한다(이 화면의 메모리에만 기억 — 새 초안·떠남에서 지운다) → 바뀌었으면 True."""
        return self.garbage.ignore(key)

    def ignore_all_garbage(self):
        return self.garbage.ignore_all()

    def restore_garbage(self):
        return self.garbage.restore()

    # ---- 건강 판정(두 번째 방어선) ----
    def _health_units(self, item):
        """복사하거나 검사할 글의 건강 판정 조각들 — ((이름, 조각들), …). 제목·본문은 문장 단위, 키워드·태그는 하나씩, 요약은 문장 단위."""
        body = self.draft_body()
        if body is None:
            return ()
        where_title, where_body = T["drf_where_title"], T["drf_where_body"]
        if item == "title":
            return ((where_title, rules.health_units(self.title)),)
        if item == "body":
            return ((where_body, rules.health_units(self.body)),)
        if item == "all":
            return ((where_title, rules.health_units(self.title)), (where_body, rules.health_units(self.body)))
        if item == "keywords":
            return ((T["drf_side_keywords"], tuple((*body.core_keywords, *body.sub_keywords))),)
        if item == "tags":
            return ((T["drf_side_tags"], tuple(body.tags)),)
        if item == "summary":
            return ((T["drf_side_summary"], rules.health_units(body.summary)),)
        return ()

    def health_for(self, item):
        """`item`(복사 항목) 의 글에 건강 효과 단정이 있나 — `HealthReview`. 서비스가 만든 글·사용자가 적은 선택 입력·고친 글 어느 것이든 지금 복사할 글 자체를 본다."""
        return review_health(*self._health_units(item))

    def user_health(self):
        """**직접 쓴 글**(적용한 선택 입력·고친 제목·본문에 더한 문장)만의 건강 판정 — 후보의 제목·키워드에서 온 건강 낱말은 서비스가 이미 확인 권장 줄로 알려 주므로 뺀다(같은 말이 되풀이되지 않게)."""
        body = self.draft_body()
        if body is None:
            return review_health()
        own = []
        options = {name: value for name, value in dict(self.result.options).items() if name != "urls"}      # 참고 주소는 글이 아니다
        for text in rules.user_texts(options):
            own += rules.health_units(text)
        generated = set(rules.health_units(body.body_text))
        added = tuple(unit for unit in rules.health_units(self.body) if unit not in generated)
        title = rules.health_units(self.title) if self.title_edited() else ()
        return review_health((T["drf_where_body"], (*own, *added)), (T["drf_where_title"], title))

    def _user_health_lines(self):
        stage = self.user_health().stage
        key = {"mark": "drf_chk_health_mark", "evidence": "drf_chk_health_evidence"}.get(stage)
        return (T[key],) if key else ()

    # ---- 확인 권장 ----
    def checks(self):
        """(이 글에만 해당, 모든 글 공통, 관문에 쓰는 줄들, 분야를 못 읽었나) — 서비스의 줄을 화면 규칙으로 가른 것에 구조 칸에서 읽은 줄과 **직접 쓴 글의 건강 낱말 줄**을 더한 것."""
        body = self.draft_body()
        specific, common = rules.split_checks(body.checks)
        derived = (*rules.derived_lines(body), *self._user_health_lines())
        unknown = getattr(body, "domain", "") == rules.GENERIC_DOMAIN
        gate_lines = tuple(line for line in (*specific, *derived) if not (unknown and line == T["drf_chk_domain"]))
        return (*specific, *derived), common, gate_lines, unknown

    # ---- 복사 전 관문 ----
    def text_for(self, item):
        """복사할 글 — 제목·본문은 **고친 그대로**, 전체는 제목 + 빈 줄 하나 + 본문(서비스의 `plain_text` 와 같은 모양), 키워드·태그·요약은 초안의 값."""
        body = self.draft_body()
        if body is None:
            return None
        if item == "title":
            return self.title
        if item == "body":
            return self.body
        if item == "all":
            return self.title + chr(10) + chr(10) + self.body
        if item == "keywords":
            return KEYWORD_SEPARATOR.join((*body.core_keywords, *body.sub_keywords))
        if item == "tags":
            return body.tags_text
        if item == "summary":
            return body.summary
        return None

    def blocks_for(self, item):
        """`item` 을 복사하면 안 되는 이유와 그 자리 — ((`keyshape`·`health`, 미리보기들), …), 없으면 빈 튜플. 키·토큰 모양(제목·본문·복사할 글 어디든 — 예전과 같다)과 복사할 글의 건강 효과 단정."""
        own = () if item in rules.GATED else ((self._item_name(item), self.text_for(item) or ""),)           # 제목·본문·전체는 위 둘이 이미 그 글이다(같은 자리를 두 번 짚지 않는다)
        places = rules.secret_places((T["drf_where_title"], self.title), (T["drf_where_body"], self.body), *own)
        blocks = []
        if places:
            blocks.append(("keyshape", places))
        health = self.health_for(item)
        if health.stage == rules.HEALTH_STOP:
            blocks.append(("health", health.places))
        return tuple(blocks)

    def _item_name(self, item):
        return {"title": T["drf_where_title"], "body": T["drf_where_body"], "all": T["drf_where_body"], "keywords": T["drf_side_keywords"], "tags": T["drf_side_tags"], "summary": T["drf_side_summary"]}.get(item, "")

    def final_text(self, item):
        """클립보드에 넣을 글 — 복사 직전의 마지막 확인: 키·토큰 모양이나 건강 효과 단정이 있으면 None. 글이 비어 있어도 None(빈 글을 복사하지 않는다)."""
        text = self.text_for(item)
        if not text or not text.strip():
            return None
        if self.blocks_for(item):
            return None
        if item in ("body", "all") and "{{" in text:                                    # 사진 자리표시자는 네이버 편집기에서 사진을 올릴 자리 표시(`[이미지 N]`)로 바꿔 복사한다
            from ...content import photo_flow
            return photo_flow.to_copy_text(text)
        return text

    def photo_gate_lines(self, item):
        """복사 전 확인창에 보일 사진 줄들 → `(어긋남 줄들, 올릴 사진 줄들)` — 본문·전체 복사에만, 사진 번호와 짧은 파일 이름뿐이다(경로·글 없음). 사진도 자리표시자도 없으면 둘 다 비어 있다(지금과 같다)."""
        if item not in ("body", "all"):
            return (), ()
        from ...content import photo_manifest as pm
        manifest, body = self.photos.manifest, self.body
        if not manifest.photos and not pm.find_placeholders(body):                         # 사진 기능을 쓰지 않는 글(사진도 정확한 사진 자리도 없다)은 지금과 같다 — 다른 중괄호 글은 글 모양 점검의 몫이다
            return (), ()
        report = pm.placeholder_report(manifest, body)
        join = lambda numbers: ", ".join(str(number) for number in numbers)
        problems = []
        for name, key in (("dangling", "pho_gate_dangling"), ("unconfirmed", "pho_gate_unconfirmed"), ("missing", "pho_gate_missing"), ("repeated", "pho_gate_repeated")):
            numbers = getattr(report, name)
            if numbers:
                problems.append(T[key].format(numbers=join(numbers)))
        if report.order_differs:
            problems.append(T["pho_gate_order"])
        if report.stray:
            problems.append(T["pho_gate_stray"].format(n=report.stray))
        uploads = []
        if not problems:
            for number in dict.fromkeys(report.found):                                  # 본문에 처음 나온 순서
                photo = manifest.by_number(number)
                uploads.append(T["pho_gate_upload_line"].format(n=number, name=short_name(photo.local_path) or T["pho_gate_no_name"]))
        return tuple(problems), tuple(uploads)

    def photo_gate_notes(self, item):
        """복사 전 확인창에 알릴 것(막지 않는다) → 튜플 — 본문에 파일 경로처럼 보이는 글이 있으면 한 줄(사진 메모·대상·설명에 붙여 넣은 경로가 복사된 글에 그대로 들어간다, 검증 S PS-4). 경로 글 자체는 어디에도 보이지 않는다.
        사진 기능을 쓰는 글(사진이 있거나 정확한 사진 자리가 있다 — `photo_gate_lines` 와 같은 문)에만 — 사진 없는 글은 지금과 같다."""
        if item not in ("body", "all"):
            return ()
        from ...content import photo_manifest as pm
        if not self.photos.manifest.photos and not pm.find_placeholders(self.body):
            return ()
        return (T["pho_gate_paths"],) if pm.looks_like_path(self.body) else ()

    def gate(self, item):
        _specific, _common, gate_lines, unknown = self.checks()
        problems, uploads = self.photo_gate_lines(item)
        return rules.gate_for(item, self._inspect_now(), gate_lines, unknown, self.ack, health=self.health_for(item), photos=problems, uploads=uploads, notes=self.photo_gate_notes(item))

    def copy_decision(self, item):
        """복사 단추를 눌렀다 → `(결정, 내용)`: `unavailable`·`blocked`(키 모양·건강 효과 단정 — 내용은 안내창 글)·`confirm`(확인창 글 — 보인 뒤에만 `confirm_copy` 가 글을 준다)·`copy`(복사할 글). **이 함수는 클립보드에 쓰지 않는다.**"""
        if self.result is None or self.state != "normal" or item not in rules.COPY_ITEMS:
            return "unavailable", None
        if item in rules.SMALL_COPIES:
            blocks = self.blocks_for(item)
            if blocks:
                return "blocked", self.blocked_dialog(blocks)
            text = self.final_text(item)
            return ("copy", text) if text else ("unavailable", None)
        gate = self.gate(item)
        if gate.blocked:
            self.copy_asked = None
            return "blocked", self.blocked_dialog(gate.blocks)
        if gate.needs_dialog:
            self.copy_asked = item
            return "confirm", self.gate_dialog(item, gate)
        text = self.final_text(item)
        return ("copy", text) if text else ("unavailable", None)

    def confirm_copy(self, item):
        """확인창에서 `그래도 복사` 를 눌렀다 — 확인창을 보인 복사일 때만 글을 돌려준다(아니면 None). 그 사이 글이 바뀌어 키 모양이 생겼으면 막는다. 확인한 항목은 기억해 다시 묻지 않는다."""
        if self.copy_asked != item or self.result is None:
            return None
        gate = self.gate(item)
        if gate.blocked:
            self.copy_asked = None
            return None
        self.copy_asked = None
        for name, keys in gate.keys.items():
            self.ack.setdefault(name, set()).update(keys)
        return self.final_text(item)

    def discard_copy(self):
        """확인창을 확인 없이 닫았다(취소·Esc) — '확인창을 보였다' 표시를 거둔다."""
        self.copy_asked = None

    def blocked_dialog(self, blocks=()):
        """막음 안내창(확인만 있다) — 이유(키·토큰 모양 / 건강 효과 단정)마다 한 문장과, 어느 부분이 걸렸는지 앞부분만 짚은 줄들. 이유를 주지 않으면 키 모양 안내다."""
        kinds = [kind for kind, _places in blocks] or ["keyshape"]
        lines = [T["drf_health_body" if kind == "health" else "drf_secret_body"] for kind in dict.fromkeys(kinds)]
        places = list(dict.fromkeys(place for _kind, items in blocks for place in items))[:rules.SPOT_LIMIT]
        if places:
            lines.append(T["drf_where_head"])
            lines += [T["drf_gate_line"].format(text=place) for place in places]
        return {"title": T["drf_secret_title"], "body": chr(10).join(lines), "ok": T["drf_secret_ok"], "cancel": None}

    def gate_dialog(self, item, gate):
        """복사 전 확인창의 글 — 묶음마다 머리 한 줄과 항목(앞 셋까지, 나머지는 개수). 취소가 처음 포커스이고 `그래도 복사` 를 눌러야 복사한다."""
        if [name for name, _items in gate.reasons] == ["unchanged"]:                       # 부드러운 안내뿐이면 '확인 권장' 을 읽었나가 아니라 안내 하나만 — 막지 않는다
            return {"title": T["drf_soft_title"], "body": T["drf_soft_body"], "ok": T["drf_gate_ok"], "cancel": T["drf_cancel"], "count": gate.count}
        names = [name for name, _items in gate.reasons]
        if names and all(name in rules.INFO_GATE_GROUPS for name in names):             # 알려 드리는 것뿐(올릴 사진 순서·파일 경로 안내)이면 '확인 권장' 이 아니라 그것만 보인다 — 막지 않는다
            reasons = dict(gate.reasons)
            lines = []
            if "uploads" in reasons:
                items = reasons["uploads"]
                lines += [T["pho_gate_uploads"].format(n=len(items))] + [T["drf_gate_line"].format(text=rules.shown(text, 120)) for text in items[:UPLOAD_LINES]]
                if len(items) > UPLOAD_LINES:
                    lines.append(T["drf_gate_more"].format(n=len(items) - UPLOAD_LINES))
                lines.append(T["pho_upload_tail"])                                      # `[이미지 N]` 이 무엇인지 — 올릴 사진 목록 바로 뒤(검증 Q PQ-20)
            lines += reasons.get("paths", ())                                           # 파일 경로처럼 보이는 글이 있다는 한 줄(경로 글 자체는 없다) — 그 설명 뒤
            return {"title": T["pho_upload_title" if "uploads" in reasons else "pho_paths_title"], "body": chr(10).join(lines), "ok": T["pho_upload_ok"], "cancel": T["drf_cancel"], "count": 0}
        heads = {"check": T["drf_gate_checks"], "domain": T["drf_gate_domain"], "claims": T["drf_gate_claims"], "unchanged": T["drf_gate_unchanged_head"], "photos": T["pho_gate_photos"], "uploads": T["pho_gate_uploads"]}
        lines = []
        for name, items in gate.reasons:
            if name == "paths":                                                         # 알려 드리는 한 줄 — 건수 머리 없이 그대로(경로 글 자체는 없다)
                lines += list(items)
                continue
            lines.append(heads[name].format(n=len(items)))
            shown = items[:UPLOAD_LINES if name == "uploads" else 3]
            lines += [T["drf_gate_line"].format(text=rules.shown(text, 120)) for text in shown]
            if len(items) > len(shown):
                lines.append(T["drf_gate_more"].format(n=len(items) - len(shown)))
            if name == "uploads":                                                       # 섞인 창에서도 `[이미지 N]` 이 무엇인지 한 줄 — 올릴 사진 목록 바로 뒤(검증 Q PQ-9·PQ-20), 경로 줄은 그 뒤다
                lines.append(T["pho_upload_tail"])
        lines.append(T["drf_gate_tail"])
        return {"title": T["drf_gate_title"].format(n=gate.count), "body": chr(10).join(lines), "ok": T["drf_gate_ok"], "cancel": T["drf_cancel"], "count": gate.count}

    def mark_copied(self, item):
        """복사했다 — 그 단추를 잠깐 `✓ … 복사됨` 으로 보인다(`clear_copied` 가 지운다)."""
        if item in rules.COPY_ITEMS:
            self.copied.add(item)
            return True
        return False

    def clear_copied(self, item):
        self.copied.discard(item)

    def copied_text(self, item):
        return {"title": T["drf_copied_title"], "body": T["drf_copied_body"], "all": T["drf_copied_all"], "keywords": T["drf_copied_keywords"], "tags": T["drf_copied_tags"], "summary": T["drf_copied_summary"]}[item]

    # ---- 네이버 글쓰기 열기(주소만) ----
    def open_info(self):
        """`네이버 글쓰기 열기` — `(주소, 못 켜는 까닭)`. 블로그 주소(옛 네이버 프로필의 주소, 없으면 블로그 관리 화면의 `블로그 ID 또는 주소` — D-362)가 네이버 블로그 주소 모양(방식 https·호스트 blog.naver.com·경로 아이디 한 토막)이 아니면 주소는 빈 글이고
        단추는 꺼진다. 까닭은 사실대로 둘로 가른다: 적어 둔 주소가 네이버 블로그 주소가 아니다(`drf_open_why_unusable`) / 어디에도 주소가 없다(`drf_open_why_profile`)."""
        if self.result is None or self.state != "normal":
            return "", T["drf_open_why_wait"]
        url = rules.naver_write_url(self.result.blog_url)
        if url:
            return url, ""
        unusable = bool(self.result.blog_url) or getattr(self.result, "address", "none") == "unusable"
        return "", T["drf_open_why_unusable" if unusable else "drf_open_why_profile"]

    # ---- 뷰모델 ----
    def _head(self):
        head = {"title": T["drf_title"], "sub": T["drf_sub_save" if self.can_save else "drf_sub"], "back": {"text": T["drf_back"], "a11y": T["drf_back_a11y"]}}
        if self.can_save:
            head["saved_list"] = {"text": T["drf_saved_list_btn"], "a11y": T["drf_saved_list_btn_a11y"], "enabled": not self.store_busy}
        return head

    def _sample(self):
        sample = bool((self.result is not None and self.result.sample) or (self.target is not None and self.target.sample))
        return {"sample": sample, "sample_tag": T["sample_tag"], "sample_tip": T["drf_sample_tip"]}

    def _refused(self):
        stopped = self.refusal == "stopped"
        return {"title": T["drf_refused_title" if stopped else "drf_channel_title"], "desc": T["drf_refused_desc" if stopped else "drf_channel_desc"], "button": T["drf_to_topics"],
                "candidate": T["drf_ctx_candidate"].format(title=rules.shown(self.target.title, 80)) if self.target is not None and self.target.title else ""}

    def _empty(self):
        empty = {"title": T["drf_empty_title"], "button": T["drf_to_topics"]}
        if self.can_save:
            empty["saved"] = self._saved_section()
        return empty

    def saved_section_vm(self):
        """① 단계의 `저장한 초안에서 이어서` 목록 뷰모델(저장 기능이 없으면 None)."""
        return self._saved_section() if self.can_save else None

    def _saved_section(self):
        """저장한 초안 목록의 뷰모델 — 줄마다 제목·후보·블로그·고친 시각·본문 글자 수와 `열기`·`지우기`(읽을 수 없는 초안은 `지우기` 만). 내부 번호(`id`)는 눌렀을 때 넘기는 열쇠일 뿐 글에 나가지 않는다."""
        listing, state = self.listing, self.list_state
        rows = []
        if state == "ok" and listing is not None:
            for row in listing.rows:
                title = rules.shown(row.title, 80) or T["drf_saved_no_title"]
                meta = T["drf_saved_row_meta"].format(topic=rules.shown(row.topic, 40) or T["drf_saved_no_topic"], blog=cn.label(row.blog) if row.blog in rules.BLOG_NAMES else T["drf_saved_blog_none"], when=time_text(row.updated_at),
                                                      chars=f"{row.chars:,}")
                rows.append({"id": row.draft_id, "title": title, "meta": meta, "a11y": T["drf_saved_row_a11y"].format(title=title, meta=meta), "unreadable": False,
                             "open": {"text": T["drf_saved_open"], "a11y": T["drf_saved_open_a11y"].format(title=title), "enabled": not self.store_busy},
                             "delete": {"text": T["drf_saved_delete"], "a11y": T["drf_saved_delete_a11y"].format(title=title), "enabled": not self.store_busy}})
            for number in listing.unreadable:
                label = T["drf_saved_unreadable_row"].format(number=str(number)[:11])
                rows.append({"id": number, "title": label, "meta": "", "a11y": label, "unreadable": True, "open": None,
                             "delete": {"text": T["drf_saved_delete"], "a11y": T["drf_saved_unreadable_a11y"].format(number=str(number)[:11]), "enabled": not self.store_busy}})
        count = len(listing.rows) if (state == "ok" and listing is not None) else 0
        unreadable = len(listing.unreadable) if (state == "ok" and listing is not None) else 0
        return {"visible": True, "state": "loading" if state in ("idle", "loading") else state, "title": T["drf_saved_title"], "sub": "", "a11y": T["drf_saved_a11y"],
                "count": count, "count_text": T["drf_saved_count"].format(n=count) if state == "ok" else "", "rows": rows, "empty": T["drf_saved_empty"],
                "unreadable_note": T["drf_saved_unreadable_note"].format(n=unreadable) if unreadable else "", "loading": T["drf_saved_loading"], "loading_a11y": T["drf_saved_loading_a11y"],
                "error": {"text": T["drf_saved_error"], "button": T["drf_saved_retry"], "a11y": T["drf_saved_retry_a11y"]},
                "notice": {"level": self.list_notice[0], "text": self.list_notice[1]} if self.list_notice else None, "busy": self.store_busy}

    def _fields(self):
        labels, limits = rules.option_labels(), rules.option_limits()
        prefill = self.audience_prefill() if "audience" not in self.fields else ""            # 사용자가 적은 독자가 있으면 그 글이 보인다 — 미리 넣은 글은 적은 것이 없을 때만
        rows = []
        for name, single in rules.OPTION_FIELDS:
            count, limit = limits[name]
            given = name == "audience" and bool(prefill)
            hint = T["drf_hint_audience_given"] if given else T["drf_hint_" + name]
            rows.append({"name": name, "label": labels[name], "hint": hint.format(limit=f"{limit:,}", count=count), "value": prefill if given else self.fields.get(name, ""), "single": single,
                         "a11y": T["drf_opt_a11y"].format(label=labels[name]), "limit": limit, "lines": count})
        return rows

    def _options(self):
        result = self.result
        names = dict(result.blog_names)
        blogs = [{"key": key, "label": cn.chip_label(key), "tip": cn.full_if_cut(key, cn.chip_label(key)), "active": key == (self.blog or result.blog), "a11y": T["drf_blog_a11y"].format(name=_blog_label(key, names))} for key in rules.BLOG_NAMES]       # 칩에는 줄인 이름(아주 긴 별명만 — POLISH-1 Q3-2), 전체 이름은 접근 이름·툴팁(`tip` — 줄였을 때만)
        kinds = [{"key": None, "label": T["drf_type_auto"], "active": self.post_type is None, "a11y": T["drf_type_a11y"].format(name=T["drf_type_auto"])},
                 *({"key": kind, "label": kind, "active": self.post_type == kind, "a11y": T["drf_type_a11y"].format(name=kind)} for kind in POST_TYPES)]
        pending = self.options_pending()
        return {"open": self.options_open, "toggle": T["drf_options_close" if self.options_open else "drf_options_open"], "title": T["drf_options_title"], "note": T["drf_options_note"],
                "blog_title": T["drf_blog_label"], "blogs": blogs, "type_title": T["drf_type_label"], "types": kinds,
                "fields": [row for row in self._fields() if row["name"] != "urls"],                 # 참고 URL 은 늘 보이는 레퍼런스 카드로 옮겼다
                "apply": {"text": T["drf_remake"], "tip": T["drf_remake_tip"], "enabled": not self.busy}, "pending": pending, "pending_text": T["drf_options_pending"] if pending else "", "photos": self.photos_card()}

    def _ref_links(self):
        """고정 레퍼런스 고르기 — 저장한 링크마다 별칭 칩 하나(누르면 이번 글의 참고 URL 칸에 그 주소를 넣거나 뺀다). 고른 표시는 그 칸에 주소 줄이 있는지다."""
        text = str(self.fields.get("urls", ""))
        chips = []
        for link in self.ref_links:
            alias = rules.shown(link.alias, link_rules.COUNT_SLIVER)
            chips.append({"id": link.link_id, "label": alias, "active": link_rules.has_url(text, link.url),
                          "a11y": T["drf_refs_chip_a11y"].format(alias=alias), "tip": rules.shown(link.url, 200)})
        return {"title": T["drf_refs_title"], "note": T["drf_refs_note"], "chips": chips, "empty": T["drf_refs_empty"] if not chips else "",
                "manage": {"text": T["drf_refs_manage"], "a11y": T["drf_refs_manage_a11y"], "enabled": not self.busy}, "notice": self.ref_links_notice}

    def _reference(self):
        """늘 보이는 `레퍼런스 (선택)` 카드의 뷰모델 — 고정 레퍼런스 칩(`ref_links`)과 `참고 URL` 칸 하나(`field`). 접힌 ‘만드는 방법’ 밖에 둔다.
        `applied` 안내는 초안 본문이 있을 때만(`result is not None`) — ① 단계처럼 아직 본문이 없으면 적은 주소는 초안을 만들 때 반영된다."""
        field = next((row for row in self._fields() if row["name"] == "urls"), None)
        return {"title": T["drf_reference_title"], "note": T["drf_reference_note"], "applied": T["drf_reference_applied"] if self.result is not None and str(self.fields.get("urls", "")).strip() else "",
                "status": self.reference_status_vm(), "field": field, "ref_links": self._ref_links()}

    def reference_vm(self):
        """레퍼런스 카드 뷰모델만 — 참고 URL을 적거나 고르기 칩을 눌렀을 때 그 자리에서 바꾼다."""
        return self._reference()

    def reference_status_vm(self):
        """레퍼런스 반영 상태 한 줄 — `참고 URL` 칸과 본문 끝 ‘참고한 자료’ 절만 본다(주소는 담지 않고 개수만). ① 단계처럼 초안이 아직 없으면 ‘만들면 들어가요’ 문장이다."""
        has_draft = self.result is not None and self.state == "normal"
        return dstatus.reference_status(self.fields.get("urls", ""), self.body if has_draft else "", has_draft)

    def completeness_vm(self):
        """초안 완성도 한 줄 점검 — 제목·사진 배치(자리표시자·첨부 수)·해시태그. 초안이 없으면 None."""
        if self.result is None or self.state != "normal":
            return None
        body = self.draft_body()
        return dstatus.completeness(self.title, self.body, tuple(body.tags) if body is not None else (), self.photos.manifest)

    def style_check_vm(self):
        """레퍼런스 문체 점검 — 프로필이 있고 초안이 있을 때만. 사진 수는 지금 붙인 사진 수(없으면 None — 사진 관련 경고는 사진 수를 알 때만).
        저장·미리보기를 막지 않는 참고 정보이고, 프로필이 없으면 None 이다(점검 줄 자체가 없다)."""
        if self.result is None or self.state != "normal" or self.style_profile is None:
            return None
        count = self.photos.count
        return dstatus.style_check(self.body, self.style_profile, photo_count=count if count else None)

    def title_picks(self):
        """제목 후보 셋의 줄 — 지금 제목 칸의 글과 같은 후보가 선택으로 보인다(글을 칠 때마다 이것만 다시 만들어 보인다)."""
        body = self.draft_body()
        if body is None:
            return []
        current = " ".join(self.title.split())
        return [{"index": number, "text": rules.shown(text, 80), "selected": current == " ".join(text.split()), "a11y": T["drf_title_pick_a11y"].format(n=number + 1, text=rules.shown(text, 80)),
                 "label": T["drf_title_pick"].format(n=number + 1)} for number, text in enumerate(body.titles)]

    def inspect_card(self):
        """검사 카드의 글(아직 안 했다·고친 뒤라 다시 해야 한다·결과) — 글을 칠 때마다 이것만 다시 만들어 보인다."""
        return self._inspect_card()

    def options_vm(self):
        """만드는 방법 칸과 늘 보이는 레퍼런스 카드의 뷰모델 — 펼침·고른 블로그/글 유형·적은 칸·참고 URL·반영하지 않은 글 안내."""
        options = self._options()
        options["reference"] = self._reference()
        options["ref_links"] = options["reference"]["ref_links"]
        return options

    def _inspect_card(self):
        title = {"title": T["drf_side_inspect"], "button": T["drf_inspect_btn"], "button_a11y": T["drf_inspect_btn_a11y"], "hint": T["drf_inspect_hint"]}
        if self.inspection is None:
            return {**title, "tone": "muted", "status": T["drf_inspect_before"], "lines": []}
        if not self.inspection_fresh():
            return {**title, "tone": "info", "status": T["drf_inspect_stale"], "lines": []}
        found = self.inspection
        lines = [T["drf_gate_line"].format(text=f"{note.label}: {note.preview}") for note in found.claims[:rules.MAX_CLAIM_LINES]]
        if len(found.claims) > rules.MAX_CLAIM_LINES:
            lines.append(T["drf_gate_more"].format(n=len(found.claims) - rules.MAX_CLAIM_LINES))
        stopped = found.health is not None and found.health.stage == rules.HEALTH_STOP
        if found.secret:                                                   # 막은 자리(앞부분만)가 먼저 — 어디를 지울지 알 수 있게
            return {**title, "tone": "error", "status": T["drf_inspect_secret"], "lines": [T["drf_gate_line"].format(text=place) for place in found.places] + lines}
        if stopped:
            return {**title, "tone": "error", "status": T["drf_inspect_health_stop"], "lines": [T["drf_gate_line"].format(text=place) for place in found.health.places] + lines}
        careful = [T["drf_inspect_health_check"]] if self.user_health().stage in ("mark", "evidence") else []      # 직접 쓴 글에 건강 낱말이 있다 — 막지는 않지만 읽어 보라고 알린다
        unchanged = [T["drf_inspect_unchanged"].format(n=found.changed)] if found.unchanged else []
        if found.claims:
            return {**title, "tone": "warning", "status": T["drf_inspect_claims"].format(n=len(found.claims)), "lines": lines + careful + unchanged}
        if careful:
            return {**title, "tone": "warning", "status": careful[0], "lines": unchanged}
        if found.unchanged:
            return {**title, "tone": "info", "status": T["drf_inspect_unchanged"].format(n=found.changed), "lines": []}
        return {**title, "tone": "ok", "status": T["drf_inspect_ok"], "lines": []}

    def _side(self):
        body = self.result.body
        specific, common, _gate_lines, _unknown = self.checks()
        return {
            "inspect": self._inspect_card(),
            "garbage": self.garbage_card(),
            "keywords": {"title": T["drf_side_keywords"], "core_title": T["drf_kw_core"], "core": [rules.shown(item, 40) for item in body.core_keywords], "sub_title": T["drf_kw_sub"], "sub": [rules.shown(item, 40) for item in body.sub_keywords],
                         "copy": self._copy_button("keywords", T["drf_copy_keywords"])},
            "tags": {"title": T["drf_side_tags"], "items": [rules.shown(item, 40) for item in body.tags], "copy": self._copy_button("tags", T["drf_copy_tags"])},
            "category": {"title": T["drf_side_category"], "text": rules.shown(body.category, 60) if body.category else T["drf_category_none"], "missing": not body.category},
            "summary": {"title": T["drf_side_summary"], "text": rules.shown(body.summary, 200), "copy": self._copy_button("summary", T["drf_copy_summary"])},
            "photos": self.photos_card(),
            "shorts": self.shorts_card(),
            "image": {"title": T["drf_side_image"], "state": self.image_state, "state_text": T["drf_image_skip" if self.image_state == "skip" else "drf_image_before"], "desc": T["drf_image_desc"],
                      "button": T["drf_image_undo" if self.image_state == "skip" else "drf_image_btn"], "button_a11y": T["drf_image_undo_a11y" if self.image_state == "skip" else "drf_image_btn_a11y"]},
            "checks": {"title": T["drf_side_checks"], "status": self._source_status(specific, common), "open_text": T["conn_group_open"], "closed_text": T["conn_group_closed"], "specific": {"key": "specific", "title": T["drf_chk_specific"], "lines": list(specific), "open": True, "empty": T["drf_chk_specific_none"], "chip": T["drf_chk_count"].format(n=len(specific)), "tone": "warning" if specific else "muted"},
                       "common": {"key": "common", "title": T["drf_chk_common"], "lines": list(common), "open": self.common_open, "chip": T["drf_chk_count"].format(n=len(common)), "tone": "muted"}},
        }

    def _source_status(self, specific, common):
        """출처와 확인 필요 상태 한 줄(완료 조건 ⑭) — 이 초안은 규칙 기반이라 외부 자료를 읽지 않는다. 기대는 출처는 **사용자가 `참고 URL` 칸에 적어 반영한 주소**뿐이고(앱은 주소를 열지 않는다), 없으면 '사실·가격·날짜는 직접 확인' 을 말한다.
        확인 필요는 확인 권장의 줄 수(이 글에만 해당 + 모든 글 공통)와 그중 이 글에만 해당하는 수다."""
        urls = write_flow.valid_urls(str(self.fields.get("urls", ""))) if str(self.fields.get("urls", "")).strip() else ()
        source = T["drf_chk_source_some"].format(n=len(urls)) if urls else T["drf_chk_source_none"]
        return T["drf_chk_status"].format(source=source, total=len(specific) + len(common), specific=len(specific))

    def _copy_button(self, key, text):
        done = key in self.copied
        return {"key": key, "text": self.copied_text(key) if done else text, "copied": done, "enabled": self.state == "normal" and not self.busy, "a11y": text}

    def _save_vm(self):
        """`저장` 단추와 저장 상태 — 상태는 글(`● 저장 안 됨`·`✓ 저장됨 · 시각`·`● 저장한 뒤 고쳤어요`)로 말하고 색만으로 전하지 않는다."""
        state = self.save_state()
        when = time_text(self.saved_at) if self.saved_at else ""
        text = {"unsaved": T["drf_state_unsaved"], "saved": T["drf_state_saved"].format(when=when), "changed": T["drf_state_changed"], "saving": T["drf_state_saving"]}.get(state, "")
        spoken = {"unsaved": T["drf_state_a11y_unsaved"], "saved": T["drf_state_a11y_saved"].format(when=when), "changed": T["drf_state_a11y_changed"], "saving": T["drf_state_a11y_saving"]}.get(state, "")
        tone = {"saved": "green", "changed": "orange", "unsaved": "slate", "saving": "blue"}.get(state, "slate")
        enabled = self.state == "normal" and not self.busy and not self.locked and not self.store_busy
        tip = T["drf_save_tip"] if enabled else (T["drf_save_why_making"] if (self.busy or self.locked) else T["drf_save_why_busy"])
        return {"state": state, "text": text, "a11y": spoken, "tone": tone, "button": {"key": "save", "text": T["drf_save"], "a11y": T["drf_save_a11y"], "enabled": enabled, "tip": tip}}

    def save_vm(self):
        """`저장` 단추·저장 상태만 — 글을 칠 때나 저장이 끝났을 때 화면 전체의 뷰모델을 다시 만들지 않고 이것만 읽는다(저장 기능이 없거나 초안이 없으면 None)."""
        return self._save_vm() if self.can_save and self.result is not None else None

    def _actions(self):
        """아래 고정 행동 줄 — 단일 스텝 글쓰기의 ② 초안 작성 단계라 주요 단추는 `검토로 보내기` 하나다(③으로 이어 간다).
        복사 단추들은 보조로 남기고, `네이버 글쓰기 열기` 는 발행 단계(④)로 옮겼다."""
        enabled = self.state == "normal" and not self.busy
        buttons = [{"key": "bridge", "text": T["drf_bridge"], "kind": "primary", "copied": False, "enabled": enabled, "a11y": T["drf_bridge_a11y"], "tip": T["drf_bridge_tip"] if enabled else T["drf_bridge_why_making"]}]      # 검토로 보내기 — 같은 화면의 ③ 검토·수정 단계로
        if self.can_save:
            save = self._save_vm()["button"]
            buttons.append({"key": "save", "text": save["text"], "kind": "secondary", "copied": False, "enabled": save["enabled"], "a11y": save["a11y"], "tip": save["tip"]})
        for key, text, kind in (("all", T["drf_copy_all"], "secondary"), ("title", T["drf_copy_title"], "ghost"), ("body", T["drf_copy_body"], "ghost")):
            done = key in self.copied
            buttons.append({"key": key, "text": self.copied_text(key) if done else text, "kind": kind, "copied": done, "enabled": enabled, "a11y": text, "tip": T["drf_copy_tip_" + key]})
        return {"a11y": T["drf_actions_a11y"], "buttons": buttons}

    def open_button_vm(self):
        """발행 단계(④)의 `네이버 글쓰기 열기` — `(주소, 못 켜는 까닭)` 을 단추 모양으로."""
        url, why = self.open_info()
        enabled = self.state == "normal" and not self.busy and bool(url)
        return {"text": T["drf_wf_publish_open"], "a11y": T["drf_wf_publish_open_a11y"], "enabled": enabled, "tip": why or T["drf_open_tip"], "url": url}

    def editor_status(self):
        """편집기 아래 줄 — 글자 수와 고친 정도. 글자를 칠 때마다 이것만 다시 만들어 보인다(화면 전체를 다시 그리지 않는다)."""
        body = self.draft_body()
        count = rules.count_text(self.body)
        edited = self.title_edited() or self.body_edited()
        changed = rules.changed_chars(body.selected_title, body.titles, self.title, body.body_text, self.body, self.ai_marks) if body is not None and edited else 0
        status = {"count_text": T["drf_count"].format(n=count[0], m=count[1]), "edit_text": T["drf_edit_some"].format(n=changed) if edited else T["drf_edit_none"], "edited": edited,
                  "completeness": self.completeness_vm(), "style_check": self.style_check_vm()}
        if self.can_save:
            saved = self._save_vm()
            status["save_text"], status["save_a11y"], status["save_tone"] = saved["text"], saved["a11y"], saved["tone"]
        return status

    def _normal(self):
        result = self.result
        names = dict(result.blog_names)
        title_pick = self.title_picks()
        return {
            "context": {"candidate": T["drf_ctx_candidate"].format(title=rules.shown(self.target.title, 80)) if self.target is not None and self.target.title else "",
                        "made": T["drf_ctx_made"].format(blog=_blog_label(result.blog, names), post_type=result.post_type), "a11y": T["drf_ctx_a11y"]},
            "completeness": self.completeness_vm(),
            "style_check": self.style_check_vm(),
            "options": self._options(),
            "reference": self._reference(),
            "title_box": {"label": T["drf_title_label"], "value": self.title, "a11y": T["drf_title_input_a11y"], "picks_title": T["drf_title_picks"], "picks": title_pick, "edited": self.title_edited(),
                          "editable": not self.locked, "locked_text": T["drf_edit_locked"] if self.locked else ""},
            "editor": {"label": T["drf_body_label"], "value": self.body, "a11y": T["drf_body_a11y"], "min_height": rules.EDITOR_MIN_HEIGHT, "editable": not self.locked, "locked_text": T["drf_edit_locked"] if self.locked else "", **self.editor_status()},
            "side": self._side(), "actions": self._actions(),
            **({"save": self._save_vm()} if self.can_save else {}),
        }

    def view(self, diag_text=""):
        state = self.state
        vm = {"state": state, "busy": self.busy, **self._head(), **self._sample(), "notice": {"level": self.notice[0], "text": self.notice[1]} if self.notice else None,
              "reference": self._reference(),
              "loading": {"text": T["drf_saved_opening"] if self.opening else T["drf_loading"], "a11y": T["drf_loading_a11y"]},
              "error": {"title": T["drf_error_title"], "desc": T["drf_error_desc"], "button": T["drf_error_btn"], "diag": diag_text, "user": getattr(self.failure, "user_message", "") if self.failure else ""},
              "empty": self._empty(), "refused": self._refused(), "notfound": {"title": T["drf_notfound_title"], "desc": T["drf_notfound_desc"], "button": T["drf_to_topics"]},
              "normal": None}
        if state == "normal" and self.result is not None:
            vm["normal"] = self._normal()
        return vm
