<template>
  <SettingsGroup data-place="machines-paired" :title="t('afar.paired.title')" :description="t('afar.paired.hint')">
    <div v-for="machine in rows" :key="machine.id" :data-machine="machine.id">
      <SettingsRow :title="machine.name" :hint="machine.hint" inline>
        <KButton size="sm" :disabled="remote.busy" :aria-label="t('remote.device.removeNamed', { name: machine.name })" :data-control="`afar.remove:${machine.name}`" data-action="remove" @click="remove(machine)">{{ t("common.remove") }}</KButton>
      </SettingsRow>
      <div v-if="machine.command" class="px-4 pb-3 flex flex-col gap-2" data-test="new-address">
        <p class="m-0 kt-text-caption text-warm-500">{{ t("afar.paired.moved") }}</p>
        <CommandLine :command="machine.command" />
      </div>
    </div>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import { useAdminStore } from "@/features/accounts/store/admin"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"
import { useClusterStore } from "@/state/machines/cluster"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"

/** The computers with a key of their own: when each was here, how it finds a new address, and the way to shut one out. */
const { t } = useI18n()
const remote = useRemoteAccessStore()
const admin = useAdminStore()
const locale = useLocaleStore()
const side = computed(() => remote.status.machines)

function hintOf(machine) {
  const owner = admin.users.find((user) => user.id === machine.account)?.username
  const here = machine.connected ? t("remote.device.connected") : t("afar.paired.used", { time: relativeTime(machine.used_at * 1000, locale.locale) })
  return admin.users.length > 1 && owner ? `${t("ownPhone.of", { name: owner })} · ${here}` : here
}
/** One that is away looks for this computer at an address that is not the one of now. */
const isLost = (machine) => side.value.state === "open" && !machine.connected && machine.address !== side.value.address
const rows = computed(() =>
  side.value.machines.map((machine) => ({
    ...machine,
    hint: hintOf(machine),
    command: isLost(machine) ? `kt join ${side.value.address.replace(/^https:\/\//, "")}` : "",
  })),
)

async function remove(machine) {
  if (!(await remote.removeMachine(machine.id))) return
  ElMessage.success(t("afar.paired.removed", { name: machine.name }))
  void useClusterStore().hydrate()
}
</script>
