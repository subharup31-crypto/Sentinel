import { createTool } from "@mastra/core/tools";
import { z } from "zod";

export const newsTool = createTool({
  id: "check-emergency-news",
  description:
    "Search live news for emergency events in a location. Validates signal predictions against real reported incidents. Gracefully handles missing API keys.",
  inputSchema: z.object({
    location: z.string().describe("City or area to search"),
    keywords: z.array(z.string()).describe("Emergency keywords"),
  }),
  outputSchema: z.object({
    articles:          z.array(z.object({ title: z.string(), publishedAt: z.string(), relevanceScore: z.number() })),
    emergencyDetected: z.boolean(),
    summary:           z.string(),
    source:            z.string(),
  }),
  execute: async ({ context }) => {
    const apiKey = process.env.NEWS_API_KEY;
    const { location, keywords } = context;

    if (!apiKey) {
      return {
        articles:          [],
        emergencyDetected: false,
        summary:           `NEWS_API_KEY not configured — signal sensors are primary source for ${location}`,
        source:            "not-configured",
      };
    }

    try {
      const query = `${location} ${keywords.slice(0, 3).join(" OR ")}`;
      const res   = await fetch(
        `https://newsapi.org/v2/everything?q=${encodeURIComponent(query)}&sortBy=publishedAt&pageSize=5&apiKey=${apiKey}`,
        { next: { revalidate: 60 } }
      );
      const data = await res.json();

      const articles = (data.articles || []).map((a: Record<string, string>) => ({
        title:          a.title || "",
        publishedAt:    a.publishedAt || "",
        relevanceScore: keywords.filter((k) =>
          ((a.title || "") + (a.description || "")).toLowerCase().includes(k.toLowerCase())
        ).length / Math.max(keywords.length, 1),
      }));

      const emergencyDetected = articles.some((a: { relevanceScore: number }) => a.relevanceScore > 0.4);

      return {
        articles,
        emergencyDetected,
        source: "NewsAPI (live)",
        summary: emergencyDetected
          ? `⚠️ ${articles.length} news reports confirm emergency activity near ${location}`
          : `No significant emergency news detected for ${location}`,
      };
    } catch (err) {
      return {
        articles:          [],
        emergencyDetected: false,
        summary:           "News API temporarily unavailable — relying on sensor signals",
        source:            "error-fallback",
      };
    }
  },
});
