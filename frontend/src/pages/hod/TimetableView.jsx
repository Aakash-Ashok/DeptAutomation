import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import api, { errorMessage } from '../../api'
import TimetableGrid from '../../components/TimetableGrid'
import { Alert, Badge, Button, Card, DAYS, Empty, Loading, PageHeader, Select, cx, fmtDate, useApi } from '../../components/ui'

const VIEWS = [['batch', 'Class'], ['teacher', 'Teacher'], ['room', 'Room']]

/** Read-only timetable viewer for the HOD. Creating and editing live on the Create Timetable page. */
export default function TimetableView() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const timetables = useApi('/timetables/')
  const [view, setView] = useState('batch')
  const [pick, setPick] = useState('')
  const [clashes, setClashes] = useState([])
  const [msg, setMsg] = useState({})

  const list = timetables.data || []
  const wanted = Number(params.get('id'))
  const selected = list.find((t) => t.id === wanted) || list.find((t) => t.status === 'PUBLISHED') || list[0]

  useEffect(() => {
    setClashes([])
    if (selected) api.get(`/timetables/${selected.id}/clashes/`).then((r) => setClashes(r.data))
  }, [selected])

  // Options for the "view by" picker, taken from the timetable itself.
  const options = useMemo(() => {
    const m = new Map()
    for (const e of selected?.entries || []) {
      const id = e[view]
      const label = { batch: e.batch_name, teacher: e.teacher_name, room: e.room_name }[view]
      if (id != null && label) m.set(String(id), label)
    }
    return [...m].sort((a, b) => a[1].localeCompare(b[1]))
  }, [selected, view])

  useEffect(() => {
    if (!options.some(([id]) => id === pick)) setPick(options[0]?.[0] || '')
  }, [options, pick])

  const entries = (selected?.entries || []).filter((e) => String(e[view]) === pick)
  const clashCells = new Set(clashes.map((c) => `${c.day}-${c.period}`))
  const show = { batch: ['teacher'], teacher: ['batch'], room: ['batch', 'teacher'] }[view]

  const select = (id) => setParams({ id: String(id) })

  const publish = async () => {
    try {
      await api.post(`/timetables/${selected.id}/publish/`)
      await timetables.reload()
      setMsg({ kind: 'success', text: `Published "${selected.name}". Teachers and students can now see it.` })
    } catch (e) {
      setMsg({ kind: 'error', text: errorMessage(e) })
    }
  }

  const remove = async () => {
    if (!confirm(`Delete "${selected.name}"? This cannot be undone.`)) return
    await api.delete(`/timetables/${selected.id}/`)
    setParams({})
    timetables.reload()
  }

  if (timetables.loading) return <Loading />
  return (
    <>
      <PageHeader
        title="Timetable"
        subtitle="View your department's timetables by class, teacher or room"
        actions={<Button onClick={() => navigate('/timetable/create')}>+ Create timetable</Button>}
      />
      <Alert kind={msg.kind} onClose={() => setMsg({})}>{msg.text}</Alert>

      {!selected ? (
        <Card>
          <Empty>
            No timetables yet.{' '}
            <button className="font-medium text-indigo-600 hover:underline" onClick={() => navigate('/timetable/create')}>Create one</button>
          </Empty>
        </Card>
      ) : (
        <Card
          title={
            <div className="flex flex-wrap items-center gap-2">
              <Select value={selected.id} onChange={(e) => select(e.target.value)} className="w-auto">
                {list.map((t) => <option key={t.id} value={t.id}>{t.name} · {fmtDate(t.created_at)}{t.status === 'PUBLISHED' ? ' (published)' : ''}</option>)}
              </Select>
              <Badge tone={selected.status}>{selected.status}</Badge>
            </div>
          }
          actions={
            <div className="flex gap-2">
              <Button size="sm" variant="ghost" onClick={remove}>Delete</Button>
              <Button size="sm" variant="secondary" onClick={() => navigate(`/timetable/create/${selected.id}`)}>Edit</Button>
              {selected.status !== 'PUBLISHED' && (
                <Button size="sm" onClick={publish} disabled={clashes.length > 0}>Publish</Button>
              )}
            </div>
          }
        >
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5">
              {VIEWS.map(([k, l]) => (
                <button key={k} onClick={() => setView(k)}
                  className={cx('rounded-md px-3 py-1.5 text-sm font-medium', view === k ? 'bg-indigo-50 text-indigo-700' : 'text-slate-500 hover:text-slate-800')}>
                  {l}
                </button>
              ))}
            </div>
            {options.length > 0 && (
              <Select value={pick} onChange={(e) => setPick(e.target.value)} className="max-w-xs">
                {options.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
              </Select>
            )}
            <span className="text-xs text-slate-500">{selected.entries.length} periods in total</span>
          </div>

          {clashes.length > 0 && (
            <Alert kind="warn">
              {clashes.length} clash(es), so this can't be published until they're fixed in the editor:{' '}
              {clashes.slice(0, 4).map((c) => `${DAYS[c.day]} P${c.period + 1} (${c.kind} ${c.label})`).join('; ')}
            </Alert>
          )}

          {selected.entries.length === 0 ? (
            <Empty>
              This timetable is empty.{' '}
              <button className="font-medium text-indigo-600 hover:underline" onClick={() => navigate(`/timetable/create/${selected.id}`)}>Add periods</button>
            </Empty>
          ) : options.length === 0 ? (
            <Empty>No periods have a {view === 'room' ? 'room' : view === 'teacher' ? 'teacher' : 'class'} assigned.</Empty>
          ) : (
            <TimetableGrid entries={entries} days={selected.days} periods={selected.periods_per_day} show={show} clashCells={clashCells} />
          )}
        </Card>
      )}
    </>
  )
}
