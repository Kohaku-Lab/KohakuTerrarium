<template>
  <div class="flex flex-col gap-4" data-test="setup-sources">
    <template v-for="part in parts" :key="part.id">
      <slot v-if="part === afterFound" name="first" />
      <slot v-if="part.id === 'other'" />
      <section class="flex flex-col gap-2">
        <h3 class="kt-text-micro m-0 text-warm-500">{{ part.title }}</h3>
        <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
          <div v-for="source in part.sources" :key="source.id" :data-control="source.usable ? `setup.use:${source.id}` : undefined" :data-test="`setup-source-${source.id}`">
            <button type="button" :class="ROW" :disabled="disabled(source)" :aria-expanded="opens(source) ? open === source.id : undefined" :data-control="`setup.way:${source.id}`" :data-control-as="source.kind === 'codex' ? 'subscription.sign-in:codex' : null" @click="pick(source)">
              <span :class="[ICONS[source.kind] || 'i-carbon-password', disabled(source) ? 'text-warm-400' : 'text-iolite']" class="mt-0.5 shrink-0 kt-text-title" aria-hidden="true" />
              <span class="flex-1 min-w-0">
                <span class="block kt-text-body font-medium" :class="disabled(source) ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'">{{ source.title.text }}</span>
                <span class="block kt-text-caption leading-5 text-warm-500 break-words"
                  ><component :is="i % 2 ? 'code' : 'span'" v-for="(piece, i) in source.detail.text.split('`')" :key="i">{{ piece }}</component></span
                >
                <span v-if="source.usable" class="block mt-1 kt-text-body leading-5 text-iolite">{{ source.button }}</span>
                <span v-if="source.usable" class="block kt-text-caption leading-5 text-warm-500">{{ source.terms }}</span>
                <span v-else-if="source.note" class="block kt-text-caption leading-5 text-warm-500">{{ source.note }}</span>
              </span>
              <span v-if="!disabled(source)" :class="opens(source) ? (open === source.id ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down') : 'i-carbon-chevron-right'" class="mt-1 shrink-0 text-warm-400" aria-hidden="true" />
            </button>
            <div v-if="opens(source) && open === source.id" class="px-4 pt-3 pb-4 flex flex-col gap-3">
              <template v-if="source.elsewhere">
                <p :class="HINT" class="whitespace-pre-line">{{ source.how }}</p>
                <button type="button" :class="PRIMARY" class="self-start" data-control="setup.elsewhere" data-test="setup-elsewhere" @click="addServer">{{ source.button }}</button>
              </template>
              <template v-else-if="source.kind === 'address'">
                <AddressForm v-if="!covered" :apis="source.apis" @send="$emit('pick', source, $event)" />
                <slot name="address" />
              </template>
              <ProgramSteps v-else-if="outside(source)" :source="source" :searching="searching" @search="$emit('search')" />
              <template v-else>
                <ValueForm kind="key" @send="(value) => $emit('pick', source, { value })" />
                <KeyPages v-if="source.pages" :pages="source.pages" />
                <slot name="key" />
              </template>
            </div>
          </div>
          <slot v-if="part.id === 'subscriptions'" name="subscriptions" />
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { HINT, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import AddressForm from "@/features/setup/screen/sources/AddressForm.vue"
import KeyPages from "@/features/setup/screen/sources/KeyPages.vue"
import ProgramSteps from "@/features/setup/screen/sources/ProgramSteps.vue"
import ValueForm from "@/features/setup/screen/ValueForm.vue"

/**
 * Every way to a model: what was found on the host, the subscriptions, then the others. What is
 * typed, or done outside KT first, opens under its row. `pick` carries the source
 * and what was typed, `{value, api, key}`; `search` looks at the host again. A program whose
 * steps are done by then is picked by itself.
 * The slot `subscriptions` is the last row under these; `key` and `address` are the last lines
 * of these two ways, and `covered` leaves the form of an address out for what stands in its slot.
 * `wanted` names a way that stands open. The slot `first` stands under what was found, the default one before the other ways.
 */
const props = defineProps({
  view: { type: Object, required: true },
  searching: { type: Boolean, default: false },
  wanted: { type: String, default: "" },
  covered: { type: Boolean, default: false },
})
const emit = defineEmits(["pick", "search"])

const ROW = "w-full min-h-14 px-4 py-3 flex items-start gap-3 border-none bg-transparent text-left enabled:hover:bg-warm-200/60 dark:enabled:hover:bg-warm-800/60 disabled:cursor-default"
const ICONS = {
  server: "i-carbon-bare-metal-server",
  address: "i-carbon-bare-metal-server",
  program: "i-carbon-terminal",
  key: "i-carbon-password",
  env: "i-carbon-password",
  grok: "i-carbon-terminal",
  codex: "i-carbon-user-avatar",
  openrouter: "i-carbon-user-avatar",
}

const open = ref("")
watch(
  () => props.wanted,
  (wanted) => wanted && (open.value = wanted),
  { immediate: true },
)
// Those stand with their state among what is not finished.
const asked = computed(() => new Set((props.view.installs || []).map((row) => row.id)))
// A server from before the subscriptions had a heading names no `part`.
const partOf = (source, list) => (list === "found" ? list : source.part || "other")
const parts = computed(() => {
  const all = ["found", "other"].flatMap((list) => props.view[list].filter((source) => source.kind !== "program" || !asked.value.has(source.provider)).map((source) => ({ source, id: partOf(source, list) })))
  return ["found", "subscriptions", "other"].map((id) => ({ id, title: props.view.texts[id]?.text, sources: all.filter((one) => one.id === id).map((one) => one.source) })).filter((part) => part.sources.length)
})
const afterFound = computed(() => parts.value.find((part) => part.id !== "found"))

/** Whether something has to be done outside KT first, which its steps say. */
const outside = ({ kind, usable, command }) => Boolean(command && (kind === "grok" || usable === false))
const opens = (source) => source.elsewhere || source.kind === "key" || source.kind === "address" || outside(source)
const disabled = (source) => !opens(source) && (source.kind === "grok" || source.usable === false || (source.kind === "server" && !source.models.length))
const addServer = () => window.dispatchEvent(new CustomEvent("kt-open-host-picker", { detail: { page: "add" } }))

function pick(source) {
  if (opens(source)) open.value = open.value === source.id ? "" : source.id
  else emit("pick", source, {})
}

const opened = computed(() => ["found", "other"].flatMap((list) => props.view[list]).find((source) => source.id === open.value))
watch(opened, (now, before) => {
  if (now && now.id === before?.id && before.usable === false && now.usable) emit("pick", now, {})
})
</script>
