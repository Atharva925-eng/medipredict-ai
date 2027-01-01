import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../context/AuthContext'
import Login from '../pages/Login'

function renderLogin(login) {
  return render(
    <AuthContext.Provider value={{ user: null, loading: false, login }}>
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<p>home page</p>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('Login page', () => {
  it('shows the server message when the login fails', async () => {
    const login = vi.fn().mockRejectedValue({
      response: { status: 401, data: { detail: 'Incorrect username or password.' } },
    })
    renderLogin(login)
    await userEvent.type(screen.getByLabelText('Username'), 'alice')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password-1')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect username or password.')
  })

  it('goes to the home page after a successful login', async () => {
    const login = vi.fn().mockResolvedValue({ role: 'technician' })
    renderLogin(login)
    await userEvent.type(screen.getByLabelText('Username'), ' alice ')
    await userEvent.type(screen.getByLabelText('Password'), 'some-password-1')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('home page')).toBeInTheDocument()
    expect(login).toHaveBeenCalledWith('alice', 'some-password-1')
  })

  it('keeps the button disabled until both fields are filled', async () => {
    renderLogin(vi.fn())
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeDisabled()
  })
})
