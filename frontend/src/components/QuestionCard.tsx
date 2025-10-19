// ...existing code...
import { type Question } from "../types/types";

interface Props {
  question: Partial<Question> | any;
  answer: string;
  onAnswerChange: (value: string) => void;
}

export default function QuestionCard({ question, answer, onAnswerChange }: Props) {
  const qText = question?.question ?? "";
  const options = Array.isArray(question?.options) ? question.options : [];

  return (
    <div className="border border-gray-200 p-5 rounded-xl mb-4 bg-white shadow-sm transition-all hover:shadow-md animate-fadeIn">
      <h3 className="font-semibold text-gray-800 text-lg mb-3 min-h-[2rem]">
        {qText || <span className="text-gray-400">Generating…</span>}
      </h3>

      <div>
        {options.length === 0 && <div className="text-sm text-gray-400">Options loading…</div>}
        {options.map((opt: any, idx: number) => (
          <label key={idx} className="block py-1 px-2 rounded hover:bg-gray-100 cursor-pointer">
            <input
              type="radio"
              name={String(question?.id ?? idx)}
              value={opt}
              checked={answer === opt}
              onChange={() => onAnswerChange(opt)}
              className="mr-2 accent-blue-600"
            />
            {opt || <span className="text-gray-400">…</span>}
          </label>
        ))}
      </div>

      {question?.explanation && <div className="mt-2 text-xs text-gray-500">{question.explanation}</div>}
    </div>
  );
}
