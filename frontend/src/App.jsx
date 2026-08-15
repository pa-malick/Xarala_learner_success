import { Navigate, Route, Routes } from 'react-router-dom'
import LearnerDetailPage from './pages/LearnerDetailPage'
import LearnerSuccessPage from './pages/LearnerSuccessPage'

export default function App() {
  return (
    <Routes>
      <Route path="/learner-success" element={<LearnerSuccessPage />} />
      <Route path="/learner-success/learners/:learnerId" element={<LearnerDetailPage />} />
      <Route path="*" element={<Navigate to="/learner-success" replace />} />
    </Routes>
  )
}
