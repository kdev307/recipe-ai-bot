import Loader from "./Loader";
import MessageBubble from "./MessageBubble";

export default function ChatWindow({ messages, loading, onRetry }) {
  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-6" role="log" aria-live="polite">
      {messages.map((m, i) => (
        <MessageBubble
          key={i}
          message={m}
          onRetry={i === messages.length - 1 && !loading ? onRetry : undefined}
        />
      ))}
      {loading && <Loader />}
    </div>
  );
}
