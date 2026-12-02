import { useEffect, useRef, useState } from 'react'
import api, { errorMessage } from '../../api'
import { AIDisclaimer, Alert, Button, Card, Markdown, PageHeader, Select, Spinner, Textarea, cx, useApi } from '../../components/ui'

const STARTERS = [
  'Explain the difference between a stack and a queue with an example.',
  'Summarise the key points I should revise for the internal exam.',
  'Quiz me with 3 short questions on this topic.',
]

export default function Assistant() {
  const subjects = useApi('/subjects/')
  const history = useApi('/ai/chat/')
  const [subject, setSubject] = useState('')
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const end = useRef(null)

  useEffect(() => {
    if (history.data) setMessages(history.data)
  }, [history.data])
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, busy])

  const send = async (text) => {
    const message = (text ?? input).trim()
    if (!message || busy) return
    setInput('')
    setErr('')
    setMessages((m) => [...m, { id: `u${Date.now()}`, role: 'user', content: message }])
    setBusy(true)
    try {
      const { data } = await api.post('/ai/chat/', { message, subject: subject || null })
      setMessages((m) => [...m, data])
    } catch (e) {
      setErr(errorMessage(e))
      setMessages((m) => m.slice(0, -1))
      setInput(message)
    } finally {
      setBusy(false)
    }
  }

  const clear = async () => {
    if (!confirm('Clear your chat history?')) return
    await api.delete('/ai/chat/')
    setMessages([])
  }

  return (
    <>
      <PageHeader title="Study assistant" subtitle="Ask questions about your subjects. Answers are based on the notes your teachers uploaded."
        actions={messages.length > 0 && <Button variant="ghost" onClick={clear}>Clear chat</Button>} />
      <Card padded={false} className="flex h-[calc(100vh-13rem)] min-h-[28rem] flex-col">
        <div className="flex items-center gap-3 border-b border-slate-100 px-4 py-3">
          <span className="text-sm text-slate-600">Search notes from</span>
          <Select value={subject} onChange={(e) => setSubject(e.target.value)} className="w-auto py-1">
            <option value="">All my subjects</option>
            {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name}</option>)}
          </Select>
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {messages.length === 0 && !history.loading && (
            <div className="mx-auto max-w-md py-8 text-center">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-violet-100 text-xl text-violet-700">✦</div>
              <p className="mb-4 text-sm text-slate-600">Try asking:</p>
              <div className="space-y-2">
                {STARTERS.map((s) => (
                  <button key={s} onClick={() => send(s)} className="block w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-sm text-slate-700 hover:border-violet-300 hover:bg-violet-50">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) => (
            <div key={m.id} className={cx('flex', m.role === 'user' ? 'justify-end' : 'justify-start')}>
              <div className={cx('max-w-[85%] rounded-2xl px-4 py-2.5', m.role === 'user' ? 'bg-indigo-600 text-white' : 'border border-slate-200 bg-surface')}>
                {m.role === 'user' ? <p className="whitespace-pre-line text-sm">{m.content}</p> : <Markdown text={m.content} />}
                {m.sources?.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1 border-t border-slate-100 pt-2">
                    {m.sources.map((s) => (
                      <span key={s.note_id} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600">📄 {s.subject_code} · {s.title}</span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          {busy && <div className="flex items-center gap-2 text-sm text-slate-500"><Spinner className="h-4 w-4" /> Thinking…</div>}
          <div ref={end} />
        </div>
        <div className="border-t border-slate-100 p-3">
          <Alert onClose={() => setErr('')}>{err}</Alert>
          <form onSubmit={(e) => { e.preventDefault(); send() }} className="flex gap-2">
            <Textarea rows={1} value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask a question…" className="resize-none"
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
            <Button type="submit" disabled={!input.trim()} loading={busy}>Send</Button>
          </form>
          <AIDisclaimer className="mt-2" />
        </div>
      </Card>
    </>
  )
}
