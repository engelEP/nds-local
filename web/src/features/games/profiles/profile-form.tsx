import { useState, type FormEvent } from 'react'
import { errorMessage } from '@/shared/api/client'
import { shownInForm, succeed } from '@/shared/lib/feedback'
import { Button } from '@/shared/ui/button'
import { Field } from '@/shared/ui/field'
import { FormError } from '@/shared/ui/form-error'
import { useUpdateProfile, type Profile, type ProfileFields } from './api'
import { fieldError } from './validation'

const FIELDS: { name: keyof ProfileFields; label: string; hint?: string }[] = [
  { name: 'uniquenick', label: 'Nick en línea', hint: 'Si lo vacías, se asigna otro en la próxima conexión.' },
  { name: 'nick', label: 'Apodo' },
  { name: 'firstname', label: 'Nombre' },
  { name: 'lastname', label: 'Apellido' },
]

export function ProfileForm({ profile }: { profile: Profile }) {
  const update = useUpdateProfile(profile.profileid)
  // Only edited fields are kept, so a refresh still shows the server's other values.
  const [edits, setEdits] = useState<Partial<ProfileFields>>({})
  const changed = FIELDS.filter(({ name }) => edits[name] !== undefined && edits[name] !== profile[name])
  const invalid = changed.some(({ name }) => fieldError(name, edits[name] ?? ''))

  function edit(name: keyof ProfileFields, value: string) {
    update.reset()
    // Back to the server's value is no edit: it must not overwrite a later change there.
    setEdits((current) => ({ ...current, [name]: value === profile[name] ? undefined : value }))
  }

  function discard() {
    update.reset()
    setEdits({})
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (invalid || changed.length === 0) return
    const changes = Object.fromEntries(changed.map(({ name }) => [name, edits[name]]))
    succeed(update.mutateAsync(changes), 'Perfil guardado').then(() => setEdits({}), shownInForm)
  }

  return (
    <form onSubmit={submit} noValidate className="grid gap-4">
      {profile.is_sample ? (
        <p className="text-muted-foreground">El perfil de ejemplo no se puede cambiar ni borrar.</p>
      ) : (
        <p className="text-muted-foreground">Los cambios se ven en la consola en su próxima conexión.</p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {FIELDS.map(({ name, label, hint }) => (
          <Field
            key={name}
            label={label}
            hint={profile.is_sample ? undefined : hint}
            value={edits[name] ?? profile[name]}
            disabled={profile.is_sample || update.isPending}
            autoComplete="off"
            spellCheck={false}
            error={edits[name] === undefined || edits[name] === profile[name] ? undefined : fieldError(name, edits[name])}
            onChange={(event) => edit(name, event.target.value)}
          />
        ))}
      </div>
      {update.error && <FormError>{errorMessage(update.error)}</FormError>}
      {!profile.is_sample && (
        <div className="flex flex-wrap gap-2">
          <Button type="submit" pending={update.isPending} disabled={invalid || changed.length === 0}>
            Guardar cambios
          </Button>
          {changed.length > 0 && (
            <Button variant="outline" disabled={update.isPending} onClick={discard}>
              Descartar
            </Button>
          )}
        </div>
      )}
    </form>
  )
}
