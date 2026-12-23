/** Tell when the file work of a turn or a job has landed. */

import { onBeforeUnmount, watch } from "vue"

const LANDS_MS = 500

/** Call `then` after a turn, in any conversation of `chat`, or a job has ended, and after a reload. */
export function useSettled(chat, then) {
  let timer = null
  watch(
    () => [
      Object.values(chat.processingByTab || {}).some(Boolean),
      Object.keys(chat.runningJobs || {}).length,
      chat._instanceGeneration,
    ],
    ([processing, jobs, generation], previous) => {
      const [wasProcessing, prevJobs, prevGeneration] = previous || []
      const ended = (!processing && wasProcessing) || jobs < (prevJobs ?? jobs)
      if (!ended && generation === prevGeneration) return
      clearTimeout(timer)
      timer = setTimeout(() => {
        timer = null
        then()
      }, LANDS_MS)
    },
  )
  onBeforeUnmount(() => clearTimeout(timer))
}
