export interface Authority {
  authority: string;
}

export interface Profile {
  id: number;
  username: string;
  displayName: string;
  roles: Authority[];
  /** A temporary account created for a visitor who chose not to sign in. */
  guest?: boolean;
}

export interface HealthStatus {
  status: string;
}

export interface AgentStatus {
  provider: string;
  model: string;
  realModelEnabled: boolean;
}

export interface Report {
  id: number;
  sessionId: string;
  username: string;
  displayName: string;
  content: string;
  intent: string;
  emotion: string;
  emotionScore: number;
  riskLevel: string;
  confidence: number;
  summary: string;
  createdAt: string;
}

export interface RiskCase {
  id: number;
  reportId: number;
  riskLevel: string;
  status: string;
  summary: string;
  handoffSummary: string;
  /** First staff member who followed the case up, and when. */
  followedUpBy?: string;
  followedUpAt?: string;
  createdAt: string;
  updatedAt: string;
}

export interface ToolRecord {
  id: number;
  reportId: number;
  status: string;
  message: string;
  createdAt: string;
  filePath?: string;
}

export interface ConversationMessage {
  role: string;
  content: string;
  createdAt: string;
}

export interface Conversation {
  sessionId: string;
  title: string;
  messages: ConversationMessage[];
}

export interface KnowledgeStatus {
  databaseChunks: number;
  vectorAvailable: boolean;
  vectorChunks?: number;
  languageChunks?: { zh: number; en: number; other: number };
}

export interface KnowledgeIngestResult {
  source: string;
  chunks: number;
}

/** Neutral progress stages streamed while the agents work; they never reveal risk. */
export type ChatStage = "reading" | "reflecting" | "gathering" | "composing";

export type ChatStreamEvent =
  | { type: "progress"; stage: ChatStage }
  | { type: "meta"; sessionId: string }
  | { type: "token"; content: string }
  | { type: "replace"; content: string }
  | { type: "error"; message: string }
  | { type: "done" };


export interface CaseNote {
  id: number;
  caseId: number;
  actor: string;
  note: string;
  createdAt: string;
}

export interface AgentStepRecord {
  kind?: string;
  step?: number;
  agent?: string;
  action?: string;
  observation?: string;
  type?: string;
  actor?: string;
  message?: string;
  title?: string;
  status?: string;
  owner?: string;
  artifactKind?: string;
  confidence?: number;
}

export interface RetrievedKnowledge {
  chunk_id?: number | null;
  source: string;
  content: string;
  score: number;
}

export interface AgentTrace {
  id: number;
  sessionId: string;
  reportId?: number | null;
  username: string;
  intent: string;
  riskLevel: string;
  originalInput: string;
  sanitizedInput: string;
  memoryBrief: string;
  agentSteps: AgentStepRecord[];
  retrievedKnowledge: RetrievedKnowledge[];
  responseMessages: { role: string; content: string }[];
  assessment: Record<string, unknown>;
  createdAt: string;
}
