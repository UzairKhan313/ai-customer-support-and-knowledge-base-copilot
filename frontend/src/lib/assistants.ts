import {
  BotIcon,
  HeadsetIcon,
  type LucideIcon,
  MessageCircleIcon,
  SmileIcon,
  SparklesIcon,
  ZapIcon,
} from "lucide-react";

import type { AssistantAvatar, AssistantTone } from "@/types/api";

/** The tones the backend knows (rag/prompts.py), each with a sample of how it sounds. */
export const TONES: { value: AssistantTone; label: string; sample: string }[] = [
  { value: "friendly", label: "Friendly", sample: "Sure! You can return it within 30 days." },
  { value: "professional", label: "Professional", sample: "Items can be returned within 30 days of delivery." },
  { value: "concise", label: "Concise", sample: "Yes, within 30 days." },
  { value: "formal", label: "Formal", sample: "Returns are accepted within thirty days of delivery." },
];

export const AVATARS: Record<AssistantAvatar, { label: string; icon: LucideIcon }> = {
  sparkles: { label: "Sparkles", icon: SparklesIcon },
  bot: { label: "Robot", icon: BotIcon },
  headset: { label: "Headset", icon: HeadsetIcon },
  message: { label: "Speech bubble", icon: MessageCircleIcon },
  smile: { label: "Smile", icon: SmileIcon },
  zap: { label: "Lightning", icon: ZapIcon },
};

/** Quick picks; any "#rrggbb" works. */
export const THEME_COLORS = [
  { value: "#0d9488", label: "Teal" },
  { value: "#2563eb", label: "Blue" },
  { value: "#7c3aed", label: "Violet" },
  { value: "#db2777", label: "Pink" },
  { value: "#dc2626", label: "Red" },
  { value: "#ea580c", label: "Orange" },
  { value: "#16a34a", label: "Green" },
  { value: "#18181b", label: "Black" },
];

export const DEFAULT_THEME_COLOR = THEME_COLORS[0].value;

/**
 * Black or white text on a brand colour, whichever is easier to read (WCAG relative
 * luminance). A company may pick a light yellow; white text on it would be invisible.
 */
export function readableTextColor(hex: string): "#ffffff" | "#18181b" {
  const match = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!match) return "#ffffff";
  const [r, g, b] = [0, 2, 4].map((i) => {
    const channel = parseInt(match[1].slice(i, i + 2), 16) / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  // Contrast with white vs with near-black: pick the larger one
  return (1.05 / (luminance + 0.05)) >= (luminance + 0.05) / 0.0601 ? "#ffffff" : "#18181b";
}
