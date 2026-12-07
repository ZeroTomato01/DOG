import React from 'react'
import ReactDOM from 'react-dom/client'
import './i18n';
import App from './App'
import './theme/style.css'

ReactDOM.createRoot(
    document.getElementById('app')!
).render(
    <React.StrictMode>
        <App />
    </React.StrictMode>
)

