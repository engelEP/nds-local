import { Link } from 'react-router'
import { count } from '@/shared/lib/format'
import { paths } from '@/shared/lib/paths'
import { Button } from '@/shared/ui/button'
import { PageHeader } from '@/shared/ui/page-header'
import { Panel } from '@/shared/ui/panel'
import { QueryState } from '@/shared/ui/query-state'
import { gameTitle, useGames, type Game } from './api'
import { offerSentence } from './offers'

function GameCard({ game }: { game: Game }) {
  const title = gameTitle(game)
  return (
    <Panel title={title} className="h-full">
      <div className="grid justify-items-start gap-2">
        <p>{offerSentence(game)}</p>
        <p className="text-sm text-muted-foreground">{count.profiles(game.profile_count)}</p>
        <Button asChild variant="outline">
          <Link to={paths.game(game.id)} aria-label={`Abrir ${title}`}>
            Abrir
          </Link>
        </Button>
      </div>
    </Panel>
  )
}

export function GamesPage() {
  const games = useGames()
  return (
    <>
      <PageHeader title="Juegos">Los juegos que atiende este servidor.</PageHeader>
      <QueryState query={games}>
        {(data) =>
          data.length === 0 ? (
            <p className="text-muted-foreground">No hay juegos cargados.</p>
          ) : (
            <ul className="grid gap-4 sm:grid-cols-2">
              {data.map((game) => (
                <li key={game.id} className="min-w-0">
                  <GameCard game={game} />
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </>
  )
}
