# NetSage AI — AI-Assisted Network Troubleshooting Assistant

**Cisco AICTE Virtual Internship Program 2026 — Artificial Intelligence Track**

NetSage AI is a lightweight, human-in-the-loop diagnostic assistant designed for Cisco Packet Tracer lab troubleshooting scenarios. It combines deterministic pattern matching with Google Gemini structured reasoning and a mandatory human review gate before any remediation step is approved.

---

## Demo Video

Watch the complete NetSage AI application demonstration:

[**Watch NetSage AI Demo Video**](https://drive.google.com/file/d/1F1BBtnjd0bgPiherSJ9qrIo77tjqANxt/view?usp=sharing)

The demonstration covers the application's workflow, network diagnosis, AI-generated insights, suggested corrective CLI commands, and human review process.

---

## 1. Features
* **Case Exploration:** Interactive browser for 30 multi-domain Cisco Packet Tracer lab scenarios (`cases.csv`).
* **Deterministic Rule Checker (`src/checker.py`):** Standalone Python engine executing regex-based checks for administrative shutdowns, missing DHCP helpers, PAT omissions, trunking misconfigurations, duplicate IPs, and subnet mismatches.
* **Structured AI Diagnostic Engine (`src/engine.py`):** Utilizes Google Gemini (`gemini-2.5-flash`) via the official `google-genai` SDK to generate strict JSON containing `root_cause`, `osi_layer`, `confidence`, `evidence`, `next_command`, and `fix_steps`.
* **Zero-Hallucination Evidence Validation:** Verifies that AI-cited evidence matches verbatim tokens from show-command outputs.
* **Mandatory Human-in-the-Loop Gate:** Operator controls to **Accept**, **Edit**, or **Reject** diagnoses with mandatory reason logging.
* **Dynamic Responsible AI Audit Log (`docs/responsible_ai_log.csv`):** Tracks operator decisions, overrides, and live agreement statistics without fabricated metrics.
* **Operations Dashboard:** Real-time metrics and charts for dataset concepts, severity distributions, and operator agreement rates.

---

## 2. Architecture

```text
                    cases.csv (30 Cisco Lab Scenarios)
                                  │
                                  ▼
                     ┌──────────────────────────┐
                     │ Streamlit UI (src/app.py) │
                     └────────────┬─────────────┘
                                  │
            ┌─────────────────────┴─────────────────────┐
            ▼                                           ▼
┌─────────────────────────┐                 ┌─────────────────────────┐
│ Deterministic Checker   │                 │ LLM Diagnostic Engine   │
│     (src/checker.py)    │                 │     (src/engine.py)     │
│  - Admin Down           │                 │  - Strict JSON Schema   │
│  - DHCP Helper          │                 │  - Verbatim Evidence    │
│  - NAT Overload / PAT   │                 │  - Cisco IOS CLI Fix    │
│  - VLAN / Trunk / Mode  │                 │  - Evidence Validator   │
│  - Duplicate IP         │                 └────────────┬────────────┘
│  - Subnet Boundary      │                              │
└───────────┬─────────────┘                              │
            │                                            │
            └─────────────────────┬──────────────────────┘
                                  ▼
                       Case Diagnostic Display
                                  │
                                  ▼
                     ┌──────────────────────────┐
                     │ Mandatory Human Review   │
                     │  - Accept Fix            │
                     │  - Edit Fix / CLI        │
                     │  - Reject Diagnosis      │
                     └────────────┬─────────────┘
                                  │
                                  ▼
                     docs/responsible_ai_log.csv
                                  │
                                  ▼
                   Operations Dashboard & Metrics
```

---

## 3. Folder Structure

```text
cisco_netsage_ai/
├── cases.csv                      # Primary dataset of 30 Cisco Packet Tracer lab cases
├── prompts/
│   └── diagnose_prompt.md         # System prompt, schema definition, and few-shot examples
├── src/
│   ├── checker.py                 # Deterministic Python rule checker
│   ├── engine.py                  # Gemini LLM caller, parser, and evidence validator
│   └── app.py                     # Streamlit operations dashboard & HITL review gate
├── docs/
│   └── responsible_ai_log.csv     # Dynamic audit log of human review decisions
├── requirements.txt               # Minimal Python dependencies
└── README.md                      # Project documentation
```

---

## 4. Installation

```bash
# Clone or navigate to the repository
cd cisco_netsage_ai

# Install minimal dependencies
pip install -r requirements.txt
```

---

## 5. API Key Setup

Set your Google Gemini API key as an environment variable:

```bash
# Windows PowerShell
$env:GEMINI_API_KEY="your_api_key_here"

# Linux / macOS / Bash
export GEMINI_API_KEY="your_api_key_here"
```

Alternatively, enter the API key directly into the sidebar password field in the Streamlit application.

---

## 6. How to Run

### Run the Interactive Dashboard:
```bash
streamlit run src/app.py
```

### Run Standalone Rule Checker Self-Test (No API Key Required):
```bash
python src/checker.py
```

---

## 7. How Human Review Works

1. **Select a Case:** Choose any case from `NET-001` to `NET-030`.
2. **Review Observable Evidence:** Inspect symptom, topology, and raw `show_outputs`.
3. **Inspect Deterministic Findings:** Review rule matches triggered by `src/checker.py`.
4. **Generate AI Diagnosis:** Click **Run AI Diagnosis** to receive structured JSON root-cause analysis, OSI layer, confidence, verified evidence, and CLI remediation commands.
5. **Operator Decision Gate:**
   * **Accept:** Operator agrees with the diagnosis; logged as `Accepted`.
   * **Edit:** Operator modifies root cause or CLI commands in an interactive form; logged as `Edited` with override notes.
   * **Reject:** Operator marks diagnosis as invalid/inaccurate and records the true root cause; logged as `Rejected`.

---

## 8. How the Responsible AI Log Works

All operator decisions are appended in real time to `docs/responsible_ai_log.csv` with fields:
* `timestamp`, `case_id`, `ai_root_cause`, `ai_confidence`, `human_decision`, `human_correction`, `reason_for_override`

**Agreement Rate Calculation:**
$$\text{Agreement Rate} = \frac{\text{Count of Accepted Decisions}}{\text{Total Reviewed Decisions}} \times 100\%$$

If no reviews exist yet, the dashboard displays `No reviews yet` rather than a fabricated percentage.

---

## 9. Safety & Limitations

* **No Automated Execution:** The application is an advisory assistant only. It never connects to live network devices or automatically executes CLI commands.
* **Lab Scope:** Designed specifically for Cisco Packet Tracer educational topologies across VLAN, Gateway, DHCP, DNS, Routing, ACL, NAT, and Wireless domains.
