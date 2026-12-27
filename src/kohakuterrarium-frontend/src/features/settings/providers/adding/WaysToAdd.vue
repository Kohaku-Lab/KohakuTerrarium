<template>
  <section class="flex flex-col gap-3" data-place="first-model" data-test="ways-to-add">
    <h2 v-if="!trying" class="m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100" data-place="add-provider">{{ t("providers.can") }}</h2>
    <template v-if="providers.onHost">
      <p v-if="!setup.view" class="m-0 kt-text-body" :class="setup.failed ? 'text-[var(--kg-ink-coral)]' : 'text-warm-500'">{{ t(setup.failed ? "setup.unreachable" : "common.loading") }}</p>
      <SetupScreen v-else ref="screen" again class="!mx-0 !max-w-none" :hides="hides" :wanted="wanted" :covered="form.shown && !form.editing" @added="connected">
        <template #key><KeyPlace :place="providers.keysPlace" /></template>
        <template #address><OwnWay :form="form" @saved="ownSaved" /></template>
      </SetupScreen>
    </template>
    <template v-else>
      <MachineWays :providers="providers" @added="connected({ name: t('providers.name.codex') })" />
      <CompanyGrid v-model:open="open" :companies="companies" places data-place="keys" @send="saveKey"><KeyPlace :place="providers.keysPlace" /></CompanyGrid>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KeyPlace from "@/features/settings/providers/KeyPlace.vue"
import MachineWays from "@/features/settings/providers/adding/MachineWays.vue"
import OwnWay from "@/features/settings/providers/adding/OwnWay.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import SetupScreen from "@/features/setup/screen/SetupScreen.vue"
import CompanyGrid from "@/features/setup/screen/sources/CompanyGrid.vue"
import { backToAsker, setup } from "@/state/setup/state"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What can be connected and is not yet, always open: what KT finds on its computer, the
 * subscriptions, every company by its name, an own address. While one is tried only that is shown.
 * Emits `added` with `{text, name}`: what to say of it, and the name of one's own.
 */
const props = defineProps({
  providers: { type: Object, required: true }, // of `useProviders`
  form: { type: Object, required: true }, // of `useOwnProvider`
  wanted: { type: String, default: "" }, // the way that stands open, as in `SourceList`
})
const emit = defineEmits(["added"])

const { t } = useI18n()
const screen = ref(null)
const trying = computed(() => Boolean(screen.value?.trying))
defineExpose({
  trying,
  back: () => screen.value.back(),
  /** Have a model of the program `id` answer, which is installed and signed in. */
  connect: (id) => screen.value.connect(id),
})

const BORROWED = { "codex-cli": "codex", "grok-cli": "grok-subscription", opencode: "grok-subscription", grok: "grok-subscription" }

/** Whether a way of setup leads to a provider that is there, or to a program this device cannot run. */
function hides(source) {
  const { providers } = props
  switch (source.kind) {
    case "key":
    case "address":
      return false
    case "company":
      return providers.usable(source.provider)
    case "server":
      return providers.hasAddress(source.base_url)
    case "program":
      return source.elsewhere || !source.installs
    default:
      // Until something was chosen, a login or a key that lies here is one of the ways.
      return Boolean(setup.view.connected) && providers.usable(BORROWED[source.kind] || source.provider)
  }
}

// ───────── Another machine: its keys, without its own setup ─────────

const open = ref("")
const companies = computed(() => props.providers.lacking.map((backend) => ({ id: backend.name, name: nameOf(backend, t) })))
watch(
  () => props.wanted,
  (wanted) => wanted.startsWith("key:") && (open.value = wanted.slice("key:".length)),
  { immediate: true },
)
async function saveKey(company, key) {
  if (!(await props.providers.saveKey(company.id, key))) return
  open.value = ""
  finish({ text: t("providers.added", { name: company.name }) })
}

function finish(done) {
  if (!backToAsker()) emit("added", done)
}
/** What an attempt of setup ended with; one of an older server names no provider. */
const connected = ({ name, limit, text, connected: said }) => finish({ text: limit || !name ? text.text : said?.text || t("providers.connected", { name }) })
const ownSaved = (name) => finish({ text: t("providers.added", { name }), name })
</script>
