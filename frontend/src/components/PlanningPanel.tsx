import { FormEvent, useEffect, useState } from 'react'
import { ApiError, api, type ConfirmedSchedule, type PlanningPreferences, type PlanningPreview } from '../api'
import { addDays } from '../planningDates'
import ScheduleCalendar from './ScheduleCalendar'

type Props = { onSessionExpired: () => void }
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function dateInZone(timezone: string) {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date())
  const value = Object.fromEntries(parts.map((part) => [part.type, part.value]))
  return `${value.year}-${value.month}-${value.day}`
}

const icons = {
  calendar: 'M8 3v4m8-4v4M4 10h16M6 5h12a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V7a2 2 0 012-2Z',
  clock: 'M12 8v5l3 2m6-3a9 9 0 11-18 0 9 9 0 0118 0Z',
  layers: 'm12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5',
}

function Badge({ icon }: { icon: keyof typeof icons }) {
  return <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-teal-300/10 text-teal-200">
    <svg aria-hidden="true" className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={icons[icon]} /></svg>
  </span>
}

function formatSlot(value: string, timezone: string) {
  return new Intl.DateTimeFormat(undefined, { timeZone: timezone, weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(value))
}

export default function PlanningPanel({ onSessionExpired }: Props) {
  const [preferences, setPreferences] = useState<PlanningPreferences | null>(null)
  const [savedPreferences, setSavedPreferences] = useState<PlanningPreferences | null>(null)
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [preview, setPreview] = useState<PlanningPreview | null>(null)
  const [confirmed, setConfirmed] = useState<ConfirmedSchedule | null>(null)
  const [loadingConfirmed, setLoadingConfirmed] = useState(true)
  const [confirmedError, setConfirmedError] = useState('')
  const [confirmedAttempt, setConfirmedAttempt] = useState(0)
  const [loadingPreferences, setLoadingPreferences] = useState(true)
  const [savingPreferences, setSavingPreferences] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const busy = savingPreferences || generating || confirming
  const dirty = JSON.stringify(preferences) !== JSON.stringify(savedPreferences)
  const shown = preview ?? (confirmed && { ...confirmed, slots: confirmed.items })

  useEffect(() => {
    let active = true
    api.planning.latestConfirmed().then((result) => {
      if (active) setConfirmed((current) => current ?? result)
    }).catch((caught: unknown) => {
      if (!active) return
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setConfirmedError('Unable to load your saved schedule.')
    }).finally(() => { if (active) setLoadingConfirmed(false) })
    return () => { active = false }
  }, [onSessionExpired, confirmedAttempt])

  useEffect(() => {
    let active = true
    api.planning.getPreferences().then((result) => {
      if (!active) return
      const detected = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
      const effective = result.is_default ? { ...result, timezone: detected } : result
      setSavedPreferences(result)
      setPreferences(effective)
      const today = dateInZone(effective.timezone)
      setStartDate(today); setEndDate(addDays(today, 6))
    }).catch((caught: unknown) => {
      if (!active) return
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Unable to load planning preferences.')
    }).finally(() => { if (active) setLoadingPreferences(false) })
    return () => { active = false }
  }, [onSessionExpired, loadAttempt])

  function handleError(caught: unknown, fallback: string) {
    if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
    else setError(caught instanceof Error ? caught.message : fallback)
  }

  async function savePreferences(event: FormEvent) {
    event.preventDefault()
    if (!preferences) return
    setError(''); setSuccess(''); setSavingPreferences(true)
    try {
      const saved = await api.planning.savePreferences({
        available_weekdays: preferences.available_weekdays,
        daily_start_time: preferences.daily_start_time,
        daily_end_time: preferences.daily_end_time,
        daily_capacity_minutes: preferences.daily_capacity_minutes,
        timezone: preferences.timezone,
      })
      setPreferences(saved); setSavedPreferences(saved); setPreview(null); setSuccess('Planning preferences saved.')
    } catch (caught) { handleError(caught, 'Unable to save planning preferences.') }
    finally { setSavingPreferences(false) }
  }

  async function generate() {
    if (endDate < startDate) return setError('End date must be on or after the start date.')
    setError(''); setSuccess(''); setGenerating(true)
    try { setPreview(await api.planning.preview(startDate, endDate)) }
    catch (caught) { handleError(caught, 'Unable to generate a schedule proposal.') }
    finally { setGenerating(false) }
  }

  function removeSlot(taskId: string) {
    setPreview((current) => current ? {
      ...current,
      slots: current.slots.filter((slot) => slot.task_id !== taskId).map((slot, position) => ({ ...slot, position })),
    } : current)
    setSuccess('Proposed slot removed. Review the remaining proposal before confirmation.')
  }

  async function confirm() {
    if (!preview) return
    setError(''); setSuccess(''); setConfirming(true)
    try {
      const saved = await api.planning.confirm(preview)
      setConfirmed(saved)
      setConfirmedError('')
      setSuccess(`Schedule confirmed with ${saved.items.length} task${saved.items.length === 1 ? '' : 's'}.`)
      setPreview(null)
    } catch (caught) { handleError(caught, 'Unable to confirm this schedule.') }
    finally { setConfirming(false) }
  }

  return (
    <div className="space-y-4 sm:space-y-5">
      <div className="flex items-center gap-3">
        <Badge icon="calendar" />
        <div>
          <h1 id="plan-title" className="text-3xl font-semibold tracking-tight sm:text-4xl">Schedule</h1>
          <p className="mt-1 text-sm text-slate-400">Set your working hours and review a plan before saving it.</p>
        </div>
      </div>

      <section aria-labelledby="availability-title" className="focus-surface rounded-2xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3">
          <div className="flex items-center gap-3"><Badge icon="clock" /><h2 id="availability-title" className="font-semibold">Set your availability</h2></div>
          {preferences && <span className={`rounded-full px-2.5 py-1 text-xs ${dirty ? 'bg-amber-400/10 text-amber-200' : 'bg-teal-400/10 text-teal-200'}`}>
            {dirty ? 'Unsaved changes' : preferences.is_default ? 'Default availability' : 'Saved'}
          </span>}
        </div>
        {loadingPreferences ? <p role="status" className="p-4 text-sm text-slate-400">Loading planning preferences…</p> : preferences ? (
          <form onSubmit={savePreferences} className="space-y-3 p-4">
            <fieldset disabled={busy}>
              <legend className="text-sm font-medium">Working days</legend>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {WEEKDAYS.map((label, day) => {
                  const selected = preferences.available_weekdays.includes(day)
                  return <label key={label} className={`cursor-pointer rounded-lg border px-2.5 py-1.5 text-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-teal-300 ${selected ? 'border-violet-400/50 bg-violet-500/20 text-violet-100' : 'border-slate-700 bg-slate-950/20 text-slate-400'}`}>
                    <input aria-label={label} type="checkbox" className="sr-only" checked={selected}
                      onChange={() => setPreferences({ ...preferences, available_weekdays: selected
                        ? preferences.available_weekdays.filter((value) => value !== day) : [...preferences.available_weekdays, day].sort() })} />
                    {selected && <span aria-hidden="true" className="mr-1">✓</span>}{label}
                  </label>
                })}
              </div>
            </fieldset>
            <fieldset disabled={busy} className="grid min-w-0 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <label className="task-dialog-field">Start time
                <input required aria-label="Daily start time" type="time" value={preferences.daily_start_time.slice(0, 5)}
                  onChange={(event) => setPreferences({ ...preferences, daily_start_time: event.target.value ? `${event.target.value}:00` : '' })} />
              </label>
              <label className="task-dialog-field">End time
                <input required aria-label="Daily end time" type="time" value={preferences.daily_end_time.slice(0, 5)}
                  onChange={(event) => setPreferences({ ...preferences, daily_end_time: event.target.value ? `${event.target.value}:00` : '' })} />
              </label>
              <label className="task-dialog-field">Daily capacity (minutes)
                <input required aria-label="Daily capacity" type="number" min={1} max={1440} value={preferences.daily_capacity_minutes || ''}
                  onChange={(event) => setPreferences({ ...preferences, daily_capacity_minutes: Number(event.target.value) })} />
              </label>
              <label className="task-dialog-field">IANA timezone
                <input required value={preferences.timezone} onChange={(event) => setPreferences({ ...preferences, timezone: event.target.value })} />
              </label>
            </fieldset>
            <div className="flex justify-end">
              <button disabled={busy || !preferences.available_weekdays.length} className="action-secondary">
                {savingPreferences ? 'Saving…' : 'Save preferences'}
              </button>
            </div>
          </form>
        ) : <div className="p-4"><button type="button" className="action-secondary" onClick={() => {
          setError(''); setLoadingPreferences(true); setLoadAttempt((attempt) => attempt + 1)
        }}>Retry loading availability</button></div>}
      </section>

      {preferences && <section aria-labelledby="planning-period-title"
        className="focus-surface grid items-end gap-3 rounded-2xl p-4 sm:grid-cols-2 xl:grid-cols-[minmax(12rem,1fr)_minmax(0,0.85fr)_minmax(0,0.85fr)_auto]">
        <div className="flex items-center gap-3 sm:col-span-2 xl:col-span-1">
          <Badge icon="calendar" />
          <div>
            <h2 id="planning-period-title" className="font-semibold">Planning period</h2>
            <p className="mt-0.5 text-xs text-slate-400">{dirty ? 'Preview uses your last saved availability.' : 'Choose the date range to plan.'}</p>
          </div>
        </div>
        <label className="task-dialog-field">Start date
          <input aria-label="Planning start" type="date" value={startDate} disabled={busy}
            onChange={(event) => { setStartDate(event.target.value); setPreview(null) }} />
        </label>
        <label className="task-dialog-field">End date
          <input aria-label="Planning end" type="date" min={startDate || undefined} value={endDate} disabled={busy}
            onChange={(event) => { setEndDate(event.target.value); setPreview(null) }} />
        </label>
        <button type="button" onClick={() => void generate()} disabled={busy || !startDate || !endDate} className="action-primary sm:col-span-2 sm:justify-self-end xl:col-span-1">
          {generating ? 'Generating…' : 'Generate schedule'}
        </button>
      </section>}

      {error && <p role="alert" className="rounded-xl border border-red-800 bg-red-950/60 p-3 text-sm text-red-200">{error}</p>}
      {success && <p role="status" className="rounded-xl border border-emerald-800 bg-emerald-950/60 p-3 text-sm text-emerald-200">{success}</p>}

      {!shown && (loadingConfirmed ? <p role="status" className="text-sm text-slate-400">Loading saved schedule…</p>
        : confirmedError ? <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className="text-sm text-red-200">{confirmedError}</p>
          <button type="button" className="action-secondary" onClick={() => {
            setConfirmedError(''); setLoadingConfirmed(true); setConfirmedAttempt((attempt) => attempt + 1)
          }}>Retry saved schedule</button>
        </div> : <p className="text-sm text-slate-400">No saved schedule yet. Generate a plan and confirm it to see it here.</p>)}

      {shown && <div className="focus-surface overflow-hidden rounded-2xl">
        {!preview && <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
          <h2 className="font-semibold">Latest saved schedule</h2>
          <span className="rounded-full bg-teal-300/10 px-2.5 py-1 text-xs text-teal-200">Confirmed</span>
        </div>}
        <div className="grid xl:grid-cols-[minmax(14rem,0.85fr)_minmax(0,2fr)]">
          <section aria-label="Scheduled tasks" className="min-w-0 space-y-3 border-b border-slate-800 p-4 xl:border-b-0 xl:border-r">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2"><Badge icon="layers" /><h3 className="font-semibold">Scheduled tasks</h3></div>
              <span className="rounded-full bg-teal-300/10 px-2 py-0.5 text-xs text-teal-200">{shown.slots.length} {shown.slots.length === 1 ? 'task' : 'tasks'}</span>
            </div>
            {shown.slots.length === 0
              ? <p className="rounded-lg border border-dashed border-slate-700 p-3 text-sm text-slate-400">{preview
                ? 'No tasks remain in this proposal. Generate another schedule or keep working with your task list.'
                : 'No tasks remain in this saved schedule.'}</p>
              : <ul className="space-y-2">
                {shown.slots.map((slot) => (
                  <li key={slot.task_id} className="rounded-xl border border-slate-700 bg-slate-950/25 px-3 py-2">
                    <div className="flex flex-wrap items-start justify-between gap-1">
                      <h4 className="min-w-0 break-words text-sm font-semibold">{slot.title}</h4>
                      {'overdue' in slot && slot.overdue && <span className="rounded-full bg-rose-950 px-2 py-0.5 text-xs text-rose-200">Overdue</span>}
                    </div>
                    <p className="mt-1 text-xs text-slate-300">{formatSlot(slot.start_at, shown.timezone)}</p>
                    <p className="text-xs text-slate-400">Until {formatSlot(slot.end_at, shown.timezone)}</p>
                    {preview && <button type="button" disabled={busy} onClick={() => removeSlot(slot.task_id)}
                      className="mt-1 rounded-md px-1 py-1 text-xs text-rose-300 hover:bg-rose-400/10 disabled:opacity-50">Remove proposed slot</button>}
                  </li>
                ))}
              </ul>}
          </section>
          <ScheduleCalendar key={preview?.proposal_token ?? confirmed?.id} schedule={shown} confirmed={!preview}
            breakMinutes={preview?.break_minutes} startTime={savedPreferences?.daily_start_time ?? '09:00'}
            endTime={savedPreferences?.daily_end_time ?? '17:00'} />
        </div>

        {preview && preview.unscheduled.length > 0 && <section aria-labelledby="unscheduled-title" className="space-y-2 border-t border-slate-800 p-4">
          <h3 id="unscheduled-title" className="font-semibold">Unscheduled tasks</h3>
          <ul className="grid gap-2 sm:grid-cols-2">
            {preview.unscheduled.map((item) => <li key={item.task_id} className="rounded-lg border border-amber-900/70 bg-amber-950/25 px-3 py-2">
              <p className="break-words text-sm font-medium">{item.title}{item.overdue && <span className="ml-2 text-xs text-rose-300">Overdue</span>}</p>
              <p className="mt-1 text-xs text-amber-100/80">{item.message}</p>
            </li>)}
          </ul>
        </section>}
        {preview && <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 p-4">
          <p className="text-sm text-slate-400">Nothing is saved until you confirm this proposal.</p>
          <div className="flex flex-wrap gap-2">
            {confirmed && <button type="button" disabled={busy} className="action-secondary"
              onClick={() => { setPreview(null); setError(''); setSuccess('') }}>Back to saved schedule</button>}
            <button type="button" onClick={() => void confirm()} disabled={busy || preview.slots.length === 0} className="action-primary">
              {confirming ? 'Confirming…' : preview.slots.length ? 'Confirm and save schedule' : 'No slots to confirm'}
            </button>
          </div>
        </div>}
      </div>}
    </div>
  )
}
