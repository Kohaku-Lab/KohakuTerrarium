<template>
  <SectionShell :title="title" :hint="hint" :error="error" bare>
    <template #aside>
      <KButton size="sm" icon="i-carbon-renew" :disabled="busy" data-test="audit-reload" @click="look">{{ t("common.refresh") }}</KButton>
    </template>
    <p v-if="loaded && !others" class="kt-text-body text-warm-600 dark:text-warm-300" data-test="audit-none-others">{{ t("audit.noneForOthers") }}</p>
    <div v-if="audit.findings.length" class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
      <article v-for="finding in audit.findings" :key="`${finding.id}@${finding.node}`" class="px-4 py-3 flex tight:flex-wrap items-start gap-3" :data-finding="finding.id">
        <span class="mt-1.5 w-2 h-2 rounded-full shrink-0" :class="DOTS[finding.level] || DOTS.owner" role="img" :aria-label="t(`audit.level.${finding.level}`)" :title="t(`audit.level.${finding.level}`)" />
        <div class="flex-1 min-w-0 tight:basis-[calc(100%-1.25rem)]">
          <h3 class="kt-text-body font-medium text-warm-800 dark:text-warm-100">
            {{ say(finding, "title") }}<span v-if="finding.node" class="ml-2 chip-iolite">{{ finding.node }}</span>
          </h3>
          <p class="kt-text-caption mt-0.5 text-warm-500">{{ say(finding, "meaning") }}</p>
          <ul v-if="finding.items.length" class="mt-2 flex flex-col gap-1">
            <li v-for="item in shownItems(finding)" :key="item.device || `${item.creature}/${item.label}`" class="flex items-center gap-2 min-h-7 kt-text-caption text-warm-700 dark:text-warm-200">
              <span class="min-w-0 flex flex-wrap gap-x-2 [&>*]:[overflow-wrap:anywhere]">
                <span class="font-mono">{{ item.tool ? allowedName(item.tool, t) : item.label }}</span>
                <span v-if="item.detail" class="text-warm-500">{{ detailOf(item) }}</span>
                <span v-if="item.brought" class="text-warm-500">{{ t("audit.brought") }}</span>
              </span>
              <KButton v-if="ITEM_FIXES[finding.fix]" class="ml-auto shrink-0" size="sm" variant="ghost" :disabled="busy" :data-fix="finding.fix" @click="run(ITEM_FIXES[finding.fix], finding, item)">{{ t(`audit.fix.${finding.fix}`) }}</KButton>
            </li>
          </ul>
          <button v-if="finding.items.length > shownItems(finding).length" type="button" class="mt-1 kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="audit-more" @click="opened.add(finding.id)">{{ t("audit.more", { n: finding.items.length - FEW }) }}</button>
        </div>
        <KButton v-if="FIXES[finding.fix]" class="shrink-0 tight:ml-5" size="sm" :disabled="busy" :data-fix="finding.fix" @click="run(FIXES[finding.fix], finding)">{{ t(`audit.fix.${finding.fix}`) }}</KButton>
      </article>
    </div>
    <p v-for="node in audit.silent" :key="node" class="kt-text-caption text-warm-500" data-test="audit-silent">{{ t("audit.silent", { node }) }}</p>
    <p v-for="node in audit.coming" :key="node" class="kt-text-caption text-warm-500" data-test="audit-coming">{{ t("audit.coming", { node }) }}</p>
    <PageHosts />
    <AccountReach v-if="auth.isAdmin" />
  </SectionShell>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue"

import AccountReach from "@/features/accounts/admin/AccountReach.vue"
import KButton from "@/design/ActionButton.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import { onShownAgain } from "@/design/settings/useSectionLoad"
import PageHosts from "@/features/settings/audit/PageHosts.vue"
import { useAuditStore } from "@/state/audit/audit"
import { allowedName } from "@/state/waiting/approval"
import { useAuthStore } from "@/platform/hosts/auth"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { useTabsStore } from "@/state/tabs/tabs"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { openSessionScope } from "@/features/attention/attentionNavigation"
import { auditAPI } from "@/state/audit/auditApi"
import { guideLanguage, guideUrl } from "@/platform/links/guide"
import { openExternal } from "@/platform/links/openLinks"
import { useI18n } from "@/platform/i18n/i18n"
import { joiningAPI } from "@/features/settings/lab/joining/api"
import { remoteAccessAPI } from "@/state/remote/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Everything the host leaves open, what each thing means, and a button that does something about it. */
defineProps({
  title: { type: String, required: true },
  hint: { type: String, default: "" },
})

const FEW = 6
const AGAIN_MS = 2000
const QUIET = "bg-warm-300 dark:bg-warm-600"
const DOTS = { others: "bg-coral", owner: "bg-amber", note: QUIET, chosen: QUIET }
// The section about unencrypted lines, by the name its heading has in each language.
const ENCRYPTION = {
  en: "encryption-between-the-machines",
  "zh-CN": "机器之间的加密",
  "zh-TW": "機器之間的加密",
}

const { t, locale } = useI18n()
const audit = useAuditStore()
const auth = useAuthStore()
const tabs = useTabsStore()
const sessions = useSessionNames()
const busy = ref(false)
const loaded = ref(false)
const error = ref("")
const opened = reactive(new Set())
let again = 0
let left = false

const others = computed(() => audit.findings.some((finding) => ["others", "chosen"].includes(finding.level)))
const shownItems = (finding) => (opened.has(finding.id) ? finding.items : finding.items.slice(0, FEW))

/** The session a tool is allowed in, else the creatures of it; the detail of any other item as it came. */
const detailOf = (item) => (item.tool ? sessions.nameOf(item.session, { given: [item.detail] }) : item.detail)

/** The words for a finding; the host's own English for one this page does not know. */
function say(finding, part) {
  const key = `audit.${finding.id}.${part}`
  const text = t(key, finding.values)
  return text === key ? finding[part] : text
}

function openGuide(page, sections) {
  const anchor = sections ? `#${sections[guideLanguage(locale.value)]}` : ""
  openExternal(guideUrl(page, locale.value) + anchor)
}

async function inviteOnly() {
  await auditAPI.inviteOnly()
  await auth.check()
}

const FIXES = {
  ask: (finding) => auditAPI.ask(finding.node),
  invite_only: inviteOnly,
  library: () => tabs.openTab({ kind: "catalog", id: "catalog", view: "installed" }),
  login: () => openSettingsSection("account", { anchor: "people" }),
  lab_guide: () => openGuide("laboratory", ENCRYPTION),
  remote: () => openSettingsSection("remote"),
  machines: () => openSettingsSection("sites"),
  machines_off: () => joiningAPI.change({ on: false }),
  accounts: () => tabs.openTab({ kind: "admin", id: "admin" }),
}
const ITEM_FIXES = {
  forget: (finding, item) => auditAPI.forget({ node: finding.node, creature: item.creature, tool: item.tool }),
  remove_device: (_finding, item) => remoteAccessAPI.removeDevice(item.device),
  session: (_finding, item) => openSessionScope(item.session),
}
const LEAVES = new Set(["library", "login", "lab_guide", "remote", "machines", "accounts", "session"])

async function look() {
  busy.value = true
  error.value = ""
  try {
    await audit.load()
    audit.markSeen()
    loaded.value = true
    lookAgain()
  } catch (failure) {
    error.value = apiErrorDetail(failure, t("audit.failed"))
  } finally {
    busy.value = false
  }
}

/** Read on until every machine has said what it leaves open. */
function lookAgain() {
  clearTimeout(again)
  if (audit.coming.length && !left) again = setTimeout(() => audit.load().then(lookAgain, lookAgain), AGAIN_MS)
}

async function run(fix, finding, item) {
  if (LEAVES.has(finding.fix)) return fix(finding, item)
  busy.value = true
  let failed = ""
  try {
    await fix(finding, item)
  } catch (failure) {
    failed = apiErrorDetail(failure, t("audit.failed"))
  }
  await look()
  error.value = failed || error.value
}

onMounted(look)
onBeforeUnmount(() => {
  left = true
  clearTimeout(again)
})
onShownAgain(look)
useServerChanged(["audit"], () => busy.value || look())
</script>
