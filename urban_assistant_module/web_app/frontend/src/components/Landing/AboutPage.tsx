import React from 'react';
import {
  ShieldCheck,
  Network,
  GraduationCap,
  Layers,
  Thermometer,
  ArrowRight,
  Database,
  BarChart3,
  FileCode2,
  Compass,
  GitBranch,
  Car,
  Mail,
  Users,
  Building2
} from 'lucide-react';
import { FACTS } from '../../data/verifiedFacts';

interface AboutPageProps {
  theme: 'day' | 'night';
  language?: 'ar' | 'en';
  onExplore?: () => void;
  onLaunch: () => void;
  onNavigateToTraffic?: () => void;
  onNavigateToHeat?: () => void;
}

export const AboutPage: React.FC<AboutPageProps> = ({
  theme,
  language = 'ar',
  onLaunch,
  onNavigateToTraffic,
  onNavigateToHeat
}) => {
  const isNight = theme === 'night';
  const t = (ar: string, en: string) => (language === 'ar' ? ar : en);

  const pillars = [
    {
      title: t('حرارة السطح', 'Surface heat'),
      desc: t(
        'حرارة سطح الأرض من صور Landsat لصيف 2021–2025، على شبكة خلايا كل واحدة منها 100 متر.',
        'Land surface temperature from Landsat, summers 2021–2025, on a grid of 100 m cells.'
      ),
      icon: Thermometer,
      stat: FACTS.cells,
      statLabel: t('خلية', 'cells')
    },
    {
      title: t('سيناريوهات التبريد', 'Cooling scenarios'),
      desc: t(
        'نموذج تنبؤي يقدّر تغيّر حرارة السطح عند زيادة الأشجار أو انعكاسية الأسطح والأرصفة.',
        'A predictive model estimates how surface heat changes with more trees, cool roofs or reflective paving.'
      ),
      icon: BarChart3,
      stat: `±${FACTS.modelMae} °C`,
      statLabel: t('متوسط خطأ النموذج', 'mean model error')
    },
    {
      title: t('محاكاة المرور', 'Traffic simulation'),
      desc: t(
        'نتائج محفوظة من برنامج SUMO لشارع الملكة رانيا وما حوله خلال ساعتين من ذروة الصباح.',
        'Saved SUMO results for Queen Rania Street and its surroundings over two morning-peak hours.'
      ),
      icon: Car,
      stat: FACTS.runs,
      statLabel: t('سيناريوهات', 'scenarios')
    },
    {
      title: t('المساعد الحضري', 'Urban Assistant'),
      desc: t(
        'يجاوب بالعربي عن الحرارة والأولوية والسيناريوهات، ويوضّح ما لا تغطيه البيانات.',
        'Answers in Arabic about heat, priority and scenarios, and says what the data does not cover.'
      ),
      icon: Network,
      stat: `${FACTS.areaKm2}`,
      statLabel: t('كم² منطقة الدراسة', 'km² study area')
    }
  ];

  const trafficHighlights = [
    { label: t('النطاق', 'Scope'), value: t('شارع الملكة رانيا وما حوله', 'Queen Rania Street and surroundings') },
    { label: t('البرنامج', 'Software'), value: 'SUMO' },
    { label: t('المدة المحاكاة', 'Simulated period'), value: t('ساعتان من ذروة الصباح', 'Two morning-peak hours') },
    { label: t('المرجع', 'Reference'), value: t('قراءة واحدة من TomTom ليلاً', 'One TomTom reading, at night') }
  ];

  const heatHighlights = [
    { label: t('حجم الخلية', 'Cell size'), value: t('100 متر', '100 m') },
    { label: t('عدد الخلايا', 'Cells'), value: FACTS.cells },
    { label: t('النموذج', 'Model'), value: 'XGBoost' },
    { label: t('مصدر الحرارة', 'Heat source'), value: t('صيف 2021–2025، Landsat 8/9', 'Landsat 8/9, summers 2021–2025') }
  ];

  const techStack = [
    { name: 'SUMO', category: t('محاكاة المرور', 'Traffic simulation'), icon: Layers },
    { name: 'Python', category: t('الخدمة الخلفية', 'Backend service'), icon: FileCode2 },
    { name: 'XGBoost', category: t('نموذج الحرارة', 'Heat model'), icon: BarChart3 },
    { name: 'Landsat, Sentinel-2', category: t('صور الأقمار الصناعية', 'Satellite data'), icon: Database },
    { name: 'React, TypeScript', category: t('واجهة الموقع', 'Website'), icon: Compass },
    { name: 'OpenStreetMap', category: t('الشوارع والحدود', 'Streets and boundaries'), icon: GitBranch }
  ];

  return (
    <article
      id="main-content"
      tabIndex={-1}
      aria-label="About Amman Urban Digital Twin Research Project"
      className="w-full space-y-16 py-8 px-6 sm:px-12 lg:px-16 xl:px-24 transition-colors focus:outline-none"
    >
      {/* 1. HERO SECTION: Full Screen Soft Architectural Banner */}
      <header className="text-center max-w-5xl mx-auto space-y-4">
        <div
          className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full border text-xs font-mono font-bold  shadow-sm ${
            isNight
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
              : 'bg-white/70 border-white/90 text-[#1F5435] shadow-[0_2px_12px_rgba(30,107,92,0.06)]'
          }`}
        >
          <GraduationCap className="w-4 h-4 text-emerald-500" aria-hidden="true" />
          <span>{t('مشروع تخرّج، 2026', 'Graduation project, 2026')}</span>
        </div>

        <div className="space-y-1">
          <h1
            className={`text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight ${
              isNight ? 'text-white' : 'text-[#133020]'
            }`}
          >
            {t('التوأم الرقمي الحضري لعمّان', 'Amman Urban Digital Twin')}
          </h1>
          <p className="text-3xl sm:text-4xl lg:text-5xl font-extrabold bg-gradient-to-r from-[#4A72DF] via-[#48C3CB] to-[#5BCF7B] bg-clip-text text-transparent pb-1">
            {t('حرارة المدينة وحركة المرور', 'City heat and traffic')}
          </p>
        </div>

        <p
          className={`text-sm sm:text-base lg:text-lg leading-relaxed max-w-3xl mx-auto font-normal ${
            isNight ? 'text-slate-300' : 'text-slate-700'
          }`}
        >
          {t(
            'مشروع بحثي يجمع خريطة لحرارة سطح عمّان، وسيناريوهات للتبريد، ومحاكاة لحركة المرور في شارع الملكة رانيا، مع مساعد يجاوب على الأسئلة بالعربي.',
            'A research project that brings together a surface heat map of Amman, cooling scenarios, a traffic simulation of Queen Rania Street, and an assistant that answers questions in Arabic.'
          )}
        </p>

        <nav aria-label="Quick module navigation" className="flex flex-wrap items-center justify-center gap-3 pt-2">
          {onNavigateToTraffic && (
            <button
              onClick={onNavigateToTraffic}
              aria-label="Open Traffic Simulation module"
              className={`px-5 py-2.5 rounded-full text-xs font-bold font-mono transition-all cursor-pointer border shadow-sm flex items-center gap-2 ${
                isNight
                  ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300 hover:bg-emerald-500/25'
                  : 'bg-white/75 border-white/90 text-[#1F5435] hover:bg-white'
              }`}
            >
              <Car className="w-3.5 h-3.5 text-emerald-500" aria-hidden="true" />
              <span>{t('محاكاة المرور', 'Traffic simulation')}</span>
            </button>
          )}
          {onNavigateToHeat && (
            <button
              onClick={onNavigateToHeat}
              aria-label="Open Urban Heat Island module"
              className={`px-5 py-2.5 rounded-full text-xs font-bold font-mono transition-all cursor-pointer border shadow-sm flex items-center gap-2 ${
                isNight
                  ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300 hover:bg-emerald-500/25'
                  : 'bg-white/75 border-white/90 text-[#1F5435] hover:bg-white'
              }`}
            >
              <Thermometer className="w-3.5 h-3.5 text-emerald-500" aria-hidden="true" />
              <span>{t('الحرارة الحضرية', 'Urban heat')}</span>
            </button>
          )}
        </nav>
      </header>

      {/* 2. THE FOUR SYSTEM PILLARS: Balanced Traffic & Heat */}
      <section aria-labelledby="pillars-heading" className="space-y-6">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <div
            className={`inline-flex items-center gap-2 px-3 py-1 rounded-full border text-xs font-mono font-bold  shadow-sm ${
              isNight
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                : 'bg-white/60 border-white/80 text-[#1F5435]'
            }`}
          >
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-500" aria-hidden="true" />
            <span>{t('أقسام المشروع', 'Project parts')}</span>
          </div>
          <h2 id="pillars-heading" className={`text-2xl sm:text-3xl font-extrabold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
            {t('ماذا يحتوي المشروع؟', 'What the project contains')}
          </h2>
          <p className={`text-xs sm:text-sm ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
            {t('كل قسم يعتمد على بياناته الخاصة، وكل رقم له مصدر.', 'Each part uses its own data, and every number has a source.')}
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {pillars.map((pil, idx) => {
            const Icon = pil.icon;
            return (
              <div
                key={idx}
                className={`p-6 rounded-3xl border shadow-sm transition-all duration-300 hover:scale-[1.02] flex flex-col justify-between ${
                  isNight
                    ? 'bg-[#0B1812]/80 border-emerald-500/20 hover:border-emerald-500/50'
                    : 'bg-white/60 backdrop-blur-md border-white/85 shadow-[0_8px_24px_rgba(20,40,25,0.05)] hover:bg-white/80'
                }`}
              >
                <div className="space-y-3.5 text-start">
                  <div className="w-12 h-12 rounded-2xl bg-[#D6F3E0] text-[#208351] flex items-center justify-center">
                    <Icon className="w-6 h-6 stroke-[2.2]" aria-hidden="true" />
                  </div>
                  <h3 className={`text-base font-bold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
                    {pil.title}
                  </h3>
                  <p className={`text-xs leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
                    {pil.desc}
                  </p>
                </div>

                <div className={`pt-4 mt-4 border-t flex items-baseline justify-between ${isNight ? 'border-white/10' : 'border-[#3B654C]/15'}`}>
                  <div className="text-xl font-black font-mono text-emerald-400">
                    <bdi>{pil.stat}</bdi>
                  </div>
                  <div className={`text-[10.5px] font-mono ${isNight ? 'text-slate-400' : 'text-slate-600'}`}>
                    {pil.statLabel}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 2.5. END-TO-END RESEARCH & SIMULATION PIPELINE */}
      <section aria-labelledby="pipeline-heading" className="space-y-6">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <div
            className={`inline-flex items-center gap-2 px-3 py-1 rounded-full border text-xs font-mono font-bold  shadow-sm ${
              isNight
                ? 'bg-cyan-500/10 border-cyan-500/30 text-cyan-300'
                : 'bg-white/60 border-white/80 text-[#1F5435]'
            }`}
          >
            <GitBranch className="w-3.5 h-3.5 text-cyan-500" aria-hidden="true" />
            <span>{t('خطوات العمل', 'How it works')}</span>
          </div>
          <h2 id="pipeline-heading" className={`text-2xl sm:text-3xl font-extrabold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
            {t('من البيانات إلى الجواب', 'From data to answer')}
          </h2>
          <p className={`text-xs sm:text-sm ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
            {t('ثلاث خطوات تمر بها كل نتيجة على الموقع.', 'The three steps behind every result on the site.')}
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div
            className={`p-6 rounded-3xl border transition-all ${
              isNight
                ? 'bg-[#0B1812]/80 border-emerald-500/20'
                : 'bg-white/60 backdrop-blur-md border-white/85 shadow-[0_8px_24px_rgba(20,40,25,0.05)]'
            }`}
          >
            <div className="w-10 h-10 rounded-xl bg-emerald-500/15 text-emerald-500 flex items-center justify-center mb-3 font-mono font-bold text-sm">
              01
            </div>
            <h3 className={`text-base font-bold mb-1.5 ${isNight ? 'text-white' : 'text-[#133020]'}`}>
              {t('جمع البيانات', 'Collect the data')}
            </h3>
            <p className={`text-xs leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
              {t('صور Landsat وSentinel-2 لحرارة السطح والغطاء، والشوارع والحدود من OpenStreetMap.', 'Landsat and Sentinel-2 images for surface heat and land cover, and streets and boundaries from OpenStreetMap.')}
            </p>
          </div>

          <div
            className={`p-6 rounded-3xl border transition-all ${
              isNight
                ? 'bg-[#0B1812]/80 border-cyan-500/20'
                : 'bg-white/60 backdrop-blur-md border-white/85 shadow-[0_8px_24px_rgba(20,40,25,0.05)]'
            }`}
          >
            <div className="w-10 h-10 rounded-xl bg-cyan-500/15 text-cyan-400 flex items-center justify-center mb-3 font-mono font-bold text-sm">
              02
            </div>
            <h3 className={`text-base font-bold mb-1.5 ${isNight ? 'text-white' : 'text-[#133020]'}`}>
              {t('النمذجة', 'Model')}
            </h3>
            <p className={`text-xs leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
              {t('نموذج XGBoost يقدّر تغيّر حرارة السطح، وبرنامج SUMO يحاكي حركة المركبات. النموذجان منفصلان.', 'An XGBoost model estimates surface heat change and SUMO simulates vehicles. The two models are separate.')}
            </p>
          </div>

          <div
            className={`p-6 rounded-3xl border transition-all ${
              isNight
                ? 'bg-[#0B1812]/80 border-emerald-500/20'
                : 'bg-white/60 backdrop-blur-md border-white/85 shadow-[0_8px_24px_rgba(20,40,25,0.05)]'
            }`}
          >
            <div className="w-10 h-10 rounded-xl bg-emerald-500/15 text-emerald-500 flex items-center justify-center mb-3 font-mono font-bold text-sm">
              03
            </div>
            <h3 className={`text-base font-bold mb-1.5 ${isNight ? 'text-white' : 'text-[#133020]'}`}>
              {t('النتيجة وحدودها', 'The result and its limits')}
            </h3>
            <p className={`text-xs leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
              {t('كل نتيجة تظهر مع مصدرها وفترتها ومساحة تغطيتها. النتائج للدراسة، وليست بيانات رسمية.', 'Each result appears with its source, period and coverage. Results are for research and are not official data.')}
            </p>
          </div>
        </div>
      </section>

      {/* 3. DUAL SPECIALIZATION DEEP DIVE: TRAFFIC & HEAT SIDE-BY-SIDE */}
      <section aria-labelledby="domains-heading" className="space-y-6">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <h2 id="domains-heading" className={`text-2xl sm:text-3xl font-extrabold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
            {t('تفاصيل القسمين', 'The two sections in detail')}
          </h2>
          <p className={`text-xs sm:text-sm ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
            {t('المواصفات الأساسية لكل قسم.', 'The main specifications of each section.')}
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Traffic Simulation Domain */}
          <div
            className={`p-7 rounded-3xl border transition-all ${
              isNight
                ? 'bg-[#0B1812]/80 border-emerald-500/20'
                : 'bg-white/60 backdrop-blur-md border-white/85 shadow-[0_8px_24px_rgba(20,40,25,0.05)]'
            }`}
          >
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-[#D6F3E0] text-[#208351] flex items-center justify-center">
                <Car className="w-5 h-5 stroke-[2.2]" aria-hidden="true" />
              </div>
              <div>
                <h3 className={`text-base font-bold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
                  {t('محاكاة المرور', 'Traffic simulation')}
                </h3>
                <span className="text-[11px] font-mono text-slate-500">{t('شارع الملكة رانيا العبدالله', 'Queen Rania Al-Abdullah Street')}</span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-5">
              {trafficHighlights.map((item, idx) => (
                <div
                  key={idx}
                  className={`p-3 rounded-2xl border ${
                    isNight ? 'bg-black/20 border-white/5' : 'bg-white/50 border-white/70'
                  }`}
                >
                  <div className="text-xs text-slate-500">{item.label}</div>
                  <div className={`text-xs font-bold font-mono mt-0.5 ${isNight ? 'text-slate-200' : 'text-slate-800'}`}>
                    <bdi>{item.value}</bdi>
                  </div>
                </div>
              ))}
            </div>

            {onNavigateToTraffic && (
              <button
                onClick={onNavigateToTraffic}
                aria-label="Launch interactive traffic simulation"
                className="inline-flex items-center gap-2 text-xs font-bold text-[#208351] dark:text-emerald-400 hover:underline cursor-pointer"
              >
                <span>{t('افتح محاكاة المرور', 'Open the traffic simulation')}</span>
                <ArrowRight className="w-3.5 h-3.5 rtl:rotate-180" aria-hidden="true" />
              </button>
            )}
          </div>

          {/* Urban Heat Domain */}
          <div
            className={`p-7 rounded-3xl border transition-all ${
              isNight
                ? 'bg-[#0B1812]/80 border-emerald-500/20'
                : 'bg-white/60 backdrop-blur-md border-white/85 shadow-[0_8px_24px_rgba(20,40,25,0.05)]'
            }`}
          >
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-[#D6F3E0] text-[#208351] flex items-center justify-center">
                <Thermometer className="w-5 h-5 stroke-[2.2]" aria-hidden="true" />
              </div>
              <div>
                <h3 className={`text-base font-bold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
                  {t('الحرارة الحضرية', 'Urban heat')}
                </h3>
                <span className="text-[11px] font-mono text-slate-500">{t('منطقة الدراسة في عمّان', 'The study area in Amman')}</span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-5">
              {heatHighlights.map((item, idx) => (
                <div
                  key={idx}
                  className={`p-3 rounded-2xl border ${
                    isNight ? 'bg-black/20 border-white/5' : 'bg-white/50 border-white/70'
                  }`}
                >
                  <div className="text-xs text-slate-500">{item.label}</div>
                  <div className={`text-xs font-bold font-mono mt-0.5 ${isNight ? 'text-slate-200' : 'text-slate-800'}`}>
                    <bdi>{item.value}</bdi>
                  </div>
                </div>
              ))}
            </div>

            {onNavigateToHeat && (
              <button
                onClick={onNavigateToHeat}
                aria-label="Launch interactive urban heat explorer"
                className="inline-flex items-center gap-2 text-xs font-bold text-[#208351] dark:text-emerald-400 hover:underline cursor-pointer"
              >
                <span>{t('افتح الحرارة الحضرية', 'Open urban heat')}</span>
                <ArrowRight className="w-3.5 h-3.5 rtl:rotate-180" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      </section>

      {/* 4. TECHNICAL ARCHITECTURE */}
      <section aria-labelledby="tech-heading" className="space-y-6">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <h2 id="tech-heading" className={`text-2xl sm:text-3xl font-extrabold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
            {t('الأدوات والبيانات', 'Tools and data')}
          </h2>
          <p className={`text-xs sm:text-sm ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
            {t('أدوات مفتوحة المصدر وبيانات عامة.', 'Open-source tools and public data.')}
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
          {techStack.map((tech, idx) => {
            const Icon = tech.icon;
            return (
              <div
                key={idx}
                className={`p-4 rounded-2xl border text-center space-y-2 transition-transform duration-300 hover:scale-105 ${
                  isNight
                    ? 'bg-[#0B1812]/80 border-emerald-500/20'
                    : 'bg-white/60 border-white/80 shadow-sm'
                }`}
              >
                <div className="w-10 h-10 mx-auto rounded-xl bg-[#D6F3E0] text-[#208351] flex items-center justify-center">
                  <Icon className="w-5 h-5" aria-hidden="true" />
                </div>
                <div className={`text-xs font-bold font-mono ${isNight ? 'text-white' : 'text-slate-900'}`}>
                  {tech.name}
                </div>
                <div className="text-[10px] text-slate-500 font-mono">
                  {tech.category}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* ================================================================= */}
      {/* 5. CONNECT US: Luxurious & Professional Team Section              */}
      {/* ================================================================= */}
      <section
        id="connect-us"
        aria-labelledby="connect-heading"
        className={`pt-12 pb-8 border-t transition-colors ${
          isNight ? 'border-emerald-500/20' : 'border-[#3B654C]/15'
        }`}
      >
        <div className="text-center max-w-3xl mx-auto space-y-3 mb-12">
          <div
            className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full border text-xs font-mono font-bold  shadow-sm ${
              isNight
                ? 'bg-gradient-to-r from-emerald-500/15 to-cyan-500/15 border-emerald-500/30 text-emerald-300'
                : 'bg-white/70 border-white/90 text-[#1F5435] shadow-sm'
            }`}
          >
            <Users className="w-4 h-4 text-emerald-500" aria-hidden="true" />
            <span>{t('فريق المشروع', 'Project team')}</span>
          </div>
          <h2
            id="connect-heading"
            className={`text-3xl sm:text-4xl font-extrabold tracking-tight ${
              isNight ? 'text-white' : 'text-[#133020]'
            }`}
          >
            {t('الفريق', 'The team')}
          </h2>
          <p className={`text-sm sm:text-base leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
            {t('مشروع تخرّج يجمع هندسة المرور والاستشعار عن بُعد وتعلّم الآلة.', 'A graduation project combining traffic engineering, remote sensing and machine learning.')}
          </p>
        </div>

        {/* Team Grid: Symmetrical 3-Column Luxury Side-by-Side Layout (Equal Standing for All 3 Members) */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 items-stretch max-w-6xl mx-auto">
          {/* 1. Doha Dabobash */}
          <div
            className={`p-7 sm:p-8 rounded-3xl border shadow-lg flex flex-col justify-between transition-all duration-300 hover:scale-[1.02] ${
              isNight
                ? 'bg-[#0B1812]/90 border-emerald-500/25 hover:border-emerald-500/50'
                : 'bg-white/85 backdrop-blur-md border-white/90 shadow-[0_10px_30px_rgba(20,40,25,0.06)] hover:bg-white'
            }`}
          >
            <div className="space-y-4 text-start">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3.5">
                  <div className="w-14 h-14 rounded-2xl bg-gradient-to-tr from-[#1E6B5C] to-[#48C3CB] text-white flex items-center justify-center font-black font-mono text-lg shadow-md ring-2 ring-emerald-500/20">
                    DD
                  </div>
                  <div>
                    <h3 className={`text-lg sm:text-xl font-bold tracking-tight ${isNight ? 'text-white' : 'text-[#133020]'}`}>
                      Doha Dabobash
                    </h3>
                    <p className="text-[11px] font-mono font-semibold text-[#1E6B5C] dark:text-emerald-400">
                      {t('هندسة المنصة ومحاكاة المرور', 'Full-Stack & SUMO Traffic Engineer')}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <a
                    href="https://www.linkedin.com/in/doha-ziad"
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label="LinkedIn profile of Doha Dabobash"
                    className="p-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-600 dark:text-emerald-300 transition-colors"
                  >
                    <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.46 8.76a1.6 1.6 0 1 0 0-3.2 1.6 1.6 0 0 0 0 3.2m1.39 9.74v-8.37H5.07v8.37h2.78z"/>
                    </svg>
                  </a>
                  <a
                    href="mailto:contact@amman-twin.jo?subject=Inquiry - Doha Dabobash"
                    aria-label="Send email to Doha Dabobash"
                    className="p-2 rounded-full border border-emerald-500/20 hover:bg-emerald-500/10 text-emerald-500 transition-colors"
                  >
                    <Mail className="w-4 h-4" aria-hidden="true" />
                  </a>
                </div>
              </div>

              <p className={`text-xs sm:text-[13px] leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
                {t('بناء محاكاة المرور في SUMO وخوارزميات TraCI واستخراج بيانات الشوارع، وتصميم المنصة المتكاملة وتطويرها.', 'Engineered the core microscopic SUMO traffic simulation, TraCI Python algorithms, road network data extraction pipelines, and designed & developed the complete integrated full-stack web platform.')}
              </p>
            </div>

            <div className="flex flex-wrap gap-1.5 pt-4 mt-4 border-t border-emerald-500/15">
              {['SUMO Microscopic Engine', 'TraCI Python Control', 'Data Extraction', 'Full-Stack Architecture', 'System Integration'].map((skill, sIdx) => (
                <span
                  key={sIdx}
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono ${
                    isNight ? 'bg-white/5 text-emerald-300 border border-emerald-500/20' : 'bg-emerald-50 text-[#143B25] border border-emerald-200'
                  }`}
                >
                  {skill}
                </span>
              ))}
            </div>
          </div>

          {/* 2. Shaimaa Alhaj */}
          <div
            className={`p-7 sm:p-8 rounded-3xl border shadow-lg flex flex-col justify-between transition-all duration-300 hover:scale-[1.02] ${
              isNight
                ? 'bg-[#0B1812]/90 border-emerald-500/25 hover:border-emerald-500/50'
                : 'bg-white/85 backdrop-blur-md border-white/90 shadow-[0_10px_30px_rgba(20,40,25,0.06)] hover:bg-white'
            }`}
          >
            <div className="space-y-4 text-start">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3.5">
                  <div className="w-14 h-14 rounded-2xl bg-gradient-to-tr from-[#1E6B5C] to-[#48C3CB] text-white flex items-center justify-center font-black font-mono text-lg shadow-md ring-2 ring-emerald-500/20">
                    SA
                  </div>
                  <div>
                    <h3 className={`text-lg sm:text-xl font-bold tracking-tight ${isNight ? 'text-white' : 'text-[#133020]'}`}>
                      Shaimaa Alhaj
                    </h3>
                    <p className="text-[11px] font-mono font-semibold text-[#1E6B5C] dark:text-emerald-400">
                      {t('هندسة الحرارة الحضرية وموقعها', 'Urban Heat & Thermal Web Engineer')}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <a
                    href="https://www.linkedin.com/in/shaimaa-alhaj/"
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label="LinkedIn profile of Shaimaa Alhaj"
                    className="p-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-600 dark:text-emerald-300 transition-colors"
                  >
                    <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.46 8.76a1.6 1.6 0 1 0 0-3.2 1.6 1.6 0 0 0 0 3.2m1.39 9.74v-8.37H5.07v8.37h2.78z"/>
                    </svg>
                  </a>
                  <a
                    href="mailto:contact@amman-twin.jo?subject=Inquiry - Shaimaa Alhaj"
                    aria-label="Send email to Shaimaa Alhaj"
                    className="p-2 rounded-full border border-emerald-500/20 hover:bg-emerald-500/10 text-emerald-500 transition-colors"
                  >
                    <Mail className="w-4 h-4" aria-hidden="true" />
                  </a>
                </div>
              </div>

              <p className={`text-xs sm:text-[13px] leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
                {t('تطوير نموذج الحرارة الحضرية ومعالجة صور الأقمار الصناعية وتحليلات XGBoost، وتصميم موقع الحرارة الحضرية وتطويره.', 'Developed the complete Urban Heat Island (LST) predictive model, satellite remote sensing pipelines, XGBoost microclimate analytics, and designed & developed the dedicated Urban Heat web application interface.')}
              </p>
            </div>

            <div className="flex flex-wrap gap-1.5 pt-4 mt-4 border-t border-emerald-500/15">
              {['Urban Heat (LST)', 'XGBoost ML', 'Satellite Remote Sensing', 'Heat Web Application', 'Spatial GIS Analytics'].map((skill, sIdx) => (
                <span
                  key={sIdx}
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono ${
                    isNight ? 'bg-white/5 text-emerald-300 border border-emerald-500/20' : 'bg-emerald-50 text-[#143B25] border border-emerald-200'
                  }`}
                >
                  {skill}
                </span>
              ))}
            </div>
          </div>

          {/* 3. Toqa Abu Herra */}
          <div
            className={`p-7 sm:p-8 rounded-3xl border shadow-lg flex flex-col justify-between transition-all duration-300 hover:scale-[1.02] ${
              isNight
                ? 'bg-[#0B1812]/90 border-emerald-500/25 hover:border-emerald-500/50'
                : 'bg-white/85 backdrop-blur-md border-white/90 shadow-[0_10px_30px_rgba(20,40,25,0.06)] hover:bg-white'
            }`}
          >
            <div className="space-y-4 text-start">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3.5">
                  <div className="w-14 h-14 rounded-2xl bg-gradient-to-tr from-[#1E6B5C] to-[#48C3CB] text-white flex items-center justify-center font-black font-mono text-lg shadow-md ring-2 ring-emerald-500/20">
                    TH
                  </div>
                  <div>
                    <h3 className={`text-lg sm:text-xl font-bold tracking-tight ${isNight ? 'text-white' : 'text-[#133020]'}`}>
                      Toqa Abu Herra
                    </h3>
                    <p className="text-[11px] font-mono font-semibold text-[#1E6B5C] dark:text-emerald-400">
                      {t('هندسة سيناريوهات المرور والواجهة', 'Traffic Scenarios & Interface Engineer')}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <a
                    href="https://www.linkedin.com/in/toqa-abu-herra-a19628314/"
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label="LinkedIn profile of Toqa Abu Herra"
                    className="p-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-600 dark:text-emerald-300 transition-colors"
                  >
                    <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.46 8.76a1.6 1.6 0 1 0 0-3.2 1.6 1.6 0 0 0 0 3.2m1.39 9.74v-8.37H5.07v8.37h2.78z"/>
                    </svg>
                  </a>
                  <a
                    href="mailto:contact@amman-twin.jo?subject=Inquiry - Toqa Abu Herra"
                    aria-label="Send email to Toqa Abu Herra"
                    className="p-2 rounded-full border border-emerald-500/20 hover:bg-emerald-500/10 text-emerald-500 transition-colors"
                  >
                    <Mail className="w-4 h-4" aria-hidden="true" />
                  </a>
                </div>
              </div>

              <p className={`text-xs sm:text-[13px] leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
                {t('تطوير سيناريوهات المرور وأولوية مركبات الطوارئ، وتصميم واجهة سيناريوهات المرور وتطويرها.', 'Developed the traffic scenario sandbox engine, custom scenario workflows, emergency green wave controls, and designed & developed the interactive traffic simulation scenario web application.')}
              </p>
            </div>

            <div className="flex flex-wrap gap-1.5 pt-4 mt-4 border-t border-emerald-500/15">
              {['Traffic Scenarios Engine', 'Custom Scenarios UI', 'Emergency Green Waves', 'Mobility Testing', 'Interactive Simulation'].map((skill, sIdx) => (
                <span
                  key={sIdx}
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono ${
                    isNight ? 'bg-white/5 text-emerald-300 border border-emerald-500/20' : 'bg-emerald-50 text-[#143B25] border border-emerald-200'
                  }`}
                >
                  {skill}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Municipal & Academic Collaboration Banner */}
        <div
          className={`mt-10 p-6 rounded-3xl border text-center max-w-4xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4 ${
            isNight
              ? 'bg-[#0B1711]/60 border-emerald-500/25 text-slate-300'
              : 'bg-white/60 border-white/80 text-slate-700 shadow-sm'
          }`}
        >
          <div className="flex items-center gap-3 text-start">
            <Building2 className="w-6 h-6 text-emerald-500 shrink-0" aria-hidden="true" />
            <div>
              <div className="text-xs font-bold font-mono  text-emerald-500">
                {t('بحث أكاديمي، 2026', 'Academic research, 2026')}
              </div>
              <div className="text-xs text-slate-500">
                {t('النتائج لأغراض البحث، وليست بيانات رسمية من أي جهة حكومية.', 'Results are for research and are not official data from any public body.')}
              </div>
            </div>
          </div>

          <a
            href="mailto:contact@amman-twin.jo"
            className="px-5 py-2 rounded-full bg-[#1E6B5C] text-white text-xs font-bold font-mono hover:scale-105 active:scale-95 transition-transform shrink-0"
          >
            {t('تواصل معنا', 'Get in touch')}
          </a>
        </div>
      </section>

      {/* 6. CALL TO ACTION */}
      <footer className="text-center pt-4">
        <button
          onClick={onLaunch}
          aria-label={t('افتح المساعد الحضري', 'Open the Urban Assistant')}
          className="group inline-flex items-center gap-3 px-8 py-3.5 rounded-full bg-gradient-to-r from-[#44C2D0] to-[#51D3BE] text-[#14261B] text-sm font-extrabold tracking-tight shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer"
        >
          <span>{t('افتح المساعد الحضري', 'Open the Urban Assistant')}</span>
          <ArrowRight className="w-4 h-4 stroke-[2.5] rtl:rotate-180 transition-transform" aria-hidden="true" />
        </button>
      </footer>
    </article>
  );
};
