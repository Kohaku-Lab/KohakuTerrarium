<template>
  <div>
    <BackendForm :form="form.form" :native-tool-catalog="form.tools" :is-editing="Boolean(form.editing)" @save="save" @cancel="form.close" @update-field="form.change" />
  </div>
</template>

<script setup>
import BackendForm from "@/features/settings/providers/BackendForm.vue"

/** The fields of a provider of one's own, kept in `form` of `useOwnProvider`. Emits `saved` with its name. */
const props = defineProps({ form: { type: Object, required: true } })
const emit = defineEmits(["saved"])

async function save() {
  const name = await props.form.save()
  if (name) emit("saved", name)
}
</script>
