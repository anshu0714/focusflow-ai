import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { ApiError, api, type Task, type TimeEntry } from '../api'

type Props = {
  task: Task
  onUpdated: (task: Task) => void
  onSessionExpired: () => void
}

export default function TaskTimeHistory({ task, onUpdated, onSessionExpired }: Props) {
  const [entries, setEntries] = useState<TimeEntry[]>([])
  const [page, setPage] = useState(0)
  const [version, reload] = useState(0)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [saveError, setSaveError] = useState('')
  const [message, setMessage] = useState('')
  const [editing, setEditing] = useState<TimeEntry | null>(null)
  const [seconds, setSeconds] = useState('')
  const [note, setNote] = useState('')
  const manualId = useRef<string | null>(null)
  const formId = useId()

  useEffect(() => {
    let current = true
    api.tasks.timeEntries(task.id, page * 20).then((result) => {
      if (current) { setEntries(result); setLoadError('') }
    }).catch((error: unknown) => {
      if (!current) return
      if (error instanceof ApiError && error.status === 401) onSessionExpired()
      else setLoadError(error instanceof Error ? error.message : 'Could not load time history.')
    }).finally(() => { if (current) setLoading(false) })
    return () => { current = false }
  }, [task.id, task.active_timer_id, page, version, onSessionExpired])

  function setEntry(entry: TimeEntry | null) {
    setEditing(entry)
    setSeconds(entry ? String(entry.corrected_seconds ?? entry.duration_seconds) : '')
    setNote(entry?.note ?? '')
    setSaveError('')
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const duration = Number(seconds)
    if (seconds === '' || !Number.isInteger(duration) || duration < (editing ? 0 : 1) || duration > 86400) {
      setSaveError('Enter a valid duration in whole seconds.')
      return
    }
    setSaving(true)
    setSaveError('')
    setMessage('')
    try {
      const updated = editing
        ? await api.tasks.correctTime(task.id, editing.id, duration, note)
        : await api.tasks.addTime(task.id, manualId.current ??= crypto.randomUUID(), duration, note)
      manualId.current = null
      onUpdated(updated)
      setMessage(editing ? 'Time entry updated.' : 'Time entry added.')
      if (!editing) setPage(0)
      setEntry(null)
      setLoading(true)
      reload((value) => value + 1)
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onSessionExpired()
      else setSaveError(error instanceof Error ? error.message : 'Could not save the time entry.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section aria-label={`Time history for ${task.title}`} className="mt-3 space-y-3 border-t border-slate-800 pt-3">
      {loading ? <p role="status">Loading time entries…</p> : loadError ? (
        <div><p role="alert">{loadError}</p><button type="button" className="action-secondary"
          onClick={() => { setLoading(true); reload((value) => value + 1) }}>Retry</button></div>
      ) : <>
        {!entries.length && <p>No time entries on this page.</p>}
        <ul className="space-y-2">
          {entries.map((entry) => <li key={entry.id} className="rounded-lg border border-slate-800 p-2 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{entry.source === 'MANUAL' ? 'Manual · Logged ' : 'Timed · Started '}{new Date(entry.started_at).toLocaleString()}
                {entry.duration_seconds === null ? ' · Running' : ` · ${entry.corrected_seconds ?? entry.duration_seconds} s`}
                {entry.corrected_seconds !== null && ` · Corrected (original ${entry.duration_seconds} s)`}
              </span>
              {entry.stopped_at && <button type="button" disabled={saving} className="action-secondary"
                onClick={() => setEntry(entry)}>Edit entry</button>}
            </div>
            {entry.note && <p className="mt-1 whitespace-pre-wrap break-words text-slate-300">{entry.note}</p>}
          </li>)}
        </ul>
        <div className="flex flex-wrap gap-2">
          {page > 0 && <button type="button" className="action-secondary"
            onClick={() => { setLoading(true); setPage(page - 1) }}>Previous page</button>}
          {entries.length === 20 && <button type="button" className="action-secondary"
            onClick={() => { setLoading(true); setPage(page + 1) }}>Next page</button>}
        </div>
      </>}
      <form onSubmit={(event) => void save(event)} className="space-y-2">
        <h4 className="font-medium">{editing ? 'Correct time entry' : 'Add missed time'}</h4>
        <fieldset disabled={saving} className="flex flex-col gap-2">
          <label htmlFor={`${formId}-duration`}>Duration (seconds)</label>
          <input id={`${formId}-duration`} type="number" required min={editing ? 0 : 1} max={86400}
            value={seconds} onChange={(event) => setSeconds(event.target.value)} className="rounded-lg border border-slate-600 bg-slate-950 p-2" />
          <label htmlFor={`${formId}-note`}>Note (optional)</label>
          <textarea id={`${formId}-note`} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)}
            className="rounded-lg border border-slate-600 bg-slate-950 p-2" />
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="action-primary">{saving ? 'Saving…' : editing ? 'Save correction' : 'Add time'}</button>
            {editing && <button type="button" className="action-secondary" onClick={() => setEntry(null)}>Cancel</button>}
          </div>
        </fieldset>
        {saveError && <p role="alert">{saveError}</p>}
        {message && <p role="status">{message}</p>}
      </form>
    </section>
  )
}
