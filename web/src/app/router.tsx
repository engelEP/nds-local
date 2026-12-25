import { Navigate, type RouteObject } from 'react-router'
import { GamePage } from '@/features/games/game-page'
import { GamesPage } from '@/features/games/games-page'
import { ProfilePage } from '@/features/games/profiles/profile-page'
import { ServerPage } from '@/features/server/server-page'
import { paths, routePatterns } from '@/shared/lib/paths'
import { ErrorBoundary } from './error-boundary'
import { NotFound } from './not-found'
import { Shell } from './shell'

export const routes: RouteObject[] = [
  {
    path: routePatterns.home,
    element: <Shell />,
    errorElement: <ErrorBoundary />,
    children: [
      {
        // Keeps the navigation when a page breaks.
        errorElement: <ErrorBoundary />,
        children: [
          { index: true, element: <Navigate to={paths.games} replace /> },
          { path: routePatterns.games, element: <GamesPage /> },
          { path: routePatterns.game, element: <GamePage /> },
          { path: routePatterns.gameTab, element: <GamePage /> },
          { path: routePatterns.profile, element: <ProfilePage /> },
          { path: routePatterns.server, element: <ServerPage /> },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
]
