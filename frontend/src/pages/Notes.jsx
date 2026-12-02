import { useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import {
  AIDisclaimer, Alert, Badge, Button, Card, Empty, Field, Input, Loading, Markdown, Modal, PageHeader, Select, cx, fmtDate, useApi,
} from '../components/ui'

export default function Notes() {
  const { user } = useAuth()
  const isStaff = user.role !== 'STUDENT'
  const subjects = useApi('/subjects/')
  const [subject, setSubject] = useState('')
  const notes = useApi(`/notes/${subject ? `?subject=${subject}` : ''}`)
  const quizzes = useApi(`/quizzes/${subject ? `?subject=${subject}` : ''}`)
  const [upload, setUpload] = useState(null)
  const [summary, setSummary] = useState(null)
  const [quizId, setQuizId] = useState(null)
  const [msg, setMsg] = useState({})
  const [working, setWorking] = useState({})

  const runAI = async (note, kind) => {
    setWorking((w) => ({ ...w, [`${kind}-${note.id}`]: true }))
    setMsg({})
    try {
      if (kind === 'summary') {
        await api.post(`/ai/notes/${note.id}/summarise/`)
        setMsg({ kind: 'success', text: `Summary ready for "${note.title}".` })
      } else {
        const { data } = await api.post(`/ai/notes/${note.id}/quiz/`, { num_questions: 8 })
        setMsg({ kind: 'success', text: `Quiz with ${data.questions} questions created for "${note.title}".` })
      }
      notes.reload()
      quizzes.reload()
    } catch (e) {
      setMsg({ kind: 'error', text: errorMessage(e) })
    } finally {
      setWorking((w) => ({ ...w, [`${kind}-${note.id}`]: false }))
    }
  }

  const remove = async (note) => {
    if (!confirm(`Delete "${note.title}"?`)) return
    await api.delete(`/notes/${note.id}/`)
    notes.reload()
    quizzes.reload()
  }

  return (
    <>
      <PageHeader
        title="Notes & quizzes"
        subtitle={isStaff ? 'Upload notes; AI writes a summary and a practice quiz for students' : 'Download notes, read AI summaries and test yourself'}
        actions={isStaff && <Button onClick={() => setUpload({ subject: subjects.data?.[0]?.id || '', title: '', file: null, ai: true })}>+ Upload notes</Button>}
      />
      <Alert kind={msg.kind} onClose={() => setMsg({})}>{msg.text}</Alert>
      <Select value={subject} onChange={(e) => setSubject(e.target.value)} className="mb-4 max-w-sm">
        <option value="">All subjects</option>
        {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name}{isStaff ? ` (${s.batch_name})` : ''}</option>)}
      </Select>
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-3 xl:col-span-2">
          {notes.loading ? <Loading /> : !notes.data?.length ? <Card><Empty>No notes yet.</Empty></Card> : notes.data.map((n) => (
            <Card key={n.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Badge tone="blue">{n.subject_code}</Badge>
                    <h3 className="font-semibold text-slate-900">{n.title}</h3>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">{n.uploaded_by_name} · {fmtDate(n.created_at)}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <a href={n.file} target="_blank" rel="noreferrer" className="inline-flex items-center rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50">Download</a>
                  {n.ai_summary && <Button size="sm" variant="secondary" onClick={() => setSummary(n)}>Summary</Button>}
                  {isStaff && n.has_text && (
                    <>
                      <Button size="sm" variant="ai" loading={working[`summary-${n.id}`]} onClick={() => runAI(n, 'summary')}>✦ {n.ai_summary ? 'Re-summarise' : 'Summarise'}</Button>
                      <Button size="sm" variant="ai" loading={working[`quiz-${n.id}`]} onClick={() => runAI(n, 'quiz')}>✦ Make quiz</Button>
                    </>
                  )}
                  {isStaff && <Button size="sm" variant="ghost" onClick={() => remove(n)}>Delete</Button>}
                </div>
              </div>
              {n.ai_summary && (
                <div className="mt-3 line-clamp-3 rounded-lg bg-violet-50/60 p-3 text-sm text-slate-700">
                  {n.ai_summary.replace(/[#*`]/g, '').slice(0, 300)}…
                </div>
              )}
              {isStaff && !n.has_text && <p className="mt-2 text-xs text-amber-700">No text could be extracted (scanned PDF?), so AI features are unavailable for this file.</p>}
            </Card>
          ))}
        </div>
        <Card title="Practice quizzes" padded={false}>
          {quizzes.loading ? <Loading /> : !quizzes.data?.length ? <Empty>No quizzes yet.</Empty> : (
            <ul className="divide-y divide-slate-100">
              {quizzes.data.map((q) => (
                <li key={q.id} className="flex items-center justify-between gap-2 px-4 py-3 text-sm">
                  <div>
                    <div className="font-medium">{q.title}</div>
                    <div className="text-xs text-slate-500">{q.subject_code} · {q.question_count} questions
                      {q.best_score && <> · best {q.best_score.score}/{q.best_score.total}</>}
                    </div>
                  </div>
                  <Button size="sm" variant="secondary" onClick={() => setQuizId(q.id)}>{isStaff ? 'Review' : 'Take quiz'}</Button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {upload && <UploadModal upload={upload} setUpload={setUpload} subjects={subjects.data} onDone={(note, warn) => {
        setUpload(null)
        notes.reload()
        if (warn) setMsg({ kind: 'warn', text: warn })
        else if (note) setMsg({ kind: 'success', text: `Uploaded "${note.title}".` })
        if (note && upload.ai && note.has_text) {
          runAI(note, 'summary').then(() => runAI(note, 'quiz'))
        }
      }} />}

      <Modal open={!!summary} title={summary ? `Summary · ${summary.title}` : ''} onClose={() => setSummary(null)} wide>
        {summary && <><Markdown text={summary.ai_summary} /><AIDisclaimer className="mt-4" /></>}
      </Modal>
      {quizId && <QuizModal id={quizId} staff={isStaff} onClose={() => { setQuizId(null); quizzes.reload() }} />}
    </>
  )
}

function UploadModal({ upload, setUpload, subjects, onDone }) {
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    const fd = new FormData()
    fd.append('subject', upload.subject)
    fd.append('title', upload.title)
    fd.append('file', upload.file)
    try {
      const { data } = await api.post('/notes/', fd)
      onDone(data, data.has_text ? null : 'Uploaded, but no text could be extracted, so AI features are unavailable for this file.')
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal open title="Upload notes" onClose={() => setUpload(null)}>
      <form onSubmit={submit} className="space-y-3">
        <Alert>{err}</Alert>
        <Field label="Subject">
          <Select value={upload.subject} onChange={(e) => setUpload({ ...upload, subject: e.target.value })} required>
            {subjects?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.batch_name})</option>)}
          </Select>
        </Field>
        <Field label="Title"><Input value={upload.title} onChange={(e) => setUpload({ ...upload, title: e.target.value })} required /></Field>
        <Field label="File" hint="PDF, DOCX or TXT, up to 10 MB.">
          <input type="file" accept=".pdf,.docx,.txt" required onChange={(e) => {
            const f = e.target.files[0]
            setUpload({ ...upload, file: f, title: upload.title || f?.name.replace(/\.[^.]+$/, '') || '' })
          }} className="text-sm" />
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={upload.ai} onChange={(e) => setUpload({ ...upload, ai: e.target.checked })} />
          Generate an AI summary and practice quiz after upload
        </label>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={() => setUpload(null)}>Cancel</Button>
          <Button type="submit" loading={busy}>Upload</Button>
        </div>
      </form>
    </Modal>
  )
}

function QuizModal({ id, staff, onClose }) {
  const { data, loading } = useApi(`/quizzes/${id}/`)
  const [answers, setAnswers] = useState({})
  const [result, setResult] = useState(null)
  const [err, setErr] = useState('')

  const submit = async () => {
    try {
      const { data: r } = await api.post(`/quizzes/${id}/attempt/`, { answers: data.questions.map((_, i) => answers[i] ?? null) })
      setResult(r)
    } catch (e) {
      setErr(errorMessage(e))
    }
  }
  const remove = async () => {
    if (!confirm('Delete this quiz?')) return
    await api.delete(`/quizzes/${id}/`)
    onClose()
  }

  return (
    <Modal open title={data?.title || 'Quiz'} onClose={onClose} wide>
      {loading || !data ? <Loading /> : (
        <div className="space-y-5">
          <Alert>{err}</Alert>
          {result && (
            <div className="rounded-lg bg-indigo-50 p-4 text-center">
              <div className="text-3xl font-semibold text-indigo-700">{result.score} / {result.total}</div>
              <div className="text-sm text-slate-600">Review the explanations below.</div>
            </div>
          )}
          {data.questions.map((q, i) => {
            const r = result?.results[i]
            const correct = staff ? q.correct_index : r?.correct_index
            return (
              <div key={q.id}>
                <p className="mb-2 font-medium text-slate-900">{i + 1}. {q.question}</p>
                <div className="space-y-1.5">
                  {q.options.map((o, oi) => (
                    <label key={oi} className={cx(
                      'flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm',
                      correct === oi && 'border-emerald-400 bg-emerald-50',
                      r && answers[i] === oi && !r.correct && 'border-rose-400 bg-rose-50',
                      !r && !staff && answers[i] === oi && 'border-indigo-400 bg-indigo-50',
                      !(correct === oi) && !(r && answers[i] === oi) && 'border-slate-200',
                    )}>
                      {!staff && <input type="radio" name={`q${i}`} disabled={!!result} checked={answers[i] === oi} onChange={() => setAnswers({ ...answers, [i]: oi })} />}
                      <span>{String.fromCharCode(65 + oi)}. {o}</span>
                    </label>
                  ))}
                </div>
                {(staff || r) && (q.explanation || r?.explanation) && (
                  <p className="mt-1.5 text-xs text-slate-600">💡 {q.explanation || r.explanation}</p>
                )}
              </div>
            )
          })}
          <div className="flex items-center justify-between border-t border-slate-100 pt-4">
            <AIDisclaimer />
            <div className="flex gap-2">
              {staff && <Button variant="ghost" onClick={remove}>Delete quiz</Button>}
              {!staff && !result && <Button onClick={submit} disabled={Object.keys(answers).length === 0}>Submit answers</Button>}
              {!staff && result && <Button variant="secondary" onClick={() => { setResult(null); setAnswers({}) }}>Try again</Button>}
            </div>
          </div>
        </div>
      )}
    </Modal>
  )
}
