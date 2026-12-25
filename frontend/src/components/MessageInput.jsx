import { useState } from "react";
import { SendHorizontal } from "lucide-react";

export default function MessageInput({ onSend, disabled }) {
  const [text, setText] = useState("");

  const submit = (e) => {
    e.preventDefault();
    if (disabled || !text.trim()) return;
    onSend(text.trim());
    setText("");
  };

  return (
    <form onSubmit={submit} className="flex gap-2">
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        maxLength={1000}
        aria-label="Message"
        placeholder="Name a dish or ingredients"
        className="min-h-[3rem] min-w-0 flex-1 rounded-lg border border-leaf-600 bg-white px-4 text-base placeholder:text-leaf-700"
      />
      <button
        type="submit"
        disabled={disabled || !text.trim()}
        className="inline-flex min-h-[3rem] items-center gap-2 rounded-lg bg-tomato-600 px-4 font-semibold text-white transition-colors hover:bg-tomato-700 disabled:bg-leaf-100 disabled:text-leaf-700"
      >
        <SendHorizontal className="h-5 w-5" aria-hidden="true" />
        <span className="sr-only sm:not-sr-only">Send</span>
      </button>
    </form>
  );
}
