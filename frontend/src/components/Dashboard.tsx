import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, api, type Task, type TaskInput, type TaskPriority, type TaskStatus, type User } from '../api'
import AIExtractor from './AIExtractor'
import PlanningPanel from './PlanningPanel'
import TaskTimer from './TaskTimer'

type Props = { user: User; onLogout: () => Promise<void>; onSessionExpired: () => void; sessionError?: string }
type FormState = { title: string; description: string; dueAt: string; estimatedMinutes: string; priority: TaskPriority; status: TaskStatus }
const emptyForm: FormState = { title: '', description: '', dueAt: '', estimatedMinutes: '30', priority: 'MEDIUM', status: 'TODO' }
const workspaces = [
  { id: 'tasks', label: 'Tasks' },
  { id: 'notes', label: 'AI Notes' },
  { id: 'plan', label: 'Schedule' },
] as const
type Workspace = (typeof workspaces)[number]['id']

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
  const [view, setView] = useState<Workspace>('tasks')
  const [planOpened, setPlanOpened] = useState(false)
  const [editorOpen, setEditorOpen] = useState(false)
  const [listFailed, setListFailed] = useState(false)
  const [listAttempt, setListAttempt] = useState(0)
  const titleInput = useRef<HTMLInputElement>(null)
  const newTaskButton = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    let active = true
    api.tasks.list()
      .then((result) => { if (active) setTasks(result.items) })
      .catch((caught: unknown) => {
        if (!active) return
        if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
        else {
          setListFailed(true)
          setError(caught instanceof Error ? caught.message : 'Unable to connect to FocusFlow.')
        }
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [onSessionExpired, listAttempt])

  useEffect(() => {
    if (view === 'tasks' && editorOpen) titleInput.current?.focus()
  }, [view, editorOpen, editingId])

  function retryTasks() {
    setLoading(true)
    setListFailed(false)
    setError('')
    setListAttempt((attempt) => attempt + 1)
  }

  function openEditor() {
    if (editorOpen) {
      titleInput.current?.focus()
      return
    }
    setEditingId(null)
    setForm(emptyForm)
    setEditorOpen(true)
    titleInput.current?.focus()
  }

  function closeEditor() {
    setEditingId(null)
    setForm(emptyForm)
    setEditorOpen(false)
    newTaskButton.current?.focus()
  }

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
    }
  }, [tasks])

  function edit(task: Task) {
    setEditorOpen(true)
    setEditingId(task.id)
    setForm({ title: task.title, description: task.description ?? '', dueAt: toLocalInput(task.due_at), estimatedMinutes: String(task.estimated_minutes), priority: task.priority, status: task.status })
    setSuccess('')
    window.scrollTo({ top: 0 })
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
    closeEditor()
    setSuccess(editingId ? 'Task updated.' : 'Task created.')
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

  const completionPercent = tasks.length ? Math.round(100 * summary.completed / tasks.length) : 0

  return (
    <div className="min-h-screen bg-[#0b111a] text-slate-100">
      <header className="border-b border-slate-800 bg-[#101824] shadow-[0_4px_18px_#0002]">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3 sm:px-8 sm:py-4">
          <div className="flex items-center gap-2.5">
            <span aria-hidden="true" className="grid size-9 place-items-center rounded-xl border border-teal-300/20 bg-teal-300/10 text-teal-200">
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 12.5l4 4L19 7" />
              </svg>
            </span>
            <span className="text-lg font-bold tracking-[-0.035em] sm:text-xl">FocusFlow <span className="font-semibold text-teal-300">AI</span></span>
          </div>
          <div className="flex items-center gap-3 md:order-last">
            <span className="hidden max-w-36 truncate text-sm font-medium text-slate-300 lg:inline" title={user.name}>{user.name}</span>
            <button type="button" onClick={() => void onLogout()} className="action-secondary">Log out</button>
          </div>
          <nav aria-label="Workspace" className="order-last flex w-full gap-1 rounded-xl border border-slate-800 bg-slate-950/45 p-1 md:order-none md:w-auto">
            {workspaces.map(({ id, label }) => (
              <button key={id} type="button" aria-current={view === id ? 'page' : undefined} aria-controls={`workspace-${id}`}
                onClick={() => {
                  if (id === 'plan') setPlanOpened(true)
                  setView(id)
                }}
                className={`min-h-10 flex-1 whitespace-nowrap rounded-lg px-2.5 text-sm font-medium sm:px-4 ${view === id
                  ? 'bg-teal-300/10 text-teal-100 ring-1 ring-inset ring-teal-300/20'
                  : 'text-slate-400 hover:bg-slate-800 hover:text-slate-100'}`}>
                {label}
              </button>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-8 sm:py-12">
        {sessionError && <p role="alert" className="mb-5 rounded-lg bg-red-950 p-3 text-red-200">{sessionError}</p>}
        <section id="workspace-tasks" hidden={view !== 'tasks'} aria-labelledby="focus-title" className="workspace-panel">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <h1 id="focus-title" className="text-3xl font-semibold tracking-tight sm:text-4xl">Today’s focus</h1>
            <button ref={newTaskButton} type="button" aria-expanded={editorOpen}
              aria-controls={editorOpen ? 'task-editor' : undefined}
              onClick={openEditor}
              className="action-primary">
              + New task
            </button>
          </div>
          {!loading && !listFailed && <div className="my-6 overflow-hidden rounded-2xl border border-slate-800 bg-[#101824] sm:my-8">
            <dl aria-label="Task summary" className="grid grid-cols-3 divide-x divide-slate-800">
            {[['Due today', summary.today], ['Overdue', summary.overdue], ['Completed', summary.completed]].map(([label, value]) => (
              <div key={label} className="px-3 py-3 sm:px-5 sm:py-4">
                <dt className="text-xs text-slate-400 sm:text-sm">{label}</dt>
                <dd className="mt-1 text-xl font-semibold tabular-nums">{value}</dd>
              </div>
            ))}
            </dl>
            {tasks.length > 0 && <div className="border-t border-slate-800 px-3 py-3 sm:px-5">
              <div className="mb-2 flex justify-between gap-3 text-xs text-slate-300">
                <span>Task progress</span><span className="tabular-nums">{summary.completed} of {tasks.length} complete</span>
              </div>
              <div role="progressbar" aria-label="Task progress" aria-valuemin={0} aria-valuemax={tasks.length}
                aria-valuenow={summary.completed} className="h-1.5 overflow-hidden rounded-full bg-slate-700/70">
                <div className="task-progress-fill h-full rounded-full bg-teal-300 transition-[width] duration-300" style={{ width: `${completionPercent}%` }} />
              </div>
            </div>}
          </div>}
          {error && <p role="alert" className="my-4 rounded-lg bg-red-950 p-3 text-red-200">{error}</p>}
          {success && <p role="status" className="my-4 rounded-lg bg-emerald-950 p-3 text-emerald-200">{success}</p>}
          {editorOpen && (
          <form onSubmit={submit} id="task-editor" className="mb-6 rounded-2xl border border-slate-700 bg-slate-900 p-5 sm:p-6">
            <h2 className="text-xl font-semibold">{editingId ? 'Edit task' : 'Create a task'}</h2>
            <div className="mt-5 space-y-4">
              <label className="block text-sm">Title<input ref={titleInput} aria-label="Task title" maxLength={200} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></label>
              <label className="block text-sm">Description<textarea aria-label="Task description" maxLength={2000} rows={3} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
              <label className="block text-sm">Due date and time<input aria-label="Due date and time" type="datetime-local" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.dueAt} onChange={(e) => setForm({ ...form, dueAt: e.target.value })} /></label>
              <label className="block text-sm">Estimated minutes<input aria-label="Estimated minutes" type="number" min="1" max="1440" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" value={form.estimatedMinutes} onChange={(e) => setForm({ ...form, estimatedMinutes: e.target.value })} /></label>
              <div className="grid gap-3 sm:grid-cols-2"><label className="block text-sm">Priority<select aria-label="Priority" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value as TaskPriority })}><option value="LOW">Low</option><option value="MEDIUM">Medium</option><option value="HIGH">High</option></select></label><label className="block text-sm">Status<select aria-label="Task status" className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as TaskStatus })}><option value="TODO">To do</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option></select></label></div>
            </div>
            <div className="mt-5 flex gap-3">
              <button disabled={saving} className="action-primary">{saving ? 'Saving…' : editingId ? 'Save changes' : 'Create task'}</button>
              <button type="button" disabled={saving} onClick={closeEditor} className="action-secondary">Cancel</button>
            </div>
          </form>
          )}
          <section aria-labelledby="task-list-title" className="mt-6">
            <h2 id="task-list-title" className="mb-4 text-xl font-semibold">All tasks</h2>
            {loading ? <p role="status" className="text-slate-400">Loading tasks…</p> : listFailed ? (
              <button type="button" onClick={retryTasks} className="rounded-lg border border-slate-600 px-4 py-2 text-sm">Retry loading tasks</button>
            ) : tasks.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center sm:p-12">
                <h3 className="font-semibold">No tasks yet</h3>
                <p className="mt-2 text-sm text-slate-400">Add a task to start tracking your work.</p>
              </div>
            ) : (
              <div className="space-y-3">
                {tasks.map((task) => (
                  <article key={task.id} className="workspace-card rounded-2xl border border-slate-800 bg-[#101824] p-4 sm:p-5">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1 basis-52">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="min-w-0 font-semibold [overflow-wrap:anywhere]">{task.title}</h3>
                          <span className={`rounded-full px-2 py-0.5 text-xs capitalize ${task.priority === 'HIGH' ? 'bg-amber-300/10 text-amber-200' : 'bg-slate-800 text-slate-300'}`}>{task.priority.toLowerCase()} priority</span>
                        </div>
                        {task.description && <p className="mt-2 whitespace-pre-wrap text-sm text-slate-300 [overflow-wrap:anywhere]">{task.description}</p>}
                        <p className="mt-2 text-xs text-slate-400">{formatDue(task.due_at)} · Estimated {task.estimated_minutes} min</p>
                      </div>
                      <select aria-label={`Status for ${task.title}`} value={task.status} onChange={(e) => void changeStatus(task, e.target.value as TaskStatus)}
                        className="rounded-lg border border-slate-700 bg-[#0b111a] px-3 py-2 text-sm">
                        <option value="TODO">To do</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option>
                      </select>
                    </div>
                    <div className="mt-3 flex flex-wrap items-start justify-between gap-3 border-t border-slate-800 pt-3">
                      <TaskTimer task={task} onUpdated={(updated) => setTasks((current) => current.map((item) => item.id === updated.id ? updated : item))} onSessionExpired={onSessionExpired} />
                      <div className="flex gap-1">
                        <button type="button" onClick={() => edit(task)} className="rounded-md px-3 py-2 text-sm text-slate-300 hover:bg-slate-800">Edit</button>
                        <button type="button" onClick={() => void remove(task)} className="rounded-md px-3 py-2 text-sm text-slate-400 hover:bg-red-950 hover:text-red-200">Delete</button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </section>
        <section id="workspace-notes" hidden={view !== 'notes'} aria-labelledby="notes-title" className="workspace-panel">
          <h1 id="notes-title" className="text-3xl font-semibold tracking-tight sm:text-4xl">Turn notes into tasks</h1>
          <AIExtractor onTaskSaved={(task) => {
            setTasks((current) => [task, ...current])
            setSuccess('AI suggestion accepted and saved.')
          }} onSessionExpired={onSessionExpired} />
        </section>
        <section id="workspace-plan" hidden={view !== 'plan'} aria-labelledby="plan-title" className="workspace-panel">
          <h1 id="plan-title" className="text-3xl font-semibold tracking-tight sm:text-4xl">Plan your week</h1>
          {planOpened && <PlanningPanel onSessionExpired={onSessionExpired} />}
        </section>
      </main>
    </div>
  )
}
