import type { ChatMessage as ChatMessageType } from "../types";

interface Props {
  message: ChatMessageType;
}

export function ChatMessage({ message }: Props) {
  const isUser = message.role === "user";
  return (
    <div className={`mb-2 rounded p-2 text-sm ${isUser ? "bg-blue-100" : "bg-slate-100"}`}>
      <div className="mb-1 text-xs text-slate-500">{message.role}</div>
      <div>{message.content}</div>
    </div>
  );
}
