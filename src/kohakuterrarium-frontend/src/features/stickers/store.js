/** The stickers of the present server, the words Gems wrote for them, and those used last. */

import { computed, shallowReactive, shallowRef } from "vue"

import { stickerToken } from "@/features/chat/markdown/stickers"
import { stickerPicture, stickersAPI } from "@/features/stickers/api"
import { useHostsStore } from "@/platform/hosts/hosts"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const RECENT = "kt.stickers.recent"
const RECENT_KEPT = 12
// Marks that are read close together are asked for at once.
const GATHER_MS = 60

const NOTHING = { packs: [], stickers: [], offer: null }
const shelf = shallowRef({ host: undefined, ...NOTHING })
const recent = shallowRef(null)
// The sticker of each mark by the server, the look of its Gems and its words, null where none fits.
const matched = shallowReactive(new Map())
let coming = null

const hostNow = () => useHostsStore().activeHostId

function put(host, answer) {
  if (host !== hostNow()) return
  // A server that knows no stickers may answer with its page.
  shelf.value = { host, ...(Array.isArray(answer?.stickers) ? answer : NOTHING) }
}

/** Asks the server for the list; without an answer there are none. */
export function loadStickers() {
  const host = hostNow()
  if (coming?.host === host) return coming.done
  const done = stickersAPI
    .list()
    .then(
      (answer) => put(host, answer),
      () => put(host, NOTHING),
    )
    .finally(() => coming?.done === done && (coming = null))
  coming = { host, done }
  return done
}

export async function downloadStickers() {
  const host = hostNow()
  const answer = await stickersAPI.download()
  matched.clear()
  put(host, answer)
}

/** The list, null until somebody has asked for it; reactive. */
export const stickersHere = () => (shelf.value.host === hostNow() ? shelf.value : null)

/** The words of a sticker in `locale`. */
export const wordsOf = ({ says }, locale) => says[locale] || says.en || Object.values(says)[0]
export const tokenOf = (sticker, locale) => stickerToken(wordsOf(sticker, locale))

const byKey = computed(() => new Map((stickersHere()?.stickers || []).map((one) => [one.key, one])))
export const stickerOf = (key) => byKey.value.get(key) || null

/** The picture of every sticker by its token, in all languages. */
export const picturesByToken = computed(() => {
  const found = new Map()
  for (const one of stickersHere()?.stickers || [])
    for (const words of Object.values(one.says)) {
      const token = stickerToken(words)
      if (!found.has(token)) found.set(token, stickerPicture(one.key))
    }
  return found
})

// Marks

const asked = new Map()
let timer = null
const markKey = (look, words) => `${hostNow()}\n${look}\n${words}`

/** The key of the sticker for `words` of a Gems with `look`; undefined while it is not known. */
export const matchOf = (look, words) => matched.get(markKey(look, words))

/** How many marks were looked up; reactive. */
export const marksFound = () => matched.size

export function askMatch(look, words) {
  const key = markKey(look, words)
  if (matched.has(key) || asked.has(key)) return
  asked.set(key, { look, words })
  timer ??= setTimeout(match, GATHER_MS)
}

async function match() {
  timer = null
  const host = hostNow()
  const marks = [...asked.values()]
  asked.clear()
  for (const look of new Set(marks.map((mark) => mark.look))) {
    const words = marks.filter((mark) => mark.look === look).map((mark) => mark.words)
    const found = await stickersAPI.match(look, words).catch(() => null)
    if (host !== hostNow()) break
    if (!found) continue
    for (const one of words) matched.set(markKey(look, one), found[one] ?? null)
  }
}

// Used last

const recentKeys = () => (recent.value ??= readLocalJsonPref(RECENT, []))

export const recentStickers = () => recentKeys().map(stickerOf).filter(Boolean)

export function usedSticker({ key }) {
  recent.value = [key, ...recentKeys().filter((one) => one !== key)].slice(0, RECENT_KEPT)
  writeLocalJsonPref(RECENT, recent.value)
}
