/** The team that is open in Studio: who is in it, how they talk, and what the keeper changed of that. */

import { computed, ref, shallowRef, watch } from "vue"

import { isTeam, keyOf, wholeOf } from "@/features/studio/raise/address"
import { raiseAPI } from "@/features/studio/store/api"

/** `name()` is what `raiseAPI` calls what is raised, `raised` what `useRaised` returns. */
export function useTeam({ name, raised }) {
  const facts = shallowRef(null)
  /** Why its recipe cannot be read. */
  const fault = ref("")
  const changes = shallowRef(null)
  const state = computed(() => (isTeam(name()) ? raised.state.value : null))

  async function load() {
    const at = wholeOf(name())
    if (!isTeam(at)) return void (facts.value = changes.value = null)
    const [found, changed] = await Promise.all([
      raiseAPI.team(at).catch((err) => ({ fault: err?.message || String(err) })),
      state.value?.before ? raiseAPI.before(at).catch(() => null) : null,
    ])
    if (keyOf(at) !== keyOf(name())) return
    fault.value = found.fault || ""
    if (!found.fault) facts.value = found
    changes.value = changed
  }
  watch([() => keyOf(name()), () => state.value?.files, () => state.value?.before], load, {
    immediate: true,
  })

  const changeOf = (one) =>
    changes.value?.members.find((change) => change.name === one)?.change || ""
  const members = computed(() => {
    const said = new Map((facts.value?.members || []).map((one) => [one.name, one]))
    return (state.value?.members || []).map((one) => ({
      description: "",
      parts: null,
      ...said.get(one.name),
      ...one,
      look: state.value.looks?.[one.name] || "",
      change: changeOf(one.name),
    }))
  })
  const names = computed(() => new Set(members.value.map((one) => one.name)))

  /** Whoever the keeper added last, "" when that is not the last thing it changed. */
  const added = computed(() => {
    if (state.value?.fresh && members.value.length === 2) return members.value[1].name
    return members.value.find((one) => one.change === "added")?.name || ""
  })
  const left = computed(
    () => changes.value?.members.find((one) => one.change === "removed")?.name || "",
  )
  /** Whether they talk in another way than before; whoever came or went says it already. */
  const rewired = computed(() => !added.value && !left.value && !!changes.value?.rewired)

  // ── taking it back ──

  /** Without whoever came last: the creature by itself again when it was only the two of them. */
  function takeBackAdded() {
    const who = added.value
    const alone = state.value.fresh && members.value.length === 2
    return raised.regroup((at) => (alone ? raiseAPI.backToOne(at) : raiseAPI.removeMember(at, who)))
  }
  const takeBackLeft = () => {
    const { generation } = changes.value
    const member = left.value
    return raised.regroup((at) => raiseAPI.goBack({ ...at, member }, generation))
  }
  const takeBackTalk = () => raised.regroup((at) => raiseAPI.restoreTalk(at))
  const remove = (member) => raised.regroup((at) => raiseAPI.removeMember(at, member))
  /** What the team is for, in a sentence. */
  const describe = (text) =>
    raised.regroup((at) => raiseAPI.rename(at, facts.value.name, text)).then(load)

  return {
    facts,
    fault,
    load,
    members,
    names,
    added,
    left,
    rewired,
    takeBackAdded,
    takeBackLeft,
    takeBackTalk,
    remove,
    describe,
  }
}
