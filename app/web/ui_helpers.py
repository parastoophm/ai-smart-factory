"""Yeni sayfalar için ortak yardımcılar: işlem sonucu mesajı."""

import streamlit as st


def flash(page: str, kind: str, text: str) -> None:
    """Sonucu bir sonraki çalıştırmada göstermek için sakla (st.rerun mesajı silmesin diye)."""
    st.session_state[f"_flash_{page}"] = (kind, text)


def show_flash(page: str) -> None:
    item = st.session_state.pop(f"_flash_{page}", None)
    if item:
        kind, text = item
        (st.success if kind == "success" else st.error)(text)


def run_action(page: str, action, success_text: str) -> None:
    """İşlemi çalıştırır, sonucu mesaj olarak saklar ve sayfayı yeniler."""
    try:
        action()
        flash(page, "success", success_text)
    except ValueError as exc:
        flash(page, "error", str(exc))
    st.rerun()
