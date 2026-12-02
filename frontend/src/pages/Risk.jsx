import { useState } from 'react'
import api, { errorMessage } from '../api'
import { useAuth } from '../auth'
import { Alert, Badge, Button, Card, Loading, PageHeader, Select, Table, fmtDate, pct, useApi } from '../components/ui'

export default function Risk() {
  const { user } = useAuth()
  const [scope, setScope] = useState(user.role === 'TEACHER' ? 'subject' : 'overall')
  const [level, setLevel] = useState('')
  const { data, loading, error, reload } = useApi(`/ai/risk/?scope=${scope}${level ? `&level=${level}` : ''}`)
  const status = useApi('/ai/status/')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState({})

  const refresh = async () => {
    setBusy(true)
    try {
      const { data: r } = await api.post('/ai/risk/refresh/')
      setMsg({ kind: 'success', text: `Updated predictions for ${r.students} students. ${r.alerts_sent} new high-risk alert(s) sent.` })
      reload()
    } catch (e) {
      setMsg({ kind: 'error', text: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }

  const metrics = status.data?.risk_model_metrics
  return (
    <>
      <PageHeader
        title="At-risk students"
        subtitle="A machine-learning model estimates each student's chance of failing from attendance, internal marks and assignment submissions."
        actions={<Button variant="ai" onClick={refresh} loading={busy}>✦ Refresh predictions</Button>}
      />
      <Alert kind={msg.kind} onClose={() => setMsg({})}>{msg.text}</Alert>
      <Alert>{error}</Alert>
      <Card padded={false}>
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-4">
          <Select value={scope} onChange={(e) => setScope(e.target.value)} className="w-auto">
            <option value="overall">Overall (per student)</option>
            <option value="subject">Per subject</option>
          </Select>
          <Select value={level} onChange={(e) => setLevel(e.target.value)} className="w-auto">
            <option value="">All risk levels</option>
            <option value="HIGH">High</option>
            <option value="MEDIUM">Medium</option>
            <option value="LOW">Low</option>
          </Select>
          {metrics && (
            <span className="text-xs text-slate-500">
              Model: random forest · test accuracy {(metrics.accuracy * 100).toFixed(0)}% · ROC-AUC {metrics.roc_auc} (trained on synthetic data)
            </span>
          )}
        </div>
        {loading ? <Loading /> : (
          <Table
            rows={data}
            empty="No predictions yet. Click “Refresh predictions”."
            columns={[
              { label: 'Student', render: (r) => <><div className="font-medium">{r.name}</div><div className="text-xs text-slate-500">{r.roll_number} · {r.batch}</div></> },
              ...(scope === 'subject' ? [{ label: 'Subject', key: 'subject_code' }] : []),
              { label: 'Risk', render: (r) => <Badge tone={r.risk_level}>{r.risk_level}</Badge> },
              { label: 'Score', render: (r) => <span className="tabular-nums">{(r.score * 100).toFixed(0)}%</span> },
              { label: 'Attendance', render: (r) => <span className={r.attendance_pct < 75 ? 'font-medium text-rose-600' : ''}>{pct(r.attendance_pct)}</span> },
              { label: 'Marks', render: (r) => pct(r.marks_pct) },
              { label: 'Submissions', render: (r) => pct(r.submission_rate) },
              { label: 'Updated', render: (r) => <span className="text-xs text-slate-500">{fmtDate(r.generated_at)}</span> },
            ]}
          />
        )}
      </Card>
      <p className="mt-3 text-xs text-slate-500">
        Predictions are a prompt to check in with a student, not a verdict. Missing data (e.g. no marks yet) is treated as neutral.
      </p>
    </>
  )
}
