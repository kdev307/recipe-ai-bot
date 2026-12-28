import { X } from "lucide-react";

const GROUPS = [
  ["allergies", (v) => `${v} allergy`],
  ["exclusions", (v) => `No ${v}`],
  ["diets", (v) => v],
];

export default function LimitsBar({ preferences, onClear, disabled }) {
  const items = GROUPS.flatMap(([kind, label]) =>
    (preferences?.[kind] ?? []).map((value) => ({ kind, value, text: label(value) }))
  );
  if (items.length === 0) return null;

  return (
    <section aria-label="Your saved limits" className="mb-3">
      <ul className="flex max-h-24 flex-wrap items-center gap-2 overflow-y-auto">
        {items.map(({ kind, value, text }) => (
          <li
            key={`${kind}-${value}`}
            className={`inline-flex items-center rounded-lg pl-3 text-sm font-medium ${
              kind === "allergies" ? "bg-tomato-50 text-tomato-700" : "bg-leaf-100"
            }`}
          >
            {text}
            <button
              type="button"
              disabled={disabled}
              onClick={() => onClear(kind, value)}
              aria-label={`Remove ${text}`}
              className="flex h-9 w-9 items-center justify-center rounded-lg hover:bg-white/60 disabled:opacity-50"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </li>
        ))}
        <li>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onClear()}
            className="min-h-[2.25rem] px-1 text-sm underline underline-offset-2 disabled:opacity-50"
          >
            Clear all
          </button>
        </li>
      </ul>
      <p className="mt-1 text-xs text-leaf-700">
        Used in all your chats. Checks can miss hidden ingredients, so always read the labels.
      </p>
    </section>
  );
}
