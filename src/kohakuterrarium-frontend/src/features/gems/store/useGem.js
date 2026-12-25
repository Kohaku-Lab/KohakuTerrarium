/** One Gem on its page: its row, diary and list, asked for again while the page shows. */

import { computed, onBeforeUnmount, ref, watch } from "vue"

import { gemsAPI } from "@/features/gems/api"
import { useGemsStore } from "@/features/gems/store/gems"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 5000
const PAGE = 40

export function useGem(id) {
  const { t } = useI18n()
  const gems = useGemsStore()
  const gem = ref(gems.byId(id))
  const entries = ref([])
  const more = ref(false)
  const work = ref([])
  const results = ref([])
  // What it used in the last days; null until that is known.
  const used = ref(null)
  const loaded = ref(false)
  const error = ref("")
  // Removed, here or by somebody else.
  const gone = ref(false)
  let leaving = false
  const unopened = computed(() => new Set(results.value.filter((r) => !r.opened).map((r) => r.id)))

  function take(answer) {
    gem.value = { ...gem.value, ...answer }
    gems.put(answer)
  }

  function failed(err) {
    const silent = !err?.response && err?.code === "ERR_NETWORK"
    error.value = silent ? t("gems.page.noAnswer") : apiErrorDetail(err)
  }

  function lost() {
    gone.value = true
    gems.drop(id)
  }

  /** Whether it lives in another KT on this computer, of which only its row is known. */
  async function isElsewhere(err) {
    if (err?.response?.status !== 409) return false
    await gems.load()
    const row = gems.byId(id)
    if (row?.state !== "elsewhere") return false
    gem.value = row
    error.value = ""
    return true
  }

  async function load() {
    if (leaving || gone.value) return undefined
    try {
      const [whole, diary, list, told] = await Promise.all([
        gemsAPI.get(id),
        gemsAPI.diary(id, { limit: PAGE }),
        gemsAPI.work(id),
        gemsAPI.results(id),
      ])
      take(whole)
      // Older pages that were asked for stay below the newest one.
      const oldest = diary.entries.at(-1)?.seq ?? 0
      const older = entries.value.filter((entry) => entry.seq < oldest)
      entries.value = [...diary.entries, ...older]
      if (!older.length) more.value = diary.more
      work.value = list
      results.value = told
      error.value = ""
      return true
    } catch (err) {
      if (!leaving && err?.response?.status === 404) lost()
      else if (!leaving && !(await isElsewhere(err))) failed(err)
      return false
    } finally {
      loaded.value = true
    }
  }

  /** Ask for its use; what is shown stays when there is no answer. */
  async function count() {
    used.value = await gemsAPI.used(id).catch(() => used.value)
  }

  async function loadOlder() {
    const page = await gemsAPI.diary(id, { limit: PAGE, before: entries.value.at(-1)?.seq })
    // What a second press brought is there already.
    const oldest = entries.value.at(-1)?.seq ?? Infinity
    const older = page.entries.filter((entry) => entry.seq < oldest)
    if (page.entries.length && !older.length) return
    entries.value = [...entries.value, ...older]
    more.value = page.more
  }

  /** Do something to it, then show what became of it. */
  async function act(request) {
    try {
      const answer = await request
      if (answer?.id === id) take(answer)
      await load()
      return true
    } catch (err) {
      failed(err)
      return false
    }
  }

  /** Wait for `request`, which removes it; nothing asks for it meanwhile. */
  async function leave(request) {
    leaving = true
    try {
      await request
      lost()
    } catch (err) {
      leaving = false
      failed(err)
    }
  }

  async function markOpened(ids) {
    if (!ids.length) return
    await Promise.allSettled(ids.map((result) => gemsAPI.opened(id, result)))
    gems.load()
  }

  const poller = createChangePoller(`gem:${id}`, load, LOOK_MS, { immediate: true })
  poller.start()
  onBeforeUnmount(poller.stop)
  // Removed somewhere else.
  watch(
    () => gems.byId(id)?.state,
    (now, before) => {
      if (!before || now === before) return
      if (!now || before === "elsewhere") load()
      if (before === "working") count()
    },
  )
  count()
  // Its picture was deleted, and it got another one.
  watch(
    () => gems.byId(id)?.look,
    (look) => look && gem.value && (gem.value = { ...gem.value, look }),
  )

  return {
    gem,
    entries,
    more,
    work,
    results,
    used,
    unopened,
    loaded,
    error,
    gone,
    load,
    loadOlder,
    act,
    leave,
    markOpened,
  }
}
