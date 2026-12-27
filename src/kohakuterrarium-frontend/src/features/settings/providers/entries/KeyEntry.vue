<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="state" :note="note" :items="[...items, ...extra]">
    <template v-if="!editing && (!ready || shown)" #action>
      <KButton size="sm" :data-control="`key.edit:${backend.name}`" :data-control-as="isNew ? 'provider.key' : null" @click="providers.editKey(backend.name)">{{ t(backend.has_key ? "settings.providers.changeKey" : "settings.keys.setKey") }}</KButton>
    </template>
    <p v-if="(own || (ready && backend.site)) && backend.base_url" class="m-0 -mt-2 kt-text-caption text-warm-500 [overflow-wrap:anywhere]">{{ [backend.site && t(`providers.site.${backend.site}`), backend.base_url].filter(Boolean).join(" · ") }}</p>
    <KeyEditor v-if="editing" :model-value="providers.typed" :name="backend.name" :place="providers.keysPlace" :is-new="isNew" :may-lack="own && !ready" @update:model-value="providers.type" @save="providers.saveKey(backend.name)" @no-key="providers.saveKey(backend.name, NO_KEY)" @cancel="providers.editKey('')" />
    <ProviderLook :look="providers.looks[backend.name]" />
    <QwenEndpoint v-if="backend.built_in && backend.name === 'qwen' && providers.onHost" :backend="backend" @saved="providers.load" />
  </ProviderEntry>
</template>

<script setup>
import { computed } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import KeyEditor from "@/features/settings/providers/KeyEditor.vue"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import ProviderLook from "@/features/settings/providers/ProviderLook.vue"
import QwenEndpoint from "@/features/settings/providers/QwenEndpoint.vue"
import { NO_KEY, isOwn } from "@/features/settings/providers/useProviders"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A provider that is used with a key: one KT knows, one's own, or one of a package. `asked`:
 * somebody was led to its key, which is then in view. `isNew`: it was just made. `extra` are
 * further items of its menu.
 */
const props = defineProps({
  backend: { type: Object, required: true },
  providers: { type: Object, required: true }, // of `useProviders`
  asked: Boolean,
  isNew: Boolean,
  extra: { type: Array, default: () => [] },
})

const { t } = useI18n()
const own = computed(() => isOwn(props.backend))
const ready = computed(() => Boolean(props.backend.has_key || props.backend.available))
// Its key is one press away while somebody looks for it, also where the server needs none.
const shown = computed(() => props.asked || props.isNew)
const editing = computed(() => props.providers.editing === props.backend.name)
const state = computed(() => (ready.value ? { kind: "ready", text: t("providers.state.ready") } : { kind: "waits", text: t("providers.state.key") }))
const note = computed(() => {
  const { has_key: key, masked_key: masked, env_var: variable } = props.backend
  if (key) return masked || ""
  if (!ready.value) return ""
  return variable ? t("providers.fromVariable", { name: variable }) : t("settings.providers.noKeyNeeded")
})
const items = computed(() => {
  const { backend, providers } = props
  const { name } = backend
  return [ready.value && !shown.value && { id: "key", label: t(backend.has_key ? "settings.providers.changeKey" : "settings.keys.setKey"), run: () => providers.editKey(name) }, ready.value && providers.onHost && (backend.base_url || backend.built_in) && { id: "look", label: t("settings.providers.look"), run: () => providers.test(name) }, backend.has_key && { id: "delete-key", label: t("settings.keys.delete"), run: deleteKey }]
})

async function deleteKey() {
  try {
    await ElMessageBox.confirm(t("settings.keys.deleteConfirm", { provider: nameOf(props.backend, t) }), { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  await props.providers.deleteKey(props.backend.name)
}
</script>
