<template>
  <div v-if="error" class="kt-v2-b rounded-lg border border-coral/30 bg-coral/10 px-3 py-2 kt-text-body text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</div>
  <SettingsGroup v-if="value" data-place="computer-browser" :title="ofOne ? '' : t('browser.title')" :description="ofOne ? '' : t('browser.hint')">
    <SettingsRow v-if="!ofOne" :title="t('browser.open')" :hint="t('browser.open.hint')" :status="value.open && !ready && !going ? t('browser.open.missing') : ''" tone="warn" inline>
      <el-switch :model-value="value.open" :disabled="busy" :aria-label="t('browser.open')" :data-control="value.open ? null : 'browser.switch'" data-option="browser" @change="run(() => browserAPI.save(node, $event))" />
    </SettingsRow>
    <SettingsRow :title="t('browser.program')" :status="programText" :tone="programTone" data-test="browser-program">
      <el-select v-if="ready && program.there?.length > 1" :model-value="taken" size="small" class="!w-40" :disabled="busy || logins.signing_in" :aria-label="t('browser.program.use')" data-option="program" @change="run(() => browserAPI.use(node, $event))">
        <el-option v-for="name in program.there" :key="name" :value="name" :label="NAMES[name]" />
      </el-select>
      <KButton v-if="program.fetched && !going" size="sm" variant="ghost" :disabled="busy" data-action="remove" @click="run(() => browserAPI.remove(node))">{{ t("browser.program.remove") }}</KButton>
      <KButton v-for="one in offers" :key="one.key" size="sm" :variant="one.first ? 'primary' : 'secondary'" :disabled="busy" :data-control="one.first ? 'browser.program' : null" :data-action="one.key" @click="fetchIt(one.chromium)">{{ one.label }}</KButton>
    </SettingsRow>
    <SettingsRow v-if="ready || logins.used" :title="t('browser.logins')" :hint="t('browser.logins.hint')" :status="loginsText" :tone="logins.elsewhere?.length ? 'warn' : signedIn ? 'ok' : 'muted'" data-test="browser-logins">
      <el-popconfirm v-if="logins.used" :title="t('browser.logins.empty.confirm')" width="280" @confirm="run(() => browserAPI.empty(node))">
        <template #reference>
          <KButton size="sm" variant="ghost" :disabled="busy" data-action="empty">{{ t("browser.logins.empty") }}</KButton>
        </template>
      </el-popconfirm>
      <KButton v-if="logins.signing_in" size="sm" variant="primary" :disabled="busy" data-action="signed-in" @click="run(() => browserAPI.signedIn(node))">{{ t("browser.logins.done") }}</KButton>
      <KButton v-else-if="ready && logins.window" size="sm" :disabled="busy" data-action="sign-in" data-control="browser.sign-in" @click="run(() => browserAPI.signIn(node))">{{ t("browser.logins.signIn") }}</KButton>
      <KButton v-if="ready && !logins.signing_in && !here" size="sm" data-action="sign-in-here" :data-control="logins.window ? null : 'browser.sign-in'" @click="here = true">{{ t("browser.logins.here") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
  <SignInHere v-if="here && ready && !logins.signing_in" :key="node" :node="node" @done="here = false" />
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { browserAPI } from "@/features/settings/computer/browserApi"
import SignInHere from "@/features/settings/computer/SignInHere.vue"
import { stageText } from "@/features/settings/computer/stageText"
import { usePolled } from "@/features/settings/computer/usePolled"
import { useI18n } from "@/platform/i18n/i18n"
import { sentences } from "@/platform/i18n/sentences"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The browser of the creatures of one node: its switch, the program, and the logins that are kept. */
// `ofOne`: shown for one creature that has it by itself, so without the switch for all.
const props = defineProps({ node: { type: String, required: true }, ofOne: { type: Boolean, default: false } })

const NAMES = { chromium: "Chromium", chrome: "Google Chrome", msedge: "Microsoft Edge" }

const { t } = useI18n()
const { value, error, busy, take, run } = usePolled(
  () => browserAPI.read(props.node),
  (now) => now.program.status === "setting_up" || now.logins.signing_in || now.logins.signing_in_here,
)
/** The user signs in on this page. */
const here = ref(false)
watch(here, (open) => open || take())
const program = computed(() => value.value.program)
const logins = computed(() => value.value.logins)
const ready = computed(() => program.value.status === "ready")
const going = computed(() => program.value.status === "setting_up")
/** The browser that is started: the chosen one, which another may stand in for. */
const taken = computed(() => logins.value.program || program.value.uses)
const programName = computed(() => NAMES[taken.value] || "")

const programText = computed(() => {
  const { status, uses, small_mb: size, fault, lacks, newer, other_python: otherPython } = program.value
  if (going.value) return stageText(program.value.stage, t) || t("browser.program.starting")
  if (fault) return t("browser.program.failed", { detail: fault })
  if (lacks) return t("browser.program.lacks", { command: lacks })
  if (status === "not_here") return t("browser.program.notHere")
  if (!uses) return t("browser.program.none")
  if (!ready.value) return t(otherPython ? "browser.program.otherPython" : "browser.program.driver", { name: programName.value, size })
  const now = t(taken.value === "chromium" ? "browser.program.here" : "browser.program.system", { name: programName.value })
  return sentences(now, clashes.value && t("browser.program.oneApp", { name: programName.value }), newer && t("browser.program.newer"))
})
/** The browser that creatures use keeps the user's own of that name from opening. */
const clashes = computed(() => program.value.one_app && taken.value !== "chromium")
const programTone = computed(() => {
  if (going.value) return "muted"
  if (program.value.fault || program.value.lacks) return "error"
  return ready.value && !clashes.value ? "ok" : "warn"
})

/** What can be fetched now, the usual one first. */
const offers = computed(() => {
  const { status, uses, chromium, newer, one_app: oneApp, small_mb: small, chromium_mb: large, fault } = program.value
  if (going.value || status === "not_here") return []
  const found = []
  if (fault) return [{ key: "go-on", chromium: !chromium && !(uses && small), first: true, label: t("browser.program.goOn") }]
  if (uses && small) found.push({ key: "set-up", chromium: false, label: t("browser.program.setUp", { size: small }) })
  if (!chromium) found[oneApp ? "unshift" : "push"]({ key: "chromium", chromium: true, label: t("browser.program.download", { size: large }) })
  if (newer) found.push({ key: "newer", chromium: program.value.fetched, label: t("browser.program.update") })
  return found.map((one, index) => ({ ...one, first: index === 0 && !ready.value }))
})

/** The websites that were signed in to on this page. */
const signedIn = computed(() => {
  const sites = (logins.value.signed_in_to || []).join(", ")
  return sites && t("browser.logins.signedIn", { sites })
})

const loginsText = computed(() => {
  if (logins.value.signing_in) return t("browser.logins.open")
  const others = (logins.value.elsewhere || []).map((name) => NAMES[name] || name).join(", ")
  if (others) return sentences(signedIn.value, t("browser.logins.elsewhere", { others, name: programName.value }))
  return signedIn.value || (logins.value.window ? "" : t("browser.logins.noScreen"))
})

/** Getting a browser means that creatures shall use it; another one beside it does not. */
async function fetchIt(chromium) {
  if (!props.ofOne && !ready.value && !value.value.open) await run(() => browserAPI.save(props.node, true))
  if (!error.value) await run(() => browserAPI.setUp(props.node, chromium))
}

watch(
  () => props.node,
  () => {
    here.value = false
    value.value = null
    take()
  },
)
onMounted(() => take())
useServerChanged(["settings"], () => busy.value || take())
defineExpose({ look: () => take() })
</script>
