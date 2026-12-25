/** Whether the user is at this window: it is on the screen and has the keys. */

import { ref } from "vue"

const look = () => !document.hidden && document.hasFocus()

export const inSight = ref(look())

const again = () => (inSight.value = look())
document.addEventListener("visibilitychange", again)
window.addEventListener("focus", again)
window.addEventListener("blur", again)
