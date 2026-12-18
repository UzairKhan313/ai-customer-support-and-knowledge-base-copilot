"use client";

import { RotateCcwIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import {
  AnswerBubble,
  AssistantBubble,
  HeaderButton,
  TypingDots,
  VisitorBubble,
  WidgetComposer,
  WidgetHeader,
} from "@/components/widget/widget-parts";
import { usePreviewAnswer } from "@/hooks/use-assistants";
import { DEFAULT_THEME_COLOR } from "@/lib/assistants";
import { ApiError } from "@/lib/api";
import type { AskResult, AssistantAvatar as AvatarName, AssistantTone } from "@/types/api";

export type PreviewSettings = {
  name: string;
  welcomeMessage: string;
  themeColor: string;
  avatar: AvatarName;
  tone: AssistantTone;
  instructions: string;
};

type Exchange = { id: number; question: string; result?: AskResult; failed?: boolean };

/**
 * What a website visitor will see: the same parts as the real widget (M47), following the
 * form as you type. Admins can also ask a real question, answered with UNSAVED settings.
 */
export function WidgetPreview({
  orgId,
  settings,
  canTest,
}: {
  orgId: string;
  settings: PreviewSettings;
  canTest: boolean;
}) {
  const color = /^#[0-9a-f]{6}$/i.test(settings.themeColor) ? settings.themeColor : DEFAULT_THEME_COLOR;
  const name = settings.name.trim() || "Your assistant";
  const preview = usePreviewAnswer(orgId);
  const [exchanges, setExchanges] = useState<Exchange[]>([]);

  function ask(question: string) {
    const id = Date.now();
    setExchanges((current) => [...current, { id, question }]);
    const update = (patch: Partial<Exchange>) =>
      setExchanges((current) => current.map((e) => (e.id === id ? { ...e, ...patch } : e)));
    preview.mutate(
      { question, name, tone: settings.tone, instructions: settings.instructions },
      {
        onSuccess: (result) => update({ result }),
        onError: (error) => {
          update({ failed: true });
          toast.error(error instanceof ApiError ? error.message : "The test question couldn't be answered");
        },
      },
    );
  }

  return (
    <div className="flex h-[36rem] flex-col overflow-hidden rounded-2xl border bg-background shadow-sm">
      <WidgetHeader name={name} avatar={settings.avatar} color={color}>
        {exchanges.length > 0 && (
          <HeaderButton label="Clear the test conversation" onClick={() => setExchanges([])}>
            <RotateCcwIcon />
          </HeaderButton>
        )}
      </WidgetHeader>

      <div className="flex-1 space-y-3 overflow-y-auto bg-muted/30 px-4 py-4 text-sm">
        <AssistantBubble>{settings.welcomeMessage.trim() || "Your welcome message appears here."}</AssistantBubble>
        {exchanges.map((exchange) => (
          <div key={exchange.id} className="space-y-3">
            <VisitorBubble color={color}>{exchange.question}</VisitorBubble>
            {exchange.result ? (
              <AnswerBubble text={exchange.result.answer} citations={exchange.result.citations} />
            ) : exchange.failed ? (
              <AssistantBubble muted>No answer. Try again in a moment.</AssistantBubble>
            ) : (
              <TypingDots />
            )}
          </div>
        ))}
      </div>

      {canTest ? (
        <div className="border-t bg-background p-3">
          <WidgetComposer
            color={color}
            disabled={preview.isPending}
            placeholder="Ask a test question"
            onSend={ask}
          />
          <p className="mt-2 px-1 text-xs text-muted-foreground">
            Answered with the settings on the left, saved or not. Nothing here is saved.
          </p>
        </div>
      ) : (
        <p className="border-t px-4 py-3 text-xs text-muted-foreground">
          Admins can ask test questions here.
        </p>
      )}
    </div>
  );
}
