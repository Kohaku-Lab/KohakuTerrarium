/**
 * Lets Back close Element Plus's dialogs and drawers. The build imports this into
 * every file that uses one (`scripts/vite-element-parts.mjs`), so it is there
 * before the first is drawn and loads with it.
 */

import { ElDialog, ElDrawer } from "element-plus"
import { getCurrentInstance, ref, watch } from "vue"

import { useWindowBack } from "@/platform/navigation/windowBack"

/** Every window of `component`, Element Plus's dialog or drawer. */
function closeOnBack(component) {
  const { setup } = component
  component.setup = (props, context) => {
    const dialog = getCurrentInstance()
    const showing = ref(false)
    watch(
      () => props.modelValue,
      (open) => (showing.value = open),
      { immediate: true },
    )
    // `modelValue` stays true until a closing dialog has faded out.
    const { emit } = dialog
    dialog.emit = (event, ...args) => {
      if (event === "close") showing.value = false
      return emit(event, ...args)
    }
    const render = setup(props, context)
    useWindowBack(() => {
      if (props.showClose || props.closeOnClickModal) dialog.exposed.handleClose()
    }, showing)
    return render
  }
}

for (const component of [ElDialog, ElDrawer]) closeOnBack(component)
