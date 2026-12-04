"""추가 보완 횟수 — 글 하나당 `보완하기` 1번 + `추가 보완` 최대 3번(설계서 K-5-3 '추가 요청 라운드 최대 3번', 결정 D-1109 의 '최대 3번' 과 같은 뜻).

값 객체(불변)뿐이다 — 화면 상태를 저장하지 않는다(저장은 AI-1c 의 몫). 순수 계산이라 가져오는 것만으로는 아무 일도 일어나지 않는다.
사용: `Rounds()` 로 시작(요청서를 만든 횟수 0) → 단추를 누를 때마다 `next_round()` 로 새 값을 받는다. 첫 번째는 `보완하기`, 그 뒤는 `추가 보완` 이다. 네 번째 요청서를 만들고 나면 `exhausted`.
"""
from __future__ import annotations

import dataclasses

MAX_EXTRA_ROUNDS = 3                          # 글 하나당 `추가 보완` 의 최대 횟수
MAX_ROUNDS = 1 + MAX_EXTRA_ROUNDS             # 요청서를 만들 수 있는 최대 횟수(보완하기 1 + 추가 보완 3)
LABEL_FIRST = "보완하기"
LABEL_EXTRA = "추가 보완"


class RoundsExhausted(ValueError):
    """`추가 보완` 을 세 번 모두 쓴 글에서 또 다음 라운드를 부탁했다(부르는 쪽 실수 — 화면은 `exhausted` 일 때 단추를 막아 둔다)."""


@dataclasses.dataclass(frozen=True)
class Rounds:
    """이 글에서 요청서를 만든 횟수(`made`, 0–4) — 첫 번째는 `보완하기`, 그 뒤는 `추가 보완`. 범위 밖의 값이나 정수가 아닌 값은 `ValueError`."""
    made: int = 0

    def __post_init__(self):
        if type(self.made) is not int or not 0 <= self.made <= MAX_ROUNDS:
            raise ValueError(f"요청서를 만든 횟수는 0부터 {MAX_ROUNDS} 까지의 정수여야 한다")

    @property
    def started(self):
        """`보완하기` 를 한 번이라도 눌렀는가(`추가 보완` 은 그 뒤에만 열린다)."""
        return self.made >= 1

    @property
    def extra_used(self):
        """쓴 `추가 보완` 횟수."""
        return max(0, self.made - 1)

    @property
    def extra_left(self):
        """남은 `추가 보완` 횟수(시작 전이면 3 — 아직 `보완하기` 가 먼저다)."""
        return MAX_EXTRA_ROUNDS - self.extra_used

    @property
    def exhausted(self):
        """`추가 보완` 을 세 번 모두 썼는가 — 참이면 다음 라운드는 없다."""
        return self.made >= MAX_ROUNDS

    @property
    def next_is_extra(self):
        """다음 라운드가 `추가 보완` 인가(`보완하기` 를 이미 눌렀다)."""
        return self.started

    @property
    def next_label(self):
        """다음에 누를 단추의 이름 — 끝났으면 빈 글."""
        if self.exhausted:
            return ""
        return LABEL_EXTRA if self.started else LABEL_FIRST

    def next_round(self):
        """요청서를 한 번 더 만든 뒤의 새 값 — 끝났으면 `RoundsExhausted`."""
        if self.exhausted:
            raise RoundsExhausted("추가 보완을 모두 썼어요")
        return Rounds(self.made + 1)


__all__ = ["LABEL_EXTRA", "LABEL_FIRST", "MAX_EXTRA_ROUNDS", "MAX_ROUNDS", "Rounds", "RoundsExhausted"]
