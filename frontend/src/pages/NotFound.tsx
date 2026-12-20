import { Link } from 'react-router-dom'
import { EmptyState } from '../components/ui'
import { useT } from '../lib/i18n'

export default function NotFound() {
  const t = useT()
  return (
    <EmptyState
      title={t('Page not found', 'पेज नहीं मिला')}
      hint={t('This page does not exist.', 'यह पेज मौजूद नहीं है।')}
      action={
        <Link className="text-accent underline" to="/">
          {t('Home', 'होम')}
        </Link>
      }
    />
  )
}
