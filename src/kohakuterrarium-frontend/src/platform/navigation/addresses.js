/** The app draws tabs and never a page of the router: one address takes every path and draws nothing. */
export const ADDRESSES = [{ path: "/:address(.*)*", component: { render: () => null } }]

/** The start of each address of an older version (`features/shell/places/oldAddresses.js`). */
const RETIRED = [
  "/mobile",
  "/instances",
  "/sessions",
  "/settings",
  "/registry",
  "/studio",
  "/new",
  "/detached",
  "/editor",
  "/panel-debug",
]

export const isRetired = (path) =>
  RETIRED.some((start) => path === start || path.startsWith(`${start}/`))
