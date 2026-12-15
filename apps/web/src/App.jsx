import React from 'react';
import { Routes, Route, Navigate, Outlet } from 'react-router-dom';
import LoginPage from './pages/LoginPage';
import SOCOverview from './pages/SOCOverview';
import LiveEvents from './pages/LiveEvents';
import IncidentCenter from './pages/IncidentCenter';
import InvestigationRoom from './pages/InvestigationRoom';
import AttackTimeline from './pages/AttackTimeline';
import ResponseCenter from './pages/ResponseCenter';
import AutomationCenter from './pages/AutomationCenter';
import AgentsInfrastructure from './pages/AgentsInfrastructure';
import ReportsAnalytics from './pages/ReportsAnalytics';
import Settings from './pages/Settings';
import NotificationsCenter from './pages/NotificationsCenter';
import MasAnalysis from './pages/MasAnalysis';
import { AuthProvider } from './context/AuthContext';
import { useAuth } from './hooks/useAuth';
import { ThemeProvider } from './context/ThemeContext';
import Layout from './components/Layout';
import { LanguageProvider } from './i18n/LanguageContext';

function AppContent() {
  const { user, isAuthenticated, isLoading, logout } = useAuth();
  if (isLoading) return null;

  const Protected = () => (isAuthenticated ? <Outlet /> : <Navigate to="/login" replace />);
  const Logout = () => {
    React.useEffect(() => { logout(); }, []);
    return <Navigate to="/login" replace />;
  };

  return (
    <Routes>
      <Route path="/login" element={isAuthenticated ? <Navigate to="/soc-overview" replace /> : <LoginPage />} />
      <Route path="/" element={isAuthenticated ? <Navigate to="/soc-overview" replace /> : <Navigate to="/login" replace />} />
      <Route element={<Protected />}>
      <Route element={<Layout user={user} />}>
        <Route path="/soc-overview" element={<SOCOverview />} />
        <Route path="/live-events" element={<LiveEvents />} />
        <Route path="/incident-center" element={<IncidentCenter />} />
        <Route path="/investigation-room" element={<InvestigationRoom />} />
        <Route path="/mas" element={<MasAnalysis />} />
        <Route path="/notifications" element={<NotificationsCenter />} />
        <Route path="/attack-timeline" element={<AttackTimeline />} />
        <Route path="/response-center" element={<ResponseCenter />} />
        <Route path="/automation-center" element={<AutomationCenter />} />
        <Route path="/agents-infrastructure" element={<AgentsInfrastructure />} />
        <Route path="/reports" element={<ReportsAnalytics />} />
        <Route path="/settings" element={<Settings />} />
      </Route>
      </Route>
      <Route path="/logout" element={<Logout />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <LanguageProvider>
      <ThemeProvider>
        <AuthProvider>
          <AppContent />
        </AuthProvider>
      </ThemeProvider>
    </LanguageProvider>
  );
}