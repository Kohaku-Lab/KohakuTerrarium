<template>
  <nav class="shrink-0 tight:shrink tight:min-w-0 flex items-end gap-0.5 self-end" role="tablist" :aria-label="t('tabs.label')">
    <button v-for="s in SESSION_TABS" :key="s.id" role="tab" :aria-selected="active(s.id)" class="kt-v2-tab h-9 kt-text-body flex items-center whitespace-nowrap transition-colors" :class="[active(s.id) ? 'kt-v2-tab--active text-warm-800 dark:text-warm-100 font-medium' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200', labelled(s.id) ? 'px-4 tight:px-2.5 shrink-0' : 'px-3 tight:px-0 tight:w-8 tight:min-w-6 tight:justify-center']" :title="labelled(s.id) ? null : t(`tab.${s.id}`)" :data-test="`v2-tab-${s.id}`" @click="ctx.setTab(s.id)">
      <span class="shrink-0" :class="[s.icon, active(s.id) ? 'text-iolite dark:text-iolite-light' : '']" /><span data-tab-label class="overflow-hidden" :class="labelled(s.id) ? 'ml-2 tight:ml-1.5' : 'w-0'">{{ t(`tab.${s.id}`) }}</span>
    </button>
  </nav>
</template>

<script setup>
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { SESSION_TABS } from "@/features/session/model/sessionModel"
import { useV2T } from "@/features/session/model/v2Strings"

/** The session tabs as browser-style tabs fused into the page; without `labels` only the chosen one says its name. */
const props = defineProps({ labels: { type: Boolean, default: true } })
const ctx = useSessionV2()
const t = useV2T()
const active = (id) => ctx.tab.value === id
const labelled = (id) => props.labels || active(id)
</script>
