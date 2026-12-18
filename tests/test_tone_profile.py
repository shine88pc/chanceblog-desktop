"""말투 프로필 1단계(`content/tone_profile.py` 순수 추출 + `service/tone_profiles.py` 보관 + 명령줄 `tone`) 시험.
전부 임시 폴더이고 네트워크·실제 시크릿 없이 돈다. 원문이 프로필 파일·결과·오류에 남지 않는지를 표지 글로 확인한다."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import service_support as ss  # noqa: E402
from chanceblog_desktop.content import style_stats, tone_profile  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import cli, references, tone_profiles  # noqa: E402

MARKER = "표지낱말콰트로"
BODY_A = ("먼저 아침에 일어나면 창문을 열고 신선한 공기를 마십니다. 그리고 가볍게 몸을 움직이며 하루를 시작합니다.\n\n"
          "그러나 바쁜 날에는 이 순서를 지키기 어렵습니다. 그래서 전날 밤에 미리 준비해 두는 편이 좋습니다. "
          f"{MARKER} 같은 낱말이 있어도 프로필에는 남지 않아야 합니다.\n\n"
          "정리하면 작은 습관이 하루의 리듬을 만듭니다. 여러분도 오늘부터 시작해 보시겠어요?")
BODY_B = ("오늘은 동네 시장을 천천히 둘러봤어요. 신선한 채소가 가득했어요.\n\n"
          "특히 제철 과일이 눈에 띄었어요. 가격도 생각보다 착했어요. 다음에도 또 오고 싶어요.")


class ExtractTest(unittest.TestCase):
    def test_counts_endings_paragraphs_and_connectives(self):
        profile = tone_profile.extract([(BODY_A, "pasted"), (BODY_B, "pasted")])
        self.assertEqual(profile.texts, 2)
        self.assertEqual(profile.sentences, 12)
        self.assertEqual(profile.paragraphs, 5)
        self.assertEqual(sum(profile.length_buckets), 12)
        self.assertEqual(sum(profile.paragraph_buckets), 5)
        self.assertEqual(profile.end_formal + profile.end_polite + profile.end_plain + profile.end_other, 12)
        self.assertGreater(profile.end_formal, 0)
        self.assertGreater(profile.end_polite, 0)
        self.assertEqual(profile.questions, 1)
        words = dict(profile.connectives)
        self.assertEqual(words.get("먼저"), 1)
        self.assertEqual(words.get("그러나"), 1)
        self.assertEqual(words.get("그래서"), 1)
        self.assertEqual(words.get("정리하면"), 1)
        self.assertEqual(words.get("특히"), 1)
        self.assertIsNone(profile.headings)                     # 붙여 넣은 글은 소제목을 알 수 없다

    def test_matches_style_stats_totals(self):
        profile = tone_profile.extract([(BODY_A, "pasted")])
        stats = style_stats.analyze(BODY_A, "pasted")
        self.assertEqual((profile.sentences, profile.chars, profile.paragraphs),
                         (stats.sentences, stats.chars, stats.paragraphs))
        self.assertEqual((profile.end_formal, profile.end_polite, profile.end_plain, profile.end_other),
                         (stats.end_formal, stats.end_polite, stats.end_plain, stats.end_other))

    def test_no_original_words_in_result(self):
        profile = tone_profile.extract([(BODY_A, "pasted")])
        shown = repr(profile) + json.dumps(profile.to_dict(), ensure_ascii=False)
        self.assertNotIn(MARKER, shown)
        self.assertNotIn("창문", shown)
        for word, _count in profile.connectives:
            self.assertIn(word, tone_profile.CONNECTIVES)

    def test_markdown_headings_and_lists(self):
        text = "# 제목\n\n## 첫째\n\n본문 문장입니다. 둘째 문장입니다.\n\n- 항목 하나\n- 항목 둘\n\n## 둘째\n\n마지막 문장입니다."
        profile = tone_profile.extract([(text, "md")])
        self.assertEqual(profile.headings, 2)
        self.assertEqual(profile.list_blocks, 1)
        self.assertEqual(profile.sentences, 3)

    def test_connective_only_at_sentence_head(self):
        profile = tone_profile.extract([("그는 그러나라고 말했습니다. 그러나 결과는 달랐습니다.", "pasted")])
        self.assertEqual(dict(profile.connectives).get("그러나"), 1)

    def test_rejects_bad_input(self):
        for bad in ([], [(BODY_A, "pasted")] * (tone_profile.MAX_TEXTS + 1), [(BODY_A, "docx")], [("가" * 100_001, "pasted")]):
            with self.assertRaises(ValueError):
                tone_profile.extract(bad)

    def test_dict_round_trip_and_strict(self):
        profile = tone_profile.extract([(BODY_A, "pasted"), (BODY_B, "pasted")])
        self.assertEqual(tone_profile.ToneProfile.from_dict(profile.to_dict()), profile)
        broken = profile.to_dict()
        broken["sentences"] += 1
        with self.assertRaises(ValueError):
            tone_profile.ToneProfile.from_dict(broken)
        broken = profile.to_dict()
        broken["connectives"] = [[MARKER, 3]]
        with self.assertRaises(ValueError):
            tone_profile.ToneProfile.from_dict(broken)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="tone-")
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        self.ctx = ss.make_ctx(self.tmp, clock=ss.Clock(), repo="")
        self.ref_a = references.add_reference(self.ctx, title="참고 글 에이", body=BODY_A)
        self.ref_b = references.add_reference(self.ctx, title="참고 글 비", body=BODY_B)

    def test_create_list_open_delete(self):
        stored = tone_profiles.create_profile(self.ctx, name="내 말투", reference_ids=[self.ref_a.ref_id, self.ref_b.ref_id])
        self.assertEqual(stored.profile.texts, 2)
        listing = tone_profiles.list_profiles(self.ctx)
        self.assertEqual([entry.profile_id for entry in listing.entries], [stored.profile_id])
        self.assertEqual(tone_profiles.open_profile(self.ctx, stored.profile_id), stored)
        with self.assertRaises(AppError):                       # 확인 없이는 지우지 않는다
            tone_profiles.delete_profile(self.ctx, stored.profile_id, confirmed=False)
        tone_profiles.delete_profile(self.ctx, stored.profile_id, confirmed=True)
        self.assertEqual(tone_profiles.list_profiles(self.ctx).entries, ())
        self.assertEqual(references.open_reference(self.ctx, self.ref_a.ref_id).title, "참고 글 에이")   # 재료 글은 그대로

    def test_profile_file_has_no_original_text_or_title(self):
        stored = tone_profiles.create_profile(self.ctx, name="내 말투", reference_ids=[self.ref_a.ref_id])
        raw = (tone_profiles.folder_path(self.ctx) / f"profile-{stored.profile_id}.json").read_text(encoding="utf-8")
        self.assertNotIn(MARKER, raw)
        self.assertNotIn("참고 글 에이", raw)
        self.assertNotIn("창문", raw)
        self.assertEqual(json.loads(raw)["reference_ids"], [self.ref_a.ref_id])

    def test_rejects_and_writes_nothing(self):
        folder = tone_profiles.folder_path(self.ctx)
        cases = ({"name": "", "reference_ids": [self.ref_a.ref_id]},
                 {"name": "가" * 41, "reference_ids": [self.ref_a.ref_id]},
                 {"name": "이름", "reference_ids": []},
                 {"name": "이름", "reference_ids": [self.ref_a.ref_id, self.ref_a.ref_id]})
        for kwargs in cases:
            with self.assertRaises(AppError):
                tone_profiles.create_profile(self.ctx, **kwargs)
        with self.assertRaises(AppError):                       # 없는 재료 글
            tone_profiles.create_profile(self.ctx, name="이름", reference_ids=["zzzzzzzz"])
        self.assertFalse(folder.exists())

    def test_broken_file_skipped_and_open_refused(self):
        stored = tone_profiles.create_profile(self.ctx, name="내 말투", reference_ids=[self.ref_a.ref_id])
        path = tone_profiles.folder_path(self.ctx) / "profile-brokenid.json"
        path.write_text("{깨진 json", encoding="utf-8")
        listing = tone_profiles.list_profiles(self.ctx)
        self.assertEqual((len(listing.entries), listing.skipped), (1, 1))
        with self.assertRaises(AppError):
            tone_profiles.open_profile(self.ctx, "brokenid")
        self.assertTrue(path.exists())                          # 깨진 파일을 고치거나 지우지 않는다
        self.assertEqual(tone_profiles.open_profile(self.ctx, stored.profile_id).name, "내 말투")

    def test_bad_id_never_becomes_path(self):
        for bad in ("../secret", "ABC", "", "a" * 9):
            with self.assertRaises(AppError):
                tone_profiles.open_profile(self.ctx, bad)


class CliTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="tone-cli-")
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        self.ctx = ss.make_ctx(self.tmp, clock=ss.Clock(), repo="")
        self.ref = references.add_reference(self.ctx, title="참고 글", body=BODY_A)

    def run_cli(self, *argv):
        import io
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(list(argv), out=out, err=err, ctx=self.ctx)
        return code, out.getvalue() + err.getvalue()

    def test_tone_flow(self):
        code, shown = self.run_cli("tone", "refs")
        self.assertEqual(code, 0)
        self.assertIn(self.ref.ref_id, shown)
        code, shown = self.run_cli("tone", "create", "--name", "내 말투", "--ref", self.ref.ref_id)
        self.assertEqual(code, 0)
        self.assertIn("말투 프로필을 만들었습니다", shown)
        self.assertNotIn(MARKER, shown)
        profile_id = tone_profiles.list_profiles(self.ctx).entries[0].profile_id
        code, shown = self.run_cli("tone", "show", profile_id)
        self.assertEqual(code, 0)
        self.assertIn("종결어미", shown)
        code, shown = self.run_cli("tone", "delete", profile_id)
        self.assertNotEqual(code, 0)                            # --yes 없이는 지우지 않는다
        code, shown = self.run_cli("tone", "delete", profile_id, "--yes")
        self.assertEqual(code, 0)
        self.assertEqual(tone_profiles.list_profiles(self.ctx).entries, ())


if __name__ == "__main__":
    unittest.main()
