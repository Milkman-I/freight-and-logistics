import { getPasswordScore } from '../authErrors'

export function PasswordStrengthMeter({ password }: { password: string }) {
  if (password.length === 0) return null
  const pwScore = getPasswordScore(password)

  return (
    <div className="mt-2 flex items-center gap-2">
      <div className="flex flex-1 gap-1.5">
        {[1, 2, 3].map((lvl) => (
          <span
            key={lvl}
            className={`h-1.5 flex-1 rounded-full transition-colors ${
              pwScore >= lvl
                ? pwScore === 1
                  ? 'bg-[#F5A623]'
                  : pwScore === 2
                    ? 'bg-[#5B8A1E]'
                    : 'bg-[#163300]'
                : 'bg-[#E6EAE4]'
            }`}
          />
        ))}
      </div>
      <span className="text-[11px] font-semibold text-[#45553B]">
        {pwScore === 1 ? 'At least 8 chars' : pwScore === 2 ? 'Good' : 'Strong'}
      </span>
    </div>
  )
}
