import { FormEvent, useState } from "react";

import { useAppStore } from "../store";
import { AgentStatus } from "./AgentStatus";
import { ChatMessage } from "./ChatMessage";

interface Props {
  onSend: (content: string, options?: { userApproval?: boolean }) => void;
}

export function ChatPanel({ onSend }: Props) {
  const [input, setInput] = useState("");
  const sessionId = useAppStore((s) => s.sessionId);
  const ddl = useAppStore((s) => s.ddl);
  const setDdl = useAppStore((s) => s.setDdl);
  const loadSampleDdl = useAppStore((s) => s.loadSampleDdl);
  const resetSession = useAppStore((s) => s.resetSession);
  const chat = useAppStore((s) => s.chat);
  const status = useAppStore((s) => s.agentStatus);
  const planningStatus = useAppStore((s) => s.planningStatus);
  const designBrief = useAppStore((s) => s.designBrief);
  const missingFields = useAppStore((s) => s.missingFields);
  const readyToGenerate = useAppStore((s) => s.readyToGenerate);
  const requiresUserApproval = useAppStore((s) => s.requiresUserApproval);
  const userApproved = useAppStore((s) => s.userApproved);
  const nextQuestion = useAppStore((s) => s.nextQuestion);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!input.trim()) return;
    onSend(input.trim());
    setInput("");
  };

  const onLoadSample = () => {
    loadSampleDdl();
  };

  const onResetSession = () => {
    resetSession();
    setInput("");
  };

  const onApproveAndGenerate = () => {
    onSend("Approve and generate now.", { userApproval: true });
  };

  return (
    <div className="flex h-full flex-col rounded border bg-white p-3">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold">Conversation</h2>
        <AgentStatus status={status} />
      </div>
      <div className="mb-3">
        <div className="mb-1 flex items-center justify-between">
          <label htmlFor="ddl-input" className="block text-xs font-semibold text-slate-700">
            DDL Schema
          </label>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onLoadSample}
              className="rounded border px-2 py-1 text-xs text-slate-700 hover:bg-slate-100"
            >
              Load sample DDL
            </button>
            <button
              type="button"
              onClick={onResetSession}
              className="rounded border border-rose-300 px-2 py-1 text-xs text-rose-700 hover:bg-rose-50"
            >
              Reset session
            </button>
          </div>
        </div>
        <textarea
          id="ddl-input"
          value={ddl}
          onChange={(e) => setDdl(e.target.value)}
          placeholder="Paste CREATE TABLE statements here..."
          className="h-32 w-full resize-y rounded border px-2 py-1 font-mono text-xs"
        />
        <div className="mt-1 text-[11px] text-slate-500">Session: {sessionId}</div>
      </div>

      <div className="mb-3 rounded border bg-slate-50 p-2 text-[11px]">
        <div className="mb-1 flex items-center justify-between">
          <span className="font-semibold text-slate-700">Planning</span>
          <span
            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
              readyToGenerate ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-700"
            }`}
          >
            {planningStatus}
          </span>
        </div>

        <div className="space-y-1 text-slate-700">
          <div>
            <span className="font-semibold">Goal:</span> {designBrief.goal || "-"}
          </div>
          <div>
            <span className="font-semibold">Screens:</span> {designBrief.screens.join(", ") || "-"}
          </div>
          <div>
            <span className="font-semibold">Entities:</span> {designBrief.data_entities.join(", ") || "-"}
          </div>
          <div>
            <span className="font-semibold">Actions:</span> {designBrief.core_actions.join(", ") || "-"}
          </div>
          <div>
            <span className="font-semibold">Style:</span> {designBrief.style_direction || "-"}
          </div>
        </div>

        <div className="mt-2 text-slate-600">
          <span className="font-semibold">Missing:</span>{" "}
          {missingFields.length ? missingFields.join(", ") : "none"}
        </div>

        <div className="mt-1 text-slate-600">
          {nextQuestion ? `Next: ${nextQuestion}` : "Say 'generate' when satisfied."}
        </div>

        <div className="mt-1 text-slate-600">Approval: {userApproved ? "approved" : "pending"}</div>

        {requiresUserApproval && readyToGenerate && !userApproved ? (
          <div className="mt-2">
            <button
              type="button"
              onClick={onApproveAndGenerate}
              className="rounded bg-emerald-600 px-2 py-1 text-[11px] font-semibold text-white hover:bg-emerald-700"
            >
              Approve & Generate
            </button>
          </div>
        ) : null}
      </div>

      <div className="mb-3 flex-1 overflow-auto">
        {chat.map((m) => (
          <ChatMessage key={m.id} message={m} />
        ))}
      </div>
      <form onSubmit={submit} className="flex gap-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Describe design details or say generate..."
          className="flex-1 rounded border px-2 py-1 text-sm"
        />
        <button type="submit" className="rounded bg-slate-800 px-3 py-1 text-sm text-white">
          Send
        </button>
      </form>
    </div>
  );
}
