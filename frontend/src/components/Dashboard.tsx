import { useState } from "react";
import { Upload, Send } from "lucide-react";
import { useNavigate } from "react-router-dom";
// import { useQuiz } from "../context/QuizContext";

export default function Dashboard() {
  const [inputTopic, setInputTopic] = useState("");

  const navigate = useNavigate();
  // const { fetchQuestions } = useQuiz();
  const [loading] = useState(false);

  const handleGenerate = async () => {
    const topic = inputTopic.trim();
    if (!topic) return;

    // Navigate immediately and hand off the topic to the Quiz page
    navigate('/quiz', { state: { topic } });

    // Optionally reset input or set local loading/UX state
    setInputTopic('');
  };

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100 px-4">
      <div className="max-w-2xl w-full text-center space-y-8">
        {/* Header */}
        <div>
          <h1 className="text-5xl font-extrabold text-gray-900 mb-2 tracking-tight">
            AI Questionnaire
          </h1>
          <p className="text-gray-600 text-lg">
            Ask anything — your personalized quiz starts here
          </p>
        </div>

        {/* Chat Container */}
        <div className="bg-white/70 backdrop-blur-lg shadow-lg rounded-3xl p-10 flex flex-col items-center justify-center space-y-6 border border-gray-200">
          <div className="relative w-full">
            <div className="flex items-center bg-gray-50 border-2 border-gray-200 rounded-full focus-within:border-blue-500 focus-within:bg-white transition-all duration-300 p-2">
              {/* Upload Button */}
              <button className="p-3 text-gray-500 hover:text-blue-600 transition-all rounded-full hover:bg-gray-100">
                <Upload size={22} />
              </button>

              {/* Input */}
              <input
                type="text"
                placeholder="What would you like to learn about today?"
                value={inputTopic}
                onChange={(e) => setInputTopic(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleGenerate()}
                className="flex-1 bg-transparent text-lg px-3 py-3 focus:outline-none placeholder-gray-500"
              />

              {/* Send Button */}
              <button
                onClick={handleGenerate}
                disabled={!inputTopic.trim() || loading}
                className="p-3 text-white bg-blue-600 hover:bg-blue-700 rounded-full transition-all disabled:bg-gray-300 disabled:cursor-not-allowed"
              >
                <Send size={22} />
              </button>
            </div>
          </div>

          <p className="text-sm text-gray-500">
            Try topics like <span className="font-semibold text-gray-700">"Machine Learning"</span>, <span className="font-semibold text-gray-700">"Cybersecurity"</span>, or <span className="font-semibold text-gray-700">"World History"</span>
          </p>
        </div>

        {/* Minimal Features Section */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-center">
          <div className="bg-white/70 rounded-xl p-4 shadow-sm border border-gray-200">
            <div className="text-blue-600 text-2xl mb-2">🎯</div>
            <h3 className="font-semibold text-gray-800">Targeted</h3>
            <p className="text-xs text-gray-600">Custom questions for your topic</p>
          </div>
          <div className="bg-white/70 rounded-xl p-4 shadow-sm border border-gray-200">
            <div className="text-blue-600 text-2xl mb-2">⚡</div>
            <h3 className="font-semibold text-gray-800">Fast</h3>
            <p className="text-xs text-gray-600">Generated in seconds</p>
          </div>
          <div className="bg-white/70 rounded-xl p-4 shadow-sm border border-gray-200">
            <div className="text-blue-600 text-2xl mb-2">🧠</div>
            <h3 className="font-semibold text-gray-800">Smart</h3>
            <p className="text-xs text-gray-600">AI-powered questions</p>
          </div>
        </div>
      </div>
    </div>
  );
}
