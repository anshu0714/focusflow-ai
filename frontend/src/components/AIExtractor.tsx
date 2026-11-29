import { FormEvent, useState } from 'react'
import { ApiError, api, type AISuggestion, type Task, type TaskPriority } from '../api'

type ReviewedSuggestion = AISuggestion & { decision: 'pending' | 'accepted' | 'rejected'; saving: boolean }
type Props = { onTaskSaved: (task: Task) => void; onSessionExpired: () => void }

function toLocalInput(iso: string | null) {
  if (!iso) return ''
  const date = new Date(iso)
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

export default function AIExtractor({ onTaskSaved, onSessionExpired }: Props) {
  const [note, setNote] = useState('')
  const [suggestions, setSuggestions] = useState<ReviewedSuggestion[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function extract(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (!note.trim()) return setError('Enter a note to extract tasks.')
    if (note.length > 5000) return setError('Notes must be 5,000 characters or fewer.')
    setLoading(true)
    try {
      const result = await api.ai.extractTasks(note.trim())
      setSuggestions(result.suggestions.map((suggestion) => ({ ...suggestion, decision: 'pending', saving: false })))
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'AI extraction is unavailable. You can still add tasks manually.')
    } finally {
      setLoading(false)
    }
  }

  function update(id: string, changes: Partial<ReviewedSuggestion>) {
    setSuggestions((current) => current.map((item) => item.id === id ? { ...item, ...changes } : item))
  }

  async function accept(suggestion: ReviewedSuggestion) {
    setError('')
    if (!suggestion.title.trim()) return setError('Every accepted suggestion needs a title.')
    if (!Number.isInteger(suggestion.estimated_minutes) || suggestion.estimated_minutes < 1 || suggestion.estimated_minutes > 1440) {
      return setError('Estimated duration must be between 1 and 1440 minutes.')
    }
    update(suggestion.id, { saving: true })
    try {
      const task = await api.tasks.create({
        title: suggestion.title.trim(),
        description: suggestion.description?.trim() || null,
        due_at: suggestion.due_at,
        estimated_minutes: suggestion.estimated_minutes,
        priority: suggestion.priority,
        status: 'TODO',
      })
      update(suggestion.id, { saving: false, decision: 'accepted' })
      onTaskSaved(task)
    } catch (caught) {
      update(suggestion.id, { saving: false })
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Unable to save this suggestion.')
    }
  }

  return (
    <section aria-labelledby="ai-extractor-title" className="mt-8 rounded-2xl border border-cyan-900/70 bg-cyan-950/20 p-5 sm:p-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div><p className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-300">AI-assisted review</p><h2 id="ai-extractor-title" className="mt-1 text-xl font-semibold">Turn notes into task suggestions</h2></div>
        <span className="w-fit rounded-full border border-cyan-800 px-2.5 py-1 text-xs text-cyan-200">Nothing saves automatically</span>
      </div>
      <form onSubmit={extract} className="mt-5">
        <label className="block text-sm font-medium">Natural-language note<textarea aria-label="Natural-language note" maxLength={5000} rows={4} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Example: Finish the report by Friday at 5 PM +05:30, then email my supervisor." className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-slate-100" /></label>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3"><span className="text-xs text-slate-400">{note.length}/5000 characters. Review dates and estimates before accepting.</span><button disabled={loading} className="rounded-lg bg-cyan-300 px-4 py-2.5 font-semibold text-slate-950 disabled:opacity-60">{loading ? 'Extracting…' : 'Extract task suggestions'}</button></div>
      </form>
      {error && <p role="alert" className="mt-4 rounded-lg border border-red-800 bg-red-950/60 p-3 text-sm text-red-200">{error}</p>}
      {suggestions.length > 0 && <div className="mt-6 space-y-4" aria-label="AI task suggestions">{suggestions.map((suggestion, index) => <article key={suggestion.id} className="rounded-xl border border-slate-700 bg-slate-900 p-4"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">Suggestion {index + 1}</h3>{suggestion.confidence !== null && <span className="text-xs text-slate-400">Confidence {Math.round(suggestion.confidence * 100)}%</span>}</div><div className="mt-4 grid gap-4 sm:grid-cols-2"><label className="text-sm sm:col-span-2">Title<input aria-label={`Suggestion ${index + 1} title`} disabled={suggestion.decision !== 'pending'} value={suggestion.title} maxLength={200} onChange={(event) => update(suggestion.id, { title: event.target.value })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 disabled:opacity-60" /></label><label className="text-sm sm:col-span-2">Description<textarea aria-label={`Suggestion ${index + 1} description`} disabled={suggestion.decision !== 'pending'} value={suggestion.description ?? ''} maxLength={2000} rows={2} onChange={(event) => update(suggestion.id, { description: event.target.value || null })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 disabled:opacity-60" /></label><label className="text-sm">Estimated minutes<input aria-label={`Suggestion ${index + 1} estimated minutes`} disabled={suggestion.decision !== 'pending'} type="number" min="1" max="1440" value={suggestion.estimated_minutes} onChange={(event) => update(suggestion.id, { estimated_minutes: Number(event.target.value) })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 disabled:opacity-60" /></label><label className="text-sm">Priority<select aria-label={`Suggestion ${index + 1} priority`} disabled={suggestion.decision !== 'pending'} value={suggestion.priority} onChange={(event) => update(suggestion.id, { priority: event.target.value as TaskPriority })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 disabled:opacity-60"><option value="LOW">Low</option><option value="MEDIUM">Medium</option><option value="HIGH">High</option></select></label><label className="text-sm sm:col-span-2">Due date and time<input aria-label={`Suggestion ${index + 1} due date`} disabled={suggestion.decision !== 'pending'} type="datetime-local" value={toLocalInput(suggestion.due_at)} onChange={(event) => update(suggestion.id, { due_at: event.target.value ? new Date(event.target.value).toISOString() : null })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 disabled:opacity-60" /></label></div><p className="mt-4 rounded-lg bg-slate-950/70 p-3 text-sm text-slate-300"><span className="font-semibold text-slate-200">Why this priority:</span> {suggestion.priority_explanation}</p><div className="mt-4 flex flex-wrap gap-3">{suggestion.decision === 'pending' ? <><button onClick={() => void accept(suggestion)} disabled={suggestion.saving} className="rounded-lg bg-emerald-300 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-60">{suggestion.saving ? 'Saving…' : 'Accept and save'}</button><button onClick={() => update(suggestion.id, { decision: 'rejected' })} className="rounded-lg border border-slate-600 px-4 py-2 text-sm">Reject</button></> : <p role="status" className={suggestion.decision === 'accepted' ? 'text-sm text-emerald-300' : 'text-sm text-slate-400'}>{suggestion.decision === 'accepted' ? 'Accepted and saved as a task.' : 'Rejected. This suggestion was not saved.'}</p>}</div></article>)}</div>}
    </section>
  )
}
