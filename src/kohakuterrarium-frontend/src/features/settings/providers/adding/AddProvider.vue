<template>
  <section class="max-w-4xl mx-auto w-full px-8 py-6 tight:px-4 tight:py-3 flex flex-col gap-4" data-place="first-model" data-test="connect-part">
    <KButton v-if="!isCompact" variant="ghost" class="self-start -ml-3" data-test="setup-section-back" @click="leave"><span class="i-carbon-arrow-left" aria-hidden="true" />{{ title }}</KButton>
    <h2 class="m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100 tight:hidden">{{ t("setup.connect") }}</h2>
    <template v-if="providers.onHost">
      <p v-if="!setup.view" class="m-0 kt-text-body" :class="setup.failed ? 'text-[var(--kg-ink-coral)]' : 'text-warm-500'">{{ t(setup.failed ? "setup.unreachable" : "common.loading") }}</p>
      <SetupScreen v-else ref="screen" again class="!mx-0 !max-w-none" :hides="hides" :wanted="wanted" :covered="form.shown" @added="connected">
        <template #key>
          <KeyPlace :place="providers.keysPlace" />
          <NamedKeys :providers="providers" @saved="keySaved" />
        </template>
        <template #address><OwnWay :form="form" @saved="ownSaved" /></template>
      </SetupScreen>
    </template>
    <template v-else>
      <MachineWays :providers="providers" @added="connected({ name: t('providers.name.codex') })" />
      <div v-if="providers.lacking.length" class="kt-v2-card px-4 py-1.5"><NamedKeys :providers="providers" always @saved="keySaved" /></div>
    </template>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import MachineWays from "@/features/settings/providers/adding/MachineWays.vue"
import NamedKeys from "@/features/settings/providers/adding/NamedKeys.vue"
import OwnWay from "@/features/settings/providers/adding/OwnWay.vue"
import KeyPlace from "@/features/settings/providers/KeyPlace.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import SetupScreen from "@/features/setup/screen/SetupScreen.vue"
import { useInnerPage } from "@/state/settings/innerPage"
import { backToAsker, backToBefore, leaveConnecting, loadSetup, setup } from "@/state/setup/state"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Every way to a provider one does not have yet: what KT finds on its computer, the subscriptions,
 * a key, an address. Emits `added` with `{text, name}`: what to say of it, and the name of one's
 * own. `title` is that of the page it leads back to, `wanted` the way that stands open, `start` a program to connect at once.
 */
const props = defineProps({
  providers: { type: Object, required: true }, // of `useProviders`
  form: { type: Object, required: true }, // of `useOwnProvider`
  title: { type: String, required: true },
  wanted: { type: String, default: "" },
  start: { type: String, default: "" },
})
const emit = defineEmits(["added"])

const { t } = useI18n()
const { isCompact } = useDensity()
const screen = ref(null)
const trying = computed(() => Boolean(screen.value?.trying))
watch(screen, (there) => there && props.start && there.connect(props.start))
const leave = () => (trying.value ? screen.value.back() : backToBefore() || leaveConnecting())

useInnerPage({ title: () => t("setup.connect"), back: leave, isOpen: isCompact, levels: () => (trying.value ? 2 : 1) })
onBeforeUnmount(() => {
  leaveConnecting()
  props.form.close()
  props.providers.editKey("")
})
props.form.close()
loadSetup()

const BORROWED = { "codex-cli": "codex", "grok-cli": "grok-subscription", opencode: "grok-subscription", grok: "grok-subscription" }

/** Whether a way of setup leads to a provider that is there, or to a program this device cannot run. */
function hides(source) {
  const { providers } = props
  if (source.elsewhere) return true
  // Until something was chosen, a login or a key that lies here is one of the ways.
  if (!setup.view?.connected) return false
  switch (source.kind) {
    case "key":
    case "address":
      return false
    case "server":
      return providers.hasAddress(source.base_url)
    case "program":
      return !source.installs
    default:
      return providers.usable(BORROWED[source.kind] || source.provider)
  }
}

function finish(done) {
  if (backToAsker()) return
  leaveConnecting()
  emit("added", done)
}
/** What an attempt of setup ended with; one of an older server names no provider. */
const connected = ({ name, limit, text }) => finish({ text: limit || !name ? text.text : t("providers.connected", { name }) })
const keySaved = (backend) => finish({ text: t("providers.added", { name: nameOf(backend, t) }) })
const ownSaved = (name) => finish({ text: t("providers.added", { name }), name })
</script>
