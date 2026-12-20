import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { ConfirmedSchedule, PilotState, Task, TimeEntry } from './api'

const user = { id: 'user-1', name: 'Anshu', email: 'anshu@example.com', created_at: '2026-11-26T00:00:00Z', updated_at: '2026-11-26T00:00:00Z' }
const baseTask: Task = { id: 'task-1', title: 'Write project report', description: 'Draft Day 3', due_at: '2026-11-27T10:00:00Z', estimated_minutes: 60, priority: 'HIGH', status: 'TODO', source: 'MANUAL', created_at: '2026-11-26T00:00:00Z', updated_at: '2026-11-26T00:00:00Z' }
const aiSuggestion = { id: 'suggestion-1', title: 'Prepare presentation', description: 'Draft the MCA slides.', estimated_minutes: 60, priority: 'HIGH', due_at: null, priority_explanation: 'The presentation is required for the demonstration.', confidence: 0.85 }
const planningPreferences = { available_weekdays: [0, 1, 2, 3, 4], daily_start_time: '09:00:00', daily_end_time: '17:00:00', daily_capacity_minutes: 480, timezone: 'UTC', created_at: null, updated_at: null, is_default: false }
const planningPreview = { proposal_token: '11111111-1111-4111-8111-111111111111', start_date: '2026-11-30', end_date: '2026-12-06', timezone: 'UTC', break_minutes: 15, slots: [{ task_id: 'task-1', title: 'Scheduled report', start_at: '2026-11-30T09:00:00Z', end_at: '2026-11-30T10:00:00Z', position: 0, priority: 'HIGH', due_at: null, overdue: true }], unscheduled: [{ task_id: 'task-2', title: 'Long research task', reason_code: 'NO_AVAILABLE_SLOT', message: 'No continuous slot satisfies the constraints.', overdue: false }] }

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function mockApi(options: { authenticated?: boolean; initialTasks?: Task[]; listError?: boolean; createError?: boolean; aiError?: boolean; aiResponse?: Promise<Response>; planningError?: boolean; logoutError?: boolean } = {}) {
  let authenticated = options.authenticated ?? false
  let tasks = [...(options.initialTasks ?? [])]
  let entries: TimeEntry[] = []
  let savedSchedule: ConfirmedSchedule | null = null
  let pilot: PilotState = { participant: null, training: null, workload: null, testing: null }
  const calls: Array<{ path: string; method: string; init?: RequestInit }> = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost'); const method = init?.method ?? 'GET'
    calls.push({ path: `${url.pathname}${url.search}`, method, init })
    if (url.pathname === '/api/auth/me') return authenticated ? json(user) : json({ error: { message: 'Authentication is required.' } }, 401)
    if (url.pathname === '/api/auth/login' || url.pathname === '/api/auth/register') { authenticated = true; return json(user, url.pathname.endsWith('register') ? 201 : 200) }
    if (url.pathname === '/api/auth/logout') {
      if (options.logoutError) return json({ error: { message: 'Logout failed.' } }, 500)
      authenticated = false; return new Response(null, { status: 204 })
    }
    if (url.pathname === '/api/ai/extract-tasks' && method === 'POST') {
      if (options.aiResponse) return options.aiResponse
      if (options.aiError) return json({ error: { message: 'AI extraction is unavailable. You can still add tasks manually.' } }, 503)
      return json({ suggestions: [aiSuggestion], provider: 'mock' })
    }
    if (url.pathname === '/api/planning/preferences' && method === 'GET') return json(planningPreferences)
    if (url.pathname === '/api/pilot') return json(pilot)
    if (url.pathname === '/api/pilot/training') {
      const { participant } = JSON.parse(String(init?.body))
      pilot = { ...pilot, participant, training: { captured_at: user.created_at, rows: [{}] } }
      return json(pilot)
    }
    if (url.pathname === '/api/pilot/workload') {
      const { start_date, end_date, task_ids } = JSON.parse(String(init?.body))
      pilot = { ...pilot, workload: { workloads: [{ start_date, end_date, tasks: task_ids.map((task: string) =>
        ({ task, estimated_minutes: 60 })) }] } }
      return json(pilot)
    }
    if (url.pathname === '/api/pilot/testing') {
      pilot = { ...pilot, testing: { captured_at: user.created_at, rows: [{}] } }
      return json(pilot)
    }
    if (url.pathname === '/api/planning/confirmed/latest' && method === 'GET') return json(savedSchedule)
    if (url.pathname === '/api/planning/preferences' && method === 'PUT') return json({ ...planningPreferences, ...JSON.parse(String(init?.body)), is_default: false })
    if (url.pathname === '/api/planning/preview' && method === 'POST') {
      if (options.planningError) return json({ error: { message: 'Unable to generate this proposal.' } }, 422)
      return json(planningPreview)
    }
    if (url.pathname === '/api/planning/confirm' && method === 'POST') {
      const body = JSON.parse(String(init?.body))
      savedSchedule = { id: 'schedule-1', start_date: body.start_date, end_date: body.end_date, status: 'CONFIRMED', created_at: '2026-11-29T00:00:00Z', timezone: 'UTC', items: body.slots.map((slot: object) => ({ ...slot, title: 'Scheduled report' })) }
      return json(savedSchedule, 201)
    }
    if (url.pathname === '/api/tasks' && method === 'GET') {
      if (options.listError) return json({ error: { message: 'Unable to load tasks.' } }, 500)
      return json({ items: tasks, total: tasks.length, limit: 100, offset: 0 })
    }
    if (url.pathname === '/api/tasks' && method === 'POST') {
      if (options.createError) return json({ error: { message: 'Could not create task.' } }, 500)
      const inputBody = JSON.parse(String(init?.body))
      const created = { ...baseTask, ...inputBody, id: `task-${tasks.length + 1}` }
      tasks = [created, ...tasks]; return json(created, 201)
    }
    const taskId = url.pathname.split('/').at(-1)!
    const history = /^\/api\/tasks\/([^/]+)\/time-entries(?:\/([^/]+))?$/.exec(url.pathname)
    if (history) {
      if (method === 'GET') return json(entries)
      const [, id, entryId] = history
      const body = JSON.parse(String(init?.body))
      if (method === 'POST') {
        entries = [{ id: body.entry_id, source: 'MANUAL', started_at: new Date().toISOString(),
          stopped_at: new Date().toISOString(), duration_seconds: body.duration_seconds,
          corrected_seconds: null, note: body.note }, ...entries]
      } else {
        entries = entries.map((entry) => entry.id === entryId
          ? { ...entry, corrected_seconds: body.duration_seconds, note: body.note } : entry)
      }
      const tracked = entries.reduce((total, entry) => total + (entry.corrected_seconds ?? entry.duration_seconds ?? 0), 0)
      const updated = { ...tasks.find((task) => task.id === id)!, tracked_seconds: tracked }
      tasks = tasks.map((task) => task.id === id ? updated : task)
      return json(updated)
    }
    const timer = /^\/api\/tasks\/([^/]+)\/timer\/(start|stop)$/.exec(url.pathname)
    if (timer && method === 'POST') {
      const [, id, action] = timer
      const current = tasks.find((task) => task.id === id)!
      const { entry_id } = JSON.parse(String(init?.body))
      const updated = {
        ...current,
        active_timer_id: action === 'start' ? entry_id : null,
        active_timer_started_at: action === 'start' ? new Date().toISOString() : null,
        tracked_seconds: action === 'stop' ? 90 : (current.tracked_seconds ?? 0),
      }
      tasks = tasks.map((task) => task.id === id ? updated : task)
      return json(updated)
    }
    if (url.pathname.startsWith('/api/tasks/') && method === 'PATCH') {
      const update = JSON.parse(String(init?.body)); const current = tasks.find((task) => task.id === taskId)!
      const updated = { ...current, ...update, updated_at: '2026-11-26T01:00:00Z' }
      tasks = tasks.map((task) => task.id === taskId ? updated : task); return json(updated)
    }
    if (url.pathname.startsWith('/api/tasks/') && method === 'DELETE') {
      tasks = tasks.filter((task) => task.id !== taskId); return new Response(null, { status: 204 })
    }
    return json({ error: { message: 'Not found' } }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return { calls }
}

beforeEach(() => { document.cookie = 'focusflow_csrf=test-csrf; path=/' })
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

it('freezes pilot artifacts in order and can download them after reopening Pilot', async () => {
  const { calls } = mockApi({ authenticated: true, initialTasks: [baseTask] })
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = vi.fn(() => 'blob:pilot')
    static revokeObjectURL = vi.fn()
  })
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Pilot' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Freeze training' }))
  fireEvent.change(await screen.findByLabelText('Pilot start date'), { target: { value: '2030-01-01' } })
  fireEvent.change(screen.getByLabelText('Pilot end date'), { target: { value: '2030-01-01' } })
  fireEvent.click(screen.getByRole('checkbox', { name: /Write project report/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Save workload plan' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Freeze testing' }))
  await screen.findByRole('button', { name: 'Download testing.json' })
  fireEvent.click(screen.getByRole('button', { name: 'Tasks' }))
  fireEvent.click(screen.getByRole('button', { name: 'Pilot' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Download testing.json' }))
  expect((click.mock.contexts[0] as HTMLAnchorElement).download).toBe('testing.json')
  expect(JSON.parse(String(calls.find(({ path }) => path === '/api/pilot/workload')?.init?.body))).toEqual({
    start_date: '2030-01-01', end_date: '2030-01-01', task_ids: [baseTask.id],
  })
})

it('keeps time history read-only and adds or corrects entries in a dialog', async () => {
  const { calls } = mockApi({ authenticated: true, initialTasks: [baseTask] })
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Time history' }))
  const history = screen.getByRole('region', { name: 'Time history for Write project report' })
  expect(within(history).queryByRole('spinbutton')).not.toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Add time' }))
  const addDialog = within(screen.getByRole('dialog', { name: 'Add missed time' }))
  fireEvent.change(addDialog.getByLabelText('Minutes'), { target: { value: '2' } })
  fireEvent.change(addDialog.getByLabelText('Note (optional)'), { target: { value: 'Forgot the timer' } })
  fireEvent.click(addDialog.getByRole('button', { name: 'Save' }))
  const editEntry = await screen.findByRole('button', { name: 'Edit entry' })
  expect(screen.getByTitle('Forgot the timer')).toHaveTextContent('Note:Forgot the timer')
  fireEvent.click(editEntry)
  const editDialog = within(screen.getByRole('dialog', { name: 'Edit time entry' }))
  expect(editDialog.getByLabelText('Minutes')).toHaveValue(2)
  fireEvent.change(editDialog.getByLabelText('Minutes'), { target: { value: '1' } })
  fireEvent.click(editDialog.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(calls.some((call) => call.method === 'PATCH')).toBe(false)
  fireEvent.click(editEntry)
  expect(editDialog.getByLabelText('Minutes')).toHaveValue(2)
  fireEvent.change(editDialog.getByLabelText('Minutes'), { target: { value: '1' } })
  fireEvent.change(editDialog.getByLabelText('Seconds'), { target: { value: '30' } })
  fireEvent.click(editDialog.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText(/Corrected \(original 2m\)/)).toBeVisible()
  expect(screen.getByText('Tracked 1m 30s')).toBeVisible()
})

it('filters and sorts tasks without modifying the underlying list', async () => {
  const { calls } = mockApi({ authenticated: true, initialTasks: [
    { ...baseTask, priority: 'MEDIUM' },
    { ...baseTask, id: 'task-2', title: 'Submit lab', priority: 'HIGH', status: 'COMPLETED', tracked_seconds: 120 },
  ] })
  render(<App />)
  await screen.findByRole('heading', { name: 'Write project report' })
  expect(screen.getByText('2m')).toBeVisible()
  fireEvent.change(screen.getByRole('combobox', { name: 'Sort tasks' }), { target: { value: 'priority' } })
  expect(within(screen.getAllByRole('article')[0]).getByRole('heading')).toHaveTextContent('Write project report')
  expect(within(screen.getAllByRole('article')[1]).getByRole('heading')).toHaveTextContent('Submit lab')
  fireEvent.click(screen.getByRole('button', { name: 'Completed' }))
  expect(screen.queryByRole('heading', { name: 'Write project report' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'All tasks' }))
  expect(screen.getByRole('heading', { name: 'Write project report' })).toBeVisible()
  expect(calls.some((call) => call.method === 'PATCH')).toBe(false)
})

it('opens on tasks and preserves unsaved notes when switching workspaces', async () => {
  mockApi({ authenticated: true })
  render(<App />)
  const tasks = await screen.findByRole('button', { name: 'Tasks' })
  const notes = screen.getByRole('button', { name: 'AI Notes' })
  expect(tasks).toHaveAttribute('aria-current', 'page')
  expect(screen.queryByRole('textbox', { name: 'Natural-language note' })).not.toBeInTheDocument()
  fireEvent.click(notes)
  const note = screen.getByRole('textbox', { name: 'Natural-language note' })
  fireEvent.change(note, { target: { value: 'Draft my report' } })
  fireEvent.click(screen.getByRole('button', { name: 'Schedule' }))
  expect(await screen.findByLabelText('Daily capacity')).toBeVisible()
  expect(note).not.toBeVisible()
  fireEvent.click(notes)
  expect(note).toBeVisible()
  expect(note).toHaveValue('Draft my report')
})

it('starts a task timer, restores it on remount, and stops the same entry', async () => {
  const { calls } = mockApi({ authenticated: true, initialTasks: [baseTask] })
  const first = render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Start timer for Write project report' }))
  const stopControl = await screen.findByRole('button', { name: 'Stop timer for Write project report' })
  expect(stopControl).toHaveTextContent('')
  expect(screen.getByText('Running')).toBeVisible()
  first.unmount()
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Stop timer for Write project report' }))
  expect(await screen.findByText('Tracked 1m 30s')).toBeInTheDocument()
  const start = calls.find(({ path }) => path.endsWith('/timer/start'))
  const stop = calls.find(({ path }) => path.endsWith('/timer/stop'))
  expect(start?.init?.body).toBeDefined()
  expect(stop?.init?.body).toBe(start?.init?.body)
})

describe('authentication', () => {
  it('logs in and opens the protected dashboard', async () => {
    mockApi()
    render(<App />)
    fireEvent.change(await screen.findByLabelText('Email'), { target: { value: 'anshu@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'password123' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: /today’s focus/i })).toBeInTheDocument()
    expect(await screen.findByText('No tasks yet')).toBeInTheDocument()
  })

  it('registers a new user', async () => {
    mockApi()
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: /need an account/i }))
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Anshu' } })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'anshu@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'password123' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('heading', { name: /today’s focus/i })).toBeInTheDocument()
  })

  it('keeps the authenticated UI when server-side logout fails', async () => {
    mockApi({ authenticated: true, logoutError: true })
    render(<App />)
    await screen.findByRole('heading', { name: /today’s focus/i })
    fireEvent.click(screen.getByRole('button', { name: 'Log out' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Logout failed.')
    expect(screen.getByRole('heading', { name: /today’s focus/i })).toBeInTheDocument()
  })
})

describe('dashboard tasks', () => {
  it('shows loading and empty states', async () => {
    let release!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => { release = resolve })
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      if (String(input).includes('/api/auth/me')) return Promise.resolve(json(user))
      if (String(input).includes('/api/planning/preferences')) return Promise.resolve(json(planningPreferences))
      return pending
    }))
    render(<App />)
    expect(await screen.findByText('Loading tasks…')).toBeInTheDocument()
    release(json({ items: [], total: 0, limit: 100, offset: 0 }))
    expect(await screen.findByText('No tasks yet')).toBeInTheDocument()
  })

  it('creates, edits, updates status, and deletes tasks with CSRF credentials', async () => {
    const { calls } = mockApi({ authenticated: true })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined)
    render(<App />)
    await screen.findByText('No tasks yet')

    expect(screen.queryByRole('textbox', { name: 'Task title' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /new task/i }))
    expect(screen.getByRole('dialog', { name: 'Create new task' })).toBeVisible()
    expect(screen.getByLabelText('Task title')).toHaveFocus()
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Read research paper' } })
    fireEvent.change(screen.getByLabelText('Estimated minutes'), { target: { value: '45' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create task' }))
    expect(await screen.findByRole('heading', { name: 'Read research paper' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    expect(screen.getByRole('dialog', { name: 'Edit task' })).toBeVisible()
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Review research paper' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByRole('heading', { name: 'Review research paper' })).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Status for Review research paper'), { target: { value: 'COMPLETED' } })
    expect(await screen.findByText('Task status updated.')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Task progress' })).toHaveAttribute('aria-valuenow', '1')
    expect(screen.getByText('1 of 1 complete')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Review research paper' })).not.toBeInTheDocument())

    const mutation = calls.find((call) => call.method === 'POST' && call.path === '/api/tasks')
    expect((mutation?.init?.headers as Headers).get('X-CSRF-Token')).toBe('test-csrf')
    expect(mutation?.init?.credentials).toBe('include')
  })

  it('moves a newly completed task below unfinished tasks and restores it when reopened', async () => {
    mockApi({ authenticated: true, initialTasks: [baseTask, { ...baseTask, id: 'task-2', title: 'Read research paper', priority: 'LOW' }] })
    render(<App />)
    await screen.findByRole('heading', { name: 'Write project report' })
    const titles = () => screen.getAllByRole('article').map((row) => within(row).getByRole('heading').textContent)
    expect(titles()).toEqual(['Write project report', 'Read research paper'])
    fireEvent.click(screen.getByLabelText('Complete Write project report'))
    await waitFor(() => expect(titles()).toEqual(['Read research paper', 'Write project report']))
    fireEvent.change(screen.getByLabelText('Sort tasks'), { target: { value: 'priority' } })
    expect(titles()).toEqual(['Read research paper', 'Write project report'])
    fireEvent.click(screen.getByLabelText('Complete Write project report'))
    await waitFor(() => expect(titles()).toEqual(['Write project report', 'Read research paper']))
  })

  it('renders API errors', async () => {
    mockApi({ authenticated: true, listError: true })
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load tasks.')
  })

  it('keeps the draft on failure and restores focus when the dialog is cancelled', async () => {
    mockApi({ authenticated: true, createError: true })
    render(<App />)
    const trigger = await screen.findByRole('button', { name: /new task/i })
    fireEvent.click(trigger)
    const dialog = within(screen.getByRole('dialog', { name: 'Create new task' }))
    fireEvent.change(dialog.getByRole('textbox', { name: 'Task title' }), { target: { value: 'Draft task' } })
    fireEvent.click(dialog.getByRole('button', { name: 'Create task' }))
    expect(await dialog.findByRole('alert')).toHaveTextContent('Could not create task.')
    expect(dialog.getByRole('textbox', { name: 'Task title' })).toHaveValue('Draft task')
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
    fireEvent.click(trigger)
    expect(screen.getByRole('textbox', { name: 'Task title' })).toHaveValue('')
  })
})

describe('AI task extraction', () => {
  it.each(['asdfghjkl', 'hkatioreatu ao;tqw;otnv;wnt;qtio4nti4tyib4yit34ty'])('rejects keyboard mashing without requesting extraction: %s', async (note) => {
    const { calls } = mockApi({ authenticated: true })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.click(screen.getByRole('button', { name: 'AI Notes' }))
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: note } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a meaningful note')
    expect(calls.filter((call) => call.path === '/api/ai/extract-tasks')).toHaveLength(0)
  })

  it('submits a note, shows loading, and displays suggestions', async () => {
    let release!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => { release = resolve })
    mockApi({ authenticated: true, aiResponse: pending })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.click(screen.getByRole('button', { name: 'AI Notes' }))
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Prepare my presentation.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))
    expect(screen.getByRole('button', { name: 'Extracting…' })).toBeDisabled()
    release(json({ suggestions: [aiSuggestion], provider: 'mock' }))
    expect(await screen.findByRole('heading', { name: 'Prepare presentation' })).toBeInTheDocument()
  })

  it('edits and explicitly accepts a suggestion through task creation', async () => {
    const { calls } = mockApi({ authenticated: true, aiResponse: Promise.resolve(json({
      suggestions: [aiSuggestion, { ...aiSuggestion, id: 'suggestion-2', title: 'Review notes' }],
      provider: 'mock',
    })) })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.click(screen.getByRole('button', { name: 'AI Notes' }))
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Prepare my presentation.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Edit suggestion 1' }))
    const title = screen.getByLabelText('Suggestion 1 title')
    fireEvent.change(title, { target: { value: 'Prepare final presentation' } })
    fireEvent.change(screen.getByLabelText('Suggestion 1 estimated minutes'), { target: { value: '75' } })
    expect(screen.getByRole('button', { name: 'Create selected (0)' })).toBeDisabled()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all' }))
    expect(screen.getByRole('button', { name: 'Create selected (2)' })).toBeEnabled()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select suggestion 2' }))
    fireEvent.click(screen.getByRole('button', { name: 'Create selected (1)' }))

    expect(await screen.findByText('Accepted and saved as a task.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Tasks' }))
    expect(await screen.findByRole('heading', { name: 'Prepare final presentation' })).toBeInTheDocument()
    const createCalls = calls.filter((call) => call.path === '/api/tasks' && call.method === 'POST')
    expect(createCalls).toHaveLength(1)
    const [createCall] = createCalls
    expect(JSON.parse(String(createCall?.init?.body))).toMatchObject({ title: 'Prepare final presentation', estimated_minutes: 75 })
  })

  it('rejects a suggestion without saving it', async () => {
    const { calls } = mockApi({ authenticated: true })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.click(screen.getByRole('button', { name: 'AI Notes' }))
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Prepare my presentation.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Reject suggestion 1' }))

    expect(screen.getByText('Rejected. This suggestion was not saved.')).toBeInTheDocument()
    expect(calls.filter((call) => call.path === '/api/tasks' && call.method === 'POST')).toHaveLength(0)
  })

  it('shows provider failure while manual task creation remains available', async () => {
    mockApi({ authenticated: true, aiError: true })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.click(screen.getByRole('button', { name: 'AI Notes' }))
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Extract this task.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('AI extraction is unavailable')
    fireEvent.click(screen.getByRole('button', { name: 'Tasks' }))
    expect(screen.getByRole('button', { name: /new task/i })).toBeEnabled()
  })
})

describe('deterministic planning', () => {
  it('loads and saves planning preferences', async () => {
    const { calls } = mockApi({ authenticated: true })
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Schedule' }))
    const capacity = await screen.findByLabelText('Daily capacity')
    expect(capacity).toHaveValue(480)
    fireEvent.change(capacity, { target: { value: '300' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save preferences' }))
    expect(await screen.findByText('Planning preferences saved.')).toBeInTheDocument()
    const save = calls.find((call) => call.path === '/api/planning/preferences' && call.method === 'PUT')
    expect(JSON.parse(String(save?.init?.body)).daily_capacity_minutes).toBe(300)
    expect((save?.init?.headers as Headers).get('X-CSRF-Token')).toBe('test-csrf')
    expect(save?.init?.credentials).toBe('include')
  })

  it('generates scheduled and unscheduled sections and removes a slot', async () => {
    mockApi({ authenticated: true })
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Schedule' }))
    await screen.findByLabelText('Daily capacity')
    fireEvent.click(screen.getByRole('button', { name: 'Generate schedule' }))
    expect(await screen.findByRole('heading', { name: 'Weekly schedule preview' })).toBeInTheDocument()
    const list = within(screen.getByRole('region', { name: 'Scheduled tasks' }))
    const timeline = within(screen.getByRole('region', { name: 'Calendar timeline' }))
    expect(list.getByText('Scheduled report')).toBeInTheDocument()
    expect(timeline.getByText('Scheduled report')).toBeInTheDocument()
    expect(screen.getByText('Long research task')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Remove proposed slot' }))
    expect(screen.queryByText('Scheduled report')).not.toBeInTheDocument()
    expect(screen.getByText('No tasks remain in this proposal. Generate another schedule or keep working with your task list.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'No slots to confirm' })).toBeDisabled()
  })

  it('confirms only the reviewed proposal and restores its task times after reload', async () => {
    const { calls } = mockApi({ authenticated: true })
    const first = render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Schedule' }))
    await screen.findByLabelText('Daily capacity')
    fireEvent.click(screen.getByRole('button', { name: 'Generate schedule' }))
    await within(await screen.findByRole('region', { name: 'Scheduled tasks' })).findByText('Scheduled report')
    fireEvent.click(screen.getByRole('button', { name: 'Confirm and save schedule' }))
    expect(await screen.findByText('Schedule confirmed with 1 task.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Latest saved schedule' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Remove proposed slot' })).not.toBeInTheDocument()
    const confirm = calls.find((call) => call.path === '/api/planning/confirm')
    expect(JSON.parse(String(confirm?.init?.body)).slots).toHaveLength(1)
    first.unmount()
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Schedule' }))
    expect(await screen.findByRole('heading', { name: 'Saved schedule calendar' })).toBeVisible()
    expect(within(screen.getByRole('region', { name: 'Scheduled tasks' })).getByText('Scheduled report')).toBeVisible()
  })

  it('shows planning API failures without affecting task tools', async () => {
    mockApi({ authenticated: true, planningError: true })
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Schedule' }))
    await screen.findByLabelText('Daily capacity')
    fireEvent.click(screen.getByRole('button', { name: 'Generate schedule' }))
    expect(await screen.findByText('Unable to generate this proposal.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Tasks' }))
    expect(screen.getByRole('button', { name: /new task/i })).toBeEnabled()
  })
})
