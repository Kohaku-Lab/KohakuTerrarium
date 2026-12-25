<template>
  <ProviderRow :name="displayName" :identifier="backend.name" :status="status" :tone="backend.has_key || backend.available ? 'success' : 'info'" :subtitle="backend.base_url">
    <details v-if="backend.env_var || backend.backend_type || backend.masked_key" class="provider-connection-details">
      <FoldSummary>{{ t("settings.providers.connectionDetails") }}</FoldSummary>
      <div class="mt-2 space-y-1 font-mono break-all">
        <p>{{ backend.backend_type }}</p>
        <p v-if="backend.env_var">{{ backend.env_var }}</p>
        <p v-if="backend.masked_key">{{ backend.masked_key }}</p>
        <p v-if="backend.provider_name">{{ backend.provider_name }}</p>
        <p v-if="backend.provider_native_tools?.length">{{ backend.provider_native_tools.join(", ") }}</p>
      </div>
    </details>
    <template #actions>
      <template v-if="editing">
        <SecretInput small revealable :model-value="modelValue" :placeholder="t('settings.keys.enterKey')" :aria-label="t('settings.keys.enterKey')" :data-control="`key.field:${backend.name}`" :data-control-as="isNew ? 'provider.key-field' : null" class="provider-key-input" @update:model-value="$emit('update:modelValue', $event)" @keydown.enter="$emit('save')" />
        <el-button size="small" type="primary" :data-control="`key.save:${backend.name}`" :data-control-as="isNew ? 'provider.key-save' : null" :disabled="!modelValue" @click="$emit('save')">{{ t("common.save") }}</el-button>
        <el-button v-if="!backend.built_in && !backend.has_key && !backend.available" size="small" data-testid="no-key" @click="$emit('no-key')">{{ t("settings.providers.noKeyNeeded") }}</el-button>
        <el-button size="small" @click="$emit('cancel')">{{ t("common.cancel") }}</el-button>
      </template>
      <el-button v-else size="small" :data-control="`key.edit:${backend.name}`" :data-control-as="isNew ? 'provider.key' : null" :type="isNew && !backend.has_key && !backend.available ? 'primary' : 'default'" @click="$emit('edit')">{{ t(backend.has_key ? "settings.providers.changeKey" : "settings.keys.setKey") }}</el-button>
      <el-dropdown v-if="!editing && backend.has_key" trigger="click" @command="confirmRemove">
        <el-button size="small" :aria-label="t('settings.providers.more')">···</el-button>
        <template #dropdown
          ><el-dropdown-menu
            ><el-dropdown-item command="delete">{{ t("settings.keys.delete") }}</el-dropdown-item></el-dropdown-menu
          ></template
        >
      </el-dropdown>
      <slot name="actions" />
    </template>
  </ProviderRow>
</template>
<script setup>
import { computed } from "vue"
import { ElMessageBox } from "element-plus"
import FoldSummary from "@/design/text/FoldSummary.vue"
import SecretInput from "@/design/text/SecretInput.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { providerName } from "@/features/models/inventory/providerName"
import ProviderRow from "./ProviderRow.vue"
// `isNew`: it was just made, so a guide finds it without knowing its name.
const props = defineProps({ backend: { type: Object, required: true }, isNew: Boolean, editing: Boolean, modelValue: { type: String, default: "" } })
const emit = defineEmits(["update:modelValue", "edit", "save", "cancel", "delete", "no-key"])
const { t } = useI18n()
const status = computed(() => {
  if (props.backend.has_key) return t("settings.oauth.configured")
  return t(props.backend.available ? "settings.providers.noKeyNeeded" : "settings.providers.unconfigured")
})
const displayName = computed(() => providerName(props.backend.name, props.backend.built_in))
async function confirmRemove() {
  try {
    await ElMessageBox.confirm(t("settings.keys.deleteConfirm", { provider: props.backend.name }), { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  emit("delete")
}
</script>
<style scoped>
.provider-connection-details {
  margin-top: 0.25rem;
  font-size: var(--kt-fs-caption);
  color: var(--el-text-color-secondary);
}
.provider-key-input {
  flex-basis: 100%;
  width: 220px;
  max-width: 100%;
}
</style>
