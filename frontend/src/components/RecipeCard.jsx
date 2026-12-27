import { useState } from "react";
import { ChevronDown, Clock, ExternalLink, Sparkles, Users, UtensilsCrossed } from "lucide-react";
import { errorMessage, getRecipe } from "../api";

const NUTRIENTS = [
  ["calories", "kcal"],
  ["protein", "protein"],
  ["carbs", "carbs"],
  ["fat", "fat"],
];

function Section({ title, open, children }) {
  return (
    <details open={open} className="group border-t border-leaf-100">
      <summary className="flex min-h-[2.75rem] cursor-pointer list-none items-center justify-between font-semibold [&::-webkit-details-marker]:hidden">
        {title}
        <ChevronDown
          className="h-5 w-5 text-leaf-600 transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="pb-4 text-sm leading-relaxed">{children}</div>
    </details>
  );
}

export default function RecipeCard({
  recipe: initial,
  number,
  startOpen = false,
  onSimilar, // Leave out to hide the option.
  similarDisabled = false,
}) {
  const [recipe, setRecipe] = useState(initial);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [imageFailed, setImageFailed] = useState(false);
  // Saved chats keep only the id, title and image, so details load on request.
  const isSummary = !recipe.ingredients && !recipe.conflict;
  const nutrients = NUTRIENTS.filter(([key]) => recipe.nutrition?.[key]);

  const loadDetails = async () => {
    setLoading(true);
    setError("");
    try {
      setRecipe(await getRecipe(recipe.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <article className="overflow-hidden rounded-xl bg-white shadow-sm ring-1 ring-leaf-200">
      {recipe.aiWritten ? (
        <p className="flex items-center gap-2 bg-yolk-200 px-4 py-3 text-sm font-semibold">
          <Sparkles className="h-4 w-4 shrink-0" aria-hidden="true" />
          AI-written, not tested
        </p>
      ) : (
      <div className="relative aspect-[3/2] bg-leaf-100">
        {recipe.image && !imageFailed ? (
          <img
            src={recipe.image}
            alt=""
            onError={() => setImageFailed(true)}
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full items-center justify-center text-leaf-600">
            <UtensilsCrossed className="h-10 w-10" aria-hidden="true" />
          </div>
        )}
        {number && (
          <span className="absolute left-3 top-3 flex h-8 w-8 items-center justify-center rounded-full bg-yolk-400 font-display font-bold">
            {number}
          </span>
        )}
      </div>
      )}

      <div className="px-4 pt-4">
        <h3 className="font-display text-lg font-bold leading-snug">{recipe.title}</h3>
        {recipe.sourceUrl && (
          <a
            href={recipe.sourceUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-1 inline-flex items-center gap-1 text-sm text-tomato-700 underline underline-offset-2"
          >
            {recipe.sourceName || "Original recipe"}
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        )}

        {(recipe.readyInMinutes || recipe.servings) && (
          <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-leaf-700">
            {recipe.readyInMinutes && (
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-4 w-4" aria-hidden="true" /> {recipe.readyInMinutes} min
              </span>
            )}
            {recipe.servings && (
              <span className="inline-flex items-center gap-1.5">
                <Users className="h-4 w-4" aria-hidden="true" /> Serves {recipe.servings}
              </span>
            )}
          </p>
        )}

        {nutrients.length > 0 && (
          <dl className="mt-3 flex justify-between gap-2 rounded-lg bg-leaf-50 px-3 py-2">
            {nutrients.map(([key, label]) => (
              <div key={key} className="flex flex-col-reverse">
                <dt className="text-xs text-leaf-700">{label}</dt>
                <dd className="font-semibold tabular-nums">{recipe.nutrition[key]}</dd>
              </div>
            ))}
          </dl>
        )}
        {recipe.aiWritten && (
          <p className="mt-2 text-xs text-leaf-700">
            Nutrition is a rough AI estimate per serving. Check every ingredient for allergies.
          </p>
        )}

        {recipe.conflict && (
          <p className="mt-2 text-sm text-tomato-700">
            Hidden because it doesn't fit your saved limits: {recipe.conflict}.
          </p>
        )}

        <div className="mt-4">
          {isSummary && (
            <div className="pb-4">
              <button
                type="button"
                onClick={loadDetails}
                disabled={loading}
                className="min-h-[2.75rem] w-full rounded-lg bg-leaf-100 px-4 font-semibold hover:bg-leaf-200 disabled:text-leaf-700"
              >
                {loading ? "Loading..." : "Show ingredients and steps"}
              </button>
              {error && (
                <p role="alert" className="mt-2 text-sm text-tomato-700">
                  {error}
                </p>
              )}
            </div>
          )}

          {recipe.ingredients?.length > 0 && (
            <Section title={`Ingredients (${recipe.ingredients.length})`} open={startOpen}>
              <ul className="space-y-1">
                {recipe.ingredients.map((ingredient, i) => (
                  <li key={i}>
                    <label className="flex cursor-pointer items-start gap-2.5 py-1">
                      <input
                        type="checkbox"
                        className="peer mt-0.5 h-4 w-4 shrink-0 accent-leaf-600"
                      />
                      <span className="peer-checked:text-leaf-700 peer-checked:line-through">
                        {ingredient}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </Section>
          )}

          {recipe.steps?.length > 0 && (
            <Section title={`Steps (${recipe.steps.length})`} open={startOpen}>
              <ol className="list-decimal space-y-2 pl-5 marker:font-semibold marker:text-leaf-600">
                {recipe.steps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </Section>
          )}

          {onSimilar && !recipe.aiWritten && !recipe.conflict && (
            <div className="border-t border-leaf-100 py-2">
              <button
                type="button"
                onClick={() => onSimilar(recipe)}
                disabled={similarDisabled}
                className="min-h-[2.75rem] text-sm font-semibold text-tomato-700 underline underline-offset-4 disabled:opacity-50"
              >
                Show similar recipes
              </button>
            </div>
          )}
        </div>
      </div>
    </article>
  );
}
