<template>
  <div data-place="keys" data-test="provider-names">
    <button type="button" :class="ROW" :aria-expanded="open" data-control="keys.unfold" data-test="keys-fold-toggle" @click="open = !open">
      <span class="i-carbon-list mt-0.5 shrink-0 kt-text-title text-iolite" aria-hidden="true" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("settings.providers.showUnconfigured", { n: providers.lacking.length }) }}</span>
        <span class="block kt-text-caption leading-5 text-warm-500 [overflow-wrap:anywhere]">{{ where }}</span>
      </span>
      <span class="mt-1 shrink-0 text-warm-400" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
    </button>
    <div v-if="open" class="pl-12 pr-4 pb-3">
      <div v-for="backend in providers.lacking" :key="backend.name" class="py-1.5 min-h-11 flex flex-col justify-center gap-2" :data-place="`provider:${backend.name}`" :data-test="`provider-name-${backend.name}`">
        <div class="flex items-center gap-3">
          <span class="flex-1 min-w-0 kt-text-body text-warm-800 dark:text-warm-100">{{ nameOf(backend, t) }}</span>
          <KButton v-if="providers.editing !== backend.name" size="sm" :aria-label="`${t('settings.keys.setKey')}: ${nameOf(backend, t)}`" :data-control="`key.edit:${backend.name}`" @click="providers.editKey(backend.name)">{{ t("settings.keys.setKey") }}</KButton>
        </div>
        <KeyEditor v-if="providers.editing === backend.name" :model-value="providers.typed" :name="backend.name" @update:model-value="providers.type" @save="save(backend)" @cancel="providers.editKey('')" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import { step } from "@/features/pointing/pointing"
import { ROW } from "@/features/settings/providers/adding/row"
import { nameOf } from "@/features/settings/providers/entries/names"
import KeyEditor from "@/features/settings/providers/KeyEditor.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A row that unfolds the providers KT knows by name and that have no key yet; one whose key is being typed unfolds them. Emits `saved` with the provider. */
const props = defineProps({ providers: { type: Object, required: true } }) // of `useProviders`
const emit = defineEmits(["saved"])

const { t } = useI18n()
const open = ref(false)
const where = computed(() => (props.providers.keysPlace ? t("settings.keys.storageHint", { place: props.providers.keysPlace }) : t("settings.keys.inKeychain")))
watch(
  () => props.providers.editing || step.value?.control.startsWith("key.edit:"),
  (asked) => asked && (open.value = true),
  { immediate: true },
)

async function save(backend) {
  if (await props.providers.saveKey(backend.name)) emit("saved", backend)
}
</script>
