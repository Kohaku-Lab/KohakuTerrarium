/** One Gem on its page: its row, diary and list, asked for again while the page shows. */

import { computed, ref, watch } from "vue"

import { useVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { gemsAPI } from "@/features/gems/api"
import { useGemsStore } from "@/features/gems/store/gems"
import { apiErrorDetail } from "@/platform/api/apiErrors"

const LOOK_MS = 5000
const PAGE = 40

export function useGem(id) {
  const gems = useGemsStore()
  const gem = ref(null)
  const entries = ref([])
  const more = ref(false)
  const work = ref([])
  const results = ref([])
  const loaded = ref(false)
  const error = ref("")
  const unopened = computed(() => new Set(results.value.filter((r) => !r.opened).map((r) => r.id)))

  function take(answer) {
    gem.value = { ...gem.value, ...answer }
    gems.put(answer)
  }

  async function load() {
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
    } catch (err) {
      error.value = apiErrorDetail(err)
    } finally {
      loaded.value = true
    }
  }

  async function loadOlder() {
    const page = await gemsAPI.diary(id, { limit: PAGE, before: entries.value.at(-1)?.seq })
    entries.value = [...entries.value, ...page.entries]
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
      error.value = apiErrorDetail(err)
      return false
    }
  }

  async function markOpened(ids) {
    if (!ids.length) return
    await Promise.allSettled(ids.map((result) => gemsAPI.opened(id, result)))
    gems.load()
  }

  useVisibilityInterval(load, LOOK_MS, { immediate: true })
  watch(
    () => gems.byId(id)?.state,
    (now, before) => before && now && now !== before && load(),
  )

  return {
    gem,
    entries,
    more,
    work,
    results,
    unopened,
    loaded,
    error,
    load,
    loadOlder,
    act,
    markOpened,
  }
}
