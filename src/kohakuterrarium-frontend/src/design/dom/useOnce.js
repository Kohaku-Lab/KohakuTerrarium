import { readonly, ref, toValue, watch } from "vue"

/** Whether `source` was ever true: what draws a part from its first use on, and keeps it then. */
export function useOnce(source) {
  const once = ref(Boolean(toValue(source)))
  watch(source, (now) => (once.value ||= Boolean(now)), { flush: "sync" })
  return readonly(once)
}
