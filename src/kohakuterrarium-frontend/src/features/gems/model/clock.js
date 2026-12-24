/** By which clock a Gems lives, and the one of this device. */

/** The name of the time zone of this device. */
export const zoneHere = () => Intl.DateTimeFormat().resolvedOptions().timeZone || ""

/** What a clock `offset` minutes ahead of UTC shows now, `""` when it is the one of this device. */
export function otherClock(offset, now = new Date()) {
  if (!Number.isFinite(offset) || offset === -now.getTimezoneOffset()) return ""
  return new Date(now.getTime() + offset * 60_000).toISOString().slice(11, 16)
}
