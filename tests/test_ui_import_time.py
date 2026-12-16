"""화면·어댑터를 **가져오기만 해도** 접속 부품이 불려 오지 않는 시험(UI1C-BASE B3, 결정 D-948, 설계서 UT-19) — `docs/SECURITY.md` 의 '스위치가 꺼진 동안은 접속 코드를 불러오지도 않는다'.

깨끗한 인터프리터(하위 프로세스)에서 화면·어댑터 모듈을 하나씩 가져오며 `ssl`·`_ssl`·`http.client`·접속 틀(`net.client`·`net.site`)·창구(`net.loopback`)·Blogger 흐름(`service.blogger_flow` — 맨 위에서
`net.loopback` 을 가져오고 그것이 `socket` 을 가져온다)이 **새로 불려 왔는지** 본다. 어느 모듈이 처음 불러 왔는지까지 알려 준다. 검사가 빈 검사가 아님은 합성 모듈(맨 위에서 `ssl`·`http.client`·`net.client` 를 가져오는 것)로 본다.
새 화면 갈래(Pages·Blogger)는 자기 어댑터·컨트롤러 모듈을 아래 `DEFAULT_MODULES` 에 **덧붙이기만** 한다.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "src"

# 화면·어댑터 모듈 — 갈래마다 자기 모듈을 덧붙인다(UI1C-PAGES: pages_adapter·pages_view, UI1C-BLOGGER: blogger_adapter·blogger_view, AI-1c: assist_view·assist_fake·assist_adapter·assist_plan)
DEFAULT_MODULES = (
    "chanceblog_desktop.ui.core.open_state",
    "chanceblog_desktop.ui.core.open_url",
    "chanceblog_desktop.ui.core.settings_view",
    "chanceblog_desktop.ui.core.app_state",
    "chanceblog_desktop.ui.core.posts_view",
    "chanceblog_desktop.ui.posts_adapter",
    "chanceblog_desktop.ui.adapters",
    "chanceblog_desktop.ui.pages_adapter",
    "chanceblog_desktop.ui.core.pages_view",
    "chanceblog_desktop.ui.core.pages_fake",
    "chanceblog_desktop.ui.core.blogger_view",
    "chanceblog_desktop.ui.core.blogger_fake",
    "chanceblog_desktop.ui.blogger_adapter",
    "chanceblog_desktop.safe_host",                                           # UXREG-A: 블로그 추가 단계 — 주소 읽기(순수 문자열 규칙)·상태 기계(순수 규칙·컨트롤러·가짜·문구)
    "chanceblog_desktop.ui.core.blog_address",
    "chanceblog_desktop.ui.core.blog_address_text",
    "chanceblog_desktop.ui.core.blog_wizard",
    "chanceblog_desktop.ui.core.blog_wizard_ctl",
    "chanceblog_desktop.ui.core.blog_wizard_fake",
    "chanceblog_desktop.ui.core.blog_wizard_text",
    "chanceblog_desktop.ui.blog_wizard_adapter",                          # UXREG-B: 실제 공급자 어댑터 — 가져오기만으로는 접속 부품이 오지 않는다(기존 공급자는 불릴 때 만든다)
    "chanceblog_desktop.ui.core.assist_view",
    "chanceblog_desktop.ui.core.assist_fake",
    "chanceblog_desktop.ui.assist_adapter",
    "chanceblog_desktop.ui.assist_plan",
)
WATCHED = ("ssl", "_ssl", "http.client", "chanceblog_desktop.net.client", "chanceblog_desktop.net.site", "chanceblog_desktop.net.loopback", "chanceblog_desktop.service.blogger_flow")


def first_loaders(modules, watched=WATCHED, extra_paths=()):
    """깨끗한 인터프리터에서 `modules` 를 차례로 가져오며 **그 모듈이 새로 불러 온** 감시 이름들 → {모듈: [이름…]}(없으면 빈 목록)."""
    code = ("import json, sys\nfor path in %r:\n    sys.path.insert(0, path)\nsys.path.insert(0, %r)\nout = {}\nseen = set()\nfor name in %r:\n    __import__(name)\n"
            "    now = [item for item in %r if item in sys.modules and item not in seen]\n    seen.update(now)\n    out[name] = now\nprint(json.dumps(out))\n" % (list(map(str, extra_paths)), str(SRC), list(modules), list(watched)))
    done = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT), env=dict(os.environ, PYTHONPATH="", PYTHONDONTWRITEBYTECODE="1"), timeout=180)
    if done.returncode != 0:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout.strip().splitlines()[-1])


class UiImportTimeTest(unittest.TestCase):
    def test_importing_the_screen_and_adapter_modules_loads_no_connection_part(self):
        found = first_loaders(DEFAULT_MODULES)
        self.assertEqual(sorted(found), sorted(DEFAULT_MODULES))
        self.assertEqual({name: items for name, items in found.items() if items}, {}, "화면·어댑터 모듈이 가져오는 순간 접속 부품(ssl·웹 클라이언트·접속 틀·창구·Blogger 흐름)을 불러왔다 — 서비스는 쓰는 함수 안에서 가져온다")

    def test_the_watched_names_are_the_connection_parts_the_security_document_names(self):
        self.assertEqual(set(WATCHED), {"ssl", "_ssl", "http.client", "chanceblog_desktop.net.client", "chanceblog_desktop.net.site", "chanceblog_desktop.net.loopback", "chanceblog_desktop.service.blogger_flow"})

    def test_the_default_list_names_modules_that_exist_and_stays_a_set_of_distinct_names(self):
        self.assertEqual(len(set(DEFAULT_MODULES)), len(DEFAULT_MODULES))
        for name in DEFAULT_MODULES:
            relative = Path(*name.split(".")[1:])
            self.assertTrue((SRC / "chanceblog_desktop" / relative).with_suffix(".py").is_file(), name)

    def test_the_check_names_the_module_that_first_loads_a_connection_part(self):
        """검사가 헛돌지 않는다 — 맨 위에서 접속 부품을 가져오는 합성 모듈은 걸리고 함수 안에서 가져오는 모듈은 걸리지 않는다."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "probe_clean.py").write_text("def later():\n    import ssl\n    return ssl\n", encoding="utf-8")
            (folder / "probe_ssl.py").write_text("import ssl\n", encoding="utf-8")
            (folder / "probe_http.py").write_text("import http.client\n", encoding="utf-8")
            (folder / "probe_net.py").write_text("from chanceblog_desktop.net import client\n", encoding="utf-8")
            (folder / "probe_flow.py").write_text("from chanceblog_desktop.service import blogger_flow\n", encoding="utf-8")
            clean = first_loaders(["probe_clean"], extra_paths=[folder])
            self.assertEqual(clean, {"probe_clean": []})
            found = first_loaders(["probe_clean", "probe_ssl", "probe_http", "probe_net", "probe_flow"], extra_paths=[folder])
            self.assertEqual(found["probe_clean"], [])
            self.assertIn("ssl", found["probe_ssl"])
            self.assertIn("http.client", found["probe_http"] + found["probe_net"], "`http.client` 는 먼저 부른 모듈이 몫을 가진다")
            self.assertIn("chanceblog_desktop.net.client", found["probe_net"])
            self.assertIn("chanceblog_desktop.service.blogger_flow", found["probe_flow"])
            self.assertIn("chanceblog_desktop.net.loopback", found["probe_flow"] + found["probe_net"], "Blogger 흐름은 맨 위에서 창구를 가져온다")


if __name__ == "__main__":
    unittest.main()
