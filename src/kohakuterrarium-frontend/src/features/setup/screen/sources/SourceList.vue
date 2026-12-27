<template>
  <div class="flex flex-col gap-4" data-test="setup-sources">
    <section v-if="found.length" class="flex flex-col gap-2">
      <h3 class="kt-text-micro m-0 text-warm-500">{{ view.texts.found.text }}</h3>
      <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
        <div v-for="source in found" :key="source.id" :data-control="source.usable ? `setup.use:${source.id}` : undefined" :data-test="`setup-source-${source.id}`">
          <button type="button" :class="ROW" class="items-start" :disabled="disabled(source)" :data-control="`setup.way:${source.id}`" @click="$emit('pick', source, {})">
            <span :class="[iconOf(source), disabled(source) ? 'text-warm-400' : 'text-iolite']" class="mt-0.5 shrink-0 kt-text-title" aria-hidden="true" />
            <span class="flex-1 min-w-0">
              <span class="block kt-text-body font-medium" :class="disabled(source) ? 'text-warm-500' : NAME">{{ source.title.text }}</span>
              <span class="block kt-text-caption leading-5 text-warm-500 break-words"><InlineCode :text="source.detail.text" /></span>
              <span v-if="source.usable" class="block mt-1 kt-text-body leading-5 text-iolite">{{ source.button }}</span>
              <span v-if="source.usable" class="block kt-text-caption leading-5 text-warm-500">{{ source.terms }}</span>
            </span>
            <span v-if="!disabled(source)" class="i-carbon-chevron-right mt-1 shrink-0 text-warm-400" aria-hidden="true" />
          </button>
        </div>
      </div>
    </section>
    <slot name="first" />

    <section v-if="accounts.length || plans.length" class="flex flex-col gap-2" :data-place="places ? 'subscriptions' : null">
      <h3 class="kt-text-micro m-0 text-warm-500">{{ view.texts.subscriptions?.text }}</h3>
      <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
        <div v-for="source in accounts" :key="source.id" :data-place="places ? `provider:${source.provider}` : null" :data-test="`setup-source-${source.id}`">
          <button type="button" :class="ROW" class="items-center" :disabled="disabled(source)" :aria-expanded="opens(source) ? open === source.id : undefined" :data-control="`setup.way:${source.id}`" :data-control-as="source.kind === 'codex' ? 'subscription.sign-in:codex' : null" @click="pick(source)">
            <span class="flex-1 min-w-0 kt-text-body font-medium" :class="NAME">{{ source.provider_name || source.title.text }}</span>
            <span class="shrink-0 max-w-[55%] text-right kt-text-caption text-warm-500">{{ stateOf(source) }}</span>
            <span :class="opens(source) ? (open === source.id ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down') : 'i-carbon-chevron-right'" class="shrink-0 text-warm-400" aria-hidden="true" />
          </button>
          <div v-if="opens(source) && open === source.id" class="px-4 pt-1 pb-4 flex flex-col gap-3">
            <p :class="HINT"><InlineCode :text="source.detail.text" /> {{ source.elsewhere ? "" : source.note }}</p>
            <template v-if="source.elsewhere">
              <p :class="HINT" class="whitespace-pre-line">{{ source.how }}</p>
              <button type="button" :class="PRIMARY" class="self-start" data-control="setup.elsewhere" data-test="setup-elsewhere" @click="addServer">{{ source.button }}</button>
            </template>
            <ProgramSteps v-else :source="source" :searching="searching" @search="$emit('search')" />
          </div>
        </div>
        <div v-for="plan in plans" :key="plan.id" :data-place="places ? `provider:${plan.id}` : null" :data-test="`company-${plan.id}`">
          <button type="button" :class="ROW" class="items-center" :aria-expanded="open === keyOf(plan.id)" :data-control="`setup.way:key:${plan.id}`" :data-control-as="`key.edit:${plan.id}`" @click="toggle(keyOf(plan.id))">
            <span class="flex-1 min-w-0 kt-text-body font-medium" :class="NAME">{{ plan.name }}</span>
            <span class="shrink-0 kt-text-caption text-warm-500">{{ t("companies.state.key") }}</span>
            <span :class="open === keyOf(plan.id) ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="shrink-0 text-warm-400" aria-hidden="true" />
          </button>
          <CompanyKey v-if="open === keyOf(plan.id)" class="px-4 pt-1 pb-4" :company="plan" @send="(key) => sendKey(plan, key)"><slot name="key" /></CompanyKey>
        </div>
        <slot name="subscriptions" />
      </div>
    </section>
    <slot />

    <section v-if="keys" class="flex flex-col gap-2" :data-place="places ? 'keys' : null" data-test="setup-source-key">
      <h3 class="kt-text-micro m-0 text-warm-500">{{ t("companies.title") }}</h3>
      <PasteKey :named="!open.startsWith(KEY)" @send="(value) => $emit('pick', keys, { value })" />
      <CompanyGrid :companies="companies" :open="open.startsWith(KEY) ? open.slice(KEY.length) : ''" :sign-ins="signIns" :places="places" @update:open="(id) => (open = id ? keyOf(id) : '')" @send="sendKey" @sign-in="(source) => $emit('pick', source, {})"><slot name="key" /></CompanyGrid>
    </section>

    <section v-if="address" class="kt-v2-card overflow-hidden" :data-place="places ? 'own-providers' : null" :data-test="`setup-source-${address.id}`">
      <button type="button" :class="ROW" class="items-start" :aria-expanded="open === address.id" :data-control="`setup.way:${address.id}`" @click="toggle(address.id)">
        <span class="i-carbon-bare-metal-server mt-0.5 shrink-0 kt-text-title text-iolite" aria-hidden="true" />
        <span class="flex-1 min-w-0">
          <span class="block kt-text-body font-medium" :class="NAME">{{ address.title.text }}</span>
          <span class="block kt-text-caption leading-5 text-warm-500 break-words">{{ address.detail.text }}</span>
        </span>
        <span :class="open === address.id ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="mt-1 shrink-0 text-warm-400" aria-hidden="true" />
      </button>
      <div v-if="open === address.id" class="px-4 pt-3 pb-4 flex flex-col gap-3">
        <AddressForm v-if="!covered" :apis="address.apis" @send="$emit('pick', address, $event)" />
        <slot name="address" />
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { HINT, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import AddressForm from "@/features/setup/screen/sources/AddressForm.vue"
import CompanyGrid from "@/features/setup/screen/sources/CompanyGrid.vue"
import CompanyKey from "@/features/setup/screen/sources/CompanyKey.vue"
import InlineCode from "@/features/setup/screen/sources/InlineCode.vue"
import PasteKey from "@/features/setup/screen/sources/PasteKey.vue"
import ProgramSteps from "@/features/setup/screen/sources/ProgramSteps.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Every way to a model, by the names people know: what was found on the host, the subscriptions,
 * the companies with a key, then an own address. What is typed, or done outside KT first, opens
 * under its name. `pick` carries the source and what was typed, `{value, api, key, provider}`;
 * `search` looks at the host again. A program whose steps are done by then is picked by itself.
 *
 * `wanted` names a way that stands open: the id of a source, or `key:ID` of a company. `covered`
 * leaves the form of an address out for what stands in the slot `address`; the slot `key` stands
 * under the field for a key, `subscriptions` is the last row of these, `first` follows what was
 * found, and the default one stands before the companies. With `places` a link finds the parts.
 */
const props = defineProps({
  view: { type: Object, required: true },
  searching: { type: Boolean, default: false },
  wanted: { type: String, default: "" },
  covered: { type: Boolean, default: false },
  places: { type: Boolean, default: false },
})
const emit = defineEmits(["pick", "search"])

const KEY = "key:"
const NAME = "text-warm-800 dark:text-warm-100"
const ROW = "w-full min-h-11 px-4 py-2.5 flex gap-3 border-none bg-transparent text-left enabled:hover:bg-warm-200/60 dark:enabled:hover:bg-warm-800/60 disabled:cursor-default"
const ICONS = { server: "i-carbon-bare-metal-server", program: "i-carbon-terminal", grok: "i-carbon-terminal" }
const iconOf = (source) => ICONS[source.kind] || "i-carbon-password"

const { t } = useI18n()
const open = ref("")
const keyOf = (id) => KEY + id
const toggle = (id) => (open.value = open.value === id ? "" : id)
watch(
  () => props.wanted,
  (wanted) => wanted && (open.value = wanted),
  { immediate: true },
)

// Those stand with their state among what is not finished.
const asked = computed(() => new Set((props.view.installs || []).map((row) => row.id)))
const shown = (list) => props.view[list].filter((source) => source.kind !== "program" || !asked.value.has(source.provider))
const found = computed(() => shown("found"))
const other = computed(() => shown("other"))
const one = (kind) => other.value.find((source) => source.kind === kind)
const keys = computed(() => one("key"))
const address = computed(() => one("address"))
const accounts = computed(() => other.value.filter((source) => !["key", "address", "openrouter"].includes(source.kind)))
const plans = computed(() => (keys.value?.pages || []).filter((company) => company.plan))
const companies = computed(() => (keys.value?.pages || []).filter((company) => !company.plan))
const signIns = computed(() => (one("openrouter") ? { openrouter: one("openrouter") } : {}))

// The last part of the key of a sentence says the state it is about.
const STATES = { signed_in: "signedIn", signed_out: "signedOut", absent: "absent", elsewhere: "elsewhere" }
function stateOf({ kind, detail, elsewhere }) {
  if (elsewhere) return t("companies.state.elsewhere")
  const state = STATES[detail.key?.split(".").at(-1)]
  if (state) return t(`companies.state.${state}`)
  return { codex: t("companies.state.browser"), grok: t("companies.state.grok") }[kind] || ""
}

/** Whether something has to be done outside KT first, which its steps say. */
const outside = ({ kind, usable, command }) => Boolean(command && (kind === "grok" || usable === false))
const opens = (source) => source.elsewhere || outside(source)
const disabled = (source) => !opens(source) && (source.kind === "grok" || source.usable === false || (source.kind === "server" && !source.models.length))
const addServer = () => window.dispatchEvent(new CustomEvent("kt-open-host-picker", { detail: { page: "add" } }))

function pick(source) {
  if (opens(source)) toggle(source.id)
  else emit("pick", source, {})
}
const sendKey = (company, value) => emit("pick", keys.value, { value, provider: company.id })

const opened = computed(() => ["found", "other"].flatMap((list) => props.view[list]).find((source) => source.id === open.value))
watch(opened, (now, before) => {
  if (now && now.id === before?.id && before.usable === false && now.usable) emit("pick", now, {})
})
</script>
