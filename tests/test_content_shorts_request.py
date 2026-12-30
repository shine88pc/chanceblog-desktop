"""'쇼츠로 보내기' 요청·결과 규격(`content/shorts_request.py`, 결정 D-1201) 시험 — 순수 층, PySide6·파일·네트워크 없이 돈다.

지키는 것:
  1) 요청 규격 — 최상위 칸 정확히 12개(`crew.video-request/1`), 대본 3~14문장(각 24자 이하·한글 포함), 재료 0~20개(사진·영상 확장자·절대 경로),
     기본 `voice` 는 객체 `{"provider": "edge", "name": "", "rate": 0}`, `stock` 은 `pixabay`+`kenburns`, 자막 `Malgun Gothic`·굵게 굽기, 1080×1920·30fps.
  2) 본문 → 대본 — 사진 자리표시자·마크다운 표지를 지우고 24자 이하로 나눠 3문장보다 짧으면 고정 문장으로 거절, 원문 순서 유지.
  3) 결과 규격 — 완료일 때만 `output`(out/short.mp4·1080×1920·30fps·h264/yuv420p/aac)·`captions`(문장 수만큼 cues)·`audio`(edge|sapi, 폴백 칸 허용)·`credits`, 비용 0원.
  4) 상태 — 대기·진행은 10분(D-1206)이 지나면 시간 초과, 완료·실패는 그대로다.
  5) 엄격 JSON — 중복 키·NaN·64KB/128KB 초과·깊은 겹침 거절.
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import shorts_request as sr  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402

REQUEST_ID = "vd-20261230-145512-ab12"
WHEN = "2026-12-30T14:55:12+09:00"
KST = timezone(timedelta(hours=9))
BODY = "겨울 아침에는 자동차 시동이 늦게 걸릴 때가 많아요. 그럴 때는 배터리를 먼저 의심해 보세요. 추운 날에는 배터리 성능이 떨어져요. 단자를 깨끗이 닦아 주면 좋아요. 배터리 수명은 보통 삼 년에서 오 년이에요."
PHOTO = "C:\\Users\\tester\\Pictures\\battery.jpg"
CLIP = "C:\\Users\\tester\\Videos\\engine.mp4"


def build(**more):
    fields = dict(request_id=REQUEST_ID, title="겨울철 자동차 배터리 관리 3가지", body=BODY, materials=(PHOTO, CLIP), requested_at=WHEN)
    fields.update(more)
    return sr.build_request(**fields)


def completed_result(request, **overrides):
    sentences = len(request["script"])
    result = {
        "schema": sr.RESULT_SCHEMA, "request_id": request["request_id"], "status": "completed", "stage": "verify", "progress": 100,
        "output": {"path": "out/short.mp4", "width": 1080, "height": 1920, "fps": 30, "durationSec": 38.4, "bytes": 8421337, "sha256": "a" * 64,
                   "video_codec": "h264", "pix_fmt": "yuv420p", "audio_codec": "aac", "audio_hz": 48000, "channels": 2},
        "captions": {"ass": "out/subtitles.ass", "srt": "out/subtitles.srt", "cues": sentences, "burned": True},
        "audio": {"path": "out/voice.wav", "provider": "edge", "voice": "ko-KR-SunHiNeural", "fallback": True, "fallback_provider": "sapi", "fallback_voice": "Microsoft Heami Desktop",
                  "fallback_reason": "edge-tts 연결 실패"},
        "credits": [{"scene": 2, "provider": "pixabay", "id": "12345", "author": "tester", "page_url": "https://pixabay.com/videos/id-12345/"}],
        "cost_krw": 0, "warnings": [], "error": "", "updated_at": WHEN,
    }
    for key, value in overrides.items():
        result[key] = value
    return result


class RequestTest(unittest.TestCase):
    def test_the_default_request_has_exactly_twelve_keys_and_the_flat_voice_object(self):
        made = build()
        self.assertEqual(set(made), set(sr.REQUEST_KEYS))
        self.assertEqual(len(made), 12)
        self.assertEqual((made["schema"], made["requester"], made["source"]), ("crew.video-request/1", "chanceblog-desktop", "blog"))
        self.assertEqual(made["request_id"], REQUEST_ID)
        self.assertEqual(made["title"], "겨울철 자동차 배터리 관리 3가지")
        self.assertEqual(made["voice"], {"provider": "edge", "name": "", "rate": 0})
        self.assertEqual(made["stock"], {"provider": "pixabay", "fallback": "kenburns"})
        self.assertEqual(made["captions"], {"burn": True, "font": "Malgun Gothic"})
        self.assertEqual(made["format"], {"width": 1080, "height": 1920, "fps": 30})
        self.assertEqual(made["requested_at"], WHEN)
        self.assertEqual([(item["id"], item["kind"]) for item in made["materials"]], [("m1", "image"), ("m2", "video")])
        self.assertTrue(3 <= len(made["script"]) <= 14)
        for index, item in enumerate(made["script"]):
            self.assertEqual(set(item), {"text", "visual"})
            self.assertEqual(set(item["visual"]), {"kind", "asset", "query"})
            self.assertLessEqual(len(item["text"]), 24)
            self.assertTrue(sr.HANGUL.search(item["text"]))
            self.assertEqual(item["visual"]["kind"], "own" if index < 2 else "auto")
        self.assertEqual(made["script"][0]["visual"]["asset"], PHOTO)
        self.assertEqual(made["script"][1]["visual"]["asset"], CLIP)
        self.assertEqual([item["text"] for item in made["script"]], list(sr.script_from_body(BODY, title=made["title"])))

    def test_a_body_with_placeholders_and_markdown_is_split_into_short_korean_lines_in_original_order(self):
        body = "## 겨울 배터리\n\n{{사진 1}} 추운 날에는 시동이 안 걸릴 수 있어요. **배터리를 먼저 확인해 보세요.**\n- 겨울에는 배터리 성능이 절반까지 떨어집니다. [이미지 2]\n- 단자를 깨끗이 닦아 주면 좋아요."
        texts = sr.script_from_body(body, title="겨울 배터리")
        self.assertGreaterEqual(len(texts), 3)
        for text in texts:
            self.assertLessEqual(len(text), 24)
            self.assertNotIn("{{", text)
            self.assertNotIn("[", text)
            self.assertNotIn("#", text)
            self.assertNotIn("*", text)
        self.assertEqual(texts[0], "겨울 배터리")
        self.assertIn("추운 날에는 시동이 안 걸릴 수 있어요", " ".join(texts))
        long_body = "가나다라마바사 아자차카타파하 가나다라마바사 아자차카타파하 가나다라마바사 아자차카타파하. 둘째 문장이에요. 셋째 문장이에요."
        for text in sr.script_from_body(long_body):
            self.assertLessEqual(len(text), 24)
            self.assertTrue(sr.HANGUL.search(text))

    def test_a_short_or_empty_body_is_refused_with_a_fixed_sentence(self):
        for body in ("", "한 문장만 있어요.", "첫 문장이에요. 둘째 문장이에요."):
            with self.subTest(body=body):
                with self.assertRaises(AppError) as caught:
                    sr.script_from_body(body)
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")
                self.assertIn("세 문장 이상", caught.exception.slots["항목"])
        with self.assertRaises(AppError):
            build(body="짧아요.")

    def test_materials_are_deduplicated_capped_and_typed_by_extension(self):
        made = build(materials=(PHOTO, PHOTO, "C:\\Users\\tester\\Pictures\\b2.png", "C:\\Users\\tester\\Videos\\c.mov"))
        self.assertEqual([(item["id"], item["kind"], item["path"]) for item in made["materials"]],
                         [("m1", "image", PHOTO), ("m2", "image", "C:\\Users\\tester\\Pictures\\b2.png"), ("m3", "video", "C:\\Users\\tester\\Videos\\c.mov")])
        many = build(materials=tuple(f"C:\\Users\\tester\\Pictures\\p{index}.jpg" for index in range(30)))
        self.assertEqual(len(many["materials"]), 20)
        self.assertEqual(many["materials"][-1]["id"], "m20")

    def test_material_paths_must_be_local_absolute_paths_of_known_extensions(self):
        for bad in ("relative/a.jpg", "https://example.invalid/a.jpg", "\\\\server\\share\\a.jpg", "C:\\Users\\a\\..\\b.jpg", "C:\\Users\\a\\*.jpg",
                    "C:\\Users\\a\\CON.jpg", "C:\\Users\\a\\b.jpg:stream", "C:\\Users\\a\\b.gif", "C:\\Users\\a\\b.exe"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(sr.material_path_problem(bad))
        for good in (PHOTO, CLIP, "C:/Users/tester/a.webp", "C:\\Users\\tester\\a.WEBM"):
            with self.subTest(good=good):
                self.assertIsNone(sr.material_path_problem(good))
        self.assertIsNone(sr.material_path_problem("/home/tester/a.jpg", posix=True))

    def test_request_validation_refuses_every_shape_drift(self):
        base = build()
        drifts = [
            {**base, "schema": "crew.video-request/2"},
            {**base, "voice": "edge-tts"},
            {**base, "voice": {"provider": "google", "name": "", "rate": 0}},
            {**base, "voice": {"provider": "edge", "name": "", "rate": True}},
            {**base, "voice": {"provider": "edge", "name": "", "rate": 999}},
            {**base, "voice": {"provider": "edge", "name": "", "rate": 0, "fallback": "heami"}},
            {**base, "stock": {"provider": "pixabay", "fallback": "fade"}},
            {**base, "format": {"width": 1280, "height": 720, "fps": 30}},
            {**base, "captions": {"burn": False, "font": "Malgun Gothic"}},
            {**base, "requester": "other"},
            {**base, "extra": "no"},
            {**base, "script": base["script"][:2]},
            {**base, "script": [base["script"][0]] * 15},
            {**base, "script": [{"text": "가" * 25, "visual": {"kind": "auto", "asset": "", "query": ""}}, *base["script"][1:]]},
            {**base, "script": [{"text": "no hangul here", "visual": {"kind": "auto", "asset": "", "query": ""}}, *base["script"][1:]]},
            {**base, "script": [{"text": "한 문장이에요", "visual": {"kind": "own", "asset": "", "query": ""}}, *base["script"][1:]]},
            {**base, "script": [{"text": "한 문장이에요", "visual": {"kind": "stock", "asset": "", "query": ""}}, *base["script"][1:]]},
            {**base, "script": [{"text": "한 문장이에요", "visual": {"kind": "auto", "asset": PHOTO, "query": ""}}, *base["script"][1:]]},
            {**base, "materials": [{"id": "m1", "kind": "image", "path": PHOTO}, {"id": "m1", "kind": "image", "path": PHOTO}]},
            {**base, "materials": [{"id": "m1", "kind": "video", "path": PHOTO}]},
            {**base, "requested_at": "2026-12-30T14:55:12"},
            {**base, "request_id": "BAD_ID"},
        ]
        for index, data in enumerate(drifts):
            with self.subTest(index=index):
                with self.assertRaises(AppError) as caught:
                    sr.validate_request(data)
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")
                self.assertNotIn("C:\\Users", str(caught.exception) + repr(caught.exception.slots))

    def test_selected_sentences_keep_original_order_and_match_materials_in_order(self):
        texts = sr.script_from_body(BODY, title="겨울철 자동차 배터리 관리 3가지")
        self.assertGreaterEqual(len(texts), 4)
        made = build(selected=(4, 0, 2))
        self.assertEqual([item["text"] for item in made["script"]], [texts[0], texts[2], texts[4]])
        self.assertEqual(made["script"][0]["visual"], {"kind": "own", "asset": PHOTO, "query": ""})
        self.assertEqual(made["script"][1]["visual"], {"kind": "own", "asset": CLIP, "query": ""})
        self.assertEqual(made["script"][2]["visual"], {"kind": "auto", "asset": "", "query": ""})
        self.assertEqual(set(made), set(sr.REQUEST_KEYS))
        self.assertEqual(sr.request_from_text(json.dumps(made, ensure_ascii=False)), made, "선택해도 요청 규격은 그대로다")
        self.assertEqual([item["text"] for item in build()["script"]], list(texts[:sr.SCRIPT_MAX]), "기본은 모든 문장 선택 — 기존과 같다")
        self.assertEqual([item["text"] for item in build(selected=None)["script"]], list(texts[:sr.SCRIPT_MAX]))
        self.assertEqual([item["text"] for item in build(selected=tuple(range(len(texts))))["script"]], list(texts[:sr.SCRIPT_MAX]))

    def test_selection_refuses_fewer_than_three_sentences_and_bad_indices_with_fixed_sentences(self):
        texts = sr.script_from_body(BODY)
        with self.assertRaises(AppError) as caught:
            sr.select_sentences(texts, ())
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        self.assertIn("세 문장 이상 선택", caught.exception.slots["항목"])
        for selected in ((), (0,), (0, 1), (0, 1, 1)):
            with self.subTest(selected=selected):
                with self.assertRaises(AppError) as caught:
                    build(selected=selected)
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")
                self.assertIn("세 문장 이상 선택", caught.exception.slots["항목"])
        for bad in ((0, 1, len(texts)), (0, 1, -1), (True, 1, 2), ("0", 1, 2), "012", 3):
            with self.subTest(bad=bad):
                with self.assertRaises(AppError) as caught:
                    sr.select_sentences(texts, bad)
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")
                self.assertEqual(caught.exception.slots["항목"], "쇼츠 요청 — " + sr._R_SHAPE)

    def test_request_text_loading_refuses_duplicates_constants_oversize_and_depth(self):
        text = json.dumps(build(), ensure_ascii=False)
        self.assertEqual(sr.request_from_text(text)["request_id"], REQUEST_ID)
        with self.assertRaises(AppError):
            sr.request_from_text(text.replace('"title":', '"title": "x", "title":', 1))
        with self.assertRaises(AppError):
            sr.request_from_text(text.replace('"rate": 0', '"rate": NaN'))
        with self.assertRaises(AppError):
            sr.request_from_text(text + " " * (sr.MAX_REQUEST_BYTES + 1))
        with self.assertRaises(AppError):
            sr.request_from_text(json.dumps({"a": [[[[[[[[[[[[[[1]]]]]]]]]]]]]]}))


class ResultTest(unittest.TestCase):
    def test_completed_result_matches_the_crew_contract(self):
        request = build()
        result = completed_result(request)
        self.assertEqual(set(result), set(sr.RESULT_KEYS))
        self.assertEqual(sr.validate_result(result, request), result)
        self.assertEqual(sr.result_from_text(json.dumps(result, ensure_ascii=False), request)["output"]["path"], "out/short.mp4")

    def test_non_completed_results_have_null_fields_and_failed_needs_an_error(self):
        request = build()
        queued = completed_result(request, status="queued", stage="tts", progress=0, output=None, captions=None, audio=None, credits=[])
        self.assertEqual(sr.validate_result(queued, request)["status"], "queued")
        failed = completed_result(request, status="failed", stage="render", progress=40, output=None, captions=None, audio=None, credits=[], error="RENDER_FAILED: 실패")
        self.assertEqual(sr.validate_result(failed, request)["status"], "failed")
        for bad in ({**failed, "error": ""}, {**queued, "error": "boom"}, {**queued, "output": {"path": "out/short.mp4"}}, {**queued, "credits": [{"scene": 1}]}):
            with self.assertRaises(AppError):
                sr.validate_result(bad, request)

    def test_completed_result_refuses_drift_in_output_captions_audio_credits_or_cost(self):
        request = build()
        base = completed_result(request)
        drifts = [
            {**base, "cost_krw": 1},
            {**base, "progress": 99},
            {**base, "error": "x"},
            {**base, "stage": "done"},
            {**base, "output": {**base["output"], "path": "out/other.mp4"}},
            {**base, "output": {**base["output"], "width": 1280}},
            {**base, "output": {**base["output"], "sha256": "xyz"}},
            {**base, "output": {**base["output"], "audio_codec": "mp3"}},
            {**base, "captions": {**base["captions"], "cues": len(request["script"]) + 1}},
            {**base, "captions": {**base["captions"], "burned": False}},
            {**base, "audio": {**base["audio"], "provider": "google"}},
            {**base, "audio": {**base["audio"], "path": "out/other.wav"}},
            {**base, "credits": [{"scene": 99, "provider": "pixabay", "id": "1", "author": "a", "page_url": "https://pixabay.com/x/"}]},
            {**base, "credits": [{"scene": 1, "provider": "pixabay", "id": "1", "author": "a", "page_url": "http://example.invalid/"}]},
            {**base, "request_id": "vd-20261230-145512-ffff"},
            {**base, "extra": 1},
        ]
        for index, data in enumerate(drifts):
            with self.subTest(index=index):
                with self.assertRaises(AppError):
                    sr.validate_result(data, request)

    def test_state_moves_to_timeout_only_for_waiting_states(self):
        request = build()
        started = datetime(2026, 12, 30, 14, 55, 12, tzinfo=KST)
        self.assertEqual(sr.TIMEOUT_SECONDS, 10 * 60)                              # D-1206: 30분 → 10분
        self.assertEqual(sr.state_of(request, None, started + timedelta(minutes=9)), "queued")
        self.assertEqual(sr.state_of(request, None, started + timedelta(minutes=11)), "timeout")
        progress = {"schema": sr.RESULT_SCHEMA, "request_id": REQUEST_ID, "status": "in_progress", "stage": "render", "progress": 50, "output": None, "captions": None, "audio": None,
                    "credits": [], "cost_krw": 0, "warnings": [], "error": "", "updated_at": WHEN}
        self.assertEqual(sr.state_of(request, progress, started + timedelta(minutes=9)), "in_progress")
        self.assertEqual(sr.state_of(request, progress, started + timedelta(minutes=11)), "timeout")
        done = completed_result(request)
        self.assertEqual(sr.state_of(request, done, started + timedelta(days=1)), "completed")


if __name__ == "__main__":
    unittest.main()
