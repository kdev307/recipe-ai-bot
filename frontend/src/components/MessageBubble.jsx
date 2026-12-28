import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { errorMessage, getSimilar } from "../api";
import Loader from "./Loader";
import RecipeCard from "./RecipeCard";

const markdown = {
  a: ({ node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
};

function CardGrid({ recipes, onSimilar, busy }) {
  const several = recipes.length > 1;
  return (
    <div
      className={`mt-4 grid items-start gap-4 ${
        several ? "sm:grid-cols-2 xl:grid-cols-3" : "max-w-2xl"
      }`}
    >
      {recipes.map((recipe, i) => (
        <RecipeCard
          key={recipe.id}
          recipe={recipe}
          startOpen={!several}
          number={several ? i + 1 : null}
          onSimilar={onSimilar}
          similarDisabled={busy}
        />
      ))}
    </div>
  );
}

export default function MessageBubble({ message, onRetry }) {
  const { text, sender, recipes = [], streaming, retry } = message;
  const [similar, setSimilar] = useState(null); // { title, recipes?, error? }

  if (sender === "user") {
    return (
      <div data-sender="user" className="flex scroll-mt-4 justify-end">
        <p className="order-slip max-w-[85%] whitespace-pre-wrap break-words bg-yolk-200 px-4 pt-3 font-medium sm:max-w-lg">
          {text}
        </p>
      </div>
    );
  }

  const loadSimilar = async (recipe) => {
    setSimilar({ title: recipe.title });
    try {
      setSimilar({ title: recipe.title, recipes: await getSimilar(recipe.id) });
    } catch (err) {
      setSimilar({ title: recipe.title, error: errorMessage(err) });
    }
  };

  return (
    <div>
      {streaming && !text && <Loader writing={recipes.length > 0} />}
      {text && (
        <div
          className={
            retry
              ? "max-w-2xl rounded-lg bg-tomato-50 px-4 py-3 text-tomato-700"
              : "prose max-w-2xl break-words text-leaf-900 prose-headings:font-display prose-headings:text-leaf-900 prose-a:text-tomato-700 prose-strong:text-leaf-900 marker:text-leaf-600"
          }
        >
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdown}>
            {text}
          </ReactMarkdown>
          {retry && onRetry && (
            <button
              type="button"
              onClick={() => onRetry(retry)}
              className="mt-2 min-h-[2.75rem] rounded-lg bg-tomato-600 px-4 font-semibold text-white hover:bg-tomato-700"
            >
              Try again
            </button>
          )}
        </div>
      )}

      {recipes.length > 0 && (
        <CardGrid
          recipes={recipes}
          onSimilar={streaming ? undefined : loadSimilar}
          busy={Boolean(similar && !similar.recipes && !similar.error)}
        />
      )}

      {similar && (
        <section className="mt-6" aria-live="polite">
          <h3 className="font-display text-lg font-bold">Similar to {similar.title}</h3>
          {similar.error && <p className="mt-2 text-tomato-700">{similar.error}</p>}
          {!similar.error && !similar.recipes && <p className="mt-2 text-leaf-700">Loading...</p>}
          {similar.recipes?.length === 0 && (
            <p className="mt-2 text-leaf-700">
              I couldn't find similar recipes to show. Any that don't fit your limits are left out.
            </p>
          )}
          {similar.recipes?.length > 0 && <CardGrid recipes={similar.recipes} />}
        </section>
      )}
    </div>
  );
}
