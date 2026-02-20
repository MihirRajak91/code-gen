export type WsEventType = "agent_status" | "token" | "done" | "error";
export type FileName = "Page.tsx" | "types.ts" | "api.ts";
export type RunTurnMode = "planning" | "ready_for_approval" | "generated" | "patch_applied" | "error";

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

export interface PatchOpDebug {
  op_type: string;
  target?: string;
  payload?: Record<string, unknown>;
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

export type GeneratedSupportFiles = Record<string, string>;

export interface DesignBrief {
  goal: string;
  screens: string[];
  data_entities: string[];
  core_actions: string[];
  style_direction: string;
  constraints: string[];
  notes: string;
}

export interface PlanningState {
  status: "collecting" | "ready_for_approval" | "approved" | "generated";
  design_brief: DesignBrief;
  missing_fields: string[];
  ready_to_generate: boolean;
  requires_user_approval: boolean;
  user_approved: boolean;
  next_question: string | null;
}

export interface RunTurnRequest {
  session_id: string;
  message: string;
  ddl: string | null;
  user_approval?: boolean | null;
}

export interface RunTurnGeneration {
  ui_plan: UIPlan | Record<string, unknown>;
  ir: IRPayload | Record<string, unknown>;
  files: GeneratedFiles | Record<string, unknown>;
  support_files: GeneratedSupportFiles | Record<string, unknown>;
  ir_version: number;
  trace: Array<Record<string, unknown>>;
}

export interface RunTurnPatch {
  patch_op: PatchOpDebug | Record<string, unknown>;
  updated_ir: IRPayload | Record<string, unknown>;
  applied: boolean;
  ir_version: number;
  trace: Array<Record<string, unknown>>;
}

export interface RunTurnResponse {
  session_id: string;
  mode: RunTurnMode;
  assistant_message: string;
  planning: PlanningState;
  generation: RunTurnGeneration;
  patch: RunTurnPatch;
  trace: Array<Record<string, unknown>>;
}

export interface SessionState {
  sessionId: string;
  ddl: string;
  irVersion: number;
  latestPatchOp: PatchOpDebug | null;
  lastError: string | null;
  planningStatus: PlanningState["status"];
  designBrief: DesignBrief;
  missingFields: string[];
  readyToGenerate: boolean;
  requiresUserApproval: boolean;
  userApproved: boolean;
  nextQuestion: string | null;
  chat: ChatMessage[];
  uiPlan: UIPlan | null;
  ir: IRPayload;
  files: GeneratedFiles;
  supportFiles: GeneratedSupportFiles;
  agentStatus: AgentStatus | null;
}
