import { useState, type FormEvent } from 'react'
import { CheckCircle2, MapPin, Siren, Truck, User } from 'lucide-react'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { SelectInput, TextInput } from '../components/common/FormField'
import { IncidentTypeLabel, ResponderStatusBadge, ResponderTypeLabel, SeverityBadge, StatusBadge } from '../components/common/Badge'
import { LiveStatus, PageHeader } from '../components/common/PageHeader'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'
import { useAuth } from '../contexts/AuthContext'
import { useIncidentActions } from '../hooks/useIncidentActions'
import { useResource } from '../hooks/useResource'
import { toAppError } from '../services/errors'
import { incidentService } from '../services/incidentService'
import { responderService } from '../services/responderService'
import { RESPONDER_TYPES, type Incident, type Responder, type ResponderType } from '../types/api'
import { formatDateTime, RESPONDER_TYPE_LABEL, timeAgo } from '../utils/format'

/**
 * Home page of a RESPONDER account: its own unit, the incident it is handling now (with a "Resolve" button)
 * and the incidents it handled before. The backend only returns incidents assigned to this account's unit.
 */
export default function MyAssignment() {
  const { user } = useAuth()
  const unit = useResource<Responder>((signal) => responderService.mine(signal))
  const incidents = useResource<Incident[]>((signal) => incidentService.list(undefined, signal))
  const reloadAll = () => {
    void unit.reload()
    void incidents.reload()
  }
  const { dialog, buttonsFor } = useIncidentActions(reloadAll)

  const noUnitYet = unit.error?.status === 404
  const list = incidents.data ?? []
  const current = list.find((i) => i.status === 'ASSIGNED') ?? null
  const history = list.filter((i) => i.status === 'RESOLVED')

  return (
    <>
      <PageHeader title={`Responder ${user?.username ?? ''}`} subtitle="Your unit and the incident you are handling." actions={<LiveStatus resource={incidents} />} />

      <div className="space-y-6">
        <Card title="My unit">
          {unit.loading ? (
            <LoadingState label="Loading your unit..." />
          ) : noUnitYet ? (
            <SetUpUnit onDone={reloadAll} />
          ) : unit.error && !unit.data ? (
            <ErrorState error={unit.error} onRetry={() => void unit.reload()} />
          ) : unit.data ? (
            <div className="flex flex-wrap items-center gap-x-8 gap-y-3">
              <div className="flex items-center gap-3">
                <Truck className="h-8 w-8 text-sky" aria-hidden="true" />
                <div>
                  <p className="text-lg font-semibold text-ink">{unit.data.name}</p>
                  <ResponderTypeLabel type={unit.data.type} />
                </div>
              </div>
              <ResponderStatusBadge status={unit.data.status} />
              {unit.data.zone && (
                <span className="inline-flex items-center gap-1.5 text-sm text-mute">
                  <MapPin className="h-4 w-4" aria-hidden="true" /> {unit.data.zone}
                </span>
              )}
              <p className="w-full text-sm text-mute">
                {unit.data.status === 'AVAILABLE'
                  ? 'You are available. New incidents of your type are given to the first free unit, so you get one when the units before you are busy.'
                  : 'You are busy with the incident below. Resolve it when the job is done to become available again.'}
              </p>
            </div>
          ) : null}
        </Card>

        <Card title="Current incident" actions={current ? buttonsFor(current) : undefined}>
          {incidents.loading ? (
            <LoadingState />
          ) : incidents.error && !incidents.data ? (
            <ErrorState error={incidents.error} onRetry={() => void incidents.reload()} />
          ) : current ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-lg font-semibold text-ink">Incident #{current.id}</span>
                <IncidentTypeLabel type={current.type} />
                <SeverityBadge severity={current.severity} />
                <StatusBadge status={current.status} />
              </div>
              <p className="text-sm text-ink">{current.description}</p>
              <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-mute">
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-4 w-4" aria-hidden="true" /> {current.locationText}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <User className="h-4 w-4" aria-hidden="true" /> Reported by {current.reportedBy.username}
                </span>
                <span>Reported {timeAgo(current.createdAt)}</span>
              </div>
            </div>
          ) : (
            <EmptyState icon={Siren} title="No incident assigned" message="When an incident is given to your unit it appears here." />
          )}
        </Card>

        <Card title="Handled before" subtitle={`${history.length} resolved`}>
          {history.length === 0 ? (
            <EmptyState icon={CheckCircle2} title="Nothing resolved yet" />
          ) : (
            <ul className="divide-y divide-white/10">
              {history.map((i) => (
                <li key={i.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5 text-sm">
                  <span className="flex items-center gap-3">
                    <span className="font-medium text-ink">#{i.id}</span>
                    <IncidentTypeLabel type={i.type} />
                    <span className="text-mute">{i.locationText}</span>
                  </span>
                  <span className="text-mute">Resolved {formatDateTime(i.resolvedAt)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      {dialog}
    </>
  )
}

/** Shown when the account has no unit yet (for example responder-service was down during registration). */
function SetUpUnit({ onDone }: { onDone: () => void }) {
  const [type, setType] = useState<ResponderType>('AMBULANCE')
  const [name, setName] = useState('')
  const [zone, setZone] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await responderService.registerMine({ type, name: name.trim() || undefined, zone: zone.trim() || undefined })
      onDone()
    } catch (err) {
      setError(toAppError(err).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-3">
      <p className="text-sm text-mute sm:col-span-3">Your account has no unit yet. Set it up to start receiving incidents.</p>
      <SelectInput id="setupType" label="Unit type" value={type} onChange={(e) => setType(e.target.value as ResponderType)}>
        {RESPONDER_TYPES.map((t) => (
          <option key={t} value={t}>
            {RESPONDER_TYPE_LABEL[t]}
          </option>
        ))}
      </SelectInput>
      <TextInput id="setupName" label="Unit name (optional)" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} />
      <TextInput id="setupZone" label="Zone (optional)" value={zone} onChange={(e) => setZone(e.target.value)} maxLength={50} />
      {error && (
        <p className="text-sm text-critical sm:col-span-3" role="alert">
          {error}
        </p>
      )}
      <div className="sm:col-span-3">
        <Button type="submit" icon={Truck} loading={busy}>
          Set up my unit
        </Button>
      </div>
    </form>
  )
}
