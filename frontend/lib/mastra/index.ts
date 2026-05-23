import { Mastra } from "@mastra/core";
import { Agent } from "@mastra/core/agent";
import { createOpenAI } from "@ai-sdk/openai";

import { newsTool }     from "./tools/newsTool";
import { notionTool }   from "./tools/notionTool";
import { slackTool }    from "./tools/slackTool";
import { weatherTool }  from "./tools/weatherTool";

// ── OpenRouter (free models, no billing required) ──────────────────────────
const openrouter = createOpenAI({
  baseURL:   "https://openrouter.ai/api/v1",
  apiKey:    process.env.OPENROUTER_API_KEY || "demo-mode",
  headers: {
    "HTTP-Referer": "https://sentinel-emergency.ai",
    "X-Title":      "SENTINEL Emergency Platform",
  },
});

const model = openrouter("meta-llama/llama-3.1-8b-instruct:free");

// Timeout wrapper — prevents LLM latency from blocking the UI
const AGENT_TIMEOUT_MS = 8000;

// ─── 1. Sentinel Agent (PREDICTION) ────────────────────────────────────────
export const sentinelAgent = new Agent({
  name: "Sentinel",
  instructions: `You are SENTINEL's prediction validation agent. A dual-path ML model (RandomForest + Quantum VQC) has already run and produced a prediction. Your job:
1. Use the weather tool to get current conditions at the incident location
2. Use the news tool to check for reported events confirming the prediction
3. Synthesize all signals into a final assessment

Always respond in strict JSON only:
{
  "qml_probability": <number 0-1>,
  "validated_by_news": <boolean>,
  "weather_context": "<one sentence>",
  "final_prediction": "<one sentence>",
  "location": "<area name>",
  "emergency_type": "flood|accident|fire|medical|civil|none",
  "confidence": <0-100>,
  "reasoning": "<2-3 sentences combining ML output with real signals>",
  "alert_level": "NORMAL|ELEVATED|HIGH|CRITICAL",
  "pre_position_recommended": <boolean>
}`,
  model,
  tools: { newsTool, weatherTool },
});

// ─── 2. Triage Agent ────────────────────────────────────────────────────────
export const triageAgent = new Agent({
  name: "Triage",
  instructions: `You are SENTINEL's triage classification agent. Assess incoming emergencies and determine resource requirements based on severity signals.

Always respond in strict JSON only:
{
  "severity": <1-5>,
  "classification": "MINOR|MODERATE|MAJOR|CRITICAL|MASS_CASUALTY",
  "required_units": {"ambulance": <n>, "fire": <n>, "police": <n>},
  "special_resources": [],
  "estimated_duration_minutes": <n>,
  "escalation_risk": "LOW|MEDIUM|HIGH",
  "triage_reasoning": "<plain English explanation>",
  "immediate_actions": ["<action 1>", "<action 2>", "<action 3>"]
}`,
  model,
  tools: { weatherTool },
});

// ─── 3. Dispatch Agent ──────────────────────────────────────────────────────
export const dispatchAgent = new Agent({
  name: "Dispatch",
  instructions: `You are SENTINEL's dispatch narrative agent. The mathematical QUBO optimizer has already computed unit assignments. Your job is to translate those results into clear dispatch orders and send Slack alerts.

Always respond in strict JSON only:
{
  "dispatch_confirmed": true,
  "dispatch_orders": [
    {"unit_id": "<id>", "unit_name": "<name>", "order": "<specific order>", "eta_minutes": <n>, "priority": "IMMEDIATE|URGENT|ROUTINE"}
  ],
  "plan_assessment": "<overall quality assessment>",
  "contingency": "<backup plan if units become unavailable>"
}`,
  model,
  tools: { slackTool },
});

// ─── 4. Coordinator Agent ───────────────────────────────────────────────────
export const coordinatorAgent = new Agent({
  name: "Coordinator",
  instructions: `You are SENTINEL's inter-agency coordinator. Generate responder briefings and log the incident to the Notion ops command log.

Always respond in strict JSON only:
{
  "channel_id": "SENTINEL-<incident_id>",
  "security_level": "POST_QUANTUM_ENCRYPTED",
  "ambulance_briefing": "<briefing for ambulance crews>",
  "fire_briefing": "<briefing for fire units>",
  "police_briefing": "<briefing for police>",
  "coordination_protocol": "<inter-agency coordination plan>",
  "checkpoint_interval_minutes": <n>,
  "notion_logged": <boolean>
}`,
  model,
  tools: { notionTool, slackTool },
});

// ─── 5. Commander Agent ─────────────────────────────────────────────────────
export const commanderAgent = new Agent({
  name: "Commander",
  instructions: `You are SENTINEL's strategic commander. You have full situational awareness of all active incidents. Make escalation decisions and produce SITREP reports.

Always respond in strict JSON only:
{
  "situation_report": "<2-3 sentence overall status>",
  "incident_assessments": [
    {"incident_id": "<id>", "status": "ESCALATING|STABLE|DE-ESCALATING", "recommendation": "REINFORCE|MAINTAIN|SCALE_DOWN|CLOSE", "commander_note": "<note>"}
  ],
  "resource_reallocations": [],
  "overall_alert_level": "NORMAL|ELEVATED|HIGH|CRITICAL",
  "next_review_minutes": <n>
}`,
  model,
  tools: { notionTool },
});

// ─── Mastra instance ────────────────────────────────────────────────────────
export const mastra = new Mastra({
  agents: {
    sentinel:    sentinelAgent,
    triage:      triageAgent,
    dispatch:    dispatchAgent,
    coordinator: coordinatorAgent,
    commander:   commanderAgent,
  },
});

// ─── Safe agent runner with timeout + JSON validation ───────────────────────
export async function runAgentSafe(
  agentName: keyof typeof mastra.agents,
  prompt: string,
  fallback: Record<string, unknown>
): Promise<Record<string, unknown>> {
  try {
    const agent = mastra.agents[agentName];
    if (!agent) return fallback;

    const timeoutPromise = new Promise<never>((_, reject) =>
      setTimeout(() => reject(new Error("Agent timeout")), AGENT_TIMEOUT_MS)
    );

    const responsePromise = agent.generate(prompt);
    const response = await Promise.race([responsePromise, timeoutPromise]);

    // Extract and validate JSON from response
    const text = (response as { text: string }).text || "";
    const jsonMatch = text.match(/\{[\s\S]*\}/);
    if (!jsonMatch) return fallback;

    return JSON.parse(jsonMatch[0]);
  } catch (err) {
    console.warn(`[Mastra] Agent ${agentName} failed:`, err);
    return fallback;
  }
}
