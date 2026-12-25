import type { RefObject } from 'react'

/** Sends the focus `home` if it was lost along with `leaving`, a control that is being removed. */
export function rescueFocus(home: RefObject<HTMLElement | null>, leaving: Element) {
  const active = document.activeElement
  if (active === document.body || active === leaving) home.current?.focus({ preventScroll: true })
}
