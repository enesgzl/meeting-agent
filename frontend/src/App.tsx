import { useQuery } from "@tanstack/react-query";
import { FileUp, House, Library, ListChecks, LockKeyhole, Mic, Settings2 } from "lucide-react";
import { useEffect } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router";
import { api } from "./api";
import { Logo } from "./components/Logo";
import { Notice } from "./components/ui";
import { LangContext, texts } from "./i18n";
import { clock } from "./lib";
import { useLive } from "./live";
import { HomePage } from "./pages/HomePage";
import { MeetingPage } from "./pages/MeetingPage";
import { MeetingsPage } from "./pages/MeetingsPage";
import { RecordPage } from "./pages/RecordPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TasksPage } from "./pages/TasksPage";
import { UploadPage } from "./pages/UploadPage";

const PAGES = [
  ["/", "home", House],
  ["/record", "record", Mic],
  ["/meetings", "meetings", Library],
  ["/tasks", "tasks", ListChecks],
  ["/upload", "upload", FileUp],
  ["/settings", "settings", Settings2],
] as const;

export function App() {
  const status = useQuery({ queryKey: ["status"], queryFn: api.status });
  const lang = status.data?.language ?? "tr";
  const t = texts[lang];
  const { live, job, connected } = useLive();
  const { pathname } = useLocation();
  const tasks = useQuery({ queryKey: ["tasks"], queryFn: api.tasks });
  const open = (tasks.data ?? []).filter((x) => x.status !== "done").length;

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = live ? `● ${t.record.live}` : t.brand;
  }, [lang, live, t]);
  useEffect(() => {
    window.scrollTo(0, 0); // returns a promise in new browsers, so not as the effect's result
  }, [pathname]);

  const working = job?.status === "running" ? job : null;
  return (
    <LangContext.Provider value={lang}>
      <div className="md:grid md:min-h-dvh md:grid-cols-[4.75rem_minmax(0,1fr)] xl:grid-cols-[15rem_minmax(0,1fr)]">
        <header className="flex items-center gap-2.5 border-b border-line bg-paper px-4 py-3 md:hidden">
          <Logo size={28} />
          <span className="font-display text-lg font-semibold">{t.brand}</span>
          {live && (
            <Link to="/record" className="num ml-auto flex items-center gap-2 rounded-lg bg-brick px-3 py-1 text-sm font-semibold text-white">
              <span className="rec-dot size-2 rounded-full bg-white" /> {clock(live.elapsed)}
            </Link>
          )}
        </header>
        <aside className="border-line bg-paper max-md:fixed max-md:inset-x-0 max-md:bottom-0 max-md:z-40 max-md:border-t md:sticky md:top-0 md:flex md:h-dvh md:flex-col md:border-r">
          <Link to="/" className="hidden items-center gap-3 px-5 pt-6 pb-6 md:flex md:max-xl:justify-center md:max-xl:px-0" aria-label={t.brand}>
            <Logo size={36} detail={false} />
            <span className="hidden font-display text-[1.1rem] leading-tight font-semibold xl:block">{t.brand}</span>
          </Link>
          <div className="mb-5 hidden px-3.5 md:block">
            <Link
              to="/record"
              title={live ? t.record.live : t.newRecording}
              className={`${live ? "btn-stop" : "btn-main"} w-full md:max-xl:px-0`}
            >
              {live ? <span className="rec-dot size-2.5 rounded-full bg-white" /> : <Mic size={18} />}
              <span className="hidden xl:inline">{live ? t.record.live : t.newRecording}</span>
              {live && <span className="num hidden xl:inline">{clock(live.elapsed)}</span>}
            </Link>
          </div>
          <nav className="flex md:flex-1 md:flex-col md:gap-0.5 md:px-3.5">
            {PAGES.map(([to, key, Icon]) => (
              <NavLink
                key={key}
                to={to}
                end={to === "/"}
                title={t.nav[key]}
                className={({ isActive }) =>
                  `relative flex items-center gap-3 rounded-lg font-medium transition-colors max-md:min-w-0 max-md:flex-1 max-md:flex-col max-md:gap-0.5 max-md:px-0.5 max-md:py-2 max-md:text-[0.7rem] md:px-3 md:py-2 md:max-xl:justify-center md:max-xl:py-2.5 ${key === "record" ? "md:hidden" : ""} ${isActive ? "text-other-ink md:bg-other-soft" : "text-muted hover:text-ink md:hover:bg-fog"}`
                }
              >
                <Icon size={20} strokeWidth={1.9} />
                <span className="max-w-full truncate md:max-xl:sr-only">{t.nav[key]}</span>
                {key === "tasks" && open > 0 && (
                  <span className="num ml-auto hidden rounded-full bg-fog px-2 text-sm text-muted xl:block">{open}</span>
                )}
              </NavLink>
            ))}
          </nav>
          <div className="hidden space-y-3 px-5 pb-5 text-sm xl:block">
            {working && (
              <Link
                to={working.session ? `/meetings/${encodeURIComponent(working.session)}` : "/upload"}
                className="-mx-1.5 flex items-center gap-2.5 rounded-lg border border-line px-3 py-2 font-medium hover:bg-fog"
              >
                <span className="rec-dot size-2 shrink-0 rounded-full bg-other" />
                {t.job[working.stage]}
              </Link>
            )}
            <p className="flex items-start gap-2 text-muted">
              <LockKeyhole size={15} className="mt-0.5 shrink-0" /> {t.localOnly}
            </p>
          </div>
        </aside>
        <main className="mx-auto w-full max-w-[80rem] min-w-0 px-4 pt-6 pb-28 sm:px-8 md:pt-9 md:pb-16">
          {(!connected || status.isError) && (
            <div className="mb-6">
              <Notice tone="bad">{t.errors.network}</Notice>
            </div>
          )}
          <Routes>
            <Route path="/" element={<HomePage status={status.data} />} />
            <Route path="/record" element={<RecordPage status={status.data} />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/meetings" element={<MeetingsPage />} />
            <Route path="/meetings/:id" element={<MeetingRoute />} />
            <Route path="/tasks" element={<TasksPage />} />
            <Route path="/settings" element={<SettingsPage status={status.data} />} />
            <Route path="*" element={<HomePage status={status.data} />} />
          </Routes>
        </main>
      </div>
    </LangContext.Provider>
  );
}

/** A new meeting is a new page: player position, tab and chat start fresh. */
function MeetingRoute() {
  const { pathname } = useLocation();
  return <MeetingPage key={pathname} />;
}
