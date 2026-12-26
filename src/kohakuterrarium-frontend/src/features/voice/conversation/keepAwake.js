/** Keeps the screen on while somebody talks: without a touch a phone would go dark and stop it. */

let wanted = false
let lock = null

export async function keepAwake(on) {
  wanted = on
  if (!on) {
    lock?.release().catch(() => {})
    lock = null
    return
  }
  try {
    const got = await navigator.wakeLock?.request("screen")
    if (wanted) lock = got
    else got?.release()
  } catch {
    // A device that saves its battery refuses it.
  }
}
