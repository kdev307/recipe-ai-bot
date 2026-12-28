import MessageBubble from "./MessageBubble";

export default function ChatWindow({ messages, onRetry }) {
  const streaming = messages[messages.length - 1]?.streaming;
  return (
    <div
      className="mx-auto max-w-5xl space-y-6 px-4 py-6"
      role="log"
      aria-live="polite"
      aria-busy={Boolean(streaming)}
    >
      {messages.map((m, i) => (
        <MessageBubble
          key={i}
          message={m}
          onRetry={i === messages.length - 1 ? onRetry : undefined}
        />
      ))}
    </div>
  );
}
