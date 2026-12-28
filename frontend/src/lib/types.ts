/** Responses of the SpecSage API. See /docs on the API for the full description. */

export type Role = "owner" | "member";

export interface Me {
  id: string;
  email: string;
  csrf_token: string;
  active_workspace_id: string | null;
  workspaces: { id: string; name: string; role: Role }[];
  max_upload_mb: number;
  ai_configured: boolean;
}

export interface DocumentItem {
  id: string;
  name: string;
  file_type: "pdf" | "docx" | "txt";
  size_bytes: number;
  page_count: number | null;
  status: "queued" | "processing" | "ready" | "failed";
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  can_delete: boolean;
}

export interface DocumentList {
  items: DocumentItem[];
  total: number;
}

export interface Passage {
  document_id: string;
  document_name: string;
  page: number | null;
  section: string | null;
  content: string;
}

export interface Citation {
  number: number;
  chunk_id: string | null;
  document_id: string | null;
  document_name: string;
  page: number | null;
  section: string | null;
}

export type Feedback = "helpful" | "unhelpful";

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: "answered" | "not_found" | "error" | null;
  citations: Citation[];
  feedback: Feedback | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface Answer {
  conversation_id: string;
  message_id: string;
  status: "answered" | "not_found";
  answer: string;
  citations: Citation[];
}

export interface UsageDay {
  day: string;
  answered: number;
  not_found: number;
  failed: number;
}

export interface Usage {
  days: UsageDay[];
  questions: number;
  answered: number;
  not_found: number;
  failed: number;
  median_response_ms: number | null;
  helpful: number;
  unhelpful: number;
  documents: number;
  documents_ready: number;
  unanswered: { question: string; asked_at: string }[] | null;
}

export interface Member {
  user_id: string;
  email: string;
  role: Role;
}

export interface Invitation {
  id: string;
  role: Role;
  expires_at: string;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  last_used_at: string | null;
  revoked_at: string | null;
}
