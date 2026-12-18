import { z } from "zod";

// Same rules as the backend (app/schemas/evaluation.py)
export const datasetSchema = z.object({
  name: z.string().trim().min(1, "Give the dataset a name").max(120, "Use 120 characters or fewer"),
  description: z.string().trim().max(1000, "Use 1,000 characters or fewer"),
});
export type DatasetValues = z.infer<typeof datasetSchema>;

export const questionSchema = z.object({
  question: z.string().trim().min(1, "Write the question").max(2000, "Use 2,000 characters or fewer"),
  expected_answer: z
    .string()
    .trim()
    .min(1, "Write the correct answer")
    .max(4000, "Use 4,000 characters or fewer"),
  relevant_document_ids: z.array(z.string()).max(20, "Choose at most 20 documents"),
});
export type QuestionValues = z.infer<typeof questionSchema>;
