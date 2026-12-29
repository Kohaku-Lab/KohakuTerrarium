<template>
  <SettingsGroup data-place="machines-pair" :title="t('afar.pair.title')">
    <WhoseMachine :title="t('joining.add.for')" v-model="account" :hint="t('afar.pair.for')" data-control="afar.account" @update:model-value="remote.newMachineCode(account)" />
    <div class="px-4 py-3 flex flex-col gap-3" data-test="pair-machine">
      <template v-if="code">
        <AddressChoice v-model="way" :ways="links.map((one) => one.way)" />
        <p class="m-0 kt-text-body text-warm-700 dark:text-warm-200">{{ t("afar.pair.command") }}</p>
        <CommandLine :command="atLogin ? `${link.command} --at-login` : link.command" />
        <div>
          <el-checkbox v-model="atLogin" size="small" data-control="afar.login">{{ t("cluster.login.choose") }}</el-checkbox>
          <p v-if="atLogin" class="m-0 kt-text-caption text-warm-500">{{ t("cluster.login.chosen") }}</p>
        </div>
        <p class="m-0 kt-text-body text-warm-700 dark:text-warm-200">{{ t("afar.pair.page") }}</p>
        <dl class="m-0 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 items-baseline">
          <dt class="kt-text-caption text-warm-500">{{ t("afar.address") }}</dt>
          <dd class="m-0 kt-text-code font-mono break-all select-all text-warm-800 dark:text-warm-100" data-address>{{ link.address }}</dd>
          <dt class="kt-text-caption text-warm-500">{{ t("afar.code") }}</dt>
          <dd class="m-0 kt-text-emphasis font-mono tracking-widest select-all text-warm-800 dark:text-warm-100" data-code>{{ code.text }}</dd>
        </dl>
        <p class="m-0 kt-text-caption text-warm-500">{{ t("afar.pair.then") }} {{ t("afar.pair.left", { time }) }}</p>
      </template>
      <template v-else-if="asks">
        <p class="m-0 kt-text-body text-warm-600 dark:text-warm-300">{{ t(remote.mayAnswer ? "remote.ask.waits" : "afar.pair.there", { name: asks.device }) }}</p>
        <div v-if="remote.mayAnswer">
          <KButton size="sm" variant="primary" data-action="answer" @click="remote.postpone(null)">{{ t("remote.ask.answer") }}</KButton>
        </div>
      </template>
      <template v-else>
        <p v-if="side.code_voided" class="m-0 kt-text-body text-[var(--kg-ink-coral)]" role="alert">{{ t("afar.pair.voided") }}</p>
        <p v-else class="m-0 kt-text-body text-warm-600 dark:text-warm-300">{{ t("afar.pair.another") }}</p>
        <div>
          <KButton size="sm" variant="primary" :disabled="remote.busy" data-control="afar.code" data-action="code" @click="remote.newMachineCode(account)">{{ t("afar.pair.show") }}</KButton>
        </div>
      </template>
    </div>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import WhoseMachine from "@/features/settings/lab/joining/WhoseMachine.vue"
import AddressChoice from "@/features/settings/remote/AddressChoice.vue"
import { useSecondsLeft } from "@/features/settings/remote/useSecondsLeft"
import { useI18n } from "@/platform/i18n/i18n"
import { linksOf } from "@/state/remote/openings"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"

/** The code that brings one more computer in, as a command and for its page, or the button that shows it. */
const { t } = useI18n()
const remote = useRemoteAccessStore()
/** The account the next machine is for; undefined for that of who allows it. */
const account = ref()
const atLogin = ref(false)

const side = computed(() => remote.status.machines)
const code = computed(() => side.value.code)
const links = computed(() => linksOf(code.value))
const way = ref("")
const link = computed(() => links.value.find((one) => one.way === way.value) || links.value[0])
const asks = computed(() => (remote.status.request?.machine ? remote.status.request : null))
const left = useSecondsLeft((status) => (status?.machines?.code ?? (status?.request?.machine ? status.request : null))?.seconds_left)
const time = computed(() => `${Math.floor((left.value || 0) / 60)}:${String((left.value || 0) % 60).padStart(2, "0")}`)
</script>
