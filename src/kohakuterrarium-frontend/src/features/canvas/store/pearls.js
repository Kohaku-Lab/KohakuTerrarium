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
import { computed, getCurrentInstance, ref } from "vue"

import { disposeScopeStore, injectScope, registerScopeDisposer } from "@/platform/scope/useScope"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

export const pearlKey = (creature, pearlId) => `pearl:${creature}:${pearlId}`
export const draftKey = (creature) => `draft:${creature}`
export const localKey = (sourceId) => `local:${sourceId}`

const isDraft = (draft) =>
  [draft?.basedOn, draft?.title, draft?.content].every((part) => typeof part === "string")

function setupPearlStore(scope) {
  return () => {
    const prefKey = `kt.v2.canvas.${scope || "default"}`
    const saved = readLocalJsonPref(prefKey, null) || {}
    // Creature name -> {session, creature (id), recorded, pearls}.
    const lists = ref({})
    const activeKey = ref(typeof saved.key === "string" ? saved.key : "")
    // The version shown, or "" to follow the newest one.
    const activeVersion = ref(typeof saved.version === "string" ? saved.version : "")
    const open = ref(saved.open === true)
    // What the user is writing, by entry key: `{basedOn, title, content}`, kept until saved or dropped.
    const draftsPrefKey = `kt.v2.canvas.drafts.${scope || "default"}`
    const drafts = ref(readDrafts())
    const requests = new Map()

    const pearls = computed(() =>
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

    function readDrafts() {
      const kept = Object.entries(readLocalJsonPref(draftsPrefKey, null) || {})
      return Object.fromEntries(kept.filter(([, draft]) => isDraft(draft)))
    }

    /** Whether this device holds everything the user is writing. */
    function draftsAreKept() {
      return JSON.stringify(readDrafts()) === JSON.stringify(drafts.value)
    }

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

    function setList(name, scopeOf, data) {
      lists.value = {
        ...lists.value,
        [name]: { ...scopeOf, recorded: data?.recorded === true, pearls: data?.pearls || [] },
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

    /** Change what the user writes for the entry `key`; `null` drops it. */
    function setDraft(key, patch) {
      const { [key]: before, ...others } = drafts.value
      drafts.value = patch ? { ...others, [key]: { ...before, ...patch } } : others
      writeLocalJsonPref(draftsPrefKey, Object.keys(drafts.value).length ? drafts.value : null)
    }

    /** Whether a version came after the one the draft of `pearl` started from. */
    function isBehind(pearl) {
      const draft = drafts.value[pearl.key]
      return !!draft && !pearl.latest.ids.includes(draft.basedOn)
    }

    /**
     * Save the draft of `pearl` as its newest version and show it. When a newer one
     * exists than it started from, the list is read again and the draft stays.
     */
    async function saveDraft(pearl) {
      const { basedOn, title, content } = drafts.value[pearl.key]
      const current = begin(pearl.creature)
      const own = { based_on: basedOn, title, content }
      try {
        const data = await pearlsAPI.save(pearl.scope, pearl.pearl_id, own)
        if (current()) setList(pearl.creature, pearl.scope, data)
      } catch (error) {
        if (error?.response?.status === 409) await load(pearl.creature, pearl.scope)
        throw error
      }
      setDraft(pearl.key, null)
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
      keepOnly,
      select,
      setOpen,
      restore,
      make,
      drafts,
      draftsAreKept,
      setDraft,
      isBehind,
      saveDraft,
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
