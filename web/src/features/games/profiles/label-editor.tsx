import { Pencil } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { errorMessage } from '@/shared/api/client'
import { shownInForm, succeed } from '@/shared/lib/feedback'
import { Button } from '@/shared/ui/button'
import { Field } from '@/shared/ui/field'
import { consoleName, useRenameAccount, type Account } from './api'
import { LABEL_MAX } from './validation'

export function LabelEditor({ account }: { account: Account }) {
  const [editing, setEditing] = useState(false)
  const [label, setLabel] = useState('')
  const rename = useRenameAccount(account.userid)
  const button = useRef<HTMLButtonElement>(null)
  const wasEditing = useRef(false)
  const trimmed = label.trim()
  const tooLong = trimmed.length > LABEL_MAX

  useEffect(() => {
    if (wasEditing.current && !editing) button.current?.focus()
    wasEditing.current = editing
  }, [editing])

  if (!editing) {
    return (
      <Button
        ref={button}
        variant="ghost"
        aria-label={`Cambiar el nombre de ${consoleName(account)}`}
        onClick={() => {
          setLabel(account.label)
          rename.reset()
          setEditing(true)
        }}
      >
        <Pencil aria-hidden />
        Renombrar
      </Button>
    )
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (tooLong) return
    succeed(rename.mutateAsync(trimmed), 'Nombre guardado').then(() => setEditing(false), shownInForm)
  }

  return (
    <form onSubmit={submit} onKeyDown={(event) => event.key === 'Escape' && setEditing(false)} className="grid w-full gap-2">
      <Field
        label="Nombre de la consola"
        autoFocus
        value={label}
        onChange={(event) => {
          setLabel(event.target.value)
          rename.reset()
        }}
        hint="Solo se ve en este panel. Déjalo vacío para usar el número."
        error={tooLong ? `Máximo ${LABEL_MAX} caracteres.` : rename.error ? errorMessage(rename.error) : undefined}
      />
      <div className="flex gap-2">
        <Button type="submit" pending={rename.isPending} disabled={tooLong}>
          Guardar
        </Button>
        <Button variant="outline" disabled={rename.isPending} onClick={() => setEditing(false)}>
          Cancelar
        </Button>
      </div>
    </form>
  )
}
