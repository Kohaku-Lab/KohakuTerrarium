import { onScopeDispose, ref } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { cloneOf, freeName, markOf, presetKey } from "@/features/settings/models/presetModel"
import { configAPI, settingsAPI } from "@/platform/api/api"
import { outdateModelPrices } from "@/platform/cost/modelPrice"
import { useI18n } from "@/platform/i18n/i18n"

/** State and actions of the Models section: the preset list, the open preset and its editor mode. */
export function useModelPresets() {
  const { t } = useI18n()

  const presets = ref([])
  const loaded = ref(false)
  const selectedKey = ref("")
  const mode = ref("new") // "new" | "edit"
  const editing = ref(null)
  const open = ref(false)

  let loadVersion = 0
  let latest = null
  let disposed = false
  onScopeDispose(() => {
    disposed = true
    loadVersion++
  }, true)
  /** Read the list; done when the newest reading is, also when that began later. */
  function load() {
    if (!disposed) latest = read(++loadVersion)
    return latest
  }

  async function read(version) {
    try {
      const data = await configAPI.getModels()
      if (version !== loadVersion) return disposed ? undefined : latest
      if (!Array.isArray(data)) throw new Error(t("discovery.failed"))
      // They come from what is saved of a model.
      outdateModelPrices()
      presets.value = data
      loaded.value = true
      const match =
        selectedKey.value && presets.value.find((p) => presetKey(p) === selectedKey.value)
      if (match) show(match)
    } catch (err) {
      if (version !== loadVersion) return disposed ? undefined : latest
      ElMessage.error(err?.response?.data?.detail || err?.message || t("discovery.failed"))
    }
  }

  /** Put a saved preset into the editor. */
  function show(preset) {
    editing.value = preset
    mode.value = "edit"
  }

  function select(preset) {
    selectedKey.value = presetKey(preset)
    show(preset)
    open.value = true
  }

  /** Describe a model by hand, of `provider` when that is known. */
  function startBlank(provider = "") {
    selectedKey.value = ""
    editing.value = provider ? { provider } : null
    mode.value = "new"
    open.value = true
  }

  function startFrom(base, provider) {
    if (!base) return
    selectedKey.value = ""
    editing.value = cloneOf(base, presets.value, provider)
    mode.value = "new"
    open.value = true
  }

  async function openExisting(key) {
    const find = () => presets.value.find((p) => p.provider === key.provider && p.name === key.name)
    if (!find()) await load()
    const existing = find()
    if (existing) select(existing)
    else ElMessage.error(t("settings.models.noMatch"))
  }

  /** Keep a model that its provider offers, and open it; one that is there already is only opened. */
  async function addOffered(draft) {
    const sameProvider = presets.value.filter((p) => p.provider === draft.provider)
    const matches = sameProvider.filter((p) => p.model === draft.model && p.source === "user")
    const existing =
      sameProvider.find(
        (p) => p.name === draft.name && (p.source === "user" || p.model === draft.model),
      ) ||
      (matches.length === 1 && matches[0])
    if (existing) return select(existing)
    const name = sameProvider.some((p) => p.name === draft.name)
      ? freeName(draft.name, draft.provider, presets.value)
      : draft.name
    try {
      await settingsAPI.saveProfile({
        ...draft,
        name,
        create_only: true,
        catalog_model_id: draft.model,
      })
    } catch (err) {
      // Somebody else added it in the meantime.
      if (err.response?.status !== 409) {
        ElMessage.error(
          err.response?.data?.detail || err.message || t("settings.models.saveFailed"),
        )
        return
      }
    }
    await load()
    const added = presets.value.find((p) => p.provider === draft.provider && p.name === name)
    if (!added) return
    select(added)
    ElMessage.success(t("settings.models.added", { name }))
  }

  function close() {
    open.value = false
    selectedKey.value = ""
    editing.value = null
  }

  /** Back to the list on a phone, keeping the row highlighted. */
  function back() {
    open.value = false
  }

  async function save(payload) {
    const shown = editing.value
    try {
      const createOnly = mode.value === "new" || presetKey(payload) !== selectedKey.value
      await settingsAPI.saveProfile(createOnly ? { ...payload, create_only: true } : payload)
      ElMessage.success(t("settings.models.saved", { name: payload.name }))
      const key = `${payload.provider}/${payload.name}`
      // Another model opened meanwhile stays open.
      const stays = () => editing.value === shown
      if (stays()) selectedKey.value = key
      await load()
      const saved = presets.value.find((p) => presetKey(p) === key)
      if (saved && selectedKey.value === key) select(saved)
      if (shown?.model !== payload.model || shown?.provider !== payload.provider) warnOf(payload)
    } catch (err) {
      ElMessage.error(err.response?.data?.detail || err.message || t("settings.models.saveFailed"))
    }
  }

  /** Say when the provider cannot be used, or knows no such model. */
  async function warnOf({ provider, model }) {
    const found = await settingsAPI.lookAtBackend(provider, model).catch(() => null)
    if (disposed || !found || found.ok) return
    const message = [found.title, found.cause].filter(Boolean).join(". ")
    ElMessage({ type: "warning", message, duration: 10000, showClose: true })
  }

  /** Delete the user's model; one that changed a built-in model is that one again. */
  async function remove(preset) {
    const back = markOf(preset) === "changed"
    if (!preset?.provider) {
      ElMessage.error(t("settings.models.deleteFailed"))
      return
    }
    try {
      await ElMessageBox.confirm(t(`settings.models.${back ? "restore" : "delete"}Confirm`), {
        confirmButtonText: t(back ? "settings.models.restore" : "common.delete"),
        cancelButtonText: t("common.cancel"),
        type: "warning",
      })
    } catch {
      return
    }
    if (disposed) return
    try {
      await settingsAPI.deleteProfile(preset.name, preset.provider)
      ElMessage.success(
        t(`settings.models.${back ? "restored" : "deleted"}`, { name: preset.name }),
      )
      if (!back && presetKey(preset) === selectedKey.value) close()
      await load()
    } catch (err) {
      ElMessage.error(err.response?.data?.detail || t("settings.models.deleteFailed"))
    }
  }

  return {
    presets,
    loaded,
    selectedKey,
    mode,
    editing,
    open,
    load,
    select,
    startBlank,
    openExisting,
    addOffered,
    startFrom,
    close,
    back,
    save,
    remove,
  }
}
