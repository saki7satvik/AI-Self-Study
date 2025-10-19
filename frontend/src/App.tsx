import { BrowserRouter as Router, Routes, Route } from "react-router-dom";
import Dashboard from "./components/Dashboard";
import QuizPage from "./components/QuizPage";
import ReviewPage from "./components/ReviewPage";
import { QuizProvider } from "./context/QuizContext";

function App() {
    return (
        <QuizProvider>
            <Router>
                <Routes>
                    <Route path="/" element={<Dashboard />} />
                    <Route path="/quiz" element={<QuizPage />} />
                    <Route path="/review" element={<ReviewPage />} />
                </Routes>
            </Router>
        </QuizProvider>
    );
}

export default App;
