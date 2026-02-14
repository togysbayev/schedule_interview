function AuthStatus({ authStatus, onConnectGoogle, onDisconnect }) {
  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
      <h3 className="font-semibold text-gray-700 mb-4">Connected Account</h3>
      
      {/* Google Account */}
      <div className="p-3 border border-gray-100 rounded-lg">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 bg-white border border-gray-200 rounded flex items-center justify-center">
              <svg className="w-5 h-5" viewBox="0 0 24 24">
                <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
              </svg>
            </div>
            <div>
              <p className="font-medium text-gray-700">Google</p>
              <p className="text-xs text-gray-500">Calendar & Meet</p>
            </div>
          </div>
          {authStatus.google?.connected ? (
            <div className="flex items-center gap-2">
              <span className="text-xs text-green-600 bg-green-50 px-2 py-1 rounded">Connected</span>
              <button
                onClick={() => onDisconnect('google')}
                className="text-xs text-gray-500 hover:text-red-500"
              >
                Disconnect
              </button>
            </div>
          ) : (
            <button
              onClick={onConnectGoogle}
              className="text-sm text-blue-600 hover:text-blue-700 font-medium"
            >
              Connect
            </button>
          )}
        </div>
      </div>

      {/* Info */}
      <p className="text-xs text-gray-400 mt-4">
        Connect your Google account to read your calendar and create meetings with Google Meet links.
      </p>
    </div>
  )
}

export default AuthStatus
