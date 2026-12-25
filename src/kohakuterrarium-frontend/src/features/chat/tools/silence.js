import { elapsedLabel } from "@/features/session/model/widgets/widgetData"

/** The request in `tab` that a service has not begun to answer: the creature's own, or that of the sub-agent `job`. */
export function silenceOf(chat, tab, job = "") {
  return chat?.silenceByTab?.[tab]?.find((one) => one.job === job) || null
}

/** What is said of such a request, with how long it is by `now`; "" without one. */
export function silenceText(one, t, now = Date.now()) {
  if (!one) return ""
  const time = elapsedLabel(Date.parse(one.waits_since), now) || "0s"
  return `${t(`silence.${one.how}`, { service: one.service })} · ${time}`
}
