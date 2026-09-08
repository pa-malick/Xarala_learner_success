import { useEffect, useState } from 'react'
import { Outlet } from 'react-router-dom'
import PageContainer from './PageContainer'
import Sidebar from './Sidebar'
import Topbar from './Topbar'

export default function AppLayout() {
  const [isNavigationOpen, setNavigationOpen] = useState(false)

  useEffect(() => {
    const closeOnEscape = (event) => { if (event.key === 'Escape') setNavigationOpen(false) }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [])

  return (
    <div className="app-layout">
      <Sidebar isOpen={isNavigationOpen} onClose={() => setNavigationOpen(false)} />
      <button className={`app-layout__backdrop${isNavigationOpen ? ' app-layout__backdrop--visible' : ''}`} type="button" onClick={() => setNavigationOpen(false)} aria-label="Fermer le menu de navigation" tabIndex={isNavigationOpen ? 0 : -1} />
      <div className="app-layout__content">
        <Topbar isNavigationOpen={isNavigationOpen} onOpenNavigation={() => setNavigationOpen(true)} />
        <PageContainer><Outlet /></PageContainer>
      </div>
    </div>
  )
}
