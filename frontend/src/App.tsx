import { useCallback } from "react";

import { ChatPanel } from "./components/ChatPanel";
import { EditorPanel } from "./components/EditorPanel";
import { IRDebugPanel } from "./components/IRDebugPanel";
import { PreviewPanel } from "./components/PreviewPanel";
import { useWebSocket } from "./hooks/useWebSocket";
import { apiClient } from "./lib/api";
import { useAppStore } from "./store";
import type { IRPayload, WsEvent } from "./types";

const BMI_DEMO_DDL = `
CREATE TABLE users (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  height_cm NUMERIC,
  weight_kg NUMERIC
);
`;

export default function App() {
  const sessionId = useAppStore((s) => s.sessionId);
  const addUserMessage = useAppStore((s) => s.addUserMessage);
  const addAssistantMessage = useAppStore((s) => s.addAssistantMessage);
  const handleWsEvent = useAppStore((s) => s.handleWsEvent);
  const setFiles = useAppStore((s) => s.setFiles);
  const setIR = useAppStore((s) => s.setIR);

  const onEvent = useCallback(
    (event: WsEvent) => {
      handleWsEvent(event);
    },
    [handleWsEvent]
  );

  const { sendMessage } = useWebSocket({ sessionId, onEvent });

  const onSend = async (content: string) => {
    addUserMessage(content);
    sendMessage(content);

    try {
      await apiClient.post("/api/v1/ingest-ddl", { session_id: sessionId, ddl: BMI_DEMO_DDL });
      await apiClient.post("/api/v1/plan", { session_id: sessionId, prompt: content });
      const compileRes = await apiClient.post<IRPayload>("/api/v1/compile", { session_id: sessionId });
      setIR(compileRes.data);

      const emitRes = await apiClient.post<{ files: { "Page.tsx": string; "types.ts": string; "api.ts": string } }>(
        "/api/v1/emit",
        { session_id: sessionId }
      );
      setFiles(emitRes.data.files);
      addAssistantMessage("Generated files updated. You can edit code and see live preview.");
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to run generation pipeline.";
      addAssistantMessage(`Pipeline error: ${message}`);
    }
  };

  return (
    <div className="grid h-screen grid-cols-1 grid-rows-[minmax(260px,35vh)_minmax(320px,1fr)_minmax(260px,35vh)] gap-3 bg-slate-50 p-3 lg:grid-cols-12 lg:grid-rows-1">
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
