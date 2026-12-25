import { Link } from 'react-router'
import { paths } from '@/shared/lib/paths'
import { Button } from '@/shared/ui/button'
import { PageHeader } from '@/shared/ui/page-header'

export function NotFound() {
  return (
    <>
      <PageHeader title="Página no encontrada">Esa dirección no existe.</PageHeader>
      <Button asChild>
        <Link to={paths.games}>Ir a juegos</Link>
      </Button>
    </>
  )
}
