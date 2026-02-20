import { create } from "zustand";

import type {
  ChatMessage,
  DesignBrief,
  FileName,
  GeneratedFiles,
  GeneratedSupportFiles,
  IRPayload,
  PatchOpDebug,
  PlanningState,
  SessionState,
  WsEvent
} from "../types";

interface AppStore extends SessionState {
  activeFile: FileName;
  setDdl: (ddl: string) => void;
  loadSampleDdl: () => void;
  resetSession: () => void;
  addUserMessage: (content: string) => void;
  addAssistantMessage: (content: string) => void;
  setPlanning: (planning: PlanningState) => void;
  setFiles: (files: GeneratedFiles) => void;
  setSupportFiles: (supportFiles: GeneratedSupportFiles) => void;
  updateFile: (name: FileName, content: string) => void;
  updateSupportFile: (path: string, content: string) => void;
  setIR: (ir: IRPayload, irVersion: number) => void;
  setUIPlan: (uiPlan: SessionState["uiPlan"]) => void;
  setLatestPatchOp: (patchOp: PatchOpDebug | null) => void;
  setLastError: (message: string | null) => void;
  handleWsEvent: (event: WsEvent) => void;
  setActiveFile: (file: FileName) => void;
}

const createDefaultFiles = (): GeneratedFiles => ({
  "Page.tsx": `import React from "react";

export default function Page() {
  return <div className="p-4">Generated output will appear here.</div>;
}
`,
  "types.ts": "export type GeneratedRecord = Record<string, unknown>;\n",
  "api.ts": "import type { GeneratedRecord } from \"./types\";\n\nexport async function fetchData(): Promise<GeneratedRecord[]> {\n  return [];\n}\n"
});

const createDefaultSupportFiles = (): GeneratedSupportFiles => ({});

const createDefaultIR = (): IRPayload => ({
  component_tree: null,
  layout: null,
  data: null,
  behavior: null
});

const createDefaultDesignBrief = (): DesignBrief => ({
  goal: "",
  screens: [],
  data_entities: [],
  core_actions: [],
  style_direction: "",
  constraints: [],
  notes: ""
});

const defaultDdl = `CREATE TABLE users (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  height_cm NUMERIC,
  weight_kg NUMERIC
);`;

const nowIso = () => new Date().toISOString();
const nextId = () => `${Date.now()}-${Math.random().toString(16).slice(2)}`;
const nextSessionId = () => `demo-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;

export const useAppStore = create<AppStore>((set) => ({
  sessionId: nextSessionId(),
  ddl: defaultDdl,
  irVersion: 0,
  latestPatchOp: null,
  lastError: null,
  planningStatus: "collecting",
  designBrief: createDefaultDesignBrief(),
  missingFields: ["goal", "screens", "data_entities", "core_actions", "ddl"],
  readyToGenerate: false,
  requiresUserApproval: true,
  userApproved: false,
  nextQuestion: null,
  chat: [],
  uiPlan: null,
  ir: createDefaultIR(),
  files: createDefaultFiles(),
  supportFiles: createDefaultSupportFiles(),
  agentStatus: null,
  activeFile: "Page.tsx",
  setDdl: (ddl: string) => set(() => ({ ddl })),
  loadSampleDdl: () => set(() => ({ ddl: defaultDdl })),
  resetSession: () =>
    set((state) => ({
      sessionId: nextSessionId(),
      ddl: state.ddl,
      chat: [],
      uiPlan: null,
      ir: createDefaultIR(),
      irVersion: 0,
      latestPatchOp: null,
      lastError: null,
      planningStatus: "collecting",
      designBrief: createDefaultDesignBrief(),
      missingFields: ["goal", "screens", "data_entities", "core_actions", "ddl"],
      readyToGenerate: false,
      requiresUserApproval: true,
      userApproved: false,
      nextQuestion: null,
      files: createDefaultFiles(),
      supportFiles: createDefaultSupportFiles(),
      agentStatus: null,
      activeFile: "Page.tsx"
    })),
  addUserMessage: (content: string) =>
    set((state) => ({
      chat: [...state.chat, { id: nextId(), role: "user", content, createdAt: nowIso() } as ChatMessage]
    })),
  addAssistantMessage: (content: string) =>
    set((state) => ({
      chat: [...state.chat, { id: nextId(), role: "assistant", content, createdAt: nowIso() } as ChatMessage]
    })),
  setPlanning: (planning: PlanningState) =>
    set(() => ({
      planningStatus: planning.status,
      designBrief: planning.design_brief,
      missingFields: planning.missing_fields,
      readyToGenerate: planning.ready_to_generate,
      requiresUserApproval: planning.requires_user_approval,
      userApproved: planning.user_approved,
      nextQuestion: planning.next_question
    })),
  setFiles: (files: GeneratedFiles) => set(() => ({ files })),
  setSupportFiles: (supportFiles: GeneratedSupportFiles) => set(() => ({ supportFiles })),
  updateFile: (name: FileName, content: string) =>
    set((state) => ({
      files: {
        ...state.files,
        [name]: content
      }
    })),
  updateSupportFile: (path: string, content: string) =>
    set((state) => ({
      supportFiles: {
        ...state.supportFiles,
        [path]: content
      }
    })),
  setIR: (ir: IRPayload, irVersion: number) => set(() => ({ ir, irVersion })),
  setUIPlan: (uiPlan) => set(() => ({ uiPlan })),
  setLatestPatchOp: (patchOp: PatchOpDebug | null) => set(() => ({ latestPatchOp: patchOp })),
  setLastError: (message: string | null) => set(() => ({ lastError: message })),
  setActiveFile: (file) => set(() => ({ activeFile: file })),
  handleWsEvent: (event: WsEvent) =>
    set((state) => {
      if (event.type === "agent_status") {
        const status =
          typeof event.data === "object" && event.data !== null && "status" in event.data
            ? String((event.data as Record<string, unknown>).status)
            : "thinking";

        return {
          agentStatus: {
            agent: event.agent || "orchestrator",
            status
          }
        };
      }

      if (event.type === "token" && typeof event.data === "string") {
        const last = state.chat[state.chat.length - 1];
        if (last?.role === "assistant") {
          const updated = [...state.chat];
          updated[updated.length - 1] = { ...last, content: last.content + event.data };
          return { chat: updated };
        }

        return {
          chat: [...state.chat, { id: nextId(), role: "assistant", content: event.data, createdAt: nowIso() }]
        };
      }

      if (event.type === "done") {
        return {
          agentStatus: {
            agent: event.agent || "orchestrator",
            status: "idle"
          }
        };
      }

      if (event.type === "error") {
        const message = typeof event.data === "string" ? event.data : "WebSocket error";
        return {
          agentStatus: {
            agent: event.agent || "orchestrator",
            status: "error"
          },
          lastError: message
        };
      }

      return {};
    })
}));
