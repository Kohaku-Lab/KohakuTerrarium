<template>
  <div class="flex flex-col gap-6 max-md:gap-5" data-test="model-list">
    <div class="flex flex-wrap items-center gap-2">
      <el-input :model-value="query" size="small" clearable class="flex-1 basis-36" data-control="model.search" :placeholder="t('settings.models.search')" :aria-label="t('settings.models.search')" data-model-search @update:model-value="(value) => emit('update:query', value)">
        <template #prefix><span class="i-carbon-search" /></template>
      </el-input>
      <KButton size="sm" data-control="model.new" data-model-new @click="emit('add', '')"><span class="i-carbon-add" />{{ t("settings.models.add") }}</KButton>
    </div>

    <div v-if="groups.ready.length" class="flex flex-col gap-5">
      <ReadyProvider v-for="group in groups.ready" :key="group.name" :group="group" :uses-of="usesOf" :all="searching" @open="(model) => emit('open', model)" @use="(kind, model) => emit('use', kind, model)" @duplicate="(model) => emit('duplicate', model)" @remove="(model) => emit('remove', model)" @add="(name) => emit('add', name)" />
    </div>

    <SettingsGroup v-if="groups.gone.length" :title="t('settings.models.gone')" :description="t('settings.models.goneHint')" data-gone-models data-place="gone-models">
      <div v-for="model in groups.gone" :key="presetKey(model)" class="px-4 py-1.5 min-h-11 flex items-center gap-3" :data-gone-model="presetKey(model)">
        <button type="button" class="flex-1 min-w-0 flex flex-wrap items-center gap-x-2 text-left" @click="emit('open', model)">
          <span class="kt-text-body text-warm-700 dark:text-warm-200 [overflow-wrap:anywhere]">{{ model.name }}</span>
          <span class="kt-text-caption text-warm-500 [overflow-wrap:anywhere]">{{ providerOf(model) }}</span>
        </button>
        <KButton size="sm" variant="ghost" @click="emit('remove', model)">{{ t("common.delete") }}</KButton>
      </div>
    </SettingsGroup>

    <SettingsGroup v-if="groups.locked.length" :title="t('settings.models.locked')" data-locked-providers data-place="locked-models">
      <LockedProvider v-for="group in groups.locked" :key="group.name" :group="group" :uses-of="usesOf" :all="searching" @open="(model) => emit('open', model)" @configure="(name) => emit('configure', name)" />
    </SettingsGroup>

    <KButton v-if="groups.ready.length && !searching" variant="ghost" class="self-start -ml-3" data-test="models-add-provider" @click="connectModel()"><span class="i-carbon-add" aria-hidden="true" />{{ t("setup.connect") }}</KButton>

    <div v-if="searching && !found" class="py-6 flex flex-col items-center gap-3 text-center" data-no-match>
      <p class="kt-text-body text-warm-500">{{ t("settings.models.noMatch") }}</p>
      <KButton size="sm" @click="emit('add', '')">{{ t("settings.models.askProvider") }}</KButton>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import LockedProvider from "@/features/settings/models/list/LockedProvider.vue"
import ReadyProvider from "@/features/settings/models/list/ReadyProvider.vue"
import { presetKey, providerOf } from "@/features/settings/models/presetModel"
import { useI18n } from "@/platform/i18n/i18n"
import { connectModel } from "@/state/setup/state"

/** Every model: those that can be used first, then the ones without a provider, then the providers without a key, and the way to add one. */
const props = defineProps({
  groups: { type: Object, required: true }, // of `modelGroups`
  usesOf: { type: Function, required: true },
  query: { type: String, default: "" },
})
const emit = defineEmits(["update:query", "open", "use", "duplicate", "remove", "add", "configure"])

const { t } = useI18n()
const searching = computed(() => Boolean(props.query.trim()))
const found = computed(() => props.groups.ready.length + props.groups.gone.length + props.groups.locked.length)
</script>
