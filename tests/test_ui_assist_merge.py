"""AI 제안 합치기·좌우 비교 시험 — `ui/core/assist_merge.py` (AI-1c). Qt 가 없다.

지키는 것:
  · 글 읽기(`scan_blocks`·`headings_of`)는 점검표(`content/quality.py`)가 글을 읽는 규칙과 **같다** — 표본 모음과 무작위 글에서 블록 종류·글·줄 수가 일치하고, 네이버 글의 소제목 수는 `assess(...)` 가 잰 값과 같다(요청서가 아는 소제목과
    합치는 쪽이 보는 소제목이 어긋나지 않는다). 블록의 자리(시작·끝)는 원문을 정확히 가리키고, 정규식·보이지 않는 글자 목록·결합 글자 상한은 점검표와 글자까지 같다.
  · 소제목 이름 비교(`fold_name`)는 AI-1b 가 같다고 보는 두 이름을 늘 같게 본다(거기에 한글 NFC/NFD 까지).
  · 화면 쪽 닫힘 점검(`screen_problems`): 날 HTML·위험 스킴·링크·그림·주소를 접어서(대소문자·공백·보이지 않는 글자·전각) 찾고, 비밀 모양은 건네받은 점검에 맡기며 점검이 터지면 닫는다. 값은 되풀이하지 않는다(MUST 2).
  · 합치기(`merge`): 제안 하나는 모두 합치거나 아무것도 합치지 않는다 — 건드리지 않은 글은 바이트 그대로(`spans` 를 되돌리면 원문이 나온다)·줄바꿈 모양을 따른다·번호 차례로 합친다·같은 자리를 고치는 제안은 건너뛴다·이유는 고정 코드다.
  · 좌우 비교(`diff_rows`): 같은 블록은 접고(두 열이 같은 자리에 같은 수로)·더한·바뀐 블록에 번호를 붙이며·되풀이 모양 글에서도 일의 양에 상한이 있다.
  · 소스는 순수하다 — 시계·무작위·파일·접속·Qt·`assist`·`service`·`content` 가 없고, 예외 문장에 글이 실리지 않으며, 모든 값의 `repr` 에 글이 없다.
모든 글은 지어낸 예시다.
"""
import ast
import dataclasses
import random
import re
import time
import unicodedata
import unittest
from pathlib import Path

import quality_samples as S

from chanceblog_desktop.check import garbage
from chanceblog_desktop.content import quality as q
from chanceblog_desktop.content import quality_rules
from chanceblog_desktop.ui.core import assist_merge as m

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "assist_merge.py"
FENCE = "`" * 3
TILDES = chr(0x7E) * 3
LIMIT = int(quality_rules.profile_value(None, "max_title_chars"))
CANARY = S.CANARY_BODY
PAGES, NAVER, BLOGGER = m.KIND_PAGES, m.KIND_NAVER, m.KIND_BLOGGER
MD = "첫 문단입니다.\n\n## 가\n\n가 아래 문단.\n\n## 나\n\n나 아래 문단.\n"
PLAIN = "첫 문단입니다.\n\n가\n\n가 아래 문단.\n\n나\n\n나 아래 문단.\n"


def sec(heading, *lines):
    """`sec("가", "문단", ("-", "목록 항목"))` — 소제목 하나 아래에 더할 줄들(튜플은 목록 항목)."""
    return m.Section(heading, tuple(m.Line(item[1], True) if isinstance(item, tuple) else m.Line(item) for item in lines))


def piece(number, kind, *sections, titles=(), problems=()):
    return m.Piece(number, kind, tuple(sections), tuple(titles), tuple(problems))


def merged_of(body, *pieces, kind=PAGES, choices=None):
    return m.merge(body, pieces, kind=kind, title_limit=LIMIT, choices=choices)


def undo(body, merged):
    """`spans`(고친 곳마다 합친 글 안 구간과 옛 글 안 구간)를 거꾸로 적용 — 원문이 나와야 한다."""
    out, cursor = [], 0
    for out_start, out_end, old_start, old_end, _number in merged.spans:
        out.append(merged.body[cursor:out_start])
        out.append(body[old_start:old_end])
        cursor = out_end
    out.append(merged.body[cursor:])
    return "".join(out)


def checklist_blocks(body, kind):
    """점검표가 이 글을 읽은 블록 — (종류, 글, 줄 수) 목록. 점검표 `_Context` 가 하는 순서(줄 끝 통일 → 결합 글자 자르기 → 블록 읽기 → 네이버 평문이면 소제목 어림) 그대로다."""
    if not q._INVISIBLE.sub("", body).strip():
        return []
    blocks, markdown = q._blocks(q._trim_marks(q._unify_line_ends(body)))
    if not markdown and kind == q.KIND_NAVER:
        blocks = q._plain_headings(blocks, LIMIT)
    return [(item.kind, item.text, item.lines) for item in blocks]


SAMPLES = {
    "empty": "", "blank": "   \n\n\t\n", "invisible": "​​\n﻿", "one_paragraph": S.paragraph(3), "markdown3": S.markdown(3), "markdown0": S.markdown(0), "markdown_no_intro": S.markdown(2, intro=False),
    "plain3": S.plain(3), "plain0": S.plain(0), "crlf_markdown": S.markdown(3).replace("\n", "\r\n"), "cr_markdown": S.markdown(2).replace("\n", "\r"), "mixed_eol": "## 가\r\n\r\n문단 하나\n\n## 나\r\n문단 둘",
    "fence": "## 코드\n\n" + FENCE + "\nprint(1)\n\n## 안\n" + FENCE + "\n\n뒤 문단입니다.", "tilde_fence": TILDES + "\n코드\n" + TILDES + "\n\n문단입니다.",
    "unclosed_fence": "문단입니다.\n\n" + FENCE + "\n끝나지 않는 코드\n\n## 닫기 전 소제목", "empty_fence": FENCE + "\n" + FENCE + "\n\n문단입니다.",
    "quote": "> 인용 한 줄\n> 두 줄\n\n문단입니다.", "list": "- 하나\n- 둘\n  이어짐\n\n- 셋\n\n문단입니다.", "ordered": "1. 하나\n2. 둘\n3) 셋\n\n문단입니다.",
    "ordered_not_first": "2. 둘로 시작\n3. 셋\n", "rules": "앞 문단입니다.\n\n---\n\n뒤 문단입니다.\n***\n", "atx_closing": "## 닫는 샵 ##\n\n문단.\n\n### 끝 공백   \n\n####\n\n#해시뿐",
    "indented": "    네 칸 들여쓴 줄\n\n   ### 세 칸 소제목\n\n문단입니다.", "plain_headings": "짧은 제목\n\n긴 문단입니다. 끝에 마침표가 있어요.\n\n질문 제목인가요?\n\n느낌표 문단!\n\n말줄임…\n\n따옴표 끝.\"\n\n따옴표만 끝\"\n\n괄호 끝.)\n",
    "plain_limit": "가" * LIMIT + "\n\n" + "가" * (LIMIT + 1) + "\n\n문단입니다.", "korean_marks": "• 점 목록\n• 둘\n\nㆍ가운뎃점\n□ 네모\n▶ 화살표\n\n문단입니다.",
    "mark_run": "가" + "́" * 200 + " 문단\n\n## 제목" + "́" * 50, "html_like": "<b>굵게</b>\n\n문단입니다.", "trailing_blank_lines": "문단입니다.\n\n\n\n",
}
VOCABULARY = ("", "", "문단 줄입니다.", "또 한 줄이에요", "짧은 제목", "## 소제목", "### 작은 소제목 ###", "#", "- 항목", "  이어지는 줄", "1. 하나", "2) 둘", "> 인용", "---", "***", FENCE, TILDES, FENCE + "python",
              "    네 칸", "• 점", "문장입니다!", "질문인가요?", "끝.\"", "가" * (LIMIT + 3), "​", " ", "\t")


def random_body(rng):
    return "".join(rng.choice(VOCABULARY) + rng.choice(("\n", "\n", "\n", "\r\n", "\r")) for _ in range(rng.randint(0, 14)))


class ReadingTest(unittest.TestCase):
    def test_blocks_match_the_checklist_reader_for_every_sample_and_kind(self):
        for name, body in SAMPLES.items():
            for kind in m.KINDS:
                with self.subTest(sample=name, kind=kind):
                    ours = [(item.kind, item.text, item.lines) for item in m.scan_blocks(body, kind, LIMIT)]
                    self.assertEqual(ours, checklist_blocks(body, kind))

    def test_blocks_match_the_checklist_reader_for_random_bodies(self):
        rng = random.Random(20261205)
        for index in range(400):
            body = random_body(rng)
            for kind in m.KINDS:
                with self.subTest(index=index, kind=kind):
                    ours = [(item.kind, item.text, item.lines) for item in m.scan_blocks(body, kind, LIMIT)]
                    self.assertEqual(ours, checklist_blocks(body, kind))

    def test_the_naver_heading_count_equals_what_the_checklist_measures_for_every_sample(self):
        """MUST 2·결정 4 — 소제목을 읽는 규칙을 점검표의 숫자와 맞대 본다(`assess(...).result(STRUCTURE).measure("headings")`)."""
        for name, body in SAMPLES.items():
            for profile, limit in ((None, LIMIT), (S.profile(), 20)):
                with self.subTest(sample=name, limit=limit):
                    found = q.assess("제목", body, kind=q.KIND_NAVER, profile=profile).result(q.STRUCTURE).measure("headings")
                    ours = len(m.headings_of(body, NAVER, limit))
                    self.assertEqual(ours, 0 if found is None else found)         # 점검표가 못 읽은 글(비었음)은 소제목도 없다

    def test_headings_of_returns_the_heading_names_in_order(self):
        self.assertEqual(m.headings_of(MD, PAGES), ("가", "나"))
        self.assertEqual(m.headings_of(PLAIN, NAVER, LIMIT), ("가", "나"))
        self.assertEqual(m.headings_of(PLAIN, PAGES), ())                           # Pages·Blogger 글은 늘 마크다운 — 평문 소제목을 어림하지 않는다
        self.assertEqual(m.headings_of("## 닫는 샵 ##\n\n### 둘   ", BLOGGER), ("닫는 샵", "둘"))
        self.assertEqual(m.headings_of("", PAGES), ())

    def test_block_positions_point_at_the_original_text_and_each_block_reads_the_same_alone(self):
        for name, body in SAMPLES.items():
            for kind in m.KINDS:
                last_end = 0
                for block in m.scan_blocks(body, kind, LIMIT):
                    with self.subTest(sample=name, kind=kind, block=repr(block)):
                        self.assertLessEqual(last_end, block.start)
                        self.assertLess(block.start, block.end)
                        self.assertLessEqual(block.end, len(body))
                        part = body[block.start:block.end]
                        self.assertEqual(part, part.strip("\r\n"))                   # 줄바꿈 글자 앞에서 끝나고 줄바꿈에서 시작하지 않는다
                        last_end = block.end
                        if kind != NAVER or not (block.kind == "heading" and block.level == 0):          # 네이버 평문 소제목 어림은 글 전체를 봐야 알 수 있다
                            alone = m.scan_blocks(part, PAGES)
                            self.assertEqual([(item.kind, item.text, item.lines) for item in alone], [(block.kind, block.text, block.lines)])

    def test_the_heading_level_is_the_number_of_hashes_and_zero_for_a_guessed_plain_heading(self):
        found = m.scan_blocks("# 하나\n\n### 셋\n\n#### 넷", PAGES)
        self.assertEqual([item.level for item in found], [1, 3, 4])
        guessed = m.scan_blocks(PLAIN, NAVER, LIMIT)
        self.assertEqual([(item.kind, item.level) for item in guessed], [("paragraph", 0), ("heading", 0), ("paragraph", 0), ("heading", 0), ("paragraph", 0)])

    def test_the_rules_are_the_very_same_text_as_the_checklist_rules(self):
        """점검표(AI-1a)가 규칙을 고치면 여기가 빨개져 같이 고치게 한다 — 같은 모양을 두 곳에 두는 값이다."""
        for name in ("_ATX", "_FENCE", "_RULE", "_QUOTE", "_BULLET", "_ORDERED_FIRST", "_ORDERED", "_MARK", "_DECLARATIVE_END"):
            with self.subTest(rule=name):
                self.assertEqual(getattr(m, name).pattern, getattr(q, name).pattern)
                self.assertEqual(getattr(m, name).flags, getattr(q, name).flags)
        self.assertEqual(m.MAX_MARK_RUN, q.MAX_MARK_RUN)
        self.assertEqual(m._INVISIBLE_CODES, garbage._INVISIBLE_CODES)
        self.assertEqual(m._MARK_CATEGORIES, q._MARK_CATEGORIES)
        self.assertEqual(m._MARK_CANDIDATE.pattern, q._MARK_CANDIDATE.pattern)
        for code in (0x00AC, 0x00AD, 0x00AE, 0x200A, 0x200B, 0x200F, 0x2010, 0x205F, 0x2060, 0x2064, 0x2065, 0x206A, 0x206F, 0x2070, 0xFE00, 0xFE0F, 0xFE10, 0xFEFF, 0xE0001, 0xE0020, 0xE007F, 0xE0080, 0x41, 0xAC00):
            self.assertEqual(bool(m._INVISIBLE.match(chr(code))), bool(garbage._INVISIBLE.match(chr(code))), hex(code))

    def test_a_long_run_of_combining_marks_is_cut_like_the_checklist_does_and_the_text_stays_linear(self):
        for run in (0, 1, 30, 31, 200):
            text = "가" + "́" * run + " 끝"
            self.assertEqual(m._cap_marks(text), q._trim_marks(text))
        heading = m.scan_blocks("## 가" + "́" * 5000, PAGES)[0]
        self.assertEqual(len(heading.text), 1 + m.MAX_MARK_RUN)

    def test_a_body_of_only_invisible_characters_or_blanks_has_no_block(self):
        for body in ("", " ", "\n\n", "​", "﻿\n​ ", "\t\r\n"):
            self.assertEqual(m.scan_blocks(body, PAGES), ())
            self.assertEqual(m.scan_blocks(body, NAVER, LIMIT), ())

    def test_the_reader_stays_linear_on_large_and_awkward_bodies(self):
        awkward = {
            "many_blocks": "\n\n".join(f"문단 {index} 입니다" for index in range(20000)),
            "blank_between_items": "".join("- 항목\n" + "\n" * 3 for _ in range(5000)),
            "one_huge_line": "가" * 300_000,
            "open_fence": FENCE + "\n" + "코드\n" * 50_000,
            "headings": "".join(f"## 소제목 {index}\n" for index in range(20000)),
            "dots": "." * 200_000 + ")",
            "marks": "가" + "́" * 200_000,
        }
        started = time.process_time()
        for name, body in awkward.items():
            with self.subTest(sample=name):
                m.scan_blocks(body, PAGES)
                m.scan_blocks(body, NAVER, LIMIT)
        self.assertLess(time.process_time() - started, 30.0)

    def test_bad_input_is_a_value_error_with_a_fixed_message_that_never_holds_the_text(self):
        calls = (lambda: m.scan_blocks(5, PAGES), lambda: m.scan_blocks(CANARY, "other"), lambda: m.scan_blocks(CANARY, NAVER), lambda: m.scan_blocks(CANARY, NAVER, 0), lambda: m.scan_blocks(CANARY, NAVER, True),
                 lambda: m.scan_blocks(CANARY, NAVER, "20"), lambda: m.scan_blocks(CANARY.encode(), PAGES), lambda: m.headings_of(None, PAGES), lambda: m.headings_of(CANARY, 7), lambda: m.fold_name(CANARY.encode()))
        for call in calls:
            with self.subTest(call=repr(call)[-30:]):
                with self.assertRaises(ValueError) as caught:
                    call()
                self.assertNotIn("카나리아", str(caught.exception))


class FoldNameTest(unittest.TestCase):
    def test_spacing_quotes_brackets_and_case_do_not_matter(self):
        base = m.fold_name("Best Tips")
        for other in ("best tips", "  BEST   TIPS ", "「Best Tips」", "'Best Tips'", "“Best” (Tips)", "[Best Tips]", "Best Tips", "（Best Tips）"):
            self.assertEqual(m.fold_name(other), base, other)
        self.assertNotEqual(m.fold_name("Best Tip"), base)
        self.assertNotEqual(m.fold_name("Best-Tips"), base)

    def test_a_precomposed_hangul_name_and_its_decomposed_form_are_the_same_name(self):
        name = "소제목 가나다"
        decomposed = unicodedata.normalize("NFD", name)
        self.assertNotEqual(name, decomposed)
        self.assertEqual(m.fold_name(decomposed), m.fold_name(name))

    def test_names_the_request_side_treats_as_the_same_are_the_same_here(self):
        """AI-1b 의 접기(`_norm`)가 같다고 본 두 이름은 여기서도 같다 — 요청서가 '아는 소제목' 으로 읽은 것이 합칠 때 다른 소제목이 되지 않는다."""
        from chanceblog_desktop.assist import reply
        rng = random.Random(7)
        alphabet = "가나다 AbC「」'\"“”‘’()（）[] \t.:-é" + "é"
        names = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 7))) for _ in range(900)]
        names += ["é", "é", "e '́", "é ", "Ｅ", "E", "ß", "SS", "ss"]
        by_norm = {}
        for name in names:
            by_norm.setdefault(reply._norm(name), []).append(name)
        for group in by_norm.values():
            self.assertEqual({m.fold_name(name) for name in group}, {m.fold_name(group[0])}, group)

    def test_a_long_run_of_marks_in_a_name_does_not_make_the_fold_slow(self):
        started = time.process_time()
        folded = m.fold_name("가" + "́" * 200_000)
        self.assertLess(time.process_time() - started, 10.0)
        self.assertLessEqual(len(folded), 1 + m.MAX_MARK_RUN + 1)


class ScreenProblemTest(unittest.TestCase):
    MARKUP = ("<b>굵게</b>", "문단 <script>alert(1)</script>", "<!-- 주석 -->", "</div>", "<IMG src=x>", "<a href='x'>글</a>",
              "javascript:alert(1)", "JavaScript:alert(1)", "JAVASCRIPT : x", "java script:x", "j a v a s c r i p t :x", "vbscript:x", "data:text/html,x", "Data : x",
              "java" + "​" + "script:x", "java⁠script:x", "java﻿script:x", "ｊａｖａｓｃｒｉｐｔ：x", "ＪＡＶＡＳＣＲＩＰＴ:x", "ｄａｔａ:x",
              "[글](http://x.example)", "[글](주소)", "[글] (주소)", "![그림](사진.png)", "[a][b]\n\n[b]: http://x.example", "[1]: http://x.example", "  [참고]: 안쪽 주소",
              "http://example.com", "https://example.com/a", "HTTP://EXAMPLE.COM", "ftp://example.com", "www.example.com", "문장 뒤 www.example.com 끝", "h" + "ttps : / / x.example",
              "<" + "b>", "&#x3c;b&#x3e;" + "<i>")
    CLEAN = ("글이 한 줄 있어요.", "3 < 5 이고 5 > 3 이에요.", "A <- B 로 바뀌어요.", "가격은 3만 원 < 4만 원이에요.", "이름: 홍길동, 시간: 3시", "metadata: 값", "update: 내용", "데이터: 5개", "[1] 참고 문헌과 (주석) 입니다.",
             "[참고]", "(주소)", "※ 주의: 위험하지 않아요.", "c++ 와 c# 이야기", "# 소제목", "## 소제목\n\n- 항목\n- 둘", "인용: \"끝.\"", "")
    FAIL_CLOSED = ("[참고] (그림 1)", "A<B 일 때", "data: 값", "[참고]: 내용", "목록[0]: 값", "참고문헌 [1]: 책 이름", "[공지]\n(필독)", "[주의]\n\n(내용)", "단계 [1]: 준비 [2]: 실행")           # 링크·태그처럼 보이는 모양은 해롭지 않은 글에서도 막는다(실패 닫힘) — 알려진 한계(WIP 13: F-S2 뒤 새로 막히는 여섯 모양을 더하고 `docs/DECISIONS.md` D-1134 ⑤ 가 같은 모양을 적는다 — 고치려면 문서와 함께)

    def test_markup_shapes_are_found_even_when_they_are_disguised(self):
        for text in self.MARKUP:
            with self.subTest(text=text[:20]):
                self.assertEqual(m.screen_problems(text), (m.PROBLEM_MARKUP,))

    def test_plain_sentences_are_not_blocked(self):
        for text in self.CLEAN:
            with self.subTest(text=text[:20]):
                self.assertEqual(m.screen_problems(text), ())

    def test_shapes_that_only_look_like_links_or_tags_are_blocked_even_if_harmless_known_limit(self):
        for text in self.FAIL_CLOSED:
            with self.subTest(text=text[:20]):
                self.assertEqual(m.screen_problems(text), (m.PROBLEM_MARKUP,))

    BYPASS = (("L06", "[a [b] c](//evil.com) 를 보세요."), ("L07", "[a \\] b](//evil.com) 를 보세요."), ("L09", "[a][1] 를 보세요\n> [1]: //evil.com"), ("L10", "[a][1] 를 보세요\n- [1]: //evil.com"),
              ("L19", "[a][1] 를 보세요\n1. [1]: //evil.com"), ("L20", "[a][1] 를 보세요\n* * [1]: //evil.com"), ("L21", "[a]\n(//evil.com)"), ("L22", "[a [b [c] d] e](//evil.com)"),
              ("L23", "[a `]` b](//evil.com)"), ("L24", "[a\\]](//evil.com)"),
              ("X01", "[a][1] 를 보세요\n+ [1]: //evil.com"), ("X02", "[a][1] 를 보세요\n>> [1]: //evil.com"), ("X03", "[a][1]\n> - 1. [1]: //evil.com"), ("X04", "[x][a\\]b]\n[a\\]b]: //evil.com"),
              ("X05", "[a]\n\n\n(//evil.com)"), ("X06", "[a] [b] 를 보세요 [b]: //evil.com"), ("X07", "문장 중간에 [1]: //evil.com 이 낀 글"), ("X08", "[a][b]"),
              ("X09", "[a][1] 를 보세요\n[1]://evil.com"), ("X10", "[a][1] 를 보세요\n[1]:/x"))                # `]:` 바로 뒤에 공백 없이 주소가 붙은 링크 정의 — CommonMark 는 이것도 정의로 읽는다(`]:` 뒤 공백을 요구하도록 좁히면 이 둘이 샌다 — 독립 검증 Q)
    STILL_BLOCKED = ("[여기](//evil.com) 를 보세요.", "[a][1] 를 보세요\n[1]: //evil.com", "<b>굵게</b>", "javascript:alert(1)", "data:text/html;base64,PHNjcmlwdD4=", "www.example.com", "https://example.com", "![그림](//evil.com/x.png)",
                     "[a][1] 를 보세요\n[1]://evil.com", "[a][1] 를 보세요\n[1]:/x", "[1]:/x")
    STILL_CLEAN = ("[참고] 를 보세요.", "[참고]", "(주소)", "목록:\n- 항목 하나\n- [참고] 항목 둘", "시간은 3시 [12] 쯤이에요.", "이름: 홍길동, 시간: 3시")

    def test_link_shapes_that_the_old_patterns_missed_are_blocked_too(self):
        """독립 검증 S 의 F-S2 — 예전 정규식은 대괄호가 겹치거나(`[a [b] c](주소)`)·이스케이프되거나(`[a \\] b](주소)`)·코드 조각이 낀 링크와, 인용·목록 표지(`>`·`-`·`*`·`+`·`1.`) 뒤의 링크 정의를 놓쳤다.
        표는 S 의 증거(`s_screen_p2.out.txt` 의 DIFF 20행 중 링크 열 가지)와 같은 글 + 같은 종류 변형이다. 막히던 정상 모양도 그대로 막혀야 하고(`STILL_BLOCKED`) 링크가 아닌 글은 그대로 통과한다(`STILL_CLEAN`)."""
        for label, text in self.BYPASS:
            with self.subTest(case=label):
                self.assertEqual(m.screen_problems(text), (m.PROBLEM_MARKUP,))
        for text in self.STILL_BLOCKED:
            with self.subTest(still_blocked=text[:24]):
                self.assertEqual(m.screen_problems(text), (m.PROBLEM_MARKUP,))
        for text in self.STILL_CLEAN:
            with self.subTest(still_clean=text[:24]):
                self.assertEqual(m.screen_problems(text), ())

    FOLDED_LINKS = (("fullwidth_inline", "［참고］（필독）"), ("fullwidth_bracket_and_paren", "[참고］（필독)"), ("zero_width_between", "[참고]" + chr(0x200B) + "(필독)"), ("word_joiner_between", "[참고]" + chr(0x2060) + "(필독)"),
                    ("hidden_between_references", "[a]" + chr(0x200B) + "[1]"), ("fullwidth_definition_colon", "[1］： x"), ("hidden_before_definition_colon", "[1]" + chr(0x200B) + ": x"))

    def test_link_spots_are_looked_for_in_the_folded_text_so_fullwidth_and_hidden_letters_do_not_hide_them(self):
        """독립 검증 Q — 링크 자리(`](`·`][`·`]:`)도 접은 글(전각→반각·숨기는 글자 걷기)에서 찾는다. 날 글에서 찾으면 전각 `］（` 나 `]` 와 `(` 사이에 낀 보이지 않는 글자가 자리를 가려 통과한다(지금까지는 `javascript:`·`<` 만 접기를 못박았다).
        앞조건으로 날 글에서는 자리가 보이지 않고 접으면 나타나는 글만 쓴다."""
        for label, text in self.FOLDED_LINKS:
            with self.subTest(case=label):
                self.assertIsNone(m._LINK.search(text), "시험의 앞조건 — 날 글에서는 링크 자리가 보이지 않는다")
                self.assertIsNotNone(m._LINK.search(m._fold_text(text)), "시험의 앞조건 — 접으면 링크 자리가 나타난다")
                self.assertEqual(m.screen_problems(text), (m.PROBLEM_MARKUP,))

    def test_a_hidden_letter_or_a_combining_mark_run_does_not_hide_a_shape(self):
        hidden = "j" + "​" * 50 + "avascript:x"
        self.assertEqual(m.screen_problems(hidden), (m.PROBLEM_MARKUP,))
        self.assertEqual(m.screen_problems("<" + "́" * 100 + "b>"), ())          # `<` 다음이 결합 글자라 태그가 아니다(상한을 넘는 결합 글자는 읽을 때 잘린다)
        started = time.process_time()
        m.screen_problems("가" + "́" * 300_000 + "javascript:x")
        self.assertLess(time.process_time() - started, 10.0)

    def test_the_secret_check_is_the_callers_and_a_check_that_blows_up_closes_the_door(self):
        self.assertEqual(m.screen_problems("문단", secret_check=lambda text: True), (m.PROBLEM_SECRET,))
        self.assertEqual(m.screen_problems("문단", secret_check=lambda text: False), ())
        self.assertEqual(m.screen_problems("문단", secret_check=lambda text: 1), (m.PROBLEM_SECRET,))
        self.assertEqual(m.screen_problems("문단", secret_check=lambda text: None), ())
        self.assertEqual(m.screen_problems("문단"), ())

        def boom(text):
            raise RuntimeError(text)

        self.assertEqual(m.screen_problems("문단", secret_check=boom), (m.PROBLEM_SECRET,))
        self.assertEqual(m.screen_problems("<b>글</b>", secret_check=lambda text: True), (m.PROBLEM_MARKUP, m.PROBLEM_SECRET))
        seen = []
        m.screen_problems("문단 하나", secret_check=lambda text: seen.append(text) or False)
        self.assertEqual(seen, ["문단 하나"])                                               # 점검은 접은 글이 아니라 받은 글 그대로 본다

    def test_the_answer_holds_only_kind_names_never_the_text(self):
        found = m.screen_problems(CANARY + " <b>x</b> https://x.example", secret_check=lambda text: True)
        self.assertEqual(found, (m.PROBLEM_MARKUP, m.PROBLEM_SECRET))
        self.assertTrue(all(item in m.PROBLEM_KINDS for item in found))
        self.assertNotIn("카나리아", repr(found))

    def test_a_value_that_is_not_text_is_a_value_error_with_a_fixed_message(self):
        for bad in (None, 5, b"x", ("가",), True):
            with self.assertRaises(ValueError) as caught:
                m.screen_problems(bad)
            self.assertEqual(str(caught.exception), "글 은 글이어야 한다")


class PieceValueTest(unittest.TestCase):
    def test_a_piece_checks_its_own_shape_with_fixed_messages(self):
        bad = (dict(number=-1, kind="length"), dict(number=True, kind="length"), dict(number="1", kind="length"), dict(number=1, kind="other"), dict(number=1, kind="length", sections=[sec("가", "글")]),
               dict(number=1, kind="length", sections=("가",)), dict(number=1, kind="length", sections=(m.Section("가", [m.Line("글")]),)), dict(number=1, kind="length", sections=(m.Section(5, ()),)),
               dict(number=1, kind="length", sections=(m.Section("가", (m.Line(5),)),)), dict(number=1, kind="title", titles=["제목"]), dict(number=1, kind="title", titles=(5,)),
               dict(number=1, kind="length", problems=("other",)), dict(number=1, kind="length", problems=["markup"]))
        for kwargs in bad:
            with self.subTest(kwargs=repr(kwargs)[:50]):
                with self.assertRaises(ValueError) as caught:
                    m.Piece(**kwargs)
                self.assertNotIn("카나리아", str(caught.exception))

    def test_texts_lists_every_text_the_piece_carries_in_order(self):
        value = piece(2, "length", sec("가", "하나", ("-", "둘")), sec("", "셋"), titles=("제목",))
        self.assertEqual(value.texts(), ("가", "하나", "둘", "셋", "제목"))
        self.assertEqual(piece(1, "timing").texts(), ())

    def test_values_are_frozen_and_their_repr_never_holds_the_text(self):
        merged = merged_of("문단입니다.\n\n## " + CANARY + "\n\n" + CANARY, piece(1, "length", sec(CANARY, CANARY)))
        diff = m.diff_rows(CANARY, CANARY + "\n\n" + CANARY + "둘", kind=PAGES)
        things = (m.Block("paragraph", CANARY, 0, 5, 1), m.Line(CANARY), m.Section(CANARY, (m.Line(CANARY),)), piece(1, "length", sec(CANARY, CANARY), titles=(CANARY,)), merged,
                  m.Row("added", CANARY), diff, *m.scan_blocks(CANARY, PAGES), *diff.left, *diff.right)
        for thing in things:
            self.assertNotIn("카나리아", repr(thing))
            self.assertNotIn("카나리아", str(thing))
        for frozen in (piece(1, "length"), merged, diff):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                frozen.something = "x"


class MergeTest(unittest.TestCase):
    def test_length_adds_paragraphs_after_the_last_block_of_the_named_section(self):
        result = merged_of(MD, piece(1, "length", sec("가", "새 문단 하나")))
        self.assertEqual(result.body, "첫 문단입니다.\n\n## 가\n\n가 아래 문단.\n\n새 문단 하나\n\n## 나\n\n나 아래 문단.\n")
        self.assertEqual((result.applied, result.skipped, result.title), ((1,), (), None))
        self.assertEqual(result.tags, (("새 문단 하나", 1),))
        self.assertEqual(merged_of(MD, piece(1, "free", sec("가", "새 문단 하나"))).body, result.body)       # 자유 요청도 같은 자리에 같은 모양

    def test_length_without_a_heading_goes_after_the_front_blocks_before_the_first_heading(self):
        self.assertEqual(merged_of(MD, piece(1, "length", sec("", "새 앞 문단"))).body, "첫 문단입니다.\n\n새 앞 문단\n\n## 가\n\n가 아래 문단.\n\n## 나\n\n나 아래 문단.\n")
        self.assertEqual(merged_of("## 가\n\n문단.\n", piece(1, "length", sec("", "새 앞 문단"))).body, "새 앞 문단\n\n## 가\n\n문단.\n")          # 맨 앞이 소제목이면 그 앞에
        self.assertEqual(merged_of("앞 문단.\n\n- 항목\n", piece(1, "length", sec("", "더함"))).body, "앞 문단.\n\n- 항목\n\n더함\n")                 # 소제목이 없으면 마지막 블록 뒤

    def test_a_section_with_no_block_under_its_heading_gets_the_text_right_after_the_heading(self):
        result = merged_of("## 가\n\n## 나\n\n나 문단.\n", piece(1, "length", sec("가", "가 문단")))
        self.assertEqual(result.body, "## 가\n\n가 문단\n\n## 나\n\n나 문단.\n")

    def test_lists_are_made_of_dash_items_and_a_run_of_items_stays_together(self):
        result = merged_of(MD, piece(1, "length", sec("나", ("-", "하나"), ("-", "둘"), "맺음 문단", ("-", "셋"))))
        self.assertEqual(result.body, MD.rstrip("\n") + "\n\n- 하나\n- 둘\n\n맺음 문단\n\n- 셋" + "\n")
        self.assertEqual(m.scan_blocks(result.body, PAGES)[-3].kind, "list")

    def test_intro_replaces_only_the_first_paragraph_and_leaves_every_other_byte(self):
        result = merged_of(MD, piece(1, "intro", sec("", "새 도입입니다.")))
        self.assertEqual(result.body, "새 도입입니다.\n\n## 가\n\n가 아래 문단.\n\n## 나\n\n나 아래 문단.\n")
        self.assertEqual(result.spans[0][2:4], (0, len("첫 문단입니다.")))
        self.assertEqual(merged_of("## 가\n\n도입 대신 첫 문단.\n", piece(1, "intro", sec("", "바꾼 문단"))).body, "## 가\n\n바꾼 문단\n")      # 소제목 아래라도 첫 문단 블록
        self.assertEqual(merged_of("## 가\n", piece(1, "intro", sec("", "문단이 없던 글의 도입"))).body, "문단이 없던 글의 도입\n\n## 가\n")      # 문단이 없으면 맨 앞에 더한다

    def test_intro_with_several_paragraphs_keeps_them_apart(self):
        result = merged_of(MD, piece(1, "intro", sec("", "첫째 문단", "둘째 문단")))
        self.assertTrue(result.body.startswith("첫째 문단\n\n둘째 문단\n\n## 가"))

    def test_structure_appends_new_headings_at_the_end_with_the_level_of_the_last_heading(self):
        result = merged_of(MD, piece(1, "structure", sec("새 소제목", "새 본문입니다."), sec("또 새 소제목", "또 본문")))
        self.assertEqual(result.body, MD.rstrip("\n") + "\n\n## 새 소제목\n\n새 본문입니다.\n\n## 또 새 소제목\n\n또 본문" + "\n")
        deeper = merged_of("## 가\n\n문단.\n\n### 작은 가\n\n문단.\n", piece(1, "structure", sec("새", "본문")))
        self.assertTrue(deeper.body.endswith("\n\n### 새\n\n본문\n"))
        self.assertEqual(m.headings_of(result.body, PAGES), ("가", "나", "새 소제목", "또 새 소제목"))

    def test_structure_on_a_plain_naver_body_writes_a_plain_heading_line_and_on_markdown_the_hashes(self):
        plain = merged_of(PLAIN, piece(1, "structure", sec("새  소제목", "새 본문입니다.")), kind=NAVER)
        self.assertEqual(plain.body, PLAIN.rstrip("\n") + "\n\n새 소제목\n\n새 본문입니다." + "\n")
        self.assertEqual(m.headings_of(plain.body, NAVER, LIMIT), ("가", "나", "새 소제목"))
        marked = merged_of(MD, piece(1, "structure", sec("새 소제목", "본문")), kind=NAVER)
        self.assertIn("\n\n## 새 소제목\n\n", marked.body)

    def test_the_first_heading_level_is_two_when_the_body_has_no_marked_heading(self):
        self.assertEqual(merged_of("그냥 문단입니다.\n", piece(1, "structure", sec("새 소제목", "본문")), kind=PAGES).body, "그냥 문단입니다.\n\n## 새 소제목\n\n본문\n")
        self.assertEqual(m.DEFAULT_LEVEL, 2)

    def test_a_title_piece_sets_the_chosen_candidate_and_never_changes_the_body(self):
        value = piece(3, "title", titles=("  제목  하나 ", "제목 둘"))
        result = merged_of(MD, value, choices={3: 1})
        self.assertEqual((result.body, result.title, result.applied, result.skipped, result.spans), (MD, "제목 둘", (3,), (), ()))
        self.assertEqual(merged_of(MD, value, choices={3: 0}).title, "제목 하나")                  # 앞뒤 공백·연속 공백은 한 칸으로
        for choices in (None, {}, {3: 2}, {3: -1}, {3: True}, {3: "1"}, {4: 0}):
            skipped = merged_of(MD, value, choices=choices)
            self.assertEqual((skipped.title, skipped.applied, skipped.skipped), (None, (), ((3, m.SKIP_NO_CHOICE),)), choices)
        self.assertEqual(merged_of(MD, piece(3, "title", titles=("가\n나",)), choices={3: 0}).title, "가 나")

    def test_timing_is_reference_only_and_an_empty_piece_is_skipped(self):
        self.assertEqual(merged_of(MD, piece(1, "timing", sec("", "9월에 쓰세요"))).skipped, ((1, m.SKIP_UNSUPPORTED),))
        for empty in (piece(1, "length", sec("가")), piece(1, "length", sec("가", "", "  ")), piece(1, "intro"), piece(1, "structure", sec("새", "")), piece(1, "title", titles=("", "  ")),
                      piece(1, "structure", sec("  ", "본문")), piece(1, "length")):
            result = merged_of(MD, empty, choices={1: 0})
            self.assertEqual((result.body, result.applied, result.skipped), (MD, (), ((1, m.SKIP_EMPTY),)), repr(empty))

    def test_a_named_section_that_is_not_in_the_body_is_skipped_whole_and_nothing_of_it_goes_in(self):
        result = merged_of(MD, piece(1, "length", sec("가", "들어갈 글"), sec("없는 소제목", "못 들어가요")))
        self.assertEqual((result.body, result.applied, result.skipped), (MD, (), ((1, m.SKIP_NOWHERE),)))

    def test_names_are_matched_the_way_the_request_side_reads_them(self):
        for name in ("가", " 가 ", "「가」", "'가'", "(가)", unicodedata.normalize("NFD", "가")):
            self.assertEqual(merged_of(MD, piece(1, "length", sec(name, "더함"))).applied, (1,), name)
        body = "## " + unicodedata.normalize("NFD", "소제목") + "\n\n문단.\n"
        self.assertEqual(merged_of(body, piece(1, "length", sec("소제목", "더함"))).applied, (1,))
        self.assertEqual(merged_of("## Tips\n\n문단.\n", piece(1, "length", sec("tips", "더함"))).applied, (1,))

    def test_the_first_of_two_headings_with_the_same_name_owns_the_section(self):
        body = "## 가\n\nA 문단.\n\n## 가\n\nB 문단.\n"
        self.assertEqual(merged_of(body, piece(1, "length", sec("가", "더함"))).body, "## 가\n\nA 문단.\n\n더함\n\n## 가\n\nB 문단.\n")

    def test_a_blocked_piece_is_skipped_for_every_kind_even_a_title(self):
        for kind in ("length", "free", "intro", "structure"):
            value = piece(1, kind, sec("가" if kind in ("length", "free") else "새 소제목", "글"), problems=(m.PROBLEM_MARKUP,))
            self.assertEqual(merged_of(MD, value).skipped, ((1, m.SKIP_BLOCKED),), kind)
        self.assertEqual(merged_of(MD, piece(1, "title", titles=("제목",), problems=(m.PROBLEM_SECRET,)), choices={1: 0}).skipped, ((1, m.SKIP_BLOCKED),))
        self.assertEqual(merged_of(MD, piece(1, "title", titles=("제목",), problems=(m.PROBLEM_SECRET,)), choices={1: 0}).title, None)

    def test_pieces_are_merged_in_number_order_whatever_order_they_are_given(self):
        low, high = piece(2, "length", sec("가", "번호 이")), piece(5, "length", sec("가", "번호 오"))
        first = m.merge(MD, [high, low], kind=PAGES, title_limit=LIMIT)
        second = m.merge(MD, [low, high], kind=PAGES, title_limit=LIMIT)
        self.assertEqual(first, second)
        self.assertEqual(first.body, "첫 문단입니다.\n\n## 가\n\n가 아래 문단.\n\n번호 이\n\n번호 오\n\n## 나\n\n나 아래 문단.\n")
        self.assertEqual((first.applied, first.tags), ((2, 5), (("번호 이", 2), ("번호 오", 5))))

    def test_two_pieces_that_replace_the_same_paragraph_do_not_both_go_in(self):
        result = merged_of(MD, piece(1, "intro", sec("", "첫째 도입")), piece(2, "intro", sec("", "둘째 도입")))
        self.assertEqual((result.applied, result.skipped), ((1,), ((2, m.SKIP_CONFLICT),)))
        self.assertTrue(result.body.startswith("첫째 도입\n\n## 가"))

    def test_an_insertion_right_at_the_edge_of_a_replacement_is_not_a_clash(self):
        result = merged_of(MD, piece(1, "intro", sec("", "새 도입입니다.")), piece(2, "length", sec("", "앞 보충")))
        self.assertEqual((result.applied, result.skipped), ((1, 2), ()))
        self.assertEqual(result.body, "새 도입입니다.\n\n앞 보충\n\n## 가\n\n가 아래 문단.\n\n## 나\n\n나 아래 문단.\n")
        later = merged_of(MD, piece(2, "intro", sec("", "새 도입입니다.")), piece(1, "length", sec("", "앞 보충")))
        self.assertEqual(later.body, result.body)                                              # 번호 차례가 달라도 글 안의 자리 차례로 놓인다

    def test_a_multi_section_piece_puts_each_section_in_its_own_place(self):
        result = merged_of(MD, piece(1, "length", sec("", "앞에"), sec("가", "가에"), sec("나", "나에")))
        self.assertEqual(result.body, "첫 문단입니다.\n\n앞에\n\n## 가\n\n가 아래 문단.\n\n가에\n\n## 나\n\n나 아래 문단.\n\n나에\n")
        self.assertEqual([span[4] for span in result.spans], [1, 1, 1])

    def test_new_line_breaks_follow_the_line_break_shape_of_the_body(self):
        crlf = MD.replace("\n", "\r\n")
        for value in (piece(1, "length", sec("가", "새 문단 하나", ("-", "항목"))), piece(1, "intro", sec("", "도입", "둘째")), piece(1, "structure", sec("새 소제목", "본문 첫줄\n본문 둘째줄"))):
            result = merged_of(crlf, value)
            self.assertNotIn("\n", result.body.replace("\r\n", ""), value.kind)
            lf = merged_of(MD, value).body
            self.assertEqual(result.body, lf.replace("\n", "\r\n"), value.kind)
        self.assertEqual(merged_of(MD, piece(1, "length", sec("가", "첫줄\r\n둘째줄"))).body.count("\r"), 0)

    def test_empty_and_blank_bodies_get_the_text_without_odd_blank_lines(self):
        self.assertEqual(merged_of("", piece(1, "length", sec("", "새 문단"))).body, "새 문단")
        self.assertEqual(merged_of("\n\n", piece(1, "length", sec("", "새 문단"))).body, "\n\n새 문단")
        self.assertEqual(merged_of("", piece(1, "intro", sec("", "새 도입"))).body, "새 도입")
        self.assertEqual(merged_of("", piece(1, "structure", sec("새 소제목", "본문"))).body, "## 새 소제목\n\n본문")
        self.assertEqual(merged_of("", piece(1, "length", sec("가", "본문"))).skipped, ((1, m.SKIP_NOWHERE),))

    def test_nothing_picked_changes_nothing(self):
        result = merged_of(MD)
        self.assertEqual((result.body, result.title, result.applied, result.skipped, result.spans, result.tags), (MD, None, (), (), (), ()))

    def test_the_spans_undo_back_to_the_original_text_so_untouched_text_is_untouched(self):
        result = merged_of(MD, piece(1, "intro", sec("", "새 도입")), piece(2, "length", sec("가", "가에"), sec("", "앞에")), piece(3, "structure", sec("새", "끝에")))
        self.assertEqual(undo(MD, result), MD)
        for number in (1, 2, 3):
            self.assertTrue(any(span[4] == number for span in result.spans))
        for out_start, out_end, old_start, old_end, _number in result.spans:
            self.assertTrue(0 <= out_start <= out_end <= len(result.body) and 0 <= old_start <= old_end <= len(MD))
        self.assertEqual([span[:2] for span in result.spans], sorted(span[:2] for span in result.spans))                 # 합친 글 안에서 앞에서부터 차례로

    def test_only_unsupported_input_shapes_raise_and_the_message_is_fixed(self):
        value = piece(1, "length", sec("가", "글"))
        calls = (lambda: m.merge(5, [value], kind=PAGES), lambda: m.merge(MD, [value], kind="other"), lambda: m.merge(MD, [value], kind=NAVER), lambda: m.merge(MD, ["문단"], kind=PAGES),
                 lambda: m.merge(MD, [CANARY], kind=PAGES), lambda: m.blocked_reason(MD, CANARY, kind=PAGES), lambda: m.blocked_reason(5, value, kind=PAGES), lambda: m.merge(MD, 5, kind=PAGES))
        for call in calls:
            with self.assertRaises(ValueError) as caught:
                call()
            self.assertNotIn("카나리아", str(caught.exception))

    def test_a_piece_with_a_thousand_sections_and_a_thousand_pieces_stay_fast(self):
        body = "".join(f"## 소제목 {index}\n\n문단 {index}.\n\n" for index in range(1500))
        many = [piece(number, "length", *(sec(f"소제목 {index}", f"더함 {number}") for index in range(0, 1500, 5))) for number in range(1, 6)]
        started = time.process_time()
        result = m.merge(body, many, kind=PAGES, title_limit=LIMIT)
        self.assertEqual(result.applied, (1, 2, 3, 4, 5))
        self.assertEqual(len(result.spans), 5 * 300)
        self.assertEqual(undo(body, result), body)
        singles = [piece(number, "length", sec("소제목 7", f"둘 {number}")) for number in range(1, 400)]
        result = m.merge(body, singles, kind=PAGES, title_limit=LIMIT)
        self.assertEqual(len(result.applied), 399)
        self.assertLess(time.process_time() - started, 30.0)


class BlockedReasonTest(unittest.TestCase):
    def test_the_screen_can_ask_whether_a_piece_fits_without_changing_the_text(self):
        self.assertEqual(m.blocked_reason(MD, piece(1, "length", sec("가", "글")), kind=PAGES), "")
        self.assertEqual(m.blocked_reason(MD, piece(1, "length", sec("다", "글")), kind=PAGES), m.SKIP_NOWHERE)
        self.assertEqual(m.blocked_reason(MD, piece(1, "timing", sec("", "글")), kind=PAGES), m.SKIP_UNSUPPORTED)
        self.assertEqual(m.blocked_reason(MD, piece(1, "length", sec("가", "글"), problems=(m.PROBLEM_MARKUP,)), kind=PAGES), m.SKIP_BLOCKED)
        self.assertEqual(m.blocked_reason(MD, piece(1, "title", titles=("제목",)), kind=PAGES), "")                   # 제목은 후보를 고르는 일이 화면 몫이다
        self.assertEqual(m.blocked_reason(MD, piece(1, "title", titles=(" ",)), kind=PAGES), m.SKIP_EMPTY)

    def test_the_reason_is_always_the_one_merge_reports_for_a_piece_that_cannot_go_in(self):
        rng = random.Random(99)
        for index in range(300):
            body = random_body(rng)
            headings = m.headings_of(body, PAGES) or ("가",)
            pieces = []
            for number in range(1, rng.randint(1, 5) + 1):
                kind = rng.choice(m.PIECE_KINDS)
                sections = () if kind == "title" else tuple(sec(rng.choice((*headings, "", "없는 소제목")), *(rng.choice(("새 줄", " ", ("-", "항목"), "")) for _ in range(rng.randint(0, 3)))) for _ in range(rng.randint(0, 3)))
                titles = tuple(rng.choice(("제목 후보", "", " ")) for _ in range(rng.randint(0, 3))) if kind == "title" else ()
                pieces.append(m.Piece(number, kind, sections, titles, (m.PROBLEM_MARKUP,) if rng.random() < 0.1 else ()))
            choices = {value.number: rng.randint(0, 2) for value in pieces if value.kind == "title"}
            for kind in m.KINDS:
                result = m.merge(body, pieces, kind=kind, title_limit=LIMIT, choices=choices)
                with self.subTest(index=index, kind=kind):
                    self.assertEqual(undo(body, result), body)
                    skipped = dict(result.skipped)
                    self.assertEqual(sorted((*result.applied, *skipped)), [value.number for value in pieces])
                    self.assertEqual(len(set(result.applied) & set(skipped)), 0)
                    self.assertTrue(set(skipped.values()) <= set(m.SKIP_REASONS))
                    for value in pieces:
                        reason = m.blocked_reason(body, value, kind=kind, title_limit=LIMIT)
                        if reason:
                            self.assertEqual(skipped.get(value.number), reason)
                        else:
                            self.assertIn(skipped.get(value.number), (None, m.SKIP_CONFLICT, m.SKIP_NO_CHOICE))
                        if value.number in result.applied and value.kind != "title":
                            self.assertTrue(any(span[4] == value.number for span in result.spans))
                    if not result.spans:
                        self.assertEqual(result.body, body)


class DiffTest(unittest.TestCase):
    LONG = "도입 문단입니다.\n\n## 가\n\n가 문단 하나.\n\n가 문단 둘.\n\n가 문단 셋.\n\n## 나\n\n나 문단 하나.\n\n나 문단 둘.\n\n나 문단 셋.\n"

    def rows(self, before, after, tags=None):
        return m.diff_rows(before, after, kind=PAGES, tags=tags)

    def test_the_same_text_is_one_folded_row_on_each_side_and_nothing_changed(self):
        diff = self.rows(self.LONG, self.LONG)
        self.assertEqual(diff.left, (m.Row(m.ROW_FOLDED, "", 9),))
        self.assertEqual(diff.right, diff.left)
        self.assertEqual((diff.changed, diff.added, diff.replaced), (False, 0, 0))

    def test_a_short_unchanged_stretch_is_shown_not_folded(self):
        diff = self.rows("앞 문단.\n\n뒷 문단.", "앞 문단.\n\n뒷 문단.")
        self.assertEqual([item.kind for item in diff.left], [m.ROW_SAME, m.ROW_SAME])
        self.assertEqual([item.text for item in diff.left], ["앞 문단.", "뒷 문단."])
        self.assertEqual(m.FOLD_OVER, 2)

    def test_an_added_paragraph_is_a_right_side_row_with_the_proposal_number_and_the_folds_stay_in_step(self):
        result = merged_of(self.LONG, piece(7, "length", sec("가", "새 문단")))
        diff = self.rows(self.LONG, result.body, dict(result.tags))
        self.assertEqual(diff.left, (m.Row(m.ROW_FOLDED, "", 5), m.Row(m.ROW_FOLDED, "", 4)))
        self.assertEqual(diff.right, (m.Row(m.ROW_FOLDED, "", 5), m.Row(m.ROW_ADDED, "새 문단", 0, 7), m.Row(m.ROW_FOLDED, "", 4)))
        self.assertEqual((diff.changed, diff.added, diff.replaced), (True, 1, 0))

    def test_a_replaced_paragraph_shows_the_old_one_on_the_left_and_the_new_one_on_the_right(self):
        result = merged_of(self.LONG, piece(4, "intro", sec("", "새 도입입니다.")), piece(9, "length", sec("가", "새 문단")))
        diff = self.rows(self.LONG, result.body, dict(result.tags))
        self.assertEqual(diff.left, (m.Row(m.ROW_BEFORE, "도입 문단입니다."), m.Row(m.ROW_FOLDED, "", 4), m.Row(m.ROW_FOLDED, "", 4)))
        self.assertEqual(diff.right, (m.Row(m.ROW_NEW, "새 도입입니다.", 0, 4), m.Row(m.ROW_FOLDED, "", 4), m.Row(m.ROW_ADDED, "새 문단", 0, 9), m.Row(m.ROW_FOLDED, "", 4)))
        self.assertEqual((diff.changed, diff.added, diff.replaced), (True, 1, 1))

    def test_rows_without_a_known_proposal_number_carry_zero(self):
        diff = self.rows("앞 문단.", "앞 문단.\n\n새 문단.")
        self.assertEqual(diff.right[-1], m.Row(m.ROW_ADDED, "새 문단.", 0, 0))

    def test_removed_text_shows_only_on_the_left(self):
        diff = self.rows("앞.\n\n가운데 문단.\n\n뒤.", "앞.\n\n뒤.")
        self.assertEqual([item.kind for item in diff.left], [m.ROW_SAME, m.ROW_BEFORE, m.ROW_SAME])
        self.assertEqual([item.kind for item in diff.right], [m.ROW_SAME, m.ROW_SAME])
        self.assertTrue(diff.changed)

    def test_the_text_of_a_row_is_the_block_as_written_with_line_breaks_shown_as_one_kind(self):
        before = "## 가\r\n\r\n- 하나\r\n- 둘\r\n\r\n끝 문단."
        diff = m.diff_rows(before, before.replace("\r\n", "\n"), kind=PAGES)
        self.assertFalse(diff.changed)                                                          # 줄바꿈 모양만 다른 글은 같은 글이다
        diff = m.diff_rows("앞.\r\n둘째 줄.", "앞.\r\n둘째 줄.\r\n\r\n새 문단.", kind=PAGES)
        self.assertEqual(diff.left[0].text, "앞.\n둘째 줄.")
        self.assertEqual(diff.right[1].text, "새 문단.")

    def test_a_guessed_plain_heading_is_compared_as_a_heading_for_naver(self):
        after = PLAIN.replace("\n나\n", "\n새 나\n")
        self.assertNotEqual(after, PLAIN)
        diff = m.diff_rows(PLAIN, after, kind=NAVER, title_limit=LIMIT)
        self.assertEqual(diff.left, (m.Row(m.ROW_FOLDED, "", 3), m.Row(m.ROW_BEFORE, "나"), m.Row(m.ROW_SAME, "나 아래 문단.")))
        self.assertEqual(diff.right, (m.Row(m.ROW_FOLDED, "", 3), m.Row(m.ROW_NEW, "새 나"), m.Row(m.ROW_SAME, "나 아래 문단.")))
        self.assertEqual((diff.changed, diff.added, diff.replaced), (True, 0, 1))

    def test_folded_rows_and_counts_line_up_on_both_sides_for_random_merges(self):
        rng = random.Random(4242)
        for index in range(250):
            body = random_body(rng)
            headings = m.headings_of(body, PAGES) or ("가",)
            pieces = [piece(number, rng.choice(("length", "intro", "structure", "free")), sec(rng.choice((*headings, "")), "새 줄 " + str(number), ("-", "항목 " + str(number))), sec("새 소제목 " + str(number), "본문"))
                      for number in range(1, rng.randint(1, 4) + 1)]
            result = m.merge(body, pieces, kind=PAGES, title_limit=LIMIT)
            diff = m.diff_rows(body, result.body, kind=PAGES, title_limit=LIMIT, tags=dict(result.tags))
            with self.subTest(index=index):
                left_folds = [item.count for item in diff.left if item.kind == m.ROW_FOLDED]
                right_folds = [item.count for item in diff.right if item.kind == m.ROW_FOLDED]
                self.assertEqual(left_folds, right_folds)
                same_left = sum(1 for item in diff.left if item.kind == m.ROW_SAME)
                same_right = sum(1 for item in diff.right if item.kind == m.ROW_SAME)
                self.assertEqual(same_left, same_right)
                self.assertEqual(diff.added, sum(1 for item in diff.right if item.kind == m.ROW_ADDED))
                self.assertEqual(diff.replaced, sum(1 for item in diff.right if item.kind == m.ROW_NEW))
                self.assertTrue(all(item.kind in m.ROW_KINDS for item in (*diff.left, *diff.right)))
                if result.body == body:
                    self.assertFalse(diff.changed)
                paired = sum(left_folds) + same_left
                self.assertEqual(paired + sum(1 for item in diff.left if item.kind == m.ROW_BEFORE), len(m.scan_blocks(body, PAGES, LIMIT)))
                self.assertEqual(paired + sum(1 for item in diff.right if item.kind in (m.ROW_ADDED, m.ROW_NEW)), len(m.scan_blocks(result.body, PAGES, LIMIT)))

    def test_the_answer_is_the_same_every_time(self):
        result = merged_of(self.LONG, piece(1, "length", sec("나", "새 문단")))
        first = self.rows(self.LONG, result.body, dict(result.tags))
        self.assertEqual(first, self.rows(self.LONG, result.body, dict(result.tags)))

    def test_large_repeating_texts_are_compared_in_bounded_time(self):
        same = "\n\n".join("같은 문단입니다" for _ in range(20000))
        started = time.process_time()
        diff = self.rows(same, same + "\n\n새 문단")
        self.assertEqual((diff.left, diff.right[-1]), ((m.Row(m.ROW_FOLDED, "", 20000),), m.Row(m.ROW_ADDED, "새 문단")))
        middle = same.replace("같은 문단입니다\n\n같은 문단입니다", "다른 문단입니다\n\n같은 문단입니다", 1)
        diff = self.rows(same, middle)
        self.assertEqual((diff.changed, diff.replaced), (True, 1))
        unique_before = "\n\n".join(f"문단 {index}" for index in range(15000))
        unique_after = "\n\n".join(f"문단 {index}" for index in reversed(range(15000)))
        diff = self.rows(unique_before, unique_after)
        self.assertTrue(diff.changed)
        periodic_before = "\n\n".join(f"문단 {index % 7}" for index in range(15000))
        periodic_after = "\n\n".join(f"문단 {(index + 3) % 7}" for index in range(15000))
        self.assertTrue(self.rows(periodic_before, periodic_after).changed)
        self.assertLess(time.process_time() - started, 30.0)

    def test_the_alignment_is_a_valid_common_subsequence_for_random_sequences(self):
        rng = random.Random(31337)
        for size, alphabet in ((0, 3), (1, 3), (30, 3), (200, 4), (200, 40), (500, 1000), (500, 2), (300, 12)):
            for _ in range(8):
                before = [rng.randrange(alphabet) for _ in range(size)]
                after = list(before)
                for _ in range(rng.randint(0, 25)):
                    spot = rng.randrange(len(after) + 1)
                    if after and rng.random() < 0.5:
                        del after[min(spot, len(after) - 1)]
                    else:
                        after.insert(spot, rng.randrange(alphabet))
                if rng.random() < 0.3:
                    rng.shuffle(after)
                pairs = m._align(before, after)
                with self.subTest(size=size, alphabet=alphabet):
                    self.assertEqual(pairs, sorted(pairs))
                    self.assertEqual(len({i for i, _j in pairs}), len(pairs))
                    self.assertEqual(len({j for _i, j in pairs}), len(pairs))
                    self.assertTrue(all(before[i] == after[j] for i, j in pairs))
                    self.assertTrue(all(pairs[index][1] < pairs[index + 1][1] for index in range(len(pairs) - 1)))
        self.assertEqual(m._align([1, 2, 3], [1, 2, 3]), [(0, 0), (1, 1), (2, 2)])
        self.assertEqual(m._align([], [1]), [])

    def test_the_work_of_the_alignment_has_a_ceiling_even_for_awkward_shapes(self):
        class Counted:
            calls = 0

            def __init__(self, value):
                self.value = value

            def __hash__(self):
                Counted.calls += 1
                return hash(self.value)

            def __eq__(self, other):
                Counted.calls += 1
                return self.value == other.value

        rng = random.Random(5)
        shapes = []
        size = 3000
        shapes.append(([index % 50 for index in range(size)], [(index + 7) % 50 for index in range(size)]))
        shapes.append((list(range(size)), list(reversed(range(size)))))
        shapes.append(([rng.randrange(60) for _ in range(size)], [rng.randrange(60) for _ in range(size)]))
        shapes.append((list(range(size)) + list(range(size)), list(range(size, 0, -1)) + list(range(size, 0, -1))))
        shapes.append(([index // 2 for index in range(size)], [index // 2 + (index % 2) for index in range(size)]))
        for before, after in shapes:
            Counted.calls = 0
            pairs = m._align([Counted(item) for item in before], [Counted(item) for item in after])
            self.assertLessEqual(Counted.calls, 400 * (len(before) + len(after)) + 20000, Counted.calls)
            self.assertTrue(all(before[i] == after[j] for i, j in pairs))

    def test_bad_input_is_a_value_error_with_a_fixed_message(self):
        for call in (lambda: m.diff_rows(5, "문단", kind=PAGES), lambda: m.diff_rows("문단", None, kind=PAGES), lambda: m.diff_rows(CANARY, CANARY, kind="other"), lambda: m.diff_rows(CANARY, CANARY, kind=NAVER)):
            with self.assertRaises(ValueError) as caught:
                call()
            self.assertNotIn("카나리아", str(caught.exception))


class PureSourceTest(unittest.TestCase):
    def tree(self):
        return ast.parse(SOURCE.read_text(encoding="utf-8"))

    def test_the_source_imports_only_the_standard_pieces_it_needs(self):
        found = []
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                found += [item.name for item in node.names]
            elif isinstance(node, ast.ImportFrom):
                found.append(node.module or "")
        self.assertEqual(sorted(found), ["__future__", "bisect", "dataclasses", "re", "typing", "unicodedata"])

    def test_the_source_has_no_clock_randomness_file_network_or_screen_call_and_no_closed_switch_name(self):
        source = SOURCE.read_text(encoding="utf-8")
        for word in ("time.", "random", "datetime", "open(", "print(", "socket", "urllib", "subprocess", "threading", "os.", "sys.", "go(", "NET_AI_ASSIST", "ai_assist", "check_ai_reply", "reply_gate",
                     "QTextBrowser", "setHtml", "QDesktopServices", "linkActivated", "setOpenExternalLinks", "AI 자동 보완"):
            self.assertNotIn(word, source, word)

    def test_every_error_message_is_a_fixed_sentence_that_cannot_carry_the_text(self):
        raised = [node for node in ast.walk(self.tree()) if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and getattr(node.exc.func, "id", "") == "ValueError"]
        self.assertGreaterEqual(len(raised), 8)
        for node in raised:
            argument = node.exc.args[0]
            if isinstance(argument, ast.Constant):
                continue
            self.assertIsInstance(argument, ast.JoinedStr)                                       # f-문자열이면 고정 이름표(`what`)만 끼운다
            self.assertTrue(all(isinstance(part, ast.Constant) or (isinstance(part, ast.FormattedValue) and getattr(part.value, "id", "") == "what") for part in argument.values))

    def test_the_public_names_are_exactly_the_ones_listed_in_all(self):
        public = set()
        for node in self.tree().body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                public.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    names = [target] if isinstance(target, ast.Name) else list(getattr(target, "elts", ()))
                    public |= {item.id for item in names if isinstance(item, ast.Name) and not item.id.startswith("_") and item.id != "__all__"}
        self.assertEqual(public, set(m.__all__))
        self.assertEqual(len(m.__all__), len(set(m.__all__)))
        for name in m.__all__:
            self.assertTrue(hasattr(m, name), name)

    def test_the_kind_names_are_the_ones_the_checklist_and_the_request_use(self):
        self.assertEqual((m.KIND_NAVER, m.KIND_PAGES, m.KIND_BLOGGER), (q.KIND_NAVER, q.KIND_PAGES, q.KIND_BLOGGER))
        from chanceblog_desktop.assist import request
        self.assertEqual(m.PIECE_KINDS, request.IMPROVEMENT_KINDS)
        self.assertEqual(set(m.KINDS), set(q.KINDS))


if __name__ == "__main__":
    unittest.main()
