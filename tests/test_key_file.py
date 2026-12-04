"""구글에서 받은 JSON 파일로 Blogger 키 칸 채우기 — 순수 부품 시험(INPUTS-2 A, 운영자 확인 073 ①, 결정 D-1120·D-1121). PySide6 없이 돈다(CI 와 같은 조건).

가짜 파일(임시 폴더)과 가짜 경로 함수·값을 모으는 가짜 채우기 함수만 쓴다 — 진짜 열기 대화상자·진짜 칸·진짜 키·네트워크가 없다. 가짜 값은 `blogger_support` 의 조립한 `CANARY_` 글이다.

지키는 것:
  1) 운영자가 고른 파일 하나만, 크기(64KB)를 먼저 보고 읽는다. 한도 경계(65536 통과·65537 거절)와 '읽기 전에 거절하면 파일을 열지 않는다' 를 센다. 읽을 때도 한도 + 1 바이트까지만 읽는다.
  2) 글자는 엄격하다 — UTF-8 엄격·BOM 하나까지만(둘이면 거절)·같은 키가 둘·`NaN`·깊이·큰 숫자·깨진 글자 거절.
  3) 모양은 `installed` 하나만 — `web` 만 있으면 데스크톱 앱용이 아니라는 안내, 그 밖의 모양은 모양이 아니라는 안내, 시크릿이 없으면 따로 안내한다. 두 값만 취하고 나머지 키는 어디로도 안 간다.
  4) 값은 키 칸과 같은 검사(서비스의 Blogger 두 칸과 같은 한도·글자·눈에 안 보이는 글자·아이디 칸의 비밀 키 모양)를 지나야 하고, 하나라도 틀리면 **둘 다** 채우지 않는다(채우기 함수가 불리지 않는다).
  5) 값은 돌려주지 않는다 — 결과·모듈·로그·표준 출력·예외 글 어디에도 시크릿이 없고, 채우기 함수가 예외를 내도 되던지지 않는다. 파일은 지우지도 고치지도 않는다(바이트·수정 시각 그대로).
  6) 문구는 쉬운 말이고 단추 이름이 진짜 단추 글과 같으며, 어느 문장에도 값·경로가 없다.
"""
import ast
import contextlib
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import blogger_support as bs  # noqa: E402
import key_leak_support as kls  # noqa: E402

from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.ui.core import key_file as kf  # noqa: E402
from chanceblog_desktop.ui.core import key_file_text, key_rules, services, text  # noqa: E402

ID = bs.CLIENT_ID
SECRET = "GOCSPX-" + "CANARY_" + "KF_" + kls.make_key("a", 20)      # 조립한 가짜 시크릿 — 낱말(`SECRET` 같은)이 섞이지 않아 소스의 이름·문장과 겹치지 않는다
PROBES = kls.needles(SECRET)
SRC = ROOT / "src" / "chanceblog_desktop" / "ui" / "core"
T = key_file_text.KEY_FILE_T


def google_file(shape="installed", **changes):
    """구글이 주는 파일과 같은 모양의 가짜 — 바깥 키 하나 아래 아이디·시크릿과 안 쓰는 키들."""
    inner = {"client_id": ID, "project_id": "canary-project", "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token",
             "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs", "client_secret": SECRET, "redirect_uris": ["http://localhost"]}
    inner.update(changes)
    return {shape: inner}


def without(payload, name):
    inner = dict(payload["installed"])
    inner.pop(name)
    return {"installed": inner}


class Rig:
    """임시 폴더 하나 — 가짜 파일을 쓰고 한 번 돌려 (결과, 채우기 호출들) 을 돌려준다."""

    def __init__(self, test):
        holder = tempfile.TemporaryDirectory()
        test.addCleanup(holder.cleanup)
        self.root = Path(holder.name)
        self.count = 0

    def write(self, data):
        self.count += 1
        path = self.root / f"keys{self.count}.json"
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode("utf-8"))
        return path

    def run(self, target):
        """`target` 은 경로(글·경로 객체) 또는 경로를 돌려주는 함수."""
        calls = []
        result = kf.fill_from_file(target if callable(target) else (lambda: target), lambda client_id, client_secret: calls.append((client_id, client_secret)))
        return result, calls

    def run_data(self, data):
        return self.run(self.write(data))


class HappyPathTest(unittest.TestCase):
    def test_a_google_desktop_file_fills_both_fields_once_with_exactly_the_two_values(self):
        rig = Rig(self)
        result, calls = rig.run_data(google_file())
        self.assertEqual((result.kind, result.filled, result.text), (kf.FILLED, True, T["keyfile_filled"]))
        self.assertEqual(calls, [(ID, SECRET)])

    def test_nothing_but_the_two_values_leaves_the_module(self):
        rig = Rig(self)
        payload = google_file(project_id="canary-project-ko-" + chr(0xac00) * 3, extra_key_a="x", extra_key_b=["y", {"z": 1}])
        payload["note"] = "top-level extras are ignored"
        result, calls = rig.run_data(payload)
        self.assertEqual(result.kind, kf.FILLED)
        self.assertEqual(calls, [(ID, SECRET)])
        self.assertEqual([len(args) for args in calls], [2], "채우기 함수는 값 두 개만 받는다")

    def test_a_path_text_a_path_object_and_a_path_like_object_all_work(self):
        rig = Rig(self)
        path = rig.write(google_file())

        class Like:
            def __fspath__(self):
                return str(path)

        for label, target in (("글", str(path)), ("경로 객체", path), ("경로 비슷한 객체", Like())):
            with self.subTest(label):
                result, calls = rig.run(target)
                self.assertEqual((result.kind, calls), (kf.FILLED, [(ID, SECRET)]))

    def test_pretty_printed_json_and_a_single_bom_are_accepted(self):
        rig = Rig(self)
        pretty = json.dumps(google_file(), indent=2, ensure_ascii=False).encode("utf-8")
        result, calls = rig.run_data(pretty)
        self.assertEqual((result.kind, calls), (kf.FILLED, [(ID, SECRET)]))
        result, calls = rig.run_data(kf.BOM + pretty)
        self.assertEqual((result.kind, calls), (kf.FILLED, [(ID, SECRET)]), "메모장 'UTF-8(BOM 있음)' 저장 파일")

    def test_two_boms_are_not_json(self):
        rig = Rig(self)
        result, calls = rig.run_data(kf.BOM + kf.BOM + json.dumps(google_file()).encode("utf-8"))
        self.assertEqual((result.kind, calls), (kf.NOT_JSON, []))

    def test_the_boundary_values_of_both_fields_are_accepted(self):
        rig = Rig(self)
        for label, client_id, secret in (("아이디 20자", "a" * 20, SECRET), ("아이디 128자", "a" * 128, SECRET), ("시크릿 8자", ID, "s" * 8), ("시크릿 128자", ID, "s" * 128),
                                         ("허용 기호", ID[:20] + "_-+/=.~:", "s" * 7 + "_-+/=.~:")):
            with self.subTest(label):
                result, calls = rig.run_data(google_file(client_id=client_id, client_secret=secret))
                self.assertEqual((result.kind, calls), (kf.FILLED, [(client_id, secret)]))


class RefusedTest(unittest.TestCase):
    """거절은 모두: 채우기 함수가 불리지 않고, 결과 문장은 그 종류의 정해진 문장이고, 문장에 값이 없다."""

    def refused(self, rig, data, kind):
        result, calls = rig.run_data(data)
        self.assertEqual(calls, [], "어떤 거절에도 칸을 채우지 않는다")
        self.assertEqual((result.kind, result.filled), (kind, False))
        self.assertEqual(result.text, T[kf.TEXT_KEY[kind]])
        for needle in (ID, SECRET):
            self.assertNotIn(needle, result.text)
        return result

    def test_the_web_app_file_gets_the_not_for_desktop_message(self):
        rig = Rig(self)
        result = self.refused(rig, google_file("web"), kf.WEB_APP)
        self.assertIn("데스크톱 앱용이 아니에요", result.text)

    def test_other_shapes_are_a_wrong_shape(self):
        rig = Rig(self)
        both = google_file()
        both["web"] = google_file("web")["web"]
        cases = {
            "installed 와 web 이 함께": both, "빈 객체": {}, "다른 키": {"other": google_file()["installed"]}, "installed 가 글": {"installed": "x"}, "installed 가 목록": {"installed": [google_file()["installed"]]},
            "installed 가 null": {"installed": None}, "installed 가 숫자": {"installed": 3}, "아이디 키 없음": without(google_file(), "client_id"),
            "최상위가 목록": [google_file()], "최상위가 글": "text", "최상위가 숫자": 7, "최상위가 null": None, "최상위가 참": True,
        }
        for label, data in cases.items():
            with self.subTest(label):
                self.refused(rig, data, kf.WRONG_SHAPE)

    def test_a_missing_or_empty_secret_is_told_apart(self):
        rig = Rig(self)
        for label, data in (("키 없음", without(google_file(), "client_secret")), ("빈 글", google_file(client_secret="")), ("null", google_file(client_secret=None))):
            with self.subTest(label):
                self.refused(rig, data, kf.NO_SECRET)

    def test_values_that_are_not_text_are_a_bad_value(self):
        rig = Rig(self)
        for label, value in (("숫자", 123), ("null", None), ("목록", ["a"]), ("객체", {"a": 1}), ("참", True), ("거짓", False), ("0", 0)):
            with self.subTest("아이디 " + label):
                self.refused(rig, google_file(client_id=value), kf.BAD_VALUE)
            if value is not None:
                with self.subTest("시크릿 " + label):
                    self.refused(rig, google_file(client_secret=value), kf.BAD_VALUE)

    def test_length_limits_match_the_key_fields(self):
        rig = Rig(self)
        for label, changes in (("아이디 19자", {"client_id": "a" * 19}), ("아이디 129자", {"client_id": "a" * 129}), ("아이디 빈 글", {"client_id": ""}),
                               ("시크릿 7자", {"client_secret": "s" * 7}), ("시크릿 129자", {"client_secret": "s" * 129})):
            with self.subTest(label):
                self.refused(rig, google_file(**changes), kf.BAD_VALUE)

    def test_hidden_characters_and_wrong_symbols_are_refused_in_both_fields(self):
        rig = Rig(self)
        bad = {"가운데 공백": "ab cd", "앞 공백": " abcd", "뒤 공백": "abcd ", "줄바꿈": "ab" + chr(10) + "cd", "탭": "ab" + chr(9) + "cd", "폭 없는 공백": "ab" + chr(0x200B) + "cd", "줄 안 끊는 공백": "ab" + chr(0xA0) + "cd",
               "BOM 글자": "ab" + chr(0xFEFF) + "cd", "방향 바꿈": "ab" + chr(0x202E) + "cd", "따옴표": 'ab"cd', "홑따옴표": "ab'cd", "괄호": "ab(cd)", "꺾쇠": "ab<cd>", "역슬래시": "ab" + chr(92) + "cd",
               "한글": "ab" + chr(0xAC00) + "cd", "샵": "ab#cd", "골뱅이": "ab@cd", "퍼센트": "ab%cd", "별": "ab*cd", "느낌표": "ab!cd", "쉼표": "ab,cd", "세미콜론": "ab;cd", "중괄호": "ab{cd}"}
        for label, piece in bad.items():
            with self.subTest("아이디 " + label):
                self.refused(rig, google_file(client_id=ID[:30] + piece + ID[30:]), kf.BAD_VALUE)
            with self.subTest("시크릿 " + label):
                self.refused(rig, google_file(client_secret=SECRET[:12] + piece + SECRET[12:]), kf.BAD_VALUE)

    def test_a_secret_shaped_value_in_the_open_id_field_is_refused_like_the_key_dialog_does(self):
        self.assertEqual(key_rules.open_field_problem(SECRET), "keyish", "전제 — 가짜 시크릿은 접두사가 있는 비밀 모양이다")
        rig = Rig(self)
        self.refused(rig, google_file(client_id=SECRET), kf.BAD_VALUE)
        result, calls = rig.run_data(google_file(client_secret=SECRET))
        self.assertEqual((result.kind, calls), (kf.FILLED, [(ID, SECRET)]), "시크릿 칸에는 비밀 모양이 있는 것이 정상이다")

    def test_one_bad_value_blocks_both_fields(self):
        rig = Rig(self)
        self.refused(rig, google_file(client_secret="short"), kf.BAD_VALUE)
        self.refused(rig, google_file(client_id="short"), kf.BAD_VALUE)


class JsonStrictnessTest(unittest.TestCase):
    def refused(self, rig, raw):
        result, calls = rig.run_data(raw)
        self.assertEqual((result.kind, calls), (kf.NOT_JSON, []))
        self.assertEqual(result.text, T["keyfile_not_json"])

    def test_broken_or_unusual_json_is_not_json(self):
        rig = Rig(self)
        good = json.dumps(google_file()).encode("utf-8")
        deep = b'{"installed":{"client_id":"' + ID.encode() + b'","client_secret":"' + SECRET.encode() + b'","x":' + b"[" * 30 + b"]" * 30 + b"}}"
        big_int = good.replace(b'"project_id"', b'"n": 123456789012345678901, "project_id"')
        cases = {
            "빈 파일": b"", "공백뿐": b"   " + chr(10).encode(), "여는 괄호만": b"{", "끝이 잘림": good[:-5], "NaN": good.replace(b'"canary-project"', b"NaN"), "무한대": good.replace(b'"canary-project"', b"Infinity"),
            "같은 키 installed 둘": b'{"installed":' + json.dumps(google_file()["installed"]).encode() + b',"installed":{}}', "안쪽 같은 키 둘": good.replace(b'"project_id"', b'"client_secret": "x", "project_id"'),
            "너무 깊음": deep, "큰 숫자": big_int, "깨진 UTF-8": good.replace(b"canary-project", b"canary" + bytes([0xFF]) + b"-project"), "UTF-16 파일": json.dumps(google_file()).encode("utf-16"),
            "짝 없는 서로게이트": good.replace(b'"canary-project"', b'"' + chr(92).encode() + b'ud800"'), "그림 파일 앞부분": bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10]) + bytes(range(100)),
            "JSON 앞 쓰레기": b"x" + good, "JSON 뒤 쓰레기": good + b"x",
        }
        for label, raw in cases.items():
            with self.subTest(label):
                self.refused(rig, raw)


class FileHandlingTest(unittest.TestCase):
    def padded(self, size):
        """정확히 `size` 바이트인 올바른 JSON(끝을 공백으로 채움)."""
        raw = json.dumps(google_file()).encode("utf-8")
        return raw + b" " * (size - len(raw))

    def spy(self):
        """`Path.open` 호출 기록 — (경로 이름, 모드)."""
        opened, real = [], Path.open

        def watch(self, mode="r", *args, **kwargs):
            opened.append((self.name, mode))
            return real(self, mode, *args, **kwargs)

        return opened, mock.patch.object(Path, "open", watch)

    def test_the_size_limit_boundary_is_65536_and_a_bigger_file_is_never_opened(self):
        self.assertEqual(kf.MAX_BYTES, 64 * 1024)
        rig = Rig(self)
        exact, over = rig.write(self.padded(kf.MAX_BYTES)), rig.write(self.padded(kf.MAX_BYTES + 1))            # 파일 쓰기는 기록 밖에서 한다(쓰기도 `Path.open` 을 지난다)
        self.assertEqual((exact.stat().st_size, over.stat().st_size), (65536, 65537))
        opened, patch = self.spy()
        with patch:
            result, calls = rig.run(exact)
            self.assertEqual((result.kind, calls, opened), (kf.FILLED, [(ID, SECRET)], [(exact.name, "rb")]), "한도 그대로는 읽는다")
            opened.clear()
            result, calls = rig.run(over)
            self.assertEqual((result.kind, calls, opened), (kf.TOO_BIG, [], []), "한도를 넘으면 열지 않고 거절한다")
            self.assertEqual(result.text, T["keyfile_too_big"])

    def test_a_file_that_grew_after_the_size_check_is_read_only_up_to_the_limit_plus_one(self):
        rig = Rig(self)
        path = rig.write(b" " * (kf.MAX_BYTES * 3))
        counts = []
        real = kf.read_head

        def watch(target, count=64):
            counts.append(count)
            data = real(target, count)
            counts.append(len(data))
            return data

        small = os.stat(path)
        fake = mock.Mock(st_mode=small.st_mode, st_size=100)
        with mock.patch.object(kf, "read_head", watch), mock.patch.object(kf.os, "stat", return_value=fake):
            result, calls = rig.run(path)
        self.assertEqual((result.kind, calls), (kf.TOO_BIG, []))
        self.assertEqual(counts, [kf.MAX_BYTES + 1, kf.MAX_BYTES + 1], "한도 + 1 바이트까지만 읽는다")

    def test_the_file_is_opened_read_only_once_and_never_changed_or_removed(self):
        rig = Rig(self)

        def forbidden(*args, **kwargs):
            raise AssertionError("파일을 쓰거나 지우거나 바꾸면 안 된다")

        for label, data in (("성공", google_file()), ("web", google_file("web")), ("모양 아님", {"x": 1}), ("깨짐", b"{")):
            path = rig.write(data)
            before = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
            opened, patch = self.spy()
            with self.subTest(label), patch, mock.patch("builtins.open", forbidden), mock.patch.multiple(os, remove=forbidden, unlink=forbidden, rename=forbidden, replace=forbidden, rmdir=forbidden):
                rig.run(path)
            self.assertEqual(opened, [(path.name, "rb")])
            self.assertEqual((hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns), before)
            self.assertTrue(path.exists())
        self.assertEqual(sorted(item.name for item in rig.root.iterdir()), sorted(f"keys{number}.json" for number in range(1, rig.count + 1)), "다른 파일이 생기지 않았다")

    def test_a_folder_a_missing_path_and_an_unreadable_file_are_told_apart(self):
        rig = Rig(self)
        folder = rig.root / "folder.json"
        folder.mkdir()
        opened, patch = self.spy()
        with patch:
            result, calls = rig.run(folder)
            self.assertEqual((result.kind, calls, opened), (kf.NOT_FILE, [], []))
            result, calls = rig.run(rig.root / "missing.json")
            self.assertEqual((result.kind, calls, opened), (kf.UNREADABLE, [], []))
            result, calls = rig.run("bad" + chr(0) + "path")
            self.assertEqual((result.kind, calls, opened), (kf.UNREADABLE, [], []))
        path = rig.write(google_file())
        with mock.patch.object(Path, "open", side_effect=PermissionError("denied")):
            result, calls = rig.run(path)
        self.assertEqual((result.kind, calls, result.text), (kf.UNREADABLE, [], T["keyfile_unreadable"]))

    def test_closing_the_dialog_touches_nothing(self):
        rig = Rig(self)

        def forbidden(*args, **kwargs):
            raise AssertionError("고르지 않았는데 파일을 건드렸다")

        for label, picked in (("None", None), ("빈 글", ""), ("공백뿐", "   ")):
            with self.subTest(label), mock.patch.object(kf.os, "stat", forbidden), mock.patch.object(Path, "open", forbidden):
                result, calls = rig.run(lambda picked=picked: picked)
            self.assertEqual((result.kind, result.text, calls), (kf.CANCELLED, "", []))

    def test_a_picker_that_fails_or_returns_something_else_is_an_unreadable_file(self):
        rig = Rig(self)

        def broken():
            raise RuntimeError("dialog crashed " + SECRET)

        for label, picker in (("대화상자 예외", broken), ("바이트 경로", lambda: b"x.json"), ("숫자", lambda: 5), ("객체", lambda: object())):
            with self.subTest(label):
                result, calls = rig.run(picker)
                self.assertEqual((result.kind, calls, result.text), (kf.UNREADABLE, [], T["keyfile_unreadable"]))
                self.assertEqual(kls.graph_hits(result, PROBES), [])


class NoRetentionTest(unittest.TestCase):
    def test_no_secret_anywhere_after_a_run_and_nothing_is_printed_or_logged(self):
        rig = Rig(self)
        path = rig.write(google_file())
        out, err = io.StringIO(), io.StringIO()
        with self.assertNoLogs(level="DEBUG"), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            results = [rig.run(path)[0], rig.run(rig.write(google_file("web")))[0], rig.run(rig.write(google_file(client_id="x")))[0]]
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        for result in results:
            with self.subTest(result.kind):
                self.assertEqual([item for item in (repr(result), str(result), repr(result.to_dict()), repr(vars(result)), result.text) if any(needle in item for needle in PROBES)], [])
                self.assertEqual(kls.graph_hits(result, PROBES), [])
        namespace = {name: value for name, value in vars(kf).items() if name != "__builtins__"}
        self.assertEqual(kls.graph_hits(namespace, PROBES), [], "모듈이 값을 어디에도 붙잡고 있지 않다")

    def test_the_module_keeps_no_state_between_calls(self):
        mutable = sorted(name for name, value in vars(kf).items() if not name.startswith("__") and isinstance(value, (list, dict, set, bytearray)))
        self.assertEqual(mutable, ["KEY_FILE_T", "TEXT_KEY"], "모듈 변수 가운데 바뀌는 것은 문구 표 둘(상수)뿐이다 — 캐시를 두지 않는다")
        rig = Rig(self)
        first = rig.run_data(google_file())
        second = rig.run_data(google_file(client_id="x"))
        third = rig.run_data(google_file())
        self.assertEqual([item[0].kind for item in (first, second, third)], [kf.FILLED, kf.BAD_VALUE, kf.FILLED], "앞 호출의 값이 다음 호출에 영향을 주지 않는다")
        self.assertEqual((second[1], third[1]), ([], [(ID, SECRET)]))

    def test_a_filler_that_fails_is_reported_without_raising_or_leaking(self):
        rig = Rig(self)
        path = rig.write(google_file())
        seen = []

        def failing(client_id, client_secret):
            seen.append((client_id, client_secret))
            raise RuntimeError("cannot set " + client_secret)

        result = kf.fill_from_file(lambda: path, failing)
        self.assertEqual((result.kind, result.text, len(seen)), (kf.FILL_FAILED, T["keyfile_fill_failed"], 1))
        self.assertEqual(kls.graph_hits(result, PROBES), [])
        self.assertIsNone(sys.exc_info()[0])

        def interrupt(client_id, client_secret):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            kf.fill_from_file(lambda: path, interrupt)

    def test_the_filler_is_not_called_by_any_refusal(self):
        rig = Rig(self)
        bad_payloads = (google_file("web"), {}, google_file(client_secret=""), google_file(client_id="x"), b"{", b"", self.too_big())
        for index, data in enumerate(bad_payloads):
            with self.subTest(index):
                self.assertEqual(rig.run_data(data)[1], [])

    def too_big(self):
        return b" " * (kf.MAX_BYTES + 1)


class SourceRulesTest(unittest.TestCase):
    """이 부품의 소스가 약속을 어기지 않는다 — 화면 층 소스 규칙 시험이 못 보는 것(읽기 전용·로그·값 꺼내기)을 여기서도 센다."""

    def tree(self, name):
        return ast.parse((SRC / name).read_text(encoding="utf-8"))

    def test_the_pure_files_import_nothing_that_connects_logs_or_draws(self):
        allowed = {"__future__", "os", "stat", "dataclasses", "re"}
        for name in ("key_file.py", "key_file_text.py", "site_address.py"):
            tree = self.tree(name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [(node.module or "").split(".")[0]] if node.level == 0 else []
                    if node.level:
                        self.assertTrue(node.level in (1, 3), f"{name}: 상대 가져오기 단계")
                else:
                    continue
                for module in modules:
                    with self.subTest(file=name, module=module):
                        self.assertIn(module, allowed)

    def test_no_call_in_the_file_logs_prints_writes_removes_or_takes_a_secret(self):
        banned = {"print", "open", "eval", "exec", "reveal", "take", "write", "write_text", "write_bytes", "unlink", "remove", "rename", "replace", "rmdir", "mkdir", "touch", "chmod", "copy", "copyfile", "move", "rmtree"}
        for name in ("key_file.py", "site_address.py"):
            for node in ast.walk(self.tree(name)):
                if isinstance(node, ast.Call):
                    called = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
                    with self.subTest(file=name, line=node.lineno):
                        self.assertNotIn(called, banned)
        source = (SRC / "key_file.py").read_text(encoding="utf-8")
        self.assertNotIn("logging", source)
        self.assertEqual(re.findall(r"\bread_head\(", source), ["read_head("], "파일을 여는 곳은 사진 앞부분 읽기와 같은 읽기 전용 함수 한 곳이다")

    def test_the_only_way_values_leave_the_module_is_the_fill_function(self):
        calls = [node for node in ast.walk(self.tree("key_file.py")) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "fill"]
        self.assertEqual(len(calls), 1, "채우기 함수를 부르는 곳은 한 곳뿐이다")
        public = [node.name for node in self.tree("key_file.py").body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")]
        self.assertEqual(public, ["fill_from_file"], "공개 함수는 값을 돌려주지 않는 하나뿐이다")


class MirrorAndTextTest(unittest.TestCase):
    def test_the_limits_equal_the_blogger_fields_the_service_checks(self):
        spec = cn.PURPOSES["blogger"]
        self.assertEqual((kf.CLIENT_ID_MIN, kf.CLIENT_ID_MAX), (spec.field("client_id").min_len, spec.field("client_id").max_len))
        self.assertEqual((key_rules.SECRET_MIN, kf.SECRET_MAX), (spec.field("client_secret").min_len, spec.field("client_secret").max_len))
        self.assertEqual((spec.field("client_id").charset, spec.field("client_secret").charset, spec.field("client_id").secret, spec.field("client_secret").secret), ("", "", False, True))
        table = dict((name, (label, minimum)) for name, label, minimum in services._FIELD_TABLE["blogger"])
        self.assertEqual((table["client_id"][1], table["client_secret"][1]), (kf.CLIENT_ID_MIN, key_rules.SECRET_MIN))

    def test_every_accepted_pair_passes_the_service_field_check_and_the_dialog_field_check(self):
        spec = cn.PURPOSES["blogger"]
        rig = Rig(self)
        for client_id, secret in ((ID, SECRET), ("a" * 20, "s" * 8), ("a" * 128, "s" * 128), (ID[:20] + "_-+/=.~:", "s" * 7 + "_-+/=.~:")):
            result, calls = rig.run_data(google_file(client_id=client_id, client_secret=secret))
            self.assertEqual(result.kind, kf.FILLED)
            cn.check_fields(spec, {"client_id": calls[0][0], "client_secret": calls[0][1]})
            self.assertEqual(key_rules.open_field_problem(calls[0][0]) or key_rules.secret_problem(calls[0][0]), "")
            self.assertEqual(key_rules.secret_problem(calls[0][1]), "")

    def test_the_texts_name_the_real_buttons_and_fields_and_follow_the_screen_text_rules(self):
        save = text.T["keys_reg_save"]
        self.assertEqual(save, "저장")
        labels = [label for _name, label, _minimum in services._FIELD_TABLE["blogger"]]
        self.assertEqual(labels, ["클라이언트 ID", "클라이언트 시크릿"])
        self.assertIn(f"‘{save}’ 을 눌러야 해요", T["keyfile_hint"])
        self.assertIn(f"‘{save}’ 을 눌러야 해요", T["keyfile_filled"])
        for label in labels:
            self.assertIn(label, T["keyfile_hint"])
            self.assertIn(label, T["keyfile_pick_a11y"])
        self.assertEqual(T["keyfile_pick"], "구글에서 받은 파일로 채우기", "운영자 확인 073 에 적은 단추 이름 그대로")
        self.assertEqual(set(kf.TEXT_KEY.values()) - set(T), set(), "모든 종류의 문장이 표에 있다")
        for key, value in T.items():
            with self.subTest(key):
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
                self.assertNotRegex(value, r"Traceback|Exception|Error\b")
                self.assertNotIn(chr(126), value, "물결표를 쓰지 않는다")
                self.assertNotIn("http", value.lower())
                self.assertNotIn("{", value)
                self.assertNotIn("}", value)
                self.assertEqual(value, value.strip())
                self.assertNotIn(chr(92), value)
                self.assertNotIn(ID, value)
                self.assertEqual(kls.text_hits(value, PROBES), [])

    def test_every_refusal_text_says_the_fields_stay_as_they_are_and_what_to_do(self):
        for kind in kf.KINDS:
            if kind in (kf.FILLED, kf.CANCELLED, kf.FILL_FAILED):
                continue
            with self.subTest(kind):
                value = T[kf.TEXT_KEY[kind]]
                self.assertTrue(value.endswith("칸은 그대로예요."), value)
                self.assertIn("골라 주세요", value, "무엇을 하면 되는지 말한다")
        self.assertIn("지우지 않아요", T["keyfile_stays"], "파일이 PC 에 남는다는 사실을 숨기지 않는다")
        self.assertIn("64KB", T["keyfile_too_big"])

    def test_the_dialog_filter_text_is_a_plain_json_filter_and_the_text_module_is_not_yet_merged_into_the_screen_table(self):
        self.assertEqual(T["keyfile_dialog_filter"], "JSON 파일 (*.json)")
        self.assertTrue(set(T).isdisjoint(text.T) or all(key in text.T for key in T), "B 단계에서 한 번에 합친다 — 반쯤 합쳐진 상태가 없다")


if __name__ == "__main__":
    unittest.main()
