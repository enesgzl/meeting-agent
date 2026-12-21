import { useQuery } from "@tanstack/react-query";
import { FileUp, House, Library, ListChecks, Mic, Settings2 } from "lucide-react";
import { useEffect } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router";
import { api } from "./api";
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
  ["/upload", "upload", FileUp],
  ["/meetings", "meetings", Library],
  ["/tasks", "tasks", ListChecks],
  ["/settings", "settings", Settings2],
] as const;

/** Two voices around a centre line: the time line, at logo size. */
export function Logo({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 34 34" aria-hidden>
      <g fill="var(--color-me)">
        <rect x="3" y="11" width="4" height="5" />
        <rect x="9" y="4" width="4" height="12" />
        <rect x="15" y="8" width="4" height="8" />
        <rect x="21" y="13" width="4" height="3" />
      </g>
      <g fill="var(--color-other)">
        <rect x="9" y="18" width="4" height="4" />
        <rect x="15" y="18" width="4" height="7" />
        <rect x="21" y="18" width="4" height="12" />
        <rect x="27" y="18" width="4" height="6" />
      </g>
    </svg>
  );
}

export function App() {
  const status = useQuery({ queryKey: ["status"], queryFn: api.status });
  const lang = status.data?.language ?? "tr";
  const t = texts[lang];
  const { live, job, connected } = useLive();
  const { pathname } = useLocation();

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
      <div className="md:grid md:min-h-dvh md:grid-cols-[13.5rem_1fr]">
        <aside className="bg-petrol text-white max-md:fixed max-md:inset-x-0 max-md:bottom-0 max-md:z-40 md:sticky md:top-0 md:flex md:h-dvh md:flex-col">
          <Link to="/" className="hidden items-center gap-2.5 px-5 pt-6 pb-7 md:flex">
            <Logo />
            <span className="font-display text-lg leading-tight font-semibold">{t.brand}</span>
          </Link>
          <nav className="flex md:flex-col md:gap-0.5 md:px-3">
            {PAGES.map(([to, key, Icon]) => (
              <NavLink
                key={key}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg font-medium transition-colors max-md:min-w-0 max-md:flex-1 max-md:flex-col max-md:gap-0.5 max-md:px-1 max-md:py-2 max-md:text-[0.7rem] md:px-3 md:py-2.5 ${isActive ? "bg-white/14 text-white" : "text-white/75 hover:bg-white/8 hover:text-white"}`
                }
              >
                <Icon size={20} strokeWidth={1.9} />
                <span className="max-w-full truncate">{t.nav[key]}</span>
              </NavLink>
            ))}
          </nav>
          <div className="mt-auto hidden space-y-3 px-5 pb-6 text-sm md:block">
            {live && pathname !== "/record" && (
              <Link to="/record" className="flex items-center gap-2 rounded-lg bg-brick px-3 py-2 font-semibold">
                <span className="rec-dot size-2.5 rounded-full bg-white" />
                {t.record.live} <span className="num ml-auto">{clock(live.elapsed)}</span>
              </Link>
            )}
            {working && (
              <Link
                to={working.session ? `/meetings/${encodeURIComponent(working.session)}` : "/upload"}
                className="block rounded-lg bg-white/10 px-3 py-2 hover:bg-white/16"
              >
                {t.job[working.stage]}
              </Link>
            )}
            <p className="text-white/65">{t.localOnly}</p>
          </div>
        </aside>
        <main className="mx-auto w-full max-w-[82rem] min-w-0 px-4 pt-7 pb-28 sm:px-8 md:pt-10 md:pb-16">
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
