import axios from 'axios'

export const api = axios.create({
  baseURL: '/api/v1',
})

api.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('ats_token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
  }
  return config
})

export interface AuthUser {
  id: string
  username: string
  email: string
  full_name: string
  role: 'admin' | 'recruiter' | 'approver' | 'auditor'
  org_id: string
}

export async function loginApi(username: string, password: string) {
  const { data } = await api.post('/auth/login', { username, password })
  return data as { access_token: string; refresh_token: string; user: AuthUser }
}

export async function getMeApi() {
  const { data } = await api.get('/auth/me')
  return data as AuthUser
}

export async function getHealthApi() {
  const { data } = await api.get('/health')
  return data
}

export async function getDashboardSummary() {
  const { data } = await api.get('/dashboard/summary')
  return data
}

export async function listJobsApi() {
  const { data } = await api.get('/jobs')
  return data.jobs as any[]
}

export async function getJobApi(jobId: string) {
  const { data } = await api.get(`/jobs/${jobId}`)
  return data
}

export async function createJobApi(payload: any) {
  const { data } = await api.post('/jobs', payload)
  return data
}

export async function updateJobApi(jobId: string, payload: any) {
  const { data } = await api.patch(`/jobs/${jobId}`, payload)
  return data
}

export async function listResumesApi(raw = false, limit = 200) {
  const { data } = await api.get(`/resumes?raw=${raw}&limit=${limit}`)
  return data as { total: number; resumes: any[] }
}

export async function getResumeDetailApi(resumeId: string, raw = false) {
  const { data } = await api.get(`/resumes/${resumeId}?raw=${raw}`)
  return data
}

export async function uploadResumesApi(files: File[]) {
  const form = new FormData()
  for (const f of files) {
    form.append('files', f)
  }
  const { data } = await api.post('/resumes/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function eraseResumeApi(resumeId: string, reason: string) {
  const { data } = await api.delete(`/resumes/${resumeId}?reason=${encodeURIComponent(reason)}`)
  return data
}

export async function startRankingApi(jobId: string, blindMode = false, sync = true) {
  const { data } = await api.post(`/rankings?sync=${sync}`, {
    job_id: jobId,
    blind_mode: blindMode,
  })
  return data as { run_id: string; job_id: string; status: string }
}

export async function listRankingsApi(jobId?: string) {
  const q = jobId ? `?job_id=${encodeURIComponent(jobId)}` : ''
  const { data } = await api.get(`/rankings${q}`)
  return data.runs as any[]
}

export async function getRankingDetailApi(runId: string) {
  const { data } = await api.get(`/rankings/${runId}`)
  return data
}

export async function getRunTraceApi(runId: string) {
  const { data } = await api.get(`/runs/${runId}/trace`)
  return data
}

export async function proposeApprovalApi(payload: {
  run_id: string
  job_id: string
  resume_id: string
  proposed_action: 'reject' | 'offer'
  reason: string
}) {
  const { data } = await api.post('/approvals', payload)
  return data
}

export async function listApprovalsApi(status?: string) {
  const q = status ? `?status=${encodeURIComponent(status)}` : ''
  const { data } = await api.get(`/approvals${q}`)
  return data.approvals as any[]
}

export async function decideApprovalApi(approvalId: string, decision: 'approved' | 'overridden', reason: string) {
  const { data } = await api.post(`/approvals/${approvalId}/decide`, { decision, reason })
  return data
}

export async function listModelsApi() {
  const { data } = await api.get('/models')
  return data.models as any[]
}

export async function getModelCardApi(modelId: string) {
  const { data } = await api.get(`/models/${encodeURIComponent(modelId)}/card`)
  return data
}

export async function getEvalResultsApi() {
  const { data } = await api.get('/eval/results')
  return data
}

export async function listAuditApi(limit = 100) {
  const { data } = await api.get(`/audit?limit=${limit}`)
  return data.entries as any[]
}

export async function verifyAuditApi() {
  const { data } = await api.get('/audit/verify')
  return data
}

// --- Expansion Modules APIs ---
export async function adviseJobApi(jobId: string) {
  const { data } = await api.post(`/jobs/${jobId}/advise`)
  return data
}

export async function generateInterviewKitApi(runId: string, resumeId: string) {
  const { data } = await api.post(`/rankings/${runId}/candidates/${resumeId}/interview-kit`)
  return data
}

export async function generateRecruiterBriefApi(runId: string, resumeId: string) {
  const { data } = await api.post(`/rankings/${runId}/candidates/${resumeId}/brief`)
  return data
}

export async function compareCandidatesApi(runId: string, resumeIds: string[]) {
  const { data } = await api.post(`/rankings/${runId}/compare`, { resume_ids: resumeIds })
  return data
}

export async function getResumeIntelligenceApi(resumeId: string) {
  const { data } = await api.get(`/resumes/${resumeId}/intelligence`)
  return data
}

export function getResumePageImageUrl(resumeId: string, page = 1) {
  const tok = typeof window !== 'undefined' ? localStorage.getItem('ats_token') || '' : ''
  return `/api/v1/resumes/${encodeURIComponent(resumeId)}/page/${page}?token=${encodeURIComponent(tok)}`
}

export function getRunEventsUrl(runId: string) {
  const tok = typeof window !== 'undefined' ? localStorage.getItem('ats_token') || '' : ''
  return `/api/v1/runs/${encodeURIComponent(runId)}/events?token=${encodeURIComponent(tok)}`
}

// --- Phase E4-E9 APIs (Public-Benefit Agents & Full Workflow Modules) ---
export async function searchResumesNlApi(query: string, limit = 25) {
  const { data } = await api.post('/resumes/search', { query, limit })
  return data
}

export async function simulateRankingApi(
  runId: string,
  payload: {
    weights_override?: Record<string, number>
    relaxed_must_have_groups?: string[][]
    additional_nice_to_have?: string[]
    min_years_override?: number
  }
) {
  const { data } = await api.post(`/rankings/${runId}/simulate`, payload)
  return data
}

export async function publicReadabilityCheckApi(file: File) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post('/candidate-portal/readability', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function listPublicJobsApi() {
  const { data } = await api.get('/candidate-portal/jobs')
  return data.jobs as any[]
}

export async function generateCandidateFeedbackApi(runId: string, resumeId: string) {
  const { data } = await api.post(`/rankings/${runId}/candidates/${resumeId}/feedback`)
  return data
}

export async function generateMobilityApi(runId: string, resumeId: string) {
  const { data } = await api.post(`/rankings/${runId}/candidates/${resumeId}/mobility`)
  return data
}

export async function generateTransparencyNoticeApi(runId: string, resumeId: string) {
  const { data } = await api.post(`/rankings/${runId}/candidates/${resumeId}/transparency-notice`)
  return data
}

export async function runFairnessAuditApi(jobId: string) {
  const { data } = await api.post(`/jobs/${jobId}/fairness-audit`)
  return data
}

export async function listFairnessAuditsApi(jobId: string) {
  const { data } = await api.get(`/jobs/${jobId}/fairness-audits`)
  return data.audits as any[]
}

export async function listPipelineApi(jobId?: string) {
  const q = jobId ? `?job_id=${encodeURIComponent(jobId)}` : ''
  const { data } = await api.get(`/pipeline${q}`)
  return data as { stages: string[]; items: any[] }
}

export async function movePipelineStageApi(payload: {
  job_id: string
  resume_id: string
  stage: string
  run_id?: string | null
  notes?: string
}) {
  const { data } = await api.post('/pipeline/move', payload)
  return data
}

export async function submitScorecardApi(
  runId: string,
  resumeId: string,
  payload: { overall_rating: number; recommendation: string; question_scores?: any[]; notes: string }
) {
  const { data } = await api.post(`/rankings/${runId}/candidates/${resumeId}/scorecard`, payload)
  return data
}

export async function listScorecardsApi(resumeId: string) {
  const { data } = await api.get(`/resumes/${resumeId}/scorecards`)
  return data.scorecards as any[]
}

export async function listOutboxApi() {
  const { data } = await api.get('/outbox')
  return data.messages as any[]
}

export async function queueOutboxApi(payload: {
  job_id?: string | null
  resume_id?: string | null
  run_id?: string | null
  recipient_email?: string
  recipient_name?: string
  subject: string
  body: string
  category: string
}) {
  const { data } = await api.post('/outbox/queue', payload)
  return data
}

export async function dispatchOutboxApi(msgId: string) {
  const { data } = await api.post(`/outbox/${msgId}/dispatch`)
  return data
}

export async function rateHumanQrelApi(payload: { job_id: string; resume_id: string; label: number; note?: string }) {
  const { data } = await api.post('/eval/qrels', payload)
  return data
}

export async function listHumanQrelsApi() {
  const { data } = await api.get('/eval/qrels')
  return data as { qrels: any[]; metrics: any }
}

export async function publicApplyJobApi(payload: { job_id: string; full_name: string; email: string; file: File }) {
  const form = new FormData()
  form.append('job_id', payload.job_id)
  form.append('full_name', payload.full_name)
  form.append('email', payload.email)
  form.append('file', payload.file)
  const { data } = await api.post('/candidate-portal/apply', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function publicApplicationStatusApi(resumeId: string) {
  const { data } = await api.get(`/candidate-portal/status/${encodeURIComponent(resumeId)}`)
  return data
}

export async function getRetentionReportApi(retentionDays?: number) {
  const q = retentionDays ? `?retention_days=${retentionDays}` : ''
  const { data } = await api.get(`/privacy/retention-report${q}`)
  return data
}

export async function runRetentionPurgeApi(dryRun = true, retentionDays?: number) {
  const q = retentionDays ? `&retention_days=${retentionDays}` : ''
  const { data } = await api.post(`/privacy/retention-purge?dry_run=${dryRun}${q}`)
  return data
}
