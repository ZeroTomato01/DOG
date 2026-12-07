
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router'
import '../theme/Dashboard.css'

function Dashboard() {
    const { t, i18n } = useTranslation();
    const navigate = useNavigate()

    const toggleLanguage = () => {
        const newLanguage =
            i18n.language === 'nl' ? 'en' : 'nl';

        i18n.changeLanguage(newLanguage);
    };

    return (
        <main className="dashboard">
            <button className="language-button" onClick={toggleLanguage}>
                🌐 {t('dashboard.language')}
            </button>
            <h1>{t('dashboard.title')}</h1>
            <p className="dashboard-subtitle">
                {t('dashboard.subtitle')}
            </p>

            <div className="dashboard-buttons">
                <button onClick={() => navigate('/exercises')}>
                    {t('dashboard.exercises')}
                </button>

                <button onClick={() => navigate('/medication')}>
                    {t('dashboard.medication')}
                </button>

                <button onClick={() => navigate('/follow mode')}>
                    {t('dashboard.followMode')}
                </button>

                <button onClick={() => navigate('/about')}>
                    {t('dashboard.about')}
                </button>
            </div>
        </main>
    )
}

export default Dashboard
