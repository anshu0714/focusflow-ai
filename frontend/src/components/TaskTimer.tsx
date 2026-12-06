import { useEffect, useRef, useState } from 'react'
import { ApiError, api, type Task } from '../api'
import TaskTimeHistory from './TaskTimeHistory'

type Props = {
  task: Task
  onUpdated: (task: Task) => void
  onSessionExpired: () => void
}

function formatDuration(seconds: number) {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  return [hours, minutes, seconds % 60].map((value) => String(value).padStart(2, '0')).join(':')
}

export default function TaskTimer({ task, onUpdated, onSessionExpired }: Props) {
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
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <span className={`text-sm font-medium tabular-nums ${running ? 'text-teal-200' : 'text-slate-400'}`}>
          Tracked {formatDuration((task.tracked_seconds ?? 0) + elapsed)}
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
              className={`grid size-11 place-items-center p-0 ${running ? 'action-primary' : 'action-secondary'}`}>
              <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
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
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-red-300">{error}</p>}
      {message && <p role="status" className="sr-only">{message}</p>}
      {task.status === 'COMPLETED' && <p className="mt-2 text-sm text-slate-400">
        Estimated {task.estimated_minutes} min · {task.tracked_seconds ? `Recorded ${formatDuration(task.tracked_seconds)}` : 'No positive duration recorded'}
        {task.completed_at && ` · Completed ${new Date(task.completed_at).toLocaleString()}`}
      </p>}
      <button type="button" aria-expanded={historyOpen} onClick={() => setHistoryOpen(!historyOpen)}
        className="mt-2 action-secondary">{historyOpen ? 'Hide time history' : 'Time history'}</button>
      {historyOpen && <TaskTimeHistory task={task} onUpdated={onUpdated} onSessionExpired={onSessionExpired} />}
    </div>
  )
}
