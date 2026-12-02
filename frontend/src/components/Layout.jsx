import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  Award, BookOpen, CalendarDays, CalendarPlus, ChartColumn, ClipboardCheck, ClipboardList, Clock, FileQuestionMark,
  Layers, LayoutDashboard, LogOut, Megaphone, Menu, Moon, PenLine, QrCode, Sparkles, Sun, TriangleAlert, UserRound, Users, X,
} from 'lucide-react'
import api from '../api'
import { useAuth } from '../auth'
import { useTheme } from '../theme'
import { Avatar, cx } from './ui'
import NotificationBell from './NotificationBell'

// [section, [[path, label, Icon], ...]]
const NAV = {
  HOD: [
    ['Overview', [['/', 'Dashboard', LayoutDashboard], ['/analytics', 'Analytics', ChartColumn], ['/risk', 'At-risk Students', TriangleAlert]]],
    ['People', [['/teachers', 'Teachers', Users], ['/students', 'Students', UserRound]]],
    ['Academics', [['/classes', 'Classes & Subjects', Layers], ['/timetable', 'Timetable', CalendarDays], ['/timetable/create', 'Create Timetable', CalendarPlus]]],
    ['Communicate', [['/announcements', 'Announcements', Megaphone]]],
  ],
  TEACHER: [
    ['Overview', [['/', 'Dashboard', LayoutDashboard], ['/my-timetable', 'My Timetable', Clock], ['/risk', 'At-risk Alerts', TriangleAlert]]],
    ['Teaching', [['/students', 'My Students', UserRound], ['/attendance', 'Attendance', ClipboardCheck], ['/marks', 'Marks', PenLine]]],
    ['Content', [['/notes', 'Notes & Quizzes', BookOpen], ['/assignments', 'Assignments', ClipboardList], ['/question-papers', 'Question Papers', FileQuestionMark]]],
    ['Communicate', [['/announcements', 'Announcements', Megaphone]]],
  ],
  STUDENT: [
    ['Overview', [['/', 'Dashboard', LayoutDashboard], ['/my-timetable', 'Timetable', Clock]]],
    ['Attendance', [['/scan', 'Mark Attendance', QrCode], ['/my-attendance', 'My Attendance', ClipboardCheck]]],
    ['Learning', [['/my-marks', 'Marks', Award], ['/notes', 'Notes & Quizzes', BookOpen], ['/assignments', 'Assignments', ClipboardList], ['/assistant', 'Study Assistant', Sparkles]]],
    ['Communicate', [['/announcements', 'Announcements', Megaphone]]],
  ],
}

const ROLE_LABEL = { HOD: 'Head of Department', TEACHER: 'Teacher', STUDENT: 'Student' }
const EXACT = new Set(['/', '/timetable'])

function IconButton({ label, onClick, children, className }) {
  return (
    <button type="button" onClick={onClick} aria-label={label} title={label}
      className={cx('rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900', className)}>
      {children}
    </button>
  )
}

export function ThemeToggle({ className }) {
  const { theme, toggle } = useTheme()
  return (
    <IconButton label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={toggle} className={className}>
      {theme === 'dark' ? <Sun size={18} strokeWidth={1.75} /> : <Moon size={18} strokeWidth={1.75} />}
    </IconButton>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const [aiStatus, setAiStatus] = useState(null)

  useEffect(() => setOpen(false), [location.pathname])
  useEffect(() => {
    api.get('/ai/status/').then((r) => setAiStatus(r.data)).catch(() => {})
  }, [])

  const sections = NAV[user.role] || []
  const current = sections.flatMap(([, items]) => items)
    .filter(([to]) => (EXACT.has(to) ? location.pathname === to : location.pathname.startsWith(to)))
    .sort((a, b) => b[0].length - a[0].length)[0]
  const title = location.pathname === '/profile' ? 'My Profile' : current?.[1] || ''

  return (
    <div className="flex min-h-full">
      <aside
        className={cx(
          'fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200/70 bg-canvas transition-transform duration-200 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0',
          open ? 'translate-x-0 shadow-xl' : '-translate-x-full',
        )}
      >
        <div className="flex h-16 shrink-0 items-center gap-3 px-5">
          <img src="/favicon.svg" alt="" className="h-7 w-7" />
          <div className="min-w-0 leading-tight">
            <div className="text-sm font-semibold tracking-tight text-slate-900">Department Portal</div>
            <div className="truncate text-xs text-slate-500">{user.department?.name}</div>
          </div>
          <IconButton label="Close menu" onClick={() => setOpen(false)} className="ml-auto lg:hidden"><X size={18} /></IconButton>
        </div>

        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
          {sections.map(([section, items]) => (
            <div key={section}>
              <div className="mb-1.5 px-3 text-[11px] font-medium uppercase tracking-wider text-slate-400">{section}</div>
              <div className="space-y-0.5">
                {items.map(([to, label, Icon]) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={EXACT.has(to)}
                    className={({ isActive }) =>
                      cx(
                        'group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition',
                        isActive
                          ? 'bg-surface font-medium text-slate-900 shadow-[0_0_0_1px_var(--color-slate-200)]'
                          : 'text-slate-500 hover:bg-slate-100 hover:text-slate-900',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon size={17} strokeWidth={1.75} className={isActive ? 'text-indigo-600' : 'text-slate-400 group-hover:text-slate-600'} />
                        {label}
                      </>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}

          {aiStatus && !aiStatus.llm_configured && user.role !== 'STUDENT' && (
            <div className="mx-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-800">
              <div className="mb-1 flex items-center gap-1.5 font-medium"><Sparkles size={13} /> AI features are off</div>
              Add <code>ANTHROPIC_API_KEY</code> (or <code>LLM_PROVIDER=gemini</code> + <code>GEMINI_API_KEY</code>) to <code>backend/.env</code> to enable summaries,
              quizzes, grading help and question papers.
            </div>
          )}
        </nav>

        <div className="shrink-0 border-t border-slate-200/70 p-3">
          <div className="flex items-center gap-1">
            <NavLink
              to="/profile"
              className={({ isActive }) =>
                cx('flex min-w-0 flex-1 items-center gap-3 rounded-lg px-2 py-2 transition hover:bg-slate-100', isActive && 'bg-slate-100')
              }
            >
              <Avatar name={user.name} src={user.profile_photo} size="sm" />
              <div className="min-w-0 leading-tight">
                <div className="truncate text-sm font-medium text-slate-900">{user.name}</div>
                <div className="truncate text-xs text-slate-500">{ROLE_LABEL[user.role]}</div>
              </div>
            </NavLink>
            <IconButton label="Log out" onClick={logout}><LogOut size={17} strokeWidth={1.75} /></IconButton>
          </div>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-slate-950/30 backdrop-blur-[2px] lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-2 border-b border-slate-200/70 bg-canvas/80 px-4 backdrop-blur-md sm:px-8">
          <IconButton label="Open menu" onClick={() => setOpen(true)} className="-ml-2 lg:hidden"><Menu size={20} /></IconButton>
          <div className="truncate text-sm font-medium text-slate-500">{title}</div>
          <div className="flex-1" />
          <ThemeToggle />
          <NotificationBell />
          <Link to="/profile" className="ml-1 lg:hidden" aria-label="My profile">
            <Avatar name={user.name} src={user.profile_photo} size="sm" />
          </Link>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
