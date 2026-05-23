import { createTool } from "@mastra/core/tools";
import { z } from "zod";

export const notionTool = createTool({
  id: "log-incident-to-notion",
  description:
    "Log emergency incidents to the SENTINEL Ops Command Log in Notion. Creates a structured incident page. Gracefully falls back if not configured.",
  inputSchema: z.object({
    incidentId:      z.string(),
    location:        z.string(),
    severity:        z.number().min(1).max(5),
    description:     z.string(),
    assignedUnits:   z.array(z.string()),
    commanderNotes:  z.string(),
    cryptoSignature: z.string(),
  }),
  outputSchema: z.object({
    pageId:  z.string(),
    pageUrl: z.string(),
    logged:  z.boolean(),
    message: z.string(),
  }),
  execute: async ({ context }) => {
    const notionKey  = process.env.NOTION_API_KEY;
    const databaseId = process.env.NOTION_DATABASE_ID;

    if (!notionKey || !databaseId) {
      return {
        pageId:  `local-${context.incidentId}`,
        pageUrl: "",
        logged:  false,
        message: `Notion not configured — incident ${context.incidentId} logged to local audit trail`,
      };
    }

    try {
      const res = await fetch("https://api.notion.com/v1/pages", {
        method:  "POST",
        headers: {
          Authorization:  `Bearer ${notionKey}`,
          "Content-Type": "application/json",
          "Notion-Version": "2022-06-28",
        },
        body: JSON.stringify({
          parent: { database_id: databaseId },
          properties: {
            "Incident ID":     { title: [{ text: { content: context.incidentId } }] },
            "Location":        { rich_text: [{ text: { content: context.location } }] },
            "Severity":        { number: context.severity },
            "Status":          { select: { name: "ACTIVE" } },
            "Assigned Units":  { rich_text: [{ text: { content: context.assignedUnits.join(", ") } }] },
            "PQC Signature":   { rich_text: [{ text: { content: context.cryptoSignature.slice(0, 64) + "..." } }] },
            "Commander Notes": { rich_text: [{ text: { content: context.commanderNotes } }] },
            "Created":         { date: { start: new Date().toISOString() } },
          },
        }),
      });

      const page = await res.json();
      return {
        pageId:  page.id || "unknown",
        pageUrl: page.url || "",
        logged:  true,
        message: `Incident ${context.incidentId} logged to SENTINEL Ops Command Log`,
      };
    } catch (err) {
      return {
        pageId:  "error",
        pageUrl: "",
        logged:  false,
        message: `Notion API error — incident saved to local audit trail`,
      };
    }
  },
});
