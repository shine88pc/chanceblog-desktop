"""글 검토의 진행 안내(FLOW 갈래, 결정 D-1080 이후)의 문구 — `ui/core/text.py` 의 `T` 에 합쳐진다. 쉬운 한국어 해요체이고, 영문 오류 코드·개발자 낱말·결과를 약속하는 표현은 쓰지 않는다(시험이 모든 글에 대어 본다).

이 파일의 글은 **세 곳**에서 쓴다: ① 글 상세 위의 고정 줄(단계 이름·다음 할 일 한 줄) ② 글 목록 카드의 '다음 할 일' 구절 ③ 검토 카드 안의 상태별 고정 안내(`flow_after_*`)와 알림의 월드별 다른 문장.
단추 이름은 여기서 다시 쓰지 않는다 — 고정 줄의 단추는 **이미 있는 단추의 글자 그대로**(검토 카드·Pages 구역·복사 패키지 카드의 단추)를 가져오고, 문장 안에서 단추를 부를 때만 같은 글자를 따옴표로 적는다(시험이 이름을 실제 글 표와 견준다).
"""
from __future__ import annotations

FLOW_T = {
    # ---- 단계 이름 — 진행 줄에 보이는 짧은 낱말(플랫폼마다 단계가 다르다: Pages 여섯·Blogger 다섯·네이버 다섯) ----
    "flow_stage_imported": "가져옴", "flow_stage_review": "검토", "flow_stage_approve": "승인", "flow_stage_upload": "올림", "flow_stage_merge": "병합", "flow_stage_public": "공개",
    "flow_stage_draft": "초안 저장", "flow_stage_public_out": "공개(앱 밖)", "flow_stage_copy": "복사", "flow_stage_published_out": "발행(앱 밖)",
    "flow_stage_done_a11y": "{stage}, 끝났어요", "flow_stage_now_a11y": "{stage}, 지금 단계예요", "flow_stage_todo_a11y": "{stage}, 아직이에요", "flow_stage_out_a11y": "{stage}, 앱 밖에서 직접 해요",
    "flow_stage_all_done": "모두 끝남",
    "flow_mark_done": "✓", "flow_mark_now": "●", "flow_mark_todo": "○",      # 단계 이름 앞의 모양 — 색만으로 끝남·지금·아직을 알리지 않는다(글자 모양이 다르고 읽기용 이름도 다르다)
    # ---- 고정 줄의 틀 ----
    "flow_next_label": "다음 할 일", "flow_stages_a11y": "{channel} 진행 단계", "flow_bar_a11y": "진행 안내. {channel}, {stage} 단계. {next}",
    "flow_bar_busy": "다른 일을 하는 중이라 지금은 누를 수 없어요.", "flow_bar_go_a11y": "{name}. 아래 해당 단추로 이동해요",
    # ---- 다음 할 일 한 줄 — 검토 전후(Pages·네이버 공통) ----
    "flow_next_review_start": "먼저 '검토 시작' 을 눌러 주세요. 검사 결과를 읽은 뒤에 승인해요.",
    "flow_next_review_running": "지금 검사하는 중이에요. 끝나면 결과를 읽어 주세요.",
    "flow_next_review_lost": "이 앱을 연 뒤의 검토 결과가 아직 없어요. '다시 검토' 로 결과를 먼저 받아 주세요.",
    "flow_next_review_stale": "글이 바뀌었어요. '다시 검토' 로 새 결과를 받아 주세요.",
    "flow_next_approve": "검토 결과를 읽고 괜찮으면 '승인하기' 를 눌러 주세요. 확인 창이 먼저 떠요.",
    "flow_next_similarity": "두 블로그 글이 많이 비슷해요. 다르게 고쳐도 되고, 알고도 승인하려면 '그래도 승인하기' 를 눌러 주세요.",
    "flow_next_blocked_fix": "막힌 항목이 있어요. '이 글 고치기' 로 고친 뒤 다시 검토해 주세요.",
    "flow_next_blocked": "막힌 항목이 있어요. 아래 검토 결과의 안내를 먼저 읽어 주세요.",
    "flow_next_profile": "이 네이버 블로그가 아직 등록되지 않았어요. 등록 없이도 기본값으로 검토하고 복사용 글을 받을 수 있어요. 아래 검토 단추를 눌러 주세요.",
    "flow_go_blogs": "블로그 관리로 가기", "flow_go_blogs_a11y": "블로그 관리 화면으로 가기",
    "flow_next_failed": "이 글은 실패 상태예요. 다시 하려면 '다시 검토' 로 처음부터 해 주세요.",
    "flow_next_editing": "글을 고치는 중이에요. 저장하거나 취소하면 다음 할 일을 알려 드려요.",
    # ---- 다음 할 일 한 줄 — GitHub Pages ----
    "flow_next_publish": "승인했어요. 'GitHub 에 올리기' 를 눌러 새 가지에 올려 주세요. 올리기 전에 한 번 더 물어요.",
    "flow_next_publish_off": "승인까지 끝났어요. 이 버전에서는 GitHub 에 올리는 기능이 꺼져 있어요.",
    "flow_next_connect": "GitHub 에 올리려면 먼저 설정에서 저장소 폴더를 연결해 주세요. 글은 이 PC 에 그대로 저장돼 있어요.",
    "flow_next_reading": "연결 정보를 읽는 중이에요. 잠시 뒤에 눌러 주세요.",
    "flow_next_limit": "병합을 기다리는 글이 이미 3개예요. 먼저 병합하거나 '병합하지 않기로 했어요' 로 정리해 주세요.",
    "flow_next_merge": "GitHub 에서 합친 뒤 '병합했는지 확인' 을 눌러 주세요. 아직 안 합쳤다면 GitHub 에서 먼저 합쳐 주세요.",
    "flow_next_merge_off": "병합을 기다리는 중이에요. 이 버전에서는 병합 확인이 꺼져 있어서 GitHub 에서 직접 확인해 주세요.",
    "flow_next_deploy": "병합을 확인했어요. '공개 주소 확인' 을 눌러 글이 열리는지 봐 주세요.",
    "flow_next_deploy_off": "병합을 확인했어요. 이 버전에서는 공개 주소 확인이 꺼져 있어서 브라우저로 직접 확인해 주세요.",
    "flow_next_published": "공개됐어요. 더 할 일이 없어요.",
    "flow_next_legacy": "옛 방식으로 이 PC 에만 기록된 글이에요. '이 PC 의 기록만 되돌리기' 로 정리한 뒤 다시 검토해 주세요.",
    "flow_next_legacy_off": "옛 방식으로 이 PC 에만 기록된 글이에요. 이 버전에서는 정리 기능이 꺼져 있어요.",
    # ---- 다음 할 일 한 줄 — 네이버 ----
    "flow_next_copy": "'전체 복사' 로 글을 복사해 네이버 글쓰기 화면에 붙여 넣은 뒤, '복사했어요' 를 눌러 주세요.",
    "flow_next_copy_missing": "복사용 패키지를 읽지 못했어요. 아래 '다시 시도' 를 눌러 주세요.",
    "flow_next_record": "네이버에서 직접 발행한 뒤 '발행 주소 기록' 을 눌러 글 주소를 적어 주세요.",
    "flow_next_naver_done": "직접 발행을 마쳤어요. 더 할 일이 없어요.",
    # ---- 다음 할 일 한 줄 — Blogger(단추는 아래 'Blogger 초안' 카드에 있어서 그 단추로 데려가요) ----
    "flow_next_bg_review": "아래 'Blogger 초안' 카드에서 'Blogger 용으로 검토 시작' 을 눌러 주세요.",
    "flow_next_bg_lost": "이 앱을 연 뒤의 검토 결과가 아직 없어요. 아래 카드에서 '다시 검토' 로 결과를 먼저 받아 주세요.",
    "flow_next_bg_stale": "검토한 뒤 글이 바뀌었어요. 아래 카드에서 '다시 검토' 해 주세요.",
    "flow_next_bg_approve": "아래 카드에서 검토 결과를 읽고 괜찮으면 '승인하기' 를 눌러 주세요.",
    "flow_next_bg_blocked": "승인이 막혀 있어요. 아래 카드의 안내대로 고친 뒤 '다시 검토' 해 주세요.",
    "flow_next_bg_save": "승인했어요. 아래 카드에서 'Blogger 에 초안으로 저장' 을 눌러 주세요. 저장하기 전에 한 번 더 물어요.",
    "flow_next_bg_save_off": "승인까지 끝났어요. 이 버전에서는 Blogger 로 글을 보내는 기능이 꺼져 있어요.",
    "flow_next_bg_save_blog_id": "승인했어요. 블로그 번호가 아직 없어요. 블로그 관리에서 블로그 번호 칸에 번호를 넣어 주세요.",
    "flow_next_bg_save_check": "승인했어요. 저장하려면 먼저 설정의 Blogger 카드에서 '연결 확인' 을 눌러 주세요.",
    "flow_next_bg_saved": "Blogger 에 초안으로 저장했어요. 공개는 Blogger 에서 직접 해 주세요. 이 앱은 공개하지 않아요.",
    "flow_next_bg_done": "직접 공개를 마쳤어요. 더 할 일이 없어요.",
    "flow_next_bg_failed": "이 글은 실패 상태예요. 아래 카드에서 '다시 검토' 로 처음부터 해 주세요.",
    # ---- 글 목록 카드의 '다음 할 일' 구절(짧게) ----
    "flow_row_review": "검토 시작", "flow_row_approve": "결과 읽고 승인하기", "flow_row_publish": "GitHub 에 올리기", "flow_row_merge": "병합 확인", "flow_row_deploy": "공개 주소 확인",
    "flow_row_legacy": "기록 되돌리기", "flow_row_copy": "복사해서 붙여 넣기", "flow_row_record": "발행 주소 기록", "flow_row_failed": "다시 검토", "flow_row_done": "할 일 없음", "flow_row_off": "없음(기능이 꺼져 있어요)",
    "flow_row_next": "다음 할 일: {phrase}", "flow_row_next_more": "다음 할 일: {phrase} 외 {n}곳",
    # ---- 검토 카드 안의 상태별 고정 안내 — 그 상태에서 참인 문장만(낡은 '이 단계의 글은 이 앱이 더 바꾸지 않아요' 를 대신한다) ----
    "flow_after_committed": "이 카드에서는 더 할 일이 없어요. 아래 ‘GitHub Pages 로 올리기’ 에서 이 PC 의 기록을 정리해 주세요.",
    "flow_after_merge_pending": "올린 글이에요. 이 카드에서는 더 할 일이 없어요. 아래 ‘GitHub Pages 로 올리기’ 에서 병합을 확인해 주세요.",
    "flow_after_pushed": "병합까지 끝난 글이에요. 이 카드에서는 더 할 일이 없어요. 아래 ‘GitHub Pages 로 올리기’ 에서 공개 주소를 확인해 주세요.",
    "flow_after_off": "이 카드에서는 더 할 일이 없어요. 이 버전에서는 GitHub 에 올리거나 확인하는 기능이 꺼져 있어요.",
    "flow_after_pushed_off": "병합까지 끝난 글이에요. 이 버전에서는 공개 주소 확인이 꺼져 있어서 브라우저로 직접 확인해 주세요.",
    "flow_after_published": "이 글은 공개됐어요. 이 앱은 더 바꾸지 않아요.",
    "flow_after_failed": "이 글은 실패 상태예요. 다시 하려면 아래 '다시 검토' 로 처음부터 해 주세요.",
    "flow_after_other": "이 카드에서는 더 바꿀 수 없는 상태예요.",
    "flow_res_none_again": "아직 이 글의 검토 결과가 없어요. '다시 검토' 를 누르면 검사하고 결과를 보여 드려요.",
    "flow_res_none_later": "이 글은 이미 다음 단계에 있어서 검토 결과를 따로 보여 드리지 않아요.",                    # 검토 단추가 없는 상태(올림·병합·공개·복사함·직접 발행함·옛 기록)의 결과 카드 — 없는 단추를 누르라고 하지 않는다
    # ---- 알림 — 열린 스위치(월드)에 따라 단추가 없을 때의 다른 문장 ----
    "flow_notice_merge_done_off": "병합을 확인했어요 — 내용이 승인한 글과 한 글자도 다르지 않아요. 이 버전에서는 공개 주소 확인이 꺼져 있어서 브라우저로 직접 확인해 주세요.",
    "flow_notice_review_blocked": "검사를 마쳤어요. 막힌 항목이 있어요. 검토 결과를 읽어 주세요.",         # 막힘이 있는 결과 앞에서는 '결과를 읽은 뒤 승인할 수 있어요' 대신 이 문장 — 고정 줄이 '막힌 항목이 있어요' 를 말할 때 윗 알림만 승인할 수 있다고 하던 틈
    # ---- 진행 줄 — 정리하는 일의 진행 문구(옛 문구는 '병합했는지 읽는 중' 을 정리하는 일에도 썼다) ----
    "flow_working_abandon": "병합하지 않기로 하고 정리하는 중이에요…", "flow_working_legacy": "이 PC 의 기록을 되돌리는 중이에요…",
    # ---- 막다른 길 정리(U-10·U-16) — 홈 추천 상세의 `이 주제로 초안 만들기`(주제 후보의 같은 길)·발행 기록 줄의 `글 열기`(글 검토의 `이어서 보기` 와 같은 길)·위 로고 ----
    "flow_drawer_make": "이 주제로 초안 만들기", "flow_drawer_make_a11y": "이 주제로 초안 만들기. 주제 후보의 ‘이 주제로 만들기’ 와 같은 길이에요",
    "flow_drawer_make_tip": "이 주제로 초안 화면을 열고 초안을 만들어요. 저장은 하지 않아요.",
    "flow_drawer_gone": "이 주제는 주제 후보 목록에서 찾지 못했어요. 주제 후보 화면에서 다시 골라 주세요.",
    "flow_drawer_load_failed": "주제 후보를 읽지 못했어요. 주제 후보 화면에서 다시 시도해 주세요.",
    "flow_hist_open": "글 열기", "flow_hist_open_a11y": "‘{name}’ 글 열기. 글 검토에서 이 글의 상세를 열어요",
    "flow_hist_open_gone": "그 글은 글 검토 목록에서 찾지 못했어요. 글이 지워졌거나 목록을 읽지 못했을 수 있어요.",
    "flow_logo_tip": "홈으로 가요",
}
