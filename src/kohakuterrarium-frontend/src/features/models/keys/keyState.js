import { dateText } from "@/platform/time/dateText"
import { clockTime } from "@/platform/time/clockTime"

const DAY = 24 * 3600
const DATE = { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }

/** What a key is called; one from before keys had names is the first. */
export const keyName = (name, t) => name || t("keys.first")

/** A moment in seconds since 1970, with its date when it is not within a day. */
export const untilText = (until) =>
  until - Date.now() / 1000 < DAY ? clockTime(until) : dateText(new Date(until * 1000), DATE)

/**
 * How the key `one` of `/settings/keys` is, as `{kind, text}` with the kinds `used`, `limited`,
 * `spent`, `wrong` and "" for one that waits for its turn. `read` is when the server said it.
 */
export function keyState(one, t, read = Date.now()) {
  const { kind = "", left_s: left = 0, told } = one.state || {}
  if (!kind) return one.used ? { kind: "used", text: t("keys.used") } : { kind: "", text: "" }
  if (!told || !left) return { kind, text: t(`keys.${kind}`) }
  return { kind, text: t(`keys.${kind}Until`, { time: untilText(read / 1000 + left) }) }
}
