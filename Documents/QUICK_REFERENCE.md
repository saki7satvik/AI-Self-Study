# 🚀 Quick Reference Guide

## 📖 Documentation Navigator

**New to the project?** Start here:

1. **[README.md](./README.md)** - Setup & quick start (5 min read)
2. **[PROJECT_OVERVIEW.md](./PROJECT_OVERVIEW.md)** - Complete overview (15 min read)
3. **[ARCHITECTURE_DIAGRAMS.md](./ARCHITECTURE_DIAGRAMS.md)** - Visual architecture (20 min read)

**Want to understand specific aspects?**

- Backend streaming → [STRUCTURED_STREAMING_ANALYSIS.md](./STRUCTURED_STREAMING_ANALYSIS.md)
- Frontend architecture → [FRONTEND_STREAMING_ANALYSIS.md](./FRONTEND_STREAMING_ANALYSIS.md)
- Refactoring story → [REFACTORING_SUMMARY.md](./REFACTORING_SUMMARY.md)

---

## ⚡ Quick Commands

### **Start Development**
```bash
# Terminal 1 - Backend
cd backend
python -m uvicorn main:app --reload

# Terminal 2 - Frontend
cd frontend
npm run dev
```

### **Test WebSocket**
```bash
# Backend test
cd backend
python -c "
from quiz_generator import stream_generate_mcqs
for chunk in stream_generate_mcqs('Python', None):
    print(chunk['type'])
"
```

### **Check Types**
```bash
# Frontend type check
cd frontend
npm run type-check

# Backend model validation
cd backend
python -c "from models import MCQInDB; print(MCQInDB.model_json_schema())"
```

---

## 🔍 Quick Troubleshooting

| Problem | Solution |
|---------|----------|
| Backend won't start | Check `.env` has `OPENAI_API_KEY` |
| Frontend won't connect | Ensure backend running on port 8000 |
| No questions appearing | Check browser console for errors |
| Type errors in frontend | Run `npm install` to update deps |
| WebSocket closes early | Check backend logs for errors |

---

## 📊 Architecture At a Glance

```
User Input → React → Context → quizApi → WebSocket → FastAPI
    ↓                                                      ↓
  Quiz UI ← State ← Questions ← JSON ← Structured ← OpenAI
```

**Key Files**:
- Frontend entry: `frontend/src/context/QuizContext.tsx`
- Backend entry: `backend/main.py` (WebSocket endpoint)
- AI integration: `backend/quiz_generator.py`
- Data models: `backend/models.py`

---

## 🎯 Key Concepts

### **Message Types (WebSocket)**
```typescript
"job_started"  // Connection established
"delta"        // Progress update (text chunk)
"result"       // Final questions (structured data)
"complete"     // Generation finished
"error"        // Something went wrong
```

### **Data Models**
```python
MCQCreate      # AI output (content only)
MCQInDB        # Stored data (content + metadata)
MCQResponseList # List of MCQInDB objects
```

### **State Flow**
```
loading: true → Questions: [] → Delta messages → 
Result received → Questions: [10 MCQs] → loading: false
```

---

## 🐛 Debug Checklist

**Frontend not receiving questions?**

1. ✓ Check `setLoading(true)` is called
2. ✓ Check WebSocket connection opens (DevTools → Network → WS)
3. ✓ Check `onDelta` callback fires
4. ✓ Check `delta.type === "result"` condition
5. ✓ Check `delta.result.mcqs` is an array
6. ✓ Check `setQuestions()` is called
7. ✓ Check React re-renders with new state

**Backend not sending result?**

1. ✓ Check OpenAI API key is valid
2. ✓ Check `stream_generate_mcqs()` completes
3. ✓ Check Pydantic validation passes
4. ✓ Check `model_dump(mode='json')` is used
5. ✓ Check WebSocket `send_json()` succeeds
6. ✓ Check logs show "Successfully sent result"

---

## 📝 Code Snippets

### **Add New Message Type**

**Backend** (`quiz_generator.py`):
```python
yield {
    "type": "progress",
    "percent": 50,
    "message": "Halfway there!"
}
```

**Frontend** (`types.ts`):
```typescript
export type DeltaMessage = 
  | { type: "progress"; percent: number; message: string }
  | ... // existing types
```

**Frontend** (`QuizContext.tsx`):
```typescript
if (delta.type === "progress") {
    setProgress(delta.percent);
    console.log(delta.message);
}
```

### **Add New Field to MCQ**

**Backend** (`models.py`):
```python
class MCQBase(BaseModel):
    question: str
    options: List[str]
    answer: str
    explanation: str
    difficulty: str = "medium"  # New field!
```

**Frontend** (`types.ts`):
```typescript
export interface Question {
    id: string;
    question: string;
    options: string[];
    answer?: string;
    explanation?: string;
    difficulty?: string;  // New field!
    // ... other fields
}
```

---

## 🔗 External Resources

### **APIs Used**
- [OpenAI API Docs](https://platform.openai.com/docs)
- [FastAPI WebSocket Guide](https://fastapi.tiangolo.com/advanced/websockets/)
- [Pydantic Validation](https://docs.pydantic.dev/latest/concepts/validation/)

### **Framework Docs**
- [React Context API](https://react.dev/reference/react/useContext)
- [TypeScript Handbook](https://www.typescriptlang.org/docs/)
- [Tailwind CSS](https://tailwindcss.com/docs)

---

## 📬 Getting Help

1. **Check docs first** (this guide + main docs)
2. **Search backend logs** for error messages
3. **Check browser console** for frontend errors
4. **Verify WebSocket messages** in DevTools Network tab
5. **Review recent commits** for breaking changes

---

## 🎓 Learning Path

**Beginner** (Just want to run it):
1. Read [README.md](./README.md)
2. Follow setup instructions
3. Generate a quiz
4. Done! 🎉

**Intermediate** (Want to modify features):
1. Read [PROJECT_OVERVIEW.md](./PROJECT_OVERVIEW.md)
2. Study [ARCHITECTURE_DIAGRAMS.md](./ARCHITECTURE_DIAGRAMS.md)
3. Pick frontend or backend to focus on
4. Read corresponding analysis doc
5. Make changes!

**Advanced** (Want to understand everything):
1. Read all documentation
2. Study sequence diagrams
3. Trace data flow end-to-end
4. Understand design decisions
5. Contribute improvements!

---

## 🎯 Common Tasks

### **Change Number of Questions**
```python
# backend/quiz_generator.py
instructions=(
    f"Generate 20 MCQs..."  # Change from 10 to 20
)
```

### **Change OpenAI Model**
```python
# backend/quiz_generator.py
model="gpt-4o",  # Change from gpt-4o-mini
```

### **Add Progress Bar**
```typescript
// frontend/src/context/QuizContext.tsx
const [progress, setProgress] = useState(0);

if (delta.type === "delta") {
    setProgress(prev => Math.min(prev + 5, 90));
}
```

### **Change Timeout**
```python
# backend/main.py
TIMEOUT_SECONDS = 180  # Change from 120
```

---

## ✅ Pre-Deployment Checklist

- [ ] Environment variables set correctly
- [ ] API keys are secure (not in code)
- [ ] Error logging configured
- [ ] CORS settings appropriate
- [ ] Rate limiting enabled
- [ ] Database connected (if using)
- [ ] Tests pass
- [ ] Documentation updated
- [ ] Performance tested
- [ ] Security reviewed

---

## 📊 Metrics to Monitor

**Production Metrics**:
- Response time (target: <15s)
- Error rate (target: <5%)
- WebSocket connection success (target: >95%)
- OpenAI API latency
- Memory usage per session
- Concurrent user count

**Business Metrics**:
- Quizzes generated per day
- Average questions per quiz
- User retention
- Popular topics
- Quiz completion rate

---

**Quick Reference Version 1.0**  
*Last Updated: October 18, 2025*
