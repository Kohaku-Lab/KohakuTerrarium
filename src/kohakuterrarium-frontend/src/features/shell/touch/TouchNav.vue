<template>
  <nav class="kt-v2 kt-tap kt-v2-chrome kt-v2-edge shrink-0 flex border-t pb-[env(safe-area-inset-bottom)]" :aria-label="t('touch.nav.label')" data-region data-bottom-bar data-test="touch-nav">
    <button v-for="item in items" :key="item.id" type="button" class="flex-1 !min-w-fit min-h-[54px] flex flex-col items-center justify-center gap-0.5 [@media(max-height:480px)]:min-h-11 [@media(max-height:480px)]:flex-row [@media(max-height:480px)]:gap-2 text-xs leading-[15px] whitespace-nowrap active:bg-warm-200/60 dark:active:bg-warm-800" :class="[studio ? 'px-0.5' : 'px-1', current === item.id ? 'text-iolite dark:text-iolite-light font-medium' : 'text-warm-600 dark:text-warm-400']" :aria-current="current === item.id ? 'page' : undefined" :data-test="`touch-nav-${item.id}`" @click="$emit('go', item)">
      <span class="relative flex"><span :class="item.icon" class="text-lg" /><AuditCount v-if="item.id === 'settings'" class="absolute -top-1 left-full" /></span>{{ t(item.label) }}
    </button>
  </nav>
</template>

<script setup>
import { computed } from "vue"

import AuditCount from "@/features/settings/audit/AuditCount.vue"
import { ROOTS, STUDIO_ROOT } from "@/features/shell/touch/model/roots"
import { useI18n } from "@/platform/i18n/i18n"

/** The main pages of the touch shell, with `studio` that one too, `current` marked; `go` gives the tapped one. */
const props = defineProps({
  current: { type: String, default: "" },
  studio: { type: Boolean, default: false },
})
defineEmits(["go"])

const { t } = useI18n()
const items = computed(() => (props.studio ? [...ROOTS.slice(0, -1), STUDIO_ROOT, ROOTS.at(-1)] : ROOTS))
</script>
