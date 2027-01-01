import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { Spinner } from './ui'

export default function RequireAuth({ adminOnly = false }) {
  const { user, loading } = useAuth()
  if (loading) return <Spinner label="Checking your session" />
  if (!user) return <Navigate to="/login" replace />
  if (adminOnly && user.role !== 'administrator') return <Navigate to="/" replace />
  return <Outlet />
}
