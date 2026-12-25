import { Toaster as Sonner } from 'sonner'

export function Toaster() {
  return (
    <Sonner
      theme="system"
      position="bottom-center"
      containerAriaLabel="Avisos"
      toastOptions={{
        style: {
          background: 'var(--card)',
          color: 'var(--foreground)',
          border: '2px solid var(--frame)',
          fontFamily: 'inherit',
          fontSize: '0.9rem',
        },
      }}
    />
  )
}
