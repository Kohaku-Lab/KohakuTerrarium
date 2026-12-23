<template>
  <div class="flex flex-col gap-4" data-test="setup-sources">
    <template v-for="part in parts" :key="part.id">
      <slot v-if="part.id === 'other'" />
      <section class="flex flex-col gap-2">
        <h3 class="kt-text-caption m-0 uppercase tracking-wider text-warm-500 dark:text-warm-400">{{ part.title }}</h3>
        <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
          <div v-for="source in part.sources" :key="source.id" :data-test="`setup-source-${source.id}`">
            <button type="button" :class="ROW" :disabled="disabled(source)" :aria-expanded="typed(source) ? open === source.id : undefined" @click="pick(source)">
              <span :class="[ICONS[source.kind] || 'i-carbon-password', disabled(source) ? 'text-warm-400' : 'text-iolite']" class="mt-0.5 shrink-0 text-lg" aria-hidden="true" />
              <span class="flex-1 min-w-0">
                <span class="block text-sm font-medium" :class="disabled(source) ? 'text-warm-500 dark:text-warm-400' : 'text-warm-800 dark:text-warm-100'">{{ source.title.text }}</span>
                <span class="block text-[13px] leading-5 text-warm-500 dark:text-warm-400 break-words"
                  ><component :is="i % 2 ? 'code' : 'span'" v-for="(piece, i) in source.detail.text.split('`')" :key="i">{{ piece }}</component></span
                >
                <span v-if="source.usable" class="block mt-1 text-[13px] leading-5 text-iolite">{{ source.button }}</span>
                <span v-if="source.usable" class="block text-[13px] leading-5 text-warm-500 dark:text-warm-400">{{ source.terms }}</span>
              </span>
              <span v-if="!disabled(source)" :class="typed(source) ? (open === source.id ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down') : 'i-carbon-chevron-right'" class="mt-1 shrink-0 text-warm-400" aria-hidden="true" />
            </button>
            <ValueForm v-if="typed(source) && open === source.id" class="px-4 pt-3 pb-4" :kind="source.kind" @send="(value) => $emit('pick', source, value)" />
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import ValueForm from "@/features/setup/screen/ValueForm.vue"

/**
 * Every way to a model: what was found on the host, then the others. A key or
 * an address is typed under its row. `pick` carries the source and that value.
 * The default slot stands before the other ways.
 */
const props = defineProps({ view: { type: Object, required: true } })
const emit = defineEmits(["pick"])

const ROW = "w-full min-h-14 px-4 py-3 flex items-start gap-3 border-none bg-transparent text-left enabled:hover:bg-warm-100 dark:enabled:hover:bg-warm-800/60 disabled:cursor-default"
const ICONS = {
  server: "i-carbon-bare-metal-server",
  address: "i-carbon-bare-metal-server",
  program: "i-carbon-terminal",
  key: "i-carbon-password",
  env: "i-carbon-password",
  codex: "i-carbon-user-avatar",
  openrouter: "i-carbon-user-avatar",
}

const open = ref("")
const parts = computed(() => ["found", "other"].map((id) => ({ id, title: props.view.texts[id].text, sources: props.view[id] })).filter((part) => part.sources.length))

const typed = ({ kind }) => kind === "key" || kind === "address"
// Its text says what has to be done outside KT first.
const disabled = (source) => source.kind === "grok" || source.usable === false || (source.kind === "server" && !source.models.length)

function pick(source) {
  if (typed(source)) open.value = open.value === source.id ? "" : source.id
  else emit("pick", source, "")
}
</script>
