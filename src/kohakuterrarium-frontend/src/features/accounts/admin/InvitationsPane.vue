<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="flex-[1_1_12rem] kt-text-caption text-warm-400">{{ t("admin.invitations.subtitle") }}</p>
      <div class="flex items-center gap-2">
        <el-button size="small" plain @click="reload">
          <span class="i-carbon-renew mr-1" />
          {{ t("common.refresh") }}
        </el-button>
        <el-button size="small" type="primary" @click="openCreate">
          <span class="i-carbon-add mr-1" />
          {{ t("admin.invitations.create") }}
        </el-button>
      </div>
    </div>

    <div v-if="auth.registrationMode === 'admin_only'" class="flex flex-wrap items-center gap-2 kt-text-caption text-amber-shadow dark:text-amber" data-test="invitations-closed">
      {{ t("admin.invitations.closed") }}
      <el-button size="small" data-test="invitations-open" @click="letIn">{{ t("admin.invitations.letIn") }}</el-button>
    </div>

    <!-- One-time link display -->
    <div v-if="createdLink" class="card p-3 border-l-3 border-l-amber flex flex-col gap-2">
      <div class="kt-text-body font-medium text-warm-700 dark:text-warm-200">
        {{ t("admin.invitations.newTitle") }}
      </div>
      <div class="flex items-center gap-2">
        <code class="flex-1 min-w-0 truncate kt-text-caption bg-warm-100 dark:bg-warm-800 rounded px-2 py-1">{{ createdLink }}</code>
        <el-button size="small" @click="copy(createdLink)">
          <span class="i-carbon-copy mr-1" />
          {{ t("admin.invitations.copyLink") }}
        </el-button>
      </div>
      <p class="kt-text-caption text-warm-400 italic">{{ t("admin.invitations.linkHint") }}</p>
      <p v-if="onlyHere" class="kt-text-caption text-amber-shadow dark:text-amber" data-test="link-only-here">{{ t("admin.invitations.onlyHere") }}</p>
    </div>

    <div v-if="admin.loadingInvitations" class="kt-text-caption text-warm-400 py-3">{{ t("common.loading") }}</div>
    <div v-else-if="!admin.invitations.length" class="kt-text-caption text-warm-400 italic py-3">
      {{ t("admin.invitations.none") }}
    </div>
    <div v-else-if="compact" class="border-0 border-t border-solid border-warm-200 dark:border-warm-700" data-test="invitation-rows">
      <AccountRow v-for="row in admin.invitations" :key="row.id" :account="row" :name="nameOf(row)" :under="expiry(row)" @more="chosenId = row.id">
        <template #name>{{ nameOf(row) }}</template>
      </AccountRow>
    </div>
    <el-table v-else :data="admin.invitations" size="small" stripe>
      <el-table-column :label="t('admin.invitations.id')" width="70">
        <template #default="{ row }">
          <span class="kt-text-caption text-warm-400">#{{ row.id }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.invitations.role')" width="130">
        <template #default="{ row }">
          <el-tag size="small" :type="row.role === 'admin' ? 'warning' : 'info'" effect="plain">{{ t(row.role === "admin" ? "kinds.admin" : "kinds.user") }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="t('kinds.column')" min-width="170">
        <template #default="{ row }">
          <KindLabel :account="row" />
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.invitations.expiresAt')" min-width="170">
        <template #default="{ row }">
          <span class="kt-text-caption text-warm-400">{{ row.expires_at ? formatTs(row.expires_at) : t("admin.invitations.noExpiry") }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.invitations.created')" min-width="170">
        <template #default="{ row }">
          <span class="kt-text-caption text-warm-400">{{ formatTs(row.created_at) }}</span>
        </template>
      </el-table-column>
      <el-table-column width="90" align="right">
        <template #default="{ row }">
          <el-button size="small" text type="danger" @click="onRevoke(row)">
            {{ t("admin.invitations.revoke") }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- Create dialog -->
    <el-dialog v-model="createOpen" :title="t('admin.invitations.create')" width="460px" align-center>
      <div class="flex flex-col gap-2 kt-text-body">
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("admin.invitations.role") }}</label>
          <el-select :aria-label="t('admin.invitations.role')" v-model="form.role" size="small" class="w-full">
            <el-option value="user" :label="t('kinds.user')" />
            <el-option value="admin" :label="t('kinds.admin')" />
          </el-select>
        </div>
        <KindChoice v-if="form.role !== 'admin'" v-model="kind" />
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">
            {{ t("admin.invitations.expiresInHours") }}
            <span class="text-warm-400 font-normal">{{ t("admin.invitations.expiresOptional") }}</span>
          </label>
          <input v-model="form.expiresInHours" type="number" min="1" class="input-field font-mono" />
        </div>
        <p v-if="createError" class="kt-text-caption text-coral">{{ createError }}</p>
      </div>
      <template #footer>
        <el-button size="small" @click="createOpen = false">{{ t("common.cancel") }}</el-button>
        <el-button size="small" type="primary" :loading="createBusy" @click="onCreate">
          {{ t("admin.invitations.create") }}
        </el-button>
      </template>
    </el-dialog>
    <InvitationSheet v-if="chosen" :invitation="chosen" :name="nameOf(chosen)" :about="[fact('created', formatTs(chosen.created_at)), expiry(chosen)]" @close="chosenId = null" @revoke="revokeChosen" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElButton, ElDialog, ElMessage, ElMessageBox, ElOption, ElSelect, ElTable, ElTableColumn, ElTag } from "element-plus"

import KindChoice from "@/features/accounts/admin/KindChoice.vue"
import KindLabel from "@/features/accounts/admin/KindLabel.vue"
import { kindForm, kindRequest } from "@/features/accounts/admin/accountKind"
import AccountRow from "@/features/accounts/admin/touch/AccountRow.vue"
import InvitationSheet from "@/features/accounts/admin/touch/InvitationSheet.vue"
import { useAdminStore } from "@/features/accounts/store/admin"
import { authApi } from "@/features/accounts/store/authApi"
import { useShellKind } from "@/platform/device/useShellKind"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { copyText } from "@/platform/clipboard/clipboard"
import { isLoopback, pageOrigin } from "@/platform/hosts/address"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"
import { invitationLink } from "@/features/accounts/auth/invitation"
import { refusalText } from "@/features/accounts/refusal"
import { dateText } from "@/platform/time/dateText"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const admin = useAdminStore()
const auth = useAuthStore()
const hosts = useHostsStore()
const { t } = useI18n()

const { compact } = useShellKind()
const chosenId = ref(null)
const chosen = computed(() => admin.invitations.find((row) => row.id === chosenId.value))
const nameOf = (row) => t("admin.invitations.name", { id: row.id })
const fact = (key, value) => t("common.fact", { label: t(`admin.invitations.${key}`), value })
const expiry = (row) => fact("expiresAt", row.expires_at ? formatTs(row.expires_at) : t("admin.invitations.noExpiry"))

const createOpen = ref(false)
const createBusy = ref(false)
const createError = ref("")
const form = ref({ role: "user", expiresInHours: "" })
const kind = ref(kindForm())
const createdToken = ref("")
const server = computed(() => hosts.activeHost?.url || pageOrigin())
const createdLink = computed(() => (createdToken.value ? invitationLink(server.value, createdToken.value) : ""))
const onlyHere = computed(() => isLoopback(new URL(server.value).hostname))

function openCreate() {
  form.value = { role: "user", expiresInHours: "" }
  kind.value = kindForm()
  createError.value = ""
  createOpen.value = true
}

async function onCreate() {
  if (createBusy.value) return
  createBusy.value = true
  createError.value = ""
  try {
    const hours = form.value.expiresInHours === "" ? null : Number(form.value.expiresInHours)
    const res = await admin.createInvitation({
      role: form.value.role,
      expiresInHours: hours,
      ...(form.value.role === "admin" ? {} : kindRequest(kind.value)),
    })
    createdToken.value = res.token || ""
    createOpen.value = false
    ElMessage.success(t("admin.invitations.createdOk"))
  } catch (e) {
    createError.value = refusalText(e, t)
  } finally {
    createBusy.value = false
  }
}

async function letIn() {
  try {
    await authApi.inviteOnly()
    await auth.check()
  } catch (e) {
    ElMessage.error(refusalText(e, t))
  }
}

async function onRevoke(row) {
  try {
    await ElMessageBox.confirm(t("admin.invitations.revokeConfirm"), t("admin.invitations.revoke"), {
      type: "warning",
      confirmButtonText: t("admin.invitations.revoke"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return
  }
  try {
    await admin.revokeInvitation(row.id)
    createdToken.value = ""
    ElMessage.success(t("admin.invitations.revoked"))
  } catch (e) {
    ElMessage.error(refusalText(e, t))
  }
}

function revokeChosen() {
  const row = chosen.value
  chosenId.value = null
  onRevoke(row)
}

async function reload() {
  try {
    await admin.fetchInvitations()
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

function formatTs(value) {
  if (!value) return ""
  try {
    return dateText(new Date(value))
  } catch {
    return String(value)
  }
}

reload()
useServerChanged(["accounts"], reload)
</script>
