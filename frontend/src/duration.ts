export function durationParts(totalSeconds: number) {
  return [Math.floor(totalSeconds / 3600), Math.floor(totalSeconds / 60) % 60, totalSeconds % 60]
}

export function formatDuration(totalSeconds: number) {
  const [hours, minutes, seconds] = durationParts(totalSeconds)
  return [hours ? `${hours}h` : '', minutes ? `${minutes}m` : '', seconds ? `${seconds}s` : '']
    .filter(Boolean).join(' ') || '0s'
}
