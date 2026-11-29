import { FormEvent, useEffect, useState } from 'react'
import { ApiError, api, type PlanningPreferences, type PlanningPreview } from '../api'

type Props = { onSessionExpired: () => void }
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function dateInZone(timezone: string) {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date())
  const value = Object.fromEntries(parts.map((part) => [part.type, part.value]))
  return `${value.year}-${value.month}-${value.day}`
}

function addDays(value: string, days: number) {
  const date = new Date(`${value}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

function formatSlot(value: string, timezone: string) {
  return new Intl.DateTimeFormat(undefined, { timeZone: timezone, weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(value))
}

export default function PlanningPanel({ onSessionExpired }: Props) {
  const [preferences, setPreferences] = useState<PlanningPreferences | null>(null)
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [preview, setPreview] = useState<PlanningPreview | null>(null)
  const [loadingPreferences, setLoadingPreferences] = useState(true)
  const [savingPreferences, setSavingPreferences] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    let active = true
    api.planning.getPreferences().then((result) => {
      if (!active) return
      const detected = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
      const effective = result.is_default ? { ...result, timezone: detected } : result
      setPreferences(effective)
      const today = dateInZone(effective.timezone)
      setStartDate(today); setEndDate(addDays(today, 6))
    }).catch((caught: unknown) => {
      if (!active) return
      if (caught instanceof ApiError && caught.status === 401) onSessionExpired()
      else setError(caught instanceof Error ? caught.message : 'Unable to load planning preferences.')
    }).finally(() => { if (active) setLoadingPreferences(false) })
    return () => { active = false }
  }, [onSessionExpired])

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
      setPreferences(saved); setPreview(null); setSuccess('Planning preferences saved.')
    } catch (caught) { handleError(caught, 'Unable to save planning preferences.') }
    finally { setSavingPreferences(false) }
  }

  async function generate() {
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
      setSuccess(`Schedule confirmed with ${saved.items.length} task${saved.items.length === 1 ? '' : 's'}.`)
      setPreview(null)
    } catch (caught) { handleError(caught, 'Unable to confirm this schedule.') }
    finally { setConfirming(false) }
  }

  return (
    <section aria-labelledby="planning-title" className="mt-8 rounded-2xl border border-violet-900/70 bg-violet-950/20 p-5 sm:p-6">
      <div><p className="text-xs font-semibold uppercase tracking-[0.18em] text-violet-300">Deterministic planning</p><h2 id="planning-title" className="mt-1 text-xl font-semibold">Build a feasible weekly proposal</h2><p className="mt-2 text-sm text-slate-400">Preview first. Nothing is saved until you explicitly confirm.</p></div>
      {loadingPreferences ? <p className="mt-5 text-slate-400">Loading planning preferences…</p> : preferences && <form onSubmit={savePreferences} className="mt-5 grid gap-4 rounded-xl border border-slate-800 bg-slate-900 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <fieldset className="sm:col-span-2 lg:col-span-4"><legend className="text-sm font-medium">Available weekdays</legend><div className="mt-2 flex flex-wrap gap-2">{WEEKDAYS.map((label, day) => <label key={label} className={`cursor-pointer rounded-lg border px-3 py-2 text-sm ${preferences.available_weekdays.includes(day) ? 'border-violet-400 bg-violet-950 text-violet-100' : 'border-slate-700 text-slate-400'}`}><input aria-label={label} type="checkbox" className="sr-only" checked={preferences.available_weekdays.includes(day)} onChange={() => setPreferences({ ...preferences, available_weekdays: preferences.available_weekdays.includes(day) ? preferences.available_weekdays.filter((value) => value !== day) : [...preferences.available_weekdays, day].sort() })} />{label}</label>)}</div></fieldset>
        <label className="text-sm">Start time<input aria-label="Daily start time" type="time" value={preferences.daily_start_time.slice(0, 5)} onChange={(event) => setPreferences({ ...preferences, daily_start_time: `${event.target.value}:00` })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" /></label>
        <label className="text-sm">End time<input aria-label="Daily end time" type="time" value={preferences.daily_end_time.slice(0, 5)} onChange={(event) => setPreferences({ ...preferences, daily_end_time: `${event.target.value}:00` })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" /></label>
        <label className="text-sm">Daily capacity (minutes)<input aria-label="Daily capacity" type="number" min="1" max="1440" value={preferences.daily_capacity_minutes} onChange={(event) => setPreferences({ ...preferences, daily_capacity_minutes: Number(event.target.value) })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" /></label>
        <label className="text-sm">IANA timezone<input aria-label="IANA timezone" value={preferences.timezone} onChange={(event) => setPreferences({ ...preferences, timezone: event.target.value })} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" /></label>
        <button disabled={savingPreferences || preferences.available_weekdays.length === 0} className="rounded-lg border border-violet-500 px-4 py-2.5 text-sm font-semibold text-violet-100 disabled:opacity-50 sm:col-span-2 lg:col-span-1">{savingPreferences ? 'Saving…' : 'Save preferences'}</button>
      </form>}
      {preferences && <div className="mt-5 grid gap-4 rounded-xl border border-slate-800 bg-slate-900 p-4 sm:grid-cols-[1fr_1fr_auto]"><label className="text-sm">Planning start<input aria-label="Planning start" type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" /></label><label className="text-sm">Planning end<input aria-label="Planning end" type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" /></label><button type="button" onClick={() => void generate()} disabled={generating || !startDate || !endDate} className="self-end rounded-lg bg-violet-300 px-4 py-2.5 font-semibold text-slate-950 disabled:opacity-50">{generating ? 'Generating…' : 'Generate schedule'}</button></div>}
      {error && <p role="alert" className="mt-4 rounded-lg border border-red-800 bg-red-950/60 p-3 text-sm text-red-200">{error}</p>}
      {success && <p role="status" className="mt-4 rounded-lg border border-emerald-800 bg-emerald-950/60 p-3 text-sm text-emerald-200">{success}</p>}
      {preview && <div className="mt-6"><div className="flex flex-wrap items-center justify-between gap-3"><h3 className="text-lg font-semibold">Weekly schedule preview</h3><span className="text-xs text-slate-400">Times shown in {preview.timezone} · {preview.break_minutes}-minute breaks</span></div>{preview.slots.length === 0 ? <p className="mt-4 rounded-lg border border-dashed border-slate-700 p-6 text-center text-slate-400">No tasks remain in this proposal. Generate another schedule or keep working with your task list.</p> : <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">{preview.slots.map((slot) => <article key={slot.task_id} className="rounded-xl border border-slate-700 bg-slate-900 p-4"><div className="flex items-start justify-between gap-3"><h4 className="font-semibold">{slot.title}</h4>{slot.overdue && <span className="rounded-full bg-red-950 px-2 py-1 text-xs text-red-200">Overdue</span>}</div><p className="mt-2 text-sm text-violet-200">{formatSlot(slot.start_at, preview.timezone)}</p><p className="mt-1 text-xs text-slate-400">Until {formatSlot(slot.end_at, preview.timezone)}</p><button type="button" onClick={() => removeSlot(slot.task_id)} className="mt-4 rounded-lg border border-slate-600 px-3 py-1.5 text-sm">Remove proposed slot</button></article>)}</div>}{preview.unscheduled.length > 0 && <div className="mt-6"><h3 className="font-semibold">Unscheduled tasks</h3><div className="mt-3 space-y-2">{preview.unscheduled.map((item) => <div key={item.task_id} className="rounded-lg border border-amber-900 bg-amber-950/30 p-3"><div className="flex gap-2"><span className="font-medium">{item.title}</span>{item.overdue && <span className="text-xs text-red-300">Overdue</span>}</div><p className="mt-1 text-sm text-amber-100/80">{item.message}</p></div>)}</div></div>}<button type="button" onClick={() => void confirm()} disabled={confirming || preview.slots.length === 0} className="mt-6 rounded-lg bg-emerald-300 px-5 py-3 font-semibold text-slate-950 disabled:opacity-50">{confirming ? 'Confirming…' : preview.slots.length === 0 ? 'No slots to confirm' : 'Confirm and save schedule'}</button></div>}
    </section>
  )
}
