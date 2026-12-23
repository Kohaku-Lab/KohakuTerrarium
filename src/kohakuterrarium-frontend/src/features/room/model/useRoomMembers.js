/** The creatures in and around one channel, and what puts them in and out of it. */

import { computed, ref } from "vue"

import { useNotificationsStore } from "@/features/attention/store/notifications"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { channelMembers, creatureStatus } from "@/features/session/model/sessionModel"
import { useV2T } from "@/features/session/model/v2Strings"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

const WAYS = ["listen", "send"]

/** "both", "listen", "send" or "" when it does neither. */
export function modeOf(member) {
  if (member.listens && member.sends) return "both"
  return member.listens ? "listen" : member.sends ? "send" : ""
}

/** `channel` is a getter of the channel's name. */
export function useRoomMembers(ctx, channel) {
  const t = useV2T()
  const notes = useNotificationsStore()
  const working = ref(new Set())
  const creatures = computed(() => ctx.instance.value?.creatures || [])
  const rootName = () => ctx.chat._rootSourceName

  const members = computed(() => channelMembers(ctx.instance.value, channel(), rootName()))
  const others = computed(() => {
    const inside = new Set(members.value.map((member) => member.name))
    return creatures.value
      .filter((creature) => !inside.has(creature.name))
      .map((creature) => ({
        name: creature.name,
        key: tabKeyFor(creature.name, rootName()),
        status: creatureStatus(creature),
        guest: !!creature.guest,
      }))
      .sort((a, b) => a.name.localeCompare(b.name))
  })
  const about = computed(
    () => (ctx.instance.value?.channels || []).find((c) => c.name === channel())?.description || "",
  )

  async function setMode(name, mode, { room = channel() } = {}) {
    if (working.value.has(name)) return false
    const creature = creatures.value.find((c) => c.name === name)
    if (!creature) return false
    const id = creature.creature_id || creature.id || name
    const session = ctx.sessionId.value
    working.value = new Set(working.value).add(name)
    try {
      for (const way of WAYS) {
        const has = (creature[`${way}_channels`] || []).includes(room)
        const wants = mode === "both" || mode === way
        if (has === wants) continue
        if (wants) await terrariumAPI.wireCreature(session, id, room, way)
        else await terrariumAPI.unwireCreature(session, id, room, way)
      }
      return true
    } catch (error) {
      notes.push({
        level: "error",
        title: t("room.memberFailed", { name }),
        body: apiErrorDetail(error),
      })
      return false
    } finally {
      await ctx.refresh()
      const left = new Set(working.value)
      left.delete(name)
      working.value = left
    }
  }

  async function leave(name) {
    const room = channel()
    const mode = modeOf(members.value.find((member) => member.name === name) || {})
    if (!mode || !(await setMode(name, "", { room }))) return
    notes.push({
      level: "ok",
      title: t("room.left", { name, channel: room }),
      actions: [{ label: t("room.undo"), run: () => setMode(name, mode, { room }) }],
    })
  }

  return { members, others, about, working, setMode, join: (name) => setMode(name, "both"), leave }
}
