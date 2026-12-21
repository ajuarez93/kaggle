import { createContext, useContext } from 'react'

export const ToastContext = createContext(null)
/** push(message, tone 'ok' | 'bad' | 'neutral') ; null outside a provider. */
export const useToast = () => useContext(ToastContext)
