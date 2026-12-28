import streamlit as st

def apply_industrial_polish():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }

    /* 3D Ambient Industrial Space */
    .stApp {
        background:
            radial-gradient(circle at 18% 8%, rgba(14, 165, 233, 0.20) 0%, transparent 40%),
            radial-gradient(circle at 82% 14%, rgba(99, 102, 241, 0.18) 0%, transparent 42%),
            radial-gradient(circle at 50% 95%, rgba(16, 185, 129, 0.10) 0%, transparent 45%),
            linear-gradient(155deg, #04070f 0%, #090f1d 52%, #0d1526 100%) !important;
        background-attachment: fixed !important;
    }

    /* Subtle 3D Grid Floor */
    .stApp::before {
        content: "";
        position: fixed;
        inset: 0;
        background-image:
            linear-gradient(rgba(56, 189, 248, 0.04) 1px, transparent 1px),
            linear-gradient(90deg, rgba(56, 189, 248, 0.04) 1px, transparent 1px);
        background-size: 44px 44px;
        pointer-events: none;
        z-index: 0;
    }

    /* Floating Glass Header */
    header[data-testid="stHeader"] {
        background: rgba(4, 7, 15, 0.55) !important;
        backdrop-filter: blur(14px) !important;
        border-bottom: 1px solid rgba(56, 189, 248, 0.14) !important;
    }

    /* Sleek Command-Center Sidebar */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, rgba(8, 13, 25, 0.96) 0%, rgba(4, 7, 15, 0.98) 100%) !important;
        backdrop-filter: blur(18px) !important;
        border-right: 1px solid rgba(56, 189, 248, 0.18) !important;
        box-shadow: 8px 0 36px rgba(0, 0, 0, 0.55) !important;
    }

    /* Clean Sidebar Navigation Buttons */
    section[data-testid="stSidebar"] .stButton > button {
        background: linear-gradient(145deg, rgba(15, 23, 42, 0.85), rgba(10, 16, 30, 0.95)) !important;
        color: #e2e8f0 !important;
        border: 1px solid rgba(148, 163, 184, 0.14) !important;
        border-radius: 12px !important;
        padding: 0.58rem 0.95rem !important;
        font-weight: 500 !important;
        font-size: 0.9rem !important;
        justify-content: flex-start !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255,255,255,0.05) !important;
        transition: all 0.25s cubic-bezier(0.22, 1, 0.36, 1) !important;
    }

    section[data-testid="stSidebar"] .stButton > button:hover {
        background: linear-gradient(135deg, rgba(14, 165, 233, 0.26), rgba(99, 102, 241, 0.26)) !important;
        color: #ffffff !important;
        border-color: rgba(56, 189, 248, 0.55) !important;
        transform: translateX(4px) scale(1.01) !important;
        box-shadow: 0 6px 18px rgba(14, 165, 233, 0.22) !important;
    }

    /* Gradient Glowing Titles */
    h1 {
        background: linear-gradient(90deg, #38bdf8 0%, #818cf8 55%, #34d399 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800 !important;
        letter-spacing: -0.025em !important;
        filter: drop-shadow(0 6px 20px rgba(56, 189, 248, 0.28));
    }

    h2, h3 {
        color: #f8fafc !important;
        font-weight: 700 !important;
        letter-spacing: -0.015em !important;
    }

    /* 3D Glassmorphic Cards & Containers */
    div[data-testid="stVerticalBlockBorderWrapper"],
    div[data-testid="stExpander"],
    div[data-testid="stAlert"] {
        background: linear-gradient(160deg, rgba(18, 28, 48, 0.72), rgba(9, 15, 28, 0.88)) !important;
        backdrop-filter: blur(16px) !important;
        border: 1px solid rgba(56, 189, 248, 0.16) !important;
        border-radius: 18px !important;
        box-shadow:
            0 18px 40px -16px rgba(0, 0, 0, 0.75),
            inset 0 1px 0 rgba(255, 255, 255, 0.06) !important;
        transition: border-color 0.3s ease, box-shadow 0.3s ease !important;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:hover {
        border-color: rgba(56, 189, 248, 0.36) !important;
        box-shadow:
            0 22px 44px -16px rgba(0, 0, 0, 0.82),
            0 0 24px rgba(56, 189, 248, 0.10),
            inset 0 1px 0 rgba(255, 255, 255, 0.10) !important;
    }

    /* 3D Interactive KPI Metric Cards */
    div[data-testid="stMetric"] {
        background: linear-gradient(150deg, rgba(26, 39, 64, 0.78), rgba(11, 18, 34, 0.92)) !important;
        backdrop-filter: blur(18px) !important;
        border: 1px solid rgba(56, 189, 248, 0.25) !important;
        border-radius: 20px !important;
        padding: 18px 20px !important;
        box-shadow:
            0 16px 34px -14px rgba(0, 0, 0, 0.8),
            inset 0 1px 0 rgba(255, 255, 255, 0.09) !important;
        transition: transform 0.35s cubic-bezier(0.22, 1, 0.36, 1),
                    box-shadow 0.35s ease,
                    border-color 0.35s ease !important;
        transform-style: preserve-3d;
    }

    div[data-testid="stMetric"]:hover {
        transform: perspective(900px) translateY(-6px) rotateX(3deg) !important;
        border-color: rgba(56, 189, 248, 0.65) !important;
        box-shadow:
            0 24px 48px -12px rgba(14, 165, 233, 0.32),
            0 0 22px rgba(56, 189, 248, 0.18),
            inset 0 1px 0 rgba(255, 255, 255, 0.18) !important;
    }

    div[data-testid="stMetricValue"] {
        color: #38bdf8 !important;
        font-weight: 800 !important;
        text-shadow: 0 0 18px rgba(56, 189, 248, 0.38);
    }

    /* Recessed Glass Inputs & Selects */
    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    div[data-testid="stNumberInput"] input {
        background: rgba(6, 11, 22, 0.82) !important;
        border: 1px solid rgba(148, 163, 184, 0.18) !important;
        border-radius: 12px !important;
        color: #f8fafc !important;
        box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.4) !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease !important;
    }

    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within {
        border-color: #38bdf8 !important;
        box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.18), inset 0 2px 6px rgba(0, 0, 0, 0.35) !important;
    }

    /* Tactile 3D Primary CTA Button */
    .main .stButton > button {
        background: linear-gradient(135deg, #0ea5e9 0%, #4f46e5 100%) !important;
        color: #ffffff !important;
        border: 1px solid rgba(186, 230, 253, 0.4) !important;
        border-radius: 14px !important;
        font-weight: 700 !important;
        letter-spacing: 0.01em !important;
        padding: 0.75rem 1.5rem !important;
        box-shadow:
            0 12px 28px -8px rgba(14, 165, 233, 0.55),
            0 4px 0 rgba(30, 58, 138, 0.85),
            inset 0 1px 0 rgba(255, 255, 255, 0.3) !important;
        transition: all 0.2s cubic-bezier(0.22, 1, 0.36, 1) !important;
    }

    .main .stButton > button:hover {
        transform: translateY(-3px) !important;
        box-shadow:
            0 18px 36px -8px rgba(79, 70, 229, 0.68),
            0 6px 0 rgba(30, 58, 138, 0.85),
            0 0 22px rgba(56, 189, 248, 0.4),
            inset 0 1px 0 rgba(255, 255, 255, 0.4) !important;
    }

    .main .stButton > button:active {
        transform: translateY(2px) !important;
        box-shadow: 0 4px 12px rgba(14, 165, 233, 0.4), 0 1px 0 rgba(30, 58, 138, 0.9) !important;
    }

    /* Modern Scrollbar */
    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: #04070f; }
    ::-webkit-scrollbar-thumb { background: linear-gradient(180deg, #0ea5e9, #6366f1); border-radius: 999px; }
    </style>
    """, unsafe_allow_html=True)
