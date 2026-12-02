import { useState } from 'react'
import api, { errorMessage } from '../api'
import { Alert, Avatar, Badge, Button, Card, Field, Input, Loading, Modal, PageHeader, Select, Table, useApi } from '../components/ui'

const EMPTY = { name: '', email: '', phone: '', roll_number: '', batch: '', password: '' }

export default function Students() {
  const [batch, setBatch] = useState('')
  const batches = useApi('/batches/')
  const { data, loading, error, reload } = useApi(`/students/${batch ? `?batch=${batch}` : ''}`)
  const [form, setForm] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [q, setQ] = useState('')

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const body = { ...form }
      if (!body.password) delete body.password
      if (form.id) await api.patch(`/students/${form.id}/`, body)
      else await api.post('/students/', body)
      setMsg(form.id ? 'Student updated.' : 'Student added.')
      setForm(null)
      reload()
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  const toggleActive = async (s) => {
    if (s.is_active && !confirm(`Deactivate ${s.name}?`)) return
    if (s.is_active) await api.delete(`/students/${s.id}/`)
    else await api.patch(`/students/${s.id}/`, { is_active: true })
    reload()
  }

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const rows = (data || []).filter((s) => !q || `${s.name} ${s.roll_number} ${s.email}`.toLowerCase().includes(q.toLowerCase()))

  return (
    <>
      <PageHeader title="Students" subtitle="Students in your classes"
        actions={<Button onClick={() => { setErr(''); setForm({ ...EMPTY, batch: batch || batches.data?.[0]?.id || '' }) }}>+ Add student</Button>} />
      <Alert kind="success" onClose={() => setMsg('')}>{msg}</Alert>
      <Alert>{error}</Alert>
      <Card padded={false}>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
          <Select value={batch} onChange={(e) => setBatch(e.target.value)} className="max-w-xs">
            <option value="">All classes</option>
            {batches.data?.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </Select>
          <Input placeholder="Search name, roll no, email" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" />
          <span className="self-center text-sm text-slate-500">{rows.length} students</span>
        </div>
        {loading ? <Loading /> : (
          <Table
            rows={rows}
            columns={[
              { label: 'Roll no', key: 'roll_number', className: 'font-mono text-xs' },
              { label: 'Name', render: (s) => <div className="flex items-center gap-3"><Avatar name={s.name} src={s.profile_photo} size="sm" /><span className="font-medium">{s.name}</span></div> },
              { label: 'Email', key: 'email' },
              { label: 'Class', key: 'batch_name' },
              { label: 'Status', render: (s) => <Badge tone={s.is_active ? 'LOW' : 'gray'}>{s.is_active ? 'Active' : 'Inactive'}</Badge> },
              {
                label: '', className: 'text-right whitespace-nowrap', render: (s) => (
                  <>
                    <Button size="sm" variant="ghost" onClick={() => { setErr(''); setForm({ ...EMPTY, ...s, password: '' }) }}>Edit</Button>
                    <Button size="sm" variant="ghost" onClick={() => toggleActive(s)}>{s.is_active ? 'Deactivate' : 'Reactivate'}</Button>
                  </>
                ),
              },
            ]}
          />
        )}
      </Card>

      <Modal open={!!form} title={form?.id ? 'Edit student' : 'Add student'} onClose={() => setForm(null)}>
        {form && (
          <form onSubmit={save} className="space-y-3">
            <Alert>{err}</Alert>
            <Field label="Full name"><Input value={form.name} onChange={set('name')} required /></Field>
            <Field label="Email"><Input type="email" value={form.email} onChange={set('email')} required /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Roll number"><Input value={form.roll_number} onChange={set('roll_number')} required /></Field>
              <Field label="Phone"><Input value={form.phone} onChange={set('phone')} /></Field>
            </div>
            <Field label="Class">
              <Select value={form.batch} onChange={set('batch')} required>
                <option value="">Choose…</option>
                {batches.data?.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </Select>
            </Field>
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
