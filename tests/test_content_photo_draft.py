"""사진 → 글감 요청·결과 규격(`content/photo_draft.py`, 결정 D-1200) 시험 — 순수 층, PySide6·파일·네트워크 없이 돈다.

지키는 것:
  1) 요청 규격 — 최상위 칸 정확히 11개, 사진 1~8장(9장 거부), 파일당 20MB·전체 100MB, 제목 ≤80자, 메모 ≤300자·두 줄, 말투 참고 0~2편(3편 거부·편당 앞 4,000자).
  2) 결과 규격 — 완료일 때만 초안(`[이미지 N]` 이 1..count 각각 정확히 한 번·`{{ }}` 금지)과 사진마다 배치(`section` 은 `도입` 또는 본문의 소제목 줄 그대로·`caption`·`alt`·`uncertain_label`·`uncertain_reason`).
  3) 상태 — 대기·진행은 10분(D-1206)이 지나면 시간 초과, 완료·실패·거절은 그대로다.
  4) 경로 — 요청 루트는 절대 경로만, `..`·네트워크 위치·인터넷 주소·260자 초과 거절.
  5) 자리 바꾸기 — `[이미지 N]` 을 `{{사진 K}}` 로 바꾼다.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import photo_draft as pd  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402

REQUEST_ID = "pd-20261229-210012-3f9a"
WHEN = "2026-12-29T21:00:12+09:00"
SHA = "a" * 64
PHOTO_PATH = "C:\\Users\\tester\\Pictures\\trip\\01.jpg"
PHOTO_PATH_2 = "C:\\Users\\tester\\Pictures\\trip\\02.png"


def photos(count):
    found = []
    for index in range(count):
        path = PHOTO_PATH if index % 2 == 0 else PHOTO_PATH_2
        if count > 2:
            path = path.replace(".jpg", f"-{index}.jpg").replace(".png", f"-{index}.png")
        found.append(pd.build_photo(index, path, 1000 + index, SHA))
    return found


def build(**more):
    fields = dict(request_id=REQUEST_ID, title="아이랑 동네 도서관 다녀온 날", memo="오랜만에 도서관에 갔어요.\n아이가 고른 공룡 그림책을 빌려 왔어요.", photos=photos(2),
                  style_references=(pd.build_style_ref("k3f9a2b1", "공동육아는 재밌어", "주말 아침, 아이가 먼저 일어나서…"),), requested_at=WHEN)
    fields.update(more)
    return pd.build_request(**fields)


def completed(request, **overrides):
    count = request["count"]
    lines = ["오랜만에 아이와 동네 도서관에 다녀왔어요."]
    placements = []
    photo_ids = [item["photo_id"] for item in request["photos"]]
    for index in range(count):
        lines.append("")
        if index == 1:
            lines.append("아이가 고른 책")
            lines.append("")
        lines.append(f"[이미지 {index + 1}]")
        placements.append(dict(photo_id=photo_ids[index], slot=index + 1, section="도입" if index == 0 else "아이가 고른 책", caption=f"사진 {index + 1} 설명",
                               alt=f"탁자 위에 놓인 사진 {index + 1}의 모습이에요", uncertain_label=False, uncertain_reason=""))
    lines.append("")
    lines.append("빌린 책을 들고 집에 오는 길에는 벌써 또 가자고 하더라구요.")
    result = dict(schema=pd.RESULT_SCHEMA, request_id=request["request_id"], status=overrides.get("status", "completed"),
                  draft={"title": request["title"], "body": "\n".join(lines), "warnings": ["사진 2의 물건이 확실하지 않아 '확인 필요'로 표시했어요."]} if overrides.get("status", "completed") == "completed" else None,
                  placements=placements if overrides.get("status", "completed") == "completed" else [], error="", updated_at=WHEN)
    for key, value in overrides.items():
        if key == "status":
            continue
        if key == "draft":
            result["draft"].update(value)
        elif key == "placements":
            for item, change in zip(result["placements"], value):
                item.update(change)
        else:
            result[key] = value
    if result["status"] == "completed" and overrides.get("status") != "completed":
        pass
    return result


class RequestTest(unittest.TestCase):
    def test_the_default_request_has_exactly_eleven_keys_and_the_seven_rules(self):
        made = build()
        self.assertEqual(set(made), set(pd.REQUEST_KEYS))
        self.assertEqual(len(made), 11)
        self.assertEqual(made["schema"], "chanceblog.photo-draft-request/1")
        self.assertEqual(made["guidelines_version"], "photo-draft-v1")
        self.assertEqual(made["requester"], "chanceblog-desktop")
        self.assertEqual((made["count"], len(made["photos"])), (2, 2))
        self.assertEqual([(item["photo_id"], item["order"], item["ext"]) for item in made["photos"]], [("p001", 1, "jpg"), ("p002", 2, "png")])
        self.assertEqual(made["rules"], {"language": "ko", "style_only": True, "no_content_copy": True, "no_invented_facts": True, "uncertain_marker": "확인 필요",
                                         "caption_review_required": True, "no_auto_publish": True})
        self.assertEqual(made["style_references"][0]["usage"], "style_only")
        self.assertFalse(made["style_references"][0]["truncated"])
        self.assertEqual(made["style_references"][0]["chars"], len("주말 아침, 아이가 먼저 일어나서…"))

    def test_one_to_eight_photos_are_accepted_and_zero_or_nine_are_refused(self):
        for count in range(1, 9):
            self.assertEqual(build(photos=photos(count))["count"], count)
        with self.assertRaises(AppError) as caught:
            build(photos=())
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        with self.assertRaises(AppError):
            build(photos=photos(9))

    def test_photo_limits_are_strict(self):
        good = photos(1)
        cases = {
            "스무 MB 넘음": dict(good[0], bytes=pd.MAX_PHOTO_BYTES + 1),
            "전체 백 MB 넘음": None,
            "경로 상대": dict(good[0], path="pictures/01.jpg", ext="jpg"),
            "경로 탈출": dict(good[0], path="C:\\Users\\..\\01.jpg"),
            "확장자 다름": dict(good[0], ext="png"),
            "해시 아님": dict(good[0], sha256="XYZ"),
            "순서 틀림": dict(good[0], order=2),
            "사진 번호 없음": dict(good[0], photo_id="x001"),
            "바이트 0": dict(good[0], bytes=0),
        }
        for name, item in cases.items():
            if item is None:
                continue
            with self.subTest(case=name):
                with self.assertRaises(AppError) as caught:
                    build(photos=(item,))
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        many = [pd.build_photo(index, f"C:\\p\\{index}.jpg", pd.MAX_PHOTO_BYTES, SHA) for index in range(6)]
        with self.assertRaises(AppError) as caught:
            build(photos=many)
        self.assertIn("100MB", str(caught.exception.slots["항목"]))
        with self.assertRaises(AppError):
            pd.build_photo(0, "C:\\a\\01.gif", 1, SHA)

    def test_title_memo_and_style_references_follow_the_limits(self):
        self.assertEqual(build(title="가" * 80)["title"], "가" * 80)
        self.assertEqual(build(memo="")["memo"], "")
        self.assertEqual(build(memo="한 줄\n두 줄")["memo"], "한 줄\n두 줄")
        bad = {"제목 김": dict(title="가" * 81), "제목 없음": dict(title="  "), "메모 김": dict(memo="가" * 301), "메모 세 줄": dict(memo="하나\n둘\n셋"),
               "제목 줄바꿈": dict(title="둘\n줄"), "말투 참고 세 편": dict(style_references=[pd.build_style_ref("aaaaaaaa", "하나", "본문"), pd.build_style_ref("bbbbbbbb", "둘", "본문"), pd.build_style_ref("cccccccc", "셋", "본문")])}
        for name, more in bad.items():
            with self.subTest(case=name):
                with self.assertRaises(AppError) as caught:
                    build(**more)
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        for call in (lambda: pd.build_style_ref("bad-id", "하나", "본문"), lambda: pd.build_style_ref("aaaaaaaa", "하나", "")):
            with self.assertRaises(AppError):
                call()

    def test_a_long_style_reference_is_truncated_to_four_thousand_chars(self):
        body = "가" * 4001
        ref = pd.build_style_ref("k3f9a2b1", "긴 글", body)
        self.assertEqual(len(ref["body"]), 4000)
        self.assertEqual(ref["chars"], 4001)
        self.assertTrue(ref["truncated"])

    def test_a_tampered_request_dict_is_refused(self):
        good = build()
        tampered = {
            "판": dict(good, guidelines_version="photo-draft-v2"), "모르는 칸": dict(good, extra=1), "칸 빠짐": {key: value for key, value in good.items() if key != "memo"},
            "규칙 바뀜": dict(good, rules=dict(good["rules"], no_auto_publish=False)), "규칙 빠짐": dict(good, rules={key: value for key, value in good["rules"].items() if key != "language"}),
            "요청자": dict(good, requester="other"), "장수 다름": dict(good, count=3), "사진 번호 겹침": dict(good, photos=[good["photos"][0], dict(good["photos"][1], photo_id="p001")]),
            "말투 사용": dict(good, style_references=[dict(good["style_references"][0], usage="content")]),
            "시각 시간대 없음": dict(good, requested_at="2026-12-29T21:00:12"),
        }
        for name, data in tampered.items():
            with self.subTest(case=name):
                with self.assertRaises(AppError):
                    pd.validate_request(data)

    def test_request_text_round_trips_and_refuses_duplicate_keys_or_oversize_text(self):
        made = build()
        text = json.dumps(made, ensure_ascii=False)
        self.assertEqual(pd.request_from_text(text), made)
        for raw in ('{"schema": "x", "schema": "y"}', "x" * (64 * 1024 + 1), "{broken", '{"a": NaN}'):
            with self.subTest(raw=raw[:12]):
                with self.assertRaises(AppError):
                    pd.request_from_text(raw)


class ResultTest(unittest.TestCase):
    def test_a_completed_result_is_validated_against_the_request(self):
        request = build()
        good = completed(request)
        self.assertEqual(pd.validate_result(good, request), good)
        self.assertEqual(pd.validate_result(good)["status"], "completed")

    def test_completed_results_with_bad_slots_sections_captions_or_alts_are_refused(self):
        request = build()
        bad_cases = {
            "자리 표시 빠짐": dict(draft={"body": completed(request)["draft"]["body"].replace("[이미지 1]", "")}),
            "자리 표시 겹침": dict(draft={"body": completed(request)["draft"]["body"].replace("[이미지 1]", "[이미지 2]")}),
            "자리 표시 범위 밖": dict(draft={"body": completed(request)["draft"]["body"].replace("[이미지 2]", "[이미지 3]")}),
            "자리 표시 꼴": dict(draft={"body": completed(request)["draft"]["body"].replace("[이미지 2]", "[이미지 02]")}),
            "중괄호": dict(draft={"body": completed(request)["draft"]["body"].replace("[이미지 1]", "{{사진 1}}")}),
            "본문 비어 있음": dict(draft={"body": ""}),
            "본문 김": dict(draft={"body": "가" * 8001}),
            "제목 김": dict(draft={"title": "가" * 81}),
            "안내 많음": dict(draft={"warnings": ["안내"] * 21}),
            "안내 김": dict(draft={"warnings": ["가" * 201]}),
            "소제목이 본문에 없음": dict(placements=[{}, {"section": "없는 소제목"}]),
            "캡션 중괄호": dict(placements=[{"caption": "{{사진}}"}, {}]),
            "캡션 빔": dict(placements=[{"caption": ""}, {}]),
            "캡션 김": dict(placements=[{"caption": "가" * 101}, {}]),
            "대체 글 한글 없음": dict(placements=[{"alt": "image"}, {}]),
            "대체 글 없음": dict(placements=[{"alt": ""}, {}]),
            "사진 번호 틀림": dict(placements=[{"photo_id": "p009"}, {}]),
            "사진 번호 겹침": dict(placements=[{}, {"photo_id": "p001"}]),
            "자리 겹침": dict(placements=[{"slot": 1}, {"slot": 1}]),
            "확인 필요 사유 없음": dict(placements=[{"uncertain_label": True, "uncertain_reason": ""}, {}]),
            "확인 필요 아닌데 사유": dict(placements=[{"uncertain_label": False, "uncertain_reason": "이유"}, {}]),
            "확인 필요 사유 김": dict(placements=[{"uncertain_label": True, "uncertain_reason": "가" * 101}, {}]),
        }
        for name, more in bad_cases.items():
            with self.subTest(case=name):
                data = completed(request)
                if "placements" in more:
                    for item, change in zip(data["placements"], more["placements"]):
                        item.update(change)
                if "draft" in more:
                    data["draft"].update(more["draft"])
                with self.assertRaises(AppError):
                    pd.validate_result(data, request)

    def test_non_completed_statuses_must_have_null_draft_and_no_placements(self):
        request = build()
        for status in ("queued", "in_progress"):
            good = completed(request, status=status)
            self.assertEqual(pd.validate_result(good, request), good)
            with self.assertRaises(AppError):
                pd.validate_result(dict(good, error="실패"), request)
        for status in ("failed", "rejected"):
            good = completed(request, status=status, error="사진 파일을 읽을 수 없음")
            self.assertEqual(pd.validate_result(good, request), good)
        with self.assertRaises(AppError):
            pd.validate_result(dict(completed(request, status="queued"), draft={"title": "x", "body": "[이미지 1][이미지 2]", "warnings": []}), request)
        with self.assertRaises(AppError):
            pd.validate_result(dict(completed(request), status="done"), request)
        with self.assertRaises(AppError):
            pd.validate_result(dict(completed(request), error="남아 있음"), request)
        with self.assertRaises(AppError):
            pd.validate_result(dict(completed(request), extra=1), request)
        with self.assertRaises(AppError):
            pd.validate_result(dict(completed(request), request_id="pd-20261229-210012-ffff"), request)

    def test_result_text_round_trips_and_refuses_bad_json(self):
        request = build()
        text = json.dumps(completed(request), ensure_ascii=False)
        self.assertEqual(pd.result_from_text(text, request)["status"], "completed")
        for raw in ("{broken", '{"a": 1, "a": 2}', "y" * (128 * 1024 + 1)):
            with self.subTest(raw=raw[:12]):
                with self.assertRaises(AppError):
                    pd.result_from_text(raw, request)


class StateTest(unittest.TestCase):
    def test_timeouts_use_request_time_while_waiting_and_update_time_while_running(self):
        from datetime import timedelta
        when = pd.parse_time(WHEN)
        request = build()
        # D-1206: 30분 → 10분(600초)으로 단축 — 시각 경계도 10분 기준으로 바꾼다
        self.assertEqual(pd.TIMEOUT_SECONDS, 10 * 60)
        self.assertEqual(pd.state_of(request, None, when + timedelta(minutes=9)), "queued")
        self.assertEqual(pd.state_of(request, None, when + timedelta(minutes=11)), "timeout")
        queued = completed(request, status="queued")
        self.assertEqual(pd.state_of(request, queued, when + timedelta(minutes=11)), "timeout")
        running = dict(completed(request, status="in_progress"), updated_at=(when + timedelta(minutes=10)).isoformat())
        self.assertEqual(pd.state_of(request, running, when + timedelta(minutes=19)), "in_progress")
        self.assertEqual(pd.state_of(request, running, when + timedelta(minutes=21)), "timeout")
        done = completed(request)
        self.assertEqual(pd.state_of(request, done, when + timedelta(days=1)), "completed")
        self.assertEqual(pd.state_of(request, completed(request, status="failed"), when + timedelta(days=1)), "failed")
        self.assertEqual(pd.state_of(request, completed(request, status="rejected"), when + timedelta(days=1)), "rejected")


class ConvertTest(unittest.TestCase):
    def test_image_slots_become_photo_placeholders_by_board_number(self):
        request = build()
        result = completed(request)
        mapping = pd.placeholder_map(result, {"p001": 3, "p002": 4})
        self.assertEqual(mapping, {1: 3, 2: 4})
        self.assertEqual(pd.converted_body(result["draft"]["body"], mapping).count("{{사진 3}}"), 1)
        self.assertEqual(pd.converted_body(result["draft"]["body"], mapping).count("{{사진 4}}"), 1)
        self.assertNotIn("[이미지 1]", pd.converted_body(result["draft"]["body"], mapping))
        self.assertEqual(pd.placeholder_map(result, {}), {1: 1, 2: 2}, "넣지 못한 사진은 요청 사진 번호로 자리를 남긴다")
        self.assertEqual(pd.converted_body("자리 [이미지 3] 그대로", {1: 1}), "자리 [이미지 3] 그대로")


class DirectoryTest(unittest.TestCase):
    def test_only_absolute_local_folders_are_accepted(self):
        self.assertIsNone(pd.directory_problem("/tmp/requests"))
        self.assertIsNone(pd.directory_problem("C:\\work\\chanceblog-photo-drafts"))
        for bad in ("", "   ", "requests", "\\\\server\\share", "https://example.com/x", "C:\\work\\..\\x", "/tmp/" + "가" * 261, "/tmp/a\x00b"):
            with self.subTest(bad=bad[:16]):
                self.assertIsNotNone(pd.directory_problem(bad))


if __name__ == "__main__":
    unittest.main()
