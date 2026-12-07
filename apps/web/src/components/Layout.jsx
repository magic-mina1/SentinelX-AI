import React from 'react';
import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import Header from './Header';

export default function Layout({ user }) {
  const [collapsed, setCollapsed] = React.useState(false);

  return (
    <div className="min-h-screen bg-[#050B0F] text-white">
      <Sidebar collapsed={collapsed} user={user} setCollapsed={setCollapsed} />
      <div className={`flex flex-col transition-all duration-300 ${
        collapsed ? 'md:ms-0' : 'md:ms-64'
      }`}>
        <Header user={user} onMenuClick={() => setCollapsed(!collapsed)} />
        <main className="flex-1 p-6 md:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}