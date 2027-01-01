import { Hammer } from 'lucide-react'
import { Card } from '../components/ui'

export default function ComingSoon({ title, stage }) {
  return (
    <Card className="mx-auto mt-10 max-w-lg p-8 text-center">
      <Hammer className="mx-auto mb-3 text-brand-500" size={32} />
      <h1 className="text-lg font-semibold">{title}</h1>
      <p className="mt-2 text-sm text-slate-500">
        This page is built in frontend stage {stage}. The backend endpoints for it already exist.
      </p>
    </Card>
  )
}
