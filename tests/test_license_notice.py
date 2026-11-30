"""앱 자체의 라이선스(MIT, 결정 D-13)와 묶음 제3자 고지 시험 — 저장소 맨 위 `LICENSE`·README 의 라이선스 절·묶음 고지문(`build_package.notices_text`)·묶음에 `LICENSE.txt` 를 싣는 길·정보 파일의 한계 줄이
**사실과 어긋나지 않는지** 본다. 네트워크·PyInstaller·PySide6 없이 돈다(CI 모양).

지키는 것:
  1) `LICENSE` — 표준 MIT 전문 그대로(한 글자도 다르지 않다)·저작권자 표기 `Copyright (c) 2026 ChanceBlog`·ASCII·LF 만·끝 줄바꿈 하나, `.gitattributes` 가 `LICENSE -text` 로 묶음 복사본의 바이트를 지킨다.
  2) README 의 라이선스 절 — MIT·`LICENSE` 링크·Qt 등 제3자에는 적용되지 않음·저장소 안 제3자 자료(`ocr_addon/data/ppocrv5_korean_dict.txt`)가 MIT 의 대상이 아님.
  3) 고지문 — 정확한 Qt 판(PySide6 배포본의 판)·받는 곳(`download.qt.io` 의 소스 압축 파일 이름 넷)·'이슈로 요청하면 3년' 서면 제안·Qt 저작권 표시·libjpeg-turbo(Independent JPEG Group)·FreeType(FreeType Team) 문장·
     expat·zlib·libmpdec 줄·앱 자체 MIT 줄과 '제3자 구성 요소에는 적용되지 않고' 끝 줄. 판 번호는 잠금 파일의 값에서 만든다(소스에 6.12.0 을 박지 않았다).
  4) 옛 '라이선스 미정 — 다시 배포하지 마세요' 줄이 고지문·정보 파일·문서·코드에 **되돌아오면 빨개진다**(찾는 함수 자체도 넣어 본 글로 확인한다).
  5) 빌드가 `LICENSE` 를 묶음 `LICENSES/LICENSE.txt` 로 바이트 그대로(줄바꿈 변환 없이) 복사하고 저장소에 없으면 거절한다.

병합 때 빨개질 수 있는 곳 — 정당한 변경이면 시험을 약하게 하지 말고 짝을 함께 고친다:
  · 고지문 문구를 바꾼 갈래 → test_packaging_build 의 같은 낱말 단언과 PACKAGE.md 8절.
  · Qt·PySide6 판을 올린 갈래(잠금 파일) → 이 시험은 판을 잠금 파일에서 읽으므로 그대로 돌지만, Qt 소스 압축 파일 위치(`download.qt.io` 의 폴더 모양)가 바뀌었는지 사람이 한 번 본다.
  · 라이선스를 바꾼 갈래 → `LICENSE`·`LICENSE.txt`·고지문·정보 파일 끝 줄·README 절·결정 D-13 을 한 묶음으로(이 시험의 MIT_LINES 도 같이).
"""
import re
import unittest
from pathlib import Path
from unittest import mock

import packaging_support as ps

bp = ps.build_package
mm = ps.make_manifest
pc = ps.pkgcommon
ge = ps.gui_entry
ROOT = ps.ROOT
TILDE = chr(0x7E)
URL = re.compile(r"(?i)https?://|www[.]")
DOUBLE_OPEN, DOUBLE_CLOSE = "{" * 2, "}" * 2

# 표준 MIT 라이선스 전문(저작권 줄만 이 저장소의 것) — 줄 단위로 적어 둔다(`LICENSE` 가 한 글자라도 다르면 빨개진다)
MIT_LINES = (
    "MIT License",
    "",
    "Copyright (c) 2026 ChanceBlog",
    "",
    "Permission is hereby granted, free of charge, to any person obtaining a copy",
    'of this software and associated documentation files (the "Software"), to deal',
    "in the Software without restriction, including without limitation the rights",
    "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell",
    "copies of the Software, and to permit persons to whom the Software is",
    "furnished to do so, subject to the following conditions:",
    "",
    "The above copyright notice and this permission notice shall be included in all",
    "copies or substantial portions of the Software.",
    "",
    'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR',
    "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,",
    "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE",
    "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER",
    "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,",
    "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE",
    "SOFTWARE.",
)
MIT_TEXT = "\n".join(MIT_LINES) + "\n"

# 옛 '라이선스 미정' 문장의 조각 — 고지문·정보 파일·문서·코드 어디에도 되돌아오면 안 된다(결정 기록 DECISIONS·점검표처럼 옛 문장을 기록으로 인용하는 문서는 훑지 않는다)
STALE_PIECES = (
    "라이선스가 정해지기 전에는",
    "다시 배포하지 마세요",
    "다시 배포하지 말라고",
    "앱 자체의 라이선스는 아직 정해지지 않았",
    "앱 자체의 라이선스가 미정",
    "라이선스가 미정(D-13)",
    "라이선스 결정(D-13)을 기다",
    "D-13(라이선스 결정)을 기다",
    "D-13(라이선스 결정) 뒤",
    "시작할 때는 파일 해시를 보지 않",                    # 독립 검증 N1: 앱은 시작할 때 vendor 폴더의 파일 해시를 본다(`vendor_pin.start_problem`) — 옛 일반화가 되돌아오면 안 된다
)
SCANNED = ("README.md", "CHANGELOG.md", "docs/PACKAGE.md", "docs/RELEASE.md", "docs/SECURITY.md", "docs/ARCHITECTURE.md",
           "packaging/build_package.py", "packaging/make_manifest.py", "packaging/pkgcommon.py", "packaging/gui_entry.py")

DEPS = [{"name": "PySide6_Essentials", "version": "6.12.0", "role": "runtime", "license": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"},
        {"name": "shiboken6", "version": "6.12.0", "role": "runtime", "license": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"},
        {"name": "pyinstaller", "version": "6.22.3", "role": "build", "license": "GPL"}]
SENTENCE_IJG = "This software is based in part on the work of the Independent JPEG Group."
SENTENCE_FREETYPE = "This software is based in part of the work of the FreeType Team."          # 원문(FTL)의 표현 그대로 — 'part of the work' 이다


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def stale_pieces_in(text):
    """글 속에 들어 있는 옛 '미정' 조각들(없으면 빈 목록)."""
    return [piece for piece in STALE_PIECES if piece in text]


def section(text, heading):
    """`heading`(예: `## 라이선스`)으로 시작하는 절의 본문 — 다음 `## ` 절 앞까지. 절이 없으면 시험이 실패한다."""
    start = text.index("\n" + heading + "\n") + 1
    rest = text[start:]
    end = rest.find("\n## ", len(heading))
    return rest if end == -1 else rest[:end]


def notices(version="1.0.0", qt="6.12.0"):
    deps = [dict(item, version=qt) if item["role"] == "runtime" else item for item in DEPS]
    return bp.notices_text(version, deps, ps.FAKE_COMMIT)


class LicenseFileTest(unittest.TestCase):
    def test_the_file_is_the_standard_mit_text_with_nothing_else(self):
        data = (ROOT / "LICENSE").read_bytes()
        self.assertEqual(data.decode("ascii"), MIT_TEXT)

    def test_the_copyright_holder_is_chanceblog_and_the_year_is_2026(self):
        lines = (ROOT / "LICENSE").read_bytes().decode("ascii").split("\n")
        self.assertEqual(lines[0], "MIT License")
        self.assertEqual(lines[2], "Copyright (c) 2026 ChanceBlog")
        self.assertEqual([line for line in lines if line.startswith("Copyright")], ["Copyright (c) 2026 ChanceBlog"])

    def test_the_file_is_ascii_with_lf_only_and_one_final_newline(self):
        data = (ROOT / "LICENSE").read_bytes()
        data.decode("ascii")
        self.assertNotIn(b"\r", data)
        self.assertTrue(data.endswith(b"\n") and not data.endswith(b"\n\n"))

    def test_gitattributes_keeps_the_bytes_unconverted_for_the_copy_in_the_bundle(self):
        lines = [line.strip() for line in read(".gitattributes").splitlines()]
        self.assertIn("LICENSE -text", lines)
        self.assertIn("packaging/LICENSES/** -text", lines)                                  # 옛 규칙은 그대로

    def test_the_licenses_file_list_ends_with_the_app_license_and_the_selftest_reads_it(self):
        self.assertEqual(pc.LICENSE_FILES[-1], "LICENSE.txt")
        self.assertEqual(len(set(pc.LICENSE_FILES)), len(pc.LICENSE_FILES))
        self.assertEqual(pc.forbidden_name("LICENSES/LICENSE.txt"), "")                       # 묶음에 둘 수 없는 이름이 아니다


class ReadmeTest(unittest.TestCase):
    def test_the_readme_license_section_names_mit_the_file_the_third_parties_and_the_exception(self):
        text = section(read("README.md"), "## 라이선스")
        for needle in ("MIT 라이선스", "[`LICENSE`](LICENSE)", "Qt(PySide6)", "LGPL-3.0", "제3자 구성 요소에는 적용되지 않습니다", "`LICENSES` 폴더", "THIRD_PARTY_NOTICES.md",
                       "ocr_addon/data/ppocrv5_korean_dict.txt", "위 MIT 라이선스의 대상이 아니며", "ppocrv5_korean_dict.provenance.json", "법률 자문이 아니라"):
            self.assertIn(needle, text, needle)
        self.assertNotIn(TILDE, text)
        self.assertIsNone(URL.search(text))
        self.assertNotIn(DOUBLE_OPEN, text)
        self.assertNotIn(DOUBLE_CLOSE, text)

    def test_the_readme_exception_file_and_its_provenance_record_exist(self):
        self.assertTrue((ROOT / "ocr_addon" / "data" / "ppocrv5_korean_dict.txt").is_file())
        self.assertTrue((ROOT / "ocr_addon" / "data" / "ppocrv5_korean_dict.provenance.json").is_file())


class NoticesTest(unittest.TestCase):
    def test_the_exact_qt_version_and_the_official_download_place_with_the_four_source_file_names_are_given(self):
        text = notices()
        for needle in ("이 묶음의 Qt 는 6.12.0 판", "`download.qt.io`", "`archive/qt/6.12/6.12.0/submodules`", "`qtbase-everywhere-src-6.12.0.tar.xz`", "`qtsvg-everywhere-src-6.12.0.tar.xz`",
                       "`qtimageformats-everywhere-src-6.12.0.tar.xz`", "`official_releases/QtForPython/pyside6/PySide6-6.12.0-src`", "`pyside-setup-everywhere-src-6.12.0.tar.xz`",
                       "`code.qt.io`", "`pyside.org`", "PySide6_Essentials 6.12.0 배포 파일 그대로"):
            self.assertIn(needle, text, needle)

    def test_the_version_in_the_source_lines_follows_the_lock_value_and_is_not_written_into_the_code(self):
        text = notices(qt="6.13.1")
        for needle in ("이 묶음의 Qt 는 6.13.1 판", "`archive/qt/6.13/6.13.1/submodules`", "`qtbase-everywhere-src-6.13.1.tar.xz`", "`qtsvg-everywhere-src-6.13.1.tar.xz`",
                       "`qtimageformats-everywhere-src-6.13.1.tar.xz`", "`official_releases/QtForPython/pyside6/PySide6-6.13.1-src`", "`pyside-setup-everywhere-src-6.13.1.tar.xz`"):
            self.assertIn(needle, text, needle)
        self.assertNotIn("6.12.0", text)
        self.assertNotIn("6.12", text)

    def test_the_locked_pyside6_version_is_three_plain_numbers_and_the_source_names_are_built_from_it(self):
        """잠금 파일의 PySide6 판(고지문이 Qt 판으로 쓰는 값)이 세 자리 숫자이고 shiboken6 와 같다 — 이 모양이 바뀌면(네 자리 재배포 판 등) 사람이 Qt 판·소스 압축 파일 이름을 다시 확인해야 한다."""
        lock = (ROOT / "packaging" / "requirements-package.txt").read_text(encoding="utf-8")
        pyside = re.search(r"(?m)^PySide6_Essentials==(\S+)$", lock).group(1)
        shiboken = re.search(r"(?m)^shiboken6==(\S+)$", lock).group(1)
        self.assertRegex(pyside, r"^[0-9]+\.[0-9]+\.[0-9]+$")
        self.assertEqual(pyside, shiboken)
        text = notices(qt=pyside)
        minor = ".".join(pyside.split(".")[:2])
        for needle in (f"이 묶음의 Qt 는 {pyside} 판", f"`archive/qt/{minor}/{pyside}/submodules`", f"`pyside-setup-everywhere-src-{pyside}.tar.xz`", f"`qtbase-everywhere-src-{pyside}.tar.xz`"):
            self.assertIn(needle, text, needle)

    def test_a_pyside6_version_that_is_not_x_y_z_is_refused_instead_of_inventing_a_source_place(self):
        """독립 검증 R1 — 판은 **앞자리 0 없는 숫자 셋**(`X.Y.Z`)만 받는다. 두 자리(`6.12`)는 `archive/qt/6.12/6.12/submodules`·`qtbase-everywhere-src-6.12.tar.xz` 같은 없는 이름을 지어냈다."""
        bad_values = ("?", "", "6", "6.12", "6.0", "6.12.0.2", "6.12.0.1", "6.12.0a1", "6.12.0rc1", "6.12.0-rc1", "v6.12.0", "x.y.z", "6.12.", ".6.12.0", "6..12.0",
                      "06.12.0", "6.012.0", "6.12.00", "00.0.0", " 6.12.0", "6.12.0 ", "6.12.0\n", "٦.١٢.٠", "6.12.0​", None, 6.12)
        for bad in bad_values:
            deps = [dict(item, version=bad) if item["role"] == "runtime" else item for item in DEPS]
            with self.subTest(version=bad):
                with self.assertRaises(mm.BuildRefused) as caught:
                    bp.notices_text("1.0.0", deps, ps.FAKE_COMMIT)
                self.assertIn("X.Y.Z", str(caught.exception))
                self.assertIn("앞자리 0 없는 숫자 셋", str(caught.exception))
        with self.assertRaises(mm.BuildRefused):                                                    # PySide6 가 목록에 없으면 판을 모르는 것이다
            bp.notices_text("1.0.0", [item for item in DEPS if item["role"] == "build"], ps.FAKE_COMMIT)
        for good in ("6.12.0", "6.12.1", "6.13.0", "6.0.0", "10.2.30"):
            with self.subTest(version=good):
                text = notices(qt=good)
                self.assertIn(f"이 묶음의 Qt 는 {good} 판", text)
                self.assertIn(f"`qtbase-everywhere-src-{good}.tar.xz`", text)

    def test_the_shape_rule_is_one_pattern_and_the_docs_and_the_decision_row_say_the_same_thing(self):
        """오류 문구·PACKAGE.md·결정 D-13 행이 코드가 하는 일(`QT_VERSION_SHAPE`)과 같은 말을 한다 — 코드가 느슨해지거나 문서가 앞서 가면 빨개진다."""
        self.assertEqual(bp.QT_VERSION_SHAPE.pattern, r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
        self.assertTrue(bp.QT_VERSION_SHAPE.flags & re.ASCII)
        package = read("docs/PACKAGE.md")
        self.assertIn("`X.Y.Z`(앞자리 0 없는 숫자 셋)", package)
        row = next(line for line in read("docs/DECISIONS.md").splitlines() if line.startswith("| D-13 |"))
        self.assertIn("`X.Y.Z`(앞자리 0 없는 숫자 셋)", row)

    def test_the_swap_line_says_what_the_app_hashes_at_start_and_what_it_does_not(self):
        """독립 검증 N1 — 앱은 시작할 때 `vendor_pin.start_problem()` 으로 vendor 폴더의 파일 해시를 본다. 고지문의 '바꿔 끼우기' 줄은 그 범위를 정확히 말해야 하고(옛 줄은 '시작할 때는 파일 해시를 보지 않습니다' 라고 일반화해 틀렸다)
        `_internal` 안의 Qt·PySide6 파일을 바꿔 넣어도 앱이 시작한다는 취지는 그대로 선다."""
        line = next(item for item in notices().splitlines() if item.startswith("- 바꿔 끼우기:"))
        self.assertIn("시작할 때 파일 해시를 확인하는 것은 `vendor` 폴더의 검사 규칙 파일뿐이고 `_internal` 안의 Qt·PySide6 파일은 확인하지 않습니다", line)
        self.assertIn("`--selftest` 의 파일 해시 항목은 '다름' 으로 나오지만 앱은 그대로 시작합니다", line)
        self.assertIn("같은 판 또는 호환되는 판의 Qt·PySide6 파일로 `_internal` 안의 해당 파일을 바꿔 넣을 수 있습니다", line)
        for old in ("시작할 때는 파일 해시를 보지 않", "해시를 보지 않습니다"):
            self.assertNotIn(old, line, old)
            self.assertNotIn(old, notices(), old)

    def test_the_start_up_check_the_swap_line_names_is_in_the_code_and_hashes_only_files_inside_the_vendor_folder(self):
        """같은 줄이 말하는 사실을 코드로 확인한다 — ① 화면을 여는 길(`ui/launcher.py` 의 `main`)이 `vendor_pin.start_problem()` 을 부른다 ② 그 시작 확인이 해시를 계산하는 파일은 vendor 폴더 안뿐이다
        (진짜 vendor 로 불러 해시 함수가 받은 경로를 모은다). 시작 때 Qt·PySide6 파일의 해시를 보는 장치가 생기면 이 시험과 고지문의 줄이 같이 고쳐져야 한다."""
        launcher = read("src/chanceblog_desktop/ui/launcher.py")
        self.assertIn("vendor_pin.start_problem()", launcher)
        from chanceblog_desktop import vendor_pin
        vendor = (ROOT / "vendor").resolve()
        seen = []
        real = vendor_pin.sha256_file

        def spy(path, *args, **kwargs):
            seen.append(Path(path).resolve())
            return real(path, *args, **kwargs)

        with mock.patch.object(vendor_pin, "sha256_file", spy):
            self.assertIsNone(vendor_pin.start_problem(vendor=vendor, frozen=False))               # 소스 실행 모양 — 낯선 파일 훑기(설치본만)는 이 PC 의 캐시 폴더에 흔들리지 않게 뺀다
        self.assertTrue(seen, "시작 확인이 아무 파일도 해시하지 않았다")
        for path in seen:
            self.assertIn(vendor, path.parents, f"vendor 폴더 밖의 파일을 해시했다: {path}")

    def test_the_written_offer_says_how_to_ask_for_how_long_and_at_what_cost(self):
        line = next(item for item in notices().splitlines() if item.startswith("- 서면 제안:"))
        for needle in ("누구든", f"({mm.REPOSITORY})", "이슈로 요청", "3년", "소스를 보내 드리겠습니다", "실비 외에는 받지 않습니다", "받을 수 있는 동안"):
            self.assertIn(needle, line, needle)

    def test_the_two_sentences_the_inner_licenses_require_in_the_documentation_are_there_word_for_word(self):
        text = notices()
        self.assertIn(SENTENCE_IJG, text)
        self.assertIn(SENTENCE_FREETYPE, text)
        part = text.split("## Qt 안에 들어 있는 제3자 부품")[1].split("## 알려진 한계")[0]
        for needle in (SENTENCE_IJG, SENTENCE_FREETYPE, "libjpeg-turbo", "FreeType", "libwebp", "libtiff", "보장하지 않습니다"):
            self.assertIn(needle, part, needle)
        for needle in ("`qt_attribution.json`", "`qtbase` 소스 압축 파일의 `src/3rdparty` 폴더", "`qtimageformats` 소스 압축 파일의 `src/3rdparty` 폴더"):      # 부품별 고지의 위치 — Qt 6.12.0 소스 압축 파일의 이름 목록으로 확인했다(qtbase 78개·qtimageformats 2개의 qt_attribution.json)
            self.assertIn(needle, part, needle)

    def test_the_qt_row_carries_the_version_and_the_qt_copyright_notice(self):
        row = next(item for item in notices().splitlines() if item.startswith("| Qt 6 라이브러리"))
        self.assertIn("6.12.0(PySide6 배포본과 같은 빌드)", row)
        self.assertIn("LGPL-3.0 — Copyright (C) The Qt Company Ltd. and other contributors", row)

    def test_python_bundled_expat_zlib_and_libmpdec_have_a_row_in_the_table(self):
        text = notices()
        row = next(item for item in text.splitlines() if item.startswith("| expat · zlib · libmpdec"))
        self.assertEqual(row.count("|"), 5, "표의 칸은 넷이다")
        self.assertIn("pyexpat", row)
        self.assertIn("decimal", row)
        self.assertIn("다섯 줄(OpenSSL·libffi 등·expat 등·VC++ 런타임·Mesa)", text)           # 한계 줄이 세는 표의 줄 수와 맞다

    def test_the_first_table_row_is_the_app_itself_under_mit_and_the_vendor_row_follows_it(self):
        rows = [item for item in notices().splitlines() if item.startswith("| ") and not item.startswith(("| 구성 요소", "|---"))]
        self.assertTrue(rows[0].startswith("| ChanceBlog Desktop (이 앱 자체) | 1.0.0 | MIT — 전문은 같은 폴더의 `LICENSE.txt` |"), rows[0])
        vendor = next(item for item in rows if item.startswith("| vendor/"))
        self.assertIn("이 앱과 같은 MIT", vendor)

    def test_the_closing_line_says_mit_excludes_the_third_parties_and_leaves_qt_changes_and_debugging_alone(self):
        line = next(item for item in notices().splitlines() if item.startswith("- ChanceBlog Desktop 자체"))
        for needle in ("라이선스는 MIT 입니다", "`LICENSE.txt`", "결정 D-13", "제3자 구성 요소에는 적용되지 않고", "각자의 라이선스를 따릅니다", "바꾸거나 그 바꾼 것을 디버깅하려고 분석하는 일을 이 앱의 조건은 막지 않습니다"):
            self.assertIn(needle, line, needle)

    def test_the_old_undecided_lines_are_gone_from_the_notices_and_the_info_file_limits(self):
        for text in (notices(), " ".join(mm.LIMITS)):
            self.assertEqual(stale_pieces_in(text), [])
            self.assertNotIn("아직 정해지지 않았습니다", text)
        self.assertEqual(mm.LIMITS[-1], "앱 자체의 라이선스는 MIT 입니다(결정 D-13, 묶음 안 LICENSES 폴더의 LICENSE.txt). 묶음 안 제3자 구성 요소는 각자의 라이선스를 따릅니다(제3자 고지와 LICENSES 폴더).")

    def test_the_notices_stay_free_of_web_addresses_tildes_and_double_braces_and_are_the_same_every_time(self):
        text = notices()
        self.assertIsNone(URL.search(text))
        self.assertNotIn(TILDE, text)
        self.assertNotIn(DOUBLE_OPEN, text)
        self.assertNotIn(DOUBLE_CLOSE, text)
        self.assertEqual(text, notices())
        self.assertNotIn("?", text.split("이 묶음의 Qt 는")[1].split("판이고")[0])                # 판을 못 읽었을 때의 '?' 가 소스 줄에 새지 않는다

class StaleScanTest(unittest.TestCase):
    def test_the_finder_catches_each_old_sentence_so_the_scan_below_cannot_pass_by_seeing_nothing(self):
        samples = ("- 앱 자체의 라이선스는 아직 정해지지 않았습니다(D-13). 라이선스가 정해지기 전에는 이 묶음을 다시 배포하지 마세요.",
                   "앱 자체의 라이선스가 미정(D-13)이라 그 결정과 함께 정한다.", "서명 서비스는 D-13(라이선스 결정)을 기다린다", "그래서 이 묶음을 다시 배포하지 말라고 안내한다",
                   "서명 도입 시점은 D-13(라이선스 결정) 뒤", "앱 라이선스 결정(D-13)을 기다리므로", "앱은 그대로 시작합니다(시작할 때는 파일 해시를 보지 않습니다).")
        for sample in samples:
            with self.subTest(sample=sample[:20]):
                self.assertTrue(stale_pieces_in(sample), sample)
        self.assertEqual(stale_pieces_in("앱 자체의 라이선스는 MIT 입니다(결정 D-13)."), [])

    def test_the_finder_catches_the_old_line_when_it_is_put_back_into_the_real_notices(self):
        mutated = notices() + "\n- ChanceBlog Desktop 자체의 라이선스는 아직 정해지지 않았습니다(D-13). 라이선스가 정해지기 전에는 이 묶음을 다시 배포하지 마세요.\n"
        self.assertTrue(stale_pieces_in(mutated))

    def test_no_file_that_states_the_license_has_an_old_undecided_sentence_left(self):
        for rel in SCANNED:
            with self.subTest(path=rel):
                self.assertEqual(stale_pieces_in(read(rel)), [], f"{rel}: 옛 '라이선스 미정' 문장이 남았거나 되돌아왔다")

    def test_the_checklist_rows_b05_and_g01_say_the_new_facts_and_not_the_old_expectation(self):
        """점검표는 옛 문장을 기록으로 인용하는 문서라 위 훑기에서 뺐다 — 대신 이 변경이 고친 두 행(B05 의 초안 칸·G01)의 옛 기대가 되돌아오지 않게 따로 지킨다."""
        text = read("docs/V1_RELEASE_CHECKLIST.md")
        row_b05 = next(line for line in text.splitlines() if line.startswith("| B05 |"))
        row_g01 = next(line for line in text.splitlines() if line.startswith("| G01 |"))
        self.assertIn("같은 행 맨 앞에 덧붙여 덮었고 `LICENSE` 파일을 더했다", row_b05)
        self.assertIn("`**라이선스**: 아직 정하지 않았다`", row_b05)                                  # 찾는 조각(상태 '고치지 않음')은 그대로
        self.assertNotIn("새 결정 행으로 덮고", row_b05)
        self.assertIn("`LICENSE` 파일이 저장소 맨 위에 있다(MIT — D-13, 확인 C)", row_g01)
        self.assertIn("`LICENSES/LICENSE.txt` 와 바이트까지 같으며", row_g01)
        self.assertNotIn("지금은 없다", row_g01)

    def test_the_decision_row_d13_keeps_its_old_words_as_a_record_and_leads_with_the_new_decision(self):
        row = next(line for line in read("docs/DECISIONS.md").splitlines() if line.startswith("| D-13 |"))
        self.assertTrue(row.startswith("| D-13 | 2026-11-30 | **앱 자체의 라이선스는 MIT 로 하고 저작권자 표기를 `Copyright (c) 2026 ChanceBlog` 로 한다**"), row[:90])      # 날짜 칸은 새 결정의 날짜 — 옛 날짜(2026-10-30)는 맨 뒤 옛 기록에 남는다
        self.assertIn("운영자 확인 051 보기 1 승인 — 소유자 이슈 #296", row)                           # 승인의 출처(번호 있는 확인 051 의 답)를 지우지 못하게
        self.assertIn("소유권 전제", row)
        self.assertIn("서면 제안의 실제 문장(받을 수 있는 동안 + 그 뒤 3년, 실비 가능)은 운영자 확인 059 보기 1 로 명시 승인(소유자 이슈 #304", row)   # 서면 제안의 기간·실비 문구가 승인문('요청하면 3년간')보다 넓다는 독립 검증 N2 에 대한 운영자의 명시 승인 — 문장과 그 시험 낱말은 그대로 둔다
        self.assertIn("의도된 예외", row)                                                             # 독립 검증 R2: 같은 번호를 덮어쓴 방식은 결정 기록 머리말('새 행으로 덮는다')과 달라 이유를 행에 적는다
        self.assertIn("번호 D-13 을 유지하고 덮어썼다", row)
        self.assertIn("고지문·README·시험이 D-13 을 부르기 때문이다", row)
        self.assertIn("옛 결정 문장은 이 행 맨 뒤에 글자 그대로 남겼다", row)
        self.assertIn("바꾸려면 새 행으로 덮는다", read("docs/DECISIONS.md").split("\n", 3)[2])                  # 머리말은 그대로(이 행이 예외일 뿐 규칙을 바꾸지 않았다)
        self.assertIn("**옛 기록(2026-10-30)**: **라이선스**: 아직 정하지 않았다.", row)                   # 점검표 B05('고치지 않음')가 찾는 조각이 그대로 있다
        self.assertNotIn("| 운영자 결정 대기 |", row)


class CollectLicensesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = ps.temp_dir()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def fake_repo(self, license_bytes=None):
        repo = self.root / "repo"
        for name in ("LGPL-3.0.txt", "GPL-3.0.txt"):
            ps.write(repo / "packaging" / "LICENSES" / name, (ps.PACKAGING / "LICENSES" / name).read_bytes(), binary=True)
        if license_bytes is not None:
            ps.write(repo / "LICENSE", license_bytes, binary=True)
        return repo

    def collect(self, repo):
        bundle = self.root / "bundle"
        bundle.mkdir(exist_ok=True)
        base = ps.write(self.root / "base" / "LICENSE.txt", "PSF text\n").parent
        factory = ps.fake_distribution_factory(self.root / "d")
        bp.collect_licenses(repo, bundle, "1.0.0", DEPS, ps.FAKE_COMMIT, distribution=factory, base_prefix=base)
        return bundle / "LICENSES"

    def test_the_app_license_is_copied_byte_for_byte_even_with_windows_line_endings_and_odd_bytes(self):
        data = b"MIT License\r\n\r\nCopyright (c) 2026 ChanceBlog\r\n\xe2\x80\x94 \x00 end"                # 줄바꿈 변환·잘라내기가 없다는 것을 보이려고 일부러 CRLF·널·UTF-8 을 섞었다
        folder = self.collect(self.fake_repo(data))
        self.assertEqual((folder / "LICENSE.txt").read_bytes(), data)

    def test_the_real_repository_license_lands_in_the_bundle_unchanged_and_the_folder_has_exactly_the_listed_files(self):
        folder = self.collect(self.fake_repo((ROOT / "LICENSE").read_bytes()))
        self.assertEqual((folder / "LICENSE.txt").read_bytes(), (ROOT / "LICENSE").read_bytes())
        self.assertEqual(sorted(path.name for path in folder.iterdir()), sorted(pc.LICENSE_FILES))
        self.assertIn("MIT License", (folder / "LICENSE.txt").read_text(encoding="ascii"))

    def test_a_repository_without_the_app_license_is_refused_and_the_message_names_the_file(self):
        with self.assertRaises(mm.BuildRefused) as caught:
            self.collect(self.fake_repo())
        self.assertIn("LICENSE", str(caught.exception))
        self.assertIn("앱 자체의 라이선스", str(caught.exception))

    def test_the_copy_is_checked_by_the_bundle_selftest_so_a_wrong_text_would_stop_the_build(self):
        folder = self.collect(self.fake_repo((ROOT / "LICENSE").read_bytes()))
        self.assertEqual(ge.check_licenses(folder.parent, True).status, "ok")
        (folder / "LICENSE.txt").write_bytes(b"x")
        result = ge.check_licenses(folder.parent, True)
        self.assertEqual(result.status, "fail")
        self.assertIn("LICENSE.txt 내용", result.text)


if __name__ == "__main__":
    unittest.main()
