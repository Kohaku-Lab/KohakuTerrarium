/** Opens in the main window what one of its overlays asks for; returns the function that stops. */
export function startMainNavigation() {
  const receive = async ({ detail }) => {
    const { openChat, openTab } = await import("@/ext/sdk/index")
    if (detail?.kind === "attach") void openChat(detail).catch(() => {})
    else if (detail?.kind === "settings") openTab(detail)
    else if (detail?.kind === "extension" && typeof detail.id === "string") openTab(detail.id)
  }
  window.addEventListener("kt:navigate-main", receive)
  return () => window.removeEventListener("kt:navigate-main", receive)
}
