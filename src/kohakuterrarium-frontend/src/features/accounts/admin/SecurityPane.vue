<template>
  <div class="flex flex-col gap-3">
    <p class="kt-text-caption text-warm-400">{{ t("admin.security.subtitle") }}</p>

    <div v-if="admin.loadingTokenStatus && !admin.tokenStatus" class="kt-text-caption text-warm-400 py-3">
      {{ t("common.loading") }}
    </div>

    <template v-else-if="admin.tokenStatus">
      <!-- Host token (L2) -->
      <div class="card p-4 flex items-center gap-3">
        <span class="i-carbon-network-2 text-iolite kt-text-h2 shrink-0" aria-hidden="true" />
        <div class="flex-1 min-w-0">
          <div class="font-medium text-warm-700 dark:text-warm-200">{{ t("admin.security.hostToken") }}</div>
          <div class="kt-text-caption text-warm-400">{{ statusLine(admin.tokenStatus.host_token) }}</div>
        </div>
        <el-button size="small" plain @click="rotate('host')">{{ t(admin.tokenStatus.host_token?.enabled ? "admin.security.rotateHost" : "admin.security.turnOn") }}</el-button>
      </div>

      <!-- Admin token (L3) -->
      <div class="card p-4 flex items-center gap-3">
        <span class="i-carbon-rule text-iolite kt-text-h2 shrink-0" aria-hidden="true" />
        <div class="flex-1 min-w-0">
          <div class="font-medium text-warm-700 dark:text-warm-200">{{ t("admin.security.adminToken") }}</div>
          <div class="kt-text-caption text-warm-400">{{ statusLine(admin.tokenStatus.admin_token) }}</div>
        </div>
        <el-button size="small" plain @click="rotate('admin')">{{ t(admin.tokenStatus.admin_token?.enabled ? "admin.security.rotateAdmin" : "admin.security.turnOn") }}</el-button>
      </div>

      <!-- One-time new-token display -->
      <div v-if="rotated" class="card p-3 border-l-3 border-l-amber flex flex-col gap-2">
        <div class="kt-text-body font-medium text-warm-700 dark:text-warm-200">
          {{ t("admin.security.newTokenTitle") }}
        </div>
        <div class="flex items-center gap-2">
          <code class="flex-1 min-w-0 truncate kt-text-caption bg-warm-100 dark:bg-warm-800 rounded px-2 py-1">{{ rotated }}</code>
          <el-button size="small" @click="copy(rotated)">
            <span class="i-carbon-copy mr-1" />
            {{ t("admin.security.copy") }}
          </el-button>
        </div>
        <p class="kt-text-caption text-warm-400 italic">{{ t("admin.security.newTokenHint") }}</p>
      </div>
    </template>

    <div v-else class="card p-4 kt-text-caption text-coral">{{ loadError }}</div>

    <ContactField />
    <AccountReach />
  </div>
</template>

<script setup>
import { ref } from "vue"
import { ElButton, ElMessage, ElMessageBox } from "element-plus"

import AccountReach from "@/features/accounts/admin/AccountReach.vue"
import ContactField from "@/features/accounts/admin/ContactField.vue"
import { useAdminStore } from "@/features/accounts/store/admin"
import { copyText } from "@/platform/clipboard/clipboard"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"
import { refusalText } from "@/features/accounts/refusal"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const admin = useAdminStore()
const { t } = useI18n()

const rotated = ref("")
const loadError = ref("")

function statusLine(entry) {
  if (!entry || !entry.enabled) return t("admin.security.disabled")
  return entry.tail ? t("admin.security.tail", { tail: entry.tail }) : t("admin.security.enabled")
}

async function rotate(which) {
  const isHost = which === "host"
  const renews = admin.tokenStatus[isHost ? "host_token" : "admin_token"]?.enabled
  const name = t(isHost ? "admin.security.hostToken" : "admin.security.adminToken")
  const rotateLabel = t(isHost ? "admin.security.rotateHost" : "admin.security.rotateAdmin")
  const confirmMsg = t(`admin.security.${renews ? "rotate" : "turnOn"}${isHost ? "Host" : "Admin"}Confirm`)
  const confirmLabel = renews ? rotateLabel : t("admin.security.turnOn")
  try {
    await ElMessageBox.confirm(confirmMsg, renews ? rotateLabel : name, {
      type: "warning",
      confirmButtonText: confirmLabel,
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return
  }
  try {
    const res = which === "host" ? await admin.rotateHostToken() : await admin.rotateAdminToken()
    rotated.value = res.token || ""
    ElMessage.success(t(renews ? "admin.security.rotated" : "admin.security.turnedOn"))
  } catch (e) {
    ElMessage.error(refusalText(e, t))
  }
}

async function copy(text) {
  try {
    await copyText(text)
    ElMessage.success(t("auth.account.copied"))
  } catch {
    ElMessage.warning(t("auth.account.copyFailed"))
  }
}

async function load() {
  loadError.value = ""
  try {
    await admin.fetchTokenStatus()
  } catch (e) {
    loadError.value = refusalText(e, t)
  }
}

load()
useServerChanged(["accounts"], load)
</script>
