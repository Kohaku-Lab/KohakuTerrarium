<template>
  <div>
    <BackendForm :form="form.form" :native-tool-catalog="form.tools" :is-editing="Boolean(form.editing)" @save="form.save" @cancel="form.close" @update-field="form.change" />
  </div>
</template>

<script setup>
import BackendForm from "@/features/settings/providers/BackendForm.vue"

/** The fields of a provider of one's own, kept in `form` of `useOwnProvider` */
defineProps({ form: { type: Object, required: true } })
</script>
