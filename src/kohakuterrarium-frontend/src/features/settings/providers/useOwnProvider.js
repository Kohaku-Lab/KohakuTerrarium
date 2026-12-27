import { ElMessage } from "element-plus"
import { reactive, ref } from "vue"

import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

const EMPTY = {
  name: "",
  backend_type: "openai",
  base_url: "",
  provider_name: "",
  provider_native_tools: [],
  api_dialect: null,
  effective_api_dialect: null,
}

/** The form of a provider of one's own: `open()` for a new one, or for `backend`. `added(name)` follows a new one. */
export function useOwnProvider(providers, added) {
  const { t } = useI18n()
  const form = reactive({ ...EMPTY })
  // Whether the form is there; `editing` names the provider it changes, empty for a new one.
  const shown = ref(false)
  const editing = ref("")
  const tools = ref([])
  let before = null

  async function loadTools() {
    if (tools.value.length) return
    tools.value = (await settingsAPI.getNativeTools().catch(() => ({}))).tools || []
  }

  function open(backend = null) {
    const own = Object.fromEntries(
      Object.keys(EMPTY).map((key) => [key, backend?.[key] ?? EMPTY[key]]),
    )
    Object.assign(form, { ...own, provider_native_tools: [...own.provider_native_tools] })
    before = backend
    editing.value = backend?.name || ""
    shown.value = true
    loadTools()
  }

  const close = () => (shown.value = false)

  function change({ key, value }) {
    if (key === "backend_type" && value !== form.backend_type)
      form.api_dialect = form.effective_api_dialect = null
    form[key] = key === "provider_native_tools" ? [...(value || [])] : value
  }

  /** Save the form, which closes when that went well. */
  async function save() {
    const name = form.name.trim()
    if (!name || !form.backend_type) return
    const native = new Set(form.provider_native_tools)
    if (form.backend_type === "codex" && (form.provider_name || name) === "codex")
      native.add("image_gen")
    const dialect =
      form.backend_type === "openai"
        ? { api_dialect: form.api_dialect }
        : before?.backend_type === "openai"
          ? { api_dialect: null }
          : {}
    try {
      await settingsAPI.saveBackend({
        name,
        backend_type: form.backend_type,
        base_url: form.base_url,
        provider_name: form.provider_name || name,
        provider_native_tools: [...native],
        ...dialect,
      })
    } catch (err) {
      ElMessage.error(err.response?.data?.detail || t("settings.provider.saveFailed"))
      return
    }
    close()
    await providers.load()
    providers.test(name)
    if (!editing.value) await added(name)
  }

  return reactive({ form, shown, editing, tools, open, close, change, save })
}
