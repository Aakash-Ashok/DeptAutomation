import { useState } from 'react'
import { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Button, Field, Input } from '../components/ui'
import { ThemeToggle } from '../components/Layout'

const DEMO = [
  ['HOD', 'hod@dept.edu'],
  ['Teacher', 'teacher1@dept.edu'],
  ['Student', 'student1@dept.edu'],
]

export default function Login() {
  const { login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(email, password)
    } catch (err) {
      setError(err.response?.status === 401 ? 'Wrong email or password, or the account is deactivated.' : errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="relative flex min-h-full items-center justify-center bg-canvas px-4 py-12">
      <ThemeToggle className="absolute right-4 top-4" />
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <img src="/favicon.svg" alt="" className="mx-auto h-10 w-10" />
          <h1 className="mt-5 text-2xl font-semibold tracking-tight text-slate-900">Sign in to Department Portal</h1>
          <p className="mt-1.5 text-sm text-slate-500">Attendance, marks, notes and AI study tools</p>
        </div>
        <form onSubmit={submit} className="space-y-5 rounded-2xl border border-slate-200/80 bg-surface p-7 shadow-sm shadow-zinc-950/5">
          <Alert onClose={() => setError('')}>{error}</Alert>
          <Field label="Email">
            <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
          </Field>
          <Field label="Password">
            <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </Field>
          <Button type="submit" loading={busy} className="w-full">Sign in</Button>
        </form>
        {import.meta.env.VITE_SHOW_DEMO !== 'false' && (
          <div className="mt-6 text-center text-xs text-slate-500">
            <div className="mb-2">Demo accounts (after <code>seed_demo</code>):</div>
            <div className="flex flex-wrap justify-center gap-2">
              {DEMO.map(([role, mail]) => (
                <button key={mail} type="button" onClick={() => { setEmail(mail); setPassword('Password@123') }}
                  className="rounded-full border border-slate-200 bg-surface px-3 py-1 text-slate-600 transition hover:border-slate-300 hover:text-slate-900">
                  {role}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
