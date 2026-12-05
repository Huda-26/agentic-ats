'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { useAuthStore } from '@/lib/authStore'
import { Button } from '@/components/ui/button'
import { ShieldCheck, Sparkles } from 'lucide-react'

const DEMO_ACCOUNTS = [
  { label: 'Recruiter', username: 'recruiter', pass: 'Recruiter@123', desc: 'Upload, rank, propose rejections' },
  { label: 'Approver', username: 'approver', pass: 'Approver@123', desc: 'Sign off / override adverse calls' },
  { label: 'Admin', username: 'admin', pass: 'Admin@123', desc: 'Full workspace + GDPR erasure' },
  { label: 'Auditor', username: 'auditor', pass: 'Auditor@123', desc: 'Read-only audit & chain verify' },
]

export default function LoginPage() {
  const router = useRouter()
  const { login, loading } = useAuthStore()
  const [username, setUsername] = useState('recruiter')
  const [password, setPassword] = useState('Recruiter@123')
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await login(username, password)
      router.push('/dashboard')
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Login failed. Check credentials and backend server.')
    }
  }

  return (
    <div className="min-h-screen bg-[#F8FAFC] dark:bg-[#0B0F17] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm p-5 sm:p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-600 to-emerald-500 flex items-center justify-center text-white shadow-sm">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white font-heading">TalentOS Agentic ATS</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">Evidence-backed hiring &amp; human approval console</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="username" className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Username
            </label>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-indigo-500 outline-none"
              required
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Password
            </label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-indigo-500 outline-none"
              required
            />
          </div>

          {error && (
            <div role="alert" className="rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-xs p-3">
              {error}
            </div>
          )}

          <Button type="submit" disabled={loading} className="w-full bg-indigo-600 hover:bg-indigo-700 text-white">
            {loading ? 'Signing in...' : 'Sign in'}
          </Button>
        </form>

        <div className="mt-6 pt-5 border-t border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 dark:text-slate-400 mb-2.5">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            Seeded Role Personas (click to autofill)
          </div>
          <div className="grid grid-cols-2 gap-2">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.username}
                type="button"
                onClick={() => {
                  setUsername(acc.username)
                  setPassword(acc.pass)
                }}
                className={`text-left rounded-xl border p-2.5 transition-colors ${
                  username === acc.username
                    ? 'border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/40'
                    : 'border-slate-200 dark:border-slate-800 hover:border-indigo-300 dark:hover:border-indigo-700'
                }`}
              >
                <div className="text-xs font-semibold text-slate-900 dark:text-slate-100">{acc.label}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 leading-tight mt-0.5">{acc.desc}</div>
              </button>
            ))}
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 text-center">
            <Link
              href="/candidate-portal"
              className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
            >
              Job Seeker? Try the Public Resume Readability &amp; Jobs Portal &rarr;
            </Link>
          </div>
        </div>
      </div>
    </div>
  )
}
