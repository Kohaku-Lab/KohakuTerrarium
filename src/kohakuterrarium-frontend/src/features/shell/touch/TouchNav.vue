<template>
  <nav ref="bar" class="kt-v2 kt-tap kt-v2-chrome kt-v2-edge shrink-0 flex border-t pb-[env(safe-area-inset-bottom)]" :aria-label="t('touch.nav.label')" data-region data-bottom-bar data-test="touch-nav">
    <button v-for="item in ROOTS" :key="item.id" type="button" class="flex-1 !min-w-fit min-h-[54px] flex flex-col items-center justify-center gap-0.5 px-0.5 [@media(max-height:480px)_and_(min-width:560px)]:min-h-11 [@media(max-height:480px)_and_(min-width:560px)]:flex-row [@media(max-height:480px)_and_(min-width:560px)]:gap-2 text-xs leading-[15px] whitespace-nowrap active:bg-warm-200/60 dark:active:bg-warm-800" :class="current === item.id ? 'text-iolite dark:text-iolite-light font-medium' : 'text-warm-600 dark:text-warm-400'" :aria-current="current === item.id ? 'page' : undefined" :aria-label="named ? undefined : t(item.label)" :data-test="`touch-nav-${item.id}`" @click="$emit('go', item)">
      <span class="relative flex"><span :class="item.icon" class="text-lg" /><AuditCount v-if="item.id === 'settings'" class="absolute -top-1 left-full" /></span><span v-show="named">{{ t(item.label) }}</span>
    </button>
    <PhoneLayoutReturn icon class="hidden [@media(max-height:480px)]:flex flex-1" />
  </nav>
</template>

<script setup>
import { ref } from "vue"

import AuditCount from "@/features/settings/audit/AuditCount.vue"
import PhoneLayoutReturn from "@/features/shell/macro/PhoneLayoutReturn.vue"
import { ROOTS } from "@/features/shell/touch/roots"
import { useI18n } from "@/platform/i18n/i18n"
import { useWordsFit } from "@/design/dom/useWordsFit"

/** The main pages of the touch shell, `current` marked; `go` gives the tapped one. All of them are always in view: without their names where these take too much room. On a low screen the way back to the phone layout stands at the end. */
defineProps({ current: { type: String, default: "" } })
defineEmits(["go"])

const { t } = useI18n()
const bar = ref(null)
const named = useWordsFit(bar, () => ROOTS.map((item) => t(item.label)))
</script>
