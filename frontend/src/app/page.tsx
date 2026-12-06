import { ChartColumnIcon, MessageSquareIcon, SearchIcon, UploadIcon } from "lucide-react";
import { BackendStatus } from "@/components/shared/backend-status";

import { LinkButton } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const features = [
  {
    icon: UploadIcon,
    title: "Upload your knowledge",
    description: "PDFs, Word documents, text files and website URLs.",
  },
  {
    icon: SearchIcon,
    title: "Advanced retrieval",
    description: "Hybrid search, re-ranking and query rewriting find the right answer.",
  },
  {
    icon: MessageSquareIcon,
    title: "Cited answers",
    description: "Every answer links back to the exact source document and page.",
  },
  {
    icon: ChartColumnIcon,
    title: "Analytics & evaluation",
    description: "Track usage, unanswered questions and answer quality.",
  },
];

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col items-center gap-16 px-6 py-20">
      {/* Hero */}
      <section className="flex flex-col items-center gap-6 text-center">
        <span className="rounded-full border px-3 py-1 text-xs text-muted-foreground">
          AI-powered customer support
        </span>
        <h1 className="max-w-3xl text-4xl font-bold tracking-tight sm:text-5xl">
          Your own AI support assistant, trained on your documents
        </h1>
        <p className="max-w-2xl text-lg text-muted-foreground">
          Upload your docs, customize your assistant and embed it on your website. Customers get
          instant, accurate answers with sources.
        </p>
        <div className="flex gap-3">
          <LinkButton href="/signup" size="lg">
            Get started
          </LinkButton>
          <LinkButton href="/login" size="lg" variant="outline">
            Log in
          </LinkButton>
        </div>
      </section>

      {/* Features */}
      <section className="grid w-full gap-4 sm:grid-cols-2">
        {features.map(({ icon: Icon, title, description }) => (
          <Card key={title}>
            <CardHeader>
              <Icon className="mb-2 size-5 text-muted-foreground" />
              <CardTitle>{title}</CardTitle>
              <CardDescription>{description}</CardDescription>
            </CardHeader>
          </Card>
        ))}
      </section>
       <BackendStatus />
    </main>
  );
}