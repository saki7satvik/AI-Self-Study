/**
 * Question stored/used on the frontend. Some fields (answer/explanation)
 * may be optional or hidden until grading depending on your workflow.
 */
export interface Question {
  id: string;
  question: string;
  options: string[];
  // authoritative correct answer (optional on frontend until grading)
  answer?: string;
  // explanation may be withheld until after submission
  explanation?: string;
  // frontend-only UI flags
  isComplete?: boolean;
  clientSelectedAnswer?: string | null;
  // optional server metadata
  version?: number;
  created_at?: string;
  updated_at?: string;
  last_edited_by?: string | null;
  history?: any[] | null;
}

export interface QuizContextType {
  topic: string;
  questions: Question[];
  answers: (string | null)[];
  loading: boolean;
  error?: string | null;
  setTopic: (topic: string) => void;
  setQuestions: (questions: Question[]) => void;
  setAnswers: (answers: (string | null)[]) => void;
  // helper to set a single answer by index
  setAnswerAt: (index: number, value: string | null) => void;
  // reveal answers/explanations in the UI (e.g., after submit)
  revealAnswers: (reveal?: boolean) => void;
  fetchQuestions: (topic: string) => Promise<WebSocket | void>;
  cancelFetch: () => void;
}

export interface QuizApiResponse {
  mcqs: Question[];
}

/**
 * WebSocket message types from backend.
 * Using discriminated union for type safety - TypeScript can narrow types based on 'type' field.
 */
export type DeltaMessage = 
  | { type: "job_started"; job_id: string }
  | { type: "delta"; delta: string; job_id?: string }
  | { type: "result"; result: { mcqs: Question[] } }
  | { type: "error"; error: string; message?: string }
  | { type: "complete" };

/**
 * Type guard to check if a message is a result message.
 * Usage: if (isResultMessage(delta)) { delta.result.mcqs ... }
 */
export function isResultMessage(msg: DeltaMessage): msg is Extract<DeltaMessage, { type: "result" }> {
  return msg.type === "result";
}

/**
 * Type guard to check if a message is an error message.
 */
export function isErrorMessage(msg: DeltaMessage): msg is Extract<DeltaMessage, { type: "error" }> {
  return msg.type === "error";
}