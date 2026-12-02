import { useCallback, useEffect, useRef, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import api, { errorMessage } from '../../api'
import {
  Alert, Badge, Button, Card, Field, Input, Loading, PageHeader, Select, Table, cx, fmtDate, useApi,
} from '../../components/ui'

function locate(options) {
  return new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition((p) => resolve(p.coords), reject, options))
}

// GPS first; if that is slow or unavailable indoors, fall back to Wi-Fi/network location.
async function getPosition() {
  if (!navigator.geolocation) throw new Error('This browser has no location support.')
  const denied = 'Location permission is blocked. Allow Location for this site in the browser, or use "Enter manually".'
  try {
    return await locate({ enableHighAccuracy: true, timeout: 20000, maximumAge: 0 })
  } catch (e) {
    if (e.code === 1) throw new Error(denied)
    try {
      return await locate({ enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 })
    } catch (e2) {
      if (e2.code === 1) throw new Error(denied)
      if (e2.code === 2) throw new Error('Location is turned off on this device. Turn it on, or use "Enter manually".')
      throw new Error('Getting your location took too long. Try again near a window, or use "Enter manually".')
    }
  }
}

export default function Attendance() {
  const subjects = useApi('/subjects/')
  const sessions = useApi('/attendance/sessions/')
  const [activeId, setActiveId] = useState(null)
  const [viewId, setViewId] = useState(null)

  const active = sessions.data?.find((s) => s.active)
  useEffect(() => {
    if (active && !activeId) setActiveId(active.id)
  }, [active, activeId])

  if (subjects.loading || sessions.loading) return <Loading />
  if (activeId) {
    return <LiveSession id={activeId} onClosed={() => { setActiveId(null); sessions.reload() }} />
  }
  return (
    <>
      <PageHeader title="Attendance" subtitle="Start a session to show a rotating QR code. Students scan it from inside the classroom." />
      <div className="grid gap-6 xl:grid-cols-3">
        <StartSession subjects={subjects.data} onStarted={(id) => { setActiveId(id); sessions.reload() }} />
        <Card title="Past sessions" className="xl:col-span-2" padded={false}>
          <Table
            rows={sessions.data}
            empty="No sessions yet."
            columns={[
              { label: 'Date', render: (s) => fmtDate(s.start_time, true) },
              { label: 'Subject', render: (s) => <><span className="font-medium">{s.subject_code}</span> <span className="text-slate-500">{s.batch_name}</span></> },
              { label: 'Present', key: 'present_count' },
              { label: 'Status', render: (s) => <Badge tone={s.active ? 'PRESENT' : 'gray'}>{s.active ? 'Live' : 'Closed'}</Badge> },
              { label: '', className: 'text-right', render: (s) => <Button size="sm" variant="ghost" onClick={() => setViewId(viewId === s.id ? null : s.id)}>{viewId === s.id ? 'Hide' : 'View / edit'}</Button> },
            ]}
          />
          {viewId && <div className="border-t border-slate-100 p-4"><Roster id={viewId} editable /></div>}
        </Card>
      </div>
    </>
  )
}

function StartSession({ subjects, onStarted }) {
  const [subject, setSubject] = useState(subjects?.[0]?.id || '')
  const [radius, setRadius] = useState(50)
  const [coords, setCoords] = useState(null)
  const [manual, setManual] = useState(false)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const locate = async () => {
    setErr('')
    setBusy(true)
    try {
      const c = await getPosition()
      setCoords({ latitude: +c.latitude.toFixed(6), longitude: +c.longitude.toFixed(6), accuracy: Math.round(c.accuracy) })
    } catch (e) {
      setErr(`${e.message} You can enter the classroom coordinates manually.`)
      setManual(true)
    } finally {
      setBusy(false)
    }
  }

  const start = async () => {
    setBusy(true)
    setErr('')
    try {
      const { data } = await api.post('/attendance/sessions/', { subject, radius, latitude: coords.latitude, longitude: coords.longitude })
      onStarted(data.id)
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Start a session">
      <div className="space-y-4">
        <Alert>{err}</Alert>
        <Field label="Subject">
          <Select value={subject} onChange={(e) => setSubject(e.target.value)}>
            {subjects?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.batch_name})</option>)}
          </Select>
        </Field>
        <Field label={`Geofence radius: ${radius} m`} hint="Students must be within this distance of your current location.">
          <input type="range" min={10} max={300} step={10} value={radius} onChange={(e) => setRadius(Number(e.target.value))} className="w-full accent-indigo-600" />
        </Field>
        <div className="rounded-lg bg-slate-50 p-3 text-sm">
          {coords && !manual ? (
            <div>
              📍 {coords.latitude}, {coords.longitude}
              {coords.accuracy && <span className="text-slate-500"> (±{coords.accuracy} m)</span>}
            </div>
          ) : manual ? (
            <div className="grid grid-cols-2 gap-2">
              <Input placeholder="Latitude" value={coords?.latitude ?? ''} onChange={(e) => setCoords({ ...coords, latitude: e.target.value })} />
              <Input placeholder="Longitude" value={coords?.longitude ?? ''} onChange={(e) => setCoords({ ...coords, longitude: e.target.value })} />
            </div>
          ) : (
            <span className="text-slate-500">Your classroom location is needed for the geofence.</span>
          )}
          <div className="mt-2 flex gap-2">
            <Button size="sm" variant="secondary" onClick={locate} loading={busy && !coords}>Use my location</Button>
            {!manual && <Button size="sm" variant="ghost" onClick={() => setManual(true)}>Enter manually</Button>}
          </div>
        </div>
        <Button className="w-full" onClick={start} disabled={!subject || !coords?.latitude || !coords?.longitude} loading={busy && !!coords}>
          Start attendance session
        </Button>
      </div>
    </Card>
  )
}

function LiveSession({ id, onClosed }) {
  const [qr, setQr] = useState(null)
  const [left, setLeft] = useState(0)
  const [full, setFull] = useState(false)
  const [err, setErr] = useState('')
  const timer = useRef(null)

  const fetchQr = useCallback(async () => {
    try {
      const { data } = await api.get(`/attendance/sessions/${id}/qr/`)
      setQr(data)
      setLeft(Math.ceil(data.expires_in))
      clearTimeout(timer.current)
      timer.current = setTimeout(fetchQr, Math.max(500, data.expires_in * 1000 + 150))
    } catch (e) {
      setErr(errorMessage(e))
    }
  }, [id])

  useEffect(() => {
    fetchQr()
    return () => clearTimeout(timer.current)
  }, [fetchQr])
  useEffect(() => {
    const t = setInterval(() => setLeft((l) => Math.max(0, l - 1)), 1000)
    return () => clearInterval(t)
  }, [])

  const close = async () => {
    if (!confirm('Close this session? Students who have not checked in will be marked absent.')) return
    await api.post(`/attendance/sessions/${id}/close/`)
    onClosed()
  }

  return (
    <>
      <PageHeader title="Live attendance" subtitle="The QR code changes every few seconds, so photos of it stop working quickly."
        actions={<><Button variant="secondary" onClick={() => setFull(true)}>Full screen QR</Button><Button variant="danger" onClick={close}>Close session</Button></>} />
      <Alert>{err}</Alert>
      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="xl:col-span-2">
          <div className="flex flex-col items-center">
            {qr ? <QRCodeSVG value={qr.token} size={300} level="M" className="h-auto w-full max-w-[300px]" /> : <Loading />}
            <div className="mt-4 flex items-center gap-2 text-sm text-slate-500">
              <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-emerald-500" /> New code in {left}s
            </div>
          </div>
        </Card>
        <Card title="Checked in" className="xl:col-span-3">
          <Roster id={id} editable live />
        </Card>
      </div>
      {full && qr && (
        <div className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-white p-6" onClick={() => setFull(false)}>
          <QRCodeSVG value={qr.token} size={800} level="M" className="h-auto max-h-[80vh] w-auto max-w-full" />
          <p className="mt-4 text-lg text-zinc-600">Scan with the Department Portal app · new code in {left}s · click to exit</p>
        </div>
      )}
    </>
  )
}

function Roster({ id, editable, live }) {
  const { data, loading, reload } = useApi(`/attendance/sessions/${id}/live/`)
  useEffect(() => {
    if (!live) return
    const t = setInterval(reload, 3000)
    return () => clearInterval(t)
  }, [live, reload])

  const mark = async (student, status) => {
    await api.post(`/attendance/sessions/${id}/manual/`, { student, status })
    reload()
  }

  if (loading && !data) return <Loading />
  if (!data) return null
  return (
    <>
      <div className="mb-3 text-sm">
        <span className="text-2xl font-semibold text-emerald-600">{data.present}</span>
        <span className="text-slate-500"> / {data.total} present</span>
      </div>
      <div className="max-h-[28rem] overflow-y-auto">
        <Table
          rows={data.roster}
          rowKey={(r) => r.student}
          columns={[
            { label: 'Roll', key: 'roll_number', className: 'font-mono text-xs' },
            { label: 'Name', key: 'name' },
            { label: 'Status', render: (r) => r.status ? <Badge tone={r.status}>{r.status === 'PRESENT' ? 'Present' : 'Absent'}</Badge> : <span className="text-slate-400">—</span> },
            { label: 'How', render: (r) => <span className="text-xs text-slate-500">{r.method === 'QR' ? 'QR scan' : r.method === 'MANUAL' ? 'Manual' : ''}</span> },
            ...(editable ? [{
              label: '', className: 'text-right whitespace-nowrap', render: (r) => (
                <div className="inline-flex overflow-hidden rounded-md border border-slate-200">
                  {['PRESENT', 'ABSENT'].map((s) => (
                    <button key={s} onClick={() => mark(r.student, s)}
                      className={cx('px-2 py-0.5 text-xs', r.status === s ? (s === 'PRESENT' ? 'bg-emerald-600 text-white' : 'bg-rose-600 text-white') : 'bg-surface text-slate-600 hover:bg-slate-50')}>
                      {s === 'PRESENT' ? 'P' : 'A'}
                    </button>
                  ))}
                </div>
              ),
            }] : []),
          ]}
        />
      </div>
    </>
  )
}
