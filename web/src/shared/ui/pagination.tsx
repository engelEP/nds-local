import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { formatNumber } from '@/shared/lib/format'
import { Button } from './button'

const GAP = null

/** At most seven slots: the ends, the current page with its neighbours and the gaps. */
function slots(page: number, pages: number): (number | null)[] {
  const range = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => from + i)
  if (pages <= 7) return range(1, pages)
  if (page <= 4) return [...range(1, 5), GAP, pages]
  if (page >= pages - 3) return [1, GAP, ...range(pages - 4, pages)]
  return [1, GAP, ...range(page - 1, page + 1), GAP, pages]
}

interface PaginationProps {
  /** Names the navigation: "Páginas de …". */
  label: string
  page: number
  pages: number
  pageSize: number
  total: number
  onPageChange: (page: number) => void
}

export function Pagination({ label, page, pages, pageSize, total, onPageChange }: PaginationProps) {
  if (pages <= 1) return null
  const from = (page - 1) * pageSize + 1
  const to = Math.min(page * pageSize, total)

  // aria-disabled, not disabled: the button that reaches an end keeps the focus.
  const step = (target: number, name: string, content: ReactNode) => (
    <Button
      variant="outline"
      aria-label={name}
      aria-disabled={target < 1 || target > pages || undefined}
      className="aria-disabled:cursor-not-allowed aria-disabled:opacity-55"
      onClick={() => target >= 1 && target <= pages && onPageChange(target)}
    >
      {content}
    </Button>
  )

  return (
    <nav aria-label={label} className="grid justify-items-center gap-2">
      <div className="flex w-full flex-wrap items-center justify-between gap-2 sm:w-auto sm:justify-center">
        {step(page - 1, 'Página anterior', <><ChevronLeft aria-hidden />Anterior</>)}
        <ul className="order-first flex w-full justify-center gap-1 sm:order-none sm:w-auto">
          {slots(page, pages).map((slot, index) =>
            slot === GAP ? (
              <li key={`gap-${index}`} aria-hidden className="grid w-10 place-items-center text-muted-foreground">
                …
              </li>
            ) : (
              <li key={slot}>
                <Button
                  variant={slot === page ? 'default' : 'outline'}
                  size="icon"
                  aria-label={`Página ${slot}`}
                  aria-current={slot === page ? 'page' : undefined}
                  onClick={() => onPageChange(slot)}
                >
                  {slot}
                </Button>
              </li>
            ),
          )}
        </ul>
        {step(page + 1, 'Página siguiente', <>Siguiente<ChevronRight aria-hidden /></>)}
      </div>
      <p role="status" className="text-sm text-muted-foreground">
        {formatNumber(from)}–{formatNumber(to)} de {formatNumber(total)}
      </p>
    </nav>
  )
}
