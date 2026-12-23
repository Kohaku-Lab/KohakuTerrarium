import { ref, watch } from "vue"

import { gemsAPI, symbolPicture } from "@/features/gems/api"

// New messages close together ask once.
const WAIT_MS = 400

/**
 * The emoji and stickers of a Gem's chat apps, as pictures by the name in a text.
 * `gem()` is its id, empty for any other session; `count()` how many messages there are.
 */
export function useGemSymbols({ gem, count }) {
  const pictures = ref({})
  let known = ""

  async function load(id) {
    try {
      const rows = await gemsAPI.symbols(id)
      const found = JSON.stringify(rows)
      if (gem() !== id || found === known) return
      known = found
      pictures.value = Object.fromEntries(
        rows.map((row) => [row.token, symbolPicture(id, row.key)]),
      )
    } catch {
      // The names stay in the text.
    }
  }

  watch(
    [gem, count],
    ([id], _before, onCleanup) => {
      if (!id) {
        known = ""
        pictures.value = {}
        return
      }
      const timer = setTimeout(load, WAIT_MS, id)
      onCleanup(() => clearTimeout(timer))
    },
    { immediate: true },
  )
  return pictures
}
