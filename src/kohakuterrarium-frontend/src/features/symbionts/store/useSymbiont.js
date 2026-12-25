/** One Symbiont for its page: its row, its timeline (oldest first) and its list. */

import { computed, onBeforeUnmount, ref, watch } from "vue"

import { symbiontsAPI } from "@/features/symbionts/api"
import { joinPages } from "@/features/symbionts/model/timeline"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 3000

export function useSymbiont(id) {
  const store = useSymbiontsStore()
  const symbiont = computed(() => store.byId(id))
  const entries = ref([])
  const more = ref(false)
  const work = ref([])
  const loaded = ref(false)
  const error = ref("")

  async function look() {
    try {
      const [page, items] = await Promise.all([symbiontsAPI.timeline(id), symbiontsAPI.work(id)])
      const joined = joinPages(entries.value, page.entries)
      if (!joined.kept) more.value = page.more
      if (joined.changed) entries.value = joined.entries
      work.value = items
      loaded.value = true
      error.value = ""
      return true
    } catch (err) {
      error.value = apiErrorDetail(err)
      return false
    }
  }

  async function older() {
    const page = await symbiontsAPI.timeline(id, { before: entries.value[0]?.seq })
    // What a second press brought is there already.
    const oldest = entries.value[0]?.seq ?? Infinity
    const older = page.entries.filter((entry) => entry.seq < oldest).reverse()
    if (page.entries.length && !older.length) return
    entries.value = [...older, ...entries.value]
    more.value = page.more
  }

  /** Run a request; whether it went well. */
  async function act(request) {
    try {
      await request
      await Promise.all([look(), store.load()])
      return true
    } catch (err) {
      error.value = apiErrorDetail(err)
      return false
    }
  }

  // What it told the user counts as seen once the page has it on the screen.
  watch([entries, () => symbiont.value?.unread], ([all, unread]) => {
    if (!unread || symbiont.value.left || document.hidden || !all.length) return
    symbiontsAPI.read(id, all.at(-1).seq).then(
      () => store.load(),
      () => {},
    )
  })

  const interval = createChangePoller(`symbiont:${id}`, look, LOOK_MS, { immediate: true })
  interval.start()
  const stopWatching = store.watch()
  onBeforeUnmount(() => {
    interval.stop()
    stopWatching()
  })
  return { symbiont, entries, more, work, loaded, error, look, older, act }
}
