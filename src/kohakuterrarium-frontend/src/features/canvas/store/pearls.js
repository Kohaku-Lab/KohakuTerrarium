/**
 * Pearls of one session view: the lists the server keeps per creature, and
 * which canvas entry is open at which version. The open entry and what the user
 * writes are remembered on this device, so a reload shows them again.
 *
 * An entry key is `pearl:<creature>:<pearl id>`, `draft:<creature>` (what it writes
 * now) or `local:<source id>` (what the open conversation put on the canvas without a
 * record, see `features/canvas/store/canvas.js`).
 */

import { defineStore } from "pinia"
import { computed, getCurrentInstance, onScopeDispose, ref } from "vue"

import { disposeScopeStore, injectScope, registerScopeDisposer } from "@/platform/scope/useScope"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { keepText, readTexts, textsKey } from "@/features/canvas/waiting/waitingTexts"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

export const pearlKey = (creature, pearlId) => `pearl:${creature}:${pearlId}`
export const draftKey = (creature) => `draft:${creature}`
export const localKey = (sourceId) => `local:${sourceId}`

/** `{creature, pearlId}` of the key of a pearl. */
export function parsePearlKey(key) {
  const [, creature, pearlId] = /^pearl:(.*):([^:]*)$/s.exec(key)
  return { creature, pearlId }
}

const isSame = (one, other) => JSON.stringify(one) === JSON.stringify(other)

function setupPearlStore(scope) {
  return () => {
    const prefKey = `kt.v2.canvas.${scope || "default"}`
    const saved = readLocalJsonPref(prefKey, null) || {}
    // Creature name -> {session, creature (id), recorded, pearls, deleted: {pearl id: its artifacts}}.
    const lists = ref({})
    const activeKey = ref(typeof saved.key === "string" ? saved.key : "")
    // The version shown, or "" to follow the newest one.
    const activeVersion = ref(typeof saved.version === "string" ? saved.version : "")
    const open = ref(saved.open === true)
    // What the user is writing, by entry key: `{basedOn, kind, title, content}`, kept until saved
    // or dropped. With `waits` it is saved without them, on the host and account in `place`.
    const session = scope || "default"
    const drafts = ref(readTexts(session))
    const saving = new Map()
    const requests = new Map()

    // The keys of those the user deleted and can still take back.
    const hidden = ref(new Set())
    const everyPearl = computed(() =>
      Object.entries(lists.value).flatMap(([creature, list]) =>
        list.pearls.map((pearl) => ({
          ...pearl,
          key: pearlKey(creature, pearl.pearl_id),
          creature,
          scope: { session: list.session, creature: list.creature },
          latest: pearl.versions[pearl.versions.length - 1],
        })),
      ),
    )
    const pearls = computed(() => everyPearl.value.filter(({ key }) => !hidden.value.has(key)))

    function hide(key) {
      hidden.value = new Set(hidden.value).add(key)
    }
    function unhide(key) {
      hidden.value = new Set([...hidden.value].filter((one) => one !== key))
    }

    /** Whether this device holds everything the user is writing. */
    function draftsAreKept() {
      const kept = readTexts(session)
      return Object.entries(drafts.value).every(([key, draft]) => isSame(kept[key], draft))
    }

    /** Another window changed, saved or dropped a text: take that over where this one wrote nothing else. */
    function takeOver({ key: changed, oldValue }) {
      if (changed !== textsKey(session)) return
      const before = JSON.parse(oldValue || "{}")
      const now = readTexts(session)
      const own = Object.entries(drafts.value).filter(([key, text]) => !isSame(text, before[key]))
      drafts.value = { ...now, ...Object.fromEntries(own) }
    }
    window.addEventListener("storage", takeOver)
    onScopeDispose(() => window.removeEventListener("storage", takeOver))

    function remember() {
      writeLocalJsonPref(prefKey, {
        key: activeKey.value,
        version: activeVersion.value,
        open: open.value,
      })
    }

    function find(creature, pearlId) {
      const key = pearlKey(creature, pearlId)
      return pearls.value.find((pearl) => pearl.key === key) || null
    }

    /** The version of `pearl` with this id, or its newest one. */
    function versionOf(pearl, versionId) {
      return (
        (versionId && pearl?.versions.find((version) => version.ids.includes(versionId))) ||
        pearl?.latest ||
        null
      )
    }

    /** Whether the server keeps versions for this creature. */
    function recorded(creature) {
      return lists.value[creature]?.recorded === true
    }

    /** Whether the user deleted this pearl. */
    function isDeleted(creature, pearlId) {
      return (
        hidden.value.has(pearlKey(creature, pearlId)) ||
        pearlId in (lists.value[creature]?.deleted || {})
      )
    }

    /** The ids of all deleted pearls, and the contents they had. */
    const deleted = computed(() => {
      const all = Object.values(lists.value).map((list) => list.deleted || {})
      const going = everyPearl.value.filter(({ key }) => hidden.value.has(key))
      return {
        ids: new Set([...all.flatMap(Object.keys), ...going.map((pearl) => pearl.pearl_id)]),
        artifacts: [
          ...all.flatMap(Object.values).flat(),
          ...going.flatMap((pearl) => pearl.versions.map((version) => version.artifact)),
        ],
      }
    })

    function setList(name, scopeOf, data) {
      lists.value = {
        ...lists.value,
        [name]: {
          ...scopeOf,
          recorded: data?.recorded === true,
          pearls: data?.pearls || [],
          deleted: data?.deleted || {},
        },
      }
    }

    function begin(name) {
      const request = (requests.get(name) || 0) + 1
      requests.set(name, request)
      return () => requests.get(name) === request
    }

    /**
     * Take `data` as the creature's list unless a later request overtook it. A
     * creature that is stopping or unreachable (`null`) keeps the list it had.
     */
    function take(name, scopeOf, data, current) {
      if (current() && (data || !lists.value[name])) setList(name, scopeOf, data)
    }

    /** Load one creature's list. */
    async function load(name, scopeOf, branchView = null) {
      const current = begin(name)
      const data = await pearlsAPI.list(scopeOf, branchView).catch(() => null)
      take(name, scopeOf, data, current)
    }

    /**
     * Load the lists of several creatures (`{name, id}`) with one request; a
     * creature missing in the answer is asked for by itself.
     */
    async function loadSession(session, creatures) {
      const asked = creatures.map((creature) => ({ ...creature, current: begin(creature.name) }))
      const found = await pearlsAPI.session(session).catch(() => ({}))
      const alone = []
      for (const { name, id, current } of asked) {
        const scopeOf = { session, creature: id }
        if (found[id]) take(name, scopeOf, found[id], current)
        else if (current()) alone.push(load(name, scopeOf))
      }
      await Promise.all(alone)
    }

    function forget(name) {
      requests.set(name, (requests.get(name) || 0) + 1)
      delete lists.value[name]
      if (
        activeKey.value === draftKey(name) ||
        (activeKey.value.startsWith("pearl:") && parsePearlKey(activeKey.value).creature === name)
      )
        select("")
    }

    /** Forget creatures that left the session. */
    function keepOnly(names) {
      const kept = Object.entries(lists.value).filter(([name]) => names.includes(name))
      if (kept.length !== Object.keys(lists.value).length) lists.value = Object.fromEntries(kept)
    }

    function select(key, version = "") {
      activeKey.value = key || ""
      activeVersion.value = version || ""
      remember()
    }

    function setOpen(value) {
      if (open.value === value) return
      open.value = value
      remember()
    }

    /** Make an earlier version the newest one and show it. */
    async function restore(pearl, versionId) {
      const current = begin(pearl.creature)
      const data = await pearlsAPI.restore(pearl.scope, pearl.pearl_id, versionId)
      if (current()) setList(pearl.creature, pearl.scope, data)
      if (activeKey.value === pearl.key) select(pearl.key)
    }

    /** Delete a pearl, and what the user was writing in it; `node_waits` as `deletePearl` reads it. */
    async function remove(pearl) {
      const current = begin(pearl.creature)
      let data
      try {
        data = await pearlsAPI.remove(pearl.scope, pearl.pearl_id)
        if (current()) setList(pearl.creature, pearl.scope, data)
      } catch (error) {
        // Deleted somewhere else meanwhile.
        if (error?.response?.status !== 404) throw error
        await load(pearl.creature, pearl.scope)
      }
      setDraft(pearl.key, null)
      return data
    }

    /** The text for the entry `key`, also one that came from another session of this device. */
    function keptDraft(key) {
      const kept = drafts.value[key] || readTexts(session)[key]
      if (kept && !drafts.value[key]) drafts.value = { ...drafts.value, [key]: kept }
      return kept
    }

    /** Change what the user writes for the entry `key`; `null` drops it. */
    function setDraft(key, patch) {
      const { [key]: before, ...others } = drafts.value
      const place = patch?.waits ? { place: getRuntimeScope() } : {}
      drafts.value = patch ? { ...others, [key]: { ...before, ...patch, ...place } } : others
      keepText(session, key, drafts.value[key])
    }

    /** Whether a version came after the one the draft of `pearl` started from. */
    function isBehind(pearl) {
      const draft = drafts.value[pearl.key]
      return !!draft && !pearl.latest.ids.includes(draft.basedOn)
    }

    /**
     * Save the draft of `pearl` as its newest version and show it. When a newer one
     * exists than it started from, the list is read again and the draft stays. So does
     * one that was written on meanwhile, as a change of the version just saved. A save
     * that is under way is waited for.
     */
    async function saveDraft(pearl) {
      while (saving.has(pearl.key)) await saving.get(pearl.key).catch(() => {})
      if (!drafts.value[pearl.key]) return
      const task = saveNow(pearl).finally(() => saving.delete(pearl.key))
      saving.set(pearl.key, task)
      await task
    }

    /** Whether the newest version of `pearl` is the user's own with this title and content. */
    async function isSaved(pearl, { title, content }) {
      if (!pearl || pearl.latest.made_by !== "user" || pearl.title !== title) return false
      const { text, html } = await pearlsAPI
        .version(pearl.scope, pearl.pearl_id, pearl.latest.version_id)
        .catch(() => ({}))
      return (text ?? html) === content
    }

    async function saveNow(pearl) {
      const { basedOn, title, content } = drafts.value[pearl.key]
      const current = begin(pearl.creature)
      const own = { based_on: basedOn, title, content }
      let data
      try {
        data = await pearlsAPI.save(pearl.scope, pearl.pearl_id, own)
        if (current()) setList(pearl.creature, pearl.scope, data)
      } catch (error) {
        if (error?.response?.status !== 409) throw error
        await load(pearl.creature, pearl.scope)
        // It arrived before, from another window or with an answer that was lost.
        const there = find(pearl.creature, pearl.pearl_id)
        if (!(await isSaved(there, own))) throw error
        data = { pearls: [there] }
      }
      const now = drafts.value[pearl.key]
      const saved = data.pearls.find((one) => one.pearl_id === pearl.pearl_id)
      const goesOn = now && saved && (now.title !== title || now.content !== content)
      setDraft(pearl.key, goesOn ? { basedOn: saved.versions.at(-1).version_id } : null)
      if (activeKey.value === pearl.key) select(pearl.key)
    }

    /** Keep `{kind, title, content}` as a pearl of `creature`; returns its key. */
    async function make(creature, pearl) {
      const { session, creature: id } = lists.value[creature]
      const scopeOf = { session, creature: id }
      const current = begin(creature)
      const data = await pearlsAPI.make(scopeOf, pearl)
      if (current()) setList(creature, scopeOf, data)
      return pearlKey(creature, data.pearl_id)
    }

    /**
     * Keep the draft of `pearl`, which its creature no longer has, as the pearl `text`, unless
     * one says the same already. Whether it did; nothing changes while the list cannot be read.
     * What was written on meanwhile goes on as a change of the new pearl.
     */
    async function saveAnew(pearl, text) {
      const { creature, scope: scopeOf, key } = pearl
      const current = begin(creature)
      const data = await pearlsAPI.list(scopeOf)
      if (current()) setList(creature, scopeOf, data)
      if (!data.recorded || find(creature, pearl.pearl_id)) return false
      let there = ""
      for (const one of pearls.value.filter((one) => one.creature === creature))
        if (one.kind === text.kind && (await isSaved(one, text))) there = one.key
      const made = there || (await make(creature, text))
      const { title, content, ...now } = drafts.value[key] || text
      const basedOn = pearls.value.find((one) => one.key === made)?.latest.version_id
      if (basedOn && (title !== text.title || content !== text.content))
        setDraft(made, { ...now, title, content, basedOn })
      if (activeKey.value === key) select(made)
      setDraft(key, null)
      return true
    }

    return {
      lists,
      pearls,
      activeKey,
      activeVersion,
      open,
      find,
      versionOf,
      recorded,
      load,
      loadSession,
      forget,
      keepOnly,
      select,
      setOpen,
      isDeleted,
      deleted,
      restore,
      hide,
      unhide,
      remove,
      make,
      drafts,
      draftsAreKept,
      keptDraft,
      setDraft,
      isBehind,
      saveDraft,
      saveAnew,
    }
  }
}

const factories = new Map()

function factoryFor(scope) {
  const key = scope || "default"
  let useFn = factories.get(key)
  if (!useFn) {
    useFn = defineStore(`pearls:${key}`, setupPearlStore(scope))
    factories.set(key, useFn)
    if (scope) {
      registerScopeDisposer(scope, (pinia) => {
        try {
          disposeScopeStore(useFn(pinia), pinia)
        } catch {
          /* the store was never used */
        }
        factories.delete(key)
      })
    }
  }
  return useFn
}

export function usePearlStore(scope) {
  if (scope !== undefined) return factoryFor(scope)()
  return factoryFor(getCurrentInstance() ? injectScope() : null)()
}
