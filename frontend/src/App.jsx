import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Teachers from './pages/hod/Teachers'
import Classes from './pages/hod/Classes'
import TimetableView from './pages/hod/TimetableView'
import TimetableCreate from './pages/hod/TimetableCreate'
import Analytics from './pages/hod/Analytics'
import Students from './pages/Students'
import Risk from './pages/Risk'
import Announcements from './pages/Announcements'
import Attendance from './pages/teacher/Attendance'
import Marks from './pages/teacher/Marks'
import QuestionPapers from './pages/teacher/QuestionPapers'
import Notes from './pages/Notes'
import Assignments from './pages/Assignments'
import MyTimetable from './pages/MyTimetable'
import Scan from './pages/student/Scan'
import MyAttendance from './pages/student/MyAttendance'
import MyMarks from './pages/student/MyMarks'
import Assistant from './pages/student/Assistant'
import Profile from './pages/Profile'

function Guard({ roles, children }) {
  const { user } = useAuth()
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />
  return children
}

export default function App() {
  const { user, loading } = useAuth()
  if (loading) return <Loading />
  if (!user) {
    return (
      <Routes>
        <Route path="*" element={<Login />} />
      </Routes>
    )
  }
  const HOD = ['HOD'], T = ['TEACHER'], S = ['STUDENT'], STAFF = ['HOD', 'TEACHER']
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="teachers" element={<Guard roles={HOD}><Teachers /></Guard>} />
        <Route path="classes" element={<Guard roles={HOD}><Classes /></Guard>} />
        <Route path="timetable" element={<Guard roles={HOD}><TimetableView /></Guard>} />
        <Route path="timetable/create" element={<Guard roles={HOD}><TimetableCreate /></Guard>} />
        <Route path="timetable/create/:id" element={<Guard roles={HOD}><TimetableCreate /></Guard>} />
        <Route path="analytics" element={<Guard roles={HOD}><Analytics /></Guard>} />
        <Route path="students" element={<Guard roles={STAFF}><Students /></Guard>} />
        <Route path="risk" element={<Guard roles={STAFF}><Risk /></Guard>} />
        <Route path="attendance" element={<Guard roles={T}><Attendance /></Guard>} />
        <Route path="marks" element={<Guard roles={T}><Marks /></Guard>} />
        <Route path="question-papers" element={<Guard roles={T}><QuestionPapers /></Guard>} />
        <Route path="notes" element={<Notes />} />
        <Route path="assignments" element={<Assignments />} />
        <Route path="announcements" element={<Announcements />} />
        <Route path="my-timetable" element={<MyTimetable />} />
        <Route path="scan" element={<Guard roles={S}><Scan /></Guard>} />
        <Route path="my-attendance" element={<Guard roles={S}><MyAttendance /></Guard>} />
        <Route path="my-marks" element={<Guard roles={S}><MyMarks /></Guard>} />
        <Route path="assistant" element={<Guard roles={S}><Assistant /></Guard>} />
        <Route path="profile" element={<Profile />} />
        <Route path="login" element={<Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
