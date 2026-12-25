// Toasts for what was asked of the server. They are tied to the action, not to the component
// that started it, which may be gone by the time the answer arrives.
import { toast } from 'sonner'
import { errorMessage } from '@/shared/api/client'

/** Says `done` once the action has worked. A failure is left to the caller. */
export async function succeed(action: Promise<unknown>, done: string) {
  await action
  toast.success(done)
}

/** For actions with no place of their own to show a failure. */
export function announce(action: Promise<unknown>, done: string) {
  return succeed(action, done).catch((error: unknown) => {
    toast.error(errorMessage(error))
  })
}

/** For forms that already show `mutation.error`. */
export const shownInForm = () => {}
