"""설정 화면의 '업데이트' 카드 문구(UPDATE 설계서 3-7) — `text.py` 의 `T` 에 합쳐진다(`T.update(UPDATE_T)`). 쉬운 한국어(해요체)이고 영문 상태 이름·오류 코드·명령·경로는 문장에 없다.

여기 있는 것은 **고정 문구**뿐이다. 새 버전 번호·안내 글·오류 문구는 서명을 확인한 매니페스트와 오류 표에서 오고(가리기·줄이기를 거쳐), 문장에 들어가는 자리표시자는 버전 번호·시각 글뿐이다.
'자동으로 확인해요' 같은 말은 없다 — 확인은 사용자가 단추를 누를 때만 한다.
"""
from __future__ import annotations

UPDATE_T = {
    "upd_title": "업데이트",
    "upd_version_line": "지금 버전: {version}",
    "upd_unknown_version": "지금 버전을 알 수 없어요",
    "upd_never_checked": "아직 확인하지 않았어요.",
    "upd_last_checked": "마지막 확인: {when}",
    # 꺼짐
    "upd_disabled": "이 버전에서는 업데이트 확인이 꺼져 있어요.",
    "upd_disabled_help": "지금 버전은 그대로 쓸 수 있어요. 새 버전이 나오면 릴리스 페이지에서 직접 받아 설치해 주세요.",
    # 확인
    "upd_check": "지금 확인", "upd_checking": "새 버전이 있는지 확인하는 중이에요.", "upd_cancel": "취소",
    "upd_up_to_date": "최신 버전이에요({version}).",
    "upd_available": "새 버전이 있어요: {version}",
    "upd_backup_first": "먼저 백업을 만들고 설치해요. 글과 설정은 그대로 남아요.",
    "upd_install": "내려받고 설치",
    "upd_install_off": "이 버전에서는 업데이트 설치가 꺼져 있어요. 릴리스 페이지에서 새 설치 파일을 받아 설치해 주세요.",
    "upd_open_release": "릴리스 페이지 열기",
    "upd_from_folder": "파일에서 업데이트…",
    # 진행
    "upd_working_download": "새 버전을 내려받는 중이에요.", "upd_working_verify": "받은 파일이 맞는지 확인하는 중이에요.", "upd_working_ready": "설치를 준비하는 중이에요.",
    "upd_working_backup": "먼저 백업을 만드는 중이에요.", "upd_working_apply": "설치를 시작해요. 프로그램이 곧 닫혀요.", "upd_working_rollback": "이전 버전으로 되돌리는 중이에요.",
    "upd_booting": "새 버전이 제대로 켜졌는지 확인하는 중이에요.", "upd_healthy": "업데이트를 마쳤어요({version}).",
    # 실패·안내
    "upd_failed": "업데이트를 마치지 못했어요.", "upd_retry": "다시 확인", "upd_code": "오류 이름: {code}",
    "upd_notice_not_applied": "업데이트가 적용되지 않았어요. 지금 버전 그대로예요.",
    "upd_portable": "휴대용은 새 압축 파일을 받아 풀어서 쓰세요. 데이터는 그대로 이어져요.",
    "upd_portable_new": "새 버전이 있어요: {version}",
    # 복구
    "upd_recover": "복구", "upd_later": "나중에", "upd_ok": "확인",
    # 접근성 이름
    "upd_a11y": "업데이트 카드, {state}",
    # 버전·업데이트 한눈 카드(D-1203) — 지금 버전·마지막으로 확인한 최신 릴리스·이 버전에 들어 있는 기능·해시·서명 확인 상태·릴리스 페이지 열기
    "upd_overview_title": "버전·업데이트", "upd_overview_a11y": "버전·업데이트 카드",
    "upd_overview_version": "지금 버전", "upd_overview_version_commit": "{version} · 커밋 {commit}",
    "upd_overview_latest": "최신 릴리스", "upd_overview_last_checked": "마지막 확인: {when}",
    "upd_overview_latest_never": "아직 확인하지 않았어요.",
    "upd_overview_latest_never_off": "아직 확인하지 않았어요. 업데이트 확인 기능이 꺼져 있는 빌드예요.",
    "upd_overview_latest_up_to_date": "최신 릴리스예요({version}).", "upd_overview_latest_available": "새 버전이 있어요: {version}", "upd_overview_latest_failed": "마지막 확인이 실패했어요.",
    "upd_overview_features": "이 버전에 들어 있는 기능",
    "upd_overview_verify": "해시·서명 확인",
    "upd_overview_release_a11y": "릴리스 페이지 열기 — 공개 릴리스 페이지를 기본 브라우저로 열기",
    "upd_overview_release_failed": "브라우저를 열지 못했어요. 인터넷 브라우저에서 공개 릴리스 페이지를 직접 열어 주세요.",
    # 이 버전에 들어 있는 기능 — 늘 들어 있는 기능은 '포함', 스위치가 있는 기능은 '켜짐'/'꺼짐(기본)'/'꺼짐'
    "upd_feat_single_step": "단일 스텝 글쓰기", "upd_feat_picture_draft": "사진 → 글감", "upd_feat_image_request": "크루에 이미지 요청", "upd_feat_shorts_send": "쇼츠로 보내기",
    "upd_feat_ai_direct": "AI 글 보완 직접 호출", "upd_feat_update_check": "업데이트 확인", "upd_feat_update_apply": "업데이트 설치",
    "upd_feat_ai_assist": "AI 보조 연결", "upd_feat_telegram": "텔레그램 봇", "upd_feat_naver_apihub": "네이버 검색어 트렌드",
    "upd_feat_included": "포함", "upd_feat_on": "켜짐", "upd_feat_off": "꺼짐", "upd_feat_off_default": "꺼짐(기본)",
    # 해시·서명 확인 상태
    "upd_verify_label_package": "설치본 정보", "upd_verify_label_sign": "코드 서명", "upd_verify_label_update": "업데이트 서명·해시",
    "upd_verify_package_ok": "설치본 정보 파일 확인됨(커밋 {commit})", "upd_verify_package_none": "설치본 정보 파일이 없어요(소스에서 실행 중일 수 있어요)",
    "upd_verify_sign_unknown": "코드 서명 정보를 확인하지 못했어요",
    "upd_verify_update_rule": "업데이트 정보는 내장 공개키로 서명을 확인하고, 받은 파일은 서명된 값(SHA-256)과 대조해요.",
}

__all__ = ["UPDATE_T"]
