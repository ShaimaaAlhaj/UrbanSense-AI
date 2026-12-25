import React from 'react';
import {
  FolderKanban,
  CheckCircle2,
  XCircle,
  Bus,
  Thermometer,
  TreePine,
  MessageSquare,
  ArrowRight
} from 'lucide-react';
import { FACTS } from '../../data/verifiedFacts';

interface ProjectsPageProps {
  theme: 'day' | 'night';
  language?: 'ar' | 'en';
  onExplore: () => void;
  onLaunch: () => void;
  onNavigateToTraffic?: () => void;
  onNavigateToHeat?: () => void;
}

export const ProjectsPage: React.FC<ProjectsPageProps> = ({
  theme,
  language = 'ar',
  onLaunch,
  onNavigateToTraffic,
  onNavigateToHeat
}) => {
  const isNight = theme === 'night';
  const t = (ar: string, en: string) => (language === 'ar' ? ar : en);

  const projects = [
    {
      id: 'heat',
      title: t('خريطة حرارة السطح والأولوية', 'Surface heat and priority map'),
      place: t('منطقة الدراسة في عمّان', 'The study area in Amman'),
      desc: t(
        'حرارة سطح الأرض لكل خلية، مع مؤشر تجريبي يرتّب المناطق حسب أولوية التدخل.',
        'Surface temperature for each cell, with an experimental index that ranks areas by priority.'
      ),
      metrics: [
        { label: t('خلايا', 'Cells'), value: FACTS.cells },
        { label: t('متوسط حرارة السطح', 'Mean surface temperature'), value: `${FACTS.meanLst} °C` }
      ],
      icon: Thermometer,
      tag: t('بيانات مرصودة', 'Observed data'),
      open: onNavigateToHeat
    },
    {
      id: 'cooling',
      title: t('سيناريوهات التبريد', 'Cooling scenarios'),
      place: t('الخلايا المؤهلة فقط', 'Eligible cells only'),
      desc: t(
        `زيادة الأشجار 3 نقاط مئوية على ${FACTS.treesAreaKm2} كم² مؤهلة. النتيجة تقدير نموذج، وبعض الخلايا يتوقع لها النموذج زيادة في الحرارة.`,
        `Three more percentage points of trees on ${FACTS.treesAreaKm2} km² of eligible land. This is a model estimate, and the model expects some cells to warm.`
      ),
      metrics: [
        { label: t('متوسط التغيّر فيها', 'Mean change there'), value: `${FACTS.treesDelta} °C` },
        { label: t('خطأ النموذج', 'Model error'), value: `±${FACTS.modelMae} °C` }
      ],
      icon: TreePine,
      tag: t('تقدير نموذج', 'Model estimate'),
      open: onNavigateToHeat
    },
    {
      id: 'traffic',
      title: t('محاكاة شارع الملكة رانيا', 'Queen Rania Street simulation'),
      place: t('شارع الملكة رانيا وما حوله', 'Queen Rania Street and surroundings'),
      desc: t(
        'ثماني تشغيلات محفوظة: الوضع الأساسي، وإغلاق مسرب، وحادث، وفيضان، وحريق، وأولوية الباص السريع، وزيادة الطلب، وتحويل السير.',
        'Eight saved runs: baseline, lane closure, accident, flood, fire, BRT priority, higher demand and diversion.'
      ),
      metrics: [
        { label: t('سرعة الأساس', 'Baseline speed'), value: t(`${FACTS.baseSpeed} كم/س`, `${FACTS.baseSpeed} km/h`) },
        { label: t('بعد إغلاق مسرب', 'After lane closure'), value: t(`${FACTS.closureSpeed} كم/س`, `${FACTS.closureSpeed} km/h`) }
      ],
      icon: Bus,
      tag: t('محاكاة', 'Simulation'),
      open: onNavigateToTraffic
    },
    {
      id: 'assistant',
      title: t('المساعد الحضري', 'Urban Assistant'),
      place: t('أسئلة بالعربي مع خريطة', 'Questions in Arabic, with a map'),
      desc: t(
        'اسأل عن منطقة، أو قارن بين منطقتين، أو ارسم منطقة على الخريطة وجرّب عليها سيناريو.',
        'Ask about a place, compare two places, or draw an area on the map and try a scenario on it.'
      ),
      metrics: [{ label: t('المساحة المغطاة', 'Area covered'), value: t(`${FACTS.areaKm2} كم²`, `${FACTS.areaKm2} km²`) }],
      icon: MessageSquare,
      tag: t('محادثة', 'Chat'),
      open: onLaunch
    }
  ];

  const comparison = [
    {
      criteria: t('الحرارة', 'Heat'),
      no: t('حرارة الهواء، أو قياس مباشر لليوم', 'Air temperature, or a reading for today'),
      yes: t('حرارة سطح الأرض، وسيط صيف 2021–2025', 'Land surface temperature, median of summers 2021–2025')
    },
    {
      criteria: t('المرور', 'Traffic'),
      no: t('حركة السير المباشرة، أو شوارع المدينة كلها', 'Live traffic, or the whole city’s streets'),
      yes: t('نتائج محاكاة لشارع الملكة رانيا وما حوله', 'Simulation results for Queen Rania Street and its surroundings')
    },
    {
      criteria: t('التدخلات', 'Interventions'),
      no: t('أثر مضمون بعد التنفيذ', 'A guaranteed effect after construction'),
      yes: t('تقدير نموذج مع هامش خطأ وحدود ثقة', 'A model estimate with its error and limits')
    },
    {
      criteria: t('المناطق', 'Areas'),
      no: t('أحياء ليس لها حدود موثّقة', 'Neighbourhoods without a verified boundary'),
      yes: t('ألوية وأقضية وأحياء لها حدود، أو منطقة ترسمها على الخريطة', 'Districts and neighbourhoods with boundaries, or an area you draw')
    }
  ];

  return (
    <div className="space-y-16 py-8">
      {/* 1. HEADER */}
      <section className="text-center max-w-3xl mx-auto space-y-4">
        <div
          className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full border text-xs font-mono font-bold  shadow-sm ${
            isNight
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
              : 'bg-white/65 border-white/85 text-[#1F5435]'
          }`}
        >
          <FolderKanban className="w-4 h-4 text-emerald-500" />
          <span>{t('مشاريع المنصة', 'Platform projects')}</span>
        </div>

        <div className="space-y-1">
          <h1
            className={`text-4xl sm:text-5xl font-extrabold tracking-tight ${
              isNight ? 'text-white' : 'text-[#133020]'
            }`}
          >
            {t('المشاريع', 'Projects')}
          </h1>
          <h2 className="text-2xl sm:text-3xl font-extrabold bg-gradient-to-r from-[#4A72DF] via-[#48C3CB] to-[#5BCF7B] bg-clip-text text-transparent pb-1">
            {t('أربعة أقسام تقدر تجرّبها الآن', 'Four parts you can try now')}
          </h2>
        </div>

        <p
          className={`text-sm sm:text-base leading-relaxed max-w-xl mx-auto ${
            isNight ? 'text-slate-300' : 'text-slate-700'
          }`}
        >
          {t('كل قسم يعرض نتائجه مع مصدرها وحدودها.', 'Each part shows its results with their source and limits.')}
        </p>
      </section>

      {/* 2. FOUR PROJECT CARDS */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {projects.map((proj) => {
          const Icon = proj.icon;
          return (
            <div
              key={proj.id}
              className={`p-6 rounded-3xl border shadow-sm flex flex-col justify-between transition-all duration-300 hover:scale-[1.01] ${
                isNight
                  ? 'bg-[#0B1812]/85 border-emerald-500/20 hover:border-emerald-500/50'
                  : 'bg-white/60 border-white/85 shadow-[0_8px_24px_rgba(20,40,25,0.05)] hover:bg-white/80'
              }`}
            >
              <div className="space-y-3 text-start">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-10 h-10 rounded-xl bg-emerald-500/15 text-emerald-500 flex items-center justify-center">
                      <Icon className="w-5 h-5" />
                    </div>
                    <div>
                      <div className="text-xs font-mono font-semibold text-emerald-500">{proj.place}</div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono px-2.5 py-0.5 rounded-full border bg-white/5 border-current/15">
                    {proj.tag}
                  </span>
                </div>

                <h3 className={`text-lg font-bold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
                  {proj.title}
                </h3>

                <p className={`text-xs sm:text-sm leading-relaxed ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
                  {proj.desc}
                </p>
              </div>

              <div className={`flex flex-wrap items-center justify-between gap-3 pt-4 mt-4 border-t ${isNight ? 'border-white/10' : 'border-[#3B654C]/15'}`}>
                <div className="flex gap-4">
                  {proj.metrics.map((m, idx) => (
                    <div key={idx} className="text-start font-mono">
                      <div className="text-xs text-slate-500">{m.label}</div>
                      <div className="text-base sm:text-lg font-black text-emerald-400"><bdi>{m.value}</bdi></div>
                    </div>
                  ))}
                </div>
                <button
                  onClick={proj.open}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold text-[#1E6B5C] dark:text-emerald-300 hover:bg-emerald-500/10 transition-colors cursor-pointer"
                >
                  <span>{t('افتح', 'Open')}</span>
                  <ArrowRight className="w-3.5 h-3.5 rtl:rotate-180" />
                </button>
              </div>
            </div>
          );
        })}
      </section>

      {/* 3. COMPARISON: PHYSICAL TRIALS VS DIGITAL TWIN */}
      <section className="space-y-6">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <h3 className={`text-2xl sm:text-3xl font-extrabold ${isNight ? 'text-white' : 'text-[#133020]'}`}>
            {t('ماذا تجيب المنصة، وماذا لا تجيب؟', 'What the platform answers, and what it does not')}
          </h3>
          <p className={`text-xs sm:text-sm ${isNight ? 'text-slate-300' : 'text-slate-600'}`}>
            {t('للاستخدام الصحيح للنتائج.', 'To use the results correctly.')}
          </p>
        </div>

        <div
          className={`rounded-3xl border overflow-hidden shadow-lg ${
            isNight ? 'bg-[#0B1812]/90 border-emerald-500/25' : 'bg-white/70 border-white/90 shadow-md'
          }`}
        >
          <div className="overflow-x-auto">
            <table className="w-full text-start border-collapse text-xs sm:text-sm">
              <thead>
                <tr className={`border-b font-mono text-[11px]  ${isNight ? 'border-white/10 text-slate-400 bg-white/5' : 'border-slate-200 text-slate-600 bg-slate-50'}`}>
                  <th className="p-4 ps-6">{t('الموضوع', 'Topic')}</th>
                  <th className="p-4 text-red-400">{t('خارج النطاق', 'Not covered')}</th>
                  <th className="p-4 pe-6 text-emerald-400">{t('ما هو متوفر', 'Available')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-current/10">
                {comparison.map((row, idx) => (
                  <tr key={idx} className="transition-colors hover:bg-white/5">
                    <td className="p-4 ps-6 font-bold font-mono text-xs">{row.criteria}</td>
                    <td className="p-4 text-slate-400">
                      <div className="flex items-start gap-2">
                        <XCircle className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
                        <span>{row.no}</span>
                      </div>
                    </td>
                    <td className="p-4 pe-6 font-semibold">
                      <div className="flex items-start gap-2 text-emerald-500">
                        <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
                        <span className={isNight ? 'text-slate-200' : 'text-slate-800'}>{row.yes}</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* 4. BOTTOM ACTION */}
      <section className="text-center pt-2">
        <button
          onClick={onLaunch}
          className="group inline-flex items-center gap-3 px-8 py-3.5 rounded-full bg-gradient-to-r from-[#44C2D0] to-[#51D3BE] text-[#14261B] text-sm font-extrabold tracking-tight shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer"
        >
          <span>{t('افتح المساعد الحضري', 'Open the Urban Assistant')}</span>
          <ArrowRight className="w-4 h-4 stroke-[2.5] rtl:rotate-180 transition-transform" />
        </button>
      </section>
    </div>
  );
};
