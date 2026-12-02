import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis, ReferenceLine, Legend } from 'recharts'
import { Alert, Card, Loading, PageHeader, Stat, useApi } from '../../components/ui'

const RISK_COLORS = { LOW: '#10b981', MEDIUM: '#f59e0b', HIGH: '#e11d48' }

export function AnalyticsCharts({ compact = false }) {
  const { data, loading, error } = useApi('/analytics/')
  if (loading) return <Loading />
  if (error) return <Alert>{error}</Alert>

  const trend = data.attendance_trend.map((w) => ({
    week: new Date(w.week_start).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }),
    attendance: w.attendance_pct,
  }))
  const riskData = Object.entries(data.risk).map(([k, v]) => ({ name: k, value: v }))
  const pass = data.pass_rates.map((p) => ({ subject: p.subject_code, pass: p.pass_rate }))
  const subAtt = data.subject_attendance.map((s) => ({ subject: s.subject_code, attendance: s.attendance_pct }))

  return (
    <div className="grid gap-6 md:grid-cols-2">
      <Card title="Weekly attendance trend" className={compact ? 'md:col-span-2' : ''}>
        <div className="h-60">
          <ResponsiveContainer>
            <LineChart data={trend} margin={{ left: -20, right: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--color-slate-200)" />
              <XAxis dataKey="week" fontSize={12} />
              <YAxis domain={[0, 100]} fontSize={12} unit="%" />
              <Tooltip formatter={(v) => (v == null ? '—' : `${v}%`)} />
              <ReferenceLine y={75} stroke="#e11d48" strokeDasharray="4 4" label={{ value: '75%', fontSize: 11, fill: '#e11d48' }} />
              <Line type="monotone" dataKey="attendance" stroke="#6366f1" strokeWidth={2.5} dot={{ r: 3 }} connectNulls />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card title="Pass rate by subject (≥ 40% of internal marks)">
        <div className="h-60">
          <ResponsiveContainer>
            <BarChart data={pass} margin={{ left: -20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--color-slate-200)" />
              <XAxis dataKey="subject" fontSize={11} />
              <YAxis domain={[0, 100]} fontSize={12} unit="%" />
              <Tooltip formatter={(v) => `${v}%`} />
              <Bar dataKey="pass" fill="#6366f1" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card title="At-risk students (AI prediction)">
        <div className="h-60">
          <ResponsiveContainer>
            <PieChart>
              <Pie data={riskData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={85} paddingAngle={2}>
                {riskData.map((d) => <Cell key={d.name} fill={RISK_COLORS[d.name]} />)}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </Card>
      {!compact && (
        <Card title="Attendance by subject">
          <div className="h-60">
            <ResponsiveContainer>
              <BarChart data={subAtt} margin={{ left: -20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-slate-200)" />
                <XAxis dataKey="subject" fontSize={11} />
                <YAxis domain={[0, 100]} fontSize={12} unit="%" />
                <Tooltip formatter={(v) => `${v}%`} />
                <ReferenceLine y={75} stroke="#e11d48" strokeDasharray="4 4" />
                <Bar dataKey="attendance" radius={[4, 4, 0, 0]}>
                  {subAtt.map((s) => <Cell key={s.subject} fill={s.attendance < 75 ? '#e11d48' : '#10b981'} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}
      {!compact && (
        <div className="grid grid-cols-2 gap-4 md:col-span-2 md:grid-cols-4">
          <Stat label="Students below 75%" value={data.low_attendance_count} hint="in at least one subject" tone="red" />
          <Stat label="High risk" value={data.risk.HIGH} tone="red" />
          <Stat label="Medium risk" value={data.risk.MEDIUM} tone="amber" />
          <Stat label="Low risk" value={data.risk.LOW} tone="green" />
        </div>
      )}
    </div>
  )
}

export default function Analytics() {
  return (
    <>
      <PageHeader title="Department analytics" subtitle="Attendance trends, pass rates and AI risk predictions" />
      <AnalyticsCharts />
    </>
  )
}
