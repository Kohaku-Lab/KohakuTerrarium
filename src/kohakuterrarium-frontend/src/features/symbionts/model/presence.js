import { momentLabel } from "@/features/cluster/away/useMachineTexts"

/** Since when an outside agent does not hear a message at once. */
export const deafSince = (one, locale) =>
  momentLabel((one.deaf_since ?? one.last_seen) * 1000, locale)

/** Whether a message reaches a Symbiont at once, else since when not. */
export function presenceText(one, t, locale) {
  if (one.left) return t("symbionts.left")
  if (one.waiting) return t("guests.waiting")
  if (!one.here) return t("guests.away")
  return t(one.works ? "guests.busySince" : "guests.deafSince", { since: deafSince(one, locale) })
}
