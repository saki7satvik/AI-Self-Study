import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

// Note: StrictMode is disabled because it causes double-invocation of effects
// which creates duplicate WebSocket connections. This is a known issue with
// real-time connections in React 18+ StrictMode during development.
createRoot(document.getElementById('root')!).render(
  <App />
)
