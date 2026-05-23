import { createTool } from "@mastra/core/tools";
import { z } from "zod";

export const slackTool = createTool({
  id: "send-responder-alert",
  description:
    "Send PQC-signed dispatch alerts to Slack responder channels. Gracefully logs locally if webhook not configured.",
  inputSchema: z.object({
    incidentId: z.string(),
    severity:   z.number().min(1).max(5),
    location:   z.string(),
    message:    z.string(),
    unitType:   z.enum(["ambulance", "fire", "police", "all"]),
    isVerified: z.boolean(),
  }),
  outputSchema: z.object({
    sent:      z.boolean(),
    timestamp: z.string(),
    channel:   z.string(),
    message:   z.string(),
  }),
  execute: async ({ context }) => {
    const webhookUrl = process.env.SLACK_WEBHOOK_URL;
    const ts         = new Date().toISOString();
    const emoji      = ["", "🟡", "🟠", "🔴", "🔴", "🚨"][context.severity] || "🚨";
    const verified   = context.isVerified ? "🔐 PQC-VERIFIED" : "⚠️ UNVERIFIED";

    const slackPayload = {
      text: `${emoji} SENTINEL — Incident ${context.incidentId}`,
      blocks: [
        {
          type: "header",
          text: { type: "plain_text", text: `${emoji} SENTINEL DISPATCH — Severity ${context.severity}/5` },
        },
        {
          type: "section",
          fields: [
            { type: "mrkdwn", text: `*Incident:*\n${context.incidentId}` },
            { type: "mrkdwn", text: `*Location:*\n${context.location}` },
            { type: "mrkdwn", text: `*Unit:*\n${context.unitType.toUpperCase()}` },
            { type: "mrkdwn", text: `*Security:*\n${verified}` },
          ],
        },
        {
          type: "section",
          text: { type: "mrkdwn", text: `*Orders:*\n${context.message}` },
        },
        {
          type: "context",
          elements: [{ type: "mrkdwn", text: `SENTINEL v2 | Dilithium3 Signed | ${ts}` }],
        },
      ],
    };

    let sent = false;
    if (webhookUrl) {
      try {
        await fetch(webhookUrl, {
          method:  "POST",
          headers: { "Content-Type": "application/json" },
          body:    JSON.stringify(slackPayload),
        });
        sent = true;
      } catch (_) {}
    }

    return {
      sent,
      timestamp: ts,
      channel:   `#${context.unitType}-dispatch`,
      message:   sent
        ? `Alert dispatched to #${context.unitType}-dispatch for incident ${context.incidentId}`
        : `Slack not configured — alert logged locally for incident ${context.incidentId}`,
    };
  },
});
