import { v } from "convex/values";
import { mutation, query } from "./_generated/server";

export const create = mutation({
  args: {
    url: v.string(),
    source: v.union(v.literal("web_scrape"), v.literal("pdf_upload")),
    status: v.union(
      v.literal("scraping"),
      v.literal("embedding"),
      v.literal("done"),
      v.literal("error")
    ),
    scrapedAt: v.optional(v.number()),
  },
  handler: async (ctx, args) => {
    return await ctx.db.insert("ingestedUrls", {
      url: args.url,
      source: args.source,
      status: args.status,
      scrapedAt: args.scrapedAt,
    });
  },
});

export const updateStatus = mutation({
  args: {
    id: v.id("ingestedUrls"),
    status: v.union(
      v.literal("scraping"),
      v.literal("embedding"),
      v.literal("done"),
      v.literal("error")
    ),
    errorMessage: v.optional(v.string()),
    chunkIds: v.optional(v.array(v.id("chunks"))),
  },
  handler: async (ctx, args) => {
    const { id, status, errorMessage, chunkIds } = args;
    const patch: Record<string, unknown> = { status };
    if (errorMessage !== undefined) patch.errorMessage = errorMessage;
    if (chunkIds !== undefined) patch.chunkIds = chunkIds;
    await ctx.db.patch(id, patch);
  },
});

export const findByUrl = query({
  args: { url: v.string() },
  handler: async (ctx, args) => {
    return await ctx.db
      .query("ingestedUrls")
      .withIndex("by_url", (q) => q.eq("url", args.url))
      .first();
  },
});
