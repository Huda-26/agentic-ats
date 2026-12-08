'use client'

import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import { getRetentionReportApi, listAuditApi, runRetentionPurgeApi, verifyAuditApi } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { CheckCircle2, Clock, ShieldAlert, ShieldCheck } from 'lucide-react'

export default function AuditPage() {
  const [filter, setFilter] = useState('')
  const { data: entries, isLoading } = useQuery({ queryKey: ['audit'], queryFn: () => listAuditApi(200) })
  const { data: retention } = useQuery({ queryKey: ['retention-report'], queryFn: () => getRetentionReportApi() })
  const verifyMut = useMutation({ mutationFn: verifyAuditApi })
  const dryRunMut = useMutation({ mutationFn: () => runRetentionPurgeApi(true) })

  const filtered = (entries || []).filter((e) => {
    if (!filter.trim()) return true
    const q = filter.toLowerCase()
    return (
      e.actor.toLowerCase().includes(q) ||
      e.action.toLowerCase().includes(q) ||
      e.resource_id.toLowerCase().includes(q) ||
      (e.reason || '').toLowerCase().includes(q)
    )
  })

  return (
    <AppShell>
      <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 mb-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2 font-heading">
            <ShieldCheck className="w-4 h-4 text-indigo-600" /> Append-Only Hash-Chained Audit Log
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Cryptographic SHA-256 chain linking actor, action, state diff, model IDs, and prior entry hash.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5 w-full sm:w-auto">
          <input
            type="text"
            placeholder="Filter actor, action, resource..."
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-3 py-1.5 text-xs w-full sm:w-60 outline-none focus:border-indigo-500"
          />
          <Button
            size="sm"
            onClick={() => verifyMut.mutate()}
            disabled={verifyMut.isPending}
            className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs"
          >
            {verifyMut.isPending ? 'Verifying...' : 'Verify Hash Chain'}
          </Button>
        </div>
      </div>

      {verifyMut.data && (
        <div
          role="status"
          className={`mb-5 rounded-xl border p-4 text-xs flex items-center gap-2.5 ${
            verifyMut.data.valid
              ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-300'
              : 'bg-rose-50 dark:bg-rose-950/40 border-rose-200 dark:border-rose-800 text-rose-800 dark:text-rose-300'
          }`}
        >
          {verifyMut.data.valid ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <ShieldAlert className="w-4 h-4 shrink-0" />}
          {verifyMut.data.valid ? (
            <span>
              <strong>Hash chain valid</strong> across <span className="font-mono">{verifyMut.data.checked_entries}</span> audit entries. Head hash:{' '}
              <code className="font-mono">{verifyMut.data.head_hash}</code>
            </span>
          ) : (
            <span>
              <strong>Tampering detected!</strong> Broken at seq #{verifyMut.data.broken_at_seq} ({verifyMut.data.reason})
            </span>
          )}
        </div>
      )}

      {retention && (
        <div className="mb-5 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2.5">
            <Clock className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0" />
            <div>
              <div className="font-semibold text-slate-900 dark:text-white">
                Data Retention Policy ({retention.policy_retention_days} days SLA)
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                Total resumes: <strong className="font-mono">{retention.total_resumes}</strong> · Eligible for purge:{' '}
                <strong className="font-mono">{retention.expired_eligible_count}</strong> · Protected hired records:{' '}
                <strong className="font-mono">{retention.protected_hired_count}</strong>
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => dryRunMut.mutate()}
              disabled={dryRunMut.isPending}
              className="text-xs"
            >
              {dryRunMut.isPending ? 'Checking...' : 'Run Retention Dry-Run'}
            </Button>
            {dryRunMut.data && (
              <span className="font-mono text-[11px] text-emerald-700 dark:text-emerald-400">
                Dry-run OK ({dryRunMut.data.report.expired_eligible_count} eligible)
              </span>
            )}
          </div>
        </div>
      )}

      {isLoading ? (
        <div className="h-72 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 animate-pulse" />
      ) : (
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-50 dark:bg-slate-900/70 border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <tr>
                  <th className="py-2.5 px-3">Seq</th>
                  <th className="py-2.5 px-3">Actor (Role)</th>
                  <th className="py-2.5 px-3">Action</th>
                  <th className="py-2.5 px-3">Resource</th>
                  <th className="py-2.5 px-3">Reason</th>
                  <th className="py-2.5 px-3">Entry Hash (SHA-256)</th>
                  <th className="py-2.5 px-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {filtered.map((e) => (
                  <tr key={e.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/30">
                    <td className="py-2.5 px-3 font-mono text-slate-400">#{e.seq}</td>
                    <td className="py-2.5 px-3 font-semibold text-slate-800 dark:text-slate-100">
                      {e.actor} <span className="font-mono text-[10px] font-normal text-slate-400">({e.actor_role})</span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="px-2 py-0.5 rounded-md bg-indigo-50 dark:bg-indigo-950/60 font-mono text-[11px] font-medium text-indigo-700 dark:text-indigo-300">
                        {e.action}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-600 dark:text-slate-300">
                      {e.resource_type}:{e.resource_id}
                    </td>
                    <td className="py-2.5 px-3 text-slate-600 dark:text-slate-300 max-w-xs truncate">{e.reason || '—'}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{e.entry_hash.slice(0, 16)}…</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                      {new Date(e.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </AppShell>
  )
}
