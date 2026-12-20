import { FormEvent, useState } from 'react'
import { meaningfulText } from '../validation'
import { api, type User } from '../api'

type Props = { onAuthenticated: (user: User) => void }

export default function AuthScreen({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (mode === 'register' && !name.trim()) return setError('Enter your name.')
    if (mode === 'register' && !meaningfulText(name)) return setError('Enter a meaningful name.')
    if (!email.trim()) return setError('Enter your email address.')
    if (password.length < 8) return setError('Password must be at least 8 characters.')
    setSubmitting(true)
    try {
      const user = mode === 'login'
        ? await api.auth.login(email, password)
        : await api.auth.register(name, email, password)
      onAuthenticated(user)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to connect to FocusFlow.')
    } finally {
      setSubmitting(false)
    }
  }

  function switchMode() {
    setMode((current) => (current === 'login' ? 'register' : 'login'))
    setError('')
  }

  return (
    <main className="grid min-h-screen bg-slate-950 text-slate-100 lg:grid-cols-2">
      <section className="flex flex-col justify-center px-6 py-12 sm:px-12 lg:px-20">
        <p className="text-sm font-semibold uppercase tracking-[0.22em] text-cyan-300">FocusFlow AI</p>
        <h1 className="mt-4 max-w-xl text-4xl font-bold tracking-tight sm:text-5xl">Turn scattered thoughts into an achievable plan.</h1>
        <p className="mt-6 max-w-lg text-lg leading-8 text-slate-300">Capture what matters, keep deadlines visible, and move through your work with clarity.</p>
      </section>
      <section className="flex items-center justify-center border-t border-slate-800 bg-slate-900/60 px-6 py-12 lg:border-l lg:border-t-0">
        <form className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl sm:p-8" onSubmit={submit}>
          <h2 className="text-2xl font-semibold">{mode === 'login' ? 'Welcome back' : 'Create your account'}</h2>
          <p className="mt-2 text-sm text-slate-400">{mode === 'login' ? 'Sign in to continue to your dashboard.' : 'Start organizing your work in one place.'}</p>
          <div className="mt-7 space-y-5">
            {mode === 'register' && <label className="task-dialog-field">Name<input aria-label="Name" maxLength={120} required autoComplete="name" disabled={submitting} value={name} onChange={(event) => setName(event.target.value)} /></label>}
            <label className="task-dialog-field">Email<input aria-label="Email" type="email" maxLength={320} required autoComplete="email" disabled={submitting} value={email} onChange={(event) => setEmail(event.target.value)} /></label>
            <label className="task-dialog-field">Password<input aria-label="Password" type="password" maxLength={128} minLength={mode === 'register' ? 8 : 1} required autoComplete={mode === 'register' ? 'new-password' : 'current-password'} disabled={submitting} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          </div>
          {error && <p role="alert" className="mt-4 rounded-lg border border-red-800 bg-red-950/60 p-3 text-sm text-red-200">{error}</p>}
          <button disabled={submitting} className="action-primary mt-6 w-full py-3">{submitting ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}</button>
          <button type="button" disabled={submitting} onClick={switchMode} className="mt-4 w-full text-sm text-cyan-300 hover:text-cyan-200">{mode === 'login' ? 'Need an account? Register' : 'Already registered? Sign in'}</button>
        </form>
      </section>
    </main>
  )
}
