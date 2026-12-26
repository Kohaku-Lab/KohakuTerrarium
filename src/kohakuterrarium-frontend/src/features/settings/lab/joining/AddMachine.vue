<template>
  <SettingsGroup data-place="machines-add">
    <SettingsRow :title="t('joining.add')" :hint="t('joining.add.hint')" wraps>
      <template v-if="reachesOut" #detail>
        <p class="kt-text-caption mt-1 text-warm-500">{{ t("joining.add.firewall", { port: joining.port }) }}</p>
      </template>
      <KButton size="sm" variant="ghost" data-control="machine.name" @click="ask">{{ t("joining.add.more") }}</KButton>
      <KButton size="sm" variant="primary" icon="i-carbon-copy" data-control="machine.add" @click="copy">{{ t("joining.add.copy") }}</KButton>
    </SettingsRow>
    <SettingsRow v-if="others.length" :title="t('joining.add.for')" :hint="t('joining.add.for.hint')">
      <el-select :model-value="joining.account ?? auth.currentUser.id" size="small" class="!w-48" :aria-label="t('joining.add.for')" data-control="machine.account" @change="joining.belongTo">
        <el-option v-for="user in [auth.currentUser, ...others]" :key="user.id" :value="user.id" :label="user.username" />
      </el-select>
    </SettingsRow>
    <JoinCommand v-model="asking" />
  </SettingsGroup>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useAdminStore } from "@/features/accounts/store/admin"
import { joinEncryption } from "@/features/cluster/joinAddress"
import JoinCommand from "@/features/settings/lab/joining/JoinCommand.vue"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import { copyText } from "@/platform/clipboard/clipboard"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** One line to copy that brings another machine in, while they may join. */
const { t } = useI18n()
const joining = useJoiningStore()
const asking = ref(false)
const auth = useAuthStore()
const admin = useAdminStore()
/** The other people a machine may be for; only an administrator has them. */
const others = computed(() => (auth.isAdmin ? admin.users.filter((user) => user.is_active && user.id !== auth.currentUser.id) : []))
const readPeople = () => auth.isAdmin && admin.fetchUsers().catch(() => {})
watch(() => auth.isAdmin, readPeople, { immediate: true })
useServerChanged(["accounts"], readPeople)
const reachesOut = computed(() => joinEncryption(joining.address) === "unencrypted")

async function ask() {
  await joining.prepare()
  asking.value = Boolean(joining.token)
}

async function copy() {
  await joining.prepare()
  if (!joining.token) return
  try {
    await copyText(joining.command())
    ElMessage.success(t("cluster.wizard.copied"))
  } catch {
    // There it can be selected by hand.
    asking.value = true
  }
}
</script>
