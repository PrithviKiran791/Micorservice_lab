import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import { PageLoader } from './States'

const SHOW_MS = 500

/**
 * Shows the AegisFlow loading page over the screen for a moment whenever the route (path) changes.
 * The new page mounts underneath at the same time, so its data starts loading immediately.
 * Query-string or hash changes (filters, tabs) do not trigger it.
 */
export function RouteLoader() {
  const { pathname } = useLocation()
  const first = useRef(true)
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    setVisible(true)
    const timer = window.setTimeout(() => setVisible(false), SHOW_MS)
    return () => window.clearTimeout(timer)
  }, [pathname])

  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          key="route-loader"
          className="fixed inset-0 z-[100] flex items-center justify-center bg-night"
          initial={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
        >
          <PageLoader />
        </motion.div>
      )}
    </AnimatePresence>
  )
}
