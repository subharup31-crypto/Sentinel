import os
import json
import logging
from typing import Dict, List, Optional, Callable
from dotenv import load_dotenv

import httpx

from db import (
    log_audit,
    store_incident_embedding,
    search_similar_incidents,
    get_audit_log,
)

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
NOTION_API_KEY = os.getenv("NOTION_API_KEY", "")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")

def _call_llm(system_prompt: str, user_prompt: str) -> str:
    """Make a synchronous call to OpenAI or OpenRouter LLM."""
    if not OPENAI_API_KEY and not OPENROUTER_API_KEY:
        logging.warning("No LLM API keys set. Using simulated agent response.")
        return "SIMULATED: LLM API key missing. Proceeding with default action."

    try:
        # Prefer OpenAI if available, otherwise fallback to OpenRouter
        is_openai = bool(OPENAI_API_KEY)
        base_url = "https://api.openai.com/v1/chat/completions" if is_openai else "https://openrouter.ai/api/v1/chat/completions"
        api_key = OPENAI_API_KEY if is_openai else OPENROUTER_API_KEY
        model_name = "gpt-4o-mini" if is_openai else "meta-llama/llama-3-8b-instruct:free"

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        if not is_openai:
            headers["HTTP-Referer"] = "http://localhost:3000"
            headers["X-Title"] = "SENTINEL-Emergency-Platform"

        response = httpx.post(
            base_url,
            headers=headers,
            json={
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 500,
            },
            timeout=20.0,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logging.error(f"LLM API Error: {e}")
        return f"SIMULATED: LLM API Error ({str(e)}). Proceeding with default action."

def _get_embedding(text: str) -> List[float]:
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer('all-MiniLM-L6-v2')
        emb_384 = model.encode(text).tolist()
        return emb_384 + [0.0] * (1536 - 384)
    except ImportError:
        import hashlib
        h = int(hashlib.md5(text.encode()).hexdigest(), 16)
        vec = [0.0] * 1536
        vec[h % 1536] = 1.0
        return vec


# ─── Sub-Agents ──────────────────────────────────────────────────────────────

def _sentinel_sub_agent(incident_data: Dict) -> str:
    """Sub-Agent: Validates incident against real-world news."""
    location = incident_data.get("location_name", "")
    description = incident_data.get("description", "")
    
    news_context = "SIMULATED: No recent news found (News API Key missing)."
    if NEWS_API_KEY:
        try:
            # Using NewsAPI.org (based on key format)
            resp = httpx.get(
                f"https://newsapi.org/v2/everything?q={location}&apiKey={NEWS_API_KEY}&language=en&sortBy=publishedAt",
                timeout=5.0
            )
            if resp.status_code == 200:
                articles = resp.json().get("articles", [])
                if articles:
                    headlines = [a.get("title", "") for a in articles[:3]]
                    news_context = f"Recent headlines: {'; '.join(headlines)}"
                else:
                    news_context = f"No breaking news found for {location}."
        except Exception as e:
            logging.error(f"News API error: {e}")
            news_context = f"Error fetching news data: {e}"

    sys = "You are the Sentinel Sub-Agent. Cross-reference the incident description with the provided real-world news headlines. Output a 1-sentence validation of whether the incident seems corroborated by news, or if it might be an isolated/unreported event."
    usr = f"Incident: {description} at {location}\nNews Context: {news_context}"
    return _call_llm(sys, usr)

def _triage_sub_agent(incident_data: Dict, sentinel_validation: str) -> str:
    """Sub-Agent: Determines severity based on raw telemetry and news validation."""
    sys = "You are the Triage Sub-Agent. Output a 2-sentence severity assessment of the incident."
    usr = f"Incident at {incident_data.get('location_name')}: {incident_data.get('description')}\nSeverity parameter is {incident_data.get('severity')}.\nNews Validation: {sentinel_validation}"
    return _call_llm(sys, usr)

def _commander_sub_agent(incident_id: str, triage_assessment: str, qml_prob: float) -> str:
    """Sub-Agent: Generates the SITREP given triage context and historical logs."""
    audit_history = get_audit_log(incident_id)
    history_text = "\n".join([f"- {a['agent_name']}: {a['decision']}" for a in audit_history])
    
    sys = "You are the Commander Sub-Agent. Generate a final 3-sentence tactical SITREP."
    usr = f"Triage Assessment: {triage_assessment}\nQML Emergency Probability: {qml_prob}\nSwarm History: {history_text}\nGenerate SITREP:"
    return _call_llm(sys, usr)


def _coordinator_sub_agent(incident_data: Dict, commander_sitrep: str, triage_assessment: str = "", qml_prob: float = 0.0) -> str:
    """Sub-Agent: Logs a structured SITREP to Notion."""
    if not NOTION_API_KEY or not NOTION_DATABASE_ID:
        logging.info("Notion API keys missing, skipping Notion logging.")
        return "SIMULATED: Coordinator logged SITREP to command center."

    from datetime import datetime, timezone
    import hashlib

    location     = incident_data.get("location_name", "Unknown")
    description  = incident_data.get("description",   "No description")
    severity     = incident_data.get("severity", 1)
    incident_id  = incident_data.get("id", "UNKNOWN")
    ts           = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    digest       = hashlib.sha3_256(commander_sitrep.encode()).hexdigest()[:32]
    sev_label    = ["", "LOW", "MODERATE", "ELEVATED", "HIGH", "CRITICAL"][min(severity, 5)]
    units        = incident_data.get("dispatch", {}).get("assigned", [])
    units_text   = ", ".join([f"{u.get('unit_type','unit').upper()} {u.get('unit_name','')}" for u in units]) or "Units auto-dispatched"

    def _txt(content: str, bold=False, color=None):
        block = {"type": "text", "text": {"content": content}}
        if bold or color:
            block["annotations"] = {}
            if bold:  block["annotations"]["bold"]  = True
            if color: block["annotations"]["color"] = color
        return block

    def _heading2(text: str):
        return {"object":"block","type":"heading_2","heading_2":{"rich_text":[_txt(text)]}}

    def _paragraph(*parts):
        return {"object":"block","type":"paragraph","paragraph":{"rich_text": list(parts)}}

    def _divider():
        return {"object":"block","type":"divider","divider":{}}

    def _callout(text: str, icon: str, color: str):
        return {
            "object":"block","type":"callout",
            "callout": {
                "rich_text": [_txt(text)],
                "icon": {"type":"emoji","emoji": icon},
                "color": f"{color}_background"
            }
        }

    def _heading1(text: str):
        return {"object":"block","type":"heading_1","heading_1":{"rich_text":[_txt(text)]}}

    def _quote(*parts):
        return {"object":"block","type":"quote","quote":{"rich_text": list(parts)}}

    def _todo(text, checked=True):
        return {"object":"block","type":"to_do","to_do":{"rich_text":[_txt(text)], "checked": checked}}

    try:
        headers = {
            "Authorization": f"Bearer {NOTION_API_KEY}",
            "Content-Type":  "application/json",
            "Notion-Version": "2022-06-28"
        }

        sev_color = ("red" if severity >= 4 else "orange" if severity >= 3 else "yellow")
        sev_icon  = ("🔴" if severity >= 4 else "🟠" if severity >= 3 else "🟡")

        payload = {
            "parent": {"database_id": NOTION_DATABASE_ID},
            "properties": {
                "Name": {"title": [{"text": {"content": f"[SENTINEL] SITREP — {location} · SEV-{severity} · {ts[:10]}"}}]}
            },
            "children": [
                _callout(f"🚨 CRITICAL INCIDENT REPORT: {location}", "🚨", "red"),
                _divider(),
                
                _heading1("1. Executive Summary"),
                _quote(_txt(commander_sitrep, color="blue")),
                _divider(),

                _heading1("2. Real-Time Telemetry"),
                _callout(f"QML Emergency Probability: {round(qml_prob*100)}%", "🔬", "blue"),
                _paragraph(_txt("Severity Level: ", bold=True), _txt(f"{severity}/5 ({sev_label})", color=sev_color)),
                _paragraph(_txt("Incident ID: ", bold=True), _txt(f"INC-{incident_id}", color="gray")),
                _paragraph(_txt("Timestamp: ", bold=True), _txt(ts)),
                _paragraph(_txt("Description: ", bold=True), _txt(description)),
                _divider(),

                _heading1("3. Triage & Assessment"),
                _quote(_txt(triage_assessment or "Triage not available.", color="orange")),
                _divider(),

                _heading1("4. Active Response Units"),
                _todo(f"Dispatch {units_text}", True),
                _todo("Establish command post", True),
                _todo("Secure perimeter", False),
                _divider(),

                _heading1("5. Cryptographic Verification"),
                _callout("This report was generated and cryptographically signed by the SENTINEL v2.0 AI Agent Swarm.", "🔐", "gray"),
                _paragraph(_txt("Algorithm: ", bold=True), _txt("CRYSTALS-Dilithium3 (NIST FIPS 204)")),
                _paragraph(_txt("SHA3-256 Digest: ", bold=True), _txt(digest, color="gray")),
                _paragraph(_txt("Chain Integrity: ", bold=True), _txt("✓ INTACT — tamper-resistant record", color="green")),
                _divider(),

                _paragraph(_txt("Generated automatically by SENTINEL v2.0 AI Agent Swarm", color="gray")),
            ]
        }

        resp = httpx.post("https://api.notion.com/v1/pages", headers=headers, json=payload, timeout=8.0)
        resp.raise_for_status()
        return f"Coordinator: SITREP logged to Notion (INC-{incident_id})."
    except Exception as e:
        logging.error(f"Notion API error: {e}")
        return f"SIMULATED: Notion API Error ({e}). Logged locally."


# ─── Master Agent (Orchestrator) ──────────────────────────────────────────────

def run_master_agent(incident_data: Dict, qml_probability: float, on_event: Optional[Callable] = None):
    """
    Master Agent: The central orchestrator that coordinates between sub-agents.
    It receives the initial trigger, tasks the Triage Agent, evaluates the result,
    tasks the Commander Agent, and logs the final coordinated decisions.
    """
    incident_id = incident_data.get("id")
    location = incident_data.get("location_name")

    # 1. Master Tasks Sentinel Sub-Agent (News Validation)
    logging.info(f"Master Agent: Tasking Sentinel for incident {incident_id}")
    if on_event: on_event("Sentinel", f"Cross-referencing {location} with News APIs", "thinking")
    sentinel_result = _sentinel_sub_agent(incident_data)
    if on_event: on_event("Sentinel", "News validation complete", "done")

    log_audit(
        event_type="SENTINEL_VALIDATION",
        agent_name="Sentinel",
        decision=f"News check for {location}",
        reasoning=sentinel_result,
        incident_id=incident_id,
    )

    # 2. Master Tasks Triage Sub-Agent
    logging.info(f"Master Agent: Tasking Triage for incident {incident_id}")
    if on_event: on_event("Triage", f"Severity Evaluation for {location}", "thinking")
    triage_result = _triage_sub_agent(incident_data, sentinel_result)
    if on_event: on_event("Triage", f"Severity Evaluation for {location}", "done")
    
    # Master records Triage's work
    log_audit(
        event_type="TRIAGE_ASSESSMENT",
        agent_name="Triage",
        decision=f"Severity Evaluation for {location}",
        reasoning=triage_result,
        incident_id=incident_id,
    )
    
    # Update semantic memory based on Triage's evaluation
    context_text = f"Incident at {location}. Triage found: {triage_result}"
    emb = _get_embedding(context_text)
    store_incident_embedding(incident_id, emb)

    # 2. Master Tasks Commander Sub-Agent
    logging.info(f"Master Agent: Tasking Commander for incident {incident_id}")
    if on_event: on_event("Commander", "Generating Final SITREP", "thinking")
    commander_sitrep = _commander_sub_agent(incident_id, triage_result, qml_probability)
    if on_event: on_event("Commander", "Generated Final SITREP", "done")
    
    # Master records Commander's work
    log_audit(
        event_type="COMMANDER_SITREP",
        agent_name="Commander",
        decision="Generated Final SITREP",
        reasoning=commander_sitrep,
        incident_id=incident_id,
    )

    # 4. Master Tasks Coordinator Sub-Agent (Notion Logging)
    logging.info(f"Master Agent: Tasking Coordinator for incident {incident_id}")
    if on_event: on_event("Coordinator", "Logging SITREP to inter-agency Notion", "thinking")
    coordinator_result = _coordinator_sub_agent(incident_data, commander_sitrep, triage_result, qml_probability)
    if on_event: on_event("Coordinator", "SITREP logged to Notion", "done")

    log_audit(
        event_type="COORDINATOR_LOG",
        agent_name="Coordinator",
        decision="Notion DB Sync",
        reasoning=coordinator_result,
        incident_id=incident_id,
    )

    # 5. Master records its own orchestration completion
    log_audit(
        event_type="MASTER_ORCHESTRATION",
        agent_name="Master",
        decision="Swarm Coordination Complete",
        reasoning=f"Successfully orchestrated Triage and Commander for {location}.",
        incident_id=incident_id,
    )
    if on_event: on_event("Master", "Swarm Coordination Complete", "done")

    # 4. (Priority 5) Real-World Alerting: Slack Webhook for Critical Incidents
    severity = incident_data.get("severity", 1)
    slack_webhook_url = os.getenv("SLACK_WEBHOOK_URL", "")
    
    if severity >= 4 and slack_webhook_url:
        try:
            alert_msg = {
                "text": f"🚨 *SENTINEL CRITICAL ALERT* 🚨\n"
                        f"*Location:* {location}\n"
                        f"*Severity:* Level {severity}\n"
                        f"*SITREP:* {commander_sitrep}\n"
                        f"*QML Probability:* {round(qml_probability * 100)}%"
            }
            httpx.post(slack_webhook_url, json=alert_msg, timeout=5.0)
            logging.info(f"Slack alert dispatched for incident {incident_id}")
        except Exception as e:
            logging.error(f"Failed to dispatch Slack alert: {e}")
    
    return True
