import { useState } from 'react'
import type { PlanningPreview, PlanningSlot } from '../api'
import { addDays } from '../planningDates'

const dayHeading = new Intl.DateTimeFormat(undefined, { timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric' })
const axisTime = new Intl.DateTimeFormat(undefined, { timeZone: 'UTC', hour: 'numeric', minute: '2-digit' })
const tone = {
  HIGH: 'border-violet-400/60 bg-violet-950 text-violet-100',
  MEDIUM: 'border-teal-400/60 bg-teal-950 text-teal-100',
  LOW: 'border-sky-400/60 bg-sky-950 text-sky-100',
}

function minutesOfDay(value: string) {
  const [hour, minute] = value.split(':').map(Number)
  return hour * 60 + minute
}

type CalendarSchedule = Pick<PlanningPreview, 'start_date' | 'end_date' | 'timezone'>
  & { slots: (Pick<PlanningSlot, 'task_id' | 'title' | 'start_at' | 'end_at'> & Partial<Pick<PlanningSlot, 'priority'>>)[] }

export default function ScheduleCalendar({ schedule, startTime, endTime, confirmed, breakMinutes }: {
  schedule: CalendarSchedule; startTime: string; endTime: string; confirmed: boolean; breakMinutes?: number
}) {
  const [offset, setOffset] = useState(0)
  const time = new Intl.DateTimeFormat(undefined, { timeZone: schedule.timezone, hour: 'numeric', minute: '2-digit' })
  const wallTime = new Intl.DateTimeFormat('en-CA', {
    timeZone: schedule.timezone, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  })
  function localPosition(instant: string) {
    const parts = Object.fromEntries(wallTime.formatToParts(new Date(instant)).map(({ type, value }) => [type, value]))
    return { date: `${parts.year}-${parts.month}-${parts.day}`, minutes: Number(parts.hour) * 60 + Number(parts.minute) }
  }

  const allBlocks = schedule.slots.map((slot) => {
    const start = localPosition(slot.start_at)
    const end = localPosition(slot.end_at)
    const elapsedMinutes = (Date.parse(slot.end_at) - Date.parse(slot.start_at)) / 60_000
    return { slot, date: start.date, start: start.minutes, end: end.minutes > start.minutes ? end.minutes : start.minutes + elapsedMinutes }
  })
  // A saved block can shift to an adjacent local day when the display timezone changes.
  const startDate = allBlocks.reduce((date, block) => block.date < date ? block.date : date, schedule.start_date)
  const endDate = allBlocks.reduce((date, block) => block.date > date ? block.date : date, schedule.end_date)
  const days = Array.from({ length: 7 }, (_, index) => addDays(startDate, offset + index)).filter((day) => day <= endDate)
  const blocks = allBlocks.filter((block) => days.includes(block.date))
  const firstHour = Math.floor(Math.min(minutesOfDay(startTime), ...blocks.map((block) => block.start)) / 60)
  const lastHour = Math.ceil(Math.max(minutesOfDay(endTime), ...blocks.map((block) => block.end)) / 60)
  const hours = Array.from({ length: Math.max(1, lastHour - firstHour) }, (_, index) => firstHour + index)
  const hourHeight = 48
  const hasNext = addDays(startDate, offset + 7) <= endDate

  return (
    <section className="min-w-0 space-y-3 p-4" aria-labelledby="calendar-title">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 id="calendar-title" className="font-semibold">{confirmed ? 'Saved schedule calendar' : 'Weekly schedule preview'}</h3>
          <p className="mt-1 text-xs text-slate-400">Times shown in {schedule.timezone}{breakMinutes !== undefined && ` · ${breakMinutes}-minute breaks`}</p>
        </div>
        {(offset > 0 || hasNext) && <div className="flex gap-1.5">
          <button type="button" className="action-secondary px-2 py-1 text-xs" disabled={offset === 0} onClick={() => setOffset(offset - 7)}>Previous week</button>
          <button type="button" className="action-secondary px-2 py-1 text-xs" disabled={!hasNext} onClick={() => setOffset(offset + 7)}>Next week</button>
        </div>}
      </div>
      <div aria-label="Calendar timeline" role="region" tabIndex={0}
        className="overflow-auto rounded-lg border border-slate-800 bg-[#0b1421] focus-visible:outline-2 focus-visible:outline-teal-300">
        <div className="grid" style={{ gridTemplateColumns: `4.5rem repeat(${days.length}, minmax(6.5rem, 1fr))` }}>
          <div className="border-b border-slate-800 bg-slate-800/30" />
          {days.map((day) => <div key={day} className="border-b border-l border-slate-800 bg-slate-800/30 px-1.5 py-2 text-center text-xs font-medium">
            <time dateTime={day}>{dayHeading.format(new Date(`${day}T00:00:00Z`))}</time>
          </div>)}
          <div className="border-r border-slate-800">
            {hours.map((hour) => <div key={hour} style={{ height: hourHeight }} className="border-b border-slate-800/70 px-2 pt-1 text-right text-[10px] text-slate-400">
              {axisTime.format(new Date(hour * 3_600_000))}
            </div>)}
          </div>
          {days.map((day) => <div key={day} className="relative border-r border-slate-800 last:border-r-0">
            {hours.map((hour) => <div key={hour} style={{ height: hourHeight }} className="border-b border-slate-800/70" />)}
            {blocks.filter((block) => block.date === day).map(({ slot, start, end }) => {
              const range = `${time.format(new Date(slot.start_at))} – ${time.format(new Date(slot.end_at))}`
              return <div key={slot.task_id} title={`${slot.title} · ${range}`}
                style={{ top: (start / 60 - firstHour) * hourHeight, height: Math.max(2, (end - start) / 60 * hourHeight) }}
                className={`absolute inset-x-0.5 overflow-hidden rounded-md border border-l-[3px] px-1.5 text-[10px] leading-tight ${tone[slot.priority ?? 'MEDIUM']}`}>
                <p className="truncate font-semibold">{slot.title}</p>
                <p className="truncate opacity-80">{range}</p>
              </div>
            })}
          </div>)}
        </div>
      </div>
    </section>
  )
}
