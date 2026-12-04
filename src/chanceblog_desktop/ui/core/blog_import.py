"""블로그 관리의 Blogger 블로그 폼 안 '내 블로그 가져오기' 상자의 상태·규칙(INPUTS-2 B, 운영자 확인 073 ①, 설계 `docs/UI_INPUTS.md` 2절·4절, 결정 D-1129) — 순수 파이썬(화면 도구를 모른다).

무엇을 하나: Blogger 에 **로그인한 뒤** 단추 한 번으로 그 계정의 블로그 이름·번호를 구글에 한 번 물어(읽기 전용) 칩 목록으로 보여 주고, 사용자가 칩을 고르면 블로그 폼의 번호 칸(과 이름 칸)에 채운다. **저장은 하지 않는다** — 사용자가 '저장' 을 눌러야 한다.
규칙:
  · **가짜 단추를 만들지 않는다**: Blogger 로그인 스위치가 닫혀 있거나(꺼진 판) 연결 상태를 아직 못 읽었으면 상자가 없다. 로그인 전·키 보관소를 열 수 없으면 단추 없이 이유 한 줄뿐이다. 단추는 로그인한 슬롯에서만 있다.
  · **읽기 하나**: 단추를 눌렀을 때만, 한 번에 하나(Blogger 쓰기와 같은 작업 열쇠), 복원이 도는 동안은 시작하지 않는다. 공급자 호출은 작업 스레드로 넘기는 일감 안에서만 일어난다. 화면을 그리는 것만으로는 부르지 않는다.
  · 결과는 그 슬롯에만, 그리고 로그인·연결 확인·연결 끊기 같은 연결 쓰기(`BloggerController.epoch` 가 오른다)가 있기 전까지만 보인다 — 다른 계정의 낡은 목록이 남지 않는다.
  · 구글이 보낸 이름은 가린 뒤 줄여서 칩에 그리고(`blog_form.shown`), 칸에 채우기 전에 칸 규칙을 다시 지나야 한다(`BlogsController.apply_import_choice`). 실패 문장은 쉬운 말 고정 문장뿐이고 서버가 보낸 글·토큰·계정은 없다.
"""
from __future__ import annotations

from . import blog_form as bf
from . import open_state
from .blogger import SLOTS, BlogChoice, BlogList, ListBlogsRequest
from .posts_view import WRITE_KEY
from .save_gate import blocked_while_restoring
from .text import T

NAME_SHOWN = 24                                              # 칩에 보이는 이름의 길이 한도 — 가린 뒤에 줄인다(긴 이름 칩이 좁은 폼 밖으로 넘치지 않게)
FULL_SHOWN = 80                                              # 줄이기 전의 이름(툴팁·접근 이름) 길이 한도 — 이것도 가린 뒤에 줄인다
MAX_CHIPS = 50                                              # 서비스의 목록 한도(`publish/blogger_blogs.MAX_BLOGS`)와 같다 — 더 있으면 '더 있음' 표시만 한다(시험이 견준다)

HIDDEN, LOGIN, STORE, BLOCKED, READY = "hidden", "login", "store", "blocked", "ready"      # 상자의 모습: 없음 · 로그인 전(단추 없음) · 보관소 문제(단추 없음) · 단추는 있지만 꺼짐 · 단추 켜짐


class BlogImportController:
    save_gate = None                                         # 복원이 도는 중이면 참을 돌려주는 함수 — `AppState` 가 이어 준다(복원 중에는 시작하지 않는다)

    def __init__(self, provider, runner):
        self.provider, self.runner = provider, runner
        self.working = None                                  # 지금 목록을 읽는 슬롯(없으면 None)
        self.results = {}                                    # 슬롯 → (그때의 연결 세대 번호, `BlogList`)
        self.stamps = {}                                     # 슬롯 → 읽기를 시작할 때의 연결 세대 번호(`BloggerController.epoch`) — 읽은 결과에 붙인다
        self.failures = {}                                   # 슬롯 → 실패 문장(쉬운 말)
        self.chosen = {}                                     # 슬롯 → (고른 블로그 번호, 이름 처리: filled·kept·number)
        self.started = 0                                     # 시작한 읽기 수(시험이 '누르지 않으면 0' 을 본다)

    # ---- 읽기 ----
    @property
    def busy(self):
        return self.runner.running(WRITE_KEY)

    def restoring(self):
        return self.save_gate is not None and bool(self.save_gate())

    def opens(self):
        return open_state.read_open_state()

    def gate(self, slot, blogger):
        """그 슬롯의 상자 모습 → (모습, 이유 열쇠). 규칙은 이 함수 한 곳이다 — 단추를 만드는지(`blocked`·`ready`)·이유 한 줄만 보이는지(`login`·`store`)·아무것도 없는지(`hidden`)."""
        if slot not in SLOTS or not self.opens().blogger_login:
            return HIDDEN, ""
        state = blogger.slot_state(slot)
        if state is None or blogger.data is None or blogger.state != "normal":
            return HIDDEN, ""                                # 연결 상태를 아직 못 읽었다 — 로그인했는지 모르므로 단추도 이유도 지어내지 않는다
        if not state.store_ok:
            return STORE, "bgi_why_store"
        if not state.has_entry or not state.logged_in:
            return LOGIN, "bgi_login_needed"
        if self.restoring():
            return BLOCKED, "bgi_why_restoring"
        if self.busy:
            return BLOCKED, "bgi_why_busy"
        return READY, ""

    def fresh(self, slot, blogger):
        """그 슬롯의 읽은 목록 — 연결 쓰기가 없었을 때만(아니면 None)."""
        found = self.results.get(slot)
        return found[1] if found is not None and found[0] == blogger.epoch else None

    @blocked_while_restoring
    def start(self, slot, blogger, **callbacks):
        """`내 블로그 가져오기` — `(상태, 작업)`: `("off", None)` 스위치가 닫혀 있다 · `("login", None)` 로그인 전이거나 연결 상태를 모른다(단추가 없어야 하는 자리) · `("busy", None)` · `("started", 작업)`.
        요청은 슬롯 하나뿐이고(읽기 전용) 호출은 일감 안에서만 일어난다."""
        if not self.opens().blogger_login:
            return "off", None
        mode, _why = self.gate(slot, blogger)
        if mode in (HIDDEN, LOGIN, STORE):
            return "login", None
        if mode != READY:
            return "busy", None
        request = ListBlogsRequest(slot)
        job = self.runner.start(WRITE_KEY, lambda progress, cancelled: self.provider.list_blogs(request, progress, cancelled), **callbacks)
        if job is None:
            return "busy", None
        self.working, self.started = slot, self.started + 1
        self.results.pop(slot, None)
        self.failures.pop(slot, None)
        self.chosen.pop(slot, None)
        self.stamps[slot] = blogger.epoch
        return "started", job

    # ---- 끝난 일 받기 ----
    def apply_done(self, result):
        """읽은 목록을 받는다 — 번호가 규칙에 맞는 블로그만, 50개까지. 이름은 그대로 두고 그릴 때 가린다."""
        slot, self.working = self.working, None
        stamp = self.stamps.pop(slot, None) if slot is not None else None
        if slot is None or getattr(result, "slot", None) != slot:
            return False
        valid = tuple(item for item in tuple(getattr(result, "blogs", ())) if isinstance(item, BlogChoice) and isinstance(item.blog_id, str) and bf.BLOGGER_NUMBER.fullmatch(item.blog_id))
        self.results[slot] = (stamp, BlogList(slot, valid[:MAX_CHIPS], bool(getattr(result, "more", False)) or len(valid) > MAX_CHIPS))      # 번호가 맞는 것만 모은 뒤 50개에서 자른다 — 잘렸으면 '더 있음' 으로 알린다
        return True

    def apply_failed(self, failure):
        from .app_state import clean_failure
        slot, self.working = self.working, None
        if slot is not None:
            self.stamps.pop(slot, None)
            self.failures[slot] = clean_failure(failure).user_message if failure is not None else T["bgi_fail_other"]

    def apply_cancelled(self):
        slot, self.working = self.working, None
        if slot is not None:
            self.stamps.pop(slot, None)

    def apply_unexpected(self, error):
        slot, self.working = self.working, None
        if slot is not None:
            self.stamps.pop(slot, None)
            self.failures[slot] = T["bgi_fail_other"]

    # ---- 고르기 ----
    def pick(self, slot, index, blogs, blogger):
        """칩 하나를 골랐다 → 칸을 채웠으면 True. 번호는 늘, 이름은 사용자가 쓰지 않았을 때만 채운다(`BlogsController.apply_import_choice`). 저장하지 않는다."""
        found = self.fresh(slot, blogger)
        if found is None or not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(found.blogs):
            return False
        choice = found.blogs[index]
        picked = self.chosen.get(slot)
        if picked is not None and picked[0] == choice.blog_id and blogs.values(slot).get("blog_ref") == choice.blog_id:
            if picked[1] == "number" or bf.clean_line(blogs.values(slot).get("display_name")):      # 이름 칸이 비었으면(사용자가 쓴 이름을 지웠다) 같은 칩을 다시 누른 것은 이름을 채우러 누른 것이다 — 단 이 칩의 이름은 못 쓰니(`number`) 채울 것이 없다
                return True                                  # 같은 칩을 다시 눌렀다(더블클릭) — 이미 채워져 있으니 처음의 결과(이름을 채웠는지)를 그대로 둔다
        outcome = blogs.apply_import_choice(slot, choice.blog_id, choice.name)
        if outcome is None:
            return False
        self.chosen[slot] = (choice.blog_id, outcome)
        self.failures.pop(slot, None)
        return True

    def forget(self, slot):
        """그 슬롯의 '고른 블로그' 표시를 거둔다 — 폼의 입력이 사라졌을 때(저장이 끝났거나 되돌렸거나 낡은 자료에서 그 슬롯이 사라졌을 때) `BlogsController` 가 부른다. 표시가 남으면 같은 번호로 다시 연 폼에서 '고른 블로그의 번호를 칸에 채웠어요' 가 되살아난다."""
        self.chosen.pop(slot, None)

    # ---- 뷰모델 ----
    def view(self, slot, blogger, ref=None):
        """상자의 뷰모델 — 없으면 `{"visible": False}`. 단추는 `button` 이 None 이 아닐 때만 있다(로그인 전·보관소 문제에는 없다).
        `ref` 는 폼의 블로그 번호 칸의 지금 글 — 고른 뒤에 사용자가 번호를 고쳤다면 '고른 블로그' 표시와 '채웠어요' 문장을 거둔다(없으면 확인하지 않는다)."""
        mode, why = self.gate(slot, blogger)
        if mode == HIDDEN:
            return {"visible": False}
        view = {"visible": True, "mode": mode, "title": T["bgi_title"], "desc": "", "a11y": T["bgi_box_a11y"], "button": None, "line": None, "chips": [], "chips_a11y": T["bgi_chips_a11y"], "working": False, "slot": slot}
        if mode in (LOGIN, STORE):
            view["line"] = {"tone": "muted", "text": T[why]}
            return view
        view["desc"] = T["bgi_desc"]
        found = self.fresh(slot, blogger)
        working = self.working == slot and self.busy
        view["working"] = working
        enabled = mode == READY
        view["button"] = {"text": T["bgi_button_again"] if found is not None else T["bgi_button"], "a11y": T["bgi_button_a11y"], "enabled": enabled, "why": T[why] if why else ""}
        if working:
            view["button"]["why"] = ""
            view["line"] = {"tone": "info", "text": T["bgi_working"]}
        elif mode == BLOCKED:
            view["line"] = {"tone": "muted", "text": T[why]}
        failure = self.failures.get(slot)
        if failure and not working:
            view["line"] = {"tone": "error", "text": failure}
        if found is not None and not working:
            picked = self.chosen.get(slot)
            if picked is not None and ref is not None and ref != picked[0]:
                picked = None                                # 번호 칸을 고쳤다 — 더 이상 '고른 블로그' 가 아니다
            for index, choice in enumerate(found.blogs):
                text = choice.name if isinstance(choice.name, str) else ""
                name, full = bf.shown(text, NAME_SHOWN), bf.shown(text, FULL_SHOWN)
                label = name or T["bgi_unnamed"]
                view["chips"].append({"index": index, "text": label, "full": full if full and full != name else "", "a11y": T["bgi_chip_a11y"].format(name=full or label, blog_id=choice.blog_id),
                                      "chosen": picked is not None and picked[0] == choice.blog_id})
            if not found.blogs:
                view["line"] = {"tone": "info", "text": T["bgi_none"]}
            elif picked is not None and picked[0] in {choice.blog_id for choice in found.blogs}:
                tail = {"filled": T["bgi_chosen_name"], "kept": T["bgi_chosen_name_kept"]}.get(picked[1], "")
                view["line"] = {"tone": "ok", "text": " ".join(part for part in (T["bgi_chosen"], tail, T["bgi_chosen_save"]) if part)}
            else:
                view["line"] = {"tone": "info", "text": T["bgi_found_more"].format(n=len(found.blogs)) if found.more else T["bgi_found"].format(n=len(found.blogs))}
        return view


__all__ = ["BLOCKED", "BlogImportController", "FULL_SHOWN", "HIDDEN", "LOGIN", "MAX_CHIPS", "NAME_SHOWN", "READY", "STORE"]
