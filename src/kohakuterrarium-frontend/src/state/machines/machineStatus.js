const LOOKS = {
  online: { label: "machine.status.online", dot: "bg-sage", text: "text-sage-ink" },
  unreachable: {
    label: "machine.status.silent",
    dot: "bg-amber",
    text: "text-amber-shadow dark:text-amber-light",
  },
}
const UNKNOWN = { label: "machine.status.unknown", dot: "bg-warm-400", text: "text-warm-500" }

/** How a connected machine's status reads in a list: `{label, dot, text}`, `label` a text key. */
export function machineStatus(site) {
  return LOOKS[site.status] || UNKNOWN
}
