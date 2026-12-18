"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeftIcon, StarIcon, Trash2Icon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Controller, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";

import { AssistantAvatar } from "@/components/assistants/assistant-avatar";
import { AssistantLoader } from "@/components/assistants/assistant-loader";
import { AssistantTabs } from "@/components/assistants/assistant-tabs";
import { WidgetPreview } from "@/components/assistants/widget-preview";
import { PageHeader } from "@/components/dashboard/page-header";
import { useCurrentOrg } from "@/components/org/org-provider";
import { FormField } from "@/components/shared/form-field";
import { Button, LinkButton } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  useCreateAssistant,
  useDeleteAssistant,
  useUpdateAssistant,
} from "@/hooks/use-assistants";
import { ApiError } from "@/lib/api";
import { AVATARS, DEFAULT_THEME_COLOR, THEME_COLORS, TONES } from "@/lib/assistants";
import { applyServerValidationErrors } from "@/lib/form-errors";
import { hasRoleAtLeast } from "@/lib/roles";
import { cn } from "@/lib/utils";
import {
  type AssistantOutput,
  type AssistantValues,
  assistantSchema,
} from "@/lib/validations/assistant";
import type { Assistant, AssistantAvatar as AvatarName } from "@/types/api";

const NEW_ASSISTANT: AssistantValues = {
  name: "",
  tone: "friendly",
  instructions: "",
  welcome_message: "Hi! How can I help you today?",
  theme_color: DEFAULT_THEME_COLOR,
  avatar: "sparkles",
  is_default: false,
};

/** /assistants/[assistantId]: loads the assistant, then shows the editor. */
export function EditAssistant({ assistantId }: { assistantId: string }) {
  return (
    <AssistantLoader assistantId={assistantId}>
      {/* key: a different assistant starts a fresh form */}
      {(assistant) => <AssistantEditor key={assistant.id} assistant={assistant} />}
    </AssistantLoader>
  );
}

/** Create (no `assistant`) or edit an assistant, with a live preview of the widget. */
export function AssistantEditor({ assistant }: { assistant?: Assistant }) {
  const { currentOrg } = useCurrentOrg();
  const router = useRouter();
  const canEdit = hasRoleAtLeast(currentOrg.role, "admin");
  const isNew = !assistant;

  const create = useCreateAssistant(currentOrg.id);
  const update = useUpdateAssistant(currentOrg.id, assistant?.id ?? "");
  const remove = useDeleteAssistant(currentOrg.id);

  const {
    register,
    control,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<AssistantValues, unknown, AssistantOutput>({
    resolver: zodResolver(assistantSchema),
    defaultValues: assistant ? valuesOf(assistant) : NEW_ASSISTANT,
  });
  const draft = useWatch({ control });

  const onSubmit = handleSubmit(async (values) => {
    try {
      if (isNew) {
        const created = await create.mutateAsync(values);
        toast.success(`${created.name} was created`);
        router.push(`/assistants/${created.id}`);
      } else {
        // Everything but is_default: making an assistant the default has its own button
        const saved = await update.mutateAsync({
          name: values.name,
          tone: values.tone,
          instructions: values.instructions,
          welcome_message: values.welcome_message,
          theme_color: values.theme_color,
          avatar: values.avatar,
        });
        reset(valuesOf(saved)); // the saved values are the new starting point
        toast.success("Changes saved");
      }
    } catch (error) {
      if (applyServerValidationErrors(error, setError)) return;
      toast.error(error instanceof ApiError ? error.message : "The assistant couldn't be saved");
    }
  });

  function makeDefault() {
    if (!assistant) return;
    update.mutate(
      { is_default: true },
      {
        onSuccess: (saved) => toast.success(`${saved.name} is now the default assistant`),
        onError: (error) =>
          toast.error(error instanceof ApiError ? error.message : "The default couldn't be changed"),
      },
    );
  }

  function deleteAssistant() {
    if (!assistant) return;
    const message = `Delete ${assistant.name}? Its conversations are kept and the default assistant takes them over.`;
    if (!window.confirm(message)) return;
    remove.mutate(assistant.id, {
      onSuccess: () => {
        toast.success(`${assistant.name} was deleted`);
        router.push("/assistants");
      },
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "The assistant couldn't be deleted"),
    });
  }

  return (
    <>
      <Link
        href="/assistants"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" aria-hidden />
        All assistants
      </Link>
      <PageHeader
        title={isNew ? "New assistant" : assistant.name}
        description={
          isNew
            ? "Pick a name, a voice and a look. It answers from your knowledge base."
            : assistant.is_default
              ? "The default assistant: it answers in the dashboard chat and wherever no other one is chosen."
              : undefined
        }
      >
        {!isNew && canEdit && !assistant.is_default && (
          <div className="flex gap-2">
            <Button variant="outline" onPress={makeDefault} isDisabled={update.isPending}>
              <StarIcon />
              Make default
            </Button>
            <Button variant="destructive" onPress={deleteAssistant} isDisabled={remove.isPending}>
              <Trash2Icon />
              Delete
            </Button>
          </div>
        )}
      </PageHeader>
      {!isNew && <AssistantTabs assistantId={assistant.id} active="settings" />}

      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <form onSubmit={onSubmit} noValidate>
          <fieldset disabled={!canEdit || isSubmitting} className="grid gap-8">
            {!canEdit && (
              <p className="rounded-lg border border-dashed px-3 py-2.5 text-sm text-muted-foreground">
                Only admins can change assistants.
              </p>
            )}

            <Section title="Identity">
              <FormField id="name" label="Name" error={errors.name?.message}>
                <Input
                  id="name"
                  placeholder="e.g. Max, or TechStore Support"
                  autoFocus={isNew}
                  aria-invalid={!!errors.name}
                  aria-describedby={errors.name ? "name-error" : undefined}
                  {...register("name")}
                />
              </FormField>

              <fieldset className="grid gap-2">
                <legend className="mb-2 text-sm font-medium">Icon</legend>
                <div className="flex flex-wrap gap-2">
                  {(Object.keys(AVATARS) as AvatarName[]).map((avatar) => (
                    <label
                      key={avatar}
                      title={AVATARS[avatar].label}
                      className="cursor-pointer rounded-full p-0.5 ring-2 ring-transparent transition-shadow has-checked:ring-foreground has-focus-visible:ring-ring/60"
                    >
                      <input
                        type="radio"
                        value={avatar}
                        className="sr-only"
                        aria-label={AVATARS[avatar].label}
                        {...register("avatar")}
                      />
                      <AssistantAvatar avatar={avatar} color={validColor(draft.theme_color)} />
                    </label>
                  ))}
                </div>
              </fieldset>

              <Controller
                control={control}
                name="theme_color"
                render={({ field }) => (
                  <fieldset className="grid gap-2">
                    <legend className="mb-2 text-sm font-medium">Colour</legend>
                    <div className="flex flex-wrap items-center gap-2">
                      {THEME_COLORS.map((swatch) => {
                        const selected = field.value.toLowerCase() === swatch.value;
                        return (
                          <button
                            key={swatch.value}
                            type="button"
                            aria-label={swatch.label}
                            aria-pressed={selected}
                            onClick={() => field.onChange(swatch.value)}
                            className={cn(
                              "size-7 rounded-full outline-none ring-2 ring-transparent ring-offset-2 ring-offset-background transition-shadow focus-visible:ring-ring/60",
                              selected && "ring-foreground",
                            )}
                            style={{ backgroundColor: swatch.value }}
                          />
                        );
                      })}
                      <Input
                        aria-label="Colour as hex code"
                        value={field.value}
                        onChange={(event) => field.onChange(event.target.value)}
                        onBlur={field.onBlur}
                        aria-invalid={!!errors.theme_color}
                        className="ml-1 w-28 font-mono"
                        maxLength={7}
                      />
                    </div>
                    {errors.theme_color && (
                      <p className="text-sm text-destructive" role="alert">
                        {errors.theme_color.message}
                      </p>
                    )}
                  </fieldset>
                )}
              />
            </Section>

            <Section title="Conversation">
              <FormField id="welcome_message" label="Welcome message" error={errors.welcome_message?.message}>
                <Textarea
                  id="welcome_message"
                  rows={2}
                  maxLength={300}
                  aria-invalid={!!errors.welcome_message}
                  aria-describedby="welcome_message-hint"
                  {...register("welcome_message")}
                />
                <Hint id="welcome_message-hint" count={draft.welcome_message?.length ?? 0} max={300}>
                  The first message a visitor sees.
                </Hint>
              </FormField>

              <fieldset className="grid gap-2">
                <legend className="mb-2 text-sm font-medium">Tone</legend>
                <div className="grid gap-2 sm:grid-cols-2">
                  {TONES.map((tone) => (
                    <label
                      key={tone.value}
                      className="grid cursor-pointer gap-1 rounded-lg border p-3 transition-colors hover:bg-muted/40 has-checked:border-foreground has-checked:bg-muted/50 has-focus-visible:ring-3 has-focus-visible:ring-ring/50"
                    >
                      <span className="flex items-center gap-2 text-sm font-medium">
                        <input type="radio" value={tone.value} className="accent-foreground" {...register("tone")} />
                        {tone.label}
                      </span>
                      <span className="pl-5 text-sm text-muted-foreground">“{tone.sample}”</span>
                    </label>
                  ))}
                </div>
              </fieldset>

              <FormField id="instructions" label="Instructions (optional)" error={errors.instructions?.message}>
                <Textarea
                  id="instructions"
                  rows={5}
                  maxLength={2000}
                  placeholder={"e.g. Never promise delivery dates.\nFor damaged items, give our email: help@techstore.com"}
                  aria-invalid={!!errors.instructions}
                  aria-describedby="instructions-hint"
                  {...register("instructions")}
                />
                <Hint id="instructions-hint" count={draft.instructions?.length ?? 0} max={2000}>
                  Added to the built-in rules, never replacing them: the assistant still answers
                  only from your documents, cites them, and says when it doesn&apos;t know.
                </Hint>
              </FormField>
            </Section>

            {isNew && (
              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" className="mt-0.5 accent-foreground" {...register("is_default")} />
                <span>
                  Make this the default assistant
                  <span className="block text-muted-foreground">
                    It answers in the dashboard chat and wherever no other assistant is chosen.
                  </span>
                </span>
              </label>
            )}

            {canEdit && (
              <div className="flex items-center gap-2 border-t pt-6">
                <Button type="submit" isDisabled={isSubmitting || (!isNew && !isDirty)}>
                  {isSubmitting ? "Saving…" : isNew ? "Create assistant" : "Save changes"}
                </Button>
                {isNew ? (
                  <LinkButton href="/assistants" variant="ghost">
                    Cancel
                  </LinkButton>
                ) : (
                  isDirty && (
                    <Button variant="ghost" onPress={() => reset()}>
                      Discard changes
                    </Button>
                  )
                )}
              </div>
            )}
          </fieldset>
        </form>

        <aside className="lg:sticky lg:top-6" aria-label="Preview">
          <p className="mb-2 text-sm font-medium">Preview</p>
          <WidgetPreview
            orgId={currentOrg.id}
            canTest={canEdit}
            settings={{
              name: draft.name ?? "",
              welcomeMessage: draft.welcome_message ?? "",
              themeColor: draft.theme_color ?? DEFAULT_THEME_COLOR,
              avatar: draft.avatar ?? "sparkles",
              tone: draft.tone ?? "friendly",
              instructions: draft.instructions ?? "",
            }}
          />
        </aside>
      </div>
    </>
  );
}

function valuesOf(assistant: Assistant): AssistantValues {
  return {
    name: assistant.name,
    tone: assistant.tone,
    instructions: assistant.instructions,
    welcome_message: assistant.welcome_message,
    theme_color: assistant.theme_color,
    avatar: assistant.avatar,
    is_default: assistant.is_default,
  };
}

function validColor(value: string | undefined): string {
  return value && /^#[0-9a-f]{6}$/i.test(value) ? value : DEFAULT_THEME_COLOR;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-5">
      <h2 className="text-base font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Hint({
  id,
  count,
  max,
  children,
}: {
  id: string;
  count: number;
  max: number;
  children: React.ReactNode;
}) {
  return (
    <p id={id} className="flex justify-between gap-4 text-xs text-muted-foreground">
      <span>{children}</span>
      <span className="shrink-0 tabular-nums">
        {count}/{max}
      </span>
    </p>
  );
}
