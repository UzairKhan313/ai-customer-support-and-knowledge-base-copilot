"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { CitationMarker } from "@/components/chat/citation-marker";
import { linkCitations } from "@/lib/citations";

/** While streaming, "…1945 [2" would flash a raw bracket until "]" arrives: hide the stub. */
function hidePartialCitation(text: string): string {
  return text.replace(/\s?(?:\[|【)[\d,\s†a-z]*$/i, "");
}

/**
 * The assistant's answer: Markdown (bold, lists, tables) with [n] turned into citation markers.
 * react-markdown never renders raw HTML from the text, so a model can't inject markup here.
 */
export function AnswerMarkdown({
  text,
  streaming = false,
  citedNumbers,
  openSource,
  onCite,
}: {
  text: string;
  streaming?: boolean; // shows a caret after the last word
  citedNumbers: number[]; // sources we can show (from the citations event)
  openSource: number | null;
  onCite: (number: number) => void;
}) {
  return (
    <div className="answer-prose" data-streaming={streaming || undefined}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const match = href?.match(/^#cite-(\d+)$/);
            if (match) {
              const number = Number(match[1]);
              return (
                <CitationMarker
                  number={number}
                  available={citedNumbers.includes(number)}
                  active={openSource === number}
                  onPress={() => onCite(number)}
                />
              );
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            );
          },
        }}
      >
        {linkCitations(streaming ? hidePartialCitation(text) : text)}
      </ReactMarkdown>
    </div>
  );
}
