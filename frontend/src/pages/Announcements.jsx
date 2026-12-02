import { useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Badge, Button, Card, Empty, Field, Input, Loading, Modal, PageHeader, Select, Textarea, fmtDate, useApi } from '../components/ui'

export default function Announcements() {
  const { user } = useAuth()
  const { data, loading, error, reload } = useApi('/announcements/')
  const batches = useApi('/batches/', { skip: user.role === 'STUDENT' })
  const [form, setForm] = useState(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const canPost = user.role !== 'STUDENT'

  const open = () => {
    setErr('')
    setForm({ title: '', body: '', scope: user.role === 'HOD' ? 'DEPARTMENT' : 'BATCH', batch: batches.data?.[0]?.id || '' })
  }

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const body = { ...form }
      if (body.scope === 'DEPARTMENT') delete body.batch
      await api.post('/announcements/', body)
      setForm(null)
      reload()
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  const remove = async (a) => {
    if (!confirm('Delete this announcement?')) return
    await api.delete(`/announcements/${a.id}/`)
    reload()
  }

  return (
    <>
      <PageHeader title="Announcements" actions={canPost && <Button onClick={open}>+ New announcement</Button>} />
      <Alert>{error}</Alert>
      {loading ? <Loading /> : (
        <div className="space-y-3">
          {!data.length && <Card><Empty>No announcements yet.</Empty></Card>}
          {data.map((a) => (
            <Card key={a.id}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-slate-900">{a.title}</h3>
                    <Badge tone={a.scope === 'DEPARTMENT' ? 'violet' : 'blue'}>{a.scope === 'DEPARTMENT' ? 'Department' : a.batch_name}</Badge>
                  </div>
                  <p className="mt-2 whitespace-pre-line text-sm text-slate-700">{a.body}</p>
                  <p className="mt-2 text-xs text-slate-400">{a.author_name} · {fmtDate(a.created_at, true)}</p>
                </div>
                {(user.role === 'HOD' || a.author_name === user.name) && canPost && (
                  <Button size="sm" variant="ghost" onClick={() => remove(a)}>Delete</Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
      <Modal open={!!form} title="New announcement" onClose={() => setForm(null)}>
        {form && (
          <form onSubmit={save} className="space-y-3">
            <Alert>{err}</Alert>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Audience">
                <Select value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })}>
                  {user.role === 'HOD' && <option value="DEPARTMENT">Whole department</option>}
                  <option value="BATCH">One class</option>
                </Select>
              </Field>
              {form.scope === 'BATCH' && (
                <Field label="Class">
                  <Select value={form.batch} onChange={(e) => setForm({ ...form, batch: e.target.value })} required>
                    {batches.data?.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                  </Select>
                </Field>
              )}
            </div>
            <Field label="Title"><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required /></Field>
            <Field label="Message"><Textarea rows={5} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} required /></Field>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setForm(null)}>Cancel</Button>
              <Button type="submit" loading={busy}>Post</Button>
            </div>
          </form>
        )}
      </Modal>
    </>
  )
}
