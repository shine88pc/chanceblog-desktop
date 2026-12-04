"""구글에서 받은 JSON 파일로 Blogger 키 칸 채우기 — 순수 부품 시험(INPUTS-2 A, 운영자 확인 073 ①, 결정 D-1120·D-1121). PySide6 없이 돈다(CI 와 같은 조건).

가짜 파일(임시 폴더)과 가짜 경로 함수·값을 모으는 가짜 채우기 함수만 쓴다 — 진짜 열기 대화상자·진짜 칸·진짜 키·네트워크가 없다. 가짜 값은 `blogger_support` 의 조립한 `CANARY_` 글이다.

지키는 것:
  1) 운영자가 고른 파일 하나만, 크기(64KB)를 먼저 보고 읽는다. 한도 경계(65536 통과·65537 거절)와 '읽기 전에 거절하면 파일을 열지 않는다' 를 센다. 읽을 때도 한도 + 1 바이트까지만 읽는다.
  2) 글자는 엄격하다 — UTF-8 엄격·BOM 하나까지만(둘이면 거절)·같은 키가 둘·`NaN`·깊이·큰 숫자·깨진 글자 거절.
  3) 모양은 `installed` 하나만 — `web` 만 있으면 데스크톱 앱용이 아니라는 안내, 그 밖의 모양은 모양이 아니라는 안내, 시크릿이 없으면 따로 안내한다. 두 값만 취하고 나머지 키는 어디로도 안 간다.
  4) 값은 키 칸과 같은 검사(서비스의 Blogger 두 칸과 같은 한도·글자·눈에 안 보이는 글자·아이디 칸의 비밀 키 모양)를 지나야 하고, 하나라도 틀리면 **둘 다** 채우지 않는다(채우기 함수가 불리지 않는다).
  5) 값은 돌려주지 않는다 — 결과·모듈·로그·표준 출력·예외 글 어디에도 시크릿이 없고, 채우기 함수가 예외를 내도 되던지지 않는다. 파일은 지우지도 고치지도 않는다(바이트·수정 시각 그대로).
     소스는 예외를 스스로 만들지도 잇지도 이름으로 쥐지도 않고 호출하는 쪽의 처리 중인 예외를 건드리지 않는다 — 예외 연쇄에 값이 실릴 길이 없다(A-fix3).
  6) 문구는 쉬운 말이고 단추 이름이 진짜 단추 글과 같으며, 어느 문장에도 값·경로가 없다.
"""
import ast
import atexit
import contextlib
import gc
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import threading
import types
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


# ---- 호출 바로 뒤마다 값이 어디에 남았는지 훑는 도구(A-fix2 — 시험 Q 검증자 Q12·안전 S 검증자 S26) ----
CSEC = "KF2-Vh5Rk" + "_Ud8Mq" + "-Sx3Zc" + "_Pw6Tn" + "Yb4Lg"                 # 이 훑기만 쓰는 시크릿 — 다른 시험의 값과 겹치지 않아 함께 도는 묶음에서도 헷갈리지 않는다(실행 때 이어 붙인다)
UID = "kfprobe-" + "Zm4Qd7Vx2Rt" + "-Ny8Wb" + "-Lq3Pf"                             # 이 훑기만 쓰는 클라이언트 ID(같은 이유 — 다른 시험이 쓰는 숫자 상수·`.apps.example` 같은 흔한 꼬리와 닮은 조각을 두지 않는다)
WIDE = sorted(set(kls.needles(CSEC, size=8)) | set(kls.needles(UID, size=8)))   # 앱 전체·표준 모듈을 훑을 때의 조각(여덟 글자 창 — 다른 글에 우연히 있을 수 없다)
APP_PREFIX = "chanceblog_desktop"
GROWN = "읽는 사이 커진 파일"                                                                  # 훑기 표본 하나의 이름 — 이 표본만 읽기 함수를 바꿔치기해 부른다(`RetentionAfterEachCallTest.around`)
STASH = ("builtins", "sys", "os", "stat", "gc", "re", "json", "io", "logging", "warnings", "tempfile", "threading", "dataclasses", "contextlib", "atexit", "types")      # 값을 몰래 붙여 둘 만한 표준 모듈들


def holders(module):
    """모듈이 값을 붙잡을 수 있는 자리를 한 사전으로 모은다 — 모듈 변수·함수의 속성(`__dict__`)·클래스의 속성(`__dict__`). `graph_hits` 가 함수의 클로저·기본값과 모든 컨테이너를 따라간다."""
    found = {}
    for name, value in list(vars(module).items()):
        if name == "__builtins__":
            continue
        found["module." + name] = value
        if isinstance(value, types.FunctionType):
            found["function " + name + ".__dict__"] = dict(vars(value))
        elif isinstance(value, type):
            found["class " + name + ".__dict__"] = dict(vars(value))
    return found


def side_counts():
    """이름 공간으로는 안 보이는 곳에 값을 붙이는 길의 흔적 — 종료 때 부를 함수 수·살아 있는 스레드 수·가비지 수집 콜백 수. 호출 앞뒤가 같아야 한다."""
    return (atexit._ncallbacks() if hasattr(atexit, "_ncallbacks") else -1, threading.active_count(), len(gc.callbacks))


def live_exception_hits():
    """`gc` 가 아는 모든 예외 객체의 글·`args`·호출 흔적(앱 소스 프레임의 지역 변수)·`__context__`·`__cause__` 에서 조각을 찾는다 — `graph_hits` 는 예외 안을 따라가지 않아 따로 본다(S26).
    어디에 붙잡혔든(전역·함수 속성·클로저·컨테이너 안) 살아 있는 예외는 여기서 보인다."""
    hits = []
    for obj in gc.get_objects():
        if isinstance(obj, BaseException):
            hits += [f"{type(obj).__name__}: {hit}" for hit in kls.error_hits(obj, WIDE)]
    return hits


def warm_up():
    """늦게 가져오는 모듈(`net.parse`·`security.shape`)을 미리 불러 둔다 — 호출 때 새 모듈이 생겼는지의 기준선을 호출마다 같게 하려고."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "warm.json"
        path.write_bytes(json.dumps(google_file()).encode("utf-8"))
        kf.fill_from_file(lambda: path, lambda client_id, client_secret: None)


warm_up()
BASELINE = frozenset(sys.modules)


def retained(result=None, extra=()):
    """호출 바로 뒤 값(시크릿·ID 조각)이 남은 자리의 목록(비어 있어야 한다) — 돌려준 결과, 앱 모듈들·표준 모듈들(`sys.modules` 포함)·이 시험을 불러온 뒤 새로 생긴 모듈의 이름 공간·함수 속성·클래스 속성·클로저, 살아 있는 예외.
    `extra` 는 그 호출에서만 더 찾을 조각 — 임시 폴더 이름(고른 경로가 모듈에 남았는지, 시험 Q 최종 Q120 — 변이 D27)."""
    probes = [*WIDE, *extra]
    hits = [f"결과: {hit}" for hit in kls.graph_hits(result, probes)] if result is not None else []
    for name in sorted(sys.modules):
        module = sys.modules.get(name)
        if module is None or name == __name__ or not hasattr(module, "__dict__"):
            continue
        if name.startswith(APP_PREFIX) or name in STASH or name not in BASELINE:
            hits += [f"{name}: {hit}" for hit in kls.graph_hits(holders(module), probes)]
    return hits + live_exception_hits()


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
        self.assertEqual(result.text, T["keyfile_" + kind], "문장은 종류의 이름(`keyfile_<종류>`)으로 찾은 것과 같다 — 연결표 안의 두 종류를 맞바꿔도 통과하던 틈(A-fix2)")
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

    def test_whitespace_at_the_very_ends_of_either_value_is_refused_not_trimmed(self):
        """값의 맨 앞·맨 뒤 공백·줄바꿈·탭은 고쳐 주지 않고 거절한다(소스 머리말의 '알려진 한계') — 위의 '앞 공백·뒤 공백' 은 값 가운데에 들어가 끝을 못 본다."""
        rig = Rig(self)
        cases = (("아이디 앞 공백", " " + ID, SECRET), ("아이디 뒤 공백", ID + " ", SECRET), ("아이디 뒤 줄바꿈", ID + chr(10), SECRET), ("아이디 앞 탭", chr(9) + ID, SECRET),
                 ("시크릿 앞 공백", ID, " " + SECRET), ("시크릿 뒤 공백", ID, SECRET + " "), ("시크릿 뒤 줄바꿈", ID, SECRET + chr(13) + chr(10)), ("시크릿 앞 탭", ID, chr(9) + SECRET))
        for label, client_id, client_secret in cases:
            with self.subTest(label):
                self.refused(rig, google_file(client_id=client_id, client_secret=client_secret), kf.BAD_VALUE)
        result, calls = rig.run_data(google_file(client_id=ID, client_secret=SECRET))
        self.assertEqual((result.kind, calls), (kf.FILLED, [(ID, SECRET)]), "대조 — 끝에 공백이 없는 값은 받는다")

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
        results = []
        with self.assertNoLogs(level="DEBUG"), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            for target in (path, rig.write(google_file("web")), rig.write(google_file(client_id="x"))):
                results.append(rig.run(target)[0])
                self.assert_nothing_held(results[-1])                                   # 호출 바로 뒤마다 훑는다 — 마지막에 한 번만 훑으면 뒤이은 거절 호출이 앞 호출이 붙잡은 값을 덮어써 놓친다(A-fix2, 시험 Q 검증자 Q12)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        for result in results:
            with self.subTest(result.kind):
                self.assertEqual([item for item in (repr(result), str(result), repr(result.to_dict()), repr(vars(result)), result.text) if any(needle in item for needle in PROBES)], [])
                self.assertEqual(kls.graph_hits(result, PROBES), [])
        namespace = {name: value for name, value in vars(kf).items() if name != "__builtins__"}
        self.assertEqual(kls.graph_hits(namespace, PROBES), [], "모듈이 값을 어디에도 붙잡고 있지 않다")

    def assert_nothing_held(self, result):
        """한 번 부른 바로 뒤의 점검 — 돌려준 결과(글·표현·`__dict__`·그래프)와 이 모듈의 이름 공간·함수 속성·클래스 속성에 값 조각이 없다."""
        self.assertEqual([item for item in (repr(result), str(result), repr(result.to_dict()), repr(vars(result)), result.text) if any(needle in item for needle in PROBES)], [], result.kind)
        self.assertEqual(kls.graph_hits(result, PROBES), [], result.kind)
        self.assertEqual(kls.graph_hits(holders(kf), PROBES), [], f"{result.kind}: 호출 바로 뒤 모듈이 값을 붙잡고 있다")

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


class RetentionAfterEachCallTest(unittest.TestCase):
    """한 번 부른 **바로 뒤마다** 값이 어디에도 남지 않았는지 훑는다(A-fix2). 시험 Q 검증자가 보였듯 '모든 호출이 끝난 뒤 한 번만' 훑으면, 성공한 호출이 모듈 변수에 붙잡은 값을 뒤이은 거절 호출(값이 없음)이 덮어써서 놓친다 —
    그래서 성공·채움 실패·모든 거절 종류를 한 호출씩 부르고 매번 훑는다. 훑는 곳은 돌려준 결과·모듈 변수·함수 속성·클래스 속성·클로저·기본값·`sys.modules` 와 표준 모듈들·새로 생긴 모듈·살아 있는 예외·종료 콜백·스레드·가비지 콜백이다(`retained`·`side_counts`).
    값은 이 시험만의 시크릿·ID(`CSEC`·`UID`)라 함께 도는 다른 시험의 값과 겹치지 않는다. 순서를 뒤집어 한 번 더 돈다(성공이 끝에 오는 순서도 본다)."""

    def catalog(self, rig):
        """(이름, 고르기 함수, 채우기 함수) — 모든 종류(`kf.KINDS`)의 호출이 하나 이상 있다. 파일에는 이 시험만의 값이 들어 있다."""
        def ok(client_id, client_secret):
            return None

        def failing(client_id, client_secret):
            raise RuntimeError("cannot set " + client_secret + " for " + client_id)

        def broken_pick():
            raise ValueError("dialog failed near " + CSEC)

        def write(data):
            return rig.write(data)

        shaped = google_file(client_id=UID, client_secret=CSEC)
        both = google_file(client_id=UID, client_secret=CSEC)
        both["web"] = {"client_id": UID, "client_secret": CSEC}
        good = write(shaped)
        with_bom = rig.root / "with_bom.json"
        with_bom.write_bytes(kf.BOM + json.dumps(shaped).encode("utf-8"))
        web = write({"web": {"client_id": UID, "client_secret": CSEC}})
        crossed = write(both)
        no_secret = write({"installed": {"client_id": UID}})
        empty_secret = write(google_file(client_id=UID, client_secret=""))
        short_id = write(google_file(client_id="x", client_secret=CSEC))
        short_secret = write(google_file(client_id=UID, client_secret="short"))
        not_json = write(b"{" + UID.encode("utf-8") + b" " + CSEC.encode("utf-8"))
        too_big = write(b" " * (kf.MAX_BYTES + 1))
        missing = rig.root / "missing.json"
        return [
            (GROWN, lambda: good, ok),
            ("채움 성공", lambda: good, ok), ("채움 실패(값이 든 예외)", lambda: good, failing), ("BOM 붙은 성공", lambda: with_bom, ok), ("웹 앱용", lambda: web, ok), ("installed 와 web 이 함께", lambda: crossed, ok),
            ("시크릿 없음", lambda: no_secret, ok), ("시크릿 빈 글", lambda: empty_secret, ok), ("아이디가 짧음(시크릿은 파일에 있다)", lambda: short_id, ok), ("시크릿이 짧음(아이디는 파일에 있다)", lambda: short_secret, ok),
            ("JSON 아님(값이 든 채)", lambda: not_json, ok), ("너무 큼", lambda: too_big, ok), ("파일 아님", lambda: rig.root, ok), ("읽지 못함", lambda: missing, ok), ("고르지 않음(None)", lambda: None, ok),
            ("고르지 않음(빈 글)", lambda: "", ok), ("고르기 도구가 예외(값이 든 글)", broken_pick, ok), ("경로가 아닌 값", lambda: 123, ok),
        ]

    def around(self, label):
        """그 호출 하나만 감싸는 바꿔치기 — '읽는 사이 커진 파일' 은 작은 진짜 파일을 고르게 하되 읽기 함수가 값이 든 `한도 + 1` 바이트를 돌려주게 한다. `stat` 길(크기가 한도를 넘음)이 아니라
        읽은 뒤 한도를 넘었음을 알아채는 길(`TOO_BIG` 이면서 값이 든 바이트를 읽은 채)을 타게 하려는 것이다(시험 Q 최종 Q120 — 변이 D28). 호출이 끝나면 바로 되돌리고, 값이 든 바이트도 이 안에서만 쥔다."""
        if label != GROWN:
            return contextlib.nullcontext()
        grown = (UID + " " + CSEC).encode("utf-8").ljust(kf.MAX_BYTES + 1, b" ")
        return mock.patch.object(kf, "read_head", lambda path, limit: grown)

    def test_nothing_is_held_after_any_single_call_in_either_order(self):
        rig = Rig(self)
        picks = self.catalog(rig)
        path_needles = kls.needles(rig.root.name, size=8)                     # 고른 경로(임시 폴더 이름이 든 글)도 모듈에 남지 않는다 — 머리말의 '이름·경로를 어디에도 적지 않는다'
        out, err = io.StringIO(), io.StringIO()
        kinds = []
        for order in (picks, list(reversed(picks))):
            for label, pick, fill in order:
                with self.subTest(label), self.assertNoLogs(level="DEBUG"), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    before = side_counts()
                    with self.around(label):
                        result = kf.fill_from_file(pick, fill)
                    kinds.append(result.kind)
                    if label == GROWN:
                        self.assertEqual(result.kind, kf.TOO_BIG, "읽은 뒤 한도를 넘었음을 알아채는 길을 탔다")
                    self.assertEqual(retained(result, extra=path_needles), [], f"{label}: 호출 바로 뒤 값이나 고른 경로가 남아 있다")
                    self.assertEqual(side_counts(), before, f"{label}: 종료 때 부를 함수·스레드·가비지 콜백이 늘었다")
                    self.assertIsNone(sys.exc_info()[0])
                    self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        self.assertEqual(set(kinds), set(kf.KINDS), "훑은 호출이 모든 종류를 덮는다 — 새 종류가 생기면 이 목록도 넓힌다")
        self.assertEqual(len(kinds), 2 * len(picks))

    def test_the_sweep_really_sees_a_value_held_in_each_kind_of_place(self):
        """훑는 도구 자신의 점검 — 값을 일부러 이 모듈 안 여러 자리에 붙여 놓고(시험 안에서만, 끝나면 되돌린다) 도구가 각각을 찾아내는지 본다. 도구가 눈이 멀었다면 위의 '아무것도 없다' 가 아무 뜻이 없다."""
        pair = (UID, CSEC)
        self.assertTrue(hasattr(atexit, "_ncallbacks"), "종료 때 부를 함수의 수를 세는 길이 이 파이썬에는 없어 `side_counts` 의 첫 칸이 -1 로 굳는다(눈멀었다)")
        places = {
            "모듈 변수": lambda: mock.patch.object(kf, "_HELD", pair, create=True),
            "모듈 변수 속 목록": lambda: mock.patch.object(kf, "_HELD", [[pair]], create=True),
            "클래스 속성": lambda: mock.patch.object(kf.FillResult, "_held", pair, create=True),
            "함수 속성": lambda: mock.patch.object(kf.fill_from_file, "_held", pair, create=True),
            "클로저": lambda: mock.patch.object(kf, "_HELD", (lambda held: (lambda: held))(pair), create=True),
            "함수 기본값": lambda: mock.patch.object(kf.fill_from_file, "__defaults__", (pair,)),
            "다른 앱 모듈": lambda: mock.patch.object(key_rules, "_held", pair, create=True),
            "표준 모듈": lambda: mock.patch.object(os, "_held", pair, create=True),
            "환경 변수": lambda: mock.patch.dict(os.environ, {"KF_HELD": CSEC}),
            "새 모듈": lambda: mock.patch.dict(sys.modules, {"_kf_held": types.SimpleNamespace(value=pair)}),
        }
        for label, patcher in places.items():
            with self.subTest(label), patcher():
                self.assertNotEqual(retained(), [], f"{label}: 훑는 도구가 붙여 둔 값을 못 찾는다")
        self.assertEqual(retained(), [], "되돌린 뒤에는 아무것도 없다")
        rig = Rig(self)
        folder = kls.needles(rig.root.name, size=8)                           # 고른 경로(임시 폴더 이름이 든 글)를 붙여 두면 `extra` 조각으로 찾아낸다
        with mock.patch.object(kf, "_HELD_PATH", str(rig.write(google_file())), create=True):
            self.assertNotEqual(retained(extra=folder), [], "고른 경로가 모듈 변수에 남으면 찾아낸다")
            self.assertEqual(retained(), [], "경로 조각은 `extra` 로 줄 때만 찾는다(시크릿·ID 조각이 아니다)")
        self.assertEqual(retained(extra=folder), [], "되돌린 뒤에는 아무것도 없다")

    def test_no_exception_that_carries_a_value_stays_alive_anywhere(self):
        """채우는 함수·고르는 함수가 값이 든 예외를 내도 그 예외는 어디에도(전역 변수·함수 속성·살아 있는 객체) 남지 않는다 — `graph_hits` 는 예외의 `args`·호출 흔적을 따라가지 않아 따로 본다(안전 S 검증자 S26)."""
        rig = Rig(self)
        good = rig.write(google_file(client_id=UID, client_secret=CSEC))

        def failing(client_id, client_secret):
            raise RuntimeError("cannot set " + client_secret + " for " + client_id)

        def broken_pick():
            raise ValueError("dialog failed near " + CSEC)

        for label, pick, fill, kind in (("채우기가 예외", lambda: good, failing, kf.FILL_FAILED), ("고르기가 예외", broken_pick, lambda a, b: None, kf.UNREADABLE)):
            with self.subTest(label):
                result = kf.fill_from_file(pick, fill)
                self.assertEqual(result.kind, kind)
                self.assertIsNone(sys.exc_info()[0])
                gc.collect()
                self.assertEqual([name for name, value in vars(kf).items() if isinstance(value, BaseException)], [], "모듈 전역에 예외가 붙잡혀 있다")
                self.assertEqual(live_exception_hits(), [], f"{label}: 값이 든 예외가 아직 살아 있다")
        probe = RuntimeError("held " + CSEC)
        self.assertNotEqual(live_exception_hits(), [], "훑는 도구 자신의 점검 — 값이 든 예외가 살아 있으면 찾아낸다")
        del probe
        gc.collect()
        self.assertEqual(live_exception_hits(), [])


class CallerErrorStateTest(unittest.TestCase):
    """(A-fix3, 안전 S 검증자 R-6 — 오류 연쇄) 호출하는 쪽이 이미 예외를 처리하는 중일 때(`except` 블록 안) 이 부품을 불러도 그 예외와 연쇄(`__cause__`·`__context__`)·메모·호출 흔적은 그대로고, 처리 중인 예외 상태(`sys.exc_info()`)도 그대로다 —
    이 부품이 낸 예외·글·메모가 호출하는 쪽의 예외에 붙지 않는다. 성공·채움 실패(값이 든 예외)·모든 거절 종류를 한 호출씩 부른다(`RetentionAfterEachCallTest.catalog`). 호출하는 쪽의 예외 글에는 이 시험의 값(`CSEC`·`UID`)을 넣지 않는다 —
    넣으면 살아 있는 예외를 훑는 다른 시험이 이 시험이 남긴 예외를 '샌 값' 으로 읽을 수 있다."""

    @staticmethod
    def state(error):
        """예외 하나의 겉모습 — 글·원인·앞선 오류(번호로)·가림 표시·메모·호출 흔적의 깊이·지금 처리 중인 예외(번호로). 예외 객체를 쥐지 않아 순환이 생기지 않는다."""
        depth, trace = 0, error.__traceback__
        while trace is not None:
            depth, trace = depth + 1, trace.tb_next
        return (error.args, id(error.__cause__), id(error.__context__), error.__suppress_context__, tuple(getattr(error, "__notes__", ())), depth, id(sys.exc_info()[1]))

    def test_every_kind_of_call_inside_a_handled_error_leaves_that_error_and_its_chain_as_it_was(self):
        rig = Rig(self)
        kinds = set()
        for label, pick, fill in RetentionAfterEachCallTest.catalog(None, rig):          # `catalog` 는 `self` 를 쓰지 않는다 — 파일은 이 시험만의 값이 든 것들이다
            with self.subTest(label):
                try:
                    try:
                        raise ValueError("first problem of the caller")
                    except ValueError as first:
                        raise RuntimeError("second problem of the caller") from first
                except RuntimeError as caller:
                    before = self.state(caller)
                    self.assertEqual(before[-1], id(caller), "호출 앞: 처리 중인 예외는 호출하는 쪽의 것이다")
                    with RetentionAfterEachCallTest.around(None, label):
                        kinds.add(kf.fill_from_file(pick, fill).kind)
                    self.assertEqual(self.state(caller), before, f"{label}: 호출하는 쪽의 예외·연쇄·처리 중인 예외 상태가 바뀌었다")
        self.assertEqual(kinds, set(kf.KINDS), "모든 종류의 호출을 처리 중인 예외 안에서 불렀다")
        gc.collect()
        self.assertEqual(live_exception_hits(), [], "이 시험이 값이 든 예외를 남기지 않았다")

    def test_the_state_reader_sees_every_kind_of_change_to_a_handled_error(self):
        """읽는 도구 자신의 점검 — 글·원인·앞선 오류·가림 표시·메모·호출 흔적을 바꾸면 겉모습이 달라진다."""
        def fresh():
            try:
                raise ValueError("a")
            except ValueError as error:
                return error

        base = self.state(fresh())
        changes = {"글": lambda error: setattr(error, "args", ("b",)), "원인": lambda error: setattr(error, "__cause__", KeyError("k")), "앞선 오류": lambda error: setattr(error, "__context__", KeyError("k")),
                   "가림 표시": lambda error: setattr(error, "__suppress_context__", True), "메모": lambda error: setattr(error, "__notes__", ["n"]), "호출 흔적": lambda error: setattr(error, "__traceback__", None)}
        for label, change in changes.items():
            with self.subTest(label):
                error = fresh()
                change(error)
                self.assertNotEqual(self.state(error), base)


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
        banned = {"print", "open", "eval", "exec", "reveal", "take", "write", "write_text", "write_bytes", "unlink", "remove", "rename", "replace", "rmdir", "mkdir", "touch", "chmod", "copy", "copyfile", "move", "rmtree", "__import__", "import_module"}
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

    PACKAGE = ["chanceblog_desktop", "ui", "core"]                       # 이 세 파일이 속한 꾸러미 — 상대 가져오기를 절대 이름으로 푸는 기준
    ALLOWED_IMPORTS = {                                                   # 파일마다 가져올 수 있는 것 전부(함수 안 포함) — (절대 모듈 이름, 가져온 이름 또는 None). 접속 틀·서비스·화면 층은 하나도 없다
        "key_file.py": {("__future__", "annotations"), ("os", None), ("stat", None), ("dataclasses", "dataclass"), ("chanceblog_desktop.ui.core", "key_rules"), ("chanceblog_desktop.ui.core.imagerules", "read_head"),
                        ("chanceblog_desktop.ui.core.key_file_text", "KEY_FILE_T"), ("chanceblog_desktop.security", "shape"), ("chanceblog_desktop.net.parse", "ParseError"), ("chanceblog_desktop.net.parse", "read_json")},
        "key_file_text.py": {("__future__", "annotations")},
        "site_address.py": {("__future__", "annotations"), ("re", None)},
    }

    @classmethod
    def resolve(cls, tree):
        """소스 전체(함수·클래스 안 포함)의 가져오기를 (절대 모듈 이름, 가져온 이름 또는 None) 쌍들로 푼다 — 상대 가져오기도 모듈 이름이 보인다(맨 위 가져오기 시험이 놓친 틈)."""
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found |= {(alias.name, None) for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                base = cls.PACKAGE[:len(cls.PACKAGE) - node.level + 1] if node.level else []
                module = ".".join(base + ([node.module] if node.module else []))
                found |= {(module, alias.name) for alias in node.names}
        return found

    def test_the_pure_files_import_only_the_listed_pure_helpers_at_any_depth(self):
        """(A-fix2, 시험 Q 검증자 Q14c) 순수 부품이 접속 틀을 맨 위가 아니라 함수 안에서 늦게 가져와도 앞의 시험은 몰랐다(상대 가져오기는 모듈 이름을 안 봤다) — 어디서 가져오든 허용 목록 밖이면 거절한다."""
        for name, allowed in self.ALLOWED_IMPORTS.items():
            with self.subTest(name):
                self.assertEqual(self.resolve(self.tree(name)) - allowed, set(), f"{name}: 허용 목록에 없는 가져오기 — 접속 틀·서비스·화면 층은 맨 위에서도 함수 안에서도 가져오지 않는다")
                self.assertEqual(allowed - self.resolve(self.tree(name)), set(), f"{name}: 목록에는 있는데 소스에 없는 가져오기 — 목록을 고친다")

    def test_the_import_reader_sees_a_late_relative_import_and_a_plain_one(self):
        """읽는 도구 자신의 점검 — 함수 안의 상대 가져오기(`...net`)·일반 가져오기·두 단계 상대 가져오기를 모두 이름으로 푼다."""
        tree = ast.parse("def late():\n    from ...net import client as c\n    import socket\n    from . import key_rules\n    from ..qt import app\n")
        self.assertEqual(self.resolve(tree), {("chanceblog_desktop.net", "client"), ("socket", None), ("chanceblog_desktop.ui.core", "key_rules"), ("chanceblog_desktop.ui.qt", "app")})

    ERROR_NAMES = frozenset({"__cause__", "__context__", "__traceback__", "__notes__", "__suppress_context__", "add_note", "with_traceback", "exc_info", "exception", "format_exc", "format_exception", "print_exc", "extract_tb"})
    PLAIN_NODES = (ast.Return, ast.Assign, ast.Tuple, ast.Name, ast.Constant, ast.Load, ast.Store)

    @classmethod
    def error_uses(cls, tree):
        """소스가 예외를 스스로 만들거나(`raise` — `from` 으로 잇는 것 포함) 잡은 예외를 이름으로 쥐거나(`except … as`) 연쇄·흔적·메모를 건드리거나(`__cause__`·`__context__`·`__traceback__`·`add_note`·`exc_info` …)
        `except` 안에서 '이름·글자·묶음을 돌려주거나 대입하는 것' 말고 다른 일(호출·속성·기록)을 하는 곳의 목록 — 비어 있어야 한다."""
        found = []
        for node in ast.walk(tree):
            line = getattr(node, "lineno", 0)
            if isinstance(node, ast.Raise):
                found.append(f"{line}: raise")
            elif isinstance(node, ast.ExceptHandler):
                if node.name is not None:
                    found.append(f"{line}: except … as {node.name}")
                found += [f"{getattr(inner, 'lineno', line)}: except 안의 {type(inner).__name__}" for statement in node.body for inner in ast.walk(statement) if not isinstance(inner, cls.PLAIN_NODES)]
            elif isinstance(node, (ast.Name, ast.Attribute)) and (node.id if isinstance(node, ast.Name) else node.attr) in cls.ERROR_NAMES:
                found.append(f"{line}: {ast.unparse(node)}")
        return found

    def test_the_pure_files_never_raise_chain_bind_or_touch_an_error_and_every_handler_only_returns_a_plain_kind(self):
        """(A-fix3, 안전 S 검증자 R-6 — 오류 연쇄) 이 부품들은 자기 예외를 만들지 않고(`raise` 없음) 잡은 예외를 이름으로 쥐지 않고(`except … as` 없음) 연쇄·흔적·메모를 건드리지 않으며, `except` 안에서는 정해진 종류 하나만 돌려주거나 표시 하나만 세운다 —
        그래서 예외의 `__cause__`·`__context__` 에 값이 실릴 길이 소스에 없다(키 파일의 값은 파일 바이트에서 오고, 그 바이트가 든 해석 오류는 `except` 에서 이름 없이 버려진다)."""
        for name in ("key_file.py", "key_file_text.py", "site_address.py"):
            with self.subTest(name):
                self.assertEqual(self.error_uses(self.tree(name)), [])
        handlers = [(ast.unparse(node.type).strip("()"), [(type(statement).__name__, sorted({inner.id for inner in ast.walk(statement) if isinstance(inner, ast.Name)})) for statement in node.body])
                    for node in ast.walk(self.tree("key_file.py")) if isinstance(node, ast.ExceptHandler)]
        expected = [("Exception", [("Return", ["UNREADABLE"])]), ("OSError, ValueError", [("Return", ["UNREADABLE"])]), ("OSError, ValueError", [("Return", ["UNREADABLE"])]), ("ParseError", [("Return", ["NOT_JSON"])]), ("Exception", [("Assign", ["failed"])])]
        self.assertEqual(sorted(handlers), sorted(expected), "`except` 는 다섯 곳뿐이고 각각 정해진 종류를 돌려주거나 표시만 세운다 — 새 `except` 가 생기면 이 목록과 위 규칙을 함께 본다")

    def test_the_error_reader_sees_a_raise_a_chain_a_bound_name_a_busy_handler_and_a_note(self):
        """읽는 도구 자신의 점검 — `raise`·`raise … from`·이름을 붙인 `except`·`except` 안의 호출·연쇄 이름·메모 달기를 모두 찾아낸다(눈이 멀었다면 위의 '없다' 는 뜻이 없다). 정해진 모양의 `except` 는 통과시킨다."""
        hits = {"raise": "def f():\n    raise ValueError('x')\n", "raise from": "def f(a):\n    raise ValueError('x') from a\n",
                "bound name": "def f():\n    try:\n        g()\n    except ValueError as error:\n        return 1, None\n", "busy handler": "def f():\n    try:\n        g()\n    except ValueError:\n        keep.append(1)\n",
                "chain name": "def f(error):\n    error.__cause__ = None\n", "context name": "def f(error):\n    return error.__context__\n", "note": "def f(error):\n    error.add_note('x')\n", "exc_info": "def f():\n    return sys.exc_info()\n"}
        for label, source in hits.items():
            with self.subTest(label):
                self.assertNotEqual(self.error_uses(ast.parse(source)), [])
        clean = "def f():\n    try:\n        g()\n    except (OSError, ValueError):\n        return UNREADABLE, None\n    except Exception:\n        failed = True\n"
        self.assertEqual(self.error_uses(ast.parse(clean)), [])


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
        # 키 등록 창은 두 단계다 — '파일로 채우기' 단추와 이 두 안내가 사는 첫 화면에는 '취소'·'다음' 뿐이고 '저장' 은 확인 화면(`step == "confirm"`)에 있다. 그래서 안내는 '다음' 을 먼저 말하고 단추 이름은 진짜 단추 글과 같아야 한다
        following = text.T["keys_reg_next"]
        self.assertEqual(following, "다음")
        tail = f"저장은 ‘{following}’ 을 눌러 확인 화면에서 ‘{save}’ 을 눌러야 해요."
        self.assertTrue(T["keyfile_hint"].endswith(tail), "첫 화면 안내가 '다음' → 확인 화면의 '저장' 을 말한다")
        self.assertTrue(T["keyfile_filled"].endswith(tail), "채운 뒤 안내도 같다")
        self.assertTrue(T["keyfile_filled"].startswith("클라이언트 ID와 클라이언트 시크릿 칸을 채웠어요. "), "문서가 글자로 옮겨 적는 앞 문장은 그대로다")
        self.assertTrue(T["keyfile_hint"].startswith("구글 클라우드에서 내려받은 JSON 파일을 고르면 클라이언트 ID와 클라이언트 시크릿 칸을 대신 채워 드려요. "))
        from chanceblog_desktop.ui.core import keys_view
        spec = services.FieldInfo("client_id", "클라이언트 ID", 20, False), services.FieldInfo("client_secret", "클라이언트 시크릿", 8)
        draft = keys_view.RegisterDraft(services.PurposeInfo("blogger", "Blogger", True, True, 2, "never", False, "not_connected", (), None, False, (services.ProviderInfo("", "Google", 2, False),), spec, False, "", ("영문", "한글")))
        buttons = draft.vm()["buttons"]
        self.assertEqual((draft.step, buttons["next"], buttons["save"]["text"], buttons["cancel"], draft.can_save()), ("input", following, save, text.T["keys_reg_cancel"], False), "첫 화면에서는 저장할 수 없고 단추 글이 안내가 부르는 이름과 같다")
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

    def test_every_kind_is_told_with_the_sentence_that_carries_its_own_name(self):
        """종류 → 문장 연결이 서로 바뀌지 않는다(A-fix2, 시험 Q 검증자 Q13). 연결표(`kf.TEXT_KEY`)로 문장을 찾던 기존 단언은 소스의 표로 찾으니 표 안의 두 종류를 맞바꿔 놓아도 통과했다(표가 틀려도 맞는 순환).
        여기서는 이름 규칙(`keyfile_<종류>`)으로 따로 찾고, 문장이 종류마다 다르며, 모든 종류를 진짜 호출로 한 번씩 불러 결과 문장이 그 종류의 문장인지 센다."""
        named = {kind: "keyfile_" + kind for kind in kf.KINDS if kind != kf.CANCELLED}
        self.assertEqual(kf.TEXT_KEY, named, "연결표는 종류 이름 그대로의 문구 열쇠다(고르지 않고 닫은 것만 문장이 없다)")
        sentences = [T[key] for key in named.values()]
        self.assertEqual(len(set(sentences)), len(sentences), "종류마다 다른 문장이다")
        rig = Rig(self)

        def failing(client_id, client_secret):
            raise RuntimeError("cannot set")

        calls = {
            kf.FILLED: lambda: kf.fill_from_file(lambda: rig.write(google_file()), lambda client_id, client_secret: None),
            kf.FILL_FAILED: lambda: kf.fill_from_file(lambda: rig.write(google_file()), failing),
            kf.CANCELLED: lambda: kf.fill_from_file(lambda: None, lambda client_id, client_secret: None),
            kf.TOO_BIG: lambda: rig.run(rig.write(b" " * (kf.MAX_BYTES + 1)))[0],
            kf.NOT_FILE: lambda: rig.run(rig.root)[0],
            kf.UNREADABLE: lambda: rig.run(rig.root / "missing.json")[0],
            kf.NOT_JSON: lambda: rig.run_data(b"{not json")[0],
            kf.WEB_APP: lambda: rig.run_data(google_file("web"))[0],
            kf.WRONG_SHAPE: lambda: rig.run_data({})[0],
            kf.NO_SECRET: lambda: rig.run_data(without(google_file(), "client_secret"))[0],
            kf.BAD_VALUE: lambda: rig.run_data(google_file(client_id="x"))[0],
        }
        self.assertEqual(set(calls), set(kf.KINDS), "모든 종류를 진짜 호출로 본다 — 새 종류가 생기면 이 표도 넓힌다")
        for kind, call in calls.items():
            with self.subTest(kind):
                result = call()
                self.assertEqual((result.kind, result.text), (kind, "" if kind == kf.CANCELLED else T["keyfile_" + kind]))

    def test_the_dialog_filter_text_is_a_plain_json_filter_and_the_text_module_is_not_yet_merged_into_the_screen_table(self):
        self.assertEqual(T["keyfile_dialog_filter"], "JSON 파일 (*.json)")
        self.assertEqual({key: text.T.get(key) for key in T}, dict(T), "B 단계에서 합쳤다 — 키 파일 문구가 화면 문구 표에 키마다 값까지 그대로 들어 있다(반쯤 합쳐진 상태가 없다; 시험 이름은 시험 id 를 지키려고 그대로 둔다 — 'not yet merged' 는 A 단계 때 말이다)")


class DocsFactTest(unittest.TestCase):
    """설계 문서(`docs/UI_INPUTS.md`)가 말하는 숫자가 소스의 상수와 같다(A-fix2, 시험 Q 검증자의 문서 숫자 변이 Q80·Q83) — 상수만 바꾸고 문서를 두거나 문서만 바꾸는 일을 막는다."""

    def doc(self):
        return (ROOT / "docs" / "UI_INPUTS.md").read_text(encoding="utf-8")

    def test_the_size_limit_the_design_doc_gives_is_the_size_limit_in_the_source(self):
        found = re.findall(r"(\d+)KB\(([0-9,]+)바이트\)를 넘으면 열지도 않고 거절한다", self.doc())
        self.assertEqual(found, [(str(kf.MAX_BYTES // 1024), f"{kf.MAX_BYTES:,}")], "설계 문서의 크기 한도는 하나뿐이고 소스의 상수와 같다")

    def test_the_length_rules_the_design_doc_gives_are_the_length_rules_in_the_source(self):
        found = re.findall(r"클라이언트 ID (\d+)\D(\d+)자, 시크릿은 서비스의 최소 길이부터 (\d+)자까지", self.doc())
        self.assertEqual(found, [(str(kf.CLIENT_ID_MIN), str(kf.CLIENT_ID_MAX), str(kf.SECRET_MAX))], "설계 문서의 길이 규칙은 하나뿐이고 소스의 상수와 같다")


if __name__ == "__main__":
    unittest.main()
