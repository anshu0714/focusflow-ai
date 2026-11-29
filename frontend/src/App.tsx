import { useEffect, useState } from 'react'
import { ApiError, api, type User } from './api'
import AuthScreen from './components/AuthScreen'
import Dashboard from './components/Dashboard'

function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checkingSession, setCheckingSession] = useState(true)
  const [sessionError, setSessionError] = useState('')

  useEffect(() => {
    api.auth
      .me()
      .then(setUser)
      .catch((error: unknown) => {
        if (!(error instanceof ApiError && error.status === 401)) {
          console.error('Unable to restore the current session.', error)
        }
      })
      .finally(() => setCheckingSession(false))
  }, [])

  async function logout() {
    setSessionError('')
    try {
      await api.auth.logout()
      setUser(null)
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) setUser(null)
      else setSessionError(caught instanceof Error ? caught.message : 'Unable to log out. Please try again.')
    }
  }

  if (checkingSession) {
    return <main className="grid min-h-screen place-items-center bg-slate-950 text-slate-300">Checking your session…</main>
  }

  if (!user) {
    return <AuthScreen onAuthenticated={(authenticatedUser) => { setSessionError(''); setUser(authenticatedUser) }} />
  }

  return <Dashboard user={user} onLogout={logout} onSessionExpired={() => setUser(null)} sessionError={sessionError} />
}

export default App
