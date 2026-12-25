import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Pagination } from './pagination'

function setup(page: number, pages: number, total = pages * 20) {
  const onPageChange = vi.fn()
  const view = render(
    <Pagination label="Páginas" page={page} pages={pages} pageSize={20} total={total} onPageChange={onPageChange} />,
  )
  return { onPageChange, view, user: userEvent.setup() }
}

const numbers = () =>
  screen.getAllByRole('button', { name: /^Página \d+$/ }).map((button) => Number(button.textContent))

describe('pagination', () => {
  it('is not there for a single page', () => {
    const { view } = setup(1, 1, 12)
    expect(view.container).toBeEmptyDOMElement()
  })

  it('marks the current page, says the range and moves', async () => {
    const { user, onPageChange } = setup(2, 3, 52)
    expect(screen.getByRole('navigation', { name: 'Páginas' })).toHaveTextContent('21–40 de 52')
    expect(screen.getByRole('button', { name: 'Página 2' })).toHaveAttribute('aria-current', 'page')
    await user.click(screen.getByRole('button', { name: 'Página siguiente' }))
    await user.click(screen.getByRole('button', { name: 'Página anterior' }))
    await user.click(screen.getByRole('button', { name: 'Página 3' }))
    expect(onPageChange.mock.calls).toEqual([[3], [1], [3]])
  })

  it('does not go past the ends, and leaves gaps among many pages', async () => {
    const { user, onPageChange } = setup(1, 30)
    expect(numbers()).toEqual([1, 2, 3, 4, 5, 30])
    const back = screen.getByRole('button', { name: 'Página anterior' })
    expect(back).toHaveAttribute('aria-disabled', 'true')
    await user.click(back)
    expect(onPageChange).not.toHaveBeenCalled()
  })

  it.each([
    [15, [1, 14, 15, 16, 30]],
    [30, [1, 26, 27, 28, 29, 30]],
  ])('shows the neighbours of page %i', (page, expected) => {
    setup(page, 30)
    expect(numbers()).toEqual(expected)
  })
})
