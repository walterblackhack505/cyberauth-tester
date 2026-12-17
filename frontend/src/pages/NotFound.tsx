import { Link } from 'react-router-dom'
import { Compass } from 'lucide-react'
import { EmptyState } from '../components/ui'

export default function NotFound() {
  return (
    <EmptyState icon={<Compass size={20} />} title="Page not found">
      <Link to="/" className="text-accent hover:underline">Back to the dashboard</Link>
    </EmptyState>
  )
}
