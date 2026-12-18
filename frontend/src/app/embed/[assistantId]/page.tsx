import { EmbedChat } from "@/components/widget/embed-chat";

/** /embed/<assistantId>?key=<public key>: what widget.js shows in its iframe (M48). */
export default async function EmbedPage({ params, searchParams }: PageProps<"/embed/[assistantId]">) {
  const { assistantId } = await params;
  const { key } = await searchParams;
  return <EmbedChat assistantId={assistantId} widgetKey={typeof key === "string" ? key : ""} />;
}
