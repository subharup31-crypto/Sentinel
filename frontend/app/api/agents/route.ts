import { NextRequest, NextResponse } from "next/server";
import { runAgentSafe } from "@/lib/mastra";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const { agentName, prompt, fallback } = body;

    if (!agentName || !prompt) {
      return NextResponse.json({ error: "agentName and prompt required" }, { status: 400 });
    }

    const result = await runAgentSafe(agentName, prompt, fallback || {});
    return NextResponse.json({ agentName, result });
  } catch (err) {
    console.error("[/api/agents]", err);
    return NextResponse.json({ error: "Agent execution failed", detail: String(err) }, { status: 500 });
  }
}

export const runtime = "nodejs";
export const maxDuration = 15;
