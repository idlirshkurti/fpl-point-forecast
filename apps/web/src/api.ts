export type ChatRequest = {
  thread_id: string;
  message: string;
};

const apiBaseUrl = (import.meta.env.VITE_AGENT_API_BASE_URL ?? "").replace(/\\/$/, "");

/**
 * Calls the streaming endpoint defined in README.md. The backend returns a
 * text/plain response body whose chunks are appended directly to the message.
 */
export async function streamChat(
  payload: ChatRequest,
  onChunk: (chunk: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${apiBaseUrl}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/plain" },
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Agent API returned HTTP ${response.status}`);
  }
  if (!response.body) throw new Error("The agent API did not return a response stream.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      onChunk(decoder.decode(value, { stream: true }));
    }
    const tail = decoder.decode();
    if (tail) onChunk(tail);
  } finally {
    reader.releaseLock();
  }
}
