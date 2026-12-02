import { useState } from 'react'
import api, { errorMessage } from '../../api'
import { Alert, Button, Card, Field, Input, Loading, Modal, PageHeader, Select, Table, useApi } from '../../components/ui'

export default function Classes() {
  const batches = useApi('/batches/')
  const subjects = useApi('/subjects/')
  const teachers = useApi('/teachers/')
  const [batchForm, setBatchForm] = useState(null)
  const [subjectForm, setSubjectForm] = useState(null)
  const [err, setErr] = useState('')
  const [pageErr, setPageErr] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = (url, form, close, reload) => async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const body = { ...form }
      if (body.teacher === '') body.teacher = null
      if (form.id) await api.patch(`${url}${form.id}/`, body)
      else await api.post(url, body)
      close(null)
      reload()
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  const remove = async (url, label, reload) => {
    if (!confirm(`Delete ${label}? This also deletes related data.`)) return
    try {
      await api.delete(url)
      reload()
      subjects.reload()
    } catch (e2) {
      setPageErr(errorMessage(e2))
    }
  }

  const activeTeachers = (teachers.data || []).filter((t) => t.is_active)

  return (
    <>
      <PageHeader title="Classes & subjects" subtitle="Create batches and subjects, and assign subjects to teachers" />
      <Alert onClose={() => setPageErr('')}>{pageErr}</Alert>
      <div className="grid gap-6 xl:grid-cols-5">
        <Card title="Classes / batches" className="xl:col-span-2" padded={false}
          actions={<Button size="sm" onClick={() => { setErr(''); setBatchForm({ name: '', year: new Date().getFullYear(), semester: 1 }) }}>+ Add</Button>}>
          {batches.loading ? <Loading /> : (
            <Table rows={batches.data} columns={[
              { label: 'Name', key: 'name', className: 'font-medium' },
              { label: 'Year', key: 'year' },
              { label: 'Sem', key: 'semester' },
              { label: 'Students', key: 'student_count' },
              { label: '', className: 'text-right whitespace-nowrap', render: (b) => (
                <>
                  <Button size="sm" variant="ghost" onClick={() => { setErr(''); setBatchForm(b) }}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => remove(`/batches/${b.id}/`, b.name, batches.reload)}>Delete</Button>
                </>
              ) },
            ]} />
          )}
        </Card>
        <Card title="Subjects" className="xl:col-span-3" padded={false}
          actions={<Button size="sm" onClick={() => { setErr(''); setSubjectForm({ name: '', code: '', batch: batches.data?.[0]?.id || '', teacher: '', hours_per_week: 3 }) }}>+ Add</Button>}>
          {subjects.loading ? <Loading /> : (
            <Table rows={subjects.data} columns={[
              { label: 'Code', key: 'code', className: 'font-medium' },
              { label: 'Name', key: 'name' },
              { label: 'Class', key: 'batch_name' },
              { label: 'Teacher', render: (s) => s.teacher_name || <span className="text-amber-600">Unassigned</span> },
              { label: 'Hrs/wk', key: 'hours_per_week' },
              { label: '', className: 'text-right whitespace-nowrap', render: (s) => (
                <>
                  <Button size="sm" variant="ghost" onClick={() => { setErr(''); setSubjectForm({ ...s, teacher: s.teacher || '' }) }}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => remove(`/subjects/${s.id}/`, s.code, subjects.reload)}>Delete</Button>
                </>
              ) },
            ]} />
          )}
        </Card>
      </div>

      <Modal open={!!batchForm} title={batchForm?.id ? 'Edit class' : 'Add class'} onClose={() => setBatchForm(null)}>
        {batchForm && (
          <form onSubmit={submit('/batches/', batchForm, setBatchForm, batches.reload)} className="space-y-3">
            <Alert>{err}</Alert>
            <Field label="Name"><Input value={batchForm.name} onChange={(e) => setBatchForm({ ...batchForm, name: e.target.value })} placeholder="CSE 2025 - Sem 1" required /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Year"><Input type="number" value={batchForm.year} onChange={(e) => setBatchForm({ ...batchForm, year: e.target.value })} required /></Field>
              <Field label="Semester"><Input type="number" min={1} max={12} value={batchForm.semester} onChange={(e) => setBatchForm({ ...batchForm, semester: e.target.value })} required /></Field>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setBatchForm(null)}>Cancel</Button>
              <Button type="submit" loading={busy}>Save</Button>
            </div>
          </form>
        )}
      </Modal>

      <Modal open={!!subjectForm} title={subjectForm?.id ? 'Edit subject' : 'Add subject'} onClose={() => setSubjectForm(null)}>
        {subjectForm && (
          <form onSubmit={submit('/subjects/', subjectForm, setSubjectForm, subjects.reload)} className="space-y-3">
            <Alert>{err}</Alert>
            <div className="grid grid-cols-3 gap-3">
              <Field label="Code"><Input value={subjectForm.code} onChange={(e) => setSubjectForm({ ...subjectForm, code: e.target.value })} required /></Field>
              <Field label="Name" className="col-span-2"><Input value={subjectForm.name} onChange={(e) => setSubjectForm({ ...subjectForm, name: e.target.value })} required /></Field>
            </div>
            <Field label="Class">
              <Select value={subjectForm.batch} onChange={(e) => setSubjectForm({ ...subjectForm, batch: e.target.value })} required>
                <option value="">Choose…</option>
                {batches.data?.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </Select>
            </Field>
            <div className="grid grid-cols-3 gap-3">
              <Field label="Teacher" className="col-span-2">
                <Select value={subjectForm.teacher} onChange={(e) => setSubjectForm({ ...subjectForm, teacher: e.target.value })}>
                  <option value="">Unassigned</option>
                  {activeTeachers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                </Select>
              </Field>
              <Field label="Hours / week"><Input type="number" min={0} max={12} value={subjectForm.hours_per_week} onChange={(e) => setSubjectForm({ ...subjectForm, hours_per_week: e.target.value })} /></Field>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setSubjectForm(null)}>Cancel</Button>
              <Button type="submit" loading={busy}>Save</Button>
            </div>
          </form>
        )}
      </Modal>
    </>
  )
}
