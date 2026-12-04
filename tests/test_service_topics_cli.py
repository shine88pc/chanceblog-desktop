"""명령줄 `topics`(`service/cli.py`·`service/topic_format.py`) 시험 — 기존 명령의 출력은 한 글자도 안 바뀌었다는 특성 시험, 새 하위 명령의 사용법 오류·종료 코드·`--yes`·`--json`·쉬운 말 출력(P3, D-64). 네트워크·실제 시계 없이 돈다.

지키는 것:
  1) **기존 명령 45개의 `--help` 글**과 몇몇 기존 출력(`keys purposes`·`candidates list`·`list`·`naver-profile show`)은 P3 전(기준 커밋 `85996f6`)과 해시가 같다 — 바뀐 곳은 맨 위 도움말의 새 `topics` 줄뿐이다.
  2) 새 하위 명령은 읽기 전용이 기본이고 `init`·`generate`·`restore` 는 `--yes`(True 하나)가 있을 때만 저장·복원한다. 종료 코드는 0 정상·1 처리된 오류·2 사용법 오류다.
  3) 사용법 오류와 없는 번호 오류에서 친 값(키 모양 포함)이 화면·`--json` 에 되풀이되지 않고, 줄임 옵션(`--y`)은 받지 않는다.
  4) 화면 글에는 파이썬 목록 꼴·내부 이름이 없다 — 오류의 개발자용 세부(`AppError.detail`)는 `--verbose` 가 아니면 나오지 않는다.
"""
import argparse
import errno
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capability_support as cs  # noqa: E402
import service_support as ss  # noqa: E402
import topics_support as ts  # noqa: E402
from test_service_topics import World  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import cli  # noqa: E402
from chanceblog_desktop.service import format as fmt  # noqa: E402
from chanceblog_desktop.service import topic_format as tfmt  # noqa: E402
from chanceblog_desktop.topicdb import backup as bk  # noqa: E402
from chanceblog_desktop.topicdb.store import TopicStore, open_for_write  # noqa: E402
from chanceblog_desktop.topics import layout, notice  # noqa: E402

PAGES_OPEN = ("EXTERNAL_WRITE", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH")        # 이 모듈의 `setUpModule` 이 여는 셋 — 아래 고정 해시가 만들어진 전제
KEY_LIKE = "AI" + "za" + "E" * 35
TODAY = "2026-11-10"

# P3 전(기준 커밋 85996f6)의 기존 명령 `--help` 글 해시(COLUMNS=100) — 기존 명령의 도움말은 바뀌지 않았다. 의식적으로 고칠 때는 이 값과 이유를 함께 고친다.
# 의도적 갱신(PCSEC1 H2·M5): `--debug` 도움말이 '비밀은 가려집니다' 를 알리고(모든 명령의 도움말에 들어 있다) `keys list` 도움말에서 끝 4자 설명이 빠졌다 — 그래서 바뀐 도움말 해시 45개와
# 아래 출력 해시 둘(`keys purposes` 의 Blogger 안내 줄 — 같은 이유)을 새 값으로 바꿨다. 바뀐 글은 위 두 가지뿐이다(기준 사본과 줄 단위로 견줘 확인).
HELP = {
    "approve": "d143e3610ab1737d3d9719f9a3525f158f68fda221a4ddba733721a8379e6beb",
    "backup": "2388c3e485041b5c2317abde77c64518b39f03a628678dbfaa8a6e3b706d7333",
    "candidates": "4a106f60b70c46bebca2edfd0416ac5b2cab6c142e29e81e5ba270a53b415911",
    "candidates add": "2c87abace250e0dec9cc5442567a1a1b802ba3f9bd0b6d90be3f3983a5450b40",
    "candidates delete": "aeeff296c0e5d8b807d3ca7575d6baecd2fa2bce63d441cca116dabc5fa0f472",
    "candidates hold": "616d8499f7020d2cb8cbd67aa00c2a42be550f999c27e35939debe0617e41009",
    "candidates import-csv": "b35a571a776a0da7b0b7b516269263679f0432530a402f6dd948fd12efab4ebd",
    "candidates link": "acbc96b1c2bff7d2689ea32299ec0473841e6da9361cdb6346214d11826f2dce",
    "candidates list": "00cb4e8c1f935d4cbab63013c01f23c899243c530d7c367d394d73376474f9f8",
    "candidates reject": "21b91e324e65ae8803241901666d9d7b42e622cd81796e4a8148ce8696f356e4",
    "candidates restore": "67af7f67eb60dd45b522a8eabd3162ee43b72b1cb3bf5ca8be2269c6a748d6c3",
    "candidates review": "fe6790c14d67c8b76dc15992b14cdee3204c10c565144dd766c8986bacd8d03c",
    "candidates select": "efaa71a2ac466059dcf3aa0d1d861a395661efdbbaf7205b45ed73c0e31c2e80",
    "candidates show": "8832067c0d270664e16b47a383ae1eed340d9a0681aeabf7889736b3d9c18141",
    "candidates suggest": "647ca257a842a6709c0ec2464c9bf4d435b6db349686ba4cb4ca55167e639db1",
    "candidates unlink": "68306814071bfa955e3373055310c603c591167436f1b18c8e0ca0ca4c952d72",
    # 의도적 갱신(PUBPR, D-744·D-746): 병합을 확인한 글만 공개 확인을 하므로 한 줄 설명이 '올린 글' 에서 '병합을 확인한 글' 로 바뀌었다 — 인자·옵션은 그대로다. 이전 값은 97c98284e3bc069612dc940553f4dd2d3ec1104bddd2e3e89f93cab8523c2300(기준 사본과 줄 단위로 견줘 바뀐 줄이 이 한 줄뿐임을 확인했다).
    "check-deploy": "d78e622d2a603ca6b146d09fb86b3960d514f375d4186c3cb5ba9cc195e9ee2b",
    "connect": "0799036be98cb0973c71e3d3d9744bcda30e2f7735162f8c69889df93eb1fb5f",
    "delete": "f23de96f66354406ba4f561598277987ab5b09a9113e01acb5c06780b5e026e1",
    "doctor": "2ebe6641cbe59182f2d5f3276211def47aaf437646fd0c43e329948994881842",
    # 의도적 갱신(DB — 규칙 기반 초안 본문): `draft` 그룹 도움말에 하위 명령 `body` 가 더해져(설명·예시 문구 포함) 글이 바뀌었다 — 이전 값은 c9da1654…(P3 전 기준 커밋). `draft plan` 은 그대로다(아래 값).
    "draft": "2b058895d2b76fbae481c3463e2f0878ae10321a1de85b322323d7fae8f4f7b2",
    "draft plan": "dbf1d305ffa6eebda1b3a68bd24951787be9c13a5331584af8d029ff5b218e4a",
    "edit": "d2939a6c1b1b4a77b64d63993a48c94d8e7a53514a5466369a9508b5e0655794",
    "import-html": "17e0f4777e58c9198ced20074b8334e26068a83eb010cd6d346b1e7be66d97f7",
    "keys": "7d33bee2ef9c3469402eb15b2f45f4ce6a4a399b262dfeb3414a27155faa194d",
    "keys add": "ff62fea9eda2dd385d81e79d271f51afba4ef692b7040443192a4aafa8c419e8",
    "keys list": "ad5fd9ae789c3c1e725b69bc20dd026e1b8c141734fea7cdf729e8dcbe0d504b",
    "keys order": "495760ef7b60425c4848b109bbfedb1cb7040f8893b30960e09ed650695ca8c1",
    "keys policy": "c7e7a0b5e157884f72c14a55090186b521e0d0e02826c5e45c7ec95fd052973e",
    "keys purposes": "9a6314f843de66f8f05a98554b9866727529fc61673c309c0e85472fd0d1bded",
    "keys remove": "59342fd115301645944d22dc35a1cf55b7333bdbf074bce1d06994067aae4d95",
    "keys state": "8d8b08e532e2a97f3dc5f49ca2074a573beadf5153ac1a9ab669bbb0bafdb9eb",
    "keys test": "4ffd778f559ad6ea844070d8d9c54ef302a19faaabbb2262e1ae16205444a543",
    "keys usage": "29992f13287468fc1306289bdb161d9b6d25e8da6795e99d17b5f86c6a34c341",
    "list": "c623636f61cff9614fc785dd49ce7cbe2eae5ca414babb1af581b8c16c6462d3",
    "naver-done": "e3e9c5b9510d63746cb65dff8aaf90705609933a81236e36a3e3e4253ec499bf",
    "naver-package": "d599b61347eeb64fa072987a1aa33b8b50d8ef03eb2a8269759a16c419ec0a7d",
    "naver-profile": "623d66584e4ab56d85da0e704cb5cda4d3b02a4531ff56c57e1dfbc3960bf934",
    "new": "bf3f0dfdf7677ea0501bd60f9b3ff616ce793a868b570fd437bffd926fc028fb",
    "preview": "65024b9575d87ffc07c96d7668840d61eea85a1f0a4b50a7d99313f8364dfdc4",
    # 의도적 갱신(PUBPR, D-740·D-744): 올리기가 원격 main 이 아니라 새 가지 하나로 바뀌어 한 줄 설명과 `--yes`·`--no-wait`·`--cancel` 설명이 고쳐졌다 — 인자·옵션 이름은 그대로다. 이전 값은 c673ceb205311464dfd5a69f8e71552772b8f79d07b5f60a0da332d004ed3cc6(기준 사본과 줄 단위로 견줘 바뀐 줄이 이 네 줄뿐임을 확인했다).
    "publish-pages": "e1db75aca3e11d037542781165ceb7fc640d848a11eecaa0d5ae380decc195b1",
    "restore": "6dd3f7791a015ebeeac2e09796a56b932a037c809a5ad7563c7427e04ecd8376",
    "review": "8d5f2498abe66db45221e9b2752366f9bf5bf2246e940510df143fd0074d3f58",
    "revoke": "8549f1f969fa9fca45890374f38722bd60d3ea02c0d1ee7644207e6604943b02",
    "show": "c5406e465dc143f84d72fba7c582fbca7606f8bacd1551516e353bdc8bd86371",
}
# P3 전의 기존 명령 출력(출력 글 해시 — 종료 코드와 함께). 번호·경로가 없는 것만 골랐다.
OUTPUTS = (
    # 의도적 갱신(PUBPR, D-743·D-747): 이 시험 모듈은 외부 게시 관문을 연 채로 도는데(`setUpModule`), 그때 `keys purposes` 가 보여 주는 GitHub 저장소 안내 한 줄이 '터미널에서 `git push` 를 한 번 해 로그인을 마칩니다' 에서
    # '이 앱은 main 에 올리지 않고 새 가지에만 올려요 — 로그인은 Git 을 쓰는 프로그램에서 이 저장소에 한 번 마쳐 두세요' 로 바뀌었다(터미널의 `git push` 는 main 으로 가는 길이라 더는 권하지 않는다). 바뀐 줄은 이 한 줄뿐이다(기준 사본과 줄 단위로 견줘 확인).
    # 이전 값: 일반 글 1915f05f4c386ad25c2dc905d6d4e13abf1ce9e7f01e323e6736640fe947ad57, `--json` c2f32633c1fc8ecbf045272a3921832961b32331f07e49a4056485df2863bb4d.
    # 의도적 갱신(PUBPR 병합 때 합침): BLOGGER(D-775)와 PUBPR(D-743·D-747)의 바뀐 글이 함께 적용된 값이다 — BLOGGER 뒤 값은 5070a314…(일반 글)·3cefba8b…(`--json`), PUBPR 단독 값은 6fb5351e…·36bc5846…, 합친 값은 아래 둘.
    # 의도적 갱신(AI-2a, D-1110·D-1111·D-1112): AI 보조 용도의 Gemini 항목이 키 1개·다른 키로 자동 전환 안 함·한도 줄 '분당 2회·하루 20회' 로 바뀌어 아래 두 출력에서 그 항목만 달라졌다 — 일반 글은 AI 보조 블록의 gemini 제공자 한 줄뿐이고, `--json` 은 그 제공자의 `limits`('한도를 확인하지 못했습니다(한도 오류 응답으로만 감지합니다)' → '최근 1분 2회 · 최근 1440분 20회')와 `rotation`('limited' → 'never') 둘뿐이다(기준 사본 main a8001c39 와 줄 단위·JSON 항목 단위로 견줘 확인했다). 다른 용도·다른 제공자는 한 글자도 안 바뀐다.
    # 이전 값(위 BLOGGER 갱신 뒤 값): 일반 글 2054d3c7c43d92feb078dbaa797658e69d92a29b2f7042c72b4eeb5e742cddd1, `--json` 9c2898fc21679c52706ed7e630f21fea8c038748459d70b611eef22a2c739f28.
    # 의도적 갱신(AI-2a 고침 라운드 1, D-1111): 일반 글만 한 번 더 바뀌었다 — AI 보조 블록에 NAVER 와 같은 '항목 수: 이 용도는 키를 1개만 둡니다' 줄이 더해지고 마지막 줄의 예외 목록이 용도 정의에서 만들어져 네이버 검색광고 1개·AI 보조 1개·Blogger 2개가 더해졌다(`--json` 은 그대로).
    # 이전 값(AI-2a 첫 구현 뒤): 일반 글 fb1d6f71607479ddef55bb0d306761bc0acbabd602251a7d8767d4a4ea949910.
    # 의도적 갱신(AI-2a 고침 라운드 1, D-1111 — 독립 검증 Q 참고-2): AI 보조의 한도 줄이 한 줄 안에서 '최근 1440분' 과 '최근 24시간' 을 섞어 같은 길이를 두 가지로 말하던 것을 '최근 24시간' 하나로 맞췄다(`format._window_name` — 하루(1,440분)의 배수인
    # 미끄럼 창만 시간으로 말하고 Unsplash 의 '최근 60분'·Blogger 의 '최근 1분' 같은 다른 용도의 구간 이름은 그대로). 일반 글은 그 한 줄(AI 보조 블록의 gemini 제공자 줄), `--json` 은 그 제공자의 `limits` 한 칸만 바뀌었다(같은 입력으로 앞 출력과 줄 단위로 견춰 확인).
    # 이전 값(위 고침 라운드 1 앞부분 뒤 값): 일반 글 0588c56a412ec743701bce29d03498a4557688f802ef0ff0074edff1d8094e0e, `--json` 1a146ad6a17843faf198f21e5a474de2891585c1a87c952a1e09e0c76a707ecd.
    (["keys", "purposes"], 0, "a782e5e5c5839c3bbd3d147300c8a3256b5adbd74e96e587062871706fa66d80"),                 # 의도적 갱신(BLOGGER D-775): Blogger 용도 블록의 '쓰임' 한 줄만 바뀌었다(옛 값 1915f05f…) — 나머지 용도는 한 글자도 안 바뀐다
    (["keys", "purposes", "--json"], 0, "196ee739ab904b0b5e00318c67c689c577a3b43ae5bb1794c2830415665a17ee"),         # 의도적 갱신(BLOGGER D-775): Blogger 블록의 summary·rotation(limited→never)·limits 셋만 바뀌었다(옛 값 c2f32633…)
    (["keys", "list"], 0, "72d594c73fe59992b0e8bb7ea4af82f305ecd10032d02321481595ca62b0d168"),
    (["candidates", "list"], 0, "c64d2ea8fed0270ad2aad32467fa9bcfb614d55b6f904fbb67019f7d2f95071d"),
    (["candidates", "list", "--json"], 0, "1997486554adcbe7cfaf78337a3d7e9dd811522b1ddcd2408c34415301277abe"),
    (["list"], 0, "0a8ffc292ea20426858c6a447ba5eb1bb0e8de5a3bde5c3b7dfd530076f690aa"),
    (["naver-profile", "show"], 0, "722c0083bd4e5ec729c18234171c5b6428930d39befed332f4a1f1a8761d1f06"),
)


STABLE_ARGV0 = "chanceblog-desktop"


def help_hashes():
    found = {}

    def walk(parser, path):
        found[" ".join(path) or "(top)"] = hashlib.sha256(parser.format_help().encode("utf-8")).hexdigest()
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for name, sub in action.choices.items():
                    walk(sub, [*path, name])

    with cs.only_open(*PAGES_OPEN), mock.patch.object(sys, "argv", [STABLE_ARGV0]), mock.patch.dict(os.environ, {"COLUMNS": "100"}):          # 시험을 어떻게 시작했든(`python.exe -m unittest`·`python -m unittest`·pytest) 같은 글이 나오게 시작 이름과 줄 너비를 고정한다
        walk(cli.build_parser(), [])
    return found


class ExistingOutputUnchangedTest(unittest.TestCase):
    def test_the_help_of_every_existing_command_is_the_same_as_before_p3(self):
        found = help_hashes()
        for name, expected in HELP.items():
            with self.subTest(command=name):
                self.assertEqual(found.get(name), expected, "기존 명령의 도움말이 바뀌었다 — P3 는 기존 명령을 바꾸지 않는다")
        # 의도적 갱신(DB): `draft body`(규칙 기반 초안 본문)는 P3 뒤에 더해진 새 하위 명령이라 '기존 명령' 목록에서 뺀다(그 도움말은 tests/test_service_draft_body.py 가 시험한다).
        # 의도적 갱신(BLOGGER): `blogger` 명령과 그 하위 명령도 P3 뒤에 더해진 새 명령이라 '기존 명령' 목록에서 뺀다(그 도움말은 tests/test_blogger_input_open.py 가 시험한다).
        # 의도적 갱신(PUBPR, D-744): `merge-check`·`abandon`·`disconnect` 도 P3 뒤에 더해진 새 명령이라 '기존 명령' 목록에서 뺀다(그 동작은 tests/test_service_cli.py·test_service_cli_hardening.py 가 시험한다) — 대신 넷이 모두 있는지는 여기서 본다.
        later_commands = ("draft body", "merge-check", "abandon", "disconnect")
        self.assertEqual({name for name in found if not name.startswith(("topics", "blogger")) and name not in ("(top)", *later_commands)}, set(HELP), "기존 명령이 더해지거나 빠졌다")
        self.assertTrue(set(later_commands) <= set(found), "P3 뒤에 더해진 명령이 빠졌다")

    def test_the_help_does_not_depend_on_how_the_tests_were_started(self):
        """수정 4차: Linux CI 가 실패한 원인으로 '도움말의 `usage:` 줄이 `sys.argv[0]`(윈도 `python.exe -m unittest`·리눅스 `python -m unittest`)에서 온다' 는 가설이 있었다 — 파서의 `prog` 가 상수(`PROG`)라서 그렇지 않다는 것을 못박는다."""
        before = help_hashes()
        for started_as in ("python.exe -m unittest", "python -m unittest", "/usr/bin/python3 -m pytest", "__main__.py"):
            with self.subTest(started_as=started_as):
                with mock.patch.object(sys, "argv", [started_as]), mock.patch.dict(os.environ, {"COLUMNS": "100"}):
                    parser = cli.build_parser()
                    self.assertEqual(parser.prog, cli.PROG)
                    self.assertEqual(hashlib.sha256(parser.format_help().encode("utf-8")).hexdigest(), before["(top)"])

    def test_the_top_level_help_only_gained_the_topics_line(self):
        with mock.patch.dict(os.environ, {"COLUMNS": "100"}):
            text = cli.build_parser().format_help()
        for name in HELP:
            if " " not in name:
                self.assertIn(name, text)
        self.assertIn("topics", text)

    def test_some_existing_outputs_are_byte_for_byte_the_same_as_before_p3(self):
        with tempfile.TemporaryDirectory() as tmp, cs.only_open(*PAGES_OPEN):      # 이 모듈의 전제(`setUpModule` 이 Pages 올리기 셋을 연 채)와 같은 합성 판 + Blogger 는 닫힘 — 켜기 묶음(D-950)이 Blogger 입력을 연 출하 판에서도 이 바이트 그대로를 지킨다
            ctx = ss.make_ctx(tmp)
            ss.naver_profiles(ctx)
            for argv, code, expected in OUTPUTS:
                with self.subTest(argv=" ".join(argv)):
                    got_code, out, _err = ss.run_cli(ctx, *argv)
                    self.assertEqual((got_code, hashlib.sha256(out.encode("utf-8")).hexdigest()), (code, expected))

    def test_the_keys_purposes_output_only_changes_in_the_blogger_block_when_the_blogger_input_switch_opens(self):
        """열린 판의 짝 — Blogger 입력 스위치 하나가 열리면 `keys purposes` 는 Blogger 블록만 '안내' 한 줄에서 '받는 칸' 으로 바뀌고 다른 용도의 블록은 바이트 그대로다."""
        def blocks(text):
            found, current = {}, None
            for line in text.splitlines():
                if line.startswith("["):
                    current = line.split("]")[0][1:]
                    found[current] = []
                if current is not None:
                    found[current].append(line)
            return found
        with tempfile.TemporaryDirectory() as tmp:
            ctx = ss.make_ctx(tmp)
            ss.naver_profiles(ctx)
            with cs.only_open(*PAGES_OPEN):
                closed_code, closed_out, _err = ss.run_cli(ctx, "keys", "purposes")
            with cs.only_open(*PAGES_OPEN, "BLOGGER_OAUTH_INPUT"):
                open_code, open_out, _err = ss.run_cli(ctx, "keys", "purposes")
        self.assertEqual((closed_code, open_code), (0, 0))
        closed_blocks, open_blocks = blocks(closed_out), blocks(open_out)
        self.assertEqual(sorted(closed_blocks), sorted(open_blocks))
        for key in closed_blocks:
            if key != "blogger":
                self.assertEqual(closed_blocks[key], open_blocks[key], f"{key}: 입력 스위치 하나가 다른 용도의 출력을 바꾸면 안 된다")
        self.assertTrue(any(line.startswith("  안내:") for line in closed_blocks["blogger"]))
        self.assertFalse(any(line.startswith("  받는 칸:") for line in closed_blocks["blogger"]))
        self.assertTrue(any(line.startswith("  받는 칸:") for line in open_blocks["blogger"]))
        self.assertFalse(any(line.startswith("  안내:") for line in open_blocks["blogger"]))


class TopicsCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.ctx = self.world.ctx

    def run_cli(self, *argv):
        return ss.run_cli(self.ctx, "topics", *argv)

    def clean(self, text, where):
        root = str(self.ctx.workspace.root)
        for line in text.splitlines():
            if root in line or str(self.tmp.name) in line or line.startswith("  코드: "):
                continue                                              # 이 PC 의 실제 경로가 든 줄(백업 위치 안내)은 경로 때문에 밑줄이 있고, 오류 코드 줄(`코드: …`)은 기존 모든 명령이 똑같이 보이는 지원용 번호다
            self.assertEqual(notice.leaks(line), (), f"{where}: {line}")

    def test_status_init_check_walk_through_the_first_use_with_the_right_exit_codes(self):
        shutil_world = World(tempfile.mkdtemp(), with_world=False)
        code, out, err = ss.run_cli(shutil_world.ctx, "topics", "status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("아직 없음", out)
        code, out, _err = ss.run_cli(shutil_world.ctx, "topics", "init")
        self.assertEqual(code, 0)
        self.assertIn("만들지 않았습니다(미리 보기", out)
        self.assertFalse(shutil_world.paths.folder.exists())
        code, out, _err = ss.run_cli(shutil_world.ctx, "topics", "init", "--yes")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(os.listdir(shutil_world.paths.folder)), sorted(layout.USER_DATA_FILES))
        self.assertIn("새로 만들었습니다", out)
        code, out, _err = ss.run_cli(shutil_world.ctx, "topics", "check", "--today", TODAY)
        self.assertEqual(code, 0)
        self.assertIn("검사를 통과했습니다", out)
        shutil_world.paths.seeds.write_text("{broken", encoding="utf-8")
        code, out, err = ss.run_cli(shutil_world.ctx, "topics", "check", "--today", TODAY)
        self.assertEqual(code, 1, "읽을 수 없는 파일이 있으면 종료 코드 1")
        self.assertIn("읽을 수 없습니다", out)
        self.assertEqual(shutil_world.paths.seeds.read_bytes(), b"{broken", "검사는 고치거나 덮어쓰지 않는다")

    def test_plan_is_a_preview_and_generate_needs_yes_and_both_say_so(self):
        code, out, err = self.run_cli("plan", "--today", TODAY, "--target", "6")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("아무것도 저장하지 않았습니다", out)
        self.assertFalse(self.world.paths.database.exists())
        code, out, _err = self.run_cli("generate", "--today", TODAY, "--target", "6")
        self.assertEqual(code, 0)
        self.assertIn("아무것도 저장하지 않았습니다", out)
        self.assertFalse(self.world.paths.database.exists(), "--yes 가 없으면 저장하지 않는다")
        code, out, _err = self.run_cli("generate", "--today", TODAY, "--target", "6", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("후보를 저장했습니다", out)
        self.assertTrue(self.world.paths.database.exists())
        self.world.ledger_post()
        code, out, _err = self.run_cli("generate", "--today", TODAY, "--target", "3", "--channel", "naver_a", "--yes")
        code, again, _err = self.run_cli("generate", "--today", TODAY, "--target", "3", "--channel", "naver_a", "--yes")
        self.assertIn("남은 자리가 없어 새 후보를 만들지 않았습니다", again, "목표만큼 찼으면 다시 해도 늘지 않는다")

    def test_the_reading_commands_show_what_was_saved(self):
        self.run_cli("generate", "--today", TODAY, "--target", "6", "--yes")
        code, out, _err = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("순번", out)
        code, out, _err = self.run_cli("list", "--channel", "naver_b", "--band", "보류함(점수 구간)")
        self.assertEqual(code, 0)
        code, out, _err = self.run_cli("top")
        self.assertEqual(code, 0)
        self.assertIn("우수 후보", out)
        self.assertIn("이번 분석에서 기준을 충족한 주제는", out)
        code, out, _err = self.run_cli("show", "1")
        self.assertEqual(code, 0)
        self.assertIn("선정 이유", out)
        code, out, _err = self.run_cli("review", "--today", "2027-06-01")
        self.assertEqual(code, 0)
        self.assertIn("지우거나 바꾸지 않았습니다", out)
        code, out, _err = self.run_cli("list", "--channel", "blogger_a")
        self.assertEqual(code, 0, "전략 문서의 채널 별칭도 받는다")

    def test_a_candidate_without_a_score_is_shown_as_unknown_never_as_zero(self):
        unrated = ts.make(candidate_id="tc-naver_a-seed-aaaa000000009", channel="naver_a", topic="예시 점수 없는 주제 글", created_at="2026-11-10T00:00:00Z")      # 점수 묶음이 비어 있다 — 구간도 '없음'
        with open_for_write(self.world.paths.database) as store:
            store.add_candidates(lambda existing: [unrated], now="2026-11-10T01:00:00Z")
        code, out, _err = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("(점수 없음)", out)
        self.assertNotIn("0점", out, "모르는 값은 0점이 아니다")
        code, out, _err = self.run_cli("show", "1")
        self.assertEqual(code, 0)
        self.assertIn("점수: 아직 없음(모르는 값은 0점이 아닙니다)", out)

    def test_backup_and_restore_need_yes_and_the_plain_restore_without_a_name_is_a_usage_error(self):
        self.run_cli("generate", "--today", TODAY, "--target", "6", "--yes")
        code, out, _err = self.run_cli("backup")
        self.assertEqual(code, 0)
        self.assertIn("주제 엔진 백업을 만들었습니다", out)
        before = {path.name: path.read_bytes() for path in self.world.paths.folder.iterdir() if path.is_file()}
        code, out, err = self.run_cli("restore", "--latest")
        self.assertEqual(code, 1)
        self.assertIn("CONFIRMATION_REQUIRED", err)
        self.assertEqual({path.name: path.read_bytes() for path in self.world.paths.folder.iterdir() if path.is_file()}, before)
        self.assertEqual(self.run_cli("restore")[0], 2)
        both = self.run_cli("restore", "topic-20261102-013012", "--latest")
        self.assertEqual(both[0], 2)
        code, out, _err = self.run_cli("restore", "--latest", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("주제 엔진 백업으로 되돌렸습니다", out)
        self.assertIn("되돌리기 직전의 상태는 따로 백업해 두었습니다", out, "지금 데이터가 있었으면 되돌리기 직전 상태를 따로 백업했다고 알린다")

    def test_restore_tells_that_a_broken_store_was_moved_aside_not_deleted(self):
        self.run_cli("generate", "--today", TODAY, "--target", "6", "--yes")
        self.run_cli("backup")
        self.world.paths.database.write_bytes(os.urandom(4096))
        code, out, _err = self.run_cli("restore", "--latest", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("깨져 있던 지금 후보 보관함은 지우지 않고 옆으로 옮겨 두었습니다", out)
        self.assertTrue([name for name in os.listdir(self.world.paths.folder) if ".bad-" in name], "깨진 파일은 지워지지 않고 옆에 남아 있다")

    def test_json_output_has_the_common_shape_and_carries_no_developer_detail(self):
        code, out, err = self.run_cli("plan", "--today", TODAY, "--target", "4", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["ok"], data["command"]), (0, True, "topics plan"))
        self.assertEqual(sorted(data["data"]), ["channels", "history", "notes", "saved", "store", "today", "total_new"])
        self.assertEqual([channel["channel"] for channel in data["data"]["channels"]], ["github_pages", "blogger_en", "blogger_ko", "naver_a", "naver_b"])
        self.world.paths.seeds.write_text('{"schema": 1, "seeds": [{"seed_id": "x", "unknown_field": 1}]}', encoding="utf-8")
        code, out, err = self.run_cli("plan", "--json")
        error = json.loads(out)
        self.assertEqual((code, error["ok"], error["error"]["code"]), (1, False, "CONTENT_INVALID"))
        self.assertEqual(error["error"]["detail"], "", "파이썬 목록 꼴이 든 개발자용 세부는 화면·--json 에 내지 않는다")
        self.assertNotIn("['", out)
        code, out, err = self.run_cli("plan", "--verbose")
        self.assertEqual(code, 1)
        self.assertIn("기록용 한 줄", err, "--verbose 는 개발자용 기록을 보인다")

    def test_a_broken_seed_file_stops_the_plan_with_the_reason_and_without_python_list_forms(self):
        self.world.paths.seeds.write_text('{"schema": 1, "seeds": [{"seed_id": "x", "unknown_field": 1}]}', encoding="utf-8")
        code, out, err = self.run_cli("plan")
        self.assertEqual(code, 1)
        self.assertIn("CONTENT_INVALID", err)
        for needle in ("['", "']", "모르는 칸 [", "dev ", "detail"):
            self.assertNotIn(needle, err + out)

    def test_every_line_of_every_command_is_plain_korean_without_developer_marks(self):
        self.world.ledger_post()
        steps = (("status",), ("init", "--yes"), ("check", "--today", TODAY), ("plan", "--today", TODAY, "--target", "6"), ("plan", "--today", TODAY, "--target", "6", "--verbose"),
                 ("generate", "--today", TODAY, "--target", "6", "--yes"), ("generate", "--today", TODAY, "--target", "6", "--yes"), ("list",), ("list", "--status", "새 후보"), ("top",), ("show", "1"), ("show", "5"),
                 ("review", "--today", "2027-06-01"), ("backup",), ("restore", "--latest"), ("restore", "--latest", "--yes"), ("status",))
        for argv in steps:
            with self.subTest(argv=" ".join(argv)):
                code, out, err = self.run_cli(*argv)
                self.assertIn(code, (0, 1))
                self.clean(out, "출력")
                self.clean(err, "오류")


def folder_digests(folder):
    return {item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in sorted(Path(folder).iterdir()) if item.is_file()}


DEVELOPER_TEXT = re.compile(r"(?i)[A-Za-z]{3,}Error\b|Errno|Traceback|sqlite|not a database|JSONDecode|disk image|\bUNIQUE\b|\bfile is\b")


class ErrorDetailIsHiddenTest(unittest.TestCase):
    """`topics` 명령의 오류 화면·`--json` 에는 개발자용 세부(`AppError.detail` — 영어 SQLite 문장·예외 이름·내부 값)가 안 나온다. `--verbose`(또는 `--debug`)에서만 나온다(D-67)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.ctx = self.world.ctx

    def run_cli(self, *argv):
        return ss.run_cli(self.ctx, "topics", *argv)

    def break_store(self, how):
        self.run_cli("generate", "--today", TODAY, "--target", "4", "--yes")
        database = self.world.paths.database
        if how == "corrupt":
            database.write_bytes(b"this is not a database at all, just some english text " * 100)
        else:
            connection = sqlite3.connect(str(database))
            with connection:
                connection.execute("PRAGMA user_version = 99")
            connection.close()

    def test_a_broken_or_newer_store_shows_the_easy_error_without_the_hidden_detail_in_every_reading_and_writing_command(self):
        for how in ("corrupt", "newer"):
            for argv in (("list",), ("status",), ("plan", "--today", TODAY), ("backup",), ("generate", "--today", TODAY, "--yes"), ("restore", "--latest", "--yes"), ("init", "--yes")):
                with self.subTest(how=how, argv=" ".join(argv)):
                    with tempfile.TemporaryDirectory() as other:
                        world = World(other)
                        ss.run_cli(world.ctx, "topics", "generate", "--today", TODAY, "--target", "4", "--yes")
                        if how == "corrupt":
                            world.paths.database.write_bytes(b"this is not a database at all, just some english text " * 100)
                        else:
                            connection = sqlite3.connect(str(world.paths.database))
                            with connection:
                                connection.execute("PRAGMA user_version = 99")
                            connection.close()
                        code, out, err = ss.run_cli(world.ctx, "topics", *argv)
                        text = out + err
                        self.assertNotIn("세부:", text)
                        self.assertIsNone(DEVELOPER_TEXT.search(text), text)
                        code_json, out_json, _err = ss.run_cli(world.ctx, "topics", *argv, "--json")
                        if code_json == 1:
                            self.assertEqual(json.loads(out_json)["error"]["detail"], "", "--json 에도 세부가 없다")

    def test_a_broken_settings_file_and_a_very_long_data_path_show_only_the_easy_error(self):
        self.ctx.workspace.settings_path.write_text("{broken", encoding="utf-8")
        for argv in (("status",), ("plan", "--today", TODAY)):
            with self.subTest(argv=" ".join(argv)):
                code, out, err = self.run_cli(*argv)
                self.assertEqual(code, 1)
                self.assertIn("SETTINGS_INVALID", err)
                self.assertNotIn("세부:", out + err)
                self.assertIsNone(DEVELOPER_TEXT.search(out + err), out + err)
                code, out, err = self.run_cli(*argv, "--json")
                self.assertEqual(json.loads(out)["error"]["detail"], "")
        self.ctx.workspace.settings_path.unlink()
        error = FileNotFoundError(3, "The system cannot find the path specified", "C:\\" + "깊은폴더\\" * 30 + "topic_engine.db")          # 경로가 너무 길 때 윈도가 내는 OS 오류 모양
        with mock.patch.object(cli.topics, "init_topics", side_effect=error):
            code, out, err = self.run_cli("init", "--yes")
        self.assertEqual(code, 1)
        self.assertNotIn("FileNotFoundError", out + err)
        self.assertNotIn("깊은폴더", out + err, "경로·예외 이름은 화면에 나오지 않는다")
        self.assertNotIn("세부:", out + err)

    def test_verbose_and_debug_still_show_the_detail_for_the_developer(self):
        self.break_store("corrupt")
        code, out, err = self.run_cli("list", "--verbose")
        self.assertEqual(code, 1)
        self.assertIn("세부:", err, "--verbose 에서는 보인다")
        code, out, err = self.run_cli("list", "--verbose", "--json")
        self.assertIn("not a database", json.loads(out)["error"]["detail"])
        code, out, err = self.run_cli("list")
        self.assertNotIn("세부:", err)

    def test_an_unexpected_exception_becomes_the_easy_unexpected_error_without_its_name_and_message_unless_verbose_or_debug(self):
        boom = RuntimeError("개발자 메모 C:\\somewhere\\secret.txt")
        with mock.patch.object(cli.topics, "status", side_effect=boom):
            code, out, err = self.run_cli("status")
            self.assertEqual(code, 1)
            self.assertIn("예상하지 못한 오류", err)
            self.assertNotIn("RuntimeError", err + out)
            self.assertNotIn("개발자 메모", err + out)
            code, out, err = self.run_cli("status", "--json")
            self.assertEqual(json.loads(out)["error"]["detail"], "")
            code, out, err = self.run_cli("status", "--verbose")
            self.assertIn("RuntimeError", err)
            with self.assertRaises(RuntimeError):
                self.run_cli("status", "--debug")

    def test_an_os_error_with_a_typed_file_name_shows_only_its_kind_even_with_verbose(self):
        """리눅스의 `File name too long: '<친 글>'` 같은 OS 오류가 `topics` 명령에서 올라와도 `--verbose`·`--json` 에 친 글이 없고 종류(번호·OS 설명)만 있다(D-80)."""
        typed = "typed-" + "q" * 300
        boom = OSError(errno.ENAMETOOLONG, "File name too long", typed)
        with mock.patch.object(cli.topics, "status", side_effect=boom):
            for extra in ((), ("--verbose",), ("--json",), ("--verbose", "--json")):
                with self.subTest(extra=" ".join(extra)):
                    code, out, err = self.run_cli("status", *extra)
                    self.assertEqual(code, 1)
                    self.assertNotIn("qqqqqqqq", out + err)
                    self.assertNotIn("Traceback", err)
            code, out, err = self.run_cli("status", "--verbose")
            self.assertIn("OSError", err)
            self.assertIn(f"errno={errno.ENAMETOOLONG}", err)
            code, out, err = self.run_cli("status", "--verbose", "--json")
            self.assertTrue(json.loads(out)["error"]["detail"].startswith(f"OSError: errno={errno.ENAMETOOLONG} "))

    def test_usage_errors_and_the_restore_blocks_also_say_nothing_in_english(self):
        for argv in (("plan", "--target", "abc"), ("plan", "--channel", "없는채널"), ("show",), ("nothing",), ("restore", "--latest"), ("restore", "topic-20200101-000000", "--yes")):
            with self.subTest(argv=" ".join(argv)):
                code, out, err = self.run_cli(*argv)
                self.assertIn(code, (1, 2))
                self.assertNotIn("세부:", out + err)
                self.assertIsNone(DEVELOPER_TEXT.search(out + err), out + err)


class RestoreSafetyThroughTheCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.ctx = self.world.ctx
        ss.run_cli(self.ctx, "topics", "generate", "--today", TODAY, "--target", "4", "--yes")
        ss.run_cli(self.ctx, "topics", "backup")

    def test_a_current_seed_file_with_a_key_shape_stops_the_restore_with_a_clear_message_and_changes_nothing(self):
        data = json.loads(self.world.paths.seeds.read_text(encoding="utf-8"))
        data["seeds"][0]["keyword"] = f"예시 {KEY_LIKE}"
        self.world.paths.seeds.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        before = folder_digests(self.world.paths.folder)
        code, out, err = ss.run_cli(self.ctx, "topics", "restore", "--latest", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("TOPIC_BACKUP_BLOCKED", err)
        self.assertIn("seeds.json", err)
        self.assertIn("아무것도 바꾸지 않았습니다", err)
        self.assertNotIn("깨져", out + err, "멀쩡한 보관함을 '깨져 있던' 이라고 말하지 않는다")
        self.assertNotIn(KEY_LIKE, out + err)
        self.assertEqual(folder_digests(self.world.paths.folder), before)
        self.assertEqual([name for name in os.listdir(self.world.paths.folder) if ".bad-" in name], [])

    def test_a_broken_current_seed_file_is_kept_aside_and_the_screen_says_so(self):
        self.world.paths.seeds.write_bytes(b"{broken")
        code, out, err = ss.run_cli(self.ctx, "topics", "restore", "--latest", "--yes")
        self.assertEqual(code, 0, err)
        self.assertIn("읽을 수 없던 지금 설정 파일은 지우지 않고 옆으로 옮겨 두었습니다", out)
        self.assertNotIn("깨져 있던 지금 후보 보관함", out, "보관함은 멀쩡했다")
        self.assertTrue([name for name in os.listdir(self.world.paths.folder) if name.startswith("seeds.json.bad-")])

    def test_the_json_output_of_a_restore_lists_the_files_kept_aside(self):
        self.world.paths.seeds.write_bytes(b"{broken")
        code, out, err = ss.run_cli(self.ctx, "topics", "restore", "--latest", "--yes", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(len(data["moved_json"]), 1)
        self.assertTrue(Path(data["moved_json"][0]).name.startswith("seeds.json.bad-"))
        self.assertIsNone(data["moved_aside"], "보관함은 멀쩡했다")

    def test_a_wrong_backup_name_gets_a_backup_specific_message_not_the_post_store_one(self):
        code, out, err = ss.run_cli(self.ctx, "topics", "restore", "topic-20200101-000000", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("TOPIC_BACKUP_INVALID", err)
        self.assertIn("백업 폴더에서 찾을 수 없습니다", err)
        self.assertNotIn("이미 지운 글", err)
        with tempfile.TemporaryDirectory() as other:
            code, out, err = ss.run_cli(World(other).ctx, "topics", "restore", "--latest", "--yes")
            self.assertEqual(code, 1)
            self.assertIn("topics backup", err, "백업이 하나도 없으면 먼저 만들라고 알린다")


class KeyShapeAndEmptyStoreThroughTheCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.ctx = self.world.ctx

    def test_generate_withholds_the_key_shaped_seed_names_it_and_check_warns_first(self):
        data = json.loads(self.world.paths.seeds.read_text(encoding="utf-8"))
        data["seeds"][0]["keyword"] = f"예시 {KEY_LIKE}"
        self.world.paths.seeds.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        code, out, err = ss.run_cli(self.ctx, "topics", "check", "--today", TODAY)
        self.assertEqual(code, 0)
        self.assertIn("키·토큰처럼 보이는 글이 든 곳", out)
        self.assertIn("씨앗 ‘g1’", out)
        self.assertNotIn(KEY_LIKE, out + err)
        code, out, err = ss.run_cli(self.ctx, "topics", "generate", "--today", TODAY, "--target", "6", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("후보를 만들지 않았습니다", out)
        self.assertIn("씨앗 ‘g1’", out)
        self.assertNotIn(KEY_LIKE, out + err)
        self.assertNotIn(KEY_LIKE.encode("utf-8"), self.world.paths.database.read_bytes())

    def test_a_zero_byte_store_is_shown_as_empty_and_the_save_command_makes_it(self):
        self.world.paths.folder.mkdir(parents=True, exist_ok=True)
        self.world.paths.database.write_bytes(b"")
        code, out, err = ss.run_cli(self.ctx, "topics", "status")
        self.assertEqual(code, 0, err)
        self.assertIn("비어 있음(0바이트", out)
        self.assertEqual(self.world.paths.database.stat().st_size, 0, "읽기 명령은 0바이트 파일을 바꾸지 않는다")
        code, out, err = ss.run_cli(self.ctx, "topics", "generate", "--today", TODAY, "--target", "3", "--yes")
        self.assertEqual(code, 0, err)
        self.assertGreater(self.world.paths.database.stat().st_size, 0)


class ErrorNotesTest(unittest.TestCase):
    """복원이 되돌리다 또 실패했을 때 못 돌린 파일 이름 같은 쉬운 말은 오류의 `notes` 로 '참고:' 줄에 보이고 `--json` 에도 담긴다(D-76) — 노트가 없는 오류의 출력은 그대로다."""

    def test_notes_are_shown_as_reference_lines_and_in_json_only_when_there_are_some(self):
        plain = AppError("TOPIC_STORE_LOCKED")
        self.assertEqual(cli._error_text(plain, False), fmt.error_lines(plain), "노트가 없는 오류의 출력은 그대로다")
        self.assertNotIn("notes", cli._error_payload(plain))
        noted = AppError("TOPIC_STORE_LOCKED")
        noted.notes = ("calendar.json 은(는) 원래 내용으로 돌리지 못했습니다 — 원래 내용은 직전 상태 백업(`before-restore`)에 있습니다",)
        lines = cli._error_text(noted, False)
        self.assertIn("  참고: " + noted.notes[0], lines)
        self.assertEqual(lines[1], "  코드: TOPIC_STORE_LOCKED", "원래 오류 코드는 그대로다")
        self.assertEqual(cli._error_payload(noted)["notes"], list(noted.notes))

    def test_every_note_is_shown_and_listed_in_json_not_only_the_first(self):
        error = AppError("TOPIC_STORE_LOCKED")
        error.notes = ("첫째 파일 안내", "둘째 파일 안내", "셋째 파일 안내")
        shown = [line for line in cli._error_text(error, False) if line.startswith("  참고: ")]
        self.assertEqual(shown, ["  참고: 첫째 파일 안내", "  참고: 둘째 파일 안내", "  참고: 셋째 파일 안내"])
        self.assertEqual(cli._error_payload(error)["notes"], ["첫째 파일 안내", "둘째 파일 안내", "셋째 파일 안내"])

    def test_a_restore_that_fails_twice_shows_the_original_code_and_the_file_names_through_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = World(tmp)
            ss.run_cli(world.ctx, "topics", "generate", "--today", TODAY, "--target", "4", "--yes")
            ss.run_cli(world.ctx, "topics", "backup")
            world.paths.database.write_bytes(b"junk" * 1024)
            world.paths.seeds.write_bytes(b'{"seeds": [oops')
            state, real_write = {"rolling": False}, bk._write_bytes

            def fail_restore(self_, backup):
                state["rolling"] = True
                raise AppError("TOPIC_STORE_LOCKED", detail="일부러 낸 첫 실패")

            def full_disk(path, data):
                if state["rolling"]:
                    raise OSError(errno.ENOSPC, "일부러 낸 디스크 가득")
                return real_write(path, data)

            with mock.patch.object(TopicStore, "restore_from", fail_restore), mock.patch.object(bk, "_write_bytes", full_disk):
                code, out, err = ss.run_cli(world.ctx, "topics", "restore", "--latest", "--yes")
                self.assertEqual(code, 1)
                self.assertIn("코드: TOPIC_STORE_LOCKED", err, "원래 오류 코드가 그대로다")
                self.assertIn("참고:", err)
                self.assertIn(layout.CALENDAR_FILE, err, "돌리지 못한 파일의 이름이 쉬운 말로 보인다")
                self.assertNotIn("OSError", err)
                state["rolling"] = False
                code, out, err = ss.run_cli(world.ctx, "topics", "restore", "--latest", "--yes", "--json")
            payload = json.loads(out)
            self.assertEqual(payload["error"]["code"], "TOPIC_STORE_LOCKED")
            self.assertTrue(payload["error"]["notes"])
            self.assertEqual([name for name in os.listdir(world.paths.folder) if ".bad-" in name or name.endswith(".restoring")], [], "옮긴 파일은 모두 제자리로 돌아왔다")


class ZeroByteSettingsThroughTheCliTest(unittest.TestCase):
    def test_init_yes_fills_a_zero_byte_settings_file_and_check_says_so_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = World(tmp, with_world=False)
            world.paths.folder.mkdir(parents=True, exist_ok=True)
            world.paths.seeds.write_bytes(b"")
            code, out, err = ss.run_cli(world.ctx, "topics", "check")
            self.assertEqual(code, 1)
            self.assertIn("topics init --yes", out, "0바이트 파일은 채우는 길을 알려 준다")
            code, out, err = ss.run_cli(world.ctx, "topics", "init", "--yes")
            self.assertEqual(code, 0, err)
            self.assertGreater(world.paths.seeds.stat().st_size, 0)
            code, out, err = ss.run_cli(world.ctx, "topics", "check")
            self.assertEqual(code, 0, out + err)

    def test_check_shows_a_published_post_with_a_key_shape_in_its_own_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = World(tmp)
            folder = world.repo / "_posts" / "예시"
            folder.mkdir(parents=True)
            (folder / "2026-10-01-KR-100000.md").write_text(f'---\nlayout: post\ntitle: "예시 {KEY_LIKE}"\ncategory: "예시"\ntags: ["가"]\nlang: "ko"\nimage: "https://example.invalid/a.jpg"\n---\n본문\n', encoding="utf-8")
            code, out, err = ss.run_cli(world.ctx, "topics", "check", "--today", TODAY)
            self.assertEqual(code, 0, err)
            self.assertIn("발행한 글(블로그)에 키·토큰처럼 보이는 글이 든 곳", out)
            self.assertIn("백업은 막지 않습니다", out)
            self.assertNotIn(KEY_LIKE, out + err)
            code, out, err = ss.run_cli(world.ctx, "topics", "check", "--today", TODAY, "--json")
            self.assertEqual(len(json.loads(out)["data"]["public_key_shaped"]), 1)


class ListShowReviewLabelsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.ctx = self.world.ctx
        ss.run_cli(self.ctx, "topics", "generate", "--today", TODAY, "--target", "6", "--yes")

    def test_the_review_shows_days_left_before_the_deadline_and_the_word_expired_after_it(self):
        code, out, _err = ss.run_cli(self.ctx, "topics", "review", "--today", TODAY)
        self.assertEqual(code, 0)
        self.assertIn("90일", out)
        self.assertNotIn("지남", out.replace("기한이 지난 것 0개", ""))
        code, out, _err = ss.run_cli(self.ctx, "topics", "review", "--today", "2027-06-01")
        self.assertIn("지남", out)
        self.assertNotRegex(out, r"\d+일\s+예시")

    def test_the_auto_draft_stop_mark_is_shown_in_the_list_and_the_detail_only_when_the_calculation_says_so(self):
        plain = ss.run_cli(self.ctx, "topics", "list")[1] + ss.run_cli(self.ctx, "topics", "show", "1")[1]
        self.assertNotIn("(자동 초안 중지)", plain)
        real_assess = cli.topics.safety.assess

        def forced_stop(candidate):                                                      # 계산 결과만 '중지' 로 바꾼다(나머지 칸은 진짜 안전 표시)
            real = real_assess(candidate)
            return SimpleNamespace(**real._asdict(), level=real.level, stop=True)

        with mock.patch.object(cli.topics, "safety", SimpleNamespace(assess=forced_stop)):
            listed = ss.run_cli(self.ctx, "topics", "list")[1]
            shown = ss.run_cli(self.ctx, "topics", "show", "1")[1]
        self.assertEqual(listed.count("(자동 초안 중지)"), len([line for line in listed.splitlines() if re.match(r"\s*\d+\s+[0-9a-f]{8}", line)]), "목록의 모든 후보 줄에 표시")
        self.assertIn("(자동 초안 중지)", shown)

    def test_a_target_written_with_digits_of_other_scripts_is_a_usage_error_not_a_number(self):
        for typed in (chr(0x663), chr(0xFF13), chr(0x0663) + "0", "3" + chr(0x0660)):
            with self.subTest(typed=ascii(typed)):
                code, out, err = ss.run_cli(self.ctx, "topics", "plan", "--target", typed)
                self.assertEqual(code, 2)
                self.assertIn("채널당 후보 수", err)
                self.assertNotIn(typed, err)

    def test_the_backup_help_says_it_is_the_only_exception_to_read_only_by_default(self):
        code, out, _err = ss.run_cli(self.ctx, "topics", "backup", "--help")
        self.assertEqual(code, 0)
        flat = " ".join(out.split())
        self.assertIn("읽기 전용 기본의 유일한 예외", flat)
        self.assertIn("기존 데이터는 바꾸지 않", flat)
        self.assertIn("오래된 백업", flat)


class UsageErrorsDoNotEchoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = World(self.tmp.name).ctx

    def test_a_key_shaped_value_in_any_place_is_never_shown_again(self):
        cases = (
            ("status", KEY_LIKE), ("plan", "--channel", KEY_LIKE), ("plan", "--today", KEY_LIKE), ("plan", "--target", KEY_LIKE), ("plan", f"--{KEY_LIKE}"), ("plan", f"--yes={KEY_LIKE}"),
            ("plan", "--json=" + KEY_LIKE), ("generate", "--yes", KEY_LIKE), ("list", "--status", KEY_LIKE), ("list", "--band", KEY_LIKE), ("list", "--channel", KEY_LIKE), ("show",), ("show", KEY_LIKE),
            ("show", "1", KEY_LIKE), ("restore", KEY_LIKE), ("restore", KEY_LIKE, "--yes"), ("restore", "--latest", KEY_LIKE), ("backup", KEY_LIKE), ("review", "--today", KEY_LIKE),
            (KEY_LIKE,), ("plan", "--today", "2026-11-10", "--target", "0"),
        )
        for argv in cases:
            for flag in ((), ("--json",)):
                with self.subTest(argv=" ".join(argv)[:40], flag=flag):
                    code, out, err = ss.run_cli(self.ctx, "topics", *argv, *flag)
                    self.assertIn(code, (1, 2), f"{argv} → {code}")
                    self.assertNotIn(KEY_LIKE, out + err)
                    self.assertNotIn(KEY_LIKE[:20], out + err, "키 모양의 앞부분도 남지 않는다")

    def test_abbreviated_options_are_refused_so_a_shortcut_cannot_trigger_a_save(self):
        for argv in (("generate", "--y"), ("generate", "--ye"), ("init", "--yes1"), ("restore", "--lat"), ("plan", "--tod", TODAY), ("plan", "--tar", "3")):
            with self.subTest(argv=argv):
                code, out, err = ss.run_cli(self.ctx, "topics", *argv)
                self.assertEqual(code, 2)
        self.assertFalse(tf_database(self.ctx).exists())

    def test_the_usage_error_names_the_option_in_plain_words_not_the_value(self):
        code, out, err = ss.run_cli(self.ctx, "topics", "plan", "--target", "abc")
        self.assertEqual(code, 2)
        self.assertIn("사용법 오류", err)
        self.assertIn("채널당 후보 수", err)
        self.assertNotIn("abc", err)
        code, out, err = ss.run_cli(self.ctx, "topics", "plan", "--today", "내일")
        self.assertEqual(code, 2)
        self.assertNotIn("내일", err)
        code, out, err = ss.run_cli(self.ctx, "topics", "nothing")
        self.assertEqual(code, 2)
        self.assertNotIn("nothing", err)
        for argv, typed in ((("plan", "--channel", "내채널이름"), "내채널이름"), (("list", "--band", "내구간이름"), "내구간이름"), (("list", "--status", "내상태이름"), "내상태이름")):
            with self.subTest(argv=" ".join(argv)):
                code, out, err = ss.run_cli(self.ctx, "topics", *argv)
                self.assertEqual(code, 2)
                self.assertIn("다음 중 하나여야 합니다", err)
                self.assertNotIn(typed, out + err, "틀린 값(키 모양이 아닌 보통 글도)은 되풀이하지 않는다")

    def test_the_not_found_errors_repeat_only_number_shaped_text(self):
        code, out, err = ss.run_cli(self.ctx, "topics", "show", "7")
        self.assertEqual(code, 1)
        self.assertIn("TOPIC_CANDIDATE_NOT_FOUND", err)
        code, out, err = ss.run_cli(self.ctx, "topics", "show", "abc123")
        self.assertIn("abc123", err, "번호 모양은 되풀이한다(친 번호를 확인할 수 있게)")
        code, out, err = ss.run_cli(self.ctx, "topics", "restore", "topic-20200101-000000", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("topic-20200101-000000", err)
        code, out, err = ss.run_cli(self.ctx, "topics", "restore", "내 폴더 이름", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("(입력한 파일)", err)
        self.assertNotIn("내 폴더 이름", err)


class NoticeLinesTest(unittest.TestCase):
    def make(self, code, title, *details):
        return notice.Notice(code=code, level="WARNING", title=title, message="무슨 일인지 설명합니다.", action="이렇게 하세요.", details=details)

    def test_notices_with_the_same_code_are_one_entry_with_all_their_details_in_order_without_repeats(self):
        lines = tfmt._notice_lines([self.make("HEALTH_TOPIC", "첫째 제목", "가 · 1건"), self.make("ECONOMIC_CHECK", "둘째 제목", "다 · 3건"), self.make("HEALTH_TOPIC", "첫째 제목", "나 · 2건", "가 · 1건")])
        self.assertEqual(lines, ["  - 첫째 제목: 무슨 일인지 설명합니다. 이렇게 하세요.", "      · 가 · 1건", "      · 나 · 2건", "  - 둘째 제목: 무슨 일인지 설명합니다. 이렇게 하세요.", "      · 다 · 3건"])

    def test_a_long_detail_list_is_cut_after_four_lines_with_the_count_of_the_rest(self):
        lines = tfmt._notice_lines([self.make("HEALTH_TOPIC", "제목", *[f"세부 {number}" for number in range(1, 7)])], indent="")
        self.assertEqual(lines[0], "- 제목: 무슨 일인지 설명합니다. 이렇게 하세요.")
        self.assertEqual(lines[1:], ["    · 세부 1", "    · 세부 2", "    · 세부 3", "    · 세부 4", "    · 그 밖에 2건"])


def tf_database(ctx):
    from chanceblog_desktop.service import topic_files as tf
    return tf.topic_paths(ctx.workspace).database


class StoreStatesInCliTest(unittest.TestCase):
    def test_a_newer_or_broken_store_is_reported_by_status_and_refused_by_the_other_commands_without_changing_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = World(tmp)
            world.generate(target=4)
            database = world.paths.database
            connection = sqlite3.connect(str(database))
            with connection:
                connection.execute("PRAGMA user_version = 9")
            connection.close()
            before = database.read_bytes()
            code, out, _err = ss.run_cli(world.ctx, "topics", "status")
            self.assertEqual(code, 0)
            self.assertIn("더 새로운 버전", out)
            for argv in (("plan",), ("list",), ("top",), ("review",), ("generate", "--yes"), ("backup",)):
                with self.subTest(argv=argv):
                    code, out, err = ss.run_cli(world.ctx, "topics", *argv)
                    self.assertEqual(code, 1)
                    self.assertTrue("TOPIC_STORE_VERSION_UNSUPPORTED" in err or "TOPIC_BACKUP_BLOCKED" in err, err)
                    self.assertEqual(database.read_bytes(), before, "더 새로운 파일은 한 바이트도 바뀌지 않는다")


def setUpModule():
    ss.external_write_on()                                   # 이 시험은 게시 흐름을 쓴다 — 외부 Write 관문을 임시로만 연다(소스 상수는 False — PCSEC1 H3)


def tearDownModule():
    ss.external_write_off()


if __name__ == "__main__":
    unittest.main()
