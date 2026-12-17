/* ============================================================
   F&L services — compliance & endorsements endpoints (src/services/api/compliance.ts)
   ============================================================ */

import type {
  ComplianceTasksResponse,
  EndorsementRequestResponse,
  HostedLinkResponse,
} from '../../types/money'
import { apiRequest } from './client'

export async function getComplianceTasks(sync = false): Promise<ComplianceTasksResponse> {
  return apiRequest<ComplianceTasksResponse>(`/api/compliance/tasks?sync=${sync}`)
}

export async function requestEndorsement(code: string): Promise<EndorsementRequestResponse> {
  return apiRequest<EndorsementRequestResponse>(
    `/api/compliance/endorsements/${encodeURIComponent(code)}`,
    { method: 'POST', body: {} },
  )
}

export async function getSubmissionLink(submissionId: string): Promise<HostedLinkResponse> {
  return apiRequest<HostedLinkResponse>(
    `/api/compliance/submissions/${encodeURIComponent(submissionId)}/link`,
    { method: 'POST', body: {} },
  )
}

export async function getRfiLink(rfiId: string): Promise<HostedLinkResponse> {
  return apiRequest<HostedLinkResponse>(`/api/compliance/rfi/${encodeURIComponent(rfiId)}/link`, {
    method: 'POST',
    body: {},
  })
}
