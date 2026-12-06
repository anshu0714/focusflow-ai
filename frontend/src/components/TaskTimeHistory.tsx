import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { ApiError, api, type Task, type TimeEntry } from '../api'
import { durationParts, formatDuration } from '../duration'

const durationFields = ['Hours', 'Minutes', 'Seconds'] as const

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
  const [parts, setParts] = useState(['00', '00', '00'])
  const [note, setNote] = useState('')
  const manualId = useRef<string | null>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const history = useRef<HTMLElement>(null)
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
    setParts(durationParts(entry?.corrected_seconds ?? entry?.duration_seconds ?? 0)
      .map((part) => String(part).padStart(2, '0')))
    setNote(entry?.note ?? '')
    setSaveError('')
  }

  function openEditor(entry: TimeEntry | null) {
    setEntry(entry)
    setMessage('')
    dialog.current?.showModal()
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const [hours, minutes, seconds] = parts.map(Number)
    const duration = hours * 3600 + minutes * 60 + seconds
    if (parts.some((part) => !/^\d+$/.test(part)) || minutes > 59 || seconds > 59
      || duration < (editing ? 0 : 1) || duration > 86400) {
      setSaveError('Enter a duration of up to 24 hours, with minutes and seconds between 0 and 59.')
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
      dialog.current?.close()
      history.current?.focus()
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
    <div className="mt-2 overflow-hidden rounded-xl border border-slate-700 bg-[#0e1825]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-800/30 px-3 py-2">
        <h4 className="flex items-center gap-2 text-sm font-semibold">
          <svg aria-hidden="true" className="size-4 text-teal-200" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
          Time history
        </h4>
        <button type="button" className="rounded-lg border border-teal-300/30 px-2.5 py-1.5 text-xs font-medium text-teal-100 hover:bg-teal-300/10" onClick={() => openEditor(null)}>Add time</button>
      </div>
      <section ref={history} tabIndex={-1} aria-label={`Time history for ${task.title}`} className="px-3 py-2 text-sm">
        {loading ? <p role="status">Loading time entries…</p> : loadError ? (
          <div><p role="alert">{loadError}</p><button type="button" className="action-secondary"
            onClick={() => { setLoading(true); reload((value) => value + 1) }}>Retry</button></div>
        ) : <>
          {!entries.length && <p>No time entries on this page.</p>}
          <ul className="divide-y divide-slate-800">
            {entries.map((entry) => <li key={entry.id} className="py-2 text-sm">
              <div className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-x-2 gap-y-1 sm:grid-cols-[minmax(4rem,0.65fr)_minmax(8rem,1.2fr)_minmax(4rem,0.7fr)_minmax(0,1.5fr)_2rem]">
                <span><span className="inline-block rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-200">{entry.source === 'MANUAL' ? 'Manual' : 'Timed'}</span></span>
                <time dateTime={entry.started_at} className="col-span-full row-start-2 text-xs text-slate-400 sm:col-span-1 sm:row-start-auto">
                  {new Date(entry.started_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}
                </time>
                <span className="tabular-nums">{entry.duration_seconds === null ? 'Running' : formatDuration(entry.corrected_seconds ?? entry.duration_seconds)}
                  {entry.corrected_seconds !== null && <span className="block text-xs text-slate-400">Corrected (original {formatDuration(entry.duration_seconds ?? 0)})</span>}
                </span>
                <div className="col-span-full row-start-3 min-w-0 sm:col-span-1 sm:row-start-auto">
                  {entry.note ? (
                    <p title={entry.note} className="truncate text-sm text-slate-300">
                      <span className="mr-1 text-xs font-medium text-slate-400">Note:</span><span>{entry.note}</span>
                    </p>
                  ) : <span className="hidden text-xs text-slate-500 sm:inline">—</span>}
                </div>
                {entry.stopped_at && (
                  <button type="button" aria-label="Edit entry" title="Edit time entry"
                    className="grid size-8 place-items-center rounded-md text-slate-300 hover:bg-slate-800"
                    onClick={() => openEditor(entry)}>
                    <svg aria-hidden="true" width="1em" height="1em" viewBox="0 0 24 24" fill="none"
                      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                      <path d="m15 5 4 4M4 20l4-.8L20 7.2a2.8 2.8 0 0 0-4-4L4.8 15.9 4 20Z" />
                    </svg>
                  </button>
                )}
              </div>
            </li>)}
          </ul>
          <div className="flex flex-wrap gap-2">
            {page > 0 && <button type="button" className="action-secondary"
              onClick={() => { setLoading(true); setPage(page - 1) }}>Previous page</button>}
            {entries.length === 20 && <button type="button" className="action-secondary"
              onClick={() => { setLoading(true); setPage(page + 1) }}>Next page</button>}
          </div>
        </>}
      </section>
      {message && <p role="status" className="px-3 pb-2 text-sm text-teal-200">{message}</p>}
      <dialog ref={dialog} aria-labelledby={`${formId}-title`}
        onCancel={(event) => { if (saving) event.preventDefault() }}
        className="time-entry-dialog fixed inset-0 m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-lg overflow-y-auto rounded-2xl border border-slate-600 bg-[#121d2b] p-5 text-slate-100 shadow-2xl backdrop:bg-slate-950/75 backdrop:backdrop-blur-[2px] sm:p-6">
        <form onSubmit={(event) => void save(event)} className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <h4 id={`${formId}-title`} className="text-xl font-semibold">{editing ? 'Edit time entry' : 'Add missed time'}</h4>
            <button type="button" aria-label="Close dialog" disabled={saving} onClick={() => dialog.current?.close()}
              className="grid size-8 place-items-center rounded-lg text-lg text-slate-300 hover:bg-slate-800">×</button>
          </div>
        <fieldset disabled={saving} className="flex min-w-0 flex-col gap-4 text-sm">
            <div role="group" aria-label="Duration" className="grid grid-cols-3 gap-2 sm:gap-3">
              {durationFields.map((field, index) => (
                <label key={field} className="grid min-w-0 gap-2 text-xs font-medium text-slate-300">
                  <span>{field}</span>
                  <input type="number" inputMode="numeric" required min={0} max={index === 0 ? 24 : 59}
                    value={parts[index]} onChange={(event) => setParts((previous) => previous.map((part, partIndex) => partIndex === index ? event.target.value : part))}
                    className="block w-full min-w-0 rounded-xl border border-slate-600 bg-[#0b1420] p-2.5 text-center text-lg font-semibold tabular-nums text-slate-100" />
                </label>
              ))}
            </div>
            <div className="grid gap-2">
              <label htmlFor={`${formId}-note`} className="font-medium">Note (optional)</label>
              <textarea id={`${formId}-note`} rows={3} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)}
                className="min-w-0 rounded-lg border border-slate-600 bg-slate-950 p-2" />
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" className="action-secondary" onClick={() => dialog.current?.close()}>Cancel</button>
              <button type="submit" className="action-primary">{saving ? 'Saving…' : 'Save'}</button>
            </div>
          </fieldset>
          {saveError && <p role="alert">{saveError}</p>}
        </form>
      </dialog>
    </div>
  )
}
