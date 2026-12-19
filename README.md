# AI Smart Factory Simulator

An interactive, AI-supported desktop manufacturing simulator for an **Automotive Seat Assembly (`Otomobil Koltuk Mekanizması Montajı`)** factory, developed in Python for Industrial Engineering decision-making demonstrations.

> **Language Design:** This repository documentation (`README.md`) is written in English, while the desktop application user interface is entirely in Turkish (`Türkiye Turkish`).

---

## Project Description

**AI Smart Factory Simulator** models an end-to-end automotive parts assembly line across six sequential production stages, five virtual machines, a bill-of-materials (BOM) inventory system, quality inspection, and operational incident simulation.

Rather than displaying static charts, every KPI is computed dynamically by a modular Python simulation engine:
- Machine failures reduce stage capacity or halt the line and accumulate downtime.
- Production consumes raw materials according to the product BOM; zero stock stops production.
- Quality parameters determine accepted vs. defective units across four defect categories and calculate scrap/rework costs.
- Management decisions modify the live simulation state and record calculated **before vs. after** KPI comparisons.
- An integrated **AI Assistant** inspects structured live factory telemetry and provides Turkish problem diagnosis, priority levels, and actionable recommendations via **OpenAI / Anthropic Claude APIs** or a clearly labeled offline **Rule-Based Demo Mode**.

---

## Main Features

- **Real-Time Simulation Engine**: Start, pause, resume, step one hour at a time, adjust simulation clock speed, configure production lines, shifts, and line speed multiplier, or reset to factory defaults.
- **Central Factory Configuration (`Fabrika Parametreleri`)**: Configure Production, Inventory, Supplier, Machine, and Quality parameters centrally—every change directly affects simulation math and capacities.
- **6 Production Stages & OEE (`Üretim Yönetimi`)**: Raw Material Reception (`Hammadde Kabul`), Component Preparation (`Parça Hazırlama`), Mechanical Assembly (`Mekanik Montaj`), Quality Control (`Kalite Kontrol`), Packaging (`Paketleme`), and Finished Goods Storage (`Mamül Deposu`) with OEE (`Availability × Performance × Quality`), throughput, cycle time, and bottleneck analysis.
- **Advanced Machine Monitoring (`Makine Takibi`)**: Monitor and configure 5 virtual machines (`MAK-01`–`MAK-05`), start/stop/idle (`Boşta`) machines, configure breakdown probability and repair times, trigger failures, repair machines, and schedule preventive/corrective maintenance.
- **Advanced Inventory Management (`Stok Yönetimi`)**: Dynamically add, edit, or delete materials (with dependency checks), track 5 default BOM materials (`Metal iskelet`, `Ayar mekanizması`, `Cıvata ve vidalar`, `Bağlantı parçaları`, `Ambalaj malzemesi`), compute Reorder Points (`ROP = Avg Daily Demand × Lead Time + Safety Stock`), classify 5 stock statuses, track holding/shortage costs, and audit movement history.
- **Procurement & Supplier Management (`Satın Alma ve Tedarik`)**: Create and track Purchase Orders (`Taslak` to `Teslim Edildi` / `Gecikti`), prevent duplicate inventory receipts, simulate configurable supplier delays, and monitor supplier reliability KPIs.
- **Advanced Quality Control (`Kalite Kontrol`)**: Track inspected, accepted, rework, scrap, and defective counts across 4 defect types (`Yanlış montaj`, `Eksik parça`, `Gevşek bağlantı`, `Ölçü hatası`) with First Pass Yield (FPY), Cost of Poor Quality (COPQ), and Pareto analysis.
- **Incident & Problem Simulation (`Arıza ve Olaylar`)**: Trigger Scenarios A–E (Machine Failure, Material Shortage, High Defect Rate, Supplier Delay, and Simultaneous Multi-Problem Scenarios) with an interactive Event Log.
- **Isolated What-If Scenario Analysis (`Senaryo Analizi`)**: Clone the factory into isolated temporary environments to compare baseline, capacity-expansion, or reliability-improvement scenarios without mutating the active simulation.
- **Management Decision System**: Apply operational decisions (repair, stock replenishment, inspection boost, speed adjustment, preventive maintenance, urgent order priority, bottleneck capacity reallocation) and measure calculated before/after KPI deltas.
- **AI Factory Assistant (`AI Asistanı`)**: Supports OpenAI API, Anthropic Claude API, and an offline Demo Mode grounded in full factory telemetry (OEE, bottleneck, procurement, FPY/COPQ, scenarios), clearly separating `[Gerçek Veri]`, `[Hesaplanan]`, and `[Tahmin]` with 1-click decision execution.
- **6-Category Reporting & Exports (`Raporlar`)**: Analyze Production, Inventory, Procurement, Machine, Quality, and Financial reports, compare **Before Problem / During Problem / After Decision**, filter by hour range, and export UTF-8 BOM CSV or printable HTML reports.
- **SQLite Persistence & Schema Migrations**: Saves simulation state, suppliers, purchase orders, scenario results, history, incidents, and decision comparisons locally with automatic backward-compatible `ALTER TABLE` migrations.

---

## Technologies Used

- **Python 3.12** (`tkinter`, `sqlite3`, `csv`, `json`, `dataclasses`)
- **Streamlit** — Interactive multi-page dark-navy web interface (`streamlit_app.py`)
- **CustomTkinter 6.0** — Preserved dark-navy desktop UI (`run.py`)
- **Matplotlib 3.11** — Embedded production, quality, Pareto, machine, inventory, scenario, and comparison charts
- **python-dotenv** — Safe `.env` credential management
- **OpenAI & Anthropic Python SDKs** — Optional live generative AI integration
- **Pytest** — Automated unit, integration, desktop smoke, and Streamlit web UI testing

---

## Installation Instructions (Windows)

1. **Clone or download the repository:**
   ```powershell
   git clone <your-repo-url>
   cd AI-Smart-Factory
   ```

2. **Create and activate a Python virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script activation, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once.)*

3. **Install dependencies:**
   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. *(Optional)* **Configure AI API credentials:**
   Copy `.env.example` to `.env` and fill in your API key (see [AI Integration](#ai-integration) below). Without `.env`, the app runs in offline **Demo Mode**.

---

## How to Run the Application

### Option A: Desktop Application (CustomTkinter)
```powershell
.\.venv\Scripts\python.exe run.py
```

### Option B: Web Application (Streamlit)
```powershell
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

To run the automated test suite (covering simulation, desktop UI, and Streamlit web UI):

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

---

## Deploying to Streamlit Community Cloud

1. Push your latest code to your GitHub repository (`https://github.com/parastoophm/ai-smart-factory`).
2. Sign in to [share.streamlit.io](https://share.streamlit.io) with GitHub and click **New app**.
3. Select:
   - **Repository:** `parastoophm/ai-smart-factory`
   - **Branch:** `web` (or `main` once merged)
   - **Main file path:** `streamlit_app.py`
4. Open **Advanced settings -> Secrets** and configure AI credentials if desired (see `.streamlit/secrets.toml.example`):
   ```toml
   AI_PROVIDER = "demo"
   # Or set AI_PROVIDER = "openai" / "anthropic" with your API key
   ```
5. Click **Deploy**.

### Cloud Database, Persistence & PostgreSQL/Supabase Readiness
- In the web version, each browser session receives an isolated SQLite database in the system temporary directory so concurrent visitors do not overwrite each other's factory state.
- `FactoryDatabase` (`app/data/database.py`) uses safe context-managed connections and automatic backward-compatible schema migrations (`_ensure_columns()`), preserving existing `settings`, `materials`, `suppliers`, `purchase_orders`, `machines`, `production_records`, `quality_records`, `inventory_movements`, `incidents`, `decisions`, and `scenario_results`.
- **Streamlit Community Cloud limitation:** The container filesystem is ephemeral. State persists across reruns and page navigation during an active session, but resets when the app restarts, redeploys, or wakes from sleep.
- **Migrating to PostgreSQL / Supabase:** No external database driver is required for local/cloud demo usage. For durable multi-user persistence, add `psycopg[binary]` (or `sqlalchemy`) to `requirements.txt`, configure `DATABASE_URL` in environment variables or Streamlit Secrets (never hardcode credentials), and adapt the persistence adapter in `app/data/database.py`.

---

## Project Architecture

```text
ai-smart-factory/
├── app/
│   ├── main.py                     # Desktop window, 9-page sidebar navigation, simulation timer
│   ├── simulation/
│   │   ├── factory.py              # Central FactorySimulator coordinator
│   │   ├── production.py           # Hourly throughput, OEE, bottleneck & cost calculations
│   │   ├── machines.py             # Machine state transitions, stochastic breakdowns & maintenance
│   │   ├── inventory.py            # Dynamic BOM CRUD, ROP, stock statuses, holding/shortage costs
│   │   ├── procurement.py          # Purchase order lifecycle, supplier KPIs & delay simulation
│   │   ├── quality.py              # FPY, COPQ, rework/scrap modeling & Pareto analysis
│   │   ├── incidents.py            # Scenarios A–E & Event Log tracking
│   │   ├── decisions.py            # Management decisions & before/after comparisons
│   │   ├── scenarios.py            # Isolated what-if scenario runner & presets
│   │   └── reports.py              # 6-category reports, HTML printable export & UTF-8 BOM CSV export
│   ├── web/
│   │   ├── session.py              # Isolated per-session SQLite DB & clock formatting
│   │   ├── theme.py                # Dark-navy Streamlit CSS & KPI card helpers
│   │   └── pages/                  # 12 Streamlit pages:
│   │       ├── ana_panel.py        # Main dashboard KPIs & charts
│   │       ├── fabrika_parametreleri.py # Central A–E factory configuration
│   │       ├── uretim.py           # Production planning, OEE, bottleneck & decisions
│   │       ├── makineler.py        # Machine monitoring, configuration & maintenance
│   │       ├── stok.py             # Dynamic inventory CRUD, ROP & movement history
│   │       ├── satinalma.py        # Purchase orders & supplier performance
│   │       ├── kalite.py           # Quality KPIs, FPY/COPQ & Pareto chart
│   │       ├── olaylar.py          # Incident scenarios A–E & event log
│   │       ├── senaryolar.py       # Isolated scenario comparison
│   │       ├── ai_asistani.py      # AI decision support & 1-click decision apply
│   │       ├── raporlar.py         # 6-category reporting, CSV & HTML export
│   │       └── ayarlar.py          # Global settings, reset & cloud DB notes
│   ├── dashboard/                  # Preserved CustomTkinter desktop UI modules
│   ├── ai/
│   │   ├── prompts.py              # Structured JSON factory telemetry & Turkish prompts
│   │   ├── recommendations.py      # Structured recommendation model & Demo Mode rules
│   │   └── assistant.py            # OpenAI / Anthropic / Demo Mode integration
│   └── data/
│       ├── models.py               # Domain dataclasses & Turkish status constants
│       ├── initial_data.py         # Baseline IE assumptions (marked with # VARSAYIM)
│       └── database.py             # SQLite schema, safe migrations, save/load & reset
├── assets/                         # Screenshots and visual assets
├── tests/                          # Automated simulation, web, desktop & advanced feature tests
├── .env.example                    # Safe environment variable template
├── .gitignore                      # Excludes .env, .venv, __pycache__, and *.db
├── requirements.txt                # Python dependencies
├── README.md                       # Project documentation
├── run.py                          # Desktop application entry point
└── streamlit_app.py                # Streamlit web application entry point
```

---

## Industrial Engineering Assumptions

All capacity values (`60` units/hour bottleneck at Mechanical Assembly, `480` units/8-hour shift target), processing times, BOM consumption quantities, unit costs, and degraded multi-machine fallback rates (`40%` backup capacity when one of two assembly machines stops) are **simplified Industrial Engineering assumptions** for educational simulation rather than real factory measurements. They are explicitly marked with `# VARSAYIM` in `app/data/initial_data.py` and `app/simulation/production.py`.

---

## Example Factory Scenarios & Classroom Demo

### Built-in Problem Scenarios (`Arıza ve Olaylar`)
- **Scenario A — Machine Failure:** `MAK-02` (`Montaj Makinesi`) stops unexpectedly; stage capacity drops, downtime increases, and machine availability falls to 80%.
- **Scenario B — Raw Material Shortage:** `Metal iskelet` drops to critical levels, triggering stock warnings and limiting or halting production.
- **Scenario C — Increased Defect Rate:** Base defect rate spikes to 18%, reducing accepted output and raising defect costs.
- **Scenario D — Supplier Delivery Delay:** Incoming `Metal iskelet` replenishment is postponed, risking stockout during subsequent hours.
- **Scenario E — Multiple Problems:** Activates Scenarios A, B, and C simultaneously to demonstrate combined bottleneck effects.

### 5–7 Minute Classroom Demonstration Flow
1. Open **Ana Panel** and advance 1–2 hours to demonstrate normal operations (`60 units/hr`, `100%` machine availability).
2. Show production targets, machine statuses, inventory levels, and quality metrics.
3. Open **Arıza ve Olaylar** and trigger **Senaryo A (Montaj Makinesi Arızası)**.
4. Advance 1 hour and show the drop in output (`24 units/hr`) and increased downtime.
5. Open **AI Asistanı** and ask: `"Fabrikamızdaki mevcut üretim problemini analiz et ve en uygun çözümü öner."`
6. Review the AI's structured 5-part Turkish diagnosis and priority level.
7. Click **`✓ Önerilen Yönetim Kararını Uygula`** to repair `MAK-02`.
8. Advance 1 hour and confirm production recovers to `60 units/hr`.
9. Open **Raporlar** to visually compare **Problem Öncesi**, **Problem Sırasında**, and **Karar Sonrası** performance and export the CSV report.

---

## AI Integration

Create a `.env` file in the project root (never commit `.env` to GitHub) based on `.env.example`:

```env
# Options: "demo", "openai", "anthropic"
AI_PROVIDER=demo

OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini

ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-3-5-sonnet-latest
```

- **Live AI Mode:** Set `AI_PROVIDER=openai` (with `OPENAI_API_KEY`) or `AI_PROVIDER=anthropic` (with `ANTHROPIC_API_KEY`).
- **Offline Demo Mode:** Leave `AI_PROVIDER=demo` or omit keys. The UI clearly labels this mode as **Demo Modu (Kural Tabanlı Analiz — Gerçek AI API Değil)** so it is never misrepresented as a generative AI model.

---

## Screenshots

*(Add screenshots captured during your classroom preparation to `assets/` and link them below.)*

- `assets/dashboard_ana_panel.png` — Main Dashboard (`Ana Panel`)
- `assets/incidents_and_ai.png` — Incident Simulation & AI Assistant
- `assets/reports_comparison.png` — Before / During / After Performance Comparison

---

## Team Contribution

Industrial Engineering University AI Project Team:

| Team Member | Role & Contributions |
|---|---|
| **Student 1** | Simulation Engine, Industrial Engineering Assumptions, Management Decisions |
| **Student 2** | Desktop UI/UX (CustomTkinter & Matplotlib Dashboards), Reporting & CSV Export |
| **Student 3** | AI Assistant Integration (OpenAI/Anthropic + Demo Mode), SQLite Persistence & Testing |
