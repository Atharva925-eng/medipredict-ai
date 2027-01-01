import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import RequireAuth from '../components/RequireAuth'
import { AuthContext } from '../context/AuthContext'

function renderAt(path, auth) {
  return render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/login" element={<p>login page</p>} />
          <Route path="/" element={<p>home page</p>} />
          <Route element={<RequireAuth />}>
            <Route path="/private" element={<p>private page</p>} />
          </Route>
          <Route element={<RequireAuth adminOnly />}>
            <Route path="/admin" element={<p>admin page</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('route protection', () => {
  it('sends visitors who are not logged in to the login page', () => {
    renderAt('/private', { user: null, loading: false })
    expect(screen.getByText('login page')).toBeInTheDocument()
  })

  it('lets a logged-in technician see normal pages but not admin pages', () => {
    const auth = { user: { role: 'technician' }, loading: false }
    renderAt('/private', auth)
    expect(screen.getByText('private page')).toBeInTheDocument()
  })

  it('sends a technician away from admin pages', () => {
    renderAt('/admin', { user: { role: 'technician' }, loading: false })
    expect(screen.getByText('home page')).toBeInTheDocument()
  })

  it('lets an administrator into admin pages', () => {
    renderAt('/admin', { user: { role: 'administrator' }, loading: false })
    expect(screen.getByText('admin page')).toBeInTheDocument()
  })
})
