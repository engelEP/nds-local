import { Navigate, useParams } from 'react-router'
import { ERROR_CODE, isApiError } from '@/shared/api/client'
import { count } from '@/shared/lib/format'
import { paths } from '@/shared/lib/paths'
import { BackLink } from '@/shared/ui/back-link'
import { PageHeader } from '@/shared/ui/page-header'
import { QueryState } from '@/shared/ui/query-state'
import { TabNav } from '@/shared/ui/tab-nav'
import { gameTitle, OTHER_GAME_ID, useGame, type Game } from './api'
import { offerSentence } from './offers'
import { tabsOf, type GameTab } from './registry'

function GameDetail({ game, tabs, current }: { game: Game; tabs: GameTab[]; current: GameTab }) {
  const title = gameTitle(game)
  return (
    <>
      <PageHeader title={title}>
        {offerSentence(game)} {count.profiles(game.profile_count)}.
      </PageHeader>
      <TabNav
        label={`Secciones de ${title}`}
        tabs={tabs.map(({ slug, label }) => ({ to: paths.gameTab(game.id, slug), label }))}
      />
      {current.element}
    </>
  )
}

export function GamePage() {
  const { gameId = '', tab } = useParams()
  const game = useGame(gameId)
  const tabs = tabsOf(gameId)
  const current = tabs.find(({ slug }) => slug === tab)
  const unknown = isApiError(game.error, ERROR_CODE.notFound)

  // "Other games" is only there while it has profiles.
  if (unknown && gameId === OTHER_GAME_ID) return <Navigate to={paths.games} replace />
  // No tab, or not one of this game.
  const [first] = tabs
  if (!current && first) return <Navigate to={paths.gameTab(gameId, first.slug)} replace />

  return (
    <>
      <BackLink to={paths.games}>Todos los juegos</BackLink>
      {unknown || !current ? (
        <PageHeader title="Juego no encontrado">Este servidor no atiende ningún juego con ese nombre.</PageHeader>
      ) : (
        <QueryState query={game}>
          {(data) => <GameDetail key={data.id} game={data} tabs={tabs} current={current} />}
        </QueryState>
      )}
    </>
  )
}
