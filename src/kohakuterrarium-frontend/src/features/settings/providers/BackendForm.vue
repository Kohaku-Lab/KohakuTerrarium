<template>
  <div class="grid grid-cols-[1fr_1fr] gap-3">
    <div data-control="provider.name">
      <label class="kt-text-caption text-warm-400 mb-1 block">{{ t("settings.backends.name") }}</label>
      <el-input :aria-label="t('settings.backends.name')" :model-value="form.name" size="small" placeholder="my-provider" :disabled="isEditing" @update:model-value="updateField('name', $event)" />
    </div>
    <div data-control="provider.kind">
      <label class="kt-text-caption text-warm-400 mb-1 block">{{ t("settings.backends.backendType") }}</label>
      <el-select :aria-label="t('settings.backends.backendType')" :model-value="form.backend_type" size="small" class="w-full" @update:model-value="updateField('backend_type', $event)">
        <el-option v-for="type in typeOptions" :key="type.name" :value="type.name" :label="type.label" />
      </el-select>
    </div>
    <ApiDialectField v-if="form.backend_type === 'openai'" class="col-span-2" :model-value="form.api_dialect" :effective="form.effective_api_dialect" @update:model-value="updateField('api_dialect', $event)" />
    <div v-if="needsEndpoint" class="col-span-2" data-control="provider.address">
      <label class="kt-text-caption text-warm-400 mb-1 block">{{ t("settings.backends.baseUrl") }}</label>
      <el-input :aria-label="t('settings.backends.baseUrl')" :model-value="form.base_url" size="small" placeholder="https://api.example.com/v1" @update:model-value="updateField('base_url', $event)" />
    </div>
    <div class="col-span-2">
      <label class="kt-text-caption text-warm-400 mb-1 block">{{ t("settings.backends.providerName") }}</label>
      <el-input :aria-label="t('settings.backends.providerName')" :model-value="form.provider_name" size="small" :placeholder="form.name || 'my-provider'" @update:model-value="updateField('provider_name', $event)" />
      <p class="kt-text-caption text-warm-400 mt-1">
        {{ t("settings.backends.providerNameHint") }}
      </p>
    </div>
    <div v-if="nativeToolCatalog.length" class="col-span-2">
      <label class="kt-text-caption text-warm-400 mb-1 block">{{ t("settings.backends.nativeTools") }}</label>
      <el-checkbox-group :model-value="form.provider_native_tools" class="flex flex-col gap-1" @update:model-value="updateField('provider_native_tools', $event)">
        <el-checkbox v-for="tool in nativeToolCatalog" :key="tool.name" :value="tool.name" class="!mr-0">
          <span class="font-mono kt-text-caption">{{ tool.name }}</span>
          <span class="kt-text-caption text-warm-400 ml-1"> ({{ tool.provider_support.length ? tool.provider_support.join(", ") : "any" }}) </span>
          <span v-if="tool.description" class="kt-text-caption text-warm-400 ml-1 truncate">— {{ tool.description }}</span>
        </el-checkbox>
      </el-checkbox-group>
      <p class="kt-text-caption text-warm-400 mt-1">
        {{ t("settings.backends.nativeToolsHint") }}
      </p>
    </div>
    <p v-if="isEditing" class="col-span-2 m-0 kt-text-caption text-warm-400">{{ t("settings.models.fromWhen") }}</p>
    <div class="col-span-2 flex justify-end gap-2">
      <el-button size="small" @click="$emit('cancel')">
        {{ t("common.cancel") }}
      </el-button>
      <el-button type="primary" size="small" :disabled="!form.name || !form.backend_type" data-control="provider.save" @click="$emit('save')">
        {{ t("common.save") }}
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import ApiDialectField from "@/features/settings/providers/ApiDialectField.vue"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  form: { type: Object, required: true },
  nativeToolCatalog: { type: Array, default: () => [] },
  isEditing: { type: Boolean, default: false },
})

const emit = defineEmits(["save", "cancel", "update-field"])

const { t } = useI18n()

const DEFAULT_TYPES = [
  { name: "openai", label: "openai", credentials: "api_key" },
  { name: "codex", label: "openai-responses (codex)", credentials: "api_key" },
  { name: "anthropic", label: "anthropic", credentials: "api_key" },
]
const packageTypes = ref([])
const typeOptions = computed(() => [...DEFAULT_TYPES, ...packageTypes.value])
const needsEndpoint = computed(() => !["external", "none"].includes(typeOptions.value.find((type) => type.name === props.form.backend_type)?.credentials))

onMounted(async () => {
  try {
    const data = await settingsAPI.getBackendTypes()
    packageTypes.value = (data.backend_types || []).filter((type) => type.source === "package").map((type) => ({ name: type.name, label: `${type.display_name || type.name} (${type.package})`, credentials: type.credentials }))
  } catch {
    packageTypes.value = []
  }
})

function updateField(key, value) {
  emit("update-field", { key, value })
}
</script>
