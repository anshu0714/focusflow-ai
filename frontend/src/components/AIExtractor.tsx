import { useId, useRef, useState, type FormEvent } from 'react'
import { meaningfulNote, meaningfulText } from '../validation'
import { ApiError, api, type AISuggestion, type Task, type TaskPriority } from '../api'

type Draft = AISuggestion & { decision: 'pending' | 'accepted' | 'rejected'; selected: boolean }
type Props = { onTaskSaved: (task: Task) => void; onSessionExpired: () => void }

const icons = {
  sparkle: 'M12 2c0 6-4 10-10 10 6 0 10 4 10 10 0-6 4-10 10-10-6 0-10-4-10-10Z',
  edit: 'm15 5 4 4M4 20l4-.8L20 7.2a2.8 2.8 0 0 0-4-4L4.8 15.9 4 20Z',
  trash: 'M4 7h16m-10 4v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3',
  layers: 'm12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5',
  check: 'm4 12 5 5L20 6',
}

function Icon({ name, className = 'size-5' }: { name: keyof typeof icons; className?: string }) {
  return <svg aria-hidden="true" className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]} /></svg>
}

function toLocalInput(iso: string | null) {
  if (!iso) return ''
  const date = new Date(iso)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

export default function AIExtractor({ onTaskSaved, onSessionExpired }: Props) {
  const [note, setNote] = useState('')
  const [suggestions, setSuggestions] = useState<Draft[]>([])
  const [editing, setEditing] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [extracted, setExtracted] = useState(false)
  const [usedFallback, setUsedFallback] = useState(false)
  const [error, setError] = useState('')
  const operation = useRef(false)
  const noteId = useId()
  const selected = suggestions.filter((item) => item.decision === 'pending' && item.selected)
  const pending = suggestions.filter((item) => item.decision === 'pending')
  const allSelected = pending.length > 0 && pending.length === selected.length
  const busy = loading || saving

  function handleError(caught: unknown, fallback: string) {
    if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
    else setError(caught instanceof Error ? caught.message : fallback)
  }

  async function extract(event: FormEvent) {
    event.preventDefault()
    if (operation.current) return
    setError('')
    if (!note.trim()) return setError('Enter a note to extract tasks.')
    if (!meaningfulNote(note)) return setError('Enter a meaningful note describing tasks or actions.')
    if (note.length > 5000) return setError('Notes must be 5,000 characters or fewer.')
    operation.current = true
    setLoading(true)
    setUsedFallback(false)
    try {
      const result = await api.ai.extractTasks(note.trim())
      setSuggestions(result.suggestions.map((item) => ({ ...item, decision: 'pending', selected: false })))
      setEditing(null)
      setExtracted(true)
      setUsedFallback(result.provider === 'groq')
    } catch (caught) {
      handleError(caught, 'AI extraction is unavailable. You can still add tasks manually.')
    } finally {
      operation.current = false
      setLoading(false)
    }
  }

  function update(id: string, changes: Partial<Draft>) {
    setSuggestions((current) => current.map((item) => item.id === id ? { ...item, ...changes } : item))
  }

  async function createSelected() {
    if (operation.current || selected.length === 0) return
    setError('')
    const invalid = selected.find((item) => !meaningfulText(item.title) || !Number.isInteger(item.estimated_minutes)
      || item.estimated_minutes < 1 || item.estimated_minutes > 1440)
    if (invalid) {
      setEditing(invalid.id)
      setError('Each selected suggestion needs a meaningful title and an estimate between 1 and 1,440 minutes.')
      return
    }
    operation.current = true
    setSaving(true)
    let savedCount = 0
    try {
      for (const item of selected) {
        const task = await api.tasks.create({
          title: item.title.trim(),
          description: item.description?.trim() || null,
          due_at: item.due_at,
          estimated_minutes: item.estimated_minutes,
          priority: item.priority,
          status: 'TODO',
        })
        update(item.id, { selected: false, decision: 'accepted' })
        onTaskSaved(task)
        savedCount++
      }
    } catch (caught) {
      if (savedCount && !(caught instanceof ApiError && caught.status === 401)) {
        setError(`Saved ${savedCount} of ${selected.length} selected tasks. The rest remain selected for review or retry. ${caught instanceof Error ? caught.message : ''}`.trim())
      } else {
        handleError(caught, 'Unable to save selected suggestions.')
      }
    } finally {
      operation.current = false
      setSaving(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start gap-3 sm:items-center sm:gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-teal-300/15 text-teal-200 sm:size-13"><Icon name="sparkle" className="size-6" /></span>
        <div>
          <h1 id="notes-title" className="text-3xl font-semibold tracking-tight sm:text-4xl">AI Notes</h1>
          <p className="mt-1 text-sm text-slate-400 sm:text-base">Turn notes and ideas into tasks you can review.</p>
        </div>
      </div>

      <form aria-label="Task extraction" onSubmit={extract} className="focus-surface space-y-3 rounded-2xl p-4 sm:p-5">
        <label htmlFor={noteId} className="flex items-center gap-2 font-semibold"><Icon name="edit" /> Add your note</label>
        <textarea id={noteId} aria-label="Natural-language note" maxLength={5000} rows={5} value={note}
          onChange={(event) => setNote(event.target.value)} placeholder="Example: Draft the report, prepare presentation slides, and review the authentication module."
          className="block w-full resize-y rounded-xl border border-slate-700 bg-[#0b1422] px-3 py-3 text-sm text-slate-100 placeholder:text-slate-500 sm:text-base" />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs tabular-nums text-slate-400">{note.length} / 5000 characters</span>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy || !note} onClick={() => { setNote(''); setError('') }} className="action-secondary">Clear</button>
            <button disabled={busy} className="inline-flex items-center gap-2 rounded-xl border border-indigo-300/35 bg-indigo-400/15 px-4 py-2.5 text-sm font-semibold text-indigo-100 hover:bg-indigo-400/25 disabled:opacity-50"><Icon name="sparkle" className="size-4" />{loading ? 'Extracting…' : 'Extract task suggestions'}</button>
          </div>
        </div>
      </form>
      {error && <p role="alert" className="rounded-xl border border-red-800 bg-red-950/60 p-3 text-sm text-red-200">{error}</p>}
      {usedFallback && <p role="status" className="text-sm text-slate-400">AI Notes used the backup provider successfully.</p>}
      {loading && <p role="status" className="sr-only">Extracting task suggestions.</p>}
      {extracted && !suggestions.length && <p role="status" className="focus-surface rounded-xl p-4 text-sm text-slate-400">No tasks found. Try adding more detail to your note.</p>}
      {suggestions.length > 0 && (
        <section aria-label="AI task suggestions" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-teal-300/15 text-teal-200"><Icon name="layers" /></span>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-xl font-semibold tracking-tight">Task suggestions</h2>
                  <span className="rounded-full bg-teal-300/10 px-2.5 py-0.5 text-xs text-teal-200">{pending.length} pending</span>
                </div>
                <p className="mt-0.5 text-sm text-slate-400">Review and select the tasks you want to create.</p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm text-slate-300">
                <input type="checkbox" checked={allSelected} disabled={busy || !pending.length}
                  ref={(input) => { if (input) input.indeterminate = selected.length > 0 && !allSelected }}
                  onChange={(event) => {
                    const checked = event.target.checked
                    setSuggestions((current) => current.map((item) => item.decision === 'pending' ? { ...item, selected: checked } : item))
                  }} className="size-4 accent-teal-300" />
                Select all
              </label>
              <button type="button" disabled={busy || !selected.length} onClick={() => void createSelected()}
                className="action-primary inline-flex items-center gap-2"><Icon name="check" className="size-4" />{saving ? 'Creating…' : `Create selected (${selected.length})`}</button>
            </div>
          </div>

          {suggestions.map((item, index) => {
            const label = `Suggestion ${index + 1}`
            return (
              <article key={item.id} className="focus-surface rounded-xl px-3 py-3 sm:px-4">
                <div className="grid gap-3 xl:grid-cols-[minmax(13rem,1.2fr)_minmax(0,2fr)_auto] xl:items-end">
                  <div className="flex min-h-10 min-w-0 items-center gap-3">
                    {item.decision === 'pending' && <input type="checkbox" aria-label={`Select suggestion ${index + 1}`}
                      checked={item.selected} disabled={busy} onChange={(event) => update(item.id, { selected: event.target.checked })}
                      className="size-4 shrink-0 accent-teal-300" />}
                    <div className="min-w-0">
                      <h3 className="break-words font-semibold">{item.title || 'Untitled suggestion'}</h3>
                      {item.description && <p className="mt-0.5 break-words text-sm text-slate-400">{item.description}</p>}
                    </div>
                  </div>
                  {item.decision === 'pending' ? <>
                    <fieldset disabled={busy} className="grid min-w-0 gap-2 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)]">
                      <label className="task-dialog-field text-xs">Due date and time
                        <input aria-label={`${label} due date`} type="datetime-local" value={toLocalInput(item.due_at)}
                          onChange={(event) => update(item.id, { due_at: event.target.value ? new Date(event.target.value).toISOString() : null })} />
                      </label>
                      <label className="task-dialog-field text-xs">Est. minutes
                        <input aria-label={`${label} estimated minutes`} type="number" min={1} max={1440}
                          value={item.estimated_minutes || ''} onChange={(event) => update(item.id, { estimated_minutes: Number(event.target.value) })} />
                      </label>
                      <label className="task-dialog-field text-xs">Priority
                        <select aria-label={`${label} priority`} value={item.priority}
                          onChange={(event) => update(item.id, { priority: event.target.value as TaskPriority })}>
                          <option value="LOW">Low</option><option value="MEDIUM">Medium</option><option value="HIGH">High</option>
                        </select>
                      </label>
                    </fieldset>
                    <div className="flex min-h-10 items-center justify-end gap-1.5">
                      <button type="button" aria-label={`Edit suggestion ${index + 1}`} title="Edit suggestion" aria-expanded={editing === item.id}
                        disabled={busy} onClick={() => setEditing(editing === item.id ? null : item.id)}
                        className={`grid size-9 place-items-center rounded-lg border border-sky-400/20 text-sky-200 hover:bg-sky-400/20 disabled:opacity-50 ${editing === item.id ? 'bg-sky-400/20' : 'bg-sky-400/5'}`}><Icon name="edit" /></button>
                      <button type="button" aria-label={`Reject suggestion ${index + 1}`} title="Reject suggestion" disabled={busy}
                        onClick={() => update(item.id, { decision: 'rejected', selected: false })}
                        className="grid size-9 place-items-center rounded-lg border border-rose-400/20 bg-rose-400/5 text-rose-300 hover:bg-rose-400/20 disabled:opacity-50"><Icon name="trash" /></button>
                    </div>
                  </> : <p role="status" className={item.decision === 'accepted' ? 'text-sm text-emerald-300' : 'text-sm text-slate-400'}>
                    {item.decision === 'accepted' ? 'Accepted and saved as a task.' : 'Rejected. This suggestion was not saved.'}
                  </p>}
                </div>
                {editing === item.id && item.decision === 'pending' && (
                  <fieldset disabled={busy} className="mt-3 grid items-start gap-3 rounded-xl border border-sky-400/15 bg-slate-950/25 p-3 sm:grid-cols-2">
                    <label className="task-dialog-field">Title<input className="h-10" aria-label={`${label} title`} value={item.title} maxLength={200}
                      onChange={(event) => update(item.id, { title: event.target.value })} /></label>
                    <label className="task-dialog-field">Description<textarea className="h-10 resize-y" aria-label={`${label} description`} value={item.description ?? ''} rows={1} maxLength={2000}
                      onChange={(event) => update(item.id, { description: event.target.value || null })} /></label>
                    <p className="text-sm text-slate-400 sm:col-span-2">AI priority rationale: {item.priority_explanation}
                      {item.confidence !== null && ` · Model confidence ${Math.round(item.confidence * 100)}%`}
                    </p>
                  </fieldset>
                )}
              </article>
            )
          })}
        </section>
      )}
    </div>
  )
}
