import React, { useCallback, useEffect, useRef, useState } from 'react';

interface EmbeddedPageProps {
  /** Same-origin address of the page, for example /heat/index.html */
  src: string;
  title: string;
  theme: 'day' | 'night';
  language: 'ar' | 'en';
  onLanguageChange?: (lang: 'ar' | 'en') => void;
}

/**
 * A module page inside the site. It is loaded by its own address, not copied into srcDoc:
 * with srcDoc the browser looked for the page's styles under /platform/ and logged errors.
 * The language and theme are sent again after every load, because the heat module moves between
 * its own pages inside the frame.
 */
export const EmbeddedPage: React.FC<EmbeddedPageProps> = ({ src, title, theme, language, onLanguageChange }) => {
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);

  const sync = useCallback(() => {
    const w = frame.current?.contentWindow;
    w?.postMessage({ type: 'twin-language-change', lang: language }, window.location.origin);
    w?.postMessage({ type: 'twin-theme-change', theme }, window.location.origin);
  }, [language, theme]);

  useEffect(sync, [sync]);

  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (e.origin !== window.location.origin || e.data?.type !== 'heat-language-changed') return;
      if (e.data.lang === 'ar' || e.data.lang === 'en') onLanguageChange?.(e.data.lang);
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [onLanguageChange]);

  return (
    <div className="relative w-full h-full bg-transparent">
      <iframe
        ref={frame}
        src={src}
        title={title}
        onLoad={() => { setReady(true); sync(); }}
        className="w-full h-full border-0 block bg-transparent"
      />
      {!ready && (
        <div className="absolute inset-0 flex items-center justify-center" role="status">
          <div className="w-8 h-8 border-4 border-[#1E6B5C] border-t-transparent rounded-full animate-spin" />
          <span className="sr-only">{language === 'ar' ? 'جارِ التحميل' : 'Loading'}</span>
        </div>
      )}
    </div>
  );
};
