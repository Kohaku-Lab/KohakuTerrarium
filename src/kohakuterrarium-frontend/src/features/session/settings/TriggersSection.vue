<template>
  <SectionShell :title="t('set.triggers.title')" :hint="t('set.triggers.hint')" :error="error" bare>
    <template #aside>
      <div class="flex items-center gap-3">
        <CreaturePicker v-model="target" />
        <button class="i-carbon-renew text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('set.refresh')" @click="reload" />
      </div>
    </template>
    <div v-if="loading" class="kt-text-body text-warm-400">{{ t("loading") }}</div>
    <template v-else>
      <SettingsGroup :title="t('set.checks.title')" data-test="v2-settings-checks">
        <template v-for="tr in checks" :key="tr.trigger_id">
          <CheckForm v-if="open === tr.trigger_id" :session="session.sessionId.value" :creature="target" :check="tr" @close="open = null" @saved="saved" />
          <SettingsRow v-else :title="titleOf(tr)" :hint="tr.prompt" :status="nextOf(tr)" inline>
            <button type="button" class="kt-tap-around h-8 w-8 rounded-lg flex items-center justify-center text-warm-500 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="say('common.edit')" :aria-label="say('common.edit')" data-test="v2-check-edit" @click="open = tr.trigger_id"><span class="i-carbon-edit" /></button>
            <button type="button" class="kt-tap-around h-8 w-8 rounded-lg flex items-center justify-center text-warm-500 hover:bg-coral/10 hover:text-coral" :title="say('common.remove')" :aria-label="say('common.remove')" data-test="v2-check-remove" @click="remove(tr)"><span class="i-carbon-trash-can" /></button>
          </SettingsRow>
        </template>
        <CheckForm v-if="open === NEW" :session="session.sessionId.value" :creature="target" @close="open = null" @saved="saved" />
        <button v-else type="button" class="w-full px-4 py-3 flex items-center gap-2 text-left kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/5" :disabled="!target" data-test="v2-check-add" @click="open = NEW"><span class="i-carbon-add" />{{ t("set.checks.add") }}</button>
      </SettingsGroup>
      <SettingsGroup v-if="others.length" :title="t('set.checks.others')" data-test="v2-settings-triggers">
        <SettingsRow v-for="tr in others" :key="tr.trigger_id" :title="nameOf(tr)" :hint="[kindOf(tr), formatTs(tr.created_at)].filter(Boolean).join(' · ')" inline>
          <span class="inline-flex items-center gap-1.5 kt-text-caption" :class="tr.running ? 'text-aquamarine' : 'text-warm-400'"><span class="w-1.5 h-1.5 rounded-full" :class="tr.running ? 'bg-aquamarine' : 'bg-warm-400'" />{{ tr.running ? t("set.triggers.running") : t("set.triggers.idle") }}</span>
        </SettingsRow>
      </SettingsGroup>
    </template>
  </SectionShell>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { triggerKind, triggerName } from "@/features/chat/store/inbound/triggerName"
import { errorText } from "@/features/session/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import CheckForm from "@/features/session/settings/CheckForm.vue"
import CreaturePicker from "@/features/session/settings/CreaturePicker.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useSectionTarget } from "@/features/session/settings/useSectionTarget"
import { useSectionLoad } from "@/design/settings/useSectionLoad"
import { timeText } from "@/features/triggers/timeText"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"
import { CLOCK, dateText } from "@/platform/time/dateText"
import { triggersKind } from "@/platform/ws/serverChanges/poller"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** What wakes a creature: the times it is told something, which the user sets and changes here, and its other triggers. */
const NEW = "new"
const LATER_MS = 2000
const t = useV2T()
const { t: say } = useI18n()
const session = useSessionV2()
const target = useSectionTarget(session)
const triggers = ref([])
/** Until the list of this creature is there; what is read later comes without a word. */
const loading = ref(true)
const error = ref("")
// The check whose form is open.
const open = ref(null)

const checks = computed(() => triggers.value.filter((tr) => tr.time))
const others = computed(() => triggers.value.filter((tr) => !tr.time))

const nameOf = (tr) => triggerName(say, tr.trigger_id, tr.trigger_type)

/** When it is told so, with the name where somebody gave it one. */
function titleOf(tr) {
  const when = timeText(tr.time, say)
  return kindOf(tr) ? `${nameOf(tr)} · ${when}` : when
}

function nextOf(tr) {
  if (tr.next_at == null) return ""
  const at = new Date(tr.next_at * 1000)
  const today = at.toDateString() === new Date().toDateString()
  const day = today ? {} : { month: "numeric", day: "numeric" }
  return t("set.checks.next", { time: dateText(at, { ...day, ...CLOCK }) })
}

/** What a trigger is, where its name does not say it. */
function kindOf(tr) {
  const kind = triggerKind(say, tr.trigger_type)
  return nameOf(tr).startsWith(kind) ? "" : kind
}

function formatTs(ts) {
  if (!ts) return "—"
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? String(ts) : dateText(d)
}

async function load(isCurrent) {
  const sid = session.sessionId.value
  if (!sid || !target.value) {
    triggers.value = []
    loading.value = false
    return
  }
  error.value = ""
  try {
    const data = await terrariumAPI.listTriggers(sid, target.value)
    if (!isCurrent()) return
    triggers.value = Array.isArray(data) ? data : []
  } catch (err) {
    if (!isCurrent()) return
    error.value = errorText(err)
  } finally {
    if (isCurrent()) loading.value = false
  }
}

watch(target, () => {
  open.value = null
  triggers.value = []
  loading.value = true
})
const reload = useSectionLoad(load, [target, () => session.sessionId.value])
useServerChanged(() => [triggersKind(session.sessionId.value, target.value)], reload)

function saved() {
  open.value = null
  reload()
}

async function remove(tr) {
  try {
    await terrariumAPI.removeCheck(session.sessionId.value, target.value, tr.trigger_id)
    await reload()
  } catch (err) {
    error.value = errorText(err)
  }
}

// Once a time has passed, the row says the one after it.
let timer = null
watch(triggers, (all) => {
  clearTimeout(timer)
  const next = Math.min(...all.map((tr) => tr.next_at || Infinity)) * 1000 - Date.now()
  if (next < 24 * 3600 * 1000) timer = setTimeout(reload, Math.max(next, 0) + LATER_MS)
})
onBeforeUnmount(() => clearTimeout(timer))
</script>
