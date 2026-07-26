import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { MapModalProvider } from './features/map-intelligence'
import { ErrorBoundary } from './ErrorBoundary.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary>
      <MapModalProvider>
        <App />
      </MapModalProvider>
    </ErrorBoundary>
  </StrictMode>,
)
