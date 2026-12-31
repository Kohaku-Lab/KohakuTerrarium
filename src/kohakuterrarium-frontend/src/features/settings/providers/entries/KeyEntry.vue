<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="state" :note="note" :items="[plan.item, ...items, ...extra]">
    <template v-if="several && !adding" #action>
      <KButton size="sm" icon="i-carbon-add" :data-control="`key.edit:${backend.name}`" data-test="key-add" @click="add">{{ t("keys.add") }}</KButton>
    </template>
    <template v-else-if="!editing && (!ready || shown)" #action>
      <KButton size="sm" :data-control="`key.edit:${backend.name}`" :data-control-as="isNew ? 'provider.key' : null" @click="providers.editKey(backend.name)">{{ t(backend.has_key ? "settings.providers.changeKey" : "settings.keys.setKey") }}</KButton>
    </template>
    <p v-if="(own || (ready && backend.site)) && backend.base_url" class="m-0 -mt-2 kt-text-caption text-warm-500 [overflow-wrap:anywhere]">{{ [backend.site && t(`providers.site.${backend.site}`), backend.base_url].filter(Boolean).join(" · ") }}</p>
    <KeyList v-if="several" :provider="backend.name" :title="nameOf(backend, t)" :keys="backend.keys" :rotate="backend.rotate" :variable="backend.env_var" :providers="providers" />
    <KeyEditor v-if="adding" v-model:called="called" :model-value="providers.typed" :name="backend.name" :place="providers.keysPlace" @update:model-value="providers.type" @save="providers.saveKey(backend.name, undefined, called.trim() || usualName)" @cancel="providers.editKey('')" />
    <KeyEditor v-if="editing" :model-value="providers.typed" :name="backend.name" :place="providers.keysPlace" :is-new="isNew" :may-lack="own && !ready" @update:model-value="providers.type" @save="providers.saveKey(backend.name)" @no-key="providers.saveKey(backend.name, NO_KEY)" @cancel="providers.editKey('')" />
    <ProviderLook v-if="!several" :look="providers.looks[backend.name]" />
    <QwenEndpoint v-if="backend.built_in && backend.name === 'qwen' && providers.onHost" :backend="backend" @saved="providers.load" />
    <template v-if="plan.shown" #usage><PlanUsage v-bind="plan.shown" @use="plan.use" /></template>
  </ProviderEntry>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import PlanUsage from "@/features/settings/account/PlanUsage.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import { usePlanUsage } from "@/features/settings/providers/entries/usePlanUsage"
import KeyEditor from "@/features/settings/providers/keys/KeyEditor.vue"
import KeyList from "@/features/settings/providers/keys/KeyList.vue"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import ProviderLook from "@/features/settings/providers/ProviderLook.vue"
import QwenEndpoint from "@/features/settings/providers/QwenEndpoint.vue"
import { ANOTHER, NO_KEY, isOwn } from "@/features/settings/providers/useProviders"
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
const plan = usePlanUsage(
  () => props.backend,
  () => props.providers.node,
  () => ready.value,
  () => props.backend.masked_key,
)
// Its key is one press away while somebody looks for it, also where the server needs none.
const shown = computed(() => props.asked || props.isNew)
const editing = computed(() => props.providers.isEditing(props.backend.name))
const several = computed(() => props.backend.keys?.length > 1)
const adding = computed(() => props.providers.isEditing(props.backend.name, ANOTHER))
const called = ref("")
const usualName = computed(() => t("keys.nth", { n: (props.backend.keys?.length || 0) + 1 }))
function add() {
  called.value = usualName.value
  props.providers.editKey(props.backend.name, ANOTHER)
}
const state = computed(() => (ready.value ? { kind: "ready", text: t("providers.state.ready") } : { kind: "waits", text: t("providers.state.key") }))
const note = computed(() => {
  const { has_key: key, masked_key: masked, env_var: variable } = props.backend
  if (several.value) return t("keys.count", { count: props.backend.keys.length })
  if (key) return masked || ""
  if (!ready.value) return ""
  return variable ? t("providers.fromVariable", { name: variable }) : t("settings.providers.noKeyNeeded")
})
const items = computed(() => {
  const { backend, providers } = props
  const { name } = backend
  // What is done with one of several is in its own row.
  if (several.value) return []
  return [ready.value && !shown.value && { id: "key", label: t(backend.has_key ? "settings.providers.changeKey" : "settings.keys.setKey"), run: () => providers.editKey(name) }, backend.keys?.length === 1 && { id: "add-key", label: t("keys.addAnother"), run: add }, ready.value && providers.onHost && (backend.base_url || backend.built_in) && { id: "look", label: t("settings.providers.look"), run: () => providers.test(name) }, backend.has_key && { id: "delete-key", label: t("settings.keys.delete"), run: deleteKey }]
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
