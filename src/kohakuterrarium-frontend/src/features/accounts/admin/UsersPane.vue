<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="flex-[1_1_12rem] kt-text-caption text-warm-400">{{ t("admin.users.subtitle") }}</p>
      <div class="flex items-center gap-2">
        <el-button size="small" plain @click="reload">
          <span class="i-carbon-renew mr-1" />
          {{ t("common.refresh") }}
        </el-button>
        <el-button size="small" type="primary" data-control="account.new" @click="openCreate">
          <span class="i-carbon-add mr-1" />
          {{ t("admin.users.create") }}
        </el-button>
      </div>
    </div>

    <div v-if="admin.loadingUsers" class="kt-text-caption text-warm-400 py-3">{{ t("common.loading") }}</div>
    <div v-else-if="!admin.users.length" class="kt-text-caption text-warm-400 italic py-3">
      {{ t("admin.users.none") }}
    </div>
    <div v-else-if="compact" class="border-0 border-t border-solid border-warm-200 dark:border-warm-700" data-test="user-rows">
      <AccountRow v-for="user in admin.users" :key="user.id" :account="user" :name="user.username" :under="said('admin.users.lastLogin', user.last_login_at)" :data-test="`user-row-${user.username}`" @more="chosenId = user.id">
        <template #name>
          <span class="font-mono">{{ user.username }}</span>
          <el-tag v-if="user.id === selfId" size="small" effect="plain">{{ t("admin.users.you") }}</el-tag>
        </template>
        <el-switch :model-value="user.is_active" :aria-label="`${t('admin.users.active')}: ${user.username}`" @change="(v) => onActive(user, v)" />
      </AccountRow>
    </div>
    <el-table v-else :data="admin.users" size="small" stripe>
      <el-table-column :label="t('admin.users.username')" min-width="130">
        <template #default="{ row }">
          <span class="font-mono">{{ row.username }}</span>
          <el-tag v-if="row.id === selfId" size="small" effect="plain" class="ml-1">{{ t("admin.users.you") }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.users.role')" width="130">
        <template #default="{ row }">
          <el-select :aria-label="`${t('admin.users.role')}: ${row.username}`" :model-value="row.role" size="small" @change="(v) => onRole(row, v)">
            <el-option value="user" :label="t('kinds.user')" />
            <el-option value="admin" :label="t('kinds.admin')" />
          </el-select>
        </template>
      </el-table-column>
      <el-table-column :label="t('kinds.column')" min-width="170">
        <template #default="{ row }">
          <KindLabel v-if="row.role === 'admin'" :account="row" />
          <button v-else type="button" class="flex items-start gap-1 rounded hover:text-iolite" :title="t('kinds.edit', { username: row.username })" :data-test="`kind-edit-${row.username}`" @click="edited = row">
            <KindLabel :account="row" />
            <span class="i-carbon-edit kt-text-body mt-0.5 shrink-0" aria-hidden="true" />
          </button>
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.users.active')" width="70">
        <template #default="{ row }">
          <el-switch :aria-label="`${t('admin.users.active')}: ${row.username}`" :model-value="row.is_active" @change="(v) => onActive(row, v)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.users.created')" width="180">
        <template #default="{ row }">
          <span class="kt-text-caption text-warm-400">{{ formatTs(row.created_at) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.users.lastLogin')" width="180">
        <template #default="{ row }">
          <span class="kt-text-caption text-warm-400">{{ formatTs(row.last_login_at) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('admin.users.actions')" width="130" align="right" fixed="right">
        <template #default="{ row }">
          <div class="flex items-center justify-end">
            <el-button v-if="row.id !== selfId" size="small" text :title="t('admin.users.newPassword')" :aria-label="t('admin.users.newPassword')" :data-test="`user-password-${row.username}`" @click="onPassword(row)">
              <span class="i-carbon-password kt-text-body" />
            </el-button>
            <el-button size="small" text type="danger" @click="onDelete(row)">
              {{ t("admin.users.delete") }}
            </el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>

    <!-- Create dialog -->
    <el-dialog v-model="createOpen" :title="t('admin.users.create')" width="460px" align-center>
      <div class="flex flex-col gap-2 kt-text-body">
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("admin.users.username") }}</label>
          <input :aria-label="t('admin.users.username')" v-model="form.username" type="text" autocomplete="off" class="input-field font-mono" data-control="account.name" />
        </div>
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("admin.users.password") }}</label>
          <input :aria-label="t('admin.users.password')" v-model="form.password" type="password" autocomplete="new-password" class="input-field font-mono" data-control="account.password" />
        </div>
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("admin.users.role") }}</label>
          <el-select :aria-label="t('admin.users.role')" v-model="form.role" size="small" class="w-full">
            <el-option value="user" :label="t('kinds.user')" />
            <el-option value="admin" :label="t('kinds.admin')" />
          </el-select>
        </div>
        <KindChoice v-if="form.role !== 'admin'" v-model="kind" />
        <p v-if="createError" class="kt-text-caption text-coral">{{ createError }}</p>
      </div>
      <template #footer>
        <el-button size="small" @click="createOpen = false">{{ t("common.cancel") }}</el-button>
        <el-button size="small" type="primary" :loading="createBusy" :disabled="!createValid" data-control="account.create" @click="onCreate">
          {{ t("admin.users.create") }}
        </el-button>
      </template>
    </el-dialog>

    <KindDialog :account="edited" @close="edited = null" />
    <UserSheet v-if="chosen" :user="chosen" :about="[said('admin.users.created', chosen.created_at), said('admin.users.lastLogin', chosen.last_login_at)]" @close="chosenId = null" @role="(role) => onRole(chosen, role)" :own="chosen.id === selfId" @access="leaveSheet((user) => (edited = user))" @password="leaveSheet(onPassword)" @delete="leaveSheet(onDelete)" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElButton, ElDialog, ElMessage, ElMessageBox, ElOption, ElSelect, ElSwitch, ElTable, ElTableColumn, ElTag } from "element-plus"

import KindChoice from "@/features/accounts/admin/KindChoice.vue"
import KindDialog from "@/features/accounts/admin/KindDialog.vue"
import KindLabel from "@/features/accounts/admin/KindLabel.vue"
import { kindForm, kindRequest } from "@/features/accounts/admin/accountKind"
import AccountRow from "@/features/accounts/admin/touch/AccountRow.vue"
import UserSheet from "@/features/accounts/admin/touch/UserSheet.vue"
import { useAdminStore } from "@/features/accounts/store/admin"
import { useShellKind } from "@/platform/device/useShellKind"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"
import { refusalText } from "@/features/accounts/refusal"
import { dateText } from "@/platform/time/dateText"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const admin = useAdminStore()
const auth = useAuthStore()
const { t } = useI18n()

const { compact } = useShellKind()
const chosenId = ref(null)
const chosen = computed(() => admin.users.find((user) => user.id === chosenId.value))

const selfId = computed(() => auth.currentUser?.id)

const createOpen = ref(false)
const createBusy = ref(false)
const createError = ref("")
const form = ref({ username: "", password: "", role: "user" })
const kind = ref(kindForm())
const edited = ref(null)
const createValid = computed(() => form.value.username.trim() && form.value.password)

function openCreate() {
  form.value = { username: "", password: "", role: "user" }
  kind.value = kindForm()
  createError.value = ""
  createOpen.value = true
}

async function onCreate() {
  if (!createValid.value || createBusy.value) return
  createBusy.value = true
  createError.value = ""
  try {
    await admin.createUser({
      username: form.value.username.trim(),
      password: form.value.password,
      role: form.value.role,
      ...(form.value.role === "admin" ? {} : kindRequest(kind.value)),
    })
    createOpen.value = false
    ElMessage.success(t("admin.users.createdOk"))
  } catch (e) {
    createError.value = refusalText(e, t)
  } finally {
    createBusy.value = false
  }
}

async function onRole(row, role) {
  if (role === row.role) return
  try {
    await admin.patchUser(row.id, { role })
  } catch (e) {
    ElMessage.error(refusalText(e, t))
    await admin.fetchUsers() // revert optimistic select
  }
}

async function onActive(row, isActive) {
  try {
    await admin.patchUser(row.id, { isActive })
  } catch (e) {
    ElMessage.error(refusalText(e, t))
    await admin.fetchUsers() // revert optimistic switch
  }
}

/** For somebody who forgot theirs; one's own is changed in Settings, Account. */
async function onPassword(row) {
  let password
  try {
    const said = await ElMessageBox.prompt(t("admin.users.newPasswordAsk", { username: row.username }), t("admin.users.newPassword"), { confirmButtonText: t("common.save"), cancelButtonText: t("common.cancel"), inputPattern: /\S/, inputErrorMessage: " ", inputPlaceholder: t("admin.users.password") })
    password = said.value
  } catch {
    return
  }
  try {
    await admin.patchUser(row.id, { password })
    ElMessage.success(t("admin.users.newPasswordSet", { username: row.username }))
  } catch (e) {
    ElMessage.error(refusalText(e, t))
  }
}

async function onDelete(row) {
  try {
    await ElMessageBox.confirm(t("admin.users.deleteConfirm", { username: row.username }), t("admin.users.delete"), { type: "warning", confirmButtonText: t("admin.users.delete"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  try {
    await admin.deleteUser(row.id)
    ElMessage.success(t("admin.users.deleted"))
  } catch (e) {
    ElMessage.error(refusalText(e, t))
  }
}

async function reload() {
  try {
    await admin.fetchUsers()
  } catch (e) {
    ElMessage.error(refusalText(e, t))
  }
}

const said = (label, value) => t("common.fact", { label: t(label), value: formatTs(value) })

/** Closes the sheet and goes on with its account. */
function leaveSheet(next) {
  const user = chosen.value
  chosenId.value = null
  next(user)
}

function formatTs(value) {
  if (!value) return t("auth.account.never")
  try {
    return dateText(new Date(value))
  } catch {
    return String(value)
  }
}

reload()
useServerChanged(["accounts"], reload)
</script>
