/**
 * The Trace tab as an adjustable ``kt.view``: ``session.trace:<owner>``.
 *
 * State is ``{errors_only}``; the one action is ``set_errors_only {value}``,
 * applied through the tab's filter model. The revision moves whenever a
 * Trace filter changes or the tab binds to another session, and only then.
 */

import { onUnmounted, ref, watch } from "vue"

import { registerView } from "@/components/chat/widgets/view/views"

/** Register the Trace tab for ``owner`` while the calling component is mounted; ``null`` without an owner. */
export function useTraceView({ owner, filters, filterModel, detail, t }) {
  if (!owner) return null
  const revision = ref(0)
  watch(
    () => {
      const f = filters.value
      return JSON.stringify([
        detail.name,
        detail.bindingGeneration,
        f.agent,
        f.errorsOnly,
        f.typeChips,
        f.live,
        f.search,
      ])
    },
    () => revision.value++,
    { flush: "sync" },
  )
  const onOff = (value) => t(value ? "viewProposal.on" : "viewProposal.off")
  const registration = registerView({
    id: `session.trace:${owner}`,
    kind: "session.trace",
    owner,
    title: t("sessionViewer.tabs.trace"),
    state: () => ({ errors_only: filters.value.errorsOnly === true }),
    revision: () => revision.value,
    actions: {
      set_errors_only: {
        title: t("sessionViewer.trace.filters.errorsOnly"),
        args: { value: "boolean" },
        describe: ({ value }) => ({
          from: onOff(filters.value.errorsOnly === true),
          to: onOff(value),
        }),
        apply: ({ value }) => {
          const before = filters.value.errorsOnly === true
          filterModel.value = { ...filters.value, errorsOnly: value }
          return { value: before }
        },
      },
    },
  })
  onUnmounted(() => registration.unregister())
  return registration.entry
}
