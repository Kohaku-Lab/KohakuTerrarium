/** How many answers and messages of this page go out as soon as KT answers. */

import { computed, shallowRef } from "vue"

const counted = shallowRef(null)

export const unsentCount = computed(() => counted.value?.value ?? 0)

/** `count` is the ref of who knows the conversations of this page, see `useWaiting`; null when it ends. */
export const giveUnsentCount = (count) => void (counted.value = count)
