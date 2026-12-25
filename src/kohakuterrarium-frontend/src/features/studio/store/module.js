import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { moduleAPI } from "@/features/studio/store/api"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"

/**
 * Studio module editor store.
 *
 * Mirrors the creature store (saved/draft snapshots, dirty tracking,
 * localStorage draft persistence) but for a single module file.
 *
 * Envelope shape returned by `GET /api/studio/modules/{kind}/{name}`:
 *
 *     {
 *       kind, name, path, raw_source,
 *       mode: "simple" | "raw",
 *       form: { ... per-kind fields ... },
 *       execute_body: "",
 *       warnings: [{ code, message }]
 *     }
 *
 * Form (with `execute_body`) and `raw_source` are two views of one draft. Leaving a
 * view with edits asks the backend to carry them into the other one; when it
 * cannot, the view stays and `refusal` says why. A save writes the view shown.
 */

const DRAFT_PREFIX = "studio:draft:module:"
const AUTOSAVE_DEBOUNCE_MS = 600

function cloneJSON(obj) {
  return obj == null ? obj : JSON.parse(JSON.stringify(obj))
}

function equalDeep(a, b) {
  return JSON.stringify(a) === JSON.stringify(b)
}

/** What the two views show, without the envelope around it. */
function content(env) {
  return {
    form: env.form || {},
    execute_body: env.execute_body || "",
    raw_source: env.raw_source || "",
  }
}

// By workspace: a package and the user's project may each have a module of this name.
function draftKeyFor(root, kind, name) {
  return `${DRAFT_PREFIX}${root}:${kind}:${name}`
}

export const useStudioModuleStore = defineStore("studio-module", () => {
  const workspace = useStudioWorkspaceStore()
  const kind = ref("")
  const name = ref("")
  // The workspace the module was loaded from.
  let root = ""
  const loading = ref(false)
  const saving = ref(false)
  const error = ref(null)
  const switching = ref(false)
  const refusal = ref(null)

  const saved = ref(null)
  const draft = ref(null)
  // The last content in which form and source said the same; null when the form
  // cannot show the source.
  let agreed = null

  function agreeOn(env) {
    agreed = env.mode === "raw" ? null : cloneJSON(content(env))
  }

  // ---- derived ------------------------------------------------

  // The mode is only the view of the draft: changing it edits nothing.
  const dirty = computed(() => {
    if (!saved.value || !draft.value) return false
    return !equalDeep(content(saved.value), content(draft.value))
  })

  const mode = computed(() => draft.value?.mode || "simple")
  const form = computed(() => draft.value?.form || {})
  const executeBody = computed(() => draft.value?.execute_body || "")
  const rawSource = computed(() => draft.value?.raw_source || "")
  const warnings = computed(() => draft.value?.warnings || [])
  const path = computed(() => saved.value?.path || "")

  // ---- local autosave -----------------------------------------

  let autosaveTimer = null

  function persistNow() {
    clearTimeout(autosaveTimer)
    autosaveTimer = null
    if (!draft.value || !kind.value || !name.value) return
    if (dirty.value) leaveDraft({ ...draft.value, root, kind: kind.value, name: name.value })
    else clearLocalDraft()
  }

  function schedulePersist() {
    if (autosaveTimer) clearTimeout(autosaveTimer)
    autosaveTimer = setTimeout(persistNow, AUTOSAVE_DEBOUNCE_MS)
  }

  /** Leave the unsaved edits for a copy `{root, kind, name}`, which has them when it opens. */
  function leaveDraft(made) {
    const kept = { ...draft.value, name: made.name, path: made.path, base: saved.value.raw_source }
    try {
      localStorage.setItem(draftKeyFor(made.root, made.kind, made.name), JSON.stringify(kept))
    } catch {
      /* noop — storage full / private mode */
    }
  }

  function clearLocalDraft(k = kind.value, n = name.value) {
    if (autosaveTimer) {
      clearTimeout(autosaveTimer)
      autosaveTimer = null
    }
    if (!k || !n) return
    try {
      localStorage.removeItem(draftKeyFor(root, k, n))
    } catch {
      /* noop */
    }
  }

  function restoreLocalDraft() {
    if (!saved.value || !kind.value || !name.value) return
    let raw = null
    try {
      raw = localStorage.getItem(draftKeyFor(root, kind.value, name.value))
      // One that is kept without its workspace.
      const old = `${DRAFT_PREFIX}${kind.value}:${name.value}`
      raw ??= localStorage.getItem(old)
      localStorage.removeItem(old)
    } catch {
      return
    }
    if (!raw) return
    try {
      const { base, ...parsed } = JSON.parse(raw)
      // Source that was not edited is the file as it is now.
      const untouched = base === undefined ? parsed.mode === "simple" : parsed.raw_source === base
      if (untouched) parsed.raw_source = saved.value.raw_source
      if (equalDeep(content(parsed), content(saved.value))) {
        clearLocalDraft()
        return
      }
      draft.value = parsed
    } catch {
      /* noop — corrupted draft */
    }
  }

  // ---- actions ------------------------------------------------

  async function load(moduleKind, moduleName) {
    if (!moduleKind || !moduleName) return
    // Nothing is typed into, or saved from, the one before while this one comes.
    if (kind.value !== moduleKind || name.value !== moduleName) close()
    kind.value = moduleKind
    name.value = moduleName
    root = workspace.root || ""
    loading.value = true
    error.value = null
    refusal.value = null
    try {
      const data = await moduleAPI.load(moduleKind, moduleName)
      saved.value = data
      draft.value = cloneJSON(data)
      agreeOn(data)
      restoreLocalDraft()
    } catch (e) {
      error.value = e
      saved.value = null
      draft.value = null
    } finally {
      loading.value = false
    }
  }

  /** Go on with `copy`, a loaded module made of this one; what is not saved goes along. */
  function goOnAs(copy) {
    if (dirty.value) leaveDraft(copy)
    clearLocalDraft()
    kind.value = copy.kind
    name.value = copy.name
    root = copy.root
    refusal.value = null
    saved.value = copy
    draft.value = cloneJSON(copy)
    agreeOn(copy)
    restoreLocalDraft()
  }

  /** Leave the module; what is not saved is there again when it opens. */
  function close() {
    if (autosaveTimer) persistNow()
    saved.value = null
    draft.value = null
    kind.value = ""
    name.value = ""
    error.value = null
    refusal.value = null
    agreed = null
  }

  function edited() {
    refusal.value = null
    schedulePersist()
  }

  /** Whether the view shown has edits that the other one lacks. */
  function ahead() {
    if (!agreed) return true
    const now = content(draft.value)
    if (draft.value.mode === "raw") return now.raw_source !== agreed.raw_source
    return !equalDeep([now.form, now.execute_body], [agreed.form, agreed.execute_body])
  }

  /** Show the other view, with the edits of this one. */
  async function setMode(next) {
    if (next !== "simple" && next !== "raw") return
    if (!draft.value || switching.value || next === draft.value.mode) return
    refusal.value = null
    const of = draft.value
    if (ahead()) {
      switching.value = true
      try {
        let sent, view
        do {
          sent = cloneJSON(content(of))
          view = await moduleAPI.view(kind.value, name.value, { mode: of.mode, ...sent })
          if (draft.value !== of) return
        } while (!equalDeep(sent, content(of)))
        of.warnings = view.warnings
        if (next === "raw") of.raw_source = view.raw_source
        else Object.assign(of, { form: view.form, execute_body: view.execute_body })
        agreed = cloneJSON(content(of))
      } catch (e) {
        if (draft.value === of) refusal.value = e
        return
      } finally {
        switching.value = false
      }
    }
    of.mode = next
    schedulePersist()
  }

  /**
   * Patch a dot-path into draft.form. Passing `undefined` deletes.
   * Cascade-cleans empty ancestor objects (same semantics as
   * creature store).
   */
  function patchForm(path, value) {
    if (!draft.value) return
    if (!draft.value.form) draft.value.form = {}
    const parts = path.split(".")
    const trail = [draft.value.form]
    let obj = draft.value.form
    for (let i = 0; i < parts.length - 1; i++) {
      const key = parts[i]
      if (obj[key] == null || typeof obj[key] !== "object") {
        if (value === undefined) {
          schedulePersist()
          return
        }
        obj[key] = {}
      }
      obj = obj[key]
      trail.push(obj)
    }
    const leaf = parts[parts.length - 1]
    if (value === undefined) {
      delete obj[leaf]
      for (let i = parts.length - 2; i >= 0; i--) {
        const parent = trail[i]
        const childKey = parts[i]
        const child = parent[childKey]
        if (
          child &&
          typeof child === "object" &&
          !Array.isArray(child) &&
          Object.keys(child).length === 0
        ) {
          delete parent[childKey]
        } else {
          break
        }
      }
    } else {
      obj[leaf] = value
    }
    edited()
  }

  function setExecuteBody(body) {
    if (!draft.value) return
    draft.value.execute_body = body ?? ""
    edited()
  }

  function setRawSource(source) {
    if (!draft.value) return
    draft.value.raw_source = source ?? ""
    edited()
  }

  async function save() {
    if (!draft.value || !kind.value || !name.value) {
      return { ok: false }
    }
    saving.value = true
    refusal.value = null
    const [of, k, n] = [draft.value, kind.value, name.value]
    const { mode: view } = of
    const sent = cloneJSON(content(of))
    // The form goes into the source as edited here, else into the file as it is now.
    const changed = view === "raw" || sent.raw_source !== saved.value?.raw_source
    try {
      const fresh = await moduleAPI.save(k, n, {
        mode: view,
        ...sent,
        raw_source: changed ? sent.raw_source : "",
      })
      if (kind.value !== k || name.value !== n) return { ok: true }
      const { mode: shown, form: f, execute_body, raw_source } = draft.value
      const typed = !equalDeep(sent, content(draft.value))
      saved.value = fresh
      agreeOn(fresh)
      draft.value = { ...cloneJSON(fresh), mode: fresh.mode === "raw" ? "raw" : shown }
      if (typed) {
        // Edited during the save: those edits stay, unsaved.
        Object.assign(draft.value, shown === "raw" ? { raw_source } : { form: f, execute_body })
        schedulePersist()
      } else {
        clearLocalDraft()
      }
      return { ok: true }
    } catch (e) {
      if (draft.value === of) refusal.value = e
      return { ok: false, error: e }
    } finally {
      saving.value = false
    }
  }

  function discard() {
    if (!saved.value) return
    draft.value = cloneJSON(saved.value)
    agreeOn(saved.value)
    clearLocalDraft()
    refusal.value = null
  }

  return {
    // state
    kind,
    name,
    loading,
    saving,
    error,
    switching,
    refusal,
    saved,
    draft,
    // derived
    dirty,
    mode,
    form,
    executeBody,
    rawSource,
    warnings,
    path,
    // actions
    load,
    goOnAs,
    close,
    setMode,
    patchForm,
    setExecuteBody,
    setRawSource,
    save,
    discard,
  }
})
