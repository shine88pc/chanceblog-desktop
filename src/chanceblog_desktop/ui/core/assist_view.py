"""AI 글쓰기 길 보드(`AssistBoard`) — 점검표 카드·`AI 자동 보완` 체크·보완 방식·프롬프트·`보완하기`·복사 길·붙여 넣은 답 읽기·좌우 비교·`이대로 사용`·`추가 보완`·`되돌리기` 의 상태 기계 (AI-1c, 순수 파이썬 — 화면 도구를 모른다).

**AI 를 부르거나 요청서를 만드는 때는 `run`(`보완하기`·`추가 보완` 단추)뿐이다**(운영자 정정 K-5). 체크·방식·프롬프트·카드 펼침·화면 열기·글 고치기는 요청서·AI 를 부르지 않는다 — 이 파일에서 `prepare`·`ask`·`read`·`recheck` 를 시작하는 곳은
`run`(`prepare`)·`apply_done` 안의 이어 달리기(`ask`)·`read_answer`·`copy_request` 넷뿐이고 시험(AST)이 그 집합을 못박는다. 켜는 쪽 읽기는 `provider.available` 하나다(스위치 이름을 모른다).

계층: 공급자(어댑터 `ui/assist_adapter.py` 또는 가짜 `assist_fake.py`) 는 **작업 스레드에서만** 부른다(`self._start` 에 넘기는 `(progress, cancelled)` 람다 — `tests/test_ui_thread_rules.py` 가 못박는다). 이 파일은 `assist/`·`service/`·`content/` 를 가져오지 않는다.
공급자가 주는 값은 사전(vm)이고 글 합치기·좌우 비교는 `assist_merge`(순수)로 여기서 한다. 공급자의 고정 값 셋은 읽기만 한다(함수 호출이 아니다): `available`(직접 호출 길이 있나)·`constants`(`ask_limit`·`max_rounds`·`label_first`·`label_extra`·`modes`)·`actions`(단추 열쇠 → 이름)·`sentences`(상황 코드 → `{text, actions}`).

일하는 길: 작업 결과는 `(작업 이름, 종류, 세대 번호)` 꼬리표(`payload`)를 달고 오고, 화면 스레드의 슬롯이 `apply_done`·`apply_failed`·`apply_cancelled`·`apply_unexpected` 로 넘긴다. 세대 번호가 달라진 결과(취소·체크 해제·호스트 바뀜 뒤 늦게 온 것)는 버린다.
작업이 돌 때 보드 상태를 읽는 것은 없다 — 일감은 시작할 때 값을 복사해 들고 간다. 프롬프트·요청서·붙인 답·편집기 글은 `repr`·예외 글·로그에 없다.

호스트(보드가 글을 읽고 쓰는 접합 — `identity`·`snapshot`·`locked`·`write`)는 둘이다: 초안 화면의 `DraftHost` 와 글 고치기 화면의 `PostHost`(WIP 8 — 코어만 있고 화면 덮개는 후속 갈래다). 보드는 호스트 이름(`open(이름)`)으로 붙고 정체가 달라지면 세션을 버린다.
"""
from __future__ import annotations

from . import assist_merge as am
from .assist_text import display_names
from .text import T

# ---- 작업 이름(한 번에 하나씩) -----------------------------------------------------------------------------------------------------------
RUN_KEY, ASSESS_KEY, PREFS_KEY, ASK_KEY, SUMMARY_KEY = "assist-run", "assist-assess", "assist-prefs", "assist-ask", "assist-summary"

# ---- 단계 ------------------------------------------------------------------------------------------------------------------------------
STEP_OFF, STEP_READY, STEP_WORKING, STEP_COPY, STEP_FAILED, STEP_RESULT, STEP_APPLIED = "off", "ready", "working", "copy", "failed", "result", "applied"
STEPS = (STEP_OFF, STEP_READY, STEP_WORKING, STEP_COPY, STEP_FAILED, STEP_RESULT, STEP_APPLIED)
WORK_PREPARE, WORK_ASK, WORK_READ, WORK_MERGE = "prepare", "ask", "read", "merge"            # 일하는 중의 세부 — 요청서 만들기·직접 부탁·붙인 답 읽기·합친 글 확인

# ---- 카드 상태 -------------------------------------------------------------------------------------------------------------------------
CARD_NONE, CARD_CHECKING, CARD_READY, CARD_STALE, CARD_FAILED = "none", "checking", "ready", "stale", "failed"

# ---- 공급자가 주는 상황 문장의 코드(`assist/messages.py` 의 코드와 같은 글자 — 시험이 견준다) ---------------------------------------------------------
S_NO_CONNECTION, S_NOTHING, S_EMPTY_PASTE, S_CANCELLED, S_ROUNDS, S_SAVE_CONFIRM = "no_connection", "nothing_to_improve", "empty_paste", "cancelled", "rounds_exhausted", "save_confirm"

# ---- 단추 열쇠 열여덟(`assist/messages.py` 의 단추 이름 18개와 하나씩 짝 — 어댑터가 이름을 열쇠로 바꾼다) -------------------------------------------------
ACTION_KEYS = ("copy", "edit", "settings", "place", "prompt", "keep", "shorten", "later", "paste", "recopy", "view", "extra", "undo", "save", "leave", "continue", "again", "retry")
SHOWN_ACTIONS = tuple(key for key in ACTION_KEYS if key != "settings")                    # `설정으로` 는 그리지 않는다(AI-2b — 셸 이동 목록이 바뀌어야 한다)

VERDICT_PASS, VERDICT_REVIEW, VERDICT_BLOCK = "pass", "review", "block"


class _Session:
    """한 글에 대한 보완 세션 — 첫 `보완하기` 때 시작해 호스트가 달라지면 버린다. 글은 `(제목, 본문)` 쌍이다."""
    __slots__ = ("identity", "base", "candidate", "expected", "undo", "applied", "applied_count", "rounds")

    def __init__(self, identity, text):
        self.identity = identity
        self.base = self.candidate = self.expected = text          # 처음 글 · 다음 요청서를 만들고 선택을 합칠 글 · 적용할 때 편집기에 아직 있어야 하는 글(다르면 낡음)
        self.undo = None                                           # 첫 적용 직전 편집기 글 하나(두 번째 적용은 덮지 않는다)
        self.applied = None                                        # 마지막으로 적용한 글(그 뒤 손으로 고쳤는지 보려고)
        self.applied_count = 0                                     # 반영한 횟수(`AI 반영함` 칩은 화면 안 값뿐이다)
        self.rounds = 0                                            # 읽을 수 있는 결과가 뜬 횟수

    def __repr__(self):
        return f"_Session(rounds={self.rounds}, applied={self.applied_count}, undo={'yes' if self.undo is not None else 'no'})"


def _same(first, second):
    """호스트 정체 비교 — 초안은 같은 객체인가(`is`), 글 고치기는 `(번호, 판)` 쌍이 같은가."""
    return first is second or (isinstance(first, tuple) and isinstance(second, tuple) and first == second)


class DraftHost:
    """초안 화면의 글 — 호스트 정체는 `DraftsController.result` 객체(다시 만들기·새 초안·불러오기면 달라진다). 글은 컨트롤러의 `title`·`body`."""
    name = "draft"
    locked_key = "assist_locked"                                 # 글을 넣을 수 없을 때의 문장(`text.T` 열쇠) — 초안을 새로 만드는 중

    def __init__(self, drafts):
        self.drafts = drafts

    def identity(self):
        drafts = self.drafts
        return drafts.result if drafts.state == "normal" and drafts.result is not None else None

    def snapshot(self):
        drafts = self.drafts
        if drafts.state != "normal" or drafts.result is None:
            return None
        return {"host": self.name, "title": drafts.title, "body": drafts.body, "kind": "naver", "blog": drafts.blog or getattr(drafts.result, "blog", None),
                "post_type": drafts.post_type, "context": drafts.result}

    def locked(self):
        return bool(self.drafts.locked)

    def write(self, title, body):
        """편집기 글을 바꾼다 → 바꿨으면 True(새 초안을 만드는 중이면 False — 그 사이 글은 덮이므로 쓰지 않는다).
        컨트롤러의 `assist_write` 로 쓴다 — 글을 바꾸는 것은 `set_title`·`set_body` 와 같고, AI 가 더하고 뺀 글자를 따로 기억해 '거의 고치지 않음' 의 사람이 고친 양에서 뺀다(D-1104 ②)."""
        return bool(self.drafts.assist_write(title, body))


class PostHost:
    """글 고치기 화면의 글(POSTEDIT) — 호스트 정체는 `(edit_id, edit_revision)` 쌍이다: 다른 글을 열면 번호가, 저장에 성공하면 판이 달라지고(저장이 끝나면 고치기도 끝나 정체가 없어진다) 그때 세션 전체를 버린다.
    글은 컨트롤러가 받아 둔 칸의 글(`edit_title`·`edit_body`)이고 쓰는 길은 `edit_text_changed` 하나다 — 같은 글을 **칸(위젯)** 에 넣는 일은 화면 쪽 몫이다(초안의 `_assist_write_editor` 와 같다).
    고치는 중(`edit_mode == "editing"` 이고 읽은 원고가 있다)이 아니면 글이 없다(`snapshot` 이 None). 점검 종류는 고르는 플랫폼에서 온다 — 네이버 둘이면 `naver`(그 블로그의 채널 프로필로 잰다), Pages 면 `pages`(Blogger 는 이 흐름에 없다).
    칸에 들어가지 못하는 글(제목이 `TITLE_MAX` 를 넘는 것)과 저장하는 중의 글은 쓰지 않는다 — 저장하는 글이 AI 반영으로 바뀌면 안 되고, 칸이 글자를 말없이 잘라 버리게 두지 않는다."""
    name = "post"
    locked_key = "assist_locked_post"                            # 글을 넣을 수 없을 때의 문장(`text.T` 열쇠) — 저장하는 중이거나 제목이 칸에 들어가지 않는다
    NAVER_BLOGS = ("naver_a", "naver_b")                         # `ui/core/posts.py` 의 네이버 플랫폼 열쇠와 같은 글자(시험이 견준다 — 이 파일은 글 흐름 모듈을 가져오지 않는다)
    TITLE_MAX = 200                                              # 제목 칸의 글자 수 상한 — `content.model.MAX_TITLE` 과 같은 값(시험이 견준다)

    def __init__(self, posts):
        self.posts = posts

    def _editing(self):
        posts = self.posts
        return posts.edit_mode == "editing" and posts.edit_original is not None

    def identity(self):
        posts = self.posts
        return (posts.edit_id, posts.edit_revision) if self._editing() else None

    def snapshot(self):
        if not self._editing():
            return None
        posts = self.posts
        naver = posts.platform in self.NAVER_BLOGS
        kind, blog = ("naver", posts.platform) if naver else ("pages", None)
        return {"host": self.name, "title": posts.edit_title, "body": posts.edit_body, "kind": kind, "blog": blog, "post_type": None, "context": None,
                "measure_key": (kind, blog)}                      # 점검표를 잰 기준 — 플랫폼 칩을 바꾸면 달라져 카드가 낡음으로 보인다(네이버 A·B 는 채널 프로필이 다르다)

    def locked(self):
        """저장이 끝나지 않았으면(일감이 도는 중이거나 일감은 끝났지만 결과를 아직 못 받은 틈) 잠긴다 — 고치는 중이 아니어도 잠긴 것으로 본다."""
        return not self._editing() or bool(self.posts.edit_save_unfinished())

    def write(self, title, body):
        """칸의 글을 바꾼다(컨트롤러가 받아 둔다) → 바꿨으면 True. 잠겼거나 제목이 상한을 넘으면 False — 아무것도 바꾸지 않는다."""
        if self.locked() or not isinstance(title, str) or not isinstance(body, str) or len(title) > self.TITLE_MAX:
            return False
        return bool(self.posts.edit_text_changed(title, body))


class AssistBoard:
    callbacks = None                                         # 작업 결과를 화면 스레드로 넘기는 콜백 묶음(`on_done`·`on_error`·`on_cancel`·`on_progress`) — 앱 틀이 이어 준다(없으면 결과는 받지 않는다)

    def __init__(self, provider, runner, hosts=None):
        self.provider, self.runner = provider, runner
        self.hosts = dict(hosts or {})
        self.constants = dict(getattr(provider, "constants", None) or {})
        self.labels = dict(getattr(provider, "actions", None) or {})
        self.sentences = dict(getattr(provider, "sentences", None) or {})
        modes = tuple(self.constants.get("modes") or ())
        self.mode_keys = tuple(item[0] for item in modes)
        self.active = None                                   # 지금 보드가 붙은 호스트 이름(`draft`·`post`)
        self.identity = None
        self.serials = {"run": 0, "assess": 0, "summary": 0}
        # 설정 값 넷 — 체크·방식·프롬프트·말투 프로필(저장은 `service/assist_prefs.py`, 읽고 쓰는 일은 모두 작업 스레드)
        self.prefs = {"on": False, "mode": self.mode_keys[0] if self.mode_keys else "", "ask": "", "tone_profile": ""}
        self.tone_profiles, self.tone_profiles_broken = [], 0       # 고를 수 있는 말투 프로필 목록(번호·이름)과 읽지 못한 수 — 설정 읽기 결과로 채운다
        self.prefs_loaded = False
        self.prefs_dirty = set()                             # 읽기가 끝나기 전에 사용자가 바꾼 칸 — 읽은 값이 덮지 않는다
        self._prefs_pending = {}
        self.ask_problem = None                              # 프롬프트 점검에 걸린 문장(vm) — 없으면 None
        self._ask_synced = None
        self._ask_pending = False
        # 점검표 카드
        self.card, self.card_state, self.card_open = None, CARD_NONE, False
        self._assessed_key = None                            # 점검표를 잰 글의 '재는 기준' 표(호스트가 스냅샷에 싣는 `measure_key`, 없으면 None — 글 고치기에서 플랫폼 칩을 바꾸면 기준이 달라져 카드가 낡은 것이 된다)
        self._assess_again = False
        self._typed_while_checking = False
        # 단계
        self.phase = STEP_READY
        self.work = None                                     # {"what": …, "seconds": n}
        self.notice = None                                   # (톤, 글) 한 줄
        self.message = None                                  # 실패 단계의 문장(vm)
        self.session = None
        self.block_codes = ()                                # 앞 제안이 막힌 이유 코드들 — 다음 요청서에 이름만 이어진다
        self.undo_asked = False
        self._prepare_same = True                            # 마지막 `run` 이 요청서를 만든 글이 편집기 글과 같았나(다르면 그때 잰 점검표는 편집기 글의 것이 아니라서 카드에 넣지 않는다)
        self._clear_round()

    def __repr__(self):
        return f"AssistBoard(step={self.step()}, host={self.active}, rounds={self.session.rounds if self.session is not None else 0})"

    # ---- 한 라운드의 임시 값 ----
    def _clear_round(self):
        self.request = None                                  # 요청서 손잡이(공급자가 준 것 — 이 파일은 안을 모른다)
        self.preview, self.preview_open = None, False
        self.copy_busy, self.copy_note, self.copy_message = False, None, None
        self.pasted, self.raw_open = "", False
        self.reading, self.pieces, self.picks, self.choices = None, {}, set(), {}
        self.merge_args = {}
        self.merged, self.diff, self.summary = None, None, None
        self.result_message = None
        self.original_open = False
        self._applying = None
        self._summary_again = False

    # ---- 호스트 ----
    def _host(self):
        return self.hosts.get(self.active)

    def _snapshot(self):
        host = self._host()
        snap = host.snapshot() if host is not None else None
        return dict(snap) if snap is not None else None

    def _locked_text(self):
        """글을 넣을 수 없을 때의 문장 — 호스트가 정한 열쇠(`locked_key`: 초안은 새로 만드는 중, 글 고치기는 저장하는 중이거나 제목이 칸에 들어가지 않는 경우)이고 없으면 초안의 것이다."""
        key = getattr(self._host(), "locked_key", "assist_locked")
        return T[key] if key in T else T["assist_locked"]

    def _live_key(self):
        snap = self._snapshot()
        return snap.get("measure_key") if snap is not None else None

    def has_text(self):
        return self._snapshot() is not None

    def attach(self, name):
        """보드를 붙일 호스트 이름 — 다른 호스트로 바뀌면 세션·카드를 버린다."""
        if name != self.active:
            self._drop_all()
            self.active = name

    def sync(self):
        """호스트 정체가 달라졌으면(초안 다시 만들기·새 초안·불러오기, 글 고치기의 저장·다른 글) 세션 전체를 버린다 → 달라졌으면 True. 체크·방식·프롬프트·말투 프로필은 유지한다."""
        host = self._host()
        ident = host.identity() if host is not None else None
        if self.identity is not None and (ident is None or not _same(ident, self.identity)):
            self._drop_all()
            self.identity = ident
            return True
        if self.identity is None and ident is not None:
            self.identity = ident
        return False

    def leave(self):
        """호스트 화면을 떠났다 — 도는 일은 끊고 세션·카드는 버린다(붙인 답·미적용 결과·라운드는 사라진다 — 알려진 한계)."""
        self._drop_all()
        self.active = None

    def _drop_all(self):
        self._cancel_run()
        self.serials["assess"] += 1
        self.runner.cancel(ASSESS_KEY)
        self.card, self.card_state, self.card_open = None, CARD_NONE, False
        self._assessed_key = None
        self._assess_again = self._typed_while_checking = False
        self.session = None
        self.block_codes = ()
        self.notice = self.message = None
        self.identity = None
        self.undo_asked = False
        self.phase, self.work = STEP_READY, None
        self._clear_round()

    def _cancel_run(self):
        self.serials["run"] += 1
        self.serials["summary"] += 1
        self.runner.cancel(RUN_KEY)
        self.runner.cancel(SUMMARY_KEY)

    # ---- 일 시작 ----
    def _start(self, op, key, work, cls):
        """작업 하나를 시작한다 — 이미 같은 이름이 돌면 None. 결과는 `(작업 이름, 종류, 세대 번호)` 꼬리표를 달고 온다."""
        callbacks = dict(self.callbacks or {})
        return self.runner.start(key, work, payload=(op, cls, self.serials.get(cls, 0)), **callbacks)

    def host_shown(self, name):
        """호스트 화면이 열렸거나 다시 그려졌다 — 붙은 호스트를 알리고 설정 값(처음 한 번)과 점검표(이 글에 처음 한 번)를 읽는다. 여러 번 불러도 같다(이미 읽었으면 아무것도 안 한다). 요청서·AI 는 부르지 않는다. 이름이 `open` 이 아닌 까닭: 화면 층 소스 규칙(`test_ui_imagegate`)이 `ui/` 안 `.open` 호출의 글자 인자를 파일 모드로 읽는다 — 호스트 이름(`"draft"`)의 a 가 쓰기 모드로 보인다."""
        self.attach(name)
        self.sync()
        started = []
        if not self.has_text():
            return tuple(started)
        if not self.prefs_loaded and not self.runner.running(PREFS_KEY):
            self._prefs_load()
            started.append("prefs")
        if self.card_state == CARD_NONE and self.start_assess() == "started":
            started.append("assess")
        return tuple(started)

    # ---- 설정 값 넷 ----
    def _prefs_load(self):
        job = self._start("prefs_load", PREFS_KEY, lambda progress, cancelled: self.provider.load_prefs(progress, cancelled), "prefs")
        return job is not None

    def _queue_prefs(self, change):
        self._prefs_pending.update(change)
        self._flush_prefs()

    def _flush_prefs(self):
        if not self._prefs_pending or self.runner.running(PREFS_KEY):
            return
        change = dict(self._prefs_pending)
        if self._start("prefs_save", PREFS_KEY, lambda progress, cancelled: self.provider.save_prefs(change, progress, cancelled), "prefs") is not None:
            self._prefs_pending.clear()

    def set_on(self, flag):
        """체크박스 — 바뀌는 즉시 저장한다. 켜면 `ready`, 끄면 어느 단계에서든 `off`: 도는 일은 끊고 늦게 오는 결과는 버리며 미적용 결과·붙인 답·선택은 버린다(글은 한 글자도 안 바뀐다).
        적용한 뒤라면 `AI 반영함` 칩과 `되돌리기` 한 단추는 남는다. 방식·프롬프트 값은 지우지 않는다. 요청서·AI 는 부르지 않는다."""
        flag = bool(flag)
        if self.prefs["on"] == flag:
            return {"status": "same"}
        self.prefs["on"] = flag
        self.prefs_dirty.add("on")
        self.notice = None
        if not flag:
            self._cancel_run()
            self._clear_round()
            self.block_codes = ()
            self.message = None
            self.phase, self.work = STEP_READY, None
            if self.session is not None:
                self.session.candidate = self.session.expected          # 확정하지 않은 선택은 버린다(라운드·되돌리기 값은 그대로)
        self._queue_prefs({"on": flag})
        return {"status": "on" if flag else "off"}

    def set_mode(self, key):
        """보완 방식 — 목록에 있는 열쇠만. 바뀌는 즉시 저장한다. 요청서·AI 는 부르지 않는다."""
        if key not in self.mode_keys:
            return {"status": "unknown"}
        if self.prefs["mode"] == key:
            return {"status": "same"}
        self.prefs["mode"] = key
        self.prefs_dirty.add("mode")
        self._queue_prefs({"mode": key})
        return {"status": "changed"}

    def set_tone_profile(self, key):
        """말투 프로필 고르기 — ''(적용 안 함)이나 목록에 있는 번호만. 바뀌는 즉시 저장한다. 요청서·AI 는 부르지 않는다."""
        key = key if isinstance(key, str) else ""
        if key and key not in {item.get("id") for item in self.tone_profiles if isinstance(item, dict)}:
            return {"status": "unknown"}
        if self.prefs["tone_profile"] == key:
            return {"status": "same"}
        self.prefs["tone_profile"] = key
        self.prefs_dirty.add("tone_profile")
        self._queue_prefs({"tone_profile": key})
        return {"status": "changed"}

    def set_ask(self, text):
        """프롬프트 칸 글이 바뀌었다 — 점검하고 저장하는 일을 합쳐서(실행 1 + 대기 1, 타이머 없음) 한다. 걸리면 저장하지 않는다. 요청서·AI 는 부르지 않는다."""
        text = text if isinstance(text, str) else ""
        if text == self.prefs["ask"]:
            return {"status": "same"}
        self.prefs["ask"] = text
        self.prefs_dirty.add("ask")
        self._sync_ask()
        return {"status": "changed"}

    def commit_ask(self):
        """마지막 값 확정 — 포커스를 잃을 때·`보완하기` 를 누를 때·창을 닫을 때. 아직 점검·저장하지 않은 글이 있으면 시작한다 → 시작했거나 기다리게 했으면 True."""
        if self._ask_synced == self.prefs["ask"] and not self._ask_pending:
            return False
        self._sync_ask()
        return True

    def _sync_ask(self):
        if self.runner.running(ASK_KEY):
            self._ask_pending = True
            return
        text = self.prefs["ask"]
        if self._start("ask_sync", ASK_KEY, lambda progress, cancelled: self.provider.sync_ask(text, progress, cancelled), "ask") is None:
            self._ask_pending = True

    # ---- 점검표 카드 ----
    def start_assess(self):
        """점검표를 새로 잰다(규칙 점검 — AI·접속 없음) — 화면 열림·`다시 점검`·적용/되돌리기 직후·`보완하기` 안에서만. 작업 스레드에서 한다."""
        snap = self._snapshot()
        if snap is None:
            return "unavailable"
        if self.runner.running(ASSESS_KEY):
            self._assess_again = True
            return "busy"
        spec = {"snapshot": snap}
        self._typed_while_checking = False
        self._assessed_key = snap.get("measure_key")
        if self._start("assess", ASSESS_KEY, lambda progress, cancelled: self.provider.assess(spec, progress, cancelled), "assess") is None:
            self._assess_again = True
            return "busy"
        self.card_state = CARD_CHECKING
        return "started"

    def recheck(self):
        return {"status": self.start_assess()}

    def toggle_card(self):
        self.card_open = not self.card_open
        return {"status": "open" if self.card_open else "closed"}

    def text_changed(self):
        """편집기 글을 쳤다 — 점검표를 '낡음' 으로만 표시한다(다시 재지 않는다 — 타이머·디바운스 없음). 값만 바꾸고 아무것도 시작하지 않는다."""
        if self.card_state == CARD_READY:
            self.card_state = CARD_STALE
        elif self.card_state == CARD_CHECKING:
            self._typed_while_checking = True

    # ---- 눌림 조건 ----
    def _max_rounds(self):
        value = self.constants.get("max_rounds")
        return value if type(value) is int and value > 0 else 4

    def rounds_made(self):
        return self.session.rounds if self.session is not None else 0

    def rounds_exhausted(self):
        return self.rounds_made() >= self._max_rounds()

    def run_label(self):
        return self.constants.get("label_extra" if self.rounds_made() >= 1 else "label_first", "")

    def _mode_item(self):
        """지금 방식 항목 `{key, label, enabled, reason}` — 점검표가 아직 없으면 사용 가능으로 본다(점검은 `보완하기` 안에서 다시 한다)."""
        items = list((self.card or {}).get("modes") or ())
        for item in items:
            if item.get("key") == self.prefs["mode"]:
                return item
        for key, label in tuple(self.constants.get("modes") or ()):
            if key == self.prefs["mode"]:
                return {"key": key, "label": label, "enabled": True, "reason": ""}
        return {"key": self.prefs["mode"], "label": "", "enabled": True, "reason": ""}

    def run_state(self):
        """`보완하기`·`추가 보완` 단추가 눌리나 → `(눌림, 안 눌릴 때 이유 한 줄)`. 눌림 = (방식 사용 가능 또는 프롬프트에 글) 그리고 프롬프트 점검 통과 그리고 일하는 중 아님 그리고 라운드가 안 끝남."""
        host = self._host()
        if host is None or self.phase != STEP_READY or self.runner.running(RUN_KEY):
            return False, ""
        if self.rounds_exhausted():
            return False, self._sentence_text(S_ROUNDS)
        if self.ask_problem is not None:
            return False, self.ask_problem.get("text", "")
        item = self._mode_item()
        if not item.get("enabled", True) and not self.prefs["ask"].strip():
            return False, item.get("reason", "")
        if host.locked():
            return False, ""
        return True, ""

    # ---- 보완하기 / 추가 보완 ----
    def _assist_before_call(self):
        """**열린 칸** — 앱이 AI 를 직접 부르기 **전에 정확히 한 번**(직접 길만) 불린다. 지금은 늘 참이다(AI-2b 가 첫 사용 확인창으로 바꾼다). 거짓이면 호출은 하지 않는다."""
        return True

    def run(self):
        """`보완하기`·`추가 보완` 단추 — 요청서를 만드는 **유일한 시작점**. 시작하지 못하면 이유를 상태로 돌려준다(`unavailable`·`locked`·`blocked`·`busy`·`stale`)."""
        self.sync()
        if not self.prefs["on"] or self.phase != STEP_READY:
            return {"status": "unavailable"}
        host = self._host()
        snap = self._snapshot()
        if host is None or snap is None:
            return {"status": "unavailable"}
        if host.locked():
            return {"status": "locked"}
        if not self.run_state()[0]:
            return {"status": "blocked"}
        if self.runner.running(RUN_KEY):
            return {"status": "busy"}
        self.commit_ask()
        if self._ensure_session(snap) == "stale":
            self.notice = ("warn", T["assist_stale"])
            return {"status": "stale"}
        session = self.session
        self._prepare_same = session.candidate == (snap["title"], snap["body"])
        fresh = self.card_state == CARD_READY and self._prepare_same
        spec = {"snapshot": dict(snap, title=session.candidate[0], body=session.candidate[1]), "mode": self.prefs["mode"], "ask": self.prefs["ask"], "round": session.rounds + 1,
                "report": (self.card or {}).get("report") if fresh else None, "blocked": tuple(self.block_codes), "tone_profile": self.prefs["tone_profile"]}
        self.serials["run"] += 1
        self._clear_round()
        self.message = self.notice = None
        job = self._start("prepare", RUN_KEY, lambda progress, cancelled: self.provider.prepare(spec, progress, cancelled), "run")
        if job is None:
            return {"status": "busy"}
        self.phase, self.work = STEP_WORKING, {"what": WORK_PREPARE, "seconds": 0}
        return {"status": "started"}

    def _ensure_session(self, snap):
        """요청서를 만들 글을 정한다 — 세션을 만들거나 이어 간다. 이어 가는 중 편집기 글이 바뀌었으면 낡음('stale': 확정하지 않은 선택은 버리고 편집기 글로 다시 시작)."""
        text = (snap["title"], snap["body"])
        session = self.session
        if session is None:
            self.session = _Session(self.identity, text)
            return "new"
        if session.undo is not None or session.rounds == 0:
            session.candidate = session.expected = text                                   # 적용한 뒤에는 편집기가 진실이고, 읽을 수 있는 결과가 아직 없으면 지금 글에서 다시 시작한다
            if session.rounds == 0:
                session.base = text
            return "ok"
        if text != session.expected:
            session.candidate = session.expected = text
            return "stale"
        return "ok"

    def cancel(self):
        """`취소` — 도는 일을 끊고 늦게 오는 결과는 버린다. 글은 그대로다. 합친 글을 확인하던 중이면 결과 화면으로, 그 밖에는 `ready` 로."""
        self.sync()
        if self.phase not in (STEP_WORKING, STEP_COPY):
            return {"status": "unavailable"}
        what = (self.work or {}).get("what")
        self._cancel_run()
        if what == WORK_MERGE:
            self.phase, self.work, self._applying = STEP_RESULT, None, None
            return {"status": "cancelled"}
        self._clear_round()
        self.phase, self.work = STEP_READY, None
        self.notice = ("info", self._sentence_text(S_CANCELLED))
        return {"status": "cancelled"}

    def tick(self):
        """직접 길 진행 표시의 1초 단발 틱 — 초만 올린다(시험은 이 함수를 직접 부른다) → 올렸으면 True."""
        if self.phase == STEP_WORKING and (self.work or {}).get("what") == WORK_ASK:
            self.work["seconds"] += 1
            return True
        return False

    # ---- 복사 길 ----
    def toggle_preview(self):
        self.preview_open = not self.preview_open
        return {"status": "open" if self.preview_open else "closed"}

    def copy_request(self):
        """`복사` 단추 — 요청서를 보내기 직전에 한 번 더 점검하고(작업 스레드) 통과하면 클립보드에 넣을 글을 효과로 돌려준다(클립보드는 이 단추에서만)."""
        self.sync()
        if self.phase != STEP_COPY or self.request is None or self.copy_busy:
            return {"status": "unavailable"}
        if self.runner.running(RUN_KEY):
            return {"status": "busy"}
        spec = {"request": self.request}
        self.copy_note, self.copy_message = None, None
        if self._start("recheck", RUN_KEY, lambda progress, cancelled: self.provider.recheck(spec, progress, cancelled), "run") is None:
            return {"status": "busy"}
        self.copy_busy = True
        return {"status": "started"}

    def copied(self, ok):
        """셸이 클립보드에 넣은 결과."""
        self.copy_note = ("ok", T["assist_copied"]) if ok else ("error", T["assist_copy_failed"])
        return {"status": "copied" if ok else "failed"}

    def read_answer(self, text):
        """`답 읽기` 단추 — 붙여 넣은 글을 읽는다(작업 스레드). 빈 글이면 읽지 않고 문장만 보인다. 붙여 넣기 칸에 치는 것은 읽기를 시작하지 않는다."""
        self.sync()
        if self.phase != STEP_COPY or self.request is None:
            return {"status": "unavailable"}
        if not isinstance(text, str) or not text.strip():
            self.copy_message = self._message(S_EMPTY_PASTE)
            return {"status": "empty"}
        if self.runner.running(RUN_KEY):
            return {"status": "busy"}
        spec = {"request": self.request, "text": text}
        if self._start("read", RUN_KEY, lambda progress, cancelled: self.provider.read(spec, progress, cancelled), "run") is None:
            return {"status": "busy"}
        self.pasted = text
        self.copy_message = self.copy_note = None
        self.phase, self.work = STEP_WORKING, {"what": WORK_READ, "seconds": 0}
        return {"status": "started"}

    # ---- 일 결과 받기(화면 스레드) ----
    def apply_done(self, payload, result):
        """작업이 끝났다 → 효과 사전(`status`·`copy`·`editor` …). 세대 번호가 달라진 결과는 버린다(그래도 기다리던 같은 이름의 일은 이어서 시작한다)."""
        op, cls, serial = payload
        out = {}
        self.sync()                                                                           # 그 사이 글이 다른 글로 바뀌었으면 세대 번호가 올라가 이 결과는 버려진다
        if self.serials.get(cls, serial) == serial:
            handler = getattr(self, "_done_" + op, None)
            out = (handler(result) if handler is not None else None) or {}
        self._after(op)
        return out

    def apply_failed(self, payload, failure):
        op, cls, serial = payload
        self.sync()
        if self.serials.get(cls, serial) == serial:
            self._fail_op(op)
        self._after(op)
        return {}

    def apply_cancelled(self, payload):
        return self.apply_failed(payload, None)

    def apply_unexpected(self, payload, error):
        return self.apply_failed(payload, error)

    def _after(self, op):
        """같은 이름의 일이 끝났다 — 기다리던 한 번을 시작한다."""
        if op in ("prefs_load", "prefs_save"):
            self._flush_prefs()
        elif op == "ask_sync" and self._ask_pending:
            self._ask_pending = False
            self._sync_ask()
        elif op == "assess" and self._assess_again:
            self._assess_again = False
            self.start_assess()
        elif op == "summary" and self._summary_again:
            self._summary_again = False
            self._start_summary()

    def _fail_op(self, op):
        if op == "assess":
            self.card_state = CARD_FAILED
        elif op == "summary":
            self.summary = {"state": "unknown"}
        elif op in ("prepare", "ask", "read"):
            self._fail(self._generic_failure())
        elif op == "check":
            self._applying = None
            self.phase, self.work = STEP_RESULT, None
            self.result_message = self._generic_failure()
        elif op == "recheck":
            self.copy_busy = False
            self.copy_message = self._generic_failure()

    def _generic_failure(self):
        edit = self.labels.get("edit", "")
        return {"code": "error", "text": T["job_failed"], "actions": [{"key": "edit", "text": edit}] if edit else [], "where": None}

    def _fail(self, message):
        """실패 단계로 — 문장과 단추들. 요청서가 만들어져 있었으면 남긴다(`복사`·`요청서 다시 복사` 가 복사 단계로 돌아가 쓴다) — 닫으면(`close_failed`) 버린다."""
        self.message = message
        self.work = None
        self.phase = STEP_FAILED
        self.copy_busy = False

    def _done_prefs_load(self, result):
        data = result if isinstance(result, dict) else {}
        profiles = data.get("tone_profiles")
        self.tone_profiles = [item for item in profiles if isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("name"), str)] if isinstance(profiles, list) else []
        self.tone_profiles_broken = data.get("tone_profiles_broken") if type(data.get("tone_profiles_broken")) is int else 0
        for name in ("on", "mode", "ask", "tone_profile"):
            if name in data and name not in self.prefs_dirty:
                value = data[name]
                if name == "on" and type(value) is bool:
                    self.prefs["on"] = value
                elif name == "mode" and value in self.mode_keys:
                    self.prefs["mode"] = value
                elif name == "ask" and isinstance(value, str):
                    self.prefs["ask"] = value
                    self._ask_synced = value
                elif name == "tone_profile" and isinstance(value, str):
                    self.prefs["tone_profile"] = value
        if self.prefs["tone_profile"] and self.prefs["tone_profile"] not in {item["id"] for item in self.tone_profiles}:
            self.prefs["tone_profile"] = ""                       # 지워졌거나 읽지 못하는 프로필은 적용 안 함으로 되돌리고 저장한다(초안 만들기가 막히지 않게)
            self.prefs_dirty.add("tone_profile")
            self._queue_prefs({"tone_profile": ""})
        self.prefs_loaded = True

    def _done_prefs_save(self, result):
        return None

    def _done_ask_sync(self, result):
        data = result if isinstance(result, dict) else {}
        if data.get("text") == self.prefs["ask"]:
            self.ask_problem = data.get("problem")
            self._ask_synced = data.get("text")

    def _done_assess(self, result):
        if not isinstance(result, dict):
            self.card_state = CARD_FAILED
            return
        self.card = result
        self.card_state = CARD_STALE if self._typed_while_checking else CARD_READY
        self._typed_while_checking = False

    def _done_prepare(self, result):
        data = result if isinstance(result, dict) else {}
        card = data.get("card")
        if isinstance(card, dict) and self._prepare_same:                                     # 요청서를 만드는 일 안에서 점검표가 낡았으면 새로 쟀다 — 편집기 글과 같은 글을 쟀을 때만 카드를 갈아 끼운다
            self.card, self.card_state, self._typed_while_checking = card, CARD_READY, False
        if data.get("refusal"):
            self._fail(data["refusal"])
            return
        if data.get("request") is None:
            self._fail(self._generic_failure())
            return
        self.request, self.preview = data["request"], data.get("preview")
        if not self.provider.available:                                                       # 복사 길 — 요청서·약관·붙여 넣기 칸
            self.phase, self.work = STEP_COPY, None
            return
        if not self._assist_before_call():                                                    # 직접 길 — 호출 **전에 정확히 한 번**(거짓이면 호출 0)
            self._clear_round()
            self.phase, self.work = STEP_READY, None
            return
        spec = {"request": self.request}
        self.work = {"what": WORK_ASK, "seconds": 0}
        if self._start("ask", RUN_KEY, lambda progress, cancelled: self.provider.ask(spec, progress, cancelled), "run") is None:
            self._fail(self._generic_failure())

    def _done_recheck(self, result):
        data = result if isinstance(result, dict) else {}
        self.copy_busy = False
        if data.get("ok") and isinstance(data.get("text"), str):
            return {"status": "copy", "copy": data["text"]}
        self.copy_message = data.get("message") or self._generic_failure()
        return {"status": "blocked"}

    def _done_read(self, result):
        data = result if isinstance(result, dict) else {}
        if data.get("message"):
            self._fail(data["message"])
            return
        reading = data.get("reading")
        if not isinstance(reading, dict) or not reading.get("pieces"):
            self._fail(self._generic_failure())
            return
        self._show_reading(reading)

    def _done_ask(self, result):
        self._done_read(result)

    # ---- 결과 ----
    def _show_reading(self, reading):
        session = self.session
        self.reading = reading
        self.pieces = {piece.number: piece for piece in reading["pieces"]}
        self.merge_args = {"kind": reading["kind"], "title_limit": reading.get("title_limit")}
        self.block_codes = tuple(reading.get("block_codes", ()))
        self.picks, self.choices = set(), {}
        for item in reading["items"]:
            number = item["number"]
            if item["verdict"] == VERDICT_PASS and self._selectable(number)[0]:
                self.picks.add(number)
        session.rounds += 1                                                                    # 읽을 수 있는 결과가 화면에 뜬 때 센다 — 실패·못 읽은 답·취소는 세지 않는다
        self.request, self.preview, self.preview_open = None, None, False
        self.message = self.copy_message = self.copy_note = None
        self.copy_busy = False
        self.phase, self.work = STEP_RESULT, None
        self._recompute()
        self._start_summary()

    def _selectable(self, number):
        """제안 하나를 고를 수 있나 → `(고를 수 있다, 못 고르는 이유 글)` — 관문(막힘·잘림·모양 문제)·화면 막힘(링크·비밀 모양)·합칠 자리(소제목을 못 찾음·지원하지 않는 종류)."""
        item = next((entry for entry in (self.reading or {}).get("items", ()) if entry["number"] == number), None)
        piece = self.pieces.get(number)
        if item is None or piece is None:
            return False, T["assist_pick_blocked"]
        if not item.get("selectable", False):
            return False, item.get("blocked_text") or T["assist_pick_blocked"]
        if piece.problems:
            return False, T["assist_block_markup" if am.PROBLEM_MARKUP in piece.problems else "assist_block_secret"]
        base = self.session.candidate[1]
        try:
            reason = am.blocked_reason(base, piece, **self.merge_args)
        except ValueError:
            return False, T["assist_pick_blocked"]
        names = {am.SKIP_NOWHERE: "assist_merge_nowhere", am.SKIP_UNSUPPORTED: "assist_unsupported_kind", am.SKIP_BLOCKED: "assist_block_markup", am.SKIP_EMPTY: "assist_pick_blocked"}
        if reason:
            return False, T[names.get(reason, "assist_pick_blocked")]
        return True, ""

    def _recompute(self):
        """고른 제안을 합친 글과 좌우 비교를 다시 만든다(순수 계산 — 선형 시간)."""
        session = self.session
        selected = [self.pieces[number] for number in sorted(self.picks) if number in self.pieces]
        try:
            merged = am.merge(session.candidate[1], selected, choices=self.choices, **self.merge_args)
            diff = am.diff_rows(session.candidate[1], merged.body, tags=merged.tags, **self.merge_args)
        except ValueError:
            merged = diff = None
        self.merged, self.diff = merged, diff

    def pick(self, number, flag):
        """제안 하나의 `반영` 상자 — 고를 수 없는 제안은 못 바꾼다. 바꿀 때마다 합친 글·비교·요약만 다시 만든다 → 바꿨으면 True."""
        self.sync()
        if self.phase != STEP_RESULT or self.reading is None or not self._selectable(number)[0]:
            return {"status": "unavailable"}
        if flag:
            self.picks.add(number)
        else:
            self.picks.discard(number)
            self.choices.pop(number, None)
        self._recompute()
        self._start_summary()
        return {"status": "picked" if flag else "unpicked"}

    def pick_title(self, number, index):
        """제목 후보 하나를 골랐다(라디오) — 그 제안도 함께 고른 것으로 친다."""
        self.sync()
        piece = self.pieces.get(number)
        if self.phase != STEP_RESULT or piece is None or piece.kind != am.PIECE_TITLE or type(index) is not int or not 0 <= index < len(piece.titles) or not self._selectable(number)[0]:
            return {"status": "unavailable"}
        self.picks.add(number)
        self.choices[number] = index
        self._recompute()
        self._start_summary()
        return {"status": "picked"}

    def toggle_original(self):
        self.original_open = not self.original_open
        return {"status": "open" if self.original_open else "closed"}

    def _summary_spec(self):
        session = self.session
        if session is None or self.merged is None or not self.merged.applied:
            return None
        return {"snapshot": dict(self._snapshot() or {}, title=session.candidate[0], body=session.candidate[1]), "before": session.candidate,
                "after": (self.merged.title if self.merged.title is not None else session.candidate[0], self.merged.body)}

    def _start_summary(self):
        """요약(보완된 부분) — 지금 고른 제안을 합친 글로 점검표를 다시 재서 견준다(작업 스레드, 선택이 바뀔 때마다 마지막 것만)."""
        self.serials["summary"] += 1
        spec = self._summary_spec()
        if spec is None:
            self.summary = None
            return
        self.summary = {"state": "working"}
        if self.runner.running(SUMMARY_KEY):
            self._summary_again = True
            return
        if self._start("summary", SUMMARY_KEY, lambda progress, cancelled: self.provider.summarize(spec, progress, cancelled), "summary") is None:
            self._summary_again = True

    def _done_summary(self, result):
        self.summary = dict(result, state="ready") if isinstance(result, dict) else {"state": "unknown"}

    # ---- 적용·추가 보완·되돌리기 ----
    def _final_text(self):
        session = self.session
        merged = self.merged
        return (merged.title if merged.title is not None else session.candidate[0], merged.body)

    def can_use(self):
        return self.phase == STEP_RESULT and self.merged is not None and bool(self.merged.applied)

    def use_result(self):
        """`이대로 사용` — ① 낡음 판정(편집기 글이 처음 글 + 직전 적용 결과와 다르면 적용 0) ② 고른 제안을 합친 글 ③ 합친 글 점검(작업 스레드 — 막히면 적용 0) ④ 첫 적용이면 되돌리기 스냅샷 ⑤ 편집기에 쓴다."""
        self.sync()
        if self.phase != STEP_RESULT or not self.can_use():
            return {"status": "unavailable"}
        host, snap = self._host(), self._snapshot()
        if host is None or snap is None:
            return {"status": "unavailable"}
        if host.locked():
            self.result_message = {"code": "locked", "text": self._locked_text(), "actions": [], "where": None}
            return {"status": "locked"}
        if (snap["title"], snap["body"]) != self.session.expected:
            return self._drop_stale()
        title, body = self._final_text()
        if self.runner.running(RUN_KEY):
            return {"status": "busy"}
        spec = {"snapshot": dict(snap, title=title, body=body)}
        if self._start("check", RUN_KEY, lambda progress, cancelled: self.provider.check_merged(spec, progress, cancelled), "run") is None:
            return {"status": "busy"}
        self._applying = (title, body)
        self.result_message = self.notice = None
        self.phase, self.work = STEP_WORKING, {"what": WORK_MERGE, "seconds": 0}
        return {"status": "started"}

    def _drop_stale(self):
        """글이 바뀌었다 — 적용하지 않고 결과를 버린다(확정하지 않은 선택도 버리고 편집기 글에서 다시 시작)."""
        session = self.session
        snap = self._snapshot()
        if session is not None and snap is not None:
            session.candidate = session.expected = (snap["title"], snap["body"])
        self._clear_round()
        self.phase, self.work = STEP_READY, None
        self.notice = ("warn", T["assist_stale"])
        return {"status": "stale"}

    def _done_check(self, result):
        data = result if isinstance(result, dict) else {}
        applying, self._applying = self._applying, None
        self.phase, self.work = STEP_RESULT, None
        if applying is None or self.reading is None or self.session is None:
            return None
        if not data.get("ok"):
            self.result_message = data.get("message") or self._generic_failure()
            return {"status": "blocked"}
        host, snap = self._host(), self._snapshot()
        if host is None or snap is None:
            return {"status": "unavailable"}
        if host.locked():
            self.result_message = {"code": "locked", "text": self._locked_text(), "actions": [], "where": None}
            return {"status": "locked"}
        session = self.session
        if (snap["title"], snap["body"]) != session.expected:                                 # 확인하는 사이 글이 바뀌었다
            return self._drop_stale()
        if session.undo is None:
            session.undo = session.expected                                                  # 첫 적용 직전 글 하나 — 두 번째 적용은 덮지 않는다
        if not host.write(*applying):
            self.result_message = {"code": "locked", "text": self._locked_text(), "actions": [], "where": None}
            return {"status": "locked"}
        session.applied = session.candidate = session.expected = applying
        session.applied_count += 1
        self._clear_round()
        self.block_codes = ()
        self.phase, self.work = STEP_READY, None
        self.notice = ("ok", T["assist_applied"])
        self.start_assess()
        return {"status": "applied", "editor": applying}

    def more(self):
        """결과 화면의 `추가 보완` — 지금 고른 제안을 다음 요청서의 바탕 글에 **확정**하고(편집기는 아직 안 바뀐다) 프롬프트 칸을 다시 연다. 요청서는 만들지 않는다 — 다음 `run` 이 만든다."""
        self.sync()
        if self.phase != STEP_RESULT or self.session is None or self.rounds_exhausted():
            return {"status": "unavailable"}
        if self.merged is not None and self.merged.applied:
            self.session.candidate = self._final_text()
        codes = tuple(self.block_codes)
        self._clear_round()
        self.block_codes = codes
        self.phase, self.work = STEP_READY, None
        self.notice = None
        return {"status": "ready"}

    def undo(self, confirmed=False):
        """`되돌리기` — 결과 화면에서는 결과를 버린다(편집기 그대로). 적용한 뒤에는 편집기를 첫 적용 직전 글로 되돌린다: 적용 뒤 손으로 더 고쳤으면 먼저 확인(`confirm`)을 받는다."""
        self.sync()
        if self.phase == STEP_RESULT:
            self._clear_round()
            self.phase, self.work = STEP_READY, None
            return {"status": "discarded"}
        session = self.session
        host, snap = self._host(), self._snapshot()
        if session is None or session.undo is None or host is None or snap is None:
            return {"status": "unavailable"}
        if host.locked():
            self.notice = ("warn", self._locked_text())
            return {"status": "locked"}
        if (snap["title"], snap["body"]) != session.applied and not confirmed:
            self.undo_asked = True
            return {"status": "confirm", "dialog": self.undo_dialog()}
        text = session.undo
        if not host.write(*text):
            self.notice = ("warn", self._locked_text())
            return {"status": "locked"}
        session.candidate = session.expected = text
        session.undo = session.applied = None
        session.applied_count = 0
        self.undo_asked = False
        self._clear_round()
        self.block_codes = ()
        self.phase, self.work = STEP_READY, None
        self.notice = ("info", T["assist_undone"])
        self.start_assess()
        return {"status": "undone", "editor": text}

    def undo_dialog(self):
        """되돌리기 확인창(손으로 더 고친 글이 함께 사라진다) — 두 선택(`되돌리기`·`계속 쓰기`)."""
        undo, stay = self.labels.get("undo", ""), self.labels.get("continue", "")
        return {"title": T["assist_undo_confirm_title"], "body": T["assist_undo_confirm_body"], "ok": undo, "cancel": stay,
                "choices": [{"key": "undo", "text": undo, "kind": "danger"}, {"key": "stay", "text": stay, "kind": "secondary"}], "first": "stay"}

    def discard_undo_dialog(self):
        self.undo_asked = False

    # ---- 저장·나가기 ----
    def has_snapshot(self):
        """저장하기 전이라 되돌릴 수 있는 적용이 있나(호스트 글이 바뀌었으면 세션과 함께 사라졌다)."""
        self.sync()
        return self._has_undo()

    def _has_undo(self):
        return self.session is not None and self.session.undo is not None

    def save_dialog(self):
        """사용자가 직접 누른 저장(`저장` 단추·Ctrl+S)의 확인창 — 되돌릴 적용이 있을 때만(없으면 None). 본문은 `SAVE_CONFIRM` 글자 그대로, 두 선택(`저장`·`계속 쓰기`)."""
        if not self.has_snapshot():
            return None
        save, stay = self.labels.get("save", ""), self.labels.get("continue", "")
        return {"title": T["assist_save_confirm_title"], "body": self._sentence_text(S_SAVE_CONFIRM), "ok": save, "cancel": stay,
                "choices": [{"key": "save", "text": save, "kind": "primary"}, {"key": "stay", "text": stay, "kind": "secondary"}], "first": "save"}

    def saved(self):
        """저장에 성공했다 — 되돌리기 스냅샷과 단추를 지운다(`AI 반영함` 칩은 세션이 끝날 때까지 남는다). 지금 편집기 글이 새 바탕이다."""
        self.sync()
        session = self.session
        if session is None:
            return {"status": "none"}
        snap = self._snapshot()
        session.undo = session.applied = None
        if snap is not None:
            session.candidate = session.expected = (snap["title"], snap["body"])
        self.undo_asked = False
        return {"status": "saved"}

    def annotate_leave(self, dialog):
        """화면 이동·앱 닫기 확인창의 본문 끝에 `SAVE_CONFIRM` 문장을 덧붙인다(되돌릴 적용이 있을 때만) — 단추·흐름은 건드리지 않는다. 확인창이 없으면 None 그대로."""
        if dialog is None or not self.has_snapshot() or not isinstance(dialog, dict):
            return dialog
        extra = self._sentence_text(S_SAVE_CONFIRM)
        if not extra:
            return dialog
        out = dict(dialog)
        out["body"] = (str(dialog.get("body", "")) + " " + extra).strip()
        return out

    # ---- 실패 단계의 단추 ----
    def act(self, key):
        """메시지 단추 하나(`ACT_*` 열여덟 중 하나) → 효과. 처리 표는 지시서 J — `설정으로` 는 그리지 않는다."""
        self.sync()
        if key == "copy" or key == "recopy":
            if self.phase == STEP_FAILED and self.request is not None:
                self.phase, self.message = STEP_COPY, None
            return self.copy_request()
        if key == "edit":
            self._close_failed()                                                              # 직접 고치기 = AI 를 쓰지 않고 손으로 고치겠다 — 실패 문장은 할 일을 마쳤다(`failed` → `ready`, 글 불변 — 지시서 K 표). 결과·복사 단계에서는 단계를 그대로 둔다
            return {"status": "focus", "focus": "editor"}
        if key == "place":
            where = (self.message or self.copy_message or {}).get("where") if self.phase in (STEP_FAILED, STEP_COPY) else None
            if isinstance(where, dict) and where.get("kind") == "user_ask":
                self._close_failed()                                                          # 고칠 곳이 프롬프트 칸이다 — 고친 뒤 `보완하기` 를 다시 누를 수 있게 실패 단계는 닫는다(그 칸의 걸림 문장은 칸 아래에 따로 있다)
                return {"status": "focus", "focus": "ask", "select": (where.get("start", 0), where.get("end", 0))}
            return {"status": "unavailable"}
        if key in ("prompt", "shorten"):
            self._close_failed()
            return {"status": "focus", "focus": "ask", "end": key == "shorten"}
        if key in ("keep", "later"):
            self._close_failed()
            return {"status": "closed"}
        if key == "paste":
            if self.phase == STEP_FAILED and self.request is not None:
                self.phase, self.message = STEP_COPY, None
            return {"status": "focus", "focus": "paste"}
        if key == "view":
            if self.phase == STEP_FAILED and self.pasted:
                self.raw_open = True                                                          # 못 읽은 답 원문을 읽기 전용 날 글자로 보인다(고르는 상자는 없다)
                return {"status": "view"}
            return {"status": "unavailable"}
        if key == "extra":
            return self.more()
        if key == "undo":
            return self.undo()
        if key in ("again", "retry"):
            self._close_failed()
            return self.run()
        return {"status": "unavailable"}

    def _close_failed(self):
        """실패 단계를 닫는다 — `ready` 로(글 불변). 요청서·붙인 답은 버린다."""
        if self.phase == STEP_FAILED:
            self._clear_round()
            self.phase, self.message = STEP_READY, None

    def close_failed(self):
        self._close_failed()
        return {"status": "closed"}

    # ---- 글 ----
    def step(self):
        """지금 단계 — 체크가 꺼졌으면 `off`, 적용했고 되돌릴 수 있으면 `applied`(= `ready` + 칩 + 되돌리기)."""
        if not self.prefs["on"]:
            return STEP_OFF
        if self.phase == STEP_READY and self.session is not None and self.session.undo is not None:
            return STEP_APPLIED
        return self.phase

    def _sentence(self, code):
        return self.sentences.get(code) or {}

    def _sentence_text(self, code):
        return self._sentence(code).get("text", "")

    def _allowed(self, key):
        """이 단추가 지금 할 일이 있나 — 막다른 곳(눌러도 아무 일 없는 단추)을 그리지 않는다. `설정으로` 는 그리지 않는다."""
        if key not in SHOWN_ACTIONS:
            return False
        if key in ("copy", "recopy", "paste"):
            return self.request is not None and self.phase in (STEP_COPY, STEP_FAILED)
        if key == "view":
            return bool(self.pasted) and self.phase == STEP_FAILED
        if key == "undo":
            return self.phase == STEP_RESULT or self._has_undo()
        if key == "extra":
            return self.phase == STEP_RESULT and not self.rounds_exhausted()
        return True

    def _message(self, code):
        """공급자가 준 상황 문장(vm) — 할 일이 있는 단추만 붙인다."""
        item = self._sentence(code)
        keys = tuple(item.get("actions", ()))
        return {"code": code, "text": item.get("text", ""), "actions": [{"key": key, "text": self.labels.get(key, "")} for key in keys if self._allowed(key) and self.labels.get(key)], "where": None}

    def view(self):
        """화면이 그릴 값(사전) — 글·값만, 위젯은 없다. 먼저 호스트 글이 그대로인지 맞춰 본다(바뀌었으면 세션을 버린다)."""
        self.sync()
        snap = self._snapshot()
        view = {"visible": snap is not None, "host": self.active, "step": self.step(), "on": bool(self.prefs["on"]), "notice": self._notice(), "badge": None, "undo": None, "card": self._card_view(),
                "check_hint": T["assist_check_hint"], "locked": bool(self._host() is not None and self._host().locked()), "loaded": self.prefs_loaded}
        session = self.session
        if session is not None and session.applied_count > 0:
            view["badge"] = {"text": T["assist_badge"], "count": session.applied_count, "chars": len(snap["body"]) if snap is not None else 0}   # 화면 안 값뿐 — 저장하지도 보내지도 않는다
        if session is not None and session.undo is not None:
            view["undo"] = {"text": self.labels.get("undo", ""), "hint": T["assist_undo_hint"]}
        if not view["visible"] or not view["on"]:
            return view
        view.update(self._ready_view())
        step = self.phase
        if step == STEP_WORKING:
            view["working"] = self._working_view()
        elif step == STEP_COPY:
            view["copy"] = self._copy_view()
        elif step == STEP_FAILED:
            view["failed"] = self._failed_view()
        elif step == STEP_RESULT:
            view["result"] = self._result_view()
        return view

    def _notice(self):
        return {"tone": self.notice[0], "text": self.notice[1]} if self.notice is not None else None

    def _card_view(self):
        card = self.card or {}
        counts = card.get("counts") or {}
        state = self.card_state
        if state == CARD_READY and self._assessed_key is not None and self._live_key() != self._assessed_key:
            state = CARD_STALE                                                                   # 재는 기준이 달라졌다(글 고치기에서 플랫폼 칩을 바꿨다) — 잰 결과는 다른 기준의 것이다
        if state == CARD_CHECKING:
            summary = T["assist_checking"]
        elif state == CARD_FAILED:
            summary = T["assist_check_failed"]
        elif not card:
            summary = ""
        elif counts.get("lacking", 0) > 0:
            summary = T["assist_summary_some"].format(count=counts["lacking"])
        elif counts.get("unknown", 0) > 0:
            summary = T["assist_summary_unknown"].format(count=counts["unknown"])
        else:
            summary = T["assist_summary_none"]
        return {"state": state, "open": self.card_open, "title": T["assist_card_title"], "summary": summary, "rows": list(card.get("rows") or ()) if self.card_open else [], "notes": list(card.get("notes") or ()),
                "toggle": T["assist_card_close" if self.card_open else "assist_card_open"], "recheck": T["assist_recheck"], "stale": T["assist_check_stale"] if state == CARD_STALE else "",
                "busy": state == CARD_CHECKING}

    def _ready_view(self):
        limit = self.constants.get("ask_limit")
        ask = self.prefs["ask"]
        item = self._mode_item()
        enabled, why = self.run_state()
        modes = [{"key": key, "label": label, "enabled": True, "reason": ""} for key, label in tuple(self.constants.get("modes") or ())]
        for mode in modes:
            for known in (self.card or {}).get("modes") or ():
                if known.get("key") == mode["key"]:
                    mode["enabled"], mode["reason"] = bool(known.get("enabled", True)), known.get("reason", "")
        exhausted = self.rounds_exhausted()
        tone_items = [{"key": "", "label": T["assist_tone_none"]}] + [{"key": item["id"], "label": item["name"]} for item in self.tone_profiles]
        tone_hint = T["assist_tone_broken"] if self.tone_profiles_broken else (T["assist_tone_hint"] if self.tone_profiles else T["assist_tone_empty"])
        return {"mode": {"label": T["assist_mode_label"], "items": modes, "selected": self.prefs["mode"], "hint": T["assist_mode_hint"], "reason": item.get("reason", "") if not item.get("enabled", True) else ""},
                "tone": {"label": T["assist_tone_label"], "items": tone_items, "selected": self.prefs["tone_profile"], "hint": tone_hint, "enabled": bool(self.tone_profiles)},
                "ask": {"label": T["assist_ask_label"], "text": ask, "limit": limit, "count": T["assist_ask_count"].format(count=len(ask), limit=limit) if type(limit) is int else "", "over": type(limit) is int and len(ask) > limit,
                        "hint": T["assist_ask_hint"], "warn": T["assist_ask_warn"], "problem": self.ask_problem},
                "button": {"text": self.run_label(), "enabled": enabled and self.phase == STEP_READY, "why": why},
                "limit_message": self._message(S_ROUNDS) if exhausted else None}

    def _working_view(self):
        what = (self.work or {}).get("what")
        text = {WORK_PREPARE: T["assist_preparing"], WORK_READ: T["assist_checking"], WORK_MERGE: T["assist_applying"]}.get(what, "")
        if what == WORK_ASK:
            text = T["assist_calling"].format(seconds=self.work.get("seconds", 0))
        return {"what": what, "text": text, "cancel": T["assist_cancel"], "seconds": self.work.get("seconds", 0) if self.work else 0}

    def _copy_view(self):
        first = self._message(S_NO_CONNECTION)
        first["actions"] = [item for item in first["actions"] if item["key"] != "copy"]                       # `복사` 는 아래 약관 옆 단추 하나뿐이다
        return {"first_line": first, "preview": self._preview_view(), "preview_open": self.preview_open, "preview_title": T["assist_preview_title"],
                "preview_toggle": T["assist_preview_close" if self.preview_open else "assist_preview_open"], "terms": T["assist_terms"], "copy": self.labels.get("copy", ""), "busy": self.copy_busy,
                "note": {"tone": self.copy_note[0], "text": self.copy_note[1]} if self.copy_note is not None else None, "message": self.copy_message,
                "paste_label": T["assist_paste_label"], "read": T["assist_paste_read"], "cancel": T["assist_cancel"]}

    def _preview_view(self):
        """요청서 미리 보기(접힘이 기본) — `넣은 것`·`뺀 것` 줄(이름표는 쉬운 말 별칭으로)·`비밀 점검` 줄·요청서 글. 요청서는 글 원문을 싣지 않는다."""
        preview = self.preview
        if not isinstance(preview, dict):
            return None
        included, excluded = display_names(tuple(preview.get("included", ()))), display_names(tuple(preview.get("excluded", ())))
        lines = []
        if included:
            lines.append(T["assist_preview_included"].format(names=", ".join(included)))
        if excluded:
            lines.append(T["assist_preview_excluded"].format(names=", ".join(excluded)))
        lines.append(T["assist_preview_check"])
        return {"lines": lines, "text": str(preview.get("text", ""))}

    def _failed_view(self):
        message = dict(self.message or self._generic_failure())
        actions = list(message.get("actions") or ())
        keys = {item.get("key") for item in actions}
        if "edit" not in keys and self.labels.get("edit"):
            actions.append({"key": "edit", "text": self.labels["edit"]})
        where = message.get("where")
        message["actions"] = [item for item in actions if (self._allowed(item.get("key")) or item.get("key") in ("again", "retry", "prompt", "shorten", "keep", "later")) and
                              (item.get("key") != "place" or (isinstance(where, dict) and where.get("kind") == "user_ask"))]
        return {"message": message, "raw": self.pasted if self.raw_open else "", "raw_open": self.raw_open}

    def _tag(self, label_key, number):
        parts = [T[label_key]]
        if number:
            parts.append(T["assist_tag_proposal"].format(number=number))
        return " · ".join(parts)

    def _rows(self, rows):
        out = []
        for row in rows:
            if row.kind == am.ROW_FOLDED:
                out.append({"kind": "folded", "text": T["assist_folded_line"].format(count=row.count), "tag": ""})
            elif row.kind == am.ROW_ADDED:
                out.append({"kind": "added", "text": row.text, "tag": self._tag("assist_tag_added", row.number)})
            elif row.kind == am.ROW_NEW:
                out.append({"kind": "new", "text": row.text, "tag": self._tag("assist_tag_new", row.number)})
            elif row.kind == am.ROW_BEFORE:
                out.append({"kind": "before", "text": row.text, "tag": T["assist_tag_before"]})
            else:
                out.append({"kind": "same", "text": row.text, "tag": ""})
        return out

    def _result_view(self):
        reading = self.reading or {}
        items = []
        conflicts = {number for number, reason in (self.merged.skipped if self.merged is not None else ()) if reason == am.SKIP_CONFLICT}
        for item in reading.get("items", ()):
            number = item["number"]
            ok, why = self._selectable(number)
            items.append({"number": number, "label": item["label"], "tag": T["assist_tag_proposal"].format(number=number), "verdict": item["verdict"], "verdict_label": item["verdict_label"],
                          "short": list(item.get("short", ())), "reasons": list(item.get("reasons", ())), "preview": list(item.get("preview", ())), "titles": list(item.get("titles", ())),
                          "selectable": ok, "checked": ok and number in self.picks, "blocked": why, "choice": self.choices.get(number), "pick": T["assist_pick"],
                          "conflict": T["assist_merge_conflict"] if number in conflicts else ""})
        usable = self.can_use()
        exhausted = self.rounds_exhausted()
        diff = self.diff
        return {"left_title": T["assist_left_title"], "right_title": T["assist_right_title"], "left": self._rows(diff.left) if diff is not None else [], "right": self._rows(diff.right) if diff is not None else [],
                "changed": bool(diff is not None and diff.changed), "title_after": self.merged.title if self.merged is not None else None, "items": items, "counts_line": reading.get("counts_line", ""),
                "notes": list(reading.get("notes", ())), "cleaned": reading.get("cleaned", ""), "summary": self.summary, "message": self.result_message,
                "original": {"open": self.original_open, "label": T["assist_original_close" if self.original_open else "assist_original_open"]},
                "use": {"text": T["assist_use"], "enabled": usable, "why": "" if usable else T["assist_use_none"]},
                "extra": {"text": self.constants.get("label_extra", ""), "enabled": not exhausted, "why": self._sentence_text(S_ROUNDS) if exhausted else ""},
                "undo": {"text": self.labels.get("undo", ""), "hint": T["assist_undo_hint"]}}


__all__ = ["ACTION_KEYS", "ASK_KEY", "ASSESS_KEY", "AssistBoard", "CARD_CHECKING", "CARD_FAILED", "CARD_NONE", "CARD_READY", "CARD_STALE", "DraftHost", "PREFS_KEY", "PostHost", "RUN_KEY", "SHOWN_ACTIONS", "STEPS",
           "STEP_APPLIED", "STEP_COPY", "STEP_FAILED", "STEP_OFF", "STEP_READY", "STEP_RESULT", "STEP_WORKING", "SUMMARY_KEY", "S_CANCELLED", "S_EMPTY_PASTE", "S_NOTHING", "S_NO_CONNECTION", "S_ROUNDS",
           "S_SAVE_CONFIRM", "VERDICT_BLOCK", "VERDICT_PASS", "VERDICT_REVIEW", "WORK_ASK", "WORK_MERGE", "WORK_PREPARE", "WORK_READ"]
