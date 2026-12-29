<template>
  <SettingsRow v-if="others.length" :title="title" :hint="hint">
    <el-select :model-value="modelValue ?? auth.currentUser.id" size="small" class="!w-48" :aria-label="title" v-bind="$attrs" @change="(id) => $emit('update:modelValue', id)">
      <el-option v-for="user in [auth.currentUser, ...others]" :key="user.id" :value="user.id" :label="user.username" />
    </el-select>
  </SettingsRow>
</template>

<script setup>
import { computed, watch } from "vue"

import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useAdminStore } from "@/features/accounts/store/admin"
import { useAuthStore } from "@/platform/hosts/auth"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

defineOptions({ inheritAttrs: false })

/** Whose a new machine is, for an administrator beside whom others have accounts. */
defineProps({
  modelValue: { type: Number, default: undefined },
  title: { type: String, required: true },
  hint: { type: String, required: true },
})
defineEmits(["update:modelValue"])

const auth = useAuthStore()
const admin = useAdminStore()
const others = computed(() => (auth.isAdmin ? admin.users.filter((user) => user.is_active && user.id !== auth.currentUser.id) : []))
const readPeople = () => auth.isAdmin && admin.fetchUsers().catch(() => {})
watch(() => auth.isAdmin, readPeople, { immediate: true })
useServerChanged(["accounts"], readPeople)
</script>
