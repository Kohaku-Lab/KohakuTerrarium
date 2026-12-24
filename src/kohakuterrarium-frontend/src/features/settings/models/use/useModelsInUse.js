import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import { keyOfSelector, presetKey } from "@/features/settings/models/presetModel"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** The models KT itself uses: the default one of new creatures and the one that writes summaries. */
export function useModelsInUse() {
  const { t } = useI18n()
  const standard = ref("")
  const unknownOption = ref(false) // the default names an option its model does not have
  const compaction = ref("")
  const ready = ref(false)

  async function load() {
    try {
      const [first, second] = await Promise.all([
        settingsAPI.getDefaultModel(),
        settingsAPI.getCompactModel(),
      ])
      standard.value = first.default_model || ""
      unknownOption.value = !!first.unknown_option
      compaction.value = second.compact_model || ""
      ready.value = true
    } catch (err) {
      ElMessage.error(apiErrorDetail(err))
    }
  }

  async function saveStandard(model) {
    standard.value = (await settingsAPI.setDefaultModel(model)).default_model
    unknownOption.value = false
    ElMessage.success(t("settings.models.defaultSet", { name: standard.value }))
    return standard.value
  }

  async function saveCompaction(model) {
    compaction.value = (await settingsAPI.setCompactModel(model)).compact_model
    const name = compaction.value
    ElMessage.success(t(name ? "compactModel.saved" : "compactModel.savedOwn", { model: name }))
    return name
  }

  const keys = computed(() => ({
    default: keyOfSelector(standard.value),
    compaction: keyOfSelector(compaction.value),
  }))
  const usesOf = (model) =>
    Object.keys(keys.value).filter((use) => keys.value[use] === presetKey(model))

  /** Use `model` for `use`, "default" or "compaction". */
  async function choose(use, model) {
    try {
      await (use === "default" ? saveStandard : saveCompaction)(presetKey(model))
    } catch (err) {
      ElMessage.error(apiErrorDetail(err))
    }
  }

  return {
    standard,
    unknownOption,
    compaction,
    ready,
    keys,
    load,
    saveStandard,
    saveCompaction,
    usesOf,
    choose,
  }
}
