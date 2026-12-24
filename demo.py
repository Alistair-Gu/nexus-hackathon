import streamlit as st
import requests

st.set_page_config(
    page_title="Bidirectional Lean 4 ↔ Human Proof Translator",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.title("Bidirectional Lean 4 ↔ Human Proof Translator")

# Language options
LANGUAGES = [
    "Lean 4",
    "Human Proof"
]

# Tone options
TONE_OPTIONS = ["Concise", "Standard", "Annotated"]

# Initialize state
if "source_lang" not in st.session_state:
    st.session_state.source_lang = "Lean 4"

if "target_lang" not in st.session_state:
    st.session_state.target_lang = "Human Proof"

if "source_text" not in st.session_state:
    st.session_state.source_text = ""

if "translated_text" not in st.session_state:
    st.session_state.translated_text = ""

if "tone" not in st.session_state:
    st.session_state.tone = "Concise"

if "translate_message" not in st.session_state:
    st.session_state.translate_message = None


def swap_languages():
    st.session_state.source_lang, st.session_state.target_lang = (
        st.session_state.target_lang,
        st.session_state.source_lang,
    )
    st.session_state.source_text, st.session_state.translated_text = (
        st.session_state.translated_text,
        st.session_state.source_text,
    )


def clear_text():
    st.session_state.source_text = ""
    st.session_state.translated_text = ""


def translate_text():
    text = st.session_state.source_text.strip()

    if not text:
        st.session_state.translate_message = ("warning", "Please enter text to translate.")
        return

    try:
        response = requests.get(
            # Waiting for API...
            "https://api.mymemory.translated.net/get",
            params={
                "q": text,
                "langpair": f"{st.session_state.source_lang}|{st.session_state.target_lang}",
            },
            timeout=15,
        )
        response.raise_for_status()

        data = response.json()
        translated = data["responseData"]["translatedText"]

        st.session_state.translated_text = translated
        st.session_state.translate_message = None
    except Exception as e:
        st.session_state.translate_message = ("error", f"Translation failed: {e}")


# Top language selection and swap button
col1, col2, col3 = st.columns([4, 0.7, 4])

with col1:
    source_lang = st.selectbox(
        "Source language",
        LANGUAGES,
        index=LANGUAGES.index(st.session_state.source_lang),
        key="source_lang",
        label_visibility="collapsed",
    )

with col2:
    st.button(
        "⇄",
        key="swap",
        help="Swap source and target languages.",
        on_click=swap_languages,
    )

with col3:
    target_lang = st.selectbox(
        "Target language",
        LANGUAGES,
        index=LANGUAGES.index(st.session_state.target_lang),
        key="target_lang",
        label_visibility="collapsed",
    )

# Left-right translation area
left_col, block, right_col = st.columns([4, 0.7, 4])

with left_col:
    st.text_area(
        "Input text",
        value=st.session_state.source_text,
        placeholder="Enter text to translate...",
        key="source_text",
    )

    # Bottom function buttons
    btn_col1, btn_col2, btn_col3 = st.columns([1, 1, 1])

    
    with btn_col1:
        if st.button("Voice"):
            st.info("可以接入浏览器语音识别或语音转文字 API。")

    with btn_col2:
        if st.button("Image"):
            st.info("可以接入 OCR 识别，再把识别结果送入翻译接口。")

    with btn_col3:
        st.button("Clear", on_click=clear_text)

with block:
    pass

with right_col:
    st.text_area(
        "Translation",
        value=st.session_state.translated_text,
        placeholder="Translation result will be displayed here:",
        key="translated_text",
    )

    tone = st.selectbox(
        "Tone",
        TONE_OPTIONS,
        index=TONE_OPTIONS.index(st.session_state.tone),
        key="tone",
        label_visibility="collapsed",
    )

# Translation button
st.button(
    "Translate",
    type="primary",
    use_container_width=True,
    on_click=translate_text,
)

if st.session_state.translate_message:
    kind, msg = st.session_state.translate_message
    if kind == "warning":
        st.warning(msg)
    else:
        st.error(msg)

with st.sidebar:
    # Sidebar title
    st.title("Translator")

    # Top navigation
    if st.button("New Chat", use_container_width=True):
        st.session_state.current_view = "New Chat"
        st.rerun()

    if st.button("Skills", use_container_width=True):
        st.session_state.current_view = "Skills"
        st.rerun()

    # History section
    st.subheader("History")

    '''for item in st.session_state.history:
        if st.button(item, key=f"history_{item}", use_container_width=True):
            st.session_state.current_view = item
            st.rerun()'''

    # Profile section
    st.divider()
    st.button("Profile", use_container_width=True)