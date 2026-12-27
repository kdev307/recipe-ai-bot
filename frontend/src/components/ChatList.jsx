import { Plus, Trash2 } from "lucide-react";

export default function ChatList({ chats, current, disabled, onNew, onOpen, onDelete }) {
  return (
    <nav aria-label="Chats" className="flex h-full flex-col p-3">
      <button
        type="button"
        onClick={onNew}
        disabled={disabled}
        className="flex min-h-[2.75rem] items-center gap-2 rounded-lg bg-yolk-400 px-4 font-semibold hover:bg-yolk-200 disabled:opacity-50"
      >
        <Plus className="h-5 w-5" aria-hidden="true" /> New chat
      </button>
      <ul className="mt-3 min-h-0 flex-1 space-y-1 overflow-y-auto">
        {chats.map((chat) => (
          <li
            key={chat.id}
            className={`flex items-center rounded-lg ${
              chat.id === current ? "bg-leaf-100" : "hover:bg-leaf-50"
            }`}
          >
            <button
              type="button"
              onClick={() => onOpen(chat.id)}
              disabled={disabled}
              aria-current={chat.id === current ? "true" : undefined}
              title={chat.title}
              className="min-h-[2.75rem] min-w-0 flex-1 truncate rounded-lg px-3 text-left text-sm font-medium disabled:opacity-60"
            >
              {chat.title}
            </button>
            <button
              type="button"
              onClick={() => onDelete(chat)}
              disabled={disabled}
              aria-label={`Delete ${chat.title}`}
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-leaf-700 hover:text-tomato-700 disabled:opacity-50"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
