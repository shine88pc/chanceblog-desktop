"""입력 칸 정리 1차(INPUTS-1)의 '운영자 경로' 시험(PySide6 없이 돈다 — CI 와 같은 조건). 실제 어댑터·임시 폴더·가짜 보관소만 쓴다(진짜 키·로그인·네트워크 없음) — 사용자가 처음부터 끝까지 가는 **같은 길**을 컨트롤러로 따라가며
글을 쳐야 하는 칸과 누르는 횟수를 세고, 저장되는 값이 서비스가 받는 모양 그대로인지 본다.

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 고민 없이 적을 수 있는 칸만 치게 하고, 앱이 아는 값은 미리 채우거나 고르게 한다.

지키는 것(단계 = 누르기 한 번 또는 글 치기 한 칸 — 점검 보고서의 단위와 같다. 이전 판 수치는 같은 길을 이전 판에서 재 본 값이다):
  1) 새 블로그 연결(네이버·Blogger·GitHub Pages)을 빈 데이터 폴더에서 시작하면 칠 칸은 ID·주소 한 칸뿐이고(이름은 종류와 번호로 미리 들어 있다) 5단계다 — 이전 판은 이름과 ID 두 칸을 쳐야 해서 6단계였다(네이버는 주제 하나를 골라야 글 검토에 쓸 수 있어 7단계에서 6단계).
     저장되는 파일은 이름·별명·ID 가 서비스가 받는 모양 그대로이고 파일은 하나뿐이다.
  2) 주소를 통째로 붙여 넣으면 이전 판은 그 글을 그대로 저장했다(Blogger 번호 칸에 주소가 들어갔다). 지금은 네이버 아이디·Blogger 번호만 뽑아 저장하고, 모양이 틀리면 칸 옆에서 바로 알리고 서비스를 부르지 않는다.
  3) 네이버 블로그는 주요 주제 하나가 있어야 글 검토 태그가 되는데, 저장을 막지 않고 먼저 알리며 칩 한 번으로 채운다.
  4) Seed 는 처음 한 번만 대분류·중분류를 친다 — 등록한 Seed 가 하나라도 있으면 다음부터는 칩으로 고르고 낱말만 친다(칠 칸 3 → 1). 등록 → 승인 → 후보 미리 보기 → 후보 만들기까지 한 줄로 이어진다.
  5) Blogger 키 등록은 클라이언트 ID 가 글자로 보이고(모양 안내·어디서 만든 값인지 한 줄 포함) 클라이언트 비밀만 가려진다. 별칭은 두 칩(영문·한글)이고 바꾸기도 칩이다.
  6) 새 길로 저장한 값은 전체 백업을 만들고 복원해도 바이트까지 그대로다. 닫힌 빌드(Blogger 입력 없음)에서도 블로그 슬롯 연결은 그대로 된다.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import capability_support  # noqa: E402
import key_leak_support as leak  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.service import backup_flow as bflow  # noqa: E402
from chanceblog_desktop.service import blog_profiles as bp  # noqa: E402
from chanceblog_desktop.service import seed_manage as sm  # noqa: E402
from chanceblog_desktop.service import topic_files as tf  # noqa: E402
from chanceblog_desktop.topicdb import store as topic_store  # noqa: E402
from chanceblog_desktop.ui import blogs_adapter, candidates_adapter, seeds_adapter  # noqa: E402
from chanceblog_desktop.ui.core import blog_options as bo  # noqa: E402
from chanceblog_desktop.ui.core import blogs_view, candidates_view as cv, jobs, keys, seeds_view  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402
from test_ui_blogs_add import fields_of  # noqa: E402,I001
from test_ui_blogs_core import drive as blog_drive, load as blog_load, start_new  # noqa: E402,I001
from test_ui_candidates_service import drive as candidate_drive  # noqa: E402,I001
from test_ui_keys_adapter import Base as KeysBase, box_of  # noqa: E402,I001
from test_ui_keys_core import Env  # noqa: E402,I001
from test_ui_seeds_core import drive as seed_drive  # noqa: E402,I001

SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
KEY = leak.make_key("a")


def setUpModule():
    capability_support.blogger_input_on()                    # 열린 세계 — 닫힌 세계는 시험 안에서 따로 본다. 소스 상수는 False 그대로다(PCSEC1)


def tearDownModule():
    capability_support.blogger_input_off()


class Operator:
    """사용자가 한 일을 센다 — 누르기(메뉴·단추·칩 한 번)와 글 치기(칸 하나에 한 번)."""

    def __init__(self):
        self.clicks, self.typed = 0, []

    def click(self, times=1):
        self.clicks += times

    def type(self, name):
        self.typed.append(name)

    @property
    def steps(self):
        return self.clicks + len(self.typed)


def blank_required(controller):
    """폼에서 필수 표시가 붙었는데 아직 비어 있는 칸 → (쳐야 하는 칸들, 골라야 하는 칸들). 미리 채워 둔 칸은 비어 있지 않으니 사용자가 치지 않는다."""
    typed, picked = [], []
    for name, field in fields_of(controller).items():
        if not field["required"] or str(field["value"] or "").strip():
            continue
        (typed if field["kind"] in ("line", "ref", "words") else picked).append(name)
    return typed, picked


class BlogWorld(unittest.TestCase):
    """진짜 서비스 + 임시 폴더 — 화면이 저장하는 파일 그대로를 본다."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name)
        self.root = Path(self.ctx.workspace.root)
        self.provider = blogs_adapter.ServiceBlogsProvider(context_factory=lambda data_dir=None: self.ctx)

    def controller(self):
        controller = blogs_view.BlogsController(self.provider, jobs.JobRunner())
        blog_load(controller)
        return controller

    def stored(self):
        return {profile.key: profile for profile in bp.read_snapshot(self.ctx).profiles}

    def files(self):
        return sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob("*") if path.is_file() and path.name != "settings.json")

    def connect(self, kind, pasted, *, topic=None):
        """메뉴 → 블로그 추가 → 종류 → (비어 있는 필수 칸만) → 저장 — 사용자가 하는 순서 그대로. → (센 것, 열쇠, 저장 결과, 컨트롤러)."""
        op, controller = Operator(), self.controller()
        op.click()                                                               # 메뉴 '블로그 관리'
        key = start_new(controller, kind)
        op.click(2)                                                              # '블로그 추가' 와 종류 고르기
        typed, picked = blank_required(controller)
        for name in typed:
            op.type(name)
            controller.edit(name, pasted if name == "blog_ref" else "내 블로그")
        op.click(len(picked))
        if topic is not None:
            op.click()
            controller.toggle_choice("main_topics", topic)
        op.click()                                                               # 저장
        return op, key, blog_drive(controller, controller.start_save), controller, (typed, picked)


# ---- 1) 새 블로그 연결 ---------------------------------------------------------------------------------------------------------------------
class ConnectingABlogTest(BlogWorld):
    KINDS = (("naver", "example-blog", "네이버 블로그 1"), ("blogger", "2468013579", "Blogger 1"), ("github", "https://example.github.io/", "GitHub Pages 1"))

    def test_every_kind_asks_for_one_typed_box_only_and_takes_five_steps_and_writes_one_file(self):
        for kind, address, default_name in self.KINDS:
            with self.subTest(kind=kind):
                self.setUp()
                op, key, outcome, controller, (typed, picked) = self.connect(kind, address)
                self.assertEqual((typed, picked), (["blog_ref"], []), "사용자가 쳐야 하는 칸은 ID·주소 하나뿐이다 — 이름은 미리 들어 있다")
                self.assertEqual((op.typed, op.steps), (["blog_ref"], 5), "메뉴 · 블로그 추가 · 종류 · ID 한 칸 · 저장")
                self.assertEqual(outcome, ("started", "ok", False))
                slot = self.stored()[key]
                self.assertEqual((slot.display_name, slot.alias, slot.blog_ref), (default_name, default_name, address), "이름·별명이 같은 값으로 저장되고 ID·주소는 친 그대로다")
                self.assertEqual(self.files(), ["topic_engine/channel_profiles.json"], "쓴 파일은 블로그 파일 하나뿐이다")
                self.assertEqual([card["key"] for card in controller.view()["list"]["cards"]], [key], "저장하면 등록한 블로그의 카드가 된다")

    def test_a_pasted_address_is_cut_down_to_the_id_or_the_number_before_it_is_saved(self):
        for kind, pasted, want in (("naver", "https://blog.naver.com/example-blog/223456789", "example-blog"), ("naver", "https://blog.naver.com/PostList.naver?blogId=example_blog-1&categoryNo=3", "example_blog-1"),
                                   ("blogger", "https://www.blogger.com/blog/posts/2468013579", "2468013579"), ("blogger", "https://www.blogger.com/blogger.g?blogID=987654321#allposts", "987654321")):
            with self.subTest(kind=kind, pasted=pasted):
                self.setUp()
                op, key, outcome, _controller, _blank = self.connect(kind, pasted)
                self.assertEqual((outcome, self.stored()[key].blog_ref, op.steps), (("started", "ok", False), want, 5), "붙여 넣은 글에서 ID·번호만 저장되고 단계는 그대로다")

    def test_a_text_of_the_wrong_shape_is_said_at_once_beside_the_box_and_nothing_is_written(self):
        for kind, wrong, easy in (("naver", "내 블로그", "bf_err_ref_naver"), ("blogger", "example-blog", "bf_err_ref_blogger"), ("github", "example.github.io", "bf_err_ref_github")):
            with self.subTest(kind=kind):
                self.setUp()
                before = ss.tree_snapshot(self.root)
                controller = self.controller()
                start_new(controller, kind)
                controller.edit("blog_ref", wrong)
                self.assertEqual(fields_of(controller)["blog_ref"]["error"], T[easy], "저장을 누르기 전에 칸 옆에서 알린다")
                self.assertEqual(fields_of(controller)["blog_ref"]["value"], wrong, "친 글은 지워지지 않는다")
                status, problems = controller.start_save()
                self.assertEqual((status, list(problems)), ("invalid", ["blog_ref"]))
                self.assertEqual(ss.tree_snapshot(self.root), before, "서비스를 부르지 않았으니 아무것도 쓰이지 않았다")

    def test_a_naver_blog_without_a_topic_is_saved_but_says_one_is_needed_and_one_chip_click_fills_it(self):
        topic = bo.WORD_SUGGESTIONS["main_topics"][0]
        self.setUp()
        controller = self.controller()
        start_new(controller, "naver")
        field = fields_of(controller)["main_topics"]
        self.assertEqual((field["required_text"], field["warning"]), (T["bf_need_one"], T["bf_warn_topics_naver"]), "저장 전에 먼저 알린다")
        self.setUp()
        op, key, outcome, _controller, _blank = self.connect("naver", "example-blog", topic=topic)
        self.assertEqual((outcome, self.stored()[key].main_topics, op.steps), (("started", "ok", False), (topic,), 6), "칩 한 번이 더해져 6단계 — 이전 판은 칸 둘을 쳐서 7단계였다")

    def test_the_closed_build_connects_the_blog_slots_just_the_same(self):
        """닫힌 빌드(Blogger 키 입력이 없는 판)에서도 블로그 슬롯 연결은 키와 무관하게 그대로 된다."""
        from unittest import mock

        from chanceblog_desktop import capabilities
        with mock.patch.object(capabilities, "BLOGGER_OAUTH_INPUT", False):
            for kind, address, default_name in self.KINDS:
                with self.subTest(kind=kind):
                    self.setUp()
                    op, key, outcome, _controller, _blank = self.connect(kind, address)
                    self.assertEqual((outcome, self.stored()[key].display_name, op.steps), (("started", "ok", False), default_name, 5))


# ---- 2) Seed 등록 → 승인 → 후보 만들기 -------------------------------------------------------------------------------------------------------
class SeedToCandidatesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name)
        self.paths = tf.topic_paths(self.ctx.workspace)
        provider = seeds_adapter.ServiceSeedsProvider(context_factory=lambda data_dir=None: self.ctx)
        self.seeds = seeds_view.SeedsController(provider, jobs.JobRunner())
        self.seeds.apply_loaded(provider.load_seeds(SAFE, NEVER))

    def stored(self):
        return {seed.seed_id: seed for seed in sm.read_snapshot(self.ctx).seeds}

    def register(self, keyword, major="예시 대분류", minor="예시 중분류"):
        """메뉴 → 새 Seed 등록 → 낱말·대분류·중분류(칩이 있으면 고르고 없으면 친다) → 대상 종류·범위 칩 → 등록 — 사용자가 하는 순서 그대로."""
        op = Operator()
        op.click(2)                                                              # 메뉴 'Seed 관리' 와 '새 Seed 등록'
        self.seeds.open_new()
        wanted = {"keyword": keyword, "major": major, "minor": minor}
        for name in ("keyword", "major", "minor"):
            field = {item["name"]: item for item in self.seeds.drawer_view()["fields"]}[name]
            if field["pick"] and not field["custom"] and wanted[name] in [option["value"] for option in field["options"]]:
                op.click()                                                       # 칩 하나
                self.assertTrue(self.seeds.choose_option(name, wanted[name]), name)
            else:
                op.type(name)
                self.assertTrue(self.seeds.edit(name, wanted[name]), name)
        op.click(2)                                                              # 대상 종류와 범위 칩
        self.seeds.edit("target_type", "product")
        self.seeds.edit("scope", "naver_a")
        op.click()                                                               # 등록
        return op, seed_drive(self.seeds, self.seeds.start_create)

    def test_the_first_seed_types_the_two_categories_and_the_second_picks_them_from_chips(self):
        first, outcome = self.register("예시 낱말 하나")
        self.assertEqual((outcome[:2], first.typed, first.steps), (("started", "ok"), ["keyword", "major", "minor"], 8), "등록한 Seed 가 없으면 대분류·중분류 입력 칸이 처음부터 열려 있다 — 3칸을 친다")
        self.assertEqual(self.seeds.drawer, ("seed", "M001"))
        second, outcome = self.register("예시 낱말 둘")
        self.assertEqual((outcome[:2], second.typed, second.steps), (("started", "ok"), ["keyword"], 8), "이제 대분류·중분류는 칩 두 번이라 칠 칸은 낱말 하나 — 이전 판은 늘 3칸을 쳤다")
        seeds = self.stored()
        self.assertEqual([(seed.seed_id, seed.state) for seed in seeds.values()], [("M001", "proposed"), ("M002", "proposed")], "등록은 늘 승인 전이다")
        self.assertEqual((seeds["M002"].major, seeds["M002"].minor), (seeds["M001"].major, seeds["M001"].minor), "칩은 이미 등록한 낱말을 그대로 넣는다 — 철자가 달라져 갈라지지 않는다")

    def test_a_registered_seed_is_approved_and_the_candidate_screen_previews_and_makes_candidates_from_it(self):
        self.register("예시 낱말 하나")
        self.assertEqual(seed_drive(self.seeds, lambda **callbacks: self.seeds.start_state("approve", **callbacks))[:2], ("started", "ok"))
        self.assertEqual(self.stored()["M001"].state, "active")
        provider = candidates_adapter.ServiceCandidatesProvider(context_factory=lambda data_dir=None: self.ctx)
        controller = cv.CandidatesController(provider, jobs.JobRunner())
        controller.apply_loaded(provider.load_candidates(SAFE, NEVER))
        self.assertEqual(candidate_drive(controller, controller.start_preview), ("started", "ok"))
        preview = controller.preview
        self.assertEqual((preview.can_make, preview.lacks, preview.seeds_used), (True, (), 1), "승인한 Seed 한 개로 바로 후보를 만들 수 있다")
        self.assertGreater(preview.total_new, 0)
        controller.make_dialog()
        self.assertEqual(candidate_drive(controller, controller.start_make), ("started", "ok"))
        self.assertEqual(controller.notice, ("ok", f"후보 {preview.total_new}개를 만들었어요."))
        with topic_store.open_read_only(self.paths.database) as store:
            self.assertEqual(len(store.list_candidates()), preview.total_new)

    def test_a_seed_that_waits_for_approval_is_never_used_for_candidates(self):
        self.register("예시 낱말 하나")
        provider = candidates_adapter.ServiceCandidatesProvider(context_factory=lambda data_dir=None: self.ctx)
        preview = provider.preview_make(SAFE, NEVER)
        self.assertEqual((preview.can_make, preview.lacks, preview.seeds_proposed), (False, ("no_seed",), 1), "승인하기 전에는 후보 생성에 쓰이지 않는다")


# ---- 3) Blogger 키 등록과 별칭 바꾸기 ---------------------------------------------------------------------------------------------------------
class BloggerKeyPathTest(KeysBase):
    def test_the_registration_shows_the_client_id_as_text_and_only_the_secret_masked_and_the_alias_is_a_chip(self):
        env = Env(provider=self.provider)
        op = Operator()
        op.click(2)                                                              # 메뉴 '설정' 과 'Blogger 키 등록'
        draft = env.controller.open_register("blogger")
        rows = {row["name"]: row for row in draft.vm()["fields"]}
        self.assertEqual([(name, row["secret"]) for name, row in rows.items()], [("client_id", False), ("client_secret", True)], "클라이언트 ID 는 글자로, 비밀만 가려서")
        self.assertTrue(all(row["shape"].startswith("모양: ") for row in rows.values()), "칸마다 어떤 모양인지 보인다")
        self.assertEqual(rows["client_id"]["note"], T["keys_note_blogger_client_id"], "어디서 만든 값인지 한 줄")
        for name in rows:
            op.type(name)
        self.assertEqual(env.info("blogger").fixed_names, ("영문", "한글"), "별칭은 칩으로 고른다 — 칠 칸이 아니다")
        op.click()                                                               # 별칭 칩
        draft.set_alias("영문")
        op.click(2)                                                              # 다음 · 저장
        self.assertEqual((op.typed, op.steps), (["client_id", "client_secret"], 7))
        before = self.file_bytes()
        status, outcome = env.run(lambda **callbacks: env.controller.start_add("blogger", "", "영문", box_of("blogger", KEY), False, **callbacks))
        self.assertEqual((status, outcome[0]), ("started", "ok"))
        self.assertNotEqual(self.file_bytes(), before)
        self.assertNotIn(KEY.encode("utf-8"), self.file_bytes(), "비밀 값은 연결 파일에 쓰이지 않는다")
        self.assertEqual([entry.name for entry in env.info("blogger").entries], ["영문"])

    def test_the_rename_is_two_chips_and_the_closed_build_has_no_blogger_key_box(self):
        self.add("blogger", "영문")
        env = Env(provider=self.provider)
        info = env.info("blogger")
        dialog = env.controller.rename_dialog(info, info.entries[0])
        self.assertEqual([item["name"] for item in dialog["fixed"]], ["영문", "한글"], "다른 용도와 달리 입력 줄이 아니다")
        status, outcome = env.run(lambda **callbacks: env.controller.start_rename("blogger", info.entries[0].ref, "한글", **callbacks))
        self.assertEqual((status, outcome[0]), ("started", "ok"))
        self.assertEqual([entry.name for entry in env.info("blogger").entries], ["한글"])
        from unittest import mock

        from chanceblog_desktop import capabilities
        with mock.patch.object(capabilities, "BLOGGER_OAUTH_INPUT", False):
            self.assertIsNone(Env(provider=self.provider).controller.open_register("blogger"), "닫힌 빌드에는 Blogger 키 칸이 없다")


# ---- 4) 새 길로 저장한 값은 백업·복원을 거쳐도 그대로 ---------------------------------------------------------------------------------------------
class BackupRoundTripTest(BlogWorld):
    def test_blogs_and_seeds_saved_through_the_screens_come_back_byte_for_byte_after_a_full_backup_and_restore(self):
        op, key, outcome, _controller, _blank = self.connect("naver", "https://blog.naver.com/example-blog")
        self.assertEqual(outcome, ("started", "ok", False))
        seeds_provider = seeds_adapter.ServiceSeedsProvider(context_factory=lambda data_dir=None: self.ctx)
        seeds = seeds_view.SeedsController(seeds_provider, jobs.JobRunner())
        seeds.apply_loaded(seeds_provider.load_seeds(SAFE, NEVER))
        seeds.open_new()
        for name, value in (("keyword", "예시 낱말"), ("major", "예시 대분류"), ("minor", "예시 중분류"), ("target_type", "product"), ("scope", "naver_a")):
            seeds.edit(name, value)
        self.assertEqual(seed_drive(seeds, seeds.start_create)[:2], ("started", "ok"))
        before = {path.relative_to(self.root).as_posix(): path.read_bytes() for path in sorted(self.root.rglob("*")) if path.is_file()}
        self.assertEqual(sorted(before), ["settings.json", "topic_engine/channel_profiles.json", "topic_engine/seeds.json"])
        made = bflow.create_full_backup(self.ctx)
        for name in ("channel_profiles.json", "seeds.json"):
            (self.root / "topic_engine" / name).write_bytes(b"{}")                  # 데이터를 망가뜨린 뒤
        bflow.restore_full_backup(self.ctx, made.row.name, confirmed=True)           # 복원한다
        after = {name: (self.root / name).read_bytes() for name in before}
        self.assertEqual(after, before, "블로그 파일·Seed 파일·설정 파일이 바이트까지 그대로다")
        slot = self.stored()[key]
        self.assertEqual((slot.display_name, slot.alias, slot.blog_ref), ("네이버 블로그 1", "네이버 블로그 1", "example-blog"))
        self.assertEqual([(seed.seed_id, seed.state, seed.keyword) for seed in sm.read_snapshot(self.ctx).seeds], [("M001", "proposed", "예시 낱말")])
        cards = self.controller().view()["list"]["cards"]
        self.assertEqual([card["key"] for card in cards], [key], "복원한 데이터를 화면이 그대로 읽는다")


if __name__ == "__main__":
    unittest.main()
