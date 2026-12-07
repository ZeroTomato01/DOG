import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import translations from './translations';

const savedLanguage = localStorage.getItem('dog-language');

i18n
    .use(initReactI18next)
    .init({
        resources: translations,

        lng: savedLanguage || 'nl',

        fallbackLng: 'en',

        interpolation: {
            escapeValue: false,
        },
    });

i18n.on('languageChanged', (language) => {
    localStorage.setItem('dog-language', language);
    document.documentElement.lang = language;
});

export default i18n;