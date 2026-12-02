import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { AnalyticsCharts } from './hod/Analytics'
import {
  Alert, AttendanceBar, Badge, Card, Empty, Loading, PageHeader, Stat, Table, fmtDate, pct, useApi,
} from '../components/ui'

function Announcements({ items }) {
  if (!items?.length) return <Empty>No announcements.</Empty>
  return (
    <ul className="divide-y divide-slate-100">
      {items.map((a) => (
        <li key={a.id} className="py-3">
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-900">{a.title}</span>
            {a.batch_name && <Badge tone="blue">{a.batch_name}</Badge>}
          </div>
          <p className="mt-0.5 line-clamp-2 text-sm text-slate-600">{a.body}</p>
          <p className="mt-0.5 text-xs text-slate-400">{a.author_name} · {fmtDate(a.created_at)}</p>
        </li>
      ))}
    </ul>
  )
}

function RiskStats({ risk }) {
  return (
    <>
      <Stat label="High risk" value={risk.HIGH} tone="red" />
      <Stat label="Medium risk" value={risk.MEDIUM} tone="amber" />
    </>
  )
}

function HODDashboard({ d }) {
  return (
    <>
      <PageHeader title={d.department} subtitle="Department overview" />
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Teachers" value={d.counts.teachers} />
        <Stat label="Students" value={d.counts.students} />
        <Stat label="Batches" value={d.counts.batches} hint={`${d.counts.subjects} subjects`} />
        <Stat label="Avg attendance" value={pct(d.avg_attendance)} tone={d.avg_attendance < 75 ? 'red' : 'green'} />
        <RiskStats risk={d.risk} />
      </div>
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2"><AnalyticsCharts compact /></div>
        <Card title="Announcements" actions={<Link to="/announcements" className="text-sm text-indigo-600">All</Link>}>
          <Announcements items={d.announcements} />
        </Card>
      </div>
    </>
  )
}

function TeacherDashboard({ d }) {
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Your classes at a glance" />
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Subjects" value={d.subjects.length} />
        <Stat label="Submissions to grade" value={d.pending_grading} tone={d.pending_grading ? 'amber' : undefined} />
        <RiskStats risk={d.risk} />
      </div>
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card title="My subjects" padded={false}>
            <Table
              rows={d.subjects}
              columns={[
                { label: 'Code', key: 'code', className: 'font-medium' },
                { label: 'Subject', key: 'name' },
                { label: 'Class', key: 'batch' },
                { label: 'Students', key: 'students' },
                { label: 'Avg attendance', render: (s) => <AttendanceBar value={s.avg_attendance} /> },
              ]}
            />
          </Card>
          <Card title="AI at-risk alerts" actions={<Link to="/risk" className="text-sm text-indigo-600">View all</Link>} padded={false}>
            <Table
              rows={d.at_risk}
              rowKey={(r) => `${r.student_id}-${r.subject_code}`}
              empty="No students flagged. Refresh predictions on the At-risk page."
              columns={[
                { label: 'Student', render: (r) => <><div className="font-medium">{r.name}</div><div className="text-xs text-slate-500">{r.roll_number}</div></> },
                { label: 'Subject', key: 'subject_code' },
                { label: 'Risk', render: (r) => <Badge tone={r.risk_level}>{r.risk_level}</Badge> },
                { label: 'Attendance', render: (r) => pct(r.attendance_pct) },
                { label: 'Marks', render: (r) => pct(r.marks_pct) },
                { label: 'Submissions', render: (r) => pct(r.submission_rate) },
              ]}
            />
          </Card>
        </div>
        <Card title="Announcements"><Announcements items={d.announcements} /></Card>
      </div>
    </>
  )
}

function StudentDashboard({ d }) {
  const low = d.subjects.filter((s) => s.attendance_pct !== null && s.attendance_pct < d.threshold)
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Your attendance, marks and deadlines"
        actions={<Link to="/scan" className="inline-flex h-9 items-center rounded-lg bg-slate-900 px-3.5 text-sm font-medium text-surface transition hover:bg-slate-700">Scan attendance QR</Link>} />
      {low.length > 0 && (
        <Alert kind="warn">
          Your attendance is below {d.threshold}% in {low.map((s) => s.subject_code).join(', ')}. Attend upcoming classes to stay eligible for exams.
        </Alert>
      )}
      {d.risk_level === 'HIGH' && (
        <Alert kind="warn">Our early-warning model suggests you may be falling behind. Talk to your teachers about a study plan.</Alert>
      )}
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card title="Subjects" padded={false}>
            <Table
              rows={d.subjects}
              rowKey={(r) => r.subject_id}
              columns={[
                { label: 'Subject', render: (s) => <><div className="font-medium">{s.subject_code}</div><div className="text-xs text-slate-500">{s.subject_name}</div></> },
                { label: 'Attendance', render: (s) => <AttendanceBar value={s.attendance_pct} threshold={d.threshold} /> },
                { label: 'Classes', render: (s) => `${s.attended}/${s.total_sessions}` },
                { label: 'Marks', render: (s) => pct(s.marks_pct) },
              ]}
            />
          </Card>
          <Card title="Upcoming assignments" actions={<Link to="/assignments" className="text-sm text-indigo-600">All</Link>} padded={false}>
            <Table
              rows={d.upcoming_assignments}
              empty="No upcoming deadlines."
              columns={[
                { label: 'Assignment', render: (a) => <><div className="font-medium">{a.title}</div><div className="text-xs text-slate-500">{a.subject_code}</div></> },
                { label: 'Due', render: (a) => fmtDate(a.due_date, true) },
                { label: 'Status', render: (a) => (a.submitted ? <Badge tone="LOW">Submitted</Badge> : <Badge tone="MEDIUM">Pending</Badge>) },
              ]}
            />
          </Card>
        </div>
        <div className="space-y-6">
          <Card title="Recent marks">
            {d.recent_marks.length ? (
              <ul className="space-y-2 text-sm">
                {d.recent_marks.map((m) => (
                  <li key={m.id} className="flex justify-between">
                    <span>{m.subject_code} · {m.assessment_name}</span>
                    <span className="font-medium tabular-nums">{Number(m.marks_obtained)}/{Number(m.max_marks)}</span>
                  </li>
                ))}
              </ul>
            ) : <Empty>No marks yet.</Empty>}
          </Card>
          <Card title="Announcements"><Announcements items={d.announcements} /></Card>
        </div>
      </div>
    </>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const { data, loading, error } = useApi('/dashboard/')
  if (loading) return <Loading />
  if (error) return <Alert>{error}</Alert>
  if (user.role === 'HOD') return <HODDashboard d={data} />
  if (user.role === 'TEACHER') return <TeacherDashboard d={data} />
  return <StudentDashboard d={data} />
}
