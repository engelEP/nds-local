import { Copy } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from './button'

export function CopyButton({ value, label }: { value: string; label: string }) {
  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      toast.success('Copiado')
    } catch {
      toast.error('No se ha podido copiar. Selecciona el texto y cópialo a mano.')
    }
  }
  return (
    <Button variant="ghost" size="icon" aria-label={label} title={label} onClick={() => void copy()}>
      <Copy aria-hidden />
    </Button>
  )
}
