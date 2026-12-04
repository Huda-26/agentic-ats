'use client'

import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import { decideApprovalApi, dispatchOutboxApi, listApprovalsApi, listOutboxApi } from '@/lib/api'
import { useAuthStore } from '@/lib/authStore'
import { Button } from '@/components/ui/button'
import { CheckCircle2, Clock, Mail, RotateCcw, Send, ShieldAlert } from 'lucide-react'

export default function ApprovalsPage() {
  const qc = useQueryClient()
  const { user } = useAuthStore()
  const [tab, setTab] = useState<'approvals' | 'outbox'>('approvals')
  const [reasons, setReasons] = useState<Record<string, string>>({})
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<'all' | 'pending_approval' | 'approved' | 'overridden'>('all')

  const { data: approvals, isLoading } = useQuery({
    queryKey: ['approvals'],
    queryFn: () => listApprovalsApi(),
  })

  const { data: outbox, isLoading: outboxLoading } = useQuery({
    queryKey: ['outbox'],
    queryFn: listOutboxApi,
  })

  const decideMut = useMutation({
    mutationFn: ({ id, decision, reason }: { id: string; decision: 'approved' | 'overridden'; reason: string }) =>
      decideApprovalApi(id, decision, reason),
    onSuccess: () => {
      setErrorMsg(null)
      qc.invalidateQueries({ queryKey: ['approvals'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      qc.invalidateQueries({ queryKey: ['audit'] })
    },
    onError: (err: any) => {
      setErrorMsg(err?.response?.data?.detail || 'Failed to record approval decision')
    },
  })

  const dispatchMut = useMutation({
    mutationFn: (msgId: string) => dispatchOutboxApi(msgId),
    onSuccess: () => {
      setErrorMsg(null)
      qc.invalidateQueries({ queryKey: ['outbox'] })
      qc.invalidateQueries({ queryKey: ['audit'] })
    },
    onError: (err: any) => {
      setErrorMsg(err?.response?.data?.detail || 'Failed to dispatch message')
    },
  })

  const canApprove = user?.role === 'approver' || user?.role === 'admin'
  const filtered = (approvals || []).filter((a) => (statusFilter === 'all' ? true : a.status === statusFilter))

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div>
          <h1 className="text-lg font-bold text-slate-900 dark:text-white font-heading">
            Human Approvals &amp; Comms Outbox
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Structural HITL gate for adverse actions plus human-approved dispatch of candidate outreach and coaching feedback.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827] p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setTab('approvals')}
              className={`px-3 py-1 rounded-md font-semibold transition-colors ${
                tab === 'approvals' ? 'bg-indigo-600 text-white' : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              Approvals Queue ({approvals?.length ?? 0})
            </button>
            <button
              type="button"
              onClick={() => setTab('outbox')}
              className={`inline-flex items-center gap-1 px-3 py-1 rounded-md font-semibold transition-colors ${
                tab === 'outbox' ? 'bg-indigo-600 text-white' : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              <Mail className="w-3.5 h-3.5" /> Comms Outbox ({outbox?.length ?? 0})
            </button>
          </div>

          {tab === 'approvals' && (
            <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827] p-0.5 text-xs">
              {(['all', 'pending_approval', 'approved', 'overridden'] as const).map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`px-2.5 py-1 rounded-md font-medium capitalize transition-colors ${
                    statusFilter === st ? 'bg-slate-900 dark:bg-slate-700 text-white' : 'text-slate-600 dark:text-slate-400'
                  }`}
                >
                  {st.replace('_', ' ')}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="mb-4 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 p-3 text-xs text-rose-700 dark:text-rose-300">
          {errorMsg}
        </div>
      )}

      {tab === 'approvals' ? (
        <>
          {!canApprove && (
            <div className="mb-4 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 p-3.5 text-xs text-amber-800 dark:text-amber-300 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              Signed in as <strong className="uppercase">{user?.role}</strong>. Sign in as <strong>approver</strong> or <strong>admin</strong> to approve or override consequential actions.
            </div>
          )}

          {isLoading ? (
            <div className="space-y-3 animate-pulse">
              {[...Array(3)].map((_, i) => (
                <div key={i} className="h-24 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-10 text-center text-sm text-slate-500">
              No approval requests match this filter. Open Shortlist and click &ldquo;Propose Reject&rdquo; on a candidate to queue one.
            </div>
          ) : (
            <div className="space-y-3">
              {filtered.map((a) => (
                <div key={a.id} className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 flex flex-col xl:flex-row xl:items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[11px] font-bold uppercase px-2 py-0.5 rounded bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300">
                        Proposed {a.proposed_action}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                          a.status === 'pending_approval'
                            ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                            : a.status === 'approved'
                            ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                            : 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300'
                        }`}
                      >
                        {a.status === 'pending_approval' ? <Clock className="w-3 h-3" /> : <CheckCircle2 className="w-3 h-3" />}
                        {a.status}
                      </span>
                      <span className="font-mono text-[11px] text-slate-400">{a.id} · {a.job_id}</span>
                    </div>
                    <div className="text-sm font-bold text-slate-900 dark:text-white">
                      {a.candidate_name} <span className="font-mono font-normal text-xs text-slate-400">({a.resume_id})</span>
                    </div>
                    <div className="text-xs text-slate-600 dark:text-slate-300">{a.reason}</div>
                    <div className="text-[11px] text-slate-400">
                      Proposed by <strong className="text-slate-600 dark:text-slate-300">{a.proposed_by}</strong>
                      {a.decided_by && <> · Decided by <strong className="text-slate-600 dark:text-slate-300">{a.decided_by}</strong></>}
                    </div>
                  </div>

                  {a.status === 'pending_approval' && (
                    <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 xl:min-w-[460px]">
                      <input
                        type="text"
                        placeholder="Mandatory sign-off reason..."
                        value={reasons[a.id] ?? 'Verified missing must-haves against resume spans'}
                        onChange={(e) => setReasons({ ...reasons, [a.id]: e.target.value })}
                        className="flex-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-3 py-2 text-xs text-slate-800 dark:text-slate-100 outline-none focus:border-indigo-500"
                      />
                      <Button
                        size="sm"
                        disabled={!canApprove || decideMut.isPending}
                        onClick={() =>
                          decideMut.mutate({
                            id: a.id,
                            decision: 'approved',
                            reason: reasons[a.id] ?? 'Verified missing must-haves against resume spans',
                          })
                        }
                        className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs shrink-0"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={!canApprove || decideMut.isPending}
                        onClick={() =>
                          decideMut.mutate({
                            id: a.id,
                            decision: 'overridden',
                            reason: reasons[a.id] ?? 'Overridden by human reviewer',
                          })
                        }
                        className="text-xs shrink-0"
                      >
                        <RotateCcw className="w-3.5 h-3.5 mr-1" /> Override
                      </Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </>
      ) : outboxLoading ? (
        <div className="h-40 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 animate-pulse" />
      ) : !outbox?.length ? (
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-10 text-center text-sm text-slate-500">
          No candidate communications queued yet. Generate a Brief or Feedback Email in Shortlist &rarr; Explain and click &ldquo;Queue in Comms Outbox&rdquo;.
        </div>
      ) : (
        <div className="space-y-3">
          {outbox.map((m) => (
            <div key={m.id} className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 uppercase">
                    {m.category}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                      m.status === 'dispatched'
                        ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                        : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                    }`}
                  >
                    {m.status}
                  </span>
                  <span className="font-mono text-[11px] text-slate-400">
                    To: {m.recipient_name} ({m.recipient_email})
                  </span>
                </div>
                {m.status !== 'dispatched' ? (
                  <Button
                    size="sm"
                    onClick={() => dispatchMut.mutate(m.id)}
                    disabled={dispatchMut.isPending}
                    className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs"
                  >
                    <Send className="w-3.5 h-3.5 mr-1.5" /> Approve &amp; Dispatch
                  </Button>
                ) : (
                  <span className="font-mono text-[11px] text-emerald-600 dark:text-emerald-400">
                    Sent via {m.delivery_channel} · by {m.approved_by}
                  </span>
                )}
              </div>
              <div className="text-xs font-bold text-slate-900 dark:text-white">{m.subject}</div>
              <pre className="whitespace-pre-wrap text-[11px] text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-slate-900/60 rounded-lg p-3 border border-slate-200 dark:border-slate-800 font-sans">
                {m.body}
              </pre>
            </div>
          ))}
        </div>
      )}
    </AppShell>
  )
}
