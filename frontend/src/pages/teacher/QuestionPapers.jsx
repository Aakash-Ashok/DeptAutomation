import { useState } from 'react'
import api, { download, errorMessage } from '../../api'
import {
  AIDisclaimer, Alert, Badge, Button, Card, Empty, Field, Input, Loading, PageHeader, Select, Table, Textarea, fmtDate, useApi,
} from '../../components/ui'

const DEFAULT = {
  title: '', note_ids: [], units: '', total_marks: 50,
  mcq_count: 10, mcq_marks: 1, short_count: 4, short_marks: 5, long_count: 2, long_marks: 10,
  easy: 30, medium: 50, hard: 20,
}

export default function QuestionPapers() {
  const papers = useApi('/question-papers/')
  const subjects = useApi('/subjects/')
  const [view, setView] = useState(null) // 'new' | paper id
  if (papers.loading || subjects.loading) return <Loading />

  if (view === 'new') return <Generator subjects={subjects.data} onDone={(id) => { papers.reload(); setView(id) }} onCancel={() => setView(null)} />
  if (view) return <Editor id={view} onBack={() => { papers.reload(); setView(null) }} />

  return (
    <>
      <PageHeader title="Question papers" subtitle="Generate exam papers with answer keys from your notes, then edit and export them as PDF"
        actions={<Button variant="ai" onClick={() => setView('new')}>✦ Generate question paper</Button>} />
      <Card padded={false}>
        <Table rows={papers.data} empty="No question papers yet." columns={[
          { label: 'Title', render: (p) => <span className="font-medium">{p.title}</span> },
          { label: 'Subject', key: 'subject_code' },
          { label: 'Marks', key: 'total_marks' },
          { label: 'Created', render: (p) => fmtDate(p.created_at) },
          { label: '', className: 'text-right', render: (p) => <Button size="sm" variant="ghost" onClick={() => setView(p.id)}>Open</Button> },
        ]} />
      </Card>
    </>
  )
}

function Generator({ subjects, onDone, onCancel }) {
  const [cfg, setCfg] = useState({ ...DEFAULT, subject: subjects[0]?.id || '' })
  const notes = useApi(cfg.subject ? `/notes/?subject=${cfg.subject}` : null, { skip: !cfg.subject })
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k, num) => (e) => setCfg({ ...cfg, [k]: num ? Number(e.target.value) : e.target.value })
  const planned = cfg.mcq_count * cfg.mcq_marks + cfg.short_count * cfg.short_marks + cfg.long_count * cfg.long_marks
  const diffTotal = cfg.easy + cfg.medium + cfg.hard

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const { data } = await api.post('/ai/question-papers/generate/', cfg)
      onDone(data.id)
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  const toggleNote = (id) =>
    setCfg({ ...cfg, note_ids: cfg.note_ids.includes(id) ? cfg.note_ids.filter((x) => x !== id) : [...cfg.note_ids, id] })

  return (
    <>
      <PageHeader title="Generate question paper" actions={<Button variant="secondary" onClick={onCancel}>Back</Button>} />
      <form onSubmit={submit} className="grid gap-6 lg:grid-cols-2">
        <Card title="Content">
          <div className="space-y-4">
            <Field label="Subject">
              <Select value={cfg.subject} onChange={(e) => setCfg({ ...cfg, subject: e.target.value, note_ids: [] })}>
                {subjects.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.batch_name})</option>)}
              </Select>
            </Field>
            <Field label="Title (optional)"><Input value={cfg.title} onChange={set('title')} placeholder="Mid-semester examination" /></Field>
            <div>
              <span className="mb-1 block text-sm font-medium text-slate-700">Notes to cover</span>
              {notes.loading ? <Loading /> : !notes.data?.length ? <p className="text-sm text-slate-500">No notes uploaded for this subject.</p> : (
                <div className="space-y-1">
                  {notes.data.map((n) => (
                    <label key={n.id} className="flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={cfg.note_ids.includes(n.id)} onChange={() => toggleNote(n.id)} disabled={!n.has_text} />
                      {n.title} {!n.has_text && <span className="text-xs text-slate-400">(no text)</span>}
                    </label>
                  ))}
                  <p className="text-xs text-slate-500">None selected = all notes for the subject.</p>
                </div>
              )}
            </div>
            <Field label="Units / topics (optional)"><Textarea rows={3} value={cfg.units} onChange={set('units')} placeholder="Unit 1: Stacks and queues; Unit 2: Trees" /></Field>
          </div>
        </Card>
        <Card title="Structure">
          <div className="space-y-4">
            {[['mcq', 'Multiple choice'], ['short', 'Short answer'], ['long', 'Long answer']].map(([k, label]) => (
              <div key={k} className="grid grid-cols-3 items-end gap-3">
                <div className="pb-2 text-sm font-medium">{label}</div>
                <Field label="Questions"><Input type="number" min={0} value={cfg[`${k}_count`]} onChange={set(`${k}_count`, true)} /></Field>
                <Field label="Marks each"><Input type="number" min={1} value={cfg[`${k}_marks`]} onChange={set(`${k}_marks`, true)} /></Field>
              </div>
            ))}
            <div className="grid grid-cols-3 items-end gap-3">
              <div className="pb-2 text-sm font-medium">Total marks</div>
              <Field label=""><Input type="number" min={5} value={cfg.total_marks} onChange={set('total_marks', true)} /></Field>
              <div className={planned === cfg.total_marks ? 'pb-2 text-sm text-emerald-600' : 'pb-2 text-sm text-rose-600'}>
                Questions add up to {planned}
              </div>
            </div>
            <div>
              <span className="mb-1 block text-sm font-medium text-slate-700">Difficulty mix (% of questions)</span>
              <div className="grid grid-cols-3 gap-3">
                {['easy', 'medium', 'hard'].map((d) => (
                  <Field key={d} label={d[0].toUpperCase() + d.slice(1)}><Input type="number" min={0} max={100} value={cfg[d]} onChange={set(d, true)} /></Field>
                ))}
              </div>
              {diffTotal !== 100 && <p className="mt-1 text-xs text-rose-600">Adds up to {diffTotal}%, must be 100%.</p>}
            </div>
            <Alert>{err}</Alert>
            <Button type="submit" variant="ai" className="w-full" loading={busy} disabled={planned !== cfg.total_marks || diffTotal !== 100}>
              {busy ? 'Generating (this can take a minute)…' : '✦ Generate'}
            </Button>
            <AIDisclaimer />
          </div>
        </Card>
      </form>
    </>
  )
}

function Editor({ id, onBack }) {
  const { data, loading, setData } = useApi(`/question-papers/${id}/`)
  const [msg, setMsg] = useState({})
  const [busy, setBusy] = useState(false)
  if (loading || !data) return <Loading />

  const sections = data.content?.sections || []
  const update = (si, qi, patch) => {
    const next = structuredClone(sections)
    Object.assign(next[si].questions[qi], patch)
    setData({ ...data, content: { sections: next } })
  }
  const removeQ = (si, qi) => {
    const next = structuredClone(sections)
    next[si].questions.splice(qi, 1)
    setData({ ...data, content: { sections: next } })
  }
  const addQ = (si) => {
    const next = structuredClone(sections)
    const type = next[si].type
    next[si].questions.push({ text: '', marks: next[si].questions[0]?.marks || 1, options: type === 'mcq' ? ['', '', '', ''] : [], answer: '', difficulty: 'medium' })
    setData({ ...data, content: { sections: next } })
  }
  const total = sections.reduce((s, sec) => s + sec.questions.reduce((a, q) => a + Number(q.marks || 0), 0), 0)

  const save = async () => {
    setBusy(true)
    try {
      await api.patch(`/question-papers/${id}/`, { title: data.title, content: data.content, total_marks: total })
      setMsg({ kind: 'success', text: 'Saved.' })
    } catch (e) {
      setMsg({ kind: 'error', text: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }
  const remove = async () => {
    if (!confirm('Delete this question paper?')) return
    await api.delete(`/question-papers/${id}/`)
    onBack()
  }

  let n = 0
  return (
    <>
      <PageHeader
        title={<Input value={data.title} onChange={(e) => setData({ ...data, title: e.target.value })} className="text-xl font-semibold" />}
        subtitle={`${data.subject_code} · ${data.subject_name} · ${total} marks`}
        actions={<>
          <Button variant="secondary" onClick={onBack}>Back</Button>
          <Button variant="secondary" onClick={() => download(`/question-papers/${id}/pdf/`, `${data.subject_code}-paper.pdf`)}>PDF</Button>
          <Button variant="secondary" onClick={() => download(`/question-papers/${id}/pdf/?answer_key=1`, `${data.subject_code}-answer-key.pdf`)}>PDF + answer key</Button>
          <Button variant="ghost" onClick={remove}>Delete</Button>
          <Button onClick={save} loading={busy}>Save changes</Button>
        </>}
      />
      <Alert kind={msg.kind} onClose={() => setMsg({})}>{msg.text}</Alert>
      {total !== data.config?.total_marks && data.config?.total_marks && (
        <Alert kind="warn">Questions now add up to {total} marks (requested {data.config.total_marks}).</Alert>
      )}
      <AIDisclaimer className="mb-4" />
      <div className="space-y-6">
        {sections.map((sec, si) => (
          <Card key={si} title={sec.title} actions={<Button size="sm" variant="secondary" onClick={() => addQ(si)}>+ Question</Button>}>
            {!sec.questions.length && <Empty>No questions.</Empty>}
            <ol className="space-y-5">
              {sec.questions.map((q, qi) => {
                n += 1
                return (
                  <li key={qi} className="rounded-lg border border-slate-200 p-3">
                    <div className="mb-2 flex items-center gap-2 text-xs">
                      <span className="font-semibold text-slate-700">Q{n}</span>
                      <Badge tone={q.difficulty === 'hard' ? 'HIGH' : q.difficulty === 'medium' ? 'MEDIUM' : 'LOW'}>{q.difficulty}</Badge>
                      <span className="ml-auto flex items-center gap-1">Marks
                        <Input type="number" min={1} value={q.marks} onChange={(e) => update(si, qi, { marks: Number(e.target.value) })} className="w-16 py-0.5" />
                      </span>
                      <Button size="sm" variant="ghost" onClick={() => removeQ(si, qi)}>Remove</Button>
                    </div>
                    <Textarea rows={2} value={q.text} onChange={(e) => update(si, qi, { text: e.target.value })} />
                    {sec.type === 'mcq' && (
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {q.options.map((o, oi) => (
                          <Input key={oi} value={o} onChange={(e) => { const opts = [...q.options]; opts[oi] = e.target.value; update(si, qi, { options: opts }) }}
                            placeholder={`Option ${String.fromCharCode(65 + oi)}`} />
                        ))}
                      </div>
                    )}
                    <Field label="Answer key" className="mt-2">
                      <Textarea rows={2} value={q.answer} onChange={(e) => update(si, qi, { answer: e.target.value })} className="bg-emerald-50/50" />
                    </Field>
                  </li>
                )
              })}
            </ol>
          </Card>
        ))}
      </div>
    </>
  )
}
