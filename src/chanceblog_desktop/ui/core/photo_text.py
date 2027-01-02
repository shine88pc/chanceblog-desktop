"""'사진 정리' 화면(사진 연동 초안 2단계, 결정 D-499 이후)의 문구 — `text.py` 의 `T` 에 합쳐진다(`T.update(PHOTO_T)`). 쉬운 한국어(해요체)로 새로 썼고, 결과를 약속하는 표현(`FORBIDDEN`)·영문 오류 코드·`Traceback` 같은 글은 없다.
이 파일에는 사용자가 적은 글·파일 경로·파일 이름이 없다(글과 이름은 화면의 입력 칸·목록 줄에만 나타난다). 파일을 고르지 못한 이유는 `ui/core/imagerules.py` 의 문장(`img_local_*`)과 `content/photo_manifest.py` 가 낸 고정 문장을 그대로 쓴다.
"""
from __future__ import annotations

PHOTO_T = {
    # 초안 작성 화면 — 오른쪽 '사진' 카드와 '만드는 방법' 칸의 한 줄(둘 다 사진 정리 창을 연다)
    "pho_card_title": "사진", "pho_card_none": "넣은 사진이 없어요", "pho_card_count": "사진 {n}장 · 확인 {c}/{n}", "pho_card_count_a11y": "넣은 사진 {n}장 중 {c}장을 확인했어요",
    "pho_card_open": "사진 정리 열기", "pho_card_open_a11y": "사진 정리 열기 — 글에 넣을 사진을 고르고 설명을 적는 창", "pho_card_add": "사진 넣기", "pho_card_add_a11y": "사진 넣기 — 글에 넣을 사진을 고르는 창",
    # 크루에 이미지 요청(2단계 초안 작성 — 크루가 만든 그림을 로컬 요청 폴더로 주고받는다. 네트워크 호출 0)
    "pho_crew_btn": "크루에 이미지 요청", "pho_crew_btn_again": "다시 요청",
    "pho_crew_close_btn": "닫기", "pho_crew_close_a11y": "시간이 지난 이미지 요청 상태 닫기",
    "pho_crew_btn_a11y": "크루에 이미지 요청 — 그림 스타일과 장수를 고르는 창", "pho_crew_again_a11y": "크루에 이미지 다시 요청 — 그림 스타일과 장수를 고르는 창",
    "pho_crew_note": "대표(썸네일) 1장과 소제목 그림을 더해 모두 1~3장을 요청할 수 있어요. 요청은 이 컴퓨터 안의 폴더로만 보내요.",
    "pho_crew_state_a11y": "크루 이미지 요청 상태: {text}",
    "pho_crew_queued": "크루에 요청을 보냈어요 · 기다리는 중", "pho_crew_in_progress": "크루가 이미지를 만들고 있어요",
    "pho_crew_completed": "이미지 {n}장이 도착했어요 · 사진 정리에 넣었어요", "pho_crew_completed_partial": "이미지 {n}장이 도착했어요 · {m}장은 확인할 수 없어 넣지 않았어요",
    "pho_crew_failed": "이미지를 만들지 못했어요 · 다시 요청할 수 있어요", "pho_crew_timeout": "시간이 지났어요 · 크루가 켜져 있는지 확인한 뒤 다시 요청해 주세요",
    "pho_crew_unverified": "받은 이미지 파일을 확인할 수 없어 넣지 않았어요", "pho_crew_send_failed": "이미지 요청을 보내지 못했어요 · 다시 시도할 수 있어요",
    "pho_crew_fix_btn": "이 폴더로 바꾸기", "pho_crew_fix_a11y": "이미지 요청 폴더를 {path} 로 바꾸기", "pho_crew_fix_note": "바꿀 수 있는 폴더: {path}",
    "pho_crew_retry_btn": "바로 다시 시도", "pho_crew_retry_a11y": "같은 초안의 같은 값으로 이미지 요청을 바로 다시 보내기",
    "pho_crew_fix_done": "이미지 요청 폴더를 {path} 로 바꿨어요 · 다시 요청해 주세요",
    "pho_crew_waiting_why": "요청을 기다리는 중이에요", "pho_crew_need_draft": "이미지를 요청하려면 먼저 초안을 만들어 주세요",
    "pho_crew_dialog_title": "크루에 이미지 요청", "pho_crew_intro": "글 제목·요약·소제목을 이 컴퓨터 안의 요청 폴더에 적어 크루에 맡겨요. 밖으로 보내지 않아요.",
    "pho_crew_style_title": "원하는 그림 스타일", "pho_crew_preset_natural_snapshot": "자연광 스냅 사진", "pho_crew_preset_editorial_photo": "실사 느낌 사진풍", "pho_crew_preset_simple_diagram": "단순 도식",
    "pho_crew_preset_minimal_illustration": "깔끔한 미니멀 일러스트",
    "pho_crew_preset_desc_natural_snapshot": "스마트폰·미러리스로 자연광 아래에서 찍은 듯한 담백한 생활감 사진이에요. 나무·종이 질감, 자연 그림자, 옅은 필름 그레인, 약간 비대칭인 구도예요.",
    "pho_crew_preset_desc_editorial_photo": "잡지 화보처럼 자연스러운 실사 사진풍이에요. 차분하고 밝은 톤으로 만들어요.",
    "pho_crew_preset_desc_simple_diagram": "핵심만 간단한 그림으로 보여 주는 단순 도식이에요. 차분하고 밝은 톤으로 만들어요.",
    "pho_crew_preset_desc_minimal_illustration": "여백이 넉넉한 깔끔한 미니멀 일러스트예요. 차분하고 밝은 톤으로 만들어요.",
    "pho_crew_style_a11y": "그림 스타일: {name}", "pho_crew_format_note": "대표(썸네일)는 1:1(1024×1024), 소제목 그림은 16:9(1280×720)예요. 그림 안에 글자는 넣지 않아요.",
    "pho_crew_negative_note": "스튜디오 조명·과한 보정·3D 광택처럼 ‘AI 티’ 나는 느낌, 실제 인물 얼굴·상표·로고·워터마크·가짜 화면은 넣지 않아요.",
    "pho_crew_headings_title": "소제목용 그림 고르기 (최대 2장)",
    "pho_crew_headings_note": "고르지 않으면 대표(썸네일) 1장만 요청해요.", "pho_crew_headings_empty": "소제목이 없어 대표(썸네일) 1장만 요청할 수 있어요.",
    "pho_crew_heading_a11y": "소제목 그림 고르기: {heading}", "pho_crew_heading_full": "소제목 그림은 최대 2장까지 고를 수 있어요.",
    "pho_crew_count": "요청할 그림: 모두 {n}장", "pho_crew_ok": "요청 보내기", "pho_crew_cancel": "그만두기",
    # 플랫폼별 사진 안내(안내 통일) — 규칙은 플랫폼마다 다르지만 안내 위치·모양은 같다. 문구는 이 파일 한 곳에 모은다
    "pho_platform_title": "사진 안내",
    "pho_platform_naver": "네이버: 사진은 편집기에서 직접 올려 주세요.",
    "pho_platform_blogger": "Blogger: 이 PC의 사진은 Blogger로 보내지 않아요. 허용한 주소의 사진만 들어가요.",
    "pho_platform_pages": "Pages: 대표 이미지 https 주소가 필요해요.",
    "pho_check_blogger_local": "- [ ] 이 PC의 사진이 글에 있으면 Blogger로 보내지 않고 멈춰요",
    "pho_check_blogger_allowed": "- [ ] 허용한 주소의 사진만 들어가요",
    "pho_check_blogger_credit": "- [ ] 대표 사진 출처 한 줄을 확인해요",
    "pho_check_pages_image": "- [ ] 대표 이미지 https 주소를 확인해요",
    "pho_check_pages_body": "- [ ] 본문 이미지 자리를 확인해요",
    "pho_platform_summary": "플랫폼마다 사진 규칙이 달라요 — 네이버는 편집기에서 직접 올리고, Blogger는 이 PC의 사진을 보내지 않으며 허용한 주소의 사진만 들어가고, Pages는 대표 이미지 https 주소가 필요해요.",
    "pho_backup_excluded": "사진 정보는 전체 백업에 담기지 않아요. 백업을 복원해도 사진 정보는 되살아나지 않아요.",
    "pho_card_hint": "사진은 이 컴퓨터 안에서만 쓰고 밖으로 보내지 않아요. 사진을 넣지 않아도 초안은 그대로 만들어져요.",
    "pho_card_unsaved": "사진 정보를 고쳤어요. 초안을 저장해야 사진 정보도 함께 저장돼요.",
    "pho_card_trash": "지운 초안의 사진 정보를 되돌릴 사본으로 남겨 뒀어요. 사진 파일은 그대로 있어요.",
    "pho_gate_photos": "사진 자리 {n}가지가 본문과 맞지 않아요",
    "pho_gate_dangling": "사진 정리에 없는 사진을 가리키는 자리가 있어요: {numbers}번",
    "pho_gate_unconfirmed": "‘확인했어요’ 를 켜지 않은 사진의 자리가 본문에 있어요: {numbers}번",
    "pho_gate_missing": "‘확인했어요’ 를 켠 사진인데 본문에 자리가 없어요: {numbers}번",
    "pho_gate_repeated": "같은 사진의 자리가 본문에 두 번 이상 있어요: {numbers}번",
    "pho_gate_order": "본문의 사진 자리 순서가 사진 정리의 순서와 달라요",
    "pho_gate_stray": "사진 자리가 아닌 ‘{{{{ }}}}’ 괄호가 {n}개 있어요 — 복사하면 글자 그대로 남아요",
    "pho_gate_uploads": "올릴 사진 {n}장 — 네이버 편집기에서 이 순서로 올려 주세요",
    "pho_gate_upload_line": "[이미지 {n}] 사진 {n}번 · {name}",
    "pho_gate_no_name": "이름을 보일 수 없어요",
    "pho_upload_title": "올릴 사진 순서를 알려 드려요",
    "pho_gate_paths": "본문에 파일 경로처럼 보이는 글이 있어요(사진 메모·설명에 붙여 넣은 경로일 수 있어요) — 복사하면 그대로 들어가요", "pho_paths_title": "복사하기 전에 알려 드려요",
    "pho_upload_tail": "네이버에 붙여 넣을 때, 복사하면 본문의 사진 자리가 [이미지 N] 표시로 바뀌어요. 네이버 편집기에서 그 자리에 사진을 올리고 표시 글을 지워 주세요. 사진 파일은 앱이 올리지 않아요.",
    "pho_upload_ok": "복사하기",
    "pho_card_remake": "사진 정보를 바꿨어요. 본문에 반영하려면 ‘만드는 방법 바꾸기’ 를 열고 ‘다시 만들기’ 를 눌러 주세요.",
    "pho_make_blocked": "사진 정보에 키처럼 보이는 글이 있어 초안을 만들지 않았어요. 사진 정리에서 그 글을 지운 뒤 다시 시도해 주세요.",
    "pho_restore_blocked": "지금 사진이 있어서 되돌릴 수 없어요. 사진을 모두 지운 뒤에 되돌려 주세요(저장해 둔 사진 정보에 사진이 있으면 그때도 되돌릴 수 없어요).",
    "pho_restore_btn": "사진 정보 되돌리기", "pho_restore_btn_a11y": "되돌릴 사본에서 사진 정보 되돌리기", "pho_trash_clear_btn": "사진 정보 사본 비우기", "pho_trash_clear_btn_a11y": "사진 정보 사본 비우기 — 비우면 되돌릴 수 없어요",
    "pho_trash_clear_ask": "사진 정보 사본을 비울까요? 비우면 사진 정보를 되돌릴 수 없어요. 사진 파일은 그대로 있어요.", "pho_trash_clear_yes": "사본 비우기", "pho_trash_clear_no": "그만두기",
    "pho_restored_notice": "사진 정보를 되돌렸어요.", "pho_trash_cleared_notice": "사진 정보 사본을 비웠어요.", "pho_restore_fail": "사진 정보를 되돌리지 못했어요.", "pho_restore_missing": "되돌릴 사진 정보 사본이 없어요.", "pho_trash_clear_fail": "사진 정보 사본을 비우지 못했어요.",
    "pho_savefail_leave_title": "사진 정보를 저장하지 못했어요", "pho_savefail_leave_tail": "그래도 나가면 고친 사진 정보가 사라져요. 계속 고치기를 누르면 이 화면에서 다시 저장할 수 있어요.",
    "pho_choice_discard_leave": "사진 정보 없이 나가기", "pho_choice_discard_close": "사진 정보 없이 닫기",
    "pho_save_fail": "초안은 저장했지만 사진 정보는 저장하지 못했어요. 다시 저장해 보세요.", "pho_deleted_trash": "사진 정보는 되돌릴 사본으로 남겨 뒀어요. 이 초안을 백업에서 되살리면 되돌릴 수 있어요.", "pho_deleted_trash_fail": "사진 정보를 사본으로 옮기지 못했어요. 사진 정보 파일은 그대로 남아 있어요.",
    "pho_card_lost_broken": "저장해 둔 사진 정보 파일을 읽을 수 없어서 이 초안의 사진 정보는 저장되지 않아요. 지금 넣은 사진 정보는 이 화면을 떠나면 사라져요.",
    "pho_card_lost_unreadable": "저장해 둔 사진 정보 파일을 지금은 열 수 없어서 사진 정보를 저장하지 않아요. 지금 넣은 사진 정보는 이 화면을 떠나면 사라져요. 초안을 다시 열면 저장할 수 있게 될 수 있어요.",
    "pho_leave3_lost": "넣어 둔 사진 정보는 저장해 둔 사진 정보 파일을 읽을 수 없어서 저장되지 않아요.",
    "pho_restore_blocked_file": "저장해 둔 사진 정보 파일을 읽을 수 없는 상태라서 지금은 되돌릴 수 없어요.",
    "pho_saved_without_photos": "사진 정보는 저장하지 않았어요.", "pho_saved_with_note": "{saved} · {note}",
    "pho_open_broken": "저장한 사진 정보 파일을 읽을 수 없어요. 파일은 그대로 두었어요.", "pho_open_unreadable": "저장한 사진 정보 파일을 지금은 열 수 없어요. 잠시 뒤에 다시 열어 주세요.",
    "pho_row_title": "사진 넣기(선택)", "pho_row_desc": "글에 넣을 사진을 고르고 사진마다 한마디를 적어 두면 돼요.",
    # 창 머리
    # 3단계(초안 연결)가 열려 N-1 의 세 문구(`STAGE3_RESTORE_KEYS`: pho_intro·pho_all_ask·pho_confirm)를 사실이 되는 원래 글로 되돌렸다
    "pho_title": "사진 정리", "pho_intro": "글에 넣을 사진을 고르고, 사진마다 무엇인지 적어 주세요. 확인했다고 표시한 사진만 초안에 쓰여요. 사진 파일은 복사하지 않고, 이 컴퓨터 안에서만 쓰고, 밖으로 보내지 않아요.",
    "pho_limits": "사진은 {n}장까지 넣을 수 있어요. 대상은 {subject}자, 메모는 {note}자, 설명 글은 {caption}자까지예요.",
    "pho_count": "사진 {n}장 · 확인 {c}/{n}", "pho_count_a11y": "넣은 사진 {n}장, 그중 {c}장을 확인했어요",
    "pho_empty": "아직 넣은 사진이 없어요. 아래 ‘사진 추가’ 를 눌러 JPG·PNG·WebP 사진을 골라 주세요.",
    "pho_full": "사진이 {n}장이라 더 넣을 수 없어요. 쓰지 않을 사진을 지운 뒤 다시 추가해 주세요.",
    # 단추
    "pho_add": "사진 추가", "pho_add_a11y": "사진 추가 — 파일 선택 창에서 사진을 여러 장 고르기", "pho_pick_title": "넣을 사진 고르기", "pho_pick_filter": "사진 파일",
    "pho_confirm_all": "모두 확인했어요", "pho_confirm_all_a11y": "모든 사진을 확인했다고 표시하기",
    "pho_close": "닫기", "pho_close_a11y": "사진 정리 닫기", "pho_undo": "지운 사진 되돌리기", "pho_undo_a11y": "방금 지운 사진 되돌리기",
    # 한꺼번에 확인하는 확인 줄
    # 3단계(초안 연결)가 열려 사실이 되는 원래 글로 되돌렸다 — N-1
    "pho_all_ask": "사진 {n}장을 모두 ‘확인했어요’ 로 표시할까요? 표시한 사진의 대상·설명 글·메모가 초안에 쓰여요(‘다시 만들기’ 를 누르면 들어가요).", "pho_all_yes": "{n}장 모두 확인", "pho_all_yes_a11y": "사진 {n}장을 모두 확인했다고 표시하기", "pho_all_no": "그만두기", "pho_all_no_a11y": "한꺼번에 확인하지 않고 그만두기",
    "pho_all_none": "확인하지 않은 사진이 없어요.", "pho_all_done": "사진 {n}장을 확인했다고 표시했어요.",
    # 못 넣은 파일
    "pho_rejected_title": "넣지 못한 파일", "pho_rejected_row": "{name} — {reason}", "pho_rejected_clear": "목록 지우기", "pho_rejected_clear_a11y": "넣지 못한 파일 목록 지우기",
    "pho_rejected_dup": "이미 넣은 사진이에요.", "pho_rejected_full": "사진은 {n}장까지만 넣을 수 있어요.", "pho_added": "사진 {n}장을 넣었어요.",
    "pho_rejected_more_full": "외 {n}개는 사진을 {max}장까지만 넣을 수 있어서 넣지 못했어요.", "pho_rejected_more_other": "외 {n}개도 넣지 못했어요.",
    "pho_chip_hint": "{n}개 중 {m}번째예요. 방향키로 옮기고 스페이스나 엔터로 골라요.",
    # 사진 한 줄
    "pho_row_label": "사진 {n}", "pho_row_a11y": "사진 {n}, 종류 {type}, {confirm}", "pho_row_confirmed": "확인했어요", "pho_row_unconfirmed": "아직 확인하지 않았어요",
    "pho_type": "종류", "pho_type_a11y": "사진 {n} 종류", "pho_setting": "장소 분위기", "pho_setting_a11y": "사진 {n} 장소 분위기", "pho_setting_none": "정하지 않음",
    "pho_subject": "이 사진은 무엇인가요?", "pho_subject_a11y": "사진 {n} 대상 — 이 사진은 무엇인가요", "pho_subject_example": "예: {example}",
    "pho_note": "한마디 메모(선택)", "pho_note_a11y": "사진 {n} 한마디 메모", "pho_note_example": "예: 비 오는 날 갔어요. 사진 앞뒤에 넣고 싶은 말을 적어요.",
    "pho_count_text": "{n}/{limit}", "pho_over": "{limit}자까지만 적을 수 있어요. 지금 {n}자예요.",
    "pho_place_open": "자리 정하기 ▸", "pho_place_close": "자리 정하기 ▾", "pho_place_a11y": "사진 {n} 들어갈 곳과 자리 정하기", "pho_place_summary": "들어갈 곳: {section} ▸", "pho_place_a11y_now": "사진 {n} 들어갈 곳과 자리 정하기, 지금은 {section}",
    "pho_section": "들어갈 곳", "pho_section_a11y": "사진 {n} 들어갈 곳", "pho_section_auto": "자동", "pho_section_intro": "도입", "pho_section_content": "내용 소제목", "pho_section_mood": "분위기 소제목", "pho_section_closing": "마무리",
    "pho_place": "자리", "pho_place_kind_a11y": "사진 {n} 자리", "pho_place_auto": "자동", "pho_place_top": "글 맨 앞", "pho_place_after_heading": "소제목 바로 뒤", "pho_place_after_paragraph": "문단 뒤", "pho_place_between_sentences": "문장 사이",
    "pho_nth": "몇 번째", "pho_nth_less": "−", "pho_nth_less_a11y": "사진 {n} 몇 번째 하나 줄이기", "pho_nth_more": "+", "pho_nth_more_a11y": "사진 {n} 몇 번째 하나 늘리기", "pho_nth_value": "{k}번째",
    "pho_caption": "설명 글(선택)", "pho_caption_a11y": "사진 {n} 설명 글", "pho_caption_example": "예: 기본 반찬",
    # 3단계(초안 연결)가 열려 사실이 되는 원래 글로 되돌렸다 — N-1
    "pho_confirm": "확인했어요 — 이 내용을 초안에 써요", "pho_confirm_a11y": "사진 {n} 확인했어요", "pho_unconfirmed_note": "내용을 고쳐서 확인 표시를 풀었어요. 다시 확인해 주세요.",
    "pho_up": "위로", "pho_up_a11y": "사진 {n} 위로 옮기기", "pho_down": "아래로", "pho_down_a11y": "사진 {n} 아래로 옮기기", "pho_remove": "지우기", "pho_remove_a11y": "사진 {n} 목록에서 지우기",
    "pho_removed": "사진 {n}번을 목록에서 지웠어요. 파일은 그대로 있어요.", "pho_restored": "지운 사진을 되돌렸어요.",
    # 파일 상태 배지
    "pho_file_ok": "파일 있음", "pho_file_ok_size": "파일 있음 · {w}×{h}", "pho_file_missing": "파일 없음", "pho_file_link": "링크라서 쓰지 않아요", "pho_file_cloud": "내려받지 않은 파일이에요", "pho_file_toobig": "너무 커요(20MB까지)",
    "pho_file_unsupported": "지원하지 않는 형식이에요", "pho_file_notimage": "사진 파일이 아니에요", "pho_file_notfile": "파일이 아니에요", "pho_file_unreadable": "읽지 못했어요", "pho_file_unknown": "아직 확인하지 않았어요",
    "pho_file_a11y": "사진 {n} 파일 상태 {status}", "pho_relink": "다시 찾기", "pho_relink_a11y": "사진 {n} 파일 다시 찾기", "pho_relink_title": "다시 찾을 사진 고르기", "pho_relinked": "사진 파일을 다시 연결했어요.",
    # 미리보기
    "pho_preview_blocked": "너무 커서 미리보기를 못 만들어요", "pho_preview_failed": "미리보기를 만들지 못했어요", "pho_preview_wait": "미리보기를 만드는 중이에요", "pho_preview_a11y": "사진 {n} 미리보기", "pho_preview_none": "미리보기 없음",
    # 목록 고치기(이 앱을 켜 두는 동안만 — 저장하지 않는다)
    "pho_lists_open": "종류·장소 분위기 목록 고치기 ▸", "pho_lists_close": "종류·장소 분위기 목록 고치기 ▾", "pho_lists_a11y": "종류와 장소 분위기 목록 고치기",
    "pho_lists_note": "여기서 더하고 지운 목록은 앱을 닫으면 처음 목록으로 돌아가요.", "pho_lists_type_title": "사진 종류", "pho_lists_setting_title": "장소 분위기",
    "pho_lists_new_type": "새 종류 이름", "pho_lists_new_type_a11y": "새 사진 종류 이름", "pho_lists_add_type": "종류 더하기", "pho_lists_add_type_a11y": "새 사진 종류 더하기",
    "pho_lists_new_setting": "새 장소 분위기 이름", "pho_lists_new_setting_a11y": "새 장소 분위기 이름", "pho_lists_add_setting": "분위기 더하기", "pho_lists_add_setting_a11y": "새 장소 분위기 더하기",
    "pho_lists_remove_a11y": "{name} 목록에서 지우기", "pho_lists_in_use": "사진에서 쓰고 있어서 지울 수 없어요.", "pho_lists_dup": "이미 있는 이름이에요.", "pho_lists_keep": "‘기타’ 는 지울 수 없어요.",
    "pho_lists_full": "목록에는 {n}개까지 둘 수 있어요.", "pho_lists_added": "목록에 더했어요.", "pho_lists_removed": "목록에서 지웠어요.",
    # 안내·거절
    "pho_over_close": "반영하지 못한 글이 있어요({fields}). 고치거나 줄여 주세요. 그대로 한 번 더 닫기를 누르면 그 글은 버리고 닫아요.",
    "pho_field_of": "사진 {n} {field}", "pho_field_more": "외 {n}곳", "pho_field_user_subject": "대상", "pho_field_user_note": "한마디 메모", "pho_field_caption": "설명 글",
    # 넣지 못한 파일이 있을 때의 안내(상태 줄) — 넣지 못한 파일의 목록은 사진 줄들 아래에 있다(N-5)
    "pho_added_some": "사진 {n}장을 넣었어요. {m}개는 넣지 못했어요 — 아래 ‘넣지 못한 파일’ 에서 이유를 확인해 주세요.", "pho_added_none": "고른 파일 {m}개를 넣지 못했어요 — 아래 ‘넣지 못한 파일’ 에서 이유를 확인해 주세요.",
    # 초안 화면을 떠나거나 앱을 닫을 때의 확인창 — 초안이 아직 없거나 저장할 수 없는 상태(깨졌거나 못 연 사진 정보 파일)라 사진 정보를 저장할 길이 없으면 떠날 때 사라진다(N-2, 3단계 PS-2)
    "pho_leave_title": "사진 정보가 사라져요", "pho_leave_body": "넣어 둔 사진 {n}장의 정보는 아직 저장되지 않아서 다른 화면으로 가면 사라져요. 사진 파일은 그대로 있어요. 그래도 이동할까요?",
    "pho_close_body": "넣어 둔 사진 {n}장의 정보는 아직 저장되지 않아서 앱을 닫으면 사라져요. 사진 파일은 그대로 있어요. 그래도 닫을까요?", "pho_bad_photo": "그 사진을 찾을 수 없어요.", "pho_bad_value": "그 값은 쓸 수 없어요.", "pho_bad_order": "더 옮길 수 없어요.", "pho_fail_other": "사진 정보를 바꾸지 못했어요. 다시 해 주세요.",
}

# 2단계 수정(검증 Q N-1)은 초안 연결이 없는 동안 세 문구를 '다음 단계에서 열려요' 로 적어 두었다. 3단계(초안 연결 — `draft_inputs` 를 쓰는 `drafts_view`)가 열려 아래 세 문구는 사실이 되는 원래 글로 되돌렸다.
# 이 키 목록은 시험이 두 문구가 서로 어긋나지 않는지 보는 자리로 남겨 둔다.
STAGE3_RESTORE_KEYS = ("pho_intro", "pho_all_ask", "pho_confirm")

# 글자 읽기(사진 속 글자 읽기, 결정 D-513, 설계서 2-4) — 사진 줄의 '글자 읽기' 단추·상태 줄·읽은 글 목록의 문구. 새 문구는 `pho_ocr_*` 키로 이 아래 한 곳에 두고 같은 표(`PHOTO_T`)에 합친다(위의 문구 줄은 그대로).
# 글자 읽기 칸은 도구가 있고 `LOCAL_OCR` 가 켜졌을 때만 화면에 나온다 — 꺼져 있으면 이 문구들은 어디에도 보이지 않는다. **읽은 글(엔진이 읽은 글)은 이 표의 어떤 문구에도 되풀이되지 않는다**(줄 글은 목록 줄에만 보인다). 경로·파일 이름·초안 번호도 없다.
# 문구가 '확인한 줄만 초안에 쓰여요' 라고 말하는 것은 초안 본문 연결(B3)이 있어야 사실이다 — B3 는 병합됐다(결정 D-520에서 D-525). `LOCAL_OCR` 는 아직 꺼져 있고 켜기는 운영자 확인 뒤 별도 번호 요청으로 한다(켜기는 따로 승인).
# 저장에 관한 문구(감사 OCR-S1 I9, 결정 D-589): 확인 전 후보와 읽은 결과 목록은 저장하지 않고, 사용자가 맞아요로 확인해 초안에 넣은 글은 초안 본문이라 초안과 함께 저장된다 — 그대로 말한다.
# 거른 줄 문구(감사 OCR-S1 R4, 결정 D-589)는 입구 검사(`photo_manifest.check_text`)가 실제로 가리는 것만 말한다: 너무 긴 줄·눈에 보이지 않거나 빈칸 같은 글자·겹쳐 쌓였거나 홀로 붙은 결합 문자·주민등록번호·카드 번호·키 모양·태그나 `{{ }}` 표시(검증 SQ 권고 3 으로 보이지 않는 글자 둘을 더했다, 결정 D-593). 전화번호·이메일·주소 모양은 가리지 않는다(그래서 숫자 주의 한 줄이 있다).
# 저장 문구 셋(창 위 안내·읽은 글 안내·다시 만들기 확인창)은 모두 같은 말을 쓴다 — 읽은 결과 목록은 저장되지 않고 맞아요로 확인해 초안에 넣은 글은 초안과 함께 저장된다. '읽은 글'을 통째로 저장하지 않는다는 옛 한 줄짜리 말은 어디에도 두지 않는다(시험이 막는다, 검증 SQ 참고 7).
# 오류 문장 여섯은 오류 카탈로그(`errors/catalog.py`, `OCR_*`)의 사용자 문장과 한 글자도 같아야 한다 — 시험이 견준다.
PHOTO_OCR_T = {
    # 사진 정리 창 위의 안내(글자 읽기가 켜져 있을 때만)
    "pho_ocr_intro": "글자 읽기는 이 PC 안에서만 해요. 사진은 밖으로 나가지 않아요. 읽은 글은 틀릴 수 있어서, 확인한 줄만 초안에 쓰여요. 확인 전 후보와 읽은 결과 목록은 저장되지 않아요. 맞아요로 확인해 초안에 넣은 글은 초안과 함께 저장돼요.",
    # 사진 한 줄의 글자 읽기 칸 — 이름표·단추
    "pho_ocr_label": "사진 속 글자", "pho_ocr_hint": "이 PC 안에서만 읽어요",
    "pho_ocr_btn": "글자 읽기", "pho_ocr_btn_a11y": "사진 {n} 글자 읽기",
    "pho_ocr_again": "다시 읽기", "pho_ocr_again_a11y": "사진 {n} 글자 다시 읽기",
    "pho_ocr_bigger": "작은 글씨라면 더 크게 다시 읽기", "pho_ocr_bigger_a11y": "사진 {n} 글자를 더 크게 다시 읽기",
    "pho_ocr_cancel": "취소", "pho_ocr_cancel_a11y": "사진 {n} 글자 읽기 취소",
    # 상태 줄 — 기다림·준비·읽는 중(몇 초째)·오래 걸림·멈춤. 상태는 색만으로 알리지 않고 늘 글이 있다
    "pho_ocr_queued": "차례를 기다리는 중이에요(앞에 {n}장)", "pho_ocr_queued_soon": "곧 읽기를 시작해요", "pho_ocr_preparing": "글자 읽기를 준비하고 있어요. 처음 한 번은 몇 초 걸려요",
    "pho_ocr_reading": "사진 속 글자를 읽고 있어요 · {s}초", "pho_ocr_reading_a11y": "사진 속 글자를 읽고 있어요", "pho_ocr_slow": "PC 가 바쁘면 더 걸려요. 기다리거나 취소할 수 있어요",
    "pho_ocr_cancelled": "글자 읽기를 멈췄어요", "pho_ocr_status_a11y": "사진 {n} 글자 읽기 상태: {text}",
    # 읽은 글 — 제목줄(확인 전·확인한 줄 수)·안내·숫자 주의·거른 줄·줄 많음·없음
    "pho_ocr_title": "읽은 글 {n}줄 · 아직 확인 전이에요", "pho_ocr_summary": "읽은 글 {n}줄 중 확인 {k}줄",
    "pho_ocr_guide": "읽은 글은 틀릴 수 있어요. 사진과 견주어 맞는 줄에만 맞아요를 눌러 주세요. 누른 줄만 초안에 쓰여요. 확인 전 후보와 읽은 결과 목록은 저장되지 않아요. 맞아요로 확인해 초안에 넣은 글은 초안과 함께 저장돼요.",
    "pho_ocr_digits": "가격·날짜·전화번호 같은 숫자는 꼭 사진과 다시 견주어 주세요.",
    "pho_ocr_hidden": "읽은 글 중 {m}줄은 보여 드리지 않았어요(너무 길거나, 눈에 보이지 않는 글자가 섞여 있거나, 알아볼 수 없는 글자가 붙어 있거나, 주민등록번호·카드 번호·키처럼 보이거나, 태그 같은 표시가 들어 있어요).", "pho_ocr_more": "줄이 많아 처음 {limit}줄만 보여요.",
    "pho_ocr_none": "글자를 찾지 못했어요. 글자가 작거나 흐리거나 옆으로 누워 있으면 못 읽을 수 있어요. 직접 적어 주셔도 돼요.", "pho_ocr_all_removed": "읽은 글을 모두 뺐어요. 다시 읽거나 직접 적어 주세요.",
    # 읽은 글 한 줄 — 확인 전/확인함 글(테두리 모양과 함께)·접근 이름·고치기·빼기
    "pho_ocr_line_pending": "확인 전", "pho_ocr_line_done": "확인함", "pho_ocr_line_a11y": "사진 {n} 읽은 글 {total}줄 중 {m}번째, {state}",
    "pho_ocr_line_text_a11y": "사진 {n} 읽은 글 {m}번째 줄 글자", "pho_ocr_line_check_a11y": "사진 {n} 읽은 글 {m}번째 줄 맞아요",
    "pho_ocr_line_edit": "고치기", "pho_ocr_line_edit_a11y": "사진 {n} 읽은 글 {m}번째 줄 고치기", "pho_ocr_line_remove": "빼기", "pho_ocr_line_remove_a11y": "사진 {n} 읽은 글 {m}번째 줄 빼기",
    "pho_ocr_line_empty": "비워 둘 수 없어요. 줄을 없애려면 빼기를 눌러 주세요.", "pho_ocr_keys": "방향키로 줄을 옮기고, 스페이스로 맞아요를 켜고 끄고, 엔터나 F2 로 고치고, Delete 로 빼요.",
    "pho_ocr_list_a11y": "사진 {n} 읽은 글 {total}줄",
    # 목록 아래 단추와 확인 줄 — 모두 맞아요(두 단계)·합치기·되돌리기·다시 읽기 확인
    "pho_ocr_all": "읽은 글 모두 맞아요", "pho_ocr_all_a11y": "사진 {n} 읽은 글 모두 맞아요로 표시하기",
    "pho_ocr_all_ask": "읽은 글 {n}줄을 모두 맞아요로 표시할까요? 사진과 견주어 보셨는지 한 번만 더 확인해 주세요.", "pho_ocr_all_yes": "네, 모두 맞아요", "pho_ocr_all_yes_a11y": "사진 {n} 읽은 글 {k}줄을 모두 맞아요로 표시하기",
    "pho_ocr_all_no": "그만두기", "pho_ocr_all_no_a11y": "사진 {n} 모두 맞아요로 표시하지 않고 그만두기",
    "pho_ocr_merge": "아래 줄과 합치기", "pho_ocr_merge_a11y": "사진 {n} 읽은 글 {m}번째 줄을 아래 줄과 합치기",
    "pho_ocr_undo": "뺀 줄 되돌리기", "pho_ocr_undo_a11y": "사진 {n} 방금 뺀 줄 되돌리기", "pho_ocr_removed": "읽은 글에서 한 줄을 뺐어요.",
    "pho_ocr_reread_ask": "다시 읽으면 지금 읽은 글(고친 것·확인한 것 포함)이 바뀌어요. 다시 읽을까요?", "pho_ocr_reread_yes": "다시 읽기", "pho_ocr_reread_yes_a11y": "사진 {n} 지금 읽은 글을 새로 읽은 글로 바꾸며 다시 읽기",
    "pho_ocr_reread_no": "그만두기", "pho_ocr_reread_no_a11y": "사진 {n} 다시 읽지 않고 그만두기",
    "pho_ocr_confirm_busy": "글자를 읽는 중이라 끝난 뒤에 확인할 수 있어요.",
    # 오류 — 고정 문장(글·경로 없음). 여섯은 오류 카탈로그의 사용자 문장과 같고, 일곱째(`unavailable`)와 끈 뒤 한 줄(`off_note`)은 화면용이다
    "pho_ocr_err_failed": "글자 읽기를 하지 못했어요. 잠시 뒤 다시 해 보세요. 계속 안 되면 직접 적어 주세요.",
    "pho_ocr_err_timeout": "너무 오래 걸려서 멈췄어요. PC 가 바쁜 것 같아요. 다른 프로그램을 닫고 다시 해 보세요.",
    "pho_ocr_err_toobig": "사진이 너무 커서 글자를 읽을 수 없어요. 사진 크기를 줄여서 다시 넣어 주세요.",
    "pho_ocr_err_addon": "글자 읽기 도구 파일이 달라졌어요. 도구를 다시 풀어 주세요.",
    "pho_ocr_err_blocked": "이 PC 의 보안 프로그램이 글자 읽기 도구를 막은 것 같아요.",
    "pho_ocr_err_unexpected": "글자 읽기 도구가 예상 밖의 일을 해서 멈췄어요. 이번 실행에서는 글자 읽기를 끌게요.",
    "pho_ocr_err_unavailable": "글자 읽기를 쓸 수 없어요. 앱을 다시 열면 다시 쓸 수 있어요.",
    "pho_ocr_off_note": "계속 안 돼서 이번 실행에서는 글자 읽기를 껐어요. 앱을 다시 열면 다시 쓸 수 있어요. 직접 적어 주세요.",
    # 저장해 둔 초안을 열어 '다시 만들기' 를 할 때 — 읽은 글은 저장되지 않아서(설계 4-3) 저장해 둔 글에 있던 사진 속 글자 문단이 새 글에서 소리 없이 빠지지 않게 먼저 묻는다(D-517)
    "pho_ocr_regen_title": "사진 속 글자가 새 글에서 빠질 수 있어요 — 다시 만들까요?",
    "pho_ocr_regen_body": "저장해 둔 글에 사진 속 글자 문단이 들어 있었다면, 지금 확인한 글자가 없는 사진의 문단은 새 글에서 빠져요. 읽은 결과 목록은 저장되지 않아요. 넣으려면 먼저 사진 정리에서 그 사진의 글자를 다시 읽고 맞아요를 누른 뒤 사진을 다시 확인했어요로 해 주세요.",
    "pho_ocr_regen_more": "저장해 둔 글의 사진 속 글자 문단도 새 글에서 빠질 수 있어요. 읽은 결과 목록은 저장되지 않아서 지금은 확인한 글자가 없어요.",
    "pho_ocr_regen_ok": "그래도 다시 만들기",
}
PHOTO_T.update(PHOTO_OCR_T)

# 사진 → 글감(결정 D-1200) — ① 주제·레퍼런스의 `사진으로 글감 만들기` 카드·확인 창·상태·`확인 필요` 표시. 새 문구는 `pdr_*`·`pho_uncertain_*` 키로 이곳에 두고 같은 표(PHOTO_T)에 합친다.
PHOTO_DRAFT_T = {
    # 사진 → 글감(결정 D-1200) — ① 주제·레퍼런스의 `사진으로 글감 만들기` 카드·확인 창·상태·받은 결과 표시. 사진은 이 컴퓨터 안의 폴더로만 오가고 네트워크 호출은 없다
    "pdr_card_title": "사진으로 글감 만들기",
    "pdr_card_desc": "사진 여러 장과 제목을 주면 크루가 초안과 사진 배치·캡션을 만들어요. 관심 주제를 등록하지 않아도 사진과 제목만으로 시작할 수 있고, 사진은 이 컴퓨터 안에서만 써요.",
    "pdr_card_a11y": "사진으로 글감 만들기 — 사진과 제목으로 초안을 부탁하는 카드",
    "pdr_card_note": "사진은 이 컴퓨터 안의 폴더로만 보내요. 크루가 깨어 있을 때 처리해요.",
    "pdr_btn": "사진으로 글감 만들기", "pdr_btn_again": "다시 요청",
    "pdr_btn_a11y": "사진으로 글감 만들기 — 사진과 제목을 고르는 창", "pdr_again_a11y": "사진으로 글감 다시 요청 — 사진과 제목을 고르는 창",
    "pdr_cancel_request": "요청 그만두기", "pdr_cancel_request_a11y": "보낸 사진 글감 요청 그만두기",
    "pdr_close_btn": "닫기", "pdr_close_a11y": "시간이 지난 사진 글감 요청 상태 닫기",
    "pdr_state_a11y": "사진 글감 요청 상태: {text}",
    "pdr_queued": "크루에 글감을 부탁했어요 · 기다리는 중", "pdr_in_progress": "크루가 글감을 쓰고 있어요",
    "pdr_completed": "크루가 사진 {n}장으로 글감을 만들었어요 · 사진 정리에 넣었어요", "pdr_completed_partial": "크루가 사진 {n}장으로 글감을 만들었어요 · {m}장은 넣지 못했어요",
    "pdr_confirm_wait": "받은 글감이 있어요 · 초안을 바꿀지 정해 주세요",
    "pdr_failed": "글감을 만들지 못했어요 · 다시 요청할 수 있어요", "pdr_timeout": "시간이 지났어요 · 크루가 켜져 있는지 확인한 뒤 다시 요청해 주세요",
    "pdr_unverified": "받은 결과를 확인할 수 없어 불러오지 않았어요", "pdr_send_failed": "사진 글감 요청을 보내지 못했어요 · 다시 시도할 수 있어요",
    "pdr_waiting_why": "요청을 기다리는 중이에요", "pdr_cancelled_notice": "요청을 그만뒀어요",
    "pdr_missing_notice": "사진 {numbers}를 넣지 못했어요 · 사진 정리에서 확인해 주세요", "pdr_discard_notice": "지금 초안을 그대로 뒀어요",
    "pdr_dialog_title": "사진으로 글감 만들기",
    "pdr_intro": "사진과 제목을 이 컴퓨터 안의 요청 폴더에 적어 크루에 맡겨요. 밖으로 보내지 않아요.",
    "pdr_rule_style": "말투 참고 글은 문체·형식만 참고하고, 내용·사실은 복사하지 않도록 요청해요",
    "pdr_rule_truth": "사진에 없는 사실은 지어내지 않고, 확실하지 않은 물건은 '확인 필요'로 표시해요",
    "pdr_photos_title": "사진 고르기 (1~8장)",
    "pdr_photos_note": "고른 차례가 그대로 사진 순서가 돼요. ↑·↓로 순서를 바꾸고 필요 없는 사진은 뺄 수 있어요.",
    "pdr_photos_pick": "사진 고르기", "pdr_photos_pick_a11y": "사진 파일 고르기 — JPG·PNG·WebP 사진을 8장까지",
    "pdr_photos_empty": "아직 고른 사진이 없어요.", "pdr_photos_count": "고른 사진: {n}장 (최대 8장)", "pdr_photos_full": "사진은 8장까지만 고를 수 있어요.",
    "pdr_photo_row_a11y": "{n}번째 사진 {name}",
    "pdr_up": "↑", "pdr_up_a11y": "{n}번째 사진을 위로 옮기기", "pdr_down": "↓", "pdr_down_a11y": "{n}번째 사진을 아래로 옮기기",
    "pdr_remove": "빼기", "pdr_remove_a11y": "{n}번째 사진 빼기",
    "pdr_rejected_title": "넣지 못한 사진", "pdr_rejected_row": "{name} — {reason}",
    "pdr_photos_need": "사진을 1장 이상 고르고 제목을 적어 주세요",
    "pdr_title_label": "제목 (필수)", "pdr_title_a11y": "글 제목 — 80자까지", "pdr_title_placeholder": "예: 아이랑 동네 도서관 다녀온 날", "pdr_title_count": "{n}/80자",
    "pdr_memo_label": "메모 (선택)", "pdr_memo_a11y": "오늘 있었던 일을 적는 메모 — 300자, 두 줄까지",
    "pdr_memo_hint": "오늘 있었던 일을 한두 줄 적으면 개인사를 보완해요. 비워도 돼요.", "pdr_memo_count": "{n}/300자",
    "pdr_refs_title": "말투 참고 (선택, 최대 2편)",
    "pdr_refs_note": "문체와 형식 참고로만 쓰고 내용은 옮기지 않아요. 본문이 긴 글은 앞 4,000자까지만 보내요.",
    "pdr_refs_empty": "말투 참고로 쓸 글이 없어요 — 참고 글 보관함에 본문을 올려 두면 골라 보낼 수 있어요.",
    "pdr_refs_fixed_note": "주소만 있는 고정 레퍼런스는 말투 참고로 보낼 수 없어요 — 참고 글 보관함에 본문을 올려 주세요.",
    "pdr_refs_full": "말투 참고 글은 최대 2편까지 고를 수 있어요.", "pdr_ref_a11y": "말투 참고 글로 고르기: {title}",
    "pdr_ok": "요청 보내기", "pdr_cancel": "그만두기",
    "pdr_overwrite_title": "초안을 바꿀까요?", "pdr_overwrite_body": "지금 초안을 이 내용으로 바꿀까요?", "pdr_overwrite_ok": "바꾸기", "pdr_overwrite_cancel": "취소",
    # 사진 정리·사진 카드의 `확인 필요` 표시(오독 우려 사진) — 사진 정보 14칸에는 저장하지 않고 메모리에만 둔다
    "pho_card_uncertain": "확인 필요 {n}장 · 캡션과 대체 글을 확인해 주세요",
    "pho_card_uncertain_a11y": "확인 필요 {n}장 — 캡션과 대체 글을 확인해 주세요",
    "pho_uncertain_badge": "확인 필요", "pho_uncertain_reason": "확인 필요 — {reason}", "pho_uncertain_alt": "대체 글: {alt}",
    "pho_uncertain_a11y": "사진 {n}번 확인 필요 — {reason}",
}
PHOTO_T.update(PHOTO_DRAFT_T)

