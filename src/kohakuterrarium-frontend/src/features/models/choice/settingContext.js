import { computed, toValue, watch } from "vue"

import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import { provideModelSwitcherContext } from "@/features/models/switcher/modelSwitcherContext"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

/**
 * Let the usual model picker choose the model of a setting: `value` is the selector it has,
 * `save(selector)` keeps another, and `none` is what the picker reads without one. Answers
 * a function that opens the picker. With `context` the length of the context is chosen too.
 * For a creature that runs, `creature` is {access, live}: which models it may have
 * (`accessOf`) and {maxContext, contextWindow} of the one it has. `length` is what the
 * conversation is kept to with every model, for a creature that is kept to one.
 */
export function useSettingPicker({
  value,
  save,
  disabled = false,
  none = "",
  context = false,
  creature = null,
  length = null,
}) {
  let open = () => {}
  provideModelSwitcherContext({
    instance: computed(() => (toValue(disabled) ? null : { id: "setting" })),
    isTerrarium: computed(() => false),
    targetOptions: computed(() => []),
    selectedTarget: computed(() => "setting"),
    currentModel: computed(() => toValue(value)),
    noModel: computed(() => toValue(none)),
    currentMaxContext: () => toValue(creature)?.live?.maxContext,
    currentContextWindow: () => toValue(creature)?.live?.contextWindow,
    keptLength: () => toValue(length) ?? null,
    modelAccess: () => toValue(creature)?.access,
    selectTarget: () => {},
    switchModel: ({ selector }) => save(selector),
    inventory: useModelInventory(),
    onHostChange: (callback) => watch(getRuntimeScope, () => callback(), { flush: "sync" }),
    onOpenRequest: (callback) => {
      open = callback
      return () => (open = () => {})
    },
    setting: true,
    forNewOnes: !toValue(creature),
    noContext: !context,
  })
  return () => open()
}
