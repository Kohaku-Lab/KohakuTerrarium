/** The stickers of the present server, the words Gems wrote for them, and those used last. */

import { computed, shallowReactive, shallowRef } from "vue"

import { stickerToken } from "@/features/markdown/stickers"
import { stickerPicture, stickersAPI } from "@/features/stickers/api"
import { useHostsStore } from "@/platform/hosts/hosts"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"
import { tablesAge } from "@/platform/ws/serverChanges/tables"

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
// The age of the server's tables when the list was asked for.
let askedAge = -1

const hostNow = () => useHostsStore().activeHostId

function put(host, answer) {
  if (host !== hostNow()) return
  // A server that knows no stickers may answer with its page.
  const next = { host, ...(Array.isArray(answer?.stickers) ? answer : NOTHING) }
  if (JSON.stringify(next) === JSON.stringify(shelf.value)) return
  shelf.value = next
  // A mark may have another sticker in this list; the others stay as they are drawn.
  const there = new Set(shelf.value.stickers.map((one) => one.key))
  for (const [mark, key] of matched) if (!there.has(key)) matched.delete(mark)
}

/** Asks the server for the list; without an answer the one before stays, else there are none. */
export function loadStickers() {
  const host = hostNow()
  if (coming?.host === host) return coming.done
  askedAge = tablesAge.value
  const done = stickersAPI
    .list()
    .then(
      (answer) => put(host, answer),
      () => shelf.value.host === host || put(host, NOTHING),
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
export function stickersHere() {
  if (shelf.value.host !== hostNow()) return null
  if (askedAge !== tablesAge.value) loadStickers()
  return shelf.value
}

/**
 * `stickers` so that those of one figure stand apart: always one of the figure with the
 * most left that is none of the last two, or not the last where one figure has too many.
 */
export function mixFigures(stickers) {
  const left = new Map()
  for (const one of stickers) {
    const figure = one.who[0] || ""
    left.set(figure, [...(left.get(figure) || []), one])
  }
  const most = (names) => names.reduce((a, b) => (left.get(b).length > left.get(a).length ? b : a))
  const out = []
  let last = []
  while (left.size) {
    const names = [...left.keys()]
    const many = left.get(most(names)).length * 3 - 2 > stickers.length - out.length
    const apart = names.filter((name) => !last.slice(many ? -1 : -2).includes(name))
    const next = most(apart.length ? apart : names)
    out.push(left.get(next).shift())
    if (!left.get(next).length) left.delete(next)
    last = [last.at(-1), next]
  }
  return out
}

/**
 * The licences of `stickers`, as `{pack, who, license, link, first}`: for each pack its own one, then
 * those of the figures `who` it names one for. `first` is set on the one a pack begins with.
 */
export function licencesOf(packs, stickers) {
  return packs.flatMap((pack) => {
    const own = stickers.filter(({ key }) => key.slice(0, key.lastIndexOf("/")) === pack.id)
    const whose = own.map(({ who }) => who.find((id) => pack.licenses?.[id]) || "")
    // The one of the pack stands before those of its figures.
    const found = [...new Set(whose)].sort((a, b) => !!a - !!b)
    return found.map((who, at) => ({
      pack,
      who,
      ...(who ? pack.licenses[who] : { license: pack.license, link: pack.link }),
      first: !at,
    }))
  })
}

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
