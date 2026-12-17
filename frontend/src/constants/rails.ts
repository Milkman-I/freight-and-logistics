/* ============================================================
   F&L constants — shared rail & schema definitions
   ============================================================ */

export const CRYPTO_SCHEMA_VALUES = ['evm', 'solana', 'starknet', 'tron'] as const

export type CryptoSchema = (typeof CRYPTO_SCHEMA_VALUES)[number]

export const CRYPTO_SCHEMAS: ReadonlySet<string> = new Set(CRYPTO_SCHEMA_VALUES)
