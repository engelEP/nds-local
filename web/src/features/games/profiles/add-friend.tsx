import { UserPlus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ERROR_CODE, errorMessage, isApiError } from '@/shared/api/client'
import { shownInForm, succeed } from '@/shared/lib/feedback'
import { Button } from '@/shared/ui/button'
import { FieldForm } from '@/shared/ui/field-form'
import { useAddFriend } from './api'

function addError(error: unknown) {
  if (isApiError(error, ERROR_CODE.invalid)) {
    return 'No vale: escribe un código de 12 cifras o un id de perfil que no sea el de este.'
  }
  return errorMessage(error)
}

export function AddFriend({ profileid }: { profileid: string }) {
  const [value, setValue] = useState('')
  const add = useAddFriend(profileid)

  function submit(event: FormEvent) {
    event.preventDefault()
    const friend = value.trim()
    if (!friend) return
    succeed(add.mutateAsync(friend), 'Amigo añadido').then(() => setValue(''), shownInForm)
  }

  return (
    <FieldForm
      onSubmit={submit}
      formClassName="mb-4"
      className="basis-64"
      label="Código de amigo o id de perfil"
      value={value}
      autoComplete="off"
      inputMode="numeric"
      error={add.error ? addError(add.error) : undefined}
      onChange={(event) => {
        setValue(event.target.value)
        add.reset()
      }}
      action={
        <Button type="submit" pending={add.isPending} disabled={!value.trim()}>
          <UserPlus aria-hidden />
          Añadir amigo
        </Button>
      }
    />
  )
}
