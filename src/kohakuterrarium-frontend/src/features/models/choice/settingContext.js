import { computed, toValue, watch } from "vue"

import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import { provideModelSwitcherContext } from "@/features/models/switcher/modelSwitcherContext"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

/**
 * Let the usual model picker choose the model of a setting: `value` is the selector it has,
 * `save(selector)` keeps another, and `none` is what the picker reads without one. Answers
 * a function that opens the picker.
 */
export function useSettingPicker({ value, save, disabled = false, none = "" }) {
  let open = () => {}
  provideModelSwitcherContext({
    instance: computed(() => (toValue(disabled) ? null : { id: "setting" })),
    isTerrarium: computed(() => false),
    targetOptions: computed(() => []),
    selectedTarget: computed(() => "setting"),
    currentModel: computed(() => toValue(value)),
    noModel: computed(() => toValue(none)),
    selectTarget: () => {},
    switchModel: ({ selector }) => save(selector),
    inventory: useModelInventory(),
    onHostChange: (callback) => watch(getRuntimeScope, () => callback(), { flush: "sync" }),
    onOpenRequest: (callback) => {
      open = callback
      return () => (open = () => {})
    },
    setting: true,
  })
  return () => open()
}
