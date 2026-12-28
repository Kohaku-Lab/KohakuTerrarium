/**
 * The Trace tab of a live record as a view a creature may change: its filter
 * "Errors only", by the name ``trace_errors_only``.
 */

import { onUnmounted } from "vue"

import { registerView } from "@/features/chat/widgets/view/views"

export const ERRORS_ONLY = "trace_errors_only"

/** Register the Trace tab for ``owner`` while the calling component is mounted; ``null`` without an owner. */
export function useTraceView({ owner, filters, filterModel }) {
  if (!owner) return null
  const isOn = () => filters.value.errorsOnly === true
  const show = (on) => (filterModel.value = { ...filters.value, errorsOnly: on })
  const registration = registerView({
    id: `session.trace:${owner}`,
    owner,
    settings() {
      // Until it knows whose turns it shows, it shows none.
      if (!filters.value.agent) return {}
      return {
        [ERRORS_ONLY]: {
          values: ["on", "off"],
          now: isOn() ? "on" : "off",
          set: (value) => show(value === "on"),
          said: (value) => ({
            key: value === "on" ? "viewChange.errorsOn" : "viewChange.errorsOff",
          }),
        },
      }
    },
    mark() {
      const { agent, typeChips, search } = filters.value
      return JSON.stringify([agent, isOn(), typeChips, search])
    },
    keep() {
      const before = isOn()
      return () => show(before)
    },
  })
  onUnmounted(() => registration.unregister())
  return registration.entry
}
