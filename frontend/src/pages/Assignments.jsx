import { useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import {
  AIDisclaimer, Alert, Badge, Button, Card, Field, Input, Loading, Modal, PageHeader, Select, Table, Textarea, fmtDate, useApi,
} from '../components/ui'

const toLocalInput = (d) => {
  const dt = new Date(d)
  dt.setMinutes(dt.getMinutes() - dt.getTimezoneOffset())
  return dt.toISOString().slice(0, 16)
}

export default function Assignments() {
  const { user } = useAuth()
  return user.role === 'STUDENT' ? <StudentAssignments /> : <StaffAssignments />
}

function StaffAssignments() {
  const subjects = useApi('/subjects/')
  const [subject, setSubject] = useState('')
  const list = useApi(`/assignments/${subject ? `?subject=${subject}` : ''}`)
  const [form, setForm] = useState(null)
  const [grading, setGrading] = useState(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    const fd = new FormData()
    for (const k of ['subject', 'title', 'description', 'rubric', 'max_marks']) fd.append(k, form[k])
    fd.append('due_date', new Date(form.due_date).toISOString())
    if (form.attachment instanceof File) fd.append('attachment', form.attachment)
    try {
      if (form.id) await api.patch(`/assignments/${form.id}/`, fd)
      else await api.post('/assignments/', fd)
      setForm(null)
      list.reload()
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  const remove = async (a) => {
    if (!confirm(`Delete "${a.title}" and all submissions?`)) return
    await api.delete(`/assignments/${a.id}/`)
    list.reload()
  }

  if (grading) return <Grading assignment={grading} onBack={() => { setGrading(null); list.reload() }} />

  const blank = () => {
    const due = new Date(Date.now() + 7 * 864e5)
    due.setHours(23, 59, 0, 0)
    return { subject: subject || subjects.data?.[0]?.id || '', title: '', description: '', rubric: '', max_marks: 10, due_date: toLocalInput(due) }
  }

  return (
    <>
      <PageHeader title="Assignments" subtitle="Create assignments, review submissions and grade with AI help"
        actions={<Button onClick={() => { setErr(''); setForm(blank()) }}>+ New assignment</Button>} />
      <Select value={subject} onChange={(e) => setSubject(e.target.value)} className="mb-4 max-w-sm">
        <option value="">All subjects</option>
        {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.batch_name})</option>)}
      </Select>
      <Card padded={false}>
        {list.loading ? <Loading /> : (
          <Table rows={list.data} empty="No assignments yet." columns={[
            { label: 'Assignment', render: (a) => <><div className="font-medium">{a.title}</div><div className="text-xs text-slate-500">{a.subject_code}</div></> },
            { label: 'Due', render: (a) => <span className={new Date(a.due_date) < new Date() ? 'text-slate-500' : ''}>{fmtDate(a.due_date, true)}</span> },
            { label: 'Max', render: (a) => Number(a.max_marks) },
            { label: 'Submissions', key: 'submission_count' },
            { label: '', className: 'text-right whitespace-nowrap', render: (a) => (
              <>
                <Button size="sm" onClick={() => setGrading(a)}>Review & grade</Button>
                <Button size="sm" variant="ghost" onClick={() => { setErr(''); setForm({ ...a, due_date: toLocalInput(a.due_date) }) }}>Edit</Button>
                <Button size="sm" variant="ghost" onClick={() => remove(a)}>Delete</Button>
              </>
            ) },
          ]} />
        )}
      </Card>
      <Modal open={!!form} title={form?.id ? 'Edit assignment' : 'New assignment'} onClose={() => setForm(null)} wide>
        {form && (
          <form onSubmit={save} className="space-y-3">
            <Alert>{err}</Alert>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Subject">
                <Select value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} required disabled={!!form.id}>
                  {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.batch_name})</option>)}
                </Select>
              </Field>
              <Field label="Title"><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required /></Field>
            </div>
            <Field label="Question / instructions"><Textarea rows={5} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required /></Field>
            <Field label="Grading rubric (optional)" hint="Used by the AI grading assistant. Not shown to students.">
              <Textarea rows={3} value={form.rubric} onChange={(e) => setForm({ ...form, rubric: e.target.value })} placeholder="Correct definition (3), worked example (4), clarity (3)" />
            </Field>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Max marks"><Input type="number" min={1} step="0.5" value={form.max_marks} onChange={(e) => setForm({ ...form, max_marks: e.target.value })} required /></Field>
              <Field label="Due"><Input type="datetime-local" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} required /></Field>
              <Field label="Attachment (optional)"><input type="file" accept=".pdf,.docx,.txt" onChange={(e) => setForm({ ...form, attachment: e.target.files[0] })} className="mt-2 text-sm" /></Field>
            </div>
            <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setForm(null)}>Cancel</Button><Button type="submit" loading={busy}>Save</Button></div>
          </form>
        )}
      </Modal>
    </>
  )
}

function Grading({ assignment, onBack }) {
  const subs = useApi(`/submissions/?assignment=${assignment.id}`)
  const [open, setOpen] = useState(null)
  return (
    <>
      <PageHeader title={assignment.title} subtitle={`${assignment.subject_code} · due ${fmtDate(assignment.due_date, true)} · out of ${Number(assignment.max_marks)}`}
        actions={<Button variant="secondary" onClick={onBack}>Back</Button>} />
      <Card className="mb-4"><p className="whitespace-pre-line text-sm text-slate-700">{assignment.description}</p></Card>
      <Card padded={false} title="Submissions">
        {subs.loading ? <Loading /> : (
          <Table rows={subs.data} empty="No submissions yet." columns={[
            { label: 'Student', render: (s) => <><div className="font-medium">{s.student_name}</div><div className="text-xs text-slate-500">{s.roll_number}</div></> },
            { label: 'Submitted', render: (s) => <>{fmtDate(s.submitted_at, true)} {s.is_late && <Badge tone="MEDIUM">Late</Badge>}</> },
            { label: 'AI suggestion', render: (s) => s.ai_suggested_grade != null ? <Badge tone="violet">{Number(s.ai_suggested_grade)}</Badge> : '—' },
            { label: 'Grade', render: (s) => s.grade != null ? Number(s.grade) : '—' },
            { label: 'Status', render: (s) => s.released ? <Badge tone="LOW">Released</Badge> : <Badge tone="gray">Not released</Badge> },
            { label: '', className: 'text-right', render: (s) => <Button size="sm" onClick={() => setOpen(s)}>Grade</Button> },
          ]} />
        )}
      </Card>
      {open && <GradeModal sub={open} assignment={assignment} onClose={() => { setOpen(null); subs.reload() }} />}
    </>
  )
}

function GradeModal({ sub, assignment, onClose }) {
  const [s, setS] = useState(sub)
  const [grade, setGrade] = useState(sub.grade ?? '')
  const [feedback, setFeedback] = useState(sub.feedback || '')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState('')

  const suggest = async () => {
    setBusy('ai')
    setErr('')
    try {
      const { data } = await api.post(`/ai/submissions/${s.id}/suggest-grade/`)
      setS({ ...s, ...data })
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy('')
    }
  }
  const useSuggestion = () => {
    setGrade(Number(s.ai_suggested_grade))
    setFeedback(s.ai_feedback)
  }
  const save = async (release) => {
    setBusy(release ? 'release' : 'save')
    setErr('')
    try {
      await api.patch(`/submissions/${s.id}/`, { grade: grade === '' ? null : grade, feedback, released: release || s.released })
      onClose()
    } catch (e) {
      setErr(errorMessage(e))
      setBusy('')
    }
  }

  return (
    <Modal open title={`${s.student_name} · ${assignment.title}`} onClose={onClose} wide>
      <Alert>{err}</Alert>
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <h4 className="mb-2 text-sm font-semibold">Submission</h4>
          {s.text_answer && <div className="max-h-72 overflow-y-auto whitespace-pre-line rounded-lg bg-slate-50 p-3 text-sm">{s.text_answer}</div>}
          {s.file && <a href={s.file} target="_blank" rel="noreferrer" className="mt-2 inline-block text-sm text-indigo-600 hover:underline">Open attached file ↗</a>}
          <div className="mt-4 rounded-lg border border-violet-200 bg-violet-50/50 p-3">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-sm font-semibold text-violet-900">AI grading assistant</h4>
              <Button size="sm" variant="ai" onClick={suggest} loading={busy === 'ai'}>✦ {s.ai_suggested_grade != null ? 'Suggest again' : 'Suggest grade'}</Button>
            </div>
            {s.ai_suggested_grade != null ? (
              <>
                <p className="mt-2 text-sm">Suggested: <strong>{Number(s.ai_suggested_grade)}</strong> / {Number(assignment.max_marks)}</p>
                <p className="mt-1 whitespace-pre-line text-sm text-slate-700">{s.ai_feedback}</p>
                <Button size="sm" variant="secondary" className="mt-2" onClick={useSuggestion}>Use suggestion as draft</Button>
              </>
            ) : <p className="mt-2 text-xs text-slate-600">Compares the answer with the question and your rubric. You review and edit before anything reaches the student.</p>}
          </div>
        </div>
        <div className="space-y-3">
          <Field label={`Grade (out of ${Number(assignment.max_marks)})`}>
            <Input type="number" step="0.5" min={0} max={Number(assignment.max_marks)} value={grade} onChange={(e) => setGrade(e.target.value)} />
          </Field>
          <Field label="Feedback to student"><Textarea rows={9} value={feedback} onChange={(e) => setFeedback(e.target.value)} /></Field>
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="secondary" onClick={() => save(false)} loading={busy === 'save'}>Save draft</Button>
            <Button onClick={() => save(true)} loading={busy === 'release'} disabled={grade === ''}>{s.released ? 'Update released grade' : 'Approve & release'}</Button>
          </div>
          <AIDisclaimer />
        </div>
      </div>
    </Modal>
  )
}

function StudentAssignments() {
  const list = useApi('/assignments/')
  const [open, setOpen] = useState(null)
  if (list.loading) return <Loading />
  const now = new Date()
  const upcoming = list.data.filter((a) => new Date(a.due_date) >= now)
  const past = list.data.filter((a) => new Date(a.due_date) < now)

  const status = (a) => {
    const s = a.my_submission
    if (s?.released) return <Badge tone="LOW">Graded {Number(s.grade)}/{Number(a.max_marks)}</Badge>
    if (s) return <Badge tone="blue">Submitted</Badge>
    return new Date(a.due_date) < now ? <Badge tone="HIGH">Missed</Badge> : <Badge tone="MEDIUM">Pending</Badge>
  }
  const cols = [
    { label: 'Assignment', render: (a) => <><div className="font-medium">{a.title}</div><div className="text-xs text-slate-500">{a.subject_code} · {a.subject_name}</div></> },
    { label: 'Due', render: (a) => fmtDate(a.due_date, true) },
    { label: 'Status', render: status },
    { label: '', className: 'text-right', render: (a) => <Button size="sm" variant={a.my_submission ? 'secondary' : 'primary'} onClick={() => setOpen(a)}>{a.my_submission ? 'View' : 'Submit'}</Button> },
  ]
  return (
    <>
      <PageHeader title="Assignments" />
      <Card title="Upcoming" padded={false} className="mb-6"><Table rows={upcoming} columns={cols} empty="No upcoming assignments." /></Card>
      <Card title="Past" padded={false}><Table rows={past} columns={cols} empty="Nothing here." /></Card>
      {open && <SubmitModal a={open} onClose={() => { setOpen(null); list.reload() }} />}
    </>
  )
}

function SubmitModal({ a, onClose }) {
  const sub = a.my_submission
  const [text, setText] = useState(sub?.text_answer || '')
  const [file, setFile] = useState(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const late = new Date(a.due_date) < new Date()

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    const fd = new FormData()
    fd.append('text_answer', text)
    if (file) fd.append('file', file)
    try {
      await api.post(`/assignments/${a.id}/submit/`, fd)
      onClose()
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open title={a.title} onClose={onClose} wide>
      <p className="mb-1 text-xs text-slate-500">{a.subject_code} · due {fmtDate(a.due_date, true)} · {Number(a.max_marks)} marks</p>
      <p className="mb-4 whitespace-pre-line text-sm text-slate-700">{a.description}</p>
      {a.attachment && <a href={a.attachment} target="_blank" rel="noreferrer" className="mb-4 inline-block text-sm text-indigo-600 hover:underline">Download attachment ↗</a>}
      {sub?.released && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm">
          <div className="font-semibold text-emerald-800">Grade: {Number(sub.grade)} / {Number(a.max_marks)}</div>
          {sub.feedback && <p className="mt-1 whitespace-pre-line text-slate-700">{sub.feedback}</p>}
        </div>
      )}
      {sub?.released ? null : (
        <form onSubmit={submit} className="space-y-3">
          <Alert>{err}</Alert>
          {late && <Alert kind="warn">The deadline has passed. Your submission will be marked late.</Alert>}
          {sub && <Alert kind="info">Submitted {fmtDate(sub.submitted_at, true)}{sub.file ? ' with a file' : ''}. You can update it until it is graded.</Alert>}
          <Field label="Answer"><Textarea rows={8} value={text} onChange={(e) => setText(e.target.value)} /></Field>
          <Field label="File (optional)" hint="PDF, DOCX, TXT, ZIP or image, up to 10 MB.">
            <input type="file" accept=".pdf,.docx,.txt,.zip,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files[0])} className="text-sm" />
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
            <Button type="submit" loading={busy} disabled={!text.trim() && !file && !sub?.file}>{sub ? 'Update submission' : 'Submit'}</Button>
          </div>
        </form>
      )}
    </Modal>
  )
}
