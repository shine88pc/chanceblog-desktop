"""고정 레퍼런스 글감 링크(결정 D-1191)의 문구 — `text.py` 의 `T` 에 합쳐진다(`T.update(REFLINK_T)`).
쉬운 한국어로 새로 썼고, 결과를 약속하는 표현(`FORBIDDEN`)·영문 오류 코드·예외 글은 없다.
별칭·주소의 값은 이 파일에 없다(사용자가 저장한 값은 보관 파일과 화면에만 있다)."""
from __future__ import annotations

REFLINK_T = {
    # 관리 대화상자 머리
    "reflink_title": "고정 레퍼런스 관리",
    "reflink_intro": "자주 쓰는 참고 링크를 별칭과 함께 이 컴퓨터에 저장해 두고, 글쓸 때 별칭으로 골라 붙일 수 있어요. 프로그램을 닫아도 남고, 앱은 이 주소를 열어 보지 않아요.",
    "reflink_limits": "링크는 {n}개까지, 별칭은 {alias}자까지, 주소는 {url}자까지 저장해요.",
    # 목록
    "reflink_list_title": "저장한 고정 레퍼런스", "reflink_list_a11y": "저장한 고정 레퍼런스 목록",
    "reflink_list_count": "{n}개 저장 중",
    "reflink_list_empty": "아직 저장한 고정 레퍼런스가 없어요. 아래에서 별칭과 주소를 적어 저장해 주세요.",
    "reflink_list_failed": "저장한 고정 레퍼런스를 읽지 못했어요. 파일은 고치거나 지우지 않았어요.",
    "reflink_row": "{alias} · {url}", "reflink_row_editing": "{alias} · {url} · 지금 고치는 중", "reflink_row_a11y": "{alias}, {url}",
    "reflink_open": "고치기", "reflink_open_a11y": "{alias} 고치기",
    "reflink_delete": "지우기", "reflink_delete_a11y": "{alias} 지우기",
    # 편집 칸
    "reflink_editor_new": "새 링크 저장", "reflink_editor_edit": "링크 고치기",
    "reflink_alias_label": "별칭", "reflink_alias_a11y": "고정 레퍼런스 별칭", "reflink_alias_hint": "별칭은 40자까지예요. 글쓸 때 이 이름으로 골라요.",
    "reflink_url_label": "주소", "reflink_url_a11y": "고정 레퍼런스 주소", "reflink_url_hint": "http:// 또는 https:// 로 시작하는 공개 주소를 적어요. 앱은 그 주소를 열어 보지 않아요.",
    # 단추
    "reflink_save": "저장", "reflink_save_a11y": "고정 레퍼런스 저장",
    "reflink_new": "새 링크", "reflink_new_a11y": "새 고정 레퍼런스 — 입력 칸 비우기",
    "reflink_close": "닫기", "reflink_close_a11y": "고정 레퍼런스 관리 닫기",
    # 지우기 확인
    "reflink_delete_question": "이 고정 레퍼런스를 지울까요? 지운 링크는 되돌릴 수 없어요.",
    "reflink_delete_yes": "지우기", "reflink_delete_yes_a11y": "고정 레퍼런스 지우기 — 되돌릴 수 없어요",
    "reflink_delete_no": "그만두기", "reflink_delete_no_a11y": "지우지 않고 그만두기",
    # 결과·실패 안내
    "reflink_done_saved": "저장했어요.", "reflink_done_deleted": "지웠어요.",
    "reflink_fail_other": "처리하지 못했어요. 잠시 뒤 다시 해 주세요.", "reflink_fail_folder": "고정 레퍼런스를 저장할 폴더를 쓸 수 없어요. 데이터 폴더 설정을 확인해 주세요.",
    "reflink_none_selected": "먼저 목록에서 링크를 골라 주세요.",
}
