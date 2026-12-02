import { useEffect, useRef, useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Avatar, Button, Card, Field, Input, PageHeader, Textarea, fmtDate } from '../components/ui'

const ROLE_LABEL = { HOD: 'Head of Department', TEACHER: 'Teacher', STUDENT: 'Student' }
const MAX_PHOTO = 2 * 1024 * 1024
const PHOTO_TYPES = ['image/png', 'image/jpeg', 'image/webp']

function Detail({ label, value }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-sm text-slate-900">{value || '—'}</dd>
    </div>
  )
}

function PhotoCard({ user, onSaved }) {
  const fileRef = useRef(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  const pick = (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    if (!PHOTO_TYPES.includes(f.type)) return setErr('Please choose a PNG, JPG or WEBP image.')
    if (f.size > MAX_PHOTO) return setErr('Photo must be 2 MB or smaller.')
    setErr('')
    setFile(f)
    setPreview(URL.createObjectURL(f))
  }

  const cancel = () => { setFile(null); setPreview(null) }

  const upload = async () => {
    setBusy(true)
    setErr('')
    try {
      const fd = new FormData()
      fd.append('profile_photo', file)
      await api.patch('/auth/me/', fd)
      cancel()
      onSaved('Profile photo updated.')
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!confirm('Remove your profile photo?')) return
    setBusy(true)
    setErr('')
    try {
      await api.patch('/auth/me/', { remove_photo: true })
      onSaved('Profile photo removed.')
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <div className="flex flex-col items-center text-center">
        <Avatar name={user.name} src={preview || user.profile_photo} size="xl" className="ring-4 ring-indigo-50" />
        <div className="mt-4 text-lg font-semibold text-slate-900">{user.name}</div>
        <div className="text-sm text-slate-500">{ROLE_LABEL[user.role]}</div>
        {user.department && <div className="text-xs text-slate-400">{user.department.name}</div>}

        <input ref={fileRef} type="file" accept={PHOTO_TYPES.join(',')} className="hidden" onChange={pick} />
        <div className="mt-5 flex flex-wrap justify-center gap-2">
          {file ? (
            <>
              <Button onClick={upload} loading={busy}>Save photo</Button>
              <Button variant="secondary" onClick={cancel} disabled={busy}>Cancel</Button>
            </>
          ) : (
            <>
              <Button variant="secondary" onClick={() => fileRef.current?.click()} disabled={busy}>
                {user.profile_photo ? 'Change photo' : 'Upload photo'}
              </Button>
              {user.profile_photo && <Button variant="ghost" onClick={remove} loading={busy}>Remove</Button>}
            </>
          )}
        </div>
        <p className="mt-2 text-xs text-slate-400">PNG, JPG or WEBP, up to 2 MB.</p>
        <div className="mt-3 w-full text-left"><Alert onClose={() => setErr('')}>{err}</Alert></div>
      </div>
    </Card>
  )
}

function DetailsCard({ user, onSaved }) {
  const [form, setForm] = useState({ name: user.name, phone: user.phone || '', bio: user.bio || '' })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const dirty = form.name !== user.name || form.phone !== (user.phone || '') || form.bio !== (user.bio || '')

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      await api.patch('/auth/me/', form)
      onSaved('Profile updated.')
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const p = user.profile || {}
  return (
    <Card title="Personal details">
      <dl className="mb-6 grid grid-cols-1 gap-4 rounded-lg bg-slate-50 p-4 sm:grid-cols-2">
        <Detail label="Email" value={user.email} />
        <Detail label="Role" value={ROLE_LABEL[user.role]} />
        <Detail label="Department" value={user.department?.name} />
        {user.role === 'STUDENT' && <Detail label="Roll number" value={p.roll_number} />}
        {user.role === 'STUDENT' && <Detail label="Class" value={p.batch?.name} />}
        {user.role === 'TEACHER' && <Detail label="Designation" value={p.designation} />}
        {user.date_joined && <Detail label="Member since" value={fmtDate(user.date_joined)} />}
      </dl>
      <form onSubmit={save} className="space-y-4">
        <Alert onClose={() => setErr('')}>{err}</Alert>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name"><Input value={form.name} onChange={set('name')} required maxLength={150} /></Field>
          <Field label="Phone"><Input value={form.phone} onChange={set('phone')} maxLength={20} type="tel" /></Field>
        </div>
        <Field label="About me" hint={`${form.bio.length}/500`}>
          <Textarea value={form.bio} onChange={set('bio')} maxLength={500} rows={3} placeholder="A short introduction, interests, office hours…" />
        </Field>
        <p className="text-xs text-slate-500">
          {{
            STUDENT: 'To change your email, roll number or class, ask your teacher or HOD.',
            TEACHER: 'To change your email or designation, ask your HOD.',
            HOD: 'Your email can only be changed by a superuser in the Django admin (/admin/).',
          }[user.role]}
        </p>
        <div className="flex justify-end">
          <Button type="submit" loading={busy} disabled={!dirty}>Save changes</Button>
        </div>
      </form>
    </Card>
  )
}

function PasswordCard() {
  const EMPTY = { old_password: '', new_password: '', confirm: '' }
  const [form, setForm] = useState(EMPTY)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const save = async (e) => {
    e.preventDefault()
    setErr('')
    setMsg('')
    if (form.new_password !== form.confirm) return setErr('New passwords do not match.')
    setBusy(true)
    try {
      await api.post('/auth/change-password/', { old_password: form.old_password, new_password: form.new_password })
      setForm(EMPTY)
      setMsg('Password changed.')
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Change password">
      <form onSubmit={save} className="space-y-4">
        <Alert onClose={() => setErr('')}>{err}</Alert>
        <Alert kind="success" onClose={() => setMsg('')}>{msg}</Alert>
        <Field label="Current password"><Input type="password" value={form.old_password} onChange={set('old_password')} required autoComplete="current-password" /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="New password" hint="At least 8 characters."><Input type="password" value={form.new_password} onChange={set('new_password')} required minLength={8} autoComplete="new-password" /></Field>
          <Field label="Confirm new password"><Input type="password" value={form.confirm} onChange={set('confirm')} required autoComplete="new-password" /></Field>
        </div>
        <div className="flex justify-end">
          <Button type="submit" variant="secondary" loading={busy}>Update password</Button>
        </div>
      </form>
    </Card>
  )
}

export default function Profile() {
  const { user, reload } = useAuth()
  const [msg, setMsg] = useState('')

  const onSaved = async (text) => {
    await reload()
    setMsg(text)
  }

  return (
    <>
      <PageHeader title="My Profile" subtitle="Your photo and details are visible to people in your department." />
      <Alert kind="success" onClose={() => setMsg('')}>{msg}</Alert>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-1"><PhotoCard user={user} onSaved={onSaved} /></div>
        <div className="space-y-6 lg:col-span-2">
          <DetailsCard key={`${user.name}|${user.phone}|${user.bio}`} user={user} onSaved={onSaved} />
          <PasswordCard />
        </div>
      </div>
    </>
  )
}
