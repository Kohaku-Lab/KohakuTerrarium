<template>
  <div :data-agent="agent.id">
    <SettingsRow :title="agent.name" :hint="used" :status="lastCall" inline>
      <KButton size="sm" variant="ghost" :aria-expanded="opened" :data-control="`agents.more:${agent.name}`" data-action="agent-more" @click="opened = !opened">{{ t(opened ? "remote.agents.less" : "remote.agents.more") }}</KButton>
      <KButton size="sm" :disabled="remote.busy" :aria-label="t('remote.device.removeNamed', { name: agent.name })" :data-control="`agents.remove:${agent.name}`" data-action="remove-agent" @click="remote.removeAgent(agent.id)">{{ t("common.remove") }}</KButton>
    </SettingsRow>
    <div v-if="opened" class="pb-3" data-test="agent-more">
      <ul v-if="agent.calls.length" class="m-0 mx-4 mb-2 p-0 max-h-56 overflow-y-auto list-none kt-text-caption">
        <li v-for="(call, i) in agent.calls" :key="i" class="py-0.5 flex gap-3">
          <time class="shrink-0 tabular-nums text-warm-500">{{ clock(call.at) }}</time>
          <span class="shrink-0 text-warm-700 dark:text-warm-200">{{ call.tool }}</span>
          <span class="min-w-0 truncate font-mono text-warm-500" :title="call.about">{{ call.about }}</span>
        </li>
      </ul>
      <p v-else class="mx-4 mb-2 kt-text-caption text-warm-500">{{ t("remote.agents.nothing") }}</p>
      <div v-if="agent.has_key" class="mx-4 mb-2 flex flex-col items-start gap-1">
        <CommandLine v-if="address" class="self-stretch" :command="address" />
        <KButton v-else size="sm" data-action="show-address" @click="showAddress">{{ t("remote.agents.key.show") }}</KButton>
        <p class="kt-text-caption text-warm-500">{{ t("remote.agents.key.keep") }}</p>
      </div>
      <SettingsRow :title="t('remote.agents.screen')" :hint="t(remote.status.agents.has_screen ? 'remote.agents.screen.hint' : 'remote.agents.screen.none')" inline>
        <el-switch :model-value="agent.screen" :disabled="remote.busy" :aria-label="t('remote.agents.screen')" :data-control="`agents.screen:${agent.name}`" data-switch="screen" @change="remote.changeAgent(agent.id, { screen: $event })" />
      </SettingsRow>
      <SettingsRow :title="t('remote.agents.manage')" :hint="t('remote.agents.manage.hint')" inline>
        <el-switch :model-value="agent.manages" :disabled="remote.busy" :aria-label="t('remote.agents.manage')" :data-control="`agents.manage:${agent.name}`" data-switch="manage" @change="remote.changeAgent(agent.id, { manage: $event })" />
      </SettingsRow>
      <p class="mx-4 kt-text-caption text-warm-500">{{ t("remote.agents.refresh") }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { remoteAgentsAPI } from "@/features/settings/remote/api"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/** An allowed agent: when it was here, what it did, what else it may use, and the way to shut it out. */
const props = defineProps({ agent: { type: Object, required: true } })

const { t } = useI18n()
const locale = useLocaleStore()
const remote = useRemoteAccessStore()
const opened = ref(false)
const address = ref("")

const used = computed(() => (props.agent.used_at === props.agent.added_at ? t("remote.agents.unused") : t("remote.device.used", { time: relativeTime(props.agent.used_at * 1000, locale.locale) })))
const lastCall = computed(() => {
  const [last] = props.agent.calls
  return last && !opened.value ? [last.tool, last.about].filter(Boolean).join(" · ") : ""
})
const clock = (at) => new Date(at * 1000).toLocaleTimeString(locale.locale, { hour: "2-digit", minute: "2-digit" })

async function showAddress() {
  try {
    address.value = await remoteAgentsAPI.address(props.agent.id)
  } catch (err) {
    remote.error = apiErrorDetail(err)
  }
}
</script>
