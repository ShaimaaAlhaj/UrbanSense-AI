import React from 'react';
import { EmbeddedPage } from '../common/EmbeddedPage';

interface UrbanHeatViewProps {
  theme?: 'day' | 'night';
  language?: 'ar' | 'en';
  onLanguageChange?: (lang: 'ar' | 'en') => void;
  onNavigateToTraffic?: () => void;
  onBackToHome?: () => void;
}

export const UrbanHeatView: React.FC<UrbanHeatViewProps> = ({ theme = 'day', language = 'ar', onLanguageChange }) => (
  <EmbeddedPage
    src="/heat/index.html"
    title={language === 'ar' ? 'محاكاة الحرارة الحضرية' : 'Urban heat simulation'}
    theme={theme}
    language={language}
    onLanguageChange={onLanguageChange}
  />
);
