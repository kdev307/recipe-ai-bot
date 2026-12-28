import { useEffect, useRef } from "react";
import { RotateCcw, SkipBack, SkipForward, Square, Volume2 } from "lucide-react";
import { useStepReader } from "../speech";

/** The steps, with controls to hear them. Closing the section around them stops the reading. */
export default function RecipeSteps({ title, steps }) {
  const { supported, current, error, read, stop } = useStepReader(steps);
  const reading = current !== null;
  const rootRef = useRef(null);
  const startRef = useRef(null);
  const nextRef = useRef(null);
  const wasReading = useRef(false);

  useEffect(() => {
    const section = rootRef.current.closest("details");
    const onToggle = () => !section.open && stop();
    section?.addEventListener("toggle", onToggle);
    return () => section?.removeEventListener("toggle", onToggle);
  }, [stop]);

  // The focused button is replaced when reading starts or stops, so move focus to its successor.
  useEffect(() => {
    if (wasReading.current === reading) return;
    wasReading.current = reading;
    if (document.activeElement === document.body) {
      (reading ? nextRef : startRef).current?.focus({ preventScroll: true });
    }
  }, [reading]);

  useEffect(() => {
    if (reading) {
      rootRef.current.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
    }
  }, [reading, current]);

  const isFirst = current === 0;
  const isLast = current === steps.length - 1;
  const controls = [
    { label: "Previous", Icon: SkipBack, off: isFirst, onClick: () => read(current - 1) },
    { label: "Repeat", Icon: RotateCcw, onClick: () => read(current) },
    { label: "Next", Icon: SkipForward, off: isLast, onClick: () => read(current + 1), ref: nextRef },
    { label: "Stop", Icon: Square, onClick: stop },
  ];

  return (
    <div ref={rootRef}>
      {supported && !reading && (
        <button
          ref={startRef}
          type="button"
          onClick={() => read(0)}
          className="mb-3 inline-flex min-h-[2.75rem] items-center gap-2 rounded-lg bg-leaf-100 px-4 font-semibold hover:bg-leaf-200"
        >
          <Volume2 className="h-5 w-5" aria-hidden="true" /> Read steps aloud
        </button>
      )}
      {reading && (
        <div role="group" aria-label={`Reading ${title}`} className="mb-3 rounded-lg bg-leaf-100 p-1">
          <p className="px-2 pt-1 text-xs font-semibold">
            Step {current + 1} of {steps.length}
          </p>
          <div className="grid grid-cols-4">
            {controls.map(({ label, Icon, off, onClick, ref }) => (
              // aria-disabled rather than disabled, so the button keeps keyboard focus.
              <button
                key={label}
                ref={ref}
                type="button"
                aria-disabled={off || undefined}
                onClick={off ? undefined : onClick}
                className="flex min-h-[3rem] flex-col items-center justify-center gap-0.5 rounded-lg text-xs font-semibold hover:bg-leaf-200 aria-disabled:cursor-not-allowed aria-disabled:opacity-40"
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                {label}
              </button>
            ))}
          </div>
        </div>
      )}
      {error && (
        <p role="alert" className="mb-3 text-tomato-700">
          {error}
        </p>
      )}
      <ol className="list-decimal space-y-2 pl-5 marker:font-semibold marker:text-leaf-600">
        {steps.map((step, i) => (
          <li
            key={i}
            aria-current={i === current ? "step" : undefined}
            className="aria-[current=step]:rounded aria-[current=step]:bg-yolk-200 aria-[current=step]:shadow-[0_0_0_4px_#ffe49a]"
          >
            {step}
          </li>
        ))}
      </ol>
    </div>
  );
}
