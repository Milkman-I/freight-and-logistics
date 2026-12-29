/*
  features/kyc — /kyc, guided setup workspace for Individual KYC / Business KYB,
  Terms of Service, Compliance Tasks/RFIs, Wallets, and Bank Accounts.
*/

import { useNavigate } from 'react-router-dom'
import { AppRail } from '../../components/layout/AppRail'
import { BlockedAccountCard, Kicker, StatusPill, useNoticeToast } from '../../components/ui'
import type { AuthSession } from '../../services/auth'
import type { UserProfile } from '../../types/user'
import { statusTone } from '../../utils/status'
import { FxQuotesSection } from '../transfers/components/FxQuotesSection'
import { BankAccountsSection } from './components/BankAccountsSection'
import { OnboardingForm } from './components/OnboardingForm'
import { ReadinessSidebar } from './components/ReadinessSidebar'
import { VerificationTasks } from './components/VerificationTasks'
import { WalletsSection } from './components/WalletsSection'
import { useKycWorkspace } from './useKycWorkspace'

const KYC_LABEL: Record<UserProfile['kyc_status'], string> = {
  not_started: 'Not started',
  incomplete: 'Incomplete — finish your details',
  under_review: 'KYC pending review',
  approved: 'Verified',
  rejected: 'Verification failed',
}

export function KycPage({ session }: { session: AuthSession }) {
  const navigate = useNavigate()
  const {
    profile,
    status,
    runtimeConfig,
    tasks,
    endorsements,
    wallets,
    accounts,
    availableRails,
    selectedWalletId,
    setSelectedWalletId,
    loading,
    loadFailed,
    busyAction,
    notice,
    setNotice,
    reload,
    isBlocked,
    kyc,
    tosAccepted,
    hasDueAccount,
    kycApproved,
    verified,
    stepperItems,
    checklist,
    handleStartOnboarding,
    handleOpenTos,
    handleOpenKyc,
    handleOpenTask,
    handleSandboxApprove,
    handleLinkExternal,
    handleRequestOptionalEndorsement,
    handleOpenBankAccount,
  } = useKycWorkspace(session.user.id)

  useNoticeToast(notice, () => setNotice(null))

  return (
    <main className="min-h-screen bg-paper pb-24 text-ink md:pb-16">
      <AppRail active="kyc" />

      <div className="mx-auto max-w-7xl px-5 pt-8 md:px-8">
        <div className="flex flex-col gap-6 border-b border-line pb-8 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-xl">
            <Kicker>Identity &amp; Account Setup</Kicker>
            <h1 className="mt-3 text-3xl font-black tracking-[-0.035em] text-ink sm:text-4xl">
              {verified ? 'Account verified & ready ✓' : 'Verify once, unlock global rails.'}
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              {verified
                ? accounts.length === 0
                  ? 'Link your external wallet, then open local or global receiving bank accounts.'
                  : 'All verification checks passed — manage your wallets and virtual bank accounts below.'
                : 'Complete your profile, accept Terms of Service, and verify your identity to unlock receiving bank accounts.'}
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <StatusPill tone={statusTone(kyc)}>{KYC_LABEL[kyc]}</StatusPill>
              {hasDueAccount && (
                <StatusPill tone={tosAccepted ? 'ok' : 'warn'}>
                  ToS: {tosAccepted ? 'Accepted' : 'Pending'}
                </StatusPill>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:flex sm:flex-wrap sm:items-center">
            {stepperItems.map((step, i) => (
              <div key={step.n} className="flex items-center gap-2">
                <div
                  className={`flex w-full items-center gap-2 rounded-full px-4 py-2 text-xs font-bold whitespace-nowrap sm:w-auto ${
                    step.done
                      ? 'bg-[#D6F5C0] text-[#2E5B12] dark:border dark:border-lime/30 dark:bg-lime/15 dark:text-lime'
                      : step.current
                        ? 'bg-[#163300] text-[#9FE870] dark:bg-lime dark:text-on-lime'
                        : 'border border-line bg-fog text-muted'
                  }`}
                >
                  <span className="font-mono">{step.done ? '✓' : step.n}</span>
                  <span>{step.label}</span>
                </div>
                {i < stepperItems.length - 1 && (
                  <span className="hidden h-px w-4 bg-line sm:inline-block" aria-hidden />
                )}
              </div>
            ))}
          </div>
        </div>

        {loadFailed && !profile && (
          <div className="mt-6 flex items-center gap-3 rounded-2xl border border-line bg-fog px-5 py-3.5 text-sm text-muted">
            Couldn&apos;t load your onboarding state.
            <button
              type="button"
              onClick={() => void reload()}
              className="font-bold text-moss underline underline-offset-2 dark:text-lime"
            >
              Retry
            </button>
          </div>
        )}

        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_360px]">
          <div className="min-w-0 space-y-6">
            {loading ? (
              <div className="rounded-2xl border border-line bg-paper p-6">
                <div className="h-5 w-48 animate-pulse rounded-full bg-fog" />
                <div className="mt-3 h-4 w-72 animate-pulse rounded-full bg-fog" />
                <div className="mt-6 h-11 w-full animate-pulse rounded-2xl bg-fog" />
                <div className="mt-4 grid grid-cols-2 gap-4">
                  <div className="h-11 animate-pulse rounded-2xl bg-fog" />
                  <div className="h-11 animate-pulse rounded-2xl bg-fog" />
                </div>
              </div>
            ) : isBlocked ? (
              <BlockedAccountCard />
            ) : (
              <>
                {!hasDueAccount && (
                  <OnboardingForm
                    initialLegalName={profile?.full_name ?? ''}
                    busy={busyAction !== null}
                    onSubmit={handleStartOnboarding}
                  />
                )}

                {hasDueAccount && (!verified || tasks.length > 0) && kyc !== 'rejected' && (
                  <VerificationTasks
                    tosAccepted={tosAccepted}
                    kycApproved={kycApproved}
                    tasks={tasks}
                    busyAction={busyAction}
                    showSandboxApprove={Boolean(runtimeConfig?.enable_sandbox_tools)}
                    onOpenTos={() => void handleOpenTos()}
                    onOpenKyc={() => void handleOpenKyc()}
                    onSandboxApprove={() => void handleSandboxApprove()}
                    onOpenTask={(t) => void handleOpenTask(t)}
                  />
                )}

                {verified && (
                  <WalletsSection
                    wallets={wallets}
                    busyAction={busyAction}
                    onLinkExternal={handleLinkExternal}
                  />
                )}

                {verified && (
                  <BankAccountsSection
                    wallets={wallets}
                    selectedWalletId={selectedWalletId}
                    onSelectWallet={setSelectedWalletId}
                    accounts={accounts}
                    availableRails={availableRails}
                    endorsements={endorsements}
                    tasks={tasks}
                    busyAction={busyAction}
                    onOpenBankAccount={(rail) => void handleOpenBankAccount(rail)}
                    onRequestEndorsement={(code, rail) =>
                      void handleRequestOptionalEndorsement(code, rail)
                    }
                    onResumeTask={(task) => void handleOpenTask(task)}
                  />
                )}

                {verified && (
                  <FxQuotesSection
                    verified={verified}
                    canEstimate={Boolean(status?.due_account_id)}
                  />
                )}
              </>
            )}
          </div>

          <ReadinessSidebar
            checklist={checklist}
            showDashboardCta={verified || kyc === 'rejected'}
            verified={verified}
            onGoDashboard={() => navigate('/app')}
          />
        </div>
      </div>
    </main>
  )
}
