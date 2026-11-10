import type { ReactNode } from 'react'
import logo from '../assets/mark_white.png'
import { Icon } from './Icon'

export type WorkspaceView = 'consultations' | 'reviews' | 'clinical'

export function AppShell({ view, onNavigate, reviewCount, connected, offline, search, setSearch, refresh, disabled, children }: {
  view: WorkspaceView; onNavigate: (view: WorkspaceView) => void;
  reviewCount: number; connected: boolean; offline: boolean; search: string; setSearch: (value: string) => void;
  refresh: () => void; disabled: boolean; children: ReactNode
}) {
  return <div className="app">
    <aside className="side">
      <div className="glow" />
      <div className="brand"><img src={logo} alt="PulsePak symbol" /><span>PulsePak</span></div>
      <nav className="nav" aria-label="Workspace">
        <button className={view === 'consultations' ? 'on' : ''} aria-current={view === 'consultations' ? 'page' : undefined}
          disabled={disabled} onClick={() => onNavigate('consultations')}><Icon name="mic" />Consultations</button>
        <button className={view === 'reviews' ? 'on' : ''} aria-current={view === 'reviews' ? 'page' : undefined}
          disabled={disabled} onClick={() => onNavigate('reviews')}><Icon name="clipboard" />Reviews
          {!!reviewCount && <span className="cnt">{reviewCount}</span>}</button>
        <button className={view === 'clinical' ? 'on' : ''} aria-current={view === 'clinical' ? 'page' : undefined}
          disabled={disabled} onClick={() => onNavigate('clinical')}><Icon name="file" />Clinical draft</button>
      </nav>
      <div className="user"><div className="av"><Icon name="user" size={20} /></div>
        <div><b>Doctor workspace</b><small>Local prototype</small></div></div>
    </aside>
    <main className="main">
      <header className="top">
        <label className="search"><Icon name="search" size={18} color="#64748B" />
          <input aria-label="Search recordings" placeholder="Search recordings by file name" value={search}
            onChange={event => setSearch(event.target.value)} /></label>
        <div className="sp" />
        <span className={`connection ${offline ? 'offline' : connected ? 'connected' : 'unavailable'}`}>
          <span />{offline ? 'Offline' : connected ? 'Connected' : 'Backend unavailable'}</span>
        <button className="iconbtn" onClick={refresh} aria-label="Refresh workspace" title="Refresh workspace"><Icon name="rotate" size={18} color="#475569" /></button>
      </header>
      <div className="content">{children}</div>
    </main>
  </div>
}
