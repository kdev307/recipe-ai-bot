import { useCallback, useEffect, useRef, useState } from "react";

// Only one thing listens or speaks at a time, so the microphone never hears the app's own voice.
let stopCurrent = null;

function takeOver(stop) {
  if (stopCurrent !== stop) stopCurrent?.();
  stopCurrent = stop;
}

// Browsers can keep talking after the page is left.
window.addEventListener("pagehide", () => stopCurrent?.());

const getRecognition = () => window.SpeechRecognition || window.webkitSpeechRecognition;

const BLOCKED =
  "Microphone access is blocked. Allow it in your browser's site settings, or type your message.";
const LISTENING_PROBLEMS = {
  "not-allowed": BLOCKED,
  "service-not-allowed": BLOCKED,
  "audio-capture": "No microphone was found. Connect one, or type your message.",
  network: "Your browser's speech service couldn't be reached. Please type your message.",
  "no-speech": "I didn't hear anything. Please try again.",
};

/** Calls onTranscript with everything heard so far. */
export function useDictation(onTranscript) {
  const [listening, setListening] = useState(false);
  const [error, setError] = useState("");
  const active = useRef(null);

  // Ends now and ignores anything still being recognised.
  const cancel = useCallback(() => {
    const recognition = active.current;
    active.current = null;
    if (stopCurrent === cancel) stopCurrent = null;
    setListening(false);
    recognition?.abort();
  }, []);

  useEffect(() => cancel, [cancel]);

  const start = () => {
    cancel();
    takeOver(cancel);
    setError("");
    const recognition = new (getRecognition())();
    const isActive = () => active.current === recognition;
    recognition.lang = navigator.language?.startsWith("en") ? navigator.language : "en-US";
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      if (!isActive()) return;
      onTranscript(Array.from(event.results, (result) => result[0].transcript).join("").trim());
    };
    recognition.onerror = (event) => {
      if (!isActive() || event.error === "aborted") return;
      setError(LISTENING_PROBLEMS[event.error] ?? "Listening didn't work. Please type your message.");
    };
    recognition.onend = () => isActive() && cancel();
    active.current = recognition;
    setListening(true);
    try {
      recognition.start();
    } catch {
      cancel();
      setError("Listening didn't work. Please type your message.");
    }
  };

  // Lets the browser finish the last words; onend follows.
  const stop = () => {
    setListening(false);
    active.current?.stop();
  };

  return { supported: Boolean(getRecognition()), listening, error, start, stop, cancel };
}

const PAUSE_BETWEEN_STEPS = 1000;

/** Reads from the chosen step to the last one, with a short pause between steps. */
export function useStepReader(steps) {
  const [current, setCurrent] = useState(null); // Index of the step, or null when stopped.
  const [error, setError] = useState("");
  const queue = useRef([]); // Chrome can drop utterances that nothing refers to.

  const stop = useCallback(() => {
    if (stopCurrent !== stop) return; // Another card may be reading.
    stopCurrent = null;
    queue.current = [];
    window.speechSynthesis.cancel();
    setCurrent(null);
  }, []);

  useEffect(() => stop, [stop]);

  const read = (index) => {
    takeOver(stop);
    queue.current = []; // Before cancelling, so the cut-off step isn't taken for a failure.
    window.speechSynthesis.cancel();
    setError("");
    setCurrent(index);
    // Short pieces, because some voices cut off long text.
    const pieces = steps[index].replace(/([.!?])\s+/g, "$1\n").split("\n").filter(Boolean);
    const spoken = [`Step ${index + 1}.`, ...pieces].map((text) => {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = "en-US";
      utterance.onerror = () => {
        if (queue.current !== spoken) return; // Stopped or moved on, not a failure.
        stop();
        setError("Your browser couldn't read this aloud.");
      };
      return utterance;
    });
    spoken[spoken.length - 1].onend = () => {
      setTimeout(() => {
        if (queue.current !== spoken) return; // Stopped or moved on during the pause.
        if (index + 1 < steps.length) read(index + 1);
        else stop();
      }, PAUSE_BETWEEN_STEPS);
    };
    queue.current = spoken;
    spoken.forEach((utterance) => window.speechSynthesis.speak(utterance));
  };

  const supported = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
  return { supported, current, error, read, stop };
}
