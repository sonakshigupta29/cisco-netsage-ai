"""
src/engine.py - Gemini LLM Diagnostic Engine for Cisco NetSage AI.
Handles prompt construction, API calling with google-genai, robust JSON parsing, and evidence validation.
"""

import os
import re
import json
from pathlib import Path
from typing import Dict, Any, Optional

# Load .env if python-dotenv is present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def get_api_key() -> Optional[str]:
    """
    Retrieves Gemini API key from environment variable or Streamlit secrets if available.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        try:
            import streamlit as st
            if hasattr(st, "secrets") and "GEMINI_API_KEY" in st.secrets:
                api_key = st.secrets["GEMINI_API_KEY"]
        except Exception:
            pass
    return api_key


def load_system_prompt() -> str:
    """
    Loads the system prompt from prompts/diagnose_prompt.md.
    """
    # Locate prompt file relative to current file or workspace root
    base_dir = Path(__file__).resolve().parent.parent
    prompt_path = base_dir / "prompts" / "diagnose_prompt.md"
    
    if prompt_path.exists():
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    
    # Minimal fallback prompt if file is inaccessible
    return (
        "You are a Cisco TAC network troubleshooting assistant. "
        "Analyze the provided network case and return ONLY a valid JSON object with: "
        "case_id, root_cause, osi_layer, confidence, evidence, next_command, fix_steps."
    )


def extract_json_payload(raw_text: str) -> Dict[str, Any]:
    """
    Extracts and parses a JSON object from raw LLM text output.
    Handles ```json ... ``` code blocks, leading/trailing conversational text, and raw JSON strings.
    """
    text = raw_text.strip()
    
    # Strip markdown code fences if present
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    # Try direct parse first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Find the outermost { ... } substring
    match = re.search(r"(\{.*\})", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not extract valid JSON from LLM response: {raw_text[:200]}...")


def validate_evidence(evidence_text: str, case_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validates whether the AI-cited evidence actually exists in the case input fields.
    Zero-hallucination compliance check.
    """
    if not evidence_text or not evidence_text.strip():
        return {
            "validated": False,
            "warning": "No evidence was cited in the AI response."
        }

    show_outputs = str(case_data.get("show_outputs", "") or "").lower()
    symptom = str(case_data.get("symptom", "") or "").lower()
    topology = str(case_data.get("topology_note", "") or "").lower()
    combined_source = f"{show_outputs} {symptom} {topology}"

    evidence_lower = evidence_text.lower().strip()

    # Exact substring match check
    if evidence_lower in combined_source:
        return {"validated": True, "warning": None}

    # Token overlap check for partial paraphrasing or sub-phrases
    tokens = [t for t in re.split(r"[^\w/.-]", evidence_lower) if len(t) > 3]
    if tokens:
        matching_tokens = [t for t in tokens if t in combined_source]
        overlap_ratio = len(matching_tokens) / len(tokens)
        if overlap_ratio >= 0.6:
            return {"validated": True, "warning": None}

    return {
        "validated": False,
        "warning": "Evidence validation warning: The cited evidence could not be verified as a verbatim match from show_outputs or case notes."
    }


def diagnose_case(case_data: Dict[str, Any], api_key: Optional[str] = None) -> Dict[str, Any]:
    """
    Calls Google Gemini API using google-genai to diagnose a network case.
    Returns structured result dictionary.
    """
    key = api_key or get_api_key()
    if not key:
        return {
            "success": False,
            "error": "Gemini API key is not configured. Please set the GEMINI_API_KEY environment variable or enter it in the dashboard.",
            "raw_response": None,
        }

    system_prompt = load_system_prompt()
    user_prompt = (
        f"Diagnose the following Cisco troubleshooting case:\n\n"
        f"- Case ID: {case_data.get('case_id', 'UNKNOWN')}\n"
        f"- Symptom: {case_data.get('symptom', '')}\n"
        f"- Topology Note: {case_data.get('topology_note', '')}\n"
        f"- Show Outputs: {case_data.get('show_outputs', '')}\n\n"
        f"Return ONLY a single valid JSON object meeting the required schema."
    )

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=key)
        
        # Use gemini-3.6-flash
        response = client.models.generate_content(
            model="gemini-3.6-flash",
            contents=f"{system_prompt}\n\n{user_prompt}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )

        raw_text = response.text or ""
        parsed_json = extract_json_payload(raw_text)

        # Validate mandatory schema fields
        required_fields = ["root_cause", "osi_layer", "confidence", "evidence", "next_command", "fix_steps"]
        missing_fields = [f for f in required_fields if f not in parsed_json]
        if missing_fields:
            return {
                "success": False,
                "error": f"AI response missing required schema fields: {', '.join(missing_fields)}",
                "raw_response": raw_text,
            }

        # Normalize fix_steps to list if returned as string
        fix_steps = parsed_json.get("fix_steps", [])
        if isinstance(fix_steps, str):
            fix_steps = [s.strip() for s in fix_steps.split("\n") if s.strip()]

        # Validate evidence against source case data
        evidence_check = validate_evidence(str(parsed_json.get("evidence", "")), case_data)

        return {
            "success": True,
            "case_id": parsed_json.get("case_id", case_data.get("case_id", "")),
            "root_cause": str(parsed_json.get("root_cause", "")),
            "osi_layer": str(parsed_json.get("osi_layer", "")),
            "confidence": str(parsed_json.get("confidence", "Medium")),
            "evidence": str(parsed_json.get("evidence", "")),
            "evidence_validated": evidence_check["validated"],
            "evidence_warning": evidence_check["warning"],
            "next_command": str(parsed_json.get("next_command", "")),
            "fix_steps": fix_steps,
            "raw_response": raw_text,
        }

    except Exception as e:
        return {
            "success": False,
            "error": f"AI diagnosis error: {str(e)}",
            "raw_response": None,
        }
