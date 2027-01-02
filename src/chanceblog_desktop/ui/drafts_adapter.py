"""초안 작성 화면의 실제 공급자 — 서비스(`service/draft_engine.py`·`service/draft_store.py`)를 화면이 아는 모양(`ui/core/drafts.py`)으로 맞추는 얇은 어댑터다. **초안 만들기는 읽기뿐이다**: 부르는 서비스 함수는 `make_body_for_engine` 하나이고
(보관함·설정·채널 프로필 파일을 읽기 전용으로 읽는다) 후보 상태를 바꾸는 길은 없다. 저장한 초안(D-361)은 사용자가 `저장`·`열기`·`지우기` 를 눌렀을 때만 서비스(`draft_store`)를 부르는 넷(`save_draft`·`list_saved`·`open_saved`·`delete_saved`)이 한다 —
화면 코드(이 파일 포함)에는 파일을 직접 쓰는 호출이 없고 모든 쓰기는 서비스를 거친다(시험이 소스를 훑는다). 홈·설정·블로그 관리·Seed 관리·주제 후보 어댑터는 그대로다.

초안은 **후보 번호(엔진 번호 전체)로 서비스가 보관함에서 다시 읽어** 만든다 — 화면이 후보의 값을 넘기는 길이 없고, 옛 후보 보관함의 순번과 섞이는 길도 없다. 서비스 오류(`AppError`)는 **종류**(안전 판정 중지·네이버가 아닌 채널·후보 없음·선택 입력의 틀린 칸·
읽기 오류)로만 나눠 화면에 알린다 — 화면 문장은 `ui/core/text.py` 의 정해진 말이고 오류의 세부(경로·예외 이름·입력한 값)는 화면에 나가지 않는다(선택 입력의 틀린 칸은 서비스가 정한 칸 이름과 고정 이유만 보인다).
이 모듈은 PySide6 를 모른다. 무거운 모듈(`service/draft_engine`·`content/draft_body`)은 쓰는 함수 안에서 늦게 가져온다(앱이 열릴 때 정규식을 한꺼번에 만들지 않게).
"""
from __future__ import annotations

from ..errors import AppError
from ..service.context import make_context
from .adapters import is_folder
from .core.draft_rules import build_options, shown
from .core.drafts import DeletedOutcome, DraftFailure, DraftResult, DraftsProvider, ImageImport, ImageRequestCheck, ImageRequestStarted, ImportedImage, ImportedPhotoDraftPhoto, OpenedResult, PhotoDraftCheck, PhotoDraftImport, PhotoDraftStarted, PhotosRestored, PreviewSaved, RestoredImageRequest, RestoredPhotoDraft, RestoredShorts, SavedListing, SavedOutcome, SavedRow, ShortsCheck, ShortsOutput, ShortsStarted, option_failure, photo_failure, preview_failure, restored_result, save_failure
from .core.jobs import JobCancelled
from .core.text import T

KIND_OF_CODE = {"TOPIC_CANDIDATE_NOT_FOUND": "notfound", "CANDIDATE_INVALID": "invalid", "TOPIC_STORE_VERSION_UNSUPPORTED": "newer",
                "TOPIC_STORE_CORRUPT": "corrupt", "TOPIC_STORE_RECOVERY_PENDING": "corrupt", "TOPIC_FILE_INVALID": "corrupt", "SETTINGS_INVALID": "corrupt", "NAVER_PROFILE_INVALID": "corrupt",
                "TOPIC_STORE_LOCKED": "io", "DISK_FULL": "io", "FILE_WRITE_FAILED": "io", "FILE_IN_USE": "io", "FILE_PATH_TOO_LONG": "io", "DATA_DIR_UNSAFE": "io"}      # 서비스 오류 코드 → 화면이 다르게 다룰 종류(나머지는 `other`)
SENTENCE_OF_KIND = {"stopped": "drf_refused_desc", "channel": "drf_channel_desc", "notfound": "drf_fail_notfound", "invalid": "drf_fail_invalid", "io": "drf_fail_io", "newer": "drf_fail_newer",
                    "corrupt": "drf_fail_corrupt", "other": "drf_fail_other"}


def failure_of(error):
    """서비스 오류 → 화면용 실패(종류 + 진단 코드). 문장은 종류별로 정해진 쉬운 말이고 오류의 세부·경로·입력한 값은 화면에 나가지 않는다. 선택 입력의 틀린 칸만 칸 이름과 고정 이유를 보인다."""
    from ..content import draft_body as generator
    slots = getattr(error, "slots", None) or {}
    code = str(getattr(error, "code", "") or "")
    if code == "CONTENT_INVALID":
        kind = "stopped" if slots.get("항목") == generator.STOP_ITEM else "invalid"
    elif code == "DRAFT_OPTION_INVALID":
        if slots.get("항목") == "블로그":
            kind = "channel"
        else:
            return option_failure(error)
    else:
        kind = KIND_OF_CODE.get(code, "other")
    return DraftFailure(T[SENTENCE_OF_KIND[kind]], code=code, kind=kind)


def image_request_failure(error, fallback_key="pho_crew_send_failed"):
    """크루 이미지 요청·확인·가져오기에서 난 서비스 오류 → 화면용 실패. 서비스가 정한 고정 이유 문장(경로·파일 이름 없음)이 있으면 그것, 없으면 `fallback_key` 의 쉬운 말이다. 오류의 세부는 화면에 나가지 않는다."""
    return _request_failure(error, "이미지 요청", fallback_key)


def photo_draft_failure(error, fallback_key="pdr_send_failed"):
    """사진 글감 요청·확인·가져오기에서 난 서비스 오류 → 화면용 실패 — 서비스의 고정 이유 문장이 있으면 그것, 없으면 `fallback_key` 의 쉬운 말."""
    return _request_failure(error, "사진 글감 요청", fallback_key)


def shorts_failure(error, fallback_key="shorts_send_failed"):
    """쇼츠 요청·확인에서 난 서비스 오류 → 화면용 실패 — 서비스의 고정 이유 문장이 있으면 그것, 없으면 `fallback_key` 의 쉬운 말."""
    return _request_failure(error, "쇼츠 요청", fallback_key)


def _request_failure(error, subject, fallback_key):
    slots = getattr(error, "slots", None) or {}
    code = str(getattr(error, "code", "") or "")
    item = str(slots.get("항목", ""))
    head, separator, reason = item.partition(" — ")
    suggestion = str(slots.get("제안", "") or "")
    cause = getattr(error, "image_failure", None)                 # 서비스가 남긴 실패 기록(`stage`·`kind`·`at` 뿐 — 비밀값·글·경로 없다) 또는 None
    if code == "CONTENT_INVALID" and separator and head.startswith(subject) and reason:
        return DraftFailure(reason, code=code, kind="invalid", suggestion=suggestion, cause=cause)
    return DraftFailure(T[fallback_key], code=code, kind=KIND_OF_CODE.get(code, "other"), suggestion=suggestion, cause=cause)


class ServiceDraftsProvider(DraftsProvider):
    sample = False
    saving = True                                                                        # 저장한 초안(D-361) — 서비스 `draft_store` 가 한다
    previewing = True                                                                    # 미리보기 문서 저장(HTML, D-1215) — 서비스 `preview_doc` 가 한다

    def __init__(self, data_dir=None, *, context_factory=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context

    def _context(self):
        if self._data_dir is not None and not is_folder(self._data_dir):                  # 직접 정한 데이터 폴더가 없거나 파일이면 빈 화면이 아니라 쉬운 안내(홈·설정·블로그·Seed·후보와 같다)
            raise DraftFailure(T["data_dir_missing"], code="DATA_DIR_NOT_FOUND", kind="io")
        return self._factory(data_dir=self._data_dir)

    def make_draft(self, request, progress, cancelled):
        """초안을 만든다 — 읽기뿐이다(보관함·설정·채널 프로필 파일을 만들지도 올리지도 바꾸지도 않는다). 서비스 함수 하나(`make_body_for_engine`)를 부른다.
        고른 말투 프로필(보완 카드에서 고르고 `assist_prefs.json` 에 저장된 번호)이 있으면 그 숫자를 규칙 초안에도 반영한다(D-1173 — 없는 번호면 만들지 않는다).
        레퍼런스 문체 프로필(등록 참고 글 2~3편에서 규칙으로 뽑음, D-1216)도 읽기만 해 함께 돌려준다 — 있으면 초안 문체 점검을 보여 준다."""
        from ..service import assist_prefs, draft_engine
        from ..service import style_profiles
        ctx = self._context()
        try:
            options = build_options(request.options or {})
            tone_id = assist_prefs.read(assist_prefs.prefs_path(ctx.workspace)).tone_profile
            made = draft_engine.make_body_for_engine(ctx, request.candidate_id, blog=request.blog, post_type=request.post_type, options=options, photos=request.photos,
                                                     tone_profile_id=tone_id or None)
            style = style_profiles.profile_for_draft(ctx)
        except AppError as error:
            raise failure_of(error) from None
        if cancelled():
            raise JobCancelled()
        names = tuple((key, shown(name, 30)) for key, name in made.blog_names)
        return DraftResult(made.candidate_id, made.body, made.blog, made.post_type, dict(request.options or {}), names, made.blog_url, made.rejected, made.profile_found, made.channel_found, False, made.address,
                           style_profile=style)

    # ---- 저장한 초안 — 사용자가 눌렀을 때만 불린다. 서비스 오류는 종류별 쉬운 문장으로만 알린다(`save_failure` — 세부·경로·글은 화면에 나가지 않는다) ----
    def save_draft(self, request, progress, cancelled):
        """초안을 저장한다 — 서비스가 저장 직전에 키·토큰 모양을 검사해 있으면 저장하지 않는다(`DRAFT_SECRET_FOUND` → 위치·종류만). 글은 글자 그대로 넘긴다."""
        from ..content import saved_draft
        from ..service import draft_store
        ctx = self._context()
        try:
            base = saved_draft.BaseDraft.build(**request.base) if request.base else None
            saved = draft_store.save_draft(ctx, title=request.title, body=request.body, core_keywords=request.core_keywords, sub_keywords=request.sub_keywords, tags=request.tags, category=request.category,
                                           summary=request.summary, candidate_id=request.candidate_id, topic=request.topic, blog=request.blog, post_type_choice=request.post_type_choice,
                                           post_type=request.post_type, options=request.options, base=base, draft_id=request.draft_id, expected_revision=request.expected_revision)
        except AppError as error:
            raise save_failure(error) from None
        photos, problem = self._save_photos(ctx, saved.draft_id, request.photos)                          # 저장 순서: 초안 먼저, 사진 정보 나중(초안 번호가 처음 저장할 때 생긴다)
        return SavedOutcome(saved.draft_id, saved.revision, saved.updated_at, photos, problem)

    @staticmethod
    def _save_photos(ctx, draft_id, manifest):
        """사진 정보를 함께 저장한다 → `(상태, 고정 문장)` — 상태 `none`(건드리지 않았다) · `saved`(서비스에 맡겼다 — 목록이 비어 파일을 만들지 않았어도 같다) · `failed`. 초안은 이미 저장했으므로 실패해도 초안 저장을 되돌리지 않는다(어긋남은 화면이 '고쳤어요' 로 남겨 다시 저장하게 한다). 같은 `persist_analysis`(기본)로 쓴다."""
        if manifest is None:
            return "none", ""
        from ..service import photo_manifest
        failure = None
        try:
            photo_manifest.save_manifest(ctx, draft_id, manifest)
        except AppError as error:
            failure = photo_failure(error, "pho_save_fail")
            error.__traceback__ = None
        if failure is not None:
            return "failed", T["pho_save_fail"] + (" " + failure.user_message if failure.kind == "invalid" else "")
        return "saved", ""

    def list_saved(self, progress, cancelled):
        """저장한 초안 목록 — 읽기뿐이다(보관함이 없으면 빈 목록이고 파일을 만들지 않는다)."""
        from ..service import draft_store
        ctx = self._context()
        try:
            listing = draft_store.list_drafts(ctx)
        except AppError as error:
            raise save_failure(error) from None
        rows = tuple(SavedRow(entry.draft_id, entry.title, entry.topic, entry.blog, entry.updated_at, entry.chars, entry.revision) for entry in listing.entries)
        return SavedListing(rows, tuple(draft_id for draft_id, _code in listing.unreadable))

    def open_saved(self, draft_id, progress, cancelled):
        """저장한 초안을 다시 연다 — 읽기뿐이다. 후보가 지워졌거나 프로필 슬롯이 비어 있어도 열린다(이어진 후보가 있나는 `candidate` 로 알린다)."""
        from ..service import draft_store
        ctx = self._context()
        try:
            opened = draft_store.open_saved(ctx, draft_id)
        except AppError as error:
            raise save_failure(error) from None
        if cancelled():
            raise JobCancelled()
        from ..service import style_profiles                                    # 레퍼런스 문체 프로필(읽기뿐 — 없으면 None, D-1216)
        style = style_profiles.profile_for_draft(ctx)
        draft, context = opened.draft, opened.context
        photos, photos_state, trash = self._load_photos(ctx, draft_id)
        result = restored_result(draft, names=tuple((key, shown(name, 30)) for key, name in context.blog_names), blog_url=context.blog_url, address=context.address, profile_found=context.profile_found,
                                 channel_found=context.channel_found, style_profile=style)
        return OpenedResult(result, draft.draft_id, draft.revision, draft.updated_at, opened.candidate, opened.context_problem, draft.topic, draft.title, draft.body, draft.post_type_choice, photos, photos_state, trash)

    @staticmethod
    def _load_photos(ctx, draft_id):
        """저장한 초안의 사진 정보(읽기만) → `(사진 정보 또는 None, 상태, 되돌릴 사본이 있나)` — 상태 `none`·`ok`·`broken`(깨졌거나 보관 폴더가 올바르지 않다)·`unreadable`(지금 못 연다). 깨진 파일은 건드리지 않는다."""
        from ..service import photo_manifest
        loaded, state, trash = None, "none", False
        failed = False
        try:
            loaded = photo_manifest.load_manifest(ctx, draft_id)
            state = loaded.state
            trash = photo_manifest.has_trash(ctx, draft_id)
        except AppError as error:
            failed = True
            error.__traceback__ = None
        if failed:
            return None, "broken", False
        return (loaded.manifest if state == "ok" else None), state, trash

    def delete_saved(self, draft_id, progress, cancelled):
        """저장한 초안을 지운다 — 확인창을 거친 뒤에만 불린다. 서비스가 지우기 직전 상태를 백업해 둔다(안 되면 지우지 않는다)."""
        from ..service import draft_store
        ctx = self._context()
        try:
            draft_store.delete_draft(ctx, draft_id, confirmed=True)
        except AppError as error:
            raise save_failure(error) from None
        from ..service import photo_manifest
        photos = "none"
        try:
            photos = "trash" if photo_manifest.trash_manifest(ctx, draft_id, confirmed=True) == "moved" else "none"        # 완전히 지우지 않고 초안마다 한 벌뿐인 되돌릴 사본으로(운영자 확인 024) — 사진 파일은 건드리지 않는다
        except AppError as error:
            photos = "failed"                                                                               # 초안은 이미 지웠다 — 사진 정보 파일은 그대로 남아 있다(고아 찾기로 찾는다)
            error.__traceback__ = None
        return DeletedOutcome(draft_id, photos)

    def restore_photos(self, draft_id, progress, cancelled):
        """`사진 정보 되돌리기` — 되돌릴 사본을 읽어 멀쩡한지 확인한 뒤 사진 정보 파일로 되돌린다(이미 사진 정보가 있으면 덮어쓰지 않는다). 사용자가 단추를 눌렀을 때만 불린다."""
        from ..service import photo_manifest
        ctx = self._context()
        try:
            loaded = photo_manifest.restore_manifest(ctx, draft_id)
        except AppError as error:
            raise photo_failure(error) from None
        return PhotosRestored(loaded.manifest)

    def clear_photos_trash(self, draft_id, progress, cancelled):
        """`사진 정보 사본 비우기` — 확인창을 거친 뒤에만 불린다. 되돌릴 사본 하나만 지운다(사진 정보 파일·사진 파일은 그대로)."""
        from ..service import photo_manifest
        ctx = self._context()
        try:
            photo_manifest.clear_trash(ctx, draft_id, confirmed=True)
        except AppError as error:
            raise photo_failure(error, "pho_trash_clear_fail") from None
        return draft_id

    def preview_document(self, request, progress, cancelled):
        """`미리보기 문서 저장` — 제목·본문·태그와 첨부한 사진(사진 정보)을 한 파일짜리 HTML 로 저장한다(네이버 임시저장 없음, D-1215). 사용자가 누를 때만 불린다."""
        from ..service import preview_doc as preview_service
        ctx = self._context()
        try:
            saved = preview_service.save_preview(ctx, title=request.title, body=request.body, tags=tuple(request.tags or ()), manifest=request.photos, folder=request.folder or None)
        except AppError as error:
            raise preview_failure(error) from None
        if cancelled():
            raise JobCancelled()
        return PreviewSaved(saved.file_name, saved.folder, saved.embedded, tuple(saved.skipped), saved.bytes)

    # ---- 크루에 이미지 요청 — 로컬 요청 폴더에 요청 파일을 쓰고, 크루가 채운 결과와 그림 파일을 다시 검증한다(네트워크 호출 없음) ----
    def create_image_request(self, request, progress, cancelled):
        """요청 파일 하나를 원자적으로 쓴다 — 키·토큰 모양이 있으면 서비스가 쓰지 않고 거절한다."""
        from ..service import image_request as image_service
        ctx = self._context()
        spec = {"draft_id": request.draft_id, "title": request.title, "summary": request.summary, "headings": list(request.headings), "selected_headings": list(request.selected_headings),
                "style_preset": request.preset or "natural_snapshot", "tone": request.tone, "blog": request.blog, "post_type": request.post_type, "keywords": list(request.keywords)}
        try:
            made = image_service.create_request(ctx, spec)
        except AppError as error:
            raise image_request_failure(error) from None
        if cancelled():
            raise JobCancelled()
        return ImageRequestStarted(made["request_id"], made, made.get("requested_at", ""))

    def check_image_request(self, request_id, request, progress, cancelled):
        """보낸 요청의 지금 상태를 본다(읽기뿐)."""
        from ..service import image_request as image_service
        ctx = self._context()
        try:
            reply = image_service.check(ctx, request_id, request)
        except AppError as error:
            raise image_request_failure(error, "pho_crew_unverified") from None
        if cancelled():
            raise JobCancelled()
        return ImageRequestCheck(request_id, reply.state, reply.failure)

    def retry_image_request(self, request, progress, cancelled):
        """같은 초안·같은 값(앞서 보낸 요청)으로 새 요청 파일을 쓴다 — 새 요청 번호(새 폴더), 앞 요청 폴더는 그대로 남는다."""
        from ..service import image_request as image_service
        ctx = self._context()
        try:
            made = image_service.retry_request(ctx, request)
        except AppError as error:
            raise image_request_failure(error) from None
        if cancelled():
            raise JobCancelled()
        return ImageRequestStarted(made["request_id"], made, made.get("requested_at", ""))

    def import_image_request(self, request_id, request, progress, cancelled):
        """완료된 결과의 그림 파일을 다시 검증해 돌려준다 — 하나라도 걸리면 고정 문장으로 거절한다."""
        from ..service import image_request as image_service
        ctx = self._context()
        try:
            files = image_service.verified_files(ctx, request_id, request)
        except AppError as error:
            raise image_request_failure(error, "pho_crew_unverified") from None
        if cancelled():
            raise JobCancelled()
        return ImageImport(tuple(ImportedImage(item["path"], item["slot"], item["heading"], item["alt"], item["aspect_ratio"], item["target_size"]) for item in files))

    def restore_image_request(self, draft_id, progress, cancelled):
        """저장한 초안 번호와 같은 가장 새 요청을 찾는다(읽기뿐) → 없으면 None."""
        from ..service import image_request as image_service
        ctx = self._context()
        try:
            made = image_service.find_latest_for_draft(ctx, draft_id)
            if made is None:
                return None
            reply = image_service.check(ctx, made["request_id"], made)
        except AppError as error:
            raise image_request_failure(error, "pho_crew_unverified") from None
        if cancelled():
            raise JobCancelled()
        return RestoredImageRequest(made, reply.state, reply.failure)

    def switch_image_request_root(self, path, progress, cancelled):
        """사용자가 누른 `이 폴더로 바꾸기` — 대체 폴더를 `settings.json` 의 `image_request_dir` 에 저장한다(누를 때만 바뀐다)."""
        from ..service import image_request as image_service
        ctx = self._context()
        try:
            chosen = image_service.choose_root(ctx, path)
        except AppError as error:
            raise image_request_failure(error) from None
        if cancelled():
            raise JobCancelled()
        return chosen

    # ---- 사진으로 글감 만들기(① 주제·레퍼런스) — 로컬 요청 폴더에 요청 파일을 쓰고, 크루가 채운 결과를 다시 검증한다(네트워크 호출 없음) ----
    def create_photo_draft(self, request, progress, cancelled):
        """요청 파일 하나를 원자적으로 쓰고 `pending.json` 에 번호를 기억한다 — 키·토큰 모양이나 못 읽는 사진이 있으면 서비스가 쓰지 않고 거절한다."""
        from ..service import photo_draft as photo_service
        ctx = self._context()
        spec = {"title": request.title, "memo": request.memo, "photos": list(request.photos), "ref_ids": list(request.ref_ids)}
        try:
            made = photo_service.create_request(ctx, spec)
        except AppError as error:
            raise photo_draft_failure(error) from None
        if cancelled():
            raise JobCancelled()
        return PhotoDraftStarted(made["request_id"], made, made.get("requested_at", ""))

    def check_photo_draft(self, request_id, request, progress, cancelled):
        """보낸 사진 글감 요청의 지금 상태를 본다(읽기뿐)."""
        from ..service import photo_draft as photo_service
        ctx = self._context()
        try:
            reply = photo_service.check(ctx, request_id, request)
        except AppError as error:
            raise photo_draft_failure(error, "pdr_unverified") from None
        if cancelled():
            raise JobCancelled()
        return PhotoDraftCheck(request_id, reply.state)

    def import_photo_draft(self, request_id, request, progress, cancelled):
        """완료된 결과의 사진들을 다시 검증해 돌려주고 `pending.json` 을 지운다 — 하나라도 검증에 걸리면 고정 문장으로 거절한다."""
        from ..service import photo_draft as photo_service
        ctx = self._context()
        try:
            verified, missing = photo_service.verified_photos(ctx, request_id, request)
            result = photo_service.completed_result(ctx, request_id, request)
            photo_service.clear_pending(ctx)
        except AppError as error:
            raise photo_draft_failure(error, "pdr_unverified") from None
        if cancelled():
            raise JobCancelled()
        photos = tuple(ImportedPhotoDraftPhoto(item["path"], item["photo_id"], item["slot"], item["order"], item["section"], item["caption"], item["alt"],
                                               item["uncertain_label"], item["uncertain_reason"]) for item in verified)
        photos += tuple(ImportedPhotoDraftPhoto("", item["photo_id"], item["slot"], item["order"]) for item in missing)
        return PhotoDraftImport(result["draft"]["title"], result["draft"]["body"], tuple(result["draft"]["warnings"]), photos, tuple(item["photo_id"] for item in missing))

    def restore_photo_draft(self, progress, cancelled):
        """`pending.json` 이 가리키는 보낸 요청을 찾는다(읽기뿐) → 없으면 None."""
        from ..service import photo_draft as photo_service
        ctx = self._context()
        try:
            found = photo_service.pending_request(ctx)
        except AppError as error:
            raise photo_draft_failure(error, "pdr_unverified") from None
        if cancelled():
            raise JobCancelled()
        if found is None:
            return None
        request, state = found
        return RestoredPhotoDraft(request, state)

    def cancel_photo_draft(self, progress, cancelled):
        """보낸 요청 그만두기 — `pending.json` 을 지운다(요청 폴더는 남긴다, 늦게 온 완료는 무시한다)."""
        from ..service import photo_draft as photo_service
        ctx = self._context()
        try:
            photo_service.clear_pending(ctx)
        except AppError as error:
            raise photo_draft_failure(error, "pdr_send_failed") from None
        if cancelled():
            raise JobCancelled()
        return "cancelled"

    # ---- 쇼츠로 보내기 — 로컬 요청 폴더에 요청 파일을 쓰고, 크루가 채운 결과의 상태만 읽는다(네트워크 호출 없음) ----
    def create_shorts_request(self, request, progress, cancelled):
        """요청 파일 하나를 원자적으로 쓴다 — 본문이 짧거나 키·토큰 모양·못 읽는 재료가 있으면 서비스가 쓰지 않고 거절한다."""
        from ..service import shorts_request as shorts_service
        ctx = self._context()
        spec = {"draft_id": request.draft_id, "title": request.title, "body": request.body, "materials": list(request.materials),
                "selected": getattr(request, "selected", None)}
        try:
            made = shorts_service.create_request(ctx, spec)
        except AppError as error:
            raise shorts_failure(error) from None
        if cancelled():
            raise JobCancelled()
        return ShortsStarted(made["request_id"], made, made.get("requested_at", ""))

    def check_shorts_request(self, request_id, request, progress, cancelled):
        """보낸 쇼츠 요청의 지금 상태를 본다(읽기뿐)."""
        from ..service import shorts_request as shorts_service
        ctx = self._context()
        try:
            reply = shorts_service.check(ctx, request_id, request)
        except AppError as error:
            raise shorts_failure(error, "shorts_unverified") from None
        if cancelled():
            raise JobCancelled()
        return ShortsCheck(request_id, reply.state)

    def verify_shorts_output(self, request_id, request, progress, cancelled):
        """완료된 쇼츠 결과의 영상 파일을 다시 검증한다(`service/shorts_request.completed_output`, D-1206) — 없거나 다르면 고정 문장으로 거절한다."""
        from ..service import shorts_request as shorts_service
        ctx = self._context()
        try:
            found = shorts_service.completed_output(ctx, request_id, request)
        except AppError as error:
            raise shorts_failure(error, "shorts_output_missing") from None
        if cancelled():
            raise JobCancelled()
        return ShortsOutput(found["path"], int(found["bytes"]), float(found["durationSec"]), str(found["sha256"]))

    def restore_shorts_request(self, progress, cancelled):
        """`pending.json` 이 가리키는 보낸 쇼츠 요청을 찾는다(읽기뿐) → 없으면 None(D-1206)."""
        from ..service import shorts_request as shorts_service
        ctx = self._context()
        try:
            found = shorts_service.pending_request(ctx)
        except AppError as error:
            raise shorts_failure(error, "shorts_unverified") from None
        if cancelled():
            raise JobCancelled()
        if found is None:
            return None
        request, state = found
        return RestoredShorts(request, state)

    def clear_shorts_pending(self, progress, cancelled):
        """보낸 쇼츠 요청 기억을 그만둔다 — `pending.json` 을 지운다(요청 폴더는 남긴다, D-1206)."""
        from ..service import shorts_request as shorts_service
        ctx = self._context()
        try:
            shorts_service.clear_pending(ctx)
        except AppError as error:
            raise shorts_failure(error, "shorts_send_failed") from None
        if cancelled():
            raise JobCancelled()
        return "cleared"


__all__ = ["KIND_OF_CODE", "ServiceDraftsProvider", "failure_of", "image_request_failure", "photo_draft_failure", "shorts_failure"]
