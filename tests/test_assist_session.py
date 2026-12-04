"""추가 보완 횟수 시험(AI-1b — 설계서 K-5-3·결정 D-1109 '글 하나당 보완하기 1번 + 추가 보완 최대 3번') — 순수 계산이라 네트워크·시크릿·Qt 없이 돈다."""
import copy
import dataclasses
import pickle
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import session as S  # noqa: E402


class ConstantsTest(unittest.TestCase):
    def test_the_limits_and_labels_are_pinned(self):
        self.assertEqual((S.MAX_EXTRA_ROUNDS, S.MAX_ROUNDS), (3, 4))
        self.assertEqual((S.LABEL_FIRST, S.LABEL_EXTRA), ("보완하기", "추가 보완"))
        self.assertTrue(issubclass(S.RoundsExhausted, ValueError))

    def test_the_exhausted_sentence_and_the_constant_agree(self):
        """문장의 '세 번' 은 글로 쓴 숫자라 상수와 따로 있다 — 상수를 바꾸면 문장도 같은 고침에서 바꾼다(이 시험이 둘을 묶는다)."""
        from chanceblog_desktop.assist import messages as M

        words = {1: "한 번", 2: "두 번", 3: "세 번", 4: "네 번"}
        self.assertIn(words[S.MAX_EXTRA_ROUNDS], M.message(M.ROUNDS_EXHAUSTED).text)


class RoundsStepsTest(unittest.TestCase):
    EXPECTED = {
        0: dict(started=False, extra_used=0, extra_left=3, exhausted=False, next_is_extra=False, next_label="보완하기"),
        1: dict(started=True, extra_used=0, extra_left=3, exhausted=False, next_is_extra=True, next_label="추가 보완"),
        2: dict(started=True, extra_used=1, extra_left=2, exhausted=False, next_is_extra=True, next_label="추가 보완"),
        3: dict(started=True, extra_used=2, extra_left=1, exhausted=False, next_is_extra=True, next_label="추가 보완"),
        4: dict(started=True, extra_used=3, extra_left=0, exhausted=True, next_is_extra=True, next_label=""),
    }

    def test_every_step_has_the_listed_properties(self):
        for made, expected in self.EXPECTED.items():
            rounds = S.Rounds(made)
            self.assertEqual({name: getattr(rounds, name) for name in expected}, expected, made)

    def test_the_default_is_the_start(self):
        self.assertEqual(S.Rounds(), S.Rounds(0))
        self.assertEqual(S.Rounds().made, 0)

    def test_next_round_walks_to_the_end_and_then_refuses(self):
        rounds = S.Rounds()
        labels = []
        while not rounds.exhausted:
            labels.append(rounds.next_label)
            rounds = rounds.next_round()
        self.assertEqual(labels, ["보완하기", "추가 보완", "추가 보완", "추가 보완"])
        self.assertEqual(rounds, S.Rounds(4))
        with self.assertRaises(S.RoundsExhausted):
            rounds.next_round()
        with self.assertRaises(ValueError):
            rounds.next_round()

    def test_next_round_does_not_change_the_old_value(self):
        start = S.Rounds(1)
        later = start.next_round()
        self.assertEqual((start.made, later.made), (1, 2))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            start.made = 3

    def test_values_outside_the_range_or_not_plain_ints_are_refused(self):
        for bad in (-1, 5, 100, True, False, 1.0, "1", None, [1], 2 ** 70):
            with self.assertRaises(ValueError, msg=repr(bad)):
                S.Rounds(bad)

    def test_only_extra_buttons_are_the_ones_after_the_first(self):
        """`추가 보완` 은 `보완하기` 를 한 번 누른 뒤에만 열린다."""
        self.assertFalse(S.Rounds(0).next_is_extra)
        for made in (1, 2, 3):
            self.assertTrue(S.Rounds(made).next_is_extra)

    def test_equal_values_hash_the_same_and_copies_stay_equal(self):
        self.assertEqual(hash(S.Rounds(2)), hash(S.Rounds(2)))
        self.assertEqual(copy.deepcopy(S.Rounds(3)), S.Rounds(3))
        self.assertEqual(pickle.loads(pickle.dumps(S.Rounds(3))), S.Rounds(3))
        self.assertEqual(len({S.Rounds(n) for n in (0, 1, 1, 2, 2, 2)}), 3)


if __name__ == "__main__":
    unittest.main()
