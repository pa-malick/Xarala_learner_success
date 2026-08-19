import { Navigate, Route, Routes } from 'react-router-dom'
import LearnerDetailPage from './pages/LearnerDetailPage'
import LearnerSuccessPage from './pages/LearnerSuccessPage'
import LoginPage from './pages/LoginPage'
import RequireAuth from './auth/RequireAuth'

export default function App() {
  return (
    <Routes>
      <Route path="/connexion" element={<LoginPage />} />
      <Route path="/learner-success" element={<RequireAuth><LearnerSuccessPage /></RequireAuth>} />
      <Route path="/learner-success/learners/:learnerId" element={<RequireAuth><LearnerDetailPage /></RequireAuth>} />
      <Route path="*" element={<Navigate to="/learner-success" replace />} />
    </Routes>
  )
}
