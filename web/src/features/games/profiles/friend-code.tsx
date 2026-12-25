import { formatFriendCode } from '@/shared/lib/format'
import { CopyButton } from '@/shared/ui/copy-button'

export function FriendCode({ code, of }: { code: string | null; of: string }) {
  if (!code) return <span className="text-muted-foreground">Sin código de amigo</span>
  return (
    <span className="inline-flex items-center gap-1">
      <span className="font-mono text-base font-semibold whitespace-nowrap">{formatFriendCode(code)}</span>
      <CopyButton value={code} label={`Copiar el código de amigo de ${of}`} />
    </span>
  )
}
