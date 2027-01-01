import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { api, errorMessage } from '../api/client'

export const DateContext = createContext(null)

// selected = null means "the latest simulated day".
export function DateProvider({ children }) {
  const [info, setInfo] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    let cancelled = false
    api
      .get('/dates')
      .then((r) => {
        if (!cancelled) setInfo(r.data)
      })
      .catch((e) => {
        if (!cancelled) setError(errorMessage(e))
      })
    return () => {
      cancelled = true
    }
  }, [])

  const value = useMemo(
    () => ({
      info,
      error,
      selected,
      setSelected,
      params: selected ? { date: selected } : {},
      effectiveDate: selected || info?.latest_date || null,
    }),
    [info, error, selected],
  )
  return <DateContext.Provider value={value}>{children}</DateContext.Provider>
}

export function useDate() {
  const ctx = useContext(DateContext)
  if (!ctx) throw new Error('useDate must be used inside DateProvider')
  return ctx
}
