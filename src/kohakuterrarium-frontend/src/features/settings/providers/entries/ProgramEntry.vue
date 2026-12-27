<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="state" :items="items">
    <template v-if="action" #action>
      <KButton size="sm" :aria-expanded="action.opens ? open : undefined" data-test="provider-next" @click="action.run">{{ action.label }}</KButton>
    </template>
    <KeptProgram v-if="program?.kept && (keeping || open)" :source="program" @search="$emit('search')" />
    <ProgramSteps v-else-if="open" :source="program" :searching="searching" @search="search" />
  </ProviderEntry>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import KeptProgram from "@/features/setup/screen/sources/KeptProgram.vue"
import ProgramSteps from "@/features/setup/screen/sources/ProgramSteps.vue"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Claude Code or Antigravity as a provider: a program with a login of its own, `program` as the
 * list of programs has it, null until that is read. What it still needs is done in its row. Emits
 * `search` to look at it again, which `load` does, and `go-on` when its package is missing.
 */
const props = defineProps({
  backend: { type: Object, required: true },
  program: { type: Object, default: null },
  load: { type: Function, required: true },
})
const emit = defineEmits(["search", "go-on"])

const { t } = useI18n()
const open = ref(false)
const searching = ref(false)

/** KT is installing the program, or it waits for its login, which its own terminal here asks for. */
const keeping = computed(() => Boolean(props.program?.kept?.stage || (props.program?.kept && !props.program.usable)))
const state = computed(() => {
  const { program } = props
  if (!program) return { kind: "busy", text: t("providers.state.looking") }
  if (program.kept?.stage) return { kind: "busy", text: t("providers.state.installing") }
  if (program.here === false) return { kind: "waits", text: t("providers.state.absent") }
  if (!program.usable) return { kind: "waits", text: t("providers.state.signIn") }
  return program.installs ? { kind: "waits", text: t("providers.state.unfinished") } : { kind: "ready", text: t("providers.state.ready") }
})
const action = computed(() => {
  const { program } = props
  if (!program || keeping.value || state.value.kind !== "waits") return null
  if (program.usable) return { label: t("providers.do.goOn"), run: () => emit("go-on") }
  return { label: t(program.here === false ? "providers.do.how" : "settings.oauth.login"), opens: true, run: () => (open.value = !open.value) }
})
const openLibrary = () => useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
const items = computed(() => {
  const { program } = props
  const steps = program && !action.value && !keeping.value
  return [steps && { id: "steps", label: t(program.kept ? "providers.do.program" : "settings.oauth.relogin"), run: () => (open.value = !open.value) }, program && !program.installs && { id: "package", label: t("providers.do.library"), run: openLibrary }]
})

async function search() {
  searching.value = true
  await props.load()
  searching.value = false
}
// It is signed in: the steps have nothing to say any more.
watch(
  () => props.program?.usable,
  (usable, before) => usable && before === false && (open.value = false),
)
</script>
