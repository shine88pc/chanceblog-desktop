"""합친 `would_be_masked`(`ui/core/post_rules.py`)가 글 흐름 1b 의 공백 대체 방어를 지키는지 — SECSEP2 병합 확인(변경분 재확인 R1)이 제안한 시험이다.
글자 그대로의 공백을 요구하는 모양에서 그 공백 자리를 숨은 글자가 대신한 글은 엔진(`mask`)이 못 가렸다(SECSEP3 ① — D-822 가 닫았다: 엔진이 이제 직접 가리므로 이 방어는 겹쳐 지키는 둘째 겹이고 이 시험은 `would_be_masked` 가 참인 것을 그대로 못박는다). `would_be_masked` 는 숨은 글자를 공백으로 바꾼 글도 물어 참이어야 한다. 이 시험은 그 결과가 참인 것만 못박으므로 엔진이 먼저 막는 지금은 `_invisible_as_spaces`(둘째 겹)를 걷어도 초록이다 —
둘째 겹 자체를 지키는 것은 엔진 틈 눈을 끈 채 보는 `test_security_gap_eyes` 의 `BlockedPathsTest.test_the_would_be_masked_second_layer_reads_hidden_characters_as_spaces_even_when_the_engine_gap_eye_is_off` 다(시험 렌즈 Q 의 R-2 — 이 머리말의 '그 호출을 지운 변이에서 30건 빨강' 은 SECSEP3 ① 이 엔진에 틈 눈을 더하기 전의 일이었다). 입력·기대값은 제안 그대로다(합친 나무에서 초록).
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
