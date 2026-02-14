import { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'

function Chat({ userId, sessionId, apiUrl, isGoogleConnected }) {
  const [messages, setMessages] = useState([])
  const [inputValue, setInputValue] = useState('')
  const [isConnected, setIsConnected] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const wsRef = useRef(null)
  const messagesEndRef = useRef(null)

  // Scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // WebSocket connection
  useEffect(() => {
    connectWebSocket()
    return () => {
      if (wsRef.current) {
        wsRef.current.close()
      }
    }
  }, [sessionId, userId])

  const connectWebSocket = () => {
    // Handle both absolute URLs (dev) and relative URLs (Docker/nginx)
    let wsUrl
    if (apiUrl.startsWith('/')) {
      // Relative URL - construct WebSocket URL from current host
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      wsUrl = `${protocol}//${window.location.host}/ws/${sessionId}?user_id=${userId}`
    } else {
      wsUrl = `${apiUrl.replace('http', 'ws')}/chat/ws/${sessionId}?user_id=${userId}`
    }
    
    wsRef.current = new WebSocket(wsUrl)

    wsRef.current.onopen = () => {
      setIsConnected(true)
      console.log('WebSocket connected')
    }

    wsRef.current.onclose = () => {
      setIsConnected(false)
      console.log('WebSocket disconnected')
      // Attempt reconnect after 3 seconds
      setTimeout(() => {
        if (!wsRef.current || wsRef.current.readyState === WebSocket.CLOSED) {
          connectWebSocket()
        }
      }, 3000)
    }

    wsRef.current.onerror = (error) => {
      console.error('WebSocket error:', error)
    }

    wsRef.current.onmessage = (event) => {
      const data = JSON.parse(event.data)
      handleServerMessage(data)
    }
  }

  const handleServerMessage = (data) => {
    setIsLoading(false)

    switch (data.type) {
      case 'status':
        setMessages(prev => [...prev, {
          type: 'system',
          content: data.content,
          timestamp: data.timestamp
        }])
        break

      case 'message':
        setMessages(prev => [...prev, {
          type: 'assistant',
          content: data.content,
          timestamp: data.timestamp
        }])
        break

      case 'meeting_created':
        setMessages(prev => [...prev, {
          type: 'meeting',
          content: data.content,
          meetingLink: data.meeting_link,
          meetingId: data.meeting_id,
          timestamp: data.timestamp
        }])
        break

      case 'auth_required':
        setMessages(prev => [...prev, {
          type: 'auth',
          provider: data.provider,
          content: data.content,
          timestamp: data.timestamp
        }])
        break

      case 'error':
        setMessages(prev => [...prev, {
          type: 'error',
          content: data.content,
          timestamp: data.timestamp
        }])
        break

      case 'pong':
        // Heartbeat response, ignore
        break

      default:
        console.log('Unknown message type:', data.type)
    }
  }

  const sendMessage = (e) => {
    e.preventDefault()
    
    if (!inputValue.trim() || !isConnected) return

    // Add user message to UI
    setMessages(prev => [...prev, {
      type: 'user',
      content: inputValue,
      timestamp: new Date().toISOString()
    }])

    // Send to server
    wsRef.current.send(JSON.stringify({
      type: 'message',
      content: inputValue
    }))

    setInputValue('')
    setIsLoading(true)
  }

  const formatTime = (timestamp) => {
    return new Date(timestamp).toLocaleTimeString([], { 
      hour: '2-digit', 
      minute: '2-digit' 
    })
  }

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 flex flex-col h-[calc(100vh-180px)]">
      {/* Header */}
      <div className="p-4 border-b border-gray-200 flex items-center justify-between">
        <div>
          <h2 className="font-semibold text-gray-800">Meeting Scheduler</h2>
          <p className="text-sm text-gray-500">Chat with AI to schedule your meetings</p>
        </div>
        <div className="flex items-center gap-2">
          <span className={`w-2 h-2 rounded-full ${isConnected ? 'bg-green-500' : 'bg-red-500'}`}></span>
          <span className="text-sm text-gray-500">
            {isConnected ? 'Connected' : 'Disconnected'}
          </span>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 chat-messages">
        {!isGoogleConnected && (
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-amber-800 text-sm">
            <strong>Connect Google Account</strong>
            <p>Please connect your Google account in the sidebar to create Google Meet meetings.</p>
          </div>
        )}

        {messages.map((msg, index) => (
          <MessageBubble key={index} message={msg} formatTime={formatTime} />
        ))}

        {isLoading && (
          <div className="flex items-start gap-3">
            <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center">
              <span className="text-blue-600 text-sm">AI</span>
            </div>
            <div className="typing-indicator bg-gray-100 rounded-2xl">
              <span></span>
              <span></span>
              <span></span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <form onSubmit={sendMessage} className="p-4 border-t border-gray-200">
        <div className="flex gap-2">
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Type a message... (e.g., 'Schedule a meeting tomorrow at 3pm')"
            className="flex-1 px-4 py-2 border border-gray-300 rounded-full focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
            disabled={!isConnected}
          />
          <button
            type="submit"
            disabled={!isConnected || !inputValue.trim()}
            className="px-6 py-2 bg-blue-500 text-white rounded-full hover:bg-blue-600 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
          >
            Send
          </button>
        </div>
      </form>
    </div>
  )
}

function MessageBubble({ message, formatTime }) {
  const { type, content, meetingLink, timestamp } = message

  if (type === 'user') {
    return (
      <div className="flex justify-end">
        <div className="message-user">
          <p>{content}</p>
          <p className="text-xs text-blue-100 mt-1">{formatTime(timestamp)}</p>
        </div>
      </div>
    )
  }

  if (type === 'assistant' || type === 'meeting') {
    return (
      <div className="flex items-start gap-3">
        <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center flex-shrink-0">
          <span className="text-blue-600 text-sm font-medium">AI</span>
        </div>
        <div className="flex-1">
          <div className={type === 'meeting' ? 'meeting-card' : 'message-assistant'}>
            <div className="prose prose-sm max-w-none">
              <ReactMarkdown>{content}</ReactMarkdown>
            </div>
            {meetingLink && (
              <div className="mt-3 pt-3 border-t border-green-200">
                <a 
                  href={meetingLink} 
                  target="_blank" 
                  rel="noopener noreferrer"
                  className="meeting-link inline-flex items-center gap-2"
                >
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M19 4h-4V2h-2v2H9V2H7v2H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 16H5V10h14v10zm0-12H5V6h14v2z"/>
                  </svg>
                  Join Google Meet
                </a>
              </div>
            )}
          </div>
          <p className="text-xs text-gray-400 mt-1">{formatTime(timestamp)}</p>
        </div>
      </div>
    )
  }

  if (type === 'system') {
    return (
      <div className="message-system">
        {content}
      </div>
    )
  }

  if (type === 'auth') {
    return (
      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 text-blue-800">
        <p className="font-medium">Authentication Required</p>
        <p className="text-sm mt-1">{content}</p>
      </div>
    )
  }

  if (type === 'error') {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-800">
        <p className="font-medium">Error</p>
        <p className="text-sm mt-1">{content}</p>
      </div>
    )
  }

  return null
}

export default Chat
