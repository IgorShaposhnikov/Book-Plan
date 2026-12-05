import type { ReactNode } from 'react'
import type { BookingTone } from '../../types'
import './StatusPill.css'

export interface StatusPillProps {
  tone?: BookingTone
  children: ReactNode
}

export default function StatusPill({ tone = 'sent', children }: StatusPillProps) {
  return <span className={`pill pill--${tone}`}>{children}</span>
}
