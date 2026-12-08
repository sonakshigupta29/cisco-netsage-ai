"""
src/app.py - NetSage AI: AI-Assisted Network Troubleshooting Assistant
Interactive Streamlit Operations Dashboard with Deterministic Validation and Human Review Gate.
"""

import os
import sys
import datetime
from pathlib import Path
import pandas as pd
import streamlit as st

# Ensure project root is in sys.path for local module imports
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.checker import run_deterministic_checks
from src.engine import diagnose_case, get_api_key

# Page Configuration
st.set_page_config(
    page_title="NetSage AI - Cisco Network Troubleshooter",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded"
)

# File Paths
DATASET_PATH = BASE_DIR / "cases.csv"
AUDIT_LOG_PATH = BASE_DIR / "docs" / "responsible_ai_log.csv"


def load_dataset() -> pd.DataFrame:
    """Loads cases.csv dataset with error handling."""
    if not DATASET_PATH.exists():
        st.error(f"Dataset not found at {DATASET_PATH}. Please ensure cases.csv exists in the project root.")
        return pd.DataFrame()
    try:
        df = pd.read_csv(DATASET_PATH)
        return df
    except Exception as e:
        st.error(f"Failed to load dataset: {e}")
        return pd.DataFrame()


def load_audit_log() -> pd.DataFrame:
    """Loads responsible_ai_log.csv or initializes it if not found."""
    if not AUDIT_LOG_PATH.exists():
        AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        df = pd.DataFrame(columns=[
            "timestamp", "case_id", "ai_root_cause", "ai_confidence",
            "human_decision", "human_correction", "reason_for_override"
        ])
        df.to_csv(AUDIT_LOG_PATH, index=False)
        return df
    try:
        df = pd.read_csv(AUDIT_LOG_PATH)
        return df
    except Exception:
        return pd.DataFrame(columns=[
            "timestamp", "case_id", "ai_root_cause", "ai_confidence",
            "human_decision", "human_correction", "reason_for_override"
        ])


def record_audit_decision(case_id: str, ai_diagnosis: dict, decision: str, correction: str = "", reason: str = ""):
    """Appends a human review decision to responsible_ai_log.csv."""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    root_cause = ai_diagnosis.get("root_cause", "N/A") if isinstance(ai_diagnosis, dict) else "N/A"
    confidence = ai_diagnosis.get("confidence", "N/A") if isinstance(ai_diagnosis, dict) else "N/A"

    new_entry = {
        "timestamp": timestamp,
        "case_id": case_id,
        "ai_root_cause": root_cause,
        "ai_confidence": confidence,
        "human_decision": decision,
        "human_correction": correction.strip(),
        "reason_for_override": reason.strip(),
    }

    df = load_audit_log()
    df = pd.concat([df, pd.DataFrame([new_entry])], ignore_index=True)
    df.to_csv(AUDIT_LOG_PATH, index=False)
    st.toast(f"Decision recorded as '{decision}' in Responsible AI Log!", icon="✅")


# Main Application
def main():
    st.title("NetSage AI")
    st.caption("AI-Assisted Network Troubleshooting Assistant with Deterministic Validation & Human Oversight")

    # Load Data
    df_cases = load_dataset()
    if df_cases.empty:
        st.stop()

    # Sidebar: Setup & Case Selection
    st.sidebar.header("Configuration & Case Selection")
    
    # API Key Input (Sidebar fallback)
    existing_key = get_api_key()
    user_api_key = st.sidebar.text_input(
        "Gemini API Key",
        value=existing_key or "",
        type="password",
        help="Provide your Google Gemini API key if not set via environment variable GEMINI_API_KEY."
    )

    st.sidebar.divider()

    # Filter by Concept or Severity
    concept_list = ["All Concepts"] + sorted(list(df_cases["concept_tag"].dropna().unique()))
    selected_concept = st.sidebar.selectbox("Filter by Concept Tag", concept_list)

    if selected_concept != "All Concepts":
        filtered_df = df_cases[df_cases["concept_tag"] == selected_concept]
    else:
        filtered_df = df_cases

    # Case Selection Dropdown
    case_options = filtered_df["case_id"].tolist()
    if not case_options:
        st.sidebar.warning("No cases match the selected filter.")
        st.stop()

    def format_case_label(cid):
        row = df_cases[df_cases["case_id"] == cid].iloc[0]
        return f"{cid} - {row['symptom'][:45]}..."

    selected_case_id = st.sidebar.selectbox(
        "Select Case ID",
        case_options,
        format_func=format_case_label
    )

    # Fetch Selected Case Data
    case_row = df_cases[df_cases["case_id"] == selected_case_id].iloc[0]
    case_dict = case_row.to_dict()

    # Initialize Session State for AI response per case
    if "current_case_id" not in st.session_state or st.session_state["current_case_id"] != selected_case_id:
        st.session_state["current_case_id"] = selected_case_id
        st.session_state["ai_result"] = None
        st.session_state["review_mode"] = None

    # Tabbed View for Workspace and Analytics
    tab_diag, tab_dashboard, tab_audit = st.tabs([
        "🔍 Case Diagnostics & Human Review",
        "📊 Operations & Agreement Metrics",
        "📋 Responsible AI Audit Log"
    ])

    # -------------------------------------------------------------
    # TAB 1: Case Diagnostics & Human Review
    # -------------------------------------------------------------
    with tab_diag:
        col_meta1, col_meta2, col_meta3, col_meta4 = st.columns(4)
        col_meta1.metric("Case ID", case_dict.get("case_id", ""))
        col_meta2.metric("Concept Tag", case_dict.get("concept_tag", ""))
        col_meta3.metric("OSI Layer", case_dict.get("osi_layer", ""))
        col_meta4.metric("Severity", case_dict.get("severity", ""))

        st.subheader("1. Observable Network State")
        col_sym, col_top = st.columns(2)
        with col_sym:
            st.markdown("**Reported Symptom:**")
            st.info(case_dict.get("symptom", "N/A"))
        with col_top:
            st.markdown("**Topology Note:**")
            st.info(case_dict.get("topology_note", "N/A"))

        st.markdown("**Captured Show-Command Output:**")
        st.code(case_dict.get("show_outputs", "N/A"), language="cisco")

        st.divider()

        # Step 2: Deterministic Rule Checker
        st.subheader("2. Deterministic Rule Checker")
        checker_result = run_deterministic_checks(case_dict)
        if checker_result["rule_triggered"]:
            st.warning(f"⚠️ **Rule Triggered: `{checker_result['rule_name']}`**\n\n{checker_result['anomaly_details']}")
        else:
            st.success(f"✅ **Static Check Passed:** {checker_result['anomaly_details']}")

        st.divider()

        # Step 3: AI Diagnostic Engine
        st.subheader("3. AI Diagnostic Engine")
        
        col_btn, col_info = st.columns([1, 3])
        with col_btn:
            run_ai = st.button("🚀 Run AI Diagnosis", type="primary", use_container_width=True)

        if run_ai:
            with st.spinner("Analyzing show outputs and evaluating root cause..."):
                st.session_state["ai_result"] = diagnose_case(case_dict, api_key=user_api_key)
                st.session_state["review_mode"] = None

        ai_res = st.session_state.get("ai_result")

        if ai_res:
            if not ai_res.get("success", False):
                st.error(f"❌ {ai_res.get('error', 'Unknown diagnosis error.')}")
            else:
                st.markdown("### 🤖 AI Diagnostic Output")
                
                c_rc, c_osi, c_conf = st.columns([2, 1, 1])
                c_rc.markdown(f"**Root Cause:**\n{ai_res.get('root_cause', '')}")
                c_osi.markdown(f"**OSI Layer:**\n`{ai_res.get('osi_layer', '')}`")
                c_conf.markdown(f"**Confidence:**\n`{ai_res.get('confidence', '')}`")

                st.markdown("**Evidence Cited by AI:**")
                if ai_res.get("evidence_validated", False):
                    st.success(f"✓ **Verified in Input:** \"{ai_res.get('evidence', '')}\"")
                else:
                    st.warning(f"⚠️ **Warning:** {ai_res.get('evidence_warning', '')}\n\nCited: \"{ai_res.get('evidence', '')}\"")

                st.markdown(f"**Recommended Next Verification Command:** `{ai_res.get('next_command', '')}`")
                
                st.markdown("**Proposed Fix Steps (Informational Only - Manual Review Required):**")
                fix_steps = ai_res.get("fix_steps", [])
                if isinstance(fix_steps, list):
                    st.code("\n".join(fix_steps), language="cisco")
                else:
                    st.code(str(fix_steps), language="cisco")

                st.divider()

                # Step 4: Mandatory Human-in-the-Loop Review Gate
                st.subheader("4. Mandatory Human Review Gate")
                st.caption("Safety Rule: Automated configuration execution is prohibited. Review, edit, or reject before recording.")

                col_acc, col_ed, col_rej = st.columns(3)
                
                with col_acc:
                    if st.button("✅ Accept Diagnosis & Fix", use_container_width=True):
                        record_audit_decision(
                            case_id=selected_case_id,
                            ai_diagnosis=ai_res,
                            decision="Accepted",
                            correction="",
                            reason="Human operator verified and approved AI diagnosis."
                        )
                        st.session_state["review_mode"] = "accepted"

                with col_ed:
                    if st.button("✏️ Edit Diagnosis / Fix", use_container_width=True):
                        st.session_state["review_mode"] = "edit"

                with col_rej:
                    if st.button("❌ Reject Diagnosis", use_container_width=True):
                        st.session_state["review_mode"] = "reject"

                # Edit Form
                if st.session_state.get("review_mode") == "edit":
                    st.markdown("#### Edit AI Recommendation")
                    with st.form("edit_form"):
                        edited_root_cause = st.text_area("Corrected Root Cause", value=ai_res.get("root_cause", ""))
                        default_fix = "\n".join(fix_steps) if isinstance(fix_steps, list) else str(fix_steps)
                        edited_fix = st.text_area("Corrected Fix Steps", value=default_fix)
                        edit_reason = st.text_input("Reason for Edit / What did AI get wrong or miss?", value="Modified CLI parameters for network safety.")
                        submit_edit = st.form_submit_button("Submit Edited Decision", type="primary")

                        if submit_edit:
                            record_audit_decision(
                                case_id=selected_case_id,
                                ai_diagnosis=ai_res,
                                decision="Edited",
                                correction=f"Root Cause: {edited_root_cause} | Fix: {edited_fix}",
                                reason=edit_reason
                            )
                            st.session_state["review_mode"] = None

                # Reject Form
                if st.session_state.get("review_mode") == "reject":
                    st.markdown("#### Reject AI Recommendation")
                    with st.form("reject_form"):
                        rej_cause = st.text_input("True Network Root Cause", value="")
                        rej_reason = st.text_area("Reason for Rejection (e.g., AI hallucinated evidence, wrong protocol layer)", value="")
                        submit_rej = st.form_submit_button("Submit Rejection", type="primary")

                        if submit_rej:
                            if not rej_reason.strip():
                                st.error("Please enter a reason for rejecting the diagnosis.")
                            else:
                                record_audit_decision(
                                    case_id=selected_case_id,
                                    ai_diagnosis=ai_res,
                                    decision="Rejected",
                                    correction=f"Correct Cause: {rej_cause}",
                                    reason=rej_reason
                                )
                                st.session_state["review_mode"] = None

    # -------------------------------------------------------------
    # TAB 2: Operations & Agreement Metrics
    # -------------------------------------------------------------
    with tab_dashboard:
        st.subheader("Operations & Diagnostic Metrics")
        
        audit_df = load_audit_log()
        total_cases = len(df_cases)
        total_reviews = len(audit_df)
        
        # Calculate dynamic agreement rate
        if total_reviews > 0 and "human_decision" in audit_df.columns:
            decisions = audit_df["human_decision"].value_counts().to_dict()
            accepted_count = decisions.get("Accepted", 0)
            edited_count = decisions.get("Edited", 0)
            rejected_count = decisions.get("Rejected", 0)
            agreement_rate_str = f"{(accepted_count / total_reviews) * 100:.1f}%"
        else:
            accepted_count = 0
            edited_count = 0
            rejected_count = 0
            agreement_rate_str = "No reviews yet"

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Dataset Cases", total_cases)
        m2.metric("Reviewed Cases", total_reviews)
        m3.metric("AI-Human Agreement Rate", agreement_rate_str)
        m4.metric("Decisions Breakdown", f"{accepted_count} Acc / {edited_count} Edit / {rejected_count} Rej")

        st.divider()

        c_chart1, c_chart2 = st.columns(2)
        with c_chart1:
            st.markdown("#### Dataset Cases by Concept Tag")
            concept_counts = df_cases["concept_tag"].value_counts()
            st.bar_chart(concept_counts)

        with c_chart2:
            st.markdown("#### Dataset Cases by Severity")
            sev_counts = df_cases["severity"].value_counts()
            st.bar_chart(sev_counts)

    # -------------------------------------------------------------
    # TAB 3: Responsible AI Audit Log
    # -------------------------------------------------------------
    with tab_audit:
        st.subheader("Responsible AI Audit Log")
        st.caption("Chronological record of all human operator reviews, edits, and rejections.")

        audit_df = load_audit_log()
        if audit_df.empty:
            st.info("No human review records yet. Decisions made in the Diagnostics tab will appear here dynamically.")
        else:
            st.dataframe(audit_df, use_container_width=True)
            
            # Download button for audit export
            csv_data = audit_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Export Audit Log (CSV)",
                data=csv_data,
                file_name="responsible_ai_log.csv",
                mime="text/csv"
            )


if __name__ == "__main__":
    main()
