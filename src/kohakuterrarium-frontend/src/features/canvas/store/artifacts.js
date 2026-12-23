// Dashboard-side compatibility surface. The canonical definitions live in
// ``features/chat/markdown/mediaRefs.js`` so the shared public Markdown graph is
// self-contained; this module just re-exports them for the existing
// ``@/features/canvas/store/artifacts`` callers.
export {
  fileReferencePath,
  mediaSourceUrl,
  safeArtifactUrl,
  safeMediaParts,
} from "@/features/chat/markdown/mediaRefs.js"
