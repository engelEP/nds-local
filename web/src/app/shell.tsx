import { Gamepad2, Server } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { NavLink, Outlet, ScrollRestoration, matchPath, useLocation, type Location } from 'react-router'
import { PROFILES_TAB, paths, routePatterns } from '@/shared/lib/paths'

const LINKS = [
  { to: paths.games, label: 'Juegos', icon: Gamepad2 },
  { to: paths.server, label: 'Servidor', icon: Server },
]

// A game's list of profiles keeps its position however the reader comes back to it.
const scrollKey = (location: Location) =>
  matchPath(routePatterns.gameTab, location.pathname)?.params.tab === PROFILES_TAB ? location.pathname : location.key

/** A tab is part of its game's page, not a page of its own. */
function pageOf(pathname: string) {
  const game = matchPath(routePatterns.gameTab, pathname) ?? matchPath(routePatterns.game, pathname)
  return game?.params.gameId ? paths.game(game.params.gameId) : pathname
}

export function Shell() {
  const { pathname } = useLocation()
  const main = useRef<HTMLElement>(null)
  const page = pageOf(pathname)
  const previous = useRef(page)

  // Screen readers and keyboards start at the new page, not at the clicked link.
  useEffect(() => {
    if (previous.current === page) return
    previous.current = page
    main.current?.focus({ preventScroll: true })
  }, [page])

  return (
    <div className="min-h-dvh">
      <a
        href="#contenido"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2"
      >
        Saltar al contenido
      </a>
      {/* The two screens and the hinge between them. */}
      <header className="border-b-4 border-double border-frame bg-card">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-3 py-2 sm:px-5">
          <p className="flex items-center gap-2 font-mono text-base font-bold">
            <span aria-hidden className="grid gap-0.5">
              <span className="block h-2 w-4 rounded-[2px] bg-primary" />
              <span className="block h-2 w-4 rounded-[2px] bg-primary" />
            </span>
            nds-local
          </p>
          <nav aria-label="Principal" className="w-full sm:w-auto">
            <ul className="grid grid-cols-2 gap-1.5 sm:flex">
              {LINKS.map(({ to, label, icon: Icon }) => (
                <li key={to} className="grid">
                  <NavLink
                    to={to}
                    className={({ isActive }) =>
                      `flex min-h-11 flex-col items-center justify-center gap-0.5 rounded-md border-2 px-2 py-1 text-center text-xs font-semibold sm:flex-row sm:gap-2 sm:px-3 sm:text-sm ${
                        isActive
                          ? 'border-primary bg-primary text-primary-foreground'
                          : 'border-frame bg-card hover:bg-muted'
                      }`
                    }
                  >
                    <Icon className="size-4" aria-hidden />
                    {label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>
      <main ref={main} id="contenido" tabIndex={-1} className="mx-auto max-w-5xl px-3 py-5 sm:px-5 sm:py-7">
        <Outlet />
      </main>
      <ScrollRestoration getKey={scrollKey} />
    </div>
  )
}
