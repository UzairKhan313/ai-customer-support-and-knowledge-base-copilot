"use client";

import { ArrowLeftIcon, CheckIcon, CopyIcon, PlusIcon, RefreshCwIcon, XIcon } from "lucide-react";
import Link from "next/link";
import { type FormEvent, type ReactNode, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";

import { AssistantLoader } from "@/components/assistants/assistant-loader";
import { AssistantTabs } from "@/components/assistants/assistant-tabs";
import { PageHeader } from "@/components/dashboard/page-header";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useApiKey, useRegenerateApiKey, useSetAllowedDomains } from "@/hooks/use-assistants";
import { ApiError } from "@/lib/api";
import { hasRoleAtLeast } from "@/lib/roles";
import type { ApiKey, Assistant } from "@/types/api";

/** /assistants/[assistantId]/install: put the assistant on a website (M45 + M48). */
export function InstallAssistant({ assistantId }: { assistantId: string }) {
  return (
    <AssistantLoader assistantId={assistantId}>
      {(assistant) => <InstallPage assistant={assistant} />}
    </AssistantLoader>
  );
}

// This dashboard's own address: widget.js is served from here (read in the browser only)
const neverChanges = () => () => {};
const useOwnOrigin = () =>
  useSyncExternalStore(neverChanges, () => window.location.origin, () => "");

function InstallPage({ assistant }: { assistant: Assistant }) {
  const { currentOrg } = useCurrentOrg();
  const canEdit = hasRoleAtLeast(currentOrg.role, "admin");
  const apiKey = useApiKey(currentOrg.id, assistant.id);

  return (
    <>
      <Link
        href="/assistants"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" aria-hidden />
        All assistants
      </Link>
      <PageHeader title={assistant.name} />
      <AssistantTabs assistantId={assistant.id} active="install" />

      {apiKey.isPending ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : apiKey.isError ? (
        <p className="text-sm text-destructive" role="alert">
          The website settings couldn&apos;t be loaded. Refresh the page to try again.
        </p>
      ) : (
        <div className="grid max-w-3xl gap-10">
          <AllowedWebsites assistantId={assistant.id} apiKey={apiKey.data} canEdit={canEdit} />
          <Snippet assistant={assistant} apiKey={apiKey.data} />
          <TestLocally assistantId={assistant.id} apiKey={apiKey.data} />
          <PublicKey assistantId={assistant.id} apiKey={apiKey.data} canEdit={canEdit} />
        </div>
      )}
    </>
  );
}

function Section({
  title,
  description,
  children,
}: {
  title: string;
  description: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="grid gap-4">
      <div>
        <h2 className="text-base font-semibold">{title}</h2>
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      </div>
      {children}
    </section>
  );
}

// ---------- M45: which websites may show the chat ----------

function AllowedWebsites({
  assistantId,
  apiKey,
  canEdit,
}: {
  assistantId: string;
  apiKey: ApiKey;
  canEdit: boolean;
}) {
  const { currentOrg } = useCurrentOrg();
  const save = useSetAllowedDomains(currentOrg.id, assistantId);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const domains = apiKey.allowed_domains;

  function saveDomains(next: string[], success: string) {
    setError(null);
    save.mutate(next, {
      onSuccess: () => {
        setDraft("");
        toast.success(success);
      },
      onError: (failure) => {
        // A 422 names the address that isn't valid
        const detail = failure instanceof ApiError ? validationMessage(failure) : null;
        setError(detail ?? "The websites couldn't be saved. Please try again.");
      },
    });
  }

  function add(event: FormEvent) {
    event.preventDefault();
    const value = draft.trim();
    if (!value) return;
    saveDomains([...domains, value], `${value} can now show the chat`);
  }

  return (
    <Section
      title="Websites"
      description="The chat only works on these websites. Anywhere else it's refused, even with the right key."
    >
      {domains.length === 0 ? (
        <p className="rounded-lg border border-dashed px-3 py-2.5 text-sm text-muted-foreground">
          No websites yet. Add the address of the site where the chat should appear.
        </p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {domains.map((domain) => (
            <li
              key={domain}
              className="inline-flex items-center gap-1 rounded-full border py-1 pr-1 pl-3 font-mono text-sm"
            >
              {domain}
              {canEdit && (
                <button
                  type="button"
                  aria-label={`Remove ${domain}`}
                  disabled={save.isPending}
                  onClick={() => saveDomains(domains.filter((d) => d !== domain), `${domain} removed`)}
                  className="rounded-full p-1 text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60"
                >
                  <XIcon className="size-3.5" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {canEdit && (
        <form onSubmit={add} noValidate className="grid gap-2">
          <div className="flex max-w-md gap-2">
            <Input
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="techstore.com"
              aria-label="Website address"
              aria-invalid={!!error}
              aria-describedby="websites-hint"
              className="font-mono"
            />
            <Button type="submit" variant="outline" isDisabled={save.isPending || !draft.trim()}>
              <PlusIcon />
              Add
            </Button>
          </div>
          {error && (
            <p className="text-sm text-destructive" role="alert">
              {error}
            </p>
          )}
          <p id="websites-hint" className="text-xs text-muted-foreground">
            Add every address the site uses, like techstore.com and www.techstore.com, or
            *.techstore.com for all its subdomains. To try it on your computer, add localhost.
          </p>
        </form>
      )}
    </Section>
  );
}

function validationMessage(error: ApiError): string | null {
  const detail = (error.data as { detail?: unknown })?.detail;
  if (!Array.isArray(detail) || detail.length === 0) return null;
  const message = String((detail[0] as { msg?: unknown }).msg ?? "");
  return message.replace(/^Value error, /, "") || null;
}

// ---------- M48: the snippet ----------

function snippetFor(origin: string, assistant: Assistant, apiKey: ApiKey): string {
  return [
    "<script",
    `  src="${origin}/widget.js"`,
    `  data-assistant-id="${assistant.id}"`,
    `  data-key="${apiKey.public_key}"`,
    `  data-color="${assistant.theme_color}"`,
    "  defer",
    "></script>",
  ].join("\n");
}

function Snippet({ assistant, apiKey }: { assistant: Assistant; apiKey: ApiKey }) {
  const origin = useOwnOrigin();
  const snippet = snippetFor(origin, assistant, apiKey);

  return (
    <Section
      title="Add the chat to your website"
      description={
        <>
          Paste this just before <code className="font-mono text-foreground">&lt;/body&gt;</code> on
          every page where the chat button should appear. Nothing else to install.
        </>
      }
    >
      {apiKey.allowed_domains.length === 0 && (
        <p className="rounded-lg bg-amber-500/10 px-3 py-2.5 text-sm text-amber-800 dark:text-amber-300">
          Add your website above first. Until then the chat is refused on every site.
        </p>
      )}
      <div className="relative">
        <pre className="overflow-x-auto rounded-lg border bg-muted/40 p-4 pr-24 font-mono text-[0.8rem] leading-relaxed">
          {snippet}
        </pre>
        <CopyButton text={snippet} label="Copy" className="absolute top-2.5 right-2.5" />
      </div>
      <p className="text-xs text-muted-foreground">
        Changed the colour in Settings? Copy the snippet again so the button matches.
      </p>
    </Section>
  );
}

// ---------- trying it on this computer ----------

function TestLocally({ assistantId, apiKey }: { assistantId: string; apiKey: ApiKey }) {
  const origin = useOwnOrigin();
  if (!origin.startsWith("http://localhost")) return null; // only useful in development

  const testUrl = `http://localhost:5500/?assistant=${assistantId}&key=${apiKey.public_key}`;
  const localhostAllowed = apiKey.allowed_domains.includes("localhost");

  return (
    <Section
      title="Try it on this computer"
      description="A plain test page on another port, so the widget runs on a different website than this dashboard, like it will for real."
    >
      <ol className="grid list-decimal gap-2 pl-5 text-sm">
        <li>
          {localhostAllowed ? (
            <>localhost is in your websites. ✓</>
          ) : (
            <>Add <code className="font-mono">localhost</code> to your websites above.</>
          )}
        </li>
        <li>
          In a new terminal, inside the <code className="font-mono">frontend</code> folder, run{" "}
          <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.8rem]">
            python -m http.server 5500 --directory widget-test
          </code>
        </li>
        <li>
          Open{" "}
          <a href={testUrl} target="_blank" rel="noreferrer" className="break-all underline underline-offset-4">
            the test page
          </a>{" "}
          and press the chat button in the corner.
        </li>
      </ol>
    </Section>
  );
}

// ---------- M45: the public key ----------

function PublicKey({
  assistantId,
  apiKey,
  canEdit,
}: {
  assistantId: string;
  apiKey: ApiKey;
  canEdit: boolean;
}) {
  const { currentOrg } = useCurrentOrg();
  const regenerate = useRegenerateApiKey(currentOrg.id, assistantId);

  function handleRegenerate() {
    const message =
      "Make a new key? The chat stops working on your websites until you paste the new snippet.";
    if (!window.confirm(message)) return;
    regenerate.mutate(undefined, {
      onSuccess: () => toast.success("New key created. Update the snippet on your website."),
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "The key couldn't be changed"),
    });
  }

  return (
    <Section
      title="Public key"
      description="It's in your website's code for anyone to see, and that's fine: only the websites above can use it."
    >
      <div className="flex flex-wrap items-center gap-2">
        <code className="rounded-lg border bg-muted/40 px-3 py-1.5 font-mono text-sm break-all">
          {apiKey.public_key}
        </code>
        <CopyButton text={apiKey.public_key} label="Copy" />
        {canEdit && (
          <Button variant="outline" onPress={handleRegenerate} isDisabled={regenerate.isPending}>
            <RefreshCwIcon />
            New key
          </Button>
        )}
      </div>
    </Section>
  );
}

function CopyButton({ text, label, className }: { text: string; label: string; className?: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error("Copy failed. Select the text and copy it manually.");
    }
  }

  return (
    <Button variant="outline" size="sm" onPress={copy} className={className}>
      {copied ? <CheckIcon /> : <CopyIcon />}
      {copied ? "Copied" : label}
    </Button>
  );
}
