import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { MapModalProvider } from './features/map-intelligence'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MapModalProvider>
      <App />
    </MapModalProvider>
  </StrictMode>,
)
