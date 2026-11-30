"""합친 `would_be_masked`(`ui/core/post_rules.py`)가 글 흐름 1b 의 공백 대체 방어를 지키는지 — SECSEP2 병합 확인(변경분 재확인 R1)이 제안한 시험이다.
글자 그대로의 공백을 요구하는 모양에서 그 공백 자리를 숨은 글자가 대신한 글은 엔진(`mask`)이 아직 못 가린다(SECSEP3 ①). `would_be_masked` 는 숨은 글자를 공백으로 바꾼 글도 물어 참이어야 하고,
`_invisible_as_spaces` 를 걷으면 이 시험이 빨개져야 SECSEP3 가 걷을 때 '엔진이 이미 막는다' 는 사실을 시험으로 확인하게 된다. 입력·기대값은 제안 그대로다(합친 나무에서 초록, 그 호출을 지운 변이에서 30건 빨강).
네트워크·실제 비밀 없이 돈다."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_samples as S  # noqa: E402

from chanceblog_desktop.ui.core import post_rules  # noqa: E402


class WouldBeMaskedSpaceGuardTest(unittest.TestCase):
    CODES = (0x200B, 0x2060, 0xFEFF, 0xAD, 0x0B, 0x0C, 0x1C, 0x7F, 0xE000)          # ZWSP·WJ·BOM·소프트 하이픈·VT·FF·U+001C·DEL·사용자 지정 영역 첫 글자

    def test_a_hidden_character_playing_the_literal_space_of_a_shape_still_counts_as_masked(self):
        value, body = S.body(30, S.ALNUM, 3) + "9", S.body(64, S.ALNUM, 1)
        forms = {
            "Bearer + 값": lambda sep: "Bearer" + sep + value,
            "password + 값": lambda sep: "password" + sep + value,
            "client secret + 값": lambda sep: "client secret" + sep + value,
            "BEGIN + PRIVATE KEY": lambda sep: "-----BEGIN" + sep + "PRIVATE KEY-----\n" + body + "\n-----END PRIVATE KEY-----",
            "PRIVATE + KEY": lambda sep: "-----BEGIN PRIVATE" + sep + "KEY-----\n" + body + "\n-----END PRIVATE KEY-----",
        }
        for name, make in forms.items():
            self.assertTrue(post_rules.would_be_masked("앞 " + make(" ") + " 뒤"), name + ": 진짜 공백으로 이은 같은 글은 참이다 — 시험이 빈 시험이 아니다")
            for code in self.CODES:
                with self.subTest(form=name, code="U+%04X" % code):
                    self.assertTrue(post_rules.would_be_masked("앞 " + make(chr(code)) + " 뒤"))


if __name__ == "__main__":
    unittest.main()
