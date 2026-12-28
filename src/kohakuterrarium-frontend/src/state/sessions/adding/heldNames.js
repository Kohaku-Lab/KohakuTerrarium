/**
 * The names of the creatures and channels in a session, for a form that adds to it. Between
 * `hold` and `release` they stay as they were, so that what the form itself just added is
 * not told as a name that is taken.
 */

import { computed, shallowRef } from "vue"

import { visibleChannels } from "@/state/sessions/members/sessionChannels"

export function useHeldNames(instance) {
  const held = shallowRef(null)
  const now = computed(() => ({
    creatures: (instance.value?.creatures || []).map((one) => one.name),
    channels: visibleChannels(instance.value).map((one) => one.name),
  }))
  const names = computed(() => held.value || now.value)
  return {
    creatures: computed(() => names.value.creatures),
    channels: computed(() => names.value.channels),
    hold: () => (held.value ||= now.value),
    release: () => (held.value = null),
  }
}
