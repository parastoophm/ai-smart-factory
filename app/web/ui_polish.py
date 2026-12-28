import streamlit as st

def apply_industrial_polish() -> None:
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.4rem; padding-bottom: 2rem; max-width: 1380px; }
        [data-testid="stMetric"] {
            background: rgba(15, 23, 42, 0.72);
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-top: 3px solid #38bdf8;
            border-radius: 12px;
            padding: 0.75rem 0.9rem;
        }
        .stButton > button, .stDownloadButton > button {
            border-radius: 9px;
            font-weight: 600;
            transition: transform 0.12s ease, border-color 0.12s ease;
        }
        .stButton > button:hover { transform: translateY(-1px); }
        [data-testid="stDataFrame"], [data-testid="stDataEditor"] {
            border-radius: 12px;
            overflow: hidden;
            border: 1px solid rgba(148, 163, 184, 0.18);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
