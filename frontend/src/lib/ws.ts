let socket: WebSocket | null = null;

export function getWebSocket(url: string): WebSocket {
  if (!socket || socket.readyState === WebSocket.CLOSED) {
    socket = new WebSocket(url);
  }
  return socket;
}

export function closeWebSocket(): void {
  if (socket) {
    socket.close();
    socket = null;
  }
}
