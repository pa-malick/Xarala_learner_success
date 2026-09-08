import { createContext, useCallback, useContext, useRef, useState } from 'react'
import Toast from '../components/ui/Toast'

const ToastContext = createContext(null)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const nextId = useRef(0)

  const dismissToast = useCallback((id) => {
    setToasts((currentToasts) => currentToasts.filter((toast) => toast.id !== id))
  }, [])

  const showToast = useCallback(({ message, duration = 3000 }) => {
    const id = ++nextId.current
    setToasts((currentToasts) => [...currentToasts, { id, message, duration }])
    return id
  }, [])

  return (
    <ToastContext.Provider value={{ showToast, dismissToast }}>
      {children}
      <div className="toast-region" aria-label="Notifications">
        {toasts.map((toast) => <Toast key={toast.id} {...toast} onDismiss={dismissToast} />)}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const value = useContext(ToastContext)
  if (value === null) throw new Error('useToast doit être utilisé à l’intérieur de <ToastProvider>')
  return value
}
