import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

/**
 * Phase 12B TASK 6 - the Urban Assistant inside the digital twin.
 *
 * The assistant is a self-contained page with its own Leaflet instance, its own
 * backend and ~2.3 MB of tested UI, so it is embedded rather than rewritten as
 * React components - the same iframe approach UrbanHeatView already uses.
 *
 * Three things are done differently here, because the brief requires them:
 *   1. The origin is configured, never hard-coded to localhost in a production
 *      build: VITE_ASSISTANT_URL decides it, and a relative path is the default
 *      so a reverse proxy works with no rebuild.
 *   2. postMessage is sent to the assistant's exact origin and messages from it
 *      are accepted only from that origin - never '*' on the receiving side.
 *   3. The page is loaded with ?embedded=1 so it drops its own header and its
 *      "standalone preview" badge: one navigation bar, not two.
 */

interface UrbanAssistantViewProps {
  theme?: 'day' | 'night';
  language?: 'ar' | 'en';
  onLanguageChange?: (lang: 'ar' | 'en') => void;
  onNavigateToHeat?: () => void;
  onBackToHome?: () => void;
}

/** Where the assistant is served from. Relative by default: same host, behind a
 *  proxy, no rebuild needed. An absolute VITE_ASSISTANT_URL is for development. */
const RAW_BASE: string = (import.meta.env.VITE_ASSISTANT_URL as string | undefined) || '/assistant';

function resolveOrigin(base: string): string {
  try {
    return new URL(base, window.location.href).origin;
  } catch {
    return window.location.origin;
  }
}

export const UrbanAssistantView: React.FC<UrbanAssistantViewProps> = ({
  theme = 'day',
  language = 'ar',
  onLanguageChange
}) => {
  const frame = useRef<HTMLIFrameElement>(null);
  const [state, setState] = useState<'checking' | 'up' | 'down'>('checking');
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState(false);

  const origin = useMemo(() => resolveOrigin(RAW_BASE), []);
  const src = useMemo(() => {
    const u = new URL(RAW_BASE.replace(/\/+$/, '') + '/twin', window.location.href);
    u.searchParams.set('embedded', '1');
    u.searchParams.set('lang', language);
    u.searchParams.set('theme', theme);
    return u.toString();
    // language/theme are in the URL only for the FIRST load; later changes go by
    // postMessage, so switching the language does not reload the conversation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  /** Is the assistant's backend actually answering? A blank iframe tells the
   *  user nothing; a named reason tells them what to do. */
  const probe = useCallback(async () => {
    setState('checking');
    try {
      const u = new URL(RAW_BASE.replace(/\/+$/, '') + '/api/map/config', window.location.href);
      const res = await fetch(u.toString(), { method: 'GET' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      setState('up');
    } catch {
      setState('down');
    }
  }, []);

  useEffect(() => { void probe(); }, [probe, attempt]);

  // Push theme and language into the assistant, addressed to its own origin.
  useEffect(() => {
    const w = frame.current?.contentWindow;
    if (state === 'up' && w) {
      w.postMessage({ type: 'twin-theme-change', theme }, origin);
    }
  }, [theme, state, origin]);

  useEffect(() => {
    const w = frame.current?.contentWindow;
    if (state === 'up' && w) {
      w.postMessage({ type: 'twin-language-change', lang: language }, origin);
    }
  }, [language, state, origin]);

  // Accept messages ONLY from the assistant's origin.
  useEffect(() => {
    const onMsg = (e: MessageEvent) => {
      if (e.origin !== origin) return;
      const d = e.data;
      if (!d || typeof d !== 'object') return;
      if (d.type === 'assistant-language-changed' && onLanguageChange) {
        const l = d.lang === 'en' ? 'en' : 'ar';
        onLanguageChange(l);
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [origin, onLanguageChange]);

  const isNight = theme === 'night';
  const ar = language === 'ar';

  if (state === 'down') {
    return (
      <div
        dir={ar ? 'rtl' : 'ltr'}
        className={`w-full h-full flex items-center justify-center p-6 ${
          isNight ? 'bg-[#0B1711] text-emerald-50' : 'bg-[#F4F9F5] text-[#1E3A2B]'
        }`}
      >
        <div
          className={`max-w-xl w-full rounded-2xl border p-6 ${
            isNight ? 'bg-[#102018] border-emerald-500/20' : 'bg-white border-[#D8E4DA]'
          }`}
        >
          <h2 className="text-lg font-bold mb-2">
            {ar ? 'المساعد الحضري غير متاح حالياً' : 'The Urban Assistant is not available right now'}
          </h2>
          <p className="text-sm leading-7 opacity-90">
            {ar
              ? 'تعذّر الاتصال بخدمة المساعد. جرّب مرة ثانية بعد لحظات.'
              : 'The assistant service did not respond. Try again in a moment.'}
          </p>
          <button
            onClick={() => setAttempt((n) => n + 1)}
            className="mt-4 px-4 py-2 rounded-full text-sm font-semibold bg-[#1E6B5C] text-white cursor-pointer"
          >
            {ar ? 'حاول مرة ثانية' : 'Try again'}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className={`relative w-full h-full ${isNight ? 'bg-[#0B1711]' : 'bg-[#F4F9F5]'}`}>
      {!loaded && (
        <div
          dir={ar ? 'rtl' : 'ltr'}
          className={`absolute inset-0 z-10 flex items-center justify-center text-sm ${
            isNight ? 'text-emerald-100' : 'text-[#1E3A2B]'
          }`}
        >
          {ar ? 'جارِ فتح المساعد الحضري…' : 'Opening the Urban Assistant…'}
        </div>
      )}
      <iframe
        ref={frame}
        src={src}
        title={ar ? 'المساعد الحضري' : 'Urban Assistant'}
        className="w-full h-full border-0 block"
        onLoad={() => setLoaded(true)}
        allow="clipboard-write; fullscreen"
        referrerPolicy="origin"
      />
    </div>
  );
};

export default UrbanAssistantView;
