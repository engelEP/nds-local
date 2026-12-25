import { Button } from '@/shared/ui/button'

export function ErrorBoundary() {
  return (
    <div role="alert" className="mx-auto grid max-w-lg justify-items-start gap-3 p-5">
      <h1 className="text-2xl font-bold">Algo ha fallado</h1>
      <p>La página no se ha podido mostrar.</p>
      <Button onClick={() => window.location.reload()}>Recargar</Button>
    </div>
  )
}
