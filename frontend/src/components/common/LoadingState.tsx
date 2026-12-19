import { Loader2 } from 'lucide-react'

interface LoadingStateProps {
  message?: string
}

export function LoadingState({ message = 'Checking backend status…' }: LoadingStateProps) {
  return (
    <div
      className="flex items-center gap-2.5 py-4 text-sm text-slate-600"
      role="status"
      aria-live="polite"
    >
      <Loader2 className="h-4 w-4 animate-spin text-blue-600" aria-hidden="true" />
      <span>{message}</span>
    </div>
  )
}
