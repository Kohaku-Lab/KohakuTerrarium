/**
 * The sessions in which creatures of this one go on, because a removal or a
 * cut wire left nothing between them, since the page is open.
 */

import { ref, watch } from "vue"

import { isDirectChannel } from "@/features/session/model/sessionChannels"
import { sessionAPI } from "@/platform/api/api"

const idOf = (creature) => creature.creature_id || creature.id

/** The channels of session `there` that were here before and are not now. */
function movedChannels(there, before, now) {
  const kept = new Set((now.channels || []).map((channel) => channel.name))
  const was = new Set((before.channels || []).map((channel) => channel.name))
  const creatures = new Set((before.creatures || []).map((creature) => creature.name))
  return (there.channels || [])
    .filter(({ name }) => was.has(name) && !kept.has(name))
    .filter((channel) => !isDirectChannel(channel, creatures))
    .map(({ name }) => name)
}

/** `splits` holds `{ id, creatures: [{ id, name }], channels: [name] }`, `drop(id)` takes one away. */
export function useSplits(ctx) {
  const splits = ref([])
  const drop = (id) => (splits.value = splits.value.filter((split) => split.id !== id))

  watch(ctx.instance, async (now, before) => {
    if (!now?.creatures?.length || !before) return
    if (before.id !== now.id) return void (splits.value = [])
    const here = new Set(now.creatures.map(idOf))
    // One that is back here ends its split.
    splits.value = splits.value.filter(({ creatures }) => !creatures.some(({ id }) => here.has(id)))
    const gone = (before.creatures || []).filter((creature) => !here.has(idOf(creature)))
    const found = await Promise.all(
      gone.map((creature) => sessionAPI.getActive(idOf(creature)).catch(() => null)),
    )
    if (ctx.instance.value?.id !== now.id) return
    const homes = new Map()
    found.forEach((there, index) => {
      const id = there?.session_id
      if (!id || id === now.id) return
      if (!homes.has(id)) {
        homes.set(id, { id, creatures: [], channels: movedChannels(there, before, now) })
      }
      homes.get(id).creatures.push({ id: idOf(gone[index]), name: gone[index].name })
    })
    splits.value = [...splits.value.filter(({ id }) => !homes.has(id)), ...homes.values()]
  })

  return { splits, drop }
}
