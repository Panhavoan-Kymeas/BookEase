/** Central registry of TanStack Query keys, so mutations can invalidate precisely. */
export const queryKeys = {
  health: {
    readiness: ["health", "readiness"] as const,
  },
};
