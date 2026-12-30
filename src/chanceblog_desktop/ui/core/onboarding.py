"""첫 실행 연결 마법사 — 순수 규칙(화면 도구·서비스·파일을 모른다). 결정 D-1204.

앱을 처음 켰을 때 **무엇을 어떤 순서로 연결하는지** 한 화면에서 순서대로 안내하는 네 단계다(실제 앱의 연결 구조 순서):
  1) `blog`     — 블로그 준비: 블로그 관리(주소·이름)와 관심 주제 관리(관심 주제 승인). 바로 갈 화면 `blogs`.
  2) `ai`       — 구글 AI 키(선택): 설정 화면의 AI 보조. 바로 갈 화면 `settings`.
  3) `naver`    — 네이버 검색어 트렌드(선택): 설정 화면의 데이터 연결(네이버 API 허브). 바로 갈 화면 `settings`.
  4) `telegram` — 텔레그램 알림(선택): 설정 화면의 텔레그램 카드. 바로 갈 화면 `settings`.

규칙(시험이 지킨다):
  · `step` 은 0부터 세고 늘 `0..TOTAL-1` 안이다(모르는 값은 가장 가까운 끝으로 맞춘다).
  · `advance()`·`back()` 은 옮겼을 때만 참이다(양 끝에서는 거짓).
  · `skip()` 은 저장하지 않고 문만 닫는다(거짓) — 다음에 앱을 열면 다시 보인다.
  · `finish()` 는 **마지막 단계에서만** 참이다 — 마쳤다고 저장하는 일은 셸이 공급자에게 맡긴다(`service/onboarding.py`).
  · `action()` 은 그 단계에서 바로 갈 화면 열쇠(`screen`: `blogs`·`settings`)와 단추 글이다 — 화면 이동은 셸의 몫이다(뷰모델은 이동 함수를 갖지 않는다).
  · `view()` 는 글(제목·단계 줄·설명·단계 목록)·단추·상태뿐이다. 키·주소·파일 값은 없다.
"""
from __future__ import annotations

from .text import T

STEPS = ("blog", "ai", "naver", "telegram")
STEP_TITLE = {"blog": "onb_step_blog_title", "ai": "onb_step_ai_title", "naver": "onb_step_naver_title", "telegram": "onb_step_telegram_title"}
STEP_DESC = {"blog": "onb_step_blog_desc", "ai": "onb_step_ai_desc", "naver": "onb_step_naver_desc", "telegram": "onb_step_telegram_desc"}
STEP_SCREEN = {"blog": "blogs", "ai": "settings", "naver": "settings", "telegram": "settings"}
MARKS = {"done": "✓", "now": "●", "todo": "○"}
ACTION_SCREENS = tuple(sorted(set(STEP_SCREEN.values())))          # 셸이 이동을 허락하는 화면 열쇠 — 이 둘뿐이다
TOTAL = len(STEPS)


def _clamp(step):
    """단계 번호를 `0..TOTAL-1` 안으로 — 숫자가 아니면 0, 넘치면 끝. 불리언은 숫자로 치지 않는다."""
    try:
        number = int(step)
    except (TypeError, ValueError):
        return 0
    if isinstance(step, bool):
        return 0
    return max(0, min(TOTAL - 1, number))


class Onboarding:
    """첫 실행 연결 마법사 한 바퀴 — `step` 은 0부터 센다."""

    def __init__(self, step=0):
        self.step = _clamp(step)

    @property
    def total(self):
        return TOTAL

    @property
    def last(self):
        return self.step >= TOTAL - 1

    @property
    def current(self):
        return STEPS[self.step]

    def advance(self):
        """다음 단계로 → 옮겼으면 참. 마지막 단계에서는 거짓(저장하지 않는다)."""
        if self.last:
            return False
        self.step += 1
        return True

    def back(self):
        """이전 단계로 → 옮겼으면 참. 첫 단계에서는 거짓."""
        if self.step <= 0:
            return False
        self.step -= 1
        return True

    def skip(self):
        """건너뛰기 — 저장하지 않고 문만 닫는다 → 늘 거짓(마치지 않았다)."""
        return False

    def finish(self):
        """마치기 — 마지막 단계에서만 참이다(마지막 전 단계에서는 마칠 수 없다)."""
        return self.last

    def action(self):
        """그 단계에서 바로 갈 화면과 단추 글 — `{"screen": "blogs"|"settings", "text", "a11y"}`."""
        key = self.current
        screen = STEP_SCREEN[key]
        if key == "blog":
            return {"screen": screen, "text": T["onb_action_blogs"], "a11y": T["onb_action_blogs_a11y"]}
        return {"screen": screen, "text": T["onb_action_settings"], "a11y": T["onb_action_settings_a11y"].format(name=T[STEP_TITLE[key]])}

    def step_states(self):
        """단계마다 `done`·`now`·`todo` — 지난 단계 ✓ · 지금 단계 ● · 아직 ○."""
        return [("done" if index < self.step else "now" if index == self.step else "todo") for index in range(TOTAL)]

    def buttons(self):
        """아래 단추 줄 — `{"key", "text", "kind", "a11y"}` 나열. 주요 단추는 `next` 또는 `finish` 하나다."""
        items = []
        if self.step > 0:
            items.append({"key": "prev", "text": T["onb_prev"], "kind": "secondary", "a11y": T["onb_prev_a11y"]})
        items.append({"key": "skip", "text": T["onb_skip"], "kind": "ghost", "a11y": T["onb_skip_a11y"]})
        action = self.action()
        items.append({"key": "action", "text": action["text"], "kind": "secondary", "a11y": action["a11y"]})
        if self.last:
            items.append({"key": "finish", "text": T["onb_finish"], "kind": "primary", "a11y": T["onb_finish_a11y"]})
        else:
            items.append({"key": "next", "text": T["onb_next"], "kind": "primary", "a11y": T["onb_next_a11y"]})
        return items

    def view(self):
        """그릴 값 — 제목·진행(1/4)·설명·단계 목록(✓ ● ○)·바로 갈 화면·단추."""
        key = self.current
        states = self.step_states()
        steps = [{"key": name, "state": state, "mark": MARKS[state], "text": T[STEP_TITLE[name]],
                  "a11y": T["onb_step_a11y"].format(n=index + 1, text=T[STEP_TITLE[name]], state=T["onb_step_state_" + state])}
                 for index, (name, state) in enumerate(zip(STEPS, states))]
        title = T["onb_title"]
        heading = T[STEP_TITLE[key]]
        lines = [T["onb_progress"].format(n=self.step + 1, total=TOTAL, name=heading), "", T[STEP_DESC[key]], "", T["onb_steps_heading"],
                 *[f"{item['mark']} {index + 1}. {item['text']}" for index, item in enumerate(steps)]]
        action = self.action()
        return {"title": title, "step": self.step, "total": TOTAL, "heading": heading, "desc": T[STEP_DESC[key]], "progress": lines[0],
                "body": "\n".join(lines), "steps": steps, "action": action, "buttons": self.buttons(), "last": self.last,
                "a11y": T["onb_dialog_a11y"].format(n=self.step + 1, total=TOTAL, name=heading)}


__all__ = ["ACTION_SCREENS", "MARKS", "Onboarding", "STEPS", "STEP_SCREEN", "STEP_TITLE", "TOTAL"]
