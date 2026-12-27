import { useEffect, useRef, useState } from "react";
import { ChefHat, Menu, X } from "lucide-react";
import AccountMenu from "./components/AccountMenu";
import ChatList from "./components/ChatList";
import ChatWindow from "./components/ChatWindow";
import LimitsBar from "./components/LimitsBar";
import MessageInput from "./components/MessageInput";
import Welcome from "./components/Welcome";
import {
  clearPreferences,
  deleteAccount,
  deleteChat,
  errorMessage,
  getChat,
  getChats,
  getMe,
  getPreferences,
  signOut,
  streamMessage,
} from "./api";

const SIGN_IN_PROBLEMS = {
  cancelled: "Sign-in was cancelled. You can keep using RecipeAI without an account.",
  failed: "Google sign-in didn't work. Please try again.",
};

export default function App() {
  const [chats, setChats] = useState([]);
  const [chatId, setChatId] = useState(null); // null is a new chat
  // Each message: { text, sender, recipes?, streaming?, retry? }
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [ready, setReady] = useState(false);
  const [preferences, setPreferences] = useState(null);
  const [viewKey, setViewKey] = useState(0); // Changes when another chat is opened.
  const [account, setAccount] = useState(null); // { user, sign_in_available }
  const [notice, setNotice] = useState("");
  const scrollRef = useRef(null);
  const drawerRef = useRef(null);

  const loadPreferences = () =>
    getPreferences()
      .then(setPreferences)
      .catch((err) => console.warn("Could not load saved limits", err));

  const loadChats = () =>
    getChats()
      .then((list) => {
        setChats(list);
        return list;
      })
      .catch((err) => {
        console.warn("Could not load chats", err);
        return [];
      });

  const startChat = () => {
    drawerRef.current?.close();
    setNotice("");
    setChatId(null);
    setMessages([]);
    setViewKey((k) => k + 1);
  };

  const openChat = async (id) => {
    drawerRef.current?.close();
    setNotice("");
    try {
      const saved = await getChat(id);
      setChatId(id);
      setViewKey((k) => k + 1);
      setMessages(
        saved.flatMap((m) => [
          { text: m.user_message, sender: "user" },
          { text: m.bot_response, sender: "bot", recipes: m.recipes },
        ])
      );
    } catch (err) {
      setNotice(errorMessage(err));
    }
  };

  const removeChat = async (chat) => {
    if (!window.confirm(`Delete "${chat.title}"? This can't be undone.`)) return;
    try {
      await deleteChat(chat.id);
      if (chat.id === chatId) startChat();
      await loadChats();
    } catch (err) {
      drawerRef.current?.close();
      setNotice(errorMessage(err));
    }
  };

  const clearLimits = (kind, value) =>
    clearPreferences(kind, value)
      .then(setPreferences)
      .catch((err) => setNotice(errorMessage(err)));

  const loadAccount = () =>
    getMe()
      .then(setAccount)
      .catch((err) => console.warn("Could not load the account", err));

  // Both end with a new, empty session.
  const leaveAccount = async (leave) => {
    try {
      await leave();
      startChat();
      await Promise.all([loadAccount(), loadChats(), loadPreferences()]);
    } catch (err) {
      setNotice(errorMessage(err));
    }
  };

  const removeAccount = () => {
    const question =
      "Delete your account, chats and saved limits from every device? This can't be undone.";
    if (window.confirm(question)) leaveAccount(deleteAccount);
  };

  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get("signin");
    if (result) window.history.replaceState(null, "", window.location.pathname);
    loadAccount();
    loadPreferences();
    loadChats()
      .then((list) => list[0] && openChat(list[0].id))
      .finally(() => {
        setReady(true);
        if (SIGN_IN_PROBLEMS[result]) setNotice(SIGN_IN_PROBLEMS[result]);
      });
  }, []);

  // Bring the newest question to the top, so its answer reads from the start.
  const questions = messages.filter((m) => m.sender === "user").length;
  useEffect(() => {
    const shown = scrollRef.current?.querySelectorAll("[data-sender=user]");
    shown?.[shown.length - 1]?.scrollIntoView({ block: "start" });
  }, [chatId, questions]);

  const ask = async (text) => {
    const updateReply = (change) =>
      setMessages((all) => [...all.slice(0, -1), { ...all[all.length - 1], ...change }]);

    setNotice("");
    setLoading(true);
    setMessages((all) => [...all, { text: "", sender: "bot", recipes: [], streaming: true }]);
    try {
      await streamMessage(text, chatId, (event) => {
        if (event.type === "chat") setChatId(event.id);
        if (event.type === "recipes") updateReply({ recipes: event.recipes });
        if (event.type === "text") updateReply({ text: event.text });
        if (event.type === "done") updateReply({ text: event.text, streaming: false });
      });
    } catch (err) {
      updateReply({ text: errorMessage(err), recipes: [], streaming: false, retry: text });
    } finally {
      setLoading(false);
      loadPreferences(); // Kept even when the reply failed.
      loadChats();
    }
  };

  const send = (text) => {
    setMessages((all) => [...all, { text, sender: "user" }]);
    ask(text);
  };

  const retry = (text) => {
    setMessages((all) => all.slice(0, -1));
    ask(text);
  };

  const chatList = (
    <ChatList
      chats={chats}
      current={chatId}
      disabled={loading}
      onNew={startChat}
      onOpen={openChat}
      onDelete={removeChat}
    />
  );

  return (
    <div className="flex h-dvh flex-col">
      <header className="bg-leaf-900 text-white">
        <div className="flex items-center gap-3 px-4 py-3">
          <button
            type="button"
            onClick={() => drawerRef.current?.showModal()}
            aria-label="Open chats"
            className="-ml-2 flex h-11 w-11 items-center justify-center rounded-lg hover:bg-leaf-700 lg:hidden"
          >
            <Menu className="h-6 w-6" aria-hidden="true" />
          </button>
          <ChefHat className="h-7 w-7 text-yolk-400" aria-hidden="true" />
          <h1 className="font-display text-xl font-bold">RecipeAI</h1>
          <AccountMenu
            account={account}
            disabled={loading}
            onSignOut={() => leaveAccount(signOut)}
            onDelete={removeAccount}
          />
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <aside className="hidden w-64 shrink-0 border-r border-leaf-200 bg-white lg:block">
          {chatList}
        </aside>
        <dialog
          ref={drawerRef}
          aria-label="Chats"
          onClick={(e) => e.target === drawerRef.current && drawerRef.current.close()}
          className="m-0 h-dvh max-h-none w-72 max-w-[85vw] bg-white p-0 text-leaf-900 backdrop:bg-leaf-900/50"
        >
          <div className="flex h-full flex-col">
            <button
              type="button"
              onClick={() => drawerRef.current?.close()}
              aria-label="Close chats"
              className="ml-auto flex h-12 w-12 shrink-0 items-center justify-center"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
            <div className="min-h-0 flex-1">{chatList}</div>
          </div>
        </dialog>

        <div className="flex min-w-0 flex-1 flex-col">
          {notice && (
            <p role="alert" className="bg-tomato-50 px-4 py-3 text-sm text-tomato-700">
              {notice}
            </p>
          )}
          <main ref={scrollRef} className="flex-1 overflow-y-auto">
            {messages.length > 0 ? (
              <ChatWindow key={viewKey} messages={messages} onRetry={retry} />
            ) : (
              ready && <Welcome onSend={send} />
            )}
          </main>

          <footer className="border-t border-leaf-200 bg-white">
            <div className="mx-auto max-w-5xl px-4 py-3">
              <LimitsBar preferences={preferences} onClear={clearLimits} disabled={loading} />
              <MessageInput onSend={send} disabled={loading} />
              <p className="mt-2 text-xs leading-relaxed text-leaf-700">
                Check ingredients for allergies; nutrition is estimated.{" "}
                {account?.user
                  ? "Chats are saved to your account for 90 days after their last message."
                  : "Chats stay in this browser until its cookies are cleared, and anyone using it can see them."}{" "}
                Recipes from the{" "}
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
      </div>
    </div>
  );
}
