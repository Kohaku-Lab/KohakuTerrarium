import { defineStore } from "pinia"
import { computed, ref } from "vue"

/**
 * How far the software update is, wherever the user is meanwhile. Its window
 * can be left while the update runs on, and opens again when that has ended.
 */
export const useUpdateProgressStore = defineStore("updateProgress", () => {
  /** "" before the first one, then "running" until "ok", "failed" or "lost" (its connection). */
  const status = ref("")
  const open = ref(false)
  const phase = ref("")
  const percent = ref(0)
  const message = ref("")
  const restartRequired = ref(false)
  /** The version that is installed, once the update has ended. */
  const version = ref("")
  const running = computed(() => status.value === "running")

  function end(how) {
    status.value = how
    open.value = true
  }

  /** Show the update that `connect(handlers)` reports, see `appUpdateAPI.openProgressStream`. */
  function follow(connect) {
    if (running.value) return
    status.value = "running"
    open.value = true
    phase.value = message.value = version.value = ""
    percent.value = 0
    restartRequired.value = false
    let ended = false
    connect({
      onFrame(frame) {
        if (ended) return
        if (frame.phase) phase.value = frame.phase
        if (typeof frame.percent === "number")
          percent.value = Math.round(Math.max(0, Math.min(100, frame.percent)))
        if (frame.message !== undefined) message.value = frame.message
        if (!frame.status) return
        ended = true
        restartRequired.value = Boolean(frame["restart-required"])
        version.value = frame.version || ""
        end(frame.status)
      },
      onClose() {
        if (ended) return
        ended = true
        end("lost")
      },
    })
  }

  return { status, open, phase, percent, message, restartRequired, version, running, follow }
})
