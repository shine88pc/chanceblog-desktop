"""'사진 정리'(사진 연동 초안 2단계, 결정 D-499)의 순수 층 — `ui/core/photo_rules.py`·`photo_view.py`(PhotoBoard)·`photo_text.py` 와 초안 컨트롤러에 매단 사진 목록. PySide6 없이 돈다(CI 와 같은 조건). 파일은 만들지 않는다(가짜 공급자).

지키는 것:
  1) 규칙표 — 종류 9종·장소 분위기 6종·종류별 기본 '들어갈 곳'(결정 4)·종류별 예시(운영자 예시 문장)·큰 PNG 판정(PNG 만, 6천만 화소를 넘을 때만 — 결정 16·검증 Q N-8)·글자 수 표시.
  2) 사진 넣기 — 못 넣은 파일은 이름과 고정 이유만(경로 없음), 30장 한도, 중복, 읽기 도구가 터져도 그 파일만 못 넣음.
  3) 고치기 — 한도를 넘거나 검사에 걸린 글은 반영하지 않고 이유만(글은 이 객체가 쥐지 않음), 내용을 고치면 확인이 풀리고 안내가 한 번 뜸, 종류를 바꾸면 사용자가 따로 안 골랐을 때만 기본 들어갈 곳이 바뀜.
  4) 확인 — '모두 확인했어요' 는 확인 줄(수)을 먼저 보이고 한 번 더 눌러야 표시, 그만두면 그대로.
  5) 순서·지우기·되돌리기·다시 찾기·종류 목록 고치기·닫기 경고.
  6) 뷰모델에 경로가 없고(파일 이름만) 입력 칸은 늘 보이며 종류에 맞는 예시가 바뀐다 · 초안 컨트롤러는 사진이 없어도 지금과 같고 새 초안·떠남·저장한 초안 열기에서 사진 목록이 비워진다 · 소스 규칙(파일·네트워크·하위 프로세스·표준 출력 0).
"""
import ast
import json
import random
import re
import sys
import time
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import scan_samples  # noqa: E402
from chanceblog_desktop.content import photo_manifest as pm  # noqa: E402
from chanceblog_desktop.topics import safety  # noqa: E402
from chanceblog_desktop.ui.core import candidates as ucd  # noqa: E402
from chanceblog_desktop.ui.core import drafts, drafts_view as dv, imagerules as R, jobs, photo_rules as rules, photo_text, photo_view as pv, text  # noqa: E402

T = text.T
UI_CORE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core"
UI_QT = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt"
USER_DIR, FILE_STEM = "UNIQ-USERDIR-q7w2", "UNIQ-FILE-k3x9"


def path_of(number, ext="jpg"):
    return f"C:/Users/{USER_DIR}/Pictures/{FILE_STEM}-{number:02d}.{ext}"


def new_board(count=0, states=None, **provider):
    """`states`(파일 → 상태)는 사진을 **넣은 뒤**에 정한다 — 넣을 때는 읽기 전에 링크·내려받지 않은 파일·없음을 거르므로(검증 S T-1) 처음부터 그 상태인 파일은 넣어지지 않는다(그 시험은 `FilesAtAddTest`)."""
    board = pv.PhotoBoard(pv.FakePhotoProvider(**provider))
    if count:
        board.add_paths([path_of(number) for number in range(1, count + 1)])
    if states:
        board.provider.states.update(states)
    return board


def row_of(board, photo_id="p001"):
    return next(row for row in board.view()["rows"] if row["photo_id"] == photo_id)


def dumped(board):
    return json.dumps(board.view(), ensure_ascii=False)


class RulesTest(unittest.TestCase):
    def test_the_lists_the_operator_chose(self):
        self.assertEqual(rules.TYPES, ("간판", "건물 외관", "메뉴판", "인테리어", "대표 메뉴", "반찬", "음식", "지도 캡처", "기타"))
        self.assertEqual(rules.SETTINGS, ("실내", "실외", "테라스", "주차장", "객실", "야경"))
        self.assertEqual(rules.DEFAULT_SECTION_BY_TYPE, {"간판": "도입", "건물 외관": "도입", "메뉴판": "내용 소제목", "대표 메뉴": "내용 소제목", "음식": "내용 소제목", "반찬": "내용 소제목", "인테리어": "분위기 소제목", "지도 캡처": "", "기타": ""})
        self.assertEqual(set(rules.DEFAULT_SECTION_BY_TYPE), set(rules.TYPES))
        self.assertEqual(rules.default_section("내가 만든 종류"), "")
        self.assertEqual(rules.SECTION_CHOICES, ("", "도입", "내용 소제목", "분위기 소제목", "마무리"))
        self.assertEqual(rules.PLACEMENT_KINDS, ("auto", "top", "after_heading", "after_paragraph", "between_sentences"))
        self.assertEqual(rules.PLACEMENT_KINDS, pm.PLACEMENT_KINDS)
        self.assertEqual((rules.MAX_LIST_ITEMS, rules.PROTECTED_TYPE, rules.THUMB_SIDE), (20, "기타", 96))

    def test_the_examples_follow_the_type_and_include_the_operators_own_sentences(self):
        self.assertEqual(rules.example_for("반찬"), "반찬 5개")
        self.assertEqual(rules.example_for("대표 메뉴"), "메인 메뉴 한우 불고기 전골")
        self.assertEqual(rules.example_for("간판"), "매장 입구 간판과 주차장 전경")
        self.assertEqual(rules.example_for("처음 보는 종류"), rules.EXAMPLE_DEFAULT)
        self.assertEqual(set(rules.EXAMPLES), set(rules.TYPES))
        self.assertEqual(len(set(rules.EXAMPLES.values())), len(rules.TYPES), "종류마다 예시가 다르다")

    def test_a_png_over_sixty_million_pixels_gets_no_preview_but_nothing_else_does(self):
        limit = rules.PNG_PIXEL_LIMIT
        self.assertEqual(limit, 60_000_000)
        self.assertLess(limit, 8192 * 8192, "이미지 읽기 도구는 256MB 를 넘는 그림을 읽지 못한다(8192×8192 화소까지 읽히고 8193×8193 부터 실패 — 직접 쟀다) — 읽기에 실패할 크기를 그 아래에서 미리 막는다(검증 Q N-8)")
        self.assertFalse(rules.preview_blocked("png", 6_000, 10_000), "정확히 6천만 화소는 만든다")
        self.assertTrue(rules.preview_blocked("png", 6_001, 10_000))
        self.assertTrue(rules.preview_blocked("png", 10_000, 10_000), "예전 기준(1억)에서는 만들던 크기도 이제는 막는다")
        self.assertTrue(rules.preview_blocked("PNG", 20_000, 20_000))
        self.assertTrue(rules.preview_blocked("png", 1, limit + 1))
        for fmt in ("jpeg", "jpg", "webp", "gif", "", None):
            self.assertFalse(rules.preview_blocked(fmt, 30_000, 30_000), fmt)
        for width, height in ((0, 0), (None, 5), ("x", 5), (5, None), (-1, -1)):
            self.assertFalse(rules.preview_blocked("png", width, height), (width, height))
        self.assertFalse(pv.FileState("p001", R.OK, width=640, height=480, format="png").preview_blocked)
        self.assertTrue(pv.FileState("p001", R.OK, width=20_000, height=20_000, format="png").preview_blocked)
        self.assertFalse(pv.FileState("p001", R.OK, width=20_000, height=20_000, format="jpeg").preview_blocked)

    def test_counters_and_over_limit_text(self):
        self.assertEqual(rules.count_text(12, 60), "12/60")
        self.assertEqual(rules.count_text(0, 300), "0/300")
        self.assertFalse(rules.over_limit(60, 60))
        self.assertTrue(rules.over_limit(61, 60))
        self.assertEqual(rules.over_text(60, 60), "")
        self.assertIn("60자까지만", rules.over_text(61, 60))
        self.assertIn("61", rules.over_text(61, 60))
        self.assertEqual(rules.FIELD_LIMITS, {"user_subject": 60, "user_note": 300, "caption": 100})

    def test_file_badges_are_words_and_only_the_fixable_states_offer_finding_again(self):
        self.assertEqual(rules.badge("ok"), "파일 있음")
        self.assertEqual(rules.badge("ok", 4000, 3000), "파일 있음 · 4000×3000")
        words = {"missing": "파일 없음", "link": "링크라서 쓰지 않아요", "cloud": "내려받지 않은 파일이에요", "too_big": "너무 커요(20MB까지)", "unsupported": "지원하지 않는 형식이에요", "not_image": "사진 파일이 아니에요",
                 "not_file": "파일이 아니에요", "unreadable": "읽지 못했어요", "unknown": "아직 확인하지 않았어요"}
        for state, expected in words.items():
            self.assertEqual(rules.badge(state), expected, state)
            self.assertNotEqual(rules.tone_of(state), "ok" if state != "unknown" else "x")
        self.assertEqual(rules.badge("무슨 상태"), "아직 확인하지 않았어요")
        self.assertEqual(rules.tone_of("ok"), "ok")
        self.assertEqual(rules.tone_of("unknown"), "muted")
        self.assertEqual(rules.RELINKABLE, frozenset({"missing", "link", "not_file", "unsupported", "not_image", "unreadable"}))
        self.assertNotIn("ok", rules.RELINKABLE)
        self.assertNotIn("cloud", rules.RELINKABLE, "내려받지 않은 파일은 다른 파일을 고르는 것이 아니라 내려받아야 한다")

    def test_section_and_placement_choices(self):
        self.assertEqual([value for value, _text in rules.section_choices("")], list(rules.SECTION_CHOICES))
        self.assertEqual([text for _value, text in rules.section_choices("")], ["자동", "도입", "내용 소제목", "분위기 소제목", "마무리"])
        extra = rules.section_choices("대표 메뉴 소개")
        self.assertEqual(extra[-1], ("대표 메뉴 소개", "대표 메뉴 소개"), "목록 밖의 값(나중 단계가 적은 소제목 글)은 조용히 지우지 않고 하나 더한다")
        self.assertEqual([text for _kind, text in rules.placement_choices()], ["자동", "글 맨 앞", "소제목 바로 뒤", "문단 뒤", "문장 사이"])
        self.assertTrue(rules.needs_nth("after_paragraph") and rules.needs_nth("between_sentences"))
        self.assertFalse(any(rules.needs_nth(kind) for kind in ("auto", "top", "after_heading")))

    def test_the_shown_file_name_has_no_folder_and_secret_shapes_are_masked(self):
        self.assertEqual(rules.short_name("C:/Users/누구/Pictures/메뉴판.jpg"), "메뉴판.jpg")
        self.assertEqual(rules.short_name("C:\\Users\\누구\\Pictures\\간판.png"), "간판.png")
        self.assertEqual(rules.short_name("/home/a/b.webp"), "b.webp")
        self.assertEqual(rules.short_name(None), "")
        self.assertEqual(rules.short_name("C:/dir/"), "")
        self.assertLessEqual(len(rules.short_name("C:/a/" + "가" * 100 + ".jpg", 40)), 41)
        key = scan_samples.google()
        self.assertNotIn(key, rules.short_name(f"C:/a/{key}.jpg"))

    def test_the_new_screen_texts_follow_the_house_rules(self):
        for key, value in photo_text.PHOTO_T.items():
            self.assertIs(T[key], value, key)
            self.assertTrue(key.startswith(("pho_", "pdr_")), key)
            for word in text.FORBIDDEN:
                self.assertNotIn(word, value, key)
        self.assertEqual(T["pho_count"].format(n=7, c=3), "사진 7장 · 확인 3/7")
        self.assertEqual(T["pho_card_count"].format(n=2, c=1), "사진 2장 · 확인 1/2")
        self.assertEqual(T["pho_file_ok_size"].format(w=4000, h=3000), "파일 있음 · 4000×3000")


class AddingTest(unittest.TestCase):
    def test_good_photos_are_added_in_order_and_start_as_other_and_unconfirmed(self):
        board = new_board()
        self.assertEqual(board.add_paths([path_of(1), path_of(2, "PNG"), path_of(3, "webp")]), (3, 0))
        photos = board.manifest.photos
        self.assertEqual([(photo.photo_id, photo.display_order, photo.photo_type, photo.confirmed_by_user) for photo in photos], [("p001", 1, "기타", False), ("p002", 2, "기타", False), ("p003", 3, "기타", False)])
        self.assertEqual(board.count, 3)
        self.assertEqual(board.view()["notice"], {"level": "info", "text": "사진 3장을 넣었어요."})
        self.assertTrue(all(state.ok and state.verified for state in board.states.values()))

    def test_bad_files_are_listed_with_their_name_and_a_fixed_reason_and_never_a_path(self):
        board = new_board()
        paths = [path_of(1), path_of(2, "gif"), "relative/a.jpg", path_of(1), f"C:/x/{FILE_STEM}-nul.txt"]
        added, rejected = board.add_paths(paths)
        self.assertEqual((added, rejected), (1, 4))
        reasons = {item.name: item.reason for item in board.rejected}
        self.assertEqual(reasons[f"{FILE_STEM}-02.gif"], "지원하지 않는 형식이에요. JPG·PNG·WebP 사진만 쓸 수 있어요")
        self.assertEqual(reasons["a.jpg"], "사진 파일 위치가 올바르지 않아요. 파일 선택 창에서 직접 골라 주세요")
        self.assertEqual(reasons[f"{FILE_STEM}-01.jpg"], "이미 넣은 사진이에요.")
        for item in board.rejected:
            self.assertNotIn(USER_DIR, item.name)
            self.assertNotIn("/", item.name)
            self.assertNotIn(USER_DIR, repr(item) + str(item))
        shown = dumped(board)
        self.assertNotIn(USER_DIR, shown)
        self.assertNotIn("C:/", shown)
        self.assertEqual(board.view()["rejected"]["title"], "넣지 못한 파일")
        self.assertEqual(len(board.view()["rejected"]["rows"]), 4)
        board.clear_rejected()
        self.assertIsNone(board.view()["rejected"])

    def test_the_judgement_of_the_image_reader_decides_and_a_crashing_reader_only_rejects_that_file(self):
        verdicts = {path_of(1): R.Verdict(R.TOO_BIG, T["img_local_too_big"]), path_of(2): R.Verdict(R.NOT_IMAGE, T["img_local_not_image"]), path_of(3): R.Verdict(R.OK, "", "", 20000, 20000, "png")}
        board = new_board(verdicts=verdicts)
        self.assertEqual(board.add_paths([path_of(1), path_of(2), path_of(3), path_of(4)]), (2, 2))
        self.assertEqual({item.reason for item in board.rejected}, {T["img_local_too_big"], T["img_local_not_image"]})
        self.assertTrue(board.states["p001"].preview_blocked, "큰 PNG 는 넣을 수는 있고 미리보기만 막는다")
        crash = new_board(fail={"judge"})
        self.assertEqual(crash.add_paths([path_of(1)]), (0, 1))
        self.assertEqual(crash.rejected[0].reason, T["img_local_unreadable"])
        self.assertEqual(crash.count, 0)

    def test_thirty_photos_fit_and_the_rest_are_refused_with_the_limit_sentence(self):
        board = new_board(30)
        self.assertEqual(board.count, 30)
        self.assertTrue(board.full)
        view = board.view()
        self.assertFalse(view["add"]["enabled"])
        self.assertEqual(view["full"], "사진이 30장이라 더 넣을 수 없어요. 쓰지 않을 사진을 지운 뒤 다시 추가해 주세요.")
        self.assertEqual(board.add_paths([path_of(31), path_of(32)]), (0, 2))
        self.assertEqual({item.reason for item in board.rejected}, {"사진은 30장까지만 넣을 수 있어요."})
        board.remove("p030")
        self.assertTrue(board.view()["add"]["enabled"])
        self.assertEqual(board.add_paths([path_of(31)]), (1, 0))

    def test_the_list_of_files_not_added_is_replaced_by_each_new_choice(self):
        board = new_board()
        board.add_paths([path_of(1, "gif"), path_of(2, "bmp")])
        self.assertEqual(sorted(item.name for item in board.rejected), [f"{FILE_STEM}-01.gif", f"{FILE_STEM}-02.bmp"])
        board.add_paths([path_of(3, "tif")])
        self.assertEqual([item.name for item in board.rejected], [f"{FILE_STEM}-03.tif"], "앞 선택의 못 넣은 파일은 이번 선택으로 바뀐다")
        board.add_paths([path_of(4)])
        self.assertEqual(board.rejected, (), "다 넣었으면 목록이 비워진다")

    def test_choosing_nothing_changes_nothing(self):
        board = new_board(2)
        before = board.manifest
        for nothing in (None, [], (), "", [""], [None, 5]):
            self.assertEqual(board.add_paths(nothing), (0, 0))
        self.assertEqual(board.manifest, before)
        self.assertEqual(board.view()["notice"]["text"], "사진 2장을 넣었어요.")


class EditingTest(unittest.TestCase):
    def test_changing_the_type_changes_the_default_section_only_when_the_user_did_not_choose_one(self):
        board = new_board(1)
        self.assertEqual(board.set_type("p001", "간판"), "ok")
        self.assertEqual(board.photo("p001").preferred_section, "도입")
        board.set_type("p001", "메뉴판")
        self.assertEqual(board.photo("p001").preferred_section, "내용 소제목")
        board.set_type("p001", "인테리어")
        self.assertEqual(board.photo("p001").preferred_section, "분위기 소제목")
        board.set_type("p001", "지도 캡처")
        self.assertEqual(board.photo("p001").preferred_section, "")
        board.set_section("p001", "마무리")
        board.set_type("p001", "간판")
        self.assertEqual(board.photo("p001").preferred_section, "마무리", "사용자가 고른 곳은 바뀌지 않는다")
        self.assertEqual(board.set_type("p001", "없는 종류"), "refused")
        self.assertEqual(board.set_type("p009", "간판"), "refused")
        self.assertEqual(board.photo("p001").photo_type, "간판")

    def test_the_example_text_changes_with_the_type_and_the_inputs_are_always_in_the_row(self):
        board = new_board(1)
        row = row_of(board)
        self.assertEqual(row["subject"]["label"], "이 사진은 무엇인가요?")
        self.assertEqual(row["subject"]["example"], "예: " + rules.example_for("기타"))
        board.set_type("p001", "반찬")
        self.assertEqual(row_of(board)["subject"]["example"], "예: 반찬 5개")
        board.set_type("p001", "대표 메뉴")
        self.assertEqual(row_of(board)["subject"]["example"], "예: 메인 메뉴 한우 불고기 전골")
        board.set_type("p001", "간판")
        self.assertEqual(row_of(board)["subject"]["example"], "예: 매장 입구 간판과 주차장 전경")
        self.assertEqual(row["note"]["label"], "한마디 메모(선택)")
        for key in ("subject", "note", "caption"):
            self.assertEqual(set(row[key]), {"name", "label", "a11y", "value", "example", "limit", "count", "error"})
        self.assertEqual((row["subject"]["limit"], row["note"]["limit"], row["caption"]["limit"]), (60, 300, 100))

    def test_text_is_applied_when_valid_and_refused_with_a_reason_when_over_the_limit_or_unsafe(self):
        board = new_board(1)
        self.assertEqual(board.set_text("p001", "user_subject", "  매장 입구   간판  "), "ok")
        self.assertEqual(board.photo("p001").user_subject, "매장 입구 간판")
        self.assertEqual(row_of(board)["subject"]["count"], "8/60")
        self.assertEqual(board.set_text("p001", "user_subject", "매장 입구 간판"), "unchanged")
        too_long = "가" * 61
        self.assertEqual(board.set_text("p001", "user_subject", too_long), "invalid")
        self.assertEqual(board.photo("p001").user_subject, "매장 입구 간판", "반영하지 않았다")
        self.assertIn("60자까지만", row_of(board)["subject"]["error"])
        self.assertNotIn(too_long, dumped(board) + repr(vars(board)), "거절된 글은 이 객체가 쥐지 않는다")
        self.assertEqual(board.set_text("p001", "user_subject", "다시 짧게"), "ok")
        self.assertEqual(row_of(board)["subject"]["error"], "")
        key = scan_samples.google()
        self.assertEqual(board.set_text("p001", "user_note", f"앞 {key} 뒤"), "invalid")
        self.assertNotIn(key[:12], dumped(board) + repr(vars(board)))
        self.assertEqual(board.set_text("p001", "caption", "<b>굵게</b>"), "invalid")
        self.assertEqual(board.set_text("p001", "caption", "기본 반찬"), "ok")
        self.assertEqual(board.set_text("p001", "user_note", "가" * 300), "ok")
        self.assertEqual(row_of(board)["note"]["count"], "300/300")
        self.assertEqual(board.set_text("p001", "preferred_section", "x"), "refused")
        self.assertEqual(board.set_text("p009", "caption", "x"), "refused")

    def test_changing_a_confirmed_photo_unconfirms_it_once_with_a_note_and_an_unchanged_value_does_not(self):
        board = new_board(2)
        board.confirm("p001", True)
        board.confirm("p002", True)
        self.assertEqual(board.set_text("p001", "user_subject", "냉면"), "ok")
        self.assertFalse(board.photo("p001").confirmed_by_user)
        self.assertTrue(board.photo("p002").confirmed_by_user)
        self.assertEqual(row_of(board)["changed_note"], "내용을 고쳐서 확인 표시를 풀었어요. 다시 확인해 주세요.")
        board.confirm("p001", True)
        self.assertEqual(row_of(board)["changed_note"], "", "다시 확인하면 안내가 사라진다")
        self.assertEqual(board.set_text("p001", "user_subject", "냉면"), "unchanged")
        self.assertTrue(board.photo("p001").confirmed_by_user)
        board.set_setting("p001", "테라스")
        self.assertFalse(board.photo("p001").confirmed_by_user)

    def test_setting_section_and_placement(self):
        board = new_board(1)
        for label in ("실내", "실외", "테라스", "주차장", "객실", "야경", ""):
            self.assertIn(board.set_setting("p001", label), ("ok", "unchanged"))
            self.assertEqual(board.photo("p001").setting, label)
        self.assertEqual(board.set_setting("p001", "지하실"), "refused")
        self.assertEqual(board.set_section("p001", "마무리"), "ok")
        self.assertEqual(board.set_section("p001", "아무 곳"), "refused")
        self.assertEqual(board.set_placement("p001", "top"), "ok")
        self.assertEqual(board.photo("p001").placement, pm.Placement("top", 0))
        self.assertEqual(board.set_placement("p001", "after_paragraph"), "ok")
        self.assertEqual(board.photo("p001").placement, pm.Placement("after_paragraph", 1))
        self.assertEqual(board.step_nth("p001", 1), "ok")
        self.assertEqual(board.photo("p001").placement.nth, 2)
        self.assertEqual(board.set_placement("p001", "between_sentences", 5), "ok")
        self.assertEqual(board.photo("p001").placement, pm.Placement("between_sentences", 5))
        self.assertEqual(board.set_placement("p001", "between_sentences", 500), "ok")
        self.assertEqual(board.photo("p001").placement.nth, 50, "50 을 넘으면 50")
        self.assertEqual(board.step_nth("p001", 1), "unchanged")
        self.assertEqual(board.set_placement("p001", "after_paragraph", 0), "ok")
        self.assertEqual(board.photo("p001").placement.nth, 1, "1 보다 작으면 1")
        self.assertEqual(board.step_nth("p001", -1), "unchanged")
        self.assertEqual(board.set_placement("p001", "auto"), "ok")
        self.assertEqual(board.step_nth("p001", 1), "refused", "몇 번째가 없는 자리에는 늘릴 수 없다")
        self.assertEqual(board.set_placement("p001", "end"), "refused")
        self.assertEqual(board.step_nth("p001", 2), "refused")
        self.assertFalse(board.photo("p001").confirmed_by_user)


class ConfirmTest(unittest.TestCase):
    def test_confirming_one_photo_and_undoing_it(self):
        board = new_board(2)
        self.assertEqual(board.confirm("p001", True), "ok")
        self.assertEqual(board.confirmed_count, 1)
        self.assertEqual(board.confirm("p001", True), "unchanged")
        self.assertEqual(board.confirm("p001", False), "ok")
        self.assertEqual(board.confirm("p001", "yes"), "refused")
        self.assertEqual(board.confirm("p009", True), "refused")
        self.assertEqual(board.confirmed_count, 0)

    def test_confirm_all_shows_a_count_first_and_changes_nothing_until_the_second_press(self):
        board = new_board(3)
        board.confirm("p002", True)
        before = board.manifest
        self.assertEqual(board.confirm_all(), "refused", "1단계(확인 줄)를 건너뛴 두 번째 단계는 아무것도 하지 않는다")
        self.assertEqual(board.manifest, before)
        self.assertEqual(board.ask_confirm_all(), "ask")
        view = board.view()
        self.assertEqual(view["confirm_ask"]["text"], "사진 2장을 모두 ‘확인했어요’ 로 표시할까요? 표시한 사진의 대상·설명 글·메모가 초안에 쓰여요(‘다시 만들기’ 를 누르면 들어가요).")
        self.assertEqual((view["confirm_ask"]["yes"], view["confirm_ask"]["no"]), ("2장 모두 확인", "그만두기"))
        self.assertFalse(view["confirm_all"]["enabled"], "확인 줄이 떠 있는 동안 처음 단추는 꺼진다")
        self.assertEqual(board.manifest, before, "묻는 것만으로는 바뀌지 않는다")
        board.cancel_confirm_all()
        self.assertIsNone(board.view()["confirm_ask"])
        self.assertEqual(board.manifest, before)
        board.ask_confirm_all()
        self.assertEqual(board.confirm_all(), "ok")
        self.assertEqual(board.confirmed_count, 3)
        self.assertEqual(board.view()["notice"]["text"], "사진 2장을 확인했다고 표시했어요.")
        self.assertIsNone(board.view()["confirm_ask"])
        self.assertEqual(board.ask_confirm_all(), "none")
        self.assertEqual(board.view()["notice"]["text"], "확인하지 않은 사진이 없어요.")
        self.assertFalse(board.view()["confirm_all"]["enabled"])

    def test_any_other_change_withdraws_the_confirm_line(self):
        for action in (lambda board: board.set_type("p001", "간판"), lambda board: board.move("p001", 1), lambda board: board.remove("p002"), lambda board: board.confirm("p001", True),
                       lambda board: board.add_paths([path_of(9)])):
            board = new_board(2)
            board.ask_confirm_all()
            action(board)
            self.assertEqual(board.confirm_all_asked, 0)
            self.assertEqual(board.confirm_all(), "refused")


class OrderAndRemoveTest(unittest.TestCase):
    def test_moving_changes_the_order_and_never_the_numbers(self):
        board = new_board(3)
        self.assertEqual(board.move("p003", -1), "ok")
        self.assertEqual([(photo.photo_id, photo.display_order) for photo in board.manifest.photos], [("p001", 1), ("p003", 2), ("p002", 3)])
        self.assertEqual(board.move("p001", -1), "edge")
        self.assertEqual(board.move("p002", 1), "edge")
        self.assertEqual(board.view()["notice"]["text"], "더 옮길 수 없어요.")
        self.assertEqual(board.move("p001", 2), "edge")
        self.assertEqual(board.move("p009", 1), "refused")
        rows = board.view()["rows"]
        self.assertEqual([(row["number"], row["up"]["enabled"], row["down"]["enabled"]) for row in rows], [(1, False, True), (3, True, True), (2, True, False)])
        self.assertEqual([row["label"] for row in rows], ["사진 1", "사진 3", "사진 2"])

    def test_removing_drops_the_info_not_the_file_and_the_last_one_can_be_undone(self):
        board = new_board(3)
        board.set_text("p002", "user_note", "비 오는 날")
        board.confirm("p002", True)
        self.assertEqual(board.remove("p002"), "ok")
        self.assertEqual([photo.photo_id for photo in board.manifest.photos], ["p001", "p003"])
        self.assertEqual([photo.display_order for photo in board.manifest.photos], [1, 2])
        self.assertEqual(board.view()["notice"]["text"], "사진 2번을 목록에서 지웠어요. 파일은 그대로 있어요.")
        self.assertEqual(board.view()["undo"]["text"], "지운 사진 되돌리기")
        self.assertEqual(board.undo_remove(), "ok")
        restored = board.photo("p002")
        self.assertEqual((restored.display_order, restored.user_note, restored.confirmed_by_user), (2, "비 오는 날", True))
        self.assertEqual([photo.photo_id for photo in board.manifest.photos], ["p001", "p002", "p003"])
        self.assertIsNone(board.view()["undo"])
        self.assertEqual(board.undo_remove(), "refused")
        self.assertEqual(board.view()["notice"]["text"], "지운 사진을 되돌렸어요.")

    def test_the_undo_goes_away_when_anything_else_changes_and_a_new_photo_never_takes_the_removed_number(self):
        for other in (lambda board: board.set_text("p001", "caption", "설명"), lambda board: board.move("p001", 1), lambda board: board.add_paths([path_of(9)]), lambda board: board.confirm("p001", True)):
            board = new_board(3)
            board.remove("p003")
            other(board)
            self.assertIsNone(board.view()["undo"])
            self.assertEqual(board.undo_remove(), "refused")
        board = new_board(3)
        board.remove("p003")
        board.add_paths([path_of(9)])
        self.assertEqual([photo.photo_id for photo in board.manifest.photos], ["p001", "p002", "p004"], "지운 번호를 새 사진이 물려받지 않는다")

    def test_removing_clears_that_photos_errors_and_notes_only(self):
        board = new_board(2)
        board.set_text("p001", "user_subject", "가" * 61)
        board.set_text("p002", "user_subject", "가" * 61)
        board.remove("p001")
        self.assertEqual(board.error_of("p001", "user_subject"), "")
        self.assertNotEqual(board.error_of("p002", "user_subject"), "")
        self.assertEqual(board.remove("p001"), "refused")


class FilesAtAddTest(unittest.TestCase):
    """검증 S T-1 — 사진을 넣을 때·다시 찾을 때도 읽기 전에 링크·내려받지 않은 파일·폴더·없음을 거르고, 걸리면 이미지 읽기(`judge`)를 한 번도 부르지 않는다."""
    STATES = ("link", "cloud", "not_file", "missing")

    def test_a_file_the_light_check_refuses_is_never_read_and_goes_to_the_rejected_list_with_its_fixed_reason(self):
        for state in self.STATES:
            with self.subTest(state=state):
                board = new_board(0, states={path_of(1): state})
                self.assertEqual(board.add_paths([path_of(1)]), (0, 1))
                self.assertEqual(board.provider.calls, ["inspect"], "읽기(judge)는 부르지 않았다")
                self.assertEqual(board.count, 0)
                self.assertEqual(board.rejected[0].reason, T[rules.BADGE_KEY[state]])
                self.assertEqual(board.rejected[0].name, f"{FILE_STEM}-01.jpg")

    def test_a_good_file_is_inspected_first_and_then_read_once(self):
        board = new_board()
        self.assertEqual(board.add_paths([path_of(1)]), (1, 0))
        self.assertEqual(board.provider.calls, ["inspect", "judge"])

    def test_a_mixed_choice_reads_only_the_good_files_in_order(self):
        board = new_board(0, states={path_of(2): "link", path_of(4): "cloud", path_of(5): "missing"})
        self.assertEqual(board.add_paths([path_of(number) for number in range(1, 6)]), (2, 3))
        self.assertEqual(board.provider.calls, ["inspect", "judge", "inspect", "inspect", "judge", "inspect", "inspect"], "사진마다 읽기 전에 점검 — 걸린 파일은 점검에서 끝난다")
        self.assertEqual([photo.local_path for photo in board.manifest.photos], [path_of(1), path_of(3)])
        self.assertEqual([item.reason for item in board.rejected], [T["pho_file_link"], T["pho_file_cloud"], T["pho_file_missing"]])

    def test_relinking_to_a_refused_file_refuses_without_reading_and_keeps_the_old_path(self):
        for state in self.STATES:
            with self.subTest(state=state):
                board = new_board(1)
                board.provider.calls.clear()
                board.provider.states[path_of(9)] = state
                self.assertEqual(board.relink("p001", path_of(9)), "refused")
                self.assertEqual(board.provider.calls, ["inspect"])
                self.assertEqual(board.photo("p001").local_path, path_of(1))
                self.assertEqual(board.view()["notice"]["text"], T[rules.BADGE_KEY[state]])
        board = new_board(1)
        board.provider.calls.clear()
        self.assertEqual(board.relink("p001", path_of(9)), "ok")
        self.assertEqual(board.provider.calls, ["inspect", "judge"])

    def test_a_crashing_light_check_only_loses_that_file_and_nothing_is_read(self):
        board = new_board()
        board.provider.fail.add("inspect")
        self.assertEqual(board.add_paths([path_of(1)]), (0, 1))
        self.assertEqual(board.rejected[0].reason, T["img_local_unreadable"])
        self.assertEqual(board.provider.calls, ["inspect"])
        board = new_board(1)
        board.provider.calls.clear()
        board.provider.fail.add("inspect")
        self.assertEqual(board.relink("p001", path_of(9)), "refused")
        self.assertEqual(board.provider.calls, ["inspect"])


class ManyFilesTest(unittest.TestCase):
    """검증 S T-2 — 파일을 아주 많이(수백~수천 개) 골라도 느려지지 않는다. 사진이 한도(30장)에 차면 남은 파일은 읽지도 판정하지도 않고 개수만 세고, 못 넣은 파일 목록은 처음 `MAX_REJECTED_ROWS`(10)줄까지만 이름을 보이고 나머지는 '외 N개' 한두 줄로 합친다
    (옛 구현은 줄이 고른 수만큼이라 화면이 장수의 제곱으로 느려졌다 — 100개 0.8초·300개 5.9초·1000개 70초)."""
    FULL = "사진은 30장까지만 넣을 수 있어요."

    @staticmethod
    def reference(board, paths):
        """옛 구현 — 고른 파일을 하나씩 모두 `_try_add` 로 넣어 보고 못 넣은 것을 전부 모은다 → `(넣은 수, 못 넣은 파일 전부)`."""
        added, rejected = 0, []
        for path in [item for item in (paths or ()) if isinstance(item, str) and item]:
            reason = board._try_add(path)
            if reason:
                rejected.append(pv.Rejected(rules.short_name(path), reason))
            else:
                added += 1
        return added, rejected

    def test_three_thousand_files_take_under_a_second_and_only_the_thirty_that_fit_are_ever_read(self):
        board = new_board()
        paths = [path_of(number) for number in range(1, 3001)]
        started = time.perf_counter()
        result = board.add_paths(paths)
        seconds = time.perf_counter() - started
        self.assertEqual(result, (30, 2970))
        self.assertLess(seconds, 1.0, f"3000개를 고르는 데 {seconds:.2f}초")
        self.assertEqual(board.provider.calls, ["inspect", "judge"] * 30, "31번째부터는 점검도 읽기도 하지 않았다")
        self.assertEqual([item.name for item in board.rejected], [f"{FILE_STEM}-{number}.jpg" for number in range(31, 41)])
        self.assertEqual({item.reason for item in board.rejected}, {self.FULL})
        self.assertEqual(board.rejected_more, pv.RejectedMore(over=2960, other=0))
        shown = board.view()["rejected"]
        self.assertEqual(len(shown["rows"]), pv.MAX_REJECTED_ROWS)
        self.assertEqual([line["text"] for line in shown["more"]], ["외 2960개는 사진을 30장까지만 넣을 수 있어서 넣지 못했어요."])
        self.assertEqual([line["a11y"] for line in shown["more"]], [line["text"] for line in shown["more"]])
        self.assertEqual(board.view()["notice"], {"level": "warn", "text": "사진 30장을 넣었어요. 2970개는 넣지 못했어요 — 아래 ‘넣지 못한 파일’ 에서 이유를 확인해 주세요."})
        self.assertNotIn(f"{FILE_STEM}-100.jpg", dumped(board), "이름을 보이지 않은 파일은 어디에도 없다")
        self.assertNotIn(USER_DIR, dumped(board))

    def test_three_thousand_refused_files_are_also_fast_and_end_as_ten_rows_and_a_count(self):
        paths = [path_of(number) for number in range(1, 3001)]
        board = new_board(1)
        board.provider.states.update({path: "link" for path in paths[1:]})
        board.provider.calls.clear()
        started = time.perf_counter()
        result = board.add_paths(paths[1:])
        seconds = time.perf_counter() - started
        self.assertEqual(result, (0, 2999))
        self.assertLess(seconds, 1.0, f"거절될 파일 3000개를 고르는 데 {seconds:.2f}초")
        self.assertEqual(board.provider.calls.count("judge"), 0, "점검에서 걸린 파일은 읽지 않았다")
        self.assertEqual(len(board.rejected), pv.MAX_REJECTED_ROWS)
        self.assertEqual({item.reason for item in board.rejected}, {T["pho_file_link"]})
        self.assertEqual(board.rejected_more, pv.RejectedMore(over=0, other=2989))
        self.assertEqual([line["text"] for line in board.view()["rejected"]["more"]], ["외 2989개도 넣지 못했어요."])
        self.assertEqual(board.view()["notice"], {"level": "warn", "text": "고른 파일 2999개를 넣지 못했어요 — 아래 ‘넣지 못한 파일’ 에서 이유를 확인해 주세요."}, "하나도 못 넣었으면 앞의 '넣었어요' 안내는 이 안내로 바뀐다")

    def test_up_to_ten_rejected_files_are_all_listed_and_only_the_eleventh_on_is_counted(self):
        for refused in (9, 10, 11, 12):
            with self.subTest(refused=refused):
                paths = [path_of(number) for number in range(1, refused + 1)]
                board = new_board()
                board.provider.states.update({path: "cloud" for path in paths})
                self.assertEqual(board.add_paths(paths), (0, refused))
                self.assertEqual(len(board.rejected), min(refused, 10))
                self.assertEqual(board.rejected_more, pv.RejectedMore(0, max(0, refused - 10)))
                self.assertEqual(len(board.view()["rejected"]["more"]), 1 if refused > 10 else 0)
        for extra in (9, 10, 11, 12):                                                     # 한도에 차서 못 넣는 파일도 같다
            with self.subTest(over=extra):
                board = new_board(30)
                self.assertEqual(board.add_paths([path_of(number) for number in range(31, 31 + extra)]), (0, extra))
                self.assertEqual((len(board.rejected), board.rejected_more), (min(extra, 10), pv.RejectedMore(max(0, extra - 10), 0)))
        board = new_board(30)
        self.assertEqual(board.add_paths([path_of(31)]), (0, 1))
        self.assertEqual((len(board.rejected), board.view()["rejected"]["more"]), (1, []), "한 개면 옛 화면 그대로 — 줄 하나뿐")

    def test_both_count_lines_come_over_first_and_are_fixed_sentences_with_numbers_only(self):
        board = new_board(28)
        refused = [path_of(number, "gif") for number in range(1, 13)]                      # 지원하지 않는 형식 12개 → 이름 10줄 + 나머지 2개
        fits = [path_of(100), path_of(101)]                                                # 29·30번째 — 이제 가득 찬다
        over = [path_of(number) for number in range(200, 205)]                            # 한도를 넘는 5개 — 줄은 이미 10개라 개수만
        self.assertEqual(board.add_paths(refused + fits + over), (2, 17))
        self.assertEqual(board.count, 30)
        self.assertEqual([item.name for item in board.rejected], [f"{FILE_STEM}-{number:02d}.gif" for number in range(1, 11)])
        self.assertEqual({item.reason for item in board.rejected}, {"지원하지 않는 형식이에요. JPG·PNG·WebP 사진만 쓸 수 있어요"})
        self.assertEqual(board.rejected_more, pv.RejectedMore(over=5, other=2))
        lines = [line["text"] for line in board.view()["rejected"]["more"]]
        self.assertEqual(lines, ["외 5개는 사진을 30장까지만 넣을 수 있어서 넣지 못했어요.", "외 2개도 넣지 못했어요."])
        for text in lines:
            self.assertNotIn(FILE_STEM, text)
        self.assertNotIn(f"{FILE_STEM}-200.jpg", dumped(board))
        self.assertEqual(board.view()["notice"], {"level": "warn", "text": "사진 2장을 넣었어요. 17개는 넣지 못했어요 — 아래 ‘넣지 못한 파일’ 에서 이유를 확인해 주세요."})

    def test_the_outcome_equals_trying_every_file_one_by_one_for_many_mixed_choices(self):
        rng = random.Random(20261117)
        seen = {"over": 0, "other": 0, "both": 0, "started_full": 0, "plain": 0, "nothing_added": 0}
        for round_number in range(120):
            have = rng.choice([0, 0, 1, 5, 20, 27, 28, 29, 30])
            verdicts = {path_of(900 + number): R.Verdict(R.TOO_BIG, T["img_local_too_big"]) for number in range(5)}
            states = {path_of(800 + number): rng.choice(["link", "cloud", "missing", "not_file"]) for number in range(5)}
            fresh = [path_of(number) for number in range(100, 100 + rng.choice([0, 3, 12, 31, 45]))]
            bad = [path_of(number, "gif") for number in range(rng.choice([0, 3, 12, 25]))] + [path_of(900 + number) for number in range(rng.randint(0, 5))] + [path_of(800 + number) for number in range(rng.randint(0, 5))]
            repeat = [path_of(rng.randint(1, have)) for _ in range(rng.randint(0, 6))] if have else []
            repeat += rng.sample(fresh, min(3, len(fresh)))
            chosen = fresh + bad + repeat + ["", None, 7, "relative/x.jpg"]
            rng.shuffle(chosen)
            new, old = new_board(have, verdicts=verdicts), new_board(have, verdicts=verdicts)
            new.provider.states.update(states)
            old.provider.states.update(states)
            result = new.add_paths(chosen)
            added, everything = self.reference(old, chosen)
            label = (round_number, have, len(chosen))
            self.assertEqual(result, (added, len(everything)), label)
            self.assertEqual(new.manifest, old.manifest, label)
            self.assertEqual(new.states, old.states, label)
            self.assertEqual(list(new.rejected), everything[:pv.MAX_REJECTED_ROWS], label)
            tail = everything[pv.MAX_REJECTED_ROWS:]
            tail_over = sum(1 for item in tail if item.reason == self.FULL)
            self.assertEqual(new.rejected_more, pv.RejectedMore(tail_over, len(tail) - tail_over), label)
            expected = ("info", T["pho_added"].format(n=added)) if not everything else (("warn", T["pho_added_some"].format(n=added, m=len(everything))) if added else ("warn", T["pho_added_none"].format(m=len(everything))))
            self.assertEqual(new.notice, expected, label)
            seen["over"] += tail_over > 0
            seen["other"] += len(tail) - tail_over > 0
            seen["both"] += tail_over > 0 and len(tail) - tail_over > 0
            seen["started_full"] += have == 30
            seen["plain"] += not tail
            seen["nothing_added"] += added == 0
        for name, number in seen.items():
            self.assertGreaterEqual(number, 3, f"무작위 선택이 '{name}' 경우를 충분히 지나지 않았다 {seen}")

    def test_a_full_board_reads_nothing_however_many_files_are_chosen(self):
        board = new_board(30)
        board.provider.calls.clear()
        self.assertEqual(board.add_paths([path_of(number) for number in range(31, 3031)]), (0, 3000))
        self.assertEqual(board.provider.calls, [])
        self.assertEqual((len(board.rejected), board.rejected_more), (10, pv.RejectedMore(over=2990, other=0)))
        self.assertEqual(board._try_add(path_of(99)), self.FULL, "한 파일씩 넣는 길도 가득 찼으면 같은 문장으로 거절한다")
        self.assertEqual(board.provider.calls, [])

    def test_the_counts_go_away_with_the_list_by_clear_rejected_a_new_choice_close_and_clear(self):
        def crowded():
            board = new_board()
            board.provider.states.update({path_of(number): "link" for number in range(1, 16)})
            board.add_paths([path_of(number) for number in range(1, 16)])
            self.assertEqual(board.rejected_more, pv.RejectedMore(0, 5))
            return board

        gone = ((), pv.RejectedMore())
        board = crowded()
        board.clear_rejected()
        self.assertEqual((board.rejected, board.rejected_more, board.view()["rejected"]), (*gone, None))
        board = crowded()
        board.add_paths([path_of(50)])
        self.assertEqual((board.rejected, board.rejected_more), gone, "다음 선택이 앞 선택의 목록과 개수를 바꾼다")
        board = crowded()
        board.open()
        board.close()
        self.assertEqual((board.rejected, board.rejected_more), gone)
        board = crowded()
        board.clear()
        self.assertEqual((board.rejected, board.rejected_more), gone)


class RelinkAndUndoGapsTest(unittest.TestCase):
    """검증 S T-3 — 변이 시험이 찾은 시험의 틈 둘(PV21·PV20)을 메운다."""

    def test_relinking_to_a_file_the_reader_refuses_is_refused_with_its_reason_and_changes_nothing(self):
        verdicts = {"not_image": R.Verdict(R.NOT_IMAGE, T["img_local_not_image"]), "too_big": R.Verdict(R.TOO_BIG, T["img_local_too_big"]), "unsupported": R.Verdict(R.UNSUPPORTED, T["img_local_unsupported"]),
                    "missing": R.Verdict(R.MISSING, T["img_local_missing"]), "silent": R.Verdict(R.UNREADABLE, "")}
        for label, verdict in verdicts.items():
            with self.subTest(label=label):
                board = new_board(1, verdicts={path_of(9): verdict})
                before = (board.manifest, dict(board.states))
                self.assertEqual(board.relink("p001", path_of(9)), "refused")
                self.assertEqual(board.view()["notice"], {"level": "error", "text": verdict.message or T["img_local_unreadable"]}, "읽기 도구의 판정 문장이 그대로 보이고 말이 없으면 고정 안내문")
                self.assertEqual((board.manifest, board.states), before, "아무것도 바뀌지 않았다")
                self.assertEqual(board.photo("p001").local_path, path_of(1))
        good = new_board(1, verdicts={path_of(9): R.Verdict(R.OK, "", "", 1200, 800, "png")})
        self.assertEqual(good.relink("p001", path_of(9)), "ok")
        state = good.states["p001"]
        self.assertEqual((good.photo("p001").local_path, state.width, state.height, state.format, state.verified), (path_of(9), 1200, 800, "png", True), "읽어 본 크기·형식이 상태에 담긴다")

    def test_undoing_a_removal_reads_the_file_again_so_the_returned_row_shows_what_is_true_now(self):
        board = new_board(3)
        self.assertEqual(board.remove("p002"), "ok")
        self.assertNotIn("p002", board.states, "지우면 그 사진의 파일 상태도 버린다")
        board.provider.states[path_of(2)] = "missing"                                   # 지운 사이에 파일이 없어졌다
        board.provider.calls.clear()
        self.assertEqual(board.undo_remove(), "ok")
        self.assertEqual(board.provider.calls, ["check"], "되돌리면 파일 상태를 다시 읽는다")
        self.assertEqual(board.states["p002"].state, "missing")
        file_view = row_of(board, "p002")["file"]
        self.assertEqual((file_view["state"], file_view["badge"]), ("missing", "파일 없음"))
        again = new_board(2)
        again.remove("p002")
        again.undo_remove()
        self.assertTrue(again.states["p002"].ok and again.states["p002"].verified, "그대로면 '파일 있음'으로 돌아온다")
        self.assertEqual(row_of(again, "p002")["file"]["state"], "ok")


class ReviewFixesTest(unittest.TestCase):
    """검증 Q(2단계 재검증)의 고침 — N-1 문구·N-4 닫기 경고·N-5 넣지 못한 파일 안내·N-9(f) 옮기기 입력·N-7 시험 틈(다시 찾기·자리 정하기 펼침)."""
    SRC = ROOT / "src" / "chanceblog_desktop"

    def test_the_three_texts_say_the_confirmed_photos_are_used_in_the_draft_now_that_stage_three_connects_them(self):
        """검증 Q N-1 — 2단계 수정은 초안 연결이 없는 동안 세 문구를 '다음 단계에서 열려요' 로 적어 두었다. 3단계(초안 연결)가 열려 세 문구는 사실이 되는 원래 글로 되돌아와 있어야 한다."""
        self.assertEqual(photo_text.STAGE3_RESTORE_KEYS, ("pho_intro", "pho_all_ask", "pho_confirm"))
        truth = {"pho_intro": "초안에 쓰여요", "pho_all_ask": "초안에 쓰여요", "pho_confirm": "초안에 써요"}
        for key in photo_text.STAGE3_RESTORE_KEYS:
            self.assertIn(truth[key], T[key], key)
            self.assertNotIn("다음 단계", T[key], key)
        self.assertEqual(sorted(key for key, value in photo_text.PHOTO_T.items() if "다음 단계" in value), [], "3단계 뒤에는 '다음 단계에서 열려요' 문구가 남지 않는다")

    def test_the_stage_three_connection_that_hands_the_confirmed_photos_to_a_draft_exists_so_the_texts_may_say_it(self):
        pattern = re.compile(r"(?<![\w])draft_inputs\(")
        users = [path.relative_to(self.SRC).as_posix() for path in sorted(self.SRC.rglob("*.py")) if path.name != "photo_manifest.py" and pattern.search(path.read_text(encoding="utf-8"))]
        self.assertEqual(users, ["ui/core/drafts_view.py"], "3단계는 확인한 사진을 초안으로 뽑는 연결을 `drafts_view` 에 두었다 — 이 연결이 없어지면 위 세 문구를 다시 '다음 단계에서 열려요' 로 바꿔야 한다(검증 Q N-1)")

    def test_the_close_warning_names_the_photo_and_the_field_and_says_what_to_do_whatever_the_reason(self):
        board = new_board(4)
        self.assertEqual(board.set_text("p002", "user_note", "가" * 301), "invalid")
        self.assertEqual(board.close(), pv.CLOSE_WARNED)
        self.assertEqual(board.view()["notice"], {"level": "warn", "text": "반영하지 못한 글이 있어요(사진 2 한마디 메모). 고치거나 줄여 주세요. 그대로 한 번 더 닫기를 누르면 그 글은 버리고 닫아요."})
        self.assertNotIn("한도", board.view()["notice"]["text"], "한도를 넘긴 글만이 아니다 — 금지된 글도 같은 경고다")
        for name, shown in (("user_subject", "대상"), ("user_note", "한마디 메모"), ("caption", "설명 글")):
            single = new_board(1)
            single.set_text("p001", name, "나" * 400)
            single.close()
            self.assertIn(f"(사진 1 {shown})", single.view()["notice"]["text"], name)
        for number, name in ((1, "user_subject"), (1, "user_note"), (2, "caption"), (3, "user_note"), (4, "user_subject")):
            board.set_text(f"p00{number}", name, "나" * 400)
        board.close_warned = False
        self.assertEqual(board.close(), pv.CLOSE_WARNED)
        self.assertIn("(사진 1 대상, 사진 1 한마디 메모, 사진 2 한마디 메모 외 3곳)", board.view()["notice"]["text"], "많으면 처음 세 곳과 개수 — 사진 순서, 한 사진 안에서는 대상·메모·설명 글 순서")
        self.assertEqual(board.close(), "closed", "그대로 한 번 더 누르면 닫는다")
        self.assertEqual(board.errors, {})

    def test_the_close_warning_has_no_typed_text_and_no_path_and_a_forbidden_text_gets_the_same_warning(self):
        marker = "UNIQ-TYPED-marker-77"
        board = new_board(2)
        forbidden = marker + " 상위노출 보장"
        self.assertEqual(board.set_text("p001", "user_note", forbidden), "invalid", "금지된 글은 한도와 상관없이 반영하지 않는다")
        self.assertEqual(board.close(), pv.CLOSE_WARNED)
        shown = board.view()["notice"]["text"]
        self.assertIn("(사진 1 한마디 메모)", shown)
        for needle in (marker, USER_DIR, FILE_STEM, "상위노출"):
            self.assertNotIn(needle, shown)
        self.assertNotIn(marker, dumped(board))

    def test_a_choice_with_files_that_could_not_be_added_says_so_in_the_status_line_with_how_many_and_where_to_look(self):
        board = new_board()
        self.assertEqual(board.add_paths([path_of(1), path_of(2, "gif"), "relative/a.jpg"]), (1, 2))
        self.assertEqual(board.view()["notice"], {"level": "warn", "text": "사진 1장을 넣었어요. 2개는 넣지 못했어요 — 아래 ‘넣지 못한 파일’ 에서 이유를 확인해 주세요."})
        self.assertEqual(board.add_paths([path_of(3, "bmp")]), (0, 1))
        self.assertEqual(board.view()["notice"], {"level": "warn", "text": "고른 파일 1개를 넣지 못했어요 — 아래 ‘넣지 못한 파일’ 에서 이유를 확인해 주세요."}, "앞의 '넣었어요' 안내는 이 안내로 바뀐다")
        self.assertEqual(board.add_paths([path_of(4)]), (1, 0))
        self.assertEqual(board.view()["notice"], {"level": "info", "text": "사진 1장을 넣었어요."}, "다 넣었으면 지금과 같다")
        before = board.view()["notice"]
        self.assertEqual(board.add_paths([]), (0, 0))
        self.assertEqual(board.view()["notice"], before, "고르지 않았으면 아무것도 바뀌지 않는다")
        for text in (T["pho_added_some"], T["pho_added_none"]):
            self.assertNotIn(FILE_STEM, text)

    def test_moving_with_something_that_is_not_one_up_or_down_is_refused_before_any_arithmetic(self):
        board = new_board(3)
        before = (board.manifest, board.undo)
        for delta in (None, 1.0, "1", True, False, [1], (1,)):
            with self.subTest(delta=repr(delta)):
                self.assertEqual(board.move("p002", delta), "refused")
                self.assertEqual((board.manifest, board.undo), before)
                self.assertEqual(board.view()["notice"], {"level": "error", "text": "그 값은 쓸 수 없어요."})
        self.assertEqual((board.move("p002", 0), board.move("p002", 2), board.move("p002", -2)), ("edge", "edge", "edge"), "정수인데 한 칸이 아니면 예전처럼 '더 옮길 수 없어요'")
        self.assertEqual(board.move("p002", -1), "ok")
        self.assertEqual(board.move("p009", None), "refused", "없는 사진이 먼저 거절된다")
        self.assertEqual(board.view()["notice"]["text"], "그 사진을 찾을 수 없어요.")

    def test_relinking_to_the_same_location_after_the_file_came_back_refreshes_the_state_instead_of_calling_it_a_duplicate(self):
        board = new_board(2)
        board.provider.states[path_of(1)] = "missing"
        board.refresh_files()
        self.assertEqual(board.states["p001"].state, "missing")
        del board.provider.states[path_of(1)]                                            # 파일이 돌아왔다 — 가장 흔한 길: 같은 곳을 다시 고른다
        self.assertEqual(board.relink("p001", path_of(1)), "unchanged")
        self.assertEqual(board.states["p001"].state, "ok")
        self.assertEqual(board.view()["notice"], {"level": "info", "text": "사진 파일을 다시 연결했어요."})
        self.assertEqual(board.relink("p001", path_of(2)), "refused", "다른 사진이 쓰는 위치는 여전히 중복이다")
        self.assertEqual(board.view()["notice"]["text"], "이미 넣은 사진이에요.")

    def test_the_place_part_opens_by_itself_when_any_of_its_values_is_set_including_only_a_caption(self):
        cases = {"아무것도 없음": (lambda board: None, False), "설명 글만": (lambda board: board.set_text("p001", "caption", "기본 반찬"), True),
                 "들어갈 곳만": (lambda board: board.set_section("p001", "도입"), True), "자리만": (lambda board: board.set_placement("p001", "top"), True)}
        for label, (act, opened) in cases.items():
            with self.subTest(label=label):
                board = new_board(1)
                act(board)
                self.assertEqual(row_of(board)["place"]["open"], opened)


class FilesAndRelinkTest(unittest.TestCase):
    def test_the_file_state_badges_in_the_row(self):
        board = new_board(4, states={path_of(2): "missing", path_of(3): "link", path_of(4): "cloud"})
        board.refresh_files()
        badges = [(row["file"]["state"], row["file"]["badge"], row["file"]["relink"], row["file"]["tone"]) for row in board.view()["rows"]]
        self.assertEqual(badges, [("ok", "파일 있음 · 640×480", False, "ok"), ("missing", "파일 없음", True, "warn"), ("link", "링크라서 쓰지 않아요", True, "warn"), ("cloud", "내려받지 않은 파일이에요", False, "warn")])
        self.assertTrue(all(row["file"]["a11y"].startswith(f"사진 {row['number']} 파일 상태") for row in board.view()["rows"]))

    def test_a_crashing_check_leaves_the_states_unknown_and_tells_the_user(self):
        board = new_board(1)
        board.provider.fail.add("check")
        self.assertEqual(board.refresh_files(), "failed")
        self.assertEqual(board.view()["notice"]["level"], "error")
        self.assertEqual(row_of(board)["file"]["badge"], "아직 확인하지 않았어요")
        self.assertEqual(board.open(), board.generation)
        self.assertTrue(board.is_open)

    def test_a_big_png_keeps_working_but_the_row_says_no_preview(self):
        board = new_board(verdicts={path_of(1, "png"): R.Verdict(R.OK, "", "", 12_000, 12_000, "png"), path_of(2): R.Verdict(R.OK, "", "", 12_000, 12_000, "jpeg")})
        board.add_paths([path_of(1, "png"), path_of(2)])
        rows = board.view()["rows"]
        self.assertEqual([row["preview"]["blocked"] for row in rows], [True, False])
        self.assertEqual(rows[0]["preview"]["blocked_text"], "너무 커서 미리보기를 못 만들어요")
        self.assertEqual(rows[0]["file"]["state"], "ok", "사진은 그대로 쓸 수 있다")

    def test_relinking_checks_the_new_file_and_resets_the_confirmation(self):
        board = new_board(2, states={path_of(1): "missing"})
        board.refresh_files()
        board.confirm("p001", True)
        self.assertEqual(board.relink("p001", path_of(1, "png")), "ok")
        self.assertEqual(board.photo("p001").local_path, path_of(1, "png"))
        self.assertFalse(board.photo("p001").confirmed_by_user)
        self.assertEqual(row_of(board)["file"]["state"], "ok")
        self.assertEqual(board.view()["notice"]["text"], "사진 파일을 다시 연결했어요.")
        self.assertEqual(board.relink("p001", path_of(2)), "refused", "다른 사진이 이미 쓰는 파일")
        self.assertEqual(board.view()["notice"]["text"], "이미 넣은 사진이에요.")
        self.assertEqual(board.relink("p001", "relative.jpg"), "refused")
        self.assertEqual(board.relink("p001", path_of(5, "gif")), "refused")
        self.assertEqual(board.relink("p001", ""), "cancelled")
        self.assertEqual(board.relink("p001", None), "cancelled")
        self.assertEqual(board.relink("p009", path_of(7)), "refused")
        self.assertEqual(board.photo("p001").local_path, path_of(1, "png"))

    def test_the_view_never_carries_a_path_only_the_file_name_and_the_preview_reader_gets_it_separately(self):
        board = new_board(2)
        board.set_text("p001", "user_note", "메모")
        shown = dumped(board) + repr(board.view()) + repr(board.card())
        for marker in (USER_DIR, "C:/", "C:\\", "Pictures", "/Users/"):
            self.assertNotIn(marker, shown)
        self.assertEqual(row_of(board)["file_name"], f"{FILE_STEM}-01.jpg")
        self.assertEqual(board.local_path("p001"), path_of(1), "미리보기를 읽는 화면 층만 부른다")
        self.assertEqual(board.local_path("p009"), "")
        self.assertNotIn(USER_DIR, repr(vars(board)) + repr(board.states) + repr(board.manifest))


class ListsAndCloseTest(unittest.TestCase):
    def test_types_and_settings_can_be_added_and_removed_but_not_what_photos_use_or_the_protected_type(self):
        board = new_board(1)
        self.assertEqual(board.add_type("테이블 위"), "ok")
        self.assertIn("테이블 위", board.types)
        self.assertEqual(board.add_type("테이블 위"), "invalid")
        self.assertEqual(board.view()["lists"]["notice"]["text"], "이미 있는 이름이에요.")
        self.assertEqual(board.add_type("간판"), "invalid")
        self.assertEqual(board.add_type("  "), "invalid")
        self.assertEqual(board.add_type("가" * 21), "invalid")
        self.assertEqual(board.add_type(scan_samples.google()), "invalid")
        self.assertEqual(board.add_type(None), "invalid")
        self.assertEqual(board.set_type("p001", "테이블 위"), "ok", "더한 종류를 쓸 수 있다")
        self.assertEqual(board.remove_type("테이블 위"), "refused")
        self.assertEqual(board.view()["lists"]["notice"]["text"], "사진에서 쓰고 있어서 지울 수 없어요.")
        board.set_type("p001", "간판")
        self.assertEqual(board.remove_type("테이블 위"), "ok")
        self.assertEqual(board.remove_type("기타"), "refused")
        self.assertEqual(board.view()["lists"]["notice"]["text"], "‘기타’ 는 지울 수 없어요.")
        self.assertEqual(board.remove_type("없는 종류"), "refused")
        self.assertEqual(board.add_setting("발코니"), "ok")
        self.assertEqual(board.set_setting("p001", "발코니"), "ok")
        self.assertEqual(board.remove_setting("발코니"), "refused")
        board.set_setting("p001", "")
        self.assertEqual(board.remove_setting("발코니"), "ok")
        self.assertEqual(board.add_setting("테라스"), "invalid")

    def test_a_list_holds_twenty_names(self):
        board = new_board()
        for number in range(rules.MAX_LIST_ITEMS - len(board.types)):
            self.assertEqual(board.add_type(f"종류 {number}"), "ok")
        self.assertEqual(len(board.types), 20)
        self.assertEqual(board.add_type("하나 더"), "invalid")
        self.assertEqual(board.view()["lists"]["notice"]["text"], "목록에는 20개까지 둘 수 있어요.")

    def test_the_lists_view_marks_what_can_be_removed_and_clearing_keeps_the_edited_lists(self):
        board = new_board(1)
        board.set_type("p001", "간판")
        board.set_setting("p001", "야경")
        lists = board.view()["lists"]
        removable = {item["name"]: item["removable"] for item in lists["types"]["items"]}
        self.assertFalse(removable["간판"] and removable["기타"])
        self.assertTrue(removable["메뉴판"])
        self.assertFalse(removable["기타"])
        self.assertFalse({item["name"]: item["removable"] for item in lists["settings"]["items"]}["야경"])
        board.add_type("내가 더한 종류")
        board.clear()
        self.assertIn("내가 더한 종류", board.types, "목록 고침은 앱이 사는 동안 그대로다")
        self.assertEqual(board.count, 0)

    def test_closing_warns_once_about_a_rejected_text_and_then_closes_and_shutdown_never_warns(self):
        board = new_board(1)
        board.open()
        board.set_text("p001", "user_subject", "가" * 61)
        self.assertEqual(board.close(), pv.CLOSE_WARNED)
        self.assertTrue(board.is_open)
        self.assertIn("그 글은 버리고 닫아요", board.view()["notice"]["text"])
        self.assertEqual(board.close(), "closed")
        self.assertFalse(board.is_open)
        self.assertEqual(board.error_of("p001", "user_subject"), "")
        board.open()
        board.set_text("p001", "user_subject", "가" * 61)
        self.assertEqual(board.shutdown(), "closed")
        self.assertFalse(board.is_open)
        clean = new_board(1)
        clean.open()
        self.assertEqual(clean.close(), "closed")

    def test_closing_clears_the_transient_parts_but_keeps_the_photos(self):
        board = new_board(2)
        board.open()
        board.add_paths([path_of(3, "gif")])
        board.remove("p002")
        board.ask_confirm_all()
        board.close()
        view = board.view()
        self.assertEqual((view["rejected"], view["undo"], view["confirm_ask"], view["notice"]), (None, None, None, None))
        self.assertEqual(board.count, 1)

    def test_the_board_is_cleared_for_a_new_draft(self):
        board = new_board(3)
        board.confirm("p001", True)
        board.open()
        generation = board.generation
        board.clear()
        self.assertEqual((board.count, board.is_open, board.confirmed_count, board.rejected, board.errors), (0, False, 0, (), {}))
        self.assertGreater(board.generation, generation)
        board.add_paths([path_of(1)])
        self.assertEqual(board.manifest.photos[0].photo_id, "p001", "새 초안은 번호를 처음부터 센다")


class ViewTest(unittest.TestCase):
    def test_the_view_of_an_empty_board(self):
        view = new_board().view()
        self.assertEqual((view["title"], view["count"]["text"], view["empty"]), ("사진 정리", "사진 0장 · 확인 0/0", T["pho_empty"]))
        self.assertEqual(view["rows"], [])
        self.assertTrue(view["add"]["enabled"])
        self.assertFalse(view["confirm_all"]["enabled"])
        self.assertEqual(view["full"], "")
        self.assertIsNone(view["undo"])
        self.assertIn("30장", view["limits"])
        self.assertIn("60자", view["limits"])
        self.assertIn("300자", view["limits"])
        self.assertIn("100자", view["limits"])
        self.assertIn("밖으로 보내지 않아요", view["intro"])

    def test_a_row_has_everything_the_screen_draws_and_the_inputs_are_never_folded(self):
        board = new_board(2)
        board.set_type("p001", "간판")
        board.set_setting("p001", "야경")
        row = row_of(board)
        self.assertEqual(set(row), {"photo_id", "number", "label", "file_name", "a11y", "type", "setting", "subject", "note", "caption", "place", "confirmed", "confirm", "changed_note", "uncertain", "file", "preview", "up", "down", "remove"})
        self.assertEqual(row["type"]["choices"], list(rules.TYPES))
        self.assertEqual([value for value, _text in row["setting"]["choices"]], ["", *rules.SETTINGS])
        self.assertEqual(row["setting"]["choices"][0], ("", "정하지 않음"))
        self.assertEqual((row["type"]["value"], row["setting"]["value"]), ("간판", "야경"))
        self.assertEqual(row["place"]["section"]["value"], "도입")
        self.assertFalse(row["place"]["open"], "종류가 정한 기본 들어갈 곳(도입)은 자리 정하기를 펼치지 않는다 — 접힌 단추의 한 줄 요약뿐이다(POLISH-1 M-2, 옛 시험은 펼친다고 못박았다)")
        self.assertEqual((row["place"]["open_text"], row["place"]["close_text"]), ("들어갈 곳: 도입 ▸", "자리 정하기 ▾"))
        self.assertFalse(row_of(board, "p002")["place"]["open"])
        self.assertEqual(row_of(board, "p002")["place"]["open_text"], "자리 정하기 ▸", "들어갈 곳이 없으면 요약 없이 처음 글")
        self.assertEqual(row["confirm"]["text"], "확인했어요 — 이 내용을 초안에 써요")
        self.assertIn("사진 1, 종류 간판", row["a11y"])
        for key in ("type", "setting", "subject", "note", "caption"):
            self.assertIn("사진 1", row[key]["a11y"], key)
        self.assertEqual(row["place"]["nth"]["visible"], False)
        board.set_placement("p001", "after_paragraph", 3)
        place = row_of(board)["place"]
        self.assertEqual((place["nth"]["visible"], place["nth"]["value"], place["nth"]["text"]), (True, 3, "3번째"))

    def test_a_custom_type_or_setting_the_photo_already_has_stays_in_its_choices(self):
        board = new_board(1)
        board.add_type("임시 종류")
        board.set_type("p001", "임시 종류")
        board.types.remove("임시 종류")                              # 목록에서 사라져도(코드로) 사진이 가진 종류는 선택지에 남는다
        self.assertIn("임시 종류", row_of(board)["type"]["choices"])

    def test_the_card_for_the_draft_screen(self):
        board = new_board()
        card = board.card()
        self.assertEqual((card["has"], card["count"], card["button"], card["unsaved"]), (False, "넣은 사진이 없어요", "사진 넣기", ""))
        board.add_paths([path_of(1), path_of(2)])
        board.confirm("p001", True)
        card = board.card()
        self.assertEqual((card["has"], card["count"], card["button"]), (True, "사진 2장 · 확인 1/2", "사진 정리 열기"))
        self.assertEqual((card["unsaved"], card["trash"]), ("", None), "사진을 넣었다고 저장 안내를 보이지는 않는다 — 고쳤는데 저장 안 했을 때만(3단계)")
        self.assertEqual(board.card(unsaved=True)["unsaved"], "사진 정보를 고쳤어요. 초안을 저장해야 사진 정보도 함께 저장돼요.")
        trash = board.card(trash=True)["trash"]
        self.assertEqual((trash["text"], trash["restore"], trash["clear"]), ("지운 초안의 사진 정보를 되돌릴 사본으로 남겨 뒀어요. 사진 파일은 그대로 있어요.", "사진 정보 되돌리기", "사진 정보 사본 비우기"))
        self.assertIn("밖으로 보내지 않아요", card["hint"])
        self.assertEqual(card["row_title"], "사진 넣기(선택)")


def engine(number, topic, keyword, channel="naver_a"):
    return ucd.build_candidate(number, topic, channel, "top", keywords=(keyword, "예시 보조 낱말"), status="NEW")


class DraftsControllerTest(unittest.TestCase):
    ROW = engine(901, "예시 후보 가 — 분야를 알 수 없는 안내", "예시 낱말 가")

    def made(self, saving=False):
        controller = dv.DraftsController(drafts.FakeDraftsProvider(lambda: [self.ROW], saving=saving), jobs.JobRunner())
        controller.open_target(drafts.DraftTarget(self.ROW.candidate_id, self.ROW.topic, self.ROW.channel, "예시 블로그 가", safety.assess(self.ROW).stop, True))
        results = {}
        status, job = controller.start_make(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        job.join(30)
        controller.apply_made(results["ok"])
        return controller

    def test_the_controller_has_a_board_and_the_views_carry_the_card_without_changing_anything_else(self):
        controller = self.made()
        self.assertIsInstance(controller.photos, pv.PhotoBoard)
        normal = controller.view()["normal"]
        self.assertEqual(set(normal["side"]), {"inspect", "garbage", "keywords", "tags", "category", "summary", "photos", "shorts", "image", "checks"})
        self.assertEqual(normal["side"]["photos"], controller.photos_card())
        self.assertEqual(normal["options"]["photos"], controller.photos_card())
        self.assertEqual({key: value for key, value in normal["side"]["photos"].items() if key not in ("remake", "request", "preview")}, controller.photos.card(), "컨트롤러의 카드는 사진 카드에 '다시 만들기 안내'·'크루 요청'·'미리보기 문서 저장' 세 칸만 더한다")
        self.assertEqual(normal["side"]["photos"]["remake"], "", "사진을 안 만졌으면 안내가 없다")
        self.assertEqual(set(normal["options"]) - {"photos"}, {"open", "toggle", "title", "note", "blog_title", "blogs", "type_title", "types", "fields", "apply", "pending", "pending_text"})      # 의도적 갱신(단일 스텝 글쓰기): 고정 레퍼런스 고르기 줄·참고 URL 칸은 늘 보이는 `reference` 카드로 옮겼다
        self.assertEqual(normal["reference"]["field"]["name"], "urls")
        self.assertEqual(normal["reference"]["ref_links"], controller._ref_links())
        self.assertEqual(normal["side"]["photos"]["count"], "넣은 사진이 없어요")

    def test_making_and_remaking_a_draft_does_not_touch_the_photos_and_having_none_changes_nothing(self):
        controller = self.made()
        title, body = controller.title, controller.body
        controller.photos.add_paths([path_of(1), path_of(2)])
        controller.photos.confirm("p001", True)
        self.assertEqual(controller.title, title)
        self.assertEqual(controller.body, body, "사진을 넣어도 글은 그대로다(초안 연결은 3단계)")
        results = {}
        status, job = controller.start_make(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        job.join(30)
        controller.apply_made(results["ok"])
        self.assertEqual(controller.photos.count, 2, "다시 만들어도 사진 목록은 남는다")
        self.assertFalse(controller.text_unsaved(), "사진을 넣어도 글은 안 바뀌었다 — 다시 만들기 확인은 글만 본다")
        self.assertIsNone(controller.regen_dialog(), "다시 만들어도 사진 정보는 그대로라 묻지 않는다")
        self.assertTrue(controller.photos_unsaved() and controller.has_unsaved(), "사진 정보를 고쳤다(저장 전)")
        self.assertEqual(controller.save_state(), self.made().save_state())

    def test_a_made_draft_is_the_same_with_or_without_photo_operations(self):
        """사진이 없으면 초안 만들기·저장 상태·화면 뷰모델이 지금과 같고, 사진을 넣고 확인하고 고치고 지워도 글·저장 상태·뷰모델(사진 카드 말고)은 그대로다(초안 연결은 3단계)."""
        plain, busy = self.made(), self.made()
        busy.photos.open()
        busy.photos.add_paths([path_of(1), path_of(2)])
        busy.photos.confirm("p001", True)
        busy.photos.set_text("p001", "user_note", "비 오는 날")
        busy.photos.remove("p002")
        busy.photos.close()

        def without_photos(controller):
            normal = dict(controller.view()["normal"])
            normal["side"] = {key: value for key, value in normal["side"].items() if key != "photos"}
            normal["options"] = {key: value for key, value in normal["options"].items() if key != "photos"}
            normal.pop("completeness", None)                                                # 초안 완성도 한 줄(결정 D-1205)은 사진 배치를 일부러 말한다 — 아래에서 따로 본다
            normal["editor"] = {key: value for key, value in normal["editor"].items() if key != "completeness"}
            return normal

        self.assertEqual((plain.title, plain.body, plain.text_unsaved(), plain.save_state()), (busy.title, busy.body, busy.text_unsaved(), busy.save_state()))
        self.assertEqual((plain.has_unsaved(), busy.has_unsaved()), (False, True), "다른 점은 사진이 있으면 떠날 때 묻는다는 것 하나뿐이다(검증 Q N-2)")
        self.assertEqual(without_photos(plain), without_photos(busy))
        self.assertEqual((plain.has_unsaved(), busy.has_unsaved()), (False, True), "사진 정보를 고쳤으면 떠나기·닫기 앞에서 묻는다(3단계 — 사진 정보도 저장한다)")
        self.assertEqual(plain.photos.card()["count"], "넣은 사진이 없어요")
        self.assertEqual(busy.photos.card()["count"], "사진 1장 · 확인 0/1")
        self.assertEqual(plain.completeness_vm()["items"][1]["text"], T["drf_check_photos_none"])
        self.assertEqual(busy.completeness_vm()["items"][1]["text"], T["drf_check_photos_unconfirmed_all"].format(n=1), "내용을 고쳐 확인이 풀린 사진은 완성도 한 줄이 확인되지 않았다고 짚는다(D-1205)")

    def test_photos_count_as_unsaved_for_leaving_and_closing_but_not_for_remaking(self):
        """검증 Q N-2 — 사진 정보를 고쳤는데 저장하지 않았으면 떠나기·앱 닫기가 먼저 묻는다(3단계: 저장한 판과 다를 때). 사진이 없으면 지금과 같다."""
        controller = self.made()
        self.assertEqual((controller.has_unsaved(), controller.photos_unsaved(), controller.leave_dialog("leave"), controller.leave_dialog("close")), (False, False, None, None))
        controller.photos.add_paths([path_of(1), path_of(2)])
        self.assertEqual((controller.has_unsaved(), controller.photos_unsaved(), controller.text_unsaved()), (True, True, False))
        self.assertIsNone(controller.regen_dialog(), "다시 만들어도 사진 정보는 그대로라 묻지 않는다")
        leave, close = controller.leave_dialog("leave"), controller.leave_dialog("close")
        self.assertEqual((leave["title"], leave["ok"], leave["cancel"], "choices" in leave), (T["drf_leave_title"], T["drf_leave_ok"], T["drf_cancel"], False), "저장 기능이 없는 공급자는 두 갈래 확인창")
        self.assertEqual((leave["body"], close["body"]), (T["drf_leave_body"], T["drf_close_body"]))
        self.assertEqual(controller.leave_asked, "close")
        for text in (leave["body"], close["body"]):
            self.assertNotIn(USER_DIR, text)
            self.assertNotIn(FILE_STEM, text)
        controller.photos.remove("p001")
        controller.photos.remove("p002")
        self.assertEqual((controller.has_unsaved(), controller.leave_dialog("leave")), (False, None), "사진을 모두 지우면(저장한 판과 같아지면) 묻지 않는다")

    def test_with_saving_the_photo_only_question_has_a_save_choice_because_the_photos_are_saved_with_the_draft(self):
        controller = self.made(saving=True)
        controller.photos.add_paths([path_of(1)])
        photo_only = controller.leave_dialog("leave")
        self.assertEqual([choice["key"] for choice in photo_only["choices"]], ["save", "discard", "stay"], "3단계: 저장하면 사진 정보도 함께 저장되므로 '저장' 갈래가 있다")
        self.assertEqual(photo_only["body"], T["drf_leave3_body"])
        controller.set_body(controller.body + chr(10) * 2 + "고친 문단이에요.")
        self.assertTrue(controller.text_unsaved())
        mixed, closing = controller.leave_dialog("leave"), controller.leave_dialog("close")
        self.assertEqual([choice["key"] for choice in mixed["choices"]], ["save", "discard", "stay"])
        self.assertEqual((mixed["body"], closing["body"]), (T["drf_leave3_body"], T["drf_close3_body"]), "글과 사진이 함께여도 문장은 같다")
        plain = self.made()
        plain.photos.add_paths([path_of(1)])
        plain.set_body(plain.body + chr(10) * 2 + "고친 문단이에요.")
        self.assertEqual((plain.leave_dialog("leave")["body"], plain.leave_dialog("close")["body"]), (T["drf_leave_body"], T["drf_close_body"]), "저장 기능이 없는 공급자의 두 갈래 확인창")

    def test_opening_a_saved_draft_over_photos_asks_first_because_it_would_clear_them(self):
        controller = self.made(saving=True)
        self.assertFalse(controller.has_unsaved(), "사진이 없으면 묻지 않는다 — 지금과 같다")
        controller.photos.add_paths([path_of(1)])
        self.assertEqual(controller.start_open_saved("dd-" + "0" * 20), ("unconfirmed", None))
        self.assertEqual(controller.photos.count, 1)

    def test_the_remake_button_asks_only_about_edited_text_and_photos_alone_never_stop_it_and_survive_it(self):
        """검증 S U-1 — 단추를 눌렀을 때 실제로 만들기를 시작하는 문(`start_regenerate`)이 `text_unsaved`(글)만 본다. 사진만 있고 글을 안 고쳤으면 묻지 않고 곧바로 시작하고(사진 목록은 남는다), 글을 고쳤으면 확인창을 보이기 전에는 시작하지 않는다."""
        def remade(controller):
            holder = {}
            status, job = controller.start_regenerate(on_done=lambda result, _payload: holder.setdefault("ok", result), on_error=lambda failure, _payload: holder.setdefault("failed", failure))
            if job is not None:
                job.join(30)
                if "ok" in holder:
                    controller.apply_made(holder["ok"])                                    # 새 초안이 와도 사진 목록은 그대로다
            return status

        for edited in (False, True):
            for photos in (0, 3):
                with self.subTest(edited=edited, photos=photos):
                    def build():
                        controller = self.made()
                        if edited:
                            controller.set_body(controller.body + chr(10) * 2 + "고친 문단이에요.")
                        if photos:
                            controller.photos.add_paths([path_of(number) for number in range(1, photos + 1)])
                        return controller

                    controller = build()
                    self.assertEqual((controller.text_unsaved(), controller.has_unsaved()), (edited, edited or bool(photos)))
                    self.assertEqual(remade(controller), "unconfirmed" if edited else "started", "확인창을 보이지 않고 바로 누르면 — 글을 고쳤을 때만 막힌다")
                    asking = build()
                    dialog = asking.regen_dialog()
                    self.assertEqual(dialog is not None, edited, "확인창도 글을 고쳤을 때만")
                    self.assertEqual(remade(asking), "started", "확인창을 보인 뒤에는 시작한다")
                    self.assertEqual(asking.photos.count, photos, "다시 만들어도 사진 목록은 남는다")

    def test_a_forced_unsaved_flag_without_any_photo_still_gives_the_usual_dialog_never_the_photo_only_one(self):
        """합친 앱의 블로그 닫기 확인 시험(`test_ui_qt_blogs_add` — M079 체인)은 `has_unsaved` 만 참으로 바꿔 쓴다(고친 글도 사진도 없다). 사진이 없으면 '사진 정보가 사라져요' 갈래를 타지 않고 지금과 같은 확인창이어야 한다 — 이 시험이 그것을 못박는다(첫 N-2 구현이 놓쳐 그 시험이 깨졌었다)."""
        controller = self.made(saving=True)
        self.assertEqual(controller.photos.count, 0)
        with mock.patch.object(controller, "has_unsaved", return_value=True):
            leave, close = controller.leave_dialog("leave"), controller.leave_dialog("close")
        self.assertEqual([choice["key"] for choice in leave["choices"]], ["save", "discard", "stay"], "저장 기능이 있으면 세 갈래")
        self.assertEqual((leave["title"], leave["body"], close["body"]), (T["drf_leave3_title"], T["drf_leave3_body"], T["drf_close3_body"]))
        plain = self.made()
        with mock.patch.object(plain, "has_unsaved", return_value=True):
            dialog = plain.leave_dialog("leave")
        self.assertEqual((dialog["title"], dialog["body"], "choices" in dialog), (T["drf_leave_title"], T["drf_leave_body"], False))
        fresh = dv.DraftsController(drafts.FakeDraftsProvider(lambda: [self.ROW], saving=True), jobs.JobRunner())              # 초안을 만들기 전(결과 없음)에도 같다
        self.assertIsNone(fresh.result)
        with mock.patch.object(fresh, "has_unsaved", return_value=True):
            dialog = fresh.leave_dialog("close")
        self.assertNotEqual(dialog["title"], T["pho_leave_title"])
        self.assertEqual(dialog["body"], T["drf_close3_body"] if fresh.can_save else T["drf_close_body"])

    def test_the_app_state_guards_follow_the_photos_even_before_a_draft_exists(self):
        from chanceblog_desktop.ui.core import app_state
        state = app_state.AppState()
        self.assertTrue(state.nav("drafts"))
        self.assertEqual((state.leave_guard("topics"), state.close_guard()), (None, None), "사진이 없으면 지금과 같다")
        state.drafts.photos.add_paths([path_of(1)])
        self.assertIsNone(state.drafts.result)
        self.assertEqual(state.leave_guard("topics")["title"], "사진 정보가 사라져요")
        self.assertEqual(state.close_guard()["ok"], "그래도 닫기")
        self.assertIsNone(state.leave_guard("drafts"), "같은 화면 단추는 묻지 않는다")
        self.assertFalse(state.nav("topics"), "확인 없이는 옮기지 않는다")
        self.assertEqual((state.page, state.drafts.photos.count), ("drafts", 1))
        self.assertTrue(state.nav("topics", force=True))
        self.assertEqual((state.page, state.drafts.photos.count), ("topics", 0), "확인하고 떠나면 사진 정보는 사라진다")

    def test_a_new_draft_leaving_the_screen_and_opening_a_saved_draft_clear_the_photos(self):
        controller = self.made()
        controller.photos.add_paths([path_of(1)])
        controller.leave()
        self.assertEqual(controller.photos.count, 0)
        controller = self.made()
        controller.photos.add_paths([path_of(1)])
        controller.open_target(drafts.DraftTarget(self.ROW.candidate_id, self.ROW.topic, self.ROW.channel, "예시 블로그 가", False, True))
        self.assertEqual(controller.photos.count, 0)

    def test_the_app_state_wires_the_provider_and_a_provider_can_be_injected(self):
        from chanceblog_desktop.ui.core import app_state
        state = app_state.AppState()
        self.assertIsInstance(state.drafts.photos.provider, pv.FakePhotoProvider)
        fake = pv.FakePhotoProvider()
        self.assertIs(app_state.AppState(photos=fake).drafts.photos.provider, fake)


class SourceRulesTest(unittest.TestCase):
    FILES = ("photo_rules.py", "photo_view.py", "photo_text.py")

    def test_the_pure_files_know_no_screen_tool_no_files_no_network_no_output(self):
        forbidden = {"PySide6", "subprocess", "socket", "urllib", "http", "ssl", "webbrowser", "ctypes", "requests", "asyncio", "logging", "traceback", "shutil", "tempfile", "random", "secrets", "time", "datetime", "pathlib"}
        banned_calls = {"open", "print", "input", "exec", "eval", "os.stat", "os.lstat", "os.listdir", "os.scandir", "os.remove", "os.replace", "os.makedirs", "Path"}
        for name in self.FILES:
            tree = ast.parse((UI_CORE / name).read_text(encoding="utf-8"))
            imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
            imported |= {(node.module or "").split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level == 0}
            self.assertFalse(imported & forbidden, (name, imported & forbidden))
            calls = {ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
            self.assertFalse(calls & banned_calls, (name, calls & banned_calls))
            self.assertNotIn("sys.stdout", (UI_CORE / name).read_text(encoding="utf-8"))

    def test_nothing_in_the_core_files_writes_a_path_or_a_typed_text_into_an_error(self):
        source = (UI_CORE / "photo_view.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        providers = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name in ("PhotoProvider", "FakePhotoProvider")]
        self.assertEqual(len(providers), 2)
        inside_fake = {id(node) for provider in providers for node in ast.walk(provider)}
        for node in ast.walk(tree):
            if id(node) in inside_fake:
                continue                                                                       # 공급자 약속(미구현 표시)과 가짜 공급자(시험용으로 일부러 터뜨림)만 오류를 낸다
            if isinstance(node, ast.Raise) or (isinstance(node, ast.Call) and ast.unparse(node.func) in ("AppError", "RuntimeError", "ValueError", "Exception")):
                self.fail("이 파일은(공급자 약속·가짜 공급자 밖에서는) 오류를 새로 만들어 내지 않는다: " + ast.unparse(node)[:60])
        self.assertEqual(source.count("error.__traceback__ = None"), source.count("except AppError as error"), "잡은 규칙 오류마다 호출 흔적을 끊는다")
        self.assertGreaterEqual(source.count("error.__traceback__ = None"), 2)
        for handler in (node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler) and id(node) not in inside_fake):
            body = ast.unparse(handler)
            for leak in ("str(error", "repr(error", "error.args", "error.message", "format(error"):
                self.assertNotIn(leak, body, "잡은 오류의 글을 그대로 다른 곳에 쓰지 않는다")

    PHOTO_FILES = {
        "assist/request.py": "AI 보완 요청서 만들기(결정 D-1102·D-1118) — 사진 정리의 주민·카드 번호 모양 검사 함수(`personal_number_problem`) 하나를 읽기만 하고 요청서 재료의 번호 모양 점검(P3)에 재사용한다(사진 정리와 무관 — 사진 목록·파일은 모른다)",
        "content/photo_manifest.py": "1단계 — 사진 정보 규칙", "service/photo_manifest.py": "1단계 — 사진 정보 보관·사진 파일 읽기 확인", "ui/core/photo_rules.py": "2단계 — 화면의 규칙표", "ui/core/photo_text.py": "2단계 — 화면 문구",
        "ui/core/photo_view.py": "2단계 — 사진 정리 컨트롤러", "ui/core/photo_preview_cache.py": "Track A P3(D-1188) — 사진 미리보기 그림의 공유 LRU 캐시(최대 64장)", "ui/photo_adapter.py": "2단계 — 실제 사진 공급자(읽기만)", "ui/qt/photo_parts.py": "2단계 — 줄 부품", "ui/qt/photo_screen.py": "2단계 — 사진 정리 창",
        "ui/adapters.py": "홈 공급자의 짝 사진 공급자(읽기만)", "ui/core/app_state.py": "짝 공급자를 초안 컨트롤러의 사진 목록에 연결", "ui/core/drafts_view.py": "초안 컨트롤러가 사진 목록(메모리)을 들고 카드 뷰모델을 낸다",
        "ui/core/draft_text.py": "초안 완성도 한 줄 점검 문구(결정 D-1205) — 문구 열쇠 이름과 문장에 사진 자리(`drf_check_photos_*`) 이야기가 들어갈 뿐 사진 정리 부품을 쓰지 않는다",
        "ui/core/draft_status.py": "초안 완성도 한 줄 점검(결정 D-1205) — 본문 `{{사진 N}}` 자리표시자와 사진 정리의 사진 수·확인을 `photo_manifest.placeholder_report` 로 견주어 한 줄로 말한다(사진 경로·파일 왕래 없음)",
        "check/garbage.py": "글 모양 점검이 본문의 정확한 `{{사진 N}}` 자리를 걸지 않는다(3단계 본문 연결) — 다른 모양의 `{{ }}` 와 제목은 그대로 건다", "ui/core/draft_rules.py": "복사 전 확인창(관문)이 사진 자리 어긋남·올릴 사진 줄을 받는다(3단계) — 줄 글은 컨트롤러가 만들고 이 파일은 묶음 이름만 안다",
        "content/draft_body.py": "본문 생성기가 확정한 사진(`DraftPhoto`)을 받아 사진 줄을 끼운다(3단계 본문 연결) — 사진을 안 주면 지금과 같다", "content/photo_flow.py": "사진 줄을 본문 블록에 끼우는 순수 함수(3단계 본문 연결)", "service/draft_engine.py": "엔진 후보로 초안을 만들 때 확정한 사진을 본문 생성기에 넘긴다(3단계 본문 연결)",
        "ui/core/drafts.py": "저장한 초안 공급자의 값(사진 정보 저장·열기·지우기 결과)과 가짜 공급자(3단계)", "ui/drafts_adapter.py": "저장한 초안 공급자가 사진 정보를 함께 저장·열기·사본으로 옮기기·되돌리기·사본 비우기(3단계, 확인 024)",
        "ui/core/text.py": "문구 합치기(PHOTO_T)", "ui/qt/draft_screen.py": "'사진' 카드와 '사진 넣기(선택)' 줄", "ui/qt/shell.py": "사진 정리 창 열기·닫기·Esc",
        "ui/core/attribution.py": "기존 — 이미지 출처 표기(사진 정리와 무관)", "ui/qt/components.py": "기존 — 공통 부품 설명(사진 정리와 무관)",
        "service/reply_gate.py": "AI 결과 검사 묶음(결정 D-1116) — 사진 정리의 주민·카드 번호 모양 검사 함수(`personal_number_problem`) 하나를 읽기만 하고 글 조각 검사에 재사용한다(사진 정리와 무관)",
        "content/quality.py": "글 품질 점검표(결정 D-1117) — 사진 정리의 주민·카드 번호 모양 검사 함수(`personal_number_problem`) 하나를 읽기만 하고 점검표의 '비밀·개인 정보' 지표에 재사용한다(사진 정리와 무관)",
        "content/photo_ocr.py": "글자 읽기(결정 D-512) — 작업자가 읽은 줄을 확인 전 후보로 다듬는 순수 규칙(읽은 글은 저장하지 않는다)",
        "ui/ocr_adapter.py": "글자 읽기 작업자를 띄우는 유일한 곳(결정 D-512) — 이미 줄인 RGB 바이트만 받고 사진 경로·번호·메모는 받지도 보내지도 않는다(LOCAL_OCR 관문 안)",
        "ui/core/photo_ocr_view.py": "글자 읽기 컨트롤러(결정 D-512) — 사진 한 장의 상태 기계·대기열·세대 번호·줄 확인·고침·빼기·합치기. 사진 목록(PhotoBoard)에 붙고 저장하지 않는다",
        "ui/core/photo_ocr_panel.py": "글자 읽기 화면 규칙(결정 D-513) — 컨트롤러 위에서 사진 한 줄의 글자 읽기 칸 뷰모델(단추·상태 줄·읽은 글 목록)을 만들고 줄 일이 사진 확정을 풀면 안내를 남긴다. 읽은 글·사진 경로를 어디에도 되풀이하지 않는다",
        "ui/qt/ocr_input.py": "글자 읽기에 보낼 사진 한 장을 메모리에서 읽고 줄여 RGB 바이트로(결정 D-513) — 회전 적용·투명 PNG 는 흰 바탕·PNG 6천만 화소 초과는 읽기 전 거절. 디스크에 쓰지 않고 경로를 어디에도 되풀이하지 않는다",
        "ui/qt/ocr_runner.py": "글자 읽기 진행자(결정 D-513) — 요청을 작업 스레드에 한 장씩 맡기고 시간 초과·취소·유휴 종료를 감시한다. 사진 위치는 읽는 동안 값으로만 쥐고 컨트롤러는 화면 스레드에서만 만진다",
        "ui/qt/photo_ocr_parts.py": "사진 한 줄 안의 글자 읽기 칸과 읽은 글 목록 위젯(결정 D-513) — 뷰모델을 그리기만 한다(사진 경로·파일을 모른다)",
        "render/blogger.py": "BLOGGER 갈래(결정 D-770) — Blogger 초안에 넣는 대표 사진 블록(사진작가 출처 한 줄 — `ui/core/attribution.py` 의 출처 값만 받는다)이라 사진 정리(사진 목록·확정)와 무관하다. 사진 정리 부품은 말하지도 않는다(아래 시험이 지킨다)",
        "content/image_request.py": "크루 이미지 요청 규격(결정 D-1199) — 그림 스타일 이름 `editorial_photo` 가 사진 정리와 무관한 규격 상수일 뿐이다(사진 목록·파일을 모른다)",
        "ui/core/image_request_view.py": "크루 이미지 요청 화면 규칙(결정 D-1199) — 문구 열쇠 이름에 `editorial_photo` 가 들어갈 뿐 사진 정리 부품을 가져오지 않는다(받은 그림은 `PhotoBoard.add_requested` 를 거쳐 사진 정리에 들어간다)",
        "content/photo_draft.py": "사진 → 글감 요청·결과 규격(결정 D-1200) — 사진 목록·파일을 모른다(사진 정보의 경로·글칸 규칙만 빌린다)",
        "service/photo_draft.py": "사진 → 글감 요청 보관·확인(결정 D-1200) — 사진은 경로만 가리키고 결과 검증 때 원본을 다시 확인한다(사진 정리 목록은 모른다)",
        "ui/core/photo_draft_view.py": "사진 → 글감 화면 규칙(결정 D-1200) — 확인 창 고르기·상태 기계·뷰모델만 만든다(받은 사진은 `PhotoBoard.add_photo_draft` 를 거쳐 사진 정리에 들어간다)",
        "ui/core/shorts_text.py": "쇼츠 대본 문장 선택·사진 배치 미리보기 문구(결정 D-1207) — 문구 열쇠 이름(`shorts_photo_slot`)에 사진 낱말이 들어갈 뿐 사진 정리 부품을 쓰지 않는다",
        "ui/core/shorts_view.py": "쇼츠 확인 팝업의 문장 선택·사진 배치 미리보기 뷰모델(결정 D-1207) — 사진 번호(`사진 1`)만 보여 주고 사진 목록·파일을 모른다(확인한 사진 수만 받는다)",
        "ui/qt/photo_draft_form.py": "사진 → 글감 확인 창(결정 D-1200) — 뷰모델만 그린다(사진 경로·파일을 모른다)",
        "ui/qt/write_screen.py": "① 주제·레퍼런스의 `사진으로 글감 만들기` 카드(결정 D-1200) — 상태 한 줄·단추만 그린다",
        "service/context.py": "설정의 `photo_draft_dir`·환경 변수 `CHANCEBLOG_PHOTO_DRAFTS_DIR`(결정 D-1200 — 사진 글감 요청 폴더 자리값)",
        "content/preview_doc.py": "초안 미리보기 HTML 문서(결정 D-1215) — 사진 정보의 `{{사진 N}}` 자리표시자를 사진 그림으로 바꿔 운영자가 직접 보고 공유하는 미리보기 문서를 만든다(사진 경로·파일 왕래 없음)",
        "service/preview_doc.py": "초안 미리보기 문서 저장(결정 D-1215) — 사진 정보의 사진 파일을 읽기만 해 `data:` 주소로 HTML 한 파일에 담는다(원본은 그대로)",
        "content/style_profile.py": "레퍼런스 문체 프로필·초안 문체 점검(결정 D-1216) — 사진 수(정수)만 받아 사진 1장당 글자 수와 사진 자리 문단 분리를 숫자로 견준다(사진 목록·파일은 모른다)",
        "service/style_profiles.py": "레퍼런스 문체 프로필 보관(결정 D-1216 후속 D-1217) — 참고 글에 사진 수(`photo_count`)가 있으면 그 정수만 넘기고, 보관 구조에 사진 수 칸이 없으면 None 으로 둔다(사진 목록·파일은 모른다)",
        "service/references.py": "참고 글 보관함(결정 D-1218 후속) — 보관 파일의 선택 칸 `photo_count`(사진 수, 정수 0 이상 또는 None)를 저장·보존한다(사진 목록·사진 파일은 모른다 — 숫자 하나뿐이다)",
    }

    def test_only_the_listed_source_files_mention_photos_so_saving_making_exporting_and_backup_are_untouched(self):
        """3단계(초안 연결) 전에는 초안 저장(`draft_store`·`saved_draft`)·글 만들기(엔진·`DraftOptions`)·내보내기·백업 코드가 사진을 모른다 — 새로 사진 이야기가 나오는 파일은 이유와 함께 여기에 더한다."""
        src = ROOT / "src" / "chanceblog_desktop"
        found = sorted(path.relative_to(src).as_posix() for path in src.rglob("*.py") if "photo" in path.read_text(encoding="utf-8").lower())
        self.assertEqual(found, sorted(self.PHOTO_FILES), "사진을 새로 말하는 파일은 이유와 함께 PHOTO_FILES 에 더한다")
        self.assertTrue(all(reason.strip() for reason in self.PHOTO_FILES.values()))
        for untouched in ("service/draft_store.py", "content/saved_draft.py", "content/draft_options.py", "service/backup_flow.py"):
            if (src / untouched).exists():
                self.assertNotIn("photo", (src / untouched).read_text(encoding="utf-8").lower(), untouched)
        blogger = (src / "render" / "blogger.py").read_text(encoding="utf-8")                              # 위 표의 이유가 사실로 남게 — Blogger 변환은 대표 사진 출처 한 줄만 말하고 사진 정리(사진 정보·본문 연결) 부품은 모른다
        for name in ("photo_manifest", "photo_flow", "photo_rules", "photo_view", "photo_text", "PhotoBoard", "DraftPhoto"):
            self.assertNotIn(name, blogger, f"render/blogger.py 가 사진 정리 부품({name})을 말한다 — PHOTO_FILES 의 이유(사진 정리와 무관)가 틀려진다")
        allowed = {"photo", "Photo", "PhotoCredit", "photographer_name", "photo_link", "ui.core.attribution.PhotoCredit", "credit.photographer_name", "credit.photo_link"}          # 대표 사진 출처 한 줄이 쓰는 낱말 여덟뿐 — 닫힌 금지 목록은 `photo_store`·`photo_ocr_view` 같은 새 이름을 못 막는다(재작업 1 — 시험 렌즈 Q R6)
        words = set(re.findall(r"[A-Za-z_.]*photo[A-Za-z_]*", blogger, re.I))
        self.assertEqual(sorted(words - allowed), [], "render/blogger.py 가 허용한 낱말 밖의 사진 이야기를 한다 — 사진 정리와 무관하다는 PHOTO_FILES 의 이유가 다시 사실이 아니게 된다(새 낱말은 이유와 함께 여기에 더한다)")

    def test_every_tone_the_sheet_uses_has_a_readable_text_color_on_every_surface(self):
        """글자 대비 — 사진 정리 화면이 글에 입히는 계열(`set_tone` 과 `TONE` 표)의 글자색은 바탕(면·앱 바탕·옅은 면) 어디서나 대비 4.5 이상이다(토큰 시험이 계열마다 따로도 지킨다 — 여기서는 이 화면이 실제로 쓰는 것만 본다)."""
        from chanceblog_desktop.ui.core import tokens
        colors = tokens.palette()
        used = set()
        for name in ("photo_parts.py", "photo_screen.py", "photo_ocr_parts.py"):
            tree = ast.parse((UI_QT / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "set_tone":
                    for argument in node.args:
                        used |= {item.value for item in ast.walk(argument) if isinstance(item, ast.Constant) and isinstance(item.value, str)}
                if isinstance(node, ast.Assign) and any(getattr(target, "id", "") == "TONE" for target in node.targets):
                    used |= {item.value for item in node.value.values if isinstance(item, ast.Constant)}
        used &= set(tokens.TONES)                                                     # 인자에 든 다른 글(칸 이름 등)은 계열이 아니다
        self.assertEqual(used, {"blue", "green", "orange", "red", "slate"}, "이 화면이 쓰는 계열 — 새 계열을 쓰면 여기서 대비를 다시 본다")
        for tone in sorted(used):
            text_color = colors[tokens.TONES[tone][2]]
            for background in ("surface", "bg_app", "surface_2"):
                self.assertGreaterEqual(tokens.contrast(text_color, colors[background]), 4.5, (tone, background))
        self.assertGreaterEqual(tokens.contrast(colors["text_secondary"], colors["surface"]), 5.4, "보조 글(안내·글자 수·예시)은 5.4 이상")

    def test_the_pure_files_import_only_the_repository_modules_they_need(self):
        """순수 파일이 서비스·초안 저장·초안 목록 같은 쪽을 가져오지 않는다 — 이 저장소 안에서 가져오는 모듈이 정해진 것뿐이다."""
        expected = {"photo_rules.py": {"content.photo_manifest", "imagerules", "text"}, "photo_view.py": {"content.photo_manifest", "errors", "imagerules", "photo_rules", "text"}, "photo_text.py": set()}
        for name, wanted in expected.items():
            tree = ast.parse((UI_CORE / name).read_text(encoding="utf-8"))
            found = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level:                              # 이 저장소 안의 모듈(상대 가져오기)만
                    for alias in node.names:
                        found.add(alias.name if node.module is None else (f"{node.module}.{alias.name}" if node.module == "content" else node.module))
            self.assertEqual(found, wanted, name)

    def test_the_view_core_reuses_the_stage_one_rules_and_never_its_own_limits(self):
        source = (UI_CORE / "photo_view.py").read_text(encoding="utf-8")
        for needle in ("pm.update_photo", "pm.check_text", "pm.add_photo", "pm.move_photo", "pm.remove_photo", "pm.set_confirmed", "pm.path_problem", "pm.MAX_PHOTOS"):
            self.assertIn(needle, source, needle)
        rules_source = (UI_CORE / "photo_rules.py").read_text(encoding="utf-8")
        for needle in ("pm.DEFAULT_PHOTO_TYPES", "pm.DEFAULT_SETTINGS", "pm.MAX_SUBJECT", "pm.MAX_NOTE", "pm.MAX_CAPTION", "pm.NEEDS_NTH"):
            self.assertIn(needle, rules_source, needle)


class CheckedSentenceTest(unittest.TestCase):
    """검증 Q PQ-4·PQ-7·PQ-10·PQ-12 — 화면 글이 사실과 어긋나지 않게(보이지 않는 단추를 가리키지 않고, 글에 안 쓰이는 것을 쓰인다고 하지 않고, 센 것을 센 대로 말한다)."""

    def test_the_remake_note_names_the_toggle_that_opens_the_button_it_points_at(self):
        note = T["pho_card_remake"]
        self.assertIn(T["drf_options_open"], note, "‘다시 만들기’ 단추는 접힌 '만드는 방법' 칸 안에 있다 — 먼저 그 칸을 여는 단추를 말한다")
        self.assertIn(T["drf_remake"], note)
        self.assertLess(note.index(T["drf_options_open"]), note.index(T["drf_remake"]), "여는 순서대로 말한다")

    def test_the_confirm_all_line_names_what_really_goes_into_the_body(self):
        ask = T["pho_all_ask"]
        self.assertNotIn("종류", ask, "종류는 본문에 글로 안 들어간다")
        for word in ("대상", "설명 글", "메모", "초안에 쓰여요", "다시 만들기"):
            self.assertIn(word, ask)

    def test_the_stray_brace_line_counts_braces_not_marks(self):
        self.assertIn("괄호가 {n}개", T["pho_gate_stray"])
        self.assertNotIn("곳", T["pho_gate_stray"])
        self.assertIn("괄호가 2개", T["pho_gate_stray"].format(n=2))

    def test_the_delete_notice_says_the_copy_comes_back_when_this_draft_is_restored_from_a_backup(self):
        notice = T["pho_deleted_trash"]
        for word in ("되돌릴 사본", "이 초안을", "백업"):
            self.assertIn(word, notice)
        self.assertNotIn("번호", notice, "사용자 눈에 안 보이는 초안 번호를 말하지 않는다(검증 Q PQ-20)")


if __name__ == "__main__":
    unittest.main()
