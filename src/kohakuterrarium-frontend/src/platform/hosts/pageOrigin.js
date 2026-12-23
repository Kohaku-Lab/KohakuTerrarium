import { editorServer } from "@/platform/desktop/vscode/editor"

/** The address of the page's own server. */
export const pageOrigin = () => editorServer() || window.location.origin
