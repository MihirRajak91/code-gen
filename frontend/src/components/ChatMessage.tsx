import type { ChatMessage as ChatMessageType } from "../types";
import { Badge } from "./ui/badge";
import { Card, CardContent } from "./ui/card";
import { cn } from "../lib/utils";

interface Props {
  message: ChatMessageType;
}

export function ChatMessage({ message }: Props) {
  const isUser = message.role === "user";
  return (
    <Card className={cn("mb-2", isUser ? "border-primary/30 bg-primary/5" : "bg-muted/40")}>
      <CardContent className="p-3">
        <Badge variant={isUser ? "default" : "secondary"} className="mb-2 text-[10px] uppercase tracking-wide">
          {message.role}
        </Badge>
        <div className="text-sm">{message.content}</div>
      </CardContent>
    </Card>
  );
}
