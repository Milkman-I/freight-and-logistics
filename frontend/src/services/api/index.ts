/* ============================================================
   F&L services — FastAPI Backend Client barrel (src/services/api/index.ts)
   ============================================================ */

export {
  ApiError,
  apiRequest,
  buildRequestHeaders,
  extractList,
  isOnboardingNotStartedError,
  parseApiError,
} from './client'
export {
  forgotPassword,
  getMe,
  login,
  logout,
  refreshTokens,
  resetPassword,
  signup,
  updateMe,
} from './auth'
export {
  getCategories,
  getCountries,
  getMetaInstitutions,
  getMetaSchemas,
  getRuntimeConfig,
} from './meta'
export {
  extractChannelList,
  getAvailableBankChannels,
  getChannelsBundle,
  getQuoteCurrencyOptions,
} from './channels'
export {
  createOnboardingAccount,
  getKycLink,
  getOnboardingStatus,
  getTosLink,
  sandboxApproveKyc,
} from './onboarding'
export { getComplianceTasks, getRfiLink, getSubmissionLink, requestEndorsement } from './compliance'
export { getWalletBalance, linkExternalWallet, listWallets } from './wallets'
export {
  createVirtualAccount,
  getVirtualAccount,
  getVirtualAccountMicroDeposits,
  listVirtualAccounts,
} from './virtualAccounts'
export {
  createRecipient,
  createTransfer,
  deleteRecipient,
  estimateTransfer,
  getTransferFundingAddress,
  listRecipients,
  listTransferInformationRequests,
  listTransfers,
  quoteTransfer,
} from './transfers'
export { getFxMarkets, getFxQuote } from './fx'
