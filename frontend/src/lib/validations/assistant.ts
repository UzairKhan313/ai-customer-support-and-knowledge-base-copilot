import { z } from "zod";

// Same rules as the backend (app/schemas/assistant.py)
export const assistantSchema = z.object({
  name: z.string().trim().min(1, "Give the assistant a name").max(80, "Use 80 characters or fewer"),
  tone: z.enum(["friendly", "professional", "concise", "formal"]),
  instructions: z.string().trim().max(2000, "Use 2,000 characters or fewer"),
  welcome_message: z
    .string()
    .trim()
    .min(1, "Write the first message visitors see")
    .max(300, "Use 300 characters or fewer"),
  theme_color: z
    .string()
    .trim()
    .regex(/^#[0-9a-fA-F]{6}$/, "Use a hex colour like #0d9488")
    .transform((value) => value.toLowerCase()),
  avatar: z.enum(["sparkles", "bot", "headset", "message", "smile", "zap"]),
  is_default: z.boolean(),
});

export type AssistantValues = z.input<typeof assistantSchema>;
export type AssistantOutput = z.output<typeof assistantSchema>;
