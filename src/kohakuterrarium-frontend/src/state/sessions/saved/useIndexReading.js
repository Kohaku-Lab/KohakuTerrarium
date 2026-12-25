import { computed, onScopeDispose, ref, watch } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

// An ordinary list is there sooner than this and asks for no count.
const FIRST_MS = 400
const EVERY_MS = 500

// One count for every part of the page that waits.
const reading = ref(null)
let waiting = 0
let timer = null

async function look() {
  timer = null
  const found = await sessionAPI.indexReading().catch(() => reading.value)
  if (!waiting) return
  reading.value = found
  timer ??= setTimeout(look, EVERY_MS)
}

function wait() {
  if (++waiting > 1) return
  clearTimeout(timer)
  timer = setTimeout(look, reading.value ? 0 : FIRST_MS)
}

function done() {
  if (--waiting) return
  clearTimeout(timer)
  // The next page may wait for the same count.
  timer = setTimeout(() => (reading.value = null), FIRST_MS)
}

/**
 * What a list of saved sessions says while `isWaiting()`: that it loads, or how many
 * of the session files the server has read when it looks at them after a start.
 */
export function useIndexReading(isWaiting) {
  const { t, locale } = useI18n()
  let counted = false

  function count(now) {
    if (now === counted) return
    counted = now
    if (now) wait()
    else done()
  }
  watch(() => Boolean(isWaiting()), count, { immediate: true })
  onScopeDispose(() => count(false))

  const counting = computed(() => Boolean(isWaiting() && reading.value?.total))
  const line = computed(() => {
    if (!counting.value) return t("sessions.loading")
    const number = new Intl.NumberFormat(locale.value)
    const { done, total, after_update: updated } = reading.value
    return t(updated ? "history.readingAfterUpdate" : "history.readingFiles", {
      done: number.format(done),
      total: number.format(total),
    })
  })
  return { counting, line }
}
