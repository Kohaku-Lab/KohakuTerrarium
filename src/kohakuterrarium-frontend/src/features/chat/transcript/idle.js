/** Work for a moment in which the browser has none, at the latest soon. */

const SOON_MS = 400

export const whenIdle = (work) =>
  typeof requestIdleCallback === "function"
    ? requestIdleCallback(work, { timeout: SOON_MS })
    : setTimeout(work, 120)

export const notWhenIdle = (id) =>
  typeof cancelIdleCallback === "function" ? cancelIdleCallback(id) : clearTimeout(id)
