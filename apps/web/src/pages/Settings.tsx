import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { useTheme } from '@/context/ThemeContext';
import { useAuth } from '@/hooks/useAuth';
import { api } from '@/services/api';
import type {
  AdminUser,
  ApiTokenInfo,
  AuditLogItem,
  NotificationPreferences,
  SessionInfo,
  UserRole,
} from '@/types/api';
import {
  Settings as SettingsIcon,
  User,
  ShieldCheck,
  Bell,
  FileText,
  Monitor,
  Moon,
  Sun,
  Download,
  KeyRound,
  Laptop,
  Trash2,
  Plus,
  Copy,
  Check,
  History,
  RefreshCw,
  Save,
  Send,
  Users,
} from 'lucide-react';

type TabId = 'profile' | 'security' | 'notifications' | 'permissions' | 'audit';

interface Feedback {
  kind: 'ok' | 'error';
  text: string;
}

const inputClass =
  'w-full py-2 px-3 bg-canvas border border-line rounded-xl text-sm text-content placeholder:text-dim focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent transition-colors';
const btnPrimary =
  'inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-sm font-medium bg-accent-strong text-white hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-opacity';
const btnGhost =
  'inline-flex items-center justify-center gap-2 px-3 py-2 rounded-xl text-sm font-medium border border-line text-muted hover:text-content hover:bg-line/50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors';
const btnDanger =
  'inline-flex items-center justify-center gap-2 px-3 py-2 rounded-xl text-sm font-medium bg-danger/10 text-danger border border-danger/30 hover:bg-danger/20 disabled:opacity-50 disabled:cursor-not-allowed transition-colors';

function FeedbackMessage({ feedback }: { feedback: Feedback | null }) {
  if (!feedback) return null;
  return (
    <div
      role={feedback.kind === 'error' ? 'alert' : 'status'}
      aria-live="polite"
      className={`rounded-xl border px-4 py-2.5 text-sm ${
        feedback.kind === 'error'
          ? 'border-danger/40 bg-danger/10 text-danger'
          : 'border-success/40 bg-success/10 text-success'
      }`}
    >
      {feedback.text}
    </div>
  );
}

export default function Settings() {
  const { lang } = useLanguage();
  const { theme, setTheme } = useTheme();
  const { user, refreshUser } = useAuth();
  const L = useCallback((ar: string, en: string) => (lang === 'en' ? en : ar), [lang]);
  const errMsg = (err: unknown, fallbackAr: string, fallbackEn: string) =>
    err instanceof Error && err.message ? err.message : L(fallbackAr, fallbackEn);

  const [activeTab, setActiveTab] = useState<TabId>('profile');
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  // Profile
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  useEffect(() => {
    if (user) {
      setFullName(user.full_name || user.name || '');
      setEmail(user.email || '');
    }
  }, [user]);

  // Password / sessions / tokens
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [tokens, setTokens] = useState<ApiTokenInfo[]>([]);
  const [tokensLoading, setTokensLoading] = useState(false);
  const [tokenName, setTokenName] = useState('');
  const [tokenExpiry, setTokenExpiry] = useState('30');
  const [newRawToken, setNewRawToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Notification preferences + test alert
  const [prefs, setPrefs] = useState<NotificationPreferences | null>(null);
  const [prefsLoading, setPrefsLoading] = useState(false);
  const [testSeverity, setTestSeverity] = useState('info');
  const [testResult, setTestResult] = useState<string | null>(null);

  // RBAC users
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [usersLoading, setUsersLoading] = useState(false);
  const [newUserEmail, setNewUserEmail] = useState('');
  const [newUserName, setNewUserName] = useState('');
  const [newUserPassword, setNewUserPassword] = useState('');
  const [newUserRole, setNewUserRole] = useState<UserRole>('viewer');

  // Audit log
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [auditTotal, setAuditTotal] = useState(0);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditAction, setAuditAction] = useState('');
  const [auditResource, setAuditResource] = useState('');
  const [auditOffset, setAuditOffset] = useState(0);
  const auditLimit = 25;

  const isAdmin = user?.role === 'admin';

  const tabs = useMemo(
    () =>
      [
        { id: 'profile' as TabId, ar: 'الملف الشخصي', en: 'Profile', icon: User, admin: false },
        { id: 'security' as TabId, ar: 'الأمان', en: 'Security', icon: FileText, admin: false },
        { id: 'notifications' as TabId, ar: 'الإشعارات', en: 'Notifications', icon: Bell, admin: false },
        { id: 'permissions' as TabId, ar: 'الصلاحيات (RBAC)', en: 'Permissions (RBAC)', icon: ShieldCheck, admin: true },
        { id: 'audit' as TabId, ar: 'سجل التدقيق', en: 'Audit Log', icon: History, admin: true },
      ].filter((tab) => !tab.admin || isAdmin),
    [isAdmin]
  );

  const loadSessions = useCallback(async () => {
    setSessionsLoading(true);
    try {
      setSessions((await api.listSessions()).items);
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تحميل الجلسات', 'Failed to load sessions') });
    } finally {
      setSessionsLoading(false);
    }
  }, []);

  const loadTokens = useCallback(async () => {
    setTokensLoading(true);
    try {
      setTokens((await api.listTokens()).items);
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تحميل الرموز', 'Failed to load API tokens') });
    } finally {
      setTokensLoading(false);
    }
  }, []);

  const loadPrefs = useCallback(async () => {
    setPrefsLoading(true);
    try {
      setPrefs(await api.getNotificationPreferences());
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تحميل تفضيلات الإشعارات', 'Failed to load notification preferences') });
    } finally {
      setPrefsLoading(false);
    }
  }, []);

  const loadUsers = useCallback(async () => {
    setUsersLoading(true);
    try {
      setUsers((await api.listUsers()).items);
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تحميل المستخدمين', 'Failed to load users') });
    } finally {
      setUsersLoading(false);
    }
  }, []);

  const loadAudit = useCallback(async (offset: number, actionFilter: string, resourceFilter: string) => {
    setAuditLoading(true);
    try {
      const qs = new URLSearchParams({ limit: String(auditLimit), offset: String(offset) });
      if (actionFilter.trim()) qs.set('action', actionFilter.trim());
      if (resourceFilter.trim()) qs.set('resource_type', resourceFilter.trim());
      const res = await api.listAuditLogs(`?${qs.toString()}`);
      setAuditLogs(res.items);
      setAuditTotal(res.total);
      setAuditOffset(res.offset);
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تحميل سجل التدقيق', 'Failed to load audit logs') });
    } finally {
      setAuditLoading(false);
    }
  }, []);

  useEffect(() => {
    setFeedback(null);
    if (activeTab === 'security') {
      void loadSessions();
      void loadTokens();
    } else if (activeTab === 'notifications') {
      void loadPrefs();
    } else if (activeTab === 'permissions' && isAdmin) {
      void loadUsers();
    } else if (activeTab === 'audit' && isAdmin) {
      void loadAudit(0, auditAction, auditResource);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, isAdmin]);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setBusy('profile');
    try {
      const updated = await api.updateProfile({
        full_name: fullName.trim(),
        email: email.trim(),
      });
      await refreshUser();
      setFullName(updated.full_name);
      setEmail(updated.email);
      setFeedback({ kind: 'ok', text: L('تم تحديث الملف الشخصي', 'Profile updated') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تحديث الملف الشخصي', 'Failed to update profile') });
    } finally {
      setBusy(null);
    }
  }

  async function exportAccount() {
    setFeedback(null);
    setBusy('export');
    try {
      const data = await api.exportAccount();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `sentinelx-account-${data.user?.email || 'export'}.json`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setFeedback({ kind: 'ok', text: L('تم تنزيل نسخة الحساب (بدون أسرار)', 'Account export downloaded (no secrets)') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تصدير الحساب', 'Failed to export account') });
    } finally {
      setBusy(null);
    }
  }

  async function changePassword(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    if (newPassword.length < 12) {
      setFeedback({ kind: 'error', text: L('كلمة المرور الجديدة يجب أن تكون 12 حرفًا على الأقل', 'New password must be at least 12 characters') });
      return;
    }
    if (newPassword !== confirmPassword) {
      setFeedback({ kind: 'error', text: L('تأكيد كلمة المرور غير مطابق', 'Password confirmation does not match') });
      return;
    }
    setBusy('password');
    try {
      await api.changePassword({ current_password: currentPassword, new_password: newPassword });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setFeedback({ kind: 'ok', text: L('تم تغيير كلمة المرور وإلغاء الجلسات الأخرى', 'Password changed and other sessions revoked') });
      await loadSessions();
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تغيير كلمة المرور', 'Failed to change password') });
    } finally {
      setBusy(null);
    }
  }

  async function revokeSession(id: string) {
    setFeedback(null);
    setBusy(`session-${id}`);
    try {
      await api.revokeSession(id);
      await loadSessions();
      setFeedback({ kind: 'ok', text: L('تم إلغاء الجلسة', 'Session revoked') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر إلغاء الجلسة', 'Failed to revoke session') });
    } finally {
      setBusy(null);
    }
  }

  async function revokeOthers() {
    setFeedback(null);
    setBusy('revoke-others');
    try {
      const res = await api.revokeOtherSessions();
      await loadSessions();
      setFeedback({ kind: 'ok', text: L(`تم إلغاء ${res.revoked} جلسة أخرى`, `${res.revoked} other session(s) revoked`) });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر إلغاء الجلسات الأخرى', 'Failed to revoke other sessions') });
    } finally {
      setBusy(null);
    }
  }

  async function createToken(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setNewRawToken(null);
    setCopied(false);
    setBusy('token-create');
    try {
      const expiry = Number(tokenExpiry);
      const created = await api.createToken({
        name: tokenName.trim(),
        expires_in_days: Number.isFinite(expiry) && expiry > 0 ? expiry : null,
      });
      setNewRawToken(created.token);
      setTokenName('');
      await loadTokens();
      setFeedback({ kind: 'ok', text: L('تم إنشاء الرمز. انسخه الآن لأنه لن يظهر مرة أخرى.', 'Token created. Copy it now — it will not be shown again.') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر إنشاء الرمز', 'Failed to create token') });
    } finally {
      setBusy(null);
    }
  }

  async function revokeToken(id: string) {
    setFeedback(null);
    setBusy(`token-${id}`);
    try {
      await api.revokeToken(id);
      await loadTokens();
      setFeedback({ kind: 'ok', text: L('تم إلغاء الرمز', 'Token revoked') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر إلغاء الرمز', 'Failed to revoke token') });
    } finally {
      setBusy(null);
    }
  }

  async function copyRawToken() {
    if (!newRawToken) return;
    try {
      await navigator.clipboard.writeText(newRawToken);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setFeedback({ kind: 'error', text: L('تعذر النسخ؛ انسخ الرمز يدويًا', 'Copy failed; copy the token manually') });
    }
  }

  async function savePrefs(e: React.FormEvent) {
    e.preventDefault();
    if (!prefs) return;
    setFeedback(null);
    setBusy('prefs');
    try {
      const updated = await api.updateNotificationPreferences({
        in_app_enabled: prefs.in_app_enabled,
        incident_alerts: prefs.incident_alerts,
        approval_alerts: prefs.approval_alerts,
        report_ready: prefs.report_ready,
      });
      setPrefs(updated);
      setFeedback({ kind: 'ok', text: L('تم حفظ تفضيلات الإشعارات', 'Notification preferences saved') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر حفظ التفضيلات', 'Failed to save preferences') });
    } finally {
      setBusy(null);
    }
  }

  async function sendTestAlert(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setTestResult(null);
    setBusy('test-alert');
    try {
      const res = await api.sendTestAlert({ severity: testSeverity });
      setTestResult(
        L(
          `تم إنشاء إشعار تجريبي. القنوات المخطط لها: ${res.channels.join('، ') || 'داخل التطبيق'}`,
          `Test notification created. Planned channels: ${res.channels.join(', ') || 'in-app'}`
        )
      );
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر إرسال التنبيه التجريبي', 'Failed to send test alert') });
    } finally {
      setBusy('test-alert');
      setBusy(null);
    }
  }

  async function createUser(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setBusy('user-create');
    try {
      await api.createUser({
        email: newUserEmail.trim(),
        full_name: newUserName.trim(),
        password: newUserPassword,
        role: newUserRole,
      });
      setNewUserEmail('');
      setNewUserName('');
      setNewUserPassword('');
      setNewUserRole('viewer');
      await loadUsers();
      setFeedback({ kind: 'ok', text: L('تم إنشاء المستخدم', 'User created') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر إنشاء المستخدم', 'Failed to create user') });
    } finally {
      setBusy(null);
    }
  }

  async function patchUser(id: string, patch: { role?: UserRole; is_active?: boolean }) {
    setFeedback(null);
    setBusy(`user-${id}`);
    try {
      await api.updateUser(id, patch);
      await loadUsers();
      setFeedback({ kind: 'ok', text: L('تم تحديث المستخدم', 'User updated') });
    } catch (err) {
      setFeedback({ kind: 'error', text: errMsg(err, 'تعذر تحديث المستخدم', 'Failed to update user') });
    } finally {
      setBusy(null);
    }
  }

  const hasPrevAudit = auditOffset > 0;
  const hasNextAudit = auditOffset + auditLimit < auditTotal;

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content flex items-center gap-2">
          <SettingsIcon className="w-6 h-6 text-accent" aria-hidden="true" />
          {L('الإعدادات', 'Settings')}
        </h1>
        <p className="text-muted text-sm">
          {L('إدارة الملف الشخصي والأمان والإشعارات والصلاحيات.', 'Manage profile, security, notifications and permissions.')}
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <aside className="lg:col-span-1 space-y-2" aria-label={L('أقسام الإعدادات', 'Settings sections')}>
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                aria-current={active ? 'page' : undefined}
                className={`w-full p-3 rounded-xl border transition-colors flex items-center gap-3 text-sm text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                  active
                    ? 'bg-accent/10 border-accent/40 text-accent font-semibold'
                    : 'bg-surface border-line text-muted hover:text-content hover:border-accent/40'
                }`}
              >
                <Icon className={`w-4 h-4 ${active ? 'text-accent' : 'text-dim'}`} aria-hidden="true" />
                <span>{L(tab.ar, tab.en)}</span>
              </button>
            );
          })}
        </aside>

        <div className="lg:col-span-3 card p-5 sm:p-6 glass rounded-2xl shadow-card space-y-5">
          <FeedbackMessage feedback={feedback} />

          {activeTab === 'profile' && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold text-content">{L('الملف الشخصي', 'Profile')}</h2>
                  <p className="text-dim text-sm">
                    {L('تحديث الاسم الكامل والبريد الإلكتروني.', 'Update your display name and email address.')}
                  </p>
                </div>
                <button type="button" onClick={() => void exportAccount()} disabled={busy === 'export'} className={btnGhost}>
                  <Download className="w-4 h-4" aria-hidden="true" />
                  {busy === 'export' ? L('جارٍ التصدير...', 'Exporting...') : L('تصدير بيانات الحساب', 'Export account data')}
                </button>
              </div>

              <form onSubmit={saveProfile} className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <label htmlFor="settings-full-name" className="text-sm font-medium text-content">
                      {L('الاسم الكامل', 'Full name')}
                    </label>
                    <input
                      id="settings-full-name"
                      className={inputClass}
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      required
                      minLength={2}
                      autoComplete="name"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label htmlFor="settings-email" className="text-sm font-medium text-content">
                      {L('البريد الإلكتروني', 'Email address')}
                    </label>
                    <input
                      id="settings-email"
                      type="email"
                      className={inputClass}
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                      autoComplete="email"
                    />
                  </div>
                </div>
                <button type="submit" disabled={busy === 'profile'} className={btnPrimary}>
                  <Save className="w-4 h-4" aria-hidden="true" />
                  {busy === 'profile' ? L('جارٍ الحفظ...', 'Saving...') : L('حفظ الملف الشخصي', 'Save profile')}
                </button>
              </form>

              <div className="border-t border-line pt-5 space-y-3">
                <div>
                  <h3 className="text-base font-semibold text-content flex items-center gap-2">
                    <Monitor className="w-4 h-4 text-accent" aria-hidden="true" />
                    {L('المظهر', 'Appearance')}
                  </h3>
                  <p className="text-xs text-dim">
                    {L('اختر بين الوضع الداكن والفاتح؛ يُحفظ الاختيار في المتصفح.', 'Choose dark or light mode; the choice is stored in the browser.')}
                  </p>
                </div>
                <div role="group" aria-label={L('وضع المظهر', 'Theme mode')} className="grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => setTheme('dark')}
                    aria-pressed={theme === 'dark'}
                    className={`flex items-center justify-center gap-2 px-4 py-3 rounded-xl border text-sm font-medium transition-colors ${
                      theme === 'dark' ? 'border-accent bg-accent/10 text-accent' : 'border-line text-muted hover:text-content'
                    }`}
                  >
                    <Moon className="w-4 h-4" aria-hidden="true" />
                    {L('الوضع الداكن', 'Dark mode')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setTheme('light')}
                    aria-pressed={theme === 'light'}
                    className={`flex items-center justify-center gap-2 px-4 py-3 rounded-xl border text-sm font-medium transition-colors ${
                      theme === 'light' ? 'border-accent bg-accent/10 text-accent' : 'border-line text-muted hover:text-content'
                    }`}
                  >
                    <Sun className="w-4 h-4" aria-hidden="true" />
                    {L('الوضع الفاتح', 'Light mode')}
                  </button>
                </div>
              </div>
            </>
          )}

          {activeTab === 'security' && (
            <>
              <div>
                <h2 className="text-xl font-bold text-content flex items-center gap-2">
                  <KeyRound className="w-5 h-5 text-accent" aria-hidden="true" />
                  {L('الأمان', 'Security')}
                </h2>
                <p className="text-dim text-sm">
                  {L('تغيير كلمة المرور وإدارة الجلسات ورموز API.', 'Change password, manage sessions and API tokens.')}
                </p>
              </div>

              <form onSubmit={changePassword} className="space-y-3 border border-line rounded-xl p-4 bg-canvas/40">
                <h3 className="text-sm font-semibold text-content">{L('تغيير كلمة المرور', 'Change password')}</h3>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <div className="space-y-1">
                    <label htmlFor="pw-current" className="text-xs font-medium text-muted">
                      {L('كلمة المرور الحالية', 'Current password')}
                    </label>
                    <input id="pw-current" type="password" className={inputClass} value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} required autoComplete="current-password" />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="pw-new" className="text-xs font-medium text-muted">
                      {L('كلمة المرور الجديدة (12+ حرفًا)', 'New password (12+ chars)')}
                    </label>
                    <input id="pw-new" type="password" className={inputClass} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required minLength={12} autoComplete="new-password" />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="pw-confirm" className="text-xs font-medium text-muted">
                      {L('تأكيد كلمة المرور', 'Confirm new password')}
                    </label>
                    <input id="pw-confirm" type="password" className={inputClass} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} required minLength={12} autoComplete="new-password" />
                  </div>
                </div>
                <button type="submit" disabled={busy === 'password'} className={btnPrimary}>
                  <Save className="w-4 h-4" aria-hidden="true" />
                  {busy === 'password' ? L('جارٍ التغيير...', 'Changing...') : L('تغيير كلمة المرور', 'Change password')}
                </button>
              </form>

              <div className="border border-line rounded-xl p-4 bg-canvas/40 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-content flex items-center gap-2">
                    <Laptop className="w-4 h-4 text-accent" aria-hidden="true" />
                    {L('جلسات تسجيل الدخول', 'Login sessions')}
                  </h3>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => void loadSessions()} className={btnGhost} disabled={sessionsLoading}>
                      <RefreshCw className={`w-4 h-4 ${sessionsLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
                      {L('تحديث', 'Refresh')}
                    </button>
                    <button type="button" onClick={() => void revokeOthers()} className={btnDanger} disabled={busy === 'revoke-others'}>
                      {L('إلغاء الجلسات الأخرى', 'Revoke other sessions')}
                    </button>
                  </div>
                </div>
                {sessions.length === 0 ? (
                  <p className="text-sm text-muted">{sessionsLoading ? L('جارٍ التحميل...', 'Loading...') : L('لا توجد جلسات', 'No sessions')}</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-start text-dim text-xs">
                          <th className="py-2 pe-3 text-start">{L('الحالة', 'State')}</th>
                          <th className="py-2 pe-3 text-start">IP</th>
                          <th className="py-2 pe-3 text-start">{L('بدأت', 'Issued')}</th>
                          <th className="py-2 pe-3 text-start">{L('تنتهي', 'Expires')}</th>
                          <th className="py-2 text-start">{L('إجراء', 'Action')}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {sessions.map((s) => (
                          <tr key={s.id} className="border-t border-line">
                            <td className="py-2 pe-3">
                              {s.revoked_at ? (
                                <span className="text-dim">{L('ملغاة', 'Revoked')}</span>
                              ) : s.current ? (
                                <span className="text-success font-medium">{L('الحالية', 'Current')}</span>
                              ) : (
                                <span className="text-accent">{L('نشطة', 'Active')}</span>
                              )}
                            </td>
                            <td className="py-2 pe-3 font-mono text-xs text-muted">{s.ip_address || '—'}</td>
                            <td className="py-2 pe-3 text-xs text-muted">{new Date(s.issued_at).toLocaleString()}</td>
                            <td className="py-2 pe-3 text-xs text-muted">{new Date(s.expires_at).toLocaleString()}</td>
                            <td className="py-2">
                              {!s.revoked_at && !s.current && (
                                <button type="button" onClick={() => void revokeSession(s.id)} disabled={busy === `session-${s.id}`} className={btnDanger}>
                                  {L('إلغاء', 'Revoke')}
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="border border-line rounded-xl p-4 bg-canvas/40 space-y-3">
                <h3 className="text-sm font-semibold text-content">{L('رموز API الشخصية', 'Personal API tokens')}</h3>
                <form onSubmit={createToken} className="flex flex-wrap items-end gap-2">
                  <div className="flex-1 min-w-[160px] space-y-1">
                    <label htmlFor="token-name" className="text-xs font-medium text-muted">
                      {L('اسم الرمز', 'Token name')}
                    </label>
                    <input id="token-name" className={inputClass} value={tokenName} onChange={(e) => setTokenName(e.target.value)} required maxLength={100} />
                  </div>
                  <div className="w-36 space-y-1">
                    <label htmlFor="token-expiry" className="text-xs font-medium text-muted">
                      {L('الصلاحية (أيام)', 'Expiry (days)')}
                    </label>
                    <input id="token-expiry" type="number" min={1} max={365} className={inputClass} value={tokenExpiry} onChange={(e) => setTokenExpiry(e.target.value)} />
                  </div>
                  <button type="submit" disabled={busy === 'token-create'} className={btnPrimary}>
                    <Plus className="w-4 h-4" aria-hidden="true" />
                    {L('إنشاء رمز', 'Create token')}
                  </button>
                </form>

                {newRawToken && (
                  <div role="status" className="rounded-xl border border-warning/40 bg-warning/10 p-3 space-y-2">
                    <p className="text-xs font-semibold text-warning">
                      {L('انسخ هذا الرمز الآن — لن يُعرض مرة أخرى:', 'Copy this token now — it will not be shown again:')}
                    </p>
                    <div className="flex items-center gap-2">
                      <code className="flex-1 min-w-0 break-all text-xs font-mono bg-canvas rounded-lg px-3 py-2 text-content border border-line">
                        {newRawToken}
                      </code>
                      <button type="button" onClick={() => void copyRawToken()} className={btnGhost} aria-label={L('نسخ الرمز', 'Copy token')}>
                        {copied ? <Check className="w-4 h-4 text-success" aria-hidden="true" /> : <Copy className="w-4 h-4" aria-hidden="true" />}
                        {copied ? L('تم النسخ', 'Copied') : L('نسخ', 'Copy')}
                      </button>
                    </div>
                  </div>
                )}

                {tokens.length === 0 ? (
                  <p className="text-sm text-muted">{tokensLoading ? L('جارٍ التحميل...', 'Loading...') : L('لا توجد رموز بعد', 'No tokens yet')}</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-dim text-xs">
                          <th className="py-2 pe-3 text-start">{L('الاسم', 'Name')}</th>
                          <th className="py-2 pe-3 text-start">{L('البادئة', 'Prefix')}</th>
                          <th className="py-2 pe-3 text-start">{L('أُنشئ', 'Created')}</th>
                          <th className="py-2 pe-3 text-start">{L('آخر استخدام', 'Last used')}</th>
                          <th className="py-2 pe-3 text-start">{L('الحالة', 'State')}</th>
                          <th className="py-2 text-start">{L('إجراء', 'Action')}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {tokens.map((tok) => (
                          <tr key={tok.id} className="border-t border-line">
                            <td className="py-2 pe-3 text-content">{tok.name}</td>
                            <td className="py-2 pe-3 font-mono text-xs text-muted">{tok.prefix}…</td>
                            <td className="py-2 pe-3 text-xs text-muted">{new Date(tok.created_at).toLocaleDateString()}</td>
                            <td className="py-2 pe-3 text-xs text-muted">{tok.last_used_at ? new Date(tok.last_used_at).toLocaleString() : '—'}</td>
                            <td className="py-2 pe-3 text-xs">
                              {tok.revoked_at ? <span className="text-dim">{L('ملغى', 'Revoked')}</span> : <span className="text-success">{L('نشط', 'Active')}</span>}
                            </td>
                            <td className="py-2">
                              {!tok.revoked_at && (
                                <button type="button" onClick={() => void revokeToken(tok.id)} disabled={busy === `token-${tok.id}`} className={btnDanger}>
                                  <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                                  {L('إلغاء', 'Revoke')}
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          )}

          {activeTab === 'notifications' && (
            <>
              <div>
                <h2 className="text-xl font-bold text-content flex items-center gap-2">
                  <Bell className="w-5 h-5 text-accent" aria-hidden="true" />
                  {L('تفضيلات الإشعارات', 'Notification preferences')}
                </h2>
                <p className="text-dim text-sm">
                  {L('تحكم في الإشعارات داخل التطبيق وأنواع التنبيهات.', 'Control in-app notifications and alert categories.')}
                </p>
              </div>

              {prefsLoading && !prefs ? (
                <p className="text-sm text-muted">{L('جارٍ تحميل التفضيلات...', 'Loading preferences...')}</p>
              ) : prefs ? (
                <form onSubmit={savePrefs} className="space-y-3">
                  {(
                    [
                      ['in_app_enabled', 'الإشعارات داخل التطبيق', 'In-app notifications', 'تمكين أو تعطيل كل الإشعارات داخل المنصة'],
                      ['incident_alerts', 'تنبيهات الحوادث', 'Incident alerts', 'إشعار عند إنشاء حادث أو تصعيده'],
                      ['approval_alerts', 'تنبيهات الموافقات', 'Approval alerts', 'إشعار عند الحاجة إلى موافقة بشرية'],
                      ['report_ready', 'جاهزية التقارير', 'Report ready alerts', 'إشعار عند اكتمال إنشاء تقرير'],
                    ] as const
                  ).map(([key, ar, en, descAr]) => (
                    <label
                      key={key}
                      className="flex items-center justify-between gap-4 p-3.5 bg-canvas/50 rounded-xl border border-line cursor-pointer"
                    >
                      <span>
                        <span className="block text-sm font-medium text-content">{L(ar, en)}</span>
                        <span className="block text-xs text-dim">{descAr}</span>
                      </span>
                      <input
                        type="checkbox"
                        className="custom-checkbox"
                        checked={Boolean(prefs[key])}
                        onChange={(e) => setPrefs({ ...prefs, [key]: e.target.checked })}
                      />
                    </label>
                  ))}
                  <div className="flex flex-wrap gap-3">
                    <button type="submit" disabled={busy === 'prefs'} className={btnPrimary}>
                      <Save className="w-4 h-4" aria-hidden="true" />
                      {busy === 'prefs' ? L('جارٍ الحفظ...', 'Saving...') : L('حفظ التفضيلات', 'Save preferences')}
                    </button>
                  </div>
                </form>
              ) : (
                <button type="button" onClick={() => void loadPrefs()} className={btnGhost}>
                  {L('إعادة المحاولة', 'Retry')}
                </button>
              )}

              <form onSubmit={sendTestAlert} className="border-t border-line pt-5 space-y-3">
                <h3 className="text-sm font-semibold text-content">{L('إرسال تنبيه تجريبي', 'Send a test alert')}</h3>
                <div className="flex flex-wrap items-end gap-3">
                  <div className="space-y-1">
                    <label htmlFor="test-severity" className="text-xs font-medium text-muted">
                      {L('مستوى الخطورة', 'Severity')}
                    </label>
                    <select id="test-severity" className={inputClass} value={testSeverity} onChange={(e) => setTestSeverity(e.target.value)}>
                      <option value="info">info</option>
                      <option value="low">low</option>
                      <option value="medium">medium</option>
                      <option value="high">high</option>
                      <option value="critical">critical</option>
                    </select>
                  </div>
                  <button type="submit" disabled={busy === 'test-alert'} className={btnPrimary}>
                    <Send className="w-4 h-4" aria-hidden="true" />
                    {busy === 'test-alert' ? L('جارٍ الإرسال...', 'Sending...') : L('إرسال التنبيه', 'Send test alert')}
                  </button>
                </div>
                {testResult && (
                  <p role="status" aria-live="polite" className="text-sm text-success">
                    {testResult}
                  </p>
                )}
              </form>
            </>
          )}

          {activeTab === 'permissions' && isAdmin && (
            <>
              <div>
                <h2 className="text-xl font-bold text-content flex items-center gap-2">
                  <Users className="w-5 h-5 text-accent" aria-hidden="true" />
                  {L('المستخدمون والصلاحيات (RBAC)', 'Users & permissions (RBAC)')}
                </h2>
                <p className="text-dim text-sm">
                  {L('إنشاء المستخدمين وتعديل الأدوار وتفعيل أو تعطيل الحسابات.', 'Create users, change roles and enable/disable accounts.')}
                </p>
              </div>

              <form onSubmit={createUser} className="border border-line rounded-xl p-4 bg-canvas/40 space-y-3">
                <h3 className="text-sm font-semibold text-content">{L('إضافة مستخدم جديد', 'Add a new user')}</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <input aria-label={L('الاسم الكامل', 'Full name')} className={inputClass} placeholder={L('الاسم الكامل', 'Full name')} value={newUserName} onChange={(e) => setNewUserName(e.target.value)} required minLength={2} />
                  <input aria-label={L('البريد الإلكتروني', 'Email')} type="email" className={inputClass} placeholder={L('البريد الإلكتروني', 'Email')} value={newUserEmail} onChange={(e) => setNewUserEmail(e.target.value)} required />
                  <input aria-label={L('كلمة المرور', 'Password')} type="password" className={inputClass} placeholder={L('كلمة المرور (12+ حرفًا)', 'Password (12+ chars)')} value={newUserPassword} onChange={(e) => setNewUserPassword(e.target.value)} required minLength={12} autoComplete="new-password" />
                  <select aria-label={L('الدور', 'Role')} className={inputClass} value={newUserRole} onChange={(e) => setNewUserRole(e.target.value as UserRole)}>
                    <option value="viewer">viewer</option>
                    <option value="analyst">analyst</option>
                    <option value="admin">admin</option>
                  </select>
                </div>
                <button type="submit" disabled={busy === 'user-create'} className={btnPrimary}>
                  <Plus className="w-4 h-4" aria-hidden="true" />
                  {L('إنشاء مستخدم', 'Create user')}
                </button>
              </form>

              <div className="border border-line rounded-xl p-4 bg-canvas/40 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-content">{L('المستخدمون', 'Users')}</h3>
                  <button type="button" onClick={() => void loadUsers()} disabled={usersLoading} className={btnGhost}>
                    <RefreshCw className={`w-4 h-4 ${usersLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
                    {L('تحديث', 'Refresh')}
                  </button>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-dim text-xs">
                        <th className="py-2 pe-3 text-start">{L('المستخدم', 'User')}</th>
                        <th className="py-2 pe-3 text-start">{L('الدور', 'Role')}</th>
                        <th className="py-2 pe-3 text-start">{L('الحالة', 'Active')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {users.map((u) => (
                        <tr key={u.id} className="border-t border-line">
                          <td className="py-2 pe-3">
                            <span className="block text-content">{u.full_name}</span>
                            <span className="block text-xs text-dim">{u.email}</span>
                          </td>
                          <td className="py-2 pe-3">
                            <select
                              aria-label={`${L('دور', 'Role')} ${u.email}`}
                              className="py-1.5 px-2 bg-canvas border border-line rounded-lg text-xs text-content focus:outline-none focus:border-accent"
                              value={u.role}
                              disabled={busy === `user-${u.id}`}
                              onChange={(e) => void patchUser(u.id, { role: e.target.value as UserRole })}
                            >
                              <option value="viewer">viewer</option>
                              <option value="analyst">analyst</option>
                              <option value="admin">admin</option>
                            </select>
                          </td>
                          <td className="py-2 pe-3">
                            <button
                              type="button"
                              disabled={busy === `user-${u.id}`}
                              onClick={() => void patchUser(u.id, { is_active: !u.is_active })}
                              aria-pressed={u.is_active}
                              className={u.is_active ? btnGhost : btnPrimary}
                            >
                              {u.is_active ? L('نشط', 'Active') : L('معطل', 'Disabled')}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {activeTab === 'audit' && isAdmin && (
            <>
              <div>
                <h2 className="text-xl font-bold text-content flex items-center gap-2">
                  <History className="w-5 h-5 text-accent" aria-hidden="true" />
                  {L('سجل التدقيق', 'Audit log')}
                </h2>
                <p className="text-dim text-sm">
                  {L('مراجعة الأحداث الأمنية والإدارية المسجلة.', 'Review recorded security and administrative events.')}
                </p>
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void loadAudit(0, auditAction, auditResource);
                }}
                className="flex flex-wrap items-end gap-3"
              >
                <div className="flex-1 min-w-[150px] space-y-1">
                  <label htmlFor="audit-action" className="text-xs font-medium text-muted">
                    {L('الإجراء', 'Action')}
                  </label>
                  <input id="audit-action" className={inputClass} value={auditAction} onChange={(e) => setAuditAction(e.target.value)} placeholder="settings.password_changed" />
                </div>
                <div className="flex-1 min-w-[150px] space-y-1">
                  <label htmlFor="audit-resource" className="text-xs font-medium text-muted">
                    {L('نوع المورد', 'Resource type')}
                  </label>
                  <input id="audit-resource" className={inputClass} value={auditResource} onChange={(e) => setAuditResource(e.target.value)} placeholder="user" />
                </div>
                <button type="submit" disabled={auditLoading} className={btnPrimary}>
                  <RefreshCw className={`w-4 h-4 ${auditLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
                  {L('تصفية', 'Filter')}
                </button>
              </form>
              <div className="overflow-x-auto border border-line rounded-xl bg-canvas/40">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-dim text-xs">
                      <th className="p-3 text-start">{L('الوقت', 'Time')}</th>
                      <th className="p-3 text-start">{L('الإجراء', 'Action')}</th>
                      <th className="p-3 text-start">{L('المورد', 'Resource')}</th>
                      <th className="p-3 text-start">IP</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditLogs.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="p-4 text-muted text-center">
                          {auditLoading ? L('جارٍ التحميل...', 'Loading...') : L('لا توجد سجلات', 'No audit records')}
                        </td>
                      </tr>
                    ) : (
                      auditLogs.map((log) => (
                        <tr key={log.id} className="border-t border-line">
                          <td className="p-3 text-xs text-muted whitespace-nowrap">{new Date(log.created_at).toLocaleString()}</td>
                          <td className="p-3 font-mono text-xs text-content">{log.action}</td>
                          <td className="p-3 text-xs text-muted">{log.resource_type}</td>
                          <td className="p-3 font-mono text-xs text-muted">{log.ip_address || '—'}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                <span>
                  {L(
                    `عرض ${auditLogs.length ? auditOffset + 1 : 0}–${auditOffset + auditLogs.length} من ${auditTotal}`,
                    `Showing ${auditLogs.length ? auditOffset + 1 : 0}–${auditOffset + auditLogs.length} of ${auditTotal}`
                  )}
                </span>
                <div className="flex gap-2">
                  <button type="button" disabled={!hasPrevAudit || auditLoading} onClick={() => void loadAudit(Math.max(0, auditOffset - auditLimit), auditAction, auditResource)} className={btnGhost}>
                    {L('السابق', 'Previous')}
                  </button>
                  <button type="button" disabled={!hasNextAudit || auditLoading} onClick={() => void loadAudit(auditOffset + auditLimit, auditAction, auditResource)} className={btnGhost}>
                    {L('التالي', 'Next')}
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
