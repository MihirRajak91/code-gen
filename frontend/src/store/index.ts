import { create } from "zustand";

import type { ChatMessage, FileName, GeneratedFiles, IRPayload, SessionState, WsEvent } from "../types";

interface AppStore extends SessionState {
  activeFile: FileName;
  addUserMessage: (content: string) => void;
  addAssistantMessage: (content: string) => void;
  setFiles: (files: GeneratedFiles) => void;
  updateFile: (name: FileName, content: string) => void;
  setIR: (ir: IRPayload) => void;
  handleWsEvent: (event: WsEvent) => void;
  setActiveFile: (file: FileName) => void;
}

const defaultFiles: GeneratedFiles = {
  "Page.tsx": `import React from "react";

export default function Page() {
  return <div className="p-4">Generated output will appear here.</div>;
}
`,
  "types.ts": "export type GeneratedRecord = Record<string, unknown>;\n",
  "api.ts": "import type { GeneratedRecord } from \"./types\";\n\nexport async function fetchData(): Promise<GeneratedRecord[]> {\n  return [];\n}\n"
};

const defaultIR: IRPayload = {
  component_tree: null,
  layout: null,
  data: null,
  behavior: null
};

const nowIso = () => new Date().toISOString();
const nextId = () => `${Date.now()}-${Math.random().toString(16).slice(2)}`;

export const useAppStore = create<AppStore>((set) => ({
  sessionId: "demo-session",
  chat: [],
  uiPlan: null,
  ir: defaultIR,
  files: defaultFiles,
  agentStatus: null,
  activeFile: "Page.tsx",
  addUserMessage: (content: string) =>
    set((state) => ({
      chat: [...state.chat, { id: nextId(), role: "user", content, createdAt: nowIso() } as ChatMessage]
    })),
  addAssistantMessage: (content: string) =>
    set((state) => ({
      chat: [...state.chat, { id: nextId(), role: "assistant", content, createdAt: nowIso() } as ChatMessage]
    })),
  setFiles: (files: GeneratedFiles) => set(() => ({ files })),
  updateFile: (name: FileName, content: string) =>
    set((state) => ({
      files: {
        ...state.files,
        [name]: content
      }
    })),
  setIR: (ir: IRPayload) => set(() => ({ ir })),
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
        return {
          agentStatus: {
            agent: event.agent || "orchestrator",
            status: "error"
          }
        };
      }

      return {};
    })
}));
