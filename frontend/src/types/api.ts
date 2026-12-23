// Shapes of backend responses. Keep in sync with FastAPI schemas.
export type HealthResponse = {
  status: "ok" | "degraded";
  environment: string;
  db: "ok" | "error";
};

export type User = {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  created_at: string;
};

export type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
};

export type MemberRole = "owner" | "admin" | "member";
export type AssignableRole = Exclude<MemberRole, "owner">;

/** An organization (workspace) + the current user's role in it. */
export type Organization = {
  id: string;
  name: string;
  slug: string;
  created_at: string;
  role: MemberRole;
};

export type Member = {
  user_id: string;
  email: string;
  full_name: string | null;
  role: MemberRole;
  joined_at: string;
};

export type Invitation = {
  id: string;
  email: string;
  role: MemberRole;
  expires_at: string;
  created_at: string;
};

export type InvitationCreated = Invitation & { invite_url: string };


// ---------- Knowledge base (M19–M30) ----------

export type DocumentStatus = "pending" | "processing" | "ready" | "failed" | "duplicate";
export type DocumentSourceType = "pdf" | "docx" | "txt" | "url";

/** Named KnowledgeDocument because `Document` is already the browser's DOM type. */
export type KnowledgeDocument = {
  id: string;
  title: string;
  source_type: DocumentSourceType;
  status: DocumentStatus;
  filename: string | null;
  source_url: string | null;
  content_type: string | null;
  size_bytes: number | null;
  chunk_count: number;
  error: string | null;
  duplicate_of_id: string | null;
  uploaded_by_id: string | null;
  is_updating: boolean; // a new version is being processed; the old one still answers (M62)
  update_error: string | null;
  last_checked_at: string | null; // web pages only
  content_updated_at: string | null;
  created_at: string;
  updated_at: string;
};

export type DocumentChunk = {
  id: string;
  chunk_index: number;
  content: string;
  page_number: number | null;
  heading: string | null;
  token_count: number;
};
// ---------- Chat (M33–M36) ----------

export type Citation = {
  number: number; // the [n] used in the answer text
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_number: number | null;
  heading: string | null;
  snippet: string;
  score: number;
};

export type Conversation = {
  id: string;
  title: string;
  channel: "dashboard" | "widget";
  created_at: string;
  last_message_at: string;
};

// M49: a rating of an answer (one per answer)
export type FeedbackRating = "up" | "down";
export type Feedback = {
  rating: FeedbackRating;
  comment: string | null;
  updated_at: string;
};
/** What the person chose: a rating (+ comment for 👎), or null to take it back. */
export type FeedbackChoice = { rating: FeedbackRating; comment: string | null } | null;

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  provider: string | null;
  model: string | null;
  latency_ms: number | null;
  created_at: string;
  feedback?: Feedback | null; // assistant messages only
  // M50: the answer probably didn't help, and why (assistant messages only)
  is_unanswered?: boolean;
  unanswered_reason?: UnansweredReason | null;
  // M57: the live hallucination check (null = not checked)
  faithfulness_check?: FaithfulnessCheck | null;
  faithfulness_score?: number | null;
  unsupported_claims?: string[] | null;
};

/** M57: is every claim of an answer backed by its sources? Checked by the worker. */
export type FaithfulnessCheck = "pending" | "supported" | "unsupported" | "failed";

// ---------- M50–M52: analytics ----------

export type UnansweredReason = "no_answer" | "low_confidence" | "thumbs_down";
export type ConversationChannel = "dashboard" | "widget";

export type AnalyticsOverview = {
  start: string;
  end: string;
  conversations: number;
  questions: number;
  answers: number;
  unanswered: number;
  unanswered_by_reason: Record<UnansweredReason, number>;
  unanswered_rate: number | null; // 0–1; null when there were no answers
  ratings: { up: number; down: number };
  feedback_rate: number | null;
  positive_rate: number | null;
  avg_answer_ms: number | null;
};

export type DayCount = { day: string; questions: number; unanswered: number };

export type UnansweredQuestion = {
  message_id: string;
  conversation_id: string;
  channel: ConversationChannel;
  question: string | null;
  answer: string;
  reason: UnansweredReason;
  rating: FeedbackRating | null;
  comment: string | null;
  created_at: string;
  can_open: boolean;
};

export type Page<T> = { items: T[]; total: number };

export type ConversationSummary = {
  id: string;
  title: string;
  channel: ConversationChannel;
  assistant_name: string | null;
  questions: number;
  unanswered: number;
  unsupported: number; // M57: answers flagged by the hallucination check
  created_at: string;
  last_message_at: string;
};

export type ConversationDetail = { conversation: ConversationSummary; messages: ChatMessage[] };

export type AssistantTone = "friendly" | "professional" | "concise" | "formal";
export type AssistantAvatar = "sparkles" | "bot" | "headset" | "message" | "smile" | "zap";

/** A configurable support assistant (M43). */
export type Assistant = {
  id: string;
  name: string;
  tone: AssistantTone;
  instructions: string;
  welcome_message: string;
  theme_color: string; // "#rrggbb"
  avatar: AssistantAvatar;
  is_default: boolean;
  created_at: string;
  updated_at: string;
};

/** What the editor sends (create, or update with only the changed fields). */
export type AssistantInput = Pick<
  Assistant,
  "name" | "tone" | "instructions" | "welcome_message" | "theme_color" | "avatar"
> & { is_default?: boolean };

/** An assistant's widget key and the websites allowed to use it (M45). */
export type ApiKey = {
  public_key: string;
  allowed_domains: string[];
  updated_at: string;
};

/** GET /public/assistant: what the website widget looks like (M46). */
export type WidgetConfig = Pick<Assistant, "id" | "name" | "welcome_message" | "theme_color" | "avatar">;

/** POST /chat/ask and POST /assistants/preview */
export type AskResult = {
  answer: string;
  citations: Citation[];
  provider: string | null;
  model: string | null;
};

/** One chunk in a retrieval log (M42): a snapshot, the chunk itself may be gone. */
export type LoggedChunk = {
  rank: number;
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_number: number | null;
  heading: string | null;
  score: number;
  snippet: string;
  search_rank: number | null; // final results only: position before reranking
};

/** What the retrieval pipeline did for one answer (M42 Debug panel). */
export type RetrievalLog = {
  id: string;
  message_id: string | null;
  question: string;
  search_query: string;
  rewritten: boolean;
  config: {
    use_rewrite: boolean;
    use_keyword: boolean;
    use_rerank: boolean;
    top_k: number;
    candidates: number;
    max_context_chars: number;
  };
  results: LoggedChunk[];
  candidates: LoggedChunk[];
  timings_ms: Partial<Record<"rewrite" | "search" | "rerank", number>>;
  answer_ms: number | null;
  created_at: string;
};

/** Events of POST /chat/stream (M35), in order: start, token…, citations, done (or error). */
export type ChatStreamEvent =
  | { event: "start"; data: { conversation_id: string; user_message_id: string } }
  | { event: "token"; data: { text: string } }
  | { event: "citations"; data: Citation[] }
  | {
      event: "done";
      data: {
        message_id: string;
        content: string;
        provider: string | null;
        model: string | null;
        latency_ms: number | null;
        first_token_ms: number | null;
      };
    }
  | { event: "error"; data: { message: string } };

// ---------- M53: evaluation datasets ----------

export type EvalDataset = {
  id: string;
  name: string;
  description: string | null;
  question_count: number;
  created_at: string;
  updated_at: string;
};

export type EvalQuestion = {
  id: string;
  question: string;
  expected_answer: string;
  relevant_document_ids: string[]; // may include documents deleted since
  created_at: string;
};

export type EvalQuestionInput = Pick<EvalQuestion, "question" | "expected_answer" | "relevant_document_ids">;

/** A 422 from the CSV import: nothing was imported, these rows need fixing. */
export type ImportProblems = { message: string; problems: { row: number; message: string }[] };

// ---------- M54: retrieval check ----------

export type RetrievalCheckSettings = { use_keyword: boolean; use_rerank: boolean; top_k: number };

export type RetrievalCheck = {
  settings: RetrievalCheckSettings;
  summary: { questions: number; hit_rate: number; precision: number; recall: number; mrr: number };
  skipped: number; // questions without relevant documents
  results: {
    question_id: string;
    question: string;
    relevant_document_ids: string[];
    found: { document_id: string; title: string; relevant: boolean }[];
    hit: boolean;
    precision: number;
    recall: number;
    reciprocal_rank: number;
    first_relevant_rank: number | null;
  }[];
};

// ---------- M55: evaluation runs ----------

export type EvalRunStatus = "queued" | "running" | "completed" | "failed";

export type EvalRunSummary = {
  faithfulness: number | null;
  answer_relevancy: number | null;
  context_precision: number | null;
  context_recall: number | null;
  hit_rate: number | null;
  retrieval_precision: number | null;
  retrieval_recall: number | null;
  mrr: number | null;
  failed_questions: number;
  avg_answer_ms: number | null;
};

export type EvalRun = {
  id: string;
  dataset_id: string;
  status: EvalRunStatus;
  settings: RetrievalCheckSettings;
  question_count: number;
  completed_count: number;
  summary: EvalRunSummary | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type EvalResult = {
  id: string;
  position: number;
  question_id: string | null;
  question: string;
  expected_answer: string;
  answer: string | null;
  sources: { title: string; text: string }[];
  latency_ms: number | null;
  faithfulness: number | null;
  answer_relevancy: number | null;
  context_precision: number | null;
  context_recall: number | null;
  retrieval: { hit: number; precision: number; recall: number; reciprocal_rank: number } | null;
  // What the judge decided, per metric (shape depends on the metric)
  judgements: {
    faithfulness?: { claim: string; supported: boolean }[] | null;
    answer_relevancy?: { questions: string[]; noncommittal: boolean } | null;
    context_precision?: boolean[] | null;
    context_recall?: { statement: string; in_sources: boolean }[] | null;
  };
  error: string | null;
};

export type EvalRunDetail = { run: EvalRun; dataset_name: string; results: EvalResult[] };

// ---------- M56: experiments ----------

export type SetupKey = "dense" | "hybrid" | "hybrid_rerank";

export type ExperimentSetup = {
  key: SetupKey;
  label: string;
  settings: RetrievalCheckSettings;
  retrieval: RetrievalCheck["summary"] | null; // null: no question has relevant documents
  run: EvalRun | null; // when the answers are graded too
};

export type Experiment = {
  id: string;
  dataset_id: string;
  dataset_name?: string | null;
  top_k: number;
  grade_answers: boolean;
  created_at: string;
  setups: ExperimentSetup[];
};
