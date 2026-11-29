import { FormEvent, useEffect, useMemo, useState } from 'react'
import { ApiError, api, type Task, type TaskInput, type TaskPriority, type TaskStatus, type User } from '../api'
import AIExtractor from './AIExtractor'
import PlanningPanel from './PlanningPanel'

type Props = { user: User; onLogout: () => Promise<void>; onSessionExpired: () => void; sessionError?: string }
type FormState = { title: string; description: string; dueAt: string; estimatedMinutes: string; priority: TaskPriority; status: TaskStatus }
const emptyForm: FormState = { title: '', description: '', dueAt: '', estimatedMinutes: '30', priority: 'MEDIUM', status: 'TODO' }

function toLocalInput(iso: string | null) {
  if (!iso) return ''
  const date = new Date(iso)
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

function formatDue(iso: string | null) {
  return iso ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso)) : 'No due date'
}

export default function Dashboard({ user, onLogout, onSessionExpired, sessionError }: Props) {
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [form, setForm] = useState<FormState>(emptyForm)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let active = true
    api.tasks.list()
      .then((result) => { if (active) setTasks(result.items) })
      .catch((caught: unknown) => {
        if (!active) return
        if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
        else setError(caught instanceof Error ? caught.message : 'Unable to connect to FocusFlow.')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [onSessionExpired])

  async function run<T>(operation: () => Promise<T>): Promise<T | undefined> {
    setError('')
    try { return await operation() }
    catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Unable to connect to FocusFlow.')
    }
  }

  const summary = useMemo(() => {
    const start = new Date(); start.setHours(0, 0, 0, 0)
    const tomorrow = new Date(start); tomorrow.setDate(tomorrow.getDate() + 1)
    const active = tasks.filter((task) => task.status !== 'COMPLETED')
    return {
      completed: tasks.filter((task) => task.status === 'COMPLETED').length,
      today: active.filter((task) => task.due_at && new Date(task.due_at) >= start && new Date(task.due_at) < tomorrow).length,
      overdue: active.filter((task) => task.due_at && new Date(task.due_at) < start).length,
      upcoming: active.filter((task) => !task.due_at || new Date(task.due_at) >= tomorrow).length,
    }
  }, [tasks])

  function edit(task: Task) {
    setEditingId(task.id)
    setForm({ title: task.title, description: task.description ?? '', dueAt: toLocalInput(task.due_at), estimatedMinutes: String(task.estimated_minutes), priority: task.priority, status: task.status })
    setSuccess('')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(''); setSuccess('')
    const minutes = Number(form.estimatedMinutes)
    if (!form.title.trim()) return setError('Task title is required.')
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 1440) return setError('Estimated duration must be between 1 and 1440 minutes.')
    const input: TaskInput = { title: form.title.trim(), description: form.description.trim() || null, due_at: form.dueAt ? new Date(form.dueAt).toISOString() : null, estimated_minutes: minutes, priority: form.priority, status: form.status }
    setSaving(true)
    const saved = editingId ? await run(() => api.tasks.update(editingId, input)) : await run(() => api.tasks.create(input))
    setSaving(false)
    if (!saved) return
    setTasks((current) => editingId ? current.map((task) => task.id === saved.id ? saved : task) : [saved, ...current])
    setForm(emptyForm); setEditingId(null); setSuccess(editingId ? 'Task updated.' : 'Task created.')
  }

  async function changeStatus(task: Task, status: TaskStatus) {
    const updated = await run(() => api.tasks.update(task.id, { status }))
    if (updated) { setTasks((current) => current.map((item) => item.id === updated.id ? updated : item)); setSuccess('Task status updated.') }
  }

  async function remove(task: Task) {
    if (!window.confirm(`Delete “${task.title}”?`)) return
    setError('')
    try {
      await api.tasks.delete(task.id)
      setTasks((current) => current.filter((item) => item.id !== task.id)); setSuccess('Task deleted.')
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Unable to connect to FocusFlow.')
    }
  }

  const progress = tasks.length ? Math.round((summary.completed / tasks.length) * 100) : 0

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-950/95"><div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6"><span className="text-lg font-semibold">FocusFlow <span className="text-cyan-300">AI</span></span><div className="flex items-center gap-4"><span className="hidden text-sm text-slate-300 sm:inline">{user.name}</span><button onClick={() => void onLogout()} className="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:border-cyan-400">Log out</button></div></div></header>
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        {sessionError && <p role="alert" className="mb-5 rounded-lg border border-red-800 bg-red-950/60 p-3 text-red-200">{sessionError}</p>}
        <div><p className="text-sm text-cyan-300">Your workspace</p><h1 className="mt-1 text-3xl font-bold">Today’s focus</h1><p className="mt-2 text-slate-400">Dates are grouped using your browser’s local timezone.</p></div>
        <section aria-label="Task summary" className="mt-7 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[['Total tasks', tasks.length], ["Today's tasks", summary.today], ['Overdue tasks', summary.overdue], ['Upcoming tasks', summary.upcoming], ['Completed', summary.completed]].map(([label, value]) => <div key={label} className="rounded-xl border border-slate-800 bg-slate-900 p-4"><p className="text-sm text-slate-400">{label}</p><p className="mt-1 text-2xl font-bold">{value}</p></div>)}
        </section>
        <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-800" aria-label={`${progress}% complete`}><div className="h-full bg-cyan-300" style={{ width: `${progress}%` }} /></div>
        {error && <p role="alert" className="mt-5 rounded-lg border border-red-800 bg-red-950/60 p-3 text-red-200">{error}</p>}
        {success && <p role="status" className="mt-5 rounded-lg border border-emerald-800 bg-emerald-950/60 p-3 text-emerald-200">{success}</p>}
        <div className="mt-8 grid gap-8 lg:grid-cols-[360px_1fr]">
          <form onSubmit={submit} className="h-fit rounded-2xl border border-slate-800 bg-slate-900 p-5 lg:sticky lg:top-6">
            <h2 className="text-xl font-semibold">{editingId ? 'Edit task' : 'Create a task'}</h2>
            <div className="mt-5 space-y-4">
              <label className="block text-sm">Title<input aria-label="Task title" maxLength={200} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></label>
              <label className="block text-sm">Description<textarea aria-label="Task description" maxLength={2000} rows={3} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
              <label className="block text-sm">Due date and time<input aria-label="Due date and time" type="datetime-local" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.dueAt} onChange={(e) => setForm({ ...form, dueAt: e.target.value })} /></label>
              <label className="block text-sm">Estimated minutes<input aria-label="Estimated minutes" type="number" min="1" max="1440" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.estimatedMinutes} onChange={(e) => setForm({ ...form, estimatedMinutes: e.target.value })} /></label>
              <div className="grid gap-3 sm:grid-cols-2"><label className="block text-sm">Priority<select aria-label="Priority" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value as TaskPriority })}><option value="LOW">Low</option><option value="MEDIUM">Medium</option><option value="HIGH">High</option></select></label><label className="block text-sm">Status<select aria-label="Task status" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as TaskStatus })}><option value="TODO">To do</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option></select></label></div>
            </div>
            <div className="mt-5 flex gap-3"><button disabled={saving} className="flex-1 rounded-lg bg-cyan-300 px-4 py-2.5 font-semibold text-slate-950 disabled:opacity-60">{saving ? 'Saving…' : editingId ? 'Save changes' : 'Create task'}</button>{editingId && <button type="button" onClick={() => { setEditingId(null); setForm(emptyForm) }} className="rounded-lg border border-slate-700 px-4">Cancel</button>}</div>
          </form>
          <section aria-labelledby="task-list-title"><h2 id="task-list-title" className="text-xl font-semibold">All tasks</h2>{loading ? <p className="mt-5 text-slate-400">Loading tasks…</p> : tasks.length === 0 ? <div className="mt-5 rounded-2xl border border-dashed border-slate-700 p-10 text-center"><h3 className="font-semibold">No tasks yet</h3><p className="mt-2 text-sm text-slate-400">Create your first task to begin planning.</p></div> : <div className="mt-5 space-y-3">{tasks.map((task) => <article key={task.id} className="rounded-xl border border-slate-800 bg-slate-900 p-4"><div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between"><div><div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold">{task.title}</h3><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${task.priority === 'HIGH' ? 'bg-red-950 text-red-200' : task.priority === 'MEDIUM' ? 'bg-amber-950 text-amber-200' : 'bg-emerald-950 text-emerald-200'}`}>{task.priority}</span></div>{task.description && <p className="mt-2 text-sm text-slate-300">{task.description}</p>}<p className="mt-3 text-xs text-slate-400">{formatDue(task.due_at)} · {task.estimated_minutes} min</p></div><select aria-label={`Status for ${task.title}`} value={task.status} onChange={(e) => void changeStatus(task, e.target.value as TaskStatus)} className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-sm"><option value="TODO">To do</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option></select></div><div className="mt-4 flex gap-2 border-t border-slate-800 pt-3"><button onClick={() => edit(task)} className="rounded-lg px-3 py-1.5 text-sm text-cyan-300 hover:bg-slate-800">Edit</button><button onClick={() => void remove(task)} className="rounded-lg px-3 py-1.5 text-sm text-red-300 hover:bg-red-950/50">Delete</button></div></article>)}</div>}</section>
        </div>
        <AIExtractor onTaskSaved={(task) => { setTasks((current) => [task, ...current]); setSuccess('AI suggestion accepted and saved.') }} onSessionExpired={onSessionExpired} />
        <PlanningPanel onSessionExpired={onSessionExpired} />
      </main>
    </div>
  )
}
