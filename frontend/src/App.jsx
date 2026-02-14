import { useState, useEffect } from 'react'
import { v4 as uuidv4 } from 'uuid'
import Chat from './components/Chat'
import AuthStatus from './components/AuthStatus'
import Header from './components/Header'

// Use /api for Docker (nginx proxy), otherwise localhost for dev
const API_URL = import.meta.env.VITE_API_URL || (window.location.port === '3000' ? '/api' : 'http://localhost:8000')

function App() {
  const [userId, setUserId] = useState(() => {
    // Get or create user ID from localStorage
    const stored = localStorage.getItem('userId')
    if (stored) return stored
    const newId = uuidv4()
    localStorage.setItem('userId', newId)
    return newId
  })

  const [sessionId, setSessionId] = useState(() => uuidv4())
  const [authStatus, setAuthStatus] = useState({
    google: { connected: false }
  })

  // Check auth status on mount and when URL changes (after OAuth callback)
  useEffect(() => {
    checkAuthStatus()
    
    // Check URL for auth callback
    const params = new URLSearchParams(window.location.search)
    if (params.get('auth') && params.get('status') === 'success') {
      // Clear URL params and refresh auth status
      window.history.replaceState({}, '', window.location.pathname)
      checkAuthStatus()
    }
  }, [])

  const checkAuthStatus = async () => {
    try {
      const response = await fetch(`${API_URL}/auth/status?user_id=${userId}`)
      if (response.ok) {
        const data = await response.json()
        setAuthStatus(data)
      }
    } catch (error) {
      console.error('Failed to check auth status:', error)
    }
  }

  const handleConnectGoogle = () => {
    window.location.href = `${API_URL}/auth/google/login?user_id=${userId}`
  }

  const handleDisconnect = async (provider) => {
    try {
      await fetch(`${API_URL}/auth/${provider}/logout?user_id=${userId}`, {
        method: 'DELETE'
      })
      checkAuthStatus()
    } catch (error) {
      console.error(`Failed to disconnect ${provider}:`, error)
    }
  }

  const handleNewSession = () => {
    setSessionId(uuidv4())
  }

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <Header onNewSession={handleNewSession} />
      
      <main className="flex-1 container mx-auto max-w-6xl px-4 py-6 flex gap-6">
        {/* Sidebar */}
        <aside className="w-80 flex-shrink-0">
          <AuthStatus
            authStatus={authStatus}
            onConnectGoogle={handleConnectGoogle}
            onDisconnect={handleDisconnect}
          />
          
          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4 mt-4">
            <h3 className="font-semibold text-gray-700 mb-3">Quick Commands</h3>
            <ul className="text-sm text-gray-600 space-y-2">
              <li className="p-2 bg-gray-50 rounded hover:bg-gray-100 cursor-pointer">
                "Schedule a meeting tomorrow at 2pm"
              </li>
              <li className="p-2 bg-gray-50 rounded hover:bg-gray-100 cursor-pointer">
                "Create a standup for next Monday"
              </li>
              <li className="p-2 bg-gray-50 rounded hover:bg-gray-100 cursor-pointer">
                "Set up a 1-hour review session"
              </li>
            </ul>
          </div>
        </aside>

        {/* Chat Area */}
        <div className="flex-1">
          <Chat
            userId={userId}
            sessionId={sessionId}
            apiUrl={API_URL}
            isGoogleConnected={authStatus.google?.connected}
          />
        </div>
      </main>
    </div>
  )
}

export default App
