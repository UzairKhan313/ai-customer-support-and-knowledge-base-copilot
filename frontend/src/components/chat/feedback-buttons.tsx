"use client";

import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { type FormEvent, type ReactNode, useId, useState } from "react";

import { cn } from "@/lib/utils";
import type { Feedback, FeedbackChoice, FeedbackRating } from "@/types/api";

type Props = {
  feedback: Feedback | null | undefined;
  /** Saves the choice; throws if it couldn't be saved. */
  onChange: (choice: FeedbackChoice) => Promise<void>;
};

/**
 * M49: 👍 / 👎 under an answer, in the dashboard chat and the website widget.
 * 👎 is saved at once (a rating without a comment still counts), then asks what was
 * wrong. Pressing the selected thumb again takes the rating back.
 *
 * Put it in a `flex flex-wrap` row: the thumbs sit in the row, and the comment form takes
 * a full line of its own below it.
 */
export function FeedbackButtons({ feedback, onChange }: Props) {
  const commentId = useId();
  // Shown immediately (before the server answers), put back if saving fails
  const [shown, setShown] = useState<FeedbackRating | null>(feedback?.rating ?? null);
  const [askComment, setAskComment] = useState(false);
  const [comment, setComment] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save(choice: FeedbackChoice, thanks: string | null) {
    const before = shown;
    setShown(choice?.rating ?? null);
    setSaving(true);
    setMessage(null);
    try {
      await onChange(choice);
      setMessage(thanks);
    } catch {
      setShown(before);
      setAskComment(false);
      setMessage("Your feedback couldn't be saved. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  function press(rating: FeedbackRating) {
    if (saving) return;
    if (shown === rating) {
      setAskComment(false);
      void save(null, null); // same thumb again: take it back
    } else if (rating === "up") {
      setAskComment(false);
      void save({ rating: "up", comment: null }, "Thanks for your feedback!");
    } else {
      setComment(feedback?.comment ?? "");
      setAskComment(true);
      void save({ rating: "down", comment: null }, null);
    }
  }

  function sendComment(event: FormEvent) {
    event.preventDefault();
    setAskComment(false);
    void save({ rating: "down", comment: comment.trim() || null }, "Thanks, this helps improve the answers.");
  }

  return (
    <>
      <div className="flex items-center gap-0.5 text-xs text-muted-foreground" role="group" aria-label="Rate this answer">
        <ThumbButton label="Helpful" pressed={shown === "up"} onClick={() => press("up")}>
          <ThumbsUpIcon />
        </ThumbButton>
        <ThumbButton label="Not helpful" pressed={shown === "down"} onClick={() => press("down")}>
          <ThumbsDownIcon />
        </ThumbButton>
        {message && !askComment && (
          <span className="ml-1.5" role="status">
            {message}
          </span>
        )}
      </div>

      {askComment && (
        // basis-full on a wrapper (not the form): the form's max width would let it share the line
        <div className="basis-full">
          <form onSubmit={sendComment} className="mt-2 grid max-w-md gap-2 text-xs text-muted-foreground">
            <label htmlFor={commentId} className="font-medium text-foreground">
              What was wrong with this answer? <span className="font-normal text-muted-foreground">(optional)</span>
            </label>
            <textarea
              id={commentId}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              maxLength={1000}
              rows={2}
              autoFocus
              placeholder="For example: it's out of date, or it missed the question"
              className="w-full resize-none rounded-lg border bg-background px-2.5 py-2 text-sm text-foreground outline-none placeholder:text-muted-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
            />
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={saving}
                className="rounded-md bg-foreground px-2.5 py-1 font-medium text-background outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
              >
                Send feedback
              </button>
              <button
                type="button"
                onClick={() => setAskComment(false)}
                className="rounded-md px-2.5 py-1 outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                Skip
              </button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}

function ThumbButton({
  label,
  pressed,
  onClick,
  children,
}: {
  label: string;
  pressed: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      aria-pressed={pressed}
      title={label}
      className={cn(
        "inline-flex size-7 items-center justify-center rounded-md outline-none transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 [&_svg]:size-3.5",
        pressed && "bg-muted text-foreground [&_svg]:fill-current",
      )}
    >
      {children}
    </button>
  );
}
