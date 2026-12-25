/** The comparison of a creature with and without a plugin. */

import { computed, reactive, ref, shallowRef } from "vue"

import { raiseAPI } from "@/features/studio/store/api"

/**
 * What `raised` (of `useRaised`) gives for it; for the member of a team in the folder
 * `member()` the same, asked of that creature by itself.
 */
export function useBoth({ raised, member }) {
  if (!member()) return raised
  const state = shallowRef(null)
  const busy = ref(false)
  const errors = reactive({ trial: "" })

  async function during(work) {
    busy.value = true
    errors.trial = ""
    try {
      if (await raised.save()) state.value = await work(member())
    } catch (err) {
      errors.trial = err?.message || String(err)
    } finally {
      busy.value = false
    }
  }

  return {
    state,
    busy: computed(() => busy.value || raised.busy.value),
    errors,
    compare: (left, right, without) => during((at) => raiseAPI.compare(at, left, right, without)),
    sayToBoth: (messages) => during((at) => raiseAPI.sayToBoth(at, messages)),
    endComparison: () => during((at) => raiseAPI.endComparison(at)),
  }
}
