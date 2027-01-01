<template>
  <div class="flex items-center gap-2 w-full min-w-0">
    <button class="h-8 px-2 rounded-lg inline-flex items-center gap-1.5 shrink-0 whitespace-nowrap kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('studio.frame.back')" data-test="module-back" @click="$emit('back')"><span class="i-carbon-arrow-left" />{{ t("studioApp.nav.overview") }}</button>
    <span class="text-warm-400">/</span>
    <span :class="[meta.icon, meta.accent]" class="shrink-0" />
    <h1 class="kt-text-body font-semibold text-warm-800 dark:text-warm-100 truncate" :title="path || name">{{ name }}</h1>
    <span class="kt-text-caption text-warm-500 shrink-0 max-lg:hidden">{{ t(`studioApp.kind.${kind}.noun`) }}</span>
    <span v-if="dirty" class="flex items-center gap-1 kt-text-caption text-iolite dark:text-iolite-light shrink-0" :title="t('studio.frame.unsaved')">
      <span class="w-1.5 h-1.5 rounded-full bg-iolite-mark" />
      <span class="max-lg:hidden">{{ t("studio.frame.unsaved") }}</span>
    </span>

    <div class="flex-1" />

    <span v-if="check" class="flex items-center gap-1 kt-text-caption min-w-0" :class="check.ok ? 'text-sage' : 'text-coral'" :title="checkText" data-test="module-check-result">
      <span :class="check.ok ? 'i-carbon-checkmark-filled' : 'i-carbon-warning-filled'" class="shrink-0" />
      <span class="truncate max-w-72">{{ checkText }}</span>
    </span>
    <!-- A tool is tried instead. -->
    <KButton v-if="kind !== 'tools'" size="sm" variant="secondary" :icon="checking ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-task-approved'" :disabled="checking || saving" :title="dirty ? t('studioApp.check.saveFirst') : t('studioApp.check.hint')" data-test="module-check" @click="$emit('check')">
      {{ t("studioApp.check.label") }}
    </KButton>
    <KButton size="sm" variant="secondary" :disabled="!dirty || saving" @click="$emit('discard')">
      {{ t("studio.frame.discard") }}
    </KButton>
    <KButton size="sm" variant="primary" :icon="saving ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-save'" :disabled="!dirty || saving" title="Ctrl/Cmd-S" @click="$emit('save')">
      {{ saving ? t("studio.frame.saving") : t("studio.frame.save") }}
    </KButton>
    <MoreButton v-if="has" :name="name" class="shrink-0" data-test="module-more" @click="open($event, { kind, name, title: name })" />
    <ThingMenu :menu="menu" @close="menu = null" @deleted="$emit('back')" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import { kindMeta } from "@/features/studio/app/studioKinds"
import MoreButton from "@/features/studio/deleting/MoreButton.vue"
import ThingMenu from "@/features/studio/deleting/ThingMenu.vue"
import { useThingMenu } from "@/features/studio/deleting/useThingMenu"
import KButton from "@/features/studio/common/KButton.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The module editor's head: what it is, unsaved state, the last Check result, Check / Discard / Save, and its menu. */
const { t } = useI18n()
const { menu, has, open } = useThingMenu()

const props = defineProps({
  kind: { type: String, required: true },
  name: { type: String, default: "" },
  path: { type: String, default: "" },
  dirty: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  checking: { type: Boolean, default: false },
  /** The last check: `{ok, errors, loaded}` or null. */
  check: { type: Object, default: null },
})

defineEmits(["back", "save", "discard", "check"])

const meta = computed(() => kindMeta(props.kind))
const checkText = computed(() => {
  if (!props.check) return ""
  if (props.check.ok) return t("studioApp.check.ok", { name: props.check.loaded })
  const e = props.check.errors?.[0] || {}
  return e.line ? t("studioApp.check.atLine", { line: e.line, message: e.message }) : e.message || ""
})
</script>
