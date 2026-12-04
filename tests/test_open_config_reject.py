"""켜기 묶음(OPEN C1, D-950에서 D-952·D-955) 4-e — '낯선 저장소 설정 검사'(GITCFG, M158 로 병합됨)가 내는 거절 오류 `PAGES_LOCAL_REPO_INVALID`(사유 `config`, `설정` 칸에 위험한 설정 줄의 **고정 이름들**)를
화면이 **전용 문장**으로 말한다. 지금까지는 이 오류가 '연결한 폴더가 chanceblog 저장소가 아니에요' 로 읽혀(폴더는 저장소가 맞는데 설정 줄이 문제다) 사용자가 엉뚱한 곳을 고칠 수 있었다.

GITCFG 가 병합되기 전(둘째 라운드까지)에는 서비스가 이 모양의 오류를 내지 않아 시험은 **같은 모양의 합성 오류**(코드·`사유`·`설정` 칸·세부 모양)로 화면 쪽만 시험했다. 병합된 지금(O4)은 두 가지를 더한다:
합성 오류 시험은 그대로 두고(화면이 서비스 없이도 같은 문장을 말하는지), `RealConfigErrorTest` 가 **진짜 `repo_config.unsafe_error`·`GitBranchBackend.inspect`(감싼 git 실행기)가 내는 오류**와 합성 오류가 같은 모양(코드·`사유`·`설정` 이름·세부 틀)인지,
화면이 진짜 오류도 같은 문장으로 말하는지, 진짜 고정 이름(위험 목록과 폴더 검사가 내는 것 전부)이 화면을 지나며 가려지거나 바뀌지 않는지를 견준다. 진짜 오류는 진짜 폴더(`.git/config`)를 파일로 만들어 얻고 git 은 한 번도 띄우지 않는다.
**연결 카드의 전용 문장은 지금 서비스에서는 나오지 않는다**(사실대로): 카드를 그리는 읽기 길(`read_connection` → `external.inspect_folder`)은 파일만 읽고 설정 줄을 검사하지 않으므로 이 거절은 git 을 부르는 길 —
폴더 연결·올리기 권한 확인·계획·올리기·병합 확인 — 의 실패 알림으로만 화면에 닿는다. 카드의 분기(`ConfigConnectionCardTest`)는 읽기 길이 앞으로 설정을 검사하게 될 때를 위한 대비이고 합성 오류로만 시험한다.
지키는 것: ① 이름이 문장에 들어간다 ② 값·세부·토큰 모양은 들어가지 않는다(세부는 읽지도 않고, 칸에 토큰 모양이 있어도 가려진다) ③ 어떻게 고치는지(줄을 지우거나 새로 받기)를 말한다 ④ 다른 사유(폴더 모양 넷·사유 없음)의 문장은 그대로다
⑤ 연결 카드와 실패 알림 둘 다 같은 이름을 말한다 ⑥ 문구 규칙(`~`·주소·코드·`{{`·약속 낱말 없음, 값 뒤 조사 없음)을 지킨다 ⑦ 진짜 오류와 합성 오류가 같은 모양이고 같은 문장을 만든다.
"""
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.publish import gitrepo, repo_config  # noqa: E402
from chanceblog_desktop.service import external  # noqa: E402
from chanceblog_desktop.service.backend import GitBranchBackend  # noqa: E402
from chanceblog_desktop.ui import pages_adapter  # noqa: E402
from chanceblog_desktop.ui.core import pages_text, text  # noqa: E402
from chanceblog_desktop.ui.core import post_rules as rules  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.open_state import OpenState  # noqa: E402
from chanceblog_desktop.ui.core.pages import Connection, PagesFailure  # noqa: E402
from chanceblog_desktop.ui.core.pages_fake import FakePagesProvider  # noqa: E402
from chanceblog_desktop.ui.core.pages_view import PagesController  # noqa: E402

T = text.T
CANARY = "CANARY_" + "설정값" + "_CFG"                                     # 값 자리에 들어가면 안 되는 표식(조립한 가짜)
FAKE_TOKEN = "gh" + "p_" + "A1b2C3d4E5" * 3 + "x1y2z3"                    # GitHub 토큰 모양의 가짜 값(조립했다)
NAMES = "core.fsmonitor, credential.helper"                               # GITCFG `unsafe_error` 의 `설정` 칸이 담는 모양(고정 이름들을 쉼표로 이은 것 — 여섯을 넘으면 ` 외 N개` 가 붙는다: `RealConfigErrorTest`)
DETAIL = f"이 저장소 설정에 명령을 실행하거나 올릴 곳을 바꿀 수 있는 줄이 있어요({NAMES}). 내가 직접 만든 저장소가 아니면 연결하지 마세요 — 줄의 값은 보이지 않아요 {CANARY}"


def config_error(names=NAMES, detail=DETAIL):
    """GITCFG `repo_config.unsafe_error` 와 같은 모양 — 코드는 기존 `PAGES_LOCAL_REPO_INVALID`, 칸은 `사유`·`설정`(진짜와 같은 모양인지는 `RealConfigErrorTest` 가 견준다)."""
    return AppError("PAGES_LOCAL_REPO_INVALID", {"사유": "config", "설정": names}, detail=detail)


def make_controller(problem=""):
    """가짜 공급자와 컨트롤러(열림 값은 올리기 길이 열린 모양으로 고정 — 이 시험은 스위치 상수를 읽지 않는다)."""
    provider = FakePagesProvider()
    provider.problem = problem
    controller = PagesController(provider, JobRunner())
    controller.read_open = lambda: OpenState(pages_push=True, pages_site=True)
    return provider, controller


def loaded(controller):
    """연결 정보를 읽어 받아 둔다(작업 하나를 돌리고 기다린다)."""
    results = {}
    job = controller.start_load(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure), on_cancel=lambda _payload: results.setdefault("cancelled", True))
    job.join(10)
    controller.apply_loaded(results["ok"])
    return results


class ConfigFailureSentenceTest(unittest.TestCase):
    def test_the_failure_names_the_settings_and_says_how_to_fix_it_and_never_shows_the_detail(self):
        failure = pages_adapter.failure_of(config_error())
        self.assertEqual((failure.kind, failure.code), ("fix_setup", "PAGES_LOCAL_REPO_INVALID"))
        self.assertIn(NAMES, failure.user_message)
        self.assertNotIn("저장소가 아니에요", failure.user_message, "폴더는 저장소가 맞다 — 옛 문장('chanceblog 저장소가 아니에요')으로 읽히면 엉뚱한 곳을 고친다")
        for how in ("그 줄을 지우거나", "저장소를 새로 받아 연결해 주세요", "직접 받은 저장소가 아니면 쓰지 마세요"):
            self.assertIn(how, failure.user_message, how)
        self.assertNotIn(CANARY, failure.user_message, "오류의 세부는 화면에 나가지 않는다")
        self.assertNotIn(DETAIL[:30], failure.user_message)

    def test_a_token_shaped_value_in_the_names_slot_is_masked_even_if_a_future_service_put_it_there(self):
        failure = pages_adapter.failure_of(config_error(f"core.fsmonitor, {FAKE_TOKEN} 외 2개"))
        self.assertNotIn(FAKE_TOKEN, failure.user_message)
        self.assertIn("core.fsmonitor", failure.user_message)
        self.assertIn("[가림", failure.user_message)

    def test_a_long_names_slot_is_cut_to_one_line_of_the_limit_and_control_characters_are_not_kept(self):
        long_names = ", ".join(f"filter.{index}.clean" for index in range(60)) + "\n줄바꿈\t탭"
        failure = pages_adapter.failure_of(config_error(long_names))
        self.assertNotIn("\n", failure.user_message)
        self.assertNotIn("\t", failure.user_message)
        names_part = failure.user_message.split("설정 이름: ", 1)[1].split(". 직접 받은", 1)[0]
        self.assertLessEqual(len(names_part), pages_adapter.CONFIG_FAILURE_NAMES_LIMIT + 2, "화면에 말하는 이름들은 상한을 넘지 않는다(끝의 줄임표 한 글자 안팎)")
        self.assertLessEqual(len(failure.user_message), 200, "알림 한 장은 화면 글 상한(200자) 안이어야 고치는 방법이 끝에서 잘리지 않는다")
        provider, controller = make_controller()
        loaded(controller)
        controller.pending = {"kind": "connect"}
        controller.apply_write_failed(failure)
        shown = controller.conn_notice[1]
        self.assertEqual(shown, failure.user_message, "화면이 알림을 한 번 더 줄이지 않았다 — 끝의 안내(연결해 주세요)까지 그대로다")
        self.assertTrue(shown.endswith("저장소를 새로 받아 연결해 주세요."))

    def test_an_empty_or_missing_names_slot_says_the_names_are_unknown_and_still_says_how_to_fix(self):
        for slots in ({"사유": "config", "설정": ""}, {"사유": "config"}):
            with self.subTest(slots=slots):
                failure = pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_INVALID", slots, detail=DETAIL))
                self.assertIn(T["pg_config_unnamed"], failure.user_message)
                self.assertIn("그 줄을 지우거나", failure.user_message)
                self.assertNotIn(CANARY, failure.user_message)

    def test_the_other_reasons_keep_their_own_sentences(self):
        for reason in ("length", "control", "network", "url"):
            failure = pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_INVALID", {"사유": reason, "설정": NAMES}, detail=DETAIL))
            self.assertEqual((failure.kind, failure.user_message), ("folder_shape", T["pg_fail_shape"]), reason)
        for slots in ({}, {"사유": "other"}, {"사유": CANARY}):
            failure = pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_INVALID", slots, detail=DETAIL))
            self.assertEqual((failure.kind, failure.user_message), ("fix_setup", T["pg_fail_repo_invalid"]), slots)
        for code in ("PAGES_LOCAL_REPO_DIRTY", "PAGES_LOCAL_REPO_NOT_MAIN", "SETTINGS_INVALID"):
            failure = pages_adapter.failure_of(AppError(code, {"사유": "config", "설정": NAMES}, detail=DETAIL))
            self.assertNotIn(NAMES, failure.user_message, "다른 오류 코드는 `사유`·`설정` 칸이 있어도 이름을 말하지 않는다")

    def test_the_failure_reaches_the_screen_as_a_fix_setup_notice_and_asks_for_a_new_connection_read(self):
        provider, controller = make_controller()
        loaded(controller)
        failure = pages_adapter.failure_of(config_error())
        controller.pending = {"kind": "connect"}
        todo = controller.apply_write_failed(failure)
        self.assertEqual(controller.conn_notice, ("error", failure.user_message))
        self.assertTrue(todo["reload_connection"], "설정 문제는 연결 카드를 다시 읽게 한다(옛 폴더 오류와 같다)")
        self.assertNotIn(CANARY, repr(controller.conn_notice))


class ConfigConnectionCardTest(unittest.TestCase):
    def test_the_provider_turns_a_config_rejection_at_read_time_into_the_invalid_connection_with_the_names(self):
        provider = pages_adapter.ServicePagesProvider(None, context_factory=lambda **kwargs: object())
        with mock.patch.object(pages_adapter.ServicePagesProvider, "_connection_call", side_effect=config_error()):
            found = provider.load_connection(lambda *a: None, lambda: False)
        self.assertEqual((found.state, found.problem, found.code, found.names), ("invalid", "config", "PAGES_LOCAL_REPO_INVALID", NAMES))
        self.assertNotIn(CANARY, repr(found), "값 객체에도 세부는 없다")

    def test_the_card_says_the_names_and_keeps_the_change_and_disconnect_buttons(self):
        provider, controller = make_controller("config")
        loaded(controller)
        view = controller.connection_view()
        self.assertEqual(view["state"], "invalid")
        self.assertEqual(view["lines"][0], T["pg_conn_bad_title"])
        self.assertIn("core.fsmonitor, credential.helper", view["lines"][1])
        self.assertNotIn("저장소가 아니에요", view["lines"][1])
        self.assertEqual([item["name"] for item in view["buttons"]], ["change", "disconnect"])

    def test_the_view_masks_and_cuts_the_names_once_more_and_falls_back_when_they_are_empty(self):
        provider, controller = make_controller()
        controller.connection, controller.conn_state = Connection("invalid", problem="config", code="PAGES_LOCAL_REPO_INVALID", names=f"core.fsmonitor, {FAKE_TOKEN}"), "ready"
        line = controller.connection_view()["lines"][1]
        self.assertNotIn(FAKE_TOKEN, line)
        self.assertIn("core.fsmonitor", line)
        controller.connection = Connection("invalid", problem="config", code="PAGES_LOCAL_REPO_INVALID", names="")
        self.assertIn(T["pg_config_unnamed"], controller.connection_view()["lines"][1])


class ConfigCardNamesCapTest(unittest.TestCase):
    """시험 렌즈 G-3(Q24·Q25) — 연결 카드가 말하는 이름들은 160자에서 한 줄로 잘린다(알림은 80자 — 위 시험). 어댑터(`CONFIG_NAMES_LIMIT`)와 화면(`connection_view`)이 각각 자르므로 둘 다 본다."""

    LONG = ", ".join(f"filter.{index:03d}.clean" for index in range(200))                 # 3,000자가 넘는 이름 목록

    def names_part(self, line):
        head, tail = T["pg_conn_bad_config"].split("{names}")
        self.assertTrue(line.startswith(head) and line.endswith(tail), "카드 문장의 앞뒤가 그대로다")
        return line[len(head):len(line) - len(tail)]

    def test_the_adapter_cuts_the_names_for_the_card_to_the_card_limit(self):
        self.assertEqual(pages_adapter.CONFIG_NAMES_LIMIT, 160)
        provider = pages_adapter.ServicePagesProvider(None, context_factory=lambda **kwargs: object())
        with mock.patch.object(pages_adapter.ServicePagesProvider, "_connection_call", side_effect=config_error(self.LONG)):
            found = provider.load_connection(lambda *a: None, lambda: False)
        self.assertLessEqual(len(found.names), pages_adapter.CONFIG_NAMES_LIMIT + 1, "카드에 말하는 이름들은 한 줄 160자(끝의 줄임표 한 글자 안팎)다")
        self.assertGreater(len(found.names), 100, "이름이 모두 사라지지 않았다(잘리기만 했다)")
        self.assertNotIn("\n", found.names)

    def test_the_view_cuts_again_to_the_same_limit_even_when_a_longer_list_reaches_it(self):
        provider, controller = make_controller()
        controller.connection, controller.conn_state = Connection("invalid", problem="config", code="PAGES_LOCAL_REPO_INVALID", names=self.LONG), "ready"
        names = self.names_part(controller.connection_view()["lines"][1])
        self.assertLessEqual(len(names), 161, "화면이 한 번 더 자른다 — 이름 목록이 카드 상한을 넘어 오지 않는다")
        self.assertGreater(len(names), 100)
        self.assertTrue(names.startswith("filter.000.clean"))


class ConfigTextRulesTest(unittest.TestCase):
    KEYS = ("pg_conn_bad_config", "pg_fail_config", "pg_config_unnamed")

    def test_the_three_new_sentences_follow_the_wording_rules_of_every_pages_text(self):
        for key in self.KEYS:
            value = pages_text.PAGES_T[key]
            with self.subTest(key=key):
                self.assertIs(T[key], value)
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
                self.assertNotRegex(value, r"Traceback|Exception|Error\b")
                self.assertNotIn(chr(0x7E), value)
                self.assertNotIn("://", value)
                self.assertNotIn("{{", value)
                self.assertNotRegex(re.sub(r"\{names\}", "", value), r"\{")
                self.assertNotRegex(value, r"[}]([’”']?)( ?)(으로|로|은|는|이|가|을|를|과|와|이나|나|이라|라|이에요|예요)(?![가-힣])")

    def test_the_card_and_the_notice_say_what_is_wrong_who_may_use_the_folder_and_how_to_fix_it_in_easy_words(self):
        for key, parts in (("pg_conn_bad_config", ("Git 설정에 위험할 수 있는 줄이 있어", "앱은 그 줄의 값을 보여 주지 않아요", "직접 받은 chanceblog 저장소가 아니라면 이 폴더를 쓰지 마세요", "그 줄을 지우거나 chanceblog 저장소를 새로 받은 뒤 그 폴더를 연결해 주세요")),
                           ("pg_fail_config", ("Git 설정에 위험할 수 있는 줄이 있어", "직접 받은 저장소가 아니면 쓰지 마세요", "그 줄을 지우거나 저장소를 새로 받아 연결해 주세요"))):
            value = pages_text.PAGES_T[key]
            self.assertEqual(re.findall(r"\{([^{}]*)\}", value), ["names"], key)
            for part in parts:
                self.assertIn(part, value, key)

    def test_the_notice_sentence_fits_the_screen_text_limit_even_with_the_longest_allowed_names(self):
        worst = pages_text.PAGES_T["pg_fail_config"].format(names="가" * (pages_adapter.CONFIG_FAILURE_NAMES_LIMIT + 1))
        self.assertLessEqual(len(worst), 200, "이름들이 상한을 넘겨 줄임표가 붙어도(한 글자) 문장 전체가 화면 글 상한 200자 안이다")

    def test_the_old_repo_sentences_are_untouched(self):
        self.assertIn("연결한 폴더가 chanceblog 저장소가 아니에요", T["pg_fail_repo_invalid"])
        self.assertIn("연결한 폴더가 chanceblog 저장소가 아니에요", T["pg_conn_bad_repo"])


VALUE_CANARY = "CANARY_" + "LINEVALUE" + "_CFG"                                                          # 폴더 안 설정 줄의 값 자리에 두는 표식(조립한 가짜 — 설정 글자 규칙에 걸리지 않게 ASCII)
DANGEROUS_CONFIG = ("[core]\n\trepositoryformatversion = 0\n\tfsmonitor = " + VALUE_CANARY + "\n[credential]\n\thelper = !" + VALUE_CANARY + "\n"
                    "[remote \"origin\"]\n\turl = https://github.com/shine88pc/chanceblog.git\n")           # 위험한 줄 둘 — 줄의 값은 어디에도 나오면 안 된다
LONG_LABEL_COUNT = 9                                                                                    # 여섯을 넘는 이름 목록(` 외 N개` 가 붙는 모양)


CLEAN_CONFIG = "[core]\n\trepositoryformatversion = 0\n[remote \"origin\"]\n\turl = https://github.com/shine88pc/chanceblog.git\n"                 # 위험한 줄이 없는 평범한 저장소 설정


class FolderTools:
    """진짜 폴더(`.git/config` 만 있는 가짜 저장소)를 임시 폴더에 만드는 도우미 — git 은 띄우지 않는다."""

    def temp_dir(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        return Path(holder.name)

    def folder(self, config_text=DANGEROUS_CONFIG):
        root = self.temp_dir() / "repo"
        (root / ".git").mkdir(parents=True)
        (root / ".git" / "HEAD").write_bytes(b"ref: refs/heads/main\n")
        (root / ".git" / "config").write_bytes(config_text.encode("utf-8") if isinstance(config_text, str) else config_text)
        return root


class RealConfigErrorTest(FolderTools, unittest.TestCase):
    """O4 — GITCFG(M158)가 병합된 뒤 합성 오류(`config_error`)를 **진짜 오류**와 대조한다(D-955 ⑤). 진짜 오류는 `repo_config.unsafe_error` 가 직접 내거나(이름 목록), 진짜 폴더를 파일로 만들어
    `GitBranchBackend.inspect`(`gitrepo.guarded` 로 감싼 git 실행기)가 git 을 띄우기 전에 내는 것이다. git 은 한 번도 띄우지 않는다."""

    def refused(self, root):
        """진짜 서비스의 길 — 감싼 git 실행기가 낯선 설정을 보고 git 을 띄우기 전에 진짜 거절 오류를 낸다."""
        started = []
        backend = GitBranchBackend(git=lambda *args, **kwargs: started.append(args))
        with self.assertRaises(AppError) as caught:
            backend.inspect(root)
        self.assertEqual(started, [], "git 을 띄우기 전에 거절했다 — 낯선 설정은 명령을 실행하지 못한다")
        return caught.exception

    def real_labels(self):
        found = [label for _, label, _ in repo_config.RISK_RULES]
        return found + [repo_config.HTTP_LABEL, repo_config.NETWORK_LABEL, repo_config.COMMANDISH_LABEL, repo_config.ALTERNATES_QUOTED, repo_config.ALTERNATES_NETWORK]

    def test_the_synthetic_error_has_the_same_code_slot_names_reason_and_detail_frame_as_the_real_one(self):
        real = repo_config.unsafe_error(["core.fsmonitor", "credential.helper"])
        fake = config_error()
        self.assertEqual((fake.code, real.code), ("PAGES_LOCAL_REPO_INVALID", "PAGES_LOCAL_REPO_INVALID"), "새 오류 코드를 만들지 않았다 — 기존 코드 그대로")
        self.assertEqual(sorted(real.slots), sorted(fake.slots), "칸 이름이 같다")
        self.assertEqual(sorted(real.slots), ["사유", "설정"])
        self.assertEqual(real.slots["사유"], fake.slots["사유"])
        self.assertEqual(real.slots["사유"], repo_config.REASON, "서비스의 고정 낱말")
        self.assertEqual(pages_adapter.CONFIG_REASON, repo_config.REASON, "화면이 보는 낱말이 서비스가 담는 낱말과 글자까지 같다(화면 층은 서비스 모듈을 가져오지 않아 값을 따로 둔다)")
        self.assertEqual(real.slots["설정"], NAMES, "합성 이름 칸은 진짜 함수가 같은 이름으로 만드는 글이다")
        self.assertEqual(real.slots["설정"], fake.slots["설정"])
        frame = lambda detail, names: detail.replace(names, "{names}")  # noqa: E731
        self.assertEqual(frame(real.detail, real.slots["설정"]), frame(DETAIL, NAMES).replace(" " + CANARY, ""), "세부의 틀(앞뒤 문장)이 같다 — 합성 오류의 표식은 화면이 세부를 읽지 않음을 보려고 뒤에 붙인 것이다")

    def test_the_names_slot_lists_at_most_six_fixed_labels_then_a_count_of_the_rest(self):
        labels = self.real_labels()
        self.assertGreater(len(labels), LONG_LABEL_COUNT)
        for count in (1, 2, 6, 7, LONG_LABEL_COUNT):
            with self.subTest(count=count):
                real = repo_config.unsafe_error(labels[:count])
                self.assertEqual(real.slots["설정"], ", ".join(labels[:min(count, 6)]) + (f" 외 {count - 6}개" if count > 6 else ""))
                self.assertEqual(real.slots["사유"], "config")

    def test_a_real_folder_with_dangerous_lines_is_refused_before_git_starts_and_the_error_carries_only_fixed_names(self):
        root = self.folder()
        self.assertEqual(repo_config.scan_folder(root), ["core.fsmonitor", "credential.helper"])
        error = self.refused(root)
        self.assertEqual((error.code, error.slots), ("PAGES_LOCAL_REPO_INVALID", {"사유": repo_config.REASON, "설정": NAMES}))
        for where, value in (("slots", repr(error.slots)), ("detail", error.detail), ("log_line", error.log_line()), ("str", str(error)), ("rendered", repr(error.rendered()))):
            self.assertNotIn(VALUE_CANARY, value, f"설정 줄의 값이 {where} 에 나왔다")
        self.assertEqual(error.slots["설정"], repo_config.unsafe_error(repo_config.scan_folder(root)).slots["설정"])

    def test_the_screen_says_the_same_dedicated_sentence_for_the_real_error_and_the_synthetic_one(self):
        real = self.refused(self.folder())
        for action in ("read", "plan", "connect", "disconnect", "access", "publish", "merge", "abandon", "deploy", "legacy"):
            with self.subTest(action=action):
                got, want = pages_adapter.failure_of(real, action=action), pages_adapter.failure_of(config_error(), action=action)
                self.assertEqual((got.kind, got.code, got.user_message), (want.kind, want.code, want.user_message))
                self.assertEqual((got.kind, got.code), ("fix_setup", "PAGES_LOCAL_REPO_INVALID"))
                self.assertEqual(got.user_message, T["pg_fail_config"].format(names=NAMES))
                self.assertNotIn("저장소가 아니에요", got.user_message, "서비스 자신의 풀이는 옛 문장('chanceblog 저장소가 아니에요')이다 — 화면이 그 문장 대신 전용 문장을 말한다")
                self.assertNotIn(VALUE_CANARY, got.user_message)
        self.assertIn("저장소가 아니에요", real.rendered().message, "대조: 서비스가 이 오류를 스스로 풀면 옛 문장이다 — 그래서 화면이 사유를 보고 문장을 바꾼다")

    def test_connecting_a_real_folder_with_dangerous_lines_reaches_the_screen_as_the_dedicated_notice(self):
        root = self.folder()
        started = []
        context = types.SimpleNamespace(backend=GitBranchBackend(git=lambda *args, **kwargs: started.append(args)), settings=None)
        provider = pages_adapter.ServicePagesProvider(None, context_factory=lambda **kwargs: context)
        with self.assertRaises(PagesFailure) as caught:
            provider.connect(types.SimpleNamespace(folder=str(root)), lambda *args: None, lambda: False)
        self.assertEqual(started, [], "폴더 연결(진짜 서비스 길)이 git 을 띄우지 않았다")
        failure = caught.exception
        self.assertEqual((failure.kind, failure.code, failure.user_message), ("fix_setup", "PAGES_LOCAL_REPO_INVALID", T["pg_fail_config"].format(names=NAMES)))
        self.assertNotIn(VALUE_CANARY, failure.user_message)
        provider2, controller = make_controller()
        loaded(controller)
        controller.pending = {"kind": "connect"}
        todo = controller.apply_write_failed(failure)
        self.assertEqual(controller.conn_notice, ("error", failure.user_message), "진짜 오류에서 온 실패도 연결 카드 알림으로 보인다")
        self.assertTrue(todo["reload_connection"])

    def test_every_fixed_name_the_real_checks_can_give_passes_the_screen_unchanged(self):
        labels = self.real_labels()
        crafted = (b"\xff\xfe[core\n",                                                     # 읽을 수 없는 글자 모양
                   "[core]\n\trepositoryformatversion = 0\n\tworktree = /elsewhere\n",       # 작업 폴더를 바꾼다
                   "[http \"https://example.test/\"]\n\tproxy = https://proxy.test/\n",      # 주소별 접속 설정
                   "[core]\n\tsomething = \\\\server\\share\\x\n")                            # 네트워크 경로 모양의 값
        for config_text in crafted:
            labels += repo_config.scan_folder(self.folder(config_text))
        root = self.folder()
        (root / ".git" / "commondir").write_text("../other\n", encoding="utf-8")
        (root / ".git" / "objects" / "info").mkdir(parents=True)
        (root / ".git" / "objects" / "info" / "alternates").write_bytes(b"\\\\server\\share\\objects\n")
        labels += repo_config.scan_folder(root)
        elsewhere = self.temp_dir()
        (elsewhere / ".git").write_text("gitdir: ../elsewhere\n", encoding="utf-8")                # `.git` 이 폴더가 아니라 파일
        labels += repo_config.scan_folder(elsewhere)
        self.assertGreater(len(set(labels)), len(set(self.real_labels())), "만들어 본 폴더들에서 위험 목록 밖의 폴더 검사 이름도 나왔다")
        for label in dict.fromkeys(labels):
            with self.subTest(label=label):
                self.assertEqual(rules.shown(label, 400), label, "고정 이름이 가려지거나 줄어 말해지지 않는다(값이 아니라 이름이다)")

    def test_the_longest_real_name_lists_fit_the_card_and_the_notice_and_keep_the_fix_instructions(self):
        longest = sorted(dict.fromkeys(self.real_labels()), key=len, reverse=True)[:LONG_LABEL_COUNT]
        error = repo_config.unsafe_error(longest)
        self.assertTrue(error.slots["설정"].endswith(f" 외 {LONG_LABEL_COUNT - 6}개"))
        self.assertGreater(len(error.slots["설정"]), 300, "진짜 이름 목록은 합성 예보다 훨씬 길 수 있다")
        failure = pages_adapter.failure_of(error)
        self.assertLessEqual(len(failure.user_message), 200, "알림 한 장은 화면 글 상한 안이다")
        for how in ("그 줄을 지우거나", "저장소를 새로 받아 연결해 주세요", "직접 받은 저장소가 아니면 쓰지 마세요"):
            self.assertIn(how, failure.user_message, "긴 이름 목록이어도 고치는 방법이 끝에서 잘리지 않는다")
        self.assertNotIn("\n", failure.user_message)
        card = pages_adapter.config_names(error)
        self.assertLessEqual(len(card), pages_adapter.CONFIG_NAMES_LIMIT + 1)
        self.assertTrue(error.slots["설정"].startswith(card.rstrip("…")), "자르기만 했다(바꾸지 않았다)")
        provider = pages_adapter.ServicePagesProvider(None, context_factory=lambda **kwargs: object())
        with mock.patch.object(pages_adapter.ServicePagesProvider, "_connection_call", side_effect=error):
            found = provider.load_connection(lambda *a: None, lambda: False)
        self.assertEqual((found.state, found.problem, found.code, found.names), ("invalid", "config", "PAGES_LOCAL_REPO_INVALID", card))


COMMIT = "a" * 40
BRANCH = "refs/heads/desktop/2026-12-02-ko-test"
NETWORK_SHAPES = {                                                                                      # 앱이 실제로 쓰는 받기·원격 읽기·올리기 모양(`gitrepo.py`·`pages.py` 의 호출과 같은 인자)
    "받기(fetch)": tuple(gitrepo.FETCH_MAIN_ARGS),
    "원격 읽기(ls-remote)": ("ls-remote", "--exit-code", "origin", BRANCH),
    "올리기(push)": ("push", "--porcelain", "--no-verify", "origin", f"{COMMIT}:{BRANCH}"),
    "올리기 점검(push --dry-run)": ("push", "--dry-run", "--porcelain", "--no-verify", "origin", f"{COMMIT}:refs/heads/desktop/check-aaaaaaaa"),
}
LOCAL_SHAPES = {                                                                                        # 이 PC 안의 읽기·쓰기 명령 — 같은 가드를 지난다
    "status": ("status", "--porcelain", "-z", "--untracked-files=no"), "rev-parse": ("rev-parse", "HEAD"), "log": ("log", "-1", "--format=%H"),
    "merge": ("merge", "--ff-only", "refs/remotes/origin/main"), "config": ("config", "--get", "remote.origin.url"), "commit-tree": ("commit-tree", COMMIT + "^{tree}", "-m", "x"),
}


class GuardedGitCommandsTest(FolderTools, unittest.TestCase):
    """O5 · S1 R3-5(변이 G02) — 위험한 설정 줄이 있는 낯선 폴더 × `GitBranchBackend.git`(= `gitrepo.guarded`)의 **받기·올리기·원격 읽기 모양 명령**은 git 을 띄우기 전에
    `PAGES_LOCAL_REPO_INVALID`(사유 `config`)로 거절된다. 켠 판은 받기·올리기가 실제로 나가는 첫 판인데 `guarded` 가 `--version` 만 빼고 모든 명령을 보는지를 진짜 git 시험(`test_pages_repo_config`)은 못박지 않았다
    (그 면제를 `fetch`·`push`·`ls-remote` 까지 넓힌 변이가 모두 초록). 가짜 실행기로 '실행기가 불리지 않음' 을 보고, 위험한 줄이 없는 폴더는 같은 명령이 인자 그대로 실행기에 닿음을 대조한다."""

    def backend(self):
        started = []
        return GitBranchBackend(git=lambda *args, **kwargs: started.append((args, kwargs))), started

    def test_every_network_shaped_command_on_a_risky_folder_is_refused_before_the_runner_is_called(self):
        root = self.folder()
        for name, args in {**NETWORK_SHAPES, **LOCAL_SHAPES}.items():
            with self.subTest(command=name):
                backend, started = self.backend()
                with self.assertRaises(AppError) as caught:
                    backend.git(root, list(args))
                self.assertEqual((caught.exception.code, caught.exception.slots["사유"]), ("PAGES_LOCAL_REPO_INVALID", "config"))
                self.assertEqual(started, [], f"{name}: 실행기가 불렸다 — 낯선 설정이 명령을 실행할 수 있다")
                self.assertNotIn(VALUE_CANARY, caught.exception.log_line(), "설정 줄의 값은 오류에 없다")

    def test_the_same_commands_reach_the_runner_unchanged_on_a_folder_without_risky_lines(self):
        root = self.folder(CLEAN_CONFIG)
        for name, args in {**NETWORK_SHAPES, **LOCAL_SHAPES}.items():
            with self.subTest(command=name):
                backend, started = self.backend()
                backend.git(root, list(args))
                self.assertEqual(started, [((root, list(args)), {})], f"{name}: 위험한 줄이 없는 폴더의 명령이 가드 때문에 바뀌거나 막혔다")

    def test_only_the_version_probe_is_exempt_and_nothing_near_it(self):
        """`--version` 은 저장소를 읽지 않아 면제다(글로 적힌 유일한 면제). 비슷한 모양(`version`·`--help`·`--exec-path`·`-C`·`-c`)과 `--version` 이 첫 자리에 없는 모양(`fetch --version` — 면제를
        '어느 자리에든 있으면' 으로 넓힌 변이 V01)·인자 없음은 면제가 아니다."""
        root = self.folder()
        backend, started = self.backend()
        backend.git(root, ["--version"])
        self.assertEqual(len(started), 1, "`--version` 은 가드를 건너뛰어 실행기에 닿는다")
        for args in (["version"], ["--help"], ["--exec-path"], ["--version-info"], ["-c", "core.fsmonitor=false", "status"],
                     ["fetch", "--version"], ["push", "origin", "--version"], ["status", "--version"], ["-c", "core.fsmonitor=false", "--version"], []):
            with self.subTest(args=args):
                backend, started = self.backend()
                with self.assertRaises(AppError):
                    backend.git(root, args)
                self.assertEqual(started, [])

    def test_the_guard_does_not_depend_on_how_the_folder_or_the_argument_list_is_written(self):
        """O6 · Q R4-1(변이 V14·V15) — 앱은 폴더를 `Path`·인자를 리스트로만 넘기지만(`backend.py`·`gitrepo.py`) 보안 가드라서 글자 폴더(`str`)·튜플 인자로 불러도 같은 검사를 지나야 한다.
        위험한 줄이 있으면 거절하고(실행기는 불리지 않는다), 없으면 폴더·인자가 그대로 실행기에 닿는다(가드가 값을 바꾸지 않는다)."""
        risky, clean = self.folder(), self.folder(CLEAN_CONFIG)
        for label, cwd_of, args in (("글자 폴더", str, ["fetch", "origin"]), ("튜플 인자", Path, ("fetch", "origin")), ("글자 폴더·튜플 인자", str, ("push", "origin", "x:y")), ("글자 폴더·인자 없음", str, [])):
            with self.subTest(case=label):
                backend, started = self.backend()
                with self.assertRaises(AppError) as caught:
                    backend.git(cwd_of(risky), args)
                self.assertEqual((caught.exception.code, caught.exception.slots["사유"]), ("PAGES_LOCAL_REPO_INVALID", "config"))
                self.assertEqual(started, [], f"{label}: 실행기가 불렸다 — 글자 폴더·튜플 인자로 부르면 가드를 건너뛴다")
                backend, started = self.backend()
                backend.git(cwd_of(clean), args)
                self.assertEqual(started, [((cwd_of(clean), args), {})], f"{label}: 위험한 줄이 없는 폴더의 호출이 바뀌었다")

    def test_a_folder_inside_another_repository_is_refused_for_network_commands_too(self):
        """`.git` 이 없는 폴더가 다른 저장소 안에 있으면 git 이 위로 거슬러 올라가 그 저장소의 설정을 읽는다 — 같은 가드가 받기·올리기도 거절한다(사유 없음 — 기존 '맨 위 폴더가 아니다')."""
        outer = self.folder(CLEAN_CONFIG)
        inner = outer / "docs"
        inner.mkdir()
        for name, args in NETWORK_SHAPES.items():
            with self.subTest(command=name):
                backend, started = self.backend()
                with self.assertRaises(AppError) as caught:
                    backend.git(inner, list(args))
                self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
                self.assertEqual(started, [])


class ClosedBuildFolderCheckTest(FolderTools, unittest.TestCase):
    """O6 · S2 4R-2 — 닫힌 판(1.0.0)의 폴더 확인(`external.inspect_folder`)은 **파일만 읽고 설정 줄을 보지 않는다**. 그래서 위험한 줄이 든 폴더도 그대로 연결되고(이 거절도 전용 문장도 나오지 않는다),
    `.git` 이 없는 폴더 같은 다른 이유의 거절은 닫힌 판에도 있어 일반 문장 '연결한 폴더가 chanceblog 저장소가 아니에요' 로 나온다. SECURITY.md GITCFG 절 '화면 문장' 이 이 사실을 말하는지는
    `test_open_texts.DocsQuoteTheRealScreenTextTest` 가 본다. 진짜 폴더(`.git/config`·`HEAD`)를 파일로 만들고 git 은 한 번도 띄우지 않는다."""

    def test_a_folder_with_dangerous_lines_is_connected_as_is_because_the_closed_check_reads_no_config_lines(self):
        root = self.folder()
        self.assertEqual(repo_config.scan_folder(root), ["core.fsmonitor", "credential.helper"], "대조: 열린 판의 검사는 이 폴더를 거절한다")
        found = external.inspect_folder(root)
        self.assertEqual((found.path, found.branch), (root, "main"))

    def test_a_folder_without_a_git_directory_is_refused_with_the_general_sentence_in_the_closed_build_too(self):
        bare = self.temp_dir()
        with self.assertRaises(AppError) as caught:
            external.inspect_folder(bare)
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
        self.assertNotIn("사유", caught.exception.slots, "설정 줄 거절(사유 config)이 아니다")
        failure = pages_adapter.failure_of(caught.exception, action="connect")
        self.assertEqual(failure.user_message, T["pg_fail_repo_invalid"])
        self.assertIn("연결한 폴더가 chanceblog 저장소가 아니에요", failure.user_message)


if __name__ == "__main__":
    unittest.main()
