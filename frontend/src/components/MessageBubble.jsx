import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import RecipeCard from "./RecipeCard";

const markdown = {
  a: ({ node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
};

export default function MessageBubble({ message, onRetry }) {
  const { text, sender, recipes = [], retry } = message;

  if (sender === "user") {
    return (
      <div data-sender="user" className="flex scroll-mt-4 justify-end">
        <p className="order-slip max-w-[85%] whitespace-pre-wrap break-words bg-yolk-200 px-4 pt-3 font-medium sm:max-w-lg">
          {text}
        </p>
      </div>
    );
  }

  return (
    <div>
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

      {recipes.length > 0 && (
        <div
          className={`mt-4 grid items-start gap-4 ${
            recipes.length > 1 ? "sm:grid-cols-2 lg:grid-cols-3" : "max-w-2xl"
          }`}
        >
          {recipes.map((recipe, i) => (
            <RecipeCard key={recipe.id} recipe={recipe} startOpen={recipes.length === 1} number={recipes.length > 1 ? i + 1 : null} />
          ))}
        </div>
      )}
    </div>
  );
}
