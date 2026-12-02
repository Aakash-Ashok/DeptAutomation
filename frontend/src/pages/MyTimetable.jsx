import { useAuth } from '../auth'
import TimetableGrid from '../components/TimetableGrid'
import { Alert, Card, Empty, Loading, PageHeader, useApi } from '../components/ui'

export default function MyTimetable() {
  const { user } = useAuth()
  const { data, loading, error } = useApi('/my-timetable/')
  if (loading) return <Loading />
  return (
    <>
      <PageHeader title={user.role === 'TEACHER' ? 'My timetable' : 'Class timetable'} subtitle={data?.timetable?.name} />
      <Alert>{error}</Alert>
      <Card>
        {!data?.timetable ? (
          <Empty>The timetable has not been published yet.</Empty>
        ) : (
          <TimetableGrid
            entries={data.entries}
            days={data.timetable.days}
            periods={data.timetable.periods_per_day}
            show={user.role === 'TEACHER' ? ['batch'] : ['teacher']}
          />
        )}
      </Card>
    </>
  )
}
