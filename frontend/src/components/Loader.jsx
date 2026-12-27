import { CookingPot } from "lucide-react";

export default function Loader({ writing = false }) {
  return (
    <div className="flex items-center gap-3 text-leaf-700" role="status">
      <span className="relative" aria-hidden="true">
        <span className="absolute -top-3 left-2 flex gap-1">
          {[0, 0.3, 0.6].map((delay) => (
            <span
              key={delay}
              className="steam h-2 w-0.5 rounded-full bg-leaf-600"
              style={{ animationDelay: `${delay}s` }}
            />
          ))}
        </span>
        <CookingPot className="h-7 w-7" />
      </span>
      {writing ? "Writing a few notes..." : "Looking through the recipes..."}
    </div>
  );
}
