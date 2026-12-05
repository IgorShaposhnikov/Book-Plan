import type { Booking } from '../types'

export const BOOKINGS: Booking[] = [
  {
    id: 'conference-hall',
    title: 'Конференц-зал',
    meta: '12 ноября · 10:00–13:00',
    status: 'Подтверждено',
    tone: 'ok',
  },
  {
    id: 'photographer',
    title: 'Фотограф',
    meta: '15 ноября · съёмка 2 часа',
    status: 'Ожидает ответа',
    tone: 'wait',
  },
  {
    id: 'restaurant-table',
    title: 'Столик в ресторане',
    meta: '20 ноября · 19:00 · 4 гостя',
    status: 'Запрос отправлен',
    tone: 'sent',
  },
]

export const BOOKINGS_PREVIEW_NOTE = 'Ресурс, дата и статус — в карточке бронирования'
