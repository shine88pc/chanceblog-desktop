"""`ui/core/updates.py::overview_view`(버전·업데이트 한눈 카드, 결정 D-1203)의 순수 시험 — PySide6 없이 돈다(네트워크·실제 파일 없음).

지키는 것:
  1) 카드 한 장에 지금 버전·최신 릴리스(마지막 확인 기록)·이 버전에 들어 있는 기능·해시·서명 확인 상태·릴리스 페이지 단추가 있다.
  2) 스위치가 꺼져 있어도(기본 출하) 현재 버전·들어 있는 기능(단일 스텝 글쓰기·사진 → 글감·채널에 이미지 요청·쇼츠로 보내기·AI 직접 호출 기본 꺼짐)·해시·서명 안내·릴리스 페이지 주소가 바로 보인다.
  3) `NET_UPDATE_CHECK`·`UPDATE_APPLY`·`AI_ASK_DIRECT` 는 기본 꺼짐(False)이고 출하 표에 없다 — 켜지 않았다.
  4) `릴리스 페이지 열기` 주소는 공개 릴리스 페이지 하나뿐이고 `open_url.guarded_open` 이 그 모양을 연다(다른 GitHub 주소·변형은 거절).
  5) 마지막 확인 결과(최신·새 버전·실패)와 설치본 정보 파일·코드 서명 안내가 사실대로 바뀐다.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "packaging"))

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.net import endpoints  # noqa: E402
from chanceblog_desktop.publish import gitrepo  # noqa: E402
from chanceblog_desktop.ui import adapters  # noqa: E402
from chanceblog_desktop.ui.core import app_state, open_state, open_url, services, text, updates  # noqa: E402
from chanceblog_desktop.ui.core import version as app_version  # noqa: E402
from chanceblog_desktop.update import state as update_state  # noqa: E402
import pkgcommon  # noqa: E402

T = text.T
COMMIT7 = "abcdef0"
VERSION = app_version.VersionInfo("v1.4.2", "file", COMMIT7, app_version.PACKAGE_NOTICE)
DEV = app_version.VersionInfo(T["dev_version"], "dev")
SHIPPED_KINDS = ("ai_assist", "telegram", "naver_apihub")           # D-1179 로 켜 둔 셋(기본 출하)
LAST = update_state.LastCheck("2026-12-31T03:04:05Z", "AVAILABLE", "1.5.0", "")


def view(**overrides):
    options = dict(version=VERSION, open_state=open_state.OpenState(kinds=SHIPPED_KINDS), last_check=None, notice="", release_url=open_url.release_page_url())
    options.update(overrides)
    return updates.overview_view(**options)


class OverviewDataTest(unittest.TestCase):
    def test_the_card_has_version_latest_features_verify_and_the_release_button(self):
        card = view()
        self.assertEqual(card["key"], "about")
        self.assertEqual(card["title"], T["upd_overview_title"])
        self.assertEqual(card["version"], {"label": T["upd_overview_version"], "text": f"v1.4.2 · 커밋 {COMMIT7}"})
        self.assertEqual(card["latest"]["label"], T["upd_overview_latest"])
        self.assertEqual(card["features_title"], T["upd_overview_features"])
        self.assertEqual(card["verify_title"], T["upd_overview_verify"])
        self.assertEqual(card["release"], {"text": T["upd_open_release"], "a11y": T["upd_overview_release_a11y"], "url": open_url.release_page_url()})
        self.assertIn("v1.4.2", card["a11y"])
        self.assertEqual([item["name"] for item in card["features"]], [T[key] for key, _kind in updates.FEATURES])

    def test_with_the_shipped_switches_off_the_card_still_shows_version_features_verify_and_the_release_page(self):
        card = view()
        self.assertEqual(card["latest"]["text"], T["upd_overview_latest_never_off"])
        self.assertEqual(card["latest"]["details"], ())
        states = {item["name"]: (item["state"], item["tone"]) for item in card["features"]}
        for name in (T["upd_feat_single_step"], T["upd_feat_picture_draft"], T["upd_feat_image_request"], T["upd_feat_shorts_send"]):
            self.assertEqual(states[name], (T["upd_feat_included"], "info"), name)
        for name in (T["upd_feat_ai_direct"], T["upd_feat_update_check"], T["upd_feat_update_apply"]):
            self.assertEqual(states[name], (T["upd_feat_off_default"], "muted"), name)
        for name in (T["upd_feat_ai_assist"], T["upd_feat_telegram"], T["upd_feat_naver_apihub"]):
            self.assertEqual(states[name], (T["upd_feat_on"], "ok"), name)
        verify = {item["label"]: item["text"] for item in card["verify"]}
        self.assertEqual(verify[T["upd_verify_label_package"]], T["upd_verify_package_ok"].format(commit=COMMIT7))
        self.assertEqual(verify[T["upd_verify_label_sign"]], app_version.PACKAGE_NOTICE)
        self.assertEqual(verify[T["upd_verify_label_update"]], T["upd_verify_update_rule"])
        self.assertTrue(card["release"]["text"])

    def test_the_default_switches_stay_off_in_the_source_and_are_not_in_the_shipped_table(self):
        self.assertIs(capabilities.NET_UPDATE_CHECK, False)
        self.assertIs(capabilities.UPDATE_APPLY, False)
        self.assertIs(capabilities.AI_ASK_DIRECT, False)
        self.assertEqual(pkgcommon.SHIPPED_OPEN_SWITCHES, ("NET_AI_ASSIST", "NET_TELEGRAM", "NET_NAVER_APIHUB"))
        for name in ("NET_UPDATE_CHECK", "UPDATE_APPLY", "AI_ASK_DIRECT"):
            self.assertNotIn(name, pkgcommon.SHIPPED_OPEN_SWITCHES)
        self.assertEqual(set(SHIPPED_KINDS), {"ai_assist", "telegram", "naver_apihub"})
        real = open_state.read_open_state()
        self.assertNotIn(open_state.KIND_UPDATE_CHECK, real.kinds)
        self.assertNotIn(open_state.KIND_UPDATE_APPLY, real.kinds)
        self.assertNotIn(open_state.KIND_AI_ASK_DIRECT, real.kinds)

    def test_every_switch_feature_name_is_one_of_the_open_kinds(self):
        kinds = {kind for _key, kind in updates.FEATURES if kind}
        self.assertLessEqual(kinds, set(open_state.KINDS))
        self.assertLessEqual(set(updates.DEFAULT_OFF_KINDS), kinds)
        for key in updates.DEFAULT_OFF_KINDS:
            self.assertEqual({"ai_ask_direct": open_state.KIND_AI_ASK_DIRECT, "update_check": open_state.KIND_UPDATE_CHECK, "update_apply": open_state.KIND_UPDATE_APPLY}[key], key)

    def test_turned_on_switches_read_on_and_the_check_switch_changes_the_never_line(self):
        card = view(open_state=open_state.OpenState(kinds=tuple(open_state.KINDS)))
        states = {item["name"]: item["state"] for item in card["features"]}
        self.assertEqual(states[T["upd_feat_ai_direct"]], T["upd_feat_on"])
        self.assertEqual(states[T["upd_feat_update_check"]], T["upd_feat_on"])
        self.assertEqual(states[T["upd_feat_update_apply"]], T["upd_feat_on"])
        self.assertEqual(card["latest"]["text"], T["upd_overview_latest_never"], "확인 스위치만 켜졌으면 '꺼져 있는 빌드' 문장이 아니다")

    def test_a_last_check_result_changes_the_latest_line_and_keeps_the_time(self):
        available = view(last_check=LAST)
        self.assertEqual(available["latest"]["text"], T["upd_overview_latest_available"].format(version="v1.5.0"))
        self.assertEqual(available["latest"]["details"], (T["upd_overview_last_checked"].format(when="2026-12-31 03:04:05 (UTC)"),))
        current = view(last_check=update_state.LastCheck("2026-12-31T03:04:05Z", "UP_TO_DATE", "1.4.2", ""))
        self.assertEqual(current["latest"]["text"], T["upd_overview_latest_up_to_date"].format(version="v1.4.2"))
        failed = view(last_check=update_state.LastCheck("2026-12-31T03:04:05Z", "CHECK_FAILED", "", "UPDATE_SIGNATURE_INVALID"))
        self.assertEqual(failed["latest"]["text"], T["upd_overview_latest_failed"])
        shown = " ".join(failed["latest"]["details"])
        self.assertIn("업데이트 파일이 올바르지 않아", shown)
        self.assertIn(T["upd_code"].format(code="UPDATE_SIGNATURE_INVALID"), shown)
        self.assertIn(T["upd_overview_last_checked"].format(when="2026-12-31 03:04:05 (UTC)"), failed["latest"]["details"][0])
        not_applied = view(notice="not_applied")
        self.assertIn(T["upd_notice_not_applied"], not_applied["latest"]["details"])

    def test_a_development_run_has_no_package_info_and_no_code_sign_notice(self):
        card = view(version=DEV)
        self.assertEqual(card["version"]["text"], T["dev_version"])
        verify = {item["label"]: item["text"] for item in card["verify"]}
        self.assertEqual(verify[T["upd_verify_label_package"]], T["upd_verify_package_none"])
        self.assertEqual(verify[T["upd_verify_label_sign"]], T["upd_verify_sign_unknown"])
        self.assertEqual(view(version=None)["version"]["text"], T["dev_version"])

    def test_every_fixed_text_of_the_overview_card_follows_the_style_rules(self):
        for key, value in T.items():
            if key.startswith(("upd_overview_", "upd_feat_", "upd_verify_")):
                self.assertNotIn(chr(0x7E), value, key)
                self.assertIsNone(__import__("re").search(r"(?i)https?://|www\.", value), key)
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value, key)
                for word in ("자동으로", "몰래", "알아서"):
                    self.assertNotIn(word, value, f"{key}: 확인은 사용자가 누를 때만이다")


class ReleaseUrlTest(unittest.TestCase):
    def test_the_release_page_url_is_the_public_repo_releases_page_and_uses_the_service_constants(self):
        url = open_url.release_page_url()
        self.assertEqual(url, f"https://github.com/{gitrepo.EXPECTED_OWNER}/{endpoints.RELEASE_REPO}/releases")
        self.assertEqual(url, "https://github.com" + endpoints.RELEASE_BASE)
        self.assertEqual(open_url.check_open_url(url), open_url.KIND_RELEASE)
        self.assertIn(open_url.KIND_RELEASE, open_url.KINDS)
        opened = []
        self.assertTrue(open_url.guarded_open(url, lambda checked: opened.append(checked) or True))
        self.assertEqual(opened, [url])

    def test_other_github_addresses_and_variants_of_the_release_page_are_not_opened(self):
        base = f"https://github.com/{gitrepo.EXPECTED_OWNER}/{endpoints.RELEASE_REPO}"
        for url in (base, base + "/", base + "/releases/", base + "/releases/latest", base + "/releases/tag/v1.0.0", base + "/releases?x=1", base + "/releases#top",
                    base + "/pull/1", base + "/issues/1", base + "/tree/main", "http://github.com/" + gitrepo.EXPECTED_OWNER + "/" + endpoints.RELEASE_REPO + "/releases",
                    "https://github.com:443/" + gitrepo.EXPECTED_OWNER + "/" + endpoints.RELEASE_REPO + "/releases", "https://u:p@github.com/" + gitrepo.EXPECTED_OWNER + "/" + endpoints.RELEASE_REPO + "/releases",
                    "https://github.com/someone-else/" + endpoints.RELEASE_REPO + "/releases", "https://GitHub.com/" + gitrepo.EXPECTED_OWNER + "/" + endpoints.RELEASE_REPO + "/releases"):
            with self.subTest(url=url):
                opened = []
                self.assertIsNone(open_url.check_open_url(url))
                self.assertIs(open_url.guarded_open(url, lambda checked: opened.append(checked) or True), False)
                self.assertEqual(opened, [])


class _StatusHome(services.FakeHomeProvider):
    def __init__(self, status):
        super().__init__()
        self._status = status

    def update_status(self):
        return self._status


class AppStateAboutTest(unittest.TestCase):
    def test_the_settings_view_carries_the_about_card_and_the_release_url(self):
        state = app_state.AppState(services.FakeHomeProvider(), connections=services.FakeConnectionsProvider(), version=VERSION)
        about = state.settings_view()["about"]
        self.assertEqual(about["version"]["text"], f"v1.4.2 · 커밋 {COMMIT7}")
        self.assertEqual(about["release"]["url"], open_url.release_page_url())
        self.assertEqual(about["latest"]["text"], T["upd_overview_latest_never_off"])
        self.assertEqual(state.settings_view()["about"]["key"], "about")
        self.assertEqual(state.settings_view()["about"]["release"]["url"], open_url.release_page_url())

    def test_a_provider_that_reports_a_last_check_shows_it_in_the_card(self):
        state = app_state.AppState(_StatusHome(update_state.State(last_check=LAST)), connections=services.FakeConnectionsProvider(), version=VERSION)
        about = state.settings_view()["about"]
        self.assertEqual(about["latest"]["text"], T["upd_overview_latest_available"].format(version="v1.5.0"))
        self.assertIn(T["upd_overview_last_checked"].format(when="2026-12-31 03:04:05 (UTC)"), about["latest"]["details"])

    def test_the_state_is_shown_even_in_loading_and_error_states(self):
        state = app_state.AppState(services.FakeHomeProvider(), connections=services.FakeConnectionsProvider(), version=VERSION)
        self.assertIn("about", state.settings_view())
        state.conn_state = "error"
        self.assertEqual(state.settings_view()["about"]["version"]["text"], f"v1.4.2 · 커밋 {COMMIT7}")


class ServiceUpdateStatusTest(unittest.TestCase):
    def test_it_reads_the_update_state_read_only_and_returns_none_when_there_is_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = adapters.ServiceHomeProvider(tmp)
            self.assertIsNone(provider.update_status().last_check, "파일이 없으면 확인 기록 없음")
            self.assertFalse((Path(tmp) / "update").exists(), "읽기만 하고 폴더·파일을 만들지 않는다")
            update_state.write_state(update_state.update_folder(tmp), update_state.State(last_seq=3, last_check=LAST))
            status = provider.update_status()
            self.assertEqual((status.last_check, status.last_seq), (LAST, 3))
            broken = update_state.update_folder(tmp) / update_state.FILE_NAME
            broken.write_text("깨진 글", encoding="utf-8")
            self.assertIsNone(provider.update_status(), "깨진 파일이면 None(카드는 그대로)")
            self.assertEqual(broken.read_text(encoding="utf-8"), "깨진 글", "깨진 파일을 옮기거나 고치지 않는다")


if __name__ == "__main__":
    unittest.main()
