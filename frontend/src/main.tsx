import { StrictMode, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import { Layout } from './components/Layout'
import { ToastProvider } from './components/Toast'
const DashboardPage = lazy(() => import('./pages/Dashboard'))
const TesterPage = lazy(() => import('./pages/Tester'))
const LabPage = lazy(() => import('./pages/Lab'))
const VulnerabilitiesPage = lazy(() => import('./pages/Vulnerabilities'))
const ReportsPage = lazy(() => import('./pages/Reports'))
const HistoryPage = lazy(() => import('./pages/History'))
const SettingsPage = lazy(() => import('./pages/Settings'))
import NotFound from './pages/NotFound'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<DashboardPage />} />
            <Route path="tester" element={<TesterPage />} />
            <Route path="lab" element={<LabPage />} />
            <Route path="vulnerabilities" element={<VulnerabilitiesPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="history" element={<HistoryPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  </StrictMode>,
)
