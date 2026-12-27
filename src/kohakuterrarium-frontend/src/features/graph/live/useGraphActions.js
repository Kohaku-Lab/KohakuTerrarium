/**
 * Graph-view mutations: connect, create, delete and lifecycle operations,
 * each mapped onto the existing session / topology / wiring routes. Every
 * call refreshes the live snapshot and reports failures as toasts.
 */

import { askName } from "@/design/dialog/askName"
import { askForBud } from "@/features/budding/asked"
import { useGiveBack } from "@/features/budding/useGiveBack"
import { noteDelivery } from "@/features/chat/store/inbound/channelDelivery"
import {
  channelMessageId,
  idFor,
  placeOf,
  sendUnder,
} from "@/features/chat/store/sending/sentAgain"
import { channelNodeId } from "@/features/graph/model/data/model"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useNotificationsStore } from "@/state/attention/notifications"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { useWaitingToast } from "@/features/cluster/away/useWaitingToast"
import { useClusterStore } from "@/state/machines/cluster"
import { useTabsStore } from "@/state/tabs/tabs"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { agentAPI, sessionAPI, terrariumAPI, wiringAPI } from "@/platform/api/api"
import { unansweredFrom } from "@/platform/api/refusals"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Decide what a drag from `source` (handle `sourceHandle`) onto `target`
 * means. Returns an intent string or null when the drop is not allowed.
 */
export function connectionIntent(source, sourceHandle, target) {
  if (!source || !target || source.id === target.id) return null
  if (source.kind === "creature" && target.kind === "channel" && sourceHandle === "send")
    return "send"
  if (source.kind === "channel" && target.kind === "creature" && sourceHandle === "out")
    return "listen"
  if (source.kind === "creature" && target.kind === "creature" && sourceHandle === "wire")
    return "wire"
  if (source.kind === "creature" && target.kind === "creature" && sourceHandle === "send")
    return "bridge"
  return null
}

export function useGraphActions(view) {
  const live = useGraphLiveStore()
  const notify = useNotificationsStore()
  const sayWhatWaits = useWaitingToast()
  const { changeWaits } = useMachineTexts()
  const tabs = useTabsStore()
  const { t } = useI18n()
  const takeBack = useGiveBack()

  const creatureById = (id) => view.model.creatures.find((c) => c.id === id)

  /** Whether the machine of one of these creatures is away, so that a change has to wait; says so. */
  function mustWait(...creatures) {
    const absent = creatures.find((c) => changeWaits(c))
    if (absent) notify.push({ level: "info", title: absent.name, body: changeWaits(absent) })
    return !!absent
  }

  /** One creature of a session when the machines of all of them are away. */
  function unattended(sessionId) {
    const members = view.model.creatures.filter((c) => c.sessionId === sessionId)
    return members.every((c) => changeWaits(c)) ? members[0] : null
  }

  // Who has to be there for a change at one end of a connection.
  const attendantOf = (end) => end.creature || unattended(end.channel.sessionId)

  /** Why a connection at this end (`{creature}` or `{channel}`) cannot be changed now, "" when it can. */
  const endWaits = (end) => changeWaits(attendantOf(end))

  const saySample = () => notify.push({ level: "info", title: t("graph.toast.sampleReadOnly") })

  /** A channel to another machine that does not carry messages yet. */
  function sayNotHeard(channel) {
    if (!channel) return
    const [title, body] = [t("graph.toast.notHeardYet"), t("graph.toast.triedAgain", { channel })]
    notify.push({ level: "info", title, body })
  }

  async function run(label, fn) {
    if (view.isSample) {
      saySample()
      return null
    }
    try {
      const result = await fn()
      await live.refresh()
      sayNotHeard(result?.not_heard_yet)
      return result ?? true
    } catch (err) {
      const open = unansweredFrom(err)
      const [level, title] = open ? ["warning", open.title] : ["error", label]
      notify.push({ level, title, body: apiErrorDetail(err) })
      return null
    }
  }

  /** Put `creature` on `channel`, which may be in another session, in one direction. */
  function wireToChannel(creature, channel, direction) {
    return channel.sessionId === creature.sessionId
      ? terrariumAPI.wireCreature(channel.sessionId, creature.id, channel.name, direction)
      : terrariumAPI.joinByChannel(channel.sessionId, channel.name, creature, direction)
  }

  async function connect(intent, source, target) {
    if (mustWait(...[source, target].map(attendantOf))) return null
    switch (intent) {
      case "send":
        return run(t("graph.toast.connectFailed"), () =>
          wireToChannel(source.creature, target.channel, "send"),
        )
      case "listen":
        return run(t("graph.toast.connectFailed"), () =>
          wireToChannel(target.creature, source.channel, "listen"),
        )
      case "wire":
        return run(t("graph.toast.connectFailed"), () =>
          wiringAPI.addOutput(source.creature.sessionId, source.creature.id, {
            to: target.creature.id,
            with_content: true,
            prompt_format: "simple",
            allow_self_trigger: false,
          }),
        )
      case "bridge":
        return run(t("graph.toast.connectFailed"), () =>
          terrariumAPI.connect(
            source.creature.sessionId,
            source.creature.id,
            target.creature.id,
            null,
            "broadcast",
          ),
        )
      default:
        return null
    }
  }

  async function setChannelMembership(creature, channelName, direction, enabled) {
    if (mustWait(creature)) return null
    return run(t("graph.toast.connectFailed"), () =>
      enabled
        ? terrariumAPI.wireCreature(creature.sessionId, creature.id, channelName, direction)
        : terrariumAPI.unwireCreature(creature.sessionId, creature.id, channelName, direction),
    )
  }

  /** Move a creature's membership on one channel from `from` to `to` (none | listen | send | both). */
  async function setMembership(creature, channelName, from, to) {
    if (mustWait(creature)) return null
    const has = (mode, dir) => mode === "both" || mode === dir
    const only = (one, other) =>
      ["listen", "send"].filter((dir) => has(one, dir) && !has(other, dir))
    const at = [creature.sessionId, creature.id, channelName]
    return run(t("graph.toast.connectFailed"), async () => {
      // Added first, so it never leaves the channel, and its session, on the way.
      let done = true
      for (const dir of only(to, from)) done = await terrariumAPI.wireCreature(...at, dir)
      for (const dir of only(from, to)) await terrariumAPI.unwireCreature(...at, dir)
      return done
    })
  }

  async function removeEdge(edge) {
    if (mustWait(creatureById(edge.source))) return null
    return run(t("graph.toast.removeFailed"), async () => {
      if (edge.kind === "wire")
        return wiringAPI.removeOutput(edge.sessionId, edge.source, edge.edgeId)
      if (edge.kind === "channel") {
        const directions = edge.mode === "both" ? ["send", "listen"] : [edge.mode]
        for (const d of directions)
          await terrariumAPI.unwireCreature(edge.sessionId, edge.source, edge.channelName, d)
      }
      return true
    })
  }

  async function updateWire(edge, { withContent, prompt }) {
    if (mustWait(creatureById(edge.source), creatureById(edge.target))) return null
    return run(t("graph.toast.updateFailed"), async () => {
      const target = view.model.creatures.find((c) => c.id === edge.target)
      await wiringAPI.removeOutput(edge.sessionId, edge.source, edge.edgeId)
      return wiringAPI.addOutput(edge.sessionId, edge.source, {
        to: target?.id || edge.target,
        with_content: withContent,
        prompt: prompt || null,
        prompt_format: "simple",
        allow_self_trigger: false,
      })
    })
  }

  /** Turn a wire around: the target now sends its turn output to the source, same payload and prompt. */
  async function reverseWire(edge) {
    if (mustWait(creatureById(edge.source), creatureById(edge.target))) return null
    return run(t("graph.toast.updateFailed"), async () => {
      await wiringAPI.removeOutput(edge.sessionId, edge.source, edge.edgeId)
      return wiringAPI.addOutput(edge.sessionId, edge.target, {
        to: edge.source,
        with_content: edge.withContent !== false,
        prompt: edge.prompt || null,
        prompt_format: "simple",
        allow_self_trigger: false,
      })
    })
  }

  async function removeCreature(c, options = {}) {
    const done = await run(t("graph.toast.removeFailed"), () =>
      sessionAPI.removeCreature(c.sessionId, c.id, options),
    )
    sayWhatWaits(done?.waiting, "machine.removedLater")
    for (const copy of done?.copies || []) {
      notify.push({
        level: "warn",
        title: t("budding.copyStays", { name: copy.name }),
        body: t("budding.copyWhere", { folder: copy.folder, branch: copy.branch }),
      })
    }
    return done
  }

  const setSpawnBudget = (c, limits) =>
    run(t("graph.toast.updateFailed"), () => sessionAPI.setSpawnBudget(c.sessionId, c.id, limits))
  const updateChannel = async (ch, changes) =>
    !mustWait(unattended(ch.sessionId)) &&
    run(t("graph.toast.updateFailed"), () =>
      terrariumAPI.updateChannel(ch.sessionId, ch.name, changes),
    )
  async function renameCreature(c) {
    if (mustWait(c)) return null
    const name = await askName(t, c.name, t("graph.quickAdd.name"))
    if (!name) return null
    return run(t("graph.toast.actionFailed"), () => agentAPI.renameWithin(c.sessionId, c.id, name))
  }

  async function renameChannel(ch) {
    if (mustWait(unattended(ch.sessionId))) return null
    const name = await askName(t, ch.name, t("graph.quickAdd.channelName"))
    if (!name) return null
    return run(t("graph.toast.actionFailed"), async () => {
      const done = await terrariumAPI.renameChannel(ch.sessionId, ch.name, name)
      const now = done?.name || name
      view.renameNode?.(ch.id, channelNodeId(ch.sessionId, now))
    })
  }

  const removeChannel = async (ch) =>
    !mustWait(unattended(ch.sessionId)) &&
    run(t("graph.toast.removeFailed"), () => terrariumAPI.removeChannel(ch.sessionId, ch.name))
  const becomeTwo = (c) =>
    view.isSample ? saySample() : askForBud(c.sessionId, c, { then: () => live.refresh() })
  const giveBack = async (c) => (await takeBack(c.sessionId, c)) && live.refresh()
  const interrupt = (c) =>
    run(t("graph.toast.actionFailed"), () => terrariumAPI.interruptCreature(c.sessionId, c.id))
  const start = (c) =>
    run(t("graph.toast.actionFailed"), () => terrariumAPI.startCreature(c.sessionId, c.id))
  async function stop(c) {
    const done = await run(t("graph.toast.actionFailed"), () =>
      terrariumAPI.stopCreature(c.sessionId, c.id),
    )
    sayWhatWaits(done?.waiting, "machine.stoppedLater")
    return done
  }
  async function stopSession(sid) {
    const done = await run(t("graph.toast.actionFailed"), () => sessionAPI.stopActive(sid))
    sayWhatWaits(done?.waiting, "machine.stoppedLater")
    if (done?.waiting?.length) void useClusterStore().refreshAway()
    return done
  }

  async function addChannel(sessionId, name, description = "") {
    if (mustWait(unattended(sessionId))) return null
    return run(t("graph.toast.createFailed"), () =>
      terrariumAPI.addChannel(sessionId, name, "broadcast", description),
    )
  }

  /** Add a creature, optionally wired from a context (a channel or an upstream creature). */
  async function addCreature(
    sessionId,
    { name, configPath, listenChannels = [], sendChannels = [], wireFrom = null },
  ) {
    if (mustWait(creatureById(wireFrom), unattended(sessionId))) return null
    return run(t("graph.toast.createFailed"), async () => {
      const created = await sessionAPI.addCreature(sessionId, {
        name,
        configPath,
        listenChannels,
        sendChannels,
      })
      if (wireFrom && created?.creature_id) {
        await wiringAPI.addOutput(sessionId, wireFrom, {
          to: created.creature_id,
          with_content: true,
          prompt_format: "simple",
          allow_self_trigger: false,
        })
      }
      return created
    })
  }

  /** Create a channel and wire `creature` as its sender in one step. */
  async function addChannelFrom(creature, name) {
    if (mustWait(creature)) return null
    return run(t("graph.toast.createFailed"), async () => {
      await terrariumAPI.addChannel(creature.sessionId, name, "broadcast", "")
      return terrariumAPI.wireCreature(creature.sessionId, creature.id, name, "send")
    })
  }

  function postToChannel(channel, content) {
    return run(t("graph.toast.sendFailed"), async () => {
      const place = placeOf(channel.sessionId, `ch:${channel.name}`)
      const id = idFor(place, content, channelMessageId)
      const post = () =>
        terrariumAPI.sendToChannel(channel.sessionId, channel.name, content, "human", null, id)
      const sent = await sendUnder(id, place, content, post)
      noteDelivery(sent)
      return sent
    })
  }

  function openChatTab(sessionId, innerTab = null) {
    return tabs.openSurface(sessionId, "chat", innerTab ? { initialTab: innerTab } : {})
  }

  function openInspector(sessionId) {
    return tabs.openSurface(sessionId, "inspector")
  }

  return {
    endWaits,
    connect,
    setChannelMembership,
    setMembership,
    removeEdge,
    updateWire,
    reverseWire,
    removeCreature,
    setSpawnBudget,
    updateChannel,
    removeChannel,
    renameCreature,
    renameChannel,
    becomeTwo,
    giveBack,
    interrupt,
    start,
    stop,
    stopSession,
    addChannel,
    addCreature,
    addChannelFrom,
    postToChannel,
    openChatTab,
    openInspector,
  }
}
