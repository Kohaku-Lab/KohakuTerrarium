<template>
  <SettingsGroup v-if="joined.status.value" data-place="machines-joined" :title="t('joined.title')" data-test="join-other">
    <JoinedHost v-for="host in joined.status.value.hosts" :key="host.id" :host="host" :busy="joined.busy.value" @again="joined.again(host.id)" @at-login="(on) => joined.atLogin(host.id, on)" @leave="leave(host)" @move="(to) => joined.move(host.id, to)" />
    <p v-if="untold" class="m-0 px-4 py-3 kt-text-caption text-[var(--kg-ink-coral)]" role="alert" data-test="left-untold">{{ t("joined.left.untold", { host: untold }) }}</p>
    <div v-if="asking" class="px-4 py-3 flex flex-col gap-3" data-test="join-asking">
      <p class="m-0 kt-text-body text-warm-600 dark:text-warm-300">{{ t("joined.compare", { host: asking.host }) }}</p>
      <p class="m-0 text-center font-mono text-4xl tracking-[0.3em] pl-[0.3em] py-2 font-semibold text-[var(--kg-ink-amber)]" data-number>{{ asking.number }}</p>
      <div>
        <KButton size="sm" :disabled="joined.busy.value" data-action="give-up" @click="joined.giveUp()">{{ t("common.cancel") }}</KButton>
      </div>
    </div>
    <template v-else>
      <SettingsRow :title="t('joined.join')" :hint="t('joined.join.hint')">
        <KButton v-if="!open" size="sm" data-control="joined.start" @click="open = true">{{ t("joined.join.start") }}</KButton>
      </SettingsRow>
      <form v-if="open" class="px-4 py-3 flex flex-col items-start gap-3" @submit.prevent="ask">
        <label class="w-full max-w-md kt-text-body text-warm-500 flex flex-col gap-1">
          {{ t("afar.address") }}
          <el-input :model-value="address" size="small" placeholder="brave-river.trycloudflare.com" spellcheck="false" autocomplete="off" data-control="joined.typed" data-field="address" @update:model-value="typed" />
        </label>
        <label class="w-full max-w-md kt-text-body text-warm-500 flex flex-col gap-1">
          {{ t("afar.code") }}
          <el-input v-model="code" size="small" placeholder="7KQM-P2XD" spellcheck="false" autocomplete="off" data-field="code" />
        </label>
        <KButton size="sm" type="submit" variant="primary" :disabled="joined.busy.value || !address.trim() || !code.trim()" data-control="joined.ask" data-action="ask">{{ t("joined.join.do") }}</KButton>
      </form>
    </template>
    <p v-if="problem" class="m-0 px-4 py-3 kt-text-caption text-[var(--kg-ink-coral)]" role="alert" data-test="join-problem">{{ problem }}</p>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { readTyped, useJoined } from "@/features/settings/lab/joined/joined"
import JoinedHost from "@/features/settings/lab/joined/JoinedHost.vue"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** Lets this computer work for a KohakuTerrarium in another network, and shows those it works for. */
const { t } = useI18n()
const joined = useJoined()
const open = ref(false)
const address = ref("")
const code = ref("")
/** The host this computer left last, when that one did not hear it. */
const untold = ref("")

const asking = computed(() => joined.status.value?.asking)
const problem = computed(() => {
  const why = joined.problem.value
  if (!why) return ""
  return why.reason ? t(`joined.reason.${why.reason}`, { detail: why.detail }) : why.detail
})

function typed(text) {
  const read = readTyped(text)
  address.value = read.code ? read.address : text
  if (read.code) code.value = read.code
}
async function ask() {
  if (await joined.join(address.value, code.value)) code.value = ""
}
async function leave(host) {
  untold.value = ""
  if (!(await joined.leave(host.id))) return
  if (!joined.status.value.told) untold.value = host.host
  ElMessage.success(t("joined.left", { host: host.host }))
}
watch(asking, (now, before) => {
  if (!before || now || problem.value) return
  open.value = false
  address.value = ""
})
</script>
