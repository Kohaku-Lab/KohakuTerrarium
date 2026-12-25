// Dashboard-side compatibility surface. The canonical definitions live in
// ``features/markdown/media/mediaRefs.js`` so the shared public Markdown graph is
// self-contained; this module just re-exports them for the existing
// ``@/features/canvas/store/artifacts`` callers.
export {
  fileReferencePath,
  mediaSourceUrl,
  safeArtifactUrl,
  safeMediaParts,
} from "@/features/markdown/media/mediaRefs.js"
