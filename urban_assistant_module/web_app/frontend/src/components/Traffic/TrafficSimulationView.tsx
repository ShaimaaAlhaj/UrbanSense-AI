import React from 'react';
import { EmbeddedPage } from '../common/EmbeddedPage';

interface TrafficSimulationViewProps {
  theme?: 'day' | 'night';
  language?: 'ar' | 'en';
  onNavigateToHeat?: () => void;
  onBackToHome?: () => void;
}

export const TrafficSimulationView: React.FC<TrafficSimulationViewProps> = ({ theme = 'day', language = 'ar' }) => (
  <EmbeddedPage
    src="/traffic/index.html"
    title={language === 'ar' ? 'محاكاة المرور على شارع الملكة رانيا' : 'Queen Rania Street traffic simulation'}
    theme={theme}
    language={language}
  />
);
