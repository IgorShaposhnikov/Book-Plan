export type BookingTone = 'ok' | 'wait' | 'sent'

export interface Booking {
  id: string
  title: string
  meta: string
  status: string
  tone: BookingTone
}

export interface NavLink {
  label: string
  href: string
}

export interface Category {
  id: string
  label: string
  title: string
  text: string
}

export interface FeaturedCategory {
  label: string
  title: string[]
  text: string[]
}

export interface BookingStep {
  id: string
  label: string
  title: string
  text: string
}

export interface ProviderStep {
  id: string
  num: string
  title: string
  text: string
}

export interface EventPlan {
  eyebrow: string
  title: string[]
  text: string
  planLabel: string
  planTitle: string
  planItems: string[]
  planNote: string
}
