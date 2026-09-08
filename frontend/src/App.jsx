import { Navigate, Route, Routes } from 'react-router-dom'
import LearnerDetailPage from './pages/LearnerDetailPage'
import LearnerSuccessPage from './pages/LearnerSuccessPage'
import LoginPage from './pages/LoginPage'
import RequireAuth from './auth/RequireAuth'
import AppLayout from './components/layout/AppLayout'

export default function App() {
  return (
    <Routes>
      <Route path="/connexion" element={<LoginPage />} />
      <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
        <Route path="/learner-success" element={<LearnerSuccessPage />} />
        <Route path="/learner-success/learners/:learnerId" element={<LearnerDetailPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/learner-success" replace />} />
    </Routes>
  )
}
