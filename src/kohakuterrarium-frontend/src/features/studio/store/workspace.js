import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { workspaceAPI } from "@/features/studio/store/api"
import { onNoWorkspace } from "@/features/studio/store/lostFolder"

const RECENT_KEY = "studio:recent-workspaces"
const RECENT_MAX = 8

function loadRecent() {
  try {
    const raw = localStorage.getItem(RECENT_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x === "string") : []
  } catch {
    return []
  }
}

function saveRecent(list) {
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, RECENT_MAX)))
  } catch {
    /* noop */
  }
}

/**
 * Studio workspace store.
 *
 * Exactly one workspace is "open" at a time per process — the
 * backend enforces this. The store mirrors that assumption.
 */
export const useStudioWorkspaceStore = defineStore("studio-workspace", () => {
  const root = ref(null) // absolute path string
  const summary = ref(null) // { creatures: [], modules: { tools: [...], ... } }
  const loading = ref(false)
  const error = ref(null)
  const recent = ref(loadRecent())

  const isOpen = computed(() => root.value !== null)
  const creatures = computed(() => summary.value?.creatures ?? [])
  const modulesByKind = computed(() => summary.value?.modules ?? {})

  function pushRecent(path) {
    if (!path) return
    const filtered = recent.value.filter((p) => p !== path)
    filtered.unshift(path)
    recent.value = filtered.slice(0, RECENT_MAX)
    saveRecent(recent.value)
  }

  function clearRecent() {
    recent.value = []
    saveRecent(recent.value)
  }

  function show(res) {
    summary.value = res
    root.value = res?.root ?? null
  }

  // What the user opened or closed so far, and the last of it: one after the other.
  let picks = 0
  let lastPick = Promise.resolve()

  function pick(act) {
    const done = lastPick.then(act)
    lastPick = done.catch(() => {})
    return done
  }

  /** Whether the user opened or closed a folder after this was called. */
  function watchPicks() {
    const before = picks
    return () => picks !== before
  }

  /** Open the folder the user picked. */
  function open(path) {
    loading.value = true
    error.value = null
    return pick(async () => {
      try {
        const res = await workspaceAPI.open(path)
        picks++
        show(res)
        pushRecent(res.root)
        return res
      } catch (err) {
        error.value = err
        throw err
      } finally {
        loading.value = false
      }
    })
  }

  /** Open `path` unless a folder is open; answers with what is shown then. */
  async function openFirst(path) {
    const overtaken = watchPicks()
    loading.value = true
    error.value = null
    try {
      const res = await workspaceAPI.open(path, { unlessOpen: true })
      if (!overtaken()) {
        show(res)
        pushRecent(res.root)
      }
      return summary.value
    } catch (err) {
      if (overtaken()) return summary.value
      error.value = err
      throw err
    } finally {
      loading.value = false
    }
  }

  async function refresh() {
    if (!isOpen.value) return null
    const overtaken = watchPicks()
    loading.value = true
    try {
      const res = await workspaceAPI.get()
      if (!overtaken()) show(res)
      return summary.value
    } catch (err) {
      if (overtaken()) return summary.value
      error.value = err
      throw err
    } finally {
      loading.value = false
    }
  }

  function close() {
    return pick(async () => {
      try {
        await workspaceAPI.close()
      } catch {
        /* backend may already be clear */
      }
      picks++
      show(null)
      error.value = null
    })
  }

  /** Reload from backend if the store thinks it's open but maybe isn't. */
  async function hydrate() {
    const overtaken = watchPicks()
    loading.value = true
    try {
      const res = await workspaceAPI.get()
      if (!overtaken()) show(res)
    } catch (err) {
      if (overtaken()) return
      // 409 means no workspace open on the server
      if (err?.status === 409) show(null)
      else error.value = err
    } finally {
      loading.value = false
    }
  }

  onNoWorkspace(async () => {
    const mine = root.value
    if (!mine) return false
    const res = await workspaceAPI.open(mine, { unlessOpen: true })
    return res.root === mine
  })

  return {
    // state
    root,
    summary,
    loading,
    error,
    recent,
    // getters
    isOpen,
    creatures,
    modulesByKind,
    // actions
    open,
    openFirst,
    refresh,
    close,
    hydrate,
    pushRecent,
    clearRecent,
  }
})
