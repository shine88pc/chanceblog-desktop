"""블로그 주소 해석기(`blog_address.py`)의 문구 — UXREG-A 2-1(결정 D-1150 이후). `text.py` 의 `T.update(BLOG_ADDRESS_T)` 한 줄로 `T` 에 합쳐 있다.

쉬운 한국어(해요체)로 썼고, 결과를 약속하는 표현(`FORBIDDEN`)·영문 오류 코드·개발 용어는 쓰지 않는다. **무엇이 틀렸는지 한 문장 + 어떻게 하면 되는지**를 함께 쓴다.
이 파일에는 사용자가 붙여 넣은 주소·호스트·번호가 없고, 문장에 들어가는 `{…}` 자리는 `wrong_kind` 의 둘(`found`·`wanted` — 아래 `blogaddr_kind_*` 고정 이름)뿐이다.
이유 이름표(`blogaddr_problem_<이름>`)와 알림 이름표(`blogaddr_notice_<이름>`)는 `safe_host.PROBLEMS`·`NOTICES` 와 `blog_address.EXTRA_PROBLEMS` 와 하나씩 짝이다 — 시험이 전수로 견준다.
"""
from __future__ import annotations

BLOG_ADDRESS_T = {
    # 종류 이름 — `wrong_kind` 문장의 `{found}`·`{wanted}` 에만 들어간다
    "blogaddr_kind_blogger": "Blogger 블로그",
    "blogaddr_kind_github": "GitHub Pages",
    "blogaddr_kind_naver": "네이버 블로그",
    "blogaddr_kind_unknown": "다른 종류",
    # 읽을 수 없는 이유 — 공통(주소 모양·호스트)
    "blogaddr_problem_empty": "주소를 아직 쓰지 않았어요. 블로그 주소를 붙여 넣어 주세요.",
    "blogaddr_problem_too_long": "주소가 너무 길어요(500자까지 받아요). 브라우저 주소창에 보이는 주소만 복사해서 붙여 넣어 주세요.",
    "blogaddr_problem_control": "주소에 눈에 보이지 않는 글자가 섞여 있어요. 브라우저 주소창에서 주소를 다시 복사해서 붙여 넣어 주세요.",
    "blogaddr_problem_scheme": "웹 블로그 주소가 아니에요. 브라우저 주소창에 보이는 https 로 시작하는 주소를 붙여 넣어 주세요.",
    "blogaddr_problem_no_host": "주소에서 사이트 이름을 찾지 못했어요. 브라우저 주소창에서 주소를 통째로 복사해서 붙여 넣어 주세요.",
    "blogaddr_problem_userinfo": "주소 안에 사용자 이름이나 비밀번호처럼 보이는 부분(@)이 있어요. 그 부분을 뺀 블로그 주소만 붙여 넣어 주세요.",
    "blogaddr_problem_port": "주소 끝에 포트 번호(콜론과 숫자)가 붙어 있어요. 블로그 주소에는 보통 없어요. 번호를 뺀 주소를 붙여 넣어 주세요.",
    "blogaddr_problem_ip": "숫자로만 된 주소(IP)는 쓸 수 없어요. 블로그 이름이 들어간 주소를 붙여 넣어 주세요.",
    "blogaddr_problem_local": "이 컴퓨터나 회사 안에서만 열리는 주소 같아요. 인터넷에 공개된 블로그 주소를 붙여 넣어 주세요.",
    "blogaddr_problem_no_dot": "인터넷 주소 모양이 아니에요(예: 이름.blogspot.com). 브라우저 주소창에서 주소를 통째로 복사해서 붙여 넣어 주세요.",
    "blogaddr_problem_non_ascii": "한글이나 특수 문자가 든 사이트 이름은 아직 받지 못해요. 영문으로 된 주소(예: 이름.blogspot.com)를 붙여 넣어 주세요.",
    "blogaddr_problem_bad_host": "사이트 이름 부분의 모양이 맞지 않아요. 브라우저 주소창에서 주소를 다시 복사해서 붙여 넣어 주세요.",
    "blogaddr_problem_confusing": "주소의 앞부분과 뒷부분이 서로 다르게 읽혀서 쓰지 않았어요. 브라우저 주소창에서 주소를 다시 복사해서 붙여 넣어 주세요.",
    # 읽을 수 없는 이유 — 종류를 알고 난 뒤
    "blogaddr_problem_wrong_kind": "이 주소는 {found} 주소 같아요(지금 고른 종류: {wanted}). 종류를 다시 고르거나, 고른 종류의 주소를 붙여 넣어 주세요.",
    "blogaddr_problem_blogger_page": "Blogger 관리 화면 주소에서 블로그 번호를 찾지 못했어요. 블로그를 열었을 때 주소창에 보이는 주소(…/blog/posts/숫자)나 블로그 공개 주소(이름.blogspot.com)를 붙여 넣어 주세요.",
    "blogaddr_problem_blogspot_shape": "blogspot 주소는 이름.blogspot.com 모양이어야 해요. 이름 앞뒤에 다른 글이 붙어 있으면 그 부분을 빼 주세요.",
    "blogaddr_problem_pages_shape": "GitHub 주소에서 소유자와 저장소 이름을 찾지 못했어요. github.com/소유자/저장소 나 소유자.github.io 모양으로 붙여 넣어 주세요.",
    "blogaddr_problem_naver_shape": "네이버 블로그 주소에서 아이디를 찾지 못했어요. blog.naver.com/아이디 모양의 주소를 붙여 넣어 주세요.",
    # 알림 — 주소를 읽기는 했고, 앱이 한 일을 한 줄로 알린다
    "blogaddr_notice_multiple": "글이 여러 덩이라서 주소처럼 보이는 덩이 하나만 썼어요.",
    "blogaddr_notice_http_upgraded": "http 로 시작하는 주소라서 https 로 바꿔 읽었어요.",
    "blogaddr_notice_scheme_added": "주소가 https 로 시작하지 않아서 앞에 붙여서 읽었어요.",
    "blogaddr_notice_path_dropped": "블로그를 찾는 데는 사이트 이름만 쓰고, 뒤에 붙은 글 경로는 쓰지 않았어요.",
    "blogaddr_notice_draft_host": "draft.blogger.com 주소라서 blogger.com 주소로 바꿔 읽었어요.",
}
