/* Small shared UI primitives. */
import { useCallback, useEffect, useState } from 'react'
import api, { errorMessage } from '../api'

export function cx(...c) {
  return c.filter(Boolean).join(' ')
}

/** Fetch JSON from the API; returns { data, loading, error, reload, setData }. */
export function useApi(url, { skip = false } = {}) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(!skip)
  const [error, setError] = useState(null)
  const reload = useCallback(async () => {
    if (!url) return
    setLoading(true)
    try {
      const res = await api.get(url)
      setData(res.data)
      setError(null)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setLoading(false)
    }
  }, [url])
  useEffect(() => {
    if (!skip) reload()
  }, [reload, skip])
  return { data, loading, error, reload, setData }
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-[1.75rem]">{title}</h1>
        {subtitle && <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ title, actions, children, className, padded = true }) {
  return (
    <section className={cx('rounded-xl border border-slate-200/80 bg-surface', className)}>
      {(title || actions) && (
        <header className="flex min-h-[3.25rem] items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {actions}
        </header>
      )}
      <div className={padded ? 'p-5' : ''}>{children}</div>
    </section>
  )
}

const BTN = {
  primary: 'bg-slate-900 text-surface hover:bg-slate-700 disabled:opacity-40',
  secondary: 'bg-surface text-slate-700 border border-slate-200 hover:bg-slate-50 hover:border-slate-300 disabled:text-slate-400',
  danger: 'bg-rose-600 text-white hover:bg-rose-500 disabled:opacity-40',
  ghost: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
  ai: 'bg-violet-600 text-white hover:bg-violet-500 disabled:opacity-40',
}

export function Button({ variant = 'primary', size = 'md', loading, className, children, ...props }) {
  return (
    <button
      className={cx(
        'inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition active:scale-[0.98] disabled:cursor-not-allowed disabled:active:scale-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/40',
        size === 'sm' ? 'h-7 px-2.5 text-xs' : 'h-9 px-3.5 text-sm',
        BTN[variant],
        className,
      )}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading && <Spinner className="h-3.5 w-3.5" />}
      {children}
    </button>
  )
}

export function Spinner({ className = 'h-5 w-5' }) {
  return <span className={cx('inline-block animate-spin rounded-full border-2 border-current border-r-transparent', className)} />
}

export function Loading({ label = 'Loading…' }) {
  return (
    <div className="flex items-center gap-2 py-10 text-sm text-slate-500 justify-center">
      <Spinner /> {label}
    </div>
  )
}

const AVATAR_SIZE = { sm: 'h-8 w-8 text-xs', md: 'h-9 w-9 text-sm', lg: 'h-24 w-24 text-2xl', xl: 'h-32 w-32 text-3xl' }

export function initials(name = '') {
  return name.split(' ').filter((w) => w && !w.endsWith('.')).map((w) => w[0]).slice(0, 2).join('').toUpperCase()
}

/** Round profile photo, falling back to the user's initials. */
export function Avatar({ name, src, size = 'md', className }) {
  const [broken, setBroken] = useState(false)
  useEffect(() => setBroken(false), [src])
  const cls = cx('shrink-0 rounded-full', AVATAR_SIZE[size], className)
  if (src && !broken) return <img src={src} alt={name || ''} onError={() => setBroken(true)} className={cx(cls, 'object-cover')} />
  return <div className={cx(cls, 'flex items-center justify-center bg-slate-100 font-medium text-slate-600 ring-1 ring-inset ring-slate-200')}>{initials(name)}</div>
}

export function Empty({ children }) {
  return <div className="px-4 py-12 text-center text-sm text-slate-400">{children}</div>
}

export function Alert({ kind = 'error', children, onClose }) {
  if (!children) return null
  const styles = {
    error: 'bg-rose-50 text-rose-800 border-rose-200/70',
    success: 'bg-emerald-50 text-emerald-800 border-emerald-200/70',
    info: 'bg-sky-50 text-sky-800 border-sky-200/70',
    warn: 'bg-amber-50 text-amber-900 border-amber-200/70',
  }
  return (
    <div className={cx('mb-5 flex items-start justify-between gap-3 rounded-lg border px-4 py-3 text-sm', styles[kind])}>
      <div>{children}</div>
      {onClose && <button onClick={onClose} className="opacity-60 hover:opacity-100">✕</button>}
    </div>
  )
}

export function AIDisclaimer({ className }) {
  return (
    <p className={cx('text-xs text-slate-500', className)}>
      ✦ AI-generated content can be wrong. Check it against your notes and with your teacher.
    </p>
  )
}

const BADGE = {
  HIGH: 'bg-rose-100 text-rose-700',
  MEDIUM: 'bg-amber-100 text-amber-800',
  LOW: 'bg-emerald-100 text-emerald-700',
  PRESENT: 'bg-emerald-100 text-emerald-700',
  ABSENT: 'bg-rose-100 text-rose-700',
  DRAFT: 'bg-slate-100 text-slate-600',
  PUBLISHED: 'bg-indigo-100 text-indigo-700',
  gray: 'bg-slate-100 text-slate-600',
  blue: 'bg-sky-100 text-sky-700',
  violet: 'bg-violet-100 text-violet-700',
}

export function Badge({ tone, children }) {
  return (
    <span className={cx('inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium', BADGE[tone] || BADGE.gray)}>
      {children}
    </span>
  )
}

export function Stat({ label, value, hint, tone }) {
  const color = { red: 'text-rose-600 dark:text-rose-400', green: 'text-emerald-600 dark:text-emerald-400', amber: 'text-amber-600 dark:text-amber-400' }[tone] || 'text-slate-900'
  return (
    <div className="rounded-xl border border-slate-200/80 bg-surface p-5">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      <div className={cx('mt-2 text-3xl font-semibold tracking-tight tabular-nums', color)}>{value ?? '—'}</div>
      {hint && <div className="mt-1 text-xs text-slate-400">{hint}</div>}
    </div>
  )
}

export function Modal({ open, title, onClose, children, wide }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && onClose?.()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-zinc-950/40 p-4 backdrop-blur-[2px] sm:p-12" onMouseDown={onClose}>
      <div
        className={cx('w-full rounded-2xl border border-slate-200 bg-surface shadow-2xl shadow-zinc-950/10', wide ? 'max-w-4xl' : 'max-w-lg')}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-6 pt-5">
          <h3 className="text-base font-semibold tracking-tight text-slate-900">{title}</h3>
          <button onClick={onClose} className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Close">✕</button>
        </div>
        <div className="px-6 pb-6 pt-4">{children}</div>
      </div>
    </div>
  )
}

export function Field({ label, hint, children, className }) {
  return (
    <label className={cx('block', className)}>
      <span className="mb-1.5 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-xs text-slate-400">{hint}</span>}
    </label>
  )
}

const INPUT = 'w-full rounded-lg border border-slate-200 bg-surface px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 transition hover:border-slate-300 focus:border-indigo-500 focus:outline-none focus:ring-4 focus:ring-indigo-500/10 disabled:bg-slate-50 disabled:text-slate-500'

export function Input(props) {
  return <input {...props} className={cx(INPUT, props.className)} />
}

export function Textarea(props) {
  return <textarea rows={4} {...props} className={cx(INPUT, props.className)} />
}

export function Select({ children, ...props }) {
  return (
    <select {...props} className={cx(INPUT, props.className)}>
      {children}
    </select>
  )
}

export function Table({ columns, rows, empty = 'Nothing here yet.', rowKey = (r) => r.id }) {
  if (!rows?.length) return <Empty>{empty}</Empty>
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
            {columns.map((c) => (
              <th key={c.key || c.label} className={cx('px-4 py-3 font-medium first:pl-5 last:pr-5', c.className)}>{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => (
            <tr key={rowKey(r)} className="transition-colors hover:bg-slate-50">
              {columns.map((c) => (
                <td key={c.key || c.label} className={cx('px-4 py-3 align-middle text-slate-700 first:pl-5 last:pr-5', c.className)}>
                  {c.render ? c.render(r) : r[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function pct(v) {
  return v === null || v === undefined ? '—' : `${Number(v).toFixed(1)}%`
}

export function fmtDate(d, withTime = false) {
  if (!d) return '—'
  const opts = withTime
    ? { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }
    : { day: 'numeric', month: 'short', year: 'numeric' }
  return new Date(d).toLocaleString(undefined, opts)
}

export function AttendanceBar({ value, threshold = 75 }) {
  if (value === null || value === undefined) return <span className="text-slate-400">—</span>
  const low = value < threshold
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-100">
        <div className={cx('h-full rounded-full', low ? 'bg-rose-500' : 'bg-emerald-500')} style={{ width: `${Math.min(100, value)}%` }} />
      </div>
      <span className={cx('tabular-nums text-xs', low && 'font-semibold text-rose-600')}>{pct(value)}</span>
    </div>
  )
}

/** Minimal, safe Markdown rendering (bold, italics, code, lists, headings, paragraphs). */
export function Markdown({ text }) {
  if (!text) return null
  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  const inline = (s) =>
    esc(s)
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[^*])\*(?!\s)(.+?)\*(?!\*)/g, '$1<em>$2</em>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
  const out = []
  let list = null
  for (const raw of text.split('\n')) {
    const line = raw.trimEnd()
    const ul = line.match(/^\s*[-*•]\s+(.*)/)
    const ol = line.match(/^\s*\d+[.)]\s+(.*)/)
    const h = line.match(/^(#{1,4})\s+(.*)/)
    if (ul || ol) {
      const type = ul ? 'ul' : 'ol'
      if (!list || list.type !== type) {
        if (list) out.push(`</${list.type}>`)
        list = { type }
        out.push(`<${type}>`)
      }
      out.push(`<li>${inline((ul || ol)[1])}</li>`)
      continue
    }
    if (list) {
      out.push(`</${list.type}>`)
      list = null
    }
    if (h) out.push(`<h3>${inline(h[2])}</h3>`)
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`)
  }
  if (list) out.push(`</${list.type}>`)
  return <div className="prose-sm text-sm leading-relaxed" dangerouslySetInnerHTML={{ __html: out.join('') }} />
}

export const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
