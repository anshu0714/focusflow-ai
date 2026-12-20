import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { meaningfulText } from '../validation'
import { ApiError, api, type Task, type TaskInput, type TaskPriority, type TaskStatus, type User } from '../api'
import AIExtractor from './AIExtractor'
import PlanningPanel from './PlanningPanel'
import PilotPanel from './PilotPanel'
import TaskTimer from './TaskTimer'
import { formatDuration } from '../duration'

type Props = { user: User; onLogout: () => Promise<void>; onSessionExpired: () => void; sessionError?: string }
type FormState = { title: string; description: string; dueAt: string; estimatedMinutes: string; priority: TaskPriority; status: TaskStatus }
const emptyForm: FormState = { title: '', description: '', dueAt: '', estimatedMinutes: '30', priority: 'MEDIUM', status: 'TODO' }
const workspaces = [
  { id: 'tasks', label: 'Tasks' },
  { id: 'notes', label: 'AI Notes' },
  { id: 'plan', label: 'Schedule' },
  { id: 'pilot', label: 'Pilot' },
] as const
type Workspace = (typeof workspaces)[number]['id']
const filters = ['All tasks', 'Due today', 'Overdue', 'Completed'] as const
type TaskFilter = (typeof filters)[number]
const iconPaths = {
  tasks: 'M9 11l3 3 5-6M5 3h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2Z',
  notes: 'M8 3h7l5 5v13H4V3h4Zm6 0v6h6M8 13h8m-8 4h8',
  plan: 'M8 3v4m8-4v4M4 10h16M6 5h12a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V7a2 2 0 012-2Z',
  pilot: 'M9 3h6m-5 0v7l-5 8a2 2 0 002 3h10a2 2 0 002-3l-5-8V3M8 14h8',
  play: 'm8 5 12 7-12 7V5Z',
  done: 'm5 12 5 5 9-10',
  clock: 'M12 8v5l3 2m6-3a9 9 0 11-18 0 9 9 0 0118 0Z',
  edit: 'm15 5 4 4M4 20l4-.8L20 7.2a2.8 2.8 0 0 0-4-4L4.8 15.9 4 20Z',
  trash: 'M4 7h16m-10 4v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3',
}

function Icon({ name, className = 'size-5 shrink-0' }: { name: keyof typeof iconPaths; className?: string }) {
  return <svg aria-hidden="true" className={className} viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={iconPaths[name]} /></svg>
}

function dueGroup(task: Task, today: Date, tomorrow: Date) {
  if (task.status === 'COMPLETED' || !task.due_at) return null
  const due = new Date(task.due_at)
  if (due < today) return 'Overdue'
  if (due < tomorrow) return 'Due today'
  return null
}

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
  const [editorError, setEditorError] = useState('')
  const [listFailed, setListFailed] = useState(false)
  const [listAttempt, setListAttempt] = useState(0)
  const [filter, setFilter] = useState<TaskFilter>('All tasks')
  const [sort, setSort] = useState('recent')
  const titleInput = useRef<HTMLInputElement>(null)
  const editor = useRef<HTMLDialogElement>(null)
  const editorTrigger = useRef<HTMLButtonElement>(null)
  const newTaskButton = useRef<HTMLButtonElement>(null)
  const workspaceContent = useRef<HTMLElement>(null)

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

  function retryTasks() {
    setLoading(true)
    setListFailed(false)
    setError('')
    setListAttempt((attempt) => attempt + 1)
  }

  function openEditor(trigger: HTMLButtonElement, task?: Task) {
    editorTrigger.current = trigger
    setEditingId(task?.id ?? null)
    setForm(task ? {
      title: task.title, description: task.description ?? '', dueAt: toLocalInput(task.due_at),
      estimatedMinutes: String(task.estimated_minutes), priority: task.priority, status: task.status,
    } : emptyForm)
    setEditorError('')
    setSuccess('')
    editor.current?.showModal()
    titleInput.current?.focus()
  }

  function closeEditor() {
    setEditingId(null)
    setForm(emptyForm)
    setEditorError('')
    editor.current?.close()
    if (editorTrigger.current?.isConnected) editorTrigger.current.focus()
    else newTaskButton.current?.focus()
  }

  async function run<T>(operation: () => Promise<T>, reportError = setError): Promise<T | undefined> {
    reportError('')
    try { return await operation() }
    catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else reportError(caught instanceof Error ? caught.message : 'Unable to connect to FocusFlow.')
    }
  }

  const summary = useMemo(() => {
    const start = new Date(); start.setHours(0, 0, 0, 0)
    const tomorrow = new Date(start); tomorrow.setDate(tomorrow.getDate() + 1)
    return {
      completed: tasks.filter((task) => task.status === 'COMPLETED').length,
      today: tasks.filter((task) => dueGroup(task, start, tomorrow) === 'Due today').length,
      inProgress: tasks.filter((task) => task.status === 'IN_PROGRESS').length,
      focusSeconds: tasks.reduce((total, task) => total + (task.tracked_seconds ?? 0), 0),
      start,
      tomorrow,
    }
  }, [tasks])

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(''); setSuccess('')
    const minutes = Number(form.estimatedMinutes)
    if (!form.title.trim()) return setEditorError('Task title is required.')
    if (!meaningfulText(form.title)) return setEditorError('Enter a meaningful task title.')
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 1440) return setEditorError('Estimated duration must be between 1 and 1440 minutes.')
    const input: TaskInput = { title: form.title.trim(), description: form.description.trim() || null, due_at: form.dueAt ? new Date(form.dueAt).toISOString() : null, estimated_minutes: minutes, priority: form.priority, status: form.status }
    setSaving(true)
    const saved = await run(() => editingId ? api.tasks.update(editingId, input) : api.tasks.create(input), setEditorError)
    setSaving(false)
    if (!saved) return
    setTasks((current) => editingId ? current.map((task) => task.id === saved.id ? saved : task) : [saved, ...current])
    if (!editingId) setFilter('All tasks')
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
  const visibleTasks = tasks.filter((task) => filter === 'All tasks'
    || (filter === 'Completed' ? task.status === 'COMPLETED' : dueGroup(task, summary.start, summary.tomorrow) === filter))
  if (sort === 'priority') {
    const rank = { HIGH: 0, MEDIUM: 1, LOW: 2 }
    visibleTasks.sort((a, b) => rank[a.priority] - rank[b.priority])
  } else if (sort === 'due') {
    visibleTasks.sort((a, b) => (a.due_at ? Date.parse(a.due_at) : Infinity) - (b.due_at ? Date.parse(b.due_at) : Infinity))
  }
  // Stable partition preserves the selected sort within each completion group.
  if (filter === 'All tasks') {
    visibleTasks.sort((a, b) => Number(a.status === 'COMPLETED') - Number(b.status === 'COMPLETED'))
  }
  const metrics = [
    { label: 'Due today', value: summary.today, icon: 'plan', tone: 'bg-sky-400/10 text-sky-300' },
    { label: 'In progress', value: summary.inProgress, icon: 'play', tone: 'bg-teal-400/10 text-teal-300' },
    { label: 'Completed', value: summary.completed, icon: 'done', tone: 'bg-violet-400/10 text-violet-300' },
    { label: 'Focus time', value: formatDuration(summary.focusSeconds), icon: 'clock', tone: 'bg-amber-400/10 text-amber-300' },
  ] as const

  return (
    <div className="focus-workspace min-h-dvh text-slate-100 lg:grid lg:grid-cols-[14rem_minmax(0,1fr)] xl:grid-cols-[16rem_minmax(0,1fr)]">
      <header className="border-b border-slate-800 bg-[#0d1521] lg:h-full lg:border-b-0 lg:border-r">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 lg:h-full lg:flex-col lg:flex-nowrap lg:items-stretch lg:justify-start lg:gap-7 lg:px-4 lg:py-6">
          <div className="flex items-center gap-2.5">
            <span aria-hidden="true" className="grid size-9 place-items-center rounded-xl border border-teal-300/20 bg-teal-300/10 text-teal-200">
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 12.5l4 4L19 7" />
              </svg>
            </span>
            <span className="text-lg font-bold tracking-[-0.035em] sm:text-xl">FocusFlow <span className="font-semibold text-teal-300">AI</span></span>
          </div>
          <div className="flex items-center gap-2 lg:order-last lg:mt-auto lg:flex-wrap lg:rounded-xl lg:border lg:border-slate-800 lg:bg-slate-900/60 lg:p-3">
            <span aria-hidden="true" className="hidden size-8 shrink-0 place-items-center rounded-full bg-slate-700 text-sm lg:grid">{user.name.trim().charAt(0).toUpperCase()}</span>
            <span className="hidden min-w-0 flex-1 truncate text-sm font-medium text-slate-200 lg:inline" title={user.name}>{user.name}</span>
            <button type="button" onClick={() => void onLogout()} className="rounded-md px-2 py-1.5 text-xs text-slate-300 hover:bg-slate-800 lg:w-full lg:text-left">Log out</button>
          </div>
          <nav aria-label="Workspace" className="order-last grid w-full grid-cols-2 gap-1 sm:flex lg:order-none lg:flex-col lg:gap-1.5">
            {workspaces.map(({ id, label }) => (
              <button key={id} type="button" aria-current={view === id ? 'page' : undefined} aria-controls={`workspace-${id}`}
                onClick={() => {
                  if (id === 'plan') setPlanOpened(true)
                  setView(id)
                  if (workspaceContent.current) workspaceContent.current.scrollTop = 0
                }}
                className={`flex min-h-10 flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-lg px-2 text-sm font-medium lg:justify-start lg:gap-3 lg:px-3 ${view === id
                  ? 'bg-teal-300/10 text-teal-100 ring-1 ring-inset ring-teal-300/20'
                  : 'text-slate-400 hover:bg-slate-800 hover:text-slate-100'}`}>
                <Icon name={id} />{label}
              </button>
            ))}
          </nav>
        </div>
      </header>
      <main ref={workspaceContent} className="mx-auto w-full min-w-0 max-w-7xl px-4 py-6 sm:px-7 lg:px-8 lg:py-9">
        {sessionError && <p role="alert" className="mb-5 rounded-lg bg-red-950 p-3 text-red-200">{sessionError}</p>}
        <section id="workspace-tasks" hidden={view !== 'tasks'} aria-labelledby="focus-title" className="workspace-panel">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 id="focus-title" className="text-3xl font-semibold tracking-tight sm:text-4xl">Today’s focus</h1>
              <p className="mt-1 text-sm text-slate-400">{new Date().toLocaleDateString(undefined, { dateStyle: 'full' })}</p>
            </div>
            <button ref={newTaskButton} type="button" aria-haspopup="dialog" aria-controls="task-editor"
              onClick={(event) => openEditor(event.currentTarget)}
              className="action-primary">
              + New task
            </button>
          </div>
          {!loading && !listFailed && <div className="my-6 space-y-3">
            <dl aria-label="Task summary" className="grid grid-cols-2 gap-2.5 xl:grid-cols-4">
            {metrics.map(({ label, value, icon, tone }) => (
              <div key={label} className="focus-surface flex min-w-0 flex-wrap items-center gap-2 rounded-xl px-3 py-3 sm:gap-3">
                <span className={`grid size-9 shrink-0 place-items-center rounded-lg ${tone}`}><Icon name={icon} /></span>
                <div><dt className="text-xs text-slate-400 sm:text-sm">{label}</dt>
                <dd className="text-lg font-semibold tabular-nums sm:text-2xl">{value}</dd></div>
              </div>
            ))}
            </dl>
            {tasks.length > 0 && <div className="focus-surface rounded-xl px-4 py-3">
              <div className="mb-2 flex justify-between gap-3 text-xs text-slate-300">
                <span>Task progress</span><span className="tabular-nums">{summary.completed} of {tasks.length} complete</span>
              </div>
              <div role="progressbar" aria-label="Task progress" aria-valuemin={0} aria-valuemax={tasks.length}
                aria-valuenow={summary.completed} className="h-1.5 overflow-hidden rounded-full bg-slate-700/70">
                <div className="task-progress-fill h-full rounded-full bg-linear-to-r from-teal-400 to-cyan-200 transition-[width] duration-300" style={{ width: `${completionPercent}%` }} />
              </div>
            </div>}
          </div>}
          {error && <p role="alert" className="my-4 rounded-lg bg-red-950 p-3 text-red-200">{error}</p>}
          {success && <p role="status" className="my-4 rounded-lg bg-emerald-950 p-3 text-emerald-200">{success}</p>}
          <dialog ref={editor} id="task-editor" aria-labelledby="task-editor-title"
            onCancel={(event) => { event.preventDefault(); if (!saving) closeEditor() }}
            className="workspace-dialog fixed inset-0 m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-xl overflow-y-auto rounded-2xl border border-slate-600 bg-[#121c2a] text-slate-100 shadow-2xl backdrop:bg-slate-950/70 backdrop:backdrop-blur-[2px]">
            <form onSubmit={submit}>
              <div className="flex items-center gap-3 px-4 pt-5 sm:px-6">
                <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center rounded-xl bg-teal-300/15 text-teal-200">
                  {editingId ? <Icon name="tasks" /> : <svg className="size-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><path d="M12 4v16M4 12h16" /></svg>}
                </span>
                <h2 id="task-editor-title" className="min-w-0 flex-1 text-xl font-semibold tracking-tight sm:text-2xl">{editingId ? 'Edit task' : 'Create new task'}</h2>
                <button type="button" aria-label="Close task dialog" disabled={saving} onClick={closeEditor}
                  className="grid size-8 shrink-0 place-items-center rounded-lg text-xl text-slate-300 hover:bg-slate-800">×</button>
              </div>
              <fieldset disabled={saving} className="grid min-w-0 gap-4 px-4 py-5 sm:grid-cols-2 sm:px-6">
                <label className="task-dialog-field sm:col-span-2">Title <span aria-hidden="true" className="text-teal-300">*</span>
                  <input ref={titleInput} aria-label="Task title" required maxLength={200} placeholder="e.g. Review FastAPI authentication"
                    value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
                </label>
                <label className="task-dialog-field sm:col-span-2">Description
                  <textarea aria-label="Task description" maxLength={2000} rows={3} placeholder="Add details, notes, or references"
                    value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
                </label>
                <label className="task-dialog-field">Due date and time
                  <input type="datetime-local" value={form.dueAt} onChange={(e) => setForm({ ...form, dueAt: e.target.value })} />
                </label>
                <label className="task-dialog-field">Estimated minutes
                  <input type="number" required min="1" max="1440" value={form.estimatedMinutes}
                    onChange={(e) => setForm({ ...form, estimatedMinutes: e.target.value })} />
                </label>
                <label className="task-dialog-field">Priority
                  <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value as TaskPriority })}>
                    <option value="LOW">Low</option><option value="MEDIUM">Medium</option><option value="HIGH">High</option>
                  </select>
                </label>
                <label className="task-dialog-field">Status
                  <select aria-label="Task status" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as TaskStatus })}>
                    <option value="TODO">To do</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option>
                  </select>
                </label>
                {editorError && <p role="alert" className="rounded-lg bg-red-950/65 p-3 text-sm text-red-200 sm:col-span-2">{editorError}</p>}
              </fieldset>
              <div className="flex flex-wrap justify-end gap-2 border-t border-slate-800 px-4 py-3 sm:px-6">
                <button type="button" disabled={saving} onClick={closeEditor} className="action-secondary">Cancel</button>
                <button type="submit" disabled={saving} className="action-primary">{saving ? 'Saving…' : editingId ? 'Save changes' : 'Create task'}</button>
              </div>
            </form>
          </dialog>
          <section aria-labelledby="task-list-title" className="mt-6">
            <h2 id="task-list-title" className="mb-3 text-xl font-semibold">All tasks</h2>
            {!loading && !listFailed && tasks.length > 0 && (
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800">
                <div role="group" aria-label="Filter tasks" className="flex flex-wrap items-center gap-x-2 sm:gap-x-4">
                  {filters.map((option) => (
                    <button key={option} type="button" aria-pressed={filter === option} onClick={() => setFilter(option)}
                      className={`min-h-10 border-b-2 px-1.5 text-sm ${filter === option ? 'border-teal-300 font-semibold text-teal-100' : 'border-transparent text-slate-400 hover:text-slate-100'}`}>
                      {option}
                    </button>
                  ))}
                </div>
                <select aria-label="Sort tasks" value={sort} onChange={(event) => setSort(event.target.value)}
                  className="mb-1 min-h-8 rounded-lg border border-slate-700 bg-[#101824] px-2 text-xs text-slate-200">
                  <option value="recent">Sort: Recent</option>
                  <option value="priority">Sort: Priority</option>
                  <option value="due">Sort: Due date</option>
                </select>
              </div>
            )}
            {loading ? <p role="status" className="text-slate-400">Loading tasks…</p> : listFailed ? (
              <button type="button" onClick={retryTasks} className="rounded-lg border border-slate-600 px-4 py-2 text-sm">Retry loading tasks</button>
            ) : tasks.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center sm:p-12">
                <h3 className="font-semibold">No tasks yet</h3>
                <p className="mt-2 text-sm text-slate-400">Add a task to start tracking your work.</p>
              </div>
            ) : visibleTasks.length === 0 ? (
              <p className="focus-surface rounded-xl p-4 text-sm text-slate-400">No tasks match this filter.</p>
            ) : (
              <div className="space-y-2">
                {visibleTasks.map((task) => (
                  <article key={task.id} className={`task-row workspace-card focus-surface grid items-center gap-x-4 gap-y-2 rounded-xl px-3 py-2.5 sm:px-4 ${task.status === 'COMPLETED' ? 'task-row-completed' : ''}`}>
                    <div className="flex min-w-0 items-start gap-3">
                      <label className="grid size-8 shrink-0 cursor-pointer place-items-center">
                        <input type="checkbox" className="size-4 accent-teal-300" checked={task.status === 'COMPLETED'}
                          aria-label={`Complete ${task.title}`}
                          onChange={(event) => void changeStatus(task, event.target.checked ? 'COMPLETED' : 'TODO')} />
                      </label>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="min-w-0 font-semibold [overflow-wrap:anywhere]">{task.title}</h3>
                          <span className={`rounded-full px-2 py-0.5 text-xs capitalize ${task.priority === 'HIGH' ? 'bg-rose-400/15 text-rose-200' : task.priority === 'MEDIUM' ? 'bg-sky-400/15 text-sky-200' : 'bg-slate-800 text-slate-300'}`}>{task.priority.toLowerCase()} priority</span>
                        </div>
                        {task.description && <p className="mt-1 whitespace-pre-wrap text-sm text-slate-300 [overflow-wrap:anywhere]">{task.description}</p>}
                        <p className="mt-1 text-xs text-slate-400">{formatDue(task.due_at)} · Estimated {task.estimated_minutes} min</p>
                      </div>
                    </div>
                    <TaskTimer task={task} onUpdated={(updated) => setTasks((current) => current.map((item) => item.id === updated.id ? updated : item))}
                      onSessionExpired={onSessionExpired} actions={<>
                        <button type="button" aria-label="Edit" title="Edit task" aria-haspopup="dialog"
                          onClick={(event) => openEditor(event.currentTarget, task)} className="task-action-icon text-sky-200 hover:bg-sky-400/10">
                          <Icon name="edit" className="size-4" />
                        </button>
                        <button type="button" aria-label="Delete" title="Delete task"
                          onClick={() => void remove(task)} className="task-action-icon text-rose-300 hover:bg-rose-400/10">
                          <Icon name="trash" className="size-4" />
                        </button>
                      </>}>
                      <select aria-label={`Status for ${task.title}`} value={task.status} onChange={(e) => void changeStatus(task, e.target.value as TaskStatus)}
                        className="min-h-8 rounded-lg border border-slate-700 bg-[#0b111a] px-2 text-xs">
                        <option value="TODO">To do</option><option value="IN_PROGRESS">In progress</option><option value="COMPLETED">Completed</option>
                      </select>
                    </TaskTimer>
                  </article>
                ))}
              </div>
            )}
          </section>
        </section>
        <section id="workspace-notes" hidden={view !== 'notes'} aria-labelledby="notes-title" className="workspace-panel">
          <AIExtractor onTaskSaved={(task) => {
            setTasks((current) => [task, ...current])
            setSuccess('AI suggestion accepted and saved.')
          }} onSessionExpired={onSessionExpired} />
        </section>
        <section id="workspace-plan" hidden={view !== 'plan'} aria-labelledby="plan-title" className="workspace-panel">
          {planOpened && <PlanningPanel onSessionExpired={onSessionExpired} />}
        </section>
        <section id="workspace-pilot" hidden={view !== 'pilot'} aria-labelledby="pilot-title" className="workspace-panel">
          {view === 'pilot' && <PilotPanel tasks={tasks} onSessionExpired={onSessionExpired} />}
        </section>
      </main>
    </div>
  )
}
