import axios from "axios";
import { type Question, type QuizApiResponse, type DeltaMessage } from "../types/types";

/**
 * Generates a quiz for the given topic by calling the backend.
 * Returns an array of Question objects.
 */
export const generateQuiz = async (topic: string): Promise<Question[]> => {
    try {
        const res = await axios.post<QuizApiResponse>(
            "http://127.0.0.1:8000/api/generate-quiz",
            { topic }
        );

        if (res.data && Array.isArray(res.data.mcqs)) {
            return res.data.mcqs;
        } else {
            console.error("Invalid quiz response:", res.data);
            return [];
        }
    } catch (error) {
        console.error("Error generating quiz:", error);
        return [];
    }
};

/**
 * Stream MCQs over WebSocket with automatic reconnection support.
 * 
 * @param topic - The quiz topic
 * @param onDelta - Callback for each message (delta, result, error)
 * @param onError - Callback for connection errors
 * @param maxRetries - Maximum retry attempts (default: 3)
 * @param initialRetryDelay - Initial retry delay in ms (default: 1000)
 * @returns Promise that resolves to WebSocket instance
 */
export function generateQuizStream(
  topic: string,
  onDelta: (delta: DeltaMessage) => void,
  onError: (err: Error) => void,
  maxRetries: number = 3,
  initialRetryDelay: number = 1000
): Promise<WebSocket> {
  const wsUrl = "ws://localhost:8000/ws/generate-quiz";
  let retryCount = 0;

  const attemptConnection = (retryDelay: number): Promise<WebSocket> => {
    return new Promise((resolve, reject) => {
      let settled = false;
      const ws = new WebSocket(wsUrl);

      const connTimeout = window.setTimeout(() => {
        if (!settled) {
          settled = true;
          try { ws.close(); } catch {}
          const err = new Error("WebSocket connection timed out");
          
          // Retry logic
          if (retryCount < maxRetries) {
            retryCount++;
            const nextDelay = retryDelay * 2; // Exponential backoff
            console.warn(`WebSocket timeout, retrying (${retryCount}/${maxRetries}) in ${nextDelay}ms...`);
            setTimeout(() => {
              attemptConnection(nextDelay).then(resolve).catch(reject);
            }, nextDelay);
          } else {
            onError(err);
            reject(err);
          }
        }
      }, 8000);

      const cleanupHandlers = () => {
        ws.onopen = null;
        ws.onmessage = null;
        ws.onclose = null;
        ws.onerror = null;
      };

      ws.onopen = () => {
        if (settled) return;
        window.clearTimeout(connTimeout);
        console.info("WebSocket: connection open to", wsUrl);
        retryCount = 0; // Reset retry count on successful connection
        try {
          const payload = JSON.stringify({ topic });
          console.info("WebSocket: sending topic payload", payload);
          ws.send(payload);
          console.info("WebSocket: topic payload sent");
        } catch (e) {
          if (!settled) {
            settled = true;
            cleanupHandlers();
            onError(e instanceof Error ? e : new Error(String(e)));
            reject(e);
          }
        }
        // do not resolve here; wait for server ack (job_started) or first data
      };

      ws.onmessage = (event) => {
        let data: any;
        try {
          data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
        } catch (err) {
          console.warn("⚠️ Failed to parse WS message, ignoring:", event.data, err);
          return;
        }

        console.debug("WS raw message:", data);

        if (!data || typeof data !== "object") {
          console.warn("⚠️ Unexpected WS payload, ignoring:", data);
          return;
        }

        // Normalize and forward delta messages from server
        if (data.type === "delta") {
          const normalized: DeltaMessage = { 
            type: "delta", 
            delta: data.delta ?? data.text ?? "",
            job_id: data.job_id 
          };
          if (!settled) {
            settled = true;
            console.info("WebSocket: server acknowledged (delta received), resolving stream promise");
            resolve(ws);
          }
          onDelta(normalized);
          return;
        }

        if (data.type === "result") {
          if (!settled) {
            settled = true;
            console.info("WebSocket: server acknowledged (result received), resolving stream promise");
            resolve(ws);
          }
          onDelta({ type: "result", result: data.result ?? data });
          return;
        }

        if (data.type === "error") {
          if (!settled) {
            settled = true;
            console.info("WebSocket: server acknowledged (error received), resolving stream promise");
            resolve(ws);
          }
          const errorMessage = data.error ?? data.message ?? String(data);
          onDelta({ type: "error", error: errorMessage });
          return;
        }

        // job_started or other server messages
        if (!settled && data.type === "job_started") {
          settled = true;
          console.info("WebSocket: server acknowledged (job_started), resolving stream promise");
          resolve(ws);
          onDelta({ type: "job_started", job_id: data.job_id });
          return;
        }

        // Unknown message type - log warning
        console.warn("Unknown WebSocket message type:", data.type);
      };

      ws.onerror = (ev) => {
        console.error("WebSocket: error event", ev);
        if (!settled) {
          settled = true;
          window.clearTimeout(connTimeout);
          
          // Retry logic
          if (retryCount < maxRetries) {
            retryCount++;
            const nextDelay = retryDelay * 2;
            console.warn(`WebSocket error, retrying (${retryCount}/${maxRetries}) in ${nextDelay}ms...`);
            cleanupHandlers();
            setTimeout(() => {
              attemptConnection(nextDelay).then(resolve).catch(reject);
            }, nextDelay);
          } else {
            const err = new Error("WebSocket stream error");
            onError(err);
            cleanupHandlers();
            reject(err);
          }
        } else {
          onError(new Error("WebSocket error"));
        }
      };

      ws.onclose = (ev) => {
        console.info("WebSocket: connection closed", ev);
        window.clearTimeout(connTimeout);
        if (!settled) {
          settled = true;
          
          // Only retry if close was unexpected (not a normal close code)
          if (ev.code !== 1000 && ev.code !== 1001 && retryCount < maxRetries) {
            retryCount++;
            const nextDelay = retryDelay * 2;
            console.warn(`WebSocket closed unexpectedly, retrying (${retryCount}/${maxRetries}) in ${nextDelay}ms...`);
            cleanupHandlers();
            setTimeout(() => {
              attemptConnection(nextDelay).then(resolve).catch(reject);
            }, nextDelay);
          } else {
            const err = new Error("WebSocket closed before opening");
            onError(err);
            cleanupHandlers();
            reject(err);
          }
        } else {
          cleanupHandlers();
        }
      };
    });
  };

  return attemptConnection(initialRetryDelay);
}
