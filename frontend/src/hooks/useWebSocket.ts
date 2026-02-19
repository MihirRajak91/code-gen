import { useEffect, useRef } from "react";

import { getWebSocket } from "../lib/ws";
import type { WsEvent } from "../types";

interface UseWebSocketProps {
  sessionId: string;
  onEvent: (event: WsEvent) => void;
}

export function useWebSocket({ sessionId, onEvent }: UseWebSocketProps) {
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const base = import.meta.env.VITE_WS_URL || "ws://localhost:8000/ws/chat";
    const ws = getWebSocket(`${base}?session_id=${encodeURIComponent(sessionId)}`);
    wsRef.current = ws;

    ws.onmessage = (raw) => {
      try {
        const parsed = JSON.parse(raw.data) as WsEvent;
        onEvent(parsed);
      } catch {
        onEvent({ type: "error", agent: null, data: "Invalid WS payload" });
      }
    };

    return () => {
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.close();
      }
    };
  }, [sessionId, onEvent]);

  const sendMessage = (content: string) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ type: "user_message", content }));
  };

  return { sendMessage };
}
