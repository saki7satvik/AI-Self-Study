import { createContext, useContext, useRef, useState, useEffect } from "react";
import type { ReactNode } from 'react';
import { type QuizContextType, type Question, type DeltaMessage } from "../types/types";
import { generateQuizStream } from "../api/quizApi";

const QuizContext = createContext<QuizContextType | undefined>(undefined);

export const QuizProvider = ({ children }: { children: ReactNode }) => {
    const [topic, setTopic] = useState<string>("");
    const [questions, setQuestions] = useState<Question[]>([]);
    // load persisted answers from localStorage if present
    const [answers, setAnswers] = useState<(string | null)[]>(() => {
        try {
            const raw = localStorage.getItem("quiz_answers");
            if (raw) return JSON.parse(raw) as (string | null)[];
        } catch {}
        return [];
    });
    const [loading, setLoading] = useState<boolean>(false);
    const [error, setError] = useState<string | null>(null);
    // whether explanations (and correct answers) should be revealed in the UI
    const [revealExplanations, setRevealExplanations] = useState<boolean>(false);

    const wsRef = useRef<WebSocket | null>(null);

    const cancelFetch = () => {
        if (wsRef.current) {
            try {
                console.debug("QuizContext: closing existing WebSocket connection...");
                wsRef.current.close();
            } catch {}
            wsRef.current = null;
        }
        setLoading(false);
    };

    // keep answers array length in sync with questions and persist to localStorage
    useEffect(() => {
        setAnswers((prev) => {
            const next = [...prev];
            if (questions.length > next.length) {
                next.push(...Array(questions.length - next.length).fill(null));
            } else if (questions.length < next.length) {
                next.splice(questions.length);
            }
            try { localStorage.setItem("quiz_answers", JSON.stringify(next)); } catch {}
            return next;
        });
    }, [questions]);

    // persist answers when they change
    useEffect(() => {
        try { localStorage.setItem("quiz_answers", JSON.stringify(answers)); } catch {}
    }, [answers]);

    const setAnswerAt = (index: number, value: string | null) => {
        setAnswers((prev) => {
            const next = [...prev];
            // expand if necessary
            if (index >= next.length) next.length = index + 1;
            next[index] = value;
            try { localStorage.setItem("quiz_answers", JSON.stringify(next)); } catch {}
            return next;
        });
    };

    const fetchQuestions = async (newTopic: string): Promise<WebSocket | void> => {
        // close any existing stream before starting a new one
        if (wsRef.current) {
            try { 
                console.debug("QuizContext: closing previous WebSocket before starting new fetch");
                wsRef.current.close(); 
            } catch {}
            wsRef.current = null;
        }

        // Reset UI state
        setTopic(newTopic);
        setQuestions([]);
        setAnswers([]);
        setLoading(true);
        setError(null);
        setRevealExplanations(false);

        try {
            const ws = await generateQuizStream(
                newTopic,
                (delta: DeltaMessage) => {
                    console.debug("QuizContext: incoming delta:", delta);
                    
                    try {
                        // Handle structured result (final complete response from backend)
                        if (delta.type === "result") {
                            const result = delta.result;
                            
                            // Validate result structure
                            if (!result || !Array.isArray(result.mcqs)) {
                                console.error("Invalid result structure:", result);
                                setError("Invalid quiz data received from server");
                                setLoading(false);
                                return;
                            }
                            
                            if (result.mcqs.length === 0) {
                                console.warn("Empty MCQs array received");
                                setError("No questions were generated. Please try again.");
                                setLoading(false);
                                return;
                            }
                            
                            console.info(`Received ${result.mcqs.length} structured MCQs from backend`);
                            
                            // Transform backend MCQs to frontend Questions
                            const transformedQuestions: Question[] = result.mcqs.map((mcq: any) => ({
                                ...mcq,
                                isComplete: true,
                                clientSelectedAnswer: null,
                                // Hide explanation until user reveals answers
                                explanation: revealExplanations ? mcq.explanation : undefined
                            }));
                            
                            setQuestions(transformedQuestions);
                            setLoading(false);
                            return;
                        }
                        
                        // Handle streaming deltas (progress indication only - no parsing needed)
                        if (delta.type === "delta") {
                            // Just for progress feedback - could update a progress bar here
                            // No parsing needed! Backend handles all structure.
                            console.debug("Progress delta received (text streaming in background)");
                            return;
                        }
                        
                        // Handle errors from backend
                        if (delta.type === "error") {
                            const errorMessage = delta.error || delta.message || "Unknown error occurred";
                            console.error("Backend error:", errorMessage);
                            setError(errorMessage);
                            setLoading(false);
                            return;
                        }
                        
                        // Handle job started confirmation
                        if (delta.type === "job_started") {
                            console.info("Quiz generation job started:", delta.job_id);
                            return;
                        }
                        
                        // Handle completion signal
                        if (delta.type === "complete") {
                            console.info("Quiz generation complete");
                            setLoading(false);
                            return;
                        }
                        
                        // Unknown message type
                        console.warn("Unknown delta type:", delta);
                        
                    } catch (e) {
                        console.error("Error processing delta:", e);
                        setError("Failed to process quiz data");
                        setLoading(false);
                    }
                },
                (err) => {
                    console.error("WebSocket stream error:", err);
                    setError(String(err ?? "Connection error"));
                    setLoading(false);
                }
            );

            wsRef.current = ws;
            console.info("QuizContext: WebSocket connection established");
            
            // Attach lifecycle event listeners for debugging
            try {
                ws.addEventListener?.("open", () => console.info("QuizContext: WebSocket open"));
                ws.addEventListener?.("close", (ev: any) => console.info("QuizContext: WebSocket closed", ev));
                ws.addEventListener?.("error", (ev: any) => console.error("QuizContext: WebSocket error", ev));
            } catch {}
            
            return ws;
            
        } catch (err) {
            console.error("Failed to start quiz stream:", err);
            setQuestions([]);
            setAnswers([]);
            setError(String((err as any)?.message ?? String(err ?? "Failed to start stream")));
            setLoading(false);
            throw err;
        }
    };

    const revealAnswers = (reveal = true) => setRevealExplanations(reveal);

    return (
        <QuizContext.Provider value={{
            topic,
            questions,
            answers,
            loading,
            error,
            setTopic,
            setQuestions,
            setAnswers,
            setAnswerAt,
            revealAnswers,
            fetchQuestions,
            cancelFetch
        }}>
            {children}
        </QuizContext.Provider>
    );
};

export const useQuiz = (): QuizContextType => {
    const context = useContext(QuizContext);
    if (!context) throw new Error("useQuiz must be used inside QuizProvider");
    return context;
};