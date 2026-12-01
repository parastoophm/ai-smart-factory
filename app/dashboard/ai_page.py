"""AI Assistant page (AI Asistanı) with live API / Demo Mode and 1-click apply."""

import json
from tkinter import messagebox
from typing import Any, Callable, Optional

import customtkinter as ctk

from app.ai.assistant import FactoryAIAssistant
from app.ai.prompts import build_factory_context
from app.ai.recommendations import AIRecommendation
from app.dashboard.theme import (
    ACCENT_BLUE,
    BG_CARD,
    BORDER_SUBTLE,
    FONT_BODY,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from app.dashboard.widgets import SectionHeader, create_card_container
from app.simulation.factory import FactorySimulator


QUICK_QUESTIONS = [
    "Fabrikamızdaki mevcut üretim problemini analiz et ve en uygun çözümü öner.",
    "Fabrikamızın mevcut durumu nedir?",
    "Üretim neden yavaşladı?",
    "Hangi hammaddelerde stok riski var?",
    "Hata oranını nasıl azaltabiliriz?",
    "Öncelikli olarak hangi sorunu çözmeliyiz?",
]


class AiAssistantPage(ctk.CTkScrollableFrame):
    """Interactive AI decision-support page analyzing live factory state."""

    def __init__(
        self,
        master: Any,
        simulator: FactorySimulator,
        on_state_changed: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator
        self.on_state_changed = on_state_changed
        self.assistant = FactoryAIAssistant()
        self.last_recommendation: Optional[AIRecommendation] = None

        SectionHeader(
            self,
            title="AI Asistanı (Yapay Zekâ Fabrika Danışmanı)",
            subtitle="Canlı fabrika verilerini analiz ederek sorun tespiti, önceliklendirme ve yönetim önerisi sunar",
        ).pack(fill="x", padx=16, pady=(12, 8))

        # Provider Mode Banner
        mode_card = ctk.CTkFrame(
            self,
            fg_color=BG_CARD,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        mode_card.pack(fill="x", padx=16, pady=(0, 10))
        self.mode_label = ctk.CTkLabel(
            mode_card,
            text="",
            font=FONT_SUBTITLE,
            text_color=STATUS_AMBER,
            anchor="w",
        )
        self.mode_label.pack(fill="x", padx=14, pady=8)

        # Prompt & Quick Questions Card
        ask_card = create_card_container(self, "Soru Sor veya Hazır Analiz Seç")
        ask_card.pack(fill="x", padx=16, pady=(0, 10))

        preset_frame = ctk.CTkFrame(ask_card, fg_color="transparent")
        preset_frame.pack(fill="x", padx=14, pady=(0, 8))
        preset_frame.grid_columnconfigure((0, 1), weight=1)
        for idx, q_text in enumerate(QUICK_QUESTIONS):
            ctk.CTkButton(
                preset_frame,
                text=q_text,
                anchor="w",
                fg_color="#162032",
                hover_color=ACCENT_BLUE,
                font=FONT_BODY,
                height=32,
                command=lambda text=q_text: self._ask_question(text),
            ).grid(row=idx // 2, column=idx % 2, sticky="ew", padx=4, pady=3)

        input_row = ctk.CTkFrame(ask_card, fg_color="transparent")
        input_row.pack(fill="x", padx=14, pady=(4, 12))
        self.question_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="Fabrika hakkında Türkçe bir soru yazın...",
            height=38,
        )
        self.question_entry.insert(0, QUICK_QUESTIONS[0])
        self.question_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            input_row,
            text="🤖 Analiz Et ve Öner",
            fg_color=ACCENT_BLUE,
            width=180,
            height=38,
            command=lambda: self._ask_question(self.question_entry.get()),
        ).pack(side="left")

        # Structured AI Output Card
        out_card = create_card_container(self, "Yapılandırılmış Analiz ve Öneri")
        out_card.pack(fill="x", padx=16, pady=(0, 10))

        self.result_box = ctk.CTkTextbox(
            out_card,
            height=210,
            fg_color="#162032",
            border_width=1,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_PRIMARY,
            font=FONT_BODY,
        )
        self.result_box.pack(fill="x", padx=14, pady=(0, 10))

        apply_row = ctk.CTkFrame(out_card, fg_color="transparent")
        apply_row.pack(fill="x", padx=14, pady=(0, 12))
        self.apply_btn = ctk.CTkButton(
            apply_row,
            text="✓ Önerilen Yönetim Kararını Uygula",
            fg_color=STATUS_GREEN,
            width=260,
            state="disabled",
            command=self._apply_recommended,
        )
        self.apply_btn.pack(side="left")
        self.apply_hint = ctk.CTkLabel(
            apply_row,
            text="Önce bir analiz çalıştırın.",
            font=FONT_BODY,
            text_color=TEXT_SECONDARY,
        )
        self.apply_hint.pack(side="left", padx=12)

        # Structured Telemetry Context Preview
        ctx_card = create_card_container(self, "AI'a Gönderilen Canlı Fabrika Verisi (JSON)")
        ctx_card.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.context_box = ctk.CTkTextbox(
            ctx_card,
            height=190,
            fg_color="#162032",
            border_width=1,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_SECONDARY,
            font=("Consolas", 11),
        )
        self.context_box.pack(fill="both", expand=True, padx=14, pady=(0, 14))

    def _ask_question(self, question: str) -> None:
        self.question_entry.delete(0, "end")
        self.question_entry.insert(0, question)

        rec = self.assistant.analyze(self.simulator, question)
        self.last_recommendation = rec

        formatted = (
            f"Çalışma Modu: {rec.mode_label}\n"
            f"────────────────────────────────────────\n"
            f"1. Sorun Tespiti:\n   {rec.problem_identification}\n\n"
            f"2. Açıklama:\n   {rec.explanation}\n\n"
            f"3. Önerilen Aksiyon:\n   {rec.recommended_action}\n\n"
            f"4. Beklenen Operasyonel Etki:\n   {rec.expected_impact}\n\n"
            f"5. Öncelik Seviyesi: {rec.priority}"
        )
        self.result_box.configure(state="normal")
        self.result_box.delete("1.0", "end")
        self.result_box.insert("1.0", formatted)
        self.result_box.configure(state="disabled")

        if rec.suggested_decision_code and rec.suggested_decision_code != "none":
            self.apply_btn.configure(state="normal")
            self.apply_hint.configure(
                text=f"Önerilen karar kodu: {rec.suggested_decision_code}",
                text_color=STATUS_GREEN,
            )
        else:
            self.apply_btn.configure(state="disabled")
            self.apply_hint.configure(
                text="Doğrudan uygulanacak otomatik karar kodu yok.",
                text_color=TEXT_SECONDARY,
            )

    def _apply_recommended(self) -> None:
        if not self.last_recommendation:
            return
        code = self.last_recommendation.suggested_decision_code
        if not code or code == "none":
            return
        record = self.simulator.apply_management_decision(code)
        delta = self.simulator.evaluate_decision_impact(record)
        if self.on_state_changed:
            self.on_state_changed()
        messagebox.showinfo(
            "Karar Uygulandı",
            f"{record.decision_name} uygulandı.\n\n"
            f"Saatlik Kapasite: {record.before_metrics['hourly_capacity']:.0f} → "
            f"{record.after_metrics['hourly_capacity']:.0f} ad/sa ({delta['capacity_delta']:+.1f})\n"
            f"Makine Kullanılabilirliği: %{record.before_metrics['machine_availability_pct']:.1f} → "
            f"%{record.after_metrics['machine_availability_pct']:.1f}\n"
            f"Değerlendirme: {delta['verdict']}",
        )

    def refresh(self) -> None:
        """Update provider mode indicator and live factory JSON context preview."""
        label, is_live = self.assistant.get_active_provider_info()
        self.mode_label.configure(
            text=f"Aktif AI Modu: {label}",
            text_color=STATUS_GREEN if is_live else STATUS_AMBER,
        )

        context_json = json.dumps(
            build_factory_context(self.simulator), ensure_ascii=False, indent=2
        )
        self.context_box.configure(state="normal")
        self.context_box.delete("1.0", "end")
        self.context_box.insert("1.0", context_json)
        self.context_box.configure(state="disabled")
