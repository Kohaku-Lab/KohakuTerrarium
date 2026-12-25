import { PROJECT_REF, rememberWorkspace } from "@/features/studio/app/useStudioRoute"

/** Whether an installed package is open, whose files its next version replaces. */
export const isInstalled = (ws) => !!ws.summary?.package && !ws.summary.package.linked

/** Open the user's own project in place of an installed package, before something new is made. */
export async function toOwnProject(ws) {
  if (!isInstalled(ws)) return
  await ws.open(PROJECT_REF)
  rememberWorkspace(PROJECT_REF)
}
