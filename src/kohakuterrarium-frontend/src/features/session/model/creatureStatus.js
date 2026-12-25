/** What the sign of a creature shows: its colour, its glyph and its words; `bar` fills a stripe where `dot` cannot. */

import { IDLE_RING } from "@/design/signs"

export const STATUS_STYLE = Object.freeze({
  busy: { glyph: "●", text: "text-aquamarine", ring: "ring-aquamarine/50", dot: "bg-aquamarine" },
  idle: {
    glyph: "○",
    text: "text-aquamarine",
    ring: "ring-aquamarine/30",
    dot: IDLE_RING,
    bar: "bg-aquamarine/35",
  },
  paused: { glyph: "‖", text: "text-amber", ring: "ring-amber/40", dot: "bg-amber" },
  stopped: { glyph: "■", text: "text-warm-400", ring: "ring-warm-400/30", dot: "bg-warm-400" },
  away: { glyph: "–", text: "text-warm-400", ring: "ring-warm-400/30", dot: "bg-warm-400" },
  asks: {
    glyph: "?",
    text: "text-amber-shadow dark:text-amber-light font-medium",
    ring: "ring-amber/50",
    dot: "bg-amber ring-2 ring-amber/45",
  },
  outage: { glyph: "◷", text: "text-amber", ring: "ring-amber/40", dot: "bg-amber" },
  error: { glyph: "!", text: "text-coral", ring: "ring-coral/50", dot: "bg-coral" },
})

export function statusStyle(status) {
  return STATUS_STYLE[status] || STATUS_STYLE.idle
}

/** What the sign of a creature shows: that it asks the user something, or that its service does not answer, goes before working and idle. */
export function shownStatus(creature) {
  const { outage, status } = creature
  if (asksUser(creature)) return "asks"
  return outage && (status === "busy" || status === "idle") ? "outage" : status
}

/** The frame of the card of a creature that waits for the user. */
export const ASKS_FRAME = "border-amber ring-2 ring-amber/40"

const STATUS_KEY = Object.freeze({ asks: "touch.ask.waits", outage: "outage.state" })

/** The words of a shown status. */
export const statusKey = (status) => STATUS_KEY[status] || `graph.status.${status}`

/** Whether a creature of the model waits for the user. */
export const asksUser = ({ asks, status }) => !!asks && (status === "busy" || status === "idle")
