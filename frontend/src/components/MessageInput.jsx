import { useRef, useState } from "react";
import { Mic, SendHorizontal, Square } from "lucide-react";
import { useDictation } from "../speech";

const MAX_LENGTH = 1000;

export default function MessageInput({ onSend, disabled }) {
  const [text, setText] = useState("");
  const [spoken, setSpoken] = useState(false); // The box holds words that need checking.
  const typed = useRef(""); // What was in the box before listening started.

  const { supported, listening, error, start, stop, cancel } = useDictation((transcript) => {
    setText([typed.current, transcript].filter(Boolean).join(" ").slice(0, MAX_LENGTH));
    setSpoken(true);
  });

  const listen = () => {
    typed.current = text.trim();
    start();
  };

  // Typing ends listening, so later words can't overwrite a correction.
  const edit = (e) => {
    cancel();
    setText(e.target.value);
    if (!e.target.value) setSpoken(false);
  };

  const submit = (e) => {
    e.preventDefault();
    if (disabled || !text.trim()) return;
    cancel();
    onSend(text.trim());
    setText("");
    setSpoken(false);
  };

  let status = "";
  if (listening) status = "Listening. Your words will appear in the box, and nothing is sent yet.";
  else if (spoken) status = "Check the words before you send them, especially any allergies.";

  return (
    <form onSubmit={submit}>
      <div className="flex gap-2">
        <input
          value={text}
          onChange={edit}
          maxLength={MAX_LENGTH}
          aria-label="Message"
          placeholder="Name a dish or ingredients"
          className="min-h-[3rem] min-w-0 flex-1 rounded-lg border border-leaf-600 bg-white px-4 text-base placeholder:text-leaf-700"
        />
        {supported && (
          <button
            type="button"
            onClick={listening ? stop : listen}
            aria-label={listening ? "Stop listening" : "Speak a message"}
            title={listening ? "Stop listening" : "Speak a message"}
            className={`flex min-h-[3rem] w-12 shrink-0 items-center justify-center rounded-lg transition-colors ${
              listening ? "bg-yolk-400 hover:bg-yolk-200" : "bg-leaf-100 hover:bg-leaf-200"
            }`}
          >
            {listening ? (
              <Square className="h-5 w-5" aria-hidden="true" />
            ) : (
              <Mic className="h-5 w-5" aria-hidden="true" />
            )}
          </button>
        )}
        <button
          type="submit"
          disabled={disabled || !text.trim()}
          className="inline-flex min-h-[3rem] items-center gap-2 rounded-lg bg-tomato-600 px-4 font-semibold text-white transition-colors hover:bg-tomato-700 disabled:bg-leaf-100 disabled:text-leaf-700"
        >
          <SendHorizontal className="h-5 w-5" aria-hidden="true" />
          <span className="sr-only sm:not-sr-only">Send</span>
        </button>
      </div>
      {/* Always present, so screen readers announce changes. */}
      <p role="status" className={status ? "mt-2 text-sm font-medium" : "sr-only"}>
        {status}
      </p>
      {error && (
        <p role="alert" className="mt-2 text-sm text-tomato-700">
          {error}
        </p>
      )}
    </form>
  );
}
