import { FormEvent, useState } from "react";

import { useAppStore } from "../store";
import { AgentStatus } from "./AgentStatus";
import { ChatMessage } from "./ChatMessage";

interface Props {
  onSend: (content: string) => void;
}

export function ChatPanel({ onSend }: Props) {
  const [input, setInput] = useState("");
  const chat = useAppStore((s) => s.chat);
  const status = useAppStore((s) => s.agentStatus);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!input.trim()) return;
    onSend(input.trim());
    setInput("");
  };

  return (
    <div className="flex h-full flex-col rounded border bg-white p-3">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold">Conversation</h2>
        <AgentStatus status={status} />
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
          placeholder="Describe the UI you want..."
          className="flex-1 rounded border px-2 py-1 text-sm"
        />
        <button type="submit" className="rounded bg-slate-800 px-3 py-1 text-sm text-white">
          Send
        </button>
      </form>
    </div>
  );
}
