import { useEffect, useRef, useState } from "react";
import { ChefHat } from "lucide-react";
import ChatWindow from "./components/ChatWindow";
import LimitsBar from "./components/LimitsBar";
import MessageInput from "./components/MessageInput";
import Welcome from "./components/Welcome";
import {
  clearPreferences,
  errorMessage,
  getHistory,
  getPreferences,
  sendMessage,
} from "./api";

export default function App() {
  // Each message: { text, sender, recipes?, retry? }
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [preferences, setPreferences] = useState(null);
  const [ready, setReady] = useState(false);
  const scrollRef = useRef(null);

  const loadPreferences = () =>
    getPreferences()
      .then(setPreferences)
      .catch((err) => console.warn("Could not load saved limits", err));

  const clearLimits = (kind, value) =>
    clearPreferences(kind, value)
      .then(setPreferences)
      .catch((err) => window.alert(errorMessage(err)));

  useEffect(() => {
    loadPreferences();
    getHistory()
      .then((turns) =>
        // Keep anything sent while the history was loading.
        setMessages((current) => [
          ...turns.flatMap((t) => [
            { text: t.user_message, sender: "user" },
            { text: t.bot_response, sender: "bot", recipes: t.recipes },
          ]),
          ...current,
        ])
      )
      .catch((err) => console.warn("Could not load chat history", err))
      .finally(() => setReady(true));
  }, []);

  // Bring the newest question to the top, so its answer reads from the start.
  useEffect(() => {
    const questions = scrollRef.current?.querySelectorAll("[data-sender=user]");
    questions?.[questions.length - 1]?.scrollIntoView({ block: "start" });
  }, [messages, loading]);

  const ask = async (text) => {
    setLoading(true);
    try {
      const reply = await sendMessage(text);
      setMessages((m) => [...m, { text: reply.text, sender: "bot", recipes: reply.recipes }]);
    } catch (err) {
      setMessages((m) => [...m, { text: errorMessage(err), sender: "bot", retry: text }]);
    } finally {
      setLoading(false);
      loadPreferences(); // Kept even when the reply failed.
    }
  };

  const send = (text) => {
    setMessages((m) => [...m, { text, sender: "user" }]);
    ask(text);
  };

  const retry = (text) => {
    setMessages((m) => m.slice(0, -1));
    ask(text);
  };

  return (
    <div className="flex h-dvh flex-col">
      <header className="bg-leaf-900 text-white">
        <div className="mx-auto flex max-w-5xl items-center gap-3 px-4 py-3">
          <ChefHat className="h-7 w-7 text-yolk-400" aria-hidden="true" />
          <h1 className="font-display text-xl font-bold">RecipeAI</h1>
          <p className="ml-auto hidden text-sm text-leaf-100 sm:block">
            Your kitchen helper
          </p>
        </div>
      </header>

      <main ref={scrollRef} className="flex-1 overflow-y-auto">
        {messages.length > 0 ? (
          <ChatWindow messages={messages} loading={loading} onRetry={retry} />
        ) : (
          ready && <Welcome onSend={send} />
        )}
      </main>

      <footer className="border-t border-leaf-200 bg-white">
        <div className="mx-auto max-w-5xl px-4 pb-3 pt-3">
          <LimitsBar preferences={preferences} onClear={clearLimits} disabled={loading} />
          <MessageInput onSend={send} disabled={loading} />
          <p className="mt-2 text-xs leading-relaxed text-leaf-700">
            Check ingredients for allergies; nutrition is estimated. Chats stay in this browser
            until its cookies are cleared, and anyone using it can see them. Recipes from the{" "}
            <a
              href="https://spoonacular.com/food-api"
              target="_blank"
              rel="noopener noreferrer"
              className="underline"
            >
              spoonacular API
            </a>
            .
          </p>
        </div>
      </footer>
    </div>
  );
}
