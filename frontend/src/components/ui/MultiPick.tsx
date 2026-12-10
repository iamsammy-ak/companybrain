import { useState } from 'react'
import { X } from 'lucide-react'
import { Button, Select } from './primitives'

export interface PickOption {
  value: string
  label: string
}

/** Pick several items from a list: a select to add, removable chips for what is chosen. */
export function MultiPick({ label, options, value, onChange, placeholder, emptyText }: { label: string; options: PickOption[]; value: string[]; onChange: (next: string[]) => void; placeholder: string; emptyText?: string }) {
  const [pending, setPending] = useState('')
  const labelOf = (v: string) => options.find((o) => o.value === v)?.label ?? v
  const remaining = options.filter((o) => !value.includes(o.value))
  return (
    <div>
      <p className="mb-1.5 text-[13px] font-medium text-fg-2">{label}</p>
      {value.length > 0 ? (
        <ul className="mb-2 flex flex-wrap gap-1.5">
          {value.map((v) => (
            <li key={v} className="inline-flex min-h-7 max-w-full items-center gap-1 rounded-full border border-line-strong bg-raised py-0.5 pl-2.5 pr-1 text-[13px] text-fg-2">
              <span className="min-w-0 [overflow-wrap:anywhere]">{labelOf(v)}</span>
              <button type="button" aria-label={`Remove ${labelOf(v)}`} onClick={() => onChange(value.filter((x) => x !== v))} className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full hover:bg-line hover:text-fg">
                <X className="h-3 w-3" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        emptyText && <p className="mb-2 text-[13px] text-fg-3">{emptyText}</p>
      )}
      <div className="flex gap-2">
        <Select aria-label={placeholder} value={pending} onChange={(e) => setPending(e.target.value)} disabled={remaining.length === 0}>
          <option value="">{remaining.length === 0 ? 'Nothing left to add' : placeholder}</option>
          {remaining.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
        <Button
          disabled={!pending}
          onClick={() => {
            onChange([...value, pending])
            setPending('')
          }}
        >
          Add
        </Button>
      </div>
    </div>
  )
}
