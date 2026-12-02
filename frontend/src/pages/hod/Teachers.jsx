import { useState } from 'react'
import api, { errorMessage } from '../../api'
import { Alert, Avatar, Badge, Button, Card, Field, Input, Loading, Modal, PageHeader, Table, useApi } from '../../components/ui'

const EMPTY = { name: '', email: '', phone: '', designation: '', password: '' }

export default function Teachers() {
  const { data, loading, error, reload } = useApi('/teachers/')
  const [form, setForm] = useState(null) // null | {...fields, id?}
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const body = { ...form }
      if (!body.password) delete body.password
      if (form.id) await api.patch(`/teachers/${form.id}/`, body)
      else await api.post('/teachers/', body)
      setMsg(form.id ? 'Teacher updated.' : 'Teacher added.')
      setForm(null)
      reload()
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  const toggleActive = async (t) => {
    if (t.is_active && !confirm(`Deactivate ${t.name}? They will no longer be able to log in.`)) return
    try {
      if (t.is_active) await api.delete(`/teachers/${t.id}/`)
      else await api.patch(`/teachers/${t.id}/`, { is_active: true })
      reload()
    } catch (e2) {
      setMsg('')
      setErr(errorMessage(e2))
    }
  }

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  return (
    <>
      <PageHeader title="Teachers" subtitle="Add, edit and deactivate teachers in your department"
        actions={<Button onClick={() => { setErr(''); setForm(EMPTY) }}>+ Add teacher</Button>} />
      <Alert kind="success" onClose={() => setMsg('')}>{msg}</Alert>
      <Alert>{error}</Alert>
      <Card padded={false}>
        {loading ? <Loading /> : (
          <Table
            rows={data}
            columns={[
              { label: 'Name', render: (t) => <div className="flex items-center gap-3"><Avatar name={t.name} src={t.profile_photo} size="sm" /><div><div className="font-medium">{t.name}</div><div className="text-xs text-slate-500">{t.designation}</div></div></div> },
              { label: 'Email', key: 'email' },
              { label: 'Phone', key: 'phone' },
              { label: 'Subjects', render: (t) => t.subjects.map((s) => s.code).join(', ') || '—' },
              { label: 'Status', render: (t) => <Badge tone={t.is_active ? 'LOW' : 'gray'}>{t.is_active ? 'Active' : 'Inactive'}</Badge> },
              {
                label: '', className: 'text-right whitespace-nowrap', render: (t) => (
                  <>
                    <Button size="sm" variant="ghost" onClick={() => { setErr(''); setForm({ ...EMPTY, ...t, password: '' }) }}>Edit</Button>
                    <Button size="sm" variant="ghost" onClick={() => toggleActive(t)}>{t.is_active ? 'Deactivate' : 'Reactivate'}</Button>
                  </>
                ),
              },
            ]}
          />
        )}
      </Card>

      <Modal open={!!form} title={form?.id ? 'Edit teacher' : 'Add teacher'} onClose={() => setForm(null)}>
        {form && (
          <form onSubmit={save} className="space-y-3">
            <Alert>{err}</Alert>
            <Field label="Full name"><Input value={form.name} onChange={set('name')} required /></Field>
            <Field label="Email"><Input type="email" value={form.email} onChange={set('email')} required /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Phone"><Input value={form.phone} onChange={set('phone')} /></Field>
              <Field label="Designation"><Input value={form.designation} onChange={set('designation')} placeholder="Assistant Professor" /></Field>
            </div>
            <Field label={form.id ? 'New password' : 'Password'} hint={form.id ? 'Leave blank to keep the current password.' : 'At least 8 characters.'}>
              <Input type="password" value={form.password} onChange={set('password')} required={!form.id} minLength={8} autoComplete="new-password" />
            </Field>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setForm(null)}>Cancel</Button>
              <Button type="submit" loading={busy}>Save</Button>
            </div>
          </form>
        )}
      </Modal>
    </>
  )
}
