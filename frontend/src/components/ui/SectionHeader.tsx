import type { ReactNode } from 'react'
import './SectionHeader.css'

export interface SectionHeaderProps {
  eyebrow: string
  title: ReactNode
  lead?: string
}

export default function SectionHeader({ eyebrow, title, lead }: SectionHeaderProps) {
  return (
    <div className="section__head">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h2>{title}</h2>
      </div>
      {lead && <p className="section__lead">{lead}</p>}
    </div>
  )
}
