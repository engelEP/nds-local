import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { InfiniteList } from './infinite-list'

let observers: { callback: IntersectionObserverCallback; live: boolean }[] = []

/** The end of the list comes into view. */
const reachEnd = () =>
  act(async () => {
    for (const observer of observers.filter(({ live }) => live)) {
      observer.callback([{ isIntersecting: true } as IntersectionObserverEntry], {} as IntersectionObserver)
    }
  })

beforeEach(() => {
  observers = []
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      private record
      constructor(callback: IntersectionObserverCallback) {
        this.record = { callback, live: true }
        observers.push(this.record)
      }
      observe() {}
      disconnect() {
        this.record.live = false
      }
    },
  )
})

type Props = Partial<Parameters<typeof InfiniteList<string>>[0]>

function list(props: Props) {
  return (
    <InfiniteList
      items={['uno', 'dos']}
      total={4}
      getKey={(item) => item}
      renderItem={(item) => item}
      hasMore
      loading={false}
      onLoadMore={() => Promise.resolve()}
      {...props}
    />
  )
}

/** A load that stays in flight until told. */
function deferred() {
  let finish = () => {}
  const onLoadMore = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)))
  return { onLoadMore, finish: () => act(async () => finish()) }
}

describe('infinite list', () => {
  it('loads when the end comes near, once at a time', async () => {
    const { onLoadMore, finish } = deferred()
    render(list({ onLoadMore }))
    expect(screen.getByRole('status')).toHaveTextContent('2 de 4')
    await reachEnd()
    await reachEnd()
    await userEvent.click(screen.getByRole('button', { name: 'Cargar más' }))
    expect(onLoadMore).toHaveBeenCalledTimes(1)
    await finish()
    await reachEnd()
    expect(onLoadMore).toHaveBeenCalledTimes(2)
  })

  it('asks for nothing while loading', async () => {
    const onLoadMore = vi.fn(() => Promise.resolve())
    render(list({ onLoadMore, loading: true }))
    expect(screen.getByText('Cargando más…')).toBeInTheDocument()
    await reachEnd()
    await userEvent.click(screen.getByRole('button', { name: 'Cargar más' }))
    expect(onLoadMore).not.toHaveBeenCalled()
  })

  it('loads from the button where there is no observer', async () => {
    vi.stubGlobal('IntersectionObserver', undefined)
    const onLoadMore = vi.fn(() => Promise.resolve())
    render(list({ onLoadMore }))
    await userEvent.click(screen.getByRole('button', { name: 'Cargar más' }))
    expect(onLoadMore).toHaveBeenCalledTimes(1)
  })

  it('keeps what is loaded after a failure and waits for a retry', async () => {
    const onLoadMore = vi.fn(() => Promise.resolve())
    render(list({ onLoadMore, error: new Error('no') }))
    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    await reachEnd()
    expect(onLoadMore).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(onLoadMore).toHaveBeenCalledTimes(1)
  })

  it('stops at the end and keeps the focus on the count', async () => {
    const onLoadMore = vi.fn(() => Promise.resolve())
    const view = render(list({ onLoadMore }))
    await userEvent.click(screen.getByRole('button', { name: 'Cargar más' }))
    view.rerender(list({ onLoadMore, items: ['uno', 'dos', 'tres', 'cuatro'], hasMore: false }))
    expect(screen.queryByRole('button', { name: 'Cargar más' })).not.toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveFocus()
    await reachEnd()
    expect(onLoadMore).toHaveBeenCalledTimes(1)
  })
})
