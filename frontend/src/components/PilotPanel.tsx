import { useEffect, useState } from 'react'
import { ApiError, api, type PilotState, type Task } from '../api'

function download(name: string, artifact: object) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(artifact, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function PilotPanel({ tasks, onSessionExpired }: { tasks: Task[]; onSessionExpired: () => void }) {
  const [pilot, setPilot] = useState<PilotState | null>(null)
  const [participant, setParticipant] = useState('p01')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [selected, setSelected] = useState<string[]>([])
  const [preferences, setPreferences] = useState<Awaited<ReturnType<typeof api.planning.getPreferences>> | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([api.pilot.get(), api.planning.getPreferences()]).then(([state, settings]) => {
      if (active) { setPilot(state); setPreferences(settings) }
    }).catch((caught: unknown) => {
      if (!active) return
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Could not load the pilot.')
    })
    return () => { active = false }
  }, [attempt, onSessionExpired])

  async function save(operation: () => Promise<PilotState>, success: string) {
    setPending(true)
    setMessage('')
    setError('')
    try {
      setPilot(await operation())
      setMessage(success)
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Could not save the pilot artifact.')
    } finally {
      setPending(false)
    }
  }

  const eligible = tasks.filter((task) => task.status === 'TODO' && !task.active_timer_id && !task.tracked_seconds)
  const taskIds = eligible.map((task) => task.id).filter((id) => selected.includes(id))
  const workload = pilot?.workload?.workloads[0]
  const inputClass = 'rounded-lg border border-slate-600 bg-slate-950 p-2'

  return (
    <div className="space-y-4">
      <div>
        <h1 id="pilot-title" className="text-3xl font-semibold">Pilot</h1>
        <p className="mt-2 text-sm text-slate-300">Freeze and download three JSON files for the scheduling comparison. Keep these files private.</p>
      </div>
      {error && <p role="alert" className="text-red-300">{error}</p>}
      {message && <p role="status">{message}</p>}
      {!pilot && (error
        ? <button type="button" className="action-secondary" onClick={() => { setError(''); setAttempt(attempt + 1) }}>Retry</button>
        : <p role="status">Loading pilot…</p>)}
      {pilot && <>
        <section className="workspace-card space-y-3 rounded-xl p-4" aria-labelledby="pilot-training">
          <h2 id="pilot-training" className="text-lg font-semibold">Training snapshot</h2>
          {pilot.training ? <>
            <p>{pilot.training.rows.length} eligible tasks saved as {pilot.participant}.</p>
            <button type="button" className="action-secondary" onClick={() => download('training.json', pilot.training!)}>Download training.json</button>
          </> : <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
            event.preventDefault()
            void save(() => api.pilot.training(participant), 'Training snapshot frozen.')
          }}>
            <label className="flex flex-col gap-1">Participant pseudonym
              <input className={inputClass} value={participant} onChange={(event) => setParticipant(event.target.value)}
                pattern="[A-Za-z0-9_\-]{1,32}" maxLength={32} required disabled={pending} />
            </label>
            <button className="action-primary" disabled={pending}>Freeze training</button>
            <p className="w-full text-sm text-slate-400">Complete timer-only tasks first. Freezing saves the current batch for this pilot.</p>
          </form>}
        </section>
        {pilot.training && <section className="workspace-card space-y-3 rounded-xl p-4" aria-labelledby="pilot-workload">
          <h2 id="pilot-workload" className="text-lg font-semibold">Pre-work plan</h2>
          {workload ? <>
            <p>{workload.tasks.length} tasks saved for {workload.start_date} to {workload.end_date}.</p>
            <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
              {workload.tasks.map((item) => <li key={item.task} className="break-words">
                {tasks.find((task) => task.id === item.task)?.title ?? 'Task unavailable'} · {item.estimated_minutes} min saved
              </li>)}
            </ul>
            <button type="button" className="action-secondary" onClick={() => download('workloads.json', pilot.workload!)}>Download workloads.json</button>
          </> : <form className="space-y-3" onSubmit={(event) => {
            event.preventDefault()
            void save(() => api.pilot.workload(start, end, taskIds), 'Workload plan frozen. You can now time these tasks.')
          }}>
            <fieldset className="space-y-3" disabled={pending}>
              <p className="text-sm text-slate-300">Save the plan before starting any selected task. It records your current Schedule settings
                {preferences ? ` (${preferences.timezone}, ${preferences.daily_capacity_minutes} minutes per day)` : ''}.</p>
              <div className="flex flex-wrap gap-3">
                <label className="flex flex-col gap-1">Pilot start date
                  <input className={inputClass} type="date" value={start} onChange={(event) => setStart(event.target.value)} required />
                </label>
                <label className="flex flex-col gap-1">Pilot end date
                  <input className={inputClass} type="date" value={end} onChange={(event) => setEnd(event.target.value)} min={start} required />
                </label>
              </div>
              <fieldset className="space-y-2">
                <legend className="font-medium">Tasks to include</legend>
                {!eligible.length && <p>Create To do tasks in the Tasks workspace first.</p>}
                {eligible.map((task) => <label key={task.id} className="flex min-h-10 items-center gap-2 break-words">
                  <input type="checkbox" checked={taskIds.includes(task.id)} onChange={(event) => {
                    const checked = event.target.checked
                    setSelected((previous) => checked ? [...previous, task.id] : previous.filter((id) => id !== task.id))
                  }} />
                  <span className="min-w-0">{task.title} · {task.estimated_minutes} min</span>
                </label>)}
              </fieldset>
              <button className="action-primary" disabled={!taskIds.length}>Save workload plan</button>
            </fieldset>
          </form>}
        </section>}
        {workload && <section className="workspace-card space-y-3 rounded-xl p-4" aria-labelledby="pilot-testing">
          <h2 id="pilot-testing" className="text-lg font-semibold">Testing snapshot</h2>
          {pilot.testing ? <>
            <p>{pilot.testing.rows.length} measured outcomes saved.</p>
            <button type="button" className="action-secondary" onClick={() => download('testing.json', pilot.testing!)}>Download testing.json</button>
          </> : <>
            <p className="text-sm text-slate-300">Time and complete every planned task using its saved estimate before freezing testing.</p>
            <button type="button" className="action-primary" disabled={pending}
              onClick={() => void save(api.pilot.testing, 'Testing snapshot frozen.')}>Freeze testing</button>
          </>}
        </section>}
      </>}
    </div>
  )
}
