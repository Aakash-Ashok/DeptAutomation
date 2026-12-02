import { DAYS, cx } from './ui'

const COLORS = [
  'bg-indigo-50 border-indigo-200 text-indigo-900', 'bg-emerald-50 border-emerald-200 text-emerald-900',
  'bg-amber-50 border-amber-200 text-amber-900', 'bg-sky-50 border-sky-200 text-sky-900',
  'bg-rose-50 border-rose-200 text-rose-900', 'bg-violet-50 border-violet-200 text-violet-900',
  'bg-teal-50 border-teal-200 text-teal-900', 'bg-orange-50 border-orange-200 text-orange-900',
]

/**
 * Weekly grid. entries: [{id, day, period, subject, subject_code, room_name, teacher_name, batch_name}]
 * show: which secondary labels to show ('teacher' | 'batch'). onCell(day, period, entriesInCell) makes cells clickable.
 */
export default function TimetableGrid({ entries, days = 5, periods = 6, show = ['teacher'], onCell, clashCells = new Set() }) {
  const bySlot = {}
  for (const e of entries) (bySlot[`${e.day}-${e.period}`] ??= []).push(e)
  const color = (subjectId) => COLORS[subjectId % COLORS.length]

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] table-fixed border-separate border-spacing-1 text-xs">
        <thead>
          <tr>
            <th className="w-14" />
            {Array.from({ length: periods }, (_, p) => (
              <th key={p} className="py-1 font-medium text-slate-500">P{p + 1}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: days }, (_, d) => (
            <tr key={d}>
              <td className="pr-1 text-right font-medium text-slate-500">{DAYS[d]}</td>
              {Array.from({ length: periods }, (_, p) => {
                const cell = bySlot[`${d}-${p}`] || []
                const clash = clashCells.has(`${d}-${p}`)
                return (
                  <td
                    key={p}
                    onClick={onCell ? () => onCell(d, p, cell) : undefined}
                    className={cx(
                      'h-16 rounded-md border align-top',
                      cell.length ? '' : 'border-dashed border-slate-200 bg-surface',
                      onCell && 'cursor-pointer hover:ring-2 hover:ring-indigo-200',
                      clash && 'ring-2 ring-rose-400',
                    )}
                  >
                    {cell.map((e) => (
                      <div key={e.id} className={cx('h-full rounded-md border p-1.5 leading-tight', color(e.subject))}>
                        <div className="font-semibold">{e.subject_code}</div>
                        {show.includes('batch') && <div className="truncate opacity-80">{e.batch_name}</div>}
                        {show.includes('teacher') && <div className="truncate opacity-80">{e.teacher_name}</div>}
                        {e.room_name && <div className="truncate opacity-60">{e.room_name}</div>}
                      </div>
                    ))}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
