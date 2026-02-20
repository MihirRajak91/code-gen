import { useCallback } from "react";

import { ChatPanel } from "./components/ChatPanel";
import { EditorPanel } from "./components/EditorPanel";
import { IRDebugPanel } from "./components/IRDebugPanel";
import { PreviewPanel } from "./components/PreviewPanel";
import { useWebSocket } from "./hooks/useWebSocket";
import { postRunTurn } from "./lib/api";
import { useAppStore } from "./store";
import type {
  ComponentTreeIR,
  DataIR,
  GeneratedFiles,
  GeneratedSupportFiles,
  IRPayload,
  LayoutIR,
  PatchOpDebug,
  UIPlan,
  WsEvent
} from "./types";

type SendOptions = {
  userApproval?: boolean;
};

const emptyIR = (): IRPayload => ({
  component_tree: null,
  layout: null,
  data: null,
  behavior: null
});

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const toIRPayload = (value: unknown): IRPayload => {
  if (!isRecord(value)) return emptyIR();
  return {
    component_tree: (isRecord(value.component_tree) ? value.component_tree : null) as ComponentTreeIR | null,
    layout: (isRecord(value.layout) ? value.layout : null) as LayoutIR | null,
    data: (isRecord(value.data) ? value.data : null) as DataIR | null,
    behavior: (isRecord(value.behavior) ? value.behavior : null) as IRPayload["behavior"]
  };
};

const toGeneratedFiles = (value: unknown, fallback: GeneratedFiles): GeneratedFiles => {
  if (!isRecord(value)) return fallback;
  const page = value["Page.tsx"];
  const types = value["types.ts"];
  const api = value["api.ts"];
  if (typeof page !== "string" || typeof types !== "string" || typeof api !== "string") {
    return fallback;
  }
  return {
    "Page.tsx": page,
    "types.ts": types,
    "api.ts": api
  };
};

const toSupportFiles = (value: unknown): GeneratedSupportFiles => {
  if (!isRecord(value)) return {};
  const supportFiles: GeneratedSupportFiles = {};
  for (const [path, content] of Object.entries(value)) {
    if (typeof content === "string") {
      supportFiles[path] = content;
    }
  }
  return supportFiles;
};

const toPatchOp = (value: unknown): PatchOpDebug | null => {
  if (!isRecord(value)) return null;
  if (typeof value.op_type !== "string") return null;
  return {
    op_type: value.op_type,
    target: typeof value.target === "string" ? value.target : undefined,
    payload: isRecord(value.payload) ? value.payload : undefined
  };
};

const toUIPlan = (value: unknown): UIPlan | null => {
  if (!isRecord(value)) return null;
  if (typeof value.title !== "string") return null;
  if (!Array.isArray(value.pages) || !Array.isArray(value.components)) return null;
  if (typeof value.notes !== "string") return null;
  return {
    title: value.title,
    pages: value.pages.filter((x): x is string => typeof x === "string"),
    components: value.components.filter((x): x is string => typeof x === "string"),
    notes: value.notes
  };
};

const getErrorMessage = (error: unknown, fallback: string): string => {
  if (error && typeof error === "object") {
    const maybeError = error as {
      message?: string;
      response?: { data?: { detail?: string; message?: string } };
    };
    if (typeof maybeError.response?.data?.detail === "string") return maybeError.response.data.detail;
    if (typeof maybeError.response?.data?.message === "string") return maybeError.response.data.message;
    if (typeof maybeError.message === "string") return maybeError.message;
  }
  return fallback;
};

export default function App() {
  const sessionId = useAppStore((s) => s.sessionId);
  const ddl = useAppStore((s) => s.ddl);
  const files = useAppStore((s) => s.files);
  const addUserMessage = useAppStore((s) => s.addUserMessage);
  const addAssistantMessage = useAppStore((s) => s.addAssistantMessage);
  const handleWsEvent = useAppStore((s) => s.handleWsEvent);
  const setPlanning = useAppStore((s) => s.setPlanning);
  const setFiles = useAppStore((s) => s.setFiles);
  const setSupportFiles = useAppStore((s) => s.setSupportFiles);
  const setIR = useAppStore((s) => s.setIR);
  const setUIPlan = useAppStore((s) => s.setUIPlan);
  const setLatestPatchOp = useAppStore((s) => s.setLatestPatchOp);
  const setLastError = useAppStore((s) => s.setLastError);

  const onEvent = useCallback(
    (event: WsEvent) => {
      handleWsEvent(event);
    },
    [handleWsEvent]
  );

  const { sendMessage } = useWebSocket({ sessionId, onEvent });

  const onSend = async (content: string, options?: SendOptions) => {
    addUserMessage(content);
    sendMessage(content);
    setLastError(null);

    try {
      const body = await postRunTurn({
        session_id: sessionId,
        message: content,
        ddl: ddl.trim() ? ddl : null,
        user_approval: options?.userApproval ?? null
      });
      setPlanning(body.planning);

      const plan = toUIPlan(body.generation.ui_plan);
      if (plan) {
        setUIPlan(plan);
      }

      if (body.mode === "generated" || body.mode === "patch_applied") {
        const nextFiles = toGeneratedFiles(body.generation.files, files);
        const nextSupportFiles = toSupportFiles(body.generation.support_files);
        const nextIR = toIRPayload(body.generation.ir);
        setFiles(nextFiles);
        setSupportFiles(nextSupportFiles);
        setIR(nextIR, body.generation.ir_version);
      }

      if (body.mode === "patch_applied") {
        setLatestPatchOp(toPatchOp(body.patch.patch_op));
      } else if (body.mode === "generated") {
        setLatestPatchOp(null);
      }

      if (body.mode === "error") {
        const message = body.assistant_message || "Failed to process request.";
        setLastError(message);
      } else {
        setLastError(null);
      }

      addAssistantMessage(body.assistant_message || "Done.");
    } catch (error) {
      const message = getErrorMessage(error, "Failed to process request.");
      setLastError(message);
      addAssistantMessage(`Pipeline error: ${message}`);
    }
  };

  return (
    <div className="grid h-screen grid-cols-1 grid-rows-[minmax(260px,35vh)_minmax(320px,1fr)_minmax(260px,35vh)] gap-3 bg-gradient-to-br from-background to-muted/40 p-3 lg:grid-cols-12 lg:grid-rows-1">
      <section className="min-h-0 lg:col-span-3">
        <ChatPanel onSend={onSend} />
      </section>
      <section className="grid min-h-0 grid-rows-[1fr_auto] gap-3 lg:col-span-5">
        <EditorPanel />
        <IRDebugPanel />
      </section>
      <section className="min-h-0 lg:col-span-4">
        <PreviewPanel />
      </section>
    </div>
  );
}
