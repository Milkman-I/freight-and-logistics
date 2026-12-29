/* ============================================================
   F&L hooks — useRefresh (src/hooks/useRefresh.ts)
   Runs an async loader on mount and optionally refreshes when
   the user returns to the tab after an external flow.
   ============================================================ */

import { type MutableRefObject, useEffect } from 'react'

export function useRefresh(
  loadFn: () => Promise<void>,
  options?: {
    awaitingReturnRef?: MutableRefObject<boolean>
    onReturnParam?: string
    replacePath?: string
  },
): void {
  const awaitingReturnRef = options?.awaitingReturnRef
  const onReturnParam = options?.onReturnParam
  const replacePath = options?.replacePath

  useEffect(() => {
    if (onReturnParam) {
      const params = new URLSearchParams(window.location.search)
      if (params.has(onReturnParam) && replacePath) {
        window.history.replaceState({}, '', replacePath)
      }
    }
    queueMicrotask(() => {
      void loadFn()
    })
  }, [loadFn, onReturnParam, replacePath])

  useEffect(() => {
    if (!awaitingReturnRef) return

    const refreshOnReturn = () => {
      if (document.visibilityState === 'visible' && awaitingReturnRef.current) {
        awaitingReturnRef.current = false
        void loadFn()
      }
    }

    window.addEventListener('focus', refreshOnReturn)
    document.addEventListener('visibilitychange', refreshOnReturn)
    return () => {
      window.removeEventListener('focus', refreshOnReturn)
      document.removeEventListener('visibilitychange', refreshOnReturn)
    }
  }, [loadFn, awaitingReturnRef])
}
