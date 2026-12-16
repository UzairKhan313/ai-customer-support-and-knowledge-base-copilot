import { z } from "zod";

// Same limits as the backend (DocumentUrlCreate); the backend also blocks private addresses
export const urlDocumentSchema = z.object({
  url: z
    .string()
    .trim()
    .max(2048, "This URL is too long")
    .pipe(
      z.url({
        protocol: /^https?$/,
        error: "Enter a full web address, e.g. https://example.com/help",
      }),
    ),
  title: z.string().trim().max(500, "Title is too long"),
});

export type UrlDocumentValues = z.infer<typeof urlDocumentSchema>;