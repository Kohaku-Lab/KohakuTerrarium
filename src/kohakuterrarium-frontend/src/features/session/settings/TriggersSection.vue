<template>
  <SectionShell :title="t('set.triggers.title')" :hint="t('set.triggers.hint')" :error="error" bare>
    <template #aside>
      <div class="flex items-center gap-3">
        <CreaturePicker v-model="target" />
        <button class="i-carbon-renew text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('set.refresh')" @click="reload" />
      </div>
    </template>
    <div v-if="loading" class="kt-text-body text-warm-400">{{ t("loading") }}</div>
    <div v-else-if="!triggers.length" class="rounded-lg border !border-dashed kt-v2-edge px-4 py-8 text-center kt-text-body text-warm-400">{{ t("set.triggers.empty") }}</div>
    <SettingsGroup v-else data-test="v2-settings-triggers">
      <SettingsRow v-for="tr in triggers" :key="tr.trigger_id" :title="nameOf(tr)" :hint="[kindOf(tr), formatTs(tr.created_at)].filter(Boolean).join(' · ')" inline>
        <span class="inline-flex items-center gap-1.5 kt-text-caption" :class="tr.running ? 'text-aquamarine' : 'text-warm-400'"><span class="w-1.5 h-1.5 rounded-full" :class="tr.running ? 'bg-aquamarine' : 'bg-warm-400'" />{{ tr.running ? t("set.triggers.running") : t("set.triggers.idle") }}</span>
      </SettingsRow>
    </SettingsGroup>
  </SectionShell>
</template>

<script setup>
import { ref } from "vue"

import { triggerKind, triggerName } from "@/features/chat/store/inbound/triggerName"
import { errorText } from "@/features/session/model/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import CreaturePicker from "@/features/session/settings/CreaturePicker.vue"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useSectionTarget } from "@/features/session/settings/useSectionTarget"
import { useSectionLoad } from "@/design/settings/useSectionLoad"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { dateText } from "@/platform/time/dateText"

/** A creature's active triggers, one row each. */
const t = useV2T()
const { t: say } = useI18n()
const session = useSessionV2()
const target = useSectionTarget(session)
const triggers = ref([])
const loading = ref(false)
const error = ref("")

const nameOf = (tr) => triggerName(say, tr.trigger_id, tr.trigger_type)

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
    return
  }
  loading.value = true
  error.value = ""
  try {
    const data = await terrariumAPI.listTriggers(sid, target.value)
    if (!isCurrent()) return
    triggers.value = Array.isArray(data) ? data : []
  } catch (err) {
    if (!isCurrent()) return
    error.value = errorText(err)
    triggers.value = []
  } finally {
    if (isCurrent()) loading.value = false
  }
}

const reload = useSectionLoad(load, [target, () => session.sessionId.value])
</script>
