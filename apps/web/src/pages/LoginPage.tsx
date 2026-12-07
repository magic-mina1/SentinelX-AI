import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldCheck, User, Lock } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import LanguageToggle from "@/components/LanguageToggle";
import { useAuth } from "@/hooks/useAuth";

export default function LoginPage() {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleLogin = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/soc-overview", { replace: true });
    } catch (err) {
      // fetch() rejects with a TypeError when the API cannot be reached at all.
      setError(
        err instanceof TypeError
          ? t("تعذّر الاتصال بالخادم")
          : t("البريد الإلكتروني أو كلمة المرور غير صحيحة")
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#050B0F] p-4 relative">
      <LanguageToggle className="absolute top-4 end-4" />
      <div className="max-w-md w-full bg-[#0B171D] rounded-2xl shadow-xl p-8 border border-[#17292F]">
        <div className="text-center mb-8">
          <ShieldCheck className="mx-auto h-12 w-12 text-[#2DD4BF] mb-2" />
          <h2 className="text-2xl font-bold text-[#F8FAFC]">{t("تسجيل الدخول")}</h2>
          <p className="text-[#94A3B8] mt-2">SentinelX SOC Platform</p>
        </div>

        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="block text-sm font-medium text-[#F8FAFC] mb-1">
              {t("البريد الإلكتروني")}
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full px-4 py-2 bg-[#050B0F] text-white border border-[#17292F] rounded-lg focus:ring-2 focus:ring-[#2DD4BF] focus:outline-none transition-all"
              placeholder="analyst@sentinelx.local"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-sm font-medium text-[#F8FAFC] mb-1">
              {t("كلمة المرور")}
            </label>
            <div className="relative">
              <input
                id="login-password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-4 py-2 bg-[#050B0F] text-white border border-[#17292F] rounded-lg focus:ring-2 focus:ring-[#2DD4BF] focus:outline-none transition-all pe-10"
              />
              <Lock className="absolute end-3 top-1/2 -translate-y-1/2 h-5 w-5 text-[#94A3B8]" />
            </div>
          </div>

          {error && (
            <div role="alert" className="text-sm text-center text-red-400">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full bg-[#0D9488] text-white py-2 rounded-lg font-medium hover:bg-opacity-90 transition-colors flex items-center justify-center gap-2 disabled:opacity-60 disabled:cursor-not-allowed"
          >
            <User className="h-5 w-5" /> {submitting ? t("جارٍ تسجيل الدخول...") : t("دخول")}
          </button>
        </form>
      </div>
    </div>
  );
}