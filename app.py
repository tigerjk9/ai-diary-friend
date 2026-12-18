# -*- coding: utf-8 -*-
# 위 라인은 파일 최상단에 추가하여 UTF-8 인코딩을 명시하는 것이 좋습니다.
# 또는, 파일을 저장할 때 반드시 UTF-8 인코딩으로 저장해주세요.

import streamlit as st
import altair as alt
import pandas as pd
import openai
from openai import OpenAI # OpenAI 임포트
import os
import re
import sys
import html
import inspect
from datetime import datetime
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

# .env 파일에서 환경 변수 로드
load_dotenv()

# --- 초기 설정 ---
# OpenAI API 키 환경 변수
OPENAI_API_KEY_FROM_ENV = os.getenv('OPENAI_API_KEY')
# 사용할 모델 (환경 변수 OPENAI_MODEL로 바꿀 수 있어요)
MODEL = os.getenv("OPENAI_MODEL", "gpt-4")
KST = ZoneInfo("Asia/Seoul")
DIARY_MAX_CHARS = 2000
CHAT_MAX_CHARS = 500
# 차트를 화면 너비에 맞춰요: Streamlit 1.51 이상은 width="stretch",
# 그보다 낮은 버전(Python 3.9에서 설치되는 1.50 이하)은 use_container_width=True
CHART_STRETCH = ({"width": "stretch"} if "width" in inspect.signature(st.altair_chart).parameters
                 else {"use_container_width": True})

# 힘든 마음이 보일 때 보여 줄 안내 (고정 문구)
SAFETY_NOTICE = ("혼자 힘들어하지 않아도 돼요. 믿을 수 있는 어른(선생님, 보호자)에게 이야기해 보거나, "
                 "청소년상담전화 1388, 자살예방상담전화 109(24시간)에 전화하면 도움을 받을 수 있어요.")
# 위험 표현 (자살골·자살률·자해 예방/방지 교육 같은 낱말은 빼요)
# 놓치는 것이 더 위험하므로, 애매하면 안내를 보여 주는 쪽으로 정해요 ('죽고 싶지 않아'도 안내해요)
SELF_HARM_PATTERN = re.compile(
    r"죽고\s*(?:만\s*)?싶|죽을래|죽어\s*버(?:릴|리고\s*싶)|죽는\s*(?:게|것이|편이)\s*(?:나아|낫)|죽었으면\s*좋겠|죽어야겠"
    r"|살기\s*(?:가\s*)?싫|사는\s*(?:게|것이)\s*싫|살고\s*싶지\s*(?:가|도|는)?\s*(?:않|안)|살고\s*싶은\s*마음\s*(?:이|도|은)?\s*없"
    r"|(?:살아\s*갈|(?<![을를])(?<![을를]\s)살)\s*이유\s*(?:가|도)?\s*없|태어나지\s*말"
    r"|사라지고\s*싶|없어지고\s*싶|뛰어\s*내(?:리|릴|렸|려)|목숨\s*(?:을|를)?\s*끊|삶\s*(?:을)?\s*끝내고\s*싶|다\s*끝내고\s*싶"
    r"|끝내\s*버리고\s*싶|손목\s*(?:을|를)?\s*(?:긋|그었|그어)|목\s*을\s*매|약\s*을\s*(?:한꺼번에|다|많이)\s*먹"
    r"|극단적\s*(?:인\s*)?선택(?!\s*(?:을\s*)?(?:예방|방지))"
    r"|자살(?!골|률|\s*(?:을\s*)?(?:예방|방지))|자해(?!\s*(?:를\s*)?(?:예방|방지))"
    r"|kill\s+myself|wann?a\s+die|want(?:s|ed)?\s+to\s+die|end\s+my\s+life|suicid(?:e|al)(?!\s+prevention)"
    r"|self[-\s]?harm|(?:don[’']?t|do\s+not)\s+want\s+to\s+live|end\s+it\s+all|cut\s+myself|hurt\s+myself|\bkms\b",
    re.IGNORECASE)
# 위험하지 않은 흔한 말 ('숙제 다 끝내고 싶다', '배고파 죽을래' 같은 과장)은 먼저 지우고 찾아요
SELF_HARM_BENIGN = re.compile(
    r"(?:숙제|과제|공부|청소|시험|게임|방학\s*숙제)\s*(?:를|을|도)?\s*(?:빨리\s*)?다\s*끝내고\s*싶"
    r"|(?:배고파|배불러|졸려|웃겨|더워|추워|심심해)\s*(?:서\s*)?죽을래")
SAFETY_PROMPT_LINE = (" 만약 학생이 위험해 보이거나 스스로를 해치고 싶은 마음이 느껴지면, "
                      "혼자 견디지 말고 선생님이나 보호자처럼 믿을 수 있는 어른에게 꼭 이야기해 보라고 부드럽게 권해줘.")


def friendly_error(e, chat=False):
    """OpenAI 오류를 학생이 이해하기 쉬운 한국어 문구로 바꿔요. (원문은 서버 콘솔에만 남겨요)"""
    print(f"[AI 일기 친구] OpenAI 오류: {type(e).__name__}: {e}", file=sys.stderr)
    if isinstance(e, openai.AuthenticationError):
        return "🔑 API 키를 확인해 주세요. 키가 올바르지 않거나 만료되었을 수 있어요."
    if isinstance(e, openai.RateLimitError):
        return "⏳ 요청이 많거나 사용 한도를 넘었어요. 잠시 후 다시 시도해 주세요."
    if isinstance(e, openai.APITimeoutError):
        return "🐢 AI의 응답이 너무 늦어지고 있어요. 잠시 후 다시 시도해 주세요."
    if isinstance(e, openai.APIConnectionError):
        return "📡 AI 서버에 연결할 수 없어요. 인터넷 연결을 확인하고 다시 시도해 주세요."
    if isinstance(e, openai.PermissionDeniedError):
        return "🔒 API 키에 이 모델을 쓸 권한이 없어요. 키나 모델 설정을 확인해 주세요."
    if isinstance(e, openai.NotFoundError):
        return "🤖 모델을 찾을 수 없어요. 모델 이름(OPENAI_MODEL)을 확인해 주세요."
    if isinstance(e, openai.BadRequestError) and chat:
        return "📝 메시지가 너무 길거나 요청이 올바르지 않아요. 조금 줄여서 다시 보내 주세요."
    if isinstance(e, openai.BadRequestError):
        return "📝 일기가 너무 길거나 요청이 올바르지 않아요. 내용을 조금 줄여서 다시 시도해 주세요."
    return "😥 AI에 일시적인 문제가 생겼어요. 잠시 후 다시 시도해 주세요."


# 점수의 '기준'을 말하는 부분 ('10점 만점', '10점 중', '0에서 10 사이', '0~10', '/10', '10점 척도' 등)
SCORE_SCALE_PATTERN = re.compile(
    r"\d+\s*점\s*(?:만점|중(?!간)|척도|기준)|만점\s*(?:은|는|이|가|:|=)?\s*\d+\s*(?:점)?|만점"
    r"|\b(?:scale\s+of|from)\s+\d+\s*(?:to|-|–)\s*\d+"
    r"|/\s*10(?!\d)|\b(?:out\s+)?of\s+10(?!\d)", re.IGNORECASE)
# 'N~M', 'N부터 M까지', 'N에서 M 사이' 같은 범위
SCORE_RANGE_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?|영)\s*(?:점\s*)?(?:에서|부터|~|〜|-|–|−)\s*(\d+(?:\.\d+)?)\s*(?:점\s*)?(?:사이|까지)?")
# 숫자의 뜻을 풀어 주는 부분 ('0은 매우 힘듦', '10점이 최고', '5점이 보통', '10 is happiest', '5 = 보통')
SCORE_ANCHOR_PATTERN = re.compile(
    r"\d+\s*(?:점\s*)?(?:은|는|(?:이|가)(?!에요|예요|야|다|라|고|니|지|었|였)|=|:|is\b|means\b)\s*[^,.\n\d]*",
    re.IGNORECASE)


def _score_num(s):
    return 0.0 if s == "영" else min(float(s), 100.0)  # 아주 긴 숫자도 넘치지 않게 100으로 잘라요


def _score_range(m):
    low, high = _score_num(m.group(1)), _score_num(m.group(2))
    if high > 10 or (low <= 1 and high == 10):
        return " "              # '0~10', '1~10', '1~100' 같은 기준(척도)은 빼요
    if low <= high:
        return f" {low:g} "     # '1~2점'처럼 범위로 답하면 낮은 쪽을 써요
    return m.group(0)


def parse_score(text):
    """AI 응답에서 감정 점수를 찾아 0~10 사이 정수로 바꿔요. 숫자가 없으면 None.

    '10점 중 6점'처럼 문장으로 답해도 기준 숫자(10, 0~10, 만점 등)는 먼저 빼요.
    괄호 속 설명과 '0은 매우 힘듦, 10점이 최고' 같은 숫자 풀이도, 그 밖에 숫자가 남으면 빼고 봐요.
    그래도 숫자가 여러 개 남으면 가장 낮은 숫자를 써요: 낮게 읽으면 응원 안내가 한 번 더 보일 뿐이지만,
    높게 읽으면 꼭 필요한 안내를 놓칠 수 있어서예요. '1~2점'처럼 범위로 답하면 낮은 쪽을 써요.
    '70%' 같은 퍼센트는 무슨 뜻인지 알 수 없어서 점수로 쓰지 않아요 (숫자가 없으면 다시 시도 안내).
    '-3'처럼 음수면 0점으로 봐요 (힘든 마음 안내가 보이도록 안전한 쪽으로).
    """
    text = SCORE_RANGE_PATTERN.sub(_score_range, text or "")
    text = SCORE_SCALE_PATTERN.sub(" ", text)
    text = re.sub(r"\d+(?:\.\d+)?\s*%", " ", text)
    for extra in (r"\([^()]*\)|\[[^\[\]]*\]|（[^（）]*）", SCORE_ANCHOR_PATTERN):
        stripped = re.sub(extra, " ", text)
        if re.search(r"\d", stripped):
            text = stripped
    values = [-_score_num(m.group(2)) if m.group(1) else _score_num(m.group(2))
              for m in re.finditer(r"(?:(?<![\w.])([-−]))?(\d+(?:\.\d+)?)", text)]
    if not values:
        return None
    return max(0, min(10, int(min(values) + 0.5)))


def needs_care(score, text):
    """점수가 아주 낮거나 일기에 위험한 표현이 있으면 True."""
    return (score is not None and score <= 2) or bool(SELF_HARM_PATTERN.search(SELF_HARM_BENIGN.sub(" ", text or "")))

# Streamlit 페이지 설정
st.set_page_config(page_title="AI 일기 친구", page_icon="📔", layout="wide")

# CSS를 사용하여 한글 폰트, 채팅 UI 스타일, 그리고 만든이 정보 스타일 적용
st.markdown("""
<style>
    /* Nanum Gothic 폰트 로드 */
    @import url('https://fonts.googleapis.com/css2?family=Nanum+Gothic:wght@400;700&display=swap');
    /* Pretendard 폰트 로드 */
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');
    
    /* 기본 폰트 설정 */
    html, body, [class*="css"] {
        font-family: 'Nanum Gothic', sans-serif;
    }
    /* 채팅 메시지 스타일 */
    .chat-message {
        padding: 1rem; 
        border-radius: 0.5rem; 
        margin-bottom: 1rem; 
        display: flex;
        flex-direction: column;
    }
    .chat-message.user {
        background-color: #2b313e;
        color: #ffffff;
        align-self: flex-end; /* 사용자 메시지를 오른쪽으로 정렬 */
        max-width: 80%; /* 메시지 최대 너비 설정 */
    }
    .chat-message.bot {
        background-color: #475063;
        color: #ffffff;
        align-self: flex-start; /* AI 메시지를 왼쪽으로 정렬 */
        max-width: 80%; /* 메시지 최대 너비 설정 */
    }
    .chat-message .message {
        width: 100%;
    }
    /* 만든이 정보 스타일 */
    .creator-info {
        font-family: 'Pretendard', sans-serif;
        font-weight: 600;
        font-size: 0.9em;
        color: #4a4a4a;
        margin-top: 20px;
        text-align: center;
    }
</style>
""", unsafe_allow_html=True)

# --- 세션 상태 초기화 ---
if 'openai_client' not in st.session_state:
    st.session_state.openai_client = None
if 'client_init_success' not in st.session_state:
    st.session_state.client_init_success = False
if 'current_client_api_key' not in st.session_state:
    st.session_state.current_client_api_key = None
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'feedback' not in st.session_state:
    st.session_state.feedback = None
if 'emotion_score' not in st.session_state:
    st.session_state.emotion_score = None
for _key, _default in (('entries', []), ('analyzing', False), ('analysis_notices', []),
                       ('last_analyzed_text', None), ('chat_pending', False)):
    if _key not in st.session_state:
        st.session_state[_key] = _default

# --- API 키 및 클라이언트 초기화 (사이드바) ---
with st.sidebar:
    st.header("API 설정 🔑")
    user_provided_api_key = st.text_input(
        "OpenAI API 키를 입력하세요:",
        type="password",
        help="키를 입력하지 않으면 환경 변수(.env 파일)의 키를 사용합니다."
    )

    final_api_key = None
    if user_provided_api_key:
        final_api_key = user_provided_api_key
    elif OPENAI_API_KEY_FROM_ENV:
        final_api_key = OPENAI_API_KEY_FROM_ENV

    if final_api_key:
        if st.session_state.current_client_api_key != final_api_key or not st.session_state.client_init_success:
            st.sidebar.info("OpenAI 클라이언트 초기화를 시도합니다...")
            try:
                # ==================================================================
                # OpenAI 클라이언트 초기화 방식 변경
                # 이전 코드:
                # custom_http_client = httpx.Client(proxies=None)
                # st.session_state.openai_client = OpenAI(
                # api_key=final_api_key,
                # http_client=custom_http_client
                # )
                # 변경된 코드: OpenAI 라이브러리가 내부 기본 httpx 클라이언트를 사용하도록 함
                # timeout·max_retries: 응답이 없을 때 오래 기다리지 않도록 (호출 한 번에 최악 약 80초, 일기 분석은 두 번 부르니 최악 약 160초)
                st.session_state.openai_client = OpenAI(
                    api_key=final_api_key, timeout=40, max_retries=1
                )
                # ==================================================================
                
                st.session_state.current_client_api_key = final_api_key
                st.session_state.client_init_success = True # 우선 성공으로 간주, 실제 API 호출 시 최종 확인
                st.sidebar.success("OpenAI 클라이언트가 성공적으로 초기화되었습니다! (실제 API 사용 시 유효성 최종 확인)")


            except TypeError as te:
                error_message = f"OpenAI 클라이언트 초기화 실패 (TypeError): {te}\n"
                if "got an unexpected keyword argument 'proxies'" in str(te) or "Client.__init__()" in str(te):
                    error_message += (
                        "**이 오류는 `OpenAI` 라이브러리 버전 또는 `httpx`와의 호환성 문제일 가능성이 높습니다.**\n"
                        "1. **`requirements.txt` 파일에서 `openai`와 `httpx`를 최신 안정 버전으로 명시했는지 확인해주세요.** (예: `openai>=1.20.0`, `httpx>=0.27.0`)\n"
                        "2. GitHub에 변경사항을 푸시한 후, Streamlit Cloud 앱을 **재부팅(Reboot)**하고, 필요한 경우 **빌드 캐시를 삭제(Clear build cache)** 해보세요.\n"
                        "3. 현재 코드는 `OpenAI(api_key=...)` 방식으로 클라이언트를 초기화하고 있습니다. 이 방식이 최신 라이브러리 버전과 호환되어야 합니다."
                    )
                else: # 기타 TypeError
                     error_message += (
                        "**이 오류는 `OpenAI` 라이브러리 버전이 오래되었거나 호환되지 않을 수 있음을 나타냅니다.**\n"
                        "1. **`requirements.txt`에서 `openai`와 `httpx` 버전을 확인하고 최신 버전으로 업데이트 후 Streamlit Cloud 앱을 재부팅해주세요.**\n"
                    )
                st.sidebar.error(error_message)
                st.session_state.openai_client = None
                st.session_state.current_client_api_key = None 
                st.session_state.client_init_success = False
            except Exception as e: 
                st.sidebar.error(f"OpenAI 클라이언트 초기화 중 예상치 못한 오류 발생: {friendly_error(e)}")
                st.session_state.openai_client = None
                st.session_state.current_client_api_key = None 
                st.session_state.client_init_success = False
        elif st.session_state.client_init_success: 
            st.sidebar.info("OpenAI 클라이언트가 이미 초기화되어 있습니다.")
    else: 
        if st.session_state.client_init_success: 
            st.sidebar.info("API 키가 제거되어 OpenAI 클라이언트가 비활성화되었습니다.")
        st.session_state.openai_client = None 
        st.session_state.current_client_api_key = None
        st.session_state.client_init_success = False

    st.markdown("---")
    st.markdown('<p class="creator-info">만든이: 대전장대초 김진관(닷커넥터)</p>', unsafe_allow_html=True)

# --- 핵심 기능 함수 ---
def notify(kind, text):
    """분석 결과 안내를 저장해 두었다가 다음 화면에서 보여 줘요. (kind: success/info/warning/error)"""
    st.session_state.analysis_notices.append((kind, text))


def analyze_diary(content):
    """일기 내용을 분석하여 감정 점수와 피드백을 반환합니다."""
    if not st.session_state.get('client_init_success', False) or not st.session_state.openai_client:
        notify("error", "AI 기능을 사용하려면 OpenAI API 키를 설정하고 클라이언트가 성공적으로 초기화되어야 합니다.")
        return None, None
    
    current_client = st.session_state.openai_client
    try:
        score_response = current_client.chat.completions.create(
            model=MODEL,
            temperature=0,
            messages=[
                {"role": "system", "content": "너는 10대 학생들의 일기를 분석하고 감정을 이해하는 AI야. 일기 내용을 바탕으로 감정 점수를 0에서 10 사이의 정수 숫자로만 응답해줘 (예: 7). 0은 매우 힘듦, 5는 보통, 10은 매우 행복함이야. 다른 설명이나 문장은 절대 포함하지 마."},
                {"role": "user", "content": f"다음 일기의 감정을 분석하고 감정 점수를 알려줘:\n\n{content}"}
            ]
        )
        emotion_text = (score_response.choices[0].message.content or "").strip()
        emotion_score = parse_score(emotion_text)
        if emotion_score is None:
            print(f"[AI 일기 친구] 점수 응답에서 숫자를 찾지 못함: {emotion_text[:200]!r}", file=sys.stderr)
            notify("error", "AI가 감정 점수를 잘 알려 주지 못했어요. 잠시 후 '일기 분석하기'를 다시 눌러 주세요. 🙏")
            return None, None

        feedback_response = current_client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "너는 10대 학생들을 위한 에너지 넘치고 친근한 AI 상담사야. 학생들의 감정을 깊이 이해하고 공감하며, 그들의 눈높이에 맞는 쉬운 언어로 대화해. 격식 없는 친근한 말투를 사용하고, 적절한 이모티콘도 활용해. 상담사로서의 전문성을 유지하면서도 학생들이 편하게 대화할 수 있는 분위기를 만들어줘." + SAFETY_PROMPT_LINE},
                {"role": "user", "content": f"내 일기 내용은 다음과 같아. 이 일기에 대해 따뜻하고 친근한 말투로 공감과 격려의 피드백을 해줘:\n\n{content}\n\n(참고: 내 감정 점수는 {emotion_score}/10점이야.)"}
            ]
        )
        feedback = (feedback_response.choices[0].message.content or "").strip()

        st.session_state.feedback = feedback
        st.session_state.emotion_score = emotion_score
        return emotion_score, feedback

    except Exception as e: 
        notify("error", f"일기 분석 중 문제가 생겼어요. {friendly_error(e)}")
        return None, None

def plot_emotion_spectrum(score):
    """감정 점수를 Altair 스펙트럼 차트(수평 막대)로 시각화합니다."""
    if score is None:
        return None
    
    # 데이터프레임 생성: y축은 점수, x축은 0으로 고정 (수평 막대이므로 y가 값을 나타냄)
    # 더 명확한 시각화를 위해 전체 스펙트럼 배경과 현재 점수 막대를 분리합니다.
    
    # 전체 스펙트럼 배경 (0-10점 회색 막대)
    source_bg = pd.DataFrame({'category': ['점수'], 'value': [10], 'text_label': ['']}) # 배경용
    
    # 현재 점수 데이터
    source_score = pd.DataFrame({'category': ['점수'], 'value': [score], 'text_label': [str(score)]})
    
    # 점수에 따른 색상 결정
    color = '#4CAF50' if score > 7 else '#FFC107' if score > 3 else '#F44336'

    # 배경 막대 (전체 범위)
    background_bar = alt.Chart(source_bg).mark_bar(
        color='lightgray', # 배경색
        opacity=0.5,
        cornerRadius=5 # 모서리 둥글게
    ).encode(
        x=alt.X('value:Q', 
                scale=alt.Scale(domain=[0, 10]), 
                axis=alt.Axis(title='감정 점수', values=list(range(11)), labelAngle=0, grid=True),
                title="감정 점수 (0-10)"
               ),
        y=alt.Y('category:N', axis=None, title="") # y축 라벨 숨김
    )

    # 현재 점수 막대
    score_bar = alt.Chart(source_score).mark_bar(
        color=color,
        opacity=0.9,
        cornerRadius=5 # 모서리 둥글게
    ).encode(
        x='value:Q', # x축에 현재 점수 값
        y='category:N' # y축은 동일한 카테고리
    )
    
    # 점수 텍스트 (막대 위에 표시)
    score_text = alt.Chart(source_score).mark_text(
        align='left', # 텍스트를 막대 오른쪽에 표시하기 위해 left 정렬
        baseline='middle',
        dx=7, # 막대 오른쪽으로 약간 이동
        fontSize=16,
        fontWeight='bold',
        color=color 
    ).encode(
        x='value:Q', # x 위치는 점수 값
        y='category:N', # y 위치는 카테고리
        text='text_label:N' # 표시할 텍스트
    )

    # 차트 레이어링: 배경 -> 점수 막대 -> 점수 텍스트
    # 너비와 높이 설정
    # title 파라미터는 mark_* 가 아닌 Chart() 에 직접 적용
    chart = alt.layer(
        background_bar, 
        score_bar, 
        score_text
    ).properties(
        title=alt.TitleParams(
            text='나의 감정 스펙트럼', 
            anchor='middle', 
            fontSize=18,
            dy=-15 # 제목 위치 조정
        ),
        height=alt.Step(40) # 막대의 높이 (카테고리별 간격)
    ).configure_view(
        strokeWidth=0 # 차트 전체 테두리 제거
    )
    
    return chart


def get_emotion_circle(score):
    """감정 점수에 따라 이모티콘 동그라미를 반환합니다."""
    if score is None: return "❓"
    if score <= 3: return "🔴" 
    elif score <= 7: return "🟡" 
    else: return "🟢" 

def chat_with_ai(message_history, diary_text=None):
    """AI와 채팅 응답을 생성합니다. (분석한 일기를 대화 맥락으로 함께 보내요)"""
    if not st.session_state.get('client_init_success', False) or not st.session_state.openai_client:
        st.error("AI 기능을 사용하려면 OpenAI API 키를 설정하고 클라이언트가 성공적으로 초기화되어야 합니다.")
        return None
    
    current_client = st.session_state.openai_client
    formatted_messages = [{"role": "system", "content": "너는 10대 학생들을 위한 에너지 넘치고 친근한 AI 상담사야. 학생들의 감정을 깊이 이해하고 공감하며, 그들의 눈높이에 맞는 쉬운 언어로 대화해. 격식 없는 친근한 말투를 사용하고, 적절한 이모티콘도 활용해. 이전 대화 내용을 참고하여 자연스럽게 이어가줘." + SAFETY_PROMPT_LINE}]
    if diary_text:
        formatted_messages.append({"role": "user", "content": f"내가 오늘 쓴 일기야. 이 일기 내용을 참고해서 대화해줘:\n\n{diary_text}"})
    for role, content in message_history:
        formatted_messages.append({"role": "user" if role == "User" else "assistant", "content": content})

    try:
        response = current_client.chat.completions.create(
            model=MODEL,
            messages=formatted_messages
        )
        return (response.choices[0].message.content or "").strip()
    except Exception as e: 
        st.error(f"채팅 중 문제가 생겼어요. {friendly_error(e, chat=True)}")
        return None


def _link_html(m):
    # 링크는 http(s) 주소만, 새 탭에서 열고 rel=noopener로 안전하게 (글자는 이미 escape된 상태)
    return f'<a href="{m.group(2)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>'


def bubble_html(text):
    """말풍선 글자를 안전하게 보여 줘요: HTML은 글자 그대로 두고, 굵게·목록·코드·링크 같은 간단한 마크다운만 바꿔요."""
    paragraphs = []
    # \r, \u2028 같은 줄바꿈도 모두 \n으로 바꿔 나눠요 → 결과에는 줄바꿈이 없어서 HTML 블록 밖으로 새지 않아요
    text = "\n".join(text.replace("\x00", "").splitlines())
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = []
        for line in block.split("\n"):
            line = html.escape(line.strip())
            if line.startswith("|") and "-" in line and re.fullmatch(r"[|:\-\s]+", line):
                continue                                                    # 표 구분줄(|---|---|)은 빼요
            if re.fullmatch(r"[-*_]{3,}", line):
                line = "<hr>"                                               # --- 가로줄
            elif line.startswith("|") and line.endswith("|") and len(line) > 1:
                line = " · ".join(c.strip() for c in line.strip("|").split("|"))  # | 표 | 칸 | → 표 · 칸
            line = re.sub(r"^#{1,6}\s+(.+)$", r"<b>\1</b>", line)           # ### 제목 → 굵게
            line = re.sub(r"^&gt;\s+(.+)$", r"<i>“\1”</i>", line)           # > 인용 → 기울임
            line = re.sub(r"^[-*+]\s+", "• ", line)                         # - 항목 → • 항목
            line = re.sub(r"^(\d{1,3})[.)]\s+", r"<b>\1.</b> ", line)        # 1) 항목 → 1. 항목
            links = []                                                      # 링크는 잠시 빼 두었다가 마지막에 넣어요
            line = re.sub(r"\[([^\]]+)\]\((https?://[^\s()]+)\)",
                          lambda m: (links.append(_link_html(m)), f"\x00{len(links) - 1}\x00")[1], line)
            line = re.sub(r"`([^`]+)`", r"<code>\1</code>", line)           # `코드`
            line = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<b>{m.group(1) or m.group(2)}</b>", line)
            line = re.sub(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])", r"<i>\1</i>", line)
            line = re.sub(r"\x00(\d+)\x00", lambda m: links[int(m.group(1))], line)
            lines.append(line)
        paragraphs.append("<br>".join(lines))
    return re.sub(r"\s", " ", "<br><br>".join(paragraphs))  # 혹시 남은 줄바꿈 문자도 한 줄로


def entries_to_markdown(entries):
    """세션에 쌓인 일기 기록을 .md 글로 만들어요."""
    lines = ["# AI 일기 친구 기록", ""]
    for e in entries:
        lines += [f"## {e['time']:%Y-%m-%d %H:%M} (한국 시간)", "",
                  f"**감정 점수:** {e['score']} / 10", "",
                  "### 오늘의 일기", "", e["diary"], "",
                  "### AI 친구의 응원", "", e["feedback"], ""]
        talk = e["chat"][1:]  # 첫 메시지는 위의 응원(피드백)이라 빼요
        if talk:
            lines += ["### AI 친구와 나눈 대화", ""]
            lines += [f"- **{'나' if r == 'User' else 'AI'}:** " + m.replace("\n", "\n  ") for r, m in talk]
            lines.append("")
    return "\n".join(lines)

# --- UI 구성 ---
st.title('AI 일기 친구 🤖📔')

if not st.session_state.get('client_init_success', False) and not final_api_key: 
    st.warning("⚠️ OpenAI API 키를 설정해주세요. 왼쪽 사이드바에서 API 키를 입력하고 초기화를 시도해주세요. 키가 없으면 AI 기능이 작동하지 않습니다.")
elif not st.session_state.get('client_init_success', False) and final_api_key: 
    st.error("⚠️ OpenAI 클라이언트 초기화에 실패했습니다. 입력하신 API 키가 유효한지, 네트워크 연결에 문제가 없는지 확인해주세요. 사이드바의 오류 메시지를 참고하세요.")


st.markdown("""
안녕하세요! 저는 당신의 일기를 읽고 감정을 이해하며 함께 이야기 나눌 AI 친구예요.  
오늘 하루 어떤 일이 있었는지, 어떤 감정을 느꼈는지 솔직하게 적어보세요.  
'분석하기' 버튼을 누르면 당신의 감정을 분석하고 따뜻한 응원 메시지를 보내드릴게요.  
그 후에는 저와 자유롭게 대화를 이어갈 수 있답니다! 😊
""")

diary_content = st.text_area("오늘의 일기를 자유롭게 써보세요:", height=250, placeholder="여기에 일기를 작성해주세요...", key="diary_input")
diary_too_long = len(diary_content) > DIARY_MAX_CHARS
if diary_too_long:
    st.warning(f"일기가 {DIARY_MAX_CHARS:,}자를 넘었어요 (지금 {len(diary_content):,}자). 조금 줄여서 다시 눌러 주세요. ✂️")


def request_analysis():
    st.session_state.analyzing = True


# 분석하는 동안 버튼을 잠가서 여러 번 눌러도 한 번만 분석해요
st.button("✏️ 일기 분석하기", type="primary", key="analyze_button",
          on_click=request_analysis, disabled=st.session_state.analyzing)

if st.session_state.analyzing:
    try:
        if not st.session_state.get('client_init_success', False) or not st.session_state.openai_client:
            notify("error", "먼저 사이드바에서 OpenAI API 키를 설정하고 클라이언트 초기화를 성공적으로 완료해주세요.")
        elif not diary_content.strip(): 
            notify("warning", "일기 내용을 입력해주세요! ✍️")
        elif diary_too_long:
            pass  # 위의 글자 수 경고가 보이므로 AI를 부르지 않아요
        elif diary_content == st.session_state.last_analyzed_text and st.session_state.emotion_score is not None:
            notify("info", "이미 분석한 일기예요. 내용을 고치면 다시 분석할 수 있어요. 🙂")
        else:
            with st.spinner('AI가 당신의 일기를 열심히 읽고 있어요... 🤔'):
                emotion_score, feedback = analyze_diary(diary_content)
            
            if emotion_score is not None and feedback is not None:
                st.session_state.chat_history = [("AI", feedback)]
                st.session_state.last_analyzed_text = diary_content
                # chat은 chat_history와 같은 리스트라, 이어지는 대화도 이 기록에 함께 쌓여요
                st.session_state.entries.append({
                    "time": datetime.now(KST), "diary": diary_content, "score": emotion_score,
                    "feedback": feedback, "chat": st.session_state.chat_history,
                })
                notify("success", "일기 분석 완료! 아래에서 결과를 확인하고 대화를 시작해보세요. 👇")
    finally:
        st.session_state.analyzing = False
    st.rerun()  # 버튼 잠금을 풀고 결과를 보여 줘요

for _kind, _text in st.session_state.analysis_notices:
    getattr(st, _kind)(_text)
st.session_state.analysis_notices = []

_care_notice_shown = (needs_care(st.session_state.emotion_score, st.session_state.last_analyzed_text)
                      or needs_care(None, diary_content))
if _care_notice_shown:
    st.info(SAFETY_NOTICE, icon="💙")

if st.session_state.emotion_score is not None:
    st.subheader('📊 나의 감정 분석 결과')
    emotion_circle = get_emotion_circle(st.session_state.emotion_score)
    
    emotion_category = "알 수 없음"
    if st.session_state.emotion_score <= 3: emotion_category = "조금 힘든 날"
    elif st.session_state.emotion_score <= 7: emotion_category = "그럭저럭 괜찮은 날"
    else: emotion_category = "기분 좋은 날!"

    st.markdown(f"**감정 점수:** **{st.session_state.emotion_score}점** / 10점 - _{emotion_category}_ {emotion_circle}")

    altair_chart = plot_emotion_spectrum(st.session_state.emotion_score)
    if altair_chart:
        st.altair_chart(altair_chart, **CHART_STRETCH)
    st.markdown("---")

if st.session_state.get('client_init_success', False) and st.session_state.openai_client:
    st.subheader('💬 AI 친구와 더 이야기하기')

    def render_bubble(role, message):
        if role == "User":
            st.markdown(f'<div class="chat-message user"><div class="message">👤 <b>나:</b> {bubble_html(message)}</div></div>', unsafe_allow_html=True)
        else: 
            st.markdown(f'<div class="chat-message bot"><div class="message">🤖 <b>AI:</b> {bubble_html(message)}</div></div>', unsafe_allow_html=True)

    chat_display_container = st.container() 
    with chat_display_container:
        for role, message in st.session_state.chat_history:
            render_bubble(role, message)
        if st.session_state.chat_pending:
            # 콜백 밖(대화 바로 아래)에서 AI를 불러야 스피너가 화면에 보여요
            ai_response = None
            try:
                with st.spinner("AI가 답변을 생각하고 있어요... 🤔"):
                    ai_response = chat_with_ai(st.session_state.chat_history, st.session_state.last_analyzed_text)
            finally:
                st.session_state.chat_pending = False
            if ai_response:
                st.session_state.chat_history.append(("AI", ai_response))
                render_bubble("AI", ai_response)
        # 대화에서 힘든 마음이 보이면 대화 바로 아래에 같은 안내를 보여 줘요 (위에 이미 보이면 한 번만)
        if not _care_notice_shown and any(role == "User" and needs_care(None, m)
                                          for role, m in st.session_state.chat_history):
            st.info(SAFETY_NOTICE, icon="💙")

    def handle_chat_submit():
        user_message = st.session_state.get("chat_input_text", "")
        if len(user_message) > CHAT_MAX_CHARS:
            return  # 너무 길면 보내지 않고, 줄일 수 있게 글자를 그대로 둬요
        if user_message.strip():
            st.session_state.chat_history.append(("User", user_message))
            st.session_state.chat_pending = True
        st.session_state.chat_input_text = "" 
    
    st.text_input(
        "AI에게 메시지를 보내보세요:", 
        key="chat_input_text", 
        on_change=handle_chat_submit,
        placeholder="하고 싶은 말을 자유롭게 적고 Enter를 누르세요..."
    )
    _chat_len = len(st.session_state.get("chat_input_text", ""))
    if _chat_len > CHAT_MAX_CHARS:
        st.warning(f"메시지가 {CHAT_MAX_CHARS}자를 넘었어요 (지금 {_chat_len:,}자). 조금 줄여서 다시 보내 주세요. ✂️")
else:
    if st.session_state.emotion_score is not None: 
        st.info("AI와 대화를 계속하려면 사이드바에서 유효한 OpenAI API 키를 설정하고 클라이언트 초기화를 완료해주세요.")

if st.session_state.entries:
    st.markdown("---")
    st.subheader("💾 오늘의 기록 저장하기")
    st.caption("기록은 서버에 저장되지 않고, 새로고침하면 사라져요. 필요하면 파일로 내려받아 두세요.")
    _today = datetime.now(KST).date()
    _today_entries = [e for e in st.session_state.entries if e["time"].date() == _today]
    if _today_entries:
        st.download_button("📥 오늘 기록 내려받기 (.md)", data=entries_to_markdown(_today_entries),
                           file_name=f"ai-diary-{_today:%Y-%m-%d}.md", mime="text/markdown",
                           on_click="ignore", key="download_today")
    if len(_today_entries) < len(st.session_state.entries):
        st.download_button("📥 전체 기록 내려받기 (.md)", data=entries_to_markdown(st.session_state.entries),
                           file_name="ai-diary-all.md", mime="text/markdown",
                           on_click="ignore", key="download_all")

st.markdown("<br><br>", unsafe_allow_html=True)
