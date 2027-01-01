<template>
  <div class="provider-row px-4 py-3 flex flex-col gap-3" :data-place="`provider:${id}`" :data-provider-state="state.kind">
    <div class="flex items-center gap-2" @contextmenu="openRowMenu">
      <div class="flex-1 min-w-0">
        <p class="m-0 flex flex-wrap items-baseline gap-x-2">
          <span class="kt-text-body font-medium text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]" data-provider-name>{{ name }}</span>
          <span v-if="plan" class="kt-text-caption text-warm-500 capitalize" data-provider-plan>{{ plan }}</span>
        </p>
        <p class="m-0 mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 kt-text-caption">
          <span class="inline-flex items-center gap-1.5" :class="LOOKS[state.kind].text"><span class="shrink-0" :class="LOOKS[state.kind].icon" aria-hidden="true" />{{ state.text }}</span>
          <span v-if="note" class="min-w-0 text-warm-500 [overflow-wrap:anywhere]">{{ note }}</span>
        </p>
      </div>
      <slot name="action" />
      <el-dropdown v-if="shownItems.length" class="shrink-0 -mr-2.5 [@media(pointer:coarse)]:-mr-3.5" trigger="click" placement="bottom-end" @command="(item) => item.run()">
        <button type="button" class="btn-icon !w-9 !h-9" :title="t('settings.providers.more')" :aria-label="`${t('settings.providers.more')}: ${name}`" data-row-more data-provider-menu><span class="i-carbon-overflow-menu-horizontal" aria-hidden="true" /></button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item v-for="item in shownItems" :key="item.id" :command="item" :data-provider-do="item.id">{{ item.label }}</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
    <slot />
    <div v-if="$slots.usage" class="empty:hidden" data-place="usage"><slot name="usage" /></div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { openRowMenu } from "@/design/menu/rowMenu"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One provider: its name, its state in a word, the one next step as `action`, and behind the menu
 * what is seldom needed (`items`, `{id, label, run}`; one that does not apply is null). `state` is
 * `{kind, text}` with the kinds `ready`, `busy`, `waits` (for the user) and `ended`.
 */
const props = defineProps({
  id: { type: String, required: true },
  name: { type: String, required: true },
  state: { type: Object, required: true },
  plan: { type: String, default: "" },
  note: { type: String, default: "" },
  items: { type: Array, default: () => [] },
})

const LOOKS = {
  ready: { icon: "i-carbon-checkmark text-sage", text: "text-warm-600 dark:text-warm-300" },
  busy: { icon: "i-carbon-circle-dash animate-spin text-aquamarine", text: "text-warm-600 dark:text-warm-300" },
  waits: { icon: "i-carbon-help", text: "text-amber-shadow dark:text-amber-light" },
  ended: { icon: "i-carbon-warning-alt", text: "text-coral-shadow dark:text-coral-light" },
}

const { t } = useI18n()
const shownItems = computed(() => props.items.filter(Boolean))
</script>
