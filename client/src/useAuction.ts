import { useCallback, useEffect, useRef, useState } from 'react'
import { countdown, endpoint, type ClockSync, type Snapshot } from './auction'

type View = Snapshot & { sync: ClockSync }

export function useAuction() {
  const [view, setView] = useState<View>()
  const [failed, setFailed] = useState(false)
  const [connected, setConnected] = useState(false)
  const current = useRef<AbortController>()
  const [now, setNow] = useState(() => performance.now())

  // SSE, focus, and POST can all request a refresh. Only the latest response wins.
  const refresh = useCallback(async () => {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    const timeout = window.setTimeout(() => controller.abort(), 8000)
    try {
      const response = await fetch(endpoint, { signal: controller.signal, cache: 'no-store' })
      if (!response.ok) throw new Error('Auction unavailable')
      const data: Snapshot = await response.json()
      if (controller !== current.current) return
      const remaining = Date.parse(data.auction.ends_at) - Date.parse(data.server_time)
      const received = performance.now()
      setNow(received)
      setView({ ...data, sync: { remaining, received } })
      setFailed(false)
    } catch {
      if (controller === current.current) setFailed(true)
    } finally {
      clearTimeout(timeout)
    }
  }, [])

  useEffect(() => {
    void refresh()
    let stream: EventSource
    let retry: number | undefined
    function connect() {
      stream = new EventSource(endpoint + '/events')
      stream.onopen = () => {
        setConnected(true)
        void refresh()
      }
      stream.onerror = () => {
        setConnected(false)
        // HTTP errors can close EventSource permanently. Network drops retry natively.
        if (stream.readyState === EventSource.CLOSED) {
          retry = window.setTimeout(connect, 2500)
        }
      }
      stream.addEventListener('auction_changed', refresh)
    }
    connect()
    const fallback = window.setInterval(refresh, 15_000)
    window.addEventListener('focus', refresh)
    return () => {
      clearTimeout(retry)
      stream.onerror = null
      stream.onopen = null
      stream.removeEventListener('auction_changed', refresh)
      stream.close()
      current.current?.abort()
      current.current = undefined
      window.removeEventListener('focus', refresh)
      clearInterval(fallback)
    }
  }, [refresh])

  useEffect(() => {
    if (!failed) return
    const retry = window.setInterval(refresh, 10_000)
    return () => clearInterval(retry)
  }, [failed, refresh])

  // A new ACTIVE snapshot always re-arms expiry, even if ends_at did not change.
  useEffect(() => {
    if (!view || view.auction.status === 'ENDED') return
    const tick = window.setInterval(() => setNow(performance.now()), 100)
    const deadline = view.sync.received + view.sync.remaining
    const check = window.setTimeout(() => {
      setNow(performance.now())
      void refresh()
    }, Math.max(0, deadline - performance.now()) + 100)
    return () => {
      clearInterval(tick)
      clearTimeout(check)
    }
  }, [view, refresh])

  return { view, timer: view && countdown(view.sync, now), failed, connected, refresh }
}
