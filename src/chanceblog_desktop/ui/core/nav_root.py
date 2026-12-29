"""공통 이동 규칙(NAV, 결정 D-1050 이후) — 순수 파이썬(화면 도구·파일·서비스를 모른다). 다섯 가지 규칙을 한 곳에 모은다(5 항은 글 고치기와 만나는 곳).

  1. **같은 메뉴를 다시 누르면 그 메뉴의 첫 화면으로 간다**(`reset_to_root`) — 메뉴마다 첫 화면이 정해져 있다(`RESETS`): 홈은 서랍 닫기, 주제 후보는 고른 후보 풀기(거르기는 그대로),
     초안 작성은 저장한 초안 목록(초안은 메모리에서 지운다), 글 검토는 글 목록, 발행 기록은 작업 로그 접기와 목록 앞쪽, Seed 관리는 서랍 닫기, 블로그 관리는 첫 카드의 폼, 설정은 아무것도 안 바꾼다
     (맨 위로 올리는 일은 화면 틀의 몫이다). 메뉴 열쇠마다 규칙이 있다는 것은 시험이 `app_state.NAV` 와 견준다 — 새 메뉴를 더하고 첫 화면을 안 정하면 빨개진다.
  2. **가면 사라지는 입력은 확인창이 먼저다**(`root_dialog`) — 초안 작성의 고친 초안(이미 있는 확인창), Seed 관리의 열린 서랍 입력, 블로그 관리의 열린 폼 입력. 세 갈래(`저장`·`저장 안 하고 나가기`·`계속 쓰기`)이고
     `저장 안 하고 나가기` 만 입력을 버린다. 서랍·폼이 닫혀 있거나 쓰는 중이면 묻지 않는다(버릴 것이 없다). 글 검토의 Pages 값은 이 앱을 연 동안 기억되므로 묻지 않는다.
  3. **다른 메뉴에 갔다 글 검토로 돌아오면 목록부터 보인다**(`park_post`) — 떠날 때 열려 있던 글은 `ResumePost` 로 따로 두고(검토 결과·고른 플랫폼·그때의 쓰기 세대 번호 포함) 상세는 닫는다.
  4. 돌아온 글 검토의 목록 위에는 그 글을 이어서 보는 **한 줄**(`resume_view`)만 놓고, 누르면 그 상세로 간다(`resume_open` — 고른 플랫폼은 되돌리고, 받아 둔 검토 결과는 **그 사이 끝난 쓰기(복원은 시작한 쓰기)가 하나도 없고 복원이 도는 중도 아닐 때만** 되돌린다).
     그 한 줄은 글 상세를 일부러 닫으면(`목록으로`·Esc·같은 메뉴 다시 누르기) 거둔다 — 컨트롤러의 `detail_closed` 신호를 `AppState` 가 이어 둔다.
  5. **글을 고치는 중이면(POSTEDIT, 결정 D-1065·D-1069)** 위 규칙들이 그 편집과 만나는 방식이 하나다: 고친 곳이 저장되지 않았으면(`surface_unsaved` 의 `posts`) 같은 메뉴를 다시 눌러도·다른 메뉴로 가도·Esc 로도
     글 고치기의 세 갈래 확인창(`저장` / `저장 안 하고 나가기` / `계속 고치기` — `PostsController.edit_leave_dialog`)이 먼저고 한 번만 묻는다. 고친 곳이 없던 편집 모드(읽는 중·처음 그대로)는 묻지 않고 함께 닫는다.
     따로 두는 글(`ResumePost`)에는 편집·승인 상태를 넣지 않는다 — `이어서 보기` 는 늘 읽기 모양의 상세다(고치는 글이 있으면 `resume_open` 은 아무것도 열지 않는다).
     글 고치기의 저장도 아래 쓰기 세대 번호 약속을 지킨다 — 글 보관함의 본문을 바꾸는 쓰기라 **시작할 때(실제로 시작한 때만)와 끝날 때 한 번씩** `posts.epoch` 가 오른다(끝은 성공·실패·취소·예상 못 한 오류 모두 `apply_write_ok`·`apply_write_failed`·`apply_write_unexpected` 를 지난다 — 아래 '글 컨트롤러 쓰기는 끝에서만' 의 예외다)
     (시험 `PostEditEpochTest`·`PostEditNavResumeGuardTest` 가 못박는다 — `이어서 보기` 방어가 비지 않게. 저장이 도는 중·결과를 받기 전의 틈에는 고치는 글이 있어 `resume_open` 이 아무것도 열지 않으므로 `post_rewrite_running` 에 이어 줄 것은 없다).
쓰기 세대 번호(`posts.epoch`)의 뜻(검증 S F1, D-1054) — 글 쓰기가 끝날 때마다(성공·실패·예상 못 한 오류 모두 `apply_write_ok`·`apply_write_failed`·`apply_write_unexpected`, 'GitHub 에 글 올리기' 쓰기 끝남은 `AppState._posts_epoch_up`, 백업 복원·멈춘 복원 되돌리기는 **시작할 때와 끝날 때 두 번** 같은 길로)
오르고(읽는 중 예상 못 한 오류 `apply_unexpected` 도 받아 둔 값을 버리며 오른다), 글 목록·글 읽기가 끝나는 것에는 오르지 않는다. 번호가 달라졌으면 그 사이 글이나 판이 바뀌었을 수 있다 — 받아 둔 옛 검토 결과로 지금 판의 승인을 열어 주면 안 되므로 되돌리지 않고(승인하려면 다시 검토) 한 줄로 알린다.
원칙(고침 라운드 3, 검증 S S3-1): **글 보관함의 본문을 바꾸는 쓰기는 시작과 끝에 번호를 올린다.** 끝에서만 올리면 번호는 결과를 받을 때에야 오르므로, 복원이 도는 동안(그리고 작업은 끝났지만 결과를 아직 넣지 못한 틈에) 누른 `이어서 보기` 가
번호가 같다고 옛 검토 결과를 되돌렸고 그 결과는 번호가 올라도 남아 승인이 열렸다. 시작에서 올리면 시작 전에 따로 둔 결과는 도는 동안도 틈에도 번호가 달라 돌아오지 못하고, 복원이 도는 동안에는 새 검토를 시작할 수 없어 새로 따로 둘 결과도 없다.
글 컨트롤러와 Pages 쓰기는 본문을 바꾸지 못하거나 끝난 결과가 같은 컨트롤러로 들어와 열린 글의 검토를 갈아 끼우므로 끝에서만 올린다(도는 중에 누른 `이어서 보기` 는 예전처럼 되돌린다).
시작한 **뒤에** 따로 둔 검토는 번호가 시작 뒤의 값이라 번호만으로는 거절되지 않는다(열린 글과 검토가 화면에 남은 채 컨트롤러가 복원을 시작하고 그 뒤에 떠난 장면 — 복원은 설정 화면의 확인창을 거쳐서만 시작돼 이 앱의 화면에서는 닿지 않는다).
그래서 `이어서 보기` 는 복원이 시작해서 결과를 받기 전(`AppState.post_rewrite_running` — `BackupController.pending` 의 종류가 복원인 동안이고 작업은 끝났지만 결과를 못 넣은 틈을 포함한다)에도 검토를 되돌리지 않고 같은 한 줄로 알린다.
복원이 끝나면 끝의 번호 올림으로 어차피 거절될 결과를 앞당겨 거절할 뿐이라 과잉 막음이 아니다.
새로 더하는 쓰기(글 고치기의 저장 포함)도 끝날 때 이 번호를 올려야 한다 — 올리지 않으면 이 방어가 빈다. 본문을 바꾸는 쓰기는 같은 원칙으로 시작에서도 올린다. 이 번호가 세는 것은 이 앱 안의 쓰기(글·Pages 컨트롤러와 백업 복원·되돌리기 — 고침 라운드 2)이고, 이 앱 밖(명령줄·다른 창·다른 PC)이 저장소를 바꾸면 오르지 않는다.
서비스 쪽의 승인 비교는 아직 글·플랫폼·판만 본다 — 렌더링 신원 대조(D-1056)가 되면 위 둘이 함께 닫힌다.
이 파일은 화면 이동 규칙만 안다 — 컨트롤러의 공개 메서드만 부르고 쓰기(서비스) 호출은 하나도 없다.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import post_rules as rules
from .posts import PLATFORMS
from .text import T

ROOT_DIALOG_KEYS = ("seed", "blogs")                          # 이 파일이 세 갈래 확인창을 만드는 메뉴(초안 작성은 초안 컨트롤러의 확인창을 그대로 쓴다)
LIST_STATES_WITH_ROWS = ("normal", "partial", "offline")      # 글 목록에서 글 줄이 보이는 상태 — 이때만 `이어서 보기` 한 줄이 의미가 있다


# ---- 글 검토: 떠날 때 열려 있던 글 ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ResumePost:
    """다른 메뉴로 떠날 때 열려 있던 글 — 글 번호와 그때 고른 플랫폼·받아 둔 검토 결과·그때의 쓰기 세대 번호(`epoch`, 이 앱을 연 동안만 있고 파일에는 쓰지 않는다). 글 제목은 들고 있지 않는다(보일 때 목록의 줄에서 가려 읽는다).
    `epoch` 가 돌아왔을 때의 `posts.epoch` 와 같을 때만 `review` 를 되돌린다(`resume_open`)."""
    project_id: str
    platform: str = ""
    review: object = None
    epoch: int = 0


def park_post(state):
    """글 검토를 떠난다 — 열려 있던 글이 있으면 `ResumePost` 로 따로 두고 상세를 닫는다(돌아오면 목록부터 보인다) → 따로 둔 값(없으면 None). 열린 글이 없으면 먼저 따로 둔 것은 그대로 둔다."""
    posts = state.posts
    if posts.open_id is None:
        return None
    note = ResumePost(posts.open_id, posts.platform, posts.review, posts.epoch)
    posts.close_post(force=True)                             # 일부러 닫은 것이 아니라 떠나는 것이다 — 닫으면서 낡은 한 줄을 거두지만(`detail_closed`) 새 한 줄은 바로 아래에서 둔다. 고치던 글의 저장하지 않은 고침은 부른 쪽이 먼저 물었다(`nav` 는 고친 곳이 있는데 force 가 아니면 가지 않는다) — 따로 두는 것에는 편집 상태를 넣지 않고 편집 모드는 함께 끝난다(POSTEDIT)
    state.resume = note
    return note


def resume_view(state):
    """목록 위 `이어서 보기` 한 줄의 뷰모델(없으면 None) — 방금 보던 글이 있고, 지금 목록이 보이는 중이고(열린 글이 없다), 그 글이 목록에 읽을 수 있는 줄로 아직 있을 때만이다.
    제목은 목록의 줄에서 비밀 모양을 가린 뒤 줄여 읽는다."""
    note, posts = state.resume, state.posts
    if note is None or posts.open_id is not None or posts.data is None or posts.state not in LIST_STATES_WITH_ROWS:
        return None
    row = posts.row(note.project_id)
    if row is None or row.error:
        return None
    title = rules.shown(row.title, rules.TITLE_SHOWN) or T["post_untitled"]
    return {"id": note.project_id, "text": T["navroot_resume"].format(title=title), "a11y": T["navroot_resume_a11y"].format(title=title), "focus_key": "post:resume"}


def resume_open(state, **callbacks):
    """`이어서 보기` 를 눌렀다 — 그 글을 열고(읽기뿐) 고른 플랫폼을 되돌리고, 받아 둔 검토 결과는 **그 사이 끝난 쓰기(복원·되돌리기는 시작한 쓰기)가 없고**(쓰기 세대 번호가 따로 둘 때와 같고) **복원·되돌리기가 시작해서 결과를 받기 전도 아닐 때만** 되돌린다 →
    `(상태, 작업)`: `("none", None)` 따로 둔 글이 없다 · `("busy", None)` 이미 읽는 중이라 그대로 둔다 · `("unknown", None)` 그 글이 목록에 없다(따로 둔 것을 버린다) · `("started", 작업)`.
    번호가 달라졌거나 복원이 시작해서 결과를 받기 전인데 되돌릴 결과가 있었으면 되돌리지 않고 한 줄로 알린다(`start_open` 이 거둔 알림 자리에) — 승인하려면 다시 검토한다.
    글을 고치는 중이면(읽는 중 포함) 그대로 둔다 — 이어서 보기 줄은 목록에서만 눌리지만(`resume_view`) 규칙으로도 막아, 고치던 글을 두고 다른 글을 여는 길이 없게 한다(POSTEDIT, 결정 D-1065)."""
    note = state.resume
    if note is None:
        return "none", None
    if state.posts.edit_mode:
        return "busy", None
    status, job = state.posts.start_open(note.project_id, **callbacks)
    if status == "started":
        if note.platform in PLATFORMS:
            state.posts.platform = note.platform
        if state.posts.epoch == note.epoch and not state.post_rewrite_running():
            state.posts.review = note.review                 # 그 사이 끝난 쓰기도, 시작해서 결과를 받기 전인 복원도 없다 — 같은 글·같은 플랫폼·같은 판의 결과만 화면이 쓴다(`PostsController._result_view` 가 견준다)
        elif note.review is not None:
            state.posts.notice = ("info", T["navroot_resume_changed"])   # 그 사이 글이나 판이 바뀌었을 수 있다(복원이 도는 중이면 바뀌는 중이다) — 옛 결과로 승인을 열어 주지 않는다(R3·R9, 검증 S F1·S3-1). 왜 없는지 말해 준다(F2)
        state.resume = None
    elif status == "unknown":
        state.resume = None
    return status, job


# ---- 메뉴마다 첫 화면 ---------------------------------------------------------------------------------------------------------------------
def _home(state):
    state.drawer_id = None


def _topics(state):
    state.candidates.close_detail()                          # 고른 후보를 풀고 상세(고정 창·서랍)를 닫는다 — 거르기·찾기·더 보기는 그대로


def _drafts(state):
    state.drafts.leave()                                     # 초안은 메모리에서 지운다(고친 내용이 있으면 부른 쪽이 먼저 물었어야 한다) → 저장한 초안 목록(저장 기능이 없는 판은 빈 안내)
    state.assist.leave()                                     # 보완 세션·점검표도 글과 함께 버린다(AI-1c)
    state.write_step, state.write_saved_open = 1, False       # 단일 스텝 글쓰기도 ① 주제·레퍼런스부터
    if state.posts.open_id is not None:                      # ③·④에서 연 글도 함께 닫는다
        state.posts.close_post(force=True)


def _posts(state):
    if state.posts.open_id is not None:
        state.posts.close_post(force=True)                   # 고치던 글이 있으면 부른 쪽이 먼저 물었다(`to_root` 는 고친 곳이 있는데 force 가 아니면 가지 않는다) — 고친 곳이 없던 편집 모드는 묻지 않고 함께 닫힌다(POSTEDIT)
        state.assist.leave()                                 # 보완 세션·점검표도 고치던 글과 함께 버린다(도는 일은 끊는다 — AI-1c)
        state.resume = None                                  # 일부러 목록으로 왔다 — 방금 그 글을 이어서 보라는 한 줄을 또 두지 않는다. 목록을 보던 중이면 한 줄은 그대로다


def _history(state):
    state.history.set_log_open(False)                        # 작업 로그 접기(이미 읽은 로그는 그대로 두어 다시 펼칠 때 다시 읽지 않는다)
    state.history.limit = rules.PAGE                         # `더 보기` 로 늘린 줄을 처음 한 쪽으로 — 정렬 방향은 사용자가 고른 것이라 그대로


def _seed(state):
    state.seeds.discard_surface()                            # 열린 서랍의 입력 — 부른 쪽이 먼저 물었다(입력이 없거나 쓰는 중이면 아무것도 하지 않는다)
    state.seeds.close_drawer()


def _blogs(state):
    state.blogs.to_root()


def _settings(state):
    state.settings_tab = "basic"                             # 설정을 다시 누르면 기본 탭으로 돌아온다 — 맨 위로 올리는 것은 화면 틀이 한다(D-1186)


RESETS = {"home": _home, "topics": _topics, "drafts": _drafts, "posts": _posts, "history": _history, "seed": _seed, "blogs": _blogs, "settings": _settings}


def reset_to_root(state, key):
    """그 메뉴의 첫 화면으로 상태를 되돌린다 → 되돌렸으면 True(모르는 메뉴·지금 화면이 아닌 메뉴는 False). 입력을 지키는 질문은 하지 않는다 — `AppState.to_root` 가 먼저 `root_dialog` 를 본다."""
    handler = RESETS.get(key)
    if handler is None or key != state.page:
        return False
    handler(state)
    return True


# ---- 가면 사라지는 입력 --------------------------------------------------------------------------------------------------------------------
def surface_unsaved(state, key):
    """지금 눈앞의 화면(초안·열린 Seed 서랍·열린 블로그 폼·고치던 글)에 저장하지 않은 입력이 있나 — 첫 화면으로 가면 사라지는 것이다."""
    if key == "drafts":
        return state.drafts.has_unsaved() or (state.write_step >= 3 and state.posts.edit_dirty)
    if key == "posts":
        return state.posts.edit_dirty                        # 글 고치기에서 고친 곳이 저장되지 않았다(POSTEDIT) — 목록으로 가면 사라진다(고친 곳이 없던 편집 모드는 버릴 것이 없다)
    if key == "seed":
        return state.seeds.surface_unsaved()
    if key == "blogs":
        return state.blogs.surface_unsaved()
    return False


def surface_busy(state, key):
    """그 메뉴의 눈앞 화면이 지금 **만드는 중**이라 첫 화면으로 가면 만들기를 끊게 되나 — 초안 작성의 초안 만들기(돌고 있거나 결과를 아직 받지 못했다)뿐이다. 같은 메뉴를 다시 누른 것만으로 일을 끊지 않으려고
    `AppState.to_root` 가 이때는 가지 않는다(저장 안 하고 나가기를 고른 `force` 와 다른 메뉴로 가는 길은 예전 그대로다 — 검증 S F4)."""
    return key == "drafts" and (state.drafts.busy or state.drafts.pending is not None)


def root_dialog(state, key):
    """같은 메뉴를 다시 눌렀을 때 입력이 사라지면 확인창의 글(없으면 None). 초안 작성은 초안 컨트롤러의 확인창(`leave_dialog`)이고, Seed 관리·블로그 관리는 세 갈래다 —
    `choices`: `save` 저장(하고 간다) · `discard` 저장 안 하고 나가기(입력을 버리고 간다) · `stay` 계속 쓰기(아무것도 바꾸지 않는다, 처음 포커스). `root` 표시 — 셸이 초안 확인창과 가른다.
    글 검토는 고치던 글의 세 갈래 확인창을 그대로 쓴다(`PostsController.edit_leave_dialog` — `posts_edit` 표시, 처음 포커스 `저장`, `계속 쓰기` 대신 `계속 고치기`) — 다른 메뉴로 가는 질문(`leave_guard`)과 같은 한 가지 확인이다(POSTEDIT)."""
    if key == "drafts":
        if state.write_step >= 3 and state.posts.edit_dirty:
            return state.posts.edit_leave_dialog("leave")        # 단일 스텝 ③·④에서 고치던 글 — 글 검토 화면의 같은 세 갈래 확인창
        return state.drafts.leave_dialog("leave")
    if key == "posts":
        return state.posts.edit_leave_dialog("leave")        # 고친 곳이 없으면 None — 같은 메뉴를 다시 눌러도 다른 메뉴로 가도 질문은 이 한 가지이고 두 번 묻지 않는다(`go` 는 `leave_guard` 가 없을 때만 `root_guard` 를 본다)
    if key not in ROOT_DIALOG_KEYS or not surface_unsaved(state, key):
        return None
    return {"title": T[f"navroot_{key}_title"], "body": T[f"navroot_{key}_body"], "ok": T["navroot_choice_save"], "cancel": T["navroot_choice_stay"],
            "choices": [{"key": "save", "text": T["navroot_choice_save"], "kind": "primary"}, {"key": "discard", "text": T["navroot_choice_discard"], "kind": "danger"},
                        {"key": "stay", "text": T["navroot_choice_stay"], "kind": "secondary"}],
            "first": "stay", "after": "leave", "root": key}


__all__ = ["RESETS", "ROOT_DIALOG_KEYS", "ResumePost", "park_post", "reset_to_root", "resume_open", "resume_view", "root_dialog", "surface_busy", "surface_unsaved"]
