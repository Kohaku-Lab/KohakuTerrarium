/**
 * useLogStream — opens a websocket to /ws/logs and keeps a reactive
 * circular buffer of parsed log lines.
 *
 * Each incoming message of src/kohakuterrarium/api/ws/logs.py is
 * `{type: "meta", source, path}` for a file, `{type: "line", source, ts,
 * level, module, text}`, or `{type: "error", text}`; `source` is "server"
 * or "creatures". Each kept line carries a `seq` that increases across the
 * stream's life. With `autoConnect: false` the caller opens and closes the
 * socket.
 */

import { computed, onMounted, onUnmounted, ref, shallowRef, triggerRef } from "vue"

import { lastingSocket } from "@/platform/ws/lastingSocket"
import { openSocket } from "@/platform/ws/wsUrl"

const BUFFER_SIZE = 5000

export function useLogStream({ autoConnect = true } = {}) {
  const lines = shallowRef(
    /** @type {Array<{source: string, ts: string, level: string, module: string, text: string}>} */ ([]),
  )
  const error = ref("")

  let seq = 0

  const line = lastingSocket(() => openSocket("/ws/logs"), {
    opened() {
      // Every connection replays the log's recent tail, so it replaces what was kept.
      lines.value = []
      error.value = ""
    },
    message: ({ data }) => take(data),
  })
  const connected = computed(() => line.status.value === "open")

  function take(raw) {
    let data
    try {
      data = JSON.parse(raw)
    } catch {
      return
    }
    if (data.type === "error") {
      error.value = data.text || ""
      return
    }
    if (data.type !== "line") return
    lines.value.push({
      seq: seq++,
      source: data.source || "server",
      ts: data.ts || "",
      level: data.level || "info",
      module: data.module || "",
      text: data.text || "",
    })
    // Circular trim
    if (lines.value.length > BUFFER_SIZE) lines.value = lines.value.slice(-BUFFER_SIZE)
    else triggerRef(lines)
  }

  function clear() {
    lines.value = []
  }

  if (autoConnect) onMounted(line.open)
  onUnmounted(line.close)

  return { lines, connected, error, clear, connect: line.open, disconnect: line.close }
}
