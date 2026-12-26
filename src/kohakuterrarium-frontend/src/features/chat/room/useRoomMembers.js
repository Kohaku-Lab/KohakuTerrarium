/** The creatures in and around one channel, and what puts them in and out of it. */

import { computed, ref } from "vue"

import { useNotificationsStore } from "@/state/attention/notifications"
import { useTabsStore } from "@/state/tabs/tabs"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { absenceIn, channelMembers, creatureStatus } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

export const EVERYBODY = "*"
const WAYS = ["listen", "send"]
const SESSION_KINDS = ["attach", "inspector", "session-viewer"]

/** "both", "listen", "send" or "" when it does neither. */
export function modeOf(member) {
  if (member.listens && member.sends) return "both"
  return member.listens ? "listen" : member.sends ? "send" : ""
}

/** `channel` is a getter of the channel's name. */
export function useRoomMembers(ctx, channel) {
  const t = useV2T()
  const notes = useNotificationsStore()
  const tabs = useTabsStore()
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
        site: creature.home_node || "",
        ...absenceIn(creature),
      }))
      .sort((a, b) => a.name.localeCompare(b.name))
  })
  const known = computed(() =>
    (ctx.instance.value?.channels || []).find((c) => c.name === channel()),
  )
  const about = computed(() => known.value?.description || "")
  // Whose reading is being changed: "" nobody's, EVERYBODY for the channel, or a member's name.
  const reading = ref("")

  /** Say when the messages of the channel are read, for all or for the member `name`. */
  async function setReading(rule, name = EVERYBODY) {
    const member = members.value.find((one) => one.name === name)
    const attention = member ? { members: { [member.id]: rule } } : rule
    try {
      await terrariumAPI.updateChannel(ctx.sessionId.value, channel(), { attention })
    } catch (error) {
      notes.push({ level: "error", title: apiErrorDetail(error) })
    } finally {
      await ctx.refresh()
    }
  }

  async function setMode(name, mode, { room = channel() } = {}) {
    if (working.value.has(name)) return false
    const creature = creatures.value.find((c) => c.name === name)
    if (!creature) return false
    const id = creature.creature_id || creature.id || name
    const session = ctx.sessionId.value
    working.value = new Set(working.value).add(name)
    try {
      const has = (way) => (creature[`${way}_channels`] || []).includes(room)
      const wants = (way) => mode === "both" || mode === way
      const added = WAYS.filter((way) => wants(way) && !has(way))
      const removed = WAYS.filter((way) => has(way) && !wants(way))
      // Added first, so a member never leaves the channel on the way to its new mode.
      for (const way of added) await terrariumAPI.wireCreature(session, id, room, way)
      for (const way of removed) await terrariumAPI.unwireCreature(session, id, room, way)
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

  /** Whether taking `name` out of `room` can still be taken back, and somebody may want it. */
  function canReturn(name, room) {
    const creature = creatures.value.find((one) => one.name === name)
    const isThere = (ctx.instance.value?.channels || []).some((one) => one.name === room)
    const isIn = WAYS.some((way) => (creature?.[`${way}_channels`] || []).includes(room))
    const mine = ctx.instanceId.value
    const { kind, target } = tabs.activeTab || {}
    const isElsewhere = SESSION_KINDS.includes(kind) && target !== mine && !tabs.showsSession(mine)
    return !!creature && isThere && !isIn && !isElsewhere
  }

  async function leave(name) {
    const room = channel()
    const mode = modeOf(members.value.find((member) => member.name === name) || {})
    if (!mode || !(await setMode(name, "", { room }))) return
    // One whom only this channel kept in the session is in another one now.
    if (!creatures.value.some((creature) => creature.name === name)) return
    notes.push({
      level: "ok",
      title: t("room.left", { name, channel: room }),
      actions: [{ label: t("room.undo"), run: () => setMode(name, mode, { room }) }],
      until: () => !canReturn(name, room),
    })
  }

  return {
    members,
    others,
    about,
    known,
    reading,
    setReading,
    working,
    setMode,
    join: (name) => setMode(name, "both"),
    leave,
  }
}
