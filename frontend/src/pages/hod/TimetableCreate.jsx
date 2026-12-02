import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import api, { errorMessage } from '../../api'
import TimetableGrid from '../../components/TimetableGrid'
import {
  Alert, Badge, Button, Card, DAYS, Empty, Field, Input, Loading, Modal, PageHeader, Select, Table, cx, fmtDate, useApi,
} from '../../components/ui'

/** /timetable/create → start a new timetable (and set up rooms / availability); /timetable/create/:id → edit one. */
export default function TimetableCreate() {
  const { id } = useParams()
  return id ? <Editor id={Number(id)} /> : <Start />
}

// ---------------- Start a new timetable ----------------

function Start() {
  const [tab, setTab] = useState('new')
  return (
    <>
      <PageHeader title="Create timetable" subtitle="Start from a blank grid or generate a clash-free one, then fine-tune it" />
      <div className="mb-4 flex gap-1 border-b border-slate-200">
        {[['new', 'New timetable'], ['rooms', 'Rooms'], ['availability', 'Teacher availability']].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)}
            className={cx('-mb-px border-b-2 px-4 py-2 text-sm font-medium', tab === k ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-800')}>
            {l}
          </button>
        ))}
      </div>
      {tab === 'new' && <NewTimetable />}
      {tab === 'rooms' && <Rooms />}
      {tab === 'availability' && <Availability />}
    </>
  )
}

function NewTimetable() {
  const navigate = useNavigate()
  const timetables = useApi('/timetables/')
  const [blank, setBlank] = useState({ name: 'Weekly timetable', days: 5, periods_per_day: 6 })
  const [gen, setGen] = useState({ name: 'Weekly timetable', days: 5, periods_per_day: 6, use_rooms: true })
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')

  const create = (kind) => async (e) => {
    e.preventDefault()
    setBusy(kind)
    setErr('')
    try {
      const { data } = kind === 'blank' ? await api.post('/timetables/', blank) : await api.post('/ai/timetable/generate/', gen)
      navigate(`/timetable/create/${data.id}`)
    } catch (e2) {
      setErr(errorMessage(e2))
      setBusy('')
    }
  }

  const sizeFields = (v, set) => (
    <div className="grid grid-cols-2 gap-3">
      <Field label="Days per week"><Input type="number" min={1} max={6} value={v.days} onChange={(e) => set({ ...v, days: Number(e.target.value) })} /></Field>
      <Field label="Periods per day"><Input type="number" min={1} max={10} value={v.periods_per_day} onChange={(e) => set({ ...v, periods_per_day: Number(e.target.value) })} /></Field>
    </div>
  )

  const drafts = (timetables.data || []).filter((t) => t.status !== 'PUBLISHED')

  return (
    <div className="space-y-4">
      <Alert onClose={() => setErr('')}>{err}</Alert>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Start blank">
          <form onSubmit={create('blank')} className="space-y-3">
            <p className="text-sm text-slate-600">An empty grid you fill in yourself, period by period. Clashes are refused as you add them.</p>
            <Field label="Name"><Input value={blank.name} onChange={(e) => setBlank({ ...blank, name: e.target.value })} required /></Field>
            {sizeFields(blank, setBlank)}
            <div className="flex justify-end pt-1"><Button type="submit" loading={busy === 'blank'} disabled={!!busy}>Create and open editor</Button></div>
          </form>
        </Card>
        <Card title="✦ Generate automatically">
          <form onSubmit={create('gen')} className="space-y-3">
            <p className="text-sm text-slate-600">
              Uses every subject's hours per week, its teacher, your rooms and teacher availability, and finds a timetable
              where no class, teacher or room is double-booked.
            </p>
            <Field label="Name"><Input value={gen.name} onChange={(e) => setGen({ ...gen, name: e.target.value })} required /></Field>
            {sizeFields(gen, setGen)}
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={gen.use_rooms} onChange={(e) => setGen({ ...gen, use_rooms: e.target.checked })} />
              Assign rooms
            </label>
            <div className="flex justify-end pt-1"><Button type="submit" variant="ai" loading={busy === 'gen'} disabled={!!busy}>Generate and open editor</Button></div>
          </form>
        </Card>
      </div>

      <Card title="Continue a draft" padded={false}>
        {timetables.loading ? <Loading /> : (
          <Table rows={drafts} empty="No drafts. Published timetables can be edited from the Timetable page." columns={[
            { label: 'Name', key: 'name', className: 'font-medium' },
            { label: 'Created', render: (t) => fmtDate(t.created_at) },
            { label: 'Periods', render: (t) => t.entries.length },
            { label: '', className: 'text-right', render: (t) => <Button size="sm" variant="secondary" onClick={() => navigate(`/timetable/create/${t.id}`)}>Edit</Button> },
          ]} />
        )}
      </Card>
    </div>
  )
}

// ---------------- Edit one timetable ----------------

function Editor({ id }) {
  const navigate = useNavigate()
  const tt = useApi(`/timetables/${id}/`)
  const batches = useApi('/batches/')
  const subjects = useApi('/subjects/')
  const rooms = useApi('/rooms/')
  const [batch, setBatch] = useState('')
  const [edit, setEdit] = useState(null)
  const [clashes, setClashes] = useState([])
  const [msg, setMsg] = useState({})

  const selected = tt.data
  useEffect(() => {
    if (!batch && batches.data?.length) setBatch(String(batches.data[0].id))
  }, [batches.data, batch])
  useEffect(() => {
    if (selected) api.get(`/timetables/${selected.id}/clashes/`).then((r) => setClashes(r.data))
  }, [selected])

  const entries = useMemo(() => (selected?.entries || []).filter((e) => !batch || String(e.batch) === batch), [selected, batch])
  const clashCells = useMemo(() => new Set(clashes.map((c) => `${c.day}-${c.period}`)), [clashes])
  const batchSubjects = (subjects.data || []).filter((s) => !batch || String(s.batch) === batch)

  const saveEntry = async (e) => {
    e.preventDefault()
    try {
      const body = { timetable: id, subject: edit.subject, room: edit.room || null, day: edit.day, period: edit.period }
      if (edit.id) await api.patch(`/timetable-entries/${edit.id}/`, body)
      else await api.post('/timetable-entries/', body)
      setEdit(null)
      await tt.reload()
    } catch (e2) {
      setEdit({ ...edit, error: errorMessage(e2) })
    }
  }

  const deleteEntry = async () => {
    await api.delete(`/timetable-entries/${edit.id}/`)
    setEdit(null)
    tt.reload()
  }

  const publish = async () => {
    try {
      await api.post(`/timetables/${id}/publish/`)
      navigate(`/timetable?id=${id}`)
    } catch (e2) {
      setMsg({ kind: 'error', text: errorMessage(e2) })
    }
  }

  const onCell = (day, period, cell) => {
    const e = cell[0]
    setEdit(e ? { id: e.id, subject: e.subject, room: e.room || '', day, period } : { subject: '', room: '', day, period })
  }

  if (tt.loading) return <Loading />
  if (!selected) return <Card><Empty>Timetable not found. <button className="font-medium text-indigo-600 hover:underline" onClick={() => navigate('/timetable/create')}>Create a new one</button></Empty></Card>

  const perBatch = new Map()
  for (const e of selected.entries) perBatch.set(e.batch, (perBatch.get(e.batch) || 0) + 1)

  return (
    <>
      <PageHeader
        title={<span className="flex items-center gap-2">Edit: {selected.name} <Badge tone={selected.status}>{selected.status}</Badge></span>}
        subtitle={`${selected.days} days × ${selected.periods_per_day} periods · click a cell to add, change or remove a period`}
        actions={
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => navigate(`/timetable?id=${id}`)}>Done</Button>
            {selected.status !== 'PUBLISHED' && <Button onClick={publish} disabled={clashes.length > 0}>Publish</Button>}
          </div>
        }
      />
      <Alert kind={msg.kind} onClose={() => setMsg({})}>{msg.text}</Alert>
      {selected.status === 'PUBLISHED' && (
        <Alert kind="warn">This timetable is published. Changes you make here are visible to teachers and students straight away.</Alert>
      )}
      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Select value={batch} onChange={(e) => setBatch(e.target.value)} className="max-w-xs">
            {batches.data?.map((b) => <option key={b.id} value={b.id}>{b.name} ({perBatch.get(b.id) || 0} periods)</option>)}
          </Select>
        </div>
        {clashes.length > 0 && (
          <Alert kind="warn">
            {clashes.length} clash(es): {clashes.slice(0, 4).map((c) => `${DAYS[c.day]} P${c.period + 1} (${c.kind} ${c.label})`).join('; ')}
          </Alert>
        )}
        <TimetableGrid entries={entries} days={selected.days} periods={selected.periods_per_day} onCell={onCell} clashCells={clashCells} />
      </Card>

      <Modal open={!!edit} title={edit ? `${DAYS[edit.day]} · Period ${edit.period + 1}` : ''} onClose={() => setEdit(null)}>
        {edit && (
          <form onSubmit={saveEntry} className="space-y-3">
            {edit.error && <Alert kind="error" onClose={() => setEdit({ ...edit, error: '' })}>{edit.error}</Alert>}
            <Field label="Subject">
              <Select value={edit.subject} onChange={(e) => setEdit({ ...edit, subject: e.target.value })} required>
                <option value="">Choose…</option>
                {batchSubjects.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.teacher_name || 'no teacher'})</option>)}
              </Select>
            </Field>
            <Field label="Room">
              <Select value={edit.room} onChange={(e) => setEdit({ ...edit, room: e.target.value })}>
                <option value="">None</option>
                {rooms.data?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </Select>
            </Field>
            <div className="flex justify-between gap-2 pt-2">
              <div>{edit.id && <Button type="button" variant="danger" onClick={deleteEntry}>Remove period</Button>}</div>
              <div className="flex gap-2">
                <Button type="button" variant="secondary" onClick={() => setEdit(null)}>Cancel</Button>
                <Button type="submit">Save</Button>
              </div>
            </div>
          </form>
        )}
      </Modal>
    </>
  )
}

// ---------------- Setup: rooms and teacher availability ----------------

function Rooms() {
  const rooms = useApi('/rooms/')
  const [form, setForm] = useState({ name: '', capacity: 60 })
  const [err, setErr] = useState('')
  const add = async (e) => {
    e.preventDefault()
    try {
      await api.post('/rooms/', form)
      setForm({ name: '', capacity: 60 })
      setErr('')
      rooms.reload()
    } catch (e2) {
      setErr(errorMessage(e2))
    }
  }
  return (
    <Card title="Rooms" padded={false}>
      <form onSubmit={add} className="flex flex-wrap items-end gap-3 border-b border-slate-100 p-4">
        <Field label="Room name"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></Field>
        <Field label="Capacity"><Input type="number" value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} className="w-28" /></Field>
        <Button type="submit">Add room</Button>
        {err && <span className="text-sm text-rose-600">{err}</span>}
      </form>
      <Table rows={rooms.data} columns={[
        { label: 'Room', key: 'name', className: 'font-medium' },
        { label: 'Capacity', key: 'capacity' },
        { label: '', className: 'text-right', render: (r) => <Button size="sm" variant="ghost" onClick={async () => { await api.delete(`/rooms/${r.id}/`); rooms.reload() }}>Delete</Button> },
      ]} />
    </Card>
  )
}

function Availability() {
  const teachers = useApi('/teachers/')
  const slots = useApi('/teacher-unavailability/')
  const [teacher, setTeacher] = useState('')
  const t = teacher || teachers.data?.[0]?.id
  const mine = (slots.data || []).filter((s) => s.teacher === Number(t))
  const isOff = (d, p) => mine.find((s) => s.day === d && s.period === p)

  const toggle = async (d, p) => {
    const existing = isOff(d, p)
    if (existing) await api.delete(`/teacher-unavailability/${existing.id}/`)
    else await api.post('/teacher-unavailability/', { teacher: t, day: d, period: p })
    slots.reload()
  }

  if (teachers.loading || slots.loading) return <Loading />
  return (
    <Card title="Teacher availability">
      <p className="mb-3 text-sm text-slate-600">Click a slot to mark the teacher as unavailable. Nobody can schedule them there, by hand or by the generator.</p>
      <Select value={t} onChange={(e) => setTeacher(e.target.value)} className="mb-4 max-w-xs">
        {teachers.data.filter((x) => x.is_active).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
      </Select>
      <div className="overflow-x-auto">
        <table className="border-separate border-spacing-1 text-xs">
          <thead><tr><th />{Array.from({ length: 8 }, (_, p) => <th key={p} className="px-2 font-medium text-slate-500">P{p + 1}</th>)}</tr></thead>
          <tbody>
            {DAYS.map((day, d) => (
              <tr key={day}>
                <td className="pr-2 font-medium text-slate-500">{day}</td>
                {Array.from({ length: 8 }, (_, p) => (
                  <td key={p}>
                    <button onClick={() => toggle(d, p)}
                      className={cx('h-9 w-14 rounded-md border text-[11px]', isOff(d, p) ? 'border-rose-300 bg-rose-100 text-rose-700' : 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100')}>
                      {isOff(d, p) ? 'Busy' : 'Free'}
                    </button>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
