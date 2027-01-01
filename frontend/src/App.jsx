import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import RequireAuth from './components/RequireAuth'
import ComingSoon from './pages/ComingSoon'
import Dashboard from './pages/Dashboard'
import Login from './pages/Login'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth />}>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="queue" element={<ComingSoon title="Priority queue" stage="H2" />} />
          <Route path="alerts" element={<ComingSoon title="Alerts" stage="H2" />} />
          <Route path="equipment" element={<ComingSoon title="Equipment" stage="H2" />} />
          <Route path="schedules" element={<ComingSoon title="Maintenance" stage="H3" />} />
          <Route element={<RequireAuth adminOnly />}>
            <Route path="admin/users" element={<ComingSoon title="Users" stage="H3" />} />
            <Route path="admin/audit" element={<ComingSoon title="Audit log" stage="H3" />} />
            <Route path="admin/import" element={<ComingSoon title="Data import" stage="H3" />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
