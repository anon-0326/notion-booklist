import os
import requests
import streamlit as st

# 1. 페이지 설정 (노션 임베드 위젯 최적화)
st.set_page_config(page_title="노션 도서 검색 위젯", layout="centered")

st.markdown("""
    <style>
        #MainMenu, footer, header {visibility: hidden;}
        .block-container {padding-top: 1rem; padding-bottom: 1rem;}
    </style>
""", unsafe_allow_html=True)

# 2. 환경 변수(Secrets) 로드
KAKAO_REST_API_KEY = st.secrets.get("KAKAO_REST_API_KEY", os.getenv("KAKAO_REST_API_KEY"))
NOTION_TOKEN = st.secrets.get("NOTION_TOKEN", os.getenv("NOTION_TOKEN"))
NOTION_DB_ID = st.secrets.get("NOTION_DB_ID", os.getenv("NOTION_DB_ID"))

# 사용자가 선택할 분야 옵션 (노션 DB의 '분야' 옵션과 동일하게 수정해서 사용하세요)
CATEGORY_OPTIONS = [
    "예술", "자연과학", "사회과학", "에세이", "시", "소설"
]


# 3. 카카오 도서 검색 함수
def search_kakao_books(query: str):
    url = "https://dapi.kakao.com/v3/search/book"
    headers = {"Authorization": f"KakaoAK {KAKAO_REST_API_KEY}"}
    params = {
        "query": query,
        "size": 20
    }
    res = requests.get(url, headers=headers, params=params, timeout=10)
    res.raise_for_status()
    return res.json().get("documents", [])


# 4. 노션 페이지 생성 함수
def create_notion_page(book: dict, selected_categories: list[str]):
    author = ", ".join(book.get("authors", []))
    translator = ", ".join(book.get("translators", []))
    raw_isbn = book.get("isbn", "").strip()
    isbn_list = raw_isbn.split()
    isbn_for_link = next((code for code in isbn_list if len(code) == 13), isbn_list[-1] if isbn_list else "")

    kyobo_url = (
        f"https://search.kyobobook.co.kr/search?keyword={isbn_for_link}&gbCode=TOT&target=total"
        if isbn_for_link else None
    )

    # 노션 'isbn' 컬럼용: 쉼표로 구분하여 연결 (예: "8937460440, 9788937460449")
    isbn_formatted = ", ".join(isbn_list)

    # 출판년도 추출 (예: "2024-05-10T00:00:00.000+09:00" -> 2024)
    pub_date = book.get("datetime", "")
    pub_year = int(pub_date[:4]) if len(pub_date) >= 4 and pub_date[:4].isdigit() else None

    thumbnail_url = book.get("thumbnail", "")

    properties = {
        "제목": {"title": [{"text": {"content": book.get("title", "")}}]},
        "저자": {"rich_text": [{"text": {"content": author}}]},
        "번역가": {"rich_text": [{"text": {"content": translator}}]},
        "출판사": {"rich_text": [{"text": {"content": book.get("publisher", "")}}]},
        # '년도' 속성은 빈 셀로 유지하기 위해 전송하지 않음
        "분야": {"multi_select": [{"name": cat} for cat in selected_categories]},
        "표지": {
            "files": [
                {
                    "name": "표지",
                    "type": "external",
                    "external": {"url": thumbnail_url}
                }
            ] if thumbnail_url else []
        },
        #"책 정보 링크": {"url": book.get("url") or None},
        "ISBN": {"rich_text": [{"text": {"content": isbn_formatted}}]},
        "책 정보 링크": {"url": kyobo_url}

    }

    if pub_year is not None:
        properties["출판년도"] = {"number": pub_year}

    payload = {
        "parent": {"database_id": NOTION_DB_ID},
        "properties": properties
    }

    # 페이지 상단 커버 이미지도 썸네일과 동일하게 연결
    if thumbnail_url:
        payload["cover"] = {"type": "external", "external": {"url": thumbnail_url}}

    headers = {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Content-Type": "application/json",
        "Notion-Version": "2022-06-28"
    }

    res = requests.post("https://api.notion.com/v1/pages", json=payload, headers=headers, timeout=10)
    return res.status_code == 200, res.text


# 5. 화면 UI 구성
if "search_results" not in st.session_state:
    st.session_state.search_results = []

with st.form("search_form", clear_on_submit=False):
    col1, col2 = st.columns([4, 1])
    with col1:
        query = st.text_input(
            "도서 검색",
            placeholder="책 제목, 작가명, 출판사, ISBN 입력...",
            label_visibility="collapsed"
        )
    with col2:
        submitted = st.form_submit_button("검색", use_container_width=True)

if submitted and query.strip():
    with st.spinner("도서를 검색하는 중..."):
        try:
            st.session_state.search_results = search_kakao_books(query.strip())
            if not st.session_state.search_results:
                st.info("검색 결과가 없습니다.")
        except Exception as e:
            st.error(f"검색 중 오류가 발생했습니다: {e}")

# 검색 결과 리스트 출력
for idx, book in enumerate(st.session_state.search_results):
    with st.container(border=True):
        c1, c2, c3 = st.columns([1, 3.5, 1.5], vertical_alignment="center")
        with c1:
            if book.get("thumbnail"):
                st.image(book["thumbnail"], width=55)
        with c2:
            authors_str = ", ".join(book.get("authors", []))
            translators_str = ", ".join(book.get("translators", []))
            meta_people = f"{authors_str} (지음)" if authors_str else ""
            if translators_str:
                meta_people += f" · {translators_str} (옮김)"

            st.markdown(f"**{book.get('title', '')}**")
            st.caption(f"{meta_people} · {book.get('publisher', '')} ({book.get('datetime', '')[:4]})")

            # 사용자가 직접 선택할 분야 드롭다운
            selected_cats = st.multiselect(
                "분야 선택",
                options=CATEGORY_OPTIONS,
                key=f"cat_{idx}_{book.get('isbn', idx)}",
                placeholder="분야를 선택하세요 (복수 선택 가능)",
                label_visibility="collapsed"
            )
        with c3:
            if st.button("노션에 추가", key=f"add_{idx}_{book.get('isbn', idx)}", use_container_width=True):
                with st.spinner("저장 중..."):
                    success, msg = create_notion_page(book, selected_cats)
                    if success:
                        st.toast(f"'{book.get('title')}' 추가 완료!", icon="✅")
                        st.success("완료")
                    else:
                        st.error("저장 실패")
                        st.code(msg)
