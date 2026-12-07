import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Activity, AlertTriangle, ArrowUpRight, Bot, Clock3, Pause, Play, Shield, Sparkles, Wifi } from "lucide-react";
import { api, assistantApi } from "@/services/api";
import type { AssistantAnswer } from "@/services/api";
import type { DashboardSummary, Incident, InvestigationDetail, SecurityEvent } from "@/types/api";
import { useLanguage } from "@/i18n/LanguageContext";

type Range = "1h" | "6h" | "24h";
type Bucket = { start: number; count: number; label: string };
const severityColors: Record<Incident["severity"], string> = { low: "#38BDF8", medium: "#FBBF24", high: "#FB923C", critical: "#FB7185" };
const palette = { teal: "#2DD4BF", muted: "#8BA0B7", border: "rgba(148,163,184,.13)" };
const dateLabel = (date: Date) => new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).format(date);
const stamp = (value: string) => { const date = new Date(value); return { visible: `${dateLabel(date)} UTC`, title: date.toLocaleString(undefined, { timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone }) }; };

function Card({ title, eyebrow, children, className = "" }: { title: string; eyebrow?: string; children: React.ReactNode; className?: string }) {
  return <section className={`soc-card ${className}`}><div className="mb-4 flex items-start justify-between gap-3"><div>{eyebrow && <p className="mb-1 text-[10px] font-semibold uppercase tracking-[.2em] text-teal-300/70">{eyebrow}</p>}<h2 className="text-sm font-semibold text-slate-100">{title}</h2></div><span className="mt-1 h-1.5 w-1.5 rounded-full bg-teal-300/80 shadow-[0_0_12px_#2dd4bf]" /></div>{children}</section>;
}

function Globe() {
  return <div className="globe-wrap" aria-hidden="true"><div className="globe-halo" /><div className="globe-aura"/><svg className="globe-svg" viewBox="0 0 360 360" fill="none"><defs><radialGradient id="globeFill" cx="35%" cy="30%"><stop stopColor="#17616A" stopOpacity=".68"/><stop offset=".58" stopColor="#0B3541" stopOpacity=".84"/><stop offset="1" stopColor="#07141F" stopOpacity=".96"/></radialGradient><linearGradient id="globeRim" x1="40" y1="90" x2="300" y2="280"><stop stopColor="#5EEAD4" stopOpacity=".9"/><stop offset=".55" stopColor="#2DD4BF" stopOpacity=".3"/><stop offset="1" stopColor="#0E7490" stopOpacity=".65"/></linearGradient><clipPath id="globeClip"><circle cx="180" cy="180" r="140"/></clipPath></defs><circle cx="180" cy="180" r="140" fill="url(#globeFill)" stroke="url(#globeRim)" strokeWidth="1.5"/><g clipPath="url(#globeClip)" stroke="#67E8F9" strokeOpacity=".28"><ellipse cx="180" cy="180" rx="38" ry="140"/><ellipse cx="180" cy="180" rx="78" ry="140"/><ellipse cx="180" cy="180" rx="116" ry="140"/><ellipse cx="180" cy="180" rx="140" ry="32"/><ellipse cx="180" cy="180" rx="140" ry="68"/><ellipse cx="180" cy="180" rx="140" ry="104"/><path d="M35 180h290M42 145h276M42 215h276" strokeOpacity=".16"/></g><circle cx="180" cy="180" r="151" stroke="#2DD4BF" strokeOpacity=".12"/></svg><div className="globe-label">GLOBAL TELEMETRY · SECURE</div></div>;
}

function buildBuckets(events: SecurityEvent[], range: Range, now: number): Bucket[] {
  const duration = range === "1h" ? 3600000 : range === "6h" ? 21600000 : 86400000;
  const size = duration / 12;
  const buckets = Array.from({ length: 12 }, (_, index) => ({ start: now - duration + size * index, count: 0, label: "" }));
  for (const event of events) { const time = new Date(event.occurred_at).getTime(); const index = Math.floor((time - (now - duration)) / size); if (index >= 0 && index < buckets.length) buckets[index].count += 1; }
  return buckets.map((bucket) => ({ ...bucket, label: `${dateLabel(new Date(bucket.start))}–${dateLabel(new Date(bucket.start + size))} UTC` }));
}

function BarChart({ events, range, count, total, error }: { events: SecurityEvent[]; range: Range; count: number; total: number | null; error: string | null }) {
  const buckets = useMemo(() => buildBuckets(events, range, Date.now()), [events, range]);
  const max = Math.max(1, ...buckets.map((bucket) => bucket.count));
  const [active, setActive] = useState<number | null>(null);
  return <div role="img" aria-label={`Threat activity over the last ${range}. ${count} events loaded.`}>
    {error ? <Empty message="Activity data unavailable" detail={error} /> : count === 0 ? <Empty message="No events in this range" /> : <>
      <div className="flex h-36 items-end gap-1.5" role="list" aria-label="Event count by UTC time bucket">{buckets.map((bucket, index) => <button key={bucket.start} role="listitem" aria-label={`${bucket.label}, ${bucket.count} events`} title={`${bucket.label} · ${bucket.count} events`} onFocus={() => setActive(index)} onBlur={() => setActive(null)} onMouseEnter={() => setActive(index)} onMouseLeave={() => setActive(null)} className="group relative flex h-full min-w-0 flex-1 items-end rounded-t-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-300"><span className={`w-full rounded-t-sm transition-all duration-500 ${active === index ? "bg-teal-300 shadow-[0_0_18px_#2dd4bf66]" : "bg-teal-400/30 group-hover:bg-teal-300/80"}`} style={{ height: `${Math.max(bucket.count ? 7 : 2, bucket.count / max * 100)}%` }} />{active === index && <span className="absolute bottom-full z-10 mb-2 min-w-max rounded-lg border border-white/10 bg-[#09131f] px-2.5 py-1.5 text-[10px] text-white shadow-xl">{bucket.label}<br/><b>{bucket.count} events</b></span>}</button>)}</div>
      <div className="mt-3 flex justify-between border-t border-white/[.07] pt-2 text-[10px] text-slate-500"><span>{range} ago</span><span>Now · UTC</span></div>
    </>}
    <p className="mt-3 text-[10px] text-slate-400">{total !== null && total > count ? `Showing ${count} of ${total} events (API page limit reached), UTC` : `${count} events, UTC`}</p>
  </div>;
}

function Empty({ message, detail }: { message: string; detail?: string }) { return <div className="flex min-h-28 flex-col items-center justify-center rounded-xl border border-dashed border-white/10 px-4 text-center"><p className="text-xs text-slate-300">{message}</p>{detail && <p className="mt-1 max-w-full truncate text-[10px] text-rose-300" title={detail}>{detail}</p>}</div>; }

function Gauge({ value }: { value: number | null }) {
  const severity = value === null ? "Unavailable" : value >= 85 ? "Critical" : value >= 65 ? "High" : value >= 35 ? "Medium" : "Low";
  const color = value === null ? "#64748B" : value >= 85 ? "#FB7185" : value >= 65 ? "#FB923C" : value >= 35 ? "#FBBF24" : "#2DD4BF";
  const angle = value === null ? -90 : -90 + value * 1.8;
  return <div role="img" aria-label={`Highest open incident risk: ${value ?? "not available"} of 100, ${severity.toLowerCase()}`} className="relative mx-auto h-36 w-60 max-w-full"><svg viewBox="0 0 240 140" className="h-full w-full"><path d="M25 120 A95 95 0 0 1 215 120" pathLength="100" fill="none" stroke="#1B2B38" strokeWidth="13" strokeLinecap="round"/><path d="M25 120 A95 95 0 0 1 215 120" pathLength="100" fill="none" stroke={color} strokeWidth="13" strokeLinecap="round" strokeDasharray={`${value ?? 0} 100`} className="gauge-arc"/><g className="gauge-needle" style={{ transform: `rotate(${angle}deg)`, transformOrigin: "120px 120px" }}><path d="M120 120 L120 42" stroke="#E2E8F0" strokeWidth="2"/><circle cx="120" cy="120" r="5" fill={color}/></g></svg><div className="absolute inset-x-0 bottom-0 text-center"><div className="text-3xl font-semibold tracking-tight text-white">{value ?? "—"}<span className="ml-1 text-xs text-slate-500">/100</span></div><div className="mt-1 text-[10px] font-semibold uppercase tracking-[.18em]" style={{ color }}>{severity} RISK</div></div></div>;
}

function Donut({ incidents, filter, onFilter }: { incidents: Incident[]; filter: string | null; onFilter: (severity: string | null) => void }) {
  const severities: Incident["severity"][] = ["critical", "high", "medium", "low"];
  const total = incidents.filter((i) => i.status !== "closed").length;
  const counts = severities.map((severity) => incidents.filter((item) => item.status !== "closed" && item.severity === severity).length);
  const [hovered, setHovered] = useState<number | null>(null);
  let offset = 0;
  const circles = counts.map((count, index) => { const length = total ? count / total * 100 : 0; const circle = <circle key={severities[index]} cx="60" cy="60" r="43" fill="none" stroke={severityColors[severities[index]]} strokeWidth={hovered === index || filter === severities[index] ? 15 : 11} strokeDasharray={`${length} ${100 - length}`} strokeDashoffset={-offset} pathLength="100" className="transition-all"/>; offset += length; return circle; });
  const selected = hovered ?? (filter ? severities.indexOf(filter as Incident["severity"]) : -1);
  return <div className="flex items-center gap-4"><svg viewBox="0 0 120 120" className="h-28 w-28 shrink-0 -rotate-90" role="img" aria-label={`Open incidents by severity: ${severities.map((s, i) => `${s} ${counts[i]}`).join(", ")}`}><circle cx="60" cy="60" r="43" fill="none" stroke="#1B2B38" strokeWidth="11"/>{circles}</svg><div className="min-w-0 flex-1 space-y-1.5">{severities.map((severity, index) => <button key={severity} onClick={() => onFilter(filter === severity ? null : severity)} onMouseEnter={() => setHovered(index)} onMouseLeave={() => setHovered(null)} onFocus={() => setHovered(index)} onBlur={() => setHovered(null)} className={`flex w-full items-center justify-between gap-2 rounded-md px-1.5 py-1 text-xs transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-300 ${filter === severity ? "bg-white/[.08]" : "hover:bg-white/[.04]"}`} aria-pressed={filter === severity}><span className="flex items-center gap-2 text-slate-400"><i className="h-2 w-2 rounded-full" style={{ background: severityColors[severity] }}/>{severity}</span><b className="text-slate-200">{counts[index]}</b></button>)}<p aria-live="polite" className="min-h-7 pt-1 text-[10px] text-slate-400">{selected < 0 ? `${total} open incidents` : `${counts[selected]} ${severities[selected]} · ${total ? Math.round(counts[selected] / total * 100) : 0}%`}</p></div></div>;
}

export default function SOCOverview() {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentsTotal, setIncidentsTotal] = useState<number | null>(null);
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [eventsTotal, setEventsTotal] = useState<number | null>(null);
  const [investigation, setInvestigation] = useState<InvestigationDetail | null>(null);
  const [range, setRange] = useState<Range>("24h");
  const [severityFilter, setSeverityFilter] = useState<string | null>(null);
  const [paused, setPaused] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [lastUpdate, setLastUpdate] = useState<Date | null>(null);
  const [newEvents, setNewEvents] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const [assistantError, setAssistantError] = useState("");
  const [asking, setAsking] = useState(false);
  const previousEventCount = useRef<number | null>(null);
  const [kpiAnimated, setKpiAnimated] = useState(false);
  const [animated, setAnimated] = useState<Record<string, number>>({});
  const investigationSignature = useRef("");
  const refreshController = useRef<AbortController | null>(null);
  const eventCount = events.filter((event) => Date.now() - new Date(event.occurred_at).getTime() <= (range === "1h" ? 3600000 : range === "6h" ? 21600000 : 86400000)).length;

  const refresh = useCallback(async (signal: AbortSignal) => {
    const [summaryResult, firstIncidentPage, eventResult] = await Promise.allSettled([
      api.dashboardSummary(signal), api.listIncidents(signal, 1), api.listEvents("?page=1&limit=100", signal),
    ]);
    if (signal.aborted) return;
    const nextErrors: Record<string, string> = {};
    if (summaryResult.status === "fulfilled") setSummary(summaryResult.value); else nextErrors.summary = summaryResult.reason instanceof Error ? summaryResult.reason.message : "Request failed";
    let incidentResult = firstIncidentPage;
    if (firstIncidentPage.status === "fulfilled" && firstIncidentPage.value.items.length < firstIncidentPage.value.total) {
      const pageCount = Math.ceil(firstIncidentPage.value.total / 100);
      const morePages = await Promise.allSettled(Array.from({ length: pageCount - 1 }, (_, index) => api.listIncidents(signal, index + 2)));
      const completeItems = [...firstIncidentPage.value.items];
      morePages.forEach((page) => { if (page.status === "fulfilled") completeItems.push(...page.value.items); else nextErrors.incidents = page.reason instanceof Error ? page.reason.message : "Request failed"; });
      incidentResult = { status: "fulfilled", value: { ...firstIncidentPage.value, items: completeItems } };
    }
    if (incidentResult.status === "fulfilled") { setIncidents(incidentResult.value.items); setIncidentsTotal(incidentResult.value.total); } else nextErrors.incidents = incidentResult.reason instanceof Error ? incidentResult.reason.message : "Request failed";
    if (eventResult.status === "fulfilled") {
      const newList = eventResult.value.items;
      if (previousEventCount.current !== null && newList.length > previousEventCount.current) { setNewEvents(true); window.setTimeout(() => setNewEvents(false), 1400); }
      previousEventCount.current = newList.length;
      setEvents(newList); setEventsTotal(eventResult.value.total);
    } else nextErrors.events = eventResult.reason instanceof Error ? eventResult.reason.message : "Request failed";
    if (incidentResult.status === "fulfilled") {
      const candidates = [...incidentResult.value.items].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at));
      const signature = candidates.map((item) => `${item.id}:${item.updated_at}`).join("|");
      if (signature !== investigationSignature.current) {
        investigationSignature.current = signature;
        setInvestigation(null);
        for (const candidate of candidates) {
          if (signal.aborted) break;
          try {
            const detail = await api.getIncident(candidate.id, signal);
            if (!detail.latest_investigation_id) continue;
            const data = await api.getInvestigation(detail.latest_investigation_id, signal);
            if (data.status.toLowerCase() === "completed") { setInvestigation(data); break; }
          } catch {
            if (signal.aborted) break;
          }
        }
      }
    }
    if (!signal.aborted) { setErrors(nextErrors); setLastUpdate(new Date()); setLoading(false); }
  }, []);

  useEffect(() => {
    if (paused) return;
    let timer: number | undefined;
    const tick = async () => {
      if (document.hidden || refreshController.current) return;
      const controller = new AbortController(); refreshController.current = controller;
      try { await refresh(controller.signal); } finally { if (refreshController.current === controller) refreshController.current = null; if (!document.hidden) timer = window.setTimeout(tick, 10000); }
    };
    const visibility = () => { if (document.hidden) { window.clearTimeout(timer); refreshController.current?.abort(); } else if (!refreshController.current) { window.clearTimeout(timer); void tick(); } };
    document.addEventListener("visibilitychange", visibility); void tick();
    return () => { window.clearTimeout(timer); document.removeEventListener("visibilitychange", visibility); refreshController.current?.abort(); refreshController.current = null; };
  }, [paused, refresh]);

  useEffect(() => {
    if (kpiAnimated || !summary || eventsTotal === null) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const values: Record<string, number> = { open: summary.open_incidents, approvals: summary.pending_approvals, priority: summary.critical_count + (summary.severity_distribution.high ?? 0), events: eventCount };
    if (reduce) setAnimated(values);
    else {
      const started = performance.now(); const duration = 650;
      const frame = (time: number) => { const progress = Math.min(1, (time - started) / duration); setAnimated(Object.fromEntries(Object.entries(values).map(([key, value]) => [key, Math.round(value * progress)]))); if (progress < 1) requestAnimationFrame(frame); };
      requestAnimationFrame(frame);
    }
    setKpiAnimated(true);
  }, [summary, eventCount, eventsTotal, kpiAnimated]);

  const visibleIncidents = incidents.filter((incident) => incident.status !== "closed" && (!severityFilter || incident.severity === severityFilter));
  const highestRisk = incidents.filter((incident) => incident.status !== "closed").reduce<number | null>((max, incident) => max === null ? incident.risk_score : Math.max(max, incident.risk_score), null);
  const buckets = useMemo(() => buildBuckets(events, range, Date.now()), [events, range]);
  const topSources = Object.entries(events.reduce<Record<string, number>>((map, event) => { if (event.src_ip) map[event.src_ip] = (map[event.src_ip] ?? 0) + 1; return map; }, {})).sort((a, b) => b[1] - a[1]).slice(0, 3);
  const topTactics = summary?.mitre_top_tactics.slice(0, 3) ?? [];

  const ask = async (e: React.FormEvent) => { e.preventDefault(); if (!assistantApi.enabled || !question.trim() || asking) return; setAsking(true); setAssistantError(""); try { setAnswer(await assistantApi.ask(question.trim())); } catch (err) { setAssistantError(err instanceof Error ? err.message : "Assistant unavailable"); } finally { setAsking(false); } };

  return <main className="soc-overview mx-auto max-w-[1600px] space-y-5 px-4 py-5 text-slate-100 sm:px-6" dir={document.documentElement.dir}>
    <header className="flex flex-wrap items-center justify-between gap-4"><div><p className="mb-1 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[.24em] text-teal-300"><Shield size={13}/> SENTINELX · SECURITY OPERATIONS</p><h1 className="text-2xl font-semibold tracking-tight text-white">{t("نظرة عامة على SOC")}</h1><p className="mt-1 text-xs text-slate-400">{t("لوحة عمليات الدفاع السيبراني")}</p></div><div className="flex items-center gap-3"><div className="flex items-center gap-2 rounded-full border border-teal-300/15 bg-teal-300/[.05] px-3 py-1.5 text-[10px] text-teal-200"><span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-teal-300 opacity-60"/><span className="relative inline-flex h-2 w-2 rounded-full bg-teal-300"/></span>{lastUpdate ? `Last update ${dateLabel(lastUpdate)} UTC` : "Connecting · UTC"}</div><button aria-label={paused ? "Resume live refresh" : "Pause live refresh"} onClick={() => setPaused((v) => !v)} className="soc-icon-button">{paused ? <Play size={15}/> : <Pause size={15}/>}<span>{paused ? "Resume" : "Pause"}</span></button><button aria-label="Refresh dashboard" onClick={() => { if (refreshController.current) return; const controller = new AbortController(); refreshController.current = controller; void refresh(controller.signal).finally(() => { if (refreshController.current === controller) refreshController.current = null; }); }} className="soc-icon-button"><Wifi size={15}/><span>Refresh</span></button></div></header>
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(250px,1fr)_minmax(300px,1.2fr)_minmax(270px,1fr)]">
      <div className="flex flex-col gap-4"><Card title={t("نشاط التهديدات") } eyebrow="LIVE TELEMETRY" className={newEvents ? "animate-pulse" : ""}><div className="mb-4 flex items-center justify-end gap-1" role="group" aria-label="Activity time range">{(["1h", "6h", "24h"] as Range[]).map((item) => <button key={item} onClick={() => setRange(item)} aria-pressed={range === item} className={`rounded-md px-2.5 py-1 text-[10px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-300 ${range === item ? "bg-teal-300/15 text-teal-200" : "text-slate-500 hover:text-white"}`}>{item}</button>)}</div>{loading && !events.length ? <div className="h-44 animate-pulse rounded-lg bg-white/[.04]"/> : <BarChart events={events} range={range} count={eventCount} total={eventsTotal} error={errors.events ?? null}/>}</Card>
        <Card title={t("مصادر الأحداث") } eyebrow="OBSERVED SOURCES">{topSources.length ? <ul className="space-y-2">{topSources.map(([ip, count]) => <li key={ip} className="flex justify-between rounded-lg bg-white/[.025] px-3 py-2 text-xs"><span className="font-mono text-slate-300">{ip}</span><span className="text-teal-200">{count}</span></li>)}</ul> : <Empty message={errors.events ? "Source data unavailable" : "Not available"}/>}</Card>
      </div>
      <section className="hero-core relative flex min-h-[430px] flex-col items-center justify-center overflow-hidden rounded-2xl border border-teal-300/10 bg-[radial-gradient(ellipse_at_50%_40%,rgba(13,85,87,.3),rgba(7,15,25,.16)_58%,transparent)] px-5 py-7 text-center"><div className="absolute inset-0 bg-[linear-gradient(rgba(148,163,184,.025)_1px,transparent_1px),linear-gradient(90deg,rgba(148,163,184,.025)_1px,transparent_1px)] bg-[size:34px_34px]"/><Globe/><div className="relative z-10 mt-0"><p className="text-[10px] font-medium uppercase tracking-[.28em] text-teal-200/70">THREAT INTELLIGENCE · SOC</p><h2 className="mt-2 text-3xl font-semibold tracking-tight text-white">{t("مركز الدفاع السيبراني")}</h2><p className="mt-2 text-xs text-slate-400">{t("رؤية تشغيلية موحدة لبيانات الأمن")}</p></div><form onSubmit={ask} className="relative z-10 mt-7 flex w-full max-w-[520px] flex-wrap items-center gap-2 rounded-xl border border-white/10 bg-[#09131f]/90 p-2 shadow-[0_10px_50px_#0006] backdrop-blur"><Sparkles size={15} className="ml-2 text-teal-300"/><input value={question} onChange={(e) => setQuestion(e.target.value)} disabled={!assistantApi.enabled || asking} placeholder={assistantApi.enabled ? t("اسأل استخبارات التهديدات...") : t("قريباً")} aria-label={t("اسأل استخبارات التهديدات...")} className="min-w-0 flex-1 bg-transparent px-1 py-2 text-xs text-white outline-none placeholder:text-slate-500 disabled:cursor-not-allowed"/><span className="rounded-md bg-teal-300/10 px-2 py-1 text-[9px] text-teal-200"><Bot size={11} className="mr-1 inline"/>AI Security Analyst</span><button type="submit" disabled={!assistantApi.enabled || !question.trim() || asking} className="rounded-lg bg-teal-300 px-3 py-2 text-[10px] font-semibold text-slate-950 disabled:opacity-40">{asking ? "…" : <ArrowUpRight size={14}/>}</button></form>{(!assistantApi.enabled || assistantError) && <p className="relative z-10 mt-2 text-[10px] text-slate-500">{assistantError || t("قريباً")}</p>}{answer && <div className="relative z-10 mt-3 w-full max-w-[520px] rounded-xl border border-teal-300/15 bg-[#0A1720]/95 p-4 text-left"><p className="whitespace-pre-wrap text-xs leading-6 text-slate-200">{answer.answer}</p><p className="mt-3 text-[9px] font-semibold text-amber-200">AI-generated: verify before acting</p><ul className="mt-2 space-y-1 text-[10px]">{answer.sources.map((source, index) => <li key={`${source.title}-${index}`}>{source.url?.startsWith("https://") ? <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-teal-200 underline">{source.title}</a> : <span className="text-slate-400">{source.title}</span>}</li>)}</ul></div>}</section>
      <div className="flex flex-col gap-4"><Card title={t("مؤشر التهديد") } eyebrow="OPEN INCIDENT EXPOSURE">{loading && !incidents.length ? <div className="h-36 animate-pulse rounded-lg bg-white/[.04]"/> : errors.incidents ? <Empty message="Risk data unavailable" detail={errors.incidents}/> : <Gauge value={highestRisk}/>}<p className="mt-1 text-center text-[10px] text-slate-500">{highestRisk === null ? "No open incident risk available" : "Highest risk among open incidents"}</p></Card><Card title={t("ملخص الكشف") } eyebrow="SEVERITY DISTRIBUTION"><Donut incidents={incidents} filter={severityFilter} onFilter={setSeverityFilter}/></Card><Card title={t("ثقة التحليل") } eyebrow="LATEST COMPLETED INVESTIGATION">{investigation?.attack_techniques.length ? <div className="space-y-3">{investigation.attack_techniques.map((technique) => <div key={technique.id}><div className="mb-1 flex justify-between gap-2 text-[10px]"><span className="truncate text-slate-300" title={`${technique.technique_id} · ${technique.technique_name}`}><b className="text-teal-200">{technique.technique_id}</b> · {technique.technique_name}</span><span className="shrink-0 text-slate-400">{Math.round(Math.max(0, Math.min(1, technique.confidence)) * 100)}%</span></div><div className="h-1 rounded bg-white/[.07]"><div className="h-1 rounded bg-teal-300" style={{ width: `${Math.max(0, Math.min(1, technique.confidence)) * 100}%` }}/></div></div>)}</div> : <Empty message={loading ? "Loading investigation…" : "Not available"}/>}</Card></div>
    </div>
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{[
      { label: t("الحوادث المفتوحة"), key: "open", value: summary ? animated.open ?? summary.open_incidents : null, icon: Shield, to: "/incident-center", color: "text-rose-300" },
      { label: t("الموافقات المعلقة"), key: "approvals", value: summary ? animated.approvals ?? summary.pending_approvals : null, icon: Clock3, to: "/response-center", color: "text-amber-200" },
      { label: t("حرجة وعالية"), key: "priority", value: summary ? animated.priority ?? summary.critical_count + (summary.severity_distribution.high ?? 0) : null, icon: AlertTriangle, to: "/incident-center", color: "text-orange-300" },
      { label: t("الأحداث ضمن الفترة"), key: "events", value: eventsTotal !== null ? (kpiAnimated ? eventCount : animated.events ?? 0) : null, icon: Activity, to: "/live-events", color: "text-teal-200" },
    ].map((tile) => <button key={tile.key} onClick={() => navigate(tile.to)} className="soc-card group flex items-center justify-between text-left transition hover:border-teal-300/30 focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-300"><span><span className="block text-[10px] text-slate-400">{tile.label}</span><strong className="mt-1 block text-2xl font-semibold text-white">{tile.value ?? "Not available"}</strong></span><tile.icon className={`${tile.color} opacity-70 transition group-hover:opacity-100`} size={20}/></button>)}</div>
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.3fr_.7fr]"><Card title={t("الحوادث الأخيرة") } eyebrow="INCIDENT QUEUE">{errors.incidents ? <Empty message="Incident list unavailable" detail={errors.incidents}/> : incidentsTotal !== null && incidentsTotal > incidents.length ? <p className="mb-3 text-[10px] text-amber-200/80">Showing {incidents.length} of {incidentsTotal} incidents (API page limit reached)</p> : null}{visibleIncidents.length ? <div className="divide-y divide-white/[.06]">{visibleIncidents.slice(0, 6).map((incident) => <button key={incident.id} onClick={() => navigate(`/incident-center?incident=${encodeURIComponent(incident.id)}`)} className="flex w-full items-center gap-3 py-3 text-left hover:bg-white/[.025] focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-300"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: severityColors[incident.severity] }}/><span className="min-w-0 flex-1"><b className="block truncate text-xs text-slate-200">{incident.title}</b><span className="text-[10px] text-slate-500">{incident.id} · {incident.severity}</span></span><span className="text-[10px] text-slate-400" title={stamp(incident.updated_at).title}>{stamp(incident.updated_at).visible}</span></button>)}</div> : !errors.incidents && <Empty message={loading ? "Loading incidents…" : severityFilter ? "No incidents match this severity" : "No open incidents"}/>}</Card><Card title={t("أعلى تكتيكات ATT&CK") } eyebrow="OBSERVED TACTICS">{topTactics.length ? <ul className="space-y-3">{topTactics.map((item) => <li key={item.tactic} className="flex items-center justify-between text-xs"><span className="text-slate-300">{item.tactic}</span><span className="rounded-md bg-teal-300/10 px-2 py-1 text-teal-200">{item.count}</span></li>)}</ul> : <Empty message={loading ? "Loading tactics…" : "Not available"}/>}</Card></div>
    <style>{`.soc-overview{--teal:${palette.teal}}.soc-card{border:1px solid ${palette.border};border-radius:16px;background:linear-gradient(145deg,rgba(18,32,46,.82),rgba(9,19,31,.78));padding:18px;box-shadow:0 16px 40px rgba(0,0,0,.16);backdrop-filter:blur(14px)}.soc-icon-button{display:inline-flex;align-items:center;gap:7px;border:1px solid rgba(148,163,184,.15);border-radius:10px;background:rgba(15,27,39,.8);padding:8px 10px;color:${palette.muted};font-size:10px}.soc-icon-button:hover{border-color:rgba(45,212,191,.4);color:#ccfbf1}.soc-icon-button:focus-visible{outline:2px solid #2dd4bf;outline-offset:2px}.hero-core{isolation:isolate;background-color:#061018}.globe-wrap{position:relative;width:min(100%,390px);aspect-ratio:1;display:grid;place-items:center;margin-top:-12px;perspective:1000px}.globe-svg{position:relative;z-index:1;width:100%;transform-style:preserve-3d;filter:drop-shadow(0 0 38px rgba(45,212,191,.38));animation:globeTurn 28s linear infinite}.globe-halo{position:absolute;inset:17%;border-radius:50%;background:#2dd4bf;filter:blur(70px);opacity:.2;animation:glowBreathe 5s ease-in-out infinite alternate}.globe-aura{position:absolute;inset:7%;border-radius:50%;background:radial-gradient(circle,transparent 58%,rgba(45,212,191,.09) 62%,transparent 71%);filter:blur(3px);animation:auraBreathe 5s ease-in-out infinite alternate}.globe-label{position:absolute;bottom:8%;z-index:2;color:#8ba0b7;font:9px ui-monospace,monospace;letter-spacing:.2em}@keyframes globeTurn{0%{transform:rotateY(0deg) rotateZ(-4deg)}50%{transform:rotateY(180deg) rotateZ(0deg)}100%{transform:rotateY(360deg) rotateZ(4deg)}}@keyframes glowBreathe{from{opacity:.13;transform:scale(.9)}to{opacity:.25;transform:scale(1.1)}}@keyframes auraBreathe{from{opacity:.35;transform:scale(.98)}to{opacity:.8;transform:scale(1.03)}}.gauge-arc{transition:stroke-dasharray 850ms ease,stroke 400ms ease}.gauge-needle{transition:transform 850ms cubic-bezier(.2,.8,.2,1)}@media(prefers-reduced-motion:reduce){.globe-svg,.globe-halo,.globe-aura,.animate-ping{animation:none!important}.gauge-arc,.gauge-needle{transition:none!important}}@media(max-width:640px){.globe-wrap{width:min(100%,310px)}.hero-core{min-height:390px}}`}</style>
  </main>;
}
