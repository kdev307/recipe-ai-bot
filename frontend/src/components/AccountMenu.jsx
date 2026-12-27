import { ChevronDown } from "lucide-react";
import { signInUrl } from "../api";

function GoogleLogo() {
  return (
    <svg viewBox="0 0 48 48" className="h-5 w-5" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24s.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}

export default function AccountMenu({ account, disabled, onSignOut, onDelete }) {
  if (!account) return null;
  if (!account.user) {
    if (!account.sign_in_available) return null;
    return (
      <button
        type="button"
        disabled={disabled}
        onClick={() => window.location.assign(signInUrl)}
        aria-label="Sign in with Google"
        className="ml-auto flex min-h-[2.75rem] items-center gap-2 rounded-lg bg-white px-3 text-sm font-semibold text-leaf-900 hover:bg-leaf-100 disabled:opacity-60"
      >
        <GoogleLogo /> Sign in<span className="hidden sm:inline">with Google</span>
      </button>
    );
  }

  const { name, email } = account.user;
  const item =
    "min-h-[2.75rem] w-full rounded-lg px-3 text-left text-sm font-semibold disabled:opacity-50";
  return (
    <details
      className="relative ml-auto min-w-0"
      onKeyDown={(e) => e.key === "Escape" && (e.currentTarget.open = false)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false;
      }}
    >
      <summary className="flex min-h-[2.75rem] cursor-pointer list-none items-center gap-1 rounded-lg px-3 text-sm font-semibold hover:bg-leaf-700">
        <span className="max-w-[9rem] truncate">{name || email || "Account"}</span>
        <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
      </summary>
      {/* tabIndex keeps focus inside when the panel itself is clicked. */}
      <div
        tabIndex={-1}
        className="absolute right-0 z-10 mt-1 w-64 rounded-lg border border-leaf-200 bg-white p-2 text-leaf-900 shadow-lg"
      >
        {email && <p className="truncate px-3 py-2 text-sm text-leaf-700">{email}</p>}
        <button
          type="button"
          onClick={onSignOut}
          disabled={disabled}
          className={`${item} hover:bg-leaf-50`}
        >
          Sign out
        </button>
        <button
          type="button"
          onClick={onDelete}
          disabled={disabled}
          className={`${item} text-tomato-700 hover:bg-tomato-50`}
        >
          Delete account
        </button>
      </div>
    </details>
  );
}
