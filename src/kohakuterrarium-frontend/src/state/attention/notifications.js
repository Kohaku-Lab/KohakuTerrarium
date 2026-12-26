/**
 * Notifications store — toasts and notification-center history.
 *
 * - push({level, title, body, actions}) adds one. Auto-dismisses
 *   after timeoutMs (default 6s). Level: info | warn | error | ok.
 *   actions: [{label, run}], the buttons of the toast; each closes it.
 *   onClose() runs once when the toast goes, after the action that closed it.
 *   until() is a getter: the toast goes as soon as it is true.
 * - dismiss(id) removes a toast (but keeps it in history).
 */

import { defineStore } from "pinia"
import { effectScope, ref, watch } from "vue"

const DEFAULT_TIMEOUT = 6000
const HISTORY_LIMIT = 200

export const useNotificationsStore = defineStore("notifications", () => {
  const toasts = ref(/** @type {Array<object>} */ ([]))
  const history = ref(/** @type {Array<object>} */ ([]))

  let nextId = 1

  function push({
    level = "info",
    title = "",
    body = "",
    actions = [],
    timeoutMs = DEFAULT_TIMEOUT,
    onClose = null,
    until = null,
  } = {}) {
    const id = `n${nextId++}`
    const entry = {
      id,
      level,
      title,
      body,
      actions,
      onClose,
      ts: new Date().toISOString(),
    }
    toasts.value = [...toasts.value, entry]
    history.value = [entry, ...history.value].slice(0, HISTORY_LIMIT)
    if (timeoutMs > 0) {
      setTimeout(() => dismiss(id), timeoutMs)
    }
    if (until) dismissOnce(id, until)
    return id
  }

  // It outlives the component that said it.
  function dismissOnce(id, until) {
    const scope = effectScope(true)
    const isOver = () => until() || !toasts.value.some((toast) => toast.id === id)
    scope.run(() => {
      watch(
        isOver,
        (over) => {
          if (!over) return
          dismiss(id)
          queueMicrotask(() => scope.stop())
        },
        { immediate: true },
      )
    })
  }

  function dismiss(id) {
    const toast = toasts.value.find((t) => t.id === id)
    if (!toast) return
    toasts.value = toasts.value.filter((t) => t !== toast)
    toast.onClose?.()
  }

  function clearHistory() {
    history.value = []
  }

  return { toasts, history, push, dismiss, clearHistory }
})
