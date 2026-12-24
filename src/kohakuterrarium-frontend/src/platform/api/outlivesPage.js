/** For a request that arrives even when the page is closed right after it. */
export const OUTLIVES_PAGE = { adapter: "fetch", fetchOptions: { keepalive: true } }
