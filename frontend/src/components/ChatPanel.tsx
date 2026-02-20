import { FormEvent, useState } from "react";

import { useAppStore } from "../store";
import { AgentStatus } from "./AgentStatus";
import { ChatMessage } from "./ChatMessage";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";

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
    <Card className="flex h-full flex-col overflow-hidden">
      <CardHeader className="space-y-3 border-b pb-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm">Conversation</CardTitle>
          <AgentStatus status={status} />
        </div>
        <div>
          <div className="mb-2 flex items-center justify-between">
            <label htmlFor="ddl-input" className="block text-xs font-semibold text-muted-foreground">
              DDL Schema
            </label>
            <div className="flex items-center gap-2">
              <Button type="button" variant="outline" size="sm" onClick={onLoadSample}>
                Load sample DDL
              </Button>
              <Button type="button" variant="destructive" size="sm" onClick={onResetSession}>
                Reset session
              </Button>
            </div>
          </div>
          <Textarea
          id="ddl-input"
          value={ddl}
          onChange={(e) => setDdl(e.target.value)}
          placeholder="Paste CREATE TABLE statements here..."
          className="h-28 resize-y font-mono text-xs"
        />
        </div>
        <div className="text-[11px] text-muted-foreground">Session: {sessionId}</div>
      </CardHeader>

      <CardContent className="flex min-h-0 flex-1 flex-col gap-3 p-3">
        <div className="rounded-lg border bg-muted/40 p-3 text-[11px]">
          <div className="mb-2 flex items-center justify-between">
            <span className="font-semibold text-muted-foreground">Planning</span>
            <Badge
              variant={readyToGenerate ? "default" : "secondary"}
              className={readyToGenerate ? "bg-emerald-500/20 text-emerald-700 hover:bg-emerald-500/30" : ""}
            >
              {planningStatus}
            </Badge>
          </div>

          <div className="space-y-1 text-foreground/90">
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

          <div className="mt-2 text-muted-foreground">
            <span className="font-semibold">Missing:</span>{" "}
            {missingFields.length ? missingFields.join(", ") : "none"}
          </div>

          <div className="mt-1 text-muted-foreground">
            {nextQuestion ? `Next: ${nextQuestion}` : "Say 'generate' when satisfied."}
          </div>

          <div className="mt-1 text-muted-foreground">Approval: {userApproved ? "approved" : "pending"}</div>

          {requiresUserApproval && readyToGenerate && !userApproved ? (
            <div className="mt-3">
              <Button
              type="button"
              onClick={onApproveAndGenerate}
              size="sm"
              className="bg-emerald-600 text-white hover:bg-emerald-700"
            >
              Approve & Generate
              </Button>
            </div>
          ) : null}
        </div>

        <div className="min-h-0 flex-1 overflow-auto">
          {chat.map((m) => (
            <ChatMessage key={m.id} message={m} />
          ))}
        </div>

        <form onSubmit={submit} className="flex gap-2">
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Describe design details or say generate..."
            className="h-10"
          />
          <Button type="submit">Send</Button>
        </form>
      </CardContent>
    </Card>
  );
}
