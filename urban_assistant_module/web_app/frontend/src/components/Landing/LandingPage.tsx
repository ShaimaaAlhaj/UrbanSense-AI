import React, { useState, Suspense } from 'react';
import {
  ArrowRight,
  Play,
  Activity,
  Cpu,
  Thermometer,
  ArrowUpRight,
  ShieldCheck,
  Sun,
  Moon,
  Bus,
  CheckCircle2,
  Sparkles,
  LogOut,
  Car,
  Layers,
  GraduationCap,
  MessageSquare,
  Loader2
} from 'lucide-react';

const AboutPage = React.lazy(() =>
  import('./AboutPage').then((m) => ({ default: m.AboutPage }))
);
const ProjectsPage = React.lazy(() =>
  import('./ProjectsPage').then((m) => ({ default: m.ProjectsPage }))
);
import { TrafficSimulationView } from '../Traffic/TrafficSimulationView';
import { UrbanHeatView } from '../Heat/UrbanHeatView';
// Phase 12B TASK 6: the Urban Assistant, embedded like the Heat view.
import { UrbanAssistantView } from '../Assistant/UrbanAssistantView';
import { FACTS } from '../../data/verifiedFacts';
import { SavedRuns } from './SavedRuns';

export type NavTabType = 'home' | 'about' | 'traffic' | 'heat' | 'assistant' | 'projects' | 'twin';

interface LandingPageProps {
  initialTab?: NavTabType;
  authenticatedUser?: { full_name: string; email: string } | null;
  onSignOut?: () => void;
  onExplore: () => void;
  onLaunch: () => void;
}

// 12 Drifting botanical leaves with organic swaying
const LEAF_PARTICLES = [
  { id: 1, left: '6%', delay: '0s', duration: '16s', size: 20 },
  { id: 2, left: '16%', delay: '3.5s', duration: '20s', size: 24 },
  { id: 3, left: '26%', delay: '1.2s', duration: '17s', size: 18 },
  { id: 4, left: '38%', delay: '5.0s', duration: '22s', size: 22 },
  { id: 5, left: '50%', delay: '2.0s', duration: '18s', size: 26 },
  { id: 6, left: '62%', delay: '6.5s', duration: '21s', size: 19 },
  { id: 7, left: '72%', delay: '0.8s', duration: '17s', size: 23 },
  { id: 8, left: '82%', delay: '4.2s', duration: '21s', size: 21 },
  { id: 9, left: '90%', delay: '2.8s', duration: '23s', size: 25 },
  { id: 10, left: '95%', delay: '7.5s', duration: '18s', size: 17 },
  { id: 11, left: '12%', delay: '8.5s', duration: '19s', size: 22 },
  { id: 12, left: '85%', delay: '9.0s', duration: '20s', size: 20 }
];

export const LandingPage: React.FC<LandingPageProps> = ({
  initialTab = 'home',
  authenticatedUser,
  onSignOut,
  onExplore,
  onLaunch
}) => {
  const [theme, setTheme] = useState<'day' | 'night'>('day');
  const [activeTab, setActiveTab] = useState<NavTabType>(initialTab);
  const [selectedScenario, setSelectedScenario] = useState<number>(0);
  const [currentLang, setCurrentLang] = useState<'ar' | 'en'>(() => {
    const saved = localStorage.getItem('heat-language') || localStorage.getItem('twin-language');
    return saved === 'en' ? 'en' : 'ar';
  });

  const handleLanguageChange = (lang: 'ar' | 'en') => {
    setCurrentLang(lang);
    localStorage.setItem('heat-language', lang);
    localStorage.setItem('twin-language', lang);
  };

  // Synchronize language if toggled inside the Heat iframe
  React.useEffect(() => {
    const handleMessage = (e: MessageEvent) => {
      if (e.data && e.data.type === 'heat-language-changed') {
        if (e.data.lang === 'ar' || e.data.lang === 'en') {
          setCurrentLang(e.data.lang);
        }
      }
    };
    window.addEventListener('message', handleMessage);
    return () => window.removeEventListener('message', handleMessage);
  }, []);

  // Synchronize activeTab with URL Hash (#traffic, #heat, #about, #projects, #home)
  React.useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.replace('#', '') as NavTabType;
      if (['home', 'about', 'traffic', 'heat', 'assistant', 'projects', 'twin'].includes(hash)) {
        setActiveTab(hash);
      }
    };

    if (window.location.hash) {
      handleHashChange();
    }

    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  const navigateToTab = (tab: NavTabType) => {
    setActiveTab(tab);
    window.location.hash = tab === 'home' ? '' : tab;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const isNight = theme === 'night';

  // Phase 13: a module that has been opened stays mounted and is only hidden, so moving between
  // Heat, Traffic and the Assistant keeps its conversation, map position and results.
  const [opened, setOpened] = useState<{ traffic: boolean; heat: boolean; assistant: boolean }>({
    traffic: false,
    heat: false,
    assistant: false
  });
  React.useEffect(() => {
    const key = activeTab === 'twin' ? 'traffic' : activeTab;
    if (key === 'traffic' || key === 'heat' || key === 'assistant') {
      setOpened((o) => (o[key] ? o : { ...o, [key]: true }));
    }
  }, [activeTab]);
  const trafficActive = activeTab === 'traffic' || activeTab === 'twin';

  const ar = currentLang === 'ar';
  const navTabs = [
    { id: 'home', label: currentLang === 'ar' ? 'الرئيسية' : 'Home' },
    { id: 'about', label: currentLang === 'ar' ? 'حول المشروع' : 'About' },
    { id: 'traffic', label: currentLang === 'ar' ? 'محاكاة المرور' : 'Traffic Simulation' },
    { id: 'heat', label: currentLang === 'ar' ? 'الحرارة الحضرية' : 'Urban Heat (LST)' },
    { id: 'assistant', label: currentLang === 'ar' ? 'المساعد الحضري' : 'Urban Assistant' },
    { id: 'projects', label: currentLang === 'ar' ? 'المشاريع' : 'Projects' }
  ];
  const scenarios = [
    {
      title: ar ? 'زيادة الأشجار' : 'More trees',
      desc: ar
        ? `زيادة الغطاء الشجري 3 نقاط مئوية في الخلايا المؤهلة فقط، ومساحتها ${FACTS.treesAreaKm2} كم².`
        : `Tree cover raised by 3 percentage points in eligible cells only, ${FACTS.treesAreaKm2} km² in total.`,
      statLabel: ar ? 'متوسط تغيّر حرارة السطح فيها' : 'Mean surface change there',
      statValue: `${FACTS.treesDelta} °C`,
      icon: Thermometer,
      tag: ar ? 'تقدير نموذج' : 'Model estimate',
      tab: 'heat' as NavTabType
    },
    {
      title: ar ? 'الأسطح العاكسة' : 'Cool roofs',
      desc: ar
        ? `رفع انعكاسية الأسطح 20 نقطة. النموذج يتوقع تبريداً في أغلب المناطق وزيادة حرارة في 10% من المساحة المعدّلة.`
        : 'Roof reflectance raised by 20 points. The model expects cooling in most places and warming in 10% of the modified area.',
      statLabel: ar ? 'متوسط تغيّر حرارة السطح' : 'Mean surface change',
      statValue: `${FACTS.roofsDelta} °C`,
      icon: Sun,
      tag: ar ? 'تقدير نموذج' : 'Model estimate',
      tab: 'heat' as NavTabType
    },
    {
      title: ar ? 'أولوية الباص السريع' : 'BRT signal priority',
      desc: ar
        ? `سرعة الباص في المحاكاة ${FACTS.brtBusSpeed} كم/س، وسرعة السيارات ${FACTS.brtCarSpeed} كم/س.`
        : `Simulated bus speed ${FACTS.brtBusSpeed} km/h and car speed ${FACTS.brtCarSpeed} km/h.`,
      statLabel: ar ? 'سرعة الباص السريع' : 'BRT bus speed',
      statValue: ar ? `${FACTS.brtBusSpeed} كم/س` : `${FACTS.brtBusSpeed} km/h`,
      icon: Bus,
      tag: ar ? 'محاكاة SUMO' : 'SUMO run',
      tab: 'traffic' as NavTabType
    },
    {
      title: ar ? 'إغلاق مسرب' : 'Lane closure',
      desc: ar
        ? `إغلاق مسرب واحد خفّض متوسط السرعة في المحاكاة من ${FACTS.baseSpeed} إلى ${FACTS.closureSpeed} كم/س.`
        : `Closing one lane cut the simulated mean speed from ${FACTS.baseSpeed} to ${FACTS.closureSpeed} km/h.`,
      statLabel: ar ? 'متوسط السرعة بعد الإغلاق' : 'Mean speed after closure',
      statValue: ar ? `${FACTS.closureSpeed} كم/س` : `${FACTS.closureSpeed} km/h`,
      icon: Activity,
      tag: ar ? 'محاكاة SUMO' : 'SUMO run',
      tab: 'traffic' as NavTabType
    }
  ];

  return (
    <div
      dir={currentLang === 'ar' ? 'rtl' : 'ltr'}
      className={`relative min-h-screen w-full overflow-x-hidden font-sans transition-colors duration-700 ${
        isNight
          ? 'bg-gradient-to-br from-[#060D09] via-[#091510] to-[#0A1A12] text-slate-100 selection:bg-emerald-500 selection:text-slate-950'
          : 'bg-gradient-to-br from-[#E2F5DD] via-[#EDF9EC] to-[#DCF5DA] text-slate-900 selection:bg-[#44C2D0] selection:text-white'
      }`}
    >
      {/* 1. BACKGROUND PARTICLES: GENTLY DRIFTING BOTANICAL LEAVES & SMART TRAFFIC MOBILITY FLOW */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        {/* Animated Botanical Leaves */}
        {LEAF_PARTICLES.map((leaf) => (
          <div
            key={leaf.id}
            className={`absolute -top-12 transition-opacity ${
              isNight ? 'opacity-25 text-emerald-400' : 'opacity-40 text-[#4AA883]'
            }`}
            style={{
              left: leaf.left,
              animation: `driftFall ${leaf.duration} linear infinite`,
              animationDelay: leaf.delay
            }}
          >
            <svg
              width={leaf.size}
              height={leaf.size}
              viewBox="0 0 24 24"
              fill="currentColor"
              className="transform rotate-45 drop-shadow-sm"
            >
              <path d="M17 8C8 10 5.9 16.17 3.82 21.34l1.89.66.95-2.3c.48.17.98.3 1.34.3C19 20 22 3 22 3c-1 2-8 2.25-13 3.25S2 11.5 2 13.5s1.75 3.75 1.75 3.75C7 8 17 8 17 8z" />
            </svg>
          </div>
        ))}

        {/* Ambient Smart City Traffic Mobility Flow Layer (Subtle, High-Tech, Clean) */}
        <div className="absolute inset-0 pointer-events-none overflow-hidden opacity-30 select-none">
          {/* Arterial Corridor 1 (Upper Horizontal Stream) */}
          <div className="absolute top-[32%] left-0 w-full h-[2px]">
            <svg className="w-full h-8 -top-3 absolute" preserveAspectRatio="none">
              <line
                x1="0"
                y1="16"
                x2="100%"
                y2="16"
                stroke={isNight ? 'rgba(74, 222, 128, 0.25)' : 'rgba(40, 110, 70, 0.18)'}
                strokeWidth="1.5"
                strokeDasharray="16 14"
                style={{ animation: 'trafficFlowDash 18s linear infinite' }}
              />
            </svg>
            {/* Small Sleek Cruising Sedan Eastbound */}
            <div
              className={`absolute -top-2 flex items-center gap-1 px-1.5 py-0.5 rounded-full ${
                isNight
                  ? 'bg-cyan-400/80 text-slate-950 shadow-[0_0_10px_rgba(34,211,238,0.7)]'
                  : 'bg-[#2E7752] text-white shadow-[0_0_8px_rgba(46,119,82,0.4)]'
              }`}
              style={{ animation: 'carCruiseEast 24s cubic-bezier(0.4, 0, 0.2, 1) infinite', animationDelay: '2s' }}
            >
              <div className="w-2.5 h-1.5 rounded-sm bg-white/90" />
              <div className="w-1 h-1 rounded-full bg-amber-300" />
            </div>

            {/* Small Sleek BRT Transit Bus Eastbound */}
            <div
              className={`absolute -top-2.5 flex items-center gap-1 px-2 py-0.5 rounded-sm ${
                isNight
                  ? 'bg-emerald-400/90 text-slate-950 shadow-[0_0_12px_rgba(52,211,153,0.7)]'
                  : 'bg-[#1E583C] text-white shadow-[0_0_8px_rgba(30,88,60,0.5)]'
              }`}
              style={{ animation: 'carCruiseEast 32s linear infinite', animationDelay: '14s' }}
            >
              <div className="w-4 h-1.5 rounded-sm bg-emerald-200/90" />
              <div className="w-1 h-1 rounded-full bg-cyan-300" />
            </div>
          </div>

          {/* Arterial Corridor 2 (Lower Horizontal Stream) */}
          <div className="absolute top-[72%] left-0 w-full h-[2px]">
            <svg className="w-full h-8 -top-3 absolute" preserveAspectRatio="none">
              <line
                x1="0"
                y1="16"
                x2="100%"
                y2="16"
                stroke={isNight ? 'rgba(56, 189, 248, 0.25)' : 'rgba(50, 120, 85, 0.18)'}
                strokeWidth="1.5"
                strokeDasharray="20 18"
                style={{ animation: 'trafficFlowDash 16s linear infinite reverse' }}
              />
            </svg>
            {/* Small Sleek Cruising Sedan Westbound */}
            <div
              className={`absolute -top-2 flex items-center gap-1 px-1.5 py-0.5 rounded-full ${
                isNight
                  ? 'bg-emerald-400/80 text-slate-950 shadow-[0_0_10px_rgba(52,211,153,0.7)]'
                  : 'bg-[#37855C] text-white shadow-[0_0_8px_rgba(55,133,92,0.4)]'
              }`}
              style={{ animation: 'carCruiseWest 26s cubic-bezier(0.4, 0, 0.2, 1) infinite', animationDelay: '6s' }}
            >
              <div className="w-1 h-1 rounded-full bg-amber-300" />
              <div className="w-2.5 h-1.5 rounded-sm bg-white/90" />
            </div>
          </div>
        </div>

        {/* Ambient Radial Depth Glows */}
        <div
          className={`absolute top-[-10%] right-[10%] w-[650px] h-[650px] rounded-full blur-[140px] transition-colors duration-700 ${
            isNight ? 'bg-emerald-600/15' : 'bg-[#75E2D9]/30'
          }`}
        />
        <div
          className={`absolute bottom-[5%] left-[5%] w-[600px] h-[600px] rounded-full blur-[150px] transition-colors duration-700 ${
            isNight ? 'bg-cyan-600/10' : 'bg-[#82E69F]/30'
          }`}
        />
      </div>

      {/* 2. TOP EXECUTIVE NAVBAR (Full width enriched header) */}
      <div
        className={`sticky top-0 z-40 w-full border-b backdrop-blur-md transition-colors duration-500 ${
          isNight ? 'border-emerald-500/20 bg-[#060D09]/90' : 'border-[#3B654C]/15 bg-white/80 shadow-sm'
        }`}
      >
        <header className="w-full px-3 sm:px-8 lg:px-12 py-2.5 flex items-center justify-between gap-2 sm:gap-4">
          {/* Brand Identity & Dual Pillar Badges */}
          <div
            onClick={() => navigateToTab('home')}
            className="flex items-center gap-2 sm:gap-3.5 cursor-pointer group min-w-0 sm:shrink-0"
          >
            <picture>
              <source srcSet="/logo.webp" type="image/webp" />
              <img
                src="/logo.webp"
                alt={currentLang === 'ar' ? 'شعار التوأم الرقمي الحضري لعمّان' : 'Amman Urban Digital Twin Official Logo'}
                width={120}
                height={115}
                decoding="async"
                className="w-10 h-10 sm:w-11 sm:h-11 object-contain filter drop-shadow-md group-hover:scale-105 transition-transform duration-300"
              />
            </picture>
            <div>
              <div className="flex items-center gap-2">
                <span
                  className={`text-[13px] leading-snug sm:text-base font-extrabold tracking-tight transition-colors ${
                    isNight ? 'text-white' : 'text-slate-900'
                  }`}
                >
                  {currentLang === 'ar' ? 'التوأم الرقمي الحضري لعمّان' : 'Amman Urban Digital Twin'}
                </span>
                <span
                  className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10.5px] font-mono font-medium border ${
                    isNight
                      ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                      : 'bg-[#E3F5E7] text-[#1D5E3B] border-[#BCE8CA]'
                  }`}
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  {currentLang === 'ar' ? 'مشروع بحثي' : 'Research project'}
                </span>
              </div>
              <span
                className={`hidden sm:block text-xs transition-colors ${
                  isNight ? 'text-slate-400' : 'text-slate-600'
                }`}
              >
                {currentLang === 'ar' ? 'حرارة السطح وحركة المرور والمساعد الحضري' : 'Surface heat, traffic and an urban assistant'}
              </span>
            </div>
          </div>

          {/* Navigation Anchors: 5 Integrated Modules (Enriched & Balanced) */}
          <nav
            className={`hidden xl:flex items-center gap-1 p-1.5 rounded-full backdrop-blur-md border shadow-sm transition-all ${
              isNight
                ? 'bg-[#0B1711]/85 border-emerald-500/20'
                : 'bg-white/60 border-white/80 shadow-[0_4px_16px_rgba(20,40,25,0.04)]'
            }`}
          >
            {navTabs.map((tab) => (
              <button
                key={tab.id}
                onClick={() => navigateToTab(tab.id as NavTabType)}
                className={`px-4 py-1.5 rounded-full text-xs font-semibold tracking-wide transition-all duration-200 cursor-pointer ${
                  activeTab === tab.id || (tab.id === 'traffic' && activeTab === 'twin')
                    ? 'bg-[#1E6B5C] text-white shadow-sm font-bold'
                    : isNight
                    ? 'text-slate-300 hover:text-white hover:bg-white/5'
                    : 'text-slate-700 hover:text-slate-900 hover:bg-white/50'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </nav>

          {/* Right Actions: Language Switcher (AR/EN), Day/Night Mode & Auth */}
          <div className="flex items-center gap-1.5 sm:gap-3 shrink-0">
            {/* Bilingual Language Switcher (AR / EN) */}
            <div
              className={`flex items-center gap-1 p-1 rounded-full border text-xs font-semibold backdrop-blur-md transition-all ${
                isNight
                  ? 'border-emerald-500/30 bg-[#0E2018]/80 text-emerald-300'
                  : 'border-[#2D4D37]/25 bg-white/70 text-[#1B4B32] shadow-sm'
              }`}
              aria-label="Language Selector"
            >
              <button
                type="button"
                onClick={() => handleLanguageChange('ar')}
                className={`px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-bold transition-all cursor-pointer ${
                  currentLang === 'ar'
                    ? 'bg-[#1E6B5C] text-white shadow-xs'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-300'
                }`}
                title="التحويل إلى اللغة العربية"
              >
                عربي
              </button>
              <span className="text-slate-400 text-[10px]">/</span>
              <button
                type="button"
                onClick={() => handleLanguageChange('en')}
                className={`px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-bold transition-all cursor-pointer ${
                  currentLang === 'en'
                    ? 'bg-[#1E6B5C] text-white shadow-xs'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-300'
                }`}
                title="Switch to English"
              >
                EN
              </button>
            </div>

            {/* Day / Night Mode Toggle */}
            <button
              onClick={() => {
                const next = isNight ? 'day' : 'night';
                setTheme(next);
                localStorage.setItem('twin-theme', next);
              }}
              className={`p-2 rounded-full border transition-all cursor-pointer flex items-center justify-center ${
                isNight
                  ? 'border-emerald-500/30 bg-[#0E2018]/80 text-[#FEF08A] hover:bg-emerald-500/15'
                  : 'border-[#2D4D37]/25 bg-white/60 text-[#1B4B32] hover:bg-white/90 shadow-sm'
              }`}
              title={currentLang === 'ar' ? (isNight ? 'الوضع النهاري' : 'الوضع الليلي') : isNight ? 'Switch to day mode' : 'Switch to night mode'}
            >
              {isNight ? <Sun className="w-4 h-4 text-[#FDE047]" /> : <Moon className="w-4 h-4 text-[#164E33]" />}
            </button>

            {/* Authenticated User Pill & Sign Out vs Launch CTA */}
            {authenticatedUser ? (
              <div className="flex items-center gap-2">
                <div
                  className={`hidden sm:flex items-center gap-2 px-3.5 py-1.5 rounded-full border text-xs font-semibold ${
                    isNight
                      ? 'bg-[#0E2018]/90 border-emerald-500/35 text-emerald-300'
                      : 'bg-white/75 border-white/95 text-[#142A1D] shadow-sm'
                  }`}
                >
                  <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                  <span className="font-bold">{authenticatedUser.full_name}</span>
                </div>
                {onSignOut && (
                  <button
                    onClick={onSignOut}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-red-500/30 bg-red-500/10 hover:bg-red-500/20 active:bg-red-500/30 text-red-700 text-xs font-semibold transition-all cursor-pointer shadow-sm"
                    title={currentLang === 'ar' ? 'تسجيل الخروج' : 'Sign out'}
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    <span>{currentLang === 'ar' ? 'تسجيل الخروج' : 'Sign out'}</span>
                  </button>
                )}
              </div>
            ) : (
              <button
                onClick={onLaunch}
                aria-label={currentLang === 'ar' ? 'تسجيل الدخول' : 'Sign in'}
                className="group relative inline-flex items-center gap-2 px-2 sm:px-5 py-2 rounded-full bg-gradient-to-r from-[#44C2D0] to-[#51D3BE] text-[#14261B] text-xs sm:text-[13px] font-extrabold tracking-tight shadow-md hover:scale-105 active:scale-100 transition-all duration-300 cursor-pointer"
              >
                <span className="hidden sm:inline">{currentLang === 'ar' ? 'تسجيل الدخول' : 'Sign in'}</span>
                <span className="w-5 h-5 rounded-full bg-[#182B20] text-white flex items-center justify-center transition-transform duration-300 rtl:rotate-180">
                  <ArrowRight className="w-3 h-3 stroke-[2.5]" />
                </span>
              </button>
            )}
          </div>
        </header>
        {/* Below 1280px the tabs move to a second, scrollable row (Phase 13: they were hidden) */}
        <nav aria-label={ar ? 'أقسام الموقع' : 'Site sections'} className="xl:hidden flex items-center gap-1 overflow-x-auto px-3 sm:px-8 h-11 pb-2">
          {navTabs.map((tab) => {
            const on = activeTab === tab.id || (tab.id === 'traffic' && activeTab === 'twin');
            return (
              <button
                key={tab.id}
                onClick={() => navigateToTab(tab.id as NavTabType)}
                aria-current={on ? 'page' : undefined}
                className={`shrink-0 px-3.5 h-9 rounded-full text-[13px] font-semibold cursor-pointer transition-colors ${
                  on ? 'bg-[#1E6B5C] text-white' : isNight ? 'text-slate-300 hover:bg-white/5' : 'text-slate-700 hover:bg-white/70'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* FULL SCREEN VIEW: TRAFFIC SIMULATION (SUMO) */}
      {(opened.traffic || trafficActive) && (
        <main
          hidden={!trafficActive}
          className={`relative z-10 w-full h-[calc(100dvh-var(--hdr))] overflow-hidden ${trafficActive ? '' : 'hidden'}`}
        >
          <TrafficSimulationView
            theme={theme}
            language={currentLang}
            onNavigateToHeat={() => navigateToTab('heat')}
            onBackToHome={() => navigateToTab('home')}
          />
        </main>
      )}

      {/* FULL SCREEN VIEW: URBAN HEAT ISLAND MODEL (LST) */}
      {(opened.heat || activeTab === 'heat') && (
        <main
          hidden={activeTab !== 'heat'}
          className={`relative z-10 w-full h-[calc(100dvh-var(--hdr))] overflow-hidden ${activeTab === 'heat' ? '' : 'hidden'}`}
        >
          <UrbanHeatView
            theme={theme}
            language={currentLang}
            onLanguageChange={handleLanguageChange}
            onNavigateToTraffic={() => navigateToTab('traffic')}
            onBackToHome={() => navigateToTab('home')}
          />
        </main>
      )}

      {/* FULL SCREEN VIEW: URBAN ASSISTANT (Phase 12B TASK 6)
          Same shell as the Heat view: one navigation bar above, the embedded
          page fills the rest. Theme and language are passed down and kept in
          sync over postMessage inside the component. */}
      {(opened.assistant || activeTab === 'assistant') && (
        <main
          hidden={activeTab !== 'assistant'}
          className={`relative z-10 w-full h-[calc(100dvh-var(--hdr))] overflow-hidden ${activeTab === 'assistant' ? '' : 'hidden'}`}
        >
          <UrbanAssistantView
            theme={theme}
            language={currentLang}
            onLanguageChange={handleLanguageChange}
            onNavigateToHeat={() => navigateToTab('heat')}
            onBackToHome={() => navigateToTab('home')}
          />
        </main>
      )}

      {/* FULL SCREEN VIEW: ABOUT & ARCHITECTURE SHOWCASE */}
      {activeTab === 'about' && (
        <main className="relative z-10 w-full min-h-[calc(100dvh-var(--hdr))] overflow-x-hidden">
          <Suspense
            fallback={
              <div className="flex items-center justify-center min-h-[60vh]">
                <Loader2 className="w-8 h-8 text-emerald-500 animate-spin" />
              </div>
            }
          >
            <AboutPage
              theme={theme}
              language={currentLang}
              onExplore={onExplore}
              onLaunch={() => navigateToTab('assistant')}
              onNavigateToTraffic={() => navigateToTab('traffic')}
              onNavigateToHeat={() => navigateToTab('heat')}
            />
          </Suspense>
        </main>
      )}

      {/* STANDARD PRESENTATION PAGES: HOME & PROJECTS */}
      {['home', 'projects'].includes(activeTab) && (
        <main
          id="main-content"
          tabIndex={-1}
          role="main"
          className="relative z-10 w-full px-6 sm:px-12 lg:px-16 xl:px-24 flex flex-col justify-between min-h-[calc(100dvh-var(--hdr))] focus:outline-none"
        >

        {/* ================================================================= */}
        {/* PAGE 1: HOME VIEW (Refined, Crisp, Luxury Effects, Zero Clutter)   */}
        {/* ================================================================= */}
        {activeTab === 'home' && (
          <>
            {/* 3. HERO SECTION: Smooth Elongated Robotic Arm & Hologram 3D Amman City (Full Viewport 'فل بيك') */}
            <section id="overview" className="min-h-[calc(100dvh-var(--hdr))] py-4 flex items-center grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-6">
              {/* Left Column: Crisp 2-line copy with subtle high-tech effects */}
              <div className="lg:col-span-6 xl:col-span-6 space-y-4 text-start">
                <div
                  className={`inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border text-xs font-mono tracking-wide shadow-sm backdrop-blur-md ${
                    isNight
                      ? 'bg-emerald-500/10 border-emerald-500/25 text-emerald-400'
                      : 'bg-white/60 border-white/80 text-[#1F5435]'
                  }`}
                >
                  <ShieldCheck className="w-3.5 h-3.5 text-emerald-500" />
                  <span>
                    {currentLang === 'ar'
                      ? 'مشروع بحثي عن حرارة السطح والمرور في عمّان'
                      : 'A research project on surface heat and traffic in Amman'}
                  </span>
                </div>

                <div className="space-y-1">
                  <h1
                    className={`text-4xl sm:text-5xl lg:text-[56px] font-extrabold tracking-tight leading-[1.08] ${
                      isNight ? 'text-white' : 'text-slate-900'
                    }`}
                  >
                    {currentLang === 'ar' ? 'افهم حرارة عمّان' : 'Understand Amman’s'}
                  </h1>
                  <h1 className="text-4xl sm:text-5xl lg:text-[56px] font-extrabold tracking-tight leading-[1.08] bg-gradient-to-r from-[#4A72DF] via-[#48C3CB] to-[#5BCF7B] bg-clip-text text-transparent pb-1">
                    {currentLang === 'ar' ? 'وجرّب الحلول' : 'heat, test the options'}
                  </h1>
                </div>

                <p
                  className={`text-sm sm:text-base font-normal leading-relaxed max-w-lg ${
                    isNight ? 'text-slate-300' : 'text-slate-700'
                  }`}
                >
                  {currentLang === 'ar'
                    ? 'خريطة لحرارة سطح المدينة، وسيناريوهات للتشجير والأسطح العاكسة، ونتائج محاكاة مرور لشارع الملكة رانيا، ومساعد يجاوب على أسئلتك بالعربي.'
                    : 'A map of the city’s surface heat, scenarios for trees and cool roofs, saved traffic simulations for Queen Rania Street, and an assistant that answers in Arabic.'}
                </p>

                {/* Key Metric Tickers with Subtle Elevation & Border Glow */}
                <div className="grid grid-cols-3 gap-2.5 pt-1 max-w-lg">
                  <div
                    className={`p-3 rounded-2xl border shadow-sm transition-transform duration-300 hover:scale-[1.02] text-start ${
                      isNight
                        ? 'bg-[#0B1711]/90 border-emerald-500/25'
                        : 'bg-white/55 border-white/80 shadow-[0_4px_16px_rgba(30,60,40,0.05)]'
                    }`}
                  >
                    <div className="flex items-center gap-1 text-xs font-mono font-bold mb-0.5 text-emerald-500">
                      <Layers className="w-3.5 h-3.5" />
                      <span>{currentLang === 'ar' ? 'خلايا الدراسة' : 'Study cells'}</span>
                    </div>
                    <div className={`text-xl sm:text-2xl font-black font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}>{FACTS.cells}</div>
                    <p className={`text-xs font-medium ${isNight ? 'text-slate-400' : 'text-slate-600'}`}>
                      {currentLang === 'ar' ? 'كل خلية 100 متر' : '100 m each'}
                    </p>
                  </div>

                  <div
                    className={`p-3 rounded-2xl border shadow-sm transition-transform duration-300 hover:scale-[1.02] text-start ${
                      isNight
                        ? 'bg-[#0B1711]/90 border-cyan-500/25'
                        : 'bg-white/55 border-white/80 shadow-[0_4px_16px_rgba(30,60,40,0.05)]'
                    }`}
                  >
                    <div className="flex items-center gap-1 text-xs font-mono font-bold mb-0.5 text-cyan-400">
                      <Thermometer className="w-3.5 h-3.5" />
                      <span>{currentLang === 'ar' ? 'حرارة السطح' : 'Surface heat'}</span>
                    </div>
                    <div className={`text-xl sm:text-2xl font-black font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}><bdi>{FACTS.meanLst}°C</bdi></div>
                    <p className={`text-xs font-medium ${isNight ? 'text-slate-400' : 'text-slate-600'}`}>
                      {currentLang === 'ar' ? 'متوسط صيف 2021–2025' : 'Mean, summers 2021–2025'}
                    </p>
                  </div>

                  <div
                    className={`p-3 rounded-2xl border shadow-sm transition-transform duration-300 hover:scale-[1.02] text-start ${
                      isNight
                        ? 'bg-[#0B1711]/90 border-emerald-500/25'
                        : 'bg-white/55 border-white/80 shadow-[0_4px_16px_rgba(30,60,40,0.05)]'
                    }`}
                  >
                    <div className="flex items-center gap-1 text-xs font-mono font-bold mb-0.5 text-emerald-400">
                      <Thermometer className="w-3.5 h-3.5" />
                      <span>{currentLang === 'ar' ? 'محاكاة المرور' : 'Traffic runs'}</span>
                    </div>
                    <div className={`text-xl sm:text-2xl font-black font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}>{FACTS.runs}</div>
                    <p className={`text-xs font-medium ${isNight ? 'text-slate-400' : 'text-slate-600'}`}>
                      {currentLang === 'ar' ? 'سيناريوهات محفوظة' : 'Saved scenarios'}
                    </p>
                  </div>
                </div>

                {/* Action Buttons */}
                <div className="flex flex-wrap items-center gap-3 pt-2">
                  <button
                    onClick={() => navigateToTab('assistant')}
                    className="group inline-flex items-center gap-2.5 px-6 py-3 rounded-full bg-gradient-to-r from-[#42C2D0] to-[#55D5BB] text-[#14261B] text-xs sm:text-sm font-bold tracking-tight shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer"
                  >
                    <span>{currentLang === 'ar' ? 'اسأل المساعد الحضري' : 'Ask the Urban Assistant'}</span>
                    <span className="w-5 h-5 rounded-full bg-[#182B20] text-white flex items-center justify-center transition-transform rtl:rotate-180">
                      <ArrowRight className="w-3 h-3 stroke-[2.5]" />
                    </span>
                  </button>

                  <button
                    onClick={() => {
                      const el = document.getElementById('corridor');
                      if (el) el.scrollIntoView({ behavior: 'smooth' });
                    }}
                    className={`inline-flex items-center gap-2 px-5 py-3 rounded-full border text-xs sm:text-sm font-semibold tracking-tight backdrop-blur-sm transition-all cursor-pointer shadow-sm ${
                      isNight
                        ? 'border-emerald-500/30 bg-[#0E2018]/80 text-slate-200 hover:bg-emerald-500/15'
                        : 'border-[#2D4D37]/30 bg-white/45 text-slate-800 hover:bg-white/75'
                    }`}
                  >
                    <Play className="w-3.5 h-3.5 fill-current text-emerald-500" />
                    <span>{currentLang === 'ar' ? 'نتائج محاكاة المرور' : 'Traffic simulation results'}</span>
                  </button>
                </div>
              </div>

              {/* Right Column: Restored Silky Smooth Hero Hand & 3D Amman Hologram */}
              <div className="lg:col-span-6 xl:col-span-6 flex justify-center lg:justify-end relative">
                <div className="relative w-full max-w-[640px] lg:max-w-[700px] group transform scale-105">
                  {/* Radiant Ambient Backglow */}
                  <div
                    className={`absolute inset-0 rounded-full blur-[85px] -z-10 transform scale-95 transition-colors duration-700 ${
                      isNight ? 'bg-emerald-500/25' : 'bg-[#51D3BE]/30'
                    }`}
                  />

                  {/* Restored Smooth 3D City & Robotic Hand with High Performance WebP */}
                  <picture>
                    <source srcSet="/hero-hand-smooth.webp" type="image/webp" />
                    <img
                      src="/hero-hand-smooth.webp"
                      alt={
                        currentLang === 'ar'
                          ? 'رسم توضيحي لمدينة عمّان على شاشة هاتف'
                          : 'Illustration of Amman on a phone screen'
                      }
                      width={800}
                      height={597}
                      loading="eager"
                      fetchPriority="high"
                      decoding="async"
                      className="w-full h-auto object-contain filter drop-shadow-[0_24px_45px_rgba(20,45,28,0.25)] transition-transform duration-700 ease-out group-hover:scale-[1.02] pointer-events-none select-none"
                    />
                  </picture>

                </div>
              </div>
            </section>

            {/* 3.8. DUAL-ENGINE CO-SIMULATION SHOWCASE: Clean, High-Tech, Visual Explanation */}
            <section
              id="engines"
              className={`pt-16 pb-12 border-t transition-colors ${
                isNight ? 'border-emerald-500/20' : 'border-[#3B654C]/15'
              }`}
            >
              {/* Section Header */}
              <div className="text-center max-w-3xl mx-auto space-y-2.5 mb-10">
                <div
                  className={`inline-flex items-center gap-2 px-3.5 py-1 rounded-full border text-xs font-mono font-bold tracking-wider uppercase shadow-sm ${
                    isNight
                      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                      : 'bg-white/70 border-white/90 text-[#1F5435]'
                  }`}
                >
                  <Cpu className="w-3.5 h-3.5 text-emerald-500" aria-hidden="true" />
                  <span>
                    {currentLang === 'ar'
                      ? 'أقسام المنصة'
                      : 'What the platform holds'}
                  </span>
                </div>
                <h2
                  className={`text-2xl sm:text-3xl lg:text-4xl font-extrabold tracking-tight ${
                    isNight ? 'text-white' : 'text-slate-900'
                  }`}
                >
                  {currentLang === 'ar'
                    ? 'الحرارة والمرور في مكان واحد'
                    : 'Heat and traffic in one place'}
                </h2>
                <p
                  className={`text-xs sm:text-sm max-w-xl mx-auto leading-relaxed ${
                    isNight ? 'text-slate-300' : 'text-slate-600'
                  }`}
                >
                  {currentLang === 'ar'
                    ? 'قسم للمرور يعرض نتائج محاكاة محفوظة، وقسم للحرارة يعتمد على صور الأقمار الصناعية ونموذج تنبؤي. كل قسم يعمل ببياناته الخاصة.'
                    : 'The traffic section shows saved simulation runs. The heat section uses satellite data and a predictive model. Each works from its own data.'}
                </p>
              </div>

              {/* Two Core Engine Cards: Equal, Symmetric, Ultra-Luxury Glassmorphism */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 max-w-5xl mx-auto">
                {/* Engine 1: Traffic & Mobility Twin */}
                <div
                  onClick={() => navigateToTab('traffic')}
                  className={`p-7 sm:p-8 rounded-3xl border shadow-lg transition-all duration-300 hover:scale-[1.01] cursor-pointer flex flex-col justify-between group ${
                    isNight
                      ? 'bg-gradient-to-br from-[#0B1812]/90 to-[#07130E] border-emerald-500/25 hover:border-emerald-500/50'
                      : 'bg-gradient-to-br from-white/90 to-emerald-50/40 border-white/90 shadow-[0_12px_32px_rgba(20,40,25,0.06)] hover:bg-white'
                  }`}
                >
                  <div className="space-y-5 text-start">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3.5">
                        <div
                          className={`w-12 h-12 rounded-2xl flex items-center justify-center transition-colors ${
                            isNight
                              ? 'bg-emerald-500/15 text-emerald-400 group-hover:bg-emerald-500 group-hover:text-slate-950'
                              : 'bg-emerald-100 text-[#145E3D] group-hover:bg-[#1E6B5C] group-hover:text-white'
                          }`}
                        >
                          <Car className="w-6 h-6 stroke-[2.2]" aria-hidden="true" />
                        </div>
                        <div>
                          <span className="text-[10.5px] font-mono font-bold uppercase tracking-wider text-emerald-600 dark:text-emerald-400">
                            SUMO
                          </span>
                          <h3
                            className={`text-xl font-bold tracking-tight ${
                              isNight ? 'text-white' : 'text-[#133020]'
                            }`}
                          >
                            {currentLang === 'ar' ? 'محاكاة المرور' : 'Traffic simulation'}
                          </h3>
                        </div>
                      </div>
                      <span className="w-8 h-8 rounded-full flex items-center justify-center bg-emerald-500/10 text-emerald-500 group-hover:scale-110 transition-transform">
                        <ArrowUpRight className="w-4 h-4" aria-hidden="true" />
                      </span>
                    </div>

                    {/* Quick Metric Ticker Strip */}
                    <div className="grid grid-cols-3 gap-2.5 py-3 border-y border-current/10">
                      <div>
                        <div className={`text-lg sm:text-xl font-black font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}>
                          {FACTS.baseVehicles}
                        </div>
                        <div className="text-[10px] font-mono opacity-60">
                          {currentLang === 'ar' ? 'مركبة في ساعتين' : 'Vehicles in 2 hours'}
                        </div>
                      </div>
                      <div>
                        <div className="text-lg sm:text-xl font-black font-mono text-emerald-600 dark:text-emerald-400">
                          {FACTS.baseSpeed}
                        </div>
                        <div className="text-[10px] font-mono opacity-60">
                          {currentLang === 'ar' ? 'كم/س متوسط السرعة' : 'km/h mean speed'}
                        </div>
                      </div>
                      <div>
                        <div className={`text-lg sm:text-xl font-black font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}>
                          {FACTS.runs}
                        </div>
                        <div className="text-[10px] font-mono opacity-60">
                          {currentLang === 'ar' ? 'سيناريوهات محفوظة' : 'Saved scenarios'}
                        </div>
                      </div>
                    </div>

                    {/* Crisp Bullet Highlights (Zero Text Clutter) */}
                    <div className="space-y-2 text-xs">
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" aria-hidden="true" />
                        <span>
                          {currentLang === 'ar'
                            ? 'شارع الملكة رانيا والشوارع القريبة منه'
                            : 'Queen Rania Street and the streets around it'}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" aria-hidden="true" />
                        <span>
                          {currentLang === 'ar'
                            ? 'نتائج محاكاة، وليست حركة سير مباشرة'
                            : 'Simulation results, not live traffic'}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="pt-4 mt-4 border-t border-current/10 flex items-center justify-between">
                    <span className="text-xs font-mono font-bold text-emerald-600 dark:text-emerald-400">
                      {currentLang === 'ar' ? 'افتح محاكاة المرور ←' : 'Open traffic simulation →'}
                    </span>
                    <span className="text-[11px] font-mono opacity-50">SUMO</span>
                  </div>
                </div>

                {/* Engine 2: Urban Heat Island Twin */}
                <div
                  onClick={() => navigateToTab('heat')}
                  className={`p-7 sm:p-8 rounded-3xl border shadow-lg transition-all duration-300 hover:scale-[1.01] cursor-pointer flex flex-col justify-between group ${
                    isNight
                      ? 'bg-gradient-to-br from-[#0B1812]/90 to-[#07130E] border-emerald-500/25 hover:border-emerald-500/50'
                      : 'bg-gradient-to-br from-white/90 to-cyan-50/40 border-white/90 shadow-[0_12px_32px_rgba(20,40,25,0.06)] hover:bg-white'
                  }`}
                >
                  <div className="space-y-5 text-start">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3.5">
                        <div
                          className={`w-12 h-12 rounded-2xl flex items-center justify-center transition-colors ${
                            isNight
                              ? 'bg-cyan-500/15 text-cyan-400 group-hover:bg-cyan-500 group-hover:text-slate-950'
                              : 'bg-cyan-100 text-[#0E525E] group-hover:bg-[#1E6B5C] group-hover:text-white'
                          }`}
                        >
                          <Thermometer className="w-6 h-6 stroke-[2.2]" aria-hidden="true" />
                        </div>
                        <div>
                          <span className="text-[10.5px] font-mono font-bold uppercase tracking-wider text-cyan-600 dark:text-cyan-400">
                            XGBoost AI &amp; Landsat 8/9
                          </span>
                          <h3
                            className={`text-xl font-bold tracking-tight ${
                              isNight ? 'text-white' : 'text-[#133020]'
                            }`}
                          >
                            {currentLang === 'ar' ? 'الحرارة الحضرية' : 'Urban heat'}
                          </h3>
                        </div>
                      </div>
                      <span className="w-8 h-8 rounded-full flex items-center justify-center bg-cyan-500/10 text-cyan-500 group-hover:scale-110 transition-transform">
                        <ArrowUpRight className="w-4 h-4" aria-hidden="true" />
                      </span>
                    </div>

                    {/* Quick Metric Ticker Strip */}
                    <div className="grid grid-cols-3 gap-2.5 py-3 border-y border-current/10">
                      <div>
                        <div className={`text-lg sm:text-xl font-black font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}>
                          {FACTS.cells}
                        </div>
                        <div className="text-[10px] font-mono opacity-60">
                          {currentLang === 'ar' ? 'خلية، كل خلية 100 متر' : 'cells, 100 m each'}
                        </div>
                      </div>
                      <div>
                        <div className="text-lg sm:text-xl font-black font-mono text-cyan-600 dark:text-cyan-400">
                          <bdi>{FACTS.meanLst}°C</bdi>
                        </div>
                        <div className="text-[10px] font-mono opacity-60">
                          {currentLang === 'ar' ? 'متوسط حرارة السطح' : 'Mean surface temperature'}
                        </div>
                      </div>
                      <div>
                        <div className={`text-lg sm:text-xl font-black font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}>
                          {FACTS.areaKm2}
                        </div>
                        <div className="text-[10px] font-mono opacity-60">
                          {currentLang === 'ar' ? 'كم² منطقة الدراسة' : 'km² study area'}
                        </div>
                      </div>
                    </div>

                    {/* Crisp Bullet Highlights (Zero Text Clutter) */}
                    <div className="space-y-2 text-xs">
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="w-3.5 h-3.5 text-cyan-500 shrink-0" aria-hidden="true" />
                        <span>
                          {currentLang === 'ar'
                            ? 'حرارة سطح الأرض من Landsat، صيف 2021–2025'
                            : 'Land surface temperature from Landsat, summers 2021–2025'}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="w-3.5 h-3.5 text-cyan-500 shrink-0" aria-hidden="true" />
                        <span>
                          {currentLang === 'ar'
                            ? 'سيناريوهات للأشجار والأسطح العاكسة والأرصفة'
                            : 'Scenarios for trees, cool roofs and paving'}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="pt-4 mt-4 border-t border-current/10 flex items-center justify-between">
                    <span className="text-xs font-mono font-bold text-cyan-600 dark:text-cyan-400">
                      {currentLang === 'ar' ? 'استكشف خريطة الحرارة ←' : 'Open Heat Map →'}
                    </span>
                    <span className="text-[11px] font-mono opacity-50">XGBoost</span>
                  </div>
                </div>
              </div>

              {/* 3-Step Lifecycle Workflow: Clean & Visual */}
              <div className="mt-8 grid grid-cols-1 md:grid-cols-3 gap-4 max-w-5xl mx-auto">
                {[
                  {
                    step: '01',
                    title: currentLang === 'ar' ? 'البيانات' : 'Data',
                    desc: currentLang === 'ar' ? 'صور Landsat وSentinel-2 وخرائط OpenStreetMap.' : 'Landsat and Sentinel-2 images and OpenStreetMap.'
                  },
                  {
                    step: '02',
                    title: currentLang === 'ar' ? 'السيناريو' : 'Scenario',
                    desc: currentLang === 'ar' ? 'اختر منطقة ونوع التدخل ومقداره.' : 'Choose an area, an intervention and how much of it.'
                  },
                  {
                    step: '03',
                    title: currentLang === 'ar' ? 'النتيجة' : 'Result',
                    desc: currentLang === 'ar' ? 'قارن قبل وبعد مع حدود الثقة بالنموذج.' : 'Compare before and after, with the limits of the model.'
                  }
                ].map((s, idx) => (
                  <div
                    key={idx}
                    className={`p-4 rounded-2xl border text-start flex items-start gap-3.5 ${
                      isNight
                        ? 'bg-[#0B1711]/60 border-emerald-500/15 text-slate-300'
                        : 'bg-white/60 border-white/80 text-slate-700 shadow-sm'
                    }`}
                  >
                    <span className="w-8 h-8 rounded-xl bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-mono font-black text-xs flex items-center justify-center shrink-0">
                      {s.step}
                    </span>
                    <div className="space-y-0.5">
                      <h4 className={`text-xs font-bold ${isNight ? 'text-white' : 'text-slate-900'}`}>{s.title}</h4>
                      <p className="text-[11px] opacity-75 leading-relaxed">{s.desc}</p>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* 4. SCENARIOS SECTION: 4 Core Modules with Clean 2-Line Descriptions */}
            <section id="capabilities" className={`pt-16 pb-12 border-t transition-colors ${isNight ? 'border-emerald-500/20' : 'border-[#3B654C]/15'}`}>
              <div className="text-center max-w-2xl mx-auto space-y-2 mb-8">
                <div
                  className={`inline-flex items-center gap-2 px-3 py-1 rounded-full border text-xs font-mono font-bold tracking-wider uppercase shadow-sm ${
                    isNight
                      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                      : 'bg-white/60 border-white/80 text-[#1F5435]'
                  }`}
                >
                  <Cpu className="w-3.5 h-3.5 text-emerald-500" />
                  <span>{currentLang === 'ar' ? 'أمثلة من النتائج' : 'Example results'}</span>
                </div>
                <h2 className={`text-2xl sm:text-3xl font-extrabold tracking-tight ${isNight ? 'text-white' : 'text-slate-900'}`}>
                  {currentLang === 'ar'
                    ? 'ماذا تقول السيناريوهات؟'
                    : 'What the scenarios say'}
                </h2>
                <p className={`text-xs sm:text-sm ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
                  {currentLang === 'ar'
                    ? `هذه تقديرات نماذج وليست قياسات بعد التنفيذ. متوسط خطأ نموذج الحرارة ${FACTS.modelMae} °C.`
                    : `These are model estimates, not measurements after construction. The heat model’s mean error is ${FACTS.modelMae} °C.`}
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {scenarios.map((sc, idx) => {
                  const IconComponent = sc.icon;
                  const isSelected = selectedScenario === idx;
                  return (
                    <div
                      key={idx}
                      onClick={() => {
                        setSelectedScenario(idx);
                        navigateToTab(sc.tab);
                      }}
                      className={`p-4 rounded-2xl transition-all duration-300 cursor-pointer flex flex-col justify-between border group ${
                        isSelected
                          ? isNight
                            ? 'bg-[#0B1711] border-emerald-500 shadow-md scale-[1.02]'
                            : 'bg-white border-[#44C2D0] shadow-md scale-[1.02]'
                          : isNight
                          ? 'bg-[#0B1711]/75 hover:bg-[#0E2018] border-emerald-500/15'
                          : 'bg-white/45 hover:bg-white/70 border-white/80 shadow-sm'
                      }`}
                    >
                      <div className="space-y-2 text-start">
                        <div className="flex items-center justify-between">
                          <div
                            className={`w-9 h-9 rounded-xl flex items-center justify-center transition-colors ${
                              isSelected
                                ? isNight ? 'bg-emerald-500 text-slate-950 font-bold' : 'bg-[#44C2D0] text-slate-900 font-bold'
                                : isNight ? 'bg-emerald-500/15 text-emerald-400 group-hover:bg-emerald-500/25' : 'bg-emerald-100 text-emerald-800 group-hover:bg-[#44C2D0] group-hover:text-white'
                            }`}
                          >
                            <IconComponent className="w-4 h-4 stroke-[2.2]" />
                          </div>
                          <span
                            className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                              isNight
                                ? 'bg-white/5 border-white/10 text-slate-300'
                                : 'bg-slate-100 border-slate-200 text-slate-700 font-semibold'
                            }`}
                          >
                            {sc.tag}
                          </span>
                        </div>

                        <h3 className={`text-sm font-bold ${isNight ? 'text-white' : 'text-slate-900'}`}>
                          {sc.title}
                        </h3>

                        <p className={`text-xs leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
                          {sc.desc}
                        </p>
                      </div>

                      <div className={`pt-3 mt-3 border-t flex items-center justify-between ${isNight ? 'border-white/10' : 'border-[#3B654C]/15'}`}>
                        <div>
                          <div className={`text-[10px] font-mono font-medium ${isNight ? 'text-slate-400' : 'text-slate-600'}`}>{sc.statLabel}</div>
                          <div className={`text-base font-black font-mono ${isNight ? 'text-emerald-400' : 'text-[#145E3D]'}`}><bdi>{sc.statValue}</bdi></div>
                        </div>
                        <span className="w-6 h-6 rounded-full flex items-center justify-center bg-white/10 group-hover:bg-emerald-500 group-hover:text-slate-950 transition-colors">
                          <ArrowUpRight className="w-3.5 h-3.5" />
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            {/* 5. QUEEN RANIA CORRIDOR: the saved runs themselves (Phase 13) */}
            <section id="corridor" className={`pt-10 pb-10 border-t transition-colors ${isNight ? 'border-emerald-500/20' : 'border-[#3B654C]/15'} grid grid-cols-1 lg:grid-cols-12 gap-8 items-center`}>
              <div className="lg:col-span-7 order-2 lg:order-1">
                <SavedRuns language={currentLang} isNight={isNight} />
              </div>
              <div className="lg:col-span-5 space-y-4 text-start order-1 lg:order-2">
                <h2 className={`text-2xl sm:text-3xl font-extrabold tracking-tight ${isNight ? 'text-white' : 'text-slate-900'}`}>
                  {ar ? 'شارع الملكة رانيا في المحاكاة' : 'Queen Rania Street in the simulation'}
                </h2>
                <p className={`text-sm leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-700'}`}>
                  {ar
                    ? 'كل عمود هو نتيجة تشغيلة واحدة محفوظة تغطي ساعتين من ذروة الصباح. الرقم هو متوسط سرعة المركبات في الشبكة المحاكاة كلها، وليس قياساً من الشارع.'
                    : 'Each bar is one saved run covering two morning-peak hours. The value is the mean speed of all vehicles in the simulated network, not a street measurement.'}
                </p>
                <button
                  onClick={() => navigateToTab('traffic')}
                  className="inline-flex items-center gap-2 px-6 py-2.5 rounded-full bg-gradient-to-r from-[#44C2D0] to-[#51D3BE] text-[#14261B] text-xs font-extrabold tracking-tight shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer"
                >
                  <span>{ar ? 'شاهد تفاصيل كل سيناريو' : 'See each scenario'}</span>
                  <ArrowRight className="w-3.5 h-3.5 rtl:rotate-180" />
                </button>
              </div>
            </section>

            {/* 6. FINAL CTA BANNER */}
            <section
              className={`my-8 rounded-3xl p-8 border text-center space-y-3 backdrop-blur-md shadow-xl transition-all relative overflow-hidden ${
                isNight
                  ? 'bg-gradient-to-r from-[#07130E] via-[#0A1F16] to-[#07130E] border-emerald-500/30'
                  : 'bg-gradient-to-r from-white/70 via-white/85 to-white/70 border-white/90 shadow-[0_16px_40px_rgba(20,40,25,0.08)]'
              }`}
            >
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-emerald-500/20 text-[11px] font-mono text-emerald-500 bg-emerald-500/10">
                <Sparkles className="w-3 h-3" />
                <span>{currentLang === 'ar' ? 'المساعد الحضري' : 'Urban Assistant'}</span>
              </div>
              <h2 className={`text-2xl sm:text-3xl font-extrabold tracking-tight ${isNight ? 'text-white' : 'text-slate-900'}`}>
                {currentLang === 'ar'
                  ? 'عندك سؤال عن منطقة في عمّان؟'
                  : 'Have a question about a place in Amman?'}
              </h2>
              <p className={`text-xs sm:text-sm max-w-lg mx-auto ${isNight ? 'text-slate-300' : 'text-slate-700'}`}>
                {currentLang === 'ar'
                  ? 'اسأل عن حرارة السطح، أو قارن بين منطقتين، أو ارسم منطقة على الخريطة وجرّب عليها سيناريو.'
                  : 'Ask about surface heat, compare two places, or draw an area on the map and try a scenario on it.'}
              </p>
              <div className="pt-1">
                <button
                  onClick={() => navigateToTab('assistant')}
                  className="group inline-flex items-center gap-2.5 px-8 py-3 rounded-full bg-gradient-to-r from-[#44C2D0] to-[#51D3BE] text-[#14261B] text-xs font-extrabold tracking-tight shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer"
                >
                  <span>{currentLang === 'ar' ? 'افتح المساعد' : 'Open the assistant'}</span>
                  <ArrowRight className="w-3.5 h-3.5 stroke-[2.5] group-hover:translate-x-1 transition-transform" />
                </button>
              </div>
            </section>

            {/* 6.5. SLEEK LUXURY FLOATING NAVIGATION DOCK */}
            <nav
              aria-label={currentLang === 'ar' ? 'شريط الانتقال بين صفحات المشروع' : 'Platform Modules Quick Navigation'}
              className="my-10 flex flex-col items-center justify-center gap-2.5"
            >
              <div
                className={`inline-flex flex-wrap items-center justify-center gap-1.5 p-1.5 rounded-full border shadow-xl backdrop-blur-xl transition-all duration-300 ${
                  isNight
                    ? 'bg-[#0B1812]/90 border-emerald-500/25 shadow-[0_12px_32px_rgba(0,0,0,0.5)]'
                    : 'bg-white/80 border-white/90 shadow-[0_12px_32px_rgba(20,40,25,0.07)]'
                }`}
              >
                {[
                  { id: 'home', icon: Sparkles, label: currentLang === 'ar' ? 'الرئيسية' : 'Home' },
                  { id: 'traffic', icon: Car, label: currentLang === 'ar' ? 'محاكاة المرور' : 'Traffic Simulation' },
                  { id: 'heat', icon: Thermometer, label: currentLang === 'ar' ? 'الحرارة الحضرية' : 'Urban Heat (LST)' },
                  { id: 'assistant', icon: MessageSquare, label: currentLang === 'ar' ? 'المساعد الحضري' : 'Urban Assistant' },
                  { id: 'about', icon: GraduationCap, label: currentLang === 'ar' ? 'فريق العمل والبحث' : 'About & Team' },
                  { id: 'projects', icon: Layers, label: currentLang === 'ar' ? 'المشاريع' : 'Projects' }
                ].map((item) => {
                  const ItemIcon = item.icon;
                  const isActive = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => navigateToTab(item.id as NavTabType)}
                      aria-label={`Navigate to ${item.label}`}
                      className={`inline-flex items-center gap-2 px-4 py-2 rounded-full text-xs font-bold transition-all duration-200 cursor-pointer ${
                        isActive
                          ? 'bg-[#1E6B5C] text-white shadow-md'
                          : isNight
                          ? 'text-slate-300 hover:text-white hover:bg-emerald-500/15'
                          : 'text-slate-700 hover:text-[#1E6B5C] hover:bg-emerald-50/80'
                      }`}
                    >
                      <ItemIcon className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </nav>
          </>
        )}


        {/* ================================================================= */}
        {/* PAGE 5: PROJECTS VIEW (4 Cases & Comparison Table)               */}
        {/* ================================================================= */}
        {activeTab === 'projects' && (
          <Suspense
            fallback={
              <div className="flex items-center justify-center min-h-[60vh]">
                <Loader2 className="w-8 h-8 text-emerald-500 animate-spin" />
              </div>
            }
          >
            <ProjectsPage
              theme={theme}
              language={currentLang}
              onExplore={onExplore}
              onLaunch={() => navigateToTab('assistant')}
              onNavigateToTraffic={() => navigateToTab('traffic')}
              onNavigateToHeat={() => navigateToTab('heat')}
            />
          </Suspense>
        )}

        {/* 7. EXECUTIVE FOOTER: Custom Intellectual Property & Team Attribution */}
        <footer
          role="contentinfo"
          className={`py-4 border-t flex flex-col sm:flex-row items-center justify-between text-xs font-mono transition-colors ${
            isNight ? 'border-emerald-500/20 text-slate-400' : 'border-[#3B654C]/15 text-[#4A6453]'
          }`}
        >
          <div className="flex items-center gap-2.5 font-semibold">
            <span className="w-2 h-2 rounded-full bg-emerald-500" aria-hidden="true" />
            <span>Doha Dabobash • Amman Urban Digital Twin 2026</span>
          </div>

          <div className="flex items-center gap-4 mt-2 sm:mt-0 font-sans">
            <button
              onClick={() => navigateToTab('about')}
              className={`transition-colors cursor-pointer ${isNight ? 'hover:text-emerald-400' : 'hover:text-slate-900'}`}
            >
              {currentLang === 'ar' ? 'فريق العمل والبحث' : 'Research Team'}
            </button>
            <span>•</span>
            <button
              onClick={onLaunch}
              className={`transition-colors cursor-pointer ${isNight ? 'hover:text-emerald-400' : 'hover:text-slate-900'}`}
            >
              {currentLang === 'ar' ? 'تسجيل الدخول' : 'Sign in'}
            </button>
          </div>
        </footer>
      </main>
    )}
    </div>
  );
};
