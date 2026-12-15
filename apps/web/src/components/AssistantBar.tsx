import { FormEvent, useEffect, useRef, useState } from "react";
import { Sparkles, Send, AlertTriangle } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { assistantApi, isAssistantEnabled } from "@/services/api";
import type { AssistantResponse } from "@/types/api";

type AssistantBarProps = {
  investigationId?: string | null;
};

export default function AssistantBar({
  investigationId = null,
}: AssistantBarProps) {
  const { t } = useLanguage();
  const enabled = isAssistantEnabled();
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<AssistantResponse | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!enabled || loading) return;
    const trimmed = question.trim();
    if (!trimmed) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);
    try {
      const res = await assistantApi.ask(trimmed, controller.signal, investigationId);
      if (!controller.signal.aborted) {
        setResponse(res);
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err instanceof Error ? err.message : t("تعذّر تحميل البيانات"));
      }
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }

  return (
    <div className="w-full rounded-2xl bg-surface-alt/90 border border-accent/30 p-3.5 shadow-[0_0_24px_rgba(45,212,191,0.12)]">
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-accent/15 text-accent border border-accent/30">
          <Sparkles className="w-3 h-3" aria-hidden="true" />
          {t("محلل الأمان الذكي")}
        </span>
        {!enabled && (
          <span className="text-[11px] font-medium text-muted px-2 py-0.5 rounded bg-surface border border-line">
            {t("قريباً")}
          </span>
        )}
      </div>

      <form onSubmit={handleSubmit} className="flex items-center gap-2">
        <label htmlFor="soc-assistant-input" className="sr-only">
          {t("اسأل استخبارات التهديدات")}
        </label>
        <input
          id="soc-assistant-input"
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={!enabled || loading}
          placeholder={enabled ? t("اسأل استخبارات التهديدات") : t("قريباً")}
          className="flex-1 min-w-0 bg-canvas border border-line rounded-xl px-3 py-2 text-sm text-content placeholder-[#64748B] focus:outline-none focus:border-accent disabled:opacity-60 disabled:cursor-not-allowed"
        />
        <button
          type="submit"
          disabled={!enabled || loading || !question.trim()}
          aria-label={t("اسأل استخبارات التهديدات")}
          className="px-3 py-2 rounded-xl bg-accent/20 text-accent border border-accent/40 hover:bg-accent/30 transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <Send className="w-4 h-4" aria-hidden="true" />
        </button>
      </form>

      {error && (
        <p role="alert" className="mt-2.5 text-xs text-danger">
          {error}
        </p>
      )}

      {response && (
        <div className="mt-3 pt-3 border-t border-line space-y-2 text-start">
          <p className="text-xs text-content whitespace-pre-wrap leading-relaxed">
            {response.answer}
          </p>

          {response.sources.length > 0 && (
            <div>
              <p className="text-[11px] font-semibold text-muted mb-1">{t("المصادر")}</p>
              <ul className="space-y-1">
                {response.sources.map((src, idx) => {
                  const safeHttps = src.url && src.url.startsWith("https://");
                  return (
                    <li key={`${src.title}-${idx}`} className="text-xs text-secondary">
                      {safeHttps ? (
                        <a
                          href={src.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-accent hover:underline"
                        >
                          {src.title}
                        </a>
                      ) : (
                        <span>{src.title}</span>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          <p className="inline-flex items-center gap-1.5 text-[11px] text-warning-soft">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span>{t("محتوى مولد بالذكاء الاصطناعي: تحقق قبل التصرف")}</span>
          </p>
        </div>
      )}
    </div>
  );
}
