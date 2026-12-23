/** Whether a message reaches a Symbiont at once, else when it was last heard of. */
export function presenceText(one, t, now = Date.now()) {
  if (one.left) return t("symbionts.left")
  if (one.waiting) return t("guests.waiting")
  if (!one.here) return t("guests.away")
  const minutes = Math.floor((now / 1000 - one.last_seen) / 60)
  return minutes < 1 ? t("symbionts.justNow") : t("symbionts.minutesAgo", { n: minutes })
}
