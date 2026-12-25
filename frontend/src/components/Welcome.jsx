import { useState } from "react";
import { Check } from "lucide-react";

const SHELVES = [
  { name: "Protein", items: ["Chicken", "Eggs", "Paneer", "Chickpeas", "Lentils", "Prawns"] },
  { name: "Vegetables", items: ["Onions", "Tomatoes", "Potatoes", "Spinach", "Peppers", "Mushrooms"] },
  { name: "Staples", items: ["Rice", "Pasta", "Noodles", "Bread", "Cheese", "Yoghurt"] },
];

const IDEAS = ["A quick weeknight dinner", "A healthy breakfast", "Chicken biryani", "A vegetarian curry"];

export default function Welcome({ onSend }) {
  const [picked, setPicked] = useState([]);

  const toggle = (item) =>
    setPicked((p) => (p.includes(item) ? p.filter((i) => i !== item) : [...p, item]));

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:py-12">
      <h2 className="font-display text-3xl font-bold sm:text-5xl">What's in your kitchen?</h2>
      <p className="mt-3 text-leaf-700 sm:text-lg">
        Pick what you have and I'll suggest something to cook.
      </p>

      <div className="mt-8 space-y-5">
        {SHELVES.map((shelf) => (
          <fieldset key={shelf.name} className="border-b-4 border-leaf-200 pb-4">
            <legend className="mb-2 text-sm font-semibold text-leaf-700">{shelf.name}</legend>
            <div className="flex flex-wrap gap-2">
              {shelf.items.map((item) => {
                const on = picked.includes(item);
                return (
                  <button
                    key={item}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggle(item)}
                    className={`inline-flex min-h-[2.75rem] items-center gap-1.5 rounded-lg px-4 font-medium transition-colors ${
                      on ? "bg-yolk-400 text-leaf-900" : "bg-white text-leaf-900 hover:bg-leaf-100"
                    }`}
                  >
                    {on && <Check className="h-4 w-4" aria-hidden="true" />}
                    {item}
                  </button>
                );
              })}
            </div>
          </fieldset>
        ))}
      </div>

      <button
        type="button"
        disabled={picked.length === 0}
        onClick={() => onSend(`What can I cook with ${picked.join(", ").toLowerCase()}?`)}
        className="mt-6 min-h-[3rem] w-full rounded-lg bg-tomato-600 px-6 font-semibold text-white transition-colors hover:bg-tomato-700 disabled:bg-leaf-100 disabled:text-leaf-700 sm:w-auto"
      >
        {picked.length === 0
          ? "Pick an ingredient to start"
          : `Find recipes with ${picked.length} ingredient${picked.length > 1 ? "s" : ""}`}
      </button>

      <h3 className="mt-10 font-semibold">Or start with an idea</h3>
      <ul className="mt-2 flex flex-wrap gap-x-6 gap-y-1">
        {IDEAS.map((idea) => (
          <li key={idea}>
            <button
              type="button"
              onClick={() => onSend(idea)}
              className="min-h-[2.75rem] text-left text-tomato-700 underline decoration-tomato-600/40 underline-offset-4 hover:decoration-tomato-600"
            >
              {idea}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
