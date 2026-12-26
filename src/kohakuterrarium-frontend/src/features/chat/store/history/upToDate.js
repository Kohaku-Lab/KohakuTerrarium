/**
 * Whether a history that was read shows everything the screen shows by now.
 *
 * What happened has its place in the log, and a read says up to which place it reaches
 * (`payload.live.position`). A stand is `{ changes, position }`: how many changes without
 * a place the page has made, and the place of the frame it showed last.
 */
export function isUpToDate(payload, asked, now) {
  if (now.changes !== asked.changes) return false
  return now.position === asked.position || now.position <= payload?.live?.position
}
