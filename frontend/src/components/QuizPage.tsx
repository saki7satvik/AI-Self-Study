import { useEffect, useRef, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useQuiz } from "../context/QuizContext";
import QuestionCard from "./QuestionCard";

export default function QuizPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const navTopic = (location.state as any)?.topic as string | undefined;

  const {
    topic: contextTopic,
    questions,
    loading,
    error,
    answers,
    setAnswerAt,
    fetchQuestions,
    cancelFetch,
  } = useQuiz();

  const topic = navTopic ?? contextTopic ?? "General Knowledge";

  // keep WS returned from fetchQuestions so we can close on cleanup
  const wsRef = useRef<WebSocket | null>(null);
  const [showDebug, setShowDebug] = useState(false);

  useEffect(() => {
    if (!topic) {
      console.warn("QuizPage: no topic provided, aborting fetch");
      return;
    }

    let mounted = true;
    let currentWs: WebSocket | null = null;
    console.debug("QuizPage: starting fetchQuestions for topic:", topic);

    // Start streaming via context (fetchQuestions returns the WebSocket)
    fetchQuestions(topic)
      .then((ws) => {
        console.debug("QuizPage: fetchQuestions resolved, ws:", ws);
        if (!mounted) {
          console.debug("QuizPage: component unmounted before WS resolved, closing connection");
          if (ws) {
            try {
              ws.close();
            } catch (e) {
              console.warn("Failed to close WS on unmount:", e);
            }
          }
          return;
        }
        if (ws) {
          currentWs = ws;
          wsRef.current = ws;
          console.info("QuizPage: WebSocket stored in ref, ready to receive data");
          try {
            ws.addEventListener?.("open", () => console.info("QuizPage: WebSocket open"));
            ws.addEventListener?.("close", (ev: any) => {
              console.info("QuizPage: WebSocket closed", ev);
              // Only log warning if it's not a normal close
              if (ev.code !== 1000 && loading) {
                console.warn("WebSocket closed unexpectedly during quiz generation");
              }
            });
            ws.addEventListener?.("error", (ev: any) => console.error("QuizPage: WebSocket error", ev));
          } catch (e) {
            console.warn("Failed to attach WS event listeners:", e);
          }
        }
      })
      .catch((err) => {
        console.error("QuizPage: Failed to start streaming:", err);
      });

    // Return cleanup function - this will be called on unmount or before re-running effect
    return () => {
      mounted = false;
      console.debug("QuizPage: cleanup running for topic:", topic);
      
      // Close the WebSocket from this effect's scope
      if (currentWs) {
        try {
          console.debug("QuizPage: closing WebSocket on cleanup");
          currentWs.close();
        } catch (e) {
          console.warn("Failed to close WS on cleanup:", e);
        }
      }
      
      // Also clear the ref if it matches our WS
      if (wsRef.current === currentWs) {
        wsRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    console.debug("QuizPage: questions changed (count):", questions.length);
    if (questions.length) {
      console.debug("first:", questions[0]);
      console.debug("last:", questions[questions.length - 1]);
    }
  }, [questions]);

  const handleFinish = () => {
    navigate("/review");
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center p-6">
      <h1 className="text-3xl font-bold mb-6 text-gray-800">Quiz on: {topic}</h1>

      <div className="mb-4">
        <label className="text-sm text-gray-600 mr-2">
          <input type="checkbox" checked={showDebug} onChange={() => setShowDebug((v) => !v)} /> show debug
        </label>
      </div>

      {loading && (
        <div className="text-gray-600 mb-4">
          Generating quiz — questions will appear as they arrive...
          <div className="mt-2">
            <button
              onClick={() => {
                // tell context to cancel and also close any local ws
                try {
                  cancelFetch();
                } catch {}
                if (wsRef.current) {
                  try {
                    wsRef.current.close();
                  } catch {}
                  wsRef.current = null;
                }
              }}
              className="ml-2 px-3 py-1 text-sm bg-red-500 text-white rounded"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="text-red-500 mb-4">⚠️ Error generating quiz: {error}</div>
      )}

      <div className="w-full max-w-2xl space-y-4">
        {questions.length === 0 && !loading && <p>No questions. Try generating a quiz from the dashboard.</p>}

        {questions.map((q, idx) => (
          <QuestionCard
            key={q.id ?? idx}
            question={q as any}
            answer={answers[idx] ?? ""}
            onAnswerChange={(val: string) => setAnswerAt(idx, val)}
          />
        ))}
      </div>
      {showDebug && (
        <pre className="mt-6 w-full max-w-2xl p-4 bg-white border rounded text-xs overflow-auto">
          {JSON.stringify(questions, null, 2)}
        </pre>
      )}

      {!loading && questions.length > 0 && (
        <button onClick={handleFinish} className="mt-8 px-4 py-2 bg-blue-600 text-white rounded">
          Start Quiz
        </button>
      )}
    </div>
  );
}
