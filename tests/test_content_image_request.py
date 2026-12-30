"""크루 이미지 요청·결과 규격(`content/image_request.py`, 결정 D-1199) 시험 — 순수 층, PySide6·파일·네트워크 없이 돈다.

지키는 것:
  1) 요청 규격 — `guidelines_version: v1.1`, `no_text: true`, `style_preset` 기본 `natural_snapshot`(선택 editorial_photo·simple_diagram·minimal_illustration), `negative_rules` 기본 부정 조건.
     자리(slots)는 대표(썸네일) 1:1 1024x1024 + 소제목 최대 2장 16:9 1280x720 로 모두 1~3장이다.
  2) 결과 규격 — 완료일 때만 자리마다 하나씩 파일(상대 경로 images/… · 자리 target_size 와 같은 가로·세로 · 바이트 수 · sha256 · 한국어 한 줄 alt 필수).
  3) 상태 — 대기·진행은 10분(D-1206)이 지나면 시간 초과, 완료·실패는 그대로다.
  4) 경로 — 요청 루트는 절대 경로만, `..`·네트워크 위치·인터넷 주소·260자 초과 거절.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import image_request as ir  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402

REQUEST_ID = "rq-20261229-173012-a1b2"
WHEN = "2026-12-29T17:30:12+09:00"
SHA = "a" * 64


def build(**more):
    fields = dict(request_id=REQUEST_ID, draft_id="", title="동네 병원 첫 방문 전에 확인할 것", summary="예약·준비물·접수 순서를 차례대로 정리했어요.",
                  headings=("첫 방문 전에 확인할 것", "접수와 대기 순서", "준비하면 좋은 것"), selected_headings=(), style_preset="natural_snapshot", tone="haeyo",
                  blog="naver_a", post_type="정보형", keywords=("동네 병원", "첫 방문"), requested_at=WHEN)
    fields.update(more)
    return ir.build_request(**fields)


def completed(request, **overrides):
    files = []
    for index, slot in enumerate(request["slots"]):
        width, height = (1024, 1024) if slot["slot"] == "thumb" else (1280, 720)
        files.append(dict(slot=slot["slot"], path=f"images/0{index + 1}-{slot['slot']}.png", width=width, height=height, bytes=100 + index, sha256=SHA, alt=f"{slot['slot']} 그림이에요"))
    for item, more in zip(files, overrides.get("files", ())):
        item.update(more)
    result = dict(schema=ir.RESULT_SCHEMA, request_id=request["request_id"], status=overrides.get("status", "completed"), files=files if overrides.get("status", "completed") == "completed" else [],
                  error="", updated_at=WHEN)
    return result


class RequestTest(unittest.TestCase):
    def test_the_default_request_carries_the_v11_guidelines_and_one_thumbnail_slot(self):
        made = build()
        self.assertEqual(made["guidelines_version"], "v1.1")
        self.assertEqual(made["style_preset"], "natural_snapshot")
        self.assertIs(made["no_text"], True)
        self.assertEqual(made["style"], "photo-real")
        self.assertEqual(set(made), set(ir.REQUEST_KEYS))
        self.assertNotIn("negative_rules", made, "크루 중계 큐의 엄격한 요청 칸 목록에 없는 칸은 넣지 않는다")
        self.assertEqual((made["count"], len(made["slots"])), (1, 1))
        self.assertEqual(made["slots"][0], {"slot": "thumb", "label": "대표(썸네일)", "heading": "", "aspect_ratio": "1:1", "target_size": "1024x1024"})
        self.assertEqual(made["requester"], "chanceblog-desktop")

    def test_two_selected_headings_make_three_slots_with_16_9_section_formats(self):
        made = build(selected_headings=("첫 방문 전에 확인할 것", "접수와 대기 순서"))
        self.assertEqual(made["count"], 3)
        self.assertEqual([slot["slot"] for slot in made["slots"]], ["thumb", "section-1", "section-2"])
        for slot, heading in zip(made["slots"][1:], ("첫 방문 전에 확인할 것", "접수와 대기 순서")):
            self.assertEqual((slot["aspect_ratio"], slot["target_size"], slot["heading"]), ("16:9", "1280x720", heading))

    def test_every_style_preset_is_accepted_with_natural_snapshot_first(self):
        self.assertEqual(ir.PRESETS[0], "natural_snapshot")
        for preset in ("natural_snapshot", "editorial_photo", "simple_diagram", "minimal_illustration"):
            self.assertEqual(build(style_preset=preset)["style_preset"], preset)
        with self.assertRaises(AppError) as caught:
            build(style_preset="photo-real")
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_bad_fields_are_refused(self):
        cases = {
            "번호": dict(request_id="../bad"), "초안 번호": dict(draft_id="dd-abc"), "제목 없음": dict(title="  "), "제목 김": dict(title="가" * 81), "요약 김": dict(summary="가" * 201),
            "소제목 목록 김": dict(headings=tuple(f"소제목 {i}" for i in range(13))), "소제목 김": dict(headings=("가" * 61,)), "고른 소제목이 목록 밖": dict(selected_headings=("없는 소제목",)),
            "같은 소제목 두 번": dict(selected_headings=("첫 방문 전에 확인할 것", "첫 방문 전에 확인할 것")), "세 장 고름": dict(selected_headings=("첫 방문 전에 확인할 것", "접수와 대기 순서", "준비하면 좋은 것")),
            "말투": dict(tone="plain"), "키워드 많음": dict(keywords=tuple(f"낱말{i}" for i in range(9))), "키워드 김": dict(keywords=("가" * 41,)), "시각 시간대 없음": dict(requested_at="2026-12-29T17:30:12"),
        }
        for name, more in cases.items():
            with self.subTest(case=name):
                with self.assertRaises(AppError) as caught:
                    build(**more)
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_a_tampered_request_dict_is_refused(self):
        good = build(selected_headings=("첫 방문 전에 확인할 것",))
        tampered = {
            "판": dict(good, guidelines_version="v1"), "글자 금지 아님": dict(good, no_text=False), "옛 스타일": dict(good, style="photo-real") if good["style_preset"] != "natural_snapshot" else dict(good, style="clean-info"),
            "스타일": dict(good, style_preset="photo-real"), "자리 비율": dict(good, slots=[dict(good["slots"][0], aspect_ratio="16:9"), good["slots"][1]]),
            "자리 크기": dict(good, slots=[good["slots"][0], dict(good["slots"][1], target_size="1024x1024")]),
            "자리 순서": dict(good, slots=[good["slots"][0], dict(good["slots"][1], slot="section-2")]),
            "자리 수": dict(good, count=3), "네 장": dict(good, count=4, slots=good["slots"] + [dict(good["slots"][1], slot="section-2")]),
            "네 번째 자리": dict(good, count=3, slots=good["slots"] + [dict(good["slots"][1], slot="section-2"), dict(good["slots"][1], slot="section-3")]), "모르는 칸": dict(good, extra=1), "요청자": dict(good, requester="other"),
        }
        for name, data in tampered.items():
            with self.subTest(case=name):
                with self.assertRaises(AppError):
                    ir.validate_request(data)

    def test_request_text_round_trips_and_refuses_duplicate_keys_or_oversize_text(self):
        made = build(selected_headings=("접수와 대기 순서",))
        text = json.dumps(made, ensure_ascii=False)
        self.assertEqual(ir.request_from_text(text), made)
        with self.assertRaises(AppError):
            ir.request_from_text('{"schema": "x", "schema": "y"}')
        with self.assertRaises(AppError):
            ir.request_from_text("x" * (16 * 1024 + 1))
        with self.assertRaises(AppError):
            ir.request_from_text("{broken")
        with self.assertRaises(AppError):
            ir.request_from_text('{"a": NaN}')


class ResultTest(unittest.TestCase):
    def test_a_completed_result_needs_one_file_per_slot_with_alt_and_matching_dimensions(self):
        request = build(selected_headings=("접수와 대기 순서",))
        good = completed(request)
        self.assertEqual(ir.validate_result(good, request), good)
        bad_cases = {
            "alt 없음": dict(files=[{"alt": ""}, {"alt": "소제목 그림이에요"}]),
            "alt 한글 없음": dict(files=[{"alt": "image"}, {"alt": "소제목 그림이에요"}]),
            "alt 줄바꿈": dict(files=[{"alt": "그림\n이에요"}, {"alt": "소제목 그림이에요"}]),
            "alt 공백": dict(files=[{"alt": "   "}, {"alt": "소제목 그림이에요"}]),
            "alt 김": dict(files=[{"alt": "가" * 101}, {"alt": "소제목 그림이에요"}]),
            "thumb 크기 틀림": dict(files=[{"width": 1280, "height": 720}, {}]),
            "section 비율 틀림": dict(files=[{}, {"width": 1024, "height": 1024}]),
            "해시 아님": dict(files=[{"sha256": "XYZ"}, {}]),
            "경로 탈출": dict(files=[{"path": "images/../x.png"}, {}]),
            "확장자": dict(files=[{"path": "images/a.gif"}, {}]),
            "바이트 0": dict(files=[{"bytes": 0}, {}]),
            "자리 빠짐": dict(files=[{"slot": "section-1"}, {}]),
            "자리 겹침": dict(files=[{"slot": "section-1"}, {"slot": "section-1"}]),
        }
        for name, more in bad_cases.items():
            with self.subTest(case=name):
                with self.assertRaises(AppError):
                    ir.validate_result(completed(request, **more), request)

    def test_non_completed_statuses_must_have_no_files_and_bad_statuses_are_refused(self):
        request = build()
        for status in ("queued", "in_progress", "failed"):
            good = completed(request, status=status)
            self.assertEqual(ir.validate_result(good, request), good)
        with self.assertRaises(AppError):
            ir.validate_result(dict(completed(request), status="queued"), request)          # 파일이 있는 대기
        with self.assertRaises(AppError):
            ir.validate_result(dict(completed(request), status="done"), request)

    def test_result_text_round_trips_and_refuses_bad_json(self):
        request = build()
        text = json.dumps(completed(request), ensure_ascii=False)
        self.assertEqual(ir.result_from_text(text, request)["status"], "completed")
        for raw in ("{broken", '{"a": 1, "a": 2}', "y" * (64 * 1024 + 1)):
            with self.subTest(raw=raw[:12]):
                with self.assertRaises(AppError):
                    ir.result_from_text(raw, request)


class StateTest(unittest.TestCase):
    def test_timeouts_use_request_time_while_waiting_and_update_time_while_running(self):
        from datetime import datetime, timedelta
        when = ir.parse_time(WHEN)
        request = build()
        # D-1206: 30분 → 10분(600초)으로 단축 — 시각 경계도 10분 기준으로 바꾼다
        self.assertEqual(ir.TIMEOUT_SECONDS, 10 * 60)
        self.assertEqual(ir.state_of(request, None, when + timedelta(minutes=9)), "queued")
        self.assertEqual(ir.state_of(request, None, when + timedelta(minutes=11)), "timeout")
        queued = completed(request, status="queued")
        self.assertEqual(ir.state_of(request, queued, when + timedelta(minutes=11)), "timeout")
        running = dict(completed(request, status="in_progress"), updated_at=(when + timedelta(minutes=10)).isoformat())
        self.assertEqual(ir.state_of(request, running, when + timedelta(minutes=19)), "in_progress")
        self.assertEqual(ir.state_of(request, running, when + timedelta(minutes=21)), "timeout")
        done = completed(request)
        self.assertEqual(ir.state_of(request, done, when + timedelta(days=1)), "completed")
        failed = completed(request, status="failed")
        self.assertEqual(ir.state_of(request, failed, when + timedelta(days=1)), "failed")


class DirectoryTest(unittest.TestCase):
    def test_only_absolute_local_folders_are_accepted(self):
        self.assertIsNone(ir.directory_problem("/tmp/requests"))
        self.assertIsNone(ir.directory_problem("C:\\work\\chanceblog-images"))
        for bad in ("", "   ", "images", "\\\\server\\share", "https://example.com/x", "C:\\work\\..\\x", "/tmp/" + "가" * 261, "/tmp/a\x00b"):
            with self.subTest(bad=bad[:16]):
                self.assertIsNotNone(ir.directory_problem(bad))


if __name__ == "__main__":
    unittest.main()
