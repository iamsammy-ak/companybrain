// Dialogs for correcting extracted records. A correction is stored with origin "user" and audited by the backend.
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { ActionItemOut, DecisionOut, MeetingReport, MetaOptions, PeopleList } from '../../api/types'
import { Dialog, useToast } from '../../components/ui/overlay'
import { Button, Field, Input, Select, Textarea } from '../../components/ui/primitives'
import { FormError } from '../../components/ui/states'
import { humanize } from '../../lib/format'

function usePeople() {
  return useQuery({ queryKey: ['people', 'all'], queryFn: () => api.get<PeopleList>('/api/people'), staleTime: 5 * 60_000 })
}
function useMeta() {
  return useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
}

const REFRESH = ['decisions', 'action-items', 'meeting', 'meetings', 'insights', 'home', 'project', 'person']

function useRefresh() {
  const queryClient = useQueryClient()
  return () => {
    for (const key of REFRESH) void queryClient.invalidateQueries({ queryKey: [key] })
  }
}

export function DecisionEditDialog({ decision, onClose }: { decision: DecisionOut; onClose: () => void }) {
  const toast = useToast()
  const refresh = useRefresh()
  const queryClient = useQueryClient()
  const people = usePeople()
  const meta = useMeta()
  const [title, setTitle] = useState(decision.title)
  const [description, setDescription] = useState(decision.description)
  const [rationale, setRationale] = useState(decision.rationale ?? '')
  const [owner, setOwner] = useState(decision.owner?.id ?? '')
  const [status, setStatus] = useState(decision.status)
  const [date, setDate] = useState(decision.date ?? '')

  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, string | null> = {}
      if (title.trim() !== decision.title) body.title = title.trim()
      if (description.trim() !== decision.description) body.description = description.trim()
      if (rationale.trim() !== (decision.rationale ?? '')) body.rationale = rationale.trim()
      if (owner !== (decision.owner?.id ?? '')) body.owner_id = owner
      if (status !== decision.status) body.status = status
      if (date !== (decision.date ?? '')) body.date = date || null
      return api.patch<DecisionOut>(`/api/decisions/${decision.id}`, body)
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(['decision', saved.id], saved)
      refresh()
      toast.ok('Decision corrected', 'The change is recorded as made by a person and written to the audit log.')
      onClose()
    },
  })

  return (
    <Dialog
      title="Correct this decision"
      description="Use this when the extraction got the owner, the wording or the status wrong. The source excerpt stays linked."
      size="lg"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={save.isPending} disabled={!title.trim()} onClick={() => save.mutate()}>
            Save correction
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Title">{(id) => <Input id={id} value={title} onChange={(e) => setTitle(e.target.value)} data-autofocus />}</Field>
        <Field label="What was decided">{(id) => <Textarea id={id} rows={4} value={description} onChange={(e) => setDescription(e.target.value)} />}</Field>
        <Field label="Rationale">{(id) => <Textarea id={id} rows={3} value={rationale} onChange={(e) => setRationale(e.target.value)} />}</Field>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Owner">
            {(id) => (
              <Select id={id} value={owner} onChange={(e) => setOwner(e.target.value)}>
                <option value="">No owner assigned</option>
                {decision.owner && !people.data && <option value={decision.owner.id}>{decision.owner.name}</option>}
                {people.data?.items.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Status">
            {(id) => (
              <Select id={id} value={status} onChange={(e) => setStatus(e.target.value)}>
                {(meta.data?.decision_statuses ?? [decision.status]).map((s) => (
                  <option key={s} value={s}>
                    {humanize(s)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Date">{(id) => <Input id={id} type="date" value={date} onChange={(e) => setDate(e.target.value)} className="[color-scheme:dark]" />}</Field>
        </div>
        <FormError error={save.error} />
      </div>
    </Dialog>
  )
}

export function ActionEditDialog({ action, onClose }: { action: ActionItemOut; onClose: () => void }) {
  const toast = useToast()
  const refresh = useRefresh()
  const people = usePeople()
  const meta = useMeta()
  const [text, setText] = useState(action.text)
  const [owner, setOwner] = useState(action.owner?.id ?? '')
  const [deadline, setDeadline] = useState(action.deadline ?? '')
  const [status, setStatus] = useState(action.status)

  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, string | null> = {}
      if (text.trim() !== action.text) body.text = text.trim()
      if (owner !== (action.owner?.id ?? '')) body.owner_id = owner
      if (deadline !== (action.deadline ?? '')) body.deadline = deadline || null
      if (status !== action.status) body.status = status
      return api.patch<ActionItemOut>(`/api/action-items/${action.id}`, body)
    },
    onSuccess: () => {
      refresh()
      toast.ok('Action item corrected')
      onClose()
    },
  })

  return (
    <Dialog
      title="Correct this action item"
      description="Fix the owner, the deadline or the wording, or mark it done."
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={save.isPending} disabled={!text.trim()} onClick={() => save.mutate()}>
            Save correction
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Action">{(id) => <Textarea id={id} rows={3} value={text} onChange={(e) => setText(e.target.value)} data-autofocus />}</Field>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Owner">
            {(id) => (
              <Select id={id} value={owner} onChange={(e) => setOwner(e.target.value)}>
                <option value="">No owner</option>
                {action.owner && !people.data && <option value={action.owner.id}>{action.owner.name}</option>}
                {people.data?.items.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Deadline">{(id) => <Input id={id} type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} className="[color-scheme:dark]" />}</Field>
          <Field label="Status">
            {(id) => (
              <Select id={id} value={status} onChange={(e) => setStatus(e.target.value)}>
                {(meta.data?.action_statuses ?? [action.status]).map((s) => (
                  <option key={s} value={s}>
                    {humanize(s)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        <FormError error={save.error} />
      </div>
    </Dialog>
  )
}

export function MeetingEditDialog({ meeting, onClose }: { meeting: MeetingReport; onClose: () => void }) {
  const toast = useToast()
  const refresh = useRefresh()
  const queryClient = useQueryClient()
  const meta = useMeta()
  const [title, setTitle] = useState(meeting.title)
  const [date, setDate] = useState(meeting.date ?? '')
  const [department, setDepartment] = useState(meeting.department)

  const save = useMutation({
    mutationFn: () => api.patch<MeetingReport>(`/api/meetings/${meeting.id}`, { title: title.trim(), date: date || null, department }),
    onSuccess: (saved) => {
      queryClient.setQueryData(['meeting', saved.id], saved)
      refresh()
      toast.ok('Meeting corrected')
      onClose()
    },
  })

  return (
    <Dialog
      title="Correct this meeting"
      onClose={onClose}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={save.isPending} disabled={!title.trim()} onClick={() => save.mutate()}>
            Save correction
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Title">{(id) => <Input id={id} value={title} onChange={(e) => setTitle(e.target.value)} data-autofocus />}</Field>
        <Field label="Date">{(id) => <Input id={id} type="date" value={date} onChange={(e) => setDate(e.target.value)} className="[color-scheme:dark]" />}</Field>
        <Field label="Department">
          {(id) => (
            <Select id={id} value={department} onChange={(e) => setDepartment(e.target.value)}>
              {!meta.data?.departments.includes(department) && <option value={department}>{department || 'None'}</option>}
              {meta.data?.departments.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <FormError error={save.error} />
      </div>
    </Dialog>
  )
}
