import { useEffect, useRef, useState } from 'react'
import api from '../api'
import { cx, fmtDate } from './ui'

const ICON = { LOW_ATTENDANCE: '⚠', MISSED_ASSIGNMENT: '⏰', HIGH_RISK: '❗', ANNOUNCEMENT: '📢', GRADE: '✔', ASSIGNMENT: '📝' }

export default function NotificationBell() {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const ref = useRef(null)

  const loadCount = () => api.get('/notifications/unread_count/').then((r) => setCount(r.data.count)).catch(() => {})
  useEffect(() => {
    loadCount()
    const t = setInterval(loadCount, 60000)
    return () => clearInterval(t)
  }, [])
  useEffect(() => {
    const onClick = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const toggle = async () => {
    if (!open) {
      const r = await api.get('/notifications/')
      setItems(r.data)
    }
    setOpen(!open)
  }
  const markAll = async () => {
    await api.post('/notifications/mark_all_read/')
    setItems(items.map((i) => ({ ...i, read: true })))
    setCount(0)
  }
  const markOne = async (n) => {
    if (n.read) return
    await api.patch(`/notifications/${n.id}/`, { read: true })
    setItems(items.map((i) => (i.id === n.id ? { ...i, read: true } : i)))
    setCount((c) => Math.max(0, c - 1))
  }

  return (
    <div className="relative" ref={ref}>
      <button onClick={toggle} className="relative rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900" aria-label="Notifications" title="Notifications">
        <svg className="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.73 21a2 2 0 0 1-3.46 0" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        {count > 0 && (
          <span className="absolute right-0.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-semibold text-white ring-2 ring-canvas">
            {count > 99 ? '99+' : count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[22rem] max-w-[calc(100vw-2rem)] rounded-xl border border-slate-200 bg-surface shadow-xl shadow-zinc-950/10">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
            <span className="text-sm font-semibold">Notifications</span>
            <button onClick={markAll} className="text-xs text-indigo-600 hover:underline">Mark all read</button>
          </div>
          <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto">
            {items.length === 0 && <li className="p-6 text-center text-sm text-slate-500">You're all caught up.</li>}
            {items.map((n) => (
              <li key={n.id} onClick={() => markOne(n)} className={cx('flex cursor-pointer gap-3 px-4 py-3 text-sm hover:bg-slate-50', !n.read && 'bg-indigo-50')}>
                <span className="mt-0.5 w-4 text-center">{ICON[n.type] || '•'}</span>
                <div className="min-w-0 flex-1">
                  <p className={cx('text-slate-700', !n.read && 'font-medium text-slate-900')}>{n.message}</p>
                  <p className="mt-0.5 text-xs text-slate-400">{fmtDate(n.created_at, true)}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
