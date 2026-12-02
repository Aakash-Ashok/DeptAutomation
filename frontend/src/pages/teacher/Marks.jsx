import { useEffect, useState } from 'react'
import api, { errorMessage } from '../../api'
import { Alert, Button, Card, Empty, Field, Input, Loading, Modal, PageHeader, Select, Table, cx, fmtDate, useApi } from '../../components/ui'

export default function Marks() {
  const subjects = useApi('/subjects/')
  const [subject, setSubject] = useState('')
  const sid = subject || subjects.data?.[0]?.id
  const assessments = useApi(sid ? `/assessments/?subject=${sid}` : null, { skip: !sid })
  const [selected, setSelected] = useState(null)
  const [form, setForm] = useState(null)
  const [err, setErr] = useState('')

  useEffect(() => setSelected(null), [sid])

  const save = async (e) => {
    e.preventDefault()
    try {
      const { data } = form.id ? await api.patch(`/assessments/${form.id}/`, form) : await api.post('/assessments/', { ...form, subject: sid })
      setForm(null)
      await assessments.reload()
      setSelected(data.id)
    } catch (e2) {
      setErr(errorMessage(e2))
    }
  }

  const remove = async (a) => {
    if (!confirm(`Delete ${a.name} and all its marks?`)) return
    await api.delete(`/assessments/${a.id}/`)
    setSelected(null)
    assessments.reload()
  }

  if (subjects.loading) return <Loading />
  const current = assessments.data?.find((a) => a.id === selected)
  return (
    <>
      <PageHeader title="Internal marks" subtitle="Create assessments and enter marks for your students" />
      <div className="mb-4 flex flex-wrap gap-3">
        <Select value={sid || ''} onChange={(e) => setSubject(e.target.value)} className="max-w-sm">
          {subjects.data.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.batch_name})</option>)}
        </Select>
        <Button onClick={() => { setErr(''); setForm({ name: '', max_marks: 25, date: new Date().toISOString().slice(0, 10) }) }}>+ New assessment</Button>
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Assessments" padded={false}>
          {assessments.loading ? <Loading /> : !assessments.data?.length ? <Empty>No assessments yet.</Empty> : (
            <ul className="divide-y divide-slate-100">
              {assessments.data.map((a) => (
                <li key={a.id}>
                  <button onClick={() => setSelected(a.id)} className={cx('flex w-full items-center justify-between px-4 py-3 text-left text-sm hover:bg-slate-50', selected === a.id && 'bg-indigo-50')}>
                    <span><span className="font-medium">{a.name}</span><span className="block text-xs text-slate-500">{fmtDate(a.date)}</span></span>
                    <span className="text-xs text-slate-500">/ {Number(a.max_marks)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <div className="lg:col-span-2">
          {current ? <MarkSheet assessment={current} onEdit={() => { setErr(''); setForm(current) }} onDelete={() => remove(current)} /> : (
            <Card><Empty>Select an assessment to enter marks.</Empty></Card>
          )}
        </div>
      </div>
      <Modal open={!!form} title={form?.id ? 'Edit assessment' : 'New assessment'} onClose={() => setForm(null)}>
        {form && (
          <form onSubmit={save} className="space-y-3">
            <Alert>{err}</Alert>
            <Field label="Name"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Internal 1" required /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Max marks"><Input type="number" step="0.5" min={1} value={form.max_marks} onChange={(e) => setForm({ ...form, max_marks: e.target.value })} required /></Field>
              <Field label="Date"><Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} required /></Field>
            </div>
            <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setForm(null)}>Cancel</Button><Button type="submit">Save</Button></div>
          </form>
        )}
      </Modal>
    </>
  )
}

function MarkSheet({ assessment, onEdit, onDelete }) {
  const { data, loading, setData } = useApi(`/assessments/${assessment.id}/marks/`)
  const [values, setValues] = useState({})
  const [msg, setMsg] = useState({})
  const [busy, setBusy] = useState(false)
  const max = Number(assessment.max_marks)

  useEffect(() => {
    if (data) setValues(Object.fromEntries(data.map((r) => [r.student, r.marks_obtained ?? ''])))
  }, [data])

  const save = async () => {
    const bad = Object.values(values).some((v) => v !== '' && (Number(v) < 0 || Number(v) > max))
    if (bad) return setMsg({ kind: 'error', text: `Marks must be between 0 and ${max}.` })
    setBusy(true)
    try {
      const payload = data.map((r) => ({ student: r.student, marks_obtained: values[r.student] === '' ? null : values[r.student] }))
      const { data: fresh } = await api.post(`/assessments/${assessment.id}/marks/`, payload)
      setData(fresh)
      setMsg({ kind: 'success', text: 'Marks saved.' })
    } catch (e) {
      setMsg({ kind: 'error', text: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }

  const filled = Object.values(values).filter((v) => v !== '').map(Number)
  const avg = filled.length ? (filled.reduce((a, b) => a + b, 0) / filled.length).toFixed(1) : '—'

  return (
    <Card title={`${assessment.name} · out of ${max}`} padded={false}
      actions={<div className="flex gap-2"><Button size="sm" variant="ghost" onClick={onEdit}>Edit</Button><Button size="sm" variant="ghost" onClick={onDelete}>Delete</Button><Button size="sm" onClick={save} loading={busy}>Save marks</Button></div>}>
      <div className="p-4 pb-0"><Alert kind={msg.kind} onClose={() => setMsg({})}>{msg.text}</Alert></div>
      <div className="px-4 pb-2 text-sm text-slate-500">{filled.length}/{data?.length || 0} entered · class average {avg}</div>
      {loading ? <Loading /> : (
        <Table rows={data} rowKey={(r) => r.student} columns={[
          { label: 'Roll', key: 'roll_number', className: 'font-mono text-xs' },
          { label: 'Name', key: 'name' },
          { label: 'Marks', render: (r) => (
            <Input type="number" step="0.5" min={0} max={max} value={values[r.student] ?? ''} className={cx('w-24 py-1', values[r.student] !== '' && Number(values[r.student]) > max && 'border-rose-500')}
              onChange={(e) => setValues({ ...values, [r.student]: e.target.value })} />
          ) },
        ]} />
      )}
    </Card>
  )
}
