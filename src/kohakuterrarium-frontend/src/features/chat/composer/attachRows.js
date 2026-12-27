/** The kinds of files that a touch screen offers to put into a message. */

const ROWS = [
  { id: "camera", icon: "i-carbon-camera", image: true },
  { id: "image", icon: "i-carbon-image", image: true },
  { id: "file", icon: "i-carbon-document", image: false },
]

/** They, a new photo only where a finger is used. */
export const attachRows = (byFinger) => ROWS.filter((row) => row.id !== "camera" || byFinger)
