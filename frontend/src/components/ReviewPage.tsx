import { useQuiz } from "../context/QuizContext";

export default function ReviewPage() {
    const { questions, answers } = useQuiz();

    return (
        <div className="p-4">
            <h2 className="text-xl font-bold mb-4">Review</h2>
            {questions.map((q, idx) => (
                <div key={idx} className="border p-4 rounded mb-4">
                    <h3 className="font-bold">{q.question}</h3>
                    <p>Your answer: {answers[idx] || "Not answered"}</p>
                    <p>Correct answer: {q.answer}</p>
                    <p>Explanation: {q.explanation}</p>
                </div>
            ))}
        </div>
    );
}
