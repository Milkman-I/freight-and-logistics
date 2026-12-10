# 02 — KYC, KYB & Compliance Lifecycle

> Covers onboarding flows, Individual KYC, Business KYB, Sumsub sharing, hosted submissions, channel endorsements, and Requests for Information (RFIs / EDDs). All routes require `Due-Account-Id`.

---

## 1. Compliance Lifecycle & Statuses

Accounts progress through compliance states tracked via `kyc.status_changed` webhooks:
- `pending` — Submission created or awaiting user/platform input.
- `manual_review` — Under compliance review.
- `resubmission_required` — User must fix/resubmit specific fields or documents.
- `approved` — Account verified; eligible for enabled channels.
- `rejected` — Verification failed.

---

## 2. Standard KYC / KYB Endpoints

| Action | Method & Path | Purpose |
| --- | --- | --- |
| Initiate standard KYC/KYB | `POST /v1/kyc` | Starts verification for the account |
| Get KYC/KYB link & status | `GET /v1/kyc` | Retrieves current status and hosted link |
| Create access session | `POST /v1/kyc/session` | Returns Sumsub SDK access token & link *(in sandbox, returns Due stub link only)* |
| Update KYC profile | `POST /v1/kyc/update-profile` | Updates applicant profile data |
| Share Sumsub KYC/KYB | `POST /v1/kyc/sharing/sumsub` | Imports verified individual or business applicant from your Sumsub account |

---

## 3. Granular Submission Flow (`/v1/kyc/submissions`)

Use these endpoints when building custom UI or handling Business KYB, Endorsements, EDDs, and RFIs:

| Action | Method & Path |
| --- | --- |
| List open submissions | `GET /v1/kyc/submissions` |
| Get submission by ID | `GET /v1/kyc/submissions/{submissionId}` |
| Get submission by session token | `GET /v1/kyc/submissions/sessions/{sessionToken}` |
| Create KYC session for submission | `POST /v1/kyc/sessions` |
| Provide applicant information | `POST /v1/kyc/submissions/{submissionId}/info` |
| Request document upload token | `POST /v1/kyc/submissions/{submissionId}/documents` |
| Upload verification document | `POST /v1/kyc/submissions/documents/{token}` |
| Add questionnaire answers | `POST /v1/kyc/submissions/{submissionId}/questionnaires` |
| Add child applicant (beneficiaries/UBOs) | `POST /v1/kyc/submissions/{submissionId}/applicants` |
| Set beneficiary relations | `POST /v1/kyc/submissions/{submissionId}/relations` |
| List submission beneficiaries | `GET /v1/kyc/submissions/{submissionId}/beneficiaries` |
| Accept submission agreement | `POST /v1/kyc/submissions/{submissionId}/agreements` |
| Complete / submit for review | `POST /v1/kyc/submissions/{submissionId}/complete` |

> **Hosted Submission Fallback:** You can generate a Due-hosted submission link for any endorsement, EDD, or RFI submission instead of building custom forms.

---

## 4. Channel Endorsements (`/v1/kyc/endorsements`)

Certain virtual account channels and rails are gated behind **endorsements**. Requesting an endorsement creates a compliance submission if additional data/documents are needed.

| Action | Method & Path |
| --- | --- |
| Create / request endorsement | `POST /v1/kyc/endorsements/{code}` |
| Get endorsement status | `GET /v1/kyc/endorsements/{code}` |
| List all endorsements | `GET /v1/kyc/endorsements` |

### Known Endorsement Codes
| Code | Unlocks | Notes |
| --- | --- | --- |
| `usd_pr_bank_v1` | USD Virtual Accounts (ACH/Wire/SWIFT) & payouts | Named USD accounts (Zenus) |
| `eur_va_named_v1` | EUR Named Virtual Accounts (SEPA/SEPA Instant) | Switches new EUR VAs to named receiving details |
| `gbp_bank_v1` | GBP Bank Virtual Accounts (Faster Payments) | Named VA / Due-named payout |
| `aud_bank_v1` | AUD Bank Virtual Accounts (NPP Local Wire) | Due-named |
| `brl_bank_v1` | BRL PIX pay-ins, VAs, and payouts | Residency-specific 1st/3rd party rules |
| `aed_bank_v1` | AED Local Transfer VAs (`mena_local`) | Named |
| `chf_bank_v1` | CHF SIC ACH / RTGS | Due-named, 1st-party only |

---

## 5. Requests for Information (RFIs) & Video-ID EDD

Compliance may raise RFIs against an applicant, counterparty, or specific transfer.
- `GET /v1/information_requests` — List outstanding RFIs (`Due-Account-Id` optional for platform-wide list).
- `GET /v1/information_requests/{id}` — Get RFI details and linked `submissionId`.
- `GET /v1/transfers/{id}/information_requests` — List RFIs raised against a specific transfer.
- **Resolution:** Fulfill the linked `submissionId` via `/v1/kyc/submissions/{submissionId}/*` or a hosted submission link.
- **Video-identification EDD:** Eligible EEA-resident applicants may receive a video-ID EDD request handled via Sumsub and linked KYC submissions.

---

## 6. Common KYC / Compliance Error Codes
- `400 err_kyc_not_passed` — Account must pass KYC before performing action.
- `400 err_kyc_already_passed` — Account is already verified.
- `400 err_endorsement_required` — Channel requires a specific endorsement first.
- `409 err_endorsement_already_exists` — Endorsement already requested/active.
- `422 err_endorsement_not_available` — Account not eligible for this endorsement.
- `422 err_kyc_submission_finalized` — Submission already completed.
- `422 err_kyc_has_open_submissions` — Finish or resolve existing open submission first.
