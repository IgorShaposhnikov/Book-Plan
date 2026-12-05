import BookingsSection from '../components/sections/BookingsSection'
import CategoriesSection from '../components/sections/CategoriesSection'
import CtaSection from '../components/sections/CtaSection'
import EventsSection from '../components/sections/EventsSection'
import FAQSection from '../components/sections/FAQSection'
import HeroSection from '../components/sections/HeroSection'
import HowItWorksSection from '../components/sections/HowItWorksSection'
import ProvidersSection from '../components/sections/ProvidersSection'

export default function HomePage() {
  return (
    <>
      <HeroSection />
      <CategoriesSection />
      <HowItWorksSection />
      <BookingsSection />
      <EventsSection />
      <ProvidersSection />
      <CtaSection />
      <FAQSection />
    </>
  )
}
