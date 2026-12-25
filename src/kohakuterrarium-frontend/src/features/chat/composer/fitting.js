/**
 * How much of the files of one message fits, for what is said before it is sent.
 * The server has the same in `core/given/fitting.py`, and tells what it goes by as `rules.fits`:
 * `tokens` for all files and pictures of a message (0 without a limit), `picture` for one of
 * them, and `heard` and `watched`, the seconds of a recording at most and what a second takes.
 */

// Some files never tell their length.
const LENGTH_WAIT_MS = 5000

/**
 * What a message with so many `files` and `pictures` brings: seconds of each sound (`heard`) and
 * video (`watched`), `pages` of each PDF, and `pictures`. Without a limit it is Infinity.
 */
export function fits({ fits: known, pictures: sees }, files, pictures) {
  const none = { heard: Infinity, watched: Infinity, pages: Infinity, pictures: Infinity }
  if (!known) return none
  const { tokens, picture, heard, watched } = known
  if (!tokens) return { ...none, heard: heard[0], watched: watched[0] }
  const half = Math.floor(tokens / 2)
  const place = Math.max(1, Math.floor((files ? half : tokens) / picture))
  const shown = sees ? Math.min(pictures, place) : 0
  const ofFile = Math.max(1, Math.floor(Math.max(half, tokens - shown * picture) / (files || 1)))
  const seconds = ([most, rate]) => Math.min(most, Math.max(1, Math.floor(ofFile / rate)))
  return {
    heard: seconds(heard),
    watched: seconds(watched),
    pages: sees ? Math.max(1, Math.floor(ofFile / picture)) : Infinity,
    pictures: sees ? shown : Infinity,
  }
}

const lengths = new WeakMap()

/** How many seconds the sound or video `file` lasts; 0 where this browser cannot tell. */
export function lengthOf(file) {
  if (!lengths.has(file)) lengths.set(file, readLength(file))
  return lengths.get(file)
}

async function readLength(file) {
  const player = document.createElement(file.type.startsWith("audio/") ? "audio" : "video")
  const address = URL.createObjectURL(file)
  const known = new Promise((resolve) => {
    player.onloadedmetadata = () => resolve(player.duration)
    player.onerror = () => resolve(0)
    setTimeout(resolve, LENGTH_WAIT_MS, 0)
  })
  player.preload = "metadata"
  player.src = address
  const seconds = await known
  player.removeAttribute("src")
  URL.revokeObjectURL(address)
  return Number.isFinite(seconds) ? seconds : 0
}

/** Seconds as the time of a recording: `0:05` or `1:02:10`. */
export function playTime(seconds) {
  const [hours, minutes, rest] = [seconds / 3600, (seconds / 60) % 60, seconds % 60].map(Math.floor)
  const two = (n) => String(n).padStart(2, "0")
  return hours ? `${hours}:${two(minutes)}:${two(rest)}` : `${minutes}:${two(rest)}`
}
