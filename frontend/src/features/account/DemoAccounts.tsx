import { DEMO_ACCOUNTS, DEMO_PASSWORD } from "./demoAccounts";

/** Click-to-fill list of the seeded demo logins (see demoAccounts.ts). */
export function DemoAccounts({ onPick }: { onPick: (email: string, password: string) => void }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-4">
      <p className="text-sm font-medium text-slate-800">Demo accounts</p>
      <p className="text-xs text-slate-500">
        Click one to fill in the form. Password: <code>{DEMO_PASSWORD}</code>
      </p>
      <ul className="mt-2 space-y-1">
        {DEMO_ACCOUNTS.map((account) => (
          <li key={account.email}>
            <button
              type="button"
              onClick={() => onPick(account.email, DEMO_PASSWORD)}
              className="w-full rounded px-2 py-1 text-left text-sm hover:bg-indigo-50"
            >
              <span className="text-slate-900">{account.email}</span>
              <span className="block text-xs text-slate-500">{account.role}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
