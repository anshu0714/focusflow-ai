import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Task } from './api'

const user = { id: 'user-1', name: 'Anshu', email: 'anshu@example.com', created_at: '2026-11-26T00:00:00Z', updated_at: '2026-11-26T00:00:00Z' }
const baseTask: Task = { id: 'task-1', title: 'Write project report', description: 'Draft Day 3', due_at: '2026-11-27T10:00:00Z', estimated_minutes: 60, priority: 'HIGH', status: 'TODO', source: 'MANUAL', created_at: '2026-11-26T00:00:00Z', updated_at: '2026-11-26T00:00:00Z' }
const aiSuggestion = { id: 'suggestion-1', title: 'Prepare presentation', description: 'Draft the MCA slides.', estimated_minutes: 60, priority: 'HIGH', due_at: null, priority_explanation: 'The presentation is required for the demonstration.', confidence: 0.85 }
const planningPreferences = { available_weekdays: [0, 1, 2, 3, 4], daily_start_time: '09:00:00', daily_end_time: '17:00:00', daily_capacity_minutes: 480, timezone: 'UTC', created_at: null, updated_at: null, is_default: false }
const planningPreview = { proposal_token: '11111111-1111-4111-8111-111111111111', start_date: '2026-11-30', end_date: '2026-12-06', timezone: 'UTC', break_minutes: 15, slots: [{ task_id: 'task-1', title: 'Scheduled report', start_at: '2026-11-30T09:00:00Z', end_at: '2026-11-30T10:00:00Z', position: 0, priority: 'HIGH', due_at: null, overdue: true }], unscheduled: [{ task_id: 'task-2', title: 'Long research task', reason_code: 'NO_AVAILABLE_SLOT', message: 'No continuous slot satisfies the constraints.', overdue: false }] }

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function mockApi(options: { authenticated?: boolean; initialTasks?: Task[]; listError?: boolean; aiError?: boolean; aiResponse?: Promise<Response>; planningError?: boolean; logoutError?: boolean } = {}) {
  let authenticated = options.authenticated ?? false
  let tasks = [...(options.initialTasks ?? [])]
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
    if (url.pathname === '/api/planning/preferences' && method === 'PUT') return json({ ...planningPreferences, ...JSON.parse(String(init?.body)), is_default: false })
    if (url.pathname === '/api/planning/preview' && method === 'POST') {
      if (options.planningError) return json({ error: { message: 'Unable to generate this proposal.' } }, 422)
      return json(planningPreview)
    }
    if (url.pathname === '/api/planning/confirm' && method === 'POST') {
      const body = JSON.parse(String(init?.body))
      return json({ id: 'schedule-1', start_date: body.start_date, end_date: body.end_date, status: 'CONFIRMED', created_at: '2026-11-29T00:00:00Z', timezone: 'UTC', items: body.slots.map((slot: object) => ({ ...slot, title: 'Scheduled report' })) }, 201)
    }
    if (url.pathname === '/api/tasks' && method === 'GET') {
      if (options.listError) return json({ error: { message: 'Unable to load tasks.' } }, 500)
      return json({ items: tasks, total: tasks.length, limit: 100, offset: 0 })
    }
    if (url.pathname === '/api/tasks' && method === 'POST') {
      const inputBody = JSON.parse(String(init?.body))
      const created = { ...baseTask, ...inputBody, id: `task-${tasks.length + 1}` }
      tasks = [created, ...tasks]; return json(created, 201)
    }
    const taskId = url.pathname.split('/').at(-1)!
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

    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Read research paper' } })
    fireEvent.change(screen.getByLabelText('Estimated minutes'), { target: { value: '45' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create task' }))
    expect(await screen.findByRole('heading', { name: 'Read research paper' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Review research paper' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByRole('heading', { name: 'Review research paper' })).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Status for Review research paper'), { target: { value: 'COMPLETED' } })
    expect(await screen.findByText('Task status updated.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Review research paper' })).not.toBeInTheDocument())

    const mutation = calls.find((call) => call.method === 'POST' && call.path === '/api/tasks')
    expect((mutation?.init?.headers as Headers).get('X-CSRF-Token')).toBe('test-csrf')
    expect(mutation?.init?.credentials).toBe('include')
  })

  it('renders API errors', async () => {
    mockApi({ authenticated: true, listError: true })
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load tasks.')
  })
})

describe('AI task extraction', () => {
  it('submits a note, shows loading, and displays suggestions', async () => {
    let release!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => { release = resolve })
    mockApi({ authenticated: true, aiResponse: pending })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Prepare my presentation.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))
    expect(screen.getByRole('button', { name: 'Extracting…' })).toBeDisabled()
    release(json({ suggestions: [aiSuggestion], provider: 'mock' }))
    expect(await screen.findByDisplayValue('Prepare presentation')).toBeInTheDocument()
  })

  it('edits and explicitly accepts a suggestion through task creation', async () => {
    const { calls } = mockApi({ authenticated: true })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Prepare my presentation.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))
    const title = await screen.findByLabelText('Suggestion 1 title')
    fireEvent.change(title, { target: { value: 'Prepare final presentation' } })
    fireEvent.change(screen.getByLabelText('Suggestion 1 estimated minutes'), { target: { value: '75' } })
    fireEvent.click(screen.getByRole('button', { name: 'Accept and save' }))

    expect(await screen.findByText('Accepted and saved as a task.')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Prepare final presentation' })).toBeInTheDocument()
    const createCall = calls.find((call) => call.path === '/api/tasks' && call.method === 'POST')
    expect(JSON.parse(String(createCall?.init?.body))).toMatchObject({ title: 'Prepare final presentation', estimated_minutes: 75 })
  })

  it('rejects a suggestion without saving it', async () => {
    const { calls } = mockApi({ authenticated: true })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Prepare my presentation.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))
    await screen.findByLabelText('Suggestion 1 title')
    fireEvent.click(screen.getByRole('button', { name: 'Reject' }))

    expect(screen.getByText('Rejected. This suggestion was not saved.')).toBeInTheDocument()
    expect(calls.filter((call) => call.path === '/api/tasks' && call.method === 'POST')).toHaveLength(0)
  })

  it('shows provider failure while manual task creation remains available', async () => {
    mockApi({ authenticated: true, aiError: true })
    render(<App />)
    await screen.findByText('No tasks yet')
    fireEvent.change(screen.getByLabelText('Natural-language note'), { target: { value: 'Extract this task.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Extract task suggestions' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('AI extraction is unavailable')
    expect(screen.getByRole('button', { name: 'Create task' })).toBeEnabled()
  })
})

describe('deterministic planning', () => {
  it('loads and saves planning preferences', async () => {
    const { calls } = mockApi({ authenticated: true })
    render(<App />)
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
    await screen.findByLabelText('Daily capacity')
    fireEvent.click(screen.getByRole('button', { name: 'Generate schedule' }))
    expect(await screen.findByRole('heading', { name: 'Weekly schedule preview' })).toBeInTheDocument()
    expect(screen.getByText('Scheduled report')).toBeInTheDocument()
    expect(screen.getByText('Long research task')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Remove proposed slot' }))
    expect(screen.queryByText('Scheduled report')).not.toBeInTheDocument()
    expect(screen.getByText('No tasks remain in this proposal. Generate another schedule or keep working with your task list.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'No slots to confirm' })).toBeDisabled()
  })

  it('confirms only the reviewed proposal', async () => {
    const { calls } = mockApi({ authenticated: true })
    render(<App />)
    await screen.findByLabelText('Daily capacity')
    fireEvent.click(screen.getByRole('button', { name: 'Generate schedule' }))
    await screen.findByText('Scheduled report')
    fireEvent.click(screen.getByRole('button', { name: 'Confirm and save schedule' }))
    expect(await screen.findByText('Schedule confirmed with 1 task.')).toBeInTheDocument()
    const confirm = calls.find((call) => call.path === '/api/planning/confirm')
    expect(JSON.parse(String(confirm?.init?.body)).slots).toHaveLength(1)
  })

  it('shows planning API failures without affecting task tools', async () => {
    mockApi({ authenticated: true, planningError: true })
    render(<App />)
    await screen.findByLabelText('Daily capacity')
    fireEvent.click(screen.getByRole('button', { name: 'Generate schedule' }))
    expect(await screen.findByText('Unable to generate this proposal.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Create task' })).toBeEnabled()
  })
})
