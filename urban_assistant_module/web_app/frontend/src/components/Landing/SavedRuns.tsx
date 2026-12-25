import React, { useEffect, useState } from 'react';

interface Run {
  id: string;
  name_ar: string;
  name_en: string;
  avg_speed_kmh: number | null;
}

/** Mean speed of each saved SUMO run, read from the files through /api/traffic/runs. */
export const SavedRuns: React.FC<{ language: 'ar' | 'en'; isNight: boolean }> = ({ language, isNight }) => {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [failed, setFailed] = useState(false);
  const ar = language === 'ar';

  useEffect(() => {
    let live = true;
    fetch('/api/traffic/runs')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d) => {
        if (!live) return;
        if (d.status === 'OK') setRuns(d.runs);
        else setFailed(true);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, []);

  const max = Math.max(1, ...(runs || []).map((r) => r.avg_speed_kmh || 0));
  return (
    <figure
      className={`w-full rounded-3xl p-5 sm:p-6 border shadow-xl text-start ${
        isNight ? 'bg-[#0B1711]/90 border-emerald-500/30' : 'bg-white/75 border-white/80'
      }`}
    >
      <figcaption className={`text-sm font-bold mb-4 ${isNight ? 'text-white' : 'text-slate-900'}`}>
        {ar ? 'متوسط السرعة في كل تشغيلة محفوظة (كم/س)' : 'Mean speed in each saved run (km/h)'}
      </figcaption>
      {!runs && (
        <p className="text-sm opacity-75 min-h-[200px]">
          {failed
            ? ar
              ? 'تعذّر تحميل نتائج المحاكاة.'
              : 'The simulation results could not be loaded.'
            : ar
            ? 'جارِ التحميل…'
            : 'Loading…'}
        </p>
      )}
      <ul className="space-y-2.5">
        {(runs || []).map((r) => (
          <li key={r.id} className="grid grid-cols-[9.5rem_1fr] items-center gap-3 text-[13px]">
            <span className={isNight ? 'text-slate-300' : 'text-slate-700'}>{ar ? r.name_ar : r.name_en}</span>
            <span className="flex items-center gap-2">
              <span
                className={`h-3 rounded-e ${r.id === 'baseline' ? 'bg-[#8b978f]' : 'bg-[#257de0]'}`}
                style={{ width: `${((r.avg_speed_kmh || 0) / max) * 80}%` }}
              />
              <bdi className={`font-semibold tabular-nums ${isNight ? 'text-white' : 'text-slate-900'}`}>
                {r.avg_speed_kmh === null ? '—' : r.avg_speed_kmh.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
              </bdi>
            </span>
          </li>
        ))}
      </ul>
    </figure>
  );
};
