import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ApiError, api, type Task } from '../api'
import TaskTimeHistory from './TaskTimeHistory'
import { formatDuration } from '../duration'

type Props = {
  task: Task
  onUpdated: (task: Task) => void
  onSessionExpired: () => void
  children?: ReactNode
  actions?: ReactNode
}

export default function TaskTimer({ task, onUpdated, onSessionExpired, children, actions }: Props) {
  const [now, setNow] = useState(Date.now)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [hintDismissed, setHintDismissed] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const startRequest = useRef<string | null>(null)
  const running = Boolean(task.active_timer_id && task.active_timer_started_at)
  const actionLabel = running ? 'Stop timer' : 'Start timer'
  const elapsed = running
    ? Math.max(0, Math.floor((now - Date.parse(task.active_timer_started_at!)) / 1000))
    : 0

  useEffect(() => {
    if (!running) return
    const tick = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(tick)
  }, [running])

  async function toggle() {
    setError('')
    setMessage('')
    setPending(true)
    try {
      const entryId = task.active_timer_id ?? (startRequest.current ??= crypto.randomUUID())
      const updated = await api.tasks.timer(task.id, running ? 'stop' : 'start', entryId)
      startRequest.current = null
      setNow(Date.now())
      onUpdated(updated)
      setMessage(updated.active_timer_id ? 'Timer running.' : 'Timer stopped.')
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Unable to update the timer. Try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <div role="group" aria-label={`Controls for ${task.title}`} className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 xl:justify-end">
        <span className={`rounded-lg border border-slate-800 bg-slate-950/30 px-2 py-1 text-xs font-medium tabular-nums ${running ? 'text-teal-200' : 'text-slate-300'}`}>
          {task.status === 'COMPLETED' && !task.tracked_seconds
            ? 'No time recorded'
            : `Tracked ${formatDuration((task.tracked_seconds ?? 0) + elapsed)}`}
        </span>
        {running && <span className="flex items-center gap-1.5 text-xs font-medium text-teal-200">
          <span aria-hidden="true" className="size-1.5 rounded-full bg-teal-300 motion-safe:animate-pulse" />
          Running
        </span>}
        {(running || task.status !== 'COMPLETED') && (
          <div className="group/timer relative" onMouseLeave={() => setHintDismissed(false)}>
            <button type="button" disabled={pending} aria-busy={pending} onClick={() => void toggle()}
              aria-label={`${actionLabel} for ${task.title}`}
              onBlur={() => setHintDismissed(false)}
              onKeyDown={(event) => { if (event.key === 'Escape') setHintDismissed(true) }}
              className={`grid size-8 place-items-center rounded-lg border text-sm disabled:opacity-50 ${running ? 'border-teal-300/40 bg-teal-300/15 text-teal-200 hover:bg-teal-300/25' : 'border-slate-700 text-teal-200 hover:bg-slate-800'}`}>
              <svg aria-hidden="true" width="1em" height="1em" viewBox="0 0 24 24" fill="currentColor">
                {running ? <rect x="6" y="6" width="12" height="12" rx="2" /> : <path d="M8 5.5a1 1 0 0 0-1.5.86v11.28a1 1 0 0 0 1.5.86l9.5-5.64a1 1 0 0 0 0-1.72z" />}
              </svg>
            </button>
            {!hintDismissed && !pending && (
              <span aria-hidden="true" className="invisible absolute bottom-full left-1/2 z-10 -translate-x-1/2 pb-1 whitespace-nowrap opacity-0 group-focus-within/timer:visible group-focus-within/timer:opacity-100 group-hover/timer:visible group-hover/timer:opacity-100 motion-safe:transition-opacity">
                <span className="block rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-100 shadow-lg">{actionLabel}</span>
              </span>
            )}
          </div>
        )}
        {task.status === 'COMPLETED' && task.completed_at && (
          <time dateTime={task.completed_at} className="text-xs text-slate-400">
            Completed {new Date(task.completed_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}
          </time>
        )}
        {children}
        <div className="ml-auto flex shrink-0 items-center gap-1 xl:ml-0">
          <button type="button" aria-expanded={historyOpen}
            aria-label={historyOpen ? 'Hide time history' : 'Time history'}
            title={historyOpen ? 'Hide time history' : 'Time history'} onClick={() => setHistoryOpen(!historyOpen)}
            className={`task-action-icon ${historyOpen ? 'bg-teal-300/15 text-teal-200' : 'text-slate-300 hover:bg-slate-800'}`}>
            <svg aria-hidden="true" className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 12a9 9 0 1 1 2.6 6.4M3 12V6m0 6h6m3-4v5l3 2" />
            </svg>
          </button>
          {actions}
        </div>
      </div>
      {error && <p role="alert" className="col-span-full text-sm text-red-300">{error}</p>}
      {message && <p role="status" className="sr-only">{message}</p>}
      {historyOpen && <div className="col-span-full min-w-0">
        <TaskTimeHistory task={task} onUpdated={onUpdated} onSessionExpired={onSessionExpired} />
      </div>}
    </>
  )
}
