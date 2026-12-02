import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Alert, Card, Empty, Loading, PageHeader, Table, pct, useApi } from '../../components/ui'

export default function MyMarks() {
  const { data, loading, error } = useApi('/marks/')
  if (loading) return <Loading />
  if (error) return <Alert>{error}</Alert>

  const bySubject = {}
  for (const m of data) {
    const s = (bySubject[m.subject_code] ??= { subject: m.subject_code, got: 0, max: 0, rows: [] })
    s.got += Number(m.marks_obtained)
    s.max += Number(m.max_marks)
    s.rows.push(m)
  }
  const subjects = Object.values(bySubject).map((s) => ({ ...s, pct: s.max ? Math.round((1000 * s.got) / s.max) / 10 : null }))

  return (
    <>
      <PageHeader title="Internal marks" />
      {!data.length ? <Card><Empty>No marks have been entered yet.</Empty></Card> : (
        <div className="grid gap-6 xl:grid-cols-2">
          <Card title="Percentage by subject">
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={subjects} margin={{ left: -20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-slate-200)" />
                  <XAxis dataKey="subject" fontSize={11} />
                  <YAxis domain={[0, 100]} unit="%" fontSize={12} />
                  <Tooltip formatter={(v) => `${v}%`} />
                  <Bar dataKey="pct" fill="#6366f1" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card title="All assessments" padded={false}>
            <Table rows={data} columns={[
              { label: 'Subject', key: 'subject_code', className: 'font-medium' },
              { label: 'Assessment', key: 'assessment_name' },
              { label: 'Marks', render: (m) => <span className="tabular-nums">{Number(m.marks_obtained)} / {Number(m.max_marks)}</span> },
              { label: '%', render: (m) => pct((100 * m.marks_obtained) / m.max_marks) },
            ]} />
          </Card>
        </div>
      )}
    </>
  )
}
