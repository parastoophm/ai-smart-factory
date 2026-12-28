import streamlit as st

def apply_industrial_polish():
    st.markdown("""
    <style>
    .stApp { background: radial-gradient(circle at 20% 15%, rgba(56,189,248,0.18), transparent 45%), linear-gradient(135deg, #060a13, #0f172a) !important; }
    section[data-testid="stSidebar"] { background: rgba(10,16,30,0.94) !important; border-right: 1px solid rgba(56,189,248,0.22) !important; }
    h1 { background: linear-gradient(90deg, #38bdf8, #818cf8, #34d399); -webkit-background-clip: text; -webkit-text-fill-color: transparent; font-weight: 800 !important; }
    div[data-testid="stMetric"] { background: rgba(15,23,42,0.8) !important; border: 1px solid rgba(56,189,248,0.28) !important; border-radius: 18px !important; box-shadow: 0 14px 30px rgba(0,0,0,0.45) !important; transition: transform 0.3s ease !important; }
    div[data-testid="stMetric"]:hover { transform: perspective(800px) translateY(-5px) rotateX(3deg) !important; }
    .stButton > button { background: linear-gradient(135deg, #0284c7, #4f46e5) !important; color: #fff !important; border: none !important; border-radius: 12px !important; box-shadow: 0 8px 20px rgba(2,132,199,0.35) !important; }
    </style>
    """, unsafe_allow_html=True)
