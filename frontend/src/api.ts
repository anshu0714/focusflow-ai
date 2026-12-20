export type User = {
  id: string
  name: string
  email: string
  created_at: string
  updated_at: string
}

export type TaskPriority = 'LOW' | 'MEDIUM' | 'HIGH'
export type TaskStatus = 'TODO' | 'IN_PROGRESS' | 'COMPLETED'

export type Task = {
  id: string
  title: string
  description: string | null
  due_at: string | null
  estimated_minutes: number
  priority: TaskPriority
  status: TaskStatus
  source: 'MANUAL' | 'AI_SUGGESTION'
  created_at: string
  updated_at: string
  tracked_seconds?: number
  active_timer_id?: string | null
  active_timer_started_at?: string | null
  completed_at?: string | null
}

export type TimeEntry = {
  id: string
  source: 'TIMED' | 'MANUAL'
  started_at: string
  stopped_at: string | null
  duration_seconds: number | null
  corrected_seconds: number | null
  note: string | null
}

export type TaskInput = {
  title: string
  description?: string | null
  due_at?: string | null
  estimated_minutes: number
  priority: TaskPriority
  status: TaskStatus
}

export type AISuggestion = {
  id: string
  title: string
  description: string | null
  estimated_minutes: number
  priority: TaskPriority
  due_at: string | null
  priority_explanation: string
  confidence: number | null
}

type AIExtractionResponse = { suggestions: AISuggestion[]; provider: string }

export type PlanningPreferences = {
  available_weekdays: number[]
  daily_start_time: string
  daily_end_time: string
  daily_capacity_minutes: number
  timezone: string
  created_at: string | null
  updated_at: string | null
  is_default: boolean
}

export type PlanningSlot = {
  task_id: string
  title: string
  start_at: string
  end_at: string
  position: number
  priority: TaskPriority
  due_at: string | null
  overdue: boolean
}

export type UnscheduledTask = {
  task_id: string
  title: string
  reason_code: string
  message: string
  overdue: boolean
}

export type PlanningPreview = {
  proposal_token: string
  start_date: string
  end_date: string
  timezone: string
  break_minutes: number
  slots: PlanningSlot[]
  unscheduled: UnscheduledTask[]
}

export type ConfirmedSchedule = {
  id: string
  start_date: string
  end_date: string
  status: 'CONFIRMED'
  created_at: string
  timezone: string
  items: Array<{ task_id: string; title: string; start_at: string; end_at: string; position: number }>
}

type TaskList = { items: Task[]; total: number; limit: number; offset: number }
type ErrorEnvelope = { error?: { message?: string; details?: { issues?: { message: string }[] } } }

const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
const CSRF_COOKIE_NAME = 'focusflow_csrf'

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

function readCookie(name: string): string | null {
  const item = document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith(`${encodeURIComponent(name)}=`))
  return item ? decodeURIComponent(item.slice(item.indexOf('=') + 1)) : null
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  const method = (init.method ?? 'GET').toUpperCase()
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrfToken = readCookie(CSRF_COOKIE_NAME)
    if (csrfToken) headers.set('X-CSRF-Token', csrfToken)
  }

  const response = await fetch(`${API_URL}${path}`, { ...init, headers, credentials: 'include' })
  if (!response.ok) {
    let message = 'Something went wrong. Please try again.'
    try {
      const body = (await response.json()) as ErrorEnvelope
      message = body.error?.message ?? message
      const issue = body.error?.details?.issues?.[0]
      if (response.status === 422 && issue?.message) message = issue.message.replace(/^Value error, /, '')
    } catch {
      // Keep the safe fallback for non-JSON responses.
    }
    throw new ApiError(response.status, message)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  pilot: {
    get: () => request<PilotState>('/api/pilot', { cache: 'no-store' }),
    training: (participant: string) => request<PilotState>('/api/pilot/training', {
      method: 'POST', body: JSON.stringify({ participant }),
    }),
    workload: (start_date: string, end_date: string, task_ids: string[]) =>
      request<PilotState>('/api/pilot/workload', {
        method: 'POST', body: JSON.stringify({ start_date, end_date, task_ids }),
      }),
    testing: () => request<PilotState>('/api/pilot/testing', { method: 'POST' }),
  },
  auth: {
    me: () => request<User>('/api/auth/me'),
    login: (email: string, password: string) =>
      request<User>('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
    register: (name: string, email: string, password: string) =>
      request<User>('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify({ name, email, password }),
      }),
    logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  },
  tasks: {
    timeEntries: (id: string, offset: number) =>
      request<TimeEntry[]>(`/api/tasks/${id}/time-entries?offset=${offset}`),
    addTime: (id: string, entryId: string, duration: number, note: string) =>
      request<Task>(`/api/tasks/${id}/time-entries`, {
        method: 'POST',
        body: JSON.stringify({ entry_id: entryId, duration_seconds: duration, note }),
      }),
    correctTime: (id: string, entryId: string, duration: number | null, note: string) =>
      request<Task>(`/api/tasks/${id}/time-entries/${entryId}`, {
        method: 'PATCH',
        body: JSON.stringify({ duration_seconds: duration, note }),
      }),
    list: () => request<TaskList>('/api/tasks?limit=100'),
    create: (input: TaskInput) =>
      request<Task>('/api/tasks', { method: 'POST', body: JSON.stringify(input) }),
    update: (id: string, input: Partial<TaskInput>) =>
      request<Task>(`/api/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(input) }),
    delete: (id: string) => request<void>(`/api/tasks/${id}`, { method: 'DELETE' }),
    timer: (id: string, action: 'start' | 'stop', entryId: string) =>
      request<Task>(`/api/tasks/${id}/timer/${action}`, {
        method: 'POST',
        body: JSON.stringify({ entry_id: entryId }),
      }),
  },
  ai: {
    extractTasks: (note: string) =>
      request<AIExtractionResponse>('/api/ai/extract-tasks', {
        method: 'POST',
        body: JSON.stringify({ note }),
      }),
  },
  planning: {
    latestConfirmed: () => request<ConfirmedSchedule | null>('/api/planning/confirmed/latest', { cache: 'no-store' }),
    getPreferences: () => request<PlanningPreferences>('/api/planning/preferences'),
    savePreferences: (preferences: Omit<PlanningPreferences, 'created_at' | 'updated_at' | 'is_default'>) =>
      request<PlanningPreferences>('/api/planning/preferences', {
        method: 'PUT',
        body: JSON.stringify(preferences),
      }),
    preview: (start_date?: string, end_date?: string) =>
      request<PlanningPreview>('/api/planning/preview', {
        method: 'POST',
        body: JSON.stringify({ start_date: start_date || null, end_date: end_date || null }),
      }),
    confirm: (preview: PlanningPreview) =>
      request<ConfirmedSchedule>('/api/planning/confirm', {
        method: 'POST',
        body: JSON.stringify({
          proposal_token: preview.proposal_token,
          start_date: preview.start_date,
          end_date: preview.end_date,
          slots: preview.slots.map(({ task_id, start_at, end_at, position }) => ({ task_id, start_at, end_at, position })),
        }),
      }),
  },
}

type PilotSnapshot = { captured_at: string; rows: unknown[] }

export type PilotState = {
  participant: string | null
  training: PilotSnapshot | null
  workload: { workloads: Array<{ tasks: Array<{ task: string; estimated_minutes: number }>; start_date: string; end_date: string }> } | null
  testing: PilotSnapshot | null
}
