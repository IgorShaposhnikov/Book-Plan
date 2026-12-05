import Footer from './components/layout/Footer'
import Header from './components/layout/Header'
import HomePage from './pages/HomePage'

export default function App() {
  return (
    <div className="page" id="top">
      <Header />

      <main>
        <HomePage />
      </main>

      <Footer />
    </div>
  )
}
