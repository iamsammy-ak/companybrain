import { useEffect, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Copy, Cpu, Download, KeyRound, Lock, Plus, RefreshCw, RotateCcw, Search, ShieldCheck, Trash2 } from 'lucide-react'
import { api, errorMessage, withQuery } from '../../api/client'
import type { AccessPolicies, AdminUser, AdminUserList, ApiToken, ApiTokenCreated, AuditEntry, AuditList, MetaOptions, ModelSettings, ModelTest, ReindexResult, ResetResult, SystemStatus } from '../../api/types'
import { VisibilityBadge } from '../../components/badges'
import { ConfirmDialog, Dialog, useToast } from '../../components/ui/overlay'
import { Avatar, Badge, Button, Card, Checkbox, Field, Input, MetaList, Select, Skeleton, Tabs, buttonClass } from '../../components/ui/primitives'
import { ErrorState, FormError, LoadingRows, Page, PageHeader } from '../../components/ui/states'
import { DataTable, Pagination, type Column } from '../../components/ui/table'
import { cn, formatDateTime, formatNumber, humanize } from '../../lib/format'
import { useDebounced, useDocumentTitle, useUrlState } from '../../lib/hooks'
import { useSession } from '../../state/session'

type Tab = 'users' | 'access' | 'tokens' | 'model' | 'engine' | 'audit' | 'maintenance'

/* ------------------------------------------------------------------ Users */

function UsersTab() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const { me, refreshMe } = useSession()
  const list = useQuery({ queryKey: ['admin-users'], queryFn: () => api.get<AdminUserList>('/api/admin/users') })
  const update = useMutation({
    mutationFn: (args: { id: string; changes: Record<string, string | boolean> }) => api.patch<AdminUser>(`/api/admin/users/${args.id}`, args.changes),
    onSuccess: (user, args) => {
      queryClient.setQueryData<AdminUserList>(['admin-users'], (old) => (old ? { ...old, items: old.items.map((u) => (u.id === user.id ? user : u)) } : old))
      void queryClient.invalidateQueries({ queryKey: ['auth', 'users'] })
      void queryClient.invalidateQueries({ queryKey: ['people'] })
      if (args.id === me.user.id) void refreshMe()
      toast.ok(`${user.name} updated`, 'Permissions change at once: they are read from the database on every request.')
    },
    onError: (e) => toast.error('Could not change the user', errorMessage(e)),
  })

  const columns: Column<AdminUser>[] = [
    {
      key: 'name',
      header: 'User',
      sort: (u) => u.name,
      csv: (u) => u.name,
      cell: (u) => (
        <div className="flex min-w-[200px] items-center gap-3">
          <Avatar name={u.name} size={30} />
          <div className="min-w-0">
            <p className="truncate text-[13.5px] font-medium text-fg">
              {u.name}
              {u.id === me.user.id && <span className="ml-1.5 text-xs font-normal text-fg-3">(you)</span>}
            </p>
            <p className="truncate text-xs text-fg-3">{u.email}</p>
          </div>
        </div>
      ),
    },
    { key: 'title', header: 'Title', sort: (u) => u.title, csv: (u) => u.title, hideOnMobile: true, cell: (u) => <span className="text-fg-3">{u.title}</span> },
    {
      key: 'department',
      header: 'Department',
      sort: (u) => u.department,
      csv: (u) => u.department,
      cell: (u) => (
        <Select aria-label={`Department of ${u.name}`} className="h-8 min-w-[130px] text-[13px]" value={u.department} disabled={update.isPending} onChange={(e) => update.mutate({ id: u.id, changes: { department: e.target.value } })}>
          {!list.data?.departments.includes(u.department) && <option value={u.department}>{u.department}</option>}
          {list.data?.departments.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </Select>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      sort: (u) => u.role_label,
      csv: (u) => u.role_label,
      cell: (u) => (
        <Select aria-label={`Role of ${u.name}`} className="h-8 min-w-[150px] text-[13px]" value={u.role} disabled={update.isPending} onChange={(e) => update.mutate({ id: u.id, changes: { role: e.target.value } })}>
          {list.data?.roles.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </Select>
      ),
    },
    {
      key: 'executive',
      header: 'Executive',
      csv: (u) => (u.is_executive ? 'yes' : 'no'),
      hideOnMobile: true,
      cell: (u) => (
        <Checkbox checked={u.is_executive} disabled={update.isPending} onChange={(v) => update.mutate({ id: u.id, changes: { is_executive: v } })}>
          <span className="sr-only">{u.name} is an executive</span>
        </Checkbox>
      ),
    },
    {
      key: 'signin',
      header: 'Demo sign-in',
      csv: (u) => (u.can_sign_in ? 'yes' : 'no'),
      hideOnMobile: true,
      cell: (u) => (
        <Checkbox checked={u.can_sign_in} disabled={update.isPending} onChange={(v) => update.mutate({ id: u.id, changes: { can_sign_in: v } })}>
          <span className="sr-only">{u.name} can sign in</span>
        </Checkbox>
      ),
    },
    {
      key: 'active',
      header: 'Active',
      csv: (u) => (u.active ? 'yes' : 'no'),
      hideOnMobile: true,
      cell: (u) => (
        <Checkbox checked={u.active} disabled={update.isPending} onChange={(v) => update.mutate({ id: u.id, changes: { active: v } })}>
          <span className="sr-only">{u.name} is active</span>
        </Checkbox>
      ),
    },
  ]

  if (list.isPending) return <LoadingRows rows={8} />
  if (list.isError) return <ErrorState error={list.error} onRetry={() => void list.refetch()} />
  return (
    <div>
      <p className="mb-3 max-w-3xl text-[13px] leading-relaxed text-fg-3">
        Roles decide what each person can retrieve. Department heads also see their department's confidential documents; executives see every department's department-level documents. At least one administrator must remain.
      </p>
      <DataTable columns={columns} rows={list.data.items} rowKey={(u) => u.id} caption="Users and roles" pageSize={15} exportName="companybrain-users" initialSort={{ key: 'name', dir: 'asc' }} dense />
    </div>
  )
}

/* ----------------------------------------------------------------- Access */

function AccessTab() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const policies = useQuery({ queryKey: ['access-policies'], queryFn: () => api.get<AccessPolicies>('/api/admin/access-policies') })
  const [editing, setEditing] = useState<AccessPolicies['default_policies'][number] | null>(null)
  const [visibility, setVisibility] = useState('company')
  const [departments, setDepartments] = useState<string[]>([])
  const save = useMutation({
    mutationFn: () => api.put<AccessPolicies>(`/api/admin/access-policies/${editing?.doc_type}`, { visibility, departments }),
    onSuccess: (next) => {
      queryClient.setQueryData(['access-policies'], next)
      toast.ok('Default access saved', 'It applies to documents of this type uploaded from now on.')
      setEditing(null)
    },
  })
  const visibilityLabel = (value: string) => meta.data?.visibilities.find((v) => v.value === value)?.label

  if (policies.isPending) return <LoadingRows rows={6} />
  if (policies.isError) return <ErrorState error={policies.error} onRetry={() => void policies.refetch()} />
  const data = policies.data

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <div className="space-y-5">
        <Card as="section" className="p-4">
          <h2 className="text-sm font-semibold text-fg">Visibility levels</h2>
          <ul className="mt-3 divide-y divide-line/70">
            {data.levels.map((level) => (
              <li key={level.visibility} className="flex items-start gap-3 py-2.5 first:pt-0 last:pb-0">
                <div className="w-[128px] shrink-0">
                  <VisibilityBadge visibility={level.visibility} label={visibilityLabel(level.visibility)} />
                </div>
                <p className="min-w-0 flex-1 text-[13px] leading-relaxed text-fg-2">{level.description}</p>
                <p className="tabular shrink-0 text-right text-[13px] text-fg">
                  {formatNumber(level.documents)}
                  <span className="block text-xs text-fg-3">documents</span>
                </p>
              </li>
            ))}
          </ul>
        </Card>
        <Card as="section" className="p-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-fg">
            <ShieldCheck className="h-4 w-4 text-violet" aria-hidden />
            Rules that always apply
          </h2>
          <ul className="mt-3 space-y-2 text-[13px] leading-relaxed text-fg-2">
            {data.rules.map((rule) => (
              <li key={rule} className="flex gap-2.5">
                <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-violet" aria-hidden />
                {rule}
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card as="section" className="p-4">
        <h2 className="text-sm font-semibold text-fg">Default access by document type</h2>
        <p className="mt-1 text-[13px] leading-relaxed text-fg-3">{data.note}</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[320px] text-left text-[13px]">
            <caption className="sr-only">Default access by document type</caption>
            <thead className="text-xs text-fg-3">
              <tr className="border-b border-line">
                <th scope="col" className="py-2 pr-3 font-medium">
                  Document type
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Default access
                </th>
                <th scope="col" className="py-2 font-medium">
                  <span className="sr-only">Change</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.default_policies.map((policy) => (
                <tr key={policy.doc_type} className="border-b border-line/60 last:border-0" data-testid="policy-row">
                  <td className="py-2 pr-3 text-fg">{policy.doc_type_label}</td>
                  <td className="py-2 pr-3">
                    <span className="flex flex-wrap items-center gap-1.5">
                      <VisibilityBadge visibility={policy.visibility} label={visibilityLabel(policy.visibility)} />
                      {policy.departments.map((d) => (
                        <Badge key={d}>{d}</Badge>
                      ))}
                      {!policy.is_default && <span className="text-xs text-fg-3">set by an administrator</span>}
                    </span>
                  </td>
                  <td className="py-2 text-right">
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Change the default access of ${policy.doc_type_label}`}
                      onClick={() => {
                        save.reset()
                        setEditing(policy)
                        setVisibility(policy.visibility)
                        setDepartments(policy.departments)
                      }}
                    >
                      Change
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {editing && (
        <Dialog
          title={`Default access: ${editing.doc_type_label}`}
          description="Applies to documents of this type when the uploader does not set the access. Existing documents keep theirs."
          size="sm"
          onClose={() => setEditing(null)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setEditing(null)}>
                Cancel
              </Button>
              <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>
                Save default
              </Button>
            </>
          }
        >
          <div className="space-y-4">
            <Field label="Visibility">
              {(id) => (
                <Select id={id} value={visibility} onChange={(e) => setVisibility(e.target.value)}>
                  {(meta.data?.visibilities ?? []).map((v) => (
                    <option key={v.value} value={v.value}>
                      {v.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            {(visibility === 'department' || visibility === 'confidential') && (
              <fieldset>
                <legend className="mb-2 text-[13px] font-medium text-fg-2">Departments</legend>
                <div className="grid grid-cols-2 gap-2">
                  {meta.data?.departments.map((d) => (
                    <Checkbox key={d} checked={departments.includes(d)} onChange={(on) => setDepartments((l) => (on ? [...l, d] : l.filter((x) => x !== d)))}>
                      {d}
                    </Checkbox>
                  ))}
                </div>
                <p className="mt-2 text-xs text-fg-3">With none listed, the owning department of each document is used.</p>
              </fieldset>
            )}
            <FormError error={save.error} />
          </div>
        </Dialog>
      )}
    </div>
  )
}

/* ----------------------------------------------------------------- Tokens */

function TokensTab() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const [name, setName] = useState('')
  const [created, setCreated] = useState<ApiTokenCreated | null>(null)
  const [copied, setCopied] = useState(false)
  const [revoking, setRevoking] = useState<ApiToken | null>(null)
  const tokens = useQuery({ queryKey: ['admin-tokens'], queryFn: () => api.get<ApiToken[]>('/api/admin/tokens') })
  const create = useMutation({
    mutationFn: () => api.post<ApiTokenCreated>('/api/admin/tokens', { name: name.trim() }),
    onSuccess: (token) => {
      setCreated(token)
      setCopied(false)
      setName('')
      void queryClient.invalidateQueries({ queryKey: ['admin-tokens'] })
    },
  })
  const revoke = useMutation({
    mutationFn: (id: string) => api.delete<ApiToken>(`/api/admin/tokens/${id}`),
    onSuccess: (token) => {
      setRevoking(null)
      void queryClient.invalidateQueries({ queryKey: ['admin-tokens'] })
      toast.ok(`Token "${token.name}" revoked`, 'Calls that use it are refused from now on.')
    },
    onError: (e) => toast.error('Could not revoke the token', errorMessage(e)),
  })

  const copy = async () => {
    if (!created) return
    try {
      await navigator.clipboard.writeText(created.token)
      setCopied(true)
    } catch {
      toast.error('Copy failed', 'Select the token and copy it by hand.')
    }
  }

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
      <Card as="section" className="self-start p-4">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-fg">
          <KeyRound className="h-4 w-4 text-violet" aria-hidden />
          Create an API token
        </h2>
        <p className="mt-1.5 text-[13px] leading-relaxed text-fg-3">
          For other systems that call <code className="rounded bg-raised px-1 py-0.5 font-mono text-xs text-fg-2">POST /api/v1/ask</code> with a bearer token. Each call names the person it is made for and answers with that person's permissions; an unknown address gets company-wide documents only. Calls are audited.
        </p>
        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim()) create.mutate()
          }}
        >
          <Input aria-label="Token name" placeholder="Name, for example: Operations platform" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
          <Button type="submit" variant="primary" icon={<Plus className="h-4 w-4" />} loading={create.isPending} disabled={!name.trim()}>
            Create
          </Button>
        </form>
        <div className="mt-2">
          <FormError error={create.error} />
        </div>
      </Card>

      <section>
        {tokens.isPending && <LoadingRows rows={3} />}
        {tokens.isError && <ErrorState error={tokens.error} onRetry={() => void tokens.refetch()} />}
        {tokens.data && (
          <DataTable<ApiToken>
            caption="API tokens"
            rows={tokens.data}
            rowKey={(t) => t.id}
            empty="No API tokens yet."
            columns={[
              {
                key: 'name',
                header: 'Token',
                cell: (t) => (
                  <div>
                    <p className="text-[13.5px] font-medium text-fg">{t.name}</p>
                    <p className="font-mono text-xs text-fg-3">{t.prefix}…</p>
                  </div>
                ),
              },
              { key: 'created', header: 'Created', hideOnMobile: true, cell: (t) => <span className="tabular whitespace-nowrap">{formatDateTime(t.created_at)}</span> },
              { key: 'used', header: 'Last used', hideOnMobile: true, cell: (t) => <span className="tabular whitespace-nowrap">{t.last_used_at ? formatDateTime(t.last_used_at) : 'Never'}</span> },
              { key: 'state', header: 'State', cell: (t) => (t.active ? <Badge tone="ok">Active</Badge> : <Badge title={t.revoked_at ? `Revoked ${formatDateTime(t.revoked_at)}` : undefined}>Revoked</Badge>) },
              {
                key: 'do',
                header: '',
                cell: (t) =>
                  t.active ? (
                    <div className="flex justify-end">
                      <Button size="sm" variant="ghost" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={() => setRevoking(t)}>
                        Revoke
                      </Button>
                    </div>
                  ) : null,
              },
            ]}
          />
        )}
      </section>

      {created && (
        <Dialog
          title="Copy the token now"
          description="This is the only time the token is shown. CompanyBrain stores a hash of it, not the token."
          onClose={() => setCreated(null)}
          footer={
            <Button variant="primary" onClick={() => setCreated(null)}>
              I have copied it
            </Button>
          }
        >
          <div data-testid="token-created">
            <p className="text-[13px] text-fg-2">{created.name}</p>
            <div className="mt-2 flex items-stretch gap-2">
              <code className="min-w-0 flex-1 select-all break-all rounded-lg border border-line-strong bg-sunken px-3 py-2.5 font-mono text-[13px] text-fg" data-testid="token-value">
                {created.token}
              </code>
              <Button icon={copied ? <Check className="h-4 w-4 text-ok" /> : <Copy className="h-4 w-4" />} onClick={() => void copy()} className="h-auto">
                {copied ? 'Copied' : 'Copy'}
              </Button>
            </div>
            <p className="mt-3 text-xs leading-relaxed text-fg-3">{created.note}</p>
          </div>
        </Dialog>
      )}
      {revoking && (
        <ConfirmDialog
          title="Revoke this token?"
          body={`Systems that use "${revoking.name}" will be refused at once. This cannot be undone; create a new token instead.`}
          confirmLabel="Revoke token"
          danger
          busy={revoke.isPending}
          onConfirm={() => revoke.mutate(revoking.id)}
          onClose={() => setRevoking(null)}
        />
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ Model */

function ModelTab() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const { refreshMe } = useSession()
  const settings = useQuery({ queryKey: ['model-settings'], queryFn: () => api.get<ModelSettings>('/api/settings/model') })
  const [provider, setProvider] = useState('')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [test, setTest] = useState<ModelTest | null>(null)
  const [disconnecting, setDisconnecting] = useState(false)
  const [forget, setForget] = useState(false)

  const data = settings.data
  useEffect(() => {
    if (!data) return
    const initial = data.provider ?? data.providers[0]?.id ?? ''
    setProvider(initial)
    setModel(data.model ?? '')
    setBaseUrl(data.providers.find((p) => p.id === initial)?.base_url ?? '')
  }, [data])
  const info = data?.providers.find((p) => p.id === provider)

  const adopt = (next: ModelSettings) => {
    queryClient.setQueryData(['model-settings'], next)
    void queryClient.invalidateQueries({ queryKey: ['system-status'] })
    void refreshMe()
  }
  const save = useMutation({
    mutationFn: () => api.put<ModelSettings>('/api/settings/model', { provider, model: model.trim(), api_key: apiKey.trim() || null, base_url: info?.base_url_editable ? baseUrl.trim() || null : null }),
    onSuccess: (next) => {
      // The key leaves this page as soon as it is sent; it is never read back.
      setApiKey('')
      setTest(null)
      adopt(next)
      toast.ok('Model settings saved', next.label)
    },
  })
  const disconnect = useMutation({
    mutationFn: () => api.delete<ModelSettings>('/api/settings/model', { forget_keys: forget || undefined }),
    onSuccess: (next) => {
      setDisconnecting(false)
      setTest(null)
      adopt(next)
      toast.ok('Model disconnected', next.label)
    },
    onError: (e) => toast.error('Could not disconnect the model', errorMessage(e)),
  })
  const runTest = useMutation({
    mutationFn: () => api.post<ModelTest>('/api/settings/model/test'),
    onSuccess: setTest,
    onError: (e) => setTest({ ok: false, message: errorMessage(e), latency_ms: 0 }),
  })

  if (settings.isPending) return <LoadingRows rows={4} />
  if (settings.isError || !data) return <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <Card as="section" className="p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-fg">AI model</h2>
          <Badge tone={data.connected ? 'ok' : 'neutral'} icon={<Cpu className="h-3 w-3" aria-hidden />}>
            {data.connected ? 'Model connected' : 'No model connected'}
          </Badge>
        </div>
        <p className="mt-2 text-[13.5px] text-fg-2" data-testid="model-label">
          {data.label}
        </p>
        <p className="mt-1.5 text-[13px] leading-relaxed text-fg-3">{data.note}</p>

        <form
          className="mt-5 space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate()
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Provider">
              {(id) => (
                <Select
                  id={id}
                  value={provider}
                  onChange={(e) => {
                    setProvider(e.target.value)
                    setBaseUrl(data.providers.find((p) => p.id === e.target.value)?.base_url ?? '')
                    setApiKey('')
                  }}
                >
                  {data.providers.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Model name" hint="The model identifier exactly as the provider documents it.">
              {(id) => <Input id={id} value={model} onChange={(e) => setModel(e.target.value)} autoComplete="off" spellCheck={false} />}
            </Field>
          </div>
          {info?.needs_key && (
            <Field
              label="API key"
              hint={
                info.configured ? (
                  <span data-testid="key-status">
                    A key is stored{info.key_hint ? ` (ends in ${info.key_hint})` : ''}
                    {info.key_source ? `, from ${info.key_source === 'env' ? 'an environment variable' : 'the data folder'}` : ''}. It is never shown. Leave this empty to keep it, or paste a new one to replace it.
                  </span>
                ) : (
                  <span data-testid="key-status">No key is stored for this provider. The key is written to the data folder and never returned by the API.</span>
                )
              }
            >
              {(id) => <Input id={id} type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="Paste your API key" autoComplete="off" spellCheck={false} data-testid="api-key-input" />}
            </Field>
          )}
          {info?.base_url_editable && (
            <Field label="Base URL" hint={info.needs_key ? 'Change only for a compatible gateway.' : 'The address of the local model server.'}>
              {(id) => <Input id={id} type="url" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} autoComplete="off" spellCheck={false} />}
            </Field>
          )}
          <FormError error={save.error} />
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant="primary" loading={save.isPending} disabled={!provider || !model.trim() || (Boolean(info?.needs_key) && !info?.configured && !apiKey.trim())}>
              {data.connected ? 'Save model settings' : 'Connect model'}
            </Button>
            {data.connected && (
              <>
                <Button loading={runTest.isPending} onClick={() => runTest.mutate()}>
                  Send a test prompt
                </Button>
                <Button variant="ghost" onClick={() => setDisconnecting(true)}>
                  Disconnect
                </Button>
              </>
            )}
          </div>
          {test && (
            <p className={cn('rounded-lg border px-3 py-2 text-[13px]', test.ok ? 'border-ok/40 bg-ok/10 text-fg' : 'border-danger/40 bg-danger/10 text-danger')} role="status" data-testid="model-test">
              {test.ok ? `The model answered in ${formatNumber(test.latency_ms)} ms. ` : 'The test failed. '}
              {test.message}
            </p>
          )}
        </form>
      </Card>

      <Card as="section" className="self-start p-4 sm:p-5">
        <h2 className="text-sm font-semibold text-fg">Providers</h2>
        <ul className="mt-3 divide-y divide-line/70">
          {data.providers.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0" data-testid="provider-row">
              <div className="min-w-0">
                <p className="text-[13.5px] font-medium text-fg">
                  {p.name}
                  {data.connected && data.provider === p.id && <span className="ml-2 text-xs font-normal text-ok">in use</span>}
                </p>
                <p className="truncate text-xs text-fg-3">{p.needs_key ? (p.configured ? `Key stored${p.key_hint ? `, ends in ${p.key_hint}` : ''}` : 'No key stored') : 'No key needed'}</p>
              </div>
              <Badge tone={p.configured ? 'ok' : 'neutral'}>{p.configured ? 'Configured' : 'Not configured'}</Badge>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-xs leading-relaxed text-fg-3">
          With a model connected, answers are generated from the same retrieved passages and must pass the citation check; otherwise the extractive answer is returned and the answer says so.
        </p>
      </Card>

      {disconnecting && (
        <ConfirmDialog
          title="Disconnect the model?"
          body={
            <div className="space-y-3">
              <p>Answers go back to the extractive engine and are labelled that way.</p>
              <Checkbox checked={forget} onChange={setForget}>
                Also delete the stored API keys from the data folder
              </Checkbox>
            </div>
          }
          confirmLabel="Disconnect"
          danger
          busy={disconnect.isPending}
          onConfirm={() => disconnect.mutate()}
          onClose={() => setDisconnecting(false)}
        />
      )}
    </div>
  )
}

/* ----------------------------------------------------------------- Engine */

export function EngineStatus() {
  const status = useQuery({ queryKey: ['system-status'], queryFn: () => api.get<SystemStatus>('/api/system/status') })
  if (status.isPending) return <Skeleton className="h-64 rounded-xl" />
  if (status.isError) return <ErrorState error={status.error} onRetry={() => void status.refetch()} />
  const s = status.data
  const pipeline = s.pipeline as { mode?: string; queued?: number; running?: number; stages?: number }
  return (
    <div className="grid gap-5 xl:grid-cols-2" data-testid="engine-status">
      <Card as="section" className="p-4 sm:p-5">
        <h2 className="text-sm font-semibold text-fg">Retrieval engine</h2>
        <p className="mt-2 text-[14px] font-medium text-fg" data-testid="retrieval-label">
          {s.engine.retrieval_label}
        </p>
        <MetaList
          className="mt-4"
          items={[
            { label: 'Mode', value: <Badge tone={s.engine.retrieval === 'hybrid' ? 'ok' : 'blue'}>{humanize(s.engine.retrieval)}</Badge> },
            { label: 'Semantic search', value: s.engine.semantic.active ? 'Active' : 'Not active' },
            { label: 'Embedding model', value: `${s.engine.semantic.model} (${s.engine.semantic.installed ? 'installed' : 'not installed'})` },
            { label: 'Why', value: s.engine.semantic.reason },
            ...(s.engine.semantic.active ? [] : [{ label: 'To enable', value: <code className="rounded bg-raised px-1.5 py-0.5 font-mono text-xs">{s.engine.semantic.how_to_enable}</code> }]),
          ]}
        />
      </Card>
      <Card as="section" className="p-4 sm:p-5">
        <h2 className="text-sm font-semibold text-fg">Answer engine</h2>
        <p className="mt-2 text-[14px] font-medium text-fg" data-testid="answer-label">
          {s.engine.answer_label}
        </p>
        <MetaList
          className="mt-4"
          items={[
            { label: 'Model', value: s.engine.model.label },
            { label: 'Pipeline', value: `${humanize(pipeline.mode ?? '')}, ${pipeline.stages ?? 0} stages; ${pipeline.queued ?? 0} queued, ${pipeline.running ?? 0} running` },
            { label: 'Version', value: s.version },
            { label: 'Reference date', value: s.reference_date },
          ]}
        />
      </Card>
      <Card as="section" className="p-4 sm:p-5 xl:col-span-2">
        <h2 className="text-sm font-semibold text-fg">What you can search</h2>
        <dl className="mt-3 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-4 lg:grid-cols-7">
          {Object.entries(s.counts).map(([key, value]) => (
            <div key={key} className="bg-panel px-3 py-2.5">
              <dt className="text-xs text-fg-3">{humanize(key)}</dt>
              <dd className="tabular mt-0.5 text-lg font-semibold text-fg">{formatNumber(value)}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-xs text-fg-3">Counts cover what your role may view. {s.demo_notice}</p>
      </Card>
    </div>
  )
}

/* ------------------------------------------------------------------ Audit */

function AuditTab() {
  const [params, setUrl] = useUrlState()
  const [text, setText] = useState(params.get('q') ?? '')
  const q = useDebounced(text.trim(), 300)
  useEffect(() => {
    if ((params.get('q') ?? '') !== q) setUrl({ q, page: null })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])
  const filters = {
    action: params.get('action') ?? '',
    actor_id: params.get('actor') ?? '',
    outcome: params.get('outcome') ?? '',
    q: params.get('q') ?? '',
    date_from: params.get('from') ?? '',
    date_to: params.get('to') ?? '',
  }
  const page = Math.max(1, Number(params.get('page') ?? '1') || 1)
  const users = useQuery({ queryKey: ['admin-users'], queryFn: () => api.get<AdminUserList>('/api/admin/users'), staleTime: 60_000 })
  const audit = useQuery({
    queryKey: ['audit', filters, page],
    queryFn: () => api.get<AuditList>('/api/admin/audit', { ...filters, page, limit: 50 }),
    placeholderData: keepPreviousData,
  })
  const [detail, setDetail] = useState<AuditEntry | null>(null)

  const columns: Column<AuditEntry>[] = [
    { key: 'at', header: 'When', cell: (e) => <span className="tabular whitespace-nowrap text-fg-2">{formatDateTime(e.at)}</span> },
    {
      key: 'actor',
      header: 'Who',
      cell: (e) => (
        <div className="min-w-[120px]">
          <p className="text-fg">{e.actor_name}</p>
          <p className="text-xs text-fg-3">
            {humanize(e.actor_role)} · {e.via === 'session' ? 'web app' : e.via === 'token' ? 'API token' : e.via}
          </p>
        </div>
      ),
    },
    { key: 'action', header: 'Action', cell: (e) => <code className="whitespace-nowrap rounded bg-raised px-1.5 py-0.5 font-mono text-xs text-fg-2">{e.action}</code> },
    {
      key: 'target',
      header: 'Target',
      hideOnMobile: true,
      cell: (e) => (
        <div className="max-w-[260px]">
          <p className="truncate text-fg-2">{typeof e.detail.title === 'string' ? e.detail.title : typeof e.detail.question === 'string' ? e.detail.question : e.target_id || 'None'}</p>
          <p className="truncate text-xs text-fg-3">{[humanize(e.target_type), e.target_id].filter(Boolean).join(' · ')}</p>
        </div>
      ),
    },
    { key: 'outcome', header: 'Outcome', cell: (e) => <Badge tone={e.outcome === 'ok' ? 'ok' : e.outcome === 'denied' ? 'danger' : 'warn'}>{humanize(e.outcome)}</Badge> },
    {
      key: 'detail',
      header: '',
      cell: (e) => (
        <div className="flex justify-end">
          <Button size="sm" variant="ghost" onClick={() => setDetail(e)} aria-label={`Details of entry ${e.id}`}>
            Details
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div>
      <p className="mb-3 max-w-3xl text-[13px] leading-relaxed text-fg-3">
        Append-only log of questions, document views and downloads, uploads, deletions, access changes, sign-ins and API calls. Denied attempts and privileged administrator reads are recorded too.
      </p>
      <div className="mb-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-[minmax(200px,1.4fr)_repeat(3,minmax(0,1fr))_auto_auto_auto]">
        <div className="relative sm:col-span-2 lg:col-span-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Search the audit log" placeholder="Search target or detail" className="pl-9" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Select aria-label="Action" value={filters.action} onChange={(e) => setUrl({ action: e.target.value, page: null })}>
          <option value="">All actions</option>
          {audit.data?.actions.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </Select>
        <Select aria-label="Person" value={filters.actor_id} onChange={(e) => setUrl({ actor: e.target.value, page: null })}>
          <option value="">Everyone</option>
          {users.data?.items.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </Select>
        <Select aria-label="Outcome" value={filters.outcome} onChange={(e) => setUrl({ outcome: e.target.value, page: null })}>
          <option value="">All outcomes</option>
          <option value="ok">Ok</option>
          <option value="denied">Denied</option>
          <option value="error">Error</option>
        </Select>
        <Input type="date" aria-label="From date" value={filters.date_from} onChange={(e) => setUrl({ from: e.target.value, page: null })} className="[color-scheme:dark]" />
        <Input type="date" aria-label="To date" value={filters.date_to} onChange={(e) => setUrl({ to: e.target.value, page: null })} className="[color-scheme:dark]" />
        <a href={withQuery('/api/admin/audit/export', filters)} download className={buttonClass('secondary', 'md')} data-testid="audit-export">
          <Download className="h-4 w-4" aria-hidden />
          Export CSV
        </a>
      </div>

      {audit.isPending && <LoadingRows rows={10} />}
      {audit.isError && <ErrorState error={audit.error} onRetry={() => void audit.refetch()} />}
      {audit.data && (
        <>
          <p className="tabular mb-2 text-[13px] text-fg-3" role="status" data-testid="audit-total">
            {formatNumber(audit.data.total)} {audit.data.total === 1 ? 'entry' : 'entries'}
          </p>
          <DataTable columns={columns} rows={audit.data.items} rowKey={(e) => e.id} caption="Audit log" dense empty="No audit entries match these filters." />
          {audit.data.total > audit.data.page_size && <Pagination page={audit.data.page} pageSize={audit.data.page_size} total={audit.data.total} onPage={(p) => setUrl({ page: String(p) }, { replace: false })} />}
        </>
      )}

      {detail && (
        <Dialog
          title={detail.action}
          description={`${detail.actor_name} (${humanize(detail.actor_role)}), ${formatDateTime(detail.at)}`}
          onClose={() => setDetail(null)}
          footer={
            <Button variant="ghost" onClick={() => setDetail(null)}>
              Close
            </Button>
          }
        >
          <MetaList
            items={[
              { label: 'Outcome', value: humanize(detail.outcome) },
              { label: 'Through', value: detail.via === 'session' ? 'Web app session' : detail.via === 'token' ? 'API token' : humanize(detail.via) },
              { label: 'Target', value: [humanize(detail.target_type), detail.target_id].filter(Boolean).join(' · ') || 'None' },
            ]}
          />
          <h3 className="mb-1.5 mt-4 text-[13px] font-semibold text-fg">Recorded detail</h3>
          <pre className="max-h-[320px] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-sunken p-3 font-mono text-xs leading-relaxed text-fg-2">{JSON.stringify(detail.detail, null, 2)}</pre>
        </Dialog>
      )}
    </div>
  )
}

/* ------------------------------------------------------------ Maintenance */

function MaintenanceTab() {
  const queryClient = useQueryClient()
  const toast = useToast()
  const { me } = useSession()
  const [confirm, setConfirm] = useState<'reset' | 'reindex' | null>(null)
  const [reindexed, setReindexed] = useState<ReindexResult | null>(null)
  const reindex = useMutation({
    mutationFn: () => api.post<ReindexResult>('/api/admin/reindex'),
    onSuccess: (result) => {
      setConfirm(null)
      setReindexed(result)
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
      void queryClient.invalidateQueries({ queryKey: ['system-status'] })
    },
    onError: (e) => toast.error('Could not start the re-index', errorMessage(e)),
  })
  const reset = useMutation({
    mutationFn: () => api.post<ResetResult>('/api/admin/reset-demo'),
    onSuccess: (result) => {
      setConfirm(null)
      void queryClient.invalidateQueries()
      toast.ok('Demo data rebuilt', result.message)
    },
    onError: (e) => toast.error('Could not reset the demo', errorMessage(e)),
  })

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card as="section" className="flex flex-col p-4 sm:p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-fg">
          <RefreshCw className="h-4 w-4 text-violet" aria-hidden />
          Re-index all documents
        </h2>
        <p className="mt-2 flex-1 text-[13px] leading-relaxed text-fg-3">
          Runs chunking, embedding (when enabled), indexing and the graph update again for every document, without re-reading the files. Use it after changing the retrieval engine.
        </p>
        {reindexed && (
          <p className="mt-3 rounded-lg border border-ok/40 bg-ok/10 px-3 py-2 text-[13px] text-fg" role="status" data-testid="reindex-result">
            {reindexed.message}
          </p>
        )}
        <div className="mt-4">
          <Button icon={<RefreshCw className="h-4 w-4" />} onClick={() => setConfirm('reindex')}>
            Re-index everything
          </Button>
        </div>
      </Card>

      <Card as="section" className="flex flex-col border-danger/30 p-4 sm:p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-fg">
          <RotateCcw className="h-4 w-4 text-danger" aria-hidden />
          Reset the demo data
        </h2>
        <p className="mt-2 flex-1 text-[13px] leading-relaxed text-fg-3">
          {me.company.is_demo
            ? `Deletes everything in ${me.company.name}, including uploads, memories, corrections and simulated data, and rebuilds the fictional demo company from scratch. Other companies are not touched.`
            : 'Rebuilds the fictional demo company. Switch to the demo company to see the effect.'}
        </p>
        <div className="mt-4">
          <Button variant="danger" icon={<RotateCcw className="h-4 w-4" />} onClick={() => setConfirm('reset')}>
            Reset demo data
          </Button>
        </div>
      </Card>

      {confirm === 'reindex' && (
        <ConfirmDialog
          title="Re-index every document?"
          body="Every document goes through the pipeline again from the chunking stage. Search keeps working while this runs."
          confirmLabel="Re-index everything"
          busy={reindex.isPending}
          onConfirm={() => reindex.mutate()}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm === 'reset' && (
        <ConfirmDialog
          title="Reset the demo data?"
          body="All uploads, memories, corrections, conversations and simulated data of the demo company are deleted and the seeded company is rebuilt. This cannot be undone."
          confirmLabel="Reset demo data"
          danger
          busy={reset.isPending}
          onConfirm={() => reset.mutate()}
          onClose={() => setConfirm(null)}
        />
      )}
    </div>
  )
}

/* ------------------------------------------------------------------- Page */

const TABS: { value: Tab; label: string }[] = [
  { value: 'users', label: 'Users and roles' },
  { value: 'access', label: 'Access' },
  { value: 'tokens', label: 'API tokens' },
  { value: 'model', label: 'AI model' },
  { value: 'engine', label: 'Engine status' },
  { value: 'audit', label: 'Audit log' },
  { value: 'maintenance', label: 'Maintenance' },
]

export function AdminPage() {
  useDocumentTitle('Administration')
  const { me } = useSession()
  const [params, setUrl] = useUrlState()
  const raw = params.get('tab') as Tab | null
  const tab: Tab = raw && TABS.some((t) => t.value === raw) ? raw : 'users'

  if (!me.permissions.is_admin) {
    return (
      <Page>
        <PageHeader title="Administration" description="Users, access, API tokens, the AI model, the audit log and maintenance." />
        <div className="mb-6 flex items-start gap-3 rounded-xl border border-line-strong bg-panel p-4" role="note" data-testid="admin-only">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-raised text-fg-3">
            <Lock className="h-4 w-4" aria-hidden />
          </span>
          <div>
            <p className="text-sm font-medium text-fg">Administration is for administrators</p>
            <p className="mt-1 text-[13px] leading-relaxed text-fg-3">
              You are signed in as {me.user.name} ({me.user.role_label}). Managing users, access, tokens, the model and the audit log needs the Administrator role. The engine status below is visible to everyone.
            </p>
          </div>
        </div>
        <EngineStatus />
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader title="Administration" description="Users and roles, access rules, API tokens, the AI model, the retrieval engine, the audit log and maintenance." />
      <Tabs label="Administration sections" items={TABS} value={tab} onChange={(next) => setUrl({ tab: next === 'users' ? null : next, q: null, action: null, actor: null, outcome: null, from: null, to: null, page: null }, { replace: false })} className="mb-5" />
      {tab === 'users' && <UsersTab />}
      {tab === 'access' && <AccessTab />}
      {tab === 'tokens' && <TokensTab />}
      {tab === 'model' && <ModelTab />}
      {tab === 'engine' && <EngineStatus />}
      {tab === 'audit' && <AuditTab />}
      {tab === 'maintenance' && <MaintenanceTab />}
    </Page>
  )
}
