/** The providers of a machine: which one has, what each lacks, and what is done with them. */

import { ElMessage } from "element-plus"
import { computed, reactive, ref, watch } from "vue"

import { useInstalls } from "@/state/setup/installs"
import { isProgramName, usePrograms } from "@/features/settings/providers/usePrograms"
import { useProviderLooks } from "@/features/settings/providers/useProviderLooks"
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { invalidateProviderModels } from "@/platform/api/providerModels"
import { useI18n } from "@/platform/i18n/i18n"

export const HOST = "_host"
/** What the server keeps for a provider that asks for no key. */
export const NO_KEY = "not-needed"
/** Where the server keeps the keys; empty: in the keychain of the system. */
const KEYS_FILE = "api_keys.yaml"

/** A Responses address of one's own takes a key; only the one without an address signs in. */
const signsInToChatGPT = (backend) => backend.backend_type === "codex" && !backend.base_url
const signsInToGrok = (backend) => backend.backend_type === "grok-subscription"

/** Whether the user made it, who may then change and remove it. */
export const isOwn = (backend) => !backend.built_in && backend.source !== "package"

const address = (url) => (url || "").replace(/\/+$/, "").replace("://localhost", "://127.0.0.1")

/**
 * The state behind Settings → Providers. `have` are the rows of the page, `{kind, backend,
 * program}` with the kinds `codex`, `grok`, `program`, `package` and `key`; `lacking` are the
 * providers KT knows by name that have no key. `node` is the machine whose keys and logins are
 * shown; the providers themselves are those of the host.
 */
export function useProviders() {
  const { t } = useI18n()
  const node = ref(HOST)
  const onHost = computed(() => node.value === HOST)
  const backends = ref([])
  const keys = ref([])
  const keysPlace = ref(KEYS_FILE)
  const loaded = ref(false)
  // How often a login ended well here: what was read with the old one is read again.
  const logins = ref(0)

  const all = computed(() => {
    const byName = new Map(keys.value.map((one) => [one.provider, one]))
    const names = new Set(backends.value.map((backend) => backend.name))
    const known = backends.value.map((backend) => {
      const key = byName.get(backend.name) || {}
      return {
        ...backend,
        available: key.available ?? backend.available,
        env_var: key.env_var || backend.api_key_env || "",
        has_key: key.has_key ?? backend.has_token,
        masked_key: key.masked_key || "",
      }
    })
    const keyOnly = keys.value
      .filter((one) => !names.has(one.provider))
      .map((one) => ({
        name: one.provider,
        backend_type: one.backend_type || "credential",
        base_url: "",
        available: one.available === true,
        built_in: one.built_in === true,
        env_var: one.env_var || "",
        has_key: one.has_key === true,
        masked_key: one.masked_key || "",
      }))
    return [...known, ...keyOnly]
  })

  const programs = usePrograms(node, all)

  const installs = useInstalls()
  const programOf = (name) => programs.rows.value.find((one) => one.id === name)

  const usable = (name) =>
    all.value.some((one) => one.name === name && (one.has_key || one.available))

  const rows = computed(() =>
    all.value.map((backend) => {
      const program = programOf(backend.name)
      if (signsInToChatGPT(backend)) return { kind: "codex", backend }
      if (signsInToGrok(backend)) return { kind: "grok", backend }
      if (programs.isProgram(backend)) return { kind: "program", backend, program }
      const ownLogin = backend.source === "package" && backend.credentials !== "api_key"
      return { kind: ownLogin ? "package" : "key", backend }
    }),
  )
  const named = (name) => all.value.some((one) => one.name === name)
  const installOf = (name) =>
    (onHost.value && installs.rows.value.find((one) => one.id === name)) || null
  /** The programs KT is installing, or has on this phone, whose package is not here yet. */
  const begun = computed(() => {
    const kept = programs.rows.value.filter((one) => one.kept?.version).map((one) => one.id)
    const asked = onHost.value ? installs.rows.value.map((one) => one.id).filter(isProgramName) : []
    return [...new Set([...asked, ...kept])]
      .filter((name) => !named(name))
      .map((name) => ({ kind: "program", backend: { name }, program: programOf(name) }))
  })
  function isThere({ kind, backend, program }) {
    const there = Boolean(backend.has_key || backend.available)
    if (kind === "program") return onHost.value || Boolean(program && !program.installs)
    if (kind === "package") return onHost.value
    // An own one stands here from the moment it is made, and says what it lacks.
    return there || (isOwn(backend) && onHost.value)
  }

  const ORDER = ["codex", "grok", "program", "key", "package"]
  const rank = ({ kind, backend }) => ORDER.indexOf(kind) * 2 + isOwn(backend)
  const have = computed(() =>
    [...rows.value.filter(isThere), ...begun.value].sort((a, b) => rank(a) - rank(b)),
  )
  const lacking = computed(() =>
    rows.value.filter((row) => row.kind === "key" && !isThere(row)).map(({ backend }) => backend),
  )

  /** Whether one of one's own already has the address `url`. */
  const hasAddress = (url) =>
    all.value.some((one) => one.base_url && address(one.base_url) === address(url))

  async function loadKeys() {
    const asked = node.value
    const data = await settingsAPI.getKeys(asked).catch(() => ({}))
    if (asked !== node.value) return
    keys.value = data.providers || []
    keysPlace.value = data.stored_in ?? KEYS_FILE
  }

  /** Tell why the list stays empty; an account that may not read it is told by the page. */
  function sayNotLoaded(err) {
    if (err?.response?.status !== 403)
      ElMessage.error(t("settings.listNotLoaded", { error: apiErrorDetail(err) }))
  }

  async function loadBackends() {
    try {
      backends.value = (await settingsAPI.getBackends()).backends || []
    } catch (err) {
      sayNotLoaded(err)
    }
  }

  async function load() {
    await loadKeys()
    await loadBackends()
    loaded.value = true
  }
  watch(node, loadKeys)
  // What KT installed is a provider now, or its program waits for its login.
  watch(
    () => installs.rows.value.map((one) => `${one.id} ${one.state}`).join(),
    () => load().then(programs.load),
  )

  // ───────── The keys ─────────

  const editing = ref("")
  const typed = ref("")
  function editKey(name) {
    editing.value = name
    typed.value = ""
  }

  const { looks, look } = useProviderLooks()
  /** Say under the provider whether it can be used; its address may come back corrected. */
  async function test(name) {
    if (!onHost.value) return
    const found = await look(name)
    const shown = backends.value.find((backend) => backend.name === name)
    if (found?.base_url && shown && found.base_url !== shown.base_url) await loadBackends()
  }

  /** Save the key that was typed, or `key`; whether that went well. */
  async function saveKey(name, key = typed.value) {
    if (!key) return false
    typed.value = ""
    try {
      await settingsAPI.saveKey(name, key, node.value)
    } catch (err) {
      if (key !== NO_KEY) typed.value = key
      ElMessage.error(err.response?.data?.detail || t("settings.keys.saveFailed"))
      return false
    }
    // The field closes only once both are read: a row must not go and come back in between.
    await load()
    if (editing.value === name) editing.value = ""
    test(name)
    return true
  }

  async function deleteKey(name) {
    try {
      await settingsAPI.removeKey(name, node.value)
      delete looks[name]
      await load()
    } catch (err) {
      ElMessage.error(err.response?.data?.detail || t("settings.keys.deleteFailed"))
    }
  }

  async function signedIn() {
    logins.value++
    invalidateProviderModels()
    await load()
    await programs.load()
  }

  return reactive({
    node,
    lookAt: (name) => (node.value = name),
    type: (key) => (typed.value = key),
    onHost,
    backends,
    all,
    have,
    lacking,
    loaded,
    logins,
    keysPlace,
    editing,
    typed,
    looks,
    programs: programs.rows,
    installOf,
    loadPrograms: programs.load,
    usable,
    hasAddress,
    load,
    editKey,
    saveKey,
    deleteKey,
    test,
    signedIn,
  })
}
