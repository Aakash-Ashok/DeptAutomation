import { Alert, AttendanceBar, Badge, Card, Loading, PageHeader, Stat, Table, fmtDate, useApi } from '../../components/ui'

export default function MyAttendance() {
  const { data, loading, error } = useApi('/attendance/my/')
  if (loading) return <Loading />
  if (error) return <Alert>{error}</Alert>
  const totals = data.subjects.reduce((a, s) => ({ att: a.att + s.attended, tot: a.tot + s.total_sessions }), { att: 0, tot: 0 })
  const overall = totals.tot ? (100 * totals.att) / totals.tot : null
  const low = data.subjects.filter((s) => s.attendance_pct !== null && s.attendance_pct < data.threshold)

  const needed = (s) => {
    // classes in a row needed to get back to the threshold
    if (s.attendance_pct === null || s.attendance_pct >= data.threshold) return null
    const t = data.threshold / 100
    return Math.ceil((t * s.total_sessions - s.attended) / (1 - t))
  }

  return (
    <>
      <PageHeader title="My attendance" subtitle={`Minimum required: ${data.threshold}% in every subject`} />
      {low.length > 0 && <Alert kind="warn">You are below {data.threshold}% in {low.map((s) => s.subject_code).join(', ')}.</Alert>}
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3">
        <Stat label="Overall" value={overall === null ? '—' : `${overall.toFixed(1)}%`} tone={overall !== null && overall < data.threshold ? 'red' : 'green'} />
        <Stat label="Classes attended" value={`${totals.att} / ${totals.tot}`} />
        <Stat label="Subjects below threshold" value={low.length} tone={low.length ? 'red' : undefined} />
      </div>
      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="By subject" padded={false} className="xl:col-span-2">
          <Table rows={data.subjects} rowKey={(s) => s.subject_id} columns={[
            { label: 'Subject', render: (s) => <><div className="font-medium">{s.subject_code}</div><div className="text-xs text-slate-500">{s.subject_name}</div></> },
            { label: 'Attendance', render: (s) => <AttendanceBar value={s.attendance_pct} threshold={data.threshold} /> },
            { label: 'Attended', render: (s) => `${s.attended} / ${s.total_sessions}` },
            { label: 'To recover', render: (s) => needed(s) ? <span className="text-xs text-rose-600">attend next {needed(s)} classes</span> : <span className="text-xs text-slate-400">—</span> },
          ]} />
        </Card>
        <Card title="Recent classes" padded={false}>
          <Table rows={data.recent} rowKey={(r) => `${r.subject_code}-${r.date}`} columns={[
            { label: 'Date', render: (r) => fmtDate(r.date, true) },
            { label: 'Subject', key: 'subject_code' },
            { label: '', render: (r) => <Badge tone={r.status}>{r.status === 'PRESENT' ? 'Present' : 'Absent'}</Badge> },
          ]} />
        </Card>
      </div>
    </>
  )
}
