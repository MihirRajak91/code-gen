export type WsEventType = "agent_status" | "token" | "done" | "error";
export type FileName = "Page.tsx" | "types.ts" | "api.ts";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
}

export interface AgentStatus {
  agent: string;
  status: string;
}

export interface WsEvent {
  type: WsEventType;
  agent: string | null;
  data: Record<string, unknown> | string;
}

export interface UIPlan {
  title: string;
  pages: string[];
  components: string[];
  notes: string;
}

export interface ComponentTreeIR {
  root: string;
  nodes: Array<Record<string, unknown>>;
}

export interface LayoutIR {
  regions: Array<Record<string, unknown>>;
  theme_override?: Record<string, unknown>;
}

export interface DataIR {
  entities: Array<Record<string, unknown>>;
  bindings: Array<Record<string, unknown>>;
}

export interface BehaviorIR {
  actions: Array<Record<string, unknown>>;
  validations: Array<Record<string, unknown>>;
  applied_ops?: Array<Record<string, unknown>>;
}

export interface IRPayload {
  component_tree: ComponentTreeIR | null;
  layout: LayoutIR | null;
  data: DataIR | null;
  behavior: BehaviorIR | null;
}

export interface EditorFile {
  name: FileName;
  content: string;
}

export interface GeneratedFiles {
  "Page.tsx": string;
  "types.ts": string;
  "api.ts": string;
}

export interface SessionState {
  sessionId: string;
  chat: ChatMessage[];
  uiPlan: UIPlan | null;
  ir: IRPayload;
  files: GeneratedFiles;
  agentStatus: AgentStatus | null;
}
