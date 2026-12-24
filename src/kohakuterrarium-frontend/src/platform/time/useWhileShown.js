import { onActivated, onBeforeUnmount, onDeactivated, onMounted } from "vue"

/**
 * Run `start` when the component comes on view and `stop` when it leaves, kept alive or not.
 * A part that was loaded late is mounted without being activated.
 */
export function useWhileShown(start, stop = () => {}) {
  let shown = false
  const come = () => {
    if (!shown) start()
    shown = true
  }
  const leave = () => {
    if (shown) stop()
    shown = false
  }
  onMounted(come)
  onActivated(come)
  onDeactivated(leave)
  onBeforeUnmount(leave)
}
