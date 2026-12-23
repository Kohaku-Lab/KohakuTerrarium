/** Stop a running tool or sub-agent of the session; `error` holds why the last try failed, as `tell(job, reason)` puts it. */

import { ref } from "vue"

import { jobOwnerTab } from "@/features/session/model/status/statusModel"
import { terrariumAPI } from "@/platform/api/api"

export function useStopJob(ctx, tell = (_job, reason) => reason) {
  const error = ref("")
  const ownerOf = (job) => jobOwnerTab(job, ctx.chat.tabs, ctx.instance.value?.creatures)

  async function stop(job) {
    error.value = ""
    try {
      await terrariumAPI.stopCreatureTask(ctx.sessionId.value, ownerOf(job), job.id)
      const running = ctx.chat.runningJobs?.[job.id]
      if (running) running.cancelling = true
    } catch (err) {
      error.value = tell(job, err?.response?.data?.detail || err?.message || String(err))
    }
  }
  return { error, stop, ownerOf }
}
