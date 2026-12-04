import React, { useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import LanguageToggle from '@/components/LanguageToggle';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/hooks/useAuth';
import { ShieldCheck, User, Lock } from 'lucide-react';

export default function LoginPage() {
  const { t } = useLanguage();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const navigate = useNavigate();
  const { login } = useAuth();

  const handleLogin = (e) => {
    e.preventDefault();
    // Simulate login
    const user = { id: '1', name: email.split('@')[0] || 'User', email, role: 'analyst' };
    login(user);
    navigate('/soc-overview');
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#080D18] p-4 relative">
      <LanguageToggle className="absolute top-4 end-4" />
      <div className="max-w-md w-full bg-[#111C2E] rounded-2xl shadow-xl p-8 border border-[#1E2A3E]">
        <div className="text-center mb-8">
          <ShieldCheck className="mx-auto h-12 w-12 text-[#3B82F6] mb-2" />
          <h2 className="text-2xl font-bold text-[#F8FAFC]">{t('تسجيل الدخول')}</h2>
          <p className="text-[#94A3B8] mt-2">SentinelX SOC Platform</p>
        </div>

        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-[#F8FAFC] mb-1">
              {t('البريد الإلكتروني')}
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full px-4 py-2 bg-[#080D18] text-white border border-[#1E2A3E] rounded-lg focus:ring-2 focus:ring-[#3B82F6] focus:outline-none transition-all"
              placeholder="admin@sentinelx.ai"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-[#F8FAFC] mb-1">
              {t('كلمة المرور')}
            </label>
            <div className="relative">
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-4 py-2 bg-[#080D18] text-white border border-[#1E2A3E] rounded-lg focus:ring-2 focus:ring-[#3B82F6] focus:outline-none transition-all pe-10"
                placeholder="••••••••"
              />
              <Lock className="absolute end-3 top-1/2 -translate-y-1/2 h-5 w-5 text-[#94A3B8]" />
            </div>
          </div>

          <button
            type="submit"
            className="w-full bg-[#3B82F6] text-white py-2 rounded-lg font-medium hover:bg-opacity-90 transition-colors flex items-center justify-center gap-2"
          >
            <User className="h-5 w-5" /> {t('دخول')}
          </button>

          <div className="text-center text-sm text-[#94A3B8]">
            {t('عرض تجريبي - يمكن استخدام أي بيانات للتسجيل')}
          </div>
        </form>
      </div>
    </div>
  );
}