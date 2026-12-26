/** Tells the app of a phone whom the user speaks with, so that they are at hand outside KT too. */

import { computed, watch } from "vue"

import { lookOf } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useInstancesStore } from "@/state/sessions/instances"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { hand } from "@/platform/device/phoneApp"

// More than the app shows, since a notification can be of any of them.
const MOST = 12
const FACE = 144
const WAIT_MS = 2000

const drawn = new Map()

/** The picture at `url` as PNG data, which the app can read. */
function drawFace(url) {
  if (!url) return Promise.resolve("")
  if (!drawn.has(url))
    drawn.set(
      url,
      (async () => {
        const picture = new Image()
        picture.src = url
        await picture.decode()
        const canvas = document.createElement("canvas")
        canvas.width = canvas.height = FACE
        canvas.getContext("2d").drawImage(picture, 0, 0, FACE, FACE)
        return canvas.toDataURL("image/png")
      })().catch(() => {
        drawn.delete(url)
        return ""
      }),
    )
  return drawn.get(url)
}

/** `[{who, session, place, look}]`: the conversations that go on, the one used last first, then the other creatures in them. */
export function peopleNow() {
  const { creatureIn, nameOf } = useSessionNames()
  const instances = useInstancesStore()
  const rows = useConversationsStore()
    .ownRows.filter((row) => row.saved_name)
    .toSorted((a, b) => (b.last_active || "").localeCompare(a.last_active || ""))
    .slice(0, MOST)
  const people = []
  const others = []
  for (const row of rows) {
    const id = row.runtime_id || row.saved_name
    const creatures = instances.list.find((one) => one.id === row.runtime_id)?.creatures || []
    const lead = creatures.find((one) => one.is_lead) || creatures[0]
    const session = nameOf(row.runtime_id, { savedName: row.saved_name })
    const called = (one) => creatureIn(id, one.name)
    const place = `talk/${row.saved_name}`
    const who = lead ? called(lead) : row.creature || row.config_name || session
    people.push({ who, session, place, look: lead?.look || "" })
    for (const one of creatures)
      if (one !== lead) others.push({ who: called(one), session, place: "", look: one.look || "" })
  }
  return [...people, ...others.slice(0, MOST)]
}

/** One of them as the app takes it, with `face` and `ground` in place of its look. */
export async function pictured({ look, ...one }) {
  const found = looksShown.value ? lookOf(look) : null
  return { ...one, face: await drawFace(found?.files.face), ground: found?.color || "" }
}

const give = async (people) => hand("people", { people: await Promise.all(people.map(pictured)) })

/** Tell it now and whenever it changes; while KT is not looked at the timer waits. */
export function followPeople() {
  const people = computed(peopleNow)
  // The looks come after the first screen.
  const key = computed(() =>
    JSON.stringify(people.value.map((one) => [one, looksShown.value && !!lookOf(one.look)])),
  )
  let timer = 0
  const stop = watch(
    key,
    () => {
      clearTimeout(timer)
      if (people.value.length) timer = setTimeout(() => give(people.value), WAIT_MS)
    },
    { immediate: true },
  )
  return () => {
    clearTimeout(timer)
    stop()
  }
}
