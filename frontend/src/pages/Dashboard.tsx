
import { useNavigate } from 'react-router'
import '../theme/Dashboard.css'

function Dashboard() {
    const navigate = useNavigate()

    return (
        <main className="dashboard">
            <h1>DOG Assistant</h1>
            <p className="dashboard-subtitle">
                Welcome! What would you like to do?
            </p>

            <div className="dashboard-buttons">
                <button onClick={() => navigate('/exercises')}>
                    Exercises
                </button>

                <button onClick={() => navigate('/medication')}>
                    Medication
                </button>

                <button onClick={() => navigate('/settings')}>
                    Settings
                </button>

                <button onClick={() => navigate('/about')}>
                    About
                </button>
            </div>
        </main>
    )
}

export default Dashboard
