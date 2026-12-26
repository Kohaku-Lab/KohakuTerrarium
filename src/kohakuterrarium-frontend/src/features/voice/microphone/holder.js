/** The microphone is with one listener at a time: who takes it ends the one before. */

let holder = null

/** `release()` is called when somebody else takes the microphone. */
export function takeMicrophone(release) {
  if (holder !== release) holder?.()
  holder = release
}

export function leaveMicrophone(release) {
  if (holder === release) holder = null
}
